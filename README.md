# ⚡ Yucatan Firmware — Telemetria Embarcada & Geolocalização Bare-Metal (ESP32)

> Firmware em **C++ (Arduino / ESP-IDF)** para microcontroladores **ESP32**, equipado com filtragem espacial de rádio via **Min-Heap $O(N \log K)$ na Stack**, deduplicação de BSSIDs por máscara binária (`0xFD`), criptografia autenticada **`AES-256-GCM`** e assinatura **`HMAC-SHA256`** via acelerador **mbedTLS**.

---

## 🎯 Escopo & Responsabilidade

O repositório **`yucatan-firmware`** governa a operação física das estações meteorológicas do **Projeto Yucatan** (UNIP Sorocaba — Projeto e Desenvolvimento 2). Suas responsabilidades diretas na borda (*Edge*) são:

1. **Auto-Provisionamento por Entropia de Rádio (True RNG)**: Geração autônoma de identidade lógica **`UUIDv4` (RFC 4122)** a partir do ruído térmico/RF do registrador `esp_random()`, persistida na memória Flash não-volátil (**NVS / `Preferences`**).
2. **Varredura Wi-Fi & Mitigação de GDOP na Camada 2**: Escaneamento de Access Points 802.11 vizinhos com filtro bit-a-bit de endereços MAC (`Regra A` residencial de 5 octetos e `Regra B` corporativa Cisco/Aruba com bitmask `0xFD`), eliminando antenas virtuais gêmeas antes da triangulação.
3. **Seleção Top-10 em Memória Stack ($O(N \log K)$)**: Implementação de uma **Min-Heap estática de 10 posições** combinada com **Heap Sort In-Place**, evitando alocação dinâmica (`malloc`/`new`), fragmentação de RAM e *Kernel Panics* no FreeRTOS.
4. **Criptografia Nativa mbedTLS**:
   * **Tópico `estacao/{UUID}/localizacao`**: Payload de redes Wi-Fi cifrado ponta a ponta em **`AES-256-GCM`** (`iv` de 12 bytes + `tag` de autenticação de 16 bytes + `ciphertext` em Base64).
   * **Tópico `estacao/{UUID}/dados`**: Telemetria climática assinada via **`HMAC-SHA256`** atrelada a um `nonce` temporal de 64 bits em milissegundos sincronizado via **NTP (`pool.ntp.org`)**.

---

## 📂 Estrutura do Repositório

```text
yucatan-firmware/
├── platformio.ini          # Configuração de build (esp32dev, huge_app.csv, deps)
├── include/
│   ├── env.h.example       # Template de credenciais Wi-Fi, Broker MQTT e Secret Key
│   └── env.h               # Cabeçalho real de segredos (ignorado pelo Git)
├── src/
│   └── estacao.cpp         # Código-fonte principal (Boot, NTP, mbedTLS, Min-Heap, MQTT)
└── docs/                   # Documentação técnica e matemática aprofundada
```

---

## ⚡ Quickstart (Compilação e Gravação via PlatformIO)

### 1. Pré-requisitos
* **VS Code** com a extensão oficial [**PlatformIO IDE**](https://platformio.org/) instalada (ou PlatformIO Core CLI).
* Placa **ESP32 DevKit v1** (conectada via cabo USB de dados — drivers CP210x ou CH340).

### 2. Configurar Segredos (`include/env.h`)
O arquivo `include/env.h` é bloqueado pelo `.gitignore` para impedir vazamento de chaves criptográficas. Crie-o copiando o arquivo de exemplo:

```powershell
Copy-Item include\env.h.example include\env.h
```

Preencha as diretivas de pré-processador em `include/env.h`:

| Macro C++ | Tipo | Descrição |
| :--- | :--- | :--- |
| `ENV_WIFI_SSID` | `const char*` | Nome da rede Wi-Fi 2.4 GHz onde o ESP32 se conectará |
| `ENV_WIFI_PASS` | `const char*` | Senha da rede Wi-Fi |
| `ENV_MQTT_SERVER` | `const char*` | IP local da máquina que roda o Mosquitto / API (ex.: `"192.168.1.100"`) |
| `ENV_MQTT_PORT` | `int` | Porta TCP do Broker MQTT (padrão: `1883`) |
| `ENV_SECRET_KEY` | `const char*` | Mesma string configurada em `HARDWARE_SECRET_TOKEN` no `.env` da `yucatan-api` |

### 3. Compilar, Gravar (Flash) e Monitorar
Pelo terminal do PlatformIO ou barra inferior do VS Code:

```powershell
# Compilar o binário
pio run

# Gravar na placa ESP32 via USB
pio run --target upload

# Abrir o Monitor Serial em 115200 baud
pio device monitor -b 115200
```

---

## 🔄 Fluxo de Execução no Microcontrolador (`estacao.cpp`)

```mermaid
flowchart TD
    Boot(["Boot ESP32 (setup)"]) --> NVS["Lê NVS Preferences ('yacutan')<br/>Possui station_id salvo?"]
    NVS -- "Não (1º Boot)" --> RNG["Gera UUIDv4 via esp_random()<br/>Salva na Flash NVS"]
    NVS -- "Sim" --> WiFi["Conecta Wi-Fi STA + Sincroniza NTP<br/>(pool.ntp.org / time.nist.gov)"]
    RNG --> WiFi
    WiFi --> MQTT["Configura PubSubClient<br/>Buffer = 4096 bytes"]
    
    MQTT --> Loop{"Loop Principal (a cada 10s)"}
    Loop -- "loopCounter == 1 (Boot)" --> Scan["1. WiFi.scanNetworks()<br/>2. Deduplicação MAC (Regras A e B)<br/>3. Min-Heap Top-10 O(N log K) + Heap Sort<br/>4. Cifra AES-256-GCM e publica em /localizacao"]
    Scan --> Clima["Coleta Sensores + gettimeofday (Nonce ms)<br/>Assina HMAC-SHA256 e publica em /dados"]
    Loop -- "loopCounter > 1" --> Clima
    Clima --> Loop
```

---

## 📚 Documentação Técnica Aprofundada (`/docs`)

Toda a engenharia de baixo nível, provas de complexidade e tabelas-verdade binárias estão documentadas na pasta [`docs/`](file:///C:/Users/Usuario/Documents/Projetos/yucatan-firmware/docs):

1. [**`01_Hardware_Sensores_e_Boot.md`**](file:///C:/Users/Usuario/Documents/Projetos/yucatan-firmware/docs/01_Hardware_Sensores_e_Boot.md) — Arquitetura do ESP32, grandezas sensoriadas, geração de `UUIDv4` via True RNG de rádio, persistência NVS e sincronismo NTP (`gettimeofday`).
2. [**`02_Base_Geolocalizacao_Bare_Metal_e_Logica_Binaria.md`**](file:///C:/Users/Usuario/Documents/Projetos/yucatan-firmware/docs/02_Base_Geolocalizacao_Bare_Metal_e_Logica_Binaria.md) — **Base da Geolocalização**: Álgebra Booleana da máscara `0xFD` (GDOP), Min-Heap $O(N \log K)$ na Stack (740 bytes), Trilateração FSPL/OLS (com demonstração matricial $X=5, Y=5$) e integração 3D (Eixo $Z$).
3. [**`03_Seguranca_MbedTLS_AEAD_e_HMAC.md`**](file:///C:/Users/Usuario/Documents/Projetos/yucatan-firmware/docs/03_Seguranca_MbedTLS_AEAD_e_HMAC.md) — Pipeline criptográfico em C++ com `mbedtls`: derivação `SHA-256`, cifra autenticada `AES-256-GCM` (`iv`, `tag`, `ciphertext`) e assinatura `HMAC-SHA256`.
4. [**`04_Guia_Compilacao_PlatformIO.md`**](file:///C:/Users/Usuario/Documents/Projetos/yucatan-firmware/docs/04_Guia_Compilacao_PlatformIO.md) — Detalhamento do `platformio.ini` (`huge_app.csv`, `ArduinoJson v7`, `PubSubClient`), dimensionamento de buffer MQTT e diagnóstico de erros no monitor serial.
