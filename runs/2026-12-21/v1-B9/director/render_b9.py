#!/usr/bin/env python3
"""Renderer local B9 (pizarra blanca, 9:16 nativo) para v1 2026-12-21 "Por qué antes se quemaba un foquito y se apagaba todo el arbolito".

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

    def erase(self, name, gids, t0, t1):
        self.erases.append(dict(name=name, gids=list(gids), t0=t0, t1=t1))

    def erased(self, k, t):
        """True si el trazo k ya fue borrado en t (los trazos de un borrado se van uno tras otro dentro del intervalo)."""
        it = self.items[k]
        for e in self.erases:
            if it['gid'] in e['gids']:
                ks = [j for j, x in enumerate(self.items) if x['gid'] in e['gids']]
                if t >= e['t0'] + (e['t1'] - e['t0']) * (ks.index(k) + 1) / len(ks):
                    return True
        return False

    def schedule(self):
        """Cola serial de una lapicera. Si no entra antes del corte, acelera la mano de toda la
        escena en forma pareja (mismo ritmo relativo), sin bajar de 0.55x."""
        factor = 1.0
        while True:
            self.why = ''
            last = self._place(factor)
            if last <= self.end - self.read:
                break
            factor -= 0.03
            if factor < 0.8:
                print(getattr(self, 'why', ''), file=sys.stderr)
                self.dump()
                raise SystemExit(f'Escena {self.id}: no deja {self.read}s de lectura ni a 1.25x (termina {last:.2f}, corte {self.end}); simplificar')
        self.factor = factor
        print(f'{self.id}: lapicera {self.start:.2f}-{last:.2f} (corte {self.end}) ritmo x{1 / factor:.2f}', file=sys.stderr)
        if '-v' in sys.argv:
            self.dump()

    def _place(self, f):
        t = self.start - 0.12           # el primer trazo ya se ve en el cuadro del corte
        blocked = [(d['t0'] - 0.25, d['t1'] + 0.35) for d in self.drags] + [(e['t0'] - 0.05, e['t1'] + 0.08) for e in self.erases]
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
        for e in self.erases:             # solo se borra lo que ya está dibujado
            for it in self.items:
                if it['gid'] in e['gids'] and it['t1'] > e['t0']:
                    self.why = f"borrado {e['name']} empieza antes de terminar {it['gid']} ({it['t1']:.2f} > {e['t0']:.2f})"
                    return 1e9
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


SCENES = []


def bulb_parts(x, y, s=1.0, seed=0, broken=False):
    """Foquito de la tira en serie, apoyado sobre el cable (altura y).
    Devuelve (camino, vidrio): camino = poste izq. -> filamento (resorte) -> poste der., que es por donde pasa la corriente.
    Si broken: el camino viene en 3 partes (izq, medio, der) para poder cortar el filamento."""
    px = 5 * s
    top = y - 24 * s
    n = 12
    coil = [(x - px + 2 * px * i / n, top - 2.6 * s * abs(math.sin(i * math.pi / 3))) for i in range(n + 1)]
    left = [(x - px, y), (x - px, top)] + coil[:5]
    mid = coil[4:9]
    right = coil[8:] + [(x + px, top), (x + px, y)]
    glass = ellipse(x, top - 2 * s, 14 * s, 17 * s, a0=math.pi / 2 + 0.55, sweep=2 * math.pi - 1.1, seed=seed)
    if broken:
        return [wobble(left, 0.2, seed), wobble(mid, 0.2, seed + 1), wobble(right, 0.2, seed + 2)], glass
    return wobble(left + mid[1:] + right[1:], 0.2, seed), glass


def rays(x, y, s=1.0, seed=0, n=3):
    """Rayitos de luz alrededor del vidrio del foco."""
    cy = y - 26 * s
    angs = [-math.pi / 2 + k for k in ((-0.9, 0, 0.9) if n == 3 else (-1.2, -0.6, 0, 0.6, 1.2))]
    return [line((x + 21 * s * math.cos(a), cy + 22 * s * math.sin(a)), (x + 27 * s * math.cos(a), cy + 28 * s * math.sin(a)), 2, seed + k)
            for k, a in enumerate(angs)]


def row_circuit(xs, y, x0, x1, s=1.0, seed=0, break_at=None, split_at=None):
    """Tira en serie dibujada como UN camino continuo: cable -> poste -> filamento -> poste -> cable ...
    break_at=i: el foco i trae el filamento en 3 partes (antes/medio/después).
    split_at=i: el foco i (con sus tramitos de cable ±12) queda como pieza aparte (para sacarlo)."""
    pieces, cur, glasses = [], [(x0, y)], []
    for i, x in enumerate(xs):
        path, glass = bulb_parts(x, y, s, seed + 10 * i, broken=(i == break_at))
        glasses.append(glass)
        if i == split_at:
            cur.append((x - 12 * s, y))
            pieces.append(('a', cur))
            pieces.append(('bulb', [(x - 12 * s, y)] + path + [(x + 12 * s, y)]))
            cur = [(x + 12 * s, y)]
        elif i == break_at:
            cur += path[0]
            pieces.append(('a', cur))
            pieces.append(('mid', path[1]))
            cur = list(path[2])
        else:
            cur += path
    cur.append((x1, y))
    pieces.append(('b', cur))
    out = []
    for name, pts in pieces:
        dense = []
        for a, b in zip(pts, pts[1:]):
            d = math.hypot(b[0] - a[0], b[1] - a[1])
            k = max(1, int(d / 4))
            dense += [(a[0] + (b[0] - a[0]) * j / k, a[1] + (b[1] - a[1]) * j / k) for j in range(k)]
        dense.append(pts[-1])
        out.append((name, wobble(dense, 0.3, seed + len(out))))
    return out, glasses


def coil_h(x0, x1, y, r, turns, seed=0):
    """Resorte horizontal (alambre enrollado) de x0 a x1."""
    n = turns * 16
    pts = []
    for i in range(n + 1):
        u = i / n
        a = 2 * math.pi * turns * u
        pts.append((x0 + (x1 - x0) * u + 0.35 * r * math.sin(a), y - r * math.cos(a) * 0.9))
    return wobble(pts, 0.15, seed)


def build():
    XS5 = [50, 115, 180, 245, 310]

    # A · Gancho: se quema uno y se apaga toda la tira (0–6.5)
    s = Scene('tira', 0.0, 6.5, read=0.4)
    pieces, glasses = row_circuit(XS5, 300, 14, 346, 1.4, 1)
    s.add('tira', [p for _, p in pieces], 0.0, speed=800)
    s.add('vidrios', glasses, 0.0, speed=1000)
    s.add('rayos', [r for k, x in enumerate(XS5) for r in rays(x, 300, 1.4, 20 + 5 * k)], 0.0, color=RED, width=2.0, speed=400)
    s.add('x1', [line((164, 248), (196, 280), seed=40), line((196, 248), (164, 280), seed=41)], word_time('foquito'), color=RED, width=2.8, speed=320)
    s.erase('apagado', ['rayos'], word_time('apagaba'), word_time('apagaba') + 0.45)
    s.text('q1', '?', 166, 180, 34, word_time('¿Por'), color=GRAY)
    SCENES.append(s)

    # B · En serie: un solo camino por cada foco; si un filamento se corta, se apagan todos (6.5–17.95)
    s = Scene('serie', 6.5, 17.95, read=0.3)
    XS4 = [95, 160, 225, 290]
    s.add('enchufe', [poly([(22, 188), (42, 188), (42, 212), (22, 212)], True, 50),
                      line((22, 195), (10, 195), 2, 51), line((22, 205), (10, 205), 2, 52)], 6.5, speed=500)
    pieces, glasses = row_circuit(XS4, 200, 42, 338, 1.3, 60, break_at=1)
    for name, p in pieces:
        s.add('fila-' + name, p, 6.6, speed=620)
    s.add('vidrios', glasses, 6.6, speed=900)
    s.text('lbl-serie', 'en serie', 180, 108, 17, word_time('serie.'), align='center', speed=420)
    # la flecha de la corriente recorre el mismo camino, por adentro de cada foco
    curA = [p for name, p in pieces if name == 'a'][0]
    curB = [pieces[1][1], pieces[2][1]]
    s.add('cur-a', curA, word_time('corriente', 1), color=RED, width=2.3, speed=520)
    s.add('cur-b', curB + [arrow((318, 200), (338, 200), 70)[1]], word_time('corriente', 1), color=RED, width=2.3, speed=520)
    s.add('rayos', [r for k, x in enumerate(XS4) for r in rays(x, 200, 1.3, 80 + 5 * k)], word_time('pasaba'), color=RED, width=2.0, speed=520)
    # zoom a un foco: el filamento es un resorte
    gx, gy = 180, 345
    s.add('zoom', [line((150, 186), (132, 282), seed=90), line((170, 186), (228, 282), seed=91)], word_time('cada', 1), color=GRAY, width=1.3, speed=1200)
    s.add('foco-grande', [ellipse(gx, gy - 30, 56, 62, a0=math.pi / 2 + 0.5, sweep=2 * math.pi - 1.0, seed=92),
                          poly([(gx - 28, gy + 24), (gx + 28, gy + 24), (gx + 24, gy + 70), (gx - 24, gy + 70)], True, 93)],
          word_time('cada', 1), speed=1100)
    left_post = [(gx - 18, gy + 50), (gx - 18, gy - 40)]
    right_post = [(gx + 18, gy - 40), (gx + 18, gy + 50)]
    big = coil_h(gx - 18, gx + 18, gy - 40, 8, 5, 94)
    n3 = len(big) // 3
    s.add('fil-izq', line(*left_post, seed=95) + big[:n3 + 1], word_time('foco.', 1), speed=700)
    s.add('fil-medio', big[n3:2 * n3 + 1], word_time('foco.', 1), speed=700)
    s.add('fil-der', big[2 * n3:] + line(*right_post, seed=96), word_time('foco.', 1), speed=700)
    s.erase('corte', ['fil-medio', 'fila-mid'], word_time('cortaba,'), word_time('cortaba,') + 0.3)
    s.add('chispa', [line((gx - 4 + 9 * math.cos(a), gy - 40 + 9 * math.sin(a)), (gx - 4 + 16 * math.cos(a), gy - 40 + 16 * math.sin(a)), 2, 97 + k)
                     for k, a in enumerate((-2.4, -1.6, -0.8))], word_time('cortaba,') + 0.35, color=RED, width=2.0, speed=400)
    s.erase('abre', ['cur-b'], word_time('abría'), word_time('abría') + 0.3)
    s.add('xgap', [line((151, 158), (169, 176), seed=98), line((169, 158), (151, 176), seed=99)], word_time('abría') + 0.3, color=RED, width=2.8, speed=320)
    s.erase('apagado', ['rayos'], word_time('todos.'), word_time('todos.') + 0.4)
    SCENES.append(s)

    # C · El puente: alambrecito con capa aislante debajo del filamento; el calor la derrite (17.95–29.7)
    s = Scene('puente', 17.95, 29.7, read=0.3)
    gx, gy = 180, 215          # centro del vidrio
    s.add('vidrio', ellipse(gx, gy, 84, 92, a0=math.pi / 2 + 0.42, sweep=2 * math.pi - 0.84, seed=110), 17.95, speed=1100)
    s.add('base', [poly([(gx - 36, gy + 84), (gx + 36, gy + 84), (gx + 32, gy + 150), (gx - 32, gy + 150)], True, 111),
                   curve((gx - 34, gy + 106), (gx + 34, gy + 100), 0.02, 112), curve((gx - 33, gy + 126), (gx + 33, gy + 120), 0.02, 113)],
          17.95, speed=1100)
    fy, sy = gy - 40, gy + 22                  # altura del filamento y del alambrecito
    big = coil_h(gx - 26, gx + 26, fy, 10, 6, 114)
    n3 = len(big) // 3
    s.add('fil-izq', line((gx - 26, gy + 96), (gx - 26, fy), seed=115) + big[:n3 + 1], word_time('solución:'), speed=760)
    s.add('fil-medio', big[n3:2 * n3 + 1], word_time('solución:'), speed=760)
    s.add('fil-der', big[2 * n3:] + line((gx + 26, fy), (gx + 26, gy + 96), seed=116), word_time('solución:'), speed=760)
    s.add('shunt', coil_h(gx - 26, gx + 26, sy, 6, 7, 117), word_time('alambrecito'), width=2.0, speed=520)
    s.add('flecha-alambre', arrow((300, 330), (gx + 32, sy + 6), 118, curve=-0.2), word_time('alambrecito') + 0.2, width=1.6, speed=700)
    s.text('lbl-alambre', 'alambrecito', 290, 350, 12, word_time('alambrecito') + 0.3, align='center', speed=480)
    s.text('lbl-filamento', 'filamento', 180, 96, 14, word_time('filamento,', 2), align='center', speed=480)
    sleeve = [poly([(gx - 30, sy - 11), (gx + 30, sy - 11)], seed=120), arc(gx + 30, sy, 11, -math.pi / 2, math.pi / 2, 121),
              poly([(gx + 30, sy + 11), (gx - 30, sy + 11)], seed=122), arc(gx - 30, sy, 11, math.pi / 2, 3 * math.pi / 2, 123)]
    s.add('capa', sleeve, word_time('cubierto'), color=GRAY, width=2.0, speed=560)
    s.add('flecha-capa', arrow((56, 330), (gx - 40, sy + 8), 124, curve=0.2), word_time('capa', 1), color=GRAY, width=1.4, speed=700)
    s.text('lbl-capa', 'capa aislante', 76, 352, 12, word_time('capa', 1) + 0.1, color=GRAY, align='center', speed=520)
    # el filamento se quema: se corta, calor, se derrite la capa, el alambre hace de puente
    s.erase('quema', ['fil-medio'], word_time('quema,'), word_time('quema,') + 0.25)
    s.add('calor', [wobble([(gx - 8 + 6 * k + 2.2 * math.sin(j * 1.3), fy + 10 + j * 2.2) for j in range(8)], 0.1, 130 + k) for k in range(3)],
          word_time('calor'), color=RED, width=2.0, speed=300)
    s.erase('derrite', ['capa', 'flecha-capa', 'lbl-capa'], word_time('capa', 2), word_time('capa', 2) + 0.5)
    bridge = [(gx - 34, gy + 92), (gx - 34, sy), (gx + 34, sy), (gx + 34, gy + 92)]
    s.add('puente', [poly(bridge, seed=132), arrow(bridge[2], bridge[3], 133)[1]],
          word_time('alambre', 1), color=RED, width=2.4, speed=520)
    s.text('lbl-puente', 'puente', 76, 352, 16, word_time('hace'), color=RED, align='center', speed=560)
    SCENES.append(s)

    # D · La corriente cruza el puente y el resto sigue prendido; el LED falla en corto (29.7–38.3)
    s = Scene('fila', 29.7, 38.3, read=0.4)
    pieces, glasses = row_circuit(XS5, 200, 14, 346, 1.4, 140, break_at=2)
    s.add('fila', [p for name, p in pieces if name != 'mid'], 29.7, speed=1000)
    s.add('vidrios', glasses, 29.7, speed=1200)
    s.add('puente', line((173, 181), (187, 181), 3, 150) + [(187, 181)], 29.7, color=RED, width=2.6, speed=300)
    s.add('cur', arrow((18, 228), (342, 228), 151), word_time('cruza'), color=RED, width=2.3, speed=640)
    s.add('rayos', [r for k, x in enumerate(XS5) if k != 2 for r in rays(x, 200, 1.4, 160 + 5 * k)], word_time('resto'), color=RED, width=2.0, speed=600)
    ly = 352
    s.add('led', [line((24, ly), (166, ly), seed=170), poly([(166, ly - 20), (166, ly + 20), (200, ly)], True, 171),
                  line((200, ly - 20), (200, ly + 20), 3, 172), line((200, ly), (336, ly), seed=173)], word_time('Y', after=32.0), speed=1200)
    luz = arrow((190, ly - 26), (204, ly - 42), 174) + arrow((202, ly - 22), (216, ly - 38), 175)
    s.add('luz', luz, word_time('Y', after=32.0), width=1.6, speed=900)
    s.text('lbl-led', 'LED', 110, ly - 16, 14, word_time('LED,') + 0.2, align='center')
    s.erase('falla', ['luz'], word_time('fallan,') + 0.45, word_time('fallan,') + 0.75)
    s.add('corto', line((150, ly), (216, ly), 8, 176), word_time('cortocircuito:'), color=RED, width=3.0, speed=260)
    s.text('lbl-corto', 'corto', 262, ly - 16, 14, word_time('cortocircuito:') + 0.3, color=RED, align='center', speed=420)
    s.add('cur-led', arrow((24, ly + 32), (336, ly + 32), 177), word_time('corriente', 3), color=RED, width=2.3, speed=600)
    s.text('lbl-largo', 'de largo', 180, ly + 66, 14, word_time('sigue', 2), color=RED, align='center', speed=560)
    SCENES.append(s)

    # E · Cierre: sacás un foquito (arrastre real) y se apagan todos; ¿foco por foco? (38.3–DUR)
    s = Scene('cierre', 38.3, DUR, read=1.0)
    pieces, glasses = row_circuit(XS5, 250, 14, 346, 1.4, 200, split_at=2)
    s.add('fila', [p for name, p in pieces if name != 'bulb'], 38.3, speed=1700)
    s.add('foco3', [p for name, p in pieces if name == 'bulb'] + [glasses[2]], 38.3, speed=1700)
    s.add('vidrios', [g for k, g in enumerate(glasses) if k != 2], 38.3, speed=1700)
    s.add('rayos3', rays(180, 250, 1.4, 230), 38.3, color=RED, width=2.0, speed=600)
    s.add('rayos', [r for k, x in enumerate(XS5) if k != 2 for r in rays(x, 250, 1.4, 210 + 5 * k)], 38.3, color=RED, width=2.0, speed=600)
    t0 = word_time('sacás') + 0.1
    s.drag('foco3', t0, t0 + 0.75, 0, -125, also=('rayos3',))
    s.erase('apagado', ['rayos', 'rayos3'], word_time('apagan'), word_time('apagan') + 0.4)
    s.add('hueco', ellipse(180, 252, 24, 14, seed=240), word_time('apagan') + 0.45, color=RED, width=2.2, speed=320)
    s.text('q2', '¿foco por foco?', 180, 370, 22, word_time('¿Te'), align='center', speed=460)
    SCENES.append(s)
    for sc in SCENES:
        sc.schedule()


build()

# ---------------------------------------------------------------- subtítulos
CAPS = [
    'Antes, si se quemaba',
    'un solo foquito del arbolito,',
    'se apagaba toda la tira.',
    '¿Por qué ahora no?',
    'Las tiras viejas',
    'estaban conectadas en serie.',
    'La corriente tenía un solo camino,',
    'que pasaba por cada foco.',
    'Si un filamento se cortaba,',
    'el camino se abría',
    'y se apagaban todos.',
    'La solución:',
    'un alambrecito en cada foco,',
    'debajo del filamento,',
    'cubierto con una capa aislante.',
    'Cuando el filamento se quema,',
    'el calor derrite esa capa',
    'y el alambre hace de puente.',
    'La corriente lo cruza',
    'y el resto sigue prendido.',
    'Y los LED, cuando fallan,',
    'suelen quedar en cortocircuito:',
    'la corriente sigue de largo.',
    'Eso sí: en muchas tiras,',
    'si sacás un foquito,',
    'se apagan todos igual.',
    '¿Te tocó revisar',
    'foco por foco?',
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
        c['end'] = caps[k + 1]['start'] if k + 1 < len(caps) else 46.4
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
    for k, it in enumerate(scene.items):
        if t < it['t0'] or scene.erased(k, t):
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
    return {'strokes': out, 'drags': [dict(scene=sc.id, **d) for sc in SCENES for d in sc.drags],
            'erases': [dict(scene=sc.id, **e) for sc in SCENES for e in sc.erases]}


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
