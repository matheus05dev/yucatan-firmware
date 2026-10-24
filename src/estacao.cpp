#include "env.h"
#include "mbedtls/base64.h"
#include "mbedtls/gcm.h"
#include "mbedtls/md.h"
#include <Arduino.h>
#include <ArduinoJson.h>
#include <Preferences.h>
#include <PubSubClient.h>
#include <WiFi.h>
#include <time.h>

// ========== CONFIGURAÇÕES DE REDE E SECRETS ==========
const char *ssid = ENV_WIFI_SSID;
const char *password = ENV_WIFI_PASS;
const char *mqtt_server = ENV_MQTT_SERVER;
const int mqtt_port = ENV_MQTT_PORT;
const char *secret_key = ENV_SECRET_KEY;

// Identidade
String station_id = "";
String mqtt_topic = "";
String mqtt_topic_loc = "";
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

  configTime(0, 0, "pool.ntp.org",
             "time.nist.gov"); // UTC para o Nonce
  setenv("TZ", "BRT3", 1);
  tzset();
  Serial.print("Sincronizando relogio via NTP");
  time_t now = time(nullptr);
  while (now < 24 * 3600) {
    Serial.print(".");
    delay(500);
    now = time(nullptr);
  }
  Serial.println("\n[Relogio Sincronizado!]");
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
  mqtt_topic_loc = "estacao/" + station_id + "/localizacao";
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

// Assinatura usando sha256 mbedtls nativo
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

// Criptografia e conversao em Base64
String encodeBase64(unsigned char *data, size_t length) {
  size_t olen = 0;
  mbedtls_base64_encode(NULL, 0, &olen, data, length);
  unsigned char *buf = new unsigned char[olen];
  mbedtls_base64_encode(buf, olen, &olen, data, length);
  String out = String((char *)buf);
  delete[] buf;
  return out;
}

void encryptAESGCM(String payload, String &out_iv, String &out_tag,
                   String &out_cipher) {
  // 1. Gera uma chave EXATA de 32 bytes (256 bits) usando SHA-256 em cima do
  // seu Token
  byte aesKey[32];
  mbedtls_md_context_t md_ctx;
  mbedtls_md_init(&md_ctx);
  mbedtls_md_setup(&md_ctx, mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), 0);
  mbedtls_md_starts(&md_ctx);
  mbedtls_md_update(&md_ctx, (const unsigned char *)secret_key,
                    strlen(secret_key));
  mbedtls_md_finish(&md_ctx, aesKey);
  mbedtls_md_free(&md_ctx);

  mbedtls_gcm_context ctx;
  mbedtls_gcm_init(&ctx);
  // Usa a chave de 32-bytes perfeita gravada no aesKey pra iniciar o AES-256
  mbedtls_gcm_setkey(&ctx, MBEDTLS_CIPHER_ID_AES, aesKey, 256);

  // Gera IV randomico (Nonce) de 12 bytes
  unsigned char iv[12];
  for (int i = 0; i < 12; i++) {
    iv[i] = esp_random() % 256;
  }

  const unsigned char *input = (const unsigned char *)payload.c_str();
  size_t length = payload.length();
  unsigned char *ciphertext = new unsigned char[length];
  unsigned char tag[16];

  mbedtls_gcm_crypt_and_tag(&ctx, MBEDTLS_GCM_ENCRYPT, length, iv, 12, NULL,
                            0, // sem additional data
                            input, ciphertext, 16, tag);

  out_iv = encodeBase64(iv, 12);
  out_tag = encodeBase64(tag, 16);
  out_cipher = encodeBase64(ciphertext, length);

  delete[] ciphertext;
  mbedtls_gcm_free(&ctx);
}

// Estrutura e funções de diagnóstico e medição de memória RAM
struct RamStats {
  uint32_t heapTotal;
  uint32_t heapLivre;
  uint32_t minHeapHistorico;
  uint32_t maiorBloco;
  float fragmentacao;
  uint32_t stackLivre;
};

RamStats obterEstatisticasRAM() {
  RamStats s;
  s.heapTotal = ESP.getHeapSize();
  s.heapLivre = ESP.getFreeHeap();
  s.minHeapHistorico = ESP.getMinFreeHeap();
  s.maiorBloco = ESP.getMaxAllocHeap();
  s.fragmentacao = (s.heapLivre > 0)
                       ? (100.0f - ((float)s.maiorBloco * 100.0f / (float)s.heapLivre))
                       : 0.0f;
  s.stackLivre = uxTaskGetStackHighWaterMark(NULL) * sizeof(StackType_t);
  return s;
}

void imprimirDiagnosticoRAM(const char *contexto = nullptr) {
  RamStats s = obterEstatisticasRAM();

  Serial.println(F("\n┌──────────────────────────── [DIAGNÓSTICO DE RAM] ────────────────────────────┐"));
  if (contexto) {
    Serial.printf("│ Contexto:           %-56s │\n", contexto);
    Serial.println(F("├──────────────────────────────────────────────────────────────────────────────┤"));
  }
  Serial.printf("│ Heap Total:         %7u bytes (%3u KB)                                     │\n",
                s.heapTotal, s.heapTotal / 1024);
  Serial.printf("│ Heap Livre Atual:   %7u bytes (%3u KB) [%.1f%% livre]                         │\n",
                s.heapLivre, s.heapLivre / 1024, ((float)s.heapLivre * 100.0f / (float)s.heapTotal));
  Serial.printf("│ Menor Heap (Pico):  %7u bytes (%3u KB) [Pior momento desde o boot]         │\n",
                s.minHeapHistorico, s.minHeapHistorico / 1024);
  Serial.printf("│ Maior Bloco Heap:   %7u bytes (%3u KB)                                     │\n",
                s.maiorBloco, s.maiorBloco / 1024);
  Serial.printf("│ Fragmentação Heap:  %6.2f %%                                                   │\n",
                s.fragmentacao);
  Serial.printf("│ Stack Livre (Task): %7u bytes (%3u KB)                                     │\n",
                s.stackLivre, s.stackLivre / 1024);
  if (psramFound()) {
    Serial.printf("│ PSRAM Livre:        %7u / %7u bytes                                  │\n",
                  ESP.getFreePsram(), ESP.getPsramSize());
  }
  Serial.println(F("└──────────────────────────────────────────────────────────────────────────────┘\n"));
}

void setup() {
  Serial.begin(115200);
  delay(1000);

  preferences.begin("yacutan", false);
  WiFi.mode(WIFI_STA);

  mac_address = WiFi.macAddress();

  provisionar_estacao();

  Serial.println("======================================");
  Serial.println("📡 NOME DA ESTAÇÃO LÓGICA: " + station_id);
  Serial.println("======================================");

  connectWiFi();

  client.setServer(mqtt_server, mqtt_port);
  client.setBufferSize(4096);

  imprimirDiagnosticoRAM("Pós-Setup e Inicialização");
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

    char timeStr[20] = "00:00:00";
    struct tm timeinfo;
    if (getLocalTime(&timeinfo)) {
      strftime(timeStr, sizeof(timeStr), "%H:%M:%S", &timeinfo);
    }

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

    // 2. Escaneamento Condicional e Criptografia AES-GCM
    if (loopCounter == 1) {
      imprimirDiagnosticoRAM("Antes do Scan Wi-Fi");
      Serial.println(
          "\n🔎 Escaneando redes locais para Triangulacao Segura...");
      // scanNetworks(async=false, show_hidden=true, passive=false, max_ms_per_chan=300)
      // - show_hidden=true: captura APs corporativos com SSID oculto (comuns em campi como UNIP)
      // - max_ms_per_chan=300ms: dwell time estendido garantindo 2 a 3 janelas de beacon (TBTT 102.4ms)
      int numRotas = WiFi.scanNetworks(false, true, false, 300);

      if (numRotas > 0) {
        Serial.printf("\n📡 [RAW SCAN] Total de redes detectadas antes da deduplicacao: %d\n", numRotas);
        Serial.println("----------------------------------------------------------------------");
        for (int i = 0; i < numRotas; i++) {
          Serial.printf("  [%02d] BSSID: %s | RSSI: %4d dBm | Ch: %2d | SSID: %s\n",
                        i + 1, WiFi.BSSIDstr(i).c_str(), WiFi.RSSI(i), WiFi.channel(i), WiFi.SSID(i).c_str());
        }
        Serial.println("----------------------------------------------------------------------\n");

        JsonDocument doc_loc;
        doc_loc["station_id"] = station_id;

        JsonArray redes_wifi = doc_loc["redes_wifi"].to<JsonArray>();

        uint8_t macs_salvos[64][6];
        int32_t rssi_salvos[64];
        int aps_count = 0;

        for (int i = 0; i < numRotas; ++i) {
          if (aps_count >= 64) break; // Trava de complexidade: atinge capacidade maxima sem desperdicio de CPU

          uint8_t *m1 = WiFi.BSSID(i);
          int32_t rssi_atual = WiFi.RSSI(i);

          bool is_clone_virtual = false;
          for (int j = 0; j < aps_count; j++) {
            uint8_t *m2 = macs_salvos[j];

            // Regra A: ISP/Residencial Comum (5 primeiros octetos batem)
            bool regra_residencial =
                (m1[0] == m2[0] && m1[1] == m2[1] && m1[2] == m2[2] &&
                 m1[3] == m2[3] && m1[4] == m2[4]);

            // Regra B: Enterprise APs (Cisco/Aruba)
            // Primeiro octeto ignora o bit U/L (0x02) com a mascara 0xFD; octetos 1 a 5 batem estritamente
            bool regra_enterprise =
                ((m1[0] & 0xFD) == (m2[0] & 0xFD) && m1[1] == m2[1] &&
                 m1[2] == m2[2] && m1[3] == m2[3] && m1[4] == m2[4] &&
                 m1[5] == m2[5]);

            if (regra_residencial || regra_enterprise) {
              is_clone_virtual = true;
              Serial.printf("  ⚠️ Clone Filtrado: %s (\"%s\", %d dBm) colidiu via [%s] com %02X:%02X:%02X:%02X:%02X:%02X (%d dBm)\n",
                            WiFi.BSSIDstr(i).c_str(), WiFi.SSID(i).c_str(), rssi_atual,
                            regra_residencial ? "Regra Residencial" : "Regra Enterprise",
                            m2[0], m2[1], m2[2], m2[3], m2[4], m2[5], rssi_salvos[j]);
              // Se o sinal atual for mais forte, atualiza
              if (rssi_atual > rssi_salvos[j]) {
                memcpy(macs_salvos[j], m1, 6);
                rssi_salvos[j] = rssi_atual;
              }
              break;
            }
          }

          if (!is_clone_virtual && aps_count < 64) {
            memcpy(macs_salvos[aps_count], m1, 6);
            rssi_salvos[aps_count] = rssi_atual;
            aps_count++;
          }
        }

        Serial.printf("\n📊 Deduplicacao concluida: %d redes unicas mantidas (de %d brutas, %d descartadas como clones virtuais)\n\n",
                      aps_count, numRotas, numRotas - aps_count);

        // Extração dos Top 10 utilizando Min-Heap fixa na Stack O(N log K)
        int top_n = (aps_count < 10) ? aps_count : 10;
        int32_t heap_rssi[10];
        uint8_t heap_macs[10][6];

        for (int i = 0; i < top_n; i++) {
          heap_rssi[i] = rssi_salvos[i];
          memcpy(heap_macs[i], macs_salvos[i], 6);
        }

        auto heapify = [&](int n, int i) {
          while (true) {
            int menor = i;
            int esq = 2 * i + 1;
            int dir = 2 * i + 2;

            if (esq < n && heap_rssi[esq] < heap_rssi[menor])
              menor = esq;
            if (dir < n && heap_rssi[dir] < heap_rssi[menor])
              menor = dir;

            if (menor == i)
              break;

            int32_t temp_r = heap_rssi[i];
            heap_rssi[i] = heap_rssi[menor];
            heap_rssi[menor] = temp_r;

            uint8_t temp_m[6];
            memcpy(temp_m, heap_macs[i], 6);
            memcpy(heap_macs[i], heap_macs[menor], 6);
            memcpy(heap_macs[menor], temp_m, 6);

            i = menor;
          }
        };

        // Constrói o Min-Heap inicial (Build-Heap O(K))
        for (int i = top_n / 2 - 1; i >= 0; i--) {
          heapify(top_n, i);
        }

        // Seleciona os Top K processando o restante do array O((N-K) log K)
        for (int i = top_n; i < aps_count; i++) {
          if (rssi_salvos[i] >
              heap_rssi[0]) { // Compara com o pior dos melhores (raiz)
            heap_rssi[0] = rssi_salvos[i];
            memcpy(heap_macs[0], macs_salvos[i], 6);
            heapify(top_n, 0); // Afunda a nova raiz
          }
        }

        // Heap Sort: Extrai de trás pra frente garantindo ordem do Mais Forte
        // pro Mais Fraco
        for (int i = top_n - 1; i >= 0; i--) {
          int32_t temp_r = heap_rssi[0];
          heap_rssi[0] = heap_rssi[i];
          heap_rssi[i] = temp_r;

          uint8_t temp_m[6];
          memcpy(temp_m, heap_macs[0], 6);
          memcpy(heap_macs[0], heap_macs[i], 6);
          memcpy(heap_macs[i], temp_m, 6);

          heapify(i, 0);
        }

        Serial.println("--- [TOP 10 SELECIONADO P/ GEOLOCALIZACAO] ---");
        for (int k = 0; k < top_n; k++) {
          char macStr[18];
          snprintf(macStr, sizeof(macStr), "%02X:%02X:%02X:%02X:%02X:%02X",
                   heap_macs[k][0], heap_macs[k][1], heap_macs[k][2],
                   heap_macs[k][3], heap_macs[k][4], heap_macs[k][5]);

          JsonObject roteador = redes_wifi.add<JsonObject>();
          roteador["macAddress"] = String(macStr);
          roteador["signalStrength"] = heap_rssi[k];

          Serial.printf("  #%02d | MAC: %s | RSSI: %4d dBm\n", k + 1, macStr, heap_rssi[k]);
        }
        Serial.println("----------------------------------------------");

        Serial.print(
            "✅ Redes unicas enviadas no payload (Top 10 via Min-Heap O(N log K)): ");
        Serial.println(top_n);

        String plainLoc;
        serializeJson(doc_loc, plainLoc);

        String b64_iv, b64_tag, b64_cipher;
        encryptAESGCM(plainLoc, b64_iv, b64_tag, b64_cipher);

        JsonDocument doc_out;
        doc_out["station_id"] = station_id;
        doc_out["iv"] = b64_iv;
        doc_out["tag"] = b64_tag;
        doc_out["ciphertext"] = b64_cipher;

        String jsonPayloadLoc;
        serializeJson(doc_out, jsonPayloadLoc);

        Serial.print("=== 📨 [" + String(timeStr) +
                     "] MQTT P/ BACKEND (LOCALIZACAO AES-GCM) ===\n");
        Serial.println(jsonPayloadLoc);

        if (client.publish(mqtt_topic_loc.c_str(), jsonPayloadLoc.c_str())) {
          Serial.println("[OK] Publicado Payload Blindado de Geolocalizacao");
        } else {
          Serial.println("[ERRO] MQTT Negou o pacote de geolocalizacao.");
        }
      }
      WiFi.scanDelete();
      imprimirDiagnosticoRAM("Pós-Scan Wi-Fi e Criptografia AES");
    }

    // 3. Autenticacao de Segurança (HMAC-SHA256 Completo para Telemetria)
    struct timeval tv;
    gettimeofday(&tv, NULL);
    long long nonce_val =
        (long long)tv.tv_sec * 1000LL + (long long)tv.tv_usec / 1000LL;
    char nonce_buf[32];
    sprintf(nonce_buf, "%lld", nonce_val);
    String nonce = String(nonce_buf);
    doc["nonce"] = nonce_val;

    // A string-base pura do clima (agora desvinculada do Wi-Fi)
    String textoBaseMqtt = station_id + "|" + nonce + "|" +
                           String(temperatura) + "|" + String(umidade) + "|" +
                           String(luz_pct) + "|" + String(pressao) + "|" +
                           String(gas) + "|" + String(chuva_mm);

    doc["signature"] = generateHMAC(textoBaseMqtt);

    // 4. Converte o Json Object para a string que viaja na rede
    String jsonPayload;
    serializeJson(doc, jsonPayload);

    Serial.print("=== 📨 [" + String(timeStr) + "] MQTT P/ BACKEND ===\n");
    Serial.println(jsonPayload);

    if (client.publish(mqtt_topic.c_str(), jsonPayload.c_str())) {
      Serial.println("[OK] Publicado Payload Seguro (RNG Nonce + Full HMAC)");
    } else {
      Serial.println("[ERRO] MQTT Negou o pacote.");
    }

    // 5. Telemetria e Monitoramento de Memória RAM (Heap, Pico e Fragmentação)
    Serial.printf("🧠 [RAM] Heap Livre: %7u B (~%3u KB) | Mín Histórico: %7u B | Maior Bloco: %7u B\n\n",
                  ESP.getFreeHeap(), ESP.getFreeHeap() / 1024,
                  ESP.getMinFreeHeap(), ESP.getMaxAllocHeap());

    // A cada 30 ciclos (~5 minutos), exibe a tabela completa de saúde da memória
    if (loopCounter % 30 == 0) {
      imprimirDiagnosticoRAM("Checkup Periódico (Loop)");
    }
  }
}
