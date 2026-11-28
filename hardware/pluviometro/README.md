# Pluviômetro de báscula (impressão 3D + reed switch)

Fica à esquerda da case principal, sobre uma base única. A água cai no funil,
enche um lado da báscula e, com cerca de 2 mL, ela vira e escoa por baixo. Um ímã
na báscula passa pelo reed switch e o ESP32 conta as viradas. Não tem motor,
célula de carga nem válvula de dreno.

Visual em 3D: rota `/prototype` da `yucatan-web`, botão **Pluviômetro**.

Inspirado no [vídeo do Maker Giovanni](https://youtu.be/zObe1LhYvBo)
([passo a passo](https://www.instructables.com/DIY-Arduino-Rain-Gauge/)). Mudanças:
reed switch no lugar do sensor Hall (2 fios, sem alimentação), sem barras
roscadas, perfil de alumínio ou acrílico, e tudo em 4 peças impressas.

## Peças impressas (`stl/`)

| Arquivo | Tamanho (mm) | Observação |
| :--- | :--- | :--- |
| `1_base_bandeja.stl` | 206 x 118 x 7 | Segura a case e o pluviômetro. Cabe em mesa de 220 mm |
| `2_corpo.stl` | 76 x 90 x 44 | Eixo, parafusos de calibração, canaleta do reed |
| `3_bascula.stl` | 56 x 27 x 19 | De ponta-cabeça. **Brim**, 100% de preenchimento |
| `4_funil_tampa.stl` | 76 x 90 x 59 | De boca para baixo. **Brim** |

* Os STL já saem na posição de impressão, sem suporte.
* PETG (melhor ao sol e na chuva) ou PLA. Bico 0,4, camada 0,2, 3 perímetros.
* A báscula tem uma ponte de 24 mm (o fundo). Ligue a ventoinha no máximo nas pontes.
* O funil tem cantos com balanço de cerca de 52°. Imprima devagar (parede externa a 40 mm/s ou menos).

## Comprar

| Qtd | Item |
| :-- | :--- |
| 1 | Reed switch NA, vidro 2 x 14 mm (normalmente aberto) |
| 2 | Ímã de neodímio disco 5 x 2 mm |
| 1 | Vareta inox Ø 2 mm cortada em **34 mm** (um raio de bicicleta serve) |
| 2 | Parafuso M3 x 12 **inox**, cabeça cilíndrica (calibração; aço comum atrai o ímã) |
| 1 | Cabo de 2 vias, cerca de 25 cm |
| opc. | Capacitor 100 nF (ruído), nível bolha Ø 15 mm, cola quente, 4 parafusos para fixar a base |

## Montagem

1. Passe os 2 parafusos M3 por baixo do corpo até a cabeça encostar e depois volte 1 volta e 2/3 (dá os 18° do projeto).
2. Cole um ímã em cada alojamento da báscula, rente à face. Os dois mantêm o peso igual dos dois lados.
3. Coloque a báscula no corpo com os ímãs virados para o **fundo** (lado da canaleta).
4. Empurre a vareta pelo furo da frente até o fim do furo traseiro. A báscula precisa balançar solta. Feche o furo da frente com uma gota de cola quente.
5. Solde os 2 fios no reed. Dobre as pernas com cuidado, segurando junto ao vidro com um alicate para não trincar.
6. Deite o reed na canaleta atrás da nervura traseira. **Antes de colar**, ajuste a posição (veja abaixo).
7. Passe o cabo pelo furo lateral do corpo e pelo prensa-cabo esquerdo da case.
8. Encaixe o funil, ponha corpo e case nos rebaixos da base e nivele a base (nível bolha no ressalto da frente).

## Ligação no ESP32

```
reed switch  perna A ──────── GPIO16 (RX2, coluna j8 da MB-102)
reed switch  perna B ──────── GND (trilho inferior −, j62 no guia de montagem)
opcional: capacitor 100 nF entre GPIO16 e GND, na protoboard
```

Não precisa de resistor: o firmware usa o pull-up interno. O reed não tem polaridade.
São os mesmos furos do guia em `docs/montagem/`. A ampola que o guia mostra espetada na protoboard serve para teste de bancada: com o pluviômetro montado, o reed fica na canaleta e só os 2 fios chegam à protoboard.

## Ajuste do reed

Grave o firmware, abra o monitor serial (115200) e vire a báscula com o dedo.
A cada 10 s a tabela de telemetria traz uma linha como (`P` = basculadas desde o boot):

```
│ Chuva (60 min):     0.64 mm   [Reed GPIO 16 (P=2 | fechado)             ] │
```

O certo é o reed ficar **fechado com um lado embaixo e aberto com o outro**, e cada
virada somar 1. Com um multímetro no modo continuidade o ajuste é mais rápido.

* Nunca fecha: deslize o reed ao longo da canaleta.
* Nunca abre: afaste o reed em direção à ponta da canaleta, ou calce um pedaço de fita para afastá-lo da nervura.

Só então fixe com cola quente.

## Calibração

O valor do firmware (`CHUVA_MM_POR_PULSO = 0.318` em `include/pinout.h`) é o
**calculado no CAD**. O valor real muda com a impressão, a tensão superficial e o
ajuste dos parafusos, então meça:

1. Nivele a base.
2. Molhe a báscula antes e anote o número de basculadas.
3. Pingue **100 mL** no funil com uma seringa, devagar (uns 10 minutos).
4. `N` = basculadas contadas. Valor esperado perto de 50.
5. `CHUVA_MM_POR_PULSO = 15,87 / N` (100 mL na boca de 63 cm² são 15,87 mm de chuva).
6. Atualize o `#define` e grave de novo.

Os dois lados devem virar com quase a mesma quantidade de água. Se um lado demora
mais, ajuste o parafuso **desse lado de descida**: parafuso mais alto reduz a
inclinação e a báscula vira com menos água.

| Inclinação em repouso | Água por virada (calculada) |
| :-- | :-- |
| 14° | 1,44 mL |
| 16° | 1,70 mL |
| 18° (projeto) | 2,01 mL |
| 20° | 2,35 mL |
| 22° | 2,74 mL |

## O que o ESP32 envia

`chuva_mm` = chuva acumulada nos **últimos 60 minutos** (janela móvel). A contagem
roda em um timer de 5 ms com debounce de 20 ms, então continua durante o scan
Wi-Fi e a reconexão MQTT. A janela zera se o ESP32 reiniciar.

## Manutenção e limites

* Limpe o funil: folha ou terra entope o bico de 4 mm. Tela fina retém água.
* Instale em local aberto, longe de paredes e árvores.
* A base foi desenhada para a case de 100 x 90 mm do 3D. Se a case mudar, altere
  `CASE` no script e gere de novo.

## Alterar o modelo

```bash
pip install manifold3d numpy
python gerar_pluviometro.py
```

O script calcula a virada da báscula, verifica colisões e regrava os STL e o
`pluviometro.js` usado pela rota 3D.
