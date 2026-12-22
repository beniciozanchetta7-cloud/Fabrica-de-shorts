#!/usr/bin/env python3
"""Renderer local B9 (pizarra blanca, 9:16 nativo) para v2 2026-12-22 "Los renos cambian el color de los ojos en invierno".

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
DUR = 47.5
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


# ---------------------------------------------------------------- formas de este guion (renos)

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


def sun(cx, cy, r, seed=0, rays=8, half=False):
    """Sol: círculo y rayitos. half=True: medio sol asomando sobre el horizonte (solo la mitad de arriba)."""
    if half:
        out = [arc(cx, cy, r, math.pi, 2 * math.pi, seed)]
        angs = [math.pi + math.pi * (k + 1) / 4 for k in range(3)]
    else:
        out = [ellipse(cx, cy, r, r, seed=seed)]
        angs = [2 * math.pi * k / rays for k in range(rays)]
    out += [line((cx + (r + 4) * math.cos(a), cy + (r + 4) * math.sin(a)), (cx + (r + 9) * math.cos(a), cy + (r + 9) * math.sin(a)), 1, seed + k)
            for k, a in enumerate(angs)]
    return out


def flake(cx, cy, r, seed=0):
    """Copo: tres rayas cruzadas con puntitas."""
    out = []
    for k in range(3):
        a = math.pi / 2 + k * math.pi / 3
        out.append(line((cx - r * math.cos(a), cy - r * math.sin(a)), (cx + r * math.cos(a), cy + r * math.sin(a)), 3, seed + k))
    return out


def moon(cx, cy, r, seed=0):
    """Luna en cuarto: arco grande y arco interior."""
    return [arc(cx, cy, r, 0.9, 0.9 + 4.5, seed), arc(cx + r * 0.45, cy - r * 0.15, r * 0.82, 1.45, 1.45 + 3.2, seed + 1)]


def eye_front(cx, cy, w, seed=0):
    """Ojo de frente: almendra (párpado de arriba y de abajo), iris y pupila. Devuelve (trazos, centro del iris)."""
    up = spline([(cx - w, cy), (cx - w * 0.45, cy - w * 0.5), (cx + w * 0.45, cy - w * 0.5), (cx + w, cy)], seed=seed)
    lo = spline([(cx - w, cy), (cx - w * 0.4, cy + w * 0.42), (cx + w * 0.4, cy + w * 0.42), (cx + w, cy)], seed=seed + 1)
    iris = ellipse(cx, cy, w * 0.36, w * 0.36, seed=seed + 2)
    pupil = ellipse(cx, cy, w * 0.13, w * 0.13, seed=seed + 3)
    return [up, lo, iris, pupil]


def eye_section(cx, cy, r, seed=0):
    """Corte del ojo de perfil (mira a la izquierda): globo, córnea, lente y nervio.
    Devuelve dict con trazos y la geometría de retina/espejo."""
    globe = ellipse(cx, cy, r, r, a0=math.pi + 0.42, sweep=2 * math.pi - 0.84, seed=seed)
    cornea = arc(cx - r * 0.55, cy, r * 0.5, math.pi - 0.95, math.pi + 0.95, seed + 1)
    lens = ellipse(cx - r * 0.8, cy, r * 0.11, r * 0.32, seed=seed + 2)
    nerve = [line((cx + r * 0.98, cy - r * 0.12), (cx + r * 1.3, cy - r * 0.2), seed=seed + 3),
             line((cx + r * 0.98, cy + r * 0.12), (cx + r * 1.3, cy + r * 0.2), seed=seed + 4)]
    retina = arc(cx, cy, r * 0.88, -1.05, 1.05, seed + 5)
    mirror = arc(cx, cy, r * 0.95, -0.85, 0.85, seed + 6)
    return dict(body=[globe, cornea, lens] + nerve, retina=retina, mirror=mirror,
                ret_r=r * 0.88, mir_r=r * 0.95)


def fibers(x0, x1, y0, gap, n, seed=0):
    """Fibras del espejo: líneas paralelas apenas onduladas."""
    out = []
    for k in range(n):
        y = y0 + gap * k
        out.append(wobble([(x0 + (x1 - x0) * i / 20, y + 1.3 * math.sin(i * 0.9 + k)) for i in range(21)], 0.25, seed + k))
    return out


def pine(x, base, h, seed=0, dx=0.0, dy=0.0):
    """Pino en silueta: contorno en zigzag de un solo trazo y tronco."""
    w = h * 0.36
    pts = [(x - 4, base), (x - w, base - h * 0.08), (x - w * 0.45, base - h * 0.35), (x - w * 0.8, base - h * 0.38),
           (x - w * 0.3, base - h * 0.66), (x - w * 0.6, base - h * 0.68), (x, base - h), (x + w * 0.6, base - h * 0.68),
           (x + w * 0.3, base - h * 0.66), (x + w * 0.8, base - h * 0.38), (x + w * 0.45, base - h * 0.35), (x + w, base - h * 0.08), (x + 4, base)]
    return [wobble([(px + dx, py + dy) for px, py in poly(pts, seed=seed)], 0.3, seed)]


def reindeer_head(seed=0):
    """Cabeza de reno de perfil (mira a la derecha): contorno, oreja, astas, ojo y nariz. Devuelve (partes, ojo)."""
    outline = spline([(128, 352), (122, 300), (127, 258), (140, 230), (162, 213), (190, 211), (216, 222), (250, 244),
                      (280, 262), (296, 278), (298, 292), (289, 302), (264, 306), (240, 312), (214, 322), (196, 332),
                      (186, 352), (183, 372)], seed=seed)
    ear = spline([(152, 224), (126, 205), (110, 207), (122, 222), (146, 234)], seed=seed + 1)
    ant_a = [spline([(160, 213), (152, 172), (132, 132), (116, 94), (112, 60)], seed=seed + 2),
             spline([(134, 136), (110, 124), (96, 104)], seed=seed + 3),
             spline([(119, 100), (136, 80), (142, 62)], seed=seed + 4)]
    ant_b = [spline([(184, 211), (192, 170), (210, 132), (232, 98), (240, 64)], seed=seed + 5),
             spline([(206, 140), (230, 136), (246, 120)], seed=seed + 6),
             spline([(229, 104), (212, 84), (206, 66)], seed=seed + 7)]
    eye = (214, 252)
    eye_s = [spline([(eye[0] - 11, eye[1]), (eye[0] - 3, eye[1] - 6), (eye[0] + 6, eye[1] - 5), (eye[0] + 11, eye[1] + 1)], step=2, seed=seed + 8),
             spline([(eye[0] - 11, eye[1]), (eye[0] - 2, eye[1] + 5), (eye[0] + 7, eye[1] + 4), (eye[0] + 11, eye[1] + 1)], step=2, seed=seed + 9),
             ellipse(eye[0] + 1, eye[1], 3.2, 3.2, seed=seed + 10)]
    nose = ellipse(288, 287, 5, 4, seed=seed + 11)
    mouth = spline([(272, 306), (262, 300), (252, 302)], step=2, seed=seed + 12)
    return dict(outline=outline, ear=ear, antlers=ant_a + ant_b, eye=eye_s, nose=[nose, mouth]), eye


def polar(cx, cy, r, a):
    return (cx + r * math.cos(a), cy + r * math.sin(a))


SCENES = []


def build():
    # A · Gancho: el reno, verano dorado / invierno azul; no es un filtro, es un espejo escondido en el ojo (0–7.75)
    s = Scene('reno', 0.0, 7.6, read=0.3)
    head, eye = reindeer_head(1)
    s.add('cabeza', head['outline'], 0.0, speed=900)
    s.add('ojo', head['eye'], 0.0, speed=480)
    s.add('astas', head['antlers'], 0.0, speed=1300)
    s.add('brillo', ellipse(eye[0], eye[1], 17, 13, seed=5), word_time('ojos'), color=RED, width=2.4, speed=480)
    s.add('sol', sun(58, 412, 11, 6, rays=6), word_time('dorados'), speed=600)
    s.text('lbl-dorado', 'dorado', 86, 419, 15, word_time('verano'), speed=420)
    s.add('copo', flake(208, 412, 12, 7), word_time('azules'), speed=420)
    s.text('lbl-azul', 'azul', 230, 419, 15, word_time('invierno.'), speed=420)
    s.add('oreja', [head['ear']] + head['nose'], word_time('invierno.') + 0.4, speed=700)
    s.text('lbl-filtro', 'filtro', 262, 196, 15, word_time('no', 1), color=GRAY, speed=420)
    s.add('x-filtro', [line((258, 178), (312, 200), 3, 8), line((258, 200), (312, 178), 3, 9)], word_time('filtro:') + 0.25, color=RED, width=2.4, speed=380)
    s.add('flecha-espejo', arrow((222, 268), (246, 344), 10, curve=0.12), word_time('espejo'), color=RED)
    s.text('lbl-espejo', 'espejo', 236, 366, 16, word_time('escondido'), color=RED, speed=420)
    SCENES.append(s)

    # B · Corte del ojo: retina, espejo detrás; la luz entra, rebota y vuelve a cruzar; en verano, dorado y mucha luz afuera (7.75–15.4)
    s = Scene('corte', 7.6, 15.4, read=0.3)
    cx, cy, r = 186, 245, 108
    eo = eye_section(cx, cy, r, 20)
    s.add('globo', eo['body'], 7.6, speed=1700)
    s.add('espejo', eo['mirror'], word_time('detrás'), color=RED, width=3.2, speed=800)
    s.add('retina', eo['retina'], word_time('detrás') + 0.2, color=GRAY, width=2.4, speed=800)
    s.text('lbl-retina', 'retina', 236, 112, 15, word_time('retina'), color=GRAY, speed=540)
    s.text('lbl-espejo2', 'espejo', 236, 398, 16, word_time('retina') + 0.4, color=RED, speed=540)
    hit = polar(cx, cy, eo['mir_r'], 0.0)
    s.add('rayo-in', arrow((16, cy - 6), (hit[0] - 4, cy - 6), 23), word_time('devuelve') - 0.2, speed=700)
    s.add('rayo-out', arrow((hit[0] - 6, cy + 8), (16, cy + 8), 24), word_time('luz', 1), speed=700)
    s.add('luna', moon(44, 84, 15, 25), word_time('noche.') - 0.1, speed=480)
    s.add('guia-retina', line(polar(cx, cy, eo['ret_r'], -0.95), (252, 120), seed=21), word_time('noche.') + 0.2, color=GRAY, width=1.4, speed=500)
    s.add('guia-espejo', line(polar(cx, cy, eo['mir_r'], 0.75), (258, 380), seed=22), word_time('noche.') + 0.3, color=RED, width=1.4, speed=500)
    s.add('sol2', sun(208, 434, 8, 26, rays=6), word_time('verano', 2), speed=600)
    s.text('lbl-dorado2', 'dorado', 232, 440, 15, word_time('dorado'), speed=540)
    rebotes = []
    for k, a in enumerate((-0.5, 0.35, 0.62)):
        p = polar(cx, cy, eo['mir_r'] - 4, a)
        rebotes += arrow(p, (14, cy + 70 * math.sin(a) * 1.3 + (8 if a > 0 else -8)), 27 + k)
    s.add('rebote', rebotes, word_time('rebota'), color=RED, width=2.0, speed=950)
    SCENES.append(s)

    # C · Invierno del Ártico: calendario con meses tachados y un sol que apenas asoma (15.4–19.3)
    s = Scene('artico', 15.4, 19.3, read=0.2)
    s.add('copo3', flake(70, 84, 14, 30), 15.4, speed=600)
    s.text('lbl-artico', 'Ártico', 186, 96, 20, word_time('invierno', 1, 15.0), align='center', speed=560)
    cal, cw, ch = (80, 140), 50, 50               # calendario: 4 x 3 meses
    x1, y1 = cal[0] + 4 * cw, cal[1] + 3 * ch
    s.add('calendario', [poly([cal, (x1, cal[1]), (x1, y1), (cal[0], y1)], True, 31)]
          + [line((cal[0], cal[1] + ch * k), (x1, cal[1] + ch * k), seed=32 + k) for k in (1, 2)]
          + [line((cal[0] + cw * k, cal[1]), (cal[0] + cw * k, y1), seed=34 + k) for k in (1, 2, 3)],
          word_time('Ártico') - 0.1, speed=1900)
    xs = []
    for k, (c, rw) in enumerate(((0, 0), (1, 0), (2, 2), (3, 2))):
        x0, y0 = cal[0] + cw * c + 11, cal[1] + ch * rw + 11
        xs += [line((x0, y0), (x0 + 28, y0 + 28), 2, 40 + k), line((x0 + 28, y0), (x0, y0 + 28), 2, 50 + k)]
    s.add('x-meses', xs, word_time('meses'), color=RED, width=2.4, speed=1000)
    s.add('horizonte', line((30, 400), (330, 400), seed=60), word_time('casi'), speed=1500)
    s.add('sol-bajo', sun(180, 400, 13, 61, half=True), word_time('sin'), color=RED, speed=600)
    SCENES.append(s)

    # D · Zoom al espejo: fibras separadas, la presión las aprieta, quedan juntas; el reflejo pasa de dorado a azul (arrastre real) (19.3–29.6)
    s = Scene('fibras', 19.3, 29.6, read=0.4)
    s.text('lbl-zoom', 'espejo', 186, 64, 15, 19.3, color=RED, align='center', speed=540)
    s.add('caja-a', poly([(40, 120), (160, 120), (160, 252), (40, 252)], True, 70), word_time('científicos'), speed=1000)
    s.add('fibras-a', fibers(50, 150, 132, 22, 6, 71), word_time('científicos') + 0.3, speed=1000)
    s.add('presion', arrow((100, 78), (100, 112), 80) + arrow((100, 298), (100, 260), 81), word_time('presión'), color=RED, width=2.4, speed=480)
    s.text('lbl-presion', 'presión', 112, 92, 15, word_time('presión') + 0.4, color=RED, speed=540)
    s.add('aprieta', arrow((168, 186), (204, 186), 82), word_time('aprieta'), speed=400)
    s.add('caja-b', poly([(214, 148), (322, 148), (322, 224), (214, 224)], True, 83), word_time('aprieta') + 0.2, speed=1000)
    s.add('fibras-b', fibers(222, 314, 156, 12, 6, 84), word_time('fibras', 1), speed=1000)
    s.text('lbl-fibras', 'fibras', 112, 290, 15, word_time('espejo.', 1, 23.0) - 0.2, color=GRAY, speed=540)
    s.text('lbl-juntas', 'juntas', 238, 252, 15, word_time('Las', 1, 24.0), color=GRAY, speed=540)
    s.add('escala', [line((70, 362), (290, 362), seed=90), line((70, 354), (70, 370), 2, 91), line((290, 354), (290, 370), 2, 92)],
          word_time('juntas') - 0.5, speed=800)
    s.text('lbl-esc-dorado', 'dorado', 42, 396, 15, word_time('juntas') - 0.3, speed=540)
    s.text('lbl-esc-azul', 'azul', 262, 396, 15, word_time('juntas') - 0.1, speed=540)
    s.add('reflejo', ellipse(70, 362, 7, 7, seed=93), word_time('reflejo') - 0.15, color=RED, width=2.6, speed=300)
    s.text('lbl-reflejo', 'reflejo', 44, 340, 14, word_time('reflejo'), color=RED, speed=540)
    t0 = word_time('dorado', 1, 27.5) - 0.05      # el marcador ya está completo; recién entonces se arrastra
    s.drag('reflejo', t0, t0 + 0.8, 220, 0, also=('lbl-reflejo',))
    SCENES.append(s)

    # E · Espejo azul: sale menos luz, la retina atrapa más; distingue una silueta en la penumbra; el precio: borroso (29.6–38.3)
    s = Scene('penumbra', 29.6, 38.3, read=0.4)
    cx, cy, r = 176, 160, 80
    eo = eye_section(cx, cy, r, 100)
    s.add('globo5', eo['body'], 29.6, speed=1700)
    s.add('retina5', eo['retina'], 29.7, color=GRAY, width=2.2, speed=900)
    s.add('espejo5', eo['mirror'], word_time('azul', 2), color=RED, width=3.2, speed=800)
    s.text('lbl-azul5', 'azul', 268, 96, 16, word_time('azul', 2) + 0.2, color=RED, speed=540)
    hit = polar(cx, cy, eo['mir_r'], 0.0)
    s.add('rayo-in5', arrow((14, cy - 5), (hit[0] - 4, cy - 5), 102), word_time('deja') - 0.2, speed=750)
    s.add('rayo-poco', arrow((hit[0] - 6, cy + 8), (60, cy + 12), 103), word_time('menos'), color=GRAY, width=1.4, speed=750)
    caught = [ellipse(*polar(cx, cy, eo['ret_r'], a), 3.2, 3.2, seed=104 + k) for k, a in enumerate((-0.6, -0.25, 0.25, 0.6))]
    s.add('atrapa', caught, word_time('atrapa'), color=RED, width=2.6, speed=240)
    s.text('lbl-atrapa', 'atrapa', 40, 272, 15, word_time('atrapa') + 0.3, color=RED, speed=540)
    s.add('horizonte5', line((20, 405), (340, 405), seed=110), word_time('mejor') - 0.1, speed=1600)
    s.add('luna5', moon(312, 318, 13, 111), word_time('mejor') + 0.2, speed=420)
    s.add('pino', pine(236, 405, 78, 112), word_time('penumbra.') - 0.3, speed=700)
    s.add('mira', poly([(62, 372), (196, 364)], seed=113), word_time('penumbra.'), color=GRAY, width=1.2, speed=800)
    s.add('ojito', [ellipse(48, 374, 10, 6, seed=114), ellipse(49, 374, 2.6, 2.6, seed=115)], word_time('penumbra.') - 0.1, speed=300)
    s.text('lbl-penumbra', 'penumbra', 26, 342, 15, word_time('penumbra.') + 0.35, color=GRAY, speed=540)
    s.add('pino-doble', pine(236, 405, 78, 116, dx=4.5, dy=-2.5), word_time('precio:') + 0.3, color=GRAY, width=1.6, speed=700)
    s.text('lbl-borroso', 'borroso', 236, 446, 15, word_time('más', 3) , color=RED, speed=540)
    SCENES.append(s)

    # F · Cierre: dos ojos lado a lado, dorado/verano y azul/noche larga; ¿nítido o en la oscuridad? (38.3–DUR)
    s = Scene('cierre', 38.3, DUR, read=0.9)
    s.add('ojo-a', eye_front(96, 214, 46, 120), 38.3, speed=1100)
    s.text('lbl-dorado6', 'dorado', 96, 280, 17, word_time('Dorado', 1, 38.0), align='center', speed=540)
    s.add('sol6', sun(96, 116, 14, 121, rays=6), word_time('verano,', 1, 38.0) - 0.2, speed=700)
    s.add('ojo-b', eye_front(264, 214, 46, 122), word_time('azul', 3) - 0.3, speed=1100)
    s.text('lbl-azul6', 'azul', 264, 280, 17, word_time('azul', 3) + 0.3, align='center', speed=540)
    s.add('luna6', moon(264, 116, 16, 123), word_time('noche', 1, 38.0), speed=480)
    s.text('lbl-noche6', 'noche larga', 264, 160, 13, word_time('larga.'), color=GRAY, align='center', speed=560)
    s.text('lbl-q6', '?', 180, 236, 34, word_time('¿Vos'), color=RED, align='center')
    s.add('flecha-a', arrow((96, 296), (96, 330), 124), word_time('ver', 1, 43.0), speed=360)
    s.text('lbl-nitido', 'nítido', 96, 366, 18, word_time('nítido') - 0.2, align='center', speed=560)
    s.add('flecha-b', arrow((264, 296), (264, 330), 125), word_time('o', 1, 44.0), speed=360)
    s.text('lbl-oscuro', 'oscuridad', 264, 366, 18, word_time('oscuridad?') - 0.3, align='center', speed=560)
    SCENES.append(s)
    for sc in SCENES:
        sc.schedule()


build()

# ---------------------------------------------------------------- subtítulos
CAPS = [
    'Los renos tienen los ojos dorados', 'en verano y azules en invierno.', 'Y no es un filtro:', 'cambia un espejo', 'escondido en el ojo.',
    'Está detrás de la retina', 'y devuelve la luz para ver de noche.', 'En verano es dorado', 'y rebota mucha luz hacia afuera.',
    'Pero en el invierno del Ártico', 'hay meses casi sin sol.', 'Los científicos creen', 'que la presión del ojo',
    'aprieta las fibras del espejo.', 'Las fibras quedan más juntas', 'y el reflejo cambia', 'de dorado a azul.',
    'El azul deja escapar menos luz:', 'el ojo atrapa más', 'y ve mejor en la penumbra.', 'El precio:', 've todo un poco más borroso.',
    'Dorado para el verano,', 'azul para la noche larga.', '¿Vos qué elegirías:', 'ver nítido o ver en la oscuridad?',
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
        c['end'] = caps[k + 1]['start'] if k + 1 < len(caps) else 46.8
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
