#!/usr/bin/env python3
"""Renderer local B9 (pizarra blanca, 9:16 nativo) para v1 2026-12-18 "Los 10 días que nunca existieron".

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
DUR = 51.0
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


def leaf(x0, y0, w, h, seed=0):
    """Hoja de almanaque: marco, renglón superior y dos anillos."""
    x1, y1 = x0 + w, y0 + h
    return [poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], True, seed),
            line((x0, y0 + 16), (x1, y0 + 16), seed=seed + 1),
            ellipse(x0 + w * 0.3, y0, 3, 4, seed=seed + 2), ellipse(x0 + w * 0.7, y0, 3, 4, seed=seed + 3)]


def bed(x0, x1, top, seed=0):
    """Cama de perfil: cabecera, colchón, patas."""
    return [poly([(x0, top - 42), (x0, top + 34)], seed=seed),
            poly([(x0, top), (x1, top), (x1, top + 20), (x0, top + 20)], True, seed + 1),
            line((x1, top + 20), (x1, top + 34), seed=seed + 2), line((x0 + 2, top + 20), (x0 + 2, top + 34), seed=seed + 3)]


def mini_box(x, y, w, h, seed):
    return poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True, seed)


def build():
    # A · Gancho: se durmió el jueves 4 y se despertó el viernes 15 (0–7.0)
    s = Scene('cama', 0.0, 7.0, read=0.5)
    s.add('bed', bed(50, 300, 372, 1), 0.0, speed=900)
    s.add('pillow', ellipse(86, 362, 24, 9, seed=5), 0.0, speed=600)
    s.text('lbl-1582', '1582', 30, 92, 20, 0.6)
    s.add('sleeper', [ellipse(96, 341, 13, 13.6, seed=6), line((90, 340), (95, 340), 1, 7), line((100, 340), (105, 340), 1, 8)],
          word_time('mucha'), speed=420)
    s.add('blanket', wobble([(112, 356)] + [(112 + i * 8, 356 - 14 * math.sin(math.pi * min(1, i / 10)) * (0.4 if i > 10 else 1)) for i in range(1, 24)]
                            + [(296, 360)], 0.4, 9), word_time('durmió'), speed=520)
    s.text('zzz', 'z z', 124, 314, 12, word_time('durmió') + 0.3, color=GRAY)
    s.add('leaf4', leaf(48, 140, 84, 92, 10), word_time('se', 1) + 0.1, speed=900)
    s.text('lbl-jue', 'jue', 90, 168, 10, word_time('jueves'), align='center')
    s.text('n4', '4', 90, 218, 32, word_time('cuatro'), align='center')
    s.add('arrow415', arrow((140, 186), (210, 186), 11, curve=-0.12), word_time('y', 2), color=RED)
    s.add('leaf15', leaf(220, 140, 84, 92, 12), word_time('despertó'), color=RED, speed=900)
    s.text('lbl-vie', 'vie', 262, 168, 10, word_time('viernes'), color=RED, align='center')
    s.text('n15', '15', 262, 218, 32, word_time('quince.', 1), color=RED, align='center')
    SCENES.append(s)

    # B · El calendario juliano era más largo; la diferencia se apila; el equinoccio se adelanta (7.0–19.3)
    s = Scene('desfase', 7.0, 19.3, read=0.6)
    s.text('lbl-cal', 'calendario', 24, 96, 13, 7.0)
    s.add('bar-cal', poly([(24, 104), (296, 104), (296, 126), (24, 126)], True, 20), word_time('juliano'), speed=900)
    s.add('tip', poly([(296, 104), (314, 104), (314, 126), (296, 126)], True, 21), word_time('poquito'), color=RED, width=2.8)
    s.text('lbl-real', 'año real', 24, 158, 13, word_time('año') - 0.15)
    s.add('bar-real', poly([(24, 166), (296, 166), (296, 188), (24, 188)], True, 22), word_time('real.'), speed=900)
    s.add('real-end', line((296, 96), (296, 196), seed=23), word_time('real.') + 0.4, color=GRAY, width=1.4)
    # la diferencia: se arrastra la punta roja al pie de la torre, y siglo tras siglo se apilan más
    t0 = word_time('diferencia') + 0.25
    s.drag('tip', t0, t0 + 0.8, 0, 300 - 126)          # de la barra (y 104–126) a la base de la torre (y 278–300)
    for k in range(4):
        y = 278 - 22 * (k + 1)
        s.add(f'block{k}', mini_box(296, y, 18, 22, 30 + k), word_time('siglo') + 0.38 * k, color=RED, width=2.8, speed=420)
    s.text('lbl-siglos', 'siglos', 236, 260, 12, word_time('siglo.') , color=GRAY)
    # equinoccio: primero la fecha marcada, después el sol que llega antes
    s.add('mark21', mini_box(244, 380, 72, 36, 45), word_time('Y'), speed=700)
    s.text('lbl-21', '21 mar', 280, 404, 12, word_time('Y') + 0.2, align='center')
    s.add('horizon', line((24, 404), (220, 404), seed=40), word_time('equinoccio'), speed=800)
    s.add('sun', [arc(70, 404, 18, math.pi, 2 * math.pi, 41)] + [line((70 + 23 * math.cos(a), 404 + 23 * math.sin(a)), (70 + 32 * math.cos(a), 404 + 32 * math.sin(a)), 2, 42 + k)
                                                              for k, a in enumerate([math.pi * (1.1 + 0.2 * i) for i in range(5)])],
          word_time('equinoccio') + 0.1, speed=520)
    s.text('lbl-equi', 'equinoccio', 28, 350, 12, word_time('caía'))
    s.add('arrow10', arrow((238, 398), (104, 398), 46, curve=-0.12), word_time('diez'), color=RED)
    s.text('lbl-10', '10 días', 172, 440, 12, word_time('días', 1), color=RED, align='center')
    SCENES.append(s)

    # C · El papa Gregorio XIII firma la bula y quita diez días (19.3–26.3)
    s = Scene('bula', 19.3, 26.3, read=0.6)
    s.add('scroll', [ellipse(236, 150, 92, 9, seed=50), poly([(144, 152), (144, 388)], seed=51), poly([(328, 152), (328, 388)], seed=52),
                     ellipse(236, 390, 92, 9, seed=53)], 19.3, speed=1200)
    fx, fy, fs = 108, 432, 1.35
    sig = (170, 352)
    arm = reach_arm(fx, fy, fs, sig)
    hy = fy - 92 * fs
    s.add('pope', figure(fx, fy, fs, face='flat', look=3, arms=[(-14, 36), arm], seed=55), word_time('papa'), speed=820)
    s.add('mitre', poly([(fx - 12, hy - 14), (fx - 8, hy - 44), (fx, hy - 52), (fx + 8, hy - 44), (fx + 12, hy - 14)], seed=56), word_time('papa') + 0.5, speed=520)
    s.text('lbl-xiii', 'XIII', fx + 18, hy - 34, 12, word_time('trece'))
    s.add('signature', wobble([(sig[0] + 4 * i, sig[1] + (5 if i % 2 else -4) * (1 - i / 30)) for i in range(22)], 0.6, 57), word_time('firmó'), speed=360)
    s.text('lbl-inter', 'Inter', 236, 196, 13, word_time('Inter'), align='center')
    s.text('lbl-grav', 'gravissimas', 236, 222, 13, word_time('gravissimas'), align='center')
    s.add('seal', [ellipse(296, 356, 14, 14, seed=58), ellipse(296, 356, 7, 7, seed=59)], word_time('gravissimas') + 0.6, color=RED, width=2.6, speed=420)
    s.text('lbl-menos10', '- 10 días', 236, 296, 18, word_time('quitó'), color=RED, align='center')

    SCENES.append(s)

    # D · España, Italia y Portugal: se cortan del 5 al 14 y el 15 queda pegado al 4; Santa Teresa (26.3–35.6)
    s = Scene('tijera', 26.3, 35.6, read=0.7)
    bx0, bw, by0, bh = 20, 26, 104, 30
    s.add('d4', mini_box(bx0, by0, bw, bh, 60), 26.3, speed=900)
    s.text('d4', '4', bx0 + bw / 2, by0 + 22, 13, 26.3, align='center')
    strip = [line((bx0 + bw, by0), (bx0 + 11 * bw, by0), seed=61), line((bx0 + bw, by0 + bh), (bx0 + 11 * bw, by0 + bh), seed=62)]
    strip += [line((bx0 + k * bw, by0), (bx0 + k * bw, by0 + bh), 3, 63 + k) for k in range(2, 11)]
    s.add('strip', strip, 26.3, speed=1400)
    for k in range(5, 15):
        s.text('strip', str(k), bx0 + (k - 4) * bw + bw / 2, by0 + 21, 10, 26.3, align='center', speed=760)
    s.add('d15', mini_box(bx0 + 11 * bw, by0, bw, bh, 75), 26.3, speed=900)
    s.text('d15', '15', bx0 + 11.5 * bw, by0 + 22, 13, 26.3, align='center')
    cx_a, cx_b = bx0 + bw, bx0 + 11 * bw
    s.add('strip', [line((cx_a, by0 - 10), (cx_a, by0 + bh + 10), 4, 76), line((cx_b, by0 - 10), (cx_b, by0 + bh + 10), 4, 77)],
          word_time('al'), color=RED, width=2.6, speed=600)
    sx, sy = cx_a + 2, by0 - 22                  # tijera sobre el corte izquierdo, con las hojas tocando la línea
    s.add('scissors', [ellipse(sx - 6, sy - 10, 5, 5, seed=78), ellipse(sx + 6, sy - 10, 5, 5, seed=79),
                       line((sx - 3, sy - 6), (sx + 3, sy + 12), seed=80), line((sx + 3, sy - 6), (sx - 3, sy + 12), seed=81)],
          word_time('al') + 0.1, color=RED, speed=700)
    t1 = word_time('quince.', 2) + 0.3
    s.drag('strip', t1, t1 + 0.55, 0, 300)         # la tira 5–14 cae fuera del calendario (y 404–434)
    t2 = t1 + 0.55 + 0.25
    s.drag('d15', t2, t2 + 0.55, -(10 * bw), 0)    # el 15 se pega al 4, sobre "viernes quince"
    # Santa Teresa: vela junto al 4; al día siguiente, 15
    cx, cb = 70, 352
    s.add('candle', [poly([(cx - 9, cb), (cx - 9, cb - 70), (cx + 9, cb - 70), (cx + 9, cb)], seed=82), line((cx - 22, cb), (cx + 22, cb), seed=83),
                     line((cx, cb - 70), (cx, cb - 78), 2, 84)], word_time('Santa'), speed=640)
    s.add('flame', ellipse(cx, cb - 88, 5, 10, seed=85), word_time('Jesús'), color=RED, width=2.4)
    s.text('lbl-teresa', 'Santa Teresa', 110, 272, 11, word_time('Teresa'))
    s.add('arrow-4', arrow((cx, cb - 104), (bx0 + bw / 2 + 4, by0 + bh + 8), 87, curve=0.1), word_time('cuatro', 3) - 0.1, color=GRAY)
    s.add('ring15', ellipse(bx0 + bw * 1.5, by0 + bh / 2, 16, 22, seed=88), word_time('siguiente'), color=RED, width=2.4, speed=420)
    SCENES.append(s)

    # E · Gran Bretaña recién en 1752 (35.6–40.2)
    s = Scene('mapa', 35.6, 40.2, read=0.7)
    iberia = poly([(40, 330), (70, 318), (120, 322), (128, 346), (110, 388), (70, 396), (44, 380)], True, 90)
    italy = poly([(200, 290), (224, 296), (236, 330), (262, 368), (252, 376), (230, 352), (210, 318)], seed=91)
    s.add('map', [iberia, italy], 35.6, speed=1000)
    s.add('dots', [ellipse(56, 352, 3.5, 3.5, seed=92), ellipse(94, 350, 3.5, 3.5, seed=93), ellipse(226, 322, 3.5, 3.5, seed=94)],
          35.7, color=RED, width=2.6)
    island = poly([(120, 96), (140, 88), (150, 120), (164, 150), (150, 182), (118, 186), (128, 150), (112, 128)], True, 95)
    s.add('island', island, word_time('Bretaña'), speed=800)
    s.add('arrow-gb', arrow((150, 330), (142, 200), 96, curve=0.15), word_time('hizo'), color=RED)
    s.text('lbl-1752', '1752', 176, 168, 22, word_time('setecientos'), color=RED)
    s.text('lbl-gb', 'Gran Bretaña', 176, 120, 11, word_time('setecientos') + 0.3)
    SCENES.append(s)

    # F · Cierre: los días del 5 al 14 nunca existieron; vuelve la cama, ahora despierto, viernes 15 (40.2–51)
    s = Scene('despierta', 40.2, DUR, read=1.0)
    s.add('bed2', bed(40, 250, 392, 100), 40.2, speed=900)
    s.add('pillow2', ellipse(72, 384, 22, 8, seed=101), 40.3, speed=600)
    hx, hy = 92, 318
    s.add('waker', [ellipse(hx, hy, 13, 13.6, seed=102), line((hx - 4, hy - 3), (hx - 4, hy - 1), 1, 103), line((hx + 5, hy - 3), (hx + 5, hy - 1), 1, 104),
                    ellipse(hx + 1, hy + 6, 2.2, 3, seed=105), curve((hx, hy + 14), (hx + 4, 384), 0.05, 106),
                    curve((hx + 1, 340), (hx - 22, 316), 0.15, 107), curve((hx + 1, 340), (hx + 26, 314), -0.15, 108)],
          word_time('Así'), speed=700)
    s.add('blanket2', wobble([(hx + 6, 380)] + [(hx + 6 + i * 8, 380 - 10 * math.sin(math.pi * min(1, i / 9))) for i in range(1, 20)] + [(250, 384)], 0.4, 109),
          word_time('países,') - 0.2, speed=600)
    s.text('lbl-5-14', 'del 5 al 14 de octubre', 180, 116, 16, word_time('cinco'), align='center')
    s.add('strike', line((40, 108), (320, 104), 6, 110), word_time('nunca'), color=RED, width=2.8, speed=420)
    s.text('lbl-nunca', 'nunca existieron', 180, 152, 14, word_time('existieron.') - 0.1, color=RED, align='center')
    s.add('leaf15b', leaf(232, 196, 92, 96, 111), word_time('imaginás'), color=RED, speed=900)
    s.text('lbl-vie2', 'viernes', 278, 224, 10, word_time('despertarte'), color=RED, align='center')
    s.text('n15b', '15', 278, 278, 34, word_time('diez', 3), color=RED, align='center')
    s.text('lbl-q', '?', 128, 292, 22, word_time('después?'), color=GRAY)
    SCENES.append(s)
    for sc in SCENES:
        sc.schedule()


build()

# ---------------------------------------------------------------- subtítulos
CAPS = [
    'En mil quinientos ochenta y dos,', 'mucha gente se durmió', 'un jueves cuatro de octubre', 'y se despertó el viernes quince.',
    'El calendario juliano', 'era un poquito más largo', 'que el año real.', 'Esa diferencia se fue sumando', 'siglo tras siglo.',
    'Y el equinoccio ya caía', 'unos diez días antes de su fecha.', 'Entonces el papa Gregorio trece', 'firmó la bula Inter gravissimas',
    'y quitó esos diez días.', 'En España, Italia y Portugal,', 'al jueves cuatro', 'le siguió el viernes quince.', 'Santa Teresa de Jesús',
    'murió esa noche del cuatro.', 'El día siguiente ya fue quince.', 'Gran Bretaña recién lo hizo', 'en mil setecientos cincuenta y dos.',
    'Así que, en esos países,', 'los días del cinco al catorce', 'de octubre nunca existieron.', '¿Te imaginás despertarte', 'diez días después?',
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
        c['end'] = caps[k + 1]['start'] if k + 1 < len(caps) else 49.6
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
