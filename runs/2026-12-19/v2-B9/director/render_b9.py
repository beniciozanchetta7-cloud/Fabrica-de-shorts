#!/usr/bin/env python3
"""Renderer local B9 (pizarra blanca, 9:16 nativo) para v2 2026-12-19 "Por qué los pájaros no se electrocutan en los cables".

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
DUR = 49.4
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


def tv(cx, cy, w=150, h=118, seed=0):
    x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    out = [poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], True, seed),
           poly([(x0 + 10, y0 + 10), (x1 - 40, y0 + 10), (x1 - 40, y1 - 10), (x0 + 10, y1 - 10)], True, seed + 1),
           ellipse(x1 - 20, y0 + 30, 8, 8, seed=seed + 2),
           line((cx - 10, y0), (cx - 34, y0 - 40), seed=seed + 3), line((cx + 2, y0), (cx + 28, y0 - 42), seed=seed + 4),
           line((x0 + 18, y1), (x0 + 12, y1 + 12), seed=seed + 5), line((x1 - 18, y1), (x1 - 12, y1 + 12), seed=seed + 6)]
    screen = (x0 + 10, y0 + 10, x1 - 40, y1 - 10)
    knob = (x1 - 20, y0 + 30)
    return out, screen, knob


def snow_marks(box, n, seed):
    rng = random.Random(seed)
    x0, y0, x1, y1 = box
    out = []
    for _ in range(n):
        x, y = rng.uniform(x0 + 5, x1 - 8), rng.uniform(y0 + 5, y1 - 6)
        k = rng.random()
        if k < 0.5:
            out.append(line((x, y), (x + rng.uniform(2, 5), y + rng.uniform(-1, 1)), 1, seed))
        else:
            out.append([(x, y), (x + 0.8, y + 0.6)])
    return out


# ---------------------------------------------------------------- cola de una lapicera

class Scene:
    def __init__(self, sid, start, end, read=0.8):
        self.id, self.start, self.end, self.read = sid, start, end, read
        self.items = []      # (gid, path, color, width, onset, speed)
        self.drags = []      # dict(gid, t0, t1, dx, dy)

    def add(self, gid, paths, onset, color=INK, width=2.2, speed=260.0):
        for p in (paths if isinstance(paths[0], list) else [paths]):
            self.items.append(dict(gid=gid, path=p, color=color, width=width, onset=onset, speed=speed))

    def text(self, gid, text, x, y, cap, onset, color=INK, align='left', speed=330.0):
        strokes, w = text_strokes(text, x, y, cap, seed=hash(gid) & 0xffff, align=align)
        for st in strokes:
            self.items.append(dict(gid=gid, path=st, color=color, width=1.9, onset=onset, speed=speed, text=True))
        return w

    def drag(self, gid, t0, t1, dx, dy):
        self.drags.append(dict(gid=gid, t0=t0, t1=t1, dx=dx, dy=dy))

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
                raise SystemExit(f'Escena {self.id}: no deja {self.read}s de lectura ni a 1.25x (termina {last:.2f}, corte {self.end}); simplificar')
        self.factor = factor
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
        if d['gid'] == gid and t >= d['t0']:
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


SCENES = []


def sag_wire(x0, x1, y_end, sag):
    """Cable colgado entre dos apoyos: devuelve (trazo, función y(x))."""
    xm, half = (x0 + x1) / 2, (x1 - x0) / 2

    def y(x):
        return y_end + sag * (1 - ((x - xm) / half) ** 2)
    return wobble([(x0 + (x1 - x0) * i / 40, y(x0 + (x1 - x0) * i / 40)) for i in range(41)], 0.35, int(x0 + y_end)), y


def pigeon(x, wy, s=1.0, seed=0):
    """Paloma posada mirando a la derecha; las dos patas apoyadas en el cable (wy = función y(x) del cable)."""
    fl, fr = x - 7 * s, x + 7 * s
    yl, yr = wy(fl), wy(fr)
    base = min(yl, yr)
    by = base - 11 * s - 15 * s          # centro del cuerpo
    out = [ellipse(x, by, 23 * s, 14 * s, a0=0.2, sweep=6.3, seed=seed)]
    hx, hy = x + 20 * s, by - 18 * s
    out.append(ellipse(hx, hy, 8.5 * s, 8.5 * s, seed=seed + 1))
    out.append(line((hx + 3 * s, hy - 2.5 * s), (hx + 3.4 * s, hy - 1.2 * s), 1, seed + 2))               # ojo
    out.append(poly([(hx + 8 * s, hy - 1 * s), (hx + 14 * s, hy + 1.5 * s), (hx + 7.5 * s, hy + 3 * s)], seed=seed + 3))  # pico
    out.append(curve((x - 8 * s, by - 4 * s), (x + 12 * s, by + 2 * s), 0.25, seed + 4))                 # ala
    out.append(poly([(x - 21 * s, by - 3 * s), (x - 40 * s, by - 9 * s), (x - 38 * s, by + 2 * s), (x - 21 * s, by + 4 * s)], seed=seed + 5))  # cola
    for k, (fx, fy) in enumerate(((fl, yl), (fr, yr))):
        out.append(line((fx, by + 13 * s), (fx, fy), 3, seed + 6 + k))                                   # pata hasta el cable
        out.append(line((fx - 4 * s, fy - 0.5), (fx + 5 * s, fy - 0.5), 2, seed + 8 + k))               # dedos sobre el cable
    return out


def big_bird(fx, fy, s=1.0, seed=0):
    """Pájaro grande de frente, alas abiertas hacia arriba. Patas en (fx±8s, fy); puntas de ala en y = fy-160s."""
    out = []
    for k, sx in enumerate((-1, 1)):
        out.append(line((fx + sx * 7 * s, fy - 16 * s), (fx + sx * 8 * s, fy), 3, seed + k))
        out.append(line((fx + sx * 8 * s - 5 * s, fy - 0.5), (fx + sx * 8 * s + 5 * s, fy - 0.5), 2, seed + 2 + k))
    out.append(ellipse(fx, fy - 44 * s, 17 * s, 29 * s, seed=seed + 4))
    out.append(ellipse(fx, fy - 86 * s, 11 * s, 11 * s, seed=seed + 5))
    out.append(line((fx - 4 * s, fy - 89 * s), (fx - 3.6 * s, fy - 87.5 * s), 1, seed + 6))
    out.append(line((fx + 4 * s, fy - 89 * s), (fx + 4.4 * s, fy - 87.5 * s), 1, seed + 7))
    out.append(poly([(fx - 3 * s, fy - 82 * s), (fx, fy - 76 * s), (fx + 3 * s, fy - 82 * s)], seed=seed + 8))
    for k, sx in enumerate((-1, 1)):
        sh = (fx + sx * 14 * s, fy - 62 * s)
        tip = (fx + sx * 66 * s, fy - 160 * s)
        top = curve(sh, tip, -0.12 * sx, seed + 9 + k, n=14)
        feathers = [tip]
        for j in range(1, 5):                      # borde de plumas, de la punta al cuerpo
            u = j / 4
            px, py = tip[0] + (fx + sx * 18 * s - tip[0]) * u, tip[1] + (fy - 40 * s - tip[1]) * u
            feathers += [(px + sx * 4 * s, py - 8 * s), (px, py)]
        out += [top, wobble(feathers, 0.4, seed + 11 + k)]
    return out


def build():
    # A · Gancho: miles de voltios y la paloma tranquila (0–5.7)
    s = Scene('paloma', 0.0, 5.7, read=0.5)
    wire, wy = sag_wire(40, 320, 176, 44)
    s.add('wire', wire, 0.0, speed=1000)
    s.add('poles', [line((40, 150), (40, 440), seed=2), line((320, 150), (320, 440), seed=3),
                    line((22, 176), (58, 176), seed=4), line((302, 176), (338, 176), seed=5)], 0.0, speed=1500)
    s.text('lbl-miles', 'miles de voltios', 180, 112, 15, word_time('miles'), color=RED, align='center', speed=400)
    s.add('dove', pigeon(170, wy, 1.4, 10), word_time('paloma'), speed=560)
    s.text('q1', '?', 236, 150, 22, word_time('¿Por'), color=GRAY)
    SCENES.append(s)

    # B · Dos cosas: un camino y una diferencia de voltaje (5.7–11.6)
    s = Scene('reglas', 5.7, 11.6, read=0.5)
    s.add('bolt', poly([(186, 70), (166, 112), (186, 112), (170, 150)], seed=20), 5.7, color=RED, width=2.6, speed=320)
    s.add('dots', [ellipse(60, 260, 8, 8, seed=21), ellipse(300, 260, 8, 8, seed=22)], word_time('dos', 1), speed=300)
    s.add('arrowAB', arrow((74, 252), (286, 252), 23, curve=-0.12), word_time('camino'), color=RED)
    s.text('lbl-camino', 'camino', 180, 196, 15, word_time('camino') + 0.2, align='center')
    s.text('lbl-1000', '1000 V', 60, 304, 15, word_time('diferencia'), color=RED, align='center')
    s.text('lbl-0', '0 V', 300, 304, 15, word_time('voltaje.') - 0.1, align='center')
    SCENES.append(s)

    # C · Primer plano: las dos patas sobre el mismo cable, mismo voltaje; la corriente sigue por el cable (11.6–22.8)
    s = Scene('patas', 11.6, 22.8, read=0.6)
    s.add('wire', [line((12, 300), (348, 300), seed=30), line((12, 318), (348, 318), seed=31)], 11.6, speed=1400)
    s.add('belly', ellipse(180, 196, 96, 62, a0=0.35, sweep=2.45, seed=32), word_time('Las'), speed=900)
    for k, x in enumerate((140, 220)):
        s.add(f'leg{k}', [line((x, 254), (x, 299), 3, 33 + k), arc(x, 300, 9, math.pi * 1.05, math.pi * 1.95, 35 + k)],
              word_time('patas'), speed=500)
    s.text('v-left', '1000 V', 112, 372, 14, word_time('mismo', 1), align='center')
    s.text('v-right', '1000 V', 248, 372, 14, word_time('mismo', 2) - 0.2, align='center')
    s.add('approx', [wobble([(172, 360 + d) for d in (0,)] + [(172 + i * 2, 360 + 2 * math.sin(i * 1.4)) for i in range(1, 9)], 0.2, 37),
                     wobble([(172 + i * 2, 368 + 2 * math.sin(i * 1.4)) for i in range(9)], 0.2, 38)],
          word_time('voltaje.', 2), color=RED, width=2.4, speed=200)
    s.add('cur1', arrow((20, 334), (118, 334), 40), word_time('corriente', 1), color=RED, width=2.4)
    s.add('noup', arrow((180, 296), (180, 236), 41, curve=0.1), word_time('desvía') - 0.3, color=GRAY, width=1.6)
    s.add('nox', [line((168, 254), (192, 278), seed=42), line((192, 254), (168, 278), seed=43)], word_time('pájaro:', 1), color=RED, width=2.8, speed=300)
    s.add('cur2', arrow((130, 334), (340, 334), 44), word_time('sigue'), color=RED, width=2.4)
    s.text('lbl-cable', 'mejor', 236, 372 + 40, 14, word_time('cable,', 3) + 0.1, color=RED, align='center', speed=560)
    SCENES.append(s)

    # D · Pájaro grande que toca dos cables: se arrastra hasta tocarlos y se cierra el circuito (22.8–34.6)
    s = Scene('grande', 22.8, 34.6, read=0.7)
    s.add('wires', [line((20, 250), (316, 250), seed=50), line((20, 386), (316, 386), seed=51)], 22.8, speed=1500)
    bs = 0.85                                     # puntas de ala a 136 px de los pies = separación de los cables
    s.add('bigbird', big_bird(240, 196, bs, 60), 23.2, speed=1000)
    t0 = word_time('toca') + 0.05
    s.drag('bigbird', t0, t0 + 0.7, -80, 190)     # de arriba (pies y=196) a pies sobre el cable de abajo (y=386), ala izq. en el de arriba
    s.add('pole', [line((330, 214), (330, 452), seed=52), line((312, 250), (342, 250), seed=53), line((312, 386), (342, 386), seed=54)],
          word_time('poste,'), color=GRAY, speed=1000)
    s.text('lbl-poste', 'poste', 296, 450, 11, word_time('poste,') + 0.3, color=GRAY, align='center')
    s.text('lbl-v1', '1000 V', 50, 238, 13, word_time('voltajes'), color=RED, align='center')
    s.text('lbl-v0', '0 V', 50, 374, 13, word_time('distintos.') - 0.1, align='center')
    lt = (160 - 66 * bs, 250)                     # punta del ala izquierda tocando el cable de arriba
    s.add('path', arrow(lt, (160 - 8 * bs, 380), 61, curve=0.12), word_time('cierra', 1), color=RED, width=2.6)
    sparks = []
    for k, (cx, cy) in enumerate((lt, (160 - 8 * bs, 386))):
        for j, a in enumerate([math.pi * (0.9 + 0.3 * i) for i in range(5)]):
            sparks.append(line((cx + 5 * math.cos(a), cy + 5 * math.sin(a)), (cx + 12 * math.cos(a), cy + 12 * math.sin(a)), 2, 62 + k * 5 + j))
    s.add('sparks', sparks, word_time('circuito,', 1) + 0.2, color=RED, width=2.2, speed=420)
    s.text('lbl-sipasa', 'sí pasa', 252, 330, 14, word_time('corriente', 2), color=RED, align='center')
    SCENES.append(s)

    # E · Personas: un cable y la tierra cierran el circuito; muy peligroso (34.6–42.4)
    s = Scene('personas', 34.6, 42.4, read=0.7)
    s.add('wire', line((20, 250), (340, 250), seed=80), 34.6, speed=1500)
    s.add('ground', [line((20, 430), (340, 430), seed=81)] + [line((40 + 30 * k, 434), (30 + 30 * k, 446), 2, 82 + k) for k in range(10)],
          34.6, color=GRAY, speed=1500)
    fx, fy, fs = 140, 430, 1.4
    hand = (170, 276)
    s.add('person', figure(fx, fy, fs, face='flat', look=2, arms=[(-14, 34), reach_arm(fx, fy, fs, hand)], seed=84), word_time('personas'), speed=820)
    s.text('lbl-tierra', 'tierra', 280, 420, 12, word_time('tierra,'), color=GRAY, align='center')
    s.add('loop', [ellipse(262, 140, 46, 34, a0=-1.2, sweep=5.6, seed=90)] + arrow((262 + 46 * math.cos(4.2), 140 + 34 * math.sin(4.2)),
                                                                                 (262 + 46 * math.cos(4.45), 140 + 34 * math.sin(4.45)), 91)[1:],
          word_time('cierra', 2), color=RED, width=2.4, speed=420)
    s.text('lbl-circuito', 'circuito', 262, 200, 12, word_time('circuito,', 2), color=RED, align='center')
    s.add('loopx', [line((222, 104), (302, 176), seed=92), line((302, 104), (222, 176), seed=93)], word_time('muy'), color=RED, width=3.0, speed=480)
    s.text('lbl-peligro', '!', 196, 274, 22, word_time('peligroso.'), color=RED)
    SCENES.append(s)

    # F · Cierre: la paloma tranquila; no son los voltios, es el camino (42.4–DUR)
    s = Scene('cierre', 42.4, DUR, read=1.0)
    wire, wy = sag_wire(10, 350, 300, 24)
    s.add('wire', wire, 42.4, speed=1500)
    s.add('dove', pigeon(120, wy, 1.3, 100), 42.5, speed=820)
    s.text('lbl-voltios', 'voltios', 250, 150, 16, word_time('no', 2), align='center')
    s.add('strike', line((198, 145), (304, 141), 6, 110), word_time('voltios,', 2), color=RED, width=2.8, speed=420)
    s.add('arrow-camino', arrow((30, 342), (330, 342), 111, curve=0.02), word_time('camino.', 2) - 0.1, color=RED, width=2.4)
    s.text('lbl-camino2', 'camino', 180, 392, 18, word_time('camino.', 2) + 0.2, color=RED, align='center')
    s.text('q2', '?', 262, 236, 26, word_time('misterio'), color=GRAY)
    SCENES.append(s)
    for sc in SCENES:
        sc.schedule()


build()

# ---------------------------------------------------------------- subtítulos
CAPS = [
    'Ese cable tiene miles de voltios,', 'y la paloma ni se entera.', '¿Por qué?', 'La electricidad necesita dos cosas:',
    'un camino', 'y una diferencia de voltaje.', 'Las dos patas de la paloma', 'están sobre el mismo cable,',
    'prácticamente al mismo voltaje.', 'Sin diferencia,', 'la corriente no se desvía', 'por el pájaro:', 'sigue por el cable,',
    'que conduce mucho mejor.', 'Pero si un pájaro grande', 'toca dos cables,', 'o un cable y un poste,', 'une dos voltajes distintos.',
    'Ahí cierra el circuito,', 'y la corriente sí pasa por su cuerpo.', 'Con las personas pasa igual:', 'tocar dos cables,',
    'o un cable y la tierra,', 'cierra el circuito,', 'y es muy peligroso.', 'La clave no son los voltios,', 'sino el camino.',
    '¿Qué otro misterio', 'querés ver dibujado?',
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
        c['end'] = caps[k + 1]['start'] if k + 1 < len(caps) else 48.3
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
            pts = [p for it in scene.items if it['gid'] == d['gid'] for p in it['path']]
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
