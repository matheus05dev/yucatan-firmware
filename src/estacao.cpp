#include "env.h"
#include "mbedtls/base64.h"
#include "mbedtls/gcm.h"
#include "mbedtls/md.h"
#include "pinout.h"
#include "pluviometro.h"
#include <Adafruit_BMP280.h>
#include <Arduino.h>
#include <ArduinoJson.h>
#include <DHT.h>
#include <Preferences.h>
#include <PubSubClient.h>
#include <WiFi.h>
#include <Wire.h>
#include <esp_timer.h>
#include <math.h>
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

// Instâncias dos Drivers de Hardware dos Sensores Reais
Adafruit_BMP280 bmp;
DHT dht(PIN_DHT_DATA, DHT22);

// Pluviômetro de Caçamba Basculante (Reed Switch Digital)
// A leitura roda no esp_timer para não perder basculadas enquanto o loop
// está preso no Wi-Fi, no scan ou na reconexão MQTT.
Pluviometro pluviometro;
portMUX_TYPE pluvMux = portMUX_INITIALIZER_UNLOCKED;

uint32_t minutoDesdeBoot() { return esp_timer_get_time() / 60000000LL; }

void amostrarPluviometro(void *) {
  bool nivel = digitalRead(PIN_PLUVIOMETRO_REED);
  uint32_t minuto = minutoDesdeBoot();
  portENTER_CRITICAL(&pluvMux);
  if (pluviometro.amostrar(nivel))
    pluviometro.registrar(minuto);
  portEXIT_CRITICAL(&pluvMux);
}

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
  s.fragmentacao =
      (s.heapLivre > 0)
          ? (100.0f - ((float)s.maiorBloco * 100.0f / (float)s.heapLivre))
          : 0.0f;
  s.stackLivre = uxTaskGetStackHighWaterMark(NULL) * sizeof(StackType_t);
  return s;
}

void imprimirDiagnosticoRAM(const char *contexto = nullptr) {
  RamStats s = obterEstatisticasRAM();

  Serial.println(F("\n┌──────────────────────────── [DIAGNÓSTICO DE RAM] "
                   "────────────────────────────┐"));
  if (contexto) {
    Serial.printf("│ Contexto:           %-56s │\n", contexto);
    Serial.println(F("├──────────────────────────────────────────────────────"
                     "────────────────────────┤"));
  }
  Serial.printf("│ Heap Total:         %7u bytes (%3u KB)                    "
                "                 │\n",
                s.heapTotal, s.heapTotal / 1024);
  Serial.printf("│ Heap Livre Atual:   %7u bytes (%3u KB) [%.1f%% livre]     "
                "                    │\n",
                s.heapLivre, s.heapLivre / 1024,
                ((float)s.heapLivre * 100.0f / (float)s.heapTotal));
  Serial.printf("│ Menor Heap (Pico):  %7u bytes (%3u KB) [Pior momento "
                "desde o boot]         │\n",
                s.minHeapHistorico, s.minHeapHistorico / 1024);
  Serial.printf("│ Maior Bloco Heap:   %7u bytes (%3u KB)                    "
                "                 │\n",
                s.maiorBloco, s.maiorBloco / 1024);
  Serial.printf("│ Fragmentação Heap:  %6.2f %%                              "
                "                     │\n",
                s.fragmentacao);
  Serial.printf("│ Stack Livre (Task): %7u bytes (%3u KB)                    "
                "                 │\n",
                s.stackLivre, s.stackLivre / 1024);
  if (psramFound()) {
    Serial.printf("│ PSRAM Livre:        %7u / %7u bytes                     "
                  "             │\n",
                  ESP.getFreePsram(), ESP.getPsramSize());
  }
  Serial.println(F("└────────────────────────────────────────────────────────"
                   "──────────────────────┘\n"));
}

// ============================================================================
// SUBSISTEMA DE SENSORES FÍSICOS REAIS (SEM MOCK ALEATÓRIO)
// ============================================================================
struct SensorHealth {
  bool bmp280_online;
  uint8_t bmp280_addr;
  bool dht22_online;
  bool ldr_online;
  bool mq135_online;
  bool reed_online;
};

SensorHealth sensorHealth = {false, BMP280_I2C_ADDR, false,
                             false, false,           false};

// Últimas leituras reais válidas (evita envio de NaN sem inventar valores
// aleatórios)
int ultima_temperatura_real = 0;
int ultima_umidade_real = 0;
int ultima_pressao_real = 1013; // Valor neutro padrão nível do mar apenas se
                                // BMP280 estiver desconectado

// Diagnóstico elétrico dos fios SDA (GPIO 21) e SCL (GPIO 22):
// O módulo GY-BMP280 possui resistores de pull-up de 10kΩ para VCC em SDA e SCL.
// Se ativarmos INPUT_PULLDOWN (~45kΩ) no ESP32 e o pino continuar HIGH (~2.7V),
// prova que o fio está conectado ao módulo energizado. Se cair para LOW (0V),
// o fio está desconectado/mau contato ou o BMP280 está sem VCC!
bool g_sda_pullup_externo = false;
bool g_scl_pullup_externo = false;
bool g_i2c_pinos_invertidos = false;

void diagnosticarEletricaI2C() {
  Wire.end();
  pinMode(PIN_I2C_SDA, INPUT_PULLDOWN);
  pinMode(PIN_I2C_SCL, INPUT_PULLDOWN);
  delayMicroseconds(500);
  g_sda_pullup_externo = (digitalRead(PIN_I2C_SDA) == HIGH);
  g_scl_pullup_externo = (digitalRead(PIN_I2C_SCL) == HIGH);

  pinMode(PIN_I2C_SDA, INPUT_PULLUP);
  pinMode(PIN_I2C_SCL, INPUT_PULLUP);
}

// Auxiliar para ler Chip ID I2C no registrador 0xD0 (suporta BMP280 0x58 e
// BME280 0x60)
uint8_t lerChipIdI2C(uint8_t addr) {
  Wire.beginTransmission(addr);
  Wire.write(0xD0);
  if (Wire.endTransmission(false) != 0) {
    // Fallback com STOP normal caso o clone não aceite Repeated Start
    Wire.beginTransmission(addr);
    Wire.write(0xD0);
    if (Wire.endTransmission(true) != 0)
      return 0;
  }
  if (Wire.requestFrom(addr, (uint8_t)1) != 1)
    return 0;
  return Wire.read();
}

bool tentarBarramentoBMP280(int pino_sda, int pino_scl) {
  Wire.end();
  pinMode(pino_sda, INPUT_PULLUP);
  pinMode(pino_scl, INPUT_PULLUP);
  Wire.begin(pino_sda, pino_scl, 100000);
  Wire.setTimeOut(50);

  uint8_t candidatos[2] = {BMP280_I2C_ADDR, BMP280_I2C_ADDR_ALT};
  for (uint8_t addr : candidatos) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      uint8_t chipId = lerChipIdI2C(addr);
      if (chipId == 0)
        chipId = BMP280_CHIPID;
      if (bmp.begin(addr, chipId)) {
        bmp.setSampling(
            Adafruit_BMP280::MODE_NORMAL, Adafruit_BMP280::SAMPLING_X2,
            Adafruit_BMP280::SAMPLING_X16, Adafruit_BMP280::FILTER_X16,
            Adafruit_BMP280::STANDBY_MS_500);
        delay(60); // Aguarda a 1ª conversão ADC interna do BMP280 concluir
        sensorHealth.bmp280_online = true;
        sensorHealth.bmp280_addr = addr;
        return true;
      }
    }
  }
  return false;
}

bool tentarInicializarBMP280() {
  diagnosticarEletricaI2C();

  // 1. Tenta na pinagem oficial (SDA=GPIO 21, SCL=GPIO 22)
  if (tentarBarramentoBMP280(PIN_I2C_SDA, PIN_I2C_SCL)) {
    g_i2c_pinos_invertidos = false;
    return true;
  }

  // 2. Fallback automático caso SDA e SCL tenham sido invertidos na protoboard
  if (tentarBarramentoBMP280(PIN_I2C_SCL, PIN_I2C_SDA)) {
    g_i2c_pinos_invertidos = true;
    return true;
  }

  // Restaura barramento padrão para próximos scans
  Wire.end();
  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL, 100000);
  Wire.setTimeOut(50);
  sensorHealth.bmp280_online = false;
  return false;
}

void inicializar_sensores() {
  Serial.println(F("\n======================================================="
                   "========================="));
  Serial.println(
      F("🌿 [YUCATAN] INICIALIZANDO CAMADA DE SENSORES FÍSICOS REAIS"));
  Serial.println(F("========================================================="
                   "======================="));

  // 1. Barramento I2C (BMP280 - Pressão e Temperatura)
  Serial.printf(
      "[INIT] Barramento I2C: SDA=GPIO %d | SCL=GPIO %d | Freq=100kHz\n",
      PIN_I2C_SDA, PIN_I2C_SCL);

  if (tentarInicializarBMP280()) {
    float p_init_qfe = bmp.readPressure() / 100.0f;
    Serial.printf("  ✓ BMP280 inicializado no endereco I2C 0x%02X%s\n",
                  sensorHealth.bmp280_addr,
                  g_i2c_pinos_invertidos
                      ? " [SDA/SCL INVERTIDOS AUTO-CORRIGIDOS]"
                      : "");
    Serial.printf("     -> Pressao Absoluta (QFE): %.1f hPa (Envio direto ao Backend para calculo de QNH)\n",
                  p_init_qfe);
  } else {
    Serial.printf("  🔎 Teste Eletrico dos Fios I2C (Pull-up 10k da placa BMP280):\n");
    Serial.printf("     -> Fio SDA (GPIO %d): %s\n", PIN_I2C_SDA,
                  g_sda_pullup_externo
                      ? "CONECTADO (3.3V da placa BMP detectado)"
                      : "DESCONECTADO / SEM CONTATO (ou BMP sem VCC 3.3V)");
    Serial.printf("     -> Fio SCL (GPIO %d): %s\n", PIN_I2C_SCL,
                  g_scl_pullup_externo
                      ? "CONECTADO (3.3V da placa BMP detectado)"
                      : "DESCONECTADO / SEM CONTATO (ou BMP sem VCC 3.3V)");
    Serial.println(F("  ⚠️ BMP280 nao respondeu em 0x76 nem em 0x77. "
                     "Escaneando barramento I2C..."));
    int encontrados = 0;
    for (uint8_t addr = 0x08; addr < 0x78; addr++) {
      Wire.beginTransmission(addr);
      if (Wire.endTransmission() == 0) {
        Serial.printf(
            "     -> Dispositivo I2C detectado em 0x%02X (ChipID=0x%02X)\n",
            addr, lerChipIdI2C(addr));
        encontrados++;
      }
    }
    if (encontrados == 0) {
      Serial.println(F("     -> Nenhum dispositivo I2C respondeu (verifique "
                       "fios SDA=GPIO21, SCL=GPIO22, CSB=3V3, VCC=3V3 e GND)."));
    }
  }

  // 2. Barramento 1-Wire Digital (DHT22 - Umidade e Temperatura)
  Serial.printf("[INIT] 1-Wire Digital: DHT22 no GPIO %d\n", PIN_DHT_DATA);
  dht.begin();
  delay(1000); // Aguarda estabilização inicial do DHT22
  float t_init = dht.readTemperature();
  float h_init = dht.readHumidity();
  if (!isnan(t_init) && !isnan(h_init)) {
    sensorHealth.dht22_online = true;
    ultima_temperatura_real = constrain((int)roundf(t_init), -40, 60);
    ultima_umidade_real = constrain((int)roundf(h_init), 0, 100);
    Serial.printf("  ✓ DHT22 lendo dados reais: %.1f °C | %.1f %%\n", t_init,
                  h_init);
  } else {
    sensorHealth.dht22_online = false;
    Serial.println(F("  ⚠️ DHT22 retornou NaN no boot (verifique alimentacao "
                     "3V3, GND e DATA no GPIO 17)"));
  }

  // 3. Conversor ADC 12 bits / Entrada Digital (Módulo LDR 3 pinos D0 e
  // MQ-135 no ADC1 - imune ao Wi-Fi RF)
  analogReadResolution(12);
  analogSetAttenuation(ADC_11db); // Faixa completa de 0 a ~3.3V
  pinMode(PIN_LDR_DO, INPUT);
  pinMode(PIN_MQ135_ANALOG, INPUT);
  sensorHealth.ldr_online = true;
  sensorHealth.mq135_online = true;
  int ldr_boot = analogRead(PIN_LDR_DO);
  int ldr_pct_boot = constrain(100 - ((ldr_boot * 100 + 2047) / 4095), 0, 100);
  int mq_boot = analogRead(PIN_MQ135_ANALOG);
  Serial.printf("[INIT] ADC1 12-bit / Modulo LDR D0 Ativo:\n");
  Serial.printf("  ✓ LDR Modulo 3p (GPIO %d - D0): %s | ADC = %4d / 4095 "
                "(Luz = %3d %%)\n",
                PIN_LDR_DO, (ldr_boot < 2048) ? "LOW (Claro)" : "HIGH (Escuro)",
                ldr_boot, ldr_pct_boot);
  Serial.printf("  ✓ MQ-135 (GPIO %d): ADC bruto = %4d / 4095 (V_GPIO=%.2fV "
                "| V_AO=%.2fV)\n",
                PIN_MQ135_ANALOG, mq_boot, (mq_boot / 4095.0f) * 3.3f,
                (mq_boot / 4095.0f) * 3.3f * MQ135_VOLTAGE_DIVIDER_RATIO);

  // 4. Pluviômetro de Caçamba Basculante (Reed Switch Digital)
  pinMode(PIN_PLUVIOMETRO_REED, INPUT_PULLUP);
  delay(10);
  pluviometro.iniciar(digitalRead(PIN_PLUVIOMETRO_REED));
  esp_timer_create_args_t pluv_args = {};
  pluv_args.callback = &amostrarPluviometro;
  pluv_args.name = "pluviometro";
  esp_timer_handle_t pluv_timer;
  ESP_ERROR_CHECK(esp_timer_create(&pluv_args, &pluv_timer));
  ESP_ERROR_CHECK(esp_timer_start_periodic(pluv_timer, PLUV_AMOSTRA_US));
  sensorHealth.reed_online = true;
  Serial.printf("[INIT] Pluviometro Caçamba Basculante (Reed Switch): GPIO "
                "%d pronto (INPUT_PULLUP | debounce 20 ms)\n",
                PIN_PLUVIOMETRO_REED);
  Serial.printf(
      "  ✓ Calibracao: 1 pulso (basculamento) = %.3f mm de chuva\n",
      CHUVA_MM_POR_PULSO);

  Serial.println(F("========================================================="
                   "=======================\n"));
}

// Leitura real do DHT22 (com fallback térmico no BMP280 caso o DHT22 falhe,
// sem valores aleatórios)
void obter_temperatura_e_umidade(int &temperatura, int &umidade,
                                 float &temp_raw, float &umid_raw) {
  temp_raw = dht.readTemperature();
  umid_raw = dht.readHumidity();

  if (!isnan(temp_raw) && !isnan(umid_raw)) {
    sensorHealth.dht22_online = true;
    ultima_temperatura_real = constrain((int)roundf(temp_raw), -40, 60);
    ultima_umidade_real = constrain((int)roundf(umid_raw), 0, 100);
  } else {
    sensorHealth.dht22_online = false;
    // Se o BMP280 estiver online, aproveita o termômetro real interno do
    // BMP280
    if (sensorHealth.bmp280_online) {
      float bmp_t = bmp.readTemperature();
      if (!isnan(bmp_t) && bmp_t > -40.0f && bmp_t < 85.0f) {
        temp_raw = bmp_t;
        ultima_temperatura_real = constrain((int)roundf(bmp_t), -40, 60);
      }
    }
  }

  temperatura = ultima_temperatura_real;
  umidade = ultima_umidade_real;
}

/**
 * Equação Hipsométrica Internacional (OMM / ICAO):
 * Reduz a pressão barométrica absoluta local (QFE, ex: 942.6 hPa em Sorocaba)
 * para a pressão equivalente ao Nível do Mar (QNH, ex: 1014.1 hPa dos satélites/METAR),
 * compensando a altitude local (h = 625m) e a temperatura real do ar (T em °C).
 *
 * Fórmula: P_QNH = P_QFE * (1 - (0.0065 * h) / (T + 0.0065 * h + 273.15)) ^ (-5.257)
 */
float calcularPressaoNivelDoMarQNH(float pressao_qfe_hpa, float temp_c,
                                   float altitude_m = ALTITUDE_LOCAL_METROS) {
  if (isnan(temp_c) || temp_c < -40.0f || temp_c > 60.0f) {
    temp_c = 25.0f; // Fallback térmico padrão caso termômetro ainda não tenha lido
  }
  float gradiente = 0.0065f * altitude_m;
  float base = 1.0f - (gradiente / (temp_c + gradiente + 273.15f));
  return pressao_qfe_hpa * powf(base, -5.257f);
}

/**
 * Fórmula Barométrica Internacional Inversa:
 * Estima a altitude física (metros acima do nível do mar) a partir da pressão
 * absoluta local (QFE) comparada à pressão ao nível do mar (QNH).
 */
float calcularAltitudeBarometrica(float pressao_qfe_hpa,
                                  float pressao_qnh_ref_hpa = PRESSAO_NIVEL_MAR_PADRAO) {
  if (pressao_qfe_hpa <= 0.0f || pressao_qnh_ref_hpa <= 0.0f)
    return 0.0f;
  return 44330.0f * (1.0f - powf(pressao_qfe_hpa / pressao_qnh_ref_hpa, 0.1903f));
}

// Leitura real da pressão barométrica via BMP280 (I2C)
// Envia diretamente a Pressão Absoluta Local da Bancada (QFE em hPa).
// A redução ao Nível do Mar (QNH) é calculada exclusivamente no Backend (FastAPI),
// garantindo precisão com a altitude dinâmica resolvida por geolocalização.
int obter_pressao_barometrica(float &pressao_qfe_raw_out) {
  if (!sensorHealth.bmp280_online) {
    tentarInicializarBMP280(); // Tenta reconectar caso o cabo tenha sido
                               // ajustado com o ESP ligado
  }

  if (sensorHealth.bmp280_online) {
    float p_pa = bmp.readPressure();
    if (!isnan(p_pa) && p_pa > 30000.0f && p_pa < 120000.0f) {
      pressao_qfe_raw_out = p_pa / 100.0f; // Pressão local real na bancada (QFE ex: 942.6 hPa)

      // Envia a pressão absoluta local (QFE) para o backend
      ultima_pressao_real = constrain((int)roundf(pressao_qfe_raw_out), 300, 1200);
      return ultima_pressao_real;
    } else {
      sensorHealth.bmp280_online = false;
    }
  }

  pressao_qfe_raw_out = (float)ultima_pressao_real;
  return ultima_pressao_real;
}

// Leitura real do Módulo LDR de 3 pinos (VCC, GND, DO/D0) no GPIO 34
// No comparador LM393 do módulo, a lógica é Active-Low:
// - Claro (luz acima do limiar do trimpot): D0 = LOW (~0V, ADC ~ 0)   -> 100%
// - Escuro (sombra/noite):                  D0 = HIGH (~3.3V, ADC ~ 4095) ->
// 0%
int obter_luminosidade_pct(int &raw_adc_out) {
  raw_adc_out = analogRead(PIN_LDR_DO);
  int pct = 100 - ((raw_adc_out * 100 + 2047) / 4095);
  return constrain(pct, 0, 100);
}

/**
 * Lê a tensão analógica no ADC1 (GPIO 35), calcula a resistência do sensor
 * (Rs) e aplica a curva característica de transferência para converter em PPM
 * real.
 */
int obter_qualidade_ar_gas(int &raw_adc_out, float &tensao_ao_out) {
  raw_adc_out = analogRead(PIN_MQ135_ANALOG);

  // Converte a leitura do ADC (0..4095) para a tensão lida no pino do ESP32
  // (0..3.3V)
  float tensao_gpio = ((float)raw_adc_out / 4095.0f) * 3.3f;

  // Reconstrói a tensão analógica real de saída do módulo MQ-135
  // (considerando o divisor de tensão para 5V)
  tensao_ao_out = tensao_gpio * MQ135_VOLTAGE_DIVIDER_RATIO;

  // Proteção contra divisão por zero ou saturação do sensor (range útil: 0.1V
  // a 4.9V)
  float tensao_clamped = constrain(tensao_ao_out, 0.1f, 4.9f);

  // 1. Calcula a resistência instantânea do sensor (Rs) pela lei de Ohm no
  // divisor
  //    Rs = RL * (Vcc - Vout) / Vout
  float rs = MQ135_RLOAD * ((5.0f - tensao_clamped) / tensao_clamped);

  // 2. Calcula a razão Rs / R0
  float ratio = rs / MQ135_R0_CLEAN_AIR;
  if (ratio <= 0.0001f)
    ratio = 0.0001f;

  // 3. Aplica a equação da curva exponencial: PPM = A * (Rs / R0) ^ B
  float ppm = MQ135_PARA * pow(ratio, MQ135_PARB);

  // 4. Limita entre 400 ppm (ar exterior mais puro do planeta) e 10.000 ppm
  // (fumaça densa)
  int ppm_final = constrain((int)round(ppm), 400, 10000);

  return ppm_final;
}

// Leitura real do Pluviômetro de Caçamba Basculante (Reed Switch)
// Chuva acumulada nos últimos 60 minutos, a mesma janela do "rain.1h" que o
// simulador envia e que os limiares de alerta da API assumem.
float obter_chuva_ultima_hora_mm(uint32_t &pulsos_total_out,
                                 bool &reed_aberto_out) {
  uint32_t minuto = minutoDesdeBoot();
  portENTER_CRITICAL(&pluvMux);
  uint32_t pulsos_hora = pluviometro.pulsosUltimaHora(minuto);
  pulsos_total_out = pluviometro.total();
  reed_aberto_out = pluviometro.nivel();
  portEXIT_CRITICAL(&pluvMux);
  return constrain(pulsos_hora * CHUVA_MM_POR_PULSO, 0.0f, 500.0f);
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

  inicializar_sensores();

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
    static int ultimo_dia_chuva = -1;
    if (getLocalTime(&timeinfo)) {
      strftime(timeStr, sizeof(timeStr), "%H:%M:%S", &timeinfo);
      if (ultimo_dia_chuva == -1) {
        ultimo_dia_chuva = timeinfo.tm_yday;
      } else if (timeinfo.tm_yday != ultimo_dia_chuva) {
        noInterrupts();
        pulsos_chuva_reed = 0;
        interrupts();
        ultimo_dia_chuva = timeinfo.tm_yday;
        Serial.println(
            "🌅 [PLUVIOMETRO] Meia-noite (00:00 NTP) -> Acumulado diario zerado!");
      }
    }

    // 1. Aquisição Direta dos Sensores Físicos Reais
    int temperatura = 0, umidade = 0;
    float temp_raw = NAN, umid_raw = NAN;
    obter_temperatura_e_umidade(temperatura, umidade, temp_raw, umid_raw);

    int ldr_raw = 0;
    int luz_pct = obter_luminosidade_pct(ldr_raw);

    float pressao_qfe_raw = 0.0f;
    int pressao = obter_pressao_barometrica(pressao_qfe_raw);

    int mq_raw = 0;
    float mq_volts = 0.0f;
    int gas = obter_qualidade_ar_gas(mq_raw, mq_volts);

    uint32_t pulsos_chuva = 0;
    bool reed_aberto = true;
    char chuva_mm[16]; // texto idêntico no JSON e na assinatura HMAC
    formatarMm(obter_chuva_ultima_hora_mm(pulsos_chuva, reed_aberto), chuva_mm,
               sizeof(chuva_mm));

    char statusDht[44];
    if (sensorHealth.dht22_online) {
      snprintf(statusDht, sizeof(statusDht), "DHT22 Real (%.1fC / %.1f%%)",
               temp_raw, umid_raw);
    } else if (sensorHealth.bmp280_online && !isnan(temp_raw)) {
      snprintf(statusDht, sizeof(statusDht),
               "DHT22 Offline -> Temp via BMP280");
    } else {
      snprintf(statusDht, sizeof(statusDht),
               "DHT22 Offline (Verifique GPIO %d)", PIN_DHT_DATA);
    }

    char statusBmp[44];
    if (sensorHealth.bmp280_online) {
      snprintf(statusBmp, sizeof(statusBmp),
               "QFE Bancada: %.1fhPa (0x%02X)", pressao_qfe_raw,
               sensorHealth.bmp280_addr);
    } else {
      snprintf(statusBmp, sizeof(statusBmp),
               "Offline [SDA21:%s SCL22:%s]",
               g_sda_pullup_externo ? "3V3" : "0V!",
               g_scl_pullup_externo ? "3V3" : "0V!");
    }

    char statusLdr[44];
    snprintf(statusLdr, sizeof(statusLdr), "LDR D0 GPIO %02d (%s | ADC=%4d)",
             PIN_LDR_DO, (ldr_raw < 2048) ? "LOW=Claro" : "HIGH=Escuro",
             ldr_raw);

    char statusMq[44];
    snprintf(statusMq, sizeof(statusMq), "MQ-135 GPIO %02d (ADC=%4d | %.2fV)",
             PIN_MQ135_ANALOG, mq_raw, mq_volts);

    char statusChuva[44];
    snprintf(statusChuva, sizeof(statusChuva),
             "Reed GPIO %02d (P=%u | %s)", PIN_PLUVIOMETRO_REED,
             (unsigned)pulsos_chuva, reed_aberto ? "aberto" : "fechado");

    Serial.println(F("┌──────────────────────── [TELEMETRIA METEOROLÓGICA] "
                     "────────────────────────┐"));
    Serial.printf("│ Horario (NTP):      %-54s │\n", timeStr);
    Serial.printf("│ Temperatura:        %4d °C   [%-42s] │\n", temperatura,
                  statusDht);
    Serial.printf("│ Umidade Relativa:   %4d %%    [%-42s] │\n", umidade,
                  statusDht);
    Serial.printf("│ Luminosidade:       %4d %%    [%-42s] │\n", luz_pct,
                  statusLdr);
    Serial.printf("│ Pressão Local (QFE):%4d hPa  [%-42s] │\n", pressao,
                  statusBmp);
    Serial.printf("│ Redução QNH:        (Backend)[%-42s] │\n",
                  "Delegado à Nuvem via Altitude Real");
    Serial.printf("│ Qualidade do Ar:    %4d ppm  [%-42s] │\n", gas, statusMq);
    Serial.printf("│ Chuva (60 min):    %5s mm   [%-42s] │\n", chuva_mm,
                  statusChuva);
    Serial.println(F("└────────────────────────────────────────────────────"
                     "────────────────────────┘"));

    // Injetando no arquivo JSON
    doc["station_id"] = station_id;
    doc["mac"] = mac_address;
    doc["temperatura"] = temperatura;
    doc["umidade"] = umidade;
    doc["luz_pct"] = luz_pct;
    doc["pressao"] = pressao;
    doc["gas"] = gas;
    doc["chuva_mm"] = serialized(String(chuva_mm));

    // 2. Escaneamento Condicional e Criptografia AES-GCM
    if (loopCounter == 1) {
      imprimirDiagnosticoRAM("Antes do Scan Wi-Fi");
      Serial.println(
          "\n🔎 Escaneando redes locais para Triangulacao Segura...");
      // scanNetworks(async=false, show_hidden=true, passive=false,
      // max_ms_per_chan=300)
      // - show_hidden=true: captura APs corporativos com SSID oculto
      // (comuns em campi como UNIP)
      // - max_ms_per_chan=300ms: dwell time estendido garantindo 2 a 3
      // janelas de beacon (TBTT 102.4ms)
      int numRotas = WiFi.scanNetworks(false, true, false, 300);

      if (numRotas > 0) {
        Serial.printf("\n📡 [RAW SCAN] Total de redes detectadas antes da "
                      "deduplicacao: %d\n",
                      numRotas);
        Serial.println("---------------------------------------------------"
                       "-------------------");
        for (int i = 0; i < numRotas; i++) {
          Serial.printf(
              "  [%02d] BSSID: %s | RSSI: %4d dBm | Ch: %2d | SSID: %s\n",
              i + 1, WiFi.BSSIDstr(i).c_str(), WiFi.RSSI(i), WiFi.channel(i),
              WiFi.SSID(i).c_str());
        }
        Serial.println("---------------------------------------------------"
                       "-------------------\n");

        JsonDocument doc_loc;
        doc_loc["station_id"] = station_id;

        JsonArray redes_wifi = doc_loc["redes_wifi"].to<JsonArray>();

        uint8_t macs_salvos[64][6];
        int32_t rssi_salvos[64];
        int aps_count = 0;

        for (int i = 0; i < numRotas; ++i) {
          if (aps_count >= 64)
            break; // Trava de complexidade: atinge capacidade maxima sem
                   // desperdicio de CPU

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
            // Primeiro octeto ignora o bit U/L (0x02) com a mascara 0xFD;
            // octetos 1 a 5 batem estritamente
            bool regra_enterprise =
                ((m1[0] & 0xFD) == (m2[0] & 0xFD) && m1[1] == m2[1] &&
                 m1[2] == m2[2] && m1[3] == m2[3] && m1[4] == m2[4] &&
                 m1[5] == m2[5]);

            if (regra_residencial || regra_enterprise) {
              is_clone_virtual = true;
              Serial.printf(
                  "  ⚠️ Clone Filtrado: %s (\"%s\", %d dBm) colidiu via "
                  "[%s] com %02X:%02X:%02X:%02X:%02X:%02X (%d dBm)\n",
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

        Serial.printf(
            "\n📊 Deduplicacao concluida: %d redes unicas mantidas (de %d "
            "brutas, %d descartadas como clones virtuais)\n\n",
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

        // Heap Sort: Extrai de trás pra frente garantindo ordem do Mais
        // Forte pro Mais Fraco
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

          Serial.printf("  #%02d | MAC: %s | RSSI: %4d dBm\n", k + 1, macStr,
                        heap_rssi[k]);
        }
        Serial.println("----------------------------------------------");

        Serial.print("✅ Redes unicas enviadas no payload (Top 10 via "
                     "Min-Heap O(N log K)): ");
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

    // 5. Telemetria e Monitoramento de Memória RAM (Heap, Pico e
    // Fragmentação)
    Serial.printf("🧠 [RAM] Heap Livre: %7u B (~%3u KB) | Mín Histórico: "
                  "%7u B | Maior Bloco: %7u B\n\n",
                  ESP.getFreeHeap(), ESP.getFreeHeap() / 1024,
                  ESP.getMinFreeHeap(), ESP.getMaxAllocHeap());

    // A cada 30 ciclos (~5 minutos), exibe a tabela completa de saúde da
    // memória
    if (loopCounter % 30 == 0) {
      imprimirDiagnosticoRAM("Checkup Periódico (Loop)");
    }
  }
}
