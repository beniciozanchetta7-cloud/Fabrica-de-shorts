#!/usr/bin/env python3
"""Renderer local B9 (pizarra blanca, 9:16 nativo) para v2 2026-12-27 "Por qué el trueno llega después del rayo".

Lienzo lógico 360x640, salida 1080x1920 (x3), 24 fps. Todo lo que se dibuja es una
lista editable de trazos; UNA sola lapicera global por lienzo (cola serial con
levantadas de lápiz). Letra: Hershey "futural" (trazo simple, MIT) con temblor de
mano y tildes del español agregadas como trazos propios.

Uso: python3 render_b9.py still T out.png | sheet out.png [t1,t2,..] | video out.mp4 | strokes out.json
"""
import json
import zlib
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
DUR = 42.8
NFRAMES = int(DUR * FPS)
INK = (0.07, 0.07, 0.08)
RED = (0.78, 0.18, 0.16)
GRAY = (0.34, 0.34, 0.34)
CAP_Y = 478          # línea base de subtítulos (lógico), por encima de la zona de UI de TikTok
CAP_H = 13           # altura de mayúscula (39 px de salida, como la referencia V30)

_font = HersheyFonts()
_font.load_default_font('futural')
_font.normalize_rendering(20)


def _wave_row(y, x0=2.9, x1=15.7):
    return [(x0 + (x1 - x0) * i / 12, y + 1.1 * math.sin(math.pi * 2 * i / 12)) for i in range(13)]


def _ring(cx, cy, r):
    return [(cx + r * math.cos(2 * math.pi * i / 10), cy + r * math.sin(2 * math.pi * i / 10)) for i in range(11)]


# Signos que futural no trae, dibujados como trazos propios en el mismo espacio de glifo (base y=5, mayúscula y=20)
CUSTOM = {'≈': [_wave_row(13.6), _wave_row(9.4)],
          '÷': [[(2.9, 11.4), (15.7, 11.4)], _ring(9.3, 15.8, 0.8), _ring(9.3, 7.0, 0.8)],
          '°': [_ring(3.6, 17.6, 2.4)]}


def _glyph_strokes(ch):
    if ch in CUSTOM:
        return [list(s) for s in CUSTOM[ch]]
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
        if ch == 'í':   # la i sin punto: el punto se reemplaza por la tilde
            strokes = [st for st in strokes if min(p[1] for p in st) < 17]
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
                strokes.append([(mid - 1.1, top), (mid + 1.5, top + 3.0)])   # tilde centrada sobre la vocal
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
        strokes, w = text_strokes(text, x, y, cap, seed=zlib.crc32(gid.encode()) & 0xffff, align=align)
        for st in strokes:
            self.items.append(dict(gid=gid, path=st, color=color, width=1.9, onset=onset, speed=speed, text=True))
        return w

    def erase(self, name, gids, t0, t1):
        """Borrado acotado tipo deshacer: los trazos de gids se retiran del último al primero entre t0 y t1."""
        self.erases.append(dict(name=name, gids=list(gids), t0=t0, t1=t1))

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
        blocked = [(d['t0'] - 0.25, d['t1'] + 0.35) for d in self.drags] + [(e['t0'] - 0.05, e['t1'] + 0.1) for e in self.erases]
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



# ---------------------------------------------------------------- formas de este guion (rayo y trueno)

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


def dot(x, y, r=3.6, seed=0):
    return ellipse(x, y, r, r, seed=seed)


def box(x0, y0, x1, y1, seed=0):
    return poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], True, seed)


def thermo(x, ytop, ybot, seed=0, ticks=4):
    out = [line((x - 6, ybot - 7), (x - 6, ytop), seed=seed) + arc(x, ytop, 6, math.pi, 2 * math.pi, seed + 1)[1:]
           + line((x + 6, ytop), (x + 6, ybot - 7), seed=seed + 2)[1:],
           ellipse(x, ybot + 2, 10, 10, seed=seed + 3)]
    for k in range(ticks):
        y = ytop + 14 + k * (ybot - ytop - 30) / max(1, ticks - 1)
        out.append(line((x + 9, y), (x + 15, y), 1, seed + 4 + k))
    return out


def cloud(cx, cy, w, seed=0):
    """Nube de tormenta: contorno de bultos y base plana."""
    h = w * 0.42
    pts = [(cx - w / 2, cy + h * 0.3), (cx - w * 0.52, cy - h * 0.05), (cx - w * 0.36, cy - h * 0.35), (cx - w * 0.18, cy - h * 0.3),
           (cx - w * 0.08, cy - h * 0.62), (cx + w * 0.14, cy - h * 0.6), (cx + w * 0.26, cy - h * 0.3), (cx + w * 0.44, cy - h * 0.28),
           (cx + w * 0.52, cy + h * 0.02), (cx + w * 0.48, cy + h * 0.3)]
    return [spline(pts, seed=seed), line((cx + w * 0.48, cy + h * 0.3), (cx - w / 2, cy + h * 0.3), seed=seed + 1)]


def bolt(x0, y0, x1, y1, n=5, amp=14, seed=0):
    """Rayo en zigzag de (x0,y0) a (x1,y1)."""
    rng = random.Random(seed)
    pts = [(x0, y0)]
    for k in range(1, n):
        u = k / n
        side = amp if k % 2 else -amp
        pts.append((x0 + (x1 - x0) * u + side + rng.uniform(-3, 3), y0 + (y1 - y0) * u))
    pts.append((x1, y1))
    return poly(pts, seed=seed)


def house(x0, x1, ybase, ywall, yapex, seed=0):
    """Casa en corte: techo a dos aguas con alero, paredes y piso. Devuelve trazos y la puerta aparte."""
    over = 10
    cx = (x0 + x1) / 2
    roof = poly([(x0 - over, ywall + 4), (cx, yapex), (x1 + over, ywall + 4)], seed=seed)
    walls = poly([(x0, ywall), (x0, ybase), (x1, ybase), (x1, ywall)], seed=seed + 1)
    return [roof, walls]


def door(x1, ybase, seed=0):
    return [poly([(x1, ybase - 40), (x1 - 20, ybase - 40), (x1 - 20, ybase)], seed=seed), dot(x1 - 6, ybase - 20, 1.3, seed + 1)]


def counting_figure(x, foot_y, s, seed=0, face='o'):
    """Persona adentro de la casa con una mano levantada contando con los dedos."""
    hand = (x + 18 * s, fig_shoulder(x, foot_y, s)[1] - 22 * s)
    arm = reach_arm(x, foot_y, s, hand)
    fig = figure(x, foot_y, s, face=face, look=1.5 * s, arms=[(-14, 34), arm], seed=seed)
    fingers = [line(hand, (hand[0] + dx * s, hand[1] - 9 * s), 1, seed + 20 + k) for k, dx in enumerate((-4, 0, 4))]
    return fig, fingers, hand


def sound_arcs(cx, cy, r0, dr, n, a0, a1, seed=0):
    return [arc(cx, cy, r0 + k * dr, a0, a1, seed + k) for k in range(n)]


def sun(cx, cy, r, seed=0):
    out = [ellipse(cx, cy, r, r, seed=seed)]
    for k in range(6):
        a = k * math.pi / 3 + 0.3
        out.append(line(polar(cx, cy, r + 5, a), polar(cx, cy, r + 13, a), 2, seed + 1 + k))
    return out


def radial_arrows(cx, cy, r0, r1, angles, seed=0):
    out = []
    for k, a in enumerate(angles):
        out += arrow(polar(cx, cy, r0, a), polar(cx, cy, r1, a), seed + k)
    return out


def tally(x, y, n=4, h=22, seed=0):
    out = [line((x + 8 * k, y), (x + 8 * k - 1, y - h), 2, seed + k, amp=0.3) for k in range(n)]
    out.append(line((x - 6, y - 4), (x + 8 * (n - 1) + 6, y - h + 4), 2, seed + n, amp=0.3))
    return out


SCENES = []


def build():
    # A · Gancho: contá los segundos entre el rayo y el trueno (persona ADENTRO de la casa, bajo techo)
    C1 = word_time('El', 1, 6.3) - 0.25
    s = Scene('tormenta', 0.0, C1, read=0.3)
    GY = 330
    s.add('suelo', line((24, GY), (336, GY), seed=1, amp=0.4), 0.0, speed=2400)
    s.add('casa', house(206, 318, GY, 246, 196, seed=2), 0.0, speed=2400)
    fig, fingers, hand = counting_figure(236, GY - 2, 0.62, seed=10)
    s.add('persona', fig, 0.0, speed=2400)
    s.add('dedos', fingers, word_time('segundos', 1) - 0.1, speed=500)
    s.text('lbl-cuenta', '1, 2, 3...', 262, 182, 15, word_time('segundos', 1) + 0.1, color=GRAY, align='center', speed=1200)
    s.add('nube', cloud(96, 98, 132, seed=20), word_time('rayo', 1) - 0.45, speed=2200)
    s.add('rayo', bolt(100, 126, 82, GY, 6, 13, seed=21), word_time('rayo', 1), color=RED, width=2.6, speed=1400)
    s.add('ondas', sound_arcs(84, 228, 24, 11, 3, -0.6, 0.6, seed=22), word_time('trueno:', 1), color=GRAY, width=1.8, speed=900)
    s.add('distancia', [line((86, GY + 18), (226, GY + 18), seed=23)]
          + [line((86, GY + 10), (86, GY + 26), 1, 24), line((226, GY + 10), (226, GY + 26), 1, 25)],
          word_time('cuántos', 1) - 0.1, width=1.8, speed=900)
    s.text('lbl-km', '¿km?', 156, GY + 46, 18, word_time('kilómetros', 1), color=RED, align='center', speed=800)
    SCENES.append(s)

    # B · El rayo calienta el aire: casi 28.000 grados, unas 5 veces la superficie del Sol
    C2 = word_time('El', 1, 14.0) - 0.25
    s = Scene('calor', C1, C2, read=0.2)
    s.add('b-rayo', bolt(84, 92, 62, 330, 6, 16, seed=40), C1, color=RED, width=3.0, speed=1600)
    s.text('b-lbl-rayo', 'rayo', 72, 370, 14, C1 + 0.3, color=GRAY, align='center', speed=900)
    s.add('b-termo', thermo(142, 96, 330, seed=41), word_time('calienta'), width=2.0, speed=1600)
    s.add('b-fill', line((142, 332), (142, 102), seed=42, amp=0.2), word_time('golpe:') - 0.1, color=RED, width=3.8, speed=360)
    s.text('b-lbl-grados', '≈ 28.000 °C', 168, 112, 18, word_time('veintiocho'), color=RED, speed=900)
    s.add('b-sol', sun(258, 254, 22, seed=43), word_time('unas') - 0.1, width=2.0, speed=2000)
    s.add('b-termo-sol', thermo(318, 236, 330, seed=44, ticks=2), word_time('cinco'), width=2.0, speed=1600)
    s.add('b-fill-sol', line((318, 332), (318, 285), seed=45, amp=0.2), word_time('veces'), color=GRAY, width=3.8, speed=300)
    s.text('b-x5', 'x5', 210, 196, 26, word_time('más', 1, 9.0) - 0.1, color=RED, align='center', speed=700)
    s.text('b-lbl-sol', 'superficie del Sol', 262, 370, 12, word_time('superficie') - 0.25, color=GRAY, align='center', speed=1700)
    SCENES.append(s)

    # C · El aire se expande y se contrae: ese golpe es el trueno
    C3 = word_time('La', 1, 19.5) - 0.4
    s = Scene('trueno', C2, C3, read=0.3)
    CX, CY = 180, 215
    s.add('c-rayo', bolt(186, 96, 174, 334, 6, 13, seed=60), C2, color=RED, width=2.8, speed=1700)
    s.add('c-aire', ellipse(CX, CY, 44, 44, seed=61), word_time('aire', 2) - 0.1, color=GRAY, width=1.8, speed=900)
    diag = [-2.36, -0.79, 0.79, 2.36]
    s.add('c-fuera', radial_arrows(CX, CY, 50, 86, diag, seed=62), word_time('expande'), width=2.0, speed=1100)
    s.add('c-aire2', ellipse(CX, CY, 94, 94, seed=70), word_time('expande') + 0.2, color=GRAY, width=1.6, speed=1300)
    s.add('c-dentro', radial_arrows(CX, CY, 128, 100, (-0.35, 0.35, math.pi - 0.35, math.pi + 0.35), seed=71), word_time('contraer.'),
          color=RED, width=2.0, speed=1100)
    s.add('c-ondas', sound_arcs(CX, CY, 136, 9, 2, -0.6, 0.6, seed=80) + sound_arcs(CX, CY, 136, 9, 2, math.pi - 0.6, math.pi + 0.6, seed=83),
          word_time('golpe', 1, 17.0), color=GRAY, width=1.8, speed=1400)
    s.text('c-bum', 'BUM', 180, 410, 34, word_time('trueno.', 1, 17.0) - 0.15, color=RED, align='center', speed=1100)
    SCENES.append(s)

    # D · Luz al instante, sonido lento (~3 s por km): dividí por 3; 9 s ≈ 3 km; es una aproximación
    C4 = word_time('Y', 1, 25.0) - 0.25
    s = Scene('carrera', C3, C4, read=0.3)
    GY = 250
    s.add('d-nube', cloud(66, 82, 84, seed=100), C3, speed=2600)
    s.add('d-rayo', bolt(68, 100, 60, GY, 5, 9, seed=101), C3, color=RED, width=2.4, speed=1800)
    s.add('d-suelo', line((24, GY), (336, GY), seed=102, amp=0.4), C3, speed=3000)
    s.add('d-casa', house(258, 328, GY, 196, 162, seed=103), C3, speed=3000)
    fig, fingers, _ = counting_figure(282, GY - 2, 0.46, seed=110, face='smile')
    s.add('d-persona', fig[:-2], C3, speed=3000)   # cabeza, ojos, boca, cuerpo y brazos
    eye = (282 - 4.5 * 0.46 + 1.5 * 0.46, GY - 2 - 92 * 0.46 - 1.8 * 0.46)
    s.add('d-luz', line((72, 168), (eye[0] - 3, eye[1]), seed=111, amp=0.25), word_time('luz', 1) - 0.05, color=RED, width=2.0, speed=1500)
    s.add('d-piernas', fig[-2:], word_time('luz', 1), speed=3000)
    s.text('d-lbl-luz', 'al instante', 160, 158, 13, word_time('casi', 1, 20.5), color=RED, align='center', speed=1100)
    RY, X0, KM = 300, 60, 76
    s.add('d-regla', [line((X0, RY), (X0 + 3 * KM, RY), seed=120)] + [line((X0 + k * KM, RY - 6), (X0 + k * KM, RY + 6), 1, 121 + k) for k in range(4)],
          word_time('El', 1, 22.0) - 0.1, width=2.0, speed=1600)
    s.add('onda', sound_arcs(X0 - 8, RY, 12, 8, 2, -0.8, 0.8, seed=130), word_time('sonido', 1), color=GRAY, width=2.0, speed=900)
    t0 = word_time('más', 1, 23.0)
    s.drag('onda', t0, t0 + 1.1, KM, 0)
    s.text('d-3s', '≈ 3 s', X0 + KM / 2, RY - 14, 12, word_time('tres', 1) - 0.3, color=RED, align='center', speed=1000)
    for k in range(1, 4):
        s.text(f'd-km{k}', f'{k} km', X0 + k * KM, RY + 28, 10, word_time('por', 1, 25.0), color=GRAY, align='center', speed=1300)
    s.text('d-formula', 'segundos ÷ 3 ≈ km', 180, 376, 20, word_time('dividí'), align='center', speed=1300)
    wa = text_strokes('9 s ÷ 3 ', 0, 0, 20)[1] + 7.0 * 20 / 15
    wt_ = text_strokes('9 s ÷ 3 ≈ 3 km', 0, 0, 20)[1]
    xa = 180 - wt_ / 2
    xb = xa + wa
    wapx = text_strokes('≈', 0, 0, 20)[1]
    s.text('d-ejemplo-a', '9 s ÷ 3', xa, 422, 20, word_time('Nueve'), color=RED, speed=1100)
    s.text('d-ejemplo-b', '≈ 3 km', xb, 422, 20, word_time('unos', 1, 30.0) - 0.15, color=RED, speed=1300)
    t0 = word_time('kilómetros.', 1, 29.0) + 0.25
    s.drag('onda', t0, t0 + 0.8, 2 * KM, 0)
    s.add('d-marca-3', ellipse(X0 + 3 * KM, RY + 23, 22, 11, seed=140), t0 + 0.9, color=RED, width=2.0, speed=1100)
    s.add('d-circulo-aprox', ellipse(xb + wapx / 2, 413, 14, 14, seed=141), word_time('aproximación.') - 0.1, color=RED, width=2.2, speed=900)
    s.text('d-lbl-aprox', 'aprox.', 310, 404, 11, word_time('aproximación.') + 0.1, color=GRAY, align='center', speed=1100)
    SCENES.append(s)

    # E · Si escuchás el trueno, estás al alcance: buscá refugio (la persona ya está adentro). Cierre con pregunta.
    s = Scene('refugio', C4, DUR, read=0.6)
    GY = 318
    s.add('e-nube', cloud(110, 116, 108, seed=200), C4, speed=2600)
    s.add('e-rayo', bolt(112, 134, 92, GY, 5, 12, seed=201), C4, color=RED, width=2.6, speed=1800)
    s.add('e-suelo', line((24, GY), (336, GY), seed=202, amp=0.4), C4, speed=3000)
    s.add('e-casa', house(208, 316, GY, 236, 190, seed=203), C4, speed=3000)
    fig, fingers, _ = counting_figure(238, GY - 2, 0.6, seed=210)
    s.add('e-persona', fig, C4, speed=3000)
    s.add('e-ondas', sound_arcs(98, 232, 26, 12, 3, -0.6, 0.6, seed=220), word_time('trueno,', 1, 25.0), color=GRAY, width=1.8, speed=1000)
    s.add('e-alcance', ellipse(180, 206, 160, 174, a0=-1.3, sweep=6.5, seed=221), word_time('alcance'), color=RED, width=2.0, speed=1500)
    s.text('e-lbl-alcance', 'al alcance', 180, 404, 15, word_time('tormenta:'), color=RED, align='center', speed=1000)
    s.add('e-puerta', door(316, GY, seed=230), word_time('refugio.') - 0.3, width=2.2, speed=700)
    s.text('e-lbl-refugio', 'refugio', 262, 176, 15, word_time('refugio.'), color=RED, align='center', speed=1000)
    s.add('e-dedos', fingers, word_time('¿Cuántos', 1, 39.0) - 0.05, speed=500)
    s.text('e-pregunta', '?', 214, 446, 34, word_time('¿Cuántos', 1, 39.0), color=RED, align='center', speed=700)
    s.add('e-cuenta', tally(146, 438, 4, 22, seed=240), word_time('contaste'), width=2.0, speed=600)
    SCENES.append(s)
    for sc in SCENES:
        sc.schedule()
    report_labels()



LABEL_LAG = []


def report_labels():
    """Rótulos: cuánto tarda la lapicera en empezar cada texto respecto de su palabra (lección del 24/12)."""
    LABEL_LAG.clear()
    for sc in SCENES:
        first = {}
        for it in sc.items:
            if it.get('text'):
                first.setdefault(it['gid'], (it['onset'], it['t0']))
        for g, (o, t0) in first.items():
            LABEL_LAG.append(dict(scene=sc.id, gid=g, palabra=round(o, 3), empieza=round(t0, 3), atraso=round(t0 - o, 3)))
            if t0 - o > 0.35:
                print(f'   AVISO rótulo tarde: {sc.id}/{g} {t0 - o:+.2f}s', file=sys.stderr)


build()

# ---------------------------------------------------------------- subtítulos
CAPS = [
    'Contá los segundos', 'entre el rayo y el trueno:', 'te dicen, más o menos,', 'a cuántos kilómetros cayó.',
    'El rayo calienta el aire de golpe:', 'hasta casi veintiocho mil grados,', 'unas cinco veces más', 'que la superficie del Sol.',
    'El aire se expande', 'y se vuelve a contraer.', 'Ese golpe es el trueno.',
    'La luz llega casi al instante.', 'El sonido es mucho más lento:', 'tarda unos tres segundos', 'por kilómetro.',
    'Así que dividí', 'los segundos por tres.', 'Nueve segundos,', 'unos tres kilómetros.', 'Es una aproximación.',
    'Y si escuchás el trueno,', 'estás al alcance de la tormenta:', 'buscá refugio.',
    '¿Cuántos segundos contaste', 'la última vez?',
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


def erase_keep(scene, t):
    """Fracción visible de cada trazo afectado por un borrado (deshacer: del último trazo al primero)."""
    keep = {}
    for e in scene.erases:
        if t < e['t0']:
            continue
        idxs = [i for i, it in enumerate(scene.items) if it['gid'] in e['gids'] and it['t1'] <= e['t0']]
        u = min(1.0, (t - e['t0']) / (e['t1'] - e['t0'])) * len(idxs)
        for r, i in enumerate(reversed(idxs)):
            keep[i] = min(keep.get(i, 1.0), max(0.0, min(1.0, r + 1 - u)))
    return keep


def render(t):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, LW * S, LH * S)
    ctx = cairo.Context(surf)
    ctx.set_source_rgb(1, 1, 1)
    ctx.paint()
    ctx.scale(S, S)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    scene = next((sc for sc in SCENES if sc.start <= t < sc.end), SCENES[-1])
    keep = erase_keep(scene, t)
    for idx, it in enumerate(scene.items):
        if t < it['t0'] or keep.get(idx, 1.0) <= 0:
            continue
        u = min(1.0, (t - it['t0']) / (it['t1'] - it['t0']))
        u = u * u * (3 - 2 * u) if not it.get('text') else u   # la mano acelera y frena
        u = min(u, keep.get(idx, 1.0))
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
    return {'strokes': out, 'drags': [dict(scene=sc.id, **d) for sc in SCENES for d in sc.drags], 'rotulos': LABEL_LAG, 'borrados': [dict(scene=sc.id, **e) for sc in SCENES for e in sc.erases]}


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
