#!/usr/bin/env python3
"""Renderer local B9 (pizarra blanca, 9:16 nativo) para v2 2026-12-24 "Por qué los fuegos artificiales tienen colores".

Lienzo lógico 360x640, salida 1080x1920 (x3), 24 fps. Todo lo que se dibuja es una
lista editable de trazos; UNA sola lapicera global por lienzo (cola serial con
levantadas de lápiz). Letra: Hershey "futural" (trazo simple, MIT) con temblor de
mano y tildes del español agregadas como trazos propios.

Uso: python3 render_b9.py still T out.png | sheet out.png [t1,t2,..] | video out.mp4 | strokes out.json
"""
import json
import math
import random
import subprocess
import sys
from pathlib import Path

import cairo

HERE = Path(__file__).resolve().parent
RUN = HERE.parent
sys.path.insert(0, str(HERE / 'lib'))
from HersheyFonts import HersheyFonts  # noqa: E402

FPS = 24
LW, LH, S = 360, 640, 3
DUR = 47.6
NFRAMES = int(DUR * FPS)
INK = (0.07, 0.07, 0.08)
RED = (0.78, 0.18, 0.16)
GRAY = (0.34, 0.34, 0.34)
CAP_Y = 478          # línea base de subtítulos (lógico), por encima de la zona de UI de TikTok
CAP_H = 13           # altura de mayúscula (39 px de salida, como la referencia V30)

_font = HersheyFonts()
_font.load_default_font('futural')
_font.normalize_rendering(20)


def _glyph_strokes(ch):
    return [list(s) for s in _font.strokes_for_text(ch)]


ACC = {'á': 'a', 'é': 'e', 'í': 'i', 'ó': 'o', 'ú': 'u', 'ñ': 'n', 'Á': 'A', 'É': 'E', 'Í': 'I', 'Ó': 'O', 'Ú': 'U', 'ü': 'u'}


def text_strokes(text, x, y_base, cap, seed=0, align='left'):
    """Trazos de un texto en coordenadas lógicas (y hacia abajo). Devuelve (trazos, ancho)."""
    sc = cap / 15.0                      # en futural normalizado la mayúscula mide 15 unidades
    out, cx = [], 0.0
    rng = random.Random(seed)
    for ch in text:
        base = ACC.get(ch, ch)
        flip = ch in '¿¡'
        if flip:
            base = {'¿': '?', '¡': '!'}[ch]
        if base == ' ':
            cx += 7.0
            continue
        strokes = _glyph_strokes(base)
        if not strokes:
            raise ValueError(f'Falta el glifo {ch!r}')
        xs = [p[0] for s in strokes for p in s]
        ys = [p[1] for s in strokes for p in s]
        x0, x1, ytop = min(xs), max(xs), max(ys)
        if flip:   # signo invertido: rotar 180° alrededor del centro del glifo, apoyado en la base
            cxm, cym = (x0 + x1) / 2, (5 + ytop) / 2
            strokes = [[(2 * cxm - px, 2 * cym - py - 4) for px, py in s] for s in strokes]
        if ch in ACC:
            top = ytop + 2.2
            mid = (x0 + x1) / 2
            if ACC[ch] in 'nN':
                strokes.append([(mid - 3, top + 0.6), (mid - 1.6, top + 2), (mid + 0.4, top + 0.8), (mid + 2, top + 1.8), (mid + 3, top + 2.4)])
            elif ch == 'ü':
                strokes += [[(mid - 1.8, top + 1), (mid - 1.6, top + 1.4)], [(mid + 1.8, top + 1), (mid + 2, top + 1.4)]]
            else:
                strokes.append([(mid - 0.6, top), (mid + 2.0, top + 3.0)])
            if ch == 'í':   # el punto de la i se reemplaza por la tilde
                strokes = [s for s in strokes if not (len(s) <= 2 and min(p[1] for p in s) > 17)] + [strokes[-1]]
        for s in strokes:
            pts = [(x + (cx + px - x0) * sc + rng.uniform(-.15, .15), y_base - (py - 5) * sc + rng.uniform(-.15, .15)) for px, py in s]
            out.append(pts)
        cx += (x1 - x0) + 3.2
    width = cx * sc - 3.2 * sc
    if align == 'center':
        dx = -width / 2
        out = [[(px + dx, py) for px, py in s] for s in out]
    return out, width


# ---------------------------------------------------------------- formas a mano

def wobble(pts, amp=0.6, seed=0):
    rng = random.Random(seed)
    ph1, ph2 = rng.uniform(0, 6.28), rng.uniform(0, 6.28)
    out = []
    acc = 0.0
    for i, (x, y) in enumerate(pts):
        if i:
            acc += math.hypot(x - pts[i - 1][0], y - pts[i - 1][1])
        out.append((x + amp * math.sin(acc * 0.05 + ph1), y + amp * math.sin(acc * 0.043 + ph2)))
    return out


def line(p, q, n=None, seed=0, amp=0.6):
    n = n or max(2, int(math.hypot(q[0] - p[0], q[1] - p[1]) / 4))
    return wobble([(p[0] + (q[0] - p[0]) * i / n, p[1] + (q[1] - p[1]) * i / n) for i in range(n + 1)], amp, seed)


def poly(pts, closed=False, seed=0):
    path = []
    seq = pts + ([pts[0]] if closed else [])
    for a, b in zip(seq, seq[1:]):
        seg = line(a, b, seed=seed)
        path += seg if not path else seg[1:]
    return path


def ellipse(cx, cy, rx, ry, a0=-1.7, sweep=6.6, seed=0):
    n = max(12, int((rx + ry) * sweep / 5))
    return wobble([(cx + rx * math.cos(a0 + sweep * i / n), cy + ry * math.sin(a0 + sweep * i / n)) for i in range(n + 1)], 0.5, seed)


def arc(cx, cy, r, a0, a1, seed=0):
    return ellipse(cx, cy, r, r, a0, a1 - a0, seed)


def arrow(p, q, seed=0, curve=0.0):
    mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
    nx, ny = -(q[1] - p[1]), q[0] - p[0]
    c = (mx + nx * curve, my + ny * curve)
    body = wobble([((1 - u) ** 2 * p[0] + 2 * (1 - u) * u * c[0] + u * u * q[0],
                    (1 - u) ** 2 * p[1] + 2 * (1 - u) * u * c[1] + u * u * q[1]) for u in [i / 24 for i in range(25)]], 0.5, seed)
    a = math.atan2(q[1] - body[-3][1], q[0] - body[-3][0])
    h1 = [(q[0] - 9 * math.cos(a - 0.45), q[1] - 9 * math.sin(a - 0.45)), q]
    h2 = [q, (q[0] - 9 * math.cos(a + 0.45), q[1] - 9 * math.sin(a + 0.45))]
    return [body, h1 + h2[1:]]


def curve(p, q, bend=0.0, seed=0, n=10):
    """Trazo levemente curvo de p a q."""
    mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
    c = (mx - (q[1] - p[1]) * bend, my + (q[0] - p[0]) * bend)
    return wobble([((1 - u) ** 2 * p[0] + 2 * (1 - u) * u * c[0] + u * u * q[0],
                    (1 - u) ** 2 * p[1] + 2 * (1 - u) * u * c[1] + u * u * q[1]) for u in [i / n for i in range(n + 1)]], 0.4, seed)


def fig_shoulder(x, foot_y, s):
    return (x, foot_y - 92 * s + 13 * s + 13 * s)


def figure(x, foot_y, scale=1.0, face='smile', look=0, arms=None, seed=0, legs=None):
    """Persona de cabeza redonda, miembros curvos. arms = manos relativas al hombro (unidades de escala)."""
    s = scale
    hr = 13 * s
    hy = foot_y - 92 * s
    out = [ellipse(x, hy, hr, hr * 1.06, seed=seed)]
    ex = 4.5 * s
    out += [line((x - ex + look, hy - 2.5 * s), (x - ex + look + .6, hy - 1 * s), 1, seed),
            line((x + ex + look, hy - 2.5 * s), (x + ex + look + .6, hy - 1 * s), 1, seed + 1)]
    if face == 'smile':
        out.append(arc(x + look, hy + 1.5 * s, 6 * s, 0.4, 2.75, seed))
    elif face == 'o':
        out.append(ellipse(x + look, hy + 6 * s, 2.2 * s, 2.8 * s, seed=seed))
    elif face == 'flat':
        out.append(line((x - 4 * s + look, hy + 6 * s), (x + 4 * s + look, hy + 6 * s), 2, seed))
    elif face == 'sad':
        out.append(arc(x + look, hy + 11 * s, 5.5 * s, 3.7, 5.7, seed))
    neck = (x, hy + hr)
    hip = (x + 1.5 * s, foot_y - 40 * s)
    out.append(curve(neck, hip, 0.06, seed + 2))
    sh = fig_shoulder(x, foot_y, s)
    for i, (ax, ay) in enumerate(arms or [(-16, 38), (16, 38)]):
        out.append(curve(sh, (x + ax * s, sh[1] + ay * s), 0.12 if ax < 0 else -0.12, seed + 3 + i))
    for i, (lx, ly) in enumerate(legs or [(-12, 0), (12, 0)]):
        out.append(curve(hip, (x + lx * s, foot_y + ly), 0.08 if lx < 0 else -0.08, seed + 6 + i))
    return out


def reach_arm(x, foot_y, s, target):
    sh = fig_shoulder(x, foot_y, s)
    arm = ((target[0] - x) / s, (target[1] - sh[1]) / s)
    if math.hypot(*arm) > 52:
        raise ValueError(f'Brazo demasiado largo para tocar {target}: {math.hypot(*arm):.0f}')
    return arm


# ---------------------------------------------------------------- cola de una lapicera

class Scene:
    def __init__(self, sid, start, end, read=0.8):
        self.id, self.start, self.end, self.read = sid, start, end, read
        self.items = []      # (gid, path, color, width, onset, speed)
        self.drags = []      # dict(gid, t0, t1, dx, dy, also)
        self.erases = []     # dict(name, gids, t0, t1): borrado acotado (no es una segunda lapicera)

    def add(self, gid, paths, onset, color=INK, width=2.2, speed=260.0):
        for p in (paths if isinstance(paths[0], list) else [paths]):
            self.items.append(dict(gid=gid, path=p, color=color, width=width, onset=onset, speed=speed))

    def text(self, gid, text, x, y, cap, onset, color=INK, align='left', speed=330.0):
        strokes, w = text_strokes(text, x, y, cap, seed=hash(gid) & 0xffff, align=align)
        for st in strokes:
            self.items.append(dict(gid=gid, path=st, color=color, width=1.9, onset=onset, speed=speed, text=True))
        return w

    def drag(self, gid, t0, t1, dx, dy, also=()):
        self.drags.append(dict(gid=gid, t0=t0, t1=t1, dx=dx, dy=dy, also=list(also)))

    def dump(self):
        agg = {}
        for it in self.items:
            a = agg.setdefault(it['gid'], [it['t0'], it['t1'], 0, it['onset']])
            a[1] = it['t1']; a[2] += 1
        for g, (a, b, n, o) in agg.items():
            print(f"   {g:16s} pedido {o:6.2f}  {a:6.2f}-{b:6.2f}  ({n} trazos)", file=sys.stderr)

    def schedule(self):
        """Cola serial de una lapicera. Si no entra antes del corte, acelera la mano de toda la
        escena en forma pareja (mismo ritmo relativo), sin bajar de 0.55x."""
        factor = 1.0
        while True:
            last = self._place(factor)
            if last <= self.end - self.read:
                break
            factor -= 0.03
            if factor < 0.8:
                self.dump()
                raise SystemExit(f'Escena {self.id}: no deja {self.read}s de lectura ni a 1.25x (termina {last:.2f}, corte {self.end}); simplificar')
        self.factor = factor
        if '-v' in sys.argv:
            self.dump()
        print(f'{self.id}: lapicera {self.start:.2f}-{last:.2f} (corte {self.end}) ritmo x{1 / factor:.2f}', file=sys.stderr)

    def _place(self, f):
        t = self.start - 0.12           # el primer trazo ya se ve en el cuadro del corte
        blocked = [(d['t0'] - 0.25, d['t1'] + 0.35) for d in self.drags]
        for it in self.items:
            length = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(it['path'], it['path'][1:])) or 1.0
            dur = max(0.035, f * length / it['speed'])
            gap = f * (0.025 if (it.get('text') or length < 8) else 0.06)
            t = max(t + gap, it['onset'] if it['onset'] > self.start + 0.01 else self.start - 0.06)
            for a, b in blocked:          # la lapicera para durante las ediciones
                if t < b and t + dur > a:
                    t = b
            it['t0'], it['t1'], it['len'] = t, t + dur, length
            t += dur
        return max(it['t1'] for it in self.items)


def offset_of(scene, gid, t):
    dx = dy = 0.0
    for d in scene.drags:
        if (d['gid'] == gid or gid in d['also']) and t >= d['t0']:
            u = min(1.0, (t - d['t0']) / (d['t1'] - d['t0']))
            u = u * u * (3 - 2 * u)
            dx += d['dx'] * u
            dy += d['dy'] * u
    return dx, dy


# ---------------------------------------------------------------- guion visual
W = json.loads((RUN / 'audio/words.json').read_text())['words']


def wt(i):
    return W[i]['start']


def word_time(word, occurrence=1, after=0.0):
    n = 0
    for w in W:
        if w['start'] >= after and w['word'].strip('.,:¿?').lower() == word.strip('.,:¿?').lower():
            n += 1
            if n == occurrence:
                return w['start']
    raise KeyError(word)


# ---------------------------------------------------------------- formas de este guion (fuegos artificiales)

def spline(pts, step=3.0, amp=0.35, seed=0):
    """Curva suave (Catmull-Rom) que pasa por los puntos: contornos orgánicos a mano."""
    P = [pts[0]] + list(pts) + [pts[-1]]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        n = max(2, int(math.hypot(p2[0] - p1[0], p2[1] - p1[1]) / step))
        for j in range(n):
            u = j / n
            out.append(tuple(0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * u + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * u * u
                                    + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * u ** 3) for k in (0, 1)))
    out.append(pts[-1])
    return wobble(out, amp, seed)


def polar(cx, cy, r, a):
    return (cx + r * math.cos(a), cy + r * math.sin(a))


DIAG = [math.pi / 4, 3 * math.pi / 4, 5 * math.pi / 4, 7 * math.pi / 4]   # rayos que parten el estallido en 4 gajos


def burst(cx, cy, r, seed=0, r0=10, tips=True, sparks=True):
    """Estallido: 4 rayos largos en diagonal (bordes de los gajos) + 4 chispas cortas en el medio de cada gajo
    y una bolita en la punta de cada rayo largo. Devuelve lista de trazos."""
    out = []
    for k, a in enumerate(DIAG):
        out.append(line(polar(cx, cy, r0, a), polar(cx, cy, r, a), seed=seed + k))
    for k, a in enumerate(DIAG if tips else []):
        out.append(ellipse(*polar(cx, cy, r + 5, a), 3.2, 3.2, seed=seed + 10 + k))
    for k in range(4 if sparks else 0):   # chispas cortas en el borde exterior de cada gajo
        a = k * math.pi / 2
        out.append(line(polar(cx, cy, r * 0.82, a), polar(cx, cy, r * 1.02, a), 2, seed + 20 + k))
    return out


def flame(x, base, h, seed=0):
    """Llamita de un trazo: sube por un lado hasta la punta y baja por el otro."""
    w = h * 0.32
    return spline([(x - w * 0.9, base), (x - w, base - h * 0.4), (x - w * 0.2, base - h * 0.75), (x, base - h),
                   (x + w * 0.35, base - h * 0.62), (x + w, base - h * 0.35), (x + w * 0.85, base)], step=2.5, seed=seed)


def dot(x, y, r=3.6, seed=0):
    return ellipse(x, y, r, r, seed=seed)


def square(x, y, s, seed=0):
    return poly([(x, y), (x + s, y), (x + s, y + s), (x, y + s)], True, seed)


def hatch_square(x, y, s, n, seed=0, cross=False):
    """Relleno a mano del cuadradito: n rayas diagonales (y cruzadas si cross)."""
    out = []
    for k in range(1, n + 1):
        d = 2 * s * k / (n + 1)
        a = (x + max(0, d - s), y + min(s, d))
        b = (x + min(s, d), y + max(0, d - s))
        out.append(line(a, b, 2, seed + k, amp=0.3))
    if cross:
        for k in range(1, n + 1):
            d = 2 * s * k / (n + 1)
            a = (x + s - max(0, d - s), y + min(s, d))
            b = (x + s - min(s, d), y + max(0, d - s))
            out.append(line(a, b, 2, seed + 40 + k, amp=0.3))
    return out


def sky_hatch(x0, y0, x1, y1, gap, seed=0, hole=None):
    """Sombreado del cielo: rayas horizontales; hole=(cx, cy, r) deja un hueco claro (lavado)."""
    out, k, y = [], 0, y0 + gap
    while y < y1 - 3:
        segs = [(x0 + 3, x1 - 3)]
        if hole:
            hx, hy, hr = hole
            if abs(y - hy) < hr:
                w = math.sqrt(hr * hr - (y - hy) ** 2)
                segs = [(x0 + 3, hx - w), (hx + w, x1 - 3)]
        for a, b in segs:
            if b - a > 6:
                out.append(line((a, y), (b, y), seed=seed + k, amp=0.4))
                k += 1
        y += gap
    return out


def wave(p, q, amp=6, waves=4, seed=0):
    """Onda de luz ondulada de p a q."""
    L = math.hypot(q[0] - p[0], q[1] - p[1])
    ux, uy = (q[0] - p[0]) / L, (q[1] - p[1]) / L
    n = 60
    return wobble([(p[0] + ux * L * i / n - uy * amp * math.sin(2 * math.pi * waves * i / n),
                    p[1] + uy * L * i / n + ux * amp * math.sin(2 * math.pi * waves * i / n)) for i in range(n + 1)], 0.2, seed)


def sparkle(cx, cy, r, seed=0):
    out = []
    for k in range(4):
        a = k * math.pi / 4
        out.append(line(polar(cx, cy, -r, a), polar(cx, cy, r, a), 2, seed + k))
    return out


SCENES = []


def build():
    # A · Gancho: cada color = un metal; estallido en 4 gajos con "?"; el azul, el que más cuesta (0–6.1)
    s = Scene('gancho', 0.0, 6.1, read=0.3)
    s.text('lbl-color', 'color', 112, 74, 22, 0.0, speed=560)
    C = (180, 252)
    s.add('estallido', burst(*C, 118, 1), word_time('fuegos'), speed=1500)
    s.text('lbl-metal', '= metal', 186, 74, 22, word_time('metal.'), color=RED, speed=560)
    qs = []
    for k, a in enumerate((-math.pi / 2, math.pi, 0.0, math.pi / 2)):   # arriba, izquierda, derecha, abajo
        px, py = polar(*C, 70, a)
        qs += text_strokes('?', px, py + 9, 20, seed=60 + k, align='center')[0]
    for st in qs:
        s.items.append(dict(gid='preguntas', path=st, color=INK, width=1.9, onset=word_time('Y', 1), speed=560, text=True))
    s.add('marca-azul', ellipse(C[0], C[1] + 68, 22, 20, seed=70), word_time('azul', 1) - 0.05, color=RED, width=2.4, speed=520)
    s.text('lbl-azul', '¿azul?', 180, 410, 22, word_time('que', 1) - 0.1, color=RED, align='center', speed=600)
    SCENES.append(s)

    # B · Calor → energía → escalón → luz: un solo lienzo que se va completando (6.1–17.35)
    s = Scene('escalon', 6.1, 17.35, read=0.25)
    M = (80, 140)
    s.add('metal', ellipse(*M, 22, 22, seed=100), 6.1, width=2.4, speed=420)
    s.text('lbl-metal2', 'metal', 80, 104, 15, word_time('empieza'), align='center', color=GRAY, speed=560)
    s.add('llamas', [flame(58, 206, 30, 101), flame(80, 210, 40, 102), flame(102, 206, 30, 103)], word_time('calor', 1), color=RED, width=2.2, speed=520)
    s.text('lbl-calor', 'calor', 80, 236, 16, word_time('explosión.'), align='center', color=RED, speed=560)
    A = (252, 140)
    s.add('zoom', [line((86, 119), (214, 100), seed=104, amp=0.3), line((86, 161), (214, 180), seed=105, amp=0.3)], word_time('Ese'), color=GRAY, width=1.2, speed=1600)
    s.add('atomo', [ellipse(*A, 46, 46, seed=106), ellipse(*A, 9, 9, seed=107)], word_time('Ese') + 0.15, width=2.2, speed=1000)
    s.add('flecha-energia', arrow((112, 196), (214, 168), 108, curve=0.18), word_time('da'), color=RED, width=2.4, speed=650)
    s.text('lbl-energia', 'energía', 128, 230, 15, word_time('energía', 1) + 0.15, color=RED, speed=600)
    s.add('electron', dot(A[0] + 46, A[1], 4.2, 109), word_time('electrones'), color=RED, width=3.4, speed=220)
    s.text('lbl-electron', 'electrón', 220, 224, 15, word_time('electrones') + 0.25, color=GRAY, speed=600)
    # escalera: peldaño de abajo (y=395) y de arriba (y=315)
    s.add('escalera', poly([(60, 395), (180, 395), (180, 315), (300, 315)], seed=111), word_time('Es', 1, 12.0), width=2.4, speed=900)
    s.add('e-escalon', dot(110, 386, 4.6, 112), word_time('como', 1), color=RED, width=3.6, speed=220)
    s.text('lbl-escalon', 'escalón', 214, 344, 15, word_time('si', 1, 12.0), color=GRAY, speed=760)
    t0 = word_time('escalón.') + 0.25
    s.drag('e-escalon', t0, t0 + 0.5, 130, -80)              # el electrón sube el escalón
    t0 = word_time('bajar,') + 0.08
    s.drag('e-escalon', t0, t0 + 0.6, -130, 80)              # y vuelve a bajar
    s.add('onda', wave((100, 374), (48, 292), 5, 4, 113), word_time('sueltan') + 0.1, color=RED, width=2.2, speed=420)
    s.add('destello', sparkle(40, 280, 9, 114), word_time('como', 2), color=RED, width=2.0, speed=500)
    s.text('lbl-luz', 'luz', 22, 330, 17, word_time('luz.'), color=RED, speed=560)
    SCENES.append(s)

    # C · Tabla metal = color, se completa fila por fila (17.35–25.45)
    s = Scene('tabla', 17.35, 25.55, read=0.15)
    x0, x1, y0, y1, xc = 30, 330, 70, 400, 182
    s.add('tabla', [poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], True, 200), line((x0, 122), (x1, 122), seed=201),
                    line((xc, y0), (xc, y1), seed=202)], 17.35, speed=1900)
    s.text('lbl-hmetal', 'metal', 52, 106, 17, word_time('metal', 3), color=GRAY, speed=600)
    s.text('lbl-hcolor', 'color', 204, 106, 17, word_time('color.', 2) - 0.1, color=GRAY, speed=600)
    rows = (('Estroncio,', 'estroncio', 'rojo', RED, 3, False), ('Bario,', 'bario', 'verde', INK, 3, False),
            ('Sodio,', 'sodio', 'amarillo', GRAY, 2, False), ('Cobre,', 'cobre', 'azul', INK, 3, False))
    for k, (word, name, col, colr, nh, cross) in enumerate(rows):
        yb = 172 + 70 * k
        tw = word_time(word)
        s.text(f'm-{name}', name, 44, yb, 16, tw - 0.05, speed=700)
        cw = word_time(col, 1, tw)
        s.add(f'sq-{col}', square(196, yb - 22, 26, 210 + k), cw - 0.1, speed=900)
        s.add(f'pinta-{col}', hatch_square(196, yb - 22, 26, nh, 220 + 10 * k, cross), cw, color=colr if colr != GRAY else GRAY,
              width=1.6, speed=900)
        s.text(f'c-{col}', col, 232, yb, 14, cw + 0.15, color=RED if col == 'rojo' else INK, speed=850)
    SCENES.append(s)

    # D · El azul se pierde en el cielo al anochecer; más brillante → desteñido (25.45–34.05)
    s = Scene('cielo', 25.55, 34.12, read=0.2)
    P1 = (30, 60, 330, 205)
    B1 = (180, 132)
    s.add('cuadro1', poly([P1[:2], (P1[2], P1[1]), P1[2:], (P1[0], P1[3])], True, 300), 25.55, speed=1800)
    s.add('estallido-azul', burst(*B1, 50, 301, r0=6), word_time('azul', 3) + 0.1, color=GRAY, width=1.5, speed=1200)
    s.add('cielo1', sky_hatch(*P1, 14, 310), word_time('cielo'), color=GRAY, width=1.4, speed=3200)
    s.text('lbl-cielo', 'cielo azul', 34, 232, 15, word_time('también') + 0.1, color=GRAY, speed=800)
    s.add('flecha-pierde', arrow((236, 222), (204, 160), 320, curve=-0.15), word_time('y', 1, 29.9), color=RED, width=2.2, speed=650)
    s.text('lbl-pierde', 'se pierde', 214, 236, 15, word_time('pierde.') + 0.05, color=RED, speed=800)
    P2 = (30, 262, 330, 405)
    B2 = (180, 334)
    s.add('cuadro2', poly([P2[:2], (P2[2], P2[1]), P2[2:], (P2[0], P2[3])], True, 330), word_time('Si', 1, 31.0) - 0.15, speed=1800)
    s.add('estallido-fuerte', burst(*B2, 52, 350, r0=6, tips=False), word_time('lo', 1, 31.0), width=3.2, speed=1600)
    s.add('cielo2', sky_hatch(*P2, 22, 340, hole=(B2[0], B2[1], 64)), word_time('brillante,'), color=GRAY, width=1.4, speed=3600)
    s.text('lbl-destenido', 'desteñido', 180, 434, 16, word_time('desteñido.'), color=RED, align='center', speed=800)
    SCENES.append(s)

    # E · Un químico, más de veinte azules; se tachan todos menos uno, que se arrastra junto al tono buscado (34.05–40.7)
    s = Scene('veinte', 34.12, 40.7, read=0.2)
    fx, fy, fs = 62, 236, 0.85
    s.add('piso', line((22, fy), (104, fy), seed=400), 34.12, speed=1400)
    hand = (102, 178)
    s.add('quimico', figure(fx, fy, fs, face='smile', look=2, arms=[(-14, 34), reach_arm(fx, fy, fs, hand)], seed=401), word_time('químico'), speed=1300)
    T = (240, 312, 40)
    s.add('meta', [poly([(T[0], T[1]), (T[0] + T[2], T[1]), (T[0] + T[2], T[1] + T[2]), (T[0], T[1] + T[2])], True, 402)]
          + hatch_square(T[0], T[1], T[2], 4, 403), word_time('dice'), speed=1500, width=1.8)
    s.text('lbl-meta', 'ideal', 260, 378, 14, word_time('dice') + 0.3, align='center', color=GRAY, speed=760)
    s.text('lbl-veinte', 'más de 20', 204, 90, 15, word_time('más', 1, 35.0) - 0.05, color=RED, align='center', speed=900)
    cs, gx = 24, 120                                            # tiras de cuadraditos: contorno + divisiones en un solo trazo
    for r, n in enumerate((7, 7, 6)):
        y = 108 + 38 * r
        x1 = gx + cs * n
        outline = poly([(gx, y), (x1, y), (x1, y + cs), (gx, y + cs)], True, 410 + r)
        mz = []
        for k in range(1, n):
            xk = gx + cs * k
            a, b = (y, y + cs) if k % 2 else (y + cs, y)
            mz += [(xk, a), (xk, b)]
        s.add(f'azules-{r + 1}', [outline, poly(mz, seed=420 + r)], word_time('veinte') - 0.05 + 0.3 * r, speed=1500, width=1.9)
    ox, oy = gx + cs * 6 + 12, 108 + 38 * 2                    # el único que se salva: suelto al final de la fila 3
    s.add('azul-21', square(ox, oy, cs, 430), word_time('versiones'), speed=1200, width=1.9)
    strikes = [line((gx - 8, y + 13), (gx + cs * n + 6, y + 10), seed=440 + r) for r, (y, n) in enumerate(((108, 7), (146, 7), (184, 6)))]
    s.add('tachar', strikes, word_time('y', 1, 38.0) - 0.15, color=RED, width=2.2, speed=1400)
    s.add('elegido', ellipse(ox + 12, oy + 12, 18, 18, seed=450), word_time('una', 1, 38.0), color=RED, width=2.4, speed=650)
    t0 = word_time('acerca') - 0.05
    s.drag('elegido', t0, t0 + 0.8, 204 - ox, T[1] + 8 - oy, also=('azul-21',))
    SCENES.append(s)

    # F · Cierre: el estallido del principio con sus colores; el azul, intenso y el más difícil; ¿tu favorito? (40.7–DUR)
    s = Scene('cierre', 40.7, DUR, read=0.6)
    C = (180, 214)
    s.add('estallido-final', burst(*C, 112, 500, sparks=False), 40.7, speed=2000)
    wedge = []
    for k, d in enumerate(range(26, 84, 7)):                   # gajo de abajo bien relleno: azul intenso
        wedge.append(line((C[0] - d + 6, C[1] + d), (C[0] + d - 6, C[1] + d), seed=510 + k, amp=0.3))
    s.add('azul-intenso', wedge, word_time('azul', 1, 41.0), width=2.6, speed=1700)
    s.text('f-azul', 'azul', 180, 340, 20, word_time('intenso,') + 0.1, align='center', speed=800)
    s.text('f-rojo', 'rojo', 180, 162, 16, word_time('es', 1, 43.0), color=RED, align='center', speed=800)
    s.text('f-verde', 'verde', 124, 220, 14, word_time('es', 1, 43.0) + 0.3, align='center', speed=800)
    s.text('f-dificil', 'difícil', 180, 374, 17, word_time('difícil.'), color=RED, align='center', speed=900)
    s.text('f-amarillo', 'amarillo', 238, 220, 14, word_time('difícil.') + 0.3, align='center', color=GRAY, speed=850)
    s.text('f-favorito', '?', 180, 428, 34, word_time('¿Cuál'), color=RED, align='center', speed=600)
    SCENES.append(s)
    for sc in SCENES:
        sc.schedule()


build()

# ---------------------------------------------------------------- subtítulos
CAPS = [
    'Cada color de los fuegos artificiales', 'sale de un metal.', 'Y el azul es el que más cuesta.',
    'Todo empieza con el calor', 'de la explosión.', 'Ese calor les da energía', 'a los electrones del metal.',
    'Es como si subieran un escalón.', 'Al bajar,', 'sueltan esa energía como luz.', 'Y cada metal tiene su color.',
    'Estroncio, rojo.', 'Bario, verde.', 'Sodio, amarillo.', 'Cobre, azul.',
    'Pero el azul tiene un problema:', 'el cielo al anochecer', 'también es azul,', 'y se pierde.',
    'Si lo hacés más brillante,', 'se ve desteñido.', 'Un químico que lo estudia', 'dice que tiene más de veinte',
    'versiones de azul,', 'y solo una se acerca de verdad.',
    'Así que, si ves', 'un azul bien intenso,', 'es el color más difícil.', '¿Cuál es tu favorito?',
]


def build_caps():
    caps, i = [], 0
    for text in CAPS:
        n = len(text.split())
        chunk = W[i:i + n]
        if ' '.join(w['word'] for w in chunk) != text:
            raise SystemExit(f'Subtítulo distinto de la voz: {text}')
        caps.append(dict(id=f'c{len(caps) + 1:02d}', text=text, start=max(chunk[0]['start'], chunk[0]['end'] - 0.45)))
        i += n
    assert i == len(W)
    for k, c in enumerate(caps):
        c['end'] = caps[k + 1]['start'] if k + 1 < len(caps) else W[-1]['end'] + 0.45
        strokes, w = text_strokes(c['text'], LW / 2, CAP_Y, CAP_H, seed=k, align='center')
        if w > 320:
            raise SystemExit(f'Subtítulo demasiado ancho ({w:.0f} > 320): {c["text"]}')
        c['strokes'], c['width'] = strokes, w
    return caps


CAPTIONS = build_caps()

# ---------------------------------------------------------------- dibujo


def stroke_path(ctx, pts, upto):
    """Dibuja el trazo hasta la longitud `upto`."""
    ctx.move_to(*pts[0])
    acc = 0.0
    for a, b in zip(pts, pts[1:]):
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        if acc + d >= upto:
            u = (upto - acc) / d if d else 1
            ctx.line_to(a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)
            return
        ctx.line_to(*b)
        acc += d


CURSOR = [(0, 0), (0, 17), (4.5, 13), (7.5, 20), (10, 19), (7, 12.5), (12.5, 12.5)]


def render(t):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, LW * S, LH * S)
    ctx = cairo.Context(surf)
    ctx.set_source_rgb(1, 1, 1)
    ctx.paint()
    ctx.scale(S, S)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    scene = next((sc for sc in SCENES if sc.start <= t < sc.end), SCENES[-1])
    for it in scene.items:
        if t < it['t0']:
            continue
        u = min(1.0, (t - it['t0']) / (it['t1'] - it['t0']))
        u = u * u * (3 - 2 * u) if not it.get('text') else u   # la mano acelera y frena
        dx, dy = offset_of(scene, it['gid'], t)
        ctx.save()
        ctx.translate(dx, dy)
        ctx.set_source_rgb(*it['color'])
        ctx.set_line_width(it['width'])
        stroke_path(ctx, it['path'], it['len'] * u)
        ctx.stroke()
        ctx.restore()
    for d in scene.drags:   # interfaz de edición: selección, cursor, arrastre, soltar
        if d['t0'] - 0.25 <= t < d['t1'] + 0.3:
            pts = [p for it in scene.items if it['gid'] == d['gid'] or it['gid'] in d['also'] for p in it['path']]
            dx, dy = offset_of(scene, d['gid'], t)
            x0, x1 = min(p[0] for p in pts) + dx - 5, max(p[0] for p in pts) + dx + 5
            y0, y1 = min(p[1] for p in pts) + dy - 5, max(p[1] for p in pts) + dy + 5
            ctx.set_source_rgb(0.2, 0.45, 0.85)
            ctx.set_line_width(1.0)
            ctx.set_dash([4, 3])
            ctx.rectangle(x0, y0, x1 - x0, y1 - y0)
            ctx.stroke()
            ctx.set_dash([])
            for hx, hy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
                ctx.rectangle(hx - 2, hy - 2, 4, 4)
                ctx.fill()
            cx, cy = (x0 + x1) / 2 + 2, (y0 + y1) / 2 + 2
            if t < d['t0']:
                k = (t - (d['t0'] - 0.25)) / 0.25
                cx, cy = cx + 40 * (1 - k), cy + 30 * (1 - k)
            ctx.save()
            ctx.translate(cx, cy)
            ctx.move_to(*CURSOR[0])
            for p in CURSOR[1:]:
                ctx.line_to(*p)
            ctx.close_path()
            ctx.set_source_rgb(1, 1, 1)
            ctx.fill_preserve()
            ctx.set_source_rgb(*INK)
            ctx.set_line_width(1.1)
            ctx.stroke()
            ctx.restore()
    cap = next((c for c in CAPTIONS if c['start'] <= t < c['end']), None)
    if cap:
        ctx.set_source_rgb(*GRAY)
        ctx.set_line_width(0.75)
        for st in cap['strokes']:
            ctx.move_to(*st[0])
            for p in st[1:]:
                ctx.line_to(*p)
            ctx.stroke()
    return surf


def to_bytes(surf):
    import numpy as np
    a = np.ndarray((LH * S, LW * S, 4), np.uint8, surf.get_data())
    return a[:, :, [2, 1, 0]].tobytes()


def stroke_ledger():
    out = []
    for sc in SCENES:
        for k, it in enumerate(sc.items):
            out.append(dict(scene=sc.id, id=f'{sc.id}-{k:03d}', gid=it['gid'], start=round(it['t0'], 4), end=round(it['t1'], 4)))
    return {'strokes': out, 'drags': [dict(scene=sc.id, **d) for sc in SCENES for d in sc.drags]}


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'still':
        render(float(sys.argv[2])).write_to_png(sys.argv[3])
    elif mode == 'strokes':
        Path(sys.argv[2]).write_text(json.dumps(stroke_ledger(), indent=1))
    elif mode == 'sheet':
        from PIL import Image
        import numpy as np
        times = [float(x) for x in sys.argv[3].split(',')] if len(sys.argv) > 3 else [round(i * DUR / 24, 2) for i in range(24)]
        ims = [Image.frombytes('RGB', (LW * S, LH * S), to_bytes(render(t))).resize((LW, LH)) for t in times]
        cols = 8
        sheet = Image.new('RGB', (cols * LW, math.ceil(len(ims) / cols) * LH), 'gray')
        for i, im in enumerate(ims):
            sheet.paste(im, ((i % cols) * LW, (i // cols) * LH))
        sheet.save(sys.argv[2])
    elif mode == 'video':
        cmd = ['ffmpeg', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{LW * S}x{LH * S}', '-r', str(FPS),
               '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', sys.argv[2]]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for f in range(NFRAMES):
            p.stdin.write(to_bytes(render(f / FPS)))
        p.stdin.close()
        sys.exit(p.wait())
