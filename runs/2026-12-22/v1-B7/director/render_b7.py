#!/usr/bin/env python3
"""Renderer local del proyecto para la muestra B7 (pixel theater, 9:16 nativo).

Lienzo lógico 180x320, ampliado 6x con vecino más cercano a 1080x1920, 24 fps.
Los actores se dibujan en una capa 90x160 ampliada 2x (como la referencia vertical
aprobada); la escenografía y la letra viven en la grilla de 1 px.
Usa las primitivas B7 de la skill copiadas en ./lib (sin modificar la skill).
Una sola lista de eventos (EVENTS) alimenta imagen y sonido.

Uso:
  python3 render_b7.py still T out.png
  python3 render_b7.py sheet out.png
  python3 render_b7.py video out.mp4
"""
import json
import math
import random
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
RUN = HERE.parent
sys.path.insert(0, str(HERE / 'lib'))
from b7_pixel_primitives import (GLYPHS, INK, CREAM, TEAL, WHITE, draw_label, text_size,  # noqa: E402
                                 draw_caption, make_pose, draw_actor, upscale)
from b7_pure_pixel_kit import px_line, px_circle, hex_rgb, bayer_gradient  # noqa: E402
from b7_reflective_ending import EndingPlan, key_samples  # noqa: E402

FPS = 24
W, H, SCALE = 180, 320, 6
DUR = 51.0
NFRAMES = int(DUR * FPS)
FLOOR = 206            # suelo lógico
AFLOOR = FLOOR / 2     # suelo en la capa de actores (2x)
BAND = (0, 220, 179, 242)
CAP_Y = 226
CAP_MARGIN = 32        # ancho máximo 116/180 = 64.4 % (tope 65 %)

# ---------------------------------------------------------------- tipografía
# Mapa de glifos explícito del proyecto: el alfabeto aprobado de 7 filas, sin
# cambiar tamaño ni forma, con 2 filas libres arriba para tildes del español.

def _pad(rows):
    return ['0' * len(rows[0])] * 2 + list(rows)


G = {k: _pad(v) for k, v in GLYPHS.items()}


def _mark(base, top):
    rows = list(G[base])
    rows[0], rows[1] = top
    return rows


for _b, _c in (('A', 'Á'), ('E', 'É'), ('O', 'Ó'), ('U', 'Ú')):
    G[_c] = _mark(_b, ('00010', '00100'))
G['Í'] = _mark('I', ('001', '010'))
G['Ñ'] = _mark('N', ('01101', '10010'))
G['Ü'] = _mark('U', ('01010', '00000'))
G['¿'] = _pad(['00100', '00000', '00100', '01000', '10000', '10001', '01110'])
G['¡'] = _pad(['1', '0', '1', '1', '1', '1', '1'])

# ---------------------------------------------------------------- paleta
WALL, WALL_L, WALL_D = '#2b2740', '#38324f', '#221e33'
FLOORC, FLOOR_L = '#2a2836', '#3a3848'
WOOD, WOOD_D = '#7a5236', '#553823'
BEZEL = '#1b1e26'
NAVY = '#141a28'
GOLD = '#e7b94c'
RED = '#c45a4a'
SNOW = [hex_rgb(c) for c in ('#191c23', '#454a54', '#80858e', '#c3c7cd', '#eceef1')]


def clamp(v, a=0.0, b=1.0):
    return max(a, min(b, v))


def seg(t, a, b):
    return clamp((t - a) / (b - a)) if b > a else float(t >= a)


def ease(u):
    u = clamp(u)
    return u * u * (3 - 2 * u)


def lerp(a, b, u):
    return a + (b - a) * u


def lerp2(p, q, u):
    return (lerp(p[0], q[0], u), lerp(p[1], q[1], u))


# ---------------------------------------------------------------- guion de eventos
# Cada evento: id, t (disparo), sfx (archivo), gain (dB). Imagen y sonido leen esto.
EVENTS = [
    dict(id='tv-power', t=0.60, sfx='kenney-interface/switch_001.ogg', gain=-6),
    dict(id='snow-on', t=0.62, sfx='STATIC', gain=-20, dur=3.8),
    dict(id='star-rise', t=2.60, sfx='kenney-interface/glass_002.ogg', gain=-12),
    dict(id='knob-1', t=5.20, sfx='kenney-interface/click_001.ogg', gain=-6),
    dict(id='knob-2', t=5.70, sfx='kenney-interface/click_001.ogg', gain=-6),
    dict(id='knob-3', t=6.20, sfx='kenney-interface/click_001.ogg', gain=-6),
    dict(id='rain', t=6.95, sfx='STATIC', gain=-17, dur=1.6),
    dict(id='src-blender', t=10.00, sfx='kenney-interface/glitch_002.ogg', gain=-10),
    dict(id='src-cloud', t=11.60, sfx='kenney-interface/glitch_002.ogg', gain=-11),
    dict(id='src-tv', t=12.70, sfx='kenney-interface/glitch_002.ogg', gain=-10),
    dict(id='far-dot-arrive', t=16.90, sfx='kenney-interface/glass_002.ogg', gain=-9),
    dict(id='big-bang', t=17.40, sfx='kenney-interface/maximize_006.ogg', gain=-7),
    dict(id='cmb-forms', t=20.10, sfx='kenney-interface/glass_004.ogg', gain=-14),
    dict(id='horn-signal', t=25.70, sfx='STATIC', gain=-24, dur=1.4),
    dict(id='rx-knob-1', t=27.90, sfx='kenney-interface/click_001.ogg', gain=-7),
    dict(id='rx-knob-2', t=28.60, sfx='kenney-interface/click_001.ogg', gain=-7),
    dict(id='rx-knob-3', t=29.30, sfx='kenney-interface/click_001.ogg', gain=-7),
    dict(id='rx-hiss', t=27.40, sfx='STATIC', gain=-26, dur=3.0),
    dict(id='broom-push', t=30.90, sfx='kenney-interface/scratch_004.ogg', gain=-8),
    dict(id='pigeon-1', t=31.20, sfx='artisticdude-swishes/swish-2.wav', gain=-9),
    dict(id='pigeon-2', t=31.45, sfx='artisticdude-swishes/swish-3.wav', gain=-10),
    dict(id='rx-still', t=32.45, sfx='STATIC', gain=-24, dur=1.9),
    dict(id='echo-arrive', t=35.90, sfx='kenney-interface/glass_004.ogg', gain=-9),
    dict(id='jump-land', t=36.60, sfx='kenney-impact/footstep_concrete_001.ogg', gain=-8),
    dict(id='medal-catch', t=37.70, sfx='kenney-jingles/jingles_NES03.ogg', gain=-13),
    dict(id='home-snow', t=38.50, sfx='STATIC', gain=-25, dur=11.0),
    dict(id='dot-glow', t=41.50, sfx='kenney-interface/glass_002.ogg', gain=-12),
    dict(id='mini-bang', t=42.44, sfx='kenney-interface/maximize_006.ogg', gain=-12),
]
EV = {e['id']: e['t'] for e in EVENTS}

WALK_T, WALK_L = 0.30, 8.5
A_X0, B_X0, A_T0, B_T0 = -8.75, -24.75, 22.80, 22.95
for _n in range(1, 7):
    EVENTS.append(dict(id=f'step-a{_n}', t=round(A_T0 + _n * WALK_T, 3),
                       sfx=f'kenney-impact/footstep_concrete_00{_n % 2}.ogg', gain=-17))
    EVENTS.append(dict(id=f'step-b{_n}', t=round(B_T0 + _n * WALK_T, 3),
                       sfx=f'kenney-impact/footstep_concrete_00{(_n + 1) % 2}.ogg', gain=-19))
for _n in range(1, 3):
    EVENTS.append(dict(id=f'home-step{_n}', t=round(38.6 + _n * WALK_T, 3),
                       sfx=f'kenney-impact/footstep_concrete_00{_n % 2}.ogg', gain=-19))

SHOTS = [  # id, inicio, fin
    ('tv-on', 0.0, 4.4), ('dial', 4.4, 8.6), ('sources', 8.6, 13.5), ('far', 13.5, 17.2),
    ('cmb', 17.2, 22.6), ('scientists', 22.6, 27.3), ('receiver', 27.3, 30.4),
    ('pigeons', 30.4, 32.4), ('still-noise', 32.4, 34.4), ('nobel', 34.4, 38.5),
    ('return', 38.5, 43.8), ('question', 43.8, 46.0), ('ending', 46.0, 51.0),
]

# ---------------------------------------------------------------- subtítulos
CAPTION_GROUPS = [
    'La nieve de la tele', 'vieja tenía', 'un pedacito', 'del Big Bang.',
    'Cuando la tele', 'no sintonizaba', 'ningún canal,', 'aparecía', 'esa lluvia gris.',
    'Casi toda venía', 'de aparatos', 'eléctricos,', 'de la atmósfera', 'y de la propia', 'tele.',
    'Pero una', 'pequeña parte', 'llegaba de', 'mucho más lejos.',
    'Era el fondo', 'cósmico', 'de microondas:', 'la luz que dejó', 'el universo', 'recién nacido.',
    'En los años', 'sesenta,', 'dos científicos', 'la encontraron', 'sin buscarla.',
    'Su antena captaba', 'un ruido', 'que no podían', 'eliminar.',
    'Hasta sacaron', 'a unas palomas.', 'El ruido', 'seguía ahí.',
    'Era el eco', 'del Big Bang,', 'y les valió', 'un Premio Nobel.',
    'Así que,', 'cada vez que', 'mirabas la nieve', 'de la tele,', 'veías un poquito',
    'del comienzo', 'de todo.', '¿Llegaste a ver', 'esa lluvia', 'en tu casa?',
]


def build_captions():
    words = json.loads((RUN / 'audio/words.json').read_text())['words']
    caps, i = [], 0
    for text in CAPTION_GROUPS:
        n = len(text.split())
        chunk = words[i:i + n]
        if ' '.join(w['word'] for w in chunk) != text:
            raise SystemExit(f'Subtítulo no coincide con la voz: {text!r} vs {[w["word"] for w in chunk]}')
        start = max(chunk[0]['start'], chunk[0]['end'] - 0.45)
        caps.append(dict(text=text, start=round(start, 3), last_end=chunk[-1]['end']))
        i += n
    if i != len(words):
        raise SystemExit('Faltan palabras en los subtítulos')
    for k, c in enumerate(caps):
        c['end'] = caps[k + 1]['start'] if k + 1 < len(caps) else 46.0
        c['id'] = f'c{k + 1:02d}'
    return caps


CAPTIONS = build_captions()

# ---------------------------------------------------------------- dibujo básico


def rect(d, box, fill, outline=None):
    d.rectangle(box, fill=fill, outline=outline)


def snow(img, box, frame, seed=0, rain=0.0, bright=1.0):
    x0, y0, x1, y1 = box
    px = img.load()
    rng = random.Random(frame * 7919 + seed)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            v = rng.random() * bright
            if rain:
                if (y - frame * 4 + (x * 37) % 11) % 9 < 3:
                    v = min(0.99, v + 0.45 * rain)
            px[x, y] = SNOW[min(4, int(v * v * 5.2))]


def sparkle(img, x, y, r, col=TEAL):
    x, y = round(x), round(y)
    px_line(img, x - r, y, x + r, y, col)
    px_line(img, x, y - r, x, y + r, col)
    if r >= 3:
        for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            px_line(img, x + dx, y + dy, x + dx * (r // 2), y + dy * (r // 2), col)
    img.putpixel((x, y), hex_rgb(WHITE))


def zoom2(stage, cx, cy):
    cw, ch = W // 2, H // 2
    x0 = int(clamp(round(cx - cw / 2), 0, W - cw))
    y0 = int(clamp(round(cy - ch / 2), 0, H - ch))
    return stage.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.Resampling.NEAREST), (x0, y0)


# ---------------------------------------------------------------- actores (capa 2x)


class Cast:
    def __init__(self):
        self.layer = Image.new('RGBA', (W // 2, H // 2), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.layer)

    def actor(self, hip, look=1, hands=None, feet=None, lean=0.0, expr='neutral', blink=False,
              acc='beanie', knees=None):
        if feet is None:
            feet = {'left': (hip[0] - 2, AFLOOR), 'right': (hip[0] + 2, AFLOOR)}
        p = make_pose(hip, mode='idle', look=look, lean=lean, feet=feet, hand_offsets=hands,
                      knee_bends=knees)
        draw_actor(self.layer, p, look=look, expression=expr, blink=blink)
        for side in ('left', 'right'):   # punta del pie hacia donde mira (perfil legible)
            fx, fy = round(p[side + '_foot'][0]), round(p[side + '_foot'][1])
            self.d.point((fx + 3 * look, fy), fill=WHITE if side == 'left' else '#c7cbd1')
        hx, hy = round(p['head'][0]), round(p['head'][1])
        d = self.d
        if acc == 'beanie':      # gorro de lana turquesa con pompón
            d.rectangle((hx - 4, hy - 5, hx + 4, hy - 4), fill=TEAL)
            d.line((hx - 4, hy - 3, hx + 4, hy - 3), fill='#4f9c98')
            d.point((hx, hy - 6), fill=CREAM)
        elif acc == 'glasses':   # científica A: anteojos
            for ex in (-2, 2):
                d.rectangle((hx + ex - 1 + look, hy - 1, hx + ex + 1 + look, hy + 1), outline=INK)
            d.line((hx - 4, hy - 4, hx + 3, hy - 4), fill='#6b5a4a')
        elif acc == 'bowtie':    # científico B: moño rojo y pelo
            sx, sy = round(p['shoulder'][0]), round(p['shoulder'][1])
            d.point((sx - 1, sy), fill=RED)
            d.point((sx + 1, sy), fill=RED)
            d.point((sx, sy), fill='#8e3b30')
            d.line((hx - 3, hy - 5, hx + 3, hy - 5), fill=INK)
        return p

    def paste(self, stage):
        big = upscale(self.layer, 2)
        out = stage.convert('RGBA')
        out.alpha_composite(big)
        return out.convert('RGB')


def reach(hip, look, target_logical, lean=0.0):
    """Offsets de mano (locales al hombro) que tocan un punto del escenario; nunca estira."""
    sx = hip[0] + 12 * math.sin(lean)
    sy = hip[1] - 12 * math.cos(lean)
    tx, ty = target_logical[0] / 2, target_logical[1] / 2
    off = ((tx - sx) * look, ty - sy)
    if math.hypot(*off) >= 14.5:
        raise ValueError(f'Contacto inalcanzable {target_logical} desde cadera {hip}')
    return off


def point_to(hip, look, target_logical, length=13.4):
    """Señalar (sin contacto): brazo extendido hacia el objetivo, largo fijo."""
    sx, sy = hip[0], hip[1] - 12
    dx, dy = (target_logical[0] / 2 - sx) * look, target_logical[1] / 2 - sy
    n = math.hypot(dx, dy)
    return (dx / n * length, dy / n * length)


def blend_hand(a, b, u):
    return (lerp(a[0], b[0], u), lerp(a[1], b[1], u))


IDLE_L, IDLE_R = (-2, 14.4), (2, 14.4)
HIP_Y = AFLOOR - 16.8


def walk_state(x0, t, steps, look=1):
    """Caminata de perfil: pie de apoyo fijo en el mundo, pie libre en arco."""
    u = clamp(t / WALK_T, 0, steps)
    k = min(int(math.floor(u)), steps - 1)
    f = u - k
    p = lambda n: x0 + look * n * WALK_L
    sw = lerp(p(k - 1), p(k + 1), ease(f))
    lift = math.sin(math.pi * f) * 3.0 if u < steps else 0.0
    if k % 2 == 0:
        feet = {'left': (sw, AFLOOR - lift), 'right': (p(k), AFLOOR)}
    else:
        feet = {'right': (sw, AFLOOR - lift), 'left': (p(k), AFLOOR)}
    hipx = x0 + look * (u - 0.5) * WALK_L
    hipy = AFLOOR - 16.0 + 0.6 * abs(math.sin(math.pi * f))
    s = math.sin(math.pi * u) * (1 if u < steps else 0)
    hands = {'left': (s * 3, 14.1), 'right': (-s * 3, 14.1)}
    knees = {'left': -look, 'right': -look}
    return (hipx, hipy), feet, hands, knees


# ---------------------------------------------------------------- sala (planos 1, 2, 3, 11, 12, 13)
TV = dict(x0=24, y0=126, x1=80, y1=172)
SCREEN = (30, 133, 64, 165)
KNOB = (72, 141)
BUTTON = (72, 157)
CAB = (20, 172, 86, FLOOR)
HOME_HIP = (46.0, HIP_Y)       # cadera del actor de casa (capa 2x) = x lógico 92
HOME_FEET = {'left': (44.0, AFLOOR), 'right': (48.0, AFLOOR)}

_cache = {}


def room_bg(night_window=True, kitchen=False):
    key = ('room', night_window, kitchen)
    if key in _cache:
        return _cache[key].copy()
    img = Image.new('RGB', (W, H), WALL)
    px = img.load()
    rng = random.Random(4)
    for y in range(0, FLOOR):
        for x in range(W):
            r = rng.random()
            if r < 0.035:
                px[x, y] = hex_rgb(WALL_L)
            elif r < 0.06:
                px[x, y] = hex_rgb(WALL_D)
    d = ImageDraw.Draw(img)
    # zócalo y piso en baldosas
    rect(d, (0, FLOOR, W - 1, H - 1), FLOORC)
    d.line((0, FLOOR, W - 1, FLOOR), fill='#8b8796')
    for y in (FLOOR + 10, 252, 290):
        d.line((0, y, W - 1, y), fill=FLOOR_L)
    for i, x in enumerate(range(-20, W + 40, 34)):
        d.line((x, FLOOR + 1, x - 10 + (i % 2) * 3, H - 1), fill=FLOOR_L)
    # ventana nocturna
    wx0, wy0, wx1, wy1 = 112, 54, 168, 122
    rect(d, (wx0 - 3, wy0 - 3, wx1 + 3, wy1 + 3), '#4a4362')
    rect(d, (wx0, wy0, wx1, wy1), '#131a2c')
    for i in range(14):
        sx, sy = 114 + (i * 23) % 52, 57 + (i * 17) % 30
        px[sx, sy] = hex_rgb('#8f94b5' if i % 3 else CREAM)
    for bx, bh in ((114, 26), (124, 38), (138, 20), (148, 32), (160, 24)):
        rect(d, (bx, wy1 - bh, bx + 9, wy1), '#1e2438')
        for wy in range(wy1 - bh + 4, wy1 - 2, 6):
            if (bx + wy) % 3:
                d.point((bx + 3, wy), fill='#d8c27a')
    d.line((140, wy0, 140, wy1), fill='#4a4362')
    d.line((wx0, 88, wx1, 88), fill='#4a4362')
    # cuadro
    rect(d, (16, 40, 60, 74), '#4a4362')
    rect(d, (19, 43, 57, 71), '#1d1a2c')
    for i, (a, b) in enumerate(((24, 60), (32, 52), (40, 63), (49, 50))):
        rect(d, (a, b, a + 3, b + 3), '#c7b27a' if i % 2 else '#d6c48e')
    # mueble y tele de tubo
    rect(d, CAB, WOOD_D, INK)
    d.line((CAB[0] + 2, CAB[1] + 16, CAB[2] - 2, CAB[1] + 16), fill='#3f2a1a')
    rect(d, (TV['x0'], TV['y0'], TV['x1'], TV['y1']), WOOD, INK)
    d.line((TV['x0'] + 1, TV['y0'] + 1, TV['x1'] - 1, TV['y0'] + 1), fill='#9a6e4a')
    rect(d, (SCREEN[0] - 3, SCREEN[1] - 3, SCREEN[2] + 3, SCREEN[3] + 3), BEZEL)
    d.line((52, TV['y0'], 40, 104), fill='#c7cbd2')
    d.line((54, TV['y0'], 68, 106), fill='#c7cbd2')
    d.point((40, 104), fill=WHITE)
    d.point((68, 106), fill=WHITE)
    rect(d, (69, 150, 76, 152), '#3b2818')  # rejilla
    if kitchen:
        rect(d, (132, 178, 176, FLOOR), '#5d6b7a', INK)
        d.line((133, 179, 175, 179), fill='#8a98a8')
        rect(d, (134, 184, 174, 204), '#4b5866')
    _cache[key] = img
    return img.copy()


def draw_tv_dynamic(img, frame, t, on_at, knob_angle=0.0, rain=0.0, channel=None, shake=0,
                    pressed=False):
    d = ImageDraw.Draw(img)
    if shake:
        off = shake if frame % 2 else -shake
        region = img.crop((TV['x0'] - 2, TV['y0'] - 24, TV['x1'] + 2, TV['y1']))
        img.paste(Image.new('RGB', region.size, WALL), (TV['x0'] - 2, TV['y0'] - 24))
        img.paste(region, (TV['x0'] - 2 + off, TV['y0'] - 24))
    if t < on_at:
        rect(d, SCREEN, '#14171d')
        d.point((SCREEN[0] + 4, SCREEN[1] + 3), fill='#3b4150')
    else:
        u = seg(t, on_at, on_at + 0.25)
        if u < 1:
            mid = (SCREEN[1] + SCREEN[3]) // 2
            hh = max(0, int((SCREEN[3] - SCREEN[1]) / 2 * ease(u)))
            rect(d, SCREEN, '#14171d')
            rect(d, (SCREEN[0], mid - hh, SCREEN[2], mid + hh + 1), '#c3c7cd')
            if hh > 2:
                snow(img, (SCREEN[0], mid - hh + 1, SCREEN[2], mid + hh), frame)
        else:
            snow(img, SCREEN, frame, rain=rain)
        if channel:
            draw_label(d, (SCREEN[0] + 2, SCREEN[1] + 2), channel, TEAL, 1, True, G)
    kx, ky = KNOB
    px_circle(img, kx, ky, 4, fill='#b9b2a2', outline=INK)
    px_line(img, kx, ky, round(kx + 3 * math.sin(knob_angle)), round(ky - 3 * math.cos(knob_angle)), INK)
    bx, by = BUTTON
    rect(d, (bx - 3, by - 1 + (1 if pressed else 0), bx + 3, by + 2), '#d0574a' if t < on_at else TEAL, INK)


def home_actor(cast, t, look=-1, hands=None, lean=0.0, expr='neutral', blink=False, hip=HOME_HIP,
               feet=None):
    return cast.actor(hip, look=look, hands=hands, feet=feet or HOME_FEET, lean=lean, expr=expr,
                      blink=blink, acc='beanie')


def blink_at(t, base=0.37):
    return (t * 0.53 + base) % 3.1 < 0.12


def shot_tv_on(t, frame):
    img = room_bg()
    on = EV['tv-power']
    btn = reach(HOME_HIP, -1, (BUTTON[0] + 2, BUTTON[1]))
    u_in, u_out = ease(seg(t, 0.15, 0.6)), ease(seg(t, 0.8, 1.1))
    right = blend_hand(blend_hand(IDLE_R, btn, u_in), IDLE_R, u_out)
    lean = lerp(0, 0.12, ease(seg(t, 0.8, 1.1))) - lerp(0, 0.12, ease(seg(t, 1.3, 1.6))) \
        - lerp(0, 0.13, ease(seg(t, 1.6, 2.4))) + lerp(0, 0.13, ease(seg(t, 3.0, 3.6)))
    expr = 'shock' if 0.7 <= t < 1.6 else ('happy' if t >= 3.0 else 'neutral')
    star_from, star_to = (48, 150), (60, 60)
    su = ease(seg(t, EV['star-rise'], 3.8))
    sp = lerp2(star_from, star_to, su)
    point = point_to(HOME_HIP, -1, (60, 60))
    left = blend_hand(blend_hand(IDLE_L, point, ease(seg(t, 3.0, 3.4))), IDLE_L, ease(seg(t, 3.9, 4.3)))
    draw_tv_dynamic(img, frame, t, on, pressed=0.55 <= t <= 0.85)
    if 2.25 <= t < EV['star-rise']:
        img.putpixel((48, 150), hex_rgb(TEAL if frame % 4 < 2 else WHITE))
    if t >= EV['star-rise']:
        sparkle(img, sp[0], sp[1], 2 + int(2 * su) + (frame // 3) % 2)
    cast = Cast()
    home_actor(cast, t, hands={'right': right, 'left': left}, lean=lean, expr=expr, blink=blink_at(t))
    return cast.paste(img)


def shot_dial(t, frame):
    img = room_bg()
    knob = reach(HOME_HIP, -1, (KNOB[0] + 3, KNOB[1]))
    u_in, u_out = ease(seg(t, 4.5, 4.9)), ease(seg(t, 6.9, 7.3))
    right = blend_hand(blend_hand(IDLE_R, knob, u_in), IDLE_R, u_out)
    clicks = sum(t >= EV[k] for k in ('knob-1', 'knob-2', 'knob-3'))
    ang = clicks * 0.9 + 0.25 * ease(seg(t, 4.9, 5.2))
    channel = (None, 'CH 02', 'CH 03', 'CH 04')[clicks] if t < 6.9 else None
    rain = ease(seg(t, EV['rain'], 7.4))
    draw_tv_dynamic(img, frame, t, 0.0, knob_angle=ang, rain=rain, channel=channel)
    cast = Cast()
    home_actor(cast, t, hands={'right': right}, lean=-0.08 * u_in + 0.08 * u_out,
               expr='sad' if 6.3 <= t < 7.2 else 'neutral', blink=blink_at(t))
    stage = cast.paste(img)
    out, _ = zoom2(stage, 64, 177)
    return out


def noise_trail(img, frm, to, u, frame, n=6):
    for i in range(n):
        v = clamp(u * 1.4 - i * 0.08)
        if 0 < v < 1:
            p = lerp2(frm, to, ease(v))
            arc = math.sin(math.pi * v) * -14
            x, y = round(p[0]), round(p[1] + arc)
            img.putpixel((x, y), SNOW[3 + (frame + i) % 2])


def shot_sources(t, frame):
    img = room_bg(kitchen=True)
    d = ImageDraw.Draw(img)
    # licuadora (aparato eléctrico) sobre la mesada
    sh = (1 if frame % 2 else -1) if EV['src-blender'] <= t < 10.9 else 0
    bx = 150 + sh
    rect(d, (bx, 170, bx + 11, 178), '#5a5f6b', INK)
    rect(d, (bx + 1, 152, bx + 10, 169), '#9fc6cc', INK)
    rect(d, (bx + 2, 149, bx + 9, 151), '#3d4250')
    d.point((bx + 5, 174), fill='#e0574a' if sh else '#5d2a26')
    if sh:
        for zx, zy in ((bx - 3, 156), (bx + 14, 160)):
            px_line(img, zx, zy, zx + 2, zy + 2, CREAM)
            px_line(img, zx + 2, zy + 2, zx, zy + 4, CREAM)
    # nube con relámpago en la ventana (atmósfera)
    cx = 128 + int(4 * ease(seg(t, 8.6, 13.5)))
    for ox, oy, r in ((0, 0, 5), (7, -2, 6), (14, 0, 5)):
        px_circle(img, cx + ox, 74 + oy, r, fill='#5b6280')
    if EV['src-cloud'] <= t < 12.2 and frame % 3 != 2:
        px_line(img, cx + 8, 80, cx + 5, 86, '#f2e6a6')
        px_line(img, cx + 5, 86, cx + 9, 86, '#f2e6a6')
        px_line(img, cx + 9, 86, cx + 6, 93, '#f2e6a6')
    tv_shake = 1 if EV['src-tv'] <= t < 13.2 else 0
    draw_tv_dynamic(img, frame, t, 0.0, shake=tv_shake)
    if tv_shake:
        for k in range(3):
            img.putpixel((SCREEN[0] + 5 + ((frame * 7 + k * 11) % 24), SCREEN[1] + 4 + k * 9), hex_rgb(WHITE))
    noise_trail(img, (bx, 158), (60, 140), seg(t, 10.05, 10.95), frame)
    noise_trail(img, (cx + 6, 92), (62, 136), seg(t, 11.65, 12.5), frame)
    # actuación: señala licuadora, luego ventana, luego la propia tele
    if t < 9.7:
        look, hand = -1, IDLE_R
    elif t < 12.5:
        look = 1
        tgt = point_to(HOME_HIP, 1, (150, 160)) if t < 11.3 else point_to(HOME_HIP, 1, (136, 76))
        hand = blend_hand(IDLE_R, tgt, ease(seg(t, 9.7, 10.0) if t < 11.3 else 1))
        if 11.3 <= t < 11.6:
            hand = blend_hand(point_to(HOME_HIP, 1, (150, 160)), tgt, ease(seg(t, 11.3, 11.6)))
    else:
        look = -1
        hand = blend_hand(IDLE_R, point_to(HOME_HIP, -1, (48, 148)), ease(seg(t, 12.5, 12.75)))
        hand = blend_hand(hand, IDLE_R, ease(seg(t, 13.2, 13.5)))
    cast = Cast()
    home_actor(cast, t, look=look, hands={'right': hand}, expr='shock' if 12.7 <= t < 13.3 else 'neutral',
               blink=blink_at(t))
    return cast.paste(img)


def sky_stars(img, n, seed, frame, top=0, bottom=200, colors=('#8f94b5', CREAM, '#5d6286')):
    rng = random.Random(seed)
    for i in range(n):
        x, y = rng.randrange(W), rng.randrange(top, bottom)
        if (frame // 6 + i) % 7:
            img.putpixel((x, y), hex_rgb(colors[i % len(colors)]))


def shot_far(t, frame):
    img = Image.new('RGB', (W, H), '#0d1222')
    bayer_gradient(img, 0, 260, hex_rgb('#090d1a'), hex_rgb('#1d2440'))
    sky_stars(img, 60, 11, frame, 0, 200)
    d = ImageDraw.Draw(img)
    tilt = int(round(lerp(40, 0, ease(seg(t, 13.6, 14.9)))))
    gy = 206 + tilt
    # casa con techo y antena
    rect(d, (0, gy, W - 1, H - 1), '#1b2a24')
    d.line((0, gy, W - 1, gy), fill='#2f4a3c')
    rect(d, (40, gy - 46, 150, gy), '#2b2740', INK)
    d.polygon([(32, gy - 46), (95, gy - 78), (158, gy - 46)], fill='#4a3b52', outline=INK)
    rect(d, (60, gy - 30, 92, gy - 6), '#3c4f6a', INK)
    rect(d, (62, gy - 28, 90, gy - 8), '#5f86a0')
    ant = (112, gy - 64)
    d.line((112, gy - 64, 112, gy - 50), fill='#c7cbd2')
    for k, wv in enumerate((8, 6, 4)):
        d.line((112 - wv, gy - 64 + k * 4, 112 + wv, gy - 64 + k * 4), fill='#c7cbd2')
    star = (36, 24)
    tw = (frame // 4) % 2
    sparkle(img, star[0], star[1], 2 + tw, CREAM)
    u = seg(t, 15.2, EV['far-dot-arrive'])
    if 15.0 <= t < EV['far-dot-arrive']:
        p = lerp2(star, ant, ease(u))
        x = p[0] + 6 * math.sin(u * 9)
        for k in range(4):
            q = lerp2(star, ant, ease(max(0, u - k * 0.03)))
            img.putpixel((round(q[0] + 6 * math.sin(max(0, u - k * 0.03) * 9)), round(q[1])),
                         hex_rgb(TEAL if k == 0 else '#3f7d7a'))
        sparkle(img, x, p[1], 2 + (frame // 2) % 2, TEAL)
    if EV['far-dot-arrive'] <= t < EV['far-dot-arrive'] + 0.35:
        sparkle(img, ant[0], ant[1], 3, TEAL)
    return img


def shot_cmb(t, frame):
    img = Image.new('RGB', (W, H), '#05070f')
    sky_stars(img, 40, 21, frame, 0, 220, ('#3d4266', '#5d6286'))
    c = (90, 112)
    b = EV['big-bang']
    if b <= t < b + 0.5:
        sparkle(img, c[0], c[1], 2 + int(10 * seg(t, b, b + 0.4)), CREAM)
    r = 4 + 72 * ease(seg(t, b + 0.2, 19.6))
    form = ease(seg(t, EV['cmb-forms'] - 0.1, 21.0))
    rng = random.Random(5)
    px = img.load()
    if t >= b + 0.2:
        warm = ['#f3d28a', '#e79b5a', '#c95d4a', '#7d3b52']
        cool = ['#2a4f8a', '#3f7fb0', '#71c4c0', '#e7d08a', '#d98a52']
        for y in range(c[1] - 80, c[1] + 81):
            for x in range(W):
                dx, dy = x - c[0], y - c[1]
                ell = (dx / 78) ** 2 + (dy / 42) ** 2
                rr = math.hypot(dx, dy)
                n = rng.random()
                if form > 0:
                    th = 1 - form
                    if ell <= 1 and n > th * 0.98:
                        v = (math.sin(x * 0.45) + math.cos(y * 0.6) + math.sin((x + y) * 0.21) + n) / 4 + 0.5
                        px[x, y] = hex_rgb(cool[min(4, int(v * 5))])
                        continue
                if rr < r and form < 1:
                    if abs(rr - r) < 2.2 or (n < 0.18 * (1 - form) * (1 - rr / (r + 1))):
                        col = warm[min(3, int(rr / (r + 1) * 4))]
                        if n < 0.6 or abs(rr - r) < 2.2:
                            px[x, y] = hex_rgb(col)
        if form >= 1:
            d = ImageDraw.Draw(img)
            d.ellipse((c[0] - 79, c[1] - 43, c[0] + 79, c[1] + 43), outline='#c3c7cd')
    # tierra chiquita y ondas que bajan
    earth = (90, 196)
    px_circle(img, earth[0], earth[1], 6, fill='#2f6aa3', outline=INK)
    ImageDraw.Draw(img).rectangle((86, 193, 89, 195), fill='#4f9a5a')
    ImageDraw.Draw(img).point((93, 198), fill='#4f9a5a')
    for k in range(3):
        v = seg(t, 21.2 + k * 0.3, 22.4 + k * 0.3)
        if 0 < v < 1:
            y = round(lerp(c[1] + 44, earth[1] - 9, v))
            w = round(lerp(30, 10, v))
            px_line(img, earth[0] - w, y + 2, earth[0], y, TEAL)
            px_line(img, earth[0], y, earth[0] + w, y + 2, TEAL)
    return img


def field_bg(night=False):
    key = ('field', night)
    if key in _cache:
        return _cache[key].copy()
    img = Image.new('RGB', (W, H), '#8fb5c9')
    if night:
        bayer_gradient(img, 0, FLOOR, hex_rgb('#0b1022'), hex_rgb('#232b4e'))
        sky_stars(img, 50, 33, 0, 0, 150)
    else:
        bayer_gradient(img, 0, FLOOR, hex_rgb('#7fa9c4'), hex_rgb('#c9dbe0'))
    d = ImageDraw.Draw(img)
    grass, grass_l = ('#1f3326', '#2b4634') if night else ('#4f7a4a', '#679560')
    rect(d, (0, FLOOR, W - 1, H - 1), grass)
    d.line((0, FLOOR, W - 1, FLOOR), fill=grass_l)
    rng = random.Random(8)
    for _ in range(140):
        x, y = rng.randrange(W), rng.randrange(FLOOR + 2, H)
        d.point((x, y), fill=grass_l)
    # colinas lejanas
    for x in range(W):
        y = int(176 + 6 * math.sin(x * 0.05) + 3 * math.sin(x * 0.13))
        d.line((x, y, x, FLOOR - 1), fill='#2a3a4a' if night else '#6f9a83')
    # cartel 1964
    rect(d, (8, 92, 44, 106), '#5a3e2e' if not night else '#3a2a20', INK)
    draw_label(d, (14, 94), '1964', CREAM, 1, True, G)
    d.line((10, 107, 10, FLOOR), fill=INK)
    # antena de cuerno
    horn = [(104, 106), (124, 114), (174, 136), (174, 150), (124, 172), (104, 180)]
    d.polygon(horn, fill='#cfc9b9' if not night else '#8d8a80', outline=INK)
    d.polygon([(104, 143), (124, 143), (174, 143), (174, 150), (124, 172), (104, 180)],
              fill='#a9a291' if not night else '#6f6c64', outline=INK)
    for x in (124, 140, 156):
        top = 114 + (x - 124) * 22 / 50
        bot = 172 - (x - 124) * 22 / 50
        d.line((x, round(top), x, round(bot)), fill=INK)
    rect(d, (100, 104, 104, 182), '#3a3a3a')
    for a, b in (((132, 168), (126, FLOOR)), ((160, 154), (166, FLOOR)), ((146, 160), (146, FLOOR))):
        d.line((a, b), fill='#55555a')
    d.line((118, FLOOR - 4, 176, FLOOR - 4), fill='#55555a')
    _cache[key] = img
    return img.copy()


MOUTH = (102, 143)


def scientists_walk(cast, t):
    out = {}
    for who, x0, t0, acc in (('b', B_X0, B_T0, 'bowtie'), ('a', A_X0, A_T0, 'glasses')):
        hip, feet, hands, knees = walk_state(x0, t - t0, 6)
        out[who] = (hip, feet, acc)
    return out


def shot_scientists(t, frame):
    img = field_bg()
    cast = Cast()
    st = scientists_walk(cast, t)
    for who in ('b', 'a'):
        x0, t0 = (A_X0, A_T0) if who == 'a' else (B_X0, B_T0)
        hip, feet, hands, knees = walk_state(x0, t - t0, 6)
        look = 1
        expr = 'shock' if t >= 26.4 else 'neutral'
        if who == 'b' and t >= 26.6:
            look = -1 if t < 27.1 else 1
        if who == 'a' and t >= 26.6:
            head = (hip[0] + 4, hip[1] - 22)
            hands = dict(hands)
            hands['right'] = blend_hand((2, 14.4), ((head[0] - hip[0]) * look, head[1] - (hip[1] - 12)),
                                        ease(seg(t, 26.6, 26.9)))
            hands['right'] = blend_hand(hands['right'], (5, -6 + (frame % 4 < 2)), 0)
        if t >= A_T0 + 6 * WALK_T:
            knees = None
        cast.actor(hip, look=look, hands=hands, feet=feet, expr=expr, acc=st[who][2],
                   knees=knees, blink=blink_at(t, 0.9 if who == 'a' else 0.2))
    if t >= EV['horn-signal']:
        v = seg(t, EV['horn-signal'], 26.9)
        d = ImageDraw.Draw(img)
        for k in range(3):
            x = round(lerp(MOUTH[0] - 2, MOUTH[0] - 22, clamp(v * 1.3 - k * 0.15)))
            for yy in range(-8 + k * 2, 9 - k * 2):
                if (yy + frame) % 3 == 0:
                    d.point((x + (1 if yy % 2 else 0), MOUTH[1] + yy), fill='#3d4250')
    return cast.paste(img)


RX_KNOB = (146, 160)
A_RX_HIP = (63.0, HIP_Y)
B_RX_HIP = (18.0, HIP_Y)


def receiver_bg():
    if 'rx' in _cache:
        return _cache['rx'].copy()
    img = Image.new('RGB', (W, H), '#34404f')
    px = img.load()
    rng = random.Random(14)
    for y in range(FLOOR):
        for x in range(W):
            if rng.random() < 0.04:
                px[x, y] = hex_rgb('#3e4b5c')
    d = ImageDraw.Draw(img)
    rect(d, (0, FLOOR, W - 1, H - 1), '#2a2f38')
    d.line((0, FLOOR, W - 1, FLOOR), fill='#6a7380')
    for y in (FLOOR + 12, 256, 294):
        d.line((0, y, W - 1, y), fill='#353b46')
    rect(d, (60, 148, 178, FLOOR), '#6b7584', INK)
    d.line((61, 149, 177, 149), fill='#9aa4b2')
    rect(d, (66, 156, 100, 182), '#e8e0c6', INK)        # medidor
    rect(d, (130, 112, 174, 146), '#232a33', INK)       # osciloscopio
    rect(d, (133, 115, 171, 143), '#0f2a22')
    for x in range(134, 171, 6):
        d.point((x, 129), fill='#1f4d3d')
    rect(d, (108, 186, 172, 200), '#525b68', INK)
    for x in range(112, 170, 5):
        d.line((x, 188, x, 198), fill='#3b424d')
    rect(d, (18, 60, 70, 100), '#28323e', INK)          # ventanita
    rect(d, (21, 63, 67, 97), '#7fa9c4')
    _cache['rx'] = img
    return img.copy()


def receiver_dynamic(img, frame, t):
    d = ImageDraw.Draw(img)
    rng = random.Random(frame)
    ang = -0.6 + 0.35 * math.sin(t * 13) + 0.25 * (rng.random() - 0.5)
    cx, cy = 83, 179
    px_line(img, cx, cy, round(cx + 18 * math.sin(ang)), round(cy - 18 * math.cos(ang)), '#c0392b')
    for i, a in enumerate((-0.9, -0.45, 0, 0.45, 0.9)):
        d.point((round(cx + 21 * math.sin(a)), round(cy - 21 * math.cos(a))), fill=INK)
    prev = None
    for x in range(134, 171):
        y = 129 + int((rng.random() - 0.5) * 18 * (0.6 + 0.4 * math.sin(x * 0.7 + frame)))
        if prev:
            px_line(img, prev[0], prev[1], x, y, '#71e0b0')
        prev = (x, clamp(y, 116, 142))
    kx, ky = RX_KNOB
    turns = sum(t >= EV[k] for k in ('rx-knob-1', 'rx-knob-2', 'rx-knob-3'))
    px_circle(img, kx, ky, 4, fill='#c9c2b2', outline=INK)
    a = turns * 1.1
    px_line(img, kx, ky, round(kx + 3 * math.sin(a)), round(ky - 3 * math.cos(a)), INK)


def shot_receiver(t, frame):
    img = receiver_bg()
    receiver_dynamic(img, frame, t)
    knob = reach(A_RX_HIP, 1, (RX_KNOB[0] - 3, RX_KNOB[1]))
    right = blend_hand(blend_hand(IDLE_R, knob, ease(seg(t, 27.4, 27.75))), IDLE_R, ease(seg(t, 29.5, 29.9)))
    cast = Cast()
    cast.actor(A_RX_HIP, look=1, hands={'right': right}, expr='sad' if t > 29.4 else 'neutral',
               acc='glasses', blink=blink_at(t, 0.9))
    lookb, leanb = 1, 0.0
    if 29.6 <= t < 30.3:
        lookb = -1 if int((t - 29.6) / 0.18) % 2 else 1
        leanb = 0.12 * lookb
    cast.actor(B_RX_HIP, look=lookb, lean=leanb, acc='bowtie', blink=blink_at(t, 0.2),
               expr='sad' if t >= 29.6 else 'neutral')
    return cast.paste(img)


def pigeon(img, x, y, frame, look=-1):
    d = ImageDraw.Draw(img)
    x, y = round(x), round(y)
    rect(d, (x - 3, y - 1, x + 3, y + 2), '#9aa0ab', INK)
    hx = x + 4 * look
    rect(d, (hx - 1, y - 3, hx + 1, y - 1), '#9aa0ab', INK)
    d.point((hx + look * 2, y - 2), fill=GOLD)
    if (frame // 2) % 2:
        px_line(img, x - 1, y - 1, x - 4, y - 6, '#c7cbd2')
        px_line(img, x + 1, y - 1, x + 3, y - 6, '#c7cbd2')
    else:
        px_line(img, x - 1, y + 1, x - 5, y + 4, '#c7cbd2')
        px_line(img, x + 1, y + 1, x + 4, y + 4, '#c7cbd2')


B_PIG_HIP = (40.0, HIP_Y)


def shot_pigeons(t, frame):
    img = field_bg()
    push = ease(seg(t, 30.55, EV['broom-push'])) - 0.6 * ease(seg(t, 31.4, 31.9))
    hand_target = (lerp(96, 108, push), 156)
    hands = reach(B_PIG_HIP, 1, hand_target, lean=0.1 * push)
    left_t = (hand_target[0] - 9, hand_target[1] + 1)
    hands_l = reach(B_PIG_HIP, 1, left_t, lean=0.1 * push)
    d = ImageDraw.Draw(img)
    for k, (t0, dy) in enumerate(((EV['pigeon-1'], -4), (EV['pigeon-2'], 6))):
        if t >= t0 - 0.05:
            v = seg(t, t0, t0 + 1.0)
            x = lerp(112, 50 - k * 10, v)
            y = lerp(MOUTH[1] + dy, 60 + k * 14, ease(v)) + 2 * math.sin(v * 12)
            if t < t0:
                d.point((112, MOUTH[1] + dy), fill='#9aa0ab')
            else:
                pigeon(img, x, y, frame)
    cast = Cast()
    p = cast.actor(B_PIG_HIP, look=1, hands={'right': hands, 'left': hands_l},
                   expr='shock' if t >= EV['pigeon-1'] else 'neutral', acc='bowtie',
                   lean=0.1 * push, blink=blink_at(t, 0.2))
    # escoba anclada a la mano derecha
    hx, hy = p['right_hand'][0] * 2, p['right_hand'][1] * 2
    tip = (hx + 20, hy - 1)
    stage = cast.paste(img)
    px_line(stage, round(hx - 14), round(hy + 2), round(tip[0]), round(tip[1]), '#a5763f')
    for k in range(-3, 4):
        px_line(stage, round(tip[0]), round(tip[1]), round(tip[0] + 5), round(tip[1] + k), '#d7b46a')
    out, _ = zoom2(stage, 104, 177)
    return out


def shot_still_noise(t, frame):
    img = receiver_bg()
    receiver_dynamic(img, frame, t)
    u = ease(seg(t, 32.9, 33.6))
    cast = Cast()
    cast.actor(A_RX_HIP, look=1, hands={'right': blend_hand(IDLE_R, (5, 12.5), u)},
               lean=0.06 * u, expr='sad', acc='glasses', blink=blink_at(t, 0.9))
    sh = ease(seg(t, 33.2, 33.5)) - ease(seg(t, 33.8, 34.1))
    cast.actor(B_RX_HIP, look=1, hands={'left': blend_hand(IDLE_L, (-9, 4), sh),
                                         'right': blend_hand(IDLE_R, (9, 4), sh)},
               expr='sad' if t > 33.2 else 'neutral', acc='bowtie', blink=blink_at(t, 0.2))
    return cast.paste(img)


A_END = (38.0, AFLOOR - 16.0)
B_END = (22.0, AFLOOR - 16.0)
A_FEET = {'left': (33.75, AFLOOR), 'right': (42.25, AFLOOR)}
B_FEET = {'left': (17.75, AFLOOR), 'right': (26.25, AFLOOR)}


def shot_nobel(t, frame):
    img = field_bg(night=True)
    src = (40, 40)
    if t >= 34.8:
        sparkle(img, src[0], src[1], 2 + int(4 * seg(t, 34.8, 35.1)) + (frame // 3) % 2, TEAL)
    v = seg(t, 35.0, EV['echo-arrive'])
    for k in range(3):
        w = clamp(v * 1.3 - k * 0.15)
        if 0 < w < 1:
            p = lerp2(src, MOUTH, w)
            for s in range(-4, 5):
                img.putpixel((round(p[0] + s * 0.7), round(p[1] - s)), hex_rgb(TEAL))
    if EV['echo-arrive'] <= t < 36.4:
        d = ImageDraw.Draw(img)
        d.line((104, 106, 104, 180), fill=TEAL)
        d.line((103, 110, 103, 176), fill='#3f7d7a')
    jump = 0.0
    crouch = 1.8 * (ease(seg(t, 35.75, 36.0)) - ease(seg(t, 36.0, 36.08))) \
        + 1.8 * (ease(seg(t, EV['jump-land'], 36.68)) - ease(seg(t, 36.75, 36.95)))
    if 36.0 <= t < EV['jump-land']:
        q = seg(t, 36.0, EV['jump-land'])
        jump = 4 * 5 * q * (1 - q)
    happy = t >= EV['echo-arrive']
    medal_t = seg(t, 36.9, EV['medal-catch'])
    reach_up = ease(seg(t, 36.8, 37.3))
    a_hand = blend_hand(IDLE_R, (9.5, -9.5), reach_up)
    cast = Cast()
    for who, hip, feet, acc in (('b', B_END, B_FEET, 'bowtie'), ('a', A_END, A_FEET, 'glasses')):
        h = (hip[0], hip[1] - jump + crouch)
        f = {k: (x, y - jump) for k, (x, y) in feet.items()}
        hands = None
        if who == 'a':
            hands = {'right': a_hand}
        elif t >= 37.8:
            c = 0.5 + 0.5 * math.sin((t - 37.8) * 18)
            hands = {'left': (lerp(4, 7, c), 4), 'right': (lerp(11, 8, c), 4)}
        p = cast.actor(h, look=1, hands=hands, feet=f, expr='happy' if happy else 'shock' if t > 35.5 else 'neutral',
                       acc=acc, blink=blink_at(t, 0.9 if who == 'a' else 0.2))
        if who == 'a':
            hand_world = (p['right_hand'][0] * 2, p['right_hand'][1] * 2)
    stage = cast.paste(img)
    if t >= 36.9:
        start = (hand_world[0], -10)
        hang = (hand_world[0], hand_world[1] + 9)
        pos = lerp2(start, hang, ease(medal_t))
        if t >= EV['medal-catch']:
            pos = hang
        x, y = round(pos[0]), round(pos[1])
        px_line(stage, x - 3, y - 9, x, y - 4, RED)       # cinta (arriba queda en la mano)
        px_line(stage, x + 3, y - 9, x, y - 4, '#2f5fa8')
        px_circle(stage, x, y + 1, 5, fill=GOLD, outline=INK)
        px_circle(stage, x, y + 1, 2, outline='#b8862e')
        if t >= EV['medal-catch'] and (frame // 4) % 2:
            stage.putpixel((x - 1, y), hex_rgb(WHITE))
    return stage


def shot_return(t, frame):
    if t < 39.86:
        img = room_bg()
        hip, feet, hands, knees = walk_state(59.75, t - 38.6, 2, look=-1)
        if t < 38.6:
            hip, feet, hands, knees = walk_state(59.75, 0, 2, look=-1)
        lean = -0.12 * ease(seg(t, 39.3, 39.8))
        draw_tv_dynamic(img, frame, t, 0.0)
        cast = Cast()
        cast.actor(hip, look=-1, hands=hands, feet=feet, knees=knees if t < 39.2 else None, lean=lean,
                   acc='beanie', blink=blink_at(t))
        return cast.paste(img)
    img = room_bg()
    draw_tv_dynamic(img, frame, t, 0.0)
    g = EV['dot-glow']
    p = (46, 150)
    if g <= t < EV['mini-bang']:
        img.putpixel(p, hex_rgb(TEAL if frame % 4 < 2 else WHITE))
        img.putpixel((p[0] + 1, p[1]), hex_rgb(TEAL))
    if t >= EV['mini-bang']:
        v = seg(t, EV['mini-bang'], 43.4)
        r = 1 + int(9 * ease(v))
        px_circle(img, p[0], p[1], r, outline=TEAL)
        if r > 3:
            px_circle(img, p[0], p[1], r - 3, outline='#e79b5a')
        sparkle(img, p[0], p[1], 2, CREAM)
    cast = Cast()
    cast.actor((46.0, AFLOOR - 16.2), look=-1, feet={'left': (42.75, AFLOOR), 'right': (51.25, AFLOOR)},
               lean=-0.12, expr='happy' if t >= EV['mini-bang'] else 'neutral', acc='beanie',
               blink=blink_at(t))
    stage = cast.paste(img)
    out, _ = zoom2(stage, 63, 177)
    return out


Q_HIP = (46.0, AFLOOR - 16.2)
Q_FEET = {'left': (42.75, AFLOOR), 'right': (51.25, AFLOOR)}


def question_actor(cast, t, frame):
    look = -1 if t < 44.0 else 1
    palm = ease(seg(t, 44.4, 45.0)) - (ease(seg(t, 49.1, 49.5)) if t > 49 else 0)
    right = blend_hand(IDLE_R, (11, 4), palm)
    tilt = 0.06 * (ease(seg(t, 45.2, 45.6)))
    if t >= 47.9:
        look = -1 if t < 49.0 else 1
    cast.actor(Q_HIP, look=look, hands={'right': right}, feet=Q_FEET, lean=tilt if look == 1 else -tilt,
               expr='happy' if t >= 44.0 else 'neutral', acc='beanie', blink=blink_at(t))


def shot_question(t, frame):
    img = room_bg()
    draw_tv_dynamic(img, frame, t, 0.0)
    cast = Cast()
    question_actor(cast, t, frame)
    return cast.paste(img)


ENDING = EndingPlan(lines=('HASTA EL RUIDO', 'TIENE HISTORIA.'), start_frame=round(46.0 * FPS),
                    fps=Fraction(FPS, 1), frames_per_character=2, canvas=(W, H), font_scale=1,
                    line_y=(40, 54), margin=20)


def shot_ending(t, frame):
    img = shot_question(t, frame)
    dim = Image.new('RGB', (W, H), '#0b0d16')
    img = Image.blend(img, dim, 0.35 * ease(seg(t, 46.0, 46.5)))
    ImageDraw.Draw(img).rectangle((22, 33, 157, 68), fill=NAVY, outline='#232b3d')
    img = ENDING.draw(img, frame)
    return Image.blend(img, Image.new('RGB', (W, H), '#000000'), ease(seg(t, 50.3, 51.0)))


SHOT_FN = {
    'tv-on': shot_tv_on, 'dial': shot_dial, 'sources': shot_sources, 'far': shot_far, 'cmb': shot_cmb,
    'scientists': shot_scientists, 'receiver': shot_receiver, 'pigeons': shot_pigeons,
    'still-noise': shot_still_noise, 'nobel': shot_nobel, 'return': shot_return, 'question': shot_question,
    'ending': shot_ending,
}

CAP_MEASURE = {}


def caption_at(t):
    for c in CAPTIONS:
        if c['start'] <= t < c['end']:
            return c
    return None


def render_frame(frame):
    t = frame / FPS
    for sid, a, b in SHOTS:
        if a <= t < b or (sid == 'ending' and t >= a):
            img = SHOT_FN[sid](t, frame)
            break
    d = ImageDraw.Draw(img)
    c = caption_at(t)
    if t < 46.0:
        d.rectangle(BAND, fill=NAVY)
        d.line((0, BAND[1], W - 1, BAND[1]), fill='#232b3d')
    if c:
        x, y, w, h = draw_caption(img, c['text'], y=CAP_Y, margin=CAP_MARGIN, color=CREAM, glyphs=G)
        CAP_MEASURE[c['id']] = dict(left=x, top=y, right=x + w, bottom=y + h)
    return img


# ---------------------------------------------------------------- salidas

def contact_sheet(path, times):
    thumbs = [render_frame(round(t * FPS)) for t in times]
    cols = 8
    rows = math.ceil(len(thumbs) / cols)
    sheet = Image.new('RGB', (cols * W * 2, rows * (H * 2 + 14)), '#000000')
    d = ImageDraw.Draw(sheet)
    for i, (im, t) in enumerate(zip(thumbs, times)):
        x, y = (i % cols) * W * 2, (i // cols) * (H * 2 + 14)
        sheet.paste(upscale(im, 2), (x, y + 14))
        d.text((x + 4, y + 1), f'{t:.2f}s', fill='white')
    sheet.save(path)


def render_video(path):
    silent = Path(path).with_suffix('.picture.mp4')
    cmd = ['ffmpeg', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
           '-s', f'{W * SCALE}x{H * SCALE}', '-r', str(FPS), '-i', '-', '-c:v', 'libx264',
           '-preset', 'medium', '-crf', '16', '-pix_fmt', 'yuv420p', str(silent)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(NFRAMES):
        proc.stdin.write(upscale(render_frame(f), SCALE).tobytes())
    proc.stdin.close()
    if proc.wait():
        raise SystemExit('ffmpeg falló')
    (RUN / 'qa').mkdir(exist_ok=True)
    (RUN / 'qa/caption-bounds-logical.json').write_text(json.dumps(CAP_MEASURE, indent=1))
    return silent


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'still':
        upscale(render_frame(round(float(sys.argv[2]) * FPS)), 2).save(sys.argv[3])
    elif mode == 'sheet':
        times = [float(x) for x in sys.argv[3].split(',')] if len(sys.argv) > 3 else \
            [round(i * 50 / 48, 2) for i in range(48)]
        contact_sheet(sys.argv[2], times)
    elif mode == 'video':
        print(render_video(sys.argv[2]))
