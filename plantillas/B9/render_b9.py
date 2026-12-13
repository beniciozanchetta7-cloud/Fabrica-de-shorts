#!/usr/bin/env python3
"""Renderer local B9 (pizarra blanca, 9:16 nativo) para la muestra "nieve de la tele".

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
DUR = 48.0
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


def build():
    # A · La nieve de la tele vieja... Cuando no sintonizaba, aparecía la lluvia gris (0–8.6)
    s = Scene('tele', 0.0, 8.6, read=0.6)
    body, scr, knob = tv(130, 330, 170, 134)
    s.add('tv', body, 0.0, speed=800)
    s.add('snow', snow_marks(scr, 12, 3), 1.0, speed=300)
    s.add('spark', ellipse(96, 340, 4, 4, seed=9), 2.1, color=RED, width=2.6)
    star = (262, 120)
    s.add('spark-arrow', arrow((102, 333), (star[0] - 14, star[1] + 16), seed=4, curve=-0.12), 2.35, color=RED)
    s.add('bb-star', [line((star[0] - 12, star[1]), (star[0] + 12, star[1]), 2, 1), line((star[0], star[1] - 12), (star[0], star[1] + 12), 2, 2),
                      line((star[0] - 8, star[1] - 8), (star[0] + 8, star[1] + 8), 2, 3), line((star[0] - 8, star[1] + 8), (star[0] + 8, star[1] - 8), 2, 4)],
          2.9, color=RED, speed=320)
    s.text('lbl-bb', 'Big Bang', 222, 160, 15, 3.2, color=RED)
    fx, fy, fs = 256, 432, 1.4
    arm = reach_arm(fx, fy, fs, (knob[0] + 9, knob[1] + 2))
    s.add('kid', figure(fx, fy, fs, face='flat', look=-3, arms=[arm, (14, 36)], seed=21), word_time('Cuando'), speed=700)
    s.add('turn', arc(knob[0], knob[1], 15, -2.4, 0.4, seed=5), word_time('sintonizaba'), color=RED)
    s.text('ch', '¿canal?', 30, 236, 15, word_time('sintonizaba') + 0.3, color=GRAY)
    rain = [line((x, scr[1] + 6), (x - 7, scr[3] - 6), seed=x) for x in range(int(scr[0]) + 10, int(scr[2]) - 4, 17)]
    s.add('rain', rain, word_time('aparecía') - 0.2, color=GRAY, width=1.6, speed=1100)
    SCENES.append(s)

    # B · De dónde viene la nieve, y la pequeña parte que llega de muy lejos (8.6–17.2), con arrastre real
    s = Scene('fuentes', 8.6, 17.2)
    s.text('lbl-nieve', 'nieve', 52, 238, 16, 8.6)
    bar = (50, 252, 310, 290)
    s.add('bar', poly([(bar[0], bar[1]), (bar[2], bar[1]), (bar[2], bar[3]), (bar[0], bar[3])], True, 7), 9.0, speed=600)
    s.add('bar-split', line((284, bar[1]), (284, bar[3]), seed=8), 9.5)
    s.add('far-part', poly([(287, 255), (307, 255), (307, 287), (287, 287)], True, 22), 9.6, color=RED, width=2.8)
    s.add('plug', [poly([(70, 344), (100, 344), (100, 366), (70, 366)], True, 11), line((78, 344), (78, 334)), line((92, 344), (92, 334)),
                   wobble([(85, 366), (85, 380), (96, 386), (110, 382)], 0.4, 12)], word_time('aparatos'), speed=420)
    s.add('plug-arrow', arrow((96, 328), (110, 296), 13), word_time('eléctricos,'))
    s.add('cloud', [arc(160, 356, 13, 3.0, 6.3, 14), arc(182, 348, 15, 3.4, 6.1, 15), arc(204, 358, 12, 3.6, 6.6, 16),
                    line((148, 368), (216, 368), seed=17), poly([(184, 372), (178, 386), (188, 386), (182, 400)], seed=18)],
          word_time('atmósfera'), speed=480)
    s.add('cloud-arrow', arrow((182, 334), (182, 296), 19), word_time('atmósfera') + 0.5)
    small, _, _ = tv(256, 360, 54, 42, seed=30)
    s.add('mini-tv', small[:3], word_time('propia'), speed=640)
    s.add('mini-arrow', arrow((246, 334), (236, 296), 20), word_time('tele.', 1, 12.0))
    star = (292, 80)
    s.add('star', [line((star[0] - 12, star[1]), (star[0] + 12, star[1]), 2, 1), line((star[0], star[1] - 12), (star[0], star[1] + 12), 2, 2),
                   line((star[0] - 8, star[1] - 8), (star[0] + 8, star[1] + 8), 2, 3), line((star[0] - 8, star[1] + 8), (star[0] + 8, star[1] - 8), 2, 4)],
          word_time('Pero'), color=RED, speed=320)
    s.text('lbl-lejos', 'muy lejos', 120, 92, 15, word_time('pequeña'), color=RED)
    t0 = word_time('llegaba') + 0.35            # el rótulo ya está completo; recién entonces se arrastra
    s.drag('far-part', t0, t0 + 0.8, 0, 112 - 271)   # de la barra (centro y≈271) a debajo de la estrella (y≈112)
    SCENES.append(s)

    # C · El fondo cósmico: la luz del universo recién nacido (17.2–22.6)
    s = Scene('fondo', 17.2, 22.6, read=0.5)
    s.add('bang', [line((180 + 10 * math.cos(a), 120 + 10 * math.sin(a)), (180 + 24 * math.cos(a), 120 + 24 * math.sin(a)), 2, int(a * 9))
                   for a in [i * math.pi / 4 for i in range(8)]], 17.2, color=RED, speed=320)
    for k, r in enumerate((42, 70)):
        s.add(f'ring{k}', ellipse(180, 120, r, r * 0.9, seed=40 + k), 17.8 + 0.4 * k, color=GRAY, width=1.6, speed=700)
    s.add('oval', ellipse(180, 320, 136, 70, seed=50), word_time('fondo'), speed=760)
    s.text('lbl-cmb', 'fondo cósmico', 180, 428, 17, word_time('cósmico'), align='center')
    s.add('cmb-arrow', arrow((180, 196), (180, 240), 52), word_time('luz') - 0.1)
    rng = random.Random(51)
    blobs = []
    while len(blobs) < 6:
        bx, by = 180 + rng.uniform(-100, 100), 320 + rng.uniform(-44, 44)
        if ((bx - 180) / 116) ** 2 + ((by - 320) / 54) ** 2 < 1:
            blobs.append(ellipse(bx, by, rng.uniform(8, 15), rng.uniform(5, 10), seed=rng.randrange(999)))
    s.add('blobs', blobs, word_time('que', 1, 20.0), color=RED, width=1.8, speed=1000)
    SCENES.append(s)

    # D · 1964: la antena, el ruido, las palomas, el eco y el Nobel en UN solo lienzo que se acumula (22.6–39.3)
    s = Scene('antena', 22.6, 39.3, read=0.8)
    horn = [poly([(176, 92), (332, 40), (332, 196), (176, 146)], True, 60), line((176, 92), (176, 146), seed=59),
            line((236, 166), (226, 258), seed=61), line((300, 184), (310, 258), seed=62), line((206, 258), (332, 258), seed=63)]
    s.add('horn', horn, 22.6, speed=760)
    s.text('lbl-1964', '1964', 28, 44, 18, word_time('sesenta,'))
    s.add('sci-a', figure(72, 432, 1.35, face='o', look=3, arms=[(-14, 38), (20, 30)], seed=70), word_time('científicos'), speed=820)
    s.add('sci-b', figure(150, 432, 1.35, face='o', look=3, arms=[(-18, 34), (16, 38)], seed=71), word_time('encontraron'), speed=820)
    s.add('noise', wobble([(170 - i * 4, 119 + (7 if i % 2 else -7)) for i in range(9)], 0.3, 72), word_time('ruido'), color=RED)
    s.text('lbl-ruido', 'ruido', 122, 76, 15, word_time('ruido') + 0.3, color=RED)
    s.text('lbl-q', '?', 176, 274, 20, word_time('podían'), color=GRAY)
    for k, (bx, by) in enumerate(((128, 176), (88, 206))):
        s.add(f'bird{k}', [arc(bx, by, 10, 3.4, 5.9, 80 + k), arc(bx + 18, by, 10, 3.5, 6.0, 82 + k), ellipse(bx + 9, by + 6, 8, 4, seed=84 + k)],
              word_time('sacaron') + 0.35 * k, speed=420)
    s.add('bird-arrow', arrow((172, 136), (112, 178), 86, curve=0.15), word_time('palomas.'), color=GRAY)
    s.text('lbl-sigue', 'sigue ahí', 30, 238, 15, word_time('seguía'), color=RED)
    bb = (34, 116)
    s.add('bb7', [line((bb[0] + 9 * math.cos(a), bb[1] + 9 * math.sin(a)), (bb[0] + 19 * math.cos(a), bb[1] + 19 * math.sin(a)), 2, int(a * 7))
                  for a in [i * math.pi / 4 for i in range(8)]], word_time('eco'), color=RED, speed=420)
    s.add('echo', arrow((56, 116), (134, 118), 90, curve=-0.25), word_time('eco') + 0.5, color=RED)
    s.text('lbl-eco', 'eco', 20, 156, 16, word_time('Bang,', 1, 35.0), color=RED)
    sh = fig_shoulder(72, 432, 1.35)
    s.add('medal', [line((62, sh[1] + 2), (72, sh[1] + 20)), line((82, sh[1] + 2), (72, sh[1] + 20)), ellipse(72, sh[1] + 31, 10, 10, seed=92)],
          word_time('Premio'), color=RED, speed=420)
    s.text('lbl-nobel', 'Nobel', 20, 280, 17, word_time('Nobel.') - 0.1)
    SCENES.append(s)

    # E · Cada vez que mirabas la nieve veías un poquito del comienzo de todo. ¿La viste? (39.3–48)
    s = Scene('casa', 39.3, 48.0)
    body, scr, knob = tv(130, 330, 170, 134)
    s.add('tv8', body, 39.3, speed=900)
    s.add('kid8', figure(276, 432, 1.4, face='smile', look=-3, arms=[(-18, 32), (16, 36)], seed=93), word_time('mirabas'), speed=820)
    s.add('snow8', snow_marks(scr, 10, 94), word_time('nieve', 2), speed=420)
    s.add('dot8', ellipse(100, 338, 4, 4, seed=95), word_time('veías'), color=RED, width=2.6)
    s.add('dot-arrow', arrow((106, 330), (170, 176), 96, curve=-0.1), word_time('poquito'), color=RED)
    s.add('cmb8', [ellipse(220, 128, 70, 38, seed=97)] + [ellipse(220 + dx, 128 + dy, 9, 6, seed=98 + i) for i, (dx, dy) in enumerate(((-30, -8), (8, 10), (34, -6)))],
          word_time('comienzo'), color=RED, speed=800)
    s.text('lbl-todo', 'el comienzo', 220, 64, 16, word_time('todo.') - 0.2, color=RED, align='center')
    s.add('kid-palm', curve(fig_shoulder(276, 432, 1.4), (276 + 30, fig_shoulder(276, 432, 1.4)[1] - 30), -0.1, 99), word_time('Llegaste'))
    s.text('lbl-q8', '?', 318, 270, 22, word_time('ver') + 0.1, color=GRAY)
    SCENES.append(s)
    for sc in SCENES:
        sc.schedule()


build()

# ---------------------------------------------------------------- subtítulos
CAPS = [
    'La nieve de la tele vieja', 'tenía un pedacito del Big Bang.', 'Cuando la tele no sintonizaba', 'ningún canal,',
    'aparecía esa lluvia gris.', 'Casi toda venía', 'de aparatos eléctricos,', 'de la atmósfera', 'y de la propia tele.',
    'Pero una pequeña parte', 'llegaba de mucho más lejos.', 'Era el fondo cósmico', 'de microondas:', 'la luz que dejó',
    'el universo recién nacido.', 'En los años sesenta,', 'dos científicos', 'la encontraron sin buscarla.',
    'Su antena captaba un ruido', 'que no podían eliminar.', 'Hasta sacaron a unas palomas.', 'El ruido seguía ahí.',
    'Era el eco del Big Bang,', 'y les valió un Premio Nobel.', 'Así que, cada vez que', 'mirabas la nieve de la tele,',
    'veías un poquito', 'del comienzo de todo.', '¿Llegaste a ver esa lluvia', 'en tu casa?',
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
        c['end'] = caps[k + 1]['start'] if k + 1 < len(caps) else 46.6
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
