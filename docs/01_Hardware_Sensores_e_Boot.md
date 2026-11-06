# 01 — Arquitetura de Hardware, Sensores, Identidade True RNG & Boot NTP

Este documento detalha o funcionamento de inicialização do microcontrolador **ESP32** em [`src/estacao.cpp`](file:///C:/Users/Usuario/Documents/Projetos/yucatan-firmware/src/estacao.cpp), cobrindo o provisionamento autônomo de identidade na memória Flash (**NVS**), a geração de entropia física via rádio (**True RNG**), a sincronização de relógio atômico (**NTP**) e o contrato das grandezas sensoriadas.

---

## 🎲 1. Identidade Autônoma `UUIDv4` via Entropia Física de Rádio (`esp_random`)

Dispositivos IoT distribuídos em campo não devem depender de IDs sequenciais gravados manualmente no código-fonte (o que causaria colisão de tópicos MQTT ao gravar o mesmo firmware em duas placas).

A função [`generateUUID()`](file:///C:/Users/Usuario/Documents/Projetos/yucatan-firmware/src/estacao.cpp#L56-L73) gera um identificador universalmente único em conformidade estrita com a **RFC 4122 (Versão 4)** usando o gerador de números verdadeiramente aleatórios por hardware (**TRNG**) do ESP32:

```cpp
String generateUUID() {
  String uuid = "";
  for (int i = 0; i < 36; i++) {
    if (i == 8 || i == 13 || i == 18 || i == 23) {
      uuid += "-";
    } else if (i == 14) {
      uuid += "4"; // Nibble fixo da Versão 4 (RFC 4122)
    } else if (i == 19) {
      uint8_t r = esp_random() % 4 + 8; // Variante RFC 4122: bits 10xx (8, 9, a, ou b)
      uuid += String(r, HEX);
    } else {
      uint8_t r = esp_random() % 16;
      uuid += String(r, HEX);
    }
  }
  return uuid;
}
```

### Por que `esp_random()` é um True RNG (TRNG)?
Enquanto a função `rand()` padrão do C utiliza um gerador pseudoaleatório linear congruente (que produziria exatamente o mesmo UUID no primeiro boot de todas as placas), o registrador `esp_random()` do ESP32 coleta **ruído térmico de alta frequência do subsistema de RF (Wi-Fi / Bluetooth) e do conversor SAR ADC interno**. Quando o rádio Wi-Fi está habilitado (`WiFi.mode(WIFI_STA)`), o hardware alimenta 32 bits de entropia física real por ciclo.

---

## 💾 2. Persistência Não-Volátil na Flash (`NVS / Preferences`)

Para que a estação mantenha a mesma identidade após quedas de energia ou reinicializações, a função [`provisionar_estacao()`](file:///C:/Users/Usuario/Documents/Projetos/yucatan-firmware/src/estacao.cpp#L75-L91) utiliza a partição **NVS (*Non-Volatile Storage*)** da memória Flash SPI através da biblioteca `Preferences.h`:

1. Abre o namespace `"yacutan"` em modo leitura/escrita (`preferences.begin("yacutan", false)`).
2. Tenta ler a chave `"station_id"`.
3. **Se vazia (1º Boot de Fábrica)**: Invoca `generateUUID()`, grava na Flash com `preferences.putString("station_id", station_id)` e constrói os dois tópicos MQTT exclusivos da placa:
   * `estacao/{station_id}/dados`
   * `estacao/{station_id}/localizacao`
4. **Se preenchida (Boots subsequentes)**: Resgata o UUID gravado sem gastar ciclos de escrita na Flash (preservando a vida útil dos blocos NAND contra *wear-out*).

---

## ⏱️ 3. Sincronismo Temporal Atômico via NTP e Geração de Nonce (64-bit)

Como a **Yucatan API** aplica uma trava anti-replay rigorosa que descarta qualquer pacote MQTT com defasagem superior a **120 segundos** em relação ao relógio UTC do servidor (`abs(now_ms - nonce) > 120000`), o ESP32 (que não possui bateria de RTC física a bordo) precisa sincronizar seu relógio interno imediatamente após conectar no Wi-Fi.

### 3.1. Handshake NTP no `connectWiFi()` (Linhas 42–53)
```cpp
configTime(0, 0, "pool.ntp.org", "time.nist.gov"); // Epoch UTC puro para o Nonce
setenv("TZ", "BRT3", 1);                           // Fuso de exibição local (UTC-3)
tzset();
time_t now = time(nullptr);
while (now < 24 * 3600) {
  delay(500);
  now = time(nullptr);
}
```
O laço `while (now < 24 * 3600)` bloqueia o avanço para o `loop()` até que o daemon SNTP do LwIP receba um pacote UDP válido (porta `123`) dos servidores `pool.ntp.org` ou `time.nist.gov`, tirando o relógio do zero (`1970-01-01`).

### 3.2. Extração de Milissegundos em 64 Bits (`gettimeofday`)
A função `time(nullptr)` retorna apenas segundos inteiros (o que geraria colisão de nonce se dois pacotes fossem enviados no mesmo segundo). Por isso, no momento do envio (Linhas 407–414), o firmware consulta a estrutura `timeval` do kernel POSIX:

```cpp
struct timeval tv;
gettimeofday(&tv, NULL);
long long nonce_val = (long long)tv.tv_sec * 1000LL + (long long)tv.tv_usec / 1000LL;
```
* **Cuidado de Arquitetura de 32 bits (Xtensa LX6)**: No compilador GCC para ESP32, o tipo `long` possui 32 bits (estourando em $\approx 2.14 \times 10^9$, insuficiente para timestamps em milissegundos na casa de $1.76 \times 10^{12}$). O cast explícito para `long long` (`int64_t`) com sufixo `1000LL` previne *Integer Overflow* na multiplicação.

---

## 🌡️ 4. Contrato de Grandezas Sensoriadas e Limites Físicos

No pacote publicado em `estacao/{UUID}/dados`, o firmware empacota 6 variáveis ambientais que são validadas pelo motor físico da API (`SENSOR_LIMITS`):

| Chave JSON | Tipo no Payload | Grandeza | Sensor de Referência | Faixa Válida na API |
| :--- | :--- | :--- | :--- | :---: |
| `temperatura` | `int` / `float` | Temperatura do ar | DHT22 / BMP280 | `-40.0` a `60.0 °C` |
| `umidade` | `int` / `float` | Umidade relativa | DHT22 | `0.0` a `100.0 %` |
| `luz_pct` | `int` | Luminosidade relativa | Módulo LDR 3 pinos (LM393 `DO`/`D0`, Active-Low) | `0` a `100 %` |
| `pressao` | `int` | Pressão barométrica | BMP280 (I2C) / Potenciômetro | `300` a `1200 hPa` |
| `gas` | `int` | Resistência de gases | MQ-135 | `0` a `50000 Ω` |
| `chuva_mm` | `int` / `float` | Precipitação acumulada | Caçamba Basculante (Reed Switch GPIO16) / Célula HX711 | `0.0` a `500.0 mm` |

> **Nota sobre Conversão de String no HMAC**: Na linha 230 de `estacao.cpp`, as leituras inteiras são formatadas diretamente via `String(valor)` para garantir representação textual idêntica (sem casas decimais espúrias de ponto flutuante como `.00`) quando o Python reconstrói a string `f"{estacao_payload}|{nonce}|{temp}|..."` para verificar o `HMAC-SHA256`.
