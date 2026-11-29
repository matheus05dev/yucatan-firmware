# 02 - Base da Geolocalização: Geometria, Lógica Bitwise (`0xFD`) & Min-Heap na Stack

Este documento consolida toda a **Base da Geolocalização** do firmware ([`src/estacao.cpp`](file:///C:/Users/Usuario/Documents/Projetos/yucatan-firmware/src/estacao.cpp#L243-L377)). A geolocalização do **Yucatan** não depende de módulos GPS em hardware (que falham em ambientes internos/cobertos), mas constrói o posicionamento a partir dos sinais das múltiplas redes Wi-Fi próximas à estação.

Aqui detalhamos tanto a **otimização bare-metal na memória Stack** (Deduplicação Bitwise e Min-Heap $$O(N \log K)$$) quanto a **geometria analítica de Trilateração (FSPL, OLS, GDOP e Eixo $Z$)** que fundamenta a coleta.

---

## 📡 1. O Problema Físico, Teoria dos Grafos & Geometria Vetorial no Rádio

### 1.1. Modelagem em Teoria dos Grafos: Dígrafo em Estrela Convergente
A topologia de RF formada entre o ambiente e o ESP32 é modelada como um **Grafo Direcionado em Estrela (*Directed Inward Star Graph*)** $G = (V, E)$:
* **Vértices ($V$)**: $V = \{P_0, R_1, R_2, \dots, R_N\}$, onde $P_0$ é o nó central receptor (a antena do ESP32) e $R_i$ são os nós periféricos emissores (roteadores Wi-Fi vizinhos).
* **Arestas Direcionadas ($E$)**: $E = \{(R_i, P_0) \mid i = 1, \dots, N\}$. O grau de entrada do ESP32 é $\text{deg}^+(P_0) = N$ e o grau de saída é $\text{deg}^-(P_0) = 0$. Todo o fluxo de rádio converge para o mesmo sumidouro $P_0$.

### 1.2. Geometria Vetorial: Feixe de Vetores Concorrentes de Sentido Único
Espacialmente no plano cartesiano $\mathbb{R}^2$, cada roteador em $\vec{r}_i = (x_i, y_i)$ emite uma frente de onda incidente em direção à estação central $\vec{r}_0 = (X, Y)$. O vetor de propagação é dado por:

$$\vec{v}_i = \vec{r}_0 - \vec{r}_i = (X - x_i)\hat{i} + (Y - y_i)\hat{j}$$

E o vetor unitário diretor (versor azimutal que compõe a matriz de visada do GDOP) é:

$$\vec{u}_i = \frac{\vec{v}_i}{\|\vec{v}_i\|} = \cos(\theta_i)\hat{i} + \sin(\theta_i)\hat{j}$$

Propriedades geométricas fundamentais dessa modelagem:
1. **Sentido Idêntico**: Todos os $N$ vetores convergem concorrentemente para a origem local $P_0$.
2. **Direções Angulares Heterogêneas (Não-Paralelas)**: Para que a estação possa ser localizada, os vetores **jamais podem ser paralelos ou colineares** ($\theta_i \neq \theta_j$). Se dois vetores fossem paralelos ($\vec{u}_1 \times \vec{u}_2 = \mathbf{0} \implies \sin(\Delta\theta) = 0$), as equações se tornariam linearmente dependentes e o erro de posição explodiria ao infinito ($\text{GDOP} \to \infty$).

### 1.3. O Desafio em Ambientes Densos (UNIP)
Em ambientes como laboratórios e corredores universitários, uma única varredura `WiFi.scanNetworks()` detecta facilmente $N \in [100, 200]$ redes Wi-Fi simultâneas. Muitas delas são **"redes gêmeas"** oriundas da mesma antena física transmitindo bandas concorrentes (`2.4 GHz` / `5 GHz`) ou múltiplos SSIDs virtuais (`eduroam`, `visitantes`).
* **Colapso Vetorial**: Clones físicos possuem exatamente a mesma posição $\vec{r}_1 = \vec{r}_2$, gerando **vetores perfeitamente paralelos/colineares** ($\Delta\theta = 0^\circ$) e destruindo a matriz de trilateração.
* **Exaustão de Hardware**: Ordenar 200 vetores por força bruta ($$O(N^2)$$) ou alocar listas dinâmicas fragmenta os `520 KB` de SRAM do microcontrolador.
* **A Estrutura de Dados Aplicada**: A **Min-Heap estática na Stack** atua como uma **Árvore Binária de Prioridade** que recebe as arestas desse dígrafo estrela e seleciona apenas os $K = 10$ vetores de menor norma espacial (maior potência $RSSI$).

---

## 🧮 2. Deduplicação em Nível MAC (OSI) & Álgebra Booleana da Máscara `0xFD`

Todo endereço MAC (BSSID) possui 48 bits divididos em 6 octetos: `m[0]:m[1]:m[2]:m[3]:m[4]:m[5]`. Os 3 primeiros octetos formam o **OUI** (fabricante) e os 3 últimos identificam a interface de rádio (**NIC**).

Para detectar se dois sinais captados $m_1$ e $m_2$ pertencem à **mesma antena física** ($\text{Clone}(m_1, m_2) = \mathbf{V}$), o firmware avalia a **Disjunção Lógica ($\lor$)** de duas regras estruturais (Linhas 268–278):

$$\text{Clone}(m_1, m_2) \iff R_{\text{residencial}}(m_1, m_2) \lor R_{\text{enterprise}}(m_1, m_2)$$

### 2.1. Regra A - Roteadores Residenciais / ISPs ($R_{\text{residencial}}$)
Modems residenciais Dual-Band mantêm os **5 primeiros octetos idênticos** e variam apenas o último byte (`m[5]`):

$$R_{\text{residencial}}(m_1, m_2) \iff \bigwedge_{k=0}^{4} \left(m_1[k] = m_2[k]\right)$$

```cpp
bool regra_residencial =
    (m1[0] == m2[0] && m1[1] == m2[1] && m1[2] == m2[2] &&
     m1[3] == m2[3] && m1[4] == m2[4]);
```

### 2.2. Regra B - Access Points Corporativos (Cisco/Aruba) e a Máscara `0xFD` ($R_{\text{enterprise}}$)
Controladoras Wi-Fi corporativas criam BSSIDs virtuais variando o 4º octeto (`m[3]`) e invertendo o **Bit $b_1$ (segundo bit menos significativo do 1º octeto `m[0]`)** - o bit **U/L (*Universal / Local Administered*, `0x02`)** do padrão IEEE 802.3.

Para neutralizar a inversão do bit `b1` sem alterar os demais 7 bits do octeto, aplicamos o operador **Bitwise AND (`&`)** com a máscara hexadecimal **`0xFD`** (`11111101` em binário):

#### Tabela-Verdade Bit-a-Bit da Máscara `0xFD`:

| Posição do Bit | Bit do MAC Real (`0xA0`) | Bit do Clone Virtual (`0xA2`) | Bit da Máscara (`0xFD`) | Resultado `0xA0 & 0xFD` | Resultado `0xA2 & 0xFD` | Igualdade Lógica |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| $b_7 \dots b_2$ | `101000` | `101000` | `111111` | `101000` | `101000` | $\mathbf{V}$ |
| **$b_1$ (U/L)** | **`0` (Universal)** | **`1` (Virtual)** | **`0` (Anulador)** | **`0`** | **`0`** | **$\mathbf{V}$ (Unificados!)** |
| $b_0$ (I/G) | `0` | `0` | `1` | `0` | `0` | $\mathbf{V}$ |

Assim, a proposição formal $R_{\text{enterprise}}$ em C++ é:

$$R_{\text{enterprise}} \iff ((m_1[0] \land \text{0xFD}) = (m_2[0] \land \text{0xFD})) \land (m_1[1]=m_2[1]) \land (m_1[2]=m_2[2]) \land (m_1[3]=m_2[3]) \land (m_1[4]=m_2[4]) \land (m_1[5]=m_2[5])$$

* **Fusão por Maior Potência (Sem Filtro de Kalman)**: Quando `regra_residencial || regra_enterprise` é verdadeiro, o código preserva apenas o sinal mais forte (`if (rssi_atual > rssi_salvos[j])`), sem média móvel nem Filtro de Kalman (já que o scan ocorre uma única vez no boot e misturar `-58 dBm` de `2.4 GHz` com `-72 dBm` de `5 GHz` corromperia o raio FSPL).

### 2.3. Trava de Capacidade Máxima na Stack (`aps_count >= 64`)
Antes de chegar à árvore de prioridades (Min-Heap), o filtro de deduplicação armazena os roteadores físicos únicos em dois vetores estáticos na **Stack** (Linhas 254–259):

```cpp
uint8_t macs_salvos[64][6]; // 384 bytes na Stack
int32_t rssi_salvos[64];    // 256 bytes na Stack
int aps_count = 0;

for (int i = 0; i < numRotas; ++i) {
  if (aps_count >= 64) break; // Trava de complexidade: atinge capacidade maxima sem desperdicio de CPU
  ...
```

Essa trava determinística (`if (aps_count >= 64) break;`) cumpre duas funções vitais:
1. **Bloqueio de Explosão Quadrática na Deduplicação**: Como cada nova rede captada precisa ser comparada contra os `aps_count` roteadores únicos já salvos (`for (int j = 0; j < aps_count; j++)`), um cenário extremo com $200$ roteadores distintos sem trava exigiria $\frac{200 \times 199}{2} = 19.900$ comparações de octetos. Ao travar em `64` slots, o loop interno de comparação é estritamente limitado por uma constante superior ($\le 64$ posições).
2. **Redução Drástica do Universo de Entrada da Seção 3 (Min-Heap)**: Mesmo que o rádio do ESP32 detecte **$200$ redes brutas** no ar (`numRotas = 200`), a fusão de clones e o corte em `aps_count == 64` garantem que **apenas $N_{\text{únicos}} \le 64$ roteadores físicos** sobrevivam para a etapa seguinte.

---

## 🌲 3. Filtro Espacial via Min-Heap Fixa na Stack ($$O(N unicos · log K)$$)

A trava de **`64` redes únicas** aplicada na Seção 2 altera completamente o fluxo e o custo computacional da Seção 3 quando o ambiente possui $200$ redes Wi-Fi simultâneas:

* **Abordagem Tradicional Sem Filtro Pré-Heap ($N_{\text{bruto}} = 200$)**:
  * Um **Bubble Sort** ($$O(N^2)$$) sobre as 200 redes brutas exigiria $40.000$ iterações ordenando clones e ruído de RF.
  * Mesmo uma Min-Heap ligada diretamente às 200 redes brutas teria que processar $200$ inserções ($\sim 660$ operações) e ainda correria o risco de preencher o Top-10 com BSSIDs gêmeos da mesma antena.
* **Fluxo Real no Firmware (`64` Cap $\to$ Min-Heap de `10` Nós)**:
  1. **Barragem na Seção 2**: Das $200$ redes brutas captadas por `WiFi.scanNetworks()`, as redes gêmeas (`2.4`/`5 GHz` e SSIDs virtuais) são colapsadas no mesmo slot e a leitura para imediatamente ao atingir **`aps_count = 64` roteadores físicos distintos**. As redes excedentes do buffer de 200 nem sequer consomem ciclos de ordenação.
  2. **`Build-Heap` Inicial ($O(K)$, Linhas 301–336)**: Os primeiros $K = 10$ roteadores únicos (`rssi_salvos[0..9]`) são copiados para a Min-Heap na Stack (`heap_rssi[10]`, `heap_macs[10][6]`) e estruturados com apenas $\lfloor 10/2 \rfloor = 5$ chamadas de `heapify`.
  3. **Seleção *Streaming* Limitada a 54 Iterações (Linhas 339–346)**: O laço `for (int i = top_n; i < aps_count; i++)` **nunca percorre 200 redes** - ele itera apenas do índice `10` até no máximo `63` (**máximo de $64 - 10 = 54$ comparações de raiz**!).
     * Se `rssi_salvos[i] <= heap_rssi[0]` (mais fraco que o pior do Top-10), o descarte é instantâneo em **$O(1)$** (1 única instrução `CMP` de CPU).
     * Se `rssi_salvos[i] > heap_rssi[0]`, substitui a raiz e executa `heapify(10, 0)`, que desce no máximo $\lfloor \log_2 10 \rfloor = 3$ níveis. No pior caso absoluto (todos os 54 roteadores em ordem crescente de potência), a fase de *streaming* realiza no máximo **$54 \times 3 = 162$ trocas** (em vez das $\sim 660$ operações de um fluxo de 200 redes).

```mermaid
flowchart TD
    subgraph Bruto ["Cenário Sem Trava (200 Redes Direto)"]
        A1["200 Redes Brutas"] --> B1["Ordena 200 Redes (~40.000 ops Bubble / ~660 ops Heap)"]
        B1 --> C1(("Top 10 c/ Clones"))
    end

    subgraph Real ["Fluxo Real no ESP32 (Trava 64 + Min-Heap 10)"]
        A2["200 Redes Brutas"] --> B2["Seção 2: Filtro 0xFD + Trava 64 APs"]
        B2 --> C2["Máximo 64 APs Físicos na Stack"]
        C2 --> D2["Build-Heap: 10 Primeiros (5 chamadas)"]
        D2 --> E2{"Streaming: Restantes 54 APs"}
        E2 -- "Mais Forte" --> F2["Substitui Raiz + Heapify (máx 162 trocas)"]
        E2 -- "Mais Fraco" --> G2["Descarte O(1)"]
        F2 & G2 --> H2(("Heap Sort: Top 10"))
    end
```

### Comparativo de Complexidade (Cenário de 200 Redes no Ar):

| Etapa / Métrica | Sem Trava Prévia ($N = 200$ direto) | Arquitetura Real (`aps_count <= 64` $\to$ Min-Heap $K=10$) |
| :--- | :--- | :--- |
| **Entrada da Min-Heap ($N$)** | $200$ redes brutas (com clones) | **Máximo de $64$ roteadores físicos únicos** |
| **Iterações de *Streaming* ($N - K$)** | $190$ iterações (`i = 10..199`) | **Máximo de $54$ iterações (`i = 10..63`)** |
| **Trocas de `heapify` no Pior Caso** | $190 \times \lfloor \log_2 10 \rfloor \approx 570\text{ a }660$ ops | **$54 \times 3 = 162$ operações no pior caso** |
| **Alocação Total na Stack** | Variável / Risco de Stack Overflow | **Fixa em `740 bytes`** (`640 B` Seção 2 + `100 B` Seção 3) |

### Invariante Formal da Árvore Binária e Contabilidade de Memória:
Para todo nó pai $i \in [0, \lfloor K/2 \rfloor - 1]$, seus filhos esquerdo ($2i + 1$) e direito ($2i + 2$) obedecem à invariante:

$$\forall i \in \left[0, \left\lfloor\frac{K}{2}\right\rfloor - 1\right], \quad (\text{heapRSSI}[i] \le \text{heapRSSI}[2i + 1]) \land (\text{heapRSSI}[i] \le \text{heapRSSI}[2i + 2])$$

Ao final da coleta, um **Heap Sort In-Place** (Linhas 350–361) ordena os 10 sobreviventes decrescentemente (do sinal mais forte para o mais fraco) para envio cifrado à API.
* **Memória Total Alocada na Stack (`740 bytes`)**: `macs_salvos[64][6]` ($384\text{ B}$) + `rssi_salvos[64]` ($256\text{ B}$) + `heap_macs[10][6]` ($60\text{ B}$) + `heap_rssi[10]` ($40\text{ B}$).

---

## 📐 4. A Geometria Teórica (FSPL & OLS) vs. Onde Ela Está Aplicada no Código

Diferente da *Triangulação* (que mede ângulos de incidência de antenas), a arquitetura do **Yucatan** baseia-se em **Trilateração**: estimar a posição $(X, Y)$ a partir das distâncias entre a estação (ESP32) e os roteadores Wi-Fi ao redor.

> [!IMPORTANT]
> **Onde essa matemática roda na prática? (Fluxo ESP32 $\to$ API $\to$ Google $\to$ API)**
> Para montar e resolver o sistema matricial de Trilateração ($A \cdot X = B$), é obrigatório conhecer previamente a **coordenada geográfica exata $(x_i, y_i)$ de cada roteador Wi-Fi vizinho**. Como nem o ESP32 nem o banco PostgreSQL local possuem um mapa mundial com a latitude/longitude dos roteadores da cidade, **o cálculo da equação FSPL e a inversão da matriz de Mínimos Quadrados (OLS/WLS) não são executados em funções C++ ou Python locais - eles rodam dentro do motor da Google Geolocation API**, que detém a base global `BSSID` $\mapsto (x_i, y_i)$.
>
> **A ordem real do processamento entre os sistemas é:**
> 1. **ESP32 (`estacao.cpp`)**: Faz o **pré-condicionamento físico e matricial** (aplica a máscara `0xFD` + trava de 64 APs para evitar colapso de GDOP na Matriz $A$, e usa a Min-Heap Top-10 para podar o erro exponencial da função FSPL). Em seguida, cifra a lista em `AES-256-GCM` e publica no MQTT.
> 2. **Yucatan API - Recepção (`mqtt.py` $\to$ `crypto.py` $\to$ `service.py`)**: A API recebe o pacote MQTT do ESP32, **descriptografa o `AES-256-GCM` em RAM** e envia os 10 `[macAddress, signalStrength]` via HTTP POST para a **Google Geolocation API**.
> 3. **Google Geolocation API (Motor Externo)**: Cruza os BSSIDs no mapa mundial $(x_i, y_i)$, converte os RSSIs em distâncias (FSPL) e resolve o sistema de equações por Mínimos Quadrados Ponderados (WLS), devolvendo `(exact_lat, exact_lng, accuracy)` para a API.
> 4. **Yucatan API - Pós-Processamento (`service.py` $\to$ `weather_math.py`)**: Com a coordenada em mãos, a API consulta a altitude (Eixo $Z$) e o endereço (POI) no Google Maps, trunca a coordenada pública em 3 casas decimais e executa **nativamente em Python** a equação esférica de **Haversine** (`calculate_haversine_distance`) para auditoria LGPD.

```mermaid
flowchart TD
    subgraph S1 ["1. ESP32 (estacao.cpp)"]
        SCAN["Scan Wi-Fi Bruto"] --> DEDUP["Filtro 0xFD + Trava 64 APs"]
        DEDUP --> HEAP["Min-Heap Top-10 + Cifra AES-256-GCM"]
    end

    subgraph S2 ["2. Yucatan API - Entrada (crypto.py / service.py)"]
        DEC["Recebe MQTT e Descriptografa AES-256-GCM"] --> POST["Monta Payload e Envia HTTP POST"]
    end

    subgraph S3 ["3. Google Geolocation API (Solver Externo)"]
        DB[("Base Global BSSID -> (x_i, y_i)")]
        FSPL["Converte RSSI em Raio d_i (FSPL)"]
        WLS["Resolve Sistema Matricial WLS: X = (A^T W A)^-1 A^T W B"]
        DB & FSPL --> WLS
    end

    subgraph S4 ["4. Yucatan API - Saída (service.py / weather_math.py)"]
        Z["Busca Eixo Z (Elevation) + Endereço (Geocoding)"] --> HAV["Calcula Haversine Nativo em Python (LGPD)"]
        HAV --> PG[("Salva no PostgreSQL")]
    end

    HEAP -- "MQTT: estacao/UUID/localizacao" --> DEC
    POST -- "Top 10 [macAddress, signalStrength]" --> FSPL
    WLS -- "Retorna (exact_lat, exact_lng, accuracy)" --> Z
```

---

### 4.1. Transformando Potência de Rádio (RSSI) em Distância (FSPL) - *Por que a Min-Heap filtra o Top-10?*
No modelo físico de propagação usado pelos motores de radiolocalização, a potência `signalStrength` (`RSSI` em dBm) enviada pelo nosso JSON é convertida em distância métrica $d_i$ através da **Equação de Perda de Caminho (*FSPL / Log-Distance Path Loss*)**:

$$d_i = 10^{\frac{\text{TxPower} - \text{RSSI}_i}{10n}}$$

Onde:
* $d_i$: Distância estimada até o ponto de acesso $i$ (em metros).
* $\text{TxPower}$: Potência teórica a $1\text{ metro}$ do roteador (tipicamente $\approx -59\text{ dBm}$).
* $\text{RSSI}_i$: Intensidade real capturada pelo ESP32 no código (`WiFi.RSSI(i)`).
* $n$: Fator de atenuação ambiental (varia de `2.0` ao ar livre a `3.0` indoor).

**Conexão direta com o código (`estacao.cpp` linhas 297–361)**:
Como a variável $\text{RSSI}_i$ está no **expoente de base 10**, uma oscilação de $-5\text{ dBm}$ em um roteador próximo (`-55 dBm`) altera o raio em poucos metros, mas a mesma oscilação em um roteador distante (`-90 dBm`) multiplica o erro do raio $d_i$ por dezenas de metros. É exatamente por isso que o código C++ implementa a **Min-Heap Top-10**: selecionar apenas os 10 maiores `RSSI` restringe o cálculo da Google aos círculos menores e mais confiáveis.

---

### 4.2. O Sistema de Equações Circunferenciais e OLS - *Por que o Bitmask `0xFD` funde os clones?*
Conhecendo as coordenadas $(x_i, y_i)$ de cada BSSID no seu banco de dados global e os raios $d_i$ obtidos via FSPL, o estimador monta um sistema de $K$ equações circunferenciais:

$$(X - x_i)^2 + (Y - y_i)^2 = d_i^2 \quad (i = 1, \dots, K)$$

Com múltiplos sinais ($K > 3$), subtrai-se a equação da âncora ($R_1$) de todas as demais para cancelar os termos quadráticos $X^2$ e $Y^2$, linearizando o problema na forma matricial $A \cdot X = B$:

$$A = \begin{bmatrix}
2(x_2 - x_1) & 2(y_2 - y_1) \\
2(x_3 - x_1) & 2(y_3 - y_1) \\
\vdots & \vdots \\
2(x_K - x_1) & 2(y_K - y_1)
\end{bmatrix}, \quad
X = \begin{bmatrix} X \\ Y \end{bmatrix}, \quad
B = \begin{bmatrix}
(d_1^2 - d_2^2) - (x_1^2 - x_2^2) - (y_1^2 - y_2^2) \\
(d_1^2 - d_3^2) - (x_1^2 - x_3^2) - (y_1^2 - y_3^2) \\
\vdots \\
(d_1^2 - d_K^2) - (x_1^2 - x_K^2) - (y_1^2 - y_K^2)
\end{bmatrix}$$

Na geometria clássica, o vetor ótimo $X$ é obtido pela **Equação Normal dos Mínimos Quadrados Ordinários (OLS)**, enquanto a **Google Geolocation API** aplica a versão ponderada (**WLS**, ponderando pela variância de cada `signalStrength` enviado pelo ESP32):

$$X_{\text{OLS}} = (A^T A)^{-1} A^T B \qquad \longrightarrow \qquad X_{\text{Google (WLS)}} = (A^T W A)^{-1} A^T W B$$

**Conexão direta com o código (`estacao.cpp` linhas 264–287)**:
Repare nas linhas da Matriz $A$: $2(x_i - x_1)$ e $2(y_i - y_1)$. Se o ESP32 não aplicasse a **Regra A e a Regra B (`0xFD`)** no código C++, dois clones virtuais do mesmo roteador físico teriam a **mesma coordenada $(x_i, y_i)$**, gerando linhas idênticas/colineares na matriz $A$ (tornando $A^T A$ singular ou mal-condicionada, com explosão do GDOP) e valores conflitantes no vetor $B$ ($d_{2.4\text{GHz}}^2 \neq d_{5\text{GHz}}^2$).

---

### 4.3. Exemplo Prático do Cálculo Algébrico (Linearização e Resolução $A \cdot X = B$)
Para visualizar o que o estimador resolve a partir de $3$ roteadores distintos filtrados pelo ESP32:
* **Roteador 1 (Âncora)**: Coordenadas locais $(x_1=0, y_1=0)$. Distância convertida: $d_1 = \sqrt{50} \approx 7.07\text{ m}$ ($d_1^2 = 50$)
* **Roteador 2**: Coordenadas locais $(x_2=10, y_2=0)$. Distância convertida: $d_2 = \sqrt{50} \approx 7.07\text{ m}$ ($d_2^2 = 50$)
* **Roteador 3**: Coordenadas locais $(x_3=5, y_3=10)$. Distância convertida: $d_3 = 5\text{ m}$ ($d_3^2 = 25$)

**Passo A - Subtraindo a equação da âncora (Linearização)**:
* Montamos as linhas da Matriz $A$ observando $2(x_i - x_1)$ e $2(y_i - y_1)$:
  * **Linha R2**: $2(10-0) = 20 \quad | \quad 2(0-0) = 0 \implies [20 \quad 0]$
  * **Linha R3**: $2(5-0) = 10 \quad | \quad 2(10-0) = 20 \implies [10 \quad 20]$
* Montamos o Vetor $B$ solucionando $(d_1^2 - d_i^2) - (x_1^2 - x_i^2) - (y_1^2 - y_i^2)$:
  * **Componente R2**: $(50 - 50) - (0 - 100) - (0 - 0) = 100$
  * **Componente R3**: $(50 - 25) - (0 - 25) - (0 - 100) = 25 + 25 + 100 = 150$

**Passo B - Resolvendo o Sistema Matricial ($A \cdot X = B$)**:

$$\begin{bmatrix} 20 & 0 \\ 10 & 20 \end{bmatrix} \begin{bmatrix} X \\ Y \end{bmatrix} = \begin{bmatrix} 100 \\ 150 \end{bmatrix}$$

1. $20X = 100 \implies \mathbf{X = 5}$
2. $10(5) + 20Y = 150 \implies 50 + 20Y = 150 \implies 20Y = 100 \implies \mathbf{Y = 5}$

A linearização crava a posição ideal otimizada da estação em **$(X: 5, Y: 5)$**.

---

### 4.4. Resumo: Onde Cada Equação Vive na Arquitetura Real

| Etapa Matemática | Roda no nosso código (C++ / Python)? | Onde e Como é Aplicada na Prática |
| :--- | :---: | :--- |
| **Deduplicação de Clones e GDOP** ($\Delta\theta > 0$) | **Sim (C++ e Python)** | [`estacao.cpp` (L258–294)](file:///C:/Users/Usuario/Documents/Projetos/yucatan-firmware/src/estacao.cpp#L258-L294) e [`simulator.py` (L76–115)](file:///C:/Users/Usuario/Documents/Projetos/yucatan-mqttSimulator/simulator.py#L76-L115): Máscara bitwise `0xFD` + trava de 64 APs garantem linhas linearmente independentes para a matriz $A$. |
| **Poda de Variância Exponencial FSPL** | **Sim (C++ e Python)** | [`estacao.cpp` (L297–361)](file:///C:/Users/Usuario/Documents/Projetos/yucatan-firmware/src/estacao.cpp#L297-L361) e [`simulator.py` (L122)](file:///C:/Users/Usuario/Documents/Projetos/yucatan-mqttSimulator/simulator.py#L122): Min-Heap $O(N_{\text{únicos}} \log 10)$ descarta sinais fracos e envia só os 10 maiores `signalStrength`. |
| **Conversão FSPL ($d_i$) e Sistema OLS/WLS ($A \cdot X = B$)** | **Não (Roda na Google API)** | Acionado via HTTP POST em [`app/stations/service.py` (L243–254)](file:///C:/Users/Usuario/Documents/Projetos/yucatan-api/app/stations/service.py#L243-L254): O motor interno da **Google Geolocation API** cruza os 10 BSSIDs com seu mapa global $(x_i, y_i)$ e resolve a trilateração ponderada. |
| **Eixo $Z$ (Altitude) e Reverse Geocoding** | **Sim (Via Google Maps API)** | [`app/stations/service.py` (L261–312)](file:///C:/Users/Usuario/Documents/Projetos/yucatan-api/app/stations/service.py#L261-L312): Consulta a cota altimétrica em metros (`Elevation API`) e o Ponto de Interesse (`Geocoding API`). |
| **Geometria Esférica de Haversine (LGPD)** | **Sim (Python Nativo)** | [`app/engine/weather_math.py` (L106–126)](file:///C:/Users/Usuario/Documents/Projetos/yucatan-api/app/engine/weather_math.py#L106-L126): A função `calculate_haversine_distance()` calcula diretamente em Python o desvio em metros (`privacy_drift_meters`) entre a coordenada exata e a truncada (`round(lat, 3)`). |
