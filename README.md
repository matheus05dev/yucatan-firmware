Bem-vindo ao repositório de firmware do projeto **Yucatan**, uma solução avançada de monitoramento climático e geolocalização baseada em hardware ESP32.

O firmware é responsável por coletar dados de sensores de ambiente, realizar o escaneamento de redes sem fio para cálculos de localização indoor/outdoor e transmitir tudo de forma excepcionalmente segura via protocolo MQTT.

### 🚀 Principais Funcionalidades

- **Identidade via True RNG**: Geração autônoma de UUIDv4 por entropia de rádio gravada na _Non-Volatile Memory_ (`Preferences` / NVS).
- **Segurança de Base (MbedTLS)**: Payload climático assinado via `HMAC-SHA256` utilizando um `nonce` para proteção contra ataques de *Replay* e adulterações em trânsito.
- **Blindagem de Privacidade**: Criptografia de ponta a ponta `AES-256-GCM` de todo o payload sensível de geografia/redes Wi-Fi.
- **Comunicação MQTT**: Auto-reconectividade e pacotes otimizados em `JSON` minificado (`ArduinoJson`).

---

## 📍 Base da Geolocalização

A geolocalização do **Yucatan** não depende de modulos de GPS em hardware, pois falham em ambientes fechados. Ela rastreia e constrói o posicionamento usando os sinais das múltiplas redes Wi-Fi próximas da estação.

### Otimização Computacional: Filtro Espacial O(N log K) no Bare-Metal

Em ambientes altamente adensados (como laboratórios e corredores corporativos), um único escaneamento do ESP32 detecta centenas de redes Wi-Fi. Muitas delas são "redes gêmeas" oriundas de um mesmo equipamento físico propagando bandas concorrentes (2.4GHz / 5GHz) ou SSIDs virtuais. Repassar dados poluídos como estes empurra dramaticamente o erro geométrico (GDOP).

Para combater o ruído e extrair coordenadas puras poupando a bateria, a arquitetura do firmware ataca na raiz utilizando um **Filtro Espacial via Min-Heap Top-10**:
* **Deduplicação Mac-Level (OSI)**: Cruza a casca estrutural dos endereços lógicos (OUI) corporativos (`0xFD` bitmask Cisco/Aruba) e residenciais. Fazendo isso iterando nativamente via ponteiros de bytes em C++, o radar detecta nós clones. Assegurar roteadores físicos *distintos* no raio garante perfeitamente a variação correta dos vetores para as equações matemáticas do backend.
* **Min-Heap na Memória Stack e O(N log K)**: Em um ambiente superpovoado típico adotado como base de cenário crítico (ex: *os blocos de laboratórios do campus da UNIP*), o radar do ESP32 alcança facilmente um baseline de $N = 200$ redes simultâneas. 
  * Se implementássemos ordenação força bruta padrão de C (como o *Bubble Sort*), estaríamos condenando o firmware ao pior caso matemático de $O(N^2)$. Seriam gerados ciclos absurdos de $40.000$ iterações consecutivas penduradas apenas organizando o lixo de RF, esgotando bateria e arriscando travar o Kernel do FreeRTOS.
  * Mesmo usando algoritmos robustos de divisão e conquista com caso médio estrutural $O(N \log N)$ (como o venerável **Quicksort** e o estável **Mergesort**), o processador do ESP32 seria forçado a operar recursão e fazer centenas de aproximações organizando perfeitamente todas as $190$ redes lixo da cauda menos intensa, apenas para cortarmos as top $K=10$. Um desperdício brutal de clico de máquina inútil.
  * **A Resposta Algorítmica**: Transformamos essa necessidade no uso prístino da **Estrutura de Fila de Prioridade (Min-Heap) Inline**. Criamos um Array cravado limitando a Heap aos primeiros $K=10$ espaços fixamente instanciados no Stack (exatos 740 bytes inquebráveis de RAM pura sem fragmentação). Isso reduz brutalmente o Big-O para assustadores **$O(N \log K)$**. Num cenário denso ($N=200$, $K=10$), despencamos as operações matemáticas do chip de 40.000 para margens risíveis de apenas $\sim 660$ passos da árvore! Fechamos executando um minúsculo **Heap Sort** ao final unicamente em cima dos 10 baldes sobreviventes para espelhá-los decrescentemente no JSON para a API do Google. Máxima agilidade no menor hardware possível!

```mermaid
graph LR
    subgraph Sort Tradicional [Sort Força Bruta O N log N]
        A[Lê 200 Redes] --> B(Ordena Perfeitamente 1 a 200)
        B --> C[Desperdício Recursal de CPU]
        C --> D{Corta Posições 11 a 200}
        D --> E((Top 10))
    end

    subgraph Arquitetura Atual [Arquitetura Min-Heap O N log 10]
        F[Lê 200 Redes na Varrida] --> G(Mantém Array Fixo de 10 Nódulos)
        G --> H{Sinal Novo > Pior dentre os Top 10?}
        H -- Sim --> I["Substitui o Pior (Raiz)"]
        H -- Não --> J[Descarta Instantaneamente O 1]
        I --> K(Min-Heapify Down)
        K -. "O log 10 = ~3 iterações" .-> L((Top 10 Filtrado))
        J -.-> L
    end
    
    style E fill:#ef4444,stroke:#fff,color:#fff
    style L fill:#10b981,stroke:#fff,color:#fff
```

### A Geometria: Trilateração de Múltiplos Sinais (OLS)

Diferente da *Triangulação* (que mede ângulos de incidência de antenas), a arquitetura do **Yucatan** utiliza **Trilateração**, baseando-se estritamente na distância estimada entre a estação (ESP32) e os roteadores Wi-Fi conhecidos ao seu redor.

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

#### 1. Transformando Potência de Rádio (RSSI) em Distância
Antes de calcular as coordenadas, o sistema converte a força do rádio (RSSI) em uma régua métrica através da **Equação de Perda de Caminho no Espaço Livre (FSPL - Free-Space Path Loss)**:

$$
d = 10 ^ { \frac{TxPower - RSSI}{10n} }
$$

Onde:
*   $d$: Distância estimada até o ponto de acesso (em metros).
*   $TxPower$: Potência teórica a exatamente 1 metro do roteador (fixado $\approx -59$ dBm).
*   $RSSI$: Intensidade real capturada pelo ESP32 (ex: `-69 dBm`).
*   $n$: Fator de atenuação do caminho ambiental (varia de `2.0` no ar livre a `3.0` indoor).

#### 2. O Sistema de Equações Circunferenciais e OLS
O algoritmo gera múltiplas equações ($n > 3$). Para resolver o conflito desses dados, o sistema subtrai uma âncora e lineariza o problema na forma algébrica $A \cdot X = B$.  
A matriz é resolvida pela **Equação Normal dos Mínimos Quadrados (OLS)**:

$$
X = (A^T A)^{-1} A^T B
$$

#### 🧮 Exemplo Prático de Cálculo
Imagine que a estação Yacutan capte o sinal de $3$ roteadores. Usaremos valores numéricos simples para demonstrar a álgebra da linearização:
* **Roteador 1 (Âncora):** Coordenadas locais $(x_1=0, y_1=0)$. Distância convertida do sinal de rádio: $d_1 = \sqrt{50} \approx 7.07m$ ($d_1^2 = 50$)
* **Roteador 2:** Coordenadas locais $(x_2=10, y_2=0)$. Distância convertida: $d_2 = \sqrt{50} \approx 7.07m$ ($d_2^2 = 50$)
* **Roteador 3:** Coordenadas locais $(x_3=5, y_3=10)$. Distância convertida: $d_3 = 5m$ ($d_3^2 = 25$)

**Passo A: Subtraindo a equação da âncora (Linearização)**

Montamos as linhas da nossa Matriz $A$ observando $2(x_i - x_1)$ e $2(y_i - y_1)$:

* **Linha R2:** $2(10-0) = 20 \quad | \quad 2(0-0) = 0 \implies [20 \quad 0]$
* **Linha R3:** $2(5-0) = 10 \quad | \quad 2(10-0) = 20 \implies [10 \quad 20]$

Montamos o Vetor $B$ solucionando para cada roteador a fórmula: $(d_1^2 - d_i^2) - (x_1^2 - x_i^2) - (y_1^2 - y_i^2)$

* **Componente R2:** $(50 - 50) - (0 - 100) - (0 - 0) = -(-100) = 100$
* **Componente R3:** $(50 - 25) - (0 - 25) - (0 - 100) = 25 - (-25) - (-100) = 150$
  
**Passo B: Resolvendo o Sistema Algébrico Matricial ($A \cdot X = B$)**
O sistema linearizado agora fica incrivelmente fácil de enxergar e de ser resolvido algébricamente pelas equações normais:

$$
\begin{bmatrix} 20 & 0 \\ 10 & 20 \end{bmatrix} \begin{bmatrix} X \\ Y \end{bmatrix} = \begin{bmatrix} 100 \\ 150 \end{bmatrix}
$$

Extraindo as equações de cima para baixo, solucionamos rapidamente o ponto da estação:
1. $20X = 100 \implies X = 5$
2. $10(5) + 20Y = 150 \implies 50 + 20Y = 150 \implies 20Y = 100 \implies Y = 5$

**Conclusão Técnica:** A matemática linear isolou as variáveis e cravou que o hardware da estação Yacutan está perfeitamente nas coordenadas ideais otimizadas em **(X: 5, Y: 5)**.

#### 🏔️ A Terceira Dimensão (Eixo Z)

A trilateração nos garante perfeitamente a footprint de latitude e longitude (posicionamento de $X$ e $Y$). Porém, para cravar o referencial exato no espaço 3D (como descobrir se o hardware está no térreo ou no teto de um prédio), nós terceirizamos o trabalho pesado!

A arquitetura do **Yacutan** é integrada nativamente com a **API do Google (Geolocation / Elevation)**. Assim que o painel recebe o pacote seguro e o footprint de redes $(X, Y)$ é resolvido, o backend bate nos servidores da nuvem do Google e puxa com máxima precisão o eixo $Z$ referente àquela região.

Ao acoplar a resposta da API do Google aos vetores locais do OLS, a geolocalização da estação Yacutan torna-se volumetricamente completa em ambiente virtual.

---

## 🌡️ Base do Clima

*(🚧 Esta seção está em fase de implantação ativa 🚧)*

A base climática é o pilar prático do funcionamento do ESP32. Enquanto o pipeline de integração via Backend ainda está amadurecendo as análises metereológicas preditivas, o próprio firmware já se localizou para captar as principais tendências ambientais por sensores integrados:

- Temperatura Ambiental (°C)
- Umidade Relativa do Ar (%)
- Pressão Atmosférica Global
- Luminosidade Local Base (Lux)
- Níveis Variáveis de Gás
- Índice Pluviométrico Variável (Chuva)

O repasse dos dados opera sob o invólucro do HMAC-SHA256 para prevenir interferência man-in-the-middle no barramento MQTT!

---

## 🛠️ Como Rodar (Desenvolvimento)

Este projeto de firmware foi estruturado em volta do ecossistema do **PlatformIO**.

1. Instale a extensão do **PlatformIO** nas bibliotecas do seu VS Code (Visual Studio Code).
2. Clone esse repositório e deixe as dependências baixarem nativamente.
3. É **Absolutamente Obrigatório** gerar/modificar o arquivo no diretório `include/env.h`. Este não é rastreado ativamente pelo repositório (via `.gitignore`) por causa da arquitetura de chaves seguras. Você deve alimentá-lo com:
   * Constantes WiFi.
   * IPs/Hosts de conexão MQTT.
   * A chave robusta `ENV_SECRET_KEY` usada na derivação de criptografia de bloco.
4. Ligue a placa na COM e ordene ao CLI o Flash.
