#!/usr/bin/env python3
"""Renderer local B9 (pizarra blanca, 9:16 nativo) para v2 2026-12-28 "El Año Nuevo que duró un segundo más".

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
DUR = 47.2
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



# ---------------------------------------------------------------- formas de este guion (el segundo intercalar)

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


def tw(text, cap):
    """Ancho de un texto y avance de un espacio (para escribir un número por partes en su lugar)."""
    return text_strokes(text, 0, 0, cap)[1]


def gap(cap):
    return 3.2 * cap / 15.0


def clock_box(x0, y0, x1, y1, seed=0):
    """Reloj digital a mano: marco redondeado y dos patitas apoyadas."""
    r = 10
    pts = [(x0 + r, y0), (x1 - r, y0), (x1, y0 + r), (x1, y1 - r), (x1 - r, y1), (x0 + r, y1), (x0, y1 - r), (x0, y0 + r), (x0 + r, y0)]
    return [spline(pts, seed=seed, amp=0.3), line((x0 + 22, y1), (x0 + 16, y1 + 10), 1, seed + 1), line((x1 - 22, y1), (x1 - 16, y1 + 10), 1, seed + 2)]


def rot_ellipse(cx, cy, rx, ry, ang, seed=0):
    n = 28
    ca, sa = math.cos(ang), math.sin(ang)
    pts = []
    for i in range(n + 2):
        a = -1.6 + 6.5 * i / n
        x, y = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    return wobble(pts, 0.35, seed)


def arc_arrow(cx, cy, r, a0, a1, seed=0):
    body = arc(cx, cy, r, a0, a1, seed)
    q = body[-1]
    a = math.atan2(q[1] - body[-3][1], q[0] - body[-3][0])
    head = [(q[0] - 8 * math.cos(a - 0.5), q[1] - 8 * math.sin(a - 0.5)), q, (q[0] - 8 * math.cos(a + 0.5), q[1] - 8 * math.sin(a + 0.5))]
    return [body, head]


def bar(x0, x1, y, h=16, seed=0):
    return box(x0, y - h / 2, x1, y + h / 2, seed)


def sun(cx, cy, r, seed=0):
    out = [ellipse(cx, cy, r, r, seed=seed)]
    for k in range(6):
        a = k * math.pi / 3 + 0.3
        out.append(line(polar(cx, cy, r + 3, a), polar(cx, cy, r + 8, a), 1, seed + 1 + k))
    return out


def glass(x, y, tilt=0.0, seed=0):
    """Copa de brindis: cáliz, tallo y pie (y = apoyo del pie)."""
    def R(px, py):
        return (x + px * math.cos(tilt) - py * math.sin(tilt), y + px * math.sin(tilt) + py * math.cos(tilt))
    cup = poly([R(-9, -40), R(-6, -24), R(0, -20), R(6, -24), R(9, -40)], seed=seed)
    return [cup, line(R(0, -20), R(0, -4), 1, seed + 1), line(R(-7, 0), R(7, 0), 1, seed + 2)]


def moon(cx, cy, r, seed=0):
    return [arc(cx, cy, r, 0.9, 5.4, seed), arc(cx + r * 0.55, cy - r * 0.15, r * 0.82, 2.1, 4.35, seed + 1)]


def flag(x, ybase, h=40, seed=0):
    return [line((x, ybase), (x, ybase - h), seed=seed), poly([(x, ybase - h), (x + 22, ybase - h + 8), (x, ybase - h + 16)], seed=seed + 1)]


def bow(cx, cy, seed=0):
    left = spline([(cx, cy), (cx - 14, cy - 14), (cx - 24, cy - 6), (cx - 16, cy + 4), (cx, cy)], seed=seed)
    right = spline([(cx, cy), (cx + 14, cy - 14), (cx + 24, cy - 6), (cx + 16, cy + 4), (cx, cy)], seed=seed + 1)
    tails = [curve((cx - 2, cy + 2), (cx - 12, cy + 18), 0.1, seed + 2), curve((cx + 2, cy + 2), (cx + 12, cy + 18), -0.1, seed + 3)]
    return [left, right, ellipse(cx, cy, 3, 3, seed=seed + 4)] + tails


SCENES = []


def build():
    # A · Gancho: 31/12/2016, el reloj oficial pasa de 23:59:59 a 23:59:60 (edición del texto: se borra el 59 y se escribe 60)
    C1 = word_time('Un', 1, 8.0) - 0.2
    s = Scene('reloj', 0.0, C1, read=0.35)
    s.text('a-fecha', '31/12/2016', 180, 132, 22, 0.0, align='center', speed=700)
    s.add('a-reloj', clock_box(34, 186, 326, 292, seed=1), word_time('reloj', 1) - 0.25, speed=1500)
    s.text('a-utc', 'hora oficial', 180, 176, 11, word_time('oficial', 1), color=GRAY, align='center', speed=1500)
    CAP = 36
    full = tw('23:59:59', CAP)
    xa = 180 - full / 2
    xb = xa + tw('23:', CAP) + gap(CAP)
    xc = xb + tw('59:', CAP) + gap(CAP)
    base = 258
    s.text('a-23', '23:', xa, base, CAP, word_time('veintitrés,'), speed=700)
    s.text('a-59m', '59:', xb, base, CAP, word_time('cincuenta', 1, 5.0), speed=700)
    s.text('a-59s', '59', xc, base, CAP, word_time('nueve,', 1, 5.0) - 0.05, speed=800)
    t_er = word_time('sesenta.') - 0.42
    s.erase('59-a-60', ['a-59s'], t_er, t_er + 0.3)
    s.text('a-60', '60', xc, base, CAP, word_time('sesenta.') - 0.05, color=RED, speed=900)
    w60 = tw('60', CAP)
    s.add('a-circulo', ellipse(xc + w60 / 2 + 2, base - CAP / 2, w60 / 2 + 5, CAP / 2 + 12, seed=5), word_time('sesenta.') + 0.45,
          color=RED, width=2.4, speed=900)
    s.text('a-q', '?', xc + w60 + 22, base - 46, 22, word_time('sesenta.') + 0.7, color=RED, speed=600)
    SCENES.append(s)

    # B · Un segundo extra antes del Año Nuevo: línea 2016 → 2017 con un casillero de más justo antes del brindis
    C2 = word_time('Es', 1, 11.0) - 0.2
    s = Scene('linea', C1, C2, read=0.3)
    LY = 300
    s.add('b-linea', arrow((26, LY), (336, LY), seed=20), C1, speed=2600)
    s.add('b-medianoche', line((262, LY - 12), (262, LY + 12), 1, 21), C1, width=2.2, speed=900)
    s.text('b-2016', '2016', 70, LY + 40, 18, C1 + 0.05, align='center', speed=1500)
    s.text('b-2017', '2017', 300, LY + 40, 18, C1 + 0.1, align='center', speed=1500)
    s.add('b-casillero', box(240, LY - 11, 260, LY + 11, seed=22), word_time('extra'), color=RED, width=2.6, speed=600)
    s.text('b-mas1', '+1 s', 236, LY - 26, 14, word_time('extra') + 0.2, color=RED, align='center', speed=900)
    s.add('b-copas', glass(290, LY - 2, 0.18, seed=23) + glass(318, LY - 2, -0.18, seed=26), word_time('Año', 1, 9.0) - 0.15,
          speed=1400)
    SCENES.append(s)

    # C · La Tierra no gira siempre igual; el reloj atómico sí. Para no despegarse del Sol, se suma +1 s (ARRASTRE del bloque)
    C3 = word_time('Fue', 1, 21.0) - 0.35
    s = Scene('tierra', C2, C3, read=0.3)
    EX, EY, ER = 92, 128, 44
    s.add('c-tierra', [ellipse(EX, EY, ER, ER, seed=40),
                       spline([(62, 98), (80, 90), (96, 96), (92, 112), (98, 124), (88, 140), (90, 158), (80, 166), (74, 146), (64, 130), (58, 112), (62, 98)], seed=41),
                       spline([(110, 104), (122, 100), (128, 116), (118, 122), (110, 104)], seed=42)],
          word_time('Tierra', 1, 11.0) - 0.15, speed=1500)
    s.text('c-lbl-tierra', 'Tierra', EX, 214, 14, word_time('gira', 1, 12.0) - 0.1, align='center', speed=1100)
    s.add('c-giro-largo', arc_arrow(EX, EY, ER + 14, -2.7, -0.3, seed=43), word_time('gira', 1, 12.0) + 0.05, color=RED, width=2.2, speed=700)
    s.add('c-giro-corto', arc_arrow(EX, EY, ER + 14, 0.5, 1.4, seed=45), word_time('mismo', 1, 13.0), color=RED, width=2.2, speed=500)
    s.text('c-lbl-irreg', 'irregular', EX, 238, 12, word_time('ritmo,') + 0.05, color=RED, align='center', speed=1100)
    AX, AY = 266, 128
    s.add('c-atomico', box(214, 84, 318, 172, seed=50), word_time('relojes', 1, 14.0) - 0.1, speed=1500)
    s.add('c-atomo', [rot_ellipse(AX, AY, 32, 10, a, seed=51 + k) for k, a in enumerate((0.0, 1.05, -1.05))] + [dot(AX, AY, 3.2, 55)],
          word_time('atómicos'), speed=1300)
    for k in range(6):
        x = 220 + k * 18.4
        s.add(f'c-tic{k}', line((x, 188), (x, 200), 1, 60 + k), word_time('sí.', 1, 15.0) - 0.05 + 0.1 * k, width=2.2, speed=600)
    s.text('c-lbl-parejo', 'parejo', AX, 226, 14, word_time('sí.', 1, 15.0) + 0.75, color=RED, align='center', speed=1000)
    B1, B2, X0 = 300, 352, 70
    s.text('c-lbl-hora', 'hora', 14, B1 + 5, 12, word_time('hora', 1, 17.0) - 0.15, speed=1100)
    s.add('c-barra-hora', bar(X0, 300, B1, seed=70), word_time('hora', 1, 17.0) + 0.1, speed=1500)
    s.add('c-barra-sol', bar(X0, 270, B2, seed=71), word_time('despegara'), speed=1500)
    s.add('c-sol', sun(38, B2, 8, seed=72), word_time('Sol,') - 0.1, speed=1100)
    s.add('c-hueco', [line((300, B1 + 12), (300, B2 + 14), 2, 73), line((274, B2 + 14), (296, B2 + 14), 1, 74)],
          word_time('Sol,') + 0.3, color=RED, width=1.8, speed=600)
    s.add('c-bloque', box(240, 396, 270, 412, seed=75), word_time('cada', 1, 19.0) - 0.1, color=RED, width=2.4, speed=700)
    s.text('c-lbl-bloque', '+1 s', 255, 409, 9, word_time('cada', 1, 19.0) + 0.15, color=RED, align='center', speed=900)
    t0 = word_time('sumaba') + 0.1
    s.drag('c-bloque', t0, t0 + 0.95, 30, B2 - 404, also=['c-lbl-bloque'])   # el bloque entra en el hueco al final de la barra del Sol
    SCENES.append(s)

    # D · Fue a medianoche UTC: en Argentina eran casi las nueve de la noche (20:59:60)
    C4 = word_time('En', 1, 28.5) - 0.3
    s = Scene('mundo', C3, C4, read=0.3)
    GX, GY, GR = 180, 196, 100
    s.add('d-globo', [ellipse(GX, GY, GR, GR, seed=80), ellipse(GX, GY, GR, GR * 0.26, seed=81)], C3, speed=2000)
    s.add('d-meridiano', arc(GX, GY, GR, -math.pi / 2, math.pi / 2, seed=82) if False else
          wobble([(GX + 30 * math.cos(a), GY + GR * math.sin(a)) for a in [-math.pi / 2 + math.pi * i / 30 for i in range(31)]], 0.35, 82),
          word_time('medianoche') - 0.05, color=RED, width=2.4, speed=900)
    s.text('d-lbl-00', '00:00 UTC', 236, 84, 15, word_time('medianoche') + 0.35, color=RED, speed=1000)
    s.add('d-arg', [dot(112, 262, 4.2, 83)], word_time('Argentina'), color=RED, width=2.6, speed=500)
    s.text('d-lbl-arg', 'Argentina', 112, 336, 15, word_time('Argentina') + 0.15, align='center', speed=1600)
    s.add('d-relojito', clock_box(36, 352, 192, 412, seed=85), word_time('casi', 1, 26.0) - 0.1, speed=1600)
    s.text('d-hora-arg', '20:59:60', 114, 392, 20, word_time('nueve', 1, 26.0) - 0.15, align='center', speed=1300)
    s.add('d-luna', moon(286, 380, 22, seed=86), word_time('noche.', 1, 27.0) - 0.1, speed=900)
    SCENES.append(s)

    # E · 2022: dejar de agregarlos hacia 2035. Este año se fijó la fecha: mayo de 2027 (ARRASTRE de la bandera)
    C5 = word_time('Ese', 1, 39.0) - 0.3
    s = Scene('decision', C4, C5, read=0.3)
    s.add('e-calendario', [box(30, 70, 136, 156, seed=100), line((30, 92), (136, 92), seed=101),
                           line((56, 62), (56, 78), 1, 102), line((110, 62), (110, 78), 1, 103)], C4, speed=1600)
    s.text('e-2022', '2022', 83, 140, 20, word_time('veintidós', 1, 29.0) - 0.1, align='center', speed=1100)
    s.text('e-mas1', '+1 s', 236, 128, 28, word_time('dejar') - 0.2, align='center', speed=1100)
    w = tw('+1 s', 28)
    s.add('e-tachar', [line((236 - w / 2 - 10, 92), (236 + w / 2 + 10, 142), seed=104), line((236 + w / 2 + 10, 92), (236 - w / 2 - 10, 142), seed=105)],
          word_time('agregarlos') + 0.1, color=RED, width=2.8, speed=700)
    TY, T0, PX = 270, 40, 280 / 13
    s.add('e-linea', arrow((T0, TY), (334, TY), seed=110) + [line((T0, TY - 10), (T0, TY + 10), 1, 111)],
          word_time('hacia', 1, 31.0) - 0.05, speed=1800)
    x35, x27 = T0 + 13 * PX, T0 + 5 * PX
    s.text('e-lbl-22', '2022', T0 + 4, TY + 32, 13, word_time('hacia', 1, 31.0) + 0.3, color=GRAY, align='center', speed=1200)
    s.add('e-tic35', line((x35, TY - 10), (x35, TY + 10), 1, 112), word_time('treinta', 1, 32.0) - 0.1, speed=600)
    s.text('e-lbl-35', '2035', x35 - 4, TY + 32, 13, word_time('treinta', 1, 32.0) + 0.05, color=GRAY, align='center', speed=1200)
    s.add('e-bandera', flag(x35, TY - 2, seed=113), word_time('cinco.', 1, 32.5), color=RED, width=2.4, speed=700)
    s.add('e-tic27', line((x27, TY - 10), (x27, TY + 10), 1, 114), word_time('fijó') - 0.1, speed=600)
    t0 = word_time('fecha:') + 0.05
    s.drag('e-bandera', t0, t0 + 0.9, x27 - x35, 0)   # la bandera del plazo se corre de 2035 a mayo de 2027
    s.text('e-lbl-27', 'mayo 2027', x27, TY + 56, 16, word_time('mayo') + 0.05, color=RED, align='center', speed=1500)
    s.add('e-recta', line((x27, TY - 22), (330, TY - 22), seed=115, amp=0.25), word_time('mil', 1, 37.5) + 0.1, color=RED, width=2.2,
          speed=1100)
    s.text('e-lbl-recta', 'sin saltos', 262, TY - 32, 12, word_time('veintisiete.') - 0.1, color=RED, align='center', speed=1500)
    SCENES.append(s)

    # F · Ese segundo probablemente fue el último. ¿Vos qué harías con un segundo de regalo? (cierre en blanco, sin fundido)
    s = Scene('regalo', C5, DUR, read=0.8)
    CAP = 32
    full = tw('23:59:60', CAP)
    xa = 180 - full / 2
    xc = xa + tw('23:59:', CAP) + gap(CAP)
    base = 222
    s.add('f-reloj', clock_box(40, 160, 320, 254, seed=130), C5, speed=2800)
    s.text('f-2359', '23:59:', xa, base, CAP, C5 + 0.1, speed=1600)
    s.text('f-60', '60', xc, base, CAP, word_time('segundo', 1, 39.5), color=RED, speed=900)
    s.text('f-ultimo', 'el último', 180, 300, 18, word_time('último.', 1, 41.0) - 0.3, color=RED, align='center', speed=1000)
    fx, fy, fs = 96, 436, 1.0
    s.add('f-persona', figure(fx, fy, fs, face='o', look=2.5, arms=[(-16, 36), (18, -24)], seed=140), word_time('¿Vos') - 0.1, speed=1400)
    s.text('f-q', '?', 146, 352, 24, word_time('harías'), color=GRAY, speed=700)
    s.add('f-mono', bow(180, 156, seed=150), word_time('regalo?') - 0.35, color=RED, width=2.4, speed=700)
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
    'El treinta y uno de diciembre', 'de dos mil dieciséis,', 'el reloj oficial marcó', 'veintitrés,', 'cincuenta y nueve, sesenta.',
    'Un segundo extra', 'antes del Año Nuevo.', 'Es que la Tierra', 'no gira siempre al mismo ritmo,', 'pero los relojes atómicos sí.',
    'Para que la hora', 'no se despegara del Sol,', 'cada tanto se sumaba un segundo.',
    'Fue a medianoche', 'en hora universal:', 'en Argentina eran', 'casi las nueve de la noche.',
    'En dos mil veintidós', 'se decidió dejar de agregarlos', 'hacia dos mil treinta y cinco.',
    'Este año se fijó la fecha:', 'mayo de dos mil veintisiete.',
    'Ese segundo', 'probablemente fue el último.', '¿Vos qué harías', 'con un segundo de regalo?',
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
