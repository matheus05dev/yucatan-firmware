"""
Gerador determinístico da documentação de montagem da Estação Yucatan.

Produz (nesta mesma pasta):
  - protoboard_yucatan.svg   -> vista de protoboard estilo Wokwi (furo a furo)
  - esquema_eletrico_yucatan.svg -> esquema elétrico com referências de furos
  - guia_montagem.html       -> guia interativo (passo a passo + destaque de fios)

Tudo é desenhado por coordenadas reais da protoboard MB-102 (830 pontos):
63 colunas, linhas a-e / f-j, trilho superior (+5V / GND) e inferior (+3V3 / GND).

Arquitetura de Sensores:
  - ESP32 DevKit V1 (30 pinos)
  - Barômetro/Termômetro: BMP280 (I2C: GPIO21/22 em 3,3V)
  - Termohigrômetro: DHT22 (1-Wire: GPIO17 com pull-up 10k em 3,3V)
  - Sensor de Luz: Módulo LDR Digital LM393 (Active-Low D0: GPIO34 em 3,3V)
  - Sensor de Qualidade do Ar: MQ-135 (5V no aquecedor + divisor 10k/20k para GPIO35)
  - Pluviômetro: Caçamba Basculante com Reed Switch (GPIO16 com INPUT_PULLUP e GND)

Regra de Coerência de Malha:
  - Todo sensor em 3,3V consome do trilho inferior (+3V3) e retorna no trilho inferior (GND).
  - O sensor de 5V (MQ-135) consome do trilho superior (+5V) e retorna no trilho superior (GND).
  - Não há passagem de corrente entre trilhos opostos!

Uso:  python gerar_montagem.py
"""
from __future__ import annotations

import math
from pathlib import Path

OUT = Path(__file__).resolve().parent

# =============================================================================
# Geometria da protoboard
# =============================================================================
P = 20                      # pitch (2,54 mm) em px
X0, Y0 = 160, 320           # origem: coluna 1 / linha "a"
W, H = 1760, 920            # canvas da vista de protoboard

ROW = {"tp": -3, "tn": -2, "a": 0, "b": 1, "c": 2, "d": 3, "e": 4,
       "f": 7, "g": 8, "h": 9, "i": 10, "j": 11, "bp": 13, "bn": 14}


def X(c: float) -> float:
    return X0 + (c - 1) * P


def Y(r) -> float:
    return Y0 + (ROW[r] if isinstance(r, str) else r) * P


def hole(ref: str) -> tuple[float, float]:
    """'a14' -> (x, y).  Trilhos: 'tp45', 'tn46', 'bp3', 'bn4'."""
    for k in ("tp", "tn", "bp", "bn"):
        if ref.startswith(k):
            return X(int(ref[2:])), Y(k)
    return X(int(ref[1:])), Y(ref[0])


# Cores de fio (padrão de bancada)
C = {
    "5v": "#e53935", "3v3": "#fb8c00", "gnd": "#212121",
    "scl": "#fdd835", "sda": "#43a047", "dht": "#eceff1",
    "ldr": "#ffb300", "mq": "#1e88e5", "reed": "#00e5ff",
}

# =============================================================================
# Primitivas SVG
# =============================================================================


def rpath(pts, r=9) -> str:
    """Polilinha ortogonal com cantos arredondados."""
    if len(pts) == 2:
        return f"M{pts[0][0]},{pts[0][1]} L{pts[1][0]},{pts[1][1]}"
    d = f"M{pts[0][0]},{pts[0][1]}"
    for i in range(1, len(pts) - 1):
        (x0, y0), (x1, y1), (x2, y2) = pts[i - 1], pts[i], pts[i + 1]
        l1 = math.hypot(x1 - x0, y1 - y0) or 1
        l2 = math.hypot(x2 - x1, y2 - y1) or 1
        rr = min(r, l1 / 2, l2 / 2)
        ax, ay = x1 - (x1 - x0) / l1 * rr, y1 - (y1 - y0) / l1 * rr
        bx, by = x1 + (x2 - x1) / l2 * rr, y1 + (y2 - y1) / l2 * rr
        d += f" L{ax:.1f},{ay:.1f} Q{x1},{y1} {bx:.1f},{by:.1f}"
    d += f" L{pts[-1][0]},{pts[-1][1]}"
    return d


def wire(pts, color, step, title) -> str:
    d = rpath(pts)
    x0, y0 = pts[0]
    x1, y1 = pts[-1]
    dark = "#000" if color != "#212121" else "#555"
    return (
        f'<g class="wire" data-step="{step}"><title>{title}</title>'
        f'<path d="{d}" fill="none" stroke="#000" stroke-opacity=".28" stroke-width="7.5" '
        f'stroke-linecap="round" stroke-linejoin="round" transform="translate(1.2,1.6)"/>'
        f'<path d="{d}" fill="none" stroke="{color}" stroke-width="5" stroke-linecap="round" '
        f'stroke-linejoin="round"/>'
        f'<path d="{d}" fill="none" stroke="#fff" stroke-opacity=".28" stroke-width="1.3" '
        f'stroke-linecap="round" transform="translate(-1,-1)"/>'
        f'<circle cx="{x0}" cy="{y0}" r="3.6" fill="{dark}" stroke="{color}" stroke-width="1.6"/>'
        f'<circle cx="{x1}" cy="{y1}" r="3.6" fill="{dark}" stroke="{color}" stroke-width="1.6"/>'
        f"</g>"
    )


def jumper(a: str, b: str, color, step, title) -> str:
    return wire([hole(a), hole(b)], color, step, title)


BANDS = {
    "10k": ["#6d3b0f", "#111", "#f57c00", "#c9a227"],
    "20k": ["#d32f2f", "#111", "#f57c00", "#c9a227"],
}


def resistor(a, b, value, step, title) -> str:
    (x1, y1), (x2, y2) = (hole(a) if isinstance(a, str) else a), (hole(b) if isinstance(b, str) else b)
    ang = math.degrees(math.atan2(y2 - y1, x2 - x1))
    L = math.hypot(x2 - x1, y2 - y1)
    bl = min(34, L - 12)
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    bands = "".join(
        f'<rect x="{-bl/2 + 5 + i*6.2:.1f}" y="-5.5" width="3.2" height="11" fill="{c}"/>'
        for i, c in enumerate(BANDS[value][:3])
    ) + f'<rect x="{bl/2 - 8:.1f}" y="-5.5" width="3.2" height="11" fill="{BANDS[value][3]}"/>'
    return (
        f'<g class="part" data-step="{step}"><title>{title}</title>'
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#9e9e9e" stroke-width="2.4" stroke-linecap="round"/>'
        f'<circle cx="{x1}" cy="{y1}" r="3" fill="#616161"/><circle cx="{x2}" cy="{y2}" r="3" fill="#616161"/>'
        f'<g transform="translate({mx},{my}) rotate({ang:.2f})">'
        f'<rect x="{-bl/2}" y="-6" width="{bl}" height="12" rx="5" fill="#e3c99a" stroke="#a88d5b" stroke-width="1"/>'
        f"{bands}"
        f'<rect x="{-bl/2+2}" y="-5" width="{bl-4}" height="3" rx="1.5" fill="#fff" opacity=".35"/>'
        f"</g></g>"
    )


def pad(x, y, color="#d4af37") -> str:
    return (f'<circle cx="{x}" cy="{y}" r="5" fill="{color}" stroke="#7a5c12" stroke-width="1"/>'
            f'<circle cx="{x}" cy="{y}" r="2" fill="#2b2b2b"/>')


def txt(x, y, s, size=9, fill="#fff", anchor="middle", weight="600", family="Segoe UI, Arial", extra="") -> str:
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{weight}" font-family="{family}" {extra}>{s}</text>')


# =============================================================================
# Vista PROTOBOARD (estilo Wokwi)
# =============================================================================


def draw_breadboard() -> str:
    s = []
    bx1, bx2 = X(1) - 1.6 * P, X(63) + 1.6 * P
    by1, by2 = Y(-4.2), Y(15.2)
    s.append(f'<rect x="{bx1+4}" y="{by1+6}" width="{bx2-bx1}" height="{by2-by1}" rx="10" fill="#000" opacity=".25"/>')
    s.append(f'<rect x="{bx1}" y="{by1}" width="{bx2-bx1}" height="{by2-by1}" rx="10" fill="url(#bbGrad)" stroke="#cfcac0"/>')
    # canaleta central
    s.append(f'<rect x="{bx1+8}" y="{Y(5.1)}" width="{bx2-bx1-16}" height="{Y(5.9)-Y(5.1)}" rx="3" fill="#dcd7cc"/>')
    # linhas dos trilhos
    for yy, col in ((Y("tp") - 10, "#e53935"), (Y("tn") + 10, "#1e63c9"),
                    (Y("bp") - 10, "#e53935"), (Y("bn") + 10, "#1e63c9")):
        s.append(f'<line x1="{bx1+22}" y1="{yy}" x2="{bx2-22}" y2="{yy}" stroke="{col}" stroke-width="2"/>')
    for xx in (bx1 + 12, bx2 - 12):
        s.append(txt(xx, Y("tp") + 4, "+", 13, "#e53935", weight="800"))
        s.append(txt(xx, Y("tn") + 4, "−", 13, "#1e63c9", weight="800"))
        s.append(txt(xx, Y("bp") + 4, "+", 13, "#e53935", weight="800"))
        s.append(txt(xx, Y("bn") + 4, "−", 13, "#1e63c9", weight="800"))
    # furos
    hs = []
    for c in range(1, 64):
        x = X(c)
        for r in ("tp", "tn", "bp", "bn", "a", "b", "c", "d", "e", "f", "g", "h", "i", "j"):
            y = Y(r)
            hs.append(f'<rect x="{x-3.4}" y="{y-3.4}" width="6.8" height="6.8" rx="1.2" fill="#3d3d3d"/>')
        if c == 1 or c % 5 == 0:
            s.append(txt(x, Y(-0.95), str(c), 8.5, "#8d877b", weight="600"))
            s.append(txt(x, Y(11.95), str(c), 8.5, "#8d877b", weight="600"))
    s.append(f'<g>{"".join(hs)}</g>')
    for r in "abcdefghij":
        s.append(txt(X(1) - 1.0 * P, Y(r) + 3, r, 9, "#8d877b"))
        s.append(txt(X(63) + 1.0 * P, Y(r) + 3, r, 9, "#8d877b"))
    # rótulos externos dos trilhos
    lab = [("tp", "+5V  (VIN)", C["5v"]), ("tn", "GND (5V)", "#90a4ae"),
           ("bp", "+3V3", C["3v3"]), ("bn", "GND (3V3)", "#90a4ae")]
    for r, t, col in lab:
        s.append(txt(bx1 - 8, Y(r) + 4, t, 11, col, anchor="end", weight="700"))
    return "".join(s)


def draw_esp32() -> str:
    top = ["VIN", "GND", "D13", "D12", "D14", "D27", "D26", "D25", "D33", "D32", "D35", "D34", "VN", "VP", "EN"]
    bot = ["3V3", "GND", "D15", "D2", "D4", "RX2", "TX2", "D5", "D18", "D19", "D21", "RX0", "TX0", "D22", "D23"]
    used = {"VIN", "GND", "D35", "D34", "3V3", "RX2", "TX2", "D21", "D22"}
    x1, x2 = X(3) - 3.6 * P, X(17) + 2.6 * P
    y1, y2 = Y("b") - 0.62 * P, Y("i") + 0.62 * P
    s = ['<g class="part" data-step="1"><title>ESP32 DevKit V1 (30 pinos) - colunas 3 a 17, pinos nas linhas b e i</title>']
    # cabo USB
    cy = (y1 + y2) / 2
    s.append(f'<path d="M0,{cy+40} C40,{cy+40} 60,{cy} 98,{cy}" fill="none" stroke="#1a1a1a" stroke-width="11" stroke-linecap="round"/>')
    s.append(f'<rect x="88" y="{cy-11}" width="30" height="22" rx="3" fill="#2a2a2a"/>')
    s.append(f'<rect x="116" y="{cy-7}" width="16" height="14" rx="1.5" fill="#b0b5bb" stroke="#7d8288"/>')
    # PCB
    s.append(f'<rect x="{x1+3}" y="{y1+4}" width="{x2-x1}" height="{y2-y1}" rx="5" fill="#000" opacity=".35"/>')
    s.append(f'<rect x="{x1}" y="{y1}" width="{x2-x1}" height="{y2-y1}" rx="5" fill="#161616" stroke="#3a3a3a"/>')
    # módulo WROOM
    mx1, mx2 = X(8.2), X(17) + 2.2 * P
    s.append(f'<rect x="{mx1}" y="{Y(1.75)}" width="{mx2-mx1}" height="{Y(9.25)-Y(1.75)}" rx="3" fill="#0d0d0d"/>')
    s.append(f'<rect x="{mx1+6}" y="{Y(2.1)}" width="{X(15.4)-mx1-6}" height="{Y(8.9)-Y(2.1)}" rx="3" fill="url(#shield)" stroke="#8c9196"/>')
    ax = X(15.9)
    zig = " ".join(f"L{ax + (i % 2) * 22},{Y(2.4) + i * 9}" for i in range(1, 17))
    s.append(f'<path d="M{ax},{Y(2.4)} {zig}" fill="none" stroke="#c9a227" stroke-width="2"/>')
    s.append(txt((mx1 + X(15.4)) / 2, Y(4.9), "ESP-WROOM-32", 11, "#30343a", weight="800"))
    s.append(txt((mx1 + X(15.4)) / 2, Y(5.6), "Wi-Fi · BLE · Xtensa LX6", 8, "#4b5058"))
    s.append(txt((mx1 + X(15.4)) / 2, Y(6.5), "ESP32 DEVKIT V1", 9, "#30343a", weight="700"))
    # botões, regulador, LED
    for yy, t in ((Y(2.9), "EN"), (Y(8.1), "BOOT")):
        s.append(f'<rect x="{x1+20}" y="{yy-9}" width="22" height="18" rx="2" fill="#cfd3d6"/><circle cx="{x1+31}" cy="{yy}" r="5.5" fill="#2b2b2b"/>')
        s.append(txt(x1 + 31, yy + 19, t, 7, "#bbb"))
    s.append(f'<rect x="{X(4.4)}" y="{Y(4.2)}" width="30" height="20" fill="#222" stroke="#444"/>')
    s.append(txt(X(4.4) + 15, Y(4.2) + 13, "AMS1117", 5.5, "#999"))
    s.append(f'<rect x="{X(5)}" y="{Y(6.3)}" width="22" height="22" fill="#262626" stroke="#444"/>')
    s.append(txt(X(5) + 11, Y(6.3) + 14, "CP2102", 4.8, "#999"))
    s.append(f'<rect x="{X(7)}" y="{Y(3.6)}" width="7" height="5" fill="#e53935"/>')
    s.append(f'<rect x="{X(7)}" y="{Y(7.2)}" width="7" height="5" fill="#29b6f6"/>')
    # pinos + rótulos
    for i in range(15):
        x = X(3 + i)
        for row, names, ly in (("b", top, Y("b") + 15), ("i", bot, Y("i") - 9)):
            n = names[i]
            s.append(pad(x, Y(row)))
            col = "#ffd54f" if n in used else "#cfcfcf"
            s.append(txt(x, ly, n, 7.2, col, weight="700"))
    s.append("</g>")
    return "".join(s)


def draw_bmp280() -> str:
    pins = ["VCC", "GND", "SCL", "SDA", "CSB", "SDO"]
    x1, x2 = X(29) - 0.75 * P, X(34) + 0.75 * P
    y1, y2 = Y("f") - 4.6 * P, Y("f") + 0.7 * P
    s = ['<g class="part" data-step="3"><title>BMP280 (GY-BMP280) - colunas 29 a 34, linha f</title>']
    s.append(f'<rect x="{x1+2}" y="{y1+4}" width="{x2-x1}" height="{y2-y1}" rx="4" fill="#000" opacity=".3"/>')
    s.append(f'<rect x="{x1}" y="{y1}" width="{x2-x1}" height="{y2-y1}" rx="4" fill="#6a1b9a" stroke="#4a148c"/>')
    for hx in (x1 + 10, x2 - 10):
        s.append(f'<circle cx="{hx}" cy="{y1+10}" r="5" fill="#2a0a3a" stroke="#d4af37" stroke-width="1.5"/>')
    cx = (x1 + x2) / 2
    s.append(f'<rect x="{cx-9}" y="{y1+22}" width="18" height="18" rx="2" fill="#b8bcc2" stroke="#7d8288"/>')
    s.append(f'<circle cx="{cx+4}" cy="{y1+26}" r="1.6" fill="#333"/>')
    s.append(txt(cx, y1 + 52, "BMP280", 10, "#fff", weight="800"))
    s.append(txt(cx, y1 + 63, "I²C · 0x76", 7, "#e1bee7"))
    for i, n in enumerate(pins):
        x = X(29 + i)
        s.append(txt(x, Y("f") - 9, n, 6.5, "#fff", weight="700"))
        s.append(pad(x, Y("f")))
    s.append("</g>")
    return "".join(s)


def draw_dht22() -> str:
    pins = ["VCC", "DATA", "NC", "GND"]
    x1, x2 = X(36.5) - 0.5 * P, X(40.5) + 0.5 * P
    y1, y2 = Y("f") - 9.4 * P, Y("f") - 0.55 * P
    s = ['<g class="part" data-step="4"><title>DHT22 / AM2302 - colunas 37 a 40, linha f</title>']
    for i in range(4):
        x = X(37 + i)
        s.append(f'<rect x="{x-1.3}" y="{y2-2}" width="2.6" height="{Y("f")-y2+2}" fill="#bdbdbd"/>')
    s.append(f'<rect x="{x1+2}" y="{y1+4}" width="{x2-x1}" height="{y2-y1}" rx="6" fill="#000" opacity=".25"/>')
    s.append(f'<rect x="{x1}" y="{y1}" width="{x2-x1}" height="{y2-y1}" rx="6" fill="#f7f7f5" stroke="#bdbdbd"/>')
    s.append(f'<circle cx="{(x1+x2)/2}" cy="{y1+10}" r="5" fill="#d8d8d4" stroke="#bdbdbd"/>')
    for r in range(6):
        for c in range(3):
            s.append(f'<rect x="{x1+12+c*26}" y="{y1+24+r*16}" width="20" height="8" rx="2" fill="#3c3c3c"/>')
    s.append(txt((x1 + x2) / 2, y2 - 22, "DHT22", 11, "#333", weight="800"))
    s.append(txt((x1 + x2) / 2, y2 - 10, "Temp · Umid", 7, "#777"))
    for i, n in enumerate(pins):
        x = X(37 + i)
        s.append(pad(x, Y("f"), "#c0c0c0"))
        s.append(txt(x, Y("f") + 16, n, 6.3, "#555", weight="700"))
    s.append("</g>")
    return "".join(s)


def draw_ldr_module() -> str:
    """Módulo Sensor de Luz LDR Digital (LM393 - 3 pinos: VCC, GND, DO) nas colunas 21 a 23."""
    pins = ["VCC", "GND", "DO"]
    x1, x2 = X(21) - 0.75 * P, X(23) + 0.75 * P
    y1, y2 = Y("f") - 5.5 * P, Y("f") + 0.65 * P
    cx = (x1 + x2) / 2
    s = ['<g class="part" data-step="5"><title>Módulo LDR Digital (LM393: VCC, GND, DO) - colunas 21 a 23, linha f</title>']
    s.append(f'<rect x="{x1+2}" y="{y1+4}" width="{x2-x1}" height="{y2-y1}" rx="5" fill="#000" opacity=".3"/>')
    s.append(f'<rect x="{x1}" y="{y1}" width="{x2-x1}" height="{y2-y1}" rx="5" fill="#0d47a1" stroke="#1565c0" stroke-width="1.5"/>')
    
    # Pastilha do LDR no topo
    s.append(f'<line x1="{cx-5}" y1="{y1}" x2="{cx-5}" y2="{y1-12}" stroke="#b0bec5" stroke-width="2"/>')
    s.append(f'<line x1="{cx+5}" y1="{y1}" x2="{cx+5}" y2="{y1-12}" stroke="#b0bec5" stroke-width="2"/>')
    s.append(f'<circle cx="{cx}" cy="{y1-14}" r="11" fill="#e8c27a" stroke="#a87d2f" stroke-width="1.4"/>')
    zz = " ".join(f"L{cx-6 + (i % 2) * 12},{y1-19 + i*1.8}" for i in range(1, 7))
    s.append(f'<path d="M{cx-6},{y1-19} {zz}" fill="none" stroke="#b33a1e" stroke-width="1.4"/>')

    # Trimpot azul de ajuste de sensibilidade
    s.append(f'<rect x="{cx-12}" y="{y1+24}" width="24" height="20" rx="2" fill="#1976d2" stroke="#90caf9" stroke-width="1"/>')
    s.append(f'<circle cx="{cx}" cy="{y1+34}" r="6" fill="#e0e0e0"/>')
    s.append(f'<path d="M{cx-4},{y1+34} h8 M{cx},{y1+30} v8" stroke="#555" stroke-width="1.3"/>')

    # Chip LM393 SMD
    s.append(f'<rect x="{cx-10}" y="{y1+50}" width="20" height="15" rx="1.5" fill="#1e1e1e" stroke="#424242"/>')
    s.append(txt(cx, y1 + 61, "LM393", 5.5, "#bbb", weight="700"))

    # LEDs de Power e DO
    s.append(f'<rect x="{x1+6}" y="{y1+70}" width="6" height="4" fill="#ef5350"/>')
    s.append(f'<rect x="{x2-12}" y="{y1+70}" width="6" height="4" fill="#66bb6a"/>')

    s.append(txt(cx, y1 + 18, "LDR DIGITAL", 7.5, "#fff", weight="800"))
    s.append(txt(cx, y1 + 83, "Active-Low (D0)", 6.5, "#90caf9"))

    for i, n in enumerate(pins):
        x = X(21 + i)
        s.append(txt(x, Y("f") - 8, n, 6.5, "#fff", weight="700"))
        s.append(pad(x, Y("f")))
    s.append("</g>")
    return "".join(s)


def draw_pluviometro_externo() -> str:
    """Ilustração da Ampola Reed Switch de Vidro (2 arames axiais) na protoboard e do Pluviômetro."""
    s = ['<g class="part" data-step="6"><title>Ampola Reed Switch Magnética (Tubo de Vidro com Arame de Ponta a Ponta) - Sem Plaquinha, Sem Polaridade!</title>']
    
    # 1. Ampola Reed Switch de Vidro montada horizontalmente na protoboard (furos f58 e f62)
    # Espaçamento de 4 furos (~17 a 20 mm): ideal para dobrar os arames a 90° sem trincar o vidro!
    x_sinal = X(58)
    x_gnd = X(62)
    cx = (x_sinal + x_gnd) / 2
    cy = Y("f") - 2.8 * P
    
    # Tubo cilíndrico de vidro hermético da ampola
    s.append(f'<rect x="{cx-24}" y="{cy-8}" width="48" height="16" rx="8" fill="#a7f3d0" fill-opacity=".55" stroke="#059669" stroke-width="1.8"/>')
    # Brilho / reflexo especular no vidro superior
    s.append(f'<rect x="{cx-20}" y="{cy-6}" width="40" height="4" rx="2" fill="#ffffff" opacity=".6"/>')
    # Selagem de vidro nas pontas (onde o arame entra no bulbo)
    s.append(f'<ellipse cx="{cx-24}" cy="{cy}" rx="2" ry="6" fill="#34d399" opacity=".8"/>')
    s.append(f'<ellipse cx="{cx+24}" cy="{cy}" rx="2" ry="6" fill="#34d399" opacity=".8"/>')
    
    # Lâminas ferromagnéticas internas (ouro/prata) quase se tocando no meio (gap de ~0,5mm)
    s.append(f'<line x1="{cx-24}" y1="{cy}" x2="{cx+1}" y2="{cy}" stroke="#d97706" stroke-width="2.4" stroke-linecap="round"/>')
    s.append(f'<line x1="{cx+24}" y1="{cy+3}" x2="{cx-2}" y2="{cy+3}" stroke="#d97706" stroke-width="2.4" stroke-linecap="round"/>')
    
    # Arame axial saindo de cada ponta do vidro e descendo 90° até os furos f58 e f62
    s.append(f'<path d="M{cx-24},{cy} L{x_sinal},{cy} L{x_sinal},{Y("f")}" fill="none" stroke="#cbd5e1" stroke-width="2.6" stroke-linecap="round"/>')
    s.append(f'<path d="M{cx+24},{cy+3} L{x_gnd},{cy+3} L{x_gnd},{Y("f")}" fill="none" stroke="#cbd5e1" stroke-width="2.6" stroke-linecap="round"/>')
    s.append(pad(x_sinal, Y("f")))
    s.append(pad(x_gnd, Y("f")))

    s.append(txt(x_sinal, Y("f") - 8, "f58", 7, "#00e5ff", weight="700"))
    s.append(txt(x_gnd, Y("f") - 8, "f62", 7, "#90a4ae", weight="700"))
    s.append(txt(cx, cy - 26, "AMPOLA REED SWITCH (Tubo de Vidro)", 8.5, "#34d399", weight="800"))
    s.append(txt(cx, cy - 14, "Arame de um lado ao outro · Sem polaridade · Contato Seco", 6.8, "#cbd5e1", weight="600"))

    # Ícone flutuante de ÍMÃ para teste de bancada
    s.append(f'<g transform="translate({cx-36}, {cy+16})">')
    s.append(f'<rect x="0" y="0" width="72" height="18" rx="4" fill="#1e293b" stroke="#38bdf8" stroke-width="1.2"/>')
    s.append(txt(36, 12, "🧲 Teste: Aproxime Ímã", 6.8, "#38bdf8", weight="700"))
    s.append(f'</g>')

    # 2. Ilustração didática da Caçamba Basculante e do Ímã passando (canto superior direito)
    px1, px2, py1, py2 = 1420, 1720, 80, 240
    pcx = (px1 + px2) / 2
    s.append(f'<rect x="{px1+4}" y="{py1+6}" width="{px2-px1}" height="{py2-py1}" rx="8" fill="#000" opacity=".3"/>')
    s.append(f'<rect x="{px1}" y="{py1}" width="{px2-px1}" height="{py2-py1}" rx="8" fill="#0f1f2e" stroke="#0284c7" stroke-width="2"/>')
    
    # Funil Coletor
    s.append(f'<polygon points="{pcx-60},{py1+16} {pcx+60},{py1+16} {pcx+10},{py1+45} {pcx-10},{py1+45}" fill="#334155" stroke="#64748b" stroke-width="1.5"/>')
    s.append(txt(pcx, py1 + 12, "FUNIL COLETOR (Água de Chuva)", 8.5, "#94a3b8", weight="700"))
    
    # Gotas caindo
    for gx, gy in ((pcx-2, py1+52), (pcx+4, py1+60), (pcx-1, py1+68)):
        s.append(f'<ellipse cx="{gx}" cy="{gy}" rx="2" ry="3.5" fill="#38bdf8"/>')

    # Caçamba Basculante (Tipping Bucket) Dupla
    cy_b = py1 + 92
    s.append(f'<polygon points="{pcx-45},{cy_b-14} {pcx},{cy_b} {pcx+45},{cy_b-14} {pcx+25},{cy_b+14} {pcx},{cy_b+4} {pcx-25},{cy_b+14}" '
             f'fill="#f8fafc" stroke="#475569" stroke-width="1.8"/>')
    s.append(f'<line x1="{pcx}" y1="{cy_b-8}" x2="{pcx}" y2="{cy_b+4}" stroke="#64748b" stroke-width="2"/>')
    s.append(f'<circle cx="{pcx}" cy="{cy_b+4}" r="4" fill="#0284c7" stroke="#fff" stroke-width="1.2"/>')
    
    # Ímã de neodímio na lateral da caçamba
    s.append(f'<rect x="{pcx+20}" y="{cy_b+5}" width="8" height="10" rx="1.5" fill="#dc2626" stroke="#991b1b" stroke-width="1"/>')
    s.append(f'<rect x="{pcx+24}" y="{cy_b+5}" width="4" height="10" rx="1" fill="#2563eb"/>')
    s.append(txt(pcx + 24, cy_b + 23, "Ímã", 6.5, "#f87171", weight="700"))

    # Ampola Reed Switch montada fixa ao lado do ímã
    rx, ry = pcx + 48, cy_b + 10
    s.append(f'<rect x="{rx-14}" y="{ry-6}" width="28" height="12" rx="6" fill="#a7f3d0" fill-opacity=".45" stroke="#059669" stroke-width="1.4"/>')
    s.append(f'<line x1="{rx-12}" y1="{ry}" x2="{rx-1}" y2="{ry}" stroke="#d97706" stroke-width="1.8" stroke-linecap="round"/>')
    s.append(f'<line x1="{rx+12}" y1="{ry+1.5}" x2="{rx-2}" y2="{ry+1.5}" stroke="#d97706" stroke-width="1.8" stroke-linecap="round"/>')
    s.append(txt(rx, ry - 10, "REED SWITCH", 7, "#34d399", weight="800"))

    # Rótulo explicativo do pluviômetro
    s.append(txt(pcx, py2 - 32, "PLUVIÔMETRO DE CAÇAMBA BASCULANTE", 10.5, "#ffffff", weight="800"))
    s.append(txt(pcx, py2 - 16, "Cabo de 2 vias conecta nos mesmos furos (f58 e f62) · 0,318 mm por basculada", 8.2, "#38bdf8", weight="600"))

    # 3. Fios do pluviômetro externo conectando na protoboard
    cable_sinal = [(rx - 12, ry), (px1 - 20, ry), (px1 - 20, Y("f") - 35), (x_sinal, Y("f") - 35), (x_sinal, cy)]
    cable_gnd = [(rx + 12, ry), (px1 - 10, ry + 12), (px1 - 10, Y("f") - 25), (x_gnd, Y("f") - 25), (x_gnd, cy + 3)]
    
    s.append(f'<path d="{rpath(cable_sinal, 8)}" fill="none" stroke="#000" stroke-opacity=".3" stroke-width="6"/>')
    s.append(f'<path d="{rpath(cable_sinal, 8)}" fill="none" stroke="#00e5ff" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>')
    
    s.append(f'<path d="{rpath(cable_gnd, 8)}" fill="none" stroke="#000" stroke-opacity=".3" stroke-width="6"/>')
    s.append(f'<path d="{rpath(cable_gnd, 8)}" fill="none" stroke="#212121" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>')
    s.append(f'<path d="{rpath(cable_gnd, 8)}" fill="none" stroke="#777" stroke-width="0.9" stroke-linecap="round" stroke-linejoin="round"/>')

    s.append("</g>")
    return "".join(s)


def draw_mq135() -> str:
    pins = ["VCC", "GND", "DO", "AO"]
    cx = (X(45) + X(48)) / 2
    x1, x2 = cx - 4 * P, cx + 4 * P
    y1, y2 = Y("e") - 0.7 * P, Y("e") + 12.2 * P
    s = ['<g class="part" data-step="7"><title>MQ-135 (módulo) - colunas 45 a 48, linha e (alimentado no trilho superior +5V e GND)</title>']
    s.append(f'<rect x="{x1+3}" y="{y1+5}" width="{x2-x1}" height="{y2-y1}" rx="6" fill="#000" opacity=".3"/>')
    s.append(f'<rect x="{x1}" y="{y1}" width="{x2-x1}" height="{y2-y1}" rx="6" fill="#1d5fae" stroke="#0f3f7a"/>')
    for hx, hy in ((x1 + 11, y2 - 11), (x2 - 11, y2 - 11)):
        s.append(f'<circle cx="{hx}" cy="{hy}" r="5" fill="#0a2a52" stroke="#d4af37" stroke-width="1.5"/>')
    # potenciômetro e LEDs
    s.append(f'<rect x="{x1+12}" y="{y1+26}" width="22" height="22" rx="2" fill="#2f6fd0" stroke="#e0e0e0"/>')
    s.append(f'<circle cx="{x1+23}" cy="{y1+37}" r="7" fill="#f5f5f5"/><path d="M{x1+19},{y1+37} h8 M{x1+23},{y1+33} v8" stroke="#555" stroke-width="1.6"/>')
    s.append(f'<rect x="{x2-30}" y="{y1+28}" width="8" height="5" fill="#ef5350"/><rect x="{x2-18}" y="{y1+28}" width="8" height="5" fill="#66bb6a"/>')
    # sensor (cúpula de malha)
    dy = (y1 + y2) / 2 + 22
    s.append(f'<circle cx="{cx+2}" cy="{dy+4}" r="62" fill="#000" opacity=".3"/>')
    s.append(f'<circle cx="{cx}" cy="{dy}" r="62" fill="url(#metal)" stroke="#6b7076" stroke-width="2"/>')
    s.append(f'<circle cx="{cx}" cy="{dy}" r="46" fill="url(#mesh)" stroke="#8a8f95" stroke-width="2"/>')
    s.append(f'<circle cx="{cx}" cy="{dy}" r="46" fill="url(#domeShade)"/>')
    s.append(txt(cx, y1 + 66, "MQ-135 (5V)", 12, "#fff", weight="800"))
    s.append(txt(cx, y2 - 22, "Aquecedor 5V (~150 mA)", 7.5, "#ffcc80", weight="700"))
    for i, n in enumerate(pins):
        x = X(45 + i)
        s.append(pad(x, Y("e")))
        s.append(txt(x, Y("e") + 16, n, 6.8, "#fff", weight="700"))
    s.append("</g>")
    return "".join(s)


def build_breadboard_svg() -> str:
    defs = """
<defs>
  <pattern id="grid" width="20" height="20" patternUnits="userSpaceOnUse">
    <path d="M20 0 L0 0 0 20" fill="none" stroke="#2c3e50" stroke-width=".6" opacity=".55"/>
  </pattern>
  <linearGradient id="bbGrad" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#fbfaf6"/><stop offset="1" stop-color="#eeebe3"/>
  </linearGradient>
  <linearGradient id="shield" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#e9ecef"/><stop offset=".5" stop-color="#c3c8cd"/><stop offset="1" stop-color="#dfe3e6"/>
  </linearGradient>
  <radialGradient id="metal" cx=".4" cy=".35" r=".7">
    <stop offset="0" stop-color="#f1f3f5"/><stop offset=".7" stop-color="#b4b9bf"/><stop offset="1" stop-color="#8d9298"/>
  </radialGradient>
  <radialGradient id="domeShade" cx=".35" cy=".3" r=".75">
    <stop offset="0" stop-color="#fff" stop-opacity=".45"/><stop offset="1" stop-color="#000" stop-opacity=".25"/>
  </radialGradient>
  <pattern id="mesh" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
    <rect width="6" height="6" fill="#9aa0a6"/><path d="M0 3 H6 M3 0 V6" stroke="#5f656b" stroke-width="1.2"/>
  </pattern>
</defs>"""
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" id="svg-bb">', defs]
    s.append(f'<rect width="{W}" height="{H}" fill="#1f2a36"/><rect width="{W}" height="{H}" fill="url(#grid)"/>')
    s.append(txt(24, 38, "YUCATAN · Montagem em Protoboard MB-102 (830 pontos)", 22, "#ffffff", anchor="start", weight="800"))
    s.append(txt(24, 62, "ESP32 DevKit V1 + BMP280 · DHT22 · Módulo LDR Digital · Pluviômetro Reed Switch · MQ-135 - Malhas Estritamente Coerentes",
                 12.5, "#9fb3c8", anchor="start", weight="500"))
    s.append(draw_breadboard())

    # ---- componentes (ordem de camadas) ----
    s.append(draw_esp32())
    s.append(draw_bmp280())
    s.append(draw_dht22())
    s.append(draw_ldr_module())
    s.append(draw_pluviometro_externo())
    s.append(draw_mq135())

    # resistores (DHT22 e divisor do MQ-135 apenas - LDR é módulo digital integrado!)
    s.append(resistor("h38", "h42", "10k", 4, "R pull-up 10 kΩ do DHT22: h38 → h42 (col. 42 vai ao +3V3)"))
    s.append(resistor("b48", "b52", "10k", 7, "R1 10 kΩ do divisor do MQ-135: b48 (AO) → b52 (nó)"))
    s.append(resistor("c52", "c56", "20k", 7, "R2 20 kΩ do divisor do MQ-135: c52 (nó) → c56 (col. 56 vai ao GND Superior)"))

    # ---- fios de alimentação (ESTRITA COERÊNCIA DE MALHA) ----
    # 1. ESP32 alimentando os dois trilhos de forma limpa e independente
    s.append(jumper("a3", "tp3", C["5v"], 2, "VIN (a3) → trilho superior + (5V)"))
    s.append(jumper("a4", "tn4", C["gnd"], 2, "GND Sup (a4) → trilho superior − (GND 5V)"))
    s.append(jumper("j3", "bp3", C["3v3"], 2, "3V3 (j3) → trilho inferior + (3,3V)"))
    s.append(jumper("j4", "bn4", C["gnd"], 2, "GND Inf (j4) → trilho inferior − (GND 3V3)"))

    # 2. BMP280 (3,3V): consome de bp e retorna em bn (MESMO TRILHO INFERIOR)
    s.append(jumper("j29", "bp29", C["3v3"], 3, "BMP280 VCC (j29) → +3V3 (Trilho Inf)"))
    s.append(jumper("j30", "bn30", C["gnd"], 3, "BMP280 GND (j30) → GND (Trilho Inf)"))
    s.append(jumper("j34", "bn34", C["gnd"], 3, "BMP280 SDO (j34) → GND (Trilho Inf, fixa 0x76)"))

    # 3. DHT22 (3,3V): consome de bp e retorna em bn (MESMO TRILHO INFERIOR)
    s.append(jumper("j37", "bp37", C["3v3"], 4, "DHT22 VCC (j37) → +3V3 (Trilho Inf)"))
    s.append(jumper("j40", "bn40", C["gnd"], 4, "DHT22 GND (j40) → GND (Trilho Inf)"))
    s.append(jumper("j42", "bp42", C["3v3"], 4, "Pull-up DHT22: coluna 42 (j42) → +3V3 (Trilho Inf)"))

    # 4. Módulo LDR Digital (3,3V): consome de bp e retorna em bn (MESMO TRILHO INFERIOR)
    s.append(jumper("j21", "bp21", C["3v3"], 5, "Módulo LDR VCC (j21) → +3V3 (Trilho Inf)"))
    s.append(jumper("j22", "bn22", C["gnd"], 5, "Módulo LDR GND (j22) → GND (Trilho Inf - Mesmo Lado!)"))

    # 5. Pluviômetro Reed Switch: fecha contato contra o GND do MESMO TRILHO INFERIOR
    s.append(jumper("j62", "bn62", C["gnd"], 6, "Ampola Reed Switch (Perna 2) → GND (Trilho Inf - Mesmo Lado!)"))

    # 6. MQ-135 (5V): consome de tp e retorna em tn (MESMO TRILHO SUPERIOR 5V)
    s.append(jumper("a45", "tp45", C["5v"], 7, "MQ-135 VCC (a45) → +5V (Trilho Sup)"))
    s.append(jumper("a46", "tn46", C["gnd"], 7, "MQ-135 GND (a46) → GND (Trilho Sup - Mesmo Lado!)"))
    s.append(jumper("a56", "tn56", C["gnd"], 7, "Divisor MQ-135 GND (a56) → GND (Trilho Sup - Mesmo Lado!)"))

    # ---- fios de sinal (rotas ortogonais em pistas limpas) ----
    lane_top = {"ldr": Y(-5.5), "mq": Y(-6.6)}
    # LDR DO (Digital Active-Low) -> GPIO34 (a14)
    s.append(wire([hole("a23"), (X(23), lane_top["ldr"]), (X(14), lane_top["ldr"]), hole("a14")],
                  C["ldr"], 5, "LDR DO Digital: a23 → a14 (GPIO34 / ADC1_CH6)"))
    # MQ-135 (após divisor 10k/20k) -> GPIO35 (a13)
    s.append(wire([hole("a52"), (X(52), lane_top["mq"]), (X(13), lane_top["mq"]), hole("a13")],
                  C["mq"], 7, "MQ-135 (após divisor ≤3.3V): a52 → a13 (GPIO35 / ADC1_CH7)"))

    L = [Y(17.6), Y(18.4), Y(19.2), Y(20.0)]
    # I2C: BMP280
    s.append(wire([hole("j16"), (X(16), L[0]), (X(31), L[0]), hole("i31")], C["scl"], 3, "SCL: j16 (GPIO22) → i31 (BMP280 SCL)"))
    s.append(wire([hole("j13"), (X(13), L[1]), (X(32), L[1]), hole("i32")], C["sda"], 3, "SDA: j13 (GPIO21) → i32 (BMP280 SDA)"))
    # 1-Wire: DHT22
    s.append(wire([hole("j9"), (X(9), L[2]), (X(38), L[2]), hole("i38")], C["dht"], 4, "DATA: j9 (GPIO17/TX2) → i38 (DHT22 DATA)"))
    # Pluviômetro Reed Switch: Perna 1 para GPIO16 (com INPUT_PULLUP)
    s.append(wire([hole("j8"), (X(8), L[3]), (X(58), L[3]), hole("i58")], C["reed"], 6, "Ampola Reed Switch (Perna 1): j8 (GPIO16/RX2) → i58"))

    # ---- legenda ----
    ly = 830
    s.append(f'<rect x="20" y="{ly-22}" width="{W-40}" height="82" rx="10" fill="#16202b" stroke="#2f4255"/>')
    items = [(C["5v"], "+5V (VIN/USB)"), (C["3v3"], "+3V3"), (C["gnd"], "GND"), (C["scl"], "SCL · GPIO22"),
             (C["sda"], "SDA · GPIO21"), (C["dht"], "DHT · GPIO17"), (C["ldr"], "LDR DO · GPIO34"),
             (C["reed"], "Pluviômetro Reed · GPIO16"), (C["mq"], "MQ-135 · GPIO35")]
    for i, (col, t) in enumerate(items):
        col_idx = i % 5
        row_idx = i // 5
        x = 40 + col_idx * 330
        y = ly - 2 + row_idx * 28
        s.append(f'<line x1="{x}" y1="{y}" x2="{x+28}" y2="{y}" stroke="{col}" stroke-width="6" stroke-linecap="round"/>')
        if col == C["gnd"]:
            s.append(f'<line x1="{x}" y1="{y}" x2="{x+28}" y2="{y}" stroke="#777" stroke-width="1"/>')
        s.append(txt(x + 36, y + 4, t, 11, "#dbe5ef", anchor="start", weight="600"))
    s.append(txt(40, ly + 46, "Trilho SUPERIOR = +5V e GND (5V)  ·  Trilho INFERIOR = +3V3 e GND (3,3V)  ·  "
                 "Cargas 3,3V retornam no GND inferior; Carga 5V (MQ) retorna no GND superior.  ·  Sem HX711 (Pluviometria direta por Reed Switch).",
                 10.8, "#8ea4b9", anchor="start", weight="500"))
    s.append("</svg>")
    return "".join(s)


# =============================================================================
# ESQUEMA ELÉTRICO (com referências de furos da protoboard)
# =============================================================================
SW, SH = 1600, 1020
INK = "#1f2937"


def sline(pts, color=INK, w=2.2, step=None) -> str:
    d = "M" + " L".join(f"{x},{y}" for x, y in pts)
    ds = f' data-step="{step}"' if step else ""
    return f'<path class="net"{ds} d="{d}" fill="none" stroke="{color}" stroke-width="{w}" stroke-linejoin="round" stroke-linecap="round"/>'


def dot(x, y, color=INK) -> str:
    return f'<circle cx="{x}" cy="{y}" r="4.5" fill="{color}"/>'


def gnd(x, y, step=None) -> str:
    ds = f' data-step="{step}"' if step else ""
    return (f'<g class="net"{ds}><path d="M{x},{y} V{y+14} M{x-13},{y+14} H{x+13} M{x-8},{y+20} H{x+8} M{x-3},{y+26} H{x+3}" '
            f'stroke="{INK}" stroke-width="2.2" fill="none" stroke-linecap="round"/></g>')


def netlabel(x, y, text, color, anchor="middle", step=None) -> str:
    w = 9 + len(text) * 7.6
    if anchor == "middle":
        rx = x - w / 2
    elif anchor == "end":
        rx = x - w
    else:
        rx = x
    ds = f' data-step="{step}"' if step else ""
    return (f'<g class="net"{ds}><rect x="{rx}" y="{y-11}" width="{w}" height="22" rx="11" fill="{color}"/>'
            + txt(rx + w / 2, y + 4.5, text, 12, "#fff", weight="800") + "</g>")


def bbtag(x, y, text, anchor="start") -> str:
    return txt(x, y, text, 10.5, "#0369a1", anchor=anchor, weight="600", family="Consolas, monospace")


def zig_h(x1, x2, y, color=INK) -> str:
    n, seg = 6, (x2 - x1 - 16) / 6
    d = f"M{x1},{y} H{x1+8}"
    for k in range(n):
        d += f" L{x1+8+seg*(k+.5):.1f},{y + (-8 if k % 2 == 0 else 8)}"
    d += f" L{x2-8},{y} H{x2}"
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2.2" stroke-linejoin="round"/>'


def zig_v(x, y1, y2, color=INK) -> str:
    n, seg = 6, (y2 - y1 - 16) / 6
    d = f"M{x},{y1} V{y1+8}"
    for k in range(n):
        d += f" L{x + (-8 if k % 2 == 0 else 8)},{y1+8+seg*(k+.5):.1f}"
    d += f" L{x},{y2-8} V{y2}"
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2.2" stroke-linejoin="round"/>'


def block(x1, y1, x2, y2, title, sub, color, step) -> str:
    return (f'<g class="part" data-step="{step}"><rect x="{x1}" y="{y1}" width="{x2-x1}" height="{y2-y1}" rx="8" fill="{color}" fill-opacity=".08" '
            f'stroke="{color}" stroke-width="2.2"/>' + txt((x1 + x2) / 2, y1 + 22, title, 14, color, weight="800")
            + txt((x1 + x2) / 2, y1 + 38, sub, 10.5, "#475569", weight="600") + "</g>")


def pinlab(x, y, t, anchor) -> str:
    return txt(x, y + 4, t, 11, INK, anchor=anchor, weight="600")


def build_schematic_svg() -> str:
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SW} {SH}" width="{SW}" height="{SH}" id="svg-sch">']
    s.append("""<defs><pattern id="sgrid" width="20" height="20" patternUnits="userSpaceOnUse">
<path d="M20 0 L0 0 0 20" fill="none" stroke="#e2e8f0" stroke-width=".7"/></pattern></defs>""")
    s.append(f'<rect width="{SW}" height="{SH}" fill="#fcfcf9"/><rect width="{SW}" height="{SH}" fill="url(#sgrid)"/>')
    s.append(f'<rect x="16" y="16" width="{SW-32}" height="{SH-32}" fill="none" stroke="{INK}" stroke-width="2"/>')
    s.append(txt(36, 46, "YUCATAN · Esquema Elétrico da Estação (referenciado à protoboard MB-102)", 21, INK, anchor="start", weight="800"))
    s.append(txt(36, 68, "Pluviometria direta via Reed Switch (sem amplificador HX711). Trilho Superior (+5V / GND 5V) · Trilho Inferior (+3V3 / GND 3V3).",
                 11.5, "#475569", anchor="start", weight="500"))

    # ---------------- ESP32 ----------------
    ex1, ex2, ey1, ey2 = 640, 880, 245, 785
    s.append(block(ex1, ey1, ex2, ey2, "ESP32 DevKit V1", "DOIT · 30 pinos · ESP-WROOM-32", "#111827", 1))
    s.append(txt((ex1 + ex2) / 2, ey2 - 34, "Protoboard: colunas 3–17", 10.5, "#0369a1", weight="600", family="Consolas, monospace"))
    s.append(txt((ex1 + ex2) / 2, ey2 - 18, "pinos nas linhas b (sup.) e i (inf.)", 10.5, "#0369a1", weight="600", family="Consolas, monospace"))
    L = [(330, "VIN (5V USB)"), (380, "GND (Sup)"), (560, "GPIO35 · ADC1_CH7"), (640, "GPIO34 · DO LDR")]
    R = [(330, "3V3 (Saída)"), (380, "GND (Inf)"), (460, "GPIO22 · SCL"), (510, "GPIO21 · SDA"), (590, "GPIO17 · TX2"),
         (670, "GPIO16 · RX2 (Reed Pluv)")]
    for y, t in L:
        s.append(sline([(ex1, y), (600, y)]))
        s.append(pinlab(ex1 + 8, y, t, "start"))
    for y, t in R:
        s.append(sline([(ex2, y), (920, y)]))
        s.append(pinlab(ex2 - 8, y, t, "end"))
    
    # Alimentação do ESP32
    s.append(netlabel(596, 330, "+5V", "#dc2626", "end", 2))
    s.append(bbtag(604, 320, "a3", "start"))
    s.append(txt(590, 312, "VIN (Alim. Trilho Sup. +5V)", 9.5, "#dc2626", anchor="end", weight="600"))
    s.append(sline([(600, 380), (600, 400)], step=2)); s.append(gnd(600, 400, 2))
    s.append(bbtag(608, 372, "a4 (GND Sup)"))
    
    s.append(netlabel(924, 330, "+3V3", "#ea580c", "start", 2))
    s.append(bbtag(916, 320, "j3", "end"))
    s.append(txt(930, 312, "3V3 (Alim. Trilho Inf. +3V3)", 9.5, "#ea580c", anchor="start", weight="600"))
    s.append(sline([(920, 380), (920, 400)], step=2)); s.append(gnd(920, 400, 2))
    s.append(bbtag(912, 372, "j4 (GND Inf)", "end"))

    # ---------------- MQ-135 + Divisor 10k/20k (5V) ----------------
    s.append(block(130, 240, 330, 420, "MQ-135", "qualidade do ar · módulo 5V", "#1d4ed8", 7))
    s.append(sline([(200, 240), (200, 212)], step=7)); s.append(netlabel(200, 200, "+5V", "#dc2626", step=7))
    s.append(pinlab(200, 252, "VCC", "middle"))
    s.append(sline([(200, 420), (200, 440)], step=7)); s.append(gnd(200, 440, 7))
    s.append(pinlab(200, 410, "GND (Sup)", "middle"))
    s.append(pinlab(322, 320, "DO", "end")); s.append(sline([(330, 320), (352, 320)]))
    s.append(f'<path d="M346,314 l12,12 M358,314 l-12,12" stroke="#94a3b8" stroke-width="2"/>')
    s.append(txt(366, 324, "n/c", 10, "#94a3b8", anchor="start"))
    s.append(pinlab(322, 370, "AO", "end"))
    s.append(f'<g class="net" data-step="7">{sline([(330, 370), (360, 370)])}{zig_h(360, 430, 370)}{sline([(430, 370), (460, 370)])}'
             f'{dot(460, 370)}{zig_v(460, 395, 465)}{sline([(460, 370), (460, 395)])}{sline([(460, 465), (460, 485)])}'
             f'{sline([(460, 370), (535, 370), (535, 560), (600, 560)], "#1e88e5", 2.6)}</g>')
    s.append(gnd(460, 485, 7))
    s.append(txt(395, 352, "R1 10 kΩ", 11, INK, weight="700")); s.append(bbtag(395, 392, "b48→b52", "middle"))
    # R2 labels posicionados à esquerda de R2 para nunca colidir com o fio azul da direita
    s.append(txt(445, 420, "R2 20 kΩ", 11, INK, anchor="end", weight="700"))
    s.append(bbtag(445, 436, "c52→c56", "end"))
    s.append(bbtag(445, 452, "a56→GND Sup", "end"))
    s.append(bbtag(130, 216, "e45–e48", "start"))
    s.append(txt(544, 465, "≤ 3,3 V (ADC1)", 10, "#1e88e5", anchor="start", weight="700"))
    s.append(bbtag(604, 550, "a13"))
    s.append(bbtag(468, 360, "a52→a13", "start"))
    s.append(txt(130, 492, "AO pode atingir 5 V → divisor 10k/20k para o ADC1", 10, "#b91c1c", anchor="start", weight="700"))
    s.append(txt(130, 508, "GND do divisor retorna no TRILHO SUPERIOR (tn56)", 10, "#1e40af", anchor="start", weight="600"))

    # ---------------- MÓDULO LDR DIGITAL (LM393) ----------------
    s.append(block(130, 580, 370, 750, "Módulo LDR Digital", "LM393 · saída digital D0 (Active-Low)", "#ea580c", 5))
    s.append(sline([(210, 580), (210, 558)], step=5)); s.append(netlabel(210, 546, "+3V3", "#ea580c", step=5))
    s.append(pinlab(210, 594, "VCC", "middle"))
    s.append(sline([(210, 750), (210, 770)], step=5)); s.append(gnd(210, 770, 5))
    s.append(pinlab(210, 738, "GND (Inf)", "middle"))
    s.append(pinlab(362, 660, "DO", "end"))
    s.append(f'<g class="net" data-step="5">{sline([(370, 660), (450, 660), (450, 640), (600, 640)], "#ffb300", 2.6)}</g>')
    s.append(bbtag(376, 650, "i23 / f23", "start"))
    s.append(bbtag(604, 630, "a14"))
    s.append(txt(250, 632, "Trimpot Limiar", 9.5, "#475569", weight="600"))
    s.append(txt(250, 648, "Comparador LM393", 9.5, "#475569", weight="600"))
    s.append(bbtag(130, 775, "f21–f23 (VCC GND DO) · dispensa resistores externos", "start"))
    s.append(txt(130, 792, "Claro: DO = LOW (~0V)  |  Escuro: DO = HIGH (~3,3V)", 10, "#475569", anchor="start", weight="500"))

    # ---------------- BMP280 ----------------
    s.append(block(1100, 240, 1290, 400, "BMP280", "I²C · endereço 0x76", "#7e22ce", 3))
    s.append(sline([(1150, 240), (1150, 218)], step=3)); s.append(netlabel(1150, 206, "+3V3", "#ea580c", step=3))
    s.append(pinlab(1150, 254, "VCC", "middle"))
    s.append(sline([(1150, 400), (1150, 420)], step=3)); s.append(gnd(1150, 420, 3)); s.append(pinlab(1150, 388, "GND", "middle"))
    s.append(sline([(1240, 400), (1240, 420)], step=3)); s.append(gnd(1240, 420, 3)); s.append(pinlab(1240, 388, "SDO", "middle"))
    s.append(pinlab(1108, 290, "SCL", "start")); s.append(pinlab(1108, 340, "SDA", "start"))
    s.append(pinlab(1282, 330, "CSB", "end")); s.append(txt(1300, 334, "n/c (pull-up interno)", 9.5, "#94a3b8", anchor="start"))
    s.append(f'<g class="net" data-step="3">{sline([(920, 460), (980, 460), (980, 290), (1100, 290)], "#ca8a04", 2.6)}'
             f'{sline([(920, 510), (950, 510), (950, 340), (1100, 340)], "#16a34a", 2.6)}</g>')
    s.append(bbtag(916, 452, "j16", "end")); s.append(bbtag(916, 502, "j13", "end"))
    s.append(bbtag(1030, 282, "i31")); s.append(bbtag(1030, 332, "i32"))
    # SDO note à direita do pino para não colidir com o DHT22 abaixo
    s.append(bbtag(1255, 415, "SDO no GND (0x76)", "start"))
    s.append(bbtag(1255, 429, "f29–f34", "start"))

    # ---------------- DHT22 ----------------
    s.append(block(1100, 515, 1290, 615, "DHT22", "AM2302 · 1-Wire Digital", "#475569", 4))
    s.append(sline([(1160, 515), (1160, 492)], step=4)); s.append(netlabel(1160, 480, "+3V3", "#ea580c", step=4))
    s.append(pinlab(1160, 528, "VCC", "middle"))
    s.append(sline([(1160, 615), (1160, 635)], step=4)); s.append(gnd(1160, 635, 4)); s.append(pinlab(1160, 604, "GND", "middle"))
    s.append(pinlab(1108, 565, "DATA", "start"))
    s.append(f'<g class="net" data-step="4">{sline([(920, 590), (1010, 590), (1010, 565), (1100, 565)], "#64748b", 2.6)}{dot(1040, 565)}'
             f'{sline([(1040, 565), (1040, 550)])}{zig_v(1040, 485, 550)}{sline([(1040, 485), (1040, 460)])}</g>')
    s.append(netlabel(1040, 448, "+3V3", "#ea580c", step=4))
    s.append(txt(1040, 466, "R_pull 10 kΩ", 10, INK, anchor="middle", weight="700"))
    s.append(bbtag(1040, 478, "h38→h42", "middle"))
    s.append(bbtag(916, 582, "j9", "end")); s.append(bbtag(970, 582, "i38"))
    s.append(bbtag(1296, 565, "f37–f40", "start"))

    # ---------------- PLUVIÔMETRO: CAÇAMBA BASCULANTE (REED SWITCH) ----------------
    s.append(block(1040, 675, 1540, 880, "Pluviômetro de Caçamba Basculante", "Sensor Magnético Reed Switch · Caçamba Basculante (Sem HX711)", "#0284c7", 6))
    
    # Rótulos dos terminais posicionados ACIMA das linhas (evita fio cortando texto)
    s.append(txt(1055, 764, "Sinal (Reed)", 10.5, INK, anchor="start", weight="700"))
    s.append(bbtag(1055, 777, "f58 → i58 (Perna 1)", "start"))
    s.append(txt(1055, 824, "GND (Reed)", 10.5, INK, anchor="start", weight="700"))
    s.append(bbtag(1055, 837, "f62 → j62 (Perna 2)", "start"))
    
    # Símbolo da ampola reed switch com o ímã móvel
    s.append(f'<g class="net" data-step="6">'
             f'{sline([(920, 670), (970, 670), (970, 788), (1140, 788)], "#0284c7", 2.6)}'
             f'<circle cx="1140" cy="788" r="3.5" fill="{INK}"/><circle cx="1185" cy="788" r="3.5" fill="{INK}"/>'
             f'<line x1="1140" y1="788" x2="1182" y2="775" stroke="{INK}" stroke-width="2.6" stroke-linecap="round"/>'
             f'<rect x="1126" y="770" width="76" height="34" rx="7" fill="#a7f3d0" fill-opacity=".35" stroke="#0284c7" stroke-dasharray="3,3"/>'
             # Ímã na caçamba móvel (com folga vertical segura da lâmina e do subtítulo)
             f'<rect x="1150" y="744" width="12" height="14" rx="2" fill="#ef4444" stroke="#b91c1c" stroke-width="1"/>'
             f'<rect x="1162" y="744" width="12" height="14" rx="2" fill="#3b82f6" stroke="#1d4ed8" stroke-width="1"/>'
             f'<path d="M1144,750 C1150,740 1174,740 1180,750" fill="none" stroke="#64748b" stroke-width="1.2" stroke-dasharray="2,2"/>'
             f'{sline([(1185, 788), (1215, 788), (1215, 848), (1040, 848)])}'
             f'{sline([(1040, 848), (1010, 848), (1010, 868)])}</g>')
    s.append(gnd(1010, 868, 6))
    s.append(txt(1162, 736, "Ímã na Báscula", 9, "#b91c1c", anchor="middle", weight="700"))
    s.append(bbtag(916, 662, "j8 (GPIO16)", "end"))

    # Card de Especificações Técnicas (isolado no lado direito)
    s.append(f'<rect x="1245" y="736" width="280" height="130" rx="6" fill="#fff" stroke="#93c5fd" stroke-width="1.2"/>')
    s.append(txt(1258, 755, "FUNCIONAMENTO DO PULSO", 10, "#0369a1", anchor="start", weight="800"))
    s.append(txt(1258, 776, "• 1 báscula = 0,318 mm de chuva", 10.5, "#0f172a", anchor="start", weight="700"))
    s.append(txt(1258, 797, "• ESP32: pinMode(16, INPUT_PULLUP)", 9.8, "#334155", anchor="start", weight="600"))
    s.append(txt(1258, 818, "• Leitura a cada 5 ms (debounce 20 ms)", 9.8, "#334155", anchor="start", weight="600"))
    s.append(txt(1258, 839, "• Ampola pura de 2 pernas (sem placa/VCC)", 10, "#15803d", anchor="start", weight="700"))
    s.append(txt(1258, 856, "• Fecha ou abre com o GND a cada báscula", 9, "#64748b", anchor="start", weight="500"))

    # ---------------- notas / carimbo ----------------
    s.append(f'<rect x="32" y="890" width="1030" height="116" rx="6" fill="#fff" stroke="#cbd5e1"/>')
    notes = [
        "1. PLUVIÔMETRO BASCULANTE (SEM HX711): Opera diretamente por pulsos mecânicos/magnéticos no GPIO 16 via Reed Switch.",
        "2. COERÊNCIA DE MALHA: Sensores de 3,3V fecham terra no Trilho Inferior; o MQ-135 (5V) fecha terra no Trilho Superior.",
        "3. MÓDULO LDR DIGITAL: Possui comparador LM393 e trimpot interno. Conecta diretamente no GPIO34 (Active-Low).",
        "4. DIVISOR DO MQ-135: R1 (10k) e R2 (20k) limitam a saída analógica em ≤ 3,3V, com terra retornando em tn56 (Trilho Superior).",
        "5. ADC1 SEGURO: Entradas analógicas e digitais sensíveis ficam no ADC1 (GPIO34 e GPIO35), imunes ao Wi-Fi.",
    ]
    for i, n in enumerate(notes):
        s.append(txt(50, 912 + i * 20, n, 10.8, INK, anchor="start", weight="500"))
    
    s.append(f'<rect x="1080" y="890" width="490" height="116" fill="#fff" stroke="{INK}" stroke-width="1.6"/>')
    s.append(f'<line x1="1080" y1="925" x2="1570" y2="925" stroke="{INK}"/><line x1="1330" y1="925" x2="1330" y2="1006" stroke="{INK}"/>')
    s.append(txt(1095, 915, "PROJETO YUCATAN · Estação Meteorológica IoT (UNIP PD2)", 11, INK, anchor="start", weight="800"))
    s.append(txt(1095, 948, "Esquema Elétrico com Referências Protoboard", 10.5, INK, anchor="start"))
    s.append(txt(1095, 970, "Autor: Matheus Nunes da Silva", 10.5, INK, anchor="start", weight="600"))
    s.append(txt(1095, 992, "Orientação: Faculdade UNIP Sorocaba", 9.5, "#64748b", anchor="start"))
    s.append(txt(1345, 948, "Reed Switch Puro (Sem Placa)", 10.5, "#0284c7", anchor="start", weight="700"))
    s.append(txt(1345, 970, "Rev. D (Pluviômetro Direto) · 2026-11", 10.5, INK, anchor="start"))
    s.append(txt(1345, 992, "Compatível com MB-102 (830 furos)", 9.5, "#15803d", anchor="start", weight="600"))
    s.append("</svg>")
    return "".join(s)


# =============================================================================
# HTML interativo
# =============================================================================
STEPS = [
    (1, "Encaixar o ESP32", "Coloque o ESP32 DevKit V1 com a USB virada para a ESQUERDA, ocupando as colunas 3 a 17. "
        "A fileira de cima de pinos entra na linha <b>b</b> e a de baixo na linha <b>i</b>. Sobram os furos <b>a</b> e <b>j</b> para os jumpers.",
     ["ESP32 → colunas 3–17, linhas b / i"]),
    (2, "Alimentação dos trilhos", "Trilho SUPERIOR vira 5V / GND (5V). Trilho INFERIOR vira 3,3V / GND (3V3). Cargas de cada tensão retornam no seu respectivo trilho de terra.",
     ["a3 (VIN) → trilho sup. + (5V)", "a4 (GND) → trilho sup. − (GND 5V)", "j3 (3V3) → trilho inf. + (3,3V)", "j4 (GND) → trilho inf. − (GND 3V3)"]),
    (3, "BMP280 (pressão e temp)", "Módulo nas colunas 29–34, linha f (VCC GND SCL SDA CSB SDO). Alimentado em 3,3V e terra ambos no trilho inferior.",
     ["j29 → +3V3 (Trilho Inf)", "j30 → GND (Trilho Inf)", "j34 (SDO) → GND (Trilho Inf, fixa 0x76)", "i31 (SCL) ↔ j16 (GPIO22)", "i32 (SDA) ↔ j13 (GPIO21)"]),
    (4, "DHT22 (temp./umidade)", "Sensor nas colunas 37–40, linha f (VCC, DATA, NC, GND). Resistor de pull-up 10 kΩ de h38 a h42.",
     ["j37 → +3V3 (Trilho Inf)", "j40 → GND (Trilho Inf)", "j42 → +3V3 (pull-up)", "R 10k: h38 → h42", "i38 (DATA) ↔ j9 (GPIO17)"]),
    (5, "Módulo LDR Digital (luz)", "Módulo LM393 nas colunas 21–23, linha f (VCC, GND, DO). Dispensa resistores externos. VCC e GND no trilho inferior (mesmo lado de origem!).",
     ["j21 (VCC) → trilho inf. + (3,3V)", "j22 (GND) → trilho inf. − (GND)", "i23 (DO) ↔ a14 (GPIO34 / Active-Low)"]),
    (6, "Pluviômetro (Ampola Reed Switch de Vidro)", "Tubo de vidro com 2 arames axiais (contato seco puro, sem placa e sem polaridade). Dobre delicadamente os dois arames a 90° e espete na protoboard entre f58 e f62. Perna 1 (coluna 58) vai para o GPIO16 do ESP32 (j8) com INPUT_PULLUP interno. Perna 2 (coluna 62) vai direto para o GND no trilho inferior (bn62). Pode inverter as pernas livremente!",
     ["Espetar ampola de vidro: perna esquerda em f58 e perna direita em f62", "i58 (Perna 1) ↔ j8 (GPIO16 com INPUT_PULLUP)", "j62 (Perna 2) → bn62 (GND Trilho Inf)", "Teste de bancada: aproxime qualquer ímã do tubinho de vidro para contar pulso!"]),
    (7, "MQ-135 + divisor (gás)", "Módulo nas colunas 45–48, linha e (VCC GND DO AO). Aquecedor consome 5V e o GND do módulo e do divisor retornam no trilho SUPERIOR de 5V.",
     ["a45 → trilho sup. + (5V)", "a46 → trilho sup. − (GND 5V)", "R1 10k: b48 → b52", "R2 20k: c52 → c56", "a56 → trilho sup. − (GND 5V)", "a52 ↔ a13 (GPIO35)"]),
]

TABLE = [
    (2, "ESP32", "VIN", "a3", "Trilho sup. +", "5V (USB)"),
    (2, "ESP32", "GND (Sup)", "a4", "Trilho sup. −", "GND 5V (retorno MQ-135)"),
    (2, "ESP32", "3V3", "j3", "Trilho inf. +", "3,3V (alimenta sensores 3V3)"),
    (2, "ESP32", "GND (Inf)", "j4", "Trilho inf. −", "GND 3V3 (retorno sensores 3V3)"),
    (3, "BMP280", "VCC", "f29 → j29", "Trilho inf. +", "3,3V"),
    (3, "BMP280", "GND", "f30 → j30", "Trilho inf. −", "GND"),
    (3, "BMP280", "SCL", "f31 → i31", "j16 · GPIO22", "I²C"),
    (3, "BMP280", "SDA", "f32 → i32", "j13 · GPIO21", "I²C"),
    (3, "BMP280", "SDO", "f34 → j34", "Trilho inf. −", "addr 0x76"),
    (4, "DHT22", "VCC", "f37 → j37", "Trilho inf. +", "3,3V"),
    (4, "DHT22", "DATA", "f38 → i38", "j9 · GPIO17", "1-Wire + pull-up 10k (h38→h42, j42→+3V3)"),
    (4, "DHT22", "GND", "f40 → j40", "Trilho inf. −", "GND"),
    (5, "Módulo LDR", "VCC", "f21 → j21", "Trilho inf. +", "3,3V (mesmo trilho de origem)"),
    (5, "Módulo LDR", "GND", "f22 → j22", "Trilho inf. −", "GND (mesmo trilho de origem)"),
    (5, "Módulo LDR", "DO", "f23 → i23", "a14 · GPIO34", "Digital LM393 (Active-Low: LOW=Claro)"),
    (6, "Reed Switch (Vidro)", "Perna 1 (Sinal)", "f58 → i58", "j8 · GPIO16", "Cada mudança = 1 basculada (INPUT_PULLUP interno)"),
    (6, "Reed Switch (Vidro)", "Perna 2 (GND)", "f62 → j62", "Trilho inf. − (bn62)", "GND no trilho inferior (Sem polaridade)"),
    (7, "MQ-135", "VCC", "e45 → a45", "Trilho sup. +", "5V (aquecedor)"),
    (7, "MQ-135", "GND", "e46 → a46", "Trilho sup. −", "GND (mesmo trilho superior 5V)"),
    (7, "MQ-135", "AO", "e48 → b48", "R1 10k → nó col.52", "a52 → a13 · GPIO35 (ADC1_CH7)"),
    (7, "MQ-135", "nó divisor", "c52 → c56", "R2 20k, a56 → GND Sup", "≤ 3,3V no GPIO (GND no trilho superior)"),
]

BOM = [
    ("1", "ESP32 DevKit V1 (DOIT, 30 pinos, micro-USB)"),
    ("1", "Protoboard MB-102 830 pontos"),
    ("1", "Sensor de Pressão e Temperatura BMP280 (I2C, GY-BMP280)"),
    ("1", "Sensor de Umidade e Temperatura DHT22 / AM2302"),
    ("1", "Módulo Sensor de Luz LDR Digital (LM393 com saída D0)"),
    ("1", "Ampola Reed Switch Magnética de 2 pernas / Pluviômetro de Caçamba Basculante"),
    ("1", "Módulo Sensor de Gases MQ-135"),
    ("2", "Resistores 10 kΩ (1x pull-up DHT22, 1x divisor R1 MQ-135)"),
    ("1", "Resistor 20 kΩ (divisor R2 MQ-135)"),
    ("~22", "Jumpers macho-macho de cobre"),
    ("1", "Cabo micro-USB de alimentação e dados"),
]


def build_html(bb_svg: str, sch_svg: str) -> str:
    steps_html = "".join(
        f'<li class="step" data-step="{n}"><label><input type="checkbox" data-step="{n}"><span class="num">{n}</span>'
        f'<span class="st">{t}</span></label><p>{d}</p><ul>{"".join(f"<li><code>{x}</code></li>" for x in items)}</ul></li>'
        for n, t, d, items in STEPS
    )
    rows = "".join(
        f'<tr data-step="{st}"><td>{a}</td><td><b>{b}</b></td><td><code>{c}</code></td><td><code>{d}</code></td><td>{e}</td></tr>'
        for st, a, b, c, d, e in TABLE
    )
    bom = "".join(f"<li><b>{q}×</b> {n}</li>" for q, n in BOM)
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Yucatan · Guia de Montagem na Protoboard</title>
<style>
:root{{--bg:#0f1720;--card:#16212d;--line:#2a3a4c;--txt:#e6edf3;--mut:#93a7bb;--acc:#38bdf8;--ok:#22c55e;--warn:#f59e0b;--bad:#ef4444}}
*{{box-sizing:border-box}}body{{margin:0;font-family:Segoe UI,Arial,sans-serif;background:var(--bg);color:var(--txt)}}
header{{padding:22px 28px;border-bottom:1px solid var(--line);background:linear-gradient(90deg,#0f1720,#132235)}}
h1{{margin:0;font-size:24px}}header p{{margin:6px 0 0;color:var(--mut)}}
.mobile-tip{{margin-top:10px;font-size:13px;color:var(--acc);background:#0c2238;padding:8px 12px;border-radius:6px;display:inline-block}}
.wrap{{display:grid;grid-template-columns:380px 1fr;gap:18px;padding:18px 22px}}
@media(max-width:1100px){{.wrap{{grid-template-columns:1fr}}}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px}}
.card h2{{margin:0 0 10px;font-size:16px;color:var(--acc)}}
ol.steps{{list-style:none;margin:0;padding:0}}
.step{{border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin-bottom:10px;cursor:pointer;transition:.15s}}
.step:hover{{border-color:var(--acc)}}.step.active{{border-color:var(--acc);background:#11283a}}
.step.done .st{{text-decoration:line-through;color:var(--ok)}}
.step label{{display:flex;align-items:center;gap:8px;cursor:pointer}}
.num{{background:var(--acc);color:#04202f;font-weight:800;border-radius:50%;width:22px;height:22px;display:inline-flex;align-items:center;justify-content:center;font-size:12px}}
.st{{font-weight:700}}.step p{{margin:6px 0;color:var(--mut);font-size:13px;line-height:1.4}}
.step ul{{margin:4px 0 0;padding-left:18px;font-size:12.5px}}.step li{{margin:2px 0}}
code{{background:#0b131b;border:1px solid #233243;border-radius:5px;padding:1px 5px;color:#a5d8ff;font-family:Consolas,monospace;font-size:12px}}
.tabs{{display:flex;gap:8px;margin-bottom:10px;flex-wrap:wrap}}
.tabs button{{background:#0b131b;border:1px solid var(--line);color:var(--txt);padding:8px 14px;border-radius:8px;cursor:pointer;font-weight:600}}
.tabs button.on{{background:var(--acc);color:#04202f;border-color:var(--acc)}}
.tools{{margin-left:auto;display:flex;gap:6px}}
.view{{display:none;overflow:auto;border-radius:10px;border:1px solid var(--line);background:#0b131b}}.view.on{{display:block}}
.view svg{{display:block;width:100%;height:auto;min-width:900px}}
.view.zoom svg{{width:180%}}
svg .wire,svg .part,svg .net{{transition:opacity .2s}}
.focus svg [data-step]{{opacity:.12}}.focus svg [data-step].on{{opacity:1}}
svg .wire:hover path:nth-child(2){{stroke-width:7}}
table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{border-bottom:1px solid var(--line);padding:7px 8px;text-align:left}}
th{{color:var(--mut);font-weight:600}}tbody tr{{cursor:pointer}}tbody tr:hover,tbody tr.on{{background:#11283a}}
.grid2{{display:grid;grid-template-columns:1fr 1fr;gap:18px;padding:0 22px 22px}}@media(max-width:1100px){{.grid2{{grid-template-columns:1fr}}}}
.alert{{border-left:4px solid var(--warn);background:#2a2110;padding:10px 12px;border-radius:6px;margin:8px 0;font-size:13.5px;line-height:1.45}}
.alert.bad{{border-color:var(--bad);background:#2a1414}}.alert.ok{{border-color:var(--ok);background:#0f2a1a}}
pre{{background:#0b131b;border:1px solid var(--line);border-radius:8px;padding:12px;overflow:auto;font-size:12.5px;color:#cde7ff}}
.legend{{display:flex;flex-wrap:wrap;gap:10px;font-size:12.5px;color:var(--mut);margin-top:10px}}
.legend span{{display:inline-flex;align-items:center;gap:6px}}
.legend span::before{{content:"";display:inline-block;width:18px;height:5px;border-radius:3px;background:var(--c)}}
.progress{{height:8px;background:#0b131b;border-radius:6px;overflow:hidden;margin:6px 0 14px}}.progress div{{height:100%;background:var(--ok);width:0;transition:.3s}}
.hint{{color:var(--mut);font-size:12.5px;margin:6px 0 0}}
</style></head><body>
<header><h1>🌦️ Yucatan · Guia de Montagem na Protoboard</h1>
<p>ESP32 DevKit V1 + BMP280 · DHT22 · Módulo LDR Digital · Pluviômetro Reed Switch · MQ-135 - Protoboard MB-102 (830 pontos)</p>
<div class="mobile-tip">🔄 <b>Dica no Celular:</b> Gire o aparelho deitado (horizontal) para ver a protoboard inteira com máxima área útil!</div>
</header>

<div class="wrap">
  <aside class="card">
    <h2>Passo a passo</h2>
    <div class="progress"><div id="bar"></div></div>
    <ol class="steps">{steps_html}</ol>
    <button id="all" class="tabs" style="all:unset;cursor:pointer;color:var(--acc);font-size:13px">↺ Mostrar tudo</button>
    <p class="hint">Clique num passo para destacar só os fios dele. Marque a caixa quando terminar (fica salvo no navegador).</p>
  </aside>
  <main class="card">
    <div class="tabs">
      <button class="on" data-view="bb">🧩 Protoboard (estilo Wokwi)</button>
      <button data-view="sch">📐 Esquema elétrico</button>
      <div class="tools"><button id="zoom">🔍 Zoom</button><button id="dl">⬇️ Baixar SVG</button></div>
    </div>
    <div id="v-bb" class="view on">{bb_svg}</div>
    <div id="v-sch" class="view">{sch_svg}</div>
    <div class="legend">
      <span style="--c:#e53935">+5V</span><span style="--c:#fb8c00">+3V3</span><span style="--c:#212121;">GND</span>
      <span style="--c:#fdd835">SCL GPIO22</span><span style="--c:#43a047">SDA GPIO21</span><span style="--c:#eceff1">DHT GPIO17</span>
      <span style="--c:#ffb300">LDR DO GPIO34</span><span style="--c:#00e5ff">Pluviômetro Reed GPIO16</span><span style="--c:#1e88e5">MQ-135 GPIO35</span>
    </div>
    <p class="hint">Passe o mouse sobre um fio para ver de onde ele sai e para onde vai. Coordenada = <b>linha + coluna</b> (ex.: <code>a14</code> = linha a, coluna 14).</p>
  </main>
</div>

<div class="grid2">
  <section class="card"><h2>Tabela de ligações (furo a furo)</h2>
    <div class="table-wrap"><table><thead><tr><th>Componente</th><th>Pino</th><th>Furo</th><th>Vai para</th><th>Obs.</th></tr></thead><tbody>{rows}</tbody></table></div>
  </section>
  <section class="card"><h2>Antes de ligar o USB (Regras Críticas)</h2>
    <div class="alert ok"><b>Coerência de Malha:</b> Os sensores de 3,3V pegam VCC no trilho inferior e descarregam seu GND no trilho inferior. O MQ-135 (5V) pega VCC no trilho superior e descarrega seu GND no trilho superior. Nunca cruze corrente de um trilho para outro!</div>
    <div class="alert bad"><b>5V ≠ 3,3V:</b> O trilho de cima (+5V) nunca pode ser conectado ao de baixo (+3V3). O ESP32 NÃO tolera 5V nos pinos de GPIO.</div>
    <div class="alert ok"><b>Módulo LDR Digital (LM393):</b> O sensor é um módulo integrado com comparador LM393 e trimpot. Dispensa resistor externo de 10k! Conecta VCC em 3,3V, GND no terra inferior e o pino DO no GPIO34 (Active-Low).</div>
    <div class="alert ok"><b>Pluviômetro Reed Switch Direto (Sem HX711):</b> A caçamba basculante possui apenas 2 fios. Conecta entre o GPIO16 e o GND inferior. O ESP32 utiliza <code>INPUT_PULLUP</code> interno. A cada basculada o reed muda de estado (fechado de um lado, aberto do outro), valendo 0,318 mm de precipitação (valor nominal, a calibrar). Dispensa célula de carga, placa HX711 e calibração de balança.</div>
    <div class="alert"><b>MQ-135 e Aquecimento:</b> O sensor MQ-135 necessita de 5V para o filamento de aquecimento (~150mA). A saída AO passa pelo divisor resistivo R1 (10k) e R2 (20k) para que a tensão máxima no GPIO35 não ultrapasse 3,3V. O terra do divisor conecta ao GND do trilho superior.</div>
    <h2 style="margin-top:16px">Lista de material</h2><ul>{bom}</ul>
    <h2 style="margin-top:16px">Pinos no firmware (include/pinout.h)</h2>
<pre>// include/pinout.h - Yucatan (ESP32 DevKit V1)
#define PIN_I2C_SDA         21   // BMP280 SDA
#define PIN_I2C_SCL         22   // BMP280 SCL (addr 0x76)
#define PIN_DHT_DATA        17   // DHT22 DATA (TX2)
#define PIN_PLUVIOMETRO_REED 16  // Reed Switch Pluviômetro (INPUT_PULLUP)
#define CHUVA_MM_POR_PULSO  0.318f // Nominal do CAD: calibrar
#define PIN_LDR_DO          34   // Módulo LDR Digital DO (LM393 Active-Low)
#define PIN_MQ135_ANALOG    35   // MQ-135 AO após divisor 10k/20k</pre>
  </section>
</div>

<script>
const tabs=[...document.querySelectorAll('.tabs button[data-view]')];
tabs.forEach(b=>b.onclick=()=>{{tabs.forEach(x=>x.classList.toggle('on',x===b));
  document.querySelectorAll('.view').forEach(v=>v.classList.toggle('on',v.id==='v-'+b.dataset.view));}});
document.getElementById('zoom').onclick=()=>document.querySelectorAll('.view').forEach(v=>v.classList.toggle('zoom'));
document.getElementById('dl').onclick=()=>{{const v=document.querySelector('.view.on svg');
  const blob=new Blob([v.outerHTML],{{type:'image/svg+xml'}});const a=document.createElement('a');
  a.href=URL.createObjectURL(blob);a.download=(v.id==='svg-bb'?'protoboard':'esquema')+'_yucatan.svg';a.click();}};
const main=document.querySelector('main');let cur=null;
function focus(n){{cur=(cur===n)?null:n;main.classList.toggle('focus',!!cur);
  document.querySelectorAll('svg [data-step]').forEach(e=>e.classList.toggle('on',e.dataset.step==String(cur)));
  document.querySelectorAll('.step').forEach(e=>e.classList.toggle('active',e.dataset.step==String(cur)));
  document.querySelectorAll('tbody tr').forEach(e=>e.classList.toggle('on',e.dataset.step==String(cur)));}}
document.querySelectorAll('.step').forEach(li=>li.addEventListener('click',e=>{{if(e.target.tagName!=='INPUT')focus(+li.dataset.step);}}));
document.querySelectorAll('tbody tr').forEach(tr=>tr.onclick=()=>focus(+tr.dataset.step));
document.getElementById('all').onclick=()=>{{cur=null;focus(null);cur=null;main.classList.remove('focus');}};
const KEY='yucatan-montagem';const saved=JSON.parse(localStorage.getItem(KEY)||'{{}}');
const boxes=[...document.querySelectorAll('.step input')];
function upd(){{const d=boxes.filter(b=>b.checked).length;document.getElementById('bar').style.width=(d/boxes.length*100)+'%';
  boxes.forEach(b=>b.closest('.step').classList.toggle('done',b.checked));}}
boxes.forEach(b=>{{b.checked=!!saved[b.dataset.step];b.onchange=()=>{{saved[b.dataset.step]=b.checked;localStorage.setItem(KEY,JSON.stringify(saved));upd();}};}});upd();
</script></body></html>"""


def main() -> None:
    bb = build_breadboard_svg()
    sch = build_schematic_svg()
    bb_path = OUT / "protoboard_yucatan.svg"
    sch_path = OUT / "esquema_eletrico_yucatan.svg"
    html_path = OUT / "guia_montagem.html"

    bb_path.write_text(bb, encoding="utf-8")
    sch_path.write_text(sch, encoding="utf-8")
    html_path.write_text(build_html(bb, sch), encoding="utf-8")

    # Renderiza PNGs de alta resolução para visualização direta
    try:
        import fitz
        for name in ["protoboard_yucatan", "esquema_eletrico_yucatan"]:
            doc = fitz.open(str(OUT / f"{name}.svg"))
            pix = doc[0].get_pixmap(dpi=150)
            pix.save(str(OUT / f"{name}.png"))
        print("OK (SVGs, HTML e PNGs) ->", OUT)
    except Exception as e:
        print("OK (SVGs e HTML) ->", OUT, f"(PNG fallback: {e})")


if __name__ == "__main__":
    main()
