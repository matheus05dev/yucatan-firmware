# 03 — Segurança Embarcada: mbedTLS, AES-256-GCM (AEAD) & HMAC-SHA256

Este documento especifica a implementação criptográfica nativa em C++ no arquivo [`src/estacao.cpp`](file:///C:/Users/Usuario/Documents/Projetos/yucatan-firmware/src/estacao.cpp#L107-L182), utilizando a suíte **ARM mbedTLS** embutida no SDK do ESP32 (com aceleração por hardware criptográfico nos registradores AES e SHA do chip Xtensa LX6).

---

## 🛡️ 1. Arquitetura de Dupla Camada Criptográfica

Como um microcontrolador opera com orçamento energético e de ciclos restrito, o firmware aplica o nível exato de proteção exigido pela criticidade de cada tópico MQTT:

| Canal de Transporte | Tópico MQTT | Primitiva mbedTLS | Propriedade Garantida |
| :--- | :--- | :--- | :--- |
| **Via 1: Telemetria Climática** | `estacao/{UUID}/dados` | **`HMAC-SHA256` + Nonce 64-bit** | **Autenticidade + Integridade + Anti-Replay** (Os dados climáticos são públicos, mas ninguém pode falsificá-los ou repeti-los) |
| **Via 2: Geolocalização Wi-Fi** | `estacao/{UUID}/localizacao` | **`AES-256-GCM` (AEAD)** | **Confidencialidade + Autenticidade + Integridade** (Os BSSIDs vizinhos são secretos e viajam totalmente cifrados) |

---

## 🔑 2. Assinatura de Telemetria via `HMAC-SHA256` (`generateHMAC`)

A cada ciclo de leitura (`10s`), o firmware constrói uma string canônica delimitada por pipes (`|`) que amarra a identidade da estação, o carimbo de tempo em milissegundos e as 6 grandezas físicas (Linhas 417–422):

```text
{station_id}|{nonce}|{temperatura}|{umidade}|{luz_pct}|{pressao}|{gas}|{chuva_mm}
```

### Formulação Matemática (RFC 2104):
Dado o segredo compartilhado $K = \text{ENV\_SECRET\_KEY}$ e a mensagem $M = \text{textoBaseMqtt}$:

$$\text{HMAC}_K(M) = \text{SHA-256}\Big((K' \oplus \text{opad}) \;\parallel\; \text{SHA-256}\big((K' \oplus \text{ipad}) \;\parallel\; M\big)\Big)$$

### Implementação com `mbedtls_md_hmac` (Linhas 108–129):
```cpp
String generateHMAC(String payload) {
  byte hmacResult[32];
  mbedtls_md_context_t ctx;
  mbedtls_md_type_t md_type = MBEDTLS_MD_SHA256;

  mbedtls_md_init(&ctx);
  mbedtls_md_setup(&ctx, mbedtls_md_info_from_type(md_type), 1); // 1 = Habilita modo HMAC
  mbedtls_md_hmac_starts(&ctx, (const unsigned char *)secret_key, strlen(secret_key));
  mbedtls_md_hmac_update(&ctx, (const unsigned char *)payload.c_str(), payload.length());
  mbedtls_md_hmac_finish(&ctx, hmacResult);
  mbedtls_md_free(&ctx);
  // Converte os 32 bytes para 64 caracteres hexadecimais (0-pad para bytes < 0x10)
  ...
}
```

* **Limpeza de Contexto**: A chamada `mbedtls_md_free(&ctx)` zera e libera os buffers internos da estrutura ao término de cada assinatura, evitando *Memory Leak* no loop infinito.

---

## 🔒 3. Cifragem Autenticada `AES-256-GCM` para BSSIDs (`encryptAESGCM`)

Se os endereços MAC (`BSSIDs`) capturados ao redor da estação trafegassem em texto claro pelo broker MQTT, qualquer pessoa escutando a rede poderia jogá-los em bases públicas (como WiGLE ou Google) e descobrir o endereço residencial exato onde o hardware está instalado.

A função [`encryptAESGCM()`](file:///C:/Users/Usuario/Documents/Projetos/yucatan-firmware/src/estacao.cpp#L142-L182) implementa **AEAD (*Authenticated Encryption with Associated Data*)** no modo **Galois/Counter Mode (GCM)** em quatro passos:

```mermaid
flowchart LR
    Secret["ENV_SECRET_KEY<br/>(Tamanho variável)"] --> SHA["1. KDF SHA-256<br/>Gera aesKey[32]<br/>(Exatos 256 bits)"]
    TRNG["esp_random()<br/>True RNG RF"] --> IV["2. Vetor IV<br/>iv[12] (96 bits)"]
    Plain["JSON Plaintext<br/>redes_wifi Top-10"] --> GCM["3. mbedtls_gcm_crypt_and_tag<br/>AES-256-CTR + GHASH GF(2¹²⁸)"]
    SHA & IV --> GCM
    GCM --> Out["4. Codificação Base64<br/>• out_iv (12B)<br/>• out_tag (16B)<br/>• out_cipher (N bytes)"]
```

### Passo 1: Derivação de Chave Simétrica de 256 Bits (KDF via SHA-256)
O algoritmo `AES-256` exige uma chave matricial de exatos **32 bytes ($256\text{ bits}$)**. Como a constante `ENV_SECRET_KEY` definida pelo usuário no `env.h` pode ter qualquer número de caracteres, o firmware aplica um hash `SHA-256` puro sobre o segredo para produzir `byte aesKey[32]`:

```cpp
byte aesKey[32];
mbedtls_md_context_t md_ctx;
mbedtls_md_init(&md_ctx);
mbedtls_md_setup(&md_ctx, mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), 0);
mbedtls_md_starts(&md_ctx);
mbedtls_md_update(&md_ctx, (const unsigned char *)secret_key, strlen(secret_key));
mbedtls_md_finish(&md_ctx, aesKey);
mbedtls_md_free(&md_ctx);
```
Isso garante compatibilidade binária bit-a-bit com a linha `key_256 = hashlib.sha256(secret_key).digest()` em [`app/core/crypto.py`](file:///C:/Users/Usuario/Documents/Projetos/yucatan-api/app/core/crypto.py#L16) na API Python.

### Passo 2: Geração do Initialization Vector (IV de 96 bits)
No modo GCM (NIST SP 800-38D), o tamanho ótimo de nonce/IV é de **12 bytes ($96\text{ bits}$)**. A cada envio, o firmware sorteia 12 bytes frescos direto do gerador de entropia de rádio:

```cpp
unsigned char iv[12];
for (int i = 0; i < 12; i++) {
  iv[i] = esp_random() % 256;
}
```
Como o IV nunca se repete, dois escaneamentos idênticos das mesmas redes Wi-Fi produzem `ciphertext` e `tag` completamente diferentes (*Segurança Semântica CPA/CCA2*).

### Passo 3: Cifragem Simétrica + Cálculo da Tag de Autenticação (128 bits)
```cpp
mbedtls_gcm_init(&ctx);
mbedtls_gcm_setkey(&ctx, MBEDTLS_CIPHER_ID_AES, aesKey, 256);
mbedtls_gcm_crypt_and_tag(&ctx, MBEDTLS_GCM_ENCRYPT, length, iv, 12,
                          NULL, 0, input, ciphertext, 16, tag);
```
O `mbedtls_gcm_crypt_and_tag` cifra o JSON em modo contador (`AES-CTR`) e simultaneamente calcula a **Tag de Autenticação de 16 bytes (`tag[16]`)** sobre o Corpo de Galois $GF(2^{128})$.

### Passo 4: Empacotamento Base64 para Transporte JSON
Como payloads MQTT em JSON não suportam bytes binários arbitrários (`0x00` a `0xFF` quebrariam o parser UTF-8), a função auxiliar `encodeBase64()` utiliza `mbedtls_base64_encode()` para converter `iv`, `tag` e `ciphertext` em strings ASCII seguras antes da publicação:

```json
{
  "station_id": "efb9a3b2-82b7-48af-9a22-925b2bfb96d1",
  "iv": "kkg8NZmw7CdAbDoj",
  "tag": "2x1weHJLwpIrx7/fq9R3nA==",
  "ciphertext": "mpUDVTCVZ1V65ccUG93QV28mfojmwJ7RUDS..."
}
```
