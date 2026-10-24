"""
Gerador determinístico da documentação de montagem da Estação Yucatan.

Produz (nesta mesma pasta):
  - protoboard_yucatan.svg   -> vista de protoboard estilo Wokwi (furo a furo)
  - esquema_eletrico_yucatan.svg -> esquema elétrico com referências de furos
  - guia_montagem.html       -> guia interativo (passo a passo + destaque de fios)

Tudo é desenhado por coordenadas reais da protoboard MB-102 (830 pontos):
63 colunas, linhas a-e / f-j, trilho superior (+5V / GND) e inferior (+3V3 / GND).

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
W, H = 1760, 900            # canvas da vista de protoboard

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
    "ldr": "#ffb300", "mq": "#1e88e5", "dt": "#8e24aa", "sck": "#00acc1",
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
    lab = [("tp", "+5V  (VIN)", C["5v"]), ("tn", "GND", "#90a4ae"),
           ("bp", "+3V3", C["3v3"]), ("bn", "GND", "#90a4ae")]
    for r, t, col in lab:
        s.append(txt(bx1 - 8, Y(r) + 4, t, 11, col, anchor="end", weight="700"))
    return "".join(s)


def draw_esp32() -> str:
    top = ["VIN", "GND", "D13", "D12", "D14", "D27", "D26", "D25", "D33", "D32", "D35", "D34", "VN", "VP", "EN"]
    bot = ["3V3", "GND", "D15", "D2", "D4", "RX2", "TX2", "D5", "D18", "D19", "D21", "RX0", "TX0", "D22", "D23"]
    used = {"VIN", "GND", "D35", "D34", "3V3", "D4", "RX2", "TX2", "D21", "D22"}
    x1, x2 = X(3) - 3.6 * P, X(17) + 2.6 * P
    y1, y2 = Y("b") - 0.62 * P, Y("i") + 0.62 * P
    s = ['<g class="part" data-step="1"><title>ESP32 DevKit V1 (30 pinos) — colunas 3 a 17, pinos nas linhas b e i</title>']
    # cabo USB
    cy = (y1 + y2) / 2
    s.append(f'<path d="M0,{cy+40} C40,{cy+40} 60,{cy} 98,{cy}" fill="none" stroke="#1a1a1a" stroke-width="11" stroke-linecap="round"/>')
    s.append(f'<rect x="88" y="{cy-11}" width="30" height="22" rx="3" fill="#2a2a2a"/>')
    s.append(f'<rect x="116" y="{cy-7}" width="16" height="14" rx="1.5" fill="#b0b5bb" stroke="#7d8288"/>')
    # PCB
    s.append(f'<rect x="{x1+3}" y="{y1+4}" width="{x2-x1}" height="{y2-y1}" rx="5" fill="#000" opacity=".35"/>')
    s.append(f'<rect x="{x1}" y="{y1}" width="{x2-x1}" height="{y2-y1}" rx="5" fill="#161616" stroke="#3a3a3a"/>')
    # módulo WROOM (blindagem + antena)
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
    s = ['<g class="part" data-step="3"><title>BMP280 (GY-BMP280) — colunas 29 a 34, linha f</title>']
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
    s = ['<g class="part" data-step="4"><title>DHT22 / AM2302 — colunas 37 a 40, linha f</title>']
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


def draw_ldr() -> str:
    (xa, ya), (xb, yb) = hole("c21"), hole("c23")
    cx, cy = (xa + xb) / 2, Y("c") - 1.1 * P
    s = ['<g class="part" data-step="5"><title>LDR (fotoresistor 5 mm) — pernas em c21 e c23</title>']
    for x in (xa, xb):
        s.append(f'<path d="M{x},{ya} L{x},{cy+6}" stroke="#9e9e9e" stroke-width="2.2"/>')
        s.append(f'<circle cx="{x}" cy="{ya}" r="3" fill="#616161"/>')
    s.append(f'<circle cx="{cx+1.5}" cy="{cy+2}" r="15" fill="#000" opacity=".25"/>')
    s.append(f'<circle cx="{cx}" cy="{cy}" r="15" fill="#e8c27a" stroke="#a87d2f" stroke-width="1.5"/>')
    zz = " ".join(f"L{cx-9 + (i % 2) * 18},{cy-8 + i*2.3}" for i in range(1, 8))
    s.append(f'<path d="M{cx-9},{cy-8} {zz}" fill="none" stroke="#b33a1e" stroke-width="1.8"/>')
    s.append(txt(cx, cy - 20, "LDR", 9, "#4e342e", weight="800"))
    s.append("</g>")
    return "".join(s)


def draw_mq135() -> str:
    pins = ["VCC", "GND", "DO", "AO"]
    cx = (X(45) + X(48)) / 2
    x1, x2 = cx - 4 * P, cx + 4 * P
    y1, y2 = Y("e") - 0.7 * P, Y("e") + 12.2 * P
    s = ['<g class="part" data-step="7"><title>MQ-135 (módulo) — colunas 45 a 48, linha e (corpo sobre a metade inferior)</title>']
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
    s.append(txt(cx, y1 + 66, "MQ-135", 12, "#fff", weight="800"))
    s.append(txt(cx, y2 - 22, "Aquece! (~150 mA)", 7.5, "#ffcc80", weight="700"))
    for i, n in enumerate(pins):
        x = X(45 + i)
        s.append(pad(x, Y("e")))
        s.append(txt(x, Y("e") + 16, n, 6.8, "#fff", weight="700"))
    s.append("</g>")
    return "".join(s)


def draw_hx711() -> str:
    pins = ["GND", "DT", "SCK", "VCC"]
    cx = (X(60) + X(63)) / 2
    x1, x2 = cx - 4.15 * P, cx + 4.15 * P
    y1, y2 = Y("f") - 13.2 * P, Y("f") + 0.7 * P
    s = ['<g class="part" data-step="6"><title>HX711 — colunas 60 a 63, linha f (corpo para cima)</title>']
    s.append(f'<rect x="{x1+3}" y="{y1+5}" width="{x2-x1}" height="{y2-y1}" rx="4" fill="#000" opacity=".3"/>')
    s.append(f'<rect x="{x1}" y="{y1}" width="{x2-x1}" height="{y2-y1}" rx="4" fill="#1e7b3c" stroke="#0f5226"/>')
    s.append(f'<rect x="{cx-22}" y="{(y1+y2)/2-30}" width="44" height="60" rx="2" fill="#1b1b1b"/>')
    for k in range(8):
        for sx in (cx - 26, cx + 22):
            s.append(f'<rect x="{sx}" y="{(y1+y2)/2-26+k*7}" width="4" height="3" fill="#bdbdbd"/>')
    s.append(txt(cx, (y1 + y2) / 2 + 3, "HX711", 9, "#ddd", weight="800", extra=f'transform="rotate(-90 {cx} {(y1+y2)/2})"'))
    s.append(txt(cx, (y1 + y2) / 2 + 50, "ADC 24 bits", 7.5, "#c8e6c9"))
    # terminais da célula (topo)
    tl = ["E+", "E−", "A−", "A+", "B−", "B+"]
    for i, n in enumerate(tl):
        x = x1 + 16 + i * 26.5
        s.append(pad(x, y1 + 13))
        s.append(txt(x, y1 + 30, n, 7, "#fff", weight="700"))
    for i, n in enumerate(pins):
        x = X(60 + i)
        s.append(txt(x, Y("f") - 10, n, 6.8, "#fff", weight="700"))
        s.append(pad(x, Y("f")))
    s.append("</g>")
    return "".join(s)


def draw_loadcell() -> str:
    cx = (X(60) + X(63)) / 2
    x1 = cx - 4.15 * P
    ty = Y("f") - 13.2 * P + 13
    s = ['<g class="part" data-step="6"><title>Célula de carga 1 kg (strain gauge) → bornes E+ E− A− A+ do HX711</title>']
    lx1, lx2, ly1, ly2 = 1500, 1735, 98, 172
    cols = [("#e53935", "Vermelho → E+"), ("#212121", "Preto → E−"), ("#f5f5f5", "Branco → A−"), ("#43a047", "Verde → A+")]
    for i, (col, _) in enumerate(cols):
        px = x1 + 16 + i * 26.5
        yy = 112 + i * 15
        d = rpath([(px, ty), (px, yy), (lx1 + 6, yy)], 7)
        s.append(f'<path d="{d}" fill="none" stroke="#000" stroke-opacity=".3" stroke-width="5" transform="translate(1,1.5)"/>')
        s.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round"/>')
    s.append(f'<rect x="{lx1+3}" y="{ly1+5}" width="{lx2-lx1}" height="{ly2-ly1}" rx="4" fill="#000" opacity=".3"/>')
    s.append(f'<rect x="{lx1}" y="{ly1}" width="{lx2-lx1}" height="{ly2-ly1}" rx="4" fill="url(#alu)" stroke="#8c9196"/>')
    s.append(f'<rect x="{lx1+80}" y="{ly1+18}" width="80" height="38" rx="19" fill="#5d636a"/>')
    s.append(f'<rect x="{lx1+50}" y="{ly1+28}" width="140" height="18" rx="9" fill="#5d636a"/>')
    for hx in (lx1 + 18, lx1 + 34, lx2 - 34, lx2 - 18):
        s.append(f'<circle cx="{hx}" cy="{(ly1+ly2)/2}" r="5" fill="#4a4f55"/>')
    s.append(txt((lx1 + lx2) / 2, ly2 + 16, "Célula de carga 1 kg (pluviômetro)", 10, "#cfd8dc", weight="700"))
    for i, (col, t) in enumerate(cols):
        s.append(f'<rect x="{lx1+4+i*58}" y="{ly2+24}" width="10" height="10" rx="2" fill="{col}" stroke="#777"/>')
        s.append(txt(lx1 + 17 + i * 58, ly2 + 33, t.split(" → ")[1], 8.5, "#cfd8dc", anchor="start"))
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
  <linearGradient id="alu" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#e6e9ec"/><stop offset=".5" stop-color="#b9bfc5"/><stop offset="1" stop-color="#d5dade"/>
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
    s.append(txt(24, 62, "ESP32 DevKit V1 (30 pinos) + BMP280 · DHT22 · LDR · HX711 + célula de carga · MQ-135 — vista de cima, furo a furo",
                 12.5, "#9fb3c8", anchor="start", weight="500"))
    s.append(draw_breadboard())

    # ---- componentes (ordem de camadas) ----
    s.append(draw_esp32())
    s.append(draw_bmp280())
    s.append(draw_dht22())
    s.append(draw_mq135())
    s.append(draw_hx711())

    # resistores
    s.append(resistor("h38", "h42", "10k", 4, "R pull-up 10 kΩ do DHT22: h38 → h42 (col. 42 vai ao +3V3)"))
    s.append(resistor("b23", "b27", "10k", 5, "R 10 kΩ do divisor do LDR: b23 → b27 (col. 27 vai ao GND)"))
    s.append(resistor("b48", "b52", "10k", 7, "R1 10 kΩ do divisor do MQ-135: b48 (AO) → b52 (nó)"))
    s.append(resistor("c52", "c56", "20k", 7, "R2 20 kΩ do divisor do MQ-135: c52 (nó) → c56 (col. 56 vai ao GND)"))
    s.append(draw_ldr())

    # ---- fios de alimentação ----
    s.append(jumper("a3", "tp3", C["5v"], 2, "VIN (a3) → trilho superior + (5V)"))
    s.append(jumper("a4", "tn4", C["gnd"], 2, "GND (a4) → trilho superior − (GND)"))
    s.append(jumper("j3", "bp3", C["3v3"], 2, "3V3 (j3) → trilho inferior + (3,3V)"))
    s.append(jumper("j4", "bn4", C["gnd"], 2, "GND (j4) → trilho inferior − (GND)"))

    s.append(jumper("j29", "bp29", C["3v3"], 3, "BMP280 VCC (j29) → +3V3"))
    s.append(jumper("j30", "bn30", C["gnd"], 3, "BMP280 GND (j30) → GND"))
    s.append(jumper("j34", "bn34", C["gnd"], 3, "BMP280 SDO (j34) → GND  (fixa endereço 0x76)"))

    s.append(jumper("j37", "bp37", C["3v3"], 4, "DHT22 VCC (j37) → +3V3"))
    s.append(jumper("j40", "bn40", C["gnd"], 4, "DHT22 GND (j40) → GND"))
    s.append(jumper("j42", "bp42", C["3v3"], 4, "Pull-up: coluna 42 (j42) → +3V3"))

    s.append(wire([hole("d21"), hole("bp21")], C["3v3"], 5, "LDR: d21 → trilho inferior + (3,3V)"))
    s.append(jumper("a27", "tn27", C["gnd"], 5, "Divisor LDR: a27 → GND"))

    s.append(jumper("j60", "bn60", C["gnd"], 6, "HX711 GND (j60) → GND"))
    s.append(jumper("j63", "bp63", C["3v3"], 6, "HX711 VCC (j63) → +3V3"))

    s.append(jumper("a45", "tp45", C["5v"], 7, "MQ-135 VCC (a45) → +5V"))
    s.append(jumper("a46", "tn46", C["gnd"], 7, "MQ-135 GND (a46) → GND"))
    s.append(jumper("a56", "tn56", C["gnd"], 7, "Divisor MQ-135: a56 → GND"))

    # ---- fios de sinal (rotas ortogonais em "pistas") ----
    lane_top = {"ldr": Y(-5.5), "mq": Y(-6.6)}
    s.append(wire([hole("a23"), (X(23), lane_top["ldr"]), (X(14), lane_top["ldr"]), hole("a14")],
                  C["ldr"], 5, "LDR sinal: a23 → a14 (GPIO34 / ADC1_CH6)"))
    s.append(wire([hole("a52"), (X(52), lane_top["mq"]), (X(13), lane_top["mq"]), hole("a13")],
                  C["mq"], 7, "MQ-135 (após divisor): a52 → a13 (GPIO35 / ADC1_CH7)"))

    L = [Y(17.6), Y(18.4), Y(19.2), Y(20.0), Y(20.8)]
    s.append(wire([hole("j16"), (X(16), L[0]), (X(31), L[0]), hole("i31")], C["scl"], 3, "SCL: j16 (GPIO22) → i31 (BMP280 SCL)"))
    s.append(wire([hole("j13"), (X(13), L[1]), (X(32), L[1]), hole("i32")], C["sda"], 3, "SDA: j13 (GPIO21) → i32 (BMP280 SDA)"))
    s.append(wire([hole("j9"), (X(9), L[2]), (X(38), L[2]), hole("i38")], C["dht"], 4, "DATA: j9 (GPIO17/TX2) → i38 (DHT22 DATA)"))
    s.append(wire([hole("j8"), (X(8), L[3]), (X(61), L[3]), hole("i61")], C["dt"], 6, "DT: j8 (GPIO16/RX2) → i61 (HX711 DT)"))
    s.append(wire([hole("j7"), (X(7), L[4]), (X(62), L[4]), hole("i62")], C["sck"], 6, "SCK: j7 (GPIO4) → i62 (HX711 SCK)"))

    s.append(draw_loadcell())

    # ---- legenda ----
    ly = 812
    s.append(f'<rect x="20" y="{ly-22}" width="{W-40}" height="76" rx="10" fill="#16202b" stroke="#2f4255"/>')
    items = [(C["5v"], "+5V (VIN/USB)"), (C["3v3"], "+3V3"), (C["gnd"], "GND"), (C["scl"], "SCL · GPIO22"),
             (C["sda"], "SDA · GPIO21"), (C["dht"], "DHT · GPIO17"), (C["ldr"], "LDR · GPIO34"),
             (C["mq"], "MQ-135 · GPIO35"), (C["dt"], "HX711 DT · GPIO16"), (C["sck"], "HX711 SCK · GPIO4")]
    for i, (col, t) in enumerate(items):
        x = 40 + i * 170
        s.append(f'<line x1="{x}" y1="{ly}" x2="{x+28}" y2="{ly}" stroke="{col}" stroke-width="6" stroke-linecap="round"/>')
        if col == C["gnd"]:
            s.append(f'<line x1="{x}" y1="{ly}" x2="{x+28}" y2="{ly}" stroke="#777" stroke-width="1"/>')
        s.append(txt(x + 36, ly + 4, t, 11, "#dbe5ef", anchor="start", weight="600"))
    s.append(txt(40, ly + 32, "Trilho SUPERIOR = +5V / GND  ·  Trilho INFERIOR = +3V3 / GND  ·  Pinos do ESP32 nas linhas b e i (furos livres: a e j)  ·  "
                 "Coordenada = linha+coluna (ex.: a14)", 11, "#8ea4b9", anchor="start", weight="500"))
    s.append("</svg>")
    return "".join(s)


# =============================================================================
# ESQUEMA ELÉTRICO (com referências de furos da protoboard)
# =============================================================================
SW, SH = 1600, 1010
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
    return (f'<g class="part" data-step="{step}"><rect x="{x1}" y="{y1}" width="{x2-x1}" height="{y2-y1}" rx="8" fill="{color}" fill-opacity=".10" '
            f'stroke="{color}" stroke-width="2.4"/>' + txt((x1 + x2) / 2, y1 + 22, title, 14, color, weight="800")
            + txt((x1 + x2) / 2, y1 + 38, sub, 10, "#475569", weight="500") + "</g>")


def pinlab(x, y, t, anchor) -> str:
    return txt(x, y + 4, t, 11, INK, anchor=anchor, weight="600")


def build_schematic_svg() -> str:
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SW} {SH}" width="{SW}" height="{SH}" id="svg-sch">']
    s.append("""<defs><pattern id="sgrid" width="20" height="20" patternUnits="userSpaceOnUse">
<path d="M20 0 L0 0 0 20" fill="none" stroke="#e2e8f0" stroke-width=".7"/></pattern></defs>""")
    s.append(f'<rect width="{SW}" height="{SH}" fill="#fcfcf9"/><rect width="{SW}" height="{SH}" fill="url(#sgrid)"/>')
    s.append(f'<rect x="12" y="12" width="{SW-24}" height="{SH-24}" fill="none" stroke="{INK}" stroke-width="2"/>')
    s.append(txt(32, 46, "YUCATAN · Esquema Elétrico da Estação (referenciado à protoboard MB-102)", 21, INK, anchor="start", weight="800"))
    s.append(txt(32, 68, "Etiquetas azuis em fonte mono = furo da protoboard (linha+coluna). Trilho sup.: +5V/GND · Trilho inf.: +3V3/GND.",
                 12, "#475569", anchor="start", weight="500"))

    # ---------------- ESP32 ----------------
    ex1, ex2, ey1, ey2 = 640, 880, 300, 760
    s.append(block(ex1, ey1, ex2, ey2, "ESP32 DevKit V1", "DOIT · 30 pinos · ESP-WROOM-32", "#111827", 1))
    s.append(txt((ex1 + ex2) / 2, ey2 - 40, "Protoboard: colunas 3–17", 10.5, "#0369a1", weight="600", family="Consolas, monospace"))
    s.append(txt((ex1 + ex2) / 2, ey2 - 24, "pinos nas linhas b (sup.) e i (inf.)", 10.5, "#0369a1", weight="600", family="Consolas, monospace"))
    L = [(340, "VIN"), (390, "GND"), (560, "GPIO35 · ADC1_CH7"), (620, "GPIO34 · ADC1_CH6")]
    R = [(340, "3V3"), (390, "GND"), (470, "GPIO22 · SCL"), (520, "GPIO21 · SDA"), (600, "GPIO17 · TX2"),
         (660, "GPIO16 · RX2"), (710, "GPIO4")]
    for y, t in L:
        s.append(sline([(ex1, y), (600, y)]))
        s.append(pinlab(ex1 + 8, y, t, "start"))
    for y, t in R:
        s.append(sline([(ex2, y), (920, y)]))
        s.append(pinlab(ex2 - 8, y, t, "end"))
    # alimentação do ESP
    s.append(netlabel(596, 340, "+5V", "#dc2626", "end", 2))
    s.append(bbtag(604, 332, "a3"))
    s.append(sline([(600, 390), (600, 400)], step=2)); s.append(gnd(600, 400, 2))
    s.append(bbtag(608, 382, "a4"))
    s.append(netlabel(924, 340, "+3V3", "#ea580c", "start", 2))
    s.append(bbtag(916, 332, "j3", "end"))
    s.append(sline([(920, 390), (920, 400)], step=2)); s.append(gnd(920, 400, 2))
    s.append(bbtag(912, 382, "j4", "end"))
    s.append(txt(620, 455, "VIN = 5V da USB → trilho sup. (+)", 10, "#64748b", anchor="end", weight="500"))
    s.append(txt(905, 445, "3V3 → trilho inf. (+)", 10, "#64748b", anchor="start", weight="500"))

    # ---------------- MQ-135 + divisor ----------------
    s.append(block(130, 250, 330, 430, "MQ-135", "qualidade do ar · módulo", "#1d4ed8", 7))
    s.append(sline([(200, 250), (200, 222)], step=7)); s.append(netlabel(200, 210, "+5V", "#dc2626", step=7))
    s.append(pinlab(200, 262, "VCC", "middle"))
    s.append(sline([(200, 430), (200, 450)], step=7)); s.append(gnd(200, 450, 7))
    s.append(pinlab(200, 420, "GND", "middle"))
    s.append(pinlab(322, 330, "DO", "end")); s.append(sline([(330, 330), (352, 330)]))
    s.append(f'<path d="M346,324 l12,12 M358,324 l-12,12" stroke="#94a3b8" stroke-width="2"/>')
    s.append(txt(366, 334, "n/c", 10, "#94a3b8", anchor="start"))
    s.append(pinlab(322, 380, "AO", "end"))
    s.append(f'<g class="net" data-step="7">{sline([(330, 380), (360, 380)])}{zig_h(360, 450, 380)}{sline([(450, 380), (480, 380)])}'
             f'{dot(480, 380)}{zig_v(480, 400, 480)}{sline([(480, 380), (480, 400)])}{sline([(480, 480), (480, 490)])}'
             f'{sline([(480, 380), (560, 380), (560, 560), (600, 560)], "#1e88e5", 2.6)}</g>')
    s.append(gnd(480, 490, 7))
    s.append(txt(405, 366, "R1 10 kΩ", 11, INK, weight="700")); s.append(bbtag(368, 400, "b48→b52"))
    s.append(txt(494, 436, "R2 20 kΩ", 11, INK, anchor="start", weight="700")); s.append(bbtag(494, 452, "c52→c56", "start"))
    s.append(bbtag(494, 468, "c56: a56→GND", "start"))
    s.append(bbtag(130, 246 - 30, "e45–e48", "start"))
    s.append(txt(566, 470, "≤ 3,3 V", 10, "#1e88e5", anchor="start", weight="700"))
    s.append(bbtag(604, 552, "a13"))
    s.append(bbtag(500, 374, "a52→a13", "start"))
    s.append(txt(130, 520, "AO pode chegar a 5 V → divisor 10k/20k", 10, "#b91c1c", anchor="start", weight="700"))
    s.append(txt(130, 534, "V(GPIO35) = AO × 20/(10+20) ≈ 0,667 × AO", 10, "#475569", anchor="start", weight="500"))

    # ---------------- LDR + 10k ----------------
    s.append(f'<g class="net" data-step="5">{sline([(300, 588), (300, 600)])}'
             f'<rect x="290" y="600" width="20" height="70" rx="2" fill="#fff" stroke="{INK}" stroke-width="2.2"/>'
             f'<path d="M262,612 l18,14 M274,628 l6,-2 l-2,-6 M258,630 l18,14 M270,646 l6,-2 l-2,-6" stroke="{INK}" stroke-width="1.8" fill="none"/>'
             f'{sline([(300, 670), (300, 700)])}{dot(300, 700)}{zig_v(300, 710, 790)}{sline([(300, 700), (300, 710)])}{sline([(300, 790), (300, 800)])}'
             f'{sline([(300, 700), (590, 700), (590, 620), (600, 620)], "#ffb300", 2.6)}</g>')
    s.append(netlabel(300, 576, "+3V3", "#ea580c", step=5))
    s.append(gnd(300, 800, 5))
    s.append(txt(318, 632, "LDR", 12, INK, anchor="start", weight="800"))
    s.append(bbtag(318, 648, "c21 / c23", "start"))
    s.append(bbtag(318, 664, "d21→trilho inf.(+)", "start"))
    s.append(txt(318, 752, "R3 10 kΩ", 11, INK, anchor="start", weight="700"))
    s.append(bbtag(318, 768, "b23→b27 · a27→GND", "start"))
    s.append(bbtag(420, 694, "a23→a14", "start"))
    s.append(bbtag(604, 612, "a14"))
    s.append(txt(130, 862, "Mais luz → LDR ↓ resistência → tensão em GPIO34 ↑", 10, "#475569", anchor="start", weight="500"))

    # ---------------- BMP280 ----------------
    s.append(block(1100, 270, 1290, 430, "BMP280", "I²C · endereço 0x76", "#7e22ce", 3))
    s.append(sline([(1150, 270), (1150, 248)], step=3)); s.append(netlabel(1150, 236, "+3V3", "#ea580c", step=3))
    s.append(pinlab(1150, 284, "VCC", "middle"))
    s.append(sline([(1150, 430), (1150, 446)], step=3)); s.append(gnd(1150, 446, 3)); s.append(pinlab(1150, 418, "GND", "middle"))
    s.append(sline([(1240, 430), (1240, 446)], step=3)); s.append(gnd(1240, 446, 3)); s.append(pinlab(1240, 418, "SDO", "middle"))
    s.append(pinlab(1108, 320, "SCL", "start")); s.append(pinlab(1108, 360, "SDA", "start"))
    s.append(pinlab(1282, 350, "CSB", "end")); s.append(txt(1300, 354, "n/c (pull-up no módulo)", 9.5, "#94a3b8", anchor="start"))
    s.append(f'<g class="net" data-step="3">{sline([(920, 470), (1000, 470), (1000, 320), (1100, 320)], "#ca8a04", 2.6)}'
             f'{sline([(920, 520), (1030, 520), (1030, 360), (1100, 360)], "#16a34a", 2.6)}</g>')
    s.append(bbtag(916, 462, "j16", "end")); s.append(bbtag(916, 512, "j13", "end"))
    s.append(bbtag(1040, 314, "i31")); s.append(bbtag(1040, 354, "i32"))
    s.append(bbtag(1100, 482, "f29–f34 · SDO: j34→GND"))

    # ---------------- DHT22 ----------------
    s.append(block(1100, 540, 1290, 630, "DHT22", "AM2302 · 1-Wire", "#475569", 4))
    s.append(sline([(1160, 540), (1160, 522)], step=4)); s.append(netlabel(1160, 510, "+3V3", "#ea580c", step=4))
    s.append(pinlab(1160, 553, "VCC", "middle"))
    s.append(sline([(1160, 630), (1160, 642)], step=4)); s.append(gnd(1160, 642, 4)); s.append(pinlab(1160, 619, "GND", "middle"))
    s.append(pinlab(1108, 600, "DATA", "start"))
    s.append(f'<g class="net" data-step="4">{sline([(920, 600), (1100, 600)], "#64748b", 2.6)}{dot(1060, 600)}'
             f'{sline([(1060, 600), (1060, 590)])}{zig_v(1060, 510, 590)}{sline([(1060, 510), (1060, 500)])}</g>')
    s.append(netlabel(1060, 488, "+3V3", "#ea580c", step=4))
    s.append(txt(1072, 560, "R4 10 kΩ", 10.5, INK, anchor="start", weight="700"))
    s.append(bbtag(1072, 574, "h38→h42", "start"))
    s.append(bbtag(916, 592, "j9", "end")); s.append(bbtag(964, 592, "i38"))
    s.append(bbtag(1296, 600, "f37–f40", "start"))
    s.append(txt(1296, 614, "(módulo de 3 pinos já", 9.5, "#94a3b8", anchor="start"))
    s.append(txt(1296, 626, " tem o pull-up: dispensa R4)", 9.5, "#94a3b8", anchor="start"))

    # ---------------- HX711 + célula ----------------
    s.append(block(1100, 720, 1290, 880, "HX711", "ADC 24 bits · pluviômetro", "#15803d", 6))
    s.append(sline([(1240, 720), (1240, 700)], step=6)); s.append(netlabel(1240, 688, "+3V3", "#ea580c", step=6))
    s.append(pinlab(1240, 733, "VCC", "middle"))
    s.append(sline([(1160, 880), (1160, 894)], step=6)); s.append(gnd(1160, 894, 6)); s.append(pinlab(1160, 868, "GND", "middle"))
    s.append(pinlab(1108, 760, "DT", "start")); s.append(pinlab(1108, 820, "SCK", "start"))
    s.append(f'<g class="net" data-step="6">{sline([(920, 660), (1000, 660), (1000, 760), (1100, 760)], "#8e24aa", 2.6)}'
             f'{sline([(920, 710), (970, 710), (970, 820), (1100, 820)], "#00838f", 2.6)}</g>')
    s.append(bbtag(916, 652, "j8", "end")); s.append(bbtag(916, 702, "j7", "end"))
    s.append(bbtag(1040, 754, "i61")); s.append(bbtag(1040, 814, "i62"))
    s.append(bbtag(1100, 908, "f60–f63 (GND DT SCK VCC)"))
    # célula
    s.append(block(1390, 720, 1570, 880, "Célula de carga", "1 kg · ponte de Wheatstone", "#6b7280", 6))
    cols = [(750, "E+", "#dc2626", "vermelho"), (785, "E−", "#111827", "preto"), (820, "A−", "#9ca3af", "branco"), (855, "A+", "#16a34a", "verde")]
    for y, n, col, nome in cols:
        s.append(pinlab(1282, y, n, "end"))
        s.append(f'<g class="net" data-step="6">{sline([(1290, y), (1390, y)], col, 2.8)}</g>')
        s.append(txt(1340, y - 5, nome, 9.5, "#475569", weight="600"))
    bx, by = 1490, 815
    s.append(f'<path d="M{bx},{by-38} L{bx+30},{by} L{bx},{by+38} L{bx-30},{by} Z" fill="none" stroke="{INK}" stroke-width="1.8"/>')
    for (xa, ya) in ((bx, by - 38), (bx + 30, by), (bx, by + 38), (bx - 30, by)):
        s.append(dot(xa, ya))

    # ---------------- notas / carimbo ----------------
    s.append(f'<rect x="30" y="890" width="1040" height="104" rx="6" fill="#fff" stroke="#cbd5e1"/>')
    notes = [
        "1. GND comum: os dois trilhos (−) são o mesmo terra (os GNDs do ESP32 já se interligam internamente).",
        "2. Analógicos só no ADC1 (GPIO32–39): o ADC2 fica indisponível enquanto o Wi-Fi transmite.",
        "3. HX711 em 3,3 V: em 5 V o pino DT sai com 5 V e o ESP32 NÃO é tolerante a 5 V.",
        "4. MQ-135 precisa de 5 V no aquecedor; a saída AO passa pelo divisor R1/R2 antes do GPIO35.",
        "5. MQ-135 aquece: fica na ponta direita, longe do DHT22/BMP280 (evita erro de temperatura).",
    ]
    for i, n in enumerate(notes):
        s.append(txt(44, 912 + i * 18, n, 11, INK, anchor="start", weight="500"))
    s.append(f'<rect x="1090" y="922" width="480" height="72" fill="#fff" stroke="{INK}" stroke-width="1.6"/>')
    s.append(f'<line x1="1090" y1="946" x2="1570" y2="946" stroke="{INK}"/><line x1="1330" y1="946" x2="1330" y2="994" stroke="{INK}"/>')
    s.append(txt(1100, 940, "PROJETO YUCATAN · Estação meteorológica IoT (UNIP PD2)", 11, INK, anchor="start", weight="800"))
    s.append(txt(1100, 964, "Desenho: Esquema + Protoboard", 10.5, INK, anchor="start"))
    s.append(txt(1100, 984, "Autor: Matheus Nunes da Silva", 10.5, INK, anchor="start"))
    s.append(txt(1340, 964, "Placa: ESP32 DevKit V1 (30p)", 10.5, INK, anchor="start"))
    s.append(txt(1340, 984, "Rev. B · 2026-10-23", 10.5, INK, anchor="start"))
    s.append("</svg>")
    return "".join(s)


# =============================================================================
# HTML interativo
# =============================================================================
STEPS = [
    (1, "Encaixar o ESP32", "Coloque o ESP32 DevKit V1 com a USB virada para a ESQUERDA, ocupando as colunas 3 a 17. "
        "A fileira de cima de pinos entra na linha <b>b</b> e a de baixo na linha <b>i</b>. Sobram os furos <b>a</b> e <b>j</b> para os jumpers.",
     ["ESP32 → colunas 3–17, linhas b / i"]),
    (2, "Alimentação dos trilhos", "Trilho SUPERIOR vira 5V e trilho INFERIOR vira 3,3V. Nunca ligue um no outro.",
     ["a3 (VIN) → trilho sup. + (5V)", "a4 (GND) → trilho sup. −", "j3 (3V3) → trilho inf. + (3,3V)", "j4 (GND) → trilho inf. −"]),
    (3, "BMP280 (pressão)", "Módulo nas colunas 29–34, linha f (pinos VCC GND SCL SDA CSB SDO), com a placa virada para cima (sobre a canaleta).",
     ["j29 → +3V3", "j30 → GND", "j34 (SDO) → GND (endereço 0x76)", "i31 (SCL) ↔ j16 (GPIO22)", "i32 (SDA) ↔ j13 (GPIO21)"]),
    (4, "DHT22 (temp./umidade)", "Sensor nas colunas 37–40, linha f (VCC, DATA, NC, GND). Resistor de pull-up 10 kΩ de h38 a h42.",
     ["j37 → +3V3", "j40 → GND", "j42 → +3V3 (pull-up)", "R 10k: h38 → h42", "i38 (DATA) ↔ j9 (GPIO17)"]),
    (5, "LDR + 10 kΩ (luz)", "LDR com as pernas em c21 e c23. Resistor de 10 kΩ de b23 a b27. O nó (coluna 23) vai para o GPIO34.",
     ["d21 → trilho inf. + (3,3V)", "R 10k: b23 → b27", "a27 → trilho sup. − (GND)", "a23 ↔ a14 (GPIO34)"]),
    (6, "HX711 + célula de carga", "Módulo nas colunas 60–63, linha f (GND DT SCK VCC), placa para cima. Célula nos bornes E+ E− A− A+.",
     ["j60 → GND", "j63 → +3V3", "i61 (DT) ↔ j8 (GPIO16)", "i62 (SCK) ↔ j7 (GPIO4)", "Vermelho→E+, Preto→E−, Branco→A−, Verde→A+"]),
    (7, "MQ-135 + divisor (gás)", "Módulo nas colunas 45–48, linha e (VCC GND DO AO), placa para baixo. Divisor 10k/20k baixa o AO de 5V para ≤3,3V.",
     ["a45 → trilho sup. + (5V)", "a46 → trilho sup. − (GND)", "R1 10k: b48 → b52", "R2 20k: c52 → c56", "a56 → GND", "a52 ↔ a13 (GPIO35)"]),
]

TABLE = [
    (2, "ESP32", "VIN", "a3", "Trilho sup. +", "5V (USB)"),
    (2, "ESP32", "GND", "a4", "Trilho sup. −", "GND"),
    (2, "ESP32", "3V3", "j3", "Trilho inf. +", "3,3V"),
    (2, "ESP32", "GND", "j4", "Trilho inf. −", "GND"),
    (3, "BMP280", "VCC", "f29 → j29", "Trilho inf. +", "3,3V"),
    (3, "BMP280", "GND", "f30 → j30", "Trilho inf. −", "GND"),
    (3, "BMP280", "SCL", "f31 → i31", "j16 · GPIO22", "I²C"),
    (3, "BMP280", "SDA", "f32 → i32", "j13 · GPIO21", "I²C"),
    (3, "BMP280", "SDO", "f34 → j34", "Trilho inf. −", "addr 0x76"),
    (4, "DHT22", "VCC", "f37 → j37", "Trilho inf. +", "3,3V"),
    (4, "DHT22", "DATA", "f38 → i38", "j9 · GPIO17", "1-Wire + pull-up 10k (h38→h42, j42→+3V3)"),
    (4, "DHT22", "GND", "f40 → j40", "Trilho inf. −", "GND"),
    (5, "LDR", "perna 1", "c21 → d21", "Trilho inf. +", "3,3V"),
    (5, "LDR", "perna 2 (nó)", "c23 → a23", "a14 · GPIO34", "ADC1_CH6 · R 10k b23→b27, a27→GND"),
    (6, "HX711", "GND", "f60 → j60", "Trilho inf. −", "GND"),
    (6, "HX711", "DT", "f61 → i61", "j8 · GPIO16", "dados"),
    (6, "HX711", "SCK", "f62 → i62", "j7 · GPIO4", "clock"),
    (6, "HX711", "VCC", "f63 → j63", "Trilho inf. +", "3,3V"),
    (7, "MQ-135", "VCC", "e45 → a45", "Trilho sup. +", "5V (aquecedor)"),
    (7, "MQ-135", "GND", "e46 → a46", "Trilho sup. −", "GND"),
    (7, "MQ-135", "AO", "e48 → b48", "R1 10k → nó col.52", "a52 → a13 · GPIO35 (ADC1_CH7)"),
    (7, "MQ-135", "nó divisor", "c52 → c56", "R2 20k, a56 → GND", "≤ 3,3V no GPIO"),
]

BOM = [
    ("1", "ESP32 DevKit V1 (DOIT, 30 pinos, micro-USB)"), ("1", "Protoboard MB-102 830 pontos"),
    ("1", "BMP280 (GY-BMP280, 6 pinos)"), ("1", "DHT22 / AM2302"), ("1", "LDR 5 mm"),
    ("1", "HX711 + célula de carga 1 kg"), ("1", "Módulo MQ-135"), ("4", "Resistor 10 kΩ (marrom-preto-laranja)"),
    ("1", "Resistor 20 kΩ (vermelho-preto-laranja)"), ("~30", "Jumpers macho-macho"), ("1", "Cabo micro-USB de DADOS"),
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
.legend span::before{{content:"";display:inline-block;width:18px;height:5px;border-radius:3px;margin-right:6px;vertical-align:middle;background:var(--c)}}
.progress{{height:8px;background:#0b131b;border-radius:6px;overflow:hidden;margin:6px 0 14px}}.progress div{{height:100%;background:var(--ok);width:0;transition:.3s}}
.hint{{color:var(--mut);font-size:12.5px;margin:6px 0 0}}
</style></head><body>
<header><h1>🌦️ Yucatan · Guia de Montagem na Protoboard</h1>
<p>ESP32 DevKit V1 (30 pinos) + BMP280 · DHT22 · LDR · HX711 + célula de carga · MQ-135 — Protoboard MB-102 (830 pontos)</p>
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
      <span style="--c:#ffb300">LDR GPIO34</span><span style="--c:#1e88e5">MQ-135 GPIO35</span><span style="--c:#8e24aa">DT GPIO16</span><span style="--c:#00acc1">SCK GPIO4</span>
    </div>
    <p class="hint">Passe o mouse sobre um fio para ver de onde ele sai e para onde vai. Coordenada = <b>linha + coluna</b> (ex.: <code>a14</code> = linha a, coluna 14).</p>
  </main>
</div>

<div class="grid2">
  <section class="card"><h2>Tabela de ligações (furo a furo)</h2>
    <div class="table-wrap"><table><thead><tr><th>Componente</th><th>Pino</th><th>Furo</th><th>Vai para</th><th>Obs.</th></tr></thead><tbody>{rows}</tbody></table></div>
  </section>
  <section class="card"><h2>Antes de ligar o USB</h2>
    <div class="alert bad"><b>5V ≠ 3,3V:</b> o trilho de cima (5V) nunca pode encostar no de baixo (3,3V). Teste com multímetro antes de encaixar os sensores.</div>
    <div class="alert bad"><b>HX711 em 3,3V:</b> alimentado com 5V, o pino DT sai em 5V e pode danificar o GPIO16. O HX711 funciona normalmente de 2,6 a 5,5V.</div>
    <div class="alert"><b>MQ-135:</b> o aquecedor precisa de 5V, mas o AO pode chegar a 5V. Por isso passa pelo divisor 10k/20k (≈3,3V no máximo) antes do GPIO35. Espere de 1 a 2 min de pré-aquecimento.</div>
    <div class="alert"><b>Trilho partido:</b> algumas MB-102 têm o trilho cortado no meio (linha vermelha/azul interrompida perto da coluna 30). Se for o seu caso, faça uma ponte com jumpers curtos nos 4 trilhos.</div>
    <div class="alert"><b>ADC1 apenas:</b> LDR e MQ-135 ficam no GPIO34/35 (ADC1). O ADC2 deixa de funcionar quando o Wi-Fi está ligado.</div>
    <div class="alert ok"><b>Calor:</b> o MQ-135 está na ponta direita, longe do DHT22/BMP280, para não falsear a temperatura.</div>
    <h2 style="margin-top:16px">Lista de material</h2><ul>{bom}</ul>
    <h2 style="margin-top:16px">Pinos no firmware</h2>
<pre>// include/pinout.h — Yucatan (ESP32 DevKit V1)
#define PIN_I2C_SDA   21   // BMP280 SDA
#define PIN_I2C_SCL   22   // BMP280 SCL  (endereço 0x76)
#define PIN_DHT       17   // DHT22 DATA (TX2)
#define PIN_HX_DT     16   // HX711 DT   (RX2)
#define PIN_HX_SCK     4   // HX711 SCK
#define PIN_LDR       34   // ADC1_CH6
#define PIN_MQ135     35   // ADC1_CH7 (após divisor 10k/20k)
#define MQ135_DIV  (30.0f / 20.0f)   // V_AO = V_gpio * 1.5</pre>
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
    (OUT / "protoboard_yucatan.svg").write_text(bb, encoding="utf-8")
    (OUT / "esquema_eletrico_yucatan.svg").write_text(sch, encoding="utf-8")
    (OUT / "guia_montagem.html").write_text(build_html(bb, sch), encoding="utf-8")
    print("OK ->", OUT)


if __name__ == "__main__":
    main()
