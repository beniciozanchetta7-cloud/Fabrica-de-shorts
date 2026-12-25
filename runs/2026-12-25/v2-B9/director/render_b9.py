#!/usr/bin/env python3
"""Renderer local B9 (pizarra blanca, 9:16 nativo) para v2 2026-12-25 "Cómo prende la luz una luciérnaga".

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
DUR = 56.9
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



# ---------------------------------------------------------------- formas de este guion (luciérnaga)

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


def square(x, y, s, seed=0):
    return poly([(x, y), (x + s, y), (x + s, y + s), (x, y + s)], True, seed)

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



def o2_strokes(x, y, cap, seed=0):
    """'O₂' a mano: O normal y un 2 chico más abajo (Hershey no trae subíndices)."""
    so, wo = text_strokes('O', x, y, cap, seed=seed)
    s2, w2 = text_strokes('2', x + wo + cap * 0.12, y + cap * 0.32, cap * 0.55, seed=seed + 1)
    return so + s2, wo + cap * 0.12 + w2


def Scene_o2(self, gid, x, y, cap, onset, color=INK, speed=500.0):
    strokes, w = o2_strokes(x, y, cap, seed=zlib.crc32(gid.encode()) & 0xffff)
    for st in strokes:
        self.items.append(dict(gid=gid, path=st, color=color, width=1.9, onset=onset, speed=speed, text=True))
    return w


Scene.o2 = Scene_o2


def firefly(cx, cy, s=1.0, f=-1, seed=0):
    """Luciérnaga de perfil (f=+1 mira a la derecha, f=-1 a la izquierda). Patas apoyadas en y = cy+36s.
    Orden semántico: abdomen, tórax, cabeza, ojo, patas (contacto), élitro, antenas, segmentos del farol."""
    def P(x, y):
        return (cx + f * x * s, cy + y * s)
    out = [ellipse(*P(-35, 0), 60 * s, 22 * s, seed=seed),
           ellipse(*P(35, -4), 22 * s, 18 * s, seed=seed + 1),
           ellipse(*P(66, 4), 10 * s, 10.5 * s, seed=seed + 2),
           dot(*P(70, 1), max(1.2, 1.8 * s), seed + 3)]
    out += [poly([P(42, 12), P(52, 24), P(56, 36)], seed=seed + 4), poly([P(28, 13), P(26, 25), P(18, 36)], seed=seed + 5),
            poly([P(10, 15), P(0, 27), P(-8, 36)], seed=seed + 6)]
    out.append(spline([P(28, -20), P(-10, -29), P(-55, -25), P(-88, -9)], seed=seed + 7))
    out += [curve(P(72, -5), P(98, -30), 0.15 * f, seed + 8), curve(P(67, -7), P(84, -38), 0.12 * f, seed + 9)]
    out += [spline([P(-68, -20), P(-72, 0), P(-68, 20)], seed=seed + 10), spline([P(-80, -15), P(-84, 0), P(-80, 15)], seed=seed + 11)]
    return out, dict(rear=P(-84, 0), ground=cy + 36 * s, head=P(66, 4), mid=P(-20, 0))


def glow(c, f, r0, r1, n=5, spread=0.55, seed=0):
    """Rayitas de destello que salen de la cola (hacia atrás de la luciérnaga)."""
    base = 0.0 if f < 0 else math.pi
    return [line(polar(*c, r0, base + (k - (n - 1) / 2) * spread), polar(*c, r1, base + (k - (n - 1) / 2) * spread), 2, seed + k)
            for k in range(n)]


def ring_rays(cx, cy, rx, ry, k0, k1, n, a0, a1, seed=0):
    """Rayos alrededor de una elipse, de radio relativo k0 a k1, entre los ángulos a0..a1."""
    out = []
    for i in range(n):
        a = a0 + (a1 - a0) * i / (n - 1)
        out.append(line((cx + rx * k0 * math.cos(a), cy + ry * k0 * math.sin(a)), (cx + rx * k1 * math.cos(a), cy + ry * k1 * math.sin(a)), 2, seed + i))
    return out


def bulb(cx, cy, r, seed=0):
    """Lamparita común: vidrio, cuello, rosca y filamento."""
    a0 = 0.65 * math.pi
    glass = ellipse(cx, cy, r, r, a0=a0, sweep=1.7 * math.pi, seed=seed)
    L, R_ = polar(cx, cy, r, a0), polar(cx, cy, r, a0 + 1.7 * math.pi)
    yb = cy + 1.25 * r
    out = [glass, line(L, (cx - 0.4 * r, yb), seed=seed + 1), line(R_, (cx + 0.4 * r, yb), seed=seed + 2),
           poly([(cx - 0.42 * r, yb), (cx + 0.42 * r, yb), (cx + 0.42 * r, yb + 0.45 * r), (cx - 0.42 * r, yb + 0.45 * r)], True, seed + 3),
           line((cx - 0.42 * r, yb + 0.15 * r), (cx + 0.42 * r, yb + 0.25 * r), 2, seed + 4),
           line((cx - 0.15 * r, yb + 0.45 * r), (cx + 0.15 * r, yb + 0.45 * r + 5), 2, seed + 5),
           poly([(cx - 0.3 * r, cy + 0.9 * r), (cx - 0.3 * r, cy), (cx - 0.15 * r, cy - 0.2 * r), (cx, cy), (cx + 0.15 * r, cy - 0.2 * r),
                 (cx + 0.3 * r, cy), (cx + 0.3 * r, cy + 0.9 * r)], seed=seed + 6)]
    return out


def thermo(x, ytop, ybot, seed=0):
    out = [line((x - 6, ybot - 7), (x - 6, ytop), seed=seed) + arc(x, ytop, 6, math.pi, 2 * math.pi, seed + 1)[1:]
           + line((x + 6, ytop), (x + 6, ybot - 7), seed=seed + 2)[1:],
           ellipse(x, ybot + 2, 10, 10, seed=seed + 3)]
    for k in range(4):
        y = ytop + 14 + k * (ybot - ytop - 30) / 3
        out.append(line((x + 9, y), (x + 15, y), 1, seed + 4 + k))
    return out


def key(x, y, s=1.0, seed=0):
    return [ellipse(x, y, 8 * s, 8 * s, seed=seed), line((x + 8 * s, y), (x + 36 * s, y), seed=seed + 1),
            poly([(x + 27 * s, y), (x + 27 * s, y + 8 * s)], seed=seed + 2), poly([(x + 34 * s, y), (x + 34 * s, y + 6 * s)], seed=seed + 3)]


def heart(x, y, s=1.0, seed=0):
    return spline([(x, y + 12 * s), (x - 8 * s, y + 4 * s), (x - 12 * s, y - 3 * s), (x - 9 * s, y - 9 * s), (x - 4 * s, y - 10 * s),
                   (x, y - 5 * s), (x + 4 * s, y - 10 * s), (x + 9 * s, y - 9 * s), (x + 12 * s, y - 3 * s), (x + 8 * s, y + 4 * s),
                   (x, y + 12 * s)], step=2.0, seed=seed)


def code_row(x0, x1, y, pattern, seed=0):
    """Fila de destellos en clave: '.' punto, '-' raya."""
    out, x = [], x0
    step = (x1 - x0) / (sum(2.2 if c == '-' else 1.2 for c in pattern))
    for k, c in enumerate(pattern):
        if c == '-':
            out.append(line((x, y), (x + 1.6 * step, y), 2, seed + k, amp=0.3))
            x += 2.2 * step
        else:
            out.append(dot(x + 1.8, y, 1.7, seed + k))
            x += 1.2 * step
    return out


def box(x0, y0, x1, y1, seed=0):
    return poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], True, seed)


SCENES = []


def build():
    # A+B · Gancho y zoom: luciérnaga con su farol, casi sin calor, se prende con O₂; zoom a la luciferina (0–11.1)
    C1 = word_time('Se', 1, 10.0) - 0.4
    s = Scene('luciernaga', 0.0, C1, read=0.3)
    s.text('titulo', 'luciérnaga', 180, 64, 24, 0.0, align='center', speed=900)
    ff, inf = firefly(180, 165, 1.0, -1, 10)
    s.add('rama', spline([(36, 204), (120, 200), (200, 202), (280, 200), (334, 197)], seed=9), 0.0, speed=2400)
    s.add('luciernaga', ff, 0.0, speed=2600)
    rx, ry = inf['rear']
    s.add('marca-lamparita', ellipse(rx, ry, 24, 27, seed=20), word_time('calienta.') - 0.2, color=RED, width=2.4, speed=750)
    s.text('lbl-sincalor', 'casi sin calor', 284, 98, 14, word_time('calienta.'), color=GRAY, align='center', speed=850)
    s.add('brillo', glow((rx, ry), -1, 31, 43, 5, 0.5, 21), word_time('prende', 1) - 0.1, color=RED, width=2.0, speed=600)
    s.o2('o2', 196, 120, 20, word_time('oxígeno.', 1) - 0.15)
    s.add('flecha-o2', arrow((220, 124), (246, 144), 22), word_time('oxígeno.', 1) + 0.2, color=RED, width=2.2, speed=500)
    s.add('zoom', [line((244, 180), (75, 300), seed=23, amp=0.3), line((286, 178), (292, 310), seed=24, amp=0.3)], word_time('Al'),
          color=GRAY, width=1.2, speed=1600)
    s.add('ovalo', ellipse(180, 340, 120, 62, seed=25), word_time('final'), width=2.4, speed=800)
    dots = [(110, 312), (140, 300), (175, 296), (210, 300), (245, 308), (125, 330), (262, 326), (95, 350), (268, 352),
            (115, 378), (150, 386), (190, 388), (228, 382), (256, 370)]
    s.add('sustancia', [dot(x, y, 2.3, 30 + k) for k, (x, y) in enumerate(dots)], word_time('sustancia,') - 0.1, width=2.2, speed=320)
    s.text('lbl-luciferina', 'luciferina', 180, 360, 22, word_time('luciferina.') - 0.1, align='center', speed=700)
    SCENES.append(s)

    # C · La receta: luciferina + O₂ --(enzima)--> LUZ (11.1–16.25)
    C2 = word_time('Una', 1, 15.0) - 0.25
    s = Scene('receta', C1, C2, read=0.3)
    s.add('r-ovalo', ellipse(180, 100, 88, 30, seed=60), C1, width=2.2, speed=1300)
    s.text('r-luciferina', 'luciferina', 180, 108, 17, C1, align='center', speed=1000)
    s.text('r-mas', '+', 180, 164, 22, word_time('con', 1, 11.0), align='center', speed=500)
    s.o2('r-o2', 158, 216, 28, word_time('oxígeno', 1, 11.0))
    s.add('r-flecha', arrow((180, 236), (180, 318), 61), word_time('y', 1, 12.0), width=2.4, speed=700)
    s.add('llave', key(196, 270, 1.0, 62), word_time('enzima,') - 0.1, width=2.2, speed=700)
    s.text('r-lbl-enzima', 'enzima', 240, 276, 14, word_time('enzima,') + 0.2, color=GRAY, speed=850)
    s.text('r-luz', '= LUZ', 180, 374, 32, word_time('suelta') - 0.1, color=RED, align='center', speed=900)
    s.add('r-destello', ring_rays(180, 358, 82, 40, 1.0, 1.3, 8, -math.pi, math.pi * 3 / 4, 63), word_time('luz.', 1),
          color=RED, width=2.0, speed=700)
    SCENES.append(s)

    # D · Lamparita común (mucho calor) vs. luciérnaga (luz fría); si se calentara así, no sobreviviría (16.25–28.2)
    C3 = word_time('¿Y', 1, 27.0) - 0.3
    s = Scene('calor', C2, C3, read=0.4)
    BX, BY = 72, 152
    s.add('lamparita', bulb(BX, BY, 36, 100), C2, width=2.2, speed=1000)
    s.text('lbl-lamparita', 'lamparita', BX, 242, 14, word_time('lamparita', 1, 15.0), color=GRAY, align='center', speed=900)
    s.add('ondas', [wave((BX - 22, 104), (BX - 22, 76), 3, 2, 101), wave((BX, 98), (BX, 64), 3, 2, 102), wave((BX + 22, 104), (BX + 22, 76), 3, 2, 103)],
          word_time('echa'), color=RED, width=2.0, speed=500)
    s.add('termo-alto', thermo(142, 84, 222, 104), word_time('mucho') - 0.1, width=2.0, speed=1300)
    s.add('fill-alto', line((142, 224), (142, 92), seed=110, amp=0.2), word_time('calor.', 1, 16.5), color=RED, width=3.6, speed=420)
    FX, FY = 240, 165
    ff, inf2 = firefly(FX, FY, 0.58, -1, 120)
    s.add('rama2', spline([(192, 187), (240, 185), (300, 186)], seed=119), word_time('La', 1, 18.0) - 0.5, speed=2400)
    s.add('luc2', ff, word_time('La', 1, 18.0) - 0.5, speed=2400)
    s.add('brillo2', glow(inf2['rear'], -1, 14, 22, 5, 0.5, 130), word_time('luz', 1, 19.0) - 0.05, color=RED, width=2.0, speed=600)
    s.text('lbl-fria', 'luz fría', FX, 124, 16, word_time('fría:'), color=RED, align='center', speed=850)
    s.add('termo-bajo', thermo(328, 84, 222, 140), word_time('casi', 1, 20.5), width=2.0, speed=1300)
    s.add('fill-bajo', line((328, 224), (328, 206), seed=150, amp=0.2), word_time('pierde'), color=GRAY, width=3.6, speed=200)
    s.add('flecha-calor', arrow((214, 262), (164, 300), 160, curve=-0.25), word_time('Si', 1, 23.5) - 0.4, color=RED, width=2.2, speed=650)
    DXY = (130 - FX, 330 - FY)
    t0 = word_time('calentara')
    s.drag('luc2', t0, t0 + 0.6, *DXY, also=('rama2', 'brillo2'))
    cx, cy = FX + DXY[0], FY + DXY[1]
    s.add('ondas2', [wave((cx - 18, cy - 26), (cx - 18, cy - 46), 2.5, 2, 170), wave((cx + 18, cy - 26), (cx + 18, cy - 46), 2.5, 2, 171)],
          word_time('así,') + 0.2, color=RED, width=1.8, speed=500)
    s.add('tachar-x', [line((cx - 52, cy - 28), (cx + 52, cy + 30), seed=172), line((cx + 52, cy - 28), (cx - 52, cy + 30), seed=173)],
          word_time('sobreviviría.') - 0.1, color=RED, width=2.8, speed=700)
    SCENES.append(s)

    # E · ¿Cómo la prende y la apaga? Tubitos cada vez más finos, el gas hace de canilla: abre, luz; cierra, se apaga (28.2–46.65)
    C4 = word_time('Muchas') - 0.25
    s = Scene('canilla', C3, C4, read=0.4)
    ff, inf3 = firefly(170, 104, 0.6, -1, 200)
    s.add('rama3', spline([(98, 127), (170, 125), (250, 126)], seed=199), C3, speed=2400)
    s.add('luc3', ff, C3, speed=2400)
    s.text('pregunta', '?', 300, 140, 46, word_time('prende', 1, 28.0) - 0.1, color=RED, align='center', speed=600)
    OX, OY, ORX, ORY = 247, 305, 65, 48
    r3 = inf3['rear']
    s.add('zoom3', [line((r3[0] - 8, r3[1] + 12), (196, 282), seed=201, amp=0.3), line((r3[0] + 10, r3[1] + 8), (312, 275), seed=202, amp=0.3)],
          word_time('El', 1, 29.9) - 0.1, color=GRAY, width=1.2, speed=1600)
    s.o2('o2-entra', 26, 288, 18, word_time('oxígeno', 1, 29.9))
    s.add('organo', ellipse(OX, OY, ORX, ORY, seed=203), word_time('oxígeno', 1, 29.9) + 0.1, width=2.4, speed=900)
    PY = 306
    s.add('tubo', [line((26, PY - 8), (122, PY - 8), seed=204), line((26, PY + 8), (122, PY + 8), seed=205)], word_time('entra'), width=2.2, speed=900)
    s.add('tubitos-1', [line((122, PY - 5), (155, PY - 18), seed=206), line((122, PY + 5), (155, PY + 18), seed=207)],
          word_time('tubitos'), width=2.2, speed=500)
    s.add('tubitos-2', [line((155, PY - 18), (204, PY - 29), seed=208), line((155, PY - 18), (196, PY - 7), seed=209),
                        line((155, PY + 18), (196, PY + 7), seed=210), line((155, PY + 18), (204, PY + 29), seed=211)],
          word_time('cada'), width=1.5, speed=600)
    tw = [((204, PY - 29), (222, PY - 35)), ((204, PY - 29), (224, PY - 23)), ((196, PY - 7), (216, PY - 9)),
          ((196, PY + 7), (216, PY + 11)), ((204, PY + 29), (224, PY + 23)), ((204, PY + 29), (222, PY + 37))]
    s.add('tubitos-3', [line(a, b, 2, 212 + k, amp=0.2) for k, (a, b) in enumerate(tw)], word_time('más', 1, 32.5), width=0.9, speed=500)
    s.text('lbl-tubitos', 'tubitos', 150, 372, 14, word_time('finos.') + 0.1, color=GRAY, align='center', speed=900)
    gas = [(72, 334), (86, 340), (76, 350), (92, 354), (82, 362)]
    s.add('gas', [dot(x, y, 2.2, 220 + k) for k, (x, y) in enumerate(gas)], word_time('gas') - 0.2, color=GRAY, width=2.0, speed=320)
    s.text('lbl-gas', 'gas', 40, 392, 15, word_time('gas') + 0.25, color=GRAY, speed=700)
    GX = 86
    gate = [box(GX - 4, PY - 7, GX + 4, PY + 7, 230), line((GX, PY - 7), (GX, PY - 22), seed=231), line((GX - 9, PY - 22), (GX + 9, PY - 22), seed=232)]
    s.add('canilla', gate, word_time('hace', 1, 35.5), width=2.4, speed=500)
    s.text('lbl-canilla', 'canilla', GX, PY - 32, 14, word_time('canilla:') + 0.05, color=GRAY, align='center', speed=900)
    t0 = word_time('abre')
    s.drag('canilla', t0, t0 + 0.5, 0, -22, also=('lbl-canilla',))
    s.add('o2-pasa', arrow((32, PY), (118, PY), 240), word_time('paso'), color=RED, width=1.8, speed=600)
    s.add('destello', ring_rays(OX, OY, ORX, ORY, 1.12, 1.3, 9, -1.45, 1.45, 241), word_time('instante.'), color=RED, width=2.0, speed=900)
    s.text('lbl-con', 'con', 150, 408, 14, word_time('Con', 1, 40.0), color=GRAY, speed=900)
    s.o2('lbl-con-o2', 186, 408, 14, word_time('Con', 1, 40.0) + 0.15, color=GRAY, speed=700)
    s.text('lbl-prende', 'se prende', 214, 408, 14, word_time('prende.', 1, 41.0) - 0.15, color=RED, speed=900)
    t0 = word_time('Sin', 1, 42.5) - 0.5            # la canilla se cierra justo antes de 'Sin oxígeno'
    s.drag('canilla', t0, t0 + 0.5, 0, 22, also=('lbl-canilla',))
    te = t0 + 0.6                                     # al cerrar: se deshace el paso del O₂ y se apagan las rayitas de luz
    s.erase('apagar', ('o2-pasa', 'destello'), te, te + 0.32)
    s.text('lbl-sin', 'sin', 150, 436, 14, word_time('Sin', 1, 42.5), color=GRAY, speed=900)
    s.o2('lbl-sin-o2', 186, 436, 14, word_time('oxígeno,', 1, 43.0), color=GRAY, speed=700)
    s.add('o2-espera', arrow((32, PY), (76, PY), 250), word_time('oxígeno,', 1, 43.0) + 0.2, color=RED, width=1.8, speed=500)
    s.text('lbl-apaga', 'se apaga', 214, 436, 14, word_time('apaga.', 1, 44.0) - 0.15, speed=900)
    SCENES.append(s)

    # F · Código de destellos para encontrar pareja (C4–C5)
    C5 = word_time('pareja.') + 0.5
    s = Scene('codigo', C4, C5, read=0.3)
    YF = 260
    fl, il = firefly(72, YF, 0.5, 1, 300)
    fr, ir = firefly(288, YF, 0.5, -1, 320)
    s.add('rama4', spline([(14, YF + 20), (120, YF + 17), (240, YF + 19), (346, YF + 17)], seed=299), C4, speed=2000)
    s.add('luc-izq', fl, C4, speed=1900)
    s.add('luc-der', fr, C4, speed=1900)
    s.text('lbl-codigo', 'código', 180, 186, 16, word_time('código') - 0.05, color=RED, align='center', speed=900)
    s.add('fila-ida', code_row(122, 232, 210, '.-.-', 341) + [poly([(230, 205), (238, 210), (230, 215)], seed=348)],
          word_time('destellos', 1, 48.5) + 0.05, color=RED, width=2.0, speed=600)
    s.add('fila-vuelta', code_row(128, 238, 232, '-.-', 351) + [poly([(130, 227), (122, 232), (130, 237)], seed=358)],
          word_time('propio') + 0.05, color=RED, width=2.0, speed=600)
    s.text('lbl-especie', 'su especie', 180, 312, 13, word_time('especie'), color=GRAY, align='center', speed=900)
    s.add('corazon', heart(180, 352, 1.5, 360), word_time('pareja.') - 0.15, color=RED, width=2.4, speed=500)
    SCENES.append(s)

    # G · Cierre: vuelve la luciérnaga; ¿contaste sus destellos? (C5–DUR)
    s = Scene('cierre', C5, DUR, read=0.6)
    ff, inf4 = firefly(175, 236, 0.95, -1, 400)
    s.add('rama5', spline([(40, 273), (150, 270), (250, 272), (330, 268)], seed=399), C5, speed=2800)
    s.add('luc5', ff, C5, speed=2800)
    r5 = inf4['rear']
    s.text('f-pregunta', '?', 300, 168, 44, word_time('¿Alguna') - 0.05, color=RED, align='center', speed=650)
    s.add('f-cuenta', [line((214 + 9 * k, 350), (212 + 9 * k, 376), 2, 440 + k, amp=0.3) for k in range(4)]
          + [line((206, 372), (248, 352), 2, 445, amp=0.3)], word_time('contaste'), width=2.0, speed=500)
    s.add('f-destellos', glow(r5, -1, 30, 44, 5, 0.5, 450), word_time('destellos', 1, 53.5), color=RED, width=2.0, speed=900)
    s.text('f-bichito', 'bichito de luz', 180, 80, 20, word_time('bichito') - 0.1, align='center', speed=1100)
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
    'La luciérnaga tiene una lamparita', 'que casi no se calienta.', 'Y la prende con oxígeno.',
    'Al final de su cuerpo', 'hay una sustancia, la luciferina.', 'Se junta con oxígeno y una enzima,', 'y suelta luz.',
    'Una lamparita común', 'echa mucho calor.', 'La luciérnaga hace luz fría:', 'casi no pierde energía en calor.',
    'Si se calentara así,', 'no sobreviviría.', '¿Y cómo la prende y la apaga?',
    'El oxígeno le entra por tubitos', 'cada vez más finos.', 'Un gas que fabrica su cuerpo', 'hace de canilla:',
    'abre el paso un instante.', 'Con oxígeno, se prende.', 'Sin oxígeno, se apaga.',
    'Muchas luciérnagas adultas', 'usan un código de destellos', 'propio de su especie', 'para encontrar pareja.',
    '¿Alguna vez contaste los destellos', 'de un bichito de luz?',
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
