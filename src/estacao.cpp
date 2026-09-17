#include <Arduino.h>
#include <ArduinoJson.h>

#define MQTT_MAX_PACKET_SIZE 1024
#include "mbedtls/md.h"
#include <PubSubClient.h>
#include <WiFi.h>

#include "env.h"

// ========== CONFIGURAÇÕES DE REDE E SECRETS ==========
const char *ssid = ENV_WIFI_SSID;
const char *password = ENV_WIFI_PASS;
const char *mqtt_server = ENV_MQTT_SERVER;
const int mqtt_port = ENV_MQTT_PORT;

// Chave da API
const char *secret_key = ENV_SECRET_KEY;

// Identidade
String station_id = "";
String mqtt_topic = "";

WiFiClient espClient;
PubSubClient client(espClient);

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

  WiFi.mode(WIFI_STA);

  // Usa Endereço MAC base para forjar o nome do Tópico
  station_id = "esp32-" + String(WiFi.macAddress());
  station_id.replace(":", "-"); // ex: esp32-A1-B2-C3...
  mqtt_topic = "estacao/" + station_id + "/dados";

  Serial.println("======================================");
  Serial.println("📡 NOME DA ESTAÇÃO: " + station_id);
  Serial.println("======================================");

  connectWiFi();

  client.setServer(mqtt_server, mqtt_port);
  client.setBufferSize(1024); // O #define do cabeçalho falha no PlatformIO.
                              // Devemos forçar na memória (RAM) aqui!
}

void loop() {
  if (!client.connected()) {
    reconnectMQTT();
  }
  client.loop();

  if (millis() - lastMsg > 10000) {
    lastMsg = millis();
    loopCounter++;

    JsonDocument doc;
    bool isFirstPing = (loopCounter == 1);

    // 1. Escaneamento Condicional (Garante no Primeiro Ping e a cada 1 min)
    if (loopCounter % 6 == 1) {
      Serial.println("\n🔎 Escaneando redes (Triangulacao)...");
      int numRotas = WiFi.scanNetworks();
      JsonArray redes_wifi = doc["redes_wifi"].to<JsonArray>();

      if (numRotas > 0) {
        int limite = min(numRotas, 5);
        for (int i = 0; i < limite; ++i) {
          JsonObject roteador = redes_wifi.add<JsonObject>();
          roteador["macAddress"] = WiFi.BSSIDstr(i);
          roteador["signalStrength"] = WiFi.RSSI(i);
        }
      }
      WiFi.scanDelete();
    }

    long nonce = millis();
    doc["nonce"] = nonce;
    String textoBaseMqtt;

    // DADOS DE CLIMA SIMULADOS ENVIADOS EM TODOS OS PINGS (Para Casar com o
    // Backend Pydantic)
    int temperatura = 24 + random(-1, 2);
    int umidade = 62 + random(-2, 3);

    doc["temperatura"] = temperatura;
    doc["umidade"] = umidade;
    doc["luz_pct"] = 75;
    doc["pressao"] = 1015 + random(-1, 2);
    doc["gas"] = 0;
    doc["chuva_mm"] = 0.0;

    textoBaseMqtt =
        String(temperatura) + "|" + String(umidade) + "|" + String(nonce);

    doc["signature"] = generateHMAC(textoBaseMqtt);

    String jsonPayload;
    serializeJson(doc, jsonPayload);

    Serial.print("=== 📨 [" + String(millis()) + "] MQTT P/ BACKEND ===\n");
    Serial.println(jsonPayload);

    if (client.publish(mqtt_topic.c_str(), jsonPayload.c_str())) {
      Serial.println("[OK] Publicado Payload Seguro");
    } else {
      Serial.println("[ERRO] MQTT Negou o pacote.");
    }
  }
}
