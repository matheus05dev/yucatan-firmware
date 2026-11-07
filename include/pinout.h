#pragma once

// ============================================================================
// MAPEAMENTO OFICIAL DE PINOS — ESTAÇÃO YUCATAN (ESP32 DevKit V1 - 30 Pinos)
// Baseado na montagem física oficial em Protoboard MB-102 (830 pontos)
// ============================================================================

// 1. Barramento I2C (BMP280 - Pressão Barométrica e Temperatura)
#define PIN_I2C_SDA              21      // GPIO 21 (D21) -> Coluna 13 (j13)
#define PIN_I2C_SCL              22      // GPIO 22 (D22) -> Coluna 16 (j16)
#define BMP280_I2C_ADDR          0x76    // Endereço I2C padrão (SDO no GND)
#define BMP280_I2C_ADDR_ALT      0x77    // Endereço I2C alternativo (SDO em VCC/flutuante)
// NOTA ARQUITETURAL: O firmware envia diretamente a Pressão Absoluta Local (QFE).
// A redução QNH agora é calculada dinamicamente pelo Backend através da altitude de geolocalização.
#define ALTITUDE_LOCAL_METROS    625.0f  // [Referência/Fallback] Altitude média UNIP Sorocaba (~625m)
#define PRESSAO_NIVEL_MAR_PADRAO 1013.25f // [Referência] Pressão padrão ISA ao nível do mar (hPa)

// 2. Barramento 1-Wire Digital (DHT22 - Umidade e Temperatura)
#define PIN_DHT_DATA             17      // GPIO 17 (TX2) -> Coluna 9 (j9)

// 3. Pluviometria: Caçamba Basculante (Reed Switch Digital)
// Conexão: Pino de sinal no GPIO 16 (com INPUT_PULLUP) e o outro terminal no GND (mesmo trilho inferior)
// Cada basculada da caçamba fecha o contato magnético do Reed Switch com o GND momentaneamente
#define PIN_PLUVIOMETRO_REED     16      // GPIO 16 (RX2) -> Coluna 8 (j8) - Interrupção FALLING
#define PIN_REED_SWITCH          16      // Alias de compatibilidade (GPIO 16)
#define CHUVA_MM_POR_PULSO       0.25f   // Área/calibração da caçamba basculante (0.25 mm de precipitação por báscula)

// 4. Sensores no ADC1 / GPIO de Entrada (Imunes ao Modem Wi-Fi RF)
// Módulo Sensor de Luz LDR 3 Pinos (LM393: VCC, GND, DO/D0) — Lógica Active-Low (LOW = Claro, HIGH = Escuro)
#define PIN_LDR_DO               34      // GPIO 34 (ADC1_CH6) -> Coluna 14 (a14) <- Pino DO do Módulo LDR
#define PIN_LDR_ANALOG           34      // Alias de compatibilidade (GPIO 34)
#define PIN_MQ135_ANALOG         35      // GPIO 35 (ADC1_CH7) -> Coluna 13 (a13)

// Fator de correção do divisor de tensão resistivo do MQ-135 (10k / 20k)
// V_real = V_lido * ((10k + 20k) / 20k) = V_lido * 1.5
#define MQ135_VOLTAGE_DIVIDER_RATIO  1.5f

// Constantes físicas de calibração do MQ-135
#define MQ135_RLOAD                  10000.0f       // Resistor de carga RL típico da placa (10k Ohms)
#define MQ135_R0_CLEAN_AIR           76600.0f       // Resistência R0 em ar limpo calibrado
#define MQ135_PARA                   116.6020682f   // Constante 'A' da curva de CO2/Gases do Datasheet
#define MQ135_PARB                  -2.769034857f  // Constante 'B' da curva de CO2/Gases do Datasheet

