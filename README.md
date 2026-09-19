# Yacutan Firmware (ESP32) 🌦️

Bem-vindo ao repositório de firmware do projeto **Yacutan**, uma solução avançada de monitoramento climático e geolocalização baseada em hardware ESP32.

O firmware é responsável por coletar dados de sensores de ambiente, realizar o escaneamento de redes sem fio para cálculos de localização indoor/outdoor e transmitir tudo de forma excepcionalmente segura via protocolo MQTT.

## 🚀 Principais Funcionalidades

- **Telemetria Ambiental**: Coleta de temperatura, umidade, luminosidade, pressão atmosférica, nível de gás e índice pluviométrico.
- **Segurança e Criptografia (MbedTLS)**:
  - **Autenticação de Telemetria**: Payload assinado via `HMAC-SHA256` utilizando um `nonce` com Entropia de Hardware (True RNG) para proteção contra ataques de *Replay* e adulterações em trânsito.
  - **Blindagem de Geolocalização**: Criptografia de ponta a ponta `AES-256-GCM` do payload de geometria de redes Wi-Fi, protegendo a privacidade dos dispositivos antes mesmo de sair do hardware.
- **Comunicação MQTT Resiliente**: Tolerância a falhas na camada de rede com auto-reconectividade e `JSON` minificado (usando `ArduinoJson`).
- **Identity via True RNG**: Geração autônoma de UUIDv4 por entropia de rádio gravada na _Non-Volatile Memory_ (`Preferences` / NVS).

---

## 📐 A Geometria da Localização: Trilateração de Múltiplos Sinais (OLS)

Diferente da *Triangulação* (que mede ângulos de incidência de antenas), a arquitetura do **Yacutan** utiliza **Trilateração**, baseando-se estritamente na distância estimada entre a estação (ESP32) e os roteadores Wi-Fi conhecidos ao seu redor.

```mermaid
graph TD
    ESP[Estação ESP32] -->|Coleta RSSI| W{Redes Conhecidas}
    W -->|MAC=A1| R1[Roteador 1: -60 dBm]
    W -->|MAC=B2| R2[Roteador 2: -75 dBm]
    W -->|MAC=C3| R3[Roteador 3: -55 dBm]
    W -->|MAC=...| RN[Roteador N: -80 dBm]
    
    R1 -->|FSPL Eq.| D1((d1: 4m))
    R2 -->|FSPL Eq.| D2((d2: 15m))
    R3 -->|FSPL Eq.| D3((d3: 2m))
    RN -->|FSPL Eq.| DN((dn: 22m))
    
    D1 --> OLS[Matriz OLS<br/>Minimos Quadrados]
    D2 --> OLS
    D3 --> OLS
    DN --> OLS
    
    OLS -->|Vetor X, Y Otimizado| MAP((📍 Posição Final))
    
    classDef roteador fill:#1f2937,stroke:#3b82f6,stroke-width:2px,color:#fff;
    classDef esp fill:#2563eb,stroke:#fff,stroke-width:3px,color:#fff;
    classDef box fill:#374151,stroke:#10b981,stroke-width:2px,color:#fff;
    classDef dist fill:#4b5563,stroke:#f59e0b,stroke-width:2px,color:#fff;
    class ESP esp;
    class R1,R2,R3,RN roteador;
    class OLS box;
    class D1,D2,D3,DN dist;
```

Como o hardware envia uma matriz sobredeterminada de dados (de 5 a 15 redes), o backend aplica geometria computacional e álgebra linear para cravar a localização da estação em duas etapas.

### 1. Transformando Potência de Rádio (RSSI) em Distância
Antes de calcular as coordenadas, o sistema converte a força do rádio (RSSI) em uma régua métrica através da **Equação de Perda de Caminho no Espaço Livre (FSPL - Free-Space Path Loss)**:

$$
d = 10 ^ { \frac{TxPower - RSSI}{10n} }
$$

Onde:
*   $d$: Distância estimada até o ponto de acesso (em metros).
*   $TxPower$: Potência teórica do sinal a exatamente 1 metro do roteador (fixado em torno de `-59 dBm`).
*   $RSSI$: Indicador de intensidade do sinal capturado pelo ESP32 (ex: `-69 dBm`).
*   $n$: Expoente de perda do caminho ambiental (fator de atenuação que varia de `2.0` no ar livre a `3.0` dentro de prédios).

---

### 2. O Sistema de Equações Circunferenciais
Cada roteador $i$ com coordenada geográfica conhecida $(x_i, y_i)$ e distância calculada $d_i$ gera uma equação da circunferência. A posição real da nossa estação $(X, Y)$ deve satisfazer o sistema quadrático simultaneamente:

$$
\begin{cases} 
(X - x_1)^2 + (Y - y_1)^2 = d_1^2 \\ 
(X - x_2)^2 + (Y - y_2)^2 = d_2^2 \\ 
\vdots \\ 
(X - x_n)^2 + (Y - y_n)^2 = d_n^2 
\end{cases}
$$

Como os obstáculos físicos (paredes, móveis) geram ruídos nas frentes de onda, os círculos nunca se cruzam em um ponto atômico perfeito. Para resolver este conflito com múltiplos sinais ($n > 3$), o algoritmo lineariza o sistema subtraindo a primeira equação de todas as outras, eliminando os termos quadráticos ($X^2$ e $Y^2$).

---

### 3. Resolução Matricial por Mínimos Quadrados (Ordinary Least Squares)
A linearização transforma o problema geométrico em uma equação matricial clássica:

$$
A \cdot X = B
$$

Onde $A$ representa a matriz de coeficientes das posições dos roteadores vizinhos, $B$ armazena as diferenças de distância quadráticas, e $X$ é o vetor incógnita contendo $\begin{bmatrix} X \\ Y \end{bmatrix}$ (Latitude e Longitude).

Como a matriz $A$ é retangular (ex: 15 linhas por 2 colunas devido aos 15 sinais coletados), ela não possui inversa direta. O sistema é resolvido aplicando a **Equação Normal dos Mínimos Quadrados (OLS)** para encontrar o ponto geométrico que minimiza globalmente a soma dos erros quadráticos das distâncias:

$$
X = (A^T A)^{-1} A^T B
$$

```python
import numpy as np

def resolver_trilateracao_ols(roteadores: list, distancias: list) -> np.ndarray:
    """
    Executa a regressão linear por Mínimos Quadrados para resolver
    o sistema sobredeterminado de n circunferências de Wi-Fi.
    
    roteadores: Lista de tuplas/arrays com coordenadas conhecidas [(x1, y1), (x2, y2), ...]
    distancias: Lista com as distâncias calculadas pelo FSPL [d1, d2, ...]
    """
    A = []
    B = []
    
    # Roteador 1 é usado como a nossa âncora de subtração para linearização
    x1, y1 = roteadores[0]
    d1 = distancias[0]
    
    for i in range(1, len(roteadores)):
        xi, yi = roteadores[i]
        di = distancias[i]
        
        # Montagem das linhas da Matriz A
        A.append([2 * (xi - x1), 2 * (yi - y1)])
        
        # Montagem do Vetor B
        b_val = (d1**2 - di**2) - (x1**2 - xi**2) - (y1**2 - yi**2)
        B.append(b_val)
        
    A = np.array(A)
    B = np.array(B)
    
    # Aplicação exata da Equação Normal OLS: X = (A^T * A)^-1 * A^T * B
    coordenadas_otimizadas = np.linalg.inv(A.T @ A) @ A.T @ B
    return coordenadas_otimizadas # Retorna o ponto [X, Y] (Centróide de Menor Erro)
```

O resultado dessa projeção vetorial reduz os triângulos de erro gerados pelas interferências de sinal, garantindo que o ecossistema **Yacutan** herde uma exatidão submétrica ou de pouquíssimos metros no mapa final, cravando as coordenadas tridimensionais após o acoplamento do fator altimétrico ($Z$).

---

## 💻 Desenvolvimento

Este projeto foi construído usando o `PlatformIO`. Para compilar, instale a extensão do PlatformIO em seu VSCode ou use a CLI. Você deve configurar as constantes no `env.h` (ignoradas pelo git por motivos de segurança) com as suas chaves MQTT, Wi-Fi e `ENV_SECRET_KEY`.
