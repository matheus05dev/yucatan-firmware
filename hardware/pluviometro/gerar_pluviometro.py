#!/usr/bin/env python3
"""Pluviômetro de báscula da estação Yucatan: gera os STL e os dados do 3D.

Uso:  pip install manifold3d numpy
      python gerar_pluviometro.py

Unidades em mm. Eixos: X = largura da case, Y = profundidade (+Y = fundo),
Z = altura. A case principal (100 x 90 x 50) fica centrada em X=0, Y=0,
apoiada em Z=0.

Saídas:
  stl/*.stl                                         peças na posição de impressão
  ../../../yucatan-web/public/models/pluviometro/   STL + pluviometro.js (rota /prototype)
"""

import base64
import json
import math
import shutil
import struct
from pathlib import Path

import numpy as np
from manifold3d import CrossSection, Manifold

AQUI = Path(__file__).resolve().parent
WEB = AQUI.parents[2] / "yucatan-web" / "public" / "models" / "pluviometro"

# ---------------------------------------------------------------- parâmetros
CASE = dict(x=100.0, y=90.0, z=50.0)
CX = -96.0                      # centro do pluviômetro (8 mm à esquerda da case)

CORPO = dict(x=76.0, y=90.0, r=6.0, parede=2.0, h=44.0, piso=3.0)
PIVO_Z = CORPO["piso"] + 14.0   # eixo da báscula

BASC = dict(L=56.0, w_in=24.0, parede=1.0, h_div=12.0, h_ponta=12.0, ang=18.0)
ANG_MAX = 22.0                  # maior inclinação regulável pelos parafusos
V_ALVO = 2.0                    # mL por basculada
DENS_PLASTICO = 1.25e-3         # g/mm³ (PLA/PETG, peça maciça)

IMA = dict(d=5.0, h=2.0, x=21.0, massa=0.29)
EIXO_D = 2.0                    # raio de bicicleta ou vareta inox
NERVURA = dict(y=15.0, t=2.4, h=37.0)
BOCA = dict(x=CORPO["x"] - 3.2, y=CORPO["y"] - 3.2, r=4.4)
FUNIL_TOPO = 96.0
SEG = 64


# ---------------------------------------------------------------- primitivas
def caixa(x0, x1, y0, y1, z0, z1):
    return Manifold.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))


def cil_z(r, z0, z1, x=0.0, y=0.0, r2=None):
    return Manifold.cylinder(z1 - z0, r, r if r2 is None else r2, SEG).translate((x, y, z0))


def cil_y(r, y0, y1, x=0.0, z=0.0):
    # rotação de -90° em X leva +Z para +Y
    return Manifold.cylinder(y1 - y0, r, r, SEG).rotate((-90, 0, 0)).translate((x, y0, z))


def cil_x(r, x0, x1, y=0.0, z=0.0):
    return Manifold.cylinder(x1 - x0, r, r, SEG).rotate((0, 90, 0)).translate((x0, y, z))


def ret_arred(w, d, r, cx=0.0, cy=0.0, n=12):
    pts = []
    for ox, oy, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            pts.append((cx + ox * (w / 2 - r) + r * math.cos(a), cy + oy * (d / 2 - r) + r * math.sin(a)))
    return pts


def prisma(w, d, r, z0, z1, cx=0.0, cy=0.0):
    return CrossSection([ret_arred(w, d, r, cx, cy)]).extrude(z1 - z0).translate((0, 0, z0))


def recuo(dist, z0, z1):
    """Prisma com o contorno externo do corpo recuado de `dist` para dentro."""
    return prisma(CORPO["x"] - 2 * dist, CORPO["y"] - 2 * dist, max(CORPO["r"] - dist, 1.0), z0, z1)


def perfil_xz(pontos, y0, y1):
    """Extrusão em Y de um polígono desenhado no plano XZ."""
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pontos, pontos[1:] + pontos[:1]))
    if area < 0:
        pontos = pontos[::-1]
    m = CrossSection([pontos]).extrude(y1 - y0)       # (x, z, e)
    return m.rotate((90, 0, 0)).translate((0, y1, 0))  # -> (x, y1 - e, z)


def uniao(partes):
    total = partes[0]
    for p in partes[1:]:
        total = total + p
    return total


# ---------------------------------------------------------------- báscula
def bascula(hf):
    """Referencial próprio: origem no eixo, Z para cima, eixo ao longo de Y.
    hf = altura da face superior do fundo acima do eixo."""
    L, wi, t = BASC["L"], BASC["w_in"], BASC["parede"]
    hd, hp = BASC["h_div"], BASC["h_ponta"]
    we = wi / 2 + t
    partes = [
        perfil_xz([(-L / 2, hf - 1), (L / 2, hf - 1), (L / 2, hf), (-L / 2, hf)], -we, we),
        perfil_xz([(-0.6, hf - 0.1), (0.6, hf - 0.1), (0.6, hf + hd), (-0.6, hf + hd)], -we + 0.5, we - 0.5),
        cil_y(2.6, -we, we),
        perfil_xz([(-2.2, 0), (2.2, 0), (2.2, hf - 0.5), (-2.2, hf - 0.5)], -we, we),
    ]
    lateral = [(-L / 2, hf - 1), (L / 2, hf - 1), (L / 2, hf + hp), (2, hf + hd), (-2, hf + hd), (-L / 2, hf + hp)]
    partes += [perfil_xz(lateral, -we, -wi / 2), perfil_xz(lateral, wi / 2, we)]
    zm = hf + 2.3
    for s in (-1, 1):  # dois alojamentos de ímã mantêm a báscula simétrica
        cx = s * IMA["x"]
        partes.append(caixa(cx - 3.3, cx + 3.3, we - 0.2, we + 1.4, zm - 3.3, zm + 3.3))
    m = uniao(partes)
    for s in (-1, 1):
        m -= cil_y(IMA["d"] / 2 + 0.05, we + 1.4 - IMA["h"], we + 2.0, s * IMA["x"], zm)
    m -= cil_y(1.25, -we - 1, we + 1)  # furo livre do eixo
    return m, zm


def massa_e_cg(m, zm):
    """Massa (g) e centro de gravidade (x, z) da báscula com os dois ímãs."""
    mesh = m.to_mesh()
    v = np.asarray(mesh.vert_properties)[:, :3].astype(float)
    t = np.asarray(mesh.tri_verts)
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    vol6 = np.einsum("ij,ij->i", a, np.cross(b, c))
    vol = vol6.sum() / 6
    cg = ((a + b + c) / 4 * (vol6 / 6)[:, None]).sum(axis=0) / vol
    mp = vol * DENS_PLASTICO
    mi = 2 * IMA["massa"]
    total = mp + mi
    return total, ((mp * cg[0]) / total, (mp * cg[2] + mi * zm) / total)


def recorta(poly, z_max):
    """Parte do polígono (x, z) abaixo do nível d'água z_max."""
    out = []
    for p, q in zip(poly, poly[1:] + poly[:1]):
        dp, dq = z_max - p[1], z_max - q[1]
        if dp >= 0:
            out.append(p)
        if dp * dq < 0:
            k = dp / (dp - dq)
            out.append((p[0] + k * (q[0] - p[0]), p[1] + k * (q[1] - p[1])))
    return out


def area_centroide(poly):
    a = cx = cz = 0.0
    for p, q in zip(poly, poly[1:] + poly[:1]):
        f = p[0] * q[1] - q[0] * p[1]
        a += f
        cx += (p[0] + q[0]) * f
        cz += (p[1] + q[1]) * f
    a /= 2
    if abs(a) < 1e-9:
        return 0.0, 0.0, 0.0
    return abs(a), cx / (6 * a), cz / (6 * a)


def volume_de_virada(hf, ang):
    """Volume de água (mL) que vira a báscula apoiada com `ang` graus."""
    m, zm = bascula(hf)
    massa, (xg, zg) = massa_e_cg(m, zm)
    th = math.radians(ang)

    def mundo(x, z):  # lado direito para baixo
        return x * math.cos(th) + z * math.sin(th), -x * math.sin(th) + z * math.cos(th)

    camara = [mundo(*p) for p in
              [(-BASC["L"] / 2, hf), (-0.6, hf), (-0.6, hf + BASC["h_div"]), (-BASC["L"] / 2, hf + BASC["h_ponta"])]]
    momento_base = massa * mundo(xg, zg)[0]      # segura o lado direito no batente
    z_min = min(p[1] for p in camara)
    ponta = camara[0][1]                          # a partir daqui a água escapa pela ponta
    z_ponta_sup = camara[3][1]
    limite = min(max(p[1] for p in camara), max(ponta, z_ponta_sup))
    passos = 1500
    for i in range(1, passos + 1):
        nivel = z_min + (limite - z_min) * i / passos
        area, xc, _ = area_centroide(recorta(camara, nivel))
        ml = area * BASC["w_in"] / 1000
        if ml * 1.0 * xc + momento_base < 0:      # momento da água venceu
            transborda = nivel > ponta
            return ml, massa, (xg, zg), transborda
    return None, massa, (xg, zg), True


def resolver_hf():
    candidatos = []
    for hf in np.arange(2.8, 9.01, 0.1):
        ml, *_, transborda = volume_de_virada(float(hf), BASC["ang"])
        if ml is not None and not transborda:
            candidatos.append((abs(ml - V_ALVO), float(round(hf, 2))))
    if not candidatos:
        raise SystemExit("nenhuma altura de fundo produz virada sem transbordar")
    return min(candidatos)[1]


# ---------------------------------------------------------------- corpo
def gira_ponto(x, z, ang):
    th = math.radians(ang)
    return x * math.cos(th) + z * math.sin(th), -x * math.sin(th) + z * math.cos(th)


def corpo(hf, zm):
    c = CORPO
    ix = c["x"] / 2 - c["parede"]
    yi, t, hn = NERVURA["y"], NERVURA["t"], NERVURA["h"]
    # topo do ressalto: 1 mm abaixo do ponto mais baixo que o fundo alcança
    x_par = IMA["x"]
    z_fundo = min(PIVO_Z + gira_ponto(xl, hf - 1, ANG_MAX)[1]
                  for xl in np.arange(x_par - 5, x_par + 6, 0.25)
                  if abs(gira_ponto(xl, hf - 1, ANG_MAX)[0] - x_par) <= 3.6)
    z_ressalto = z_fundo - 1.0

    partes = [
        recuo(0, 0, c["h"]) - recuo(c["parede"], -1, c["h"] + 1),
        recuo(c["parede"] - 0.2, 0, c["piso"]),
    ]
    for s in (-1, 1):
        y0, y1 = sorted((s * yi, s * (yi + t)))
        partes.append(caixa(-ix - 0.2, ix + 0.2, y0, y1, c["piso"] - 0.2, hn))
        partes.append(cil_y(2.5, *sorted((s * (yi - 1.4), s * (yi + 0.2))), z=PIVO_Z))
        partes.append(cil_z(5.0, 0, c["piso"] + 2.5, x=s * x_par))  # reforço sob a cabeça do parafuso
        partes.append(cil_z(3.5, c["piso"], z_ressalto, x=s * x_par))
    m = uniao(partes)

    # eixo: entra pela frente, nervura frontal justa, nervura traseira cega
    m -= cil_y(1.6, -c["y"] / 2 - 1, -c["y"] / 2 + c["parede"] + 1, z=PIVO_Z)
    m -= cil_y(EIXO_D / 2 + 0.05, -yi - t - 0.5, -yi + 1.9, z=PIVO_Z)
    m -= cil_y(EIXO_D / 2 + 0.1, yi - 2.0, yi + 1.6, z=PIVO_Z)

    # canaleta do reed na face de trás da nervura traseira (pele de 0,7 mm)
    x_im, z_im = gira_ponto(IMA["x"], zm, BASC["ang"])
    zr = PIVO_Z + z_im
    m -= caixa(5.0, 33.0, yi + 0.7, yi + t + 0.1, zr - 1.3, zr + 1.3)

    # saída do cabo, alinhada ao prensa-cabo lateral da case
    m -= cil_x(2.8, c["x"] / 2 - 4, c["x"] / 2 + 1, y=25.0, z=34.0)

    # parafusos de calibração M3 entrando por baixo
    for s in (-1, 1):
        m -= cil_z(1.35, -1, z_ressalto + 1, x=s * x_par)
        m -= cil_z(3.1, -1, c["piso"], x=s * x_par)

    # drenos do compartimento molhado
    for x0, x1 in ((-32.5, -26.0), (-15.0, -5.0), (-3.0, 3.0), (5.0, 15.0), (26.0, 32.5)):
        m -= prisma(x1 - x0, 2 * yi - 5, 2.0, -1, c["piso"] + 0.5, cx=(x0 + x1) / 2)
    # respiros dos compartimentos secos
    for s in (-1, 1):
        m -= cil_z(2.0, -1, c["piso"] + 0.5, y=s * 36)
    return m, z_ressalto, zr


# ---------------------------------------------------------------- funil
def funil(z_bico):
    c = CORPO
    base = c["h"]
    par = 1.6
    z_boca = 87.0
    z_cone = z_bico + 6.0
    paredes = recuo(0, base, FUNIL_TOPO - 3)
    chanfro = Manifold.batch_hull([
        recuo(0, FUNIL_TOPO - 3.01, FUNIL_TOPO - 3),
        recuo(par - 0.8, FUNIL_TOPO - 0.01, FUNIL_TOPO),
    ])
    casca = (paredes + chanfro) - recuo(par, base - 1, FUNIL_TOPO + 1)

    def funil_solido(dz, raio):
        return Manifold.batch_hull([
            recuo(par - 0.05, z_boca + dz, z_boca + dz + 0.05),
            cil_z(raio, z_cone + dz, z_cone + dz + 0.05),
        ])

    # o cone de fora sobe reto até onde o de dentro encontra a parede (sem degrau que segure água)
    externo = funil_solido(0.0, 3.5) + recuo(par - 0.05, z_boca, z_boca + 1.9)

    cone = externo - (funil_solido(1.8, 2.0) + recuo(par - 0.05, z_boca + 1.8, z_boca + 3.0))
    bico = cil_z(3.5, z_bico, z_cone + 2.0)

    # lábio de encaixe (folga de 0,3 mm) com apoio a 45° para imprimir sem suporte
    labio = recuo(2.3, base - 5, base + 0.05) - recuo(3.9, base - 6, base + 2)
    apoio = recuo(par - 0.05, base, base + 2.3) - Manifold.batch_hull([
        recuo(3.9, base - 0.01, base), recuo(par - 0.06, base + 2.3, base + 2.31)])
    m = uniao([casca, cone, bico, labio, apoio])
    m -= cil_z(2.0, z_bico - 1, z_cone + 4.0)
    return m


# ---------------------------------------------------------------- base
def base_bandeja():
    placa = uniao([
        prisma(206, 102, 8, -4, 0, cx=-41),
        cil_z(11.0, -4, 0, x=-52.0, y=-56.0),
    ])

    def aba(w, d, r, cx):
        return prisma(w + 4, d + 4, r + 2, -0.1, 3, cx=cx) - prisma(w, d, r, -1, 4, cx=cx)

    m = placa + aba(CASE["x"] + 0.8, CASE["y"] + 0.8, 0.6, 0.0) + aba(CORPO["x"] + 0.6, CORPO["y"] + 0.6, CORPO["r"] + 0.3, CX)
    # calha de dreno aberta para a frente (e acesso aos parafusos)
    m -= prisma(66, 26, 3, -6, 5, cx=CX)
    m -= caixa(CX - 14, CX + 14, -70, -8, -6, 5)
    for x in (-139.0, 57.0):
        for y in (-34.0, 34.0):
            m -= cil_z(2.1, -6, 5, x=x, y=y)
    m -= cil_z(7.8, -2.5, 5, x=-52.0, y=-56.0)  # nível bolha Ø15 mm
    return m


# ---------------------------------------------------------------- saída
def triangulos(m):
    mesh = m.to_mesh()
    v = np.asarray(mesh.vert_properties)[:, :3]
    return v[np.asarray(mesh.tri_verts)]


def salvar_stl(caminho, m):
    tri = triangulos(m)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    with open(caminho, "wb") as f:
        f.write(b"Yucatan pluviometro".ljust(80, b" "))
        f.write(struct.pack("<I", len(tri)))
        for normal, t in zip(n, tri):
            f.write(struct.pack("<12fH", *normal, *t.ravel(), 0))


def no_chao(m):
    x0, y0, z0, x1, y1, _ = m.bounding_box()
    return m.translate((-(x0 + x1) / 2, -(y0 + y1) / 2, -z0))


def main():
    hf = resolver_hf()
    ml, massa, cg, transborda = volume_de_virada(hf, BASC["ang"])
    basc, zm = bascula(hf)
    z_bico = PIVO_Z + hf + BASC["h_div"] + 3.0
    cor, z_ressalto, z_reed = corpo(hf, zm)
    fun = funil(z_bico)
    base = base_bandeja()

    area = BOCA["x"] * BOCA["y"] - (4 - math.pi) * BOCA["r"] ** 2
    mm_pulso = ml * 1000 / area

    pecas = {"corpo": cor, "funil": fun, "bascula": basc, "base": base}
    print(f"fundo da báscula: {hf} mm acima do eixo | massa {massa:.2f} g | CG x={cg[0]:.2f} z={cg[1]:.2f}")
    print(f"basculada: {ml:.2f} mL | boca {area / 100:.1f} cm² | {mm_pulso:.3f} mm por pulso")
    for a in (14, 16, 18, 20, 22):
        v, *_, t = volume_de_virada(hf, a)
        print(f"   batente {a}°: {'não vira' if v is None else f'{v:.2f} mL'}{' (transborda)' if t else ''}")
    print(f"ressalto dos parafusos até z={z_ressalto:.2f} | reed em z={z_reed:.2f} | bico em z={z_bico:.2f}")
    assert not transborda

    # ---- verificações ----
    problemas = []
    for nome, m in pecas.items():
        solidos = len(m.decompose())
        x0, y0, z0, x1, y1, z1 = m.bounding_box()
        print(f"{nome:8s} {x1 - x0:6.1f} x {y1 - y0:6.1f} x {z1 - z0:5.1f} mm | {m.volume() / 1000:6.1f} cm³ | sólidos: {solidos}")
        if solidos != 1:
            problemas.append(f"{nome}: {solidos} sólidos soltos")
        if max(x1 - x0, y1 - y0) > 220:
            problemas.append(f"{nome}: não cabe em mesa de 220 mm")

    pior = 0.0
    for a in np.linspace(-ANG_MAX, ANG_MAX, 89):
        girada = basc.rotate((0, float(a), 0)).translate((0, 0, PIVO_Z))
        pior = max(pior, (girada ^ cor).volume(), (girada ^ fun).volume())
    print(f"interferência máxima báscula x corpo/funil em ±{ANG_MAX}°: {pior:.4f} mm³")
    if pior > 0.01:
        problemas.append("báscula encosta no corpo ou no funil")

    case = caixa(-CASE["x"] / 2, CASE["x"] / 2, -CASE["y"] / 2, CASE["y"] / 2, 0, CASE["z"])
    pares = {
        "corpo x funil": cor ^ fun,
        "corpo x base": cor.translate((CX, 0, 0)) ^ base,
        "case x base": case ^ base,
        "pluviômetro x case": (cor + fun).translate((CX, 0, 0)) ^ case,
    }
    for nome, i in pares.items():
        print(f"interferência {nome}: {i.volume():.4f} mm³")
        if i.volume() > 0.01:
            problemas.append(nome)
    if problemas:
        raise SystemExit("FALHOU: " + "; ".join(problemas))

    stl = AQUI / "stl"
    stl.mkdir(exist_ok=True)
    impressao = {
        "1_base_bandeja": no_chao(base),
        "2_corpo": no_chao(cor),
        "3_bascula": no_chao(basc.rotate((180, 0, 0))),      # de ponta-cabeça: o fundo vira ponte
        "4_funil_tampa": no_chao(fun.rotate((180, 0, 0))),   # de boca para baixo
    }
    for nome, m in impressao.items():
        salvar_stl(stl / f"{nome}.stl", m)

    dados = {
        "mmPorPulso": round(mm_pulso, 3), "mlPorPulso": round(ml, 2), "areaCm2": round(area / 100, 1),
        "angulo": BASC["ang"], "pivoZ": PIVO_Z, "centroX": CX, "hf": hf, "zIma": round(zm, 2), "imaX": IMA["x"],
        "zReed": round(z_reed, 2), "zRessalto": round(float(z_ressalto), 2), "zBico": round(z_bico, 2),
        "topo": FUNIL_TOPO, "boca": [round(BOCA["x"], 1), round(BOCA["y"], 1)],
        "pecas": {n: base64.b64encode(triangulos(m).astype("<f4").tobytes()).decode() for n, m in pecas.items()},
    }
    WEB.mkdir(parents=True, exist_ok=True)
    (WEB / "pluviometro.js").write_text(
        "// Gerado por yucatan-firmware/hardware/pluviometro/gerar_pluviometro.py. Não editar à mão.\n"
        "window.PLUVIO = " + json.dumps(dados, separators=(",", ":")) + ";\n", encoding="utf-8")
    for arq in stl.glob("*.stl"):
        shutil.copy(arq, WEB / arq.name)
    print(f"OK -> {stl}\nOK -> {WEB}")


if __name__ == "__main__":
    main()
