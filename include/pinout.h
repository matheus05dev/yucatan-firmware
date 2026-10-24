#pragma once

// ============================================================================
// MAPEAMENTO OFICIAL DE PINOS — ESTAÇÃO YUCATAN (ESP32 DevKit V1 - 30 Pinos)
// Baseado na montagem física oficial em Protoboard MB-102 (830 pontos)
// ============================================================================

// 1. Barramento I2C (BMP280 - Pressão Barométrica e Temperatura)
#define PIN_I2C_SDA         21    // GPIO 21 (D21) -> Coluna 13 (j13)
#define PIN_I2C_SCL         22    // GPIO 22 (D22) -> Coluna 16 (j16)
#define BMP280_I2C_ADDR   0x76    // Endereço I2C fixado com SDO no GND

// 2. Barramento 1-Wire Digital (DHT22 - Umidade e Temperatura)
#define PIN_DHT_DATA        17    // GPIO 17 (TX2) -> Coluna 9 (j9)

// 3. Conversor ADC 24 bits (HX711 - Pluviômetro de Pesagem Gravimétrica)
#define PIN_HX711_DT        16    // GPIO 16 (RX2) -> Coluna 8 (j8)
#define PIN_HX711_SCK        4    // GPIO 4  (D4)  -> Coluna 7 (j7)

// 4. Leituras Analógicas Puras (ADC1 — Imunes ao Modem Wi-Fi RF)
#define PIN_LDR_ANALOG      34    // GPIO 34 (ADC1_CH6) -> Coluna 14 (a14)
#define PIN_MQ135_ANALOG    35    // GPIO 35 (ADC1_CH7) -> Coluna 13 (a13)

// Fator de correção do divisor de tensão resistivo do MQ-135 (10k / 20k)
// V_real = V_lido * ((10k + 20k) / 20k) = V_lido * 1.5
#define MQ135_VOLTAGE_DIVIDER_RATIO  1.5f
