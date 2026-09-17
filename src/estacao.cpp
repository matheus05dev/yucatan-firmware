#include "env.h"
#include "mbedtls/md.h"
#include <Arduino.h>
#include <ArduinoJson.h>
#include <Preferences.h>
#include <PubSubClient.h>
#include <WiFi.h>

// ========== CONFIGURAÇÕES DE REDE E SECRETS ==========
const char *ssid = ENV_WIFI_SSID;
const char *password = ENV_WIFI_PASS;
const char *mqtt_server = ENV_MQTT_SERVER;
const int mqtt_port = ENV_MQTT_PORT;
const char *secret_key = ENV_SECRET_KEY;

// Identidade
String station_id = "";
String mqtt_topic = "";
String mac_address = "";

WiFiClient espClient;
PubSubClient client(espClient);
Preferences preferences;

unsigned long lastMsg = 0;
int loopCounter = 0;

void connectWiFi() {
  Serial.print("\nConectando ao Wi-Fi: ");
  Serial.println(ssid);
  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\n[Wi-Fi Conectado!] IP: " + WiFi.localIP().toString());
}

String generateUUID() {
  // Gera UUID versão 4 baseado em Entropia de Hardware (True RNG)
  String uuid = "";
  for (int i = 0; i < 36; i++) {
    if (i == 8 || i == 13 || i == 18 || i == 23) {
      uuid += "-";
    } else if (i == 14) {
      uuid += "4";
    } else if (i == 19) {
      uint8_t r = esp_random() % 4 + 8; // 8, 9, a, ou b
      uuid += String(r, HEX);
    } else {
      uint8_t r = esp_random() % 16;
      uuid += String(r, HEX);
    }
  }
  return uuid;
}

void provisionar_estacao() {
  // Identidade Logica via UUID
  station_id = preferences.getString("station_id", "");

  if (station_id == "") {
    Serial.println("⚠️ Primeiro boot! Sorteando UUID Logico...");
    station_id = generateUUID();
    preferences.putString("station_id", station_id);
    Serial.println("🎉 Identidade (UUID) da estação gravada na ROM: " +
                   station_id);
  } else {
    Serial.println("✅ Estacao ja registrada! UUID logico: " + station_id);
  }

  mqtt_topic = "estacao/" + station_id + "/dados";
}

void reconnectMQTT() {
  while (!client.connected()) {
    Serial.print("Tentando conectar ao broker MQTT...");
    if (client.connect(station_id.c_str())) {
      Serial.println("\n[MQTT CONECTADO COM SUCESSO!]");
    } else {
      Serial.print("Falha, rc=");
      Serial.print(client.state());
      Serial.println(" - Tentando 5s...");
      delay(5000);
    }
  }
}

// Assinatura usando sha256 mbedtls nativo do proprio ESP32
String generateHMAC(String payload) {
  byte hmacResult[32];
  mbedtls_md_context_t ctx;
  mbedtls_md_type_t md_type = MBEDTLS_MD_SHA256;

  mbedtls_md_init(&ctx);
  mbedtls_md_setup(&ctx, mbedtls_md_info_from_type(md_type), 1);
  mbedtls_md_hmac_starts(&ctx, (const unsigned char *)secret_key,
                         strlen(secret_key));
  mbedtls_md_hmac_update(&ctx, (const unsigned char *)payload.c_str(),
                         payload.length());
  mbedtls_md_hmac_finish(&ctx, hmacResult);
  mbedtls_md_free(&ctx);

  String hashStr = "";
  for (int i = 0; i < 32; i++) {
    if (hmacResult[i] < 16)
      hashStr += "0";
    hashStr += String(hmacResult[i], HEX);
  }
  return hashStr;
}

void setup() {
  Serial.begin(115200);
  delay(1000);

  preferences.begin("yacutan", false);
  WiFi.mode(WIFI_STA);

  mac_address = WiFi.macAddress();

  provisionar_estacao();

  Serial.println("======================================");
  Serial.println("📡 NOME DA ESTAÇÃO LOÓGICA: " + station_id);
  Serial.println("======================================");

  connectWiFi();

  client.setServer(mqtt_server, mqtt_port);
  client.setBufferSize(1024);
}

void loop() {
  if (!client.connected()) {
    reconnectMQTT();
  }
  client.loop();

  // Envia payload a cada 10 segundos
  if (millis() - lastMsg > 10000) {
    lastMsg = millis();
    loopCounter++;

    JsonDocument doc;

    // 1. Dados Basicos de Clima
    int temperatura = 24 + random(-1, 2);
    int umidade = 62 + random(-2, 3);
    int luz_pct = 75;
    int pressao = 1015 + random(-1, 2);
    int gas = 0;
    int chuva_mm = 0; // Usando INT para bater limpo com a string no Python

    // Injetando no arquivo JSON
    doc["station_id"] = station_id;
    doc["mac"] = mac_address;
    doc["temperatura"] = temperatura;
    doc["umidade"] = umidade;
    doc["luz_pct"] = luz_pct;
    doc["pressao"] = pressao;
    doc["gas"] = gas;
    doc["chuva_mm"] = chuva_mm;

    // 2. Escaneamento Condicional para economizar Quota do Google
    String wifi_str = "";
    if (loopCounter % 6 == 1) {
      Serial.println("\n🔎 Escaneando redes locais para Triangulacao (Quota "
                     "Saving mode)...");
      int numRotas = WiFi.scanNetworks();
      JsonArray redes_wifi = doc["redes_wifi"].to<JsonArray>();

      if (numRotas > 0) {
        int limite = min(numRotas, 5);
        for (int i = 0; i < limite; ++i) {
          String bssid = WiFi.BSSIDstr(i);
          int rssi = WiFi.RSSI(i);

          JsonObject roteador = redes_wifi.add<JsonObject>();
          roteador["macAddress"] = bssid;
          roteador["signalStrength"] = rssi;

          // 2.1 Anexando BSSID e RSSI dinamicamente na base da Assinatura (Para
          // blindar a localização de falsificações)
          wifi_str += "|" + bssid + "|" + String(rssi);
        }
      }
      WiFi.scanDelete();
    }

    // 3. Autenticacao de Segurança (HMAC-SHA256 Completo)
    uint32_t nonce_val = esp_random(); // Nonce aleatorio gerado pelo RNG do
                                       // ESP32 (Proteção Anti-Replay)
    String nonce = String(nonce_val);
    doc["nonce"] = nonce_val;

    // A string-base agora incorpora a telemetria plena E o array de localizacao
    // temporal
    String textoBaseMqtt = station_id + "|" + nonce + "|" +
                           String(temperatura) + "|" + String(umidade) + "|" +
                           String(luz_pct) + "|" + String(pressao) + "|" +
                           String(gas) + "|" + String(chuva_mm) + wifi_str;

    doc["signature"] = generateHMAC(textoBaseMqtt);

    // 4. Converte o Json Object para a string que viaja na rede
    String jsonPayload;
    serializeJson(doc, jsonPayload);

    Serial.print("=== 📨 [" + String(millis()) + "] MQTT P/ BACKEND ===\n");
    Serial.println(jsonPayload);

    if (client.publish(mqtt_topic.c_str(), jsonPayload.c_str())) {
      Serial.println("[OK] Publicado Payload Seguro (RNG Nonce + Full HMAC)");
    } else {
      Serial.println("[ERRO] MQTT Negou o pacote.");
    }
  }
}
