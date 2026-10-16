# 04 — Guia de Compilação, Particionamento Flash & Diagnóstico (PlatformIO)

Este documento detalha as configurações de compilação do [`platformio.ini`](file:///C:/Users/Usuario/Documents/Projetos/yucatan-firmware/platformio.ini), o dimensionamento de memória Flash/RAM e os procedimentos de gravação e depuração do **Yucatan Firmware**.

---

## ⚙️ 1. Anatomia do `platformio.ini`

```ini
[env:esp32dev]
platform = espressif32
board = esp32dev
framework = arduino
board_build.partitions = huge_app.csv
monitor_speed = 115200
lib_deps = 
	bblanchon/ArduinoJson@^7.0.4
	knolleary/PubSubClient@^2.8
```

### Decisões Críticas de Configuração:
1. **`board_build.partitions = huge_app.csv`**:
   * O esquema de partição padrão do ESP32 (`default.csv`) reserva apenas `1.2 MB` para o código da aplicação (dividindo a Flash de `4 MB` em dois slots OTA + SPIFFS).
   * Como o nosso firmware linka a pilha **Wi-Fi (`libnet80211`)**, o cliente **SNTP**, o motor **ArduinoJson v7** e as primitivas criptográficas **ARM mbedTLS (`AES-GCM`, `SHA-256`, `Base64`)**, a tabela `huge_app.csv` aloca **`3.0 MB` para a partição `app0`**, mantendo a partição **`nvs`** intacta para o `Preferences.h`.
2. **`bblanchon/ArduinoJson@^7.0.4`**:
   * Utiliza a versão 7 do `JsonDocument` com alocação elástica otimizada para serialização dos objetos de telemetria e do array `redes_wifi`.
3. **`knolleary/PubSubClient@^2.8` + Ajuste de Buffer (`4096 bytes`)**:
   * **Detalhe Vital (Linha 202 de `estacao.cpp`)**: Por padrão, a biblioteca `PubSubClient` define `MQTT_MAX_PACKET_SIZE = 256 bytes`. Um JSON contendo 10 BSSIDs cifrados em `AES-256-GCM` e codificados em Base64 ultrapassa facilmente `600 bytes` (fazendo o `client.publish()` falhar silenciosamente retornando `false`).
   * A chamada explícita `client.setBufferSize(4096);` no `setup()` expande o buffer de transmissão MQTT para **4 KB**, garantindo que o pacote de localização passe sem truncamento.

---

## 🛠️ 2. Passo a Passo de Setup e Gravação

### Passo 1: Preparar o Cabeçalho de Segredos (`include/env.h`)
Na raiz do repositório `yucatan-firmware`, copie o template:

```powershell
Copy-Item include\env.h.example include\env.h
```

Edite `include/env.h` com os dados da sua bancada:
```cpp
#ifndef ENV_H
#define ENV_H

#define ENV_WIFI_SSID "NomeDaSuaRede2.4GHz"
#define ENV_WIFI_PASS "SenhaDoWiFi"

// IPv4 da máquina onde o container weather_mqtt_broker (Mosquitto) está rodando
#define ENV_MQTT_SERVER "192.168.15.10"
#define ENV_MQTT_PORT 1883

// Deve ser IDÊNTICO ao HARDWARE_SECRET_TOKEN do arquivo .env da yucatan-api
#define ENV_SECRET_KEY "yucatan_secret_token_2026"

#endif
```

> ⚠️ **Atenção ao Rádio 2.4 GHz**: O transceptor de RF do ESP32 opera exclusivamente na banda **2.4 GHz (802.11 b/g/n)**. Embora ele enxergue o MAC de roteadores Dual-Band pelos beacons de 2.4 GHz, o `ENV_WIFI_SSID` de conexão deve apontar para uma rede com 2.4 GHz ativo.

### Passo 2: Compilar e Fazer Upload
Conecte o ESP32 na porta USB e execute via terminal do PlatformIO:

```powershell
# Compilar e gravar na placa
pio run --target upload

# Abrir monitor serial imediatamente após o flash
pio device monitor -b 115200
```

* **Dica de Bootloader (`Connecting........_____`)**: Em algumas placas ESP32 DevKit, caso o terminal fique aguardando em `Connecting....`, mantenha o botão físico **`BOOT`** pressionado na placa por 2 segundos até iniciar a porcentagem de gravação.

---

## 🔍 3. Leitura do Log Serial & Diagnóstico de Falhas

Com o monitor serial aberto em `115200`, uma inicialização saudável exibirá a seguinte sequência:

```text
======================================
📡 NOME DA ESTAÇÃO LÓGICA: efb9a3b2-82b7-48af-9a22-925b2bfb96d1
======================================
Conectando ao Wi-Fi: MinhaRede
...
[Wi-Fi Conectado!] IP: 192.168.15.42
Sincronizando relogio via NTP..
[Relogio Sincronizado!]
Tentando conectar ao broker MQTT...
[MQTT CONECTADO COM SUCESSO!]

🔎 Escaneando redes locais para Triangulacao Segura...
✅ Redes únicas coletadas (Top 10 via Min-Heap O(N log K)): 10
=== 📨 [16:45:12] MQTT P/ BACKEND (LOCALIZACAO AES-GCM) ===
{"station_id":"efb9a3b2-...","iv":"...","tag":"...","ciphertext":"..."}
[OK] Publicado Payload Blindado de Geolocalizacao
=== 📨 [16:45:12] MQTT P/ BACKEND ===
{"station_id":"efb9a3b2-...","temperatura":24,...,"nonce":1760643912450,"signature":"..."}
[OK] Publicado Payload Seguro (RNG Nonce + Full HMAC)
```

### Tabela de Troubleshooting Rápido:

| Sintoma no Monitor Serial | Causa Provável | Solução |
| :--- | :--- | :--- |
| Fica preso em `Sincronizando relogio via NTP....` | Rede Wi-Fi sem acesso à internet ou bloqueio UDP na porta `123` (ex.: hotspot com Captive Portal). | Roteie internet aberta (4G/Wi-Fi residencial) para permitir a consulta ao `pool.ntp.org`. |
| `Falha, rc=-2 - Tentando 5s...` | `MQTT_CONNECT_FAILED`: O ESP32 não alcança o IP configurado em `ENV_MQTT_SERVER:1883`. | Verifique o IPv4 da máquina host (`ipconfig`) e libere a porta TCP `1883` no Firewall do Windows. |
| `[OK] Publicado Payload`, mas a API acusa `Intrusão detectada HMAC` ou `Falha GCM/AES-256` | Divergência entre o `ENV_SECRET_KEY` gravado no ESP32 e o `HARDWARE_SECRET_TOKEN` do `.env` da API. | Iguale as duas chaves e regrave o firmware (`pio run -t upload`). |
| Como forçar um **Hard Reset do UUID** na Flash NVS? | Deseja sortear um novo `UUIDv4` do zero na placa. | Execute `pio run --target erase` para limpar toda a Flash (incluindo a partição NVS) e faça upload novamente. |
