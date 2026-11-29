#pragma once

// ============================================================================
// PLUVIÔMETRO DE BÁSCULA (reed switch)
// Cada basculada faz o reed mudar de estado (fecha de um lado, abre do outro),
// portanto toda mudança estável de nível vale um pulso.
// Peças e calibração: hardware/pluviometro/README.md
// Lógica sem dependência do Arduino.
// ============================================================================

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

// A calibração (CHUVA_MM_POR_PULSO) fica em pinout.h.
#define PLUV_AMOSTRA_US     5000   // uma leitura do reed a cada 5 ms

class Pluviometro {
public:
  static const uint8_t AMOSTRAS_ESTAVEIS = 4; // 4 x 5 ms = 20 ms de debounce

  void iniciar(bool nivel) {
    estavel = nivel;
    diferentes = 0;
  }

  // Retorna true quando uma basculada é confirmada.
  bool amostrar(bool nivel) {
    if (nivel == estavel) {
      diferentes = 0;
      return false;
    }
    if (++diferentes < AMOSTRAS_ESTAVEIS) return false;
    estavel = nivel;
    diferentes = 0;
    return true;
  }

  void registrar(uint32_t minuto) {
    avancar(minuto);
    baldes[minuto % 60]++;
    totalPulsos++;
  }

  // Janela móvel dos últimos 60 minutos.
  uint32_t pulsosUltimaHora(uint32_t minuto) {
    avancar(minuto);
    uint32_t soma = 0;
    for (int i = 0; i < 60; i++) soma += baldes[i];
    return soma;
  }

  uint32_t total() const { return totalPulsos; }
  bool nivel() const { return estavel; }

private:
  void avancar(uint32_t minuto) {
    if (minuto - minutoAtual >= 60) {
      memset(baldes, 0, sizeof(baldes));
      minutoAtual = minuto;
    }
    while (minutoAtual < minuto) baldes[++minutoAtual % 60] = 0;
  }

  uint16_t baldes[60] = {0};
  uint32_t minutoAtual = 0;
  uint32_t totalPulsos = 0;
  bool estavel = true;
  uint8_t diferentes = 0;
};

// Mesmo texto que o str(float) do Python gera na API ("0.0", "0.32", "12.5"),
// para a assinatura HMAC conferir.
inline void formatarMm(float mm, char *saida, size_t tamanho) {
  snprintf(saida, tamanho, "%.2f", mm);
  size_t n = strlen(saida);
  while (n > 1 && saida[n - 1] == '0' && saida[n - 2] != '.') saida[--n] = '\0';
}
