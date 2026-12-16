#!/usr/bin/env python3
"""Renderer local del video v2 2026-12-16 (B7 pixel theater, 9:16 nativo): "Noche de Paz se estrenó con una guitarra".

Copia de plantillas/B7/render_b7.py: misma gramática visual (lienzo lógico 180x320,
ampliado 6x con vecino más cercano a 1080x1920, 24 fps; actores en capa 90x160
ampliada 2x; escenografía y letra en la grilla de 1 px; mismo alfabeto, banda y
márgenes de subtítulo). Solo cambian escenas, textos y tiempos.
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

from PIL import Image, ImageDraw, ImageOps

HERE = Path(__file__).resolve().parent
RUN = HERE.parent
sys.path.insert(0, str(HERE / 'lib'))
from b7_pixel_primitives import (GLYPHS, INK, CREAM, TEAL, WHITE, draw_label, text_size,  # noqa: E402
                                 draw_caption, make_pose, draw_actor, upscale, limb)
from b7_pure_pixel_kit import px_line, px_circle, hex_rgb, bayer_gradient  # noqa: E402
from b7_reflective_ending import EndingPlan, key_samples  # noqa: E402

FPS = 24
W, H, SCALE = 180, 320, 6
END_SPEECH = 44.2      # empieza el final tipeado (última palabra termina 43.68 s)
DUR = 49.6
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
STONE, STONE_L, STONE_D = '#3a3550', '#463f5e', '#2e2a40'
FLOORC, FLOOR_L = '#2a2836', '#3a3848'
WOOD, WOOD_D, WOOD_L = '#7a5236', '#553823', '#9a6e4a'
NAVY = '#141a28'
GOLD = '#e7b94c'
RED = '#c45a4a'
PIPE, PIPE_D, PIPE_L = '#9aa4b2', '#5d6573', '#c9d0da'
NIGHT = '#131a2c'
SNOWC = '#dfe4ee'
WARM = '#f2c66a'
GUIT, GUIT_D = '#c9874a', '#6b4426'
PAPER = '#f1e4c0'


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
# Cada evento: id, t (disparo), sfx (archivo de la biblioteca exportada), gain (dB).
# Imagen y sonido leen esta misma lista.
PL1, PL2 = 'kenney-interface/pluck_001.ogg', 'kenney-interface/pluck_002.ogg'
EVENTS = [
    dict(id='q-pop', t=5.20, sfx='kenney-interface/glass_002.ogg', gain=-12),
    dict(id='bell-1', t=7.50, sfx='kenney-impact/impactBell_heavy_000.ogg', gain=-16),
    dict(id='sign-drop', t=10.30, sfx='kenney-impact/impactWood_heavy_000.ogg', gain=-18),
    dict(id='door-open', t=11.95, sfx='kenney-rpg/creak1.ogg', gain=-13),
    dict(id='drawer-open', t=14.60, sfx='kenney-rpg/creak2.ogg', gain=-14),
    dict(id='paper-grab', t=15.70, sfx='kenney-rpg/bookFlip1.ogg', gain=-12),
    dict(id='year-1816', t=16.64, sfx='kenney-interface/glass_002.ogg', gain=-16),
    dict(id='paper-handoff', t=20.60, sfx='kenney-rpg/cloth1.ogg', gain=-11),
    dict(id='bulb', t=21.50, sfx='kenney-interface/confirmation_001.ogg', gain=-14),
    dict(id='window-glow', t=29.30, sfx='kenney-interface/glass_002.ogg', gain=-17),
    dict(id='bell-2', t=30.50, sfx='kenney-impact/impactBell_heavy_000.ogg', gain=-14),
    dict(id='organ-crack', t=34.10, sfx='kenney-rpg/creak2.ogg', gain=-12),
    dict(id='mouse-1', t=34.45, sfx='bart-squeak-toys/squeak toy/squeak toy - squeak1.wav', gain=-20),
    dict(id='mouse-2', t=34.95, sfx='bart-squeak-toys/squeak toy/squeak toy - squeak2.wav', gain=-21),
    dict(id='stamp', t=37.04, sfx='kenney-impact/impactWood_heavy_000.ogg', gain=-9),
    dict(id='last-strum', t=47.40, sfx=PL2, gain=-17),
]

# rasgueos: la mano derecha golpea la guitarra en cada uno (contacto real)
STRUM_HOOK = [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.06]
STRUM_DUET = [round(23.8 + k * 0.48, 2) for k in range(11)]          # 23.80 … 28.60
STRUM_TRUTH = [round(38.4 + k * 0.48, 2) for k in range(9)]          # 38.40 … 42.24
ACCENTS = {4.06, 26.2, 40.6}
for _k, _t in enumerate(STRUM_HOOK):
    EVENTS.append(dict(id=f'strum-h{_k + 1}', t=_t, sfx=PL1 if _k % 2 == 0 else PL2,
                       gain=-12 if _t in ACCENTS else -15))
for _k, _t in enumerate(STRUM_DUET):
    EVENTS.append(dict(id=f'strum-d{_k + 1}', t=_t, sfx=PL1 if _k % 2 == 0 else PL2, gain=-18))
EVENTS.append(dict(id='strum-mohr', t=26.20, sfx=PL1, gain=-13))
for _k, _t in enumerate(STRUM_TRUTH):
    EVENTS.append(dict(id=f'strum-t{_k + 1}', t=_t, sfx=PL1 if _k % 2 == 0 else PL2, gain=-18))
EVENTS.append(dict(id='strum-guitarra', t=40.60, sfx=PL1, gain=-13))

# caminatas (pie que se apoya = sonido)
VW_X0, VW_T0, VW_T, VW_N = 7.25, 7.70, 0.45, 8          # pueblo, sobre nieve
HW_X0, HW_T0, HW_T, HW_N = -6.0, 18.10, 0.38, 4          # coro de la iglesia, sobre madera
WALK_L = 8.5
for _n in range(1, VW_N + 1):
    EVENTS.append(dict(id=f'snow-step{_n}', t=round(VW_T0 + _n * VW_T, 3),
                       sfx=f'kenney-impact/footstep_snow_00{_n % 4}.ogg', gain=-15))
for _n in range(1, HW_N + 1):
    EVENTS.append(dict(id=f'wood-step{_n}', t=round(HW_T0 + _n * HW_T, 3),
                       sfx=f'kenney-impact/footstep_wood_00{_n % 2}.ogg', gain=-16))
EVENTS.sort(key=lambda e: e['t'])
EV = {e['id']: e['t'] for e in EVENTS}

SHOTS = [  # id, inicio, fin
    ('hook', 0.0, 7.0), ('village', 7.0, 12.6), ('letter', 12.6, 17.9), ('handoff', 17.9, 22.4),
    ('duet', 22.4, 29.1), ('title', 29.1, 31.9), ('myth', 31.9, 36.3), ('no-proof', 36.3, 38.1),
    ('truth', 38.1, 42.4), ('question', 42.4, END_SPEECH), ('ending', END_SPEECH, DUR),
]

# ---------------------------------------------------------------- subtítulos
CAPTION_GROUPS = [
    'La canción', 'de Navidad', 'más famosa', 'del mundo', 'se estrenó', 'con una guitarra,',
    'y quizás no', 'por lo que', 'te contaron.',
    'Nochebuena', 'de mil ochocientos', 'dieciocho,', 'en Oberndorf,', 'un pueblito', 'de Austria.',
    'Joseph Mohr,', 'un cura ayudante,', 'tiene una letra', 'escrita', 'dos años antes.',
    'Se la lleva', 'al organista,', 'Franz Gruber,', 'y le pide', 'una melodía.',
    'Esa misma noche', 'la cantan los dos', 'en la iglesia:', 'Mohr', 'con la guitarra,',
    'Gruber', 'con su voz grave.',
    'Esa canción', 'es Noche de Paz.',
    'Por años', 'se contó que', 'el órgano', 'estaba roto', 'y por eso usaron', 'la guitarra.',
    'Pero no hay', 'pruebas de eso.',
    'Lo que sí sabemos', 'es que nació', 'con una guitarra', 'y dos voces.',
    '¿Conocías', 'esta historia?',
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
        c['end'] = caps[k + 1]['start'] if k + 1 < len(caps) else END_SPEECH
        c['id'] = f'c{k + 1:02d}'
    return caps


CAPTIONS = build_captions()

# ---------------------------------------------------------------- dibujo básico


def rect(d, box, fill, outline=None):
    d.rectangle(box, fill=fill, outline=outline)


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


def note(img, x, y, col, big=False):
    """Corchea pixel: cabeza 2x2 (3x3 si es grave), plica y bandera."""
    x, y = round(x), round(y)
    d = ImageDraw.Draw(img)
    s = 3 if big else 2
    if not (0 <= x < W - 4 and 6 <= y < H - 3):
        return
    d.rectangle((x, y, x + s - 1, y + s - 1), fill=col)
    d.line((x + s - 1, y - (6 if big else 5), x + s - 1, y), fill=col)
    d.line((x + s, y - (6 if big else 5), x + s + 1, y - (4 if big else 3)), fill=col)


def rising_notes(img, src, t, starts, col, big=False, life=1.3, drift=-1):
    for k, t0 in enumerate(starts):
        u = (t - t0) / life
        if 0 <= u < 1:
            x = src[0] + drift * 10 * u + 3 * math.sin(u * 7 + k)
            y = src[1] - 34 * u
            if u < 0.85 or int(t * 12) % 2:
                note(img, x, y, col, big)


def falling_snow(img, t, top=0, bottom=FLOOR, n=60, seed=3, fg=False):
    rng = random.Random(seed)
    for i in range(n):
        x0, y0, sp = rng.randrange(W), rng.randrange(bottom - top), rng.uniform(5, 11)
        y = top + (y0 + t * sp) % (bottom - top)
        x = (x0 + 3 * math.sin(t * 0.8 + i)) % W
        img.putpixel((int(x), int(y)), hex_rgb(SNOWC if i % 3 else '#a9b3c7'))


# ---------------------------------------------------------------- actores (capa 2x)


class Cast:
    def __init__(self):
        self.layer = Image.new('RGBA', (W // 2, H // 2), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.layer)

    def actor(self, hip, look=1, hands=None, feet=None, lean=0.0, expr='neutral', blink=False,
              acc='beanie', knees=None, guitar=False):
        if feet is None:
            feet = {'left': (hip[0] - 2, AFLOOR), 'right': (hip[0] + 2, AFLOOR)}
        p = make_pose(hip, mode='idle', look=look, lean=lean, feet=feet, hand_offsets=hands,
                      knee_bends=knees)
        draw_actor(self.layer, p, look=look, expression=expr, blink=blink)
        for side in ('left', 'right'):   # punta del pie hacia donde mira (perfil legible)
            fx, fy = round(p[side + '_foot'][0]), round(p[side + '_foot'][1])
            self.d.point((fx + 3 * look, fy), fill=WHITE if side == 'left' else '#c7cbd1')
        hx, hy = round(p['head'][0]), round(p['head'][1])
        sx, sy = round(p['shoulder'][0]), round(p['shoulder'][1])
        d = self.d
        if acc == 'beanie':      # narrador: gorro de lana turquesa con pompón (identidad B7 aprobada)
            d.rectangle((hx - 4, hy - 5, hx + 4, hy - 4), fill=TEAL)
            d.line((hx - 4, hy - 3, hx + 4, hy - 3), fill='#4f9c98')
            d.point((hx, hy - 6), fill=CREAM)
        elif acc == 'collar':    # Mohr, cura ayudante: cuello clerical y crucecita dorada
            d.point((sx - 1, sy - 1), fill=INK)
            d.point((sx + 1, sy - 1), fill=INK)
            d.point((sx, sy - 1), fill=WHITE)
            cx = round(lerp(p['shoulder'][0], p['hip'][0], 0.35)) + 2 * look
            cy = round(lerp(p['shoulder'][1], p['hip'][1], 0.35))
            d.line((cx, cy - 1, cx, cy + 1), fill=GOLD)
            d.point((cx - 1, cy), fill=GOLD)
            d.point((cx + 1, cy), fill=GOLD)
        elif acc == 'scarf':     # Gruber, organista: bufanda roja de invierno y pelo oscuro
            d.line((sx - 1, sy - 1, sx + 1, sy - 1), fill=RED)
            d.point((sx - look, sy), fill=RED)
            d.point((sx - look, sy + 1), fill='#8e3b30')
            d.point((sx - 2 * look, sy + 2), fill='#8e3b30')
            d.line((hx - 3, hy - 5, hx + 3, hy - 5), fill='#3b2a1e')
            d.point((hx - 4 * look, hy - 4), fill='#3b2a1e')
            d.point((hx - 4 * look, hy - 3), fill='#3b2a1e')
        if guitar:
            self.guitar(p, look)
        return p

    def guitar(self, p, look):
        """Guitarra colgada del hombro (correa): cuerpo y mástil anclados al torso;
        los brazos se vuelven a dibujar encima para que las manos toquen las cuerdas."""
        d = self.d
        sx, sy = p['shoulder']
        bx, by = sx + 2 * look, sy + 9.5
        nx, ny = sx + 11 * look, sy + 3
        px_line(self.layer, round(sx - look), round(sy), round(bx - 3 * look), round(by - 1), '#3b2a1e')  # correa
        d.line((round(bx + 2 * look), round(by - 1), round(nx), round(ny)), fill=GUIT_D)
        d.point((round(nx + look), round(ny - 1)), fill=GUIT_D)
        d.ellipse((round(bx) - 3, round(by) - 2, round(bx) + 3, round(by) + 3), fill=GUIT, outline=INK)
        d.point((round(bx), round(by)), fill=INK)
        for side in ('right', 'left'):
            limb(d, [p['shoulder'], p[side + '_elbow'], p[side + '_hand']], side == 'right')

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
STRUM_R, FRET_L = (2, 9.5), (8.3, 4.9)     # mano en la boca de la guitarra / en el mástil
SHRUG_L, SHRUG_R = (-9, 4), (9, 4)


def walk_state(x0, t, steps, look=1, step_t=0.3):
    """Caminata de perfil: pie de apoyo fijo en el mundo, pie libre en arco."""
    u = clamp(t / step_t, 0, steps)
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


def blink_at(t, base=0.37):
    return (t * 0.53 + base) % 3.1 < 0.12


def strum_dy(t, times):
    """Golpe de rasgueo: la mano baja 1.5 px sobre las cuerdas y vuelve (sigue en contacto)."""
    for ts in times:
        if 0 <= t - ts < 0.24:
            return 1.6 * math.sin(math.pi * (t - ts) / 0.24)
    return 0.0


def sepia(img, amount):
    if amount <= 0:
        return img
    tone = ImageOps.colorize(img.convert('L'), '#24180f', '#f3dfb0')
    return Image.blend(img, tone, amount)


_cache = {}

# ---------------------------------------------------------------- iglesia (nave): gancho, dueto, verdad, final
MOHR_HIP = (52.0, HIP_Y)
GRUB_HIP = (70.0, HIP_Y)
PEW_HEADS = [(12, 172), (30, 172), (48, 172), (66, 172), (6, 188), (24, 188), (42, 188), (60, 188)]
LOFT = (0, 26, 80, 108)


def church_bg():
    if 'church' in _cache:
        return _cache['church'].copy()
    img = Image.new('RGB', (W, H), STONE)
    px = img.load()
    rng = random.Random(4)
    for y in range(FLOOR):
        for x in range(W):
            r = rng.random()
            if r < 0.035:
                px[x, y] = hex_rgb(STONE_L)
            elif r < 0.06:
                px[x, y] = hex_rgb(STONE_D)
    d = ImageDraw.Draw(img)
    for y in range(18, FLOOR, 14):           # hiladas de piedra
        d.line((84, y, W - 1, y), fill=STONE_D)
    # piso de baldosas
    rect(d, (0, FLOOR, W - 1, H - 1), FLOORC)
    d.line((0, FLOOR, W - 1, FLOOR), fill='#8b8796')
    for y in (FLOOR + 10, 252, 290):
        d.line((0, y, W - 1, y), fill=FLOOR_L)
    for i, x in enumerate(range(-20, W + 40, 34)):
        d.line((x, FLOOR + 1, x - 10 + (i % 2) * 3, H - 1), fill=FLOOR_L)
    # ventanas en arco (noche)
    for wx in (96, 134):
        rect(d, (wx - 2, 48, wx + 22, 100), '#4a4362')
        d.ellipse((wx - 2, 36, wx + 22, 60), fill='#4a4362')
        rect(d, (wx, 50, wx + 20, 98), NIGHT)
        d.ellipse((wx, 38, wx + 20, 62), fill=NIGHT)
        d.line((wx + 10, 40, wx + 10, 98), fill='#4a4362')
    # cruz dorada y altar
    rect(d, (163, 104, 166, 130), GOLD)
    rect(d, (157, 110, 172, 113), GOLD)
    rect(d, (150, 166, 179, FLOOR), '#d9d2c0', INK)
    rect(d, (150, 166, 179, 170), '#f3ecd9')
    d.line((164, 171, 164, FLOOR - 1), fill=GOLD)
    for cx in (154, 174):
        rect(d, (cx, 156, cx + 1, 165), CREAM)
    # coro alto con el órgano (callado al fondo)
    rect(d, (LOFT[0], LOFT[1], LOFT[2], LOFT[3]), WOOD_D, INK)
    for i, x in enumerate(range(6, 74, 6)):
        top = 34 + abs(i - 5) * 4
        rect(d, (x, top, x + 3, 92), PIPE)
        d.line((x, top, x, 92), fill=PIPE_L)
        rect(d, (x + 1, 82, x + 2, 84), PIPE_D)
    rect(d, (0, 92, 80, 100), WOOD)
    rect(d, (0, 100, 80, 108), WOOD_D, INK)          # baranda del coro
    for x in range(4, 80, 8):
        d.line((x, 101, x, 107), fill=WOOD_L)
    for x in (10, 70):
        rect(d, (x, 109, x + 3, FLOOR - 1), WOOD_D)   # columnas
    # bancos con la gente
    for y in (176, 192):
        rect(d, (0, y + 4, 80, y + 10), WOOD, INK)
        d.line((1, y + 5, 79, y + 5), fill=WOOD_L)
        for x in (4, 76):
            d.line((x, y + 11, x, min(FLOOR, y + 14)), fill=WOOD_D)
    _cache['church'] = img
    return img.copy()


def church_dynamic(img, t, frame, listen=0.0, organ_q=None):
    d = ImageDraw.Draw(img)
    # nieve en las ventanas
    rng = random.Random(9)
    for i in range(16):
        wx = (96, 134)[i % 2]
        x = wx + 1 + rng.randrange(19)
        y = 40 + (rng.randrange(58) + t * 7) % 58
        img.putpixel((x, int(y)), hex_rgb(SNOWC))
    # velas
    for k, cx in enumerate((154, 174)):
        fl = (frame // 3 + k) % 3
        d.point((cx, 155), fill=WARM)
        d.point((cx + (fl == 1), 154), fill='#ffe9a8' if fl else WARM)
        if fl == 2:
            d.point((cx, 153), fill=WARM)
    # cabezas de la gente: miran al altar; se mecen con la música (listen)
    for i, (x, y) in enumerate(PEW_HEADS):
        sway = round(listen * math.sin(t * math.pi / 0.96 * 2 + i * 0.7))
        hx, hy = x + 4 + sway, y
        d.ellipse((hx - 4, hy - 4, hx + 4, hy + 4), fill=INK)
        d.ellipse((hx - 3, hy - 3, hx + 3, hy + 3), fill='#e6e3dc')
        d.point((hx + 2, hy), fill=INK)
        if i % 3 == 0:
            d.line((hx - 3, hy - 4, hx + 3, hy - 4), fill='#6b4a2e')   # pañuelo/sombrero
    for y in (176, 192):                         # respaldo delante de las cabezas
        rect(d, (0, y + 4, 80, y + 10), WOOD, INK)
        d.line((1, y + 5, 79, y + 5), fill=WOOD_L)
    if organ_q is not None:
        u = ease(seg(t, organ_q, organ_q + 0.25))
        y = round(44 - 8 * (1 - u) + (2 * math.sin((t - organ_q) * 6) if t > organ_q + 0.25 else 0))
        draw_label(d, (32, y), '?', TEAL, 3, True, G)


def duo(cast, t, frame, mohr, grub):
    """mohr/grub: dict con hands, look, lean, expr."""
    pm = cast.actor(MOHR_HIP, look=mohr.get('look', -1), hands=mohr.get('hands'), lean=mohr.get('lean', 0.0),
                    expr=mohr.get('expr', 'neutral'), blink=blink_at(t), acc='collar', guitar=True)
    pg = None
    if grub is not None:
        pg = cast.actor(GRUB_HIP, look=grub.get('look', -1), hands=grub.get('hands'), lean=grub.get('lean', 0.0),
                        expr=grub.get('expr', 'neutral'), blink=blink_at(t, 1.4), acc='scarf')
    return pm, pg


def mouth_pos(p):
    return (p['head'][0] * 2 - 8, p['head'][1] * 2 + 4)


def guitar_pos(p, look=-1):
    return ((p['shoulder'][0] + 2 * look) * 2, (p['shoulder'][1] + 9.5) * 2)


def playing_hands(t, times, u=1.0):
    r = (STRUM_R[0], STRUM_R[1] + strum_dy(t, times))
    return {'right': blend_hand(IDLE_R, r, u), 'left': blend_hand(IDLE_L, FRET_L, u)}


def shot_hook(t, frame):
    img = church_bg()
    church_dynamic(img, t, frame, organ_q=EV['q-pop'] if t >= EV['q-pop'] else None)
    up = ease(seg(t, 0.15, 0.8)) * (1 - ease(seg(t, 5.6, 5.9)))
    hands = playing_hands(t, STRUM_HOOK, up)
    shrug = ease(seg(t, 5.7, 6.1)) - ease(seg(t, 6.5, 6.9))
    if t >= 5.6:
        hands = {'right': blend_hand(hands['right'], SHRUG_R, shrug), 'left': blend_hand(hands['left'], SHRUG_L, shrug)}
    lean = 0.10 * (ease(seg(t, 5.2, 5.45)) - ease(seg(t, 5.9, 6.3)))
    expr = 'happy' if 1.0 <= t < 5.2 else ('shock' if t < 5.7 and t >= 5.2 else 'neutral')
    cast = Cast()
    pm, _ = duo(cast, t, frame, dict(hands=hands, lean=lean, expr=expr), None)
    stage = cast.paste(img)
    rising_notes(stage, guitar_pos(pm), t, STRUM_HOOK + [4.2, 4.34], TEAL, drift=-1)
    return stage


# ---------------------------------------------------------------- pueblo nevado (exterior): pueblo y título
CHURCH_X0 = 108
DOOR = (150, 160, 168, FLOOR)
HANDLE = (152, 176)


def village_bg():
    if 'village' in _cache:
        return _cache['village'].copy()
    img = Image.new('RGB', (W, H), NIGHT)
    bayer_gradient(img, 0, FLOOR, hex_rgb('#0b1022'), hex_rgb('#26305a'))
    rng = random.Random(33)
    for i in range(46):
        x, y = rng.randrange(W), rng.randrange(0, 110)
        img.putpixel((x, y), hex_rgb('#8f94b5' if i % 3 else CREAM))
    d = ImageDraw.Draw(img)
    # Alpes
    for x in range(W):
        y = int(150 - 26 * abs(math.sin(x * 0.035 + 0.6)) - 8 * abs(math.sin(x * 0.11)))
        d.line((x, y, x, 176), fill='#2b3556')
        if (x * 7) % 5 < 2:
            d.point((x, y), fill='#c9d2e4')
        d.point((x, y + 1), fill='#9aa7c4')
    # casitas del pueblo con ventanas encendidas
    for hx, hw, hh in ((0, 30, 24), (34, 26, 18), (64, 30, 28)):
        top = 186 - hh
        rect(d, (hx, top, hx + hw, 196), '#3b3048', INK)
        d.polygon([(hx - 3, top), (hx + hw // 2, top - 12), (hx + hw + 3, top)], fill='#d7dde8', outline=INK)
        rect(d, (hx + 8, top + 7, hx + 13, top + 12), WARM)
    # iglesia de San Nicolás: nave + torre con campana
    rect(d, (CHURCH_X0, 140, 178, FLOOR), '#6f6680', INK)
    d.polygon([(CHURCH_X0 - 4, 140), (143, 116), (182, 140)], fill='#d7dde8', outline=INK)
    rect(d, (CHURCH_X0 + 6, 64, CHURCH_X0 + 30, 140), '#7a7090', INK)
    d.polygon([(CHURCH_X0 + 3, 64), (CHURCH_X0 + 18, 34), (CHURCH_X0 + 33, 64)], fill='#3f5a52', outline=INK)
    rect(d, (CHURCH_X0 + 17, 26, CHURCH_X0 + 18, 34), GOLD)
    rect(d, (CHURCH_X0 + 14, 28, CHURCH_X0 + 21, 29), GOLD)
    rect(d, (CHURCH_X0 + 11, 74, CHURCH_X0 + 25, 96), '#1c1a28')        # campanario
    d.ellipse((CHURCH_X0 + 11, 68, CHURCH_X0 + 25, 80), fill='#1c1a28')
    rect(d, (DOOR[0] - 2, DOOR[1] - 2, DOOR[2] + 2, DOOR[3]), '#4a4362')
    # suelo de nieve
    rect(d, (0, FLOOR, W - 1, H - 1), SNOWC)
    d.line((0, FLOOR, W - 1, FLOOR), fill=WHITE)
    for _ in range(160):
        d.point((rng.randrange(W), rng.randrange(FLOOR + 2, H)), fill='#c3cad8')
    _cache['village'] = img
    return img.copy()


def church_window(img, glow):
    d = ImageDraw.Draw(img)
    for wx in (126, 162):
        rect(d, (wx, 150, wx + 8, 166), WARM if glow > 0.5 else '#2a2840', INK)
        if glow > 0.5:
            d.line((wx + 4, 151, wx + 4, 165), fill='#c98f3a')


def bell(img, t, ring_at):
    cx, cy = CHURCH_X0 + 18, 76
    a = 0.0
    if t >= ring_at:
        a = 0.45 * math.exp(-(t - ring_at) * 1.2) * math.sin((t - ring_at) * 9)
    tip = (cx + 9 * math.sin(a), cy + 9 * math.cos(a))
    px_line(img, cx, cy, round(tip[0]), round(tip[1]), GOLD)
    d = ImageDraw.Draw(img)
    bx, by = round(tip[0]), round(tip[1])
    d.polygon([(bx - 4, by + 4), (bx - 2, by - 3), (bx + 2, by - 3), (bx + 4, by + 4)], fill=GOLD, outline='#8a6a20')
    d.point((bx, by + 5), fill='#8a6a20')
    if t >= ring_at and t < ring_at + 1.0 and (frame_of(t) // 3) % 2 == 0:
        for s in (-1, 1):
            px_line(img, cx + s * 16, cy - 2, cx + s * 19, cy - 5, CREAM)
            px_line(img, cx + s * 16, cy + 4, cx + s * 19, cy + 5, CREAM)


def frame_of(t):
    return int(round(t * FPS))


def sign(img, t):
    d = ImageDraw.Draw(img)
    rect(d, (8, 96, 11, FLOOR), WOOD_D)                  # poste
    rect(d, (4, 98, 80, 112), WOOD, INK)
    d.line((5, 99, 79, 99), fill=WOOD_L)
    draw_label(d, (9, 101), '24 DIC 1818', CREAM, 1, True, G)
    if t >= 10.05:
        u = ease(seg(t, 10.05, EV['sign-drop']))
        y = round(lerp(98, 116, u))
        for x in (12, 70):
            d.line((x, 112, x, y), fill='#c7cbd2')
        rect(d, (6, y, 76, y + 12), WOOD_D, INK)
        d.line((7, y + 1, 75, y + 1), fill=WOOD)
        draw_label(d, (14, y + 2), 'OBERNDORF', CREAM, 1, True, G)


def footprints(img, upto_t):
    d = ImageDraw.Draw(img)
    for n in range(0, VW_N + 1):
        if VW_T0 + n * VW_T <= upto_t:
            x = round(2 * (VW_X0 + n * WALK_L))
            d.line((x - 2, FLOOR + 2, x + 1, FLOOR + 2), fill='#9aa7c4')


def shot_village(t, frame):
    img = village_bg()
    church_window(img, 1.0)
    bell(img, t, EV['bell-1'])
    sign(img, t)
    footprints(img, t)
    d = ImageDraw.Draw(img)
    # puerta: se abre y sale luz cálida
    open_u = ease(seg(t, EV['door-open'] - 0.1, EV['door-open'] + 0.45))
    rect(d, DOOR, WARM if open_u > 0 else '#5a3e2e', INK)
    if open_u > 0:
        for k in range(int(10 * open_u)):
            d.line((DOOR[0] - k, FLOOR + 1 + k // 2, DOOR[2], FLOOR + 1 + k // 2), fill='#f3dca0')
    dw = round((DOOR[2] - DOOR[0]) * (1 - 0.8 * open_u))
    rect(d, (DOOR[2] - dw, DOOR[1], DOOR[2], DOOR[3]), '#5a3e2e', INK)
    if open_u < 0.3:
        d.point(HANDLE, fill=GOLD)
    cast = Cast()
    wt = t - VW_T0
    hip, feet, hands, knees = walk_state(VW_X0, max(0.0, wt), VW_N, step_t=VW_T)
    done = wt >= VW_N * VW_T
    if done:
        knees = None
        grip = reach(hip, 1, (HANDLE[0] - 1, HANDLE[1]))
        u = ease(seg(t, 11.35, 11.8))
        hands = {'right': blend_hand(IDLE_R, grip, u), 'left': IDLE_L}
        if t >= EV['door-open']:     # empuja la puerta y suelta la manija
            hands['right'] = blend_hand(grip, IDLE_R, ease(seg(t, EV['door-open'] + 0.15, EV['door-open'] + 0.5)))
    cast.actor(hip, look=1, hands=hands, feet=feet, knees=knees, acc='collar',
               expr='happy' if t >= EV['door-open'] else 'neutral', blink=blink_at(t))
    stage = cast.paste(img)
    falling_snow(stage, t)
    return stage


# ---------------------------------------------------------------- cuarto de Mohr: la letra de 1816
DESK = (112, 160, 172, FLOOR)
KNOB0 = (132, 169)
LETTER_HIP = (57.0, HIP_Y)


def room_bg():
    if 'room' in _cache:
        return _cache['room'].copy()
    img = Image.new('RGB', (W, H), '#3f3044')
    px = img.load()
    rng = random.Random(6)
    for y in range(FLOOR):
        for x in range(W):
            r = rng.random()
            if r < 0.035:
                px[x, y] = hex_rgb('#4b3a50')
            elif r < 0.06:
                px[x, y] = hex_rgb('#352838')
    d = ImageDraw.Draw(img)
    rect(d, (0, FLOOR, W - 1, H - 1), '#3a2a22')
    d.line((0, FLOOR, W - 1, FLOOR), fill='#8b7360')
    for y in range(FLOOR + 8, H, 12):
        d.line((0, y, W - 1, y), fill='#4a3628')
    # ventanita con nieve
    rect(d, (22, 56, 64, 104), '#5a4a5e')
    rect(d, (25, 59, 61, 101), NIGHT)
    d.line((43, 59, 43, 101), fill='#5a4a5e')
    d.line((25, 80, 61, 80), fill='#5a4a5e')
    # estante con libros
    rect(d, (84, 70, 150, 73), WOOD_D)
    for i, x in enumerate(range(88, 140, 6)):
        rect(d, (x, 56 + (i % 3), x + 4, 69), ('#7d3b52', '#2f5fa8', '#4f7a4a', '#b8862e')[i % 4], INK)
    # escritorio con cajón
    rect(d, (DESK[0], DESK[1], DESK[2], DESK[1] + 3), WOOD_L, INK)
    rect(d, (DESK[0] + 2, DESK[1] + 4, DESK[0] + 5, FLOOR), WOOD_D)
    rect(d, (DESK[2] - 5, DESK[1] + 4, DESK[2] - 2, FLOOR), WOOD_D)
    rect(d, (DESK[0] + 2, DESK[1] + 3, DESK[2] - 2, DESK[1] + 16), WOOD, INK)
    # vela sobre el escritorio
    rect(d, (160, 150, 161, 159), CREAM)
    _cache['room'] = img
    return img.copy()


def shot_letter(t, frame):
    img = room_bg()
    d = ImageDraw.Draw(img)
    falling_snow(img, t, 59, 101, n=10, seed=5)
    rect(d, (25, 59, 61, 61), NIGHT)
    fl = (frame // 3) % 3
    d.point((160 + (fl == 1), 148), fill=WARM)
    d.point((160, 149), fill='#ffe9a8')
    # cajón: se abre hacia el actor
    pull = ease(seg(t, EV['drawer-open'], EV['drawer-open'] + 0.45))
    dx = -round(8 * pull)
    rect(d, (116 + dx, 164, 148 + dx, 174), WOOD_L if pull else WOOD, INK)
    knob = (KNOB0[0] + dx, KNOB0[1])
    d.point(knob, fill=GOLD)
    d.point((knob[0] - 1, knob[1]), fill=GOLD)
    has_paper_in_drawer = pull > 0.5 and t < EV['paper-grab']
    if has_paper_in_drawer:
        rect(d, (118 + dx, 163, 128 + dx, 164), PAPER)
    look = -1 if t < 13.05 else 1
    lean = 0.14 * (ease(seg(t, 13.9, 14.3)) - ease(seg(t, 16.0, 16.4)))
    lean += 0.10 * (ease(seg(t, 15.3, 15.55)) - ease(seg(t, 15.75, 16.1)))
    hip = LETTER_HIP
    hands = None
    if look == 1:
        k_reach = reach(hip, 1, (knob[0] + 1, knob[1]), lean)
        paper_in = reach(hip, 1, (120, 163), lean)
        r = blend_hand(IDLE_R, k_reach, ease(seg(t, 13.9, EV['drawer-open'])))
        if t >= 15.1:
            r = blend_hand(k_reach, paper_in, ease(seg(t, 15.1, 15.55)))
        held_c = (7, 1)
        held_r, held_l = (held_c[0] + 6.5, held_c[1]), (held_c[0] - 6.5, held_c[1])
        lu = ease(seg(t, EV['paper-grab'], 16.25))
        if t >= EV['paper-grab']:
            r = blend_hand(paper_in, held_r, lu)
        left = blend_hand(IDLE_L, held_l, ease(seg(t, 15.9, 16.25)))
        nod = 0.05 * math.sin(max(0.0, t - 17.0) * 7) * (1 if 17.0 <= t < 17.6 else 0)
        hands = {'right': r, 'left': left}
        lean += nod
    cast = Cast()
    p = cast.actor(hip, look=look, hands=hands, lean=lean, acc='collar',
                   expr='happy' if t >= 17.0 else 'neutral', blink=blink_at(t))
    stage = cast.paste(img)
    if look == 1 and t >= EV['paper-grab']:
        hr = (p['right_hand'][0] * 2, p['right_hand'][1] * 2)
        if t < 16.25:   # papel en la mano derecha mientras sube
            rect(ImageDraw.Draw(stage), (round(hr[0]) - 8, round(hr[1]) - 6, round(hr[0]), round(hr[1]) + 4), PAPER, INK)
        else:           # abierto entre las dos manos
            hl = (p['left_hand'][0] * 2, p['left_hand'][1] * 2)
            ds = ImageDraw.Draw(stage)
            x0, x1 = round(hl[0]) - 1, round(hr[0]) + 1
            y0 = round((hl[1] + hr[1]) / 2) - 8
            rect(ds, (x0, y0, x1, y0 + 17), PAPER, INK)
            if t < EV['year-1816']:
                for yy in (y0 + 4, y0 + 8, y0 + 12):
                    ds.line((x0 + 3, yy, x1 - 3 - (yy % 3) * 2, yy), fill='#b9a57c')
            else:
                ds.line((x0 + 3, y0 + 14, x1 - 4, y0 + 14), fill='#b9a57c')
                draw_label(ds, ((x0 + x1) // 2 - 11, y0 + 3), '1816', '#553823', 1, False, G)
                if t < EV['year-1816'] + 0.4:
                    sparkle(stage, x1 + 3, y0 - 2, 2, CREAM)
            for hand in (hl, hr):     # dedos por delante del papel: contacto visible
                ds.rectangle((round(hand[0]) - 1, round(hand[1]) - 1, round(hand[0]), round(hand[1])), fill=WHITE)
    return stage


# ---------------------------------------------------------------- coro alto con el órgano: entrega y mito
GRUBER_LOFT = (50.0, HIP_Y)
KEYS = (104, 160, 150, 166)
BELLOWS = (148, 184, 176, FLOOR)


def loft_bg():
    if 'loft' in _cache:
        return _cache['loft'].copy()
    img = Image.new('RGB', (W, H), STONE)
    px = img.load()
    rng = random.Random(12)
    for y in range(FLOOR):
        for x in range(W):
            r = rng.random()
            if r < 0.035:
                px[x, y] = hex_rgb(STONE_L)
            elif r < 0.06:
                px[x, y] = hex_rgb(STONE_D)
    d = ImageDraw.Draw(img)
    # piso de tablas
    rect(d, (0, FLOOR, W - 1, H - 1), '#4a3426')
    d.line((0, FLOOR, W - 1, FLOOR), fill='#9a7a5e')
    for y in range(FLOOR + 9, H, 11):
        d.line((0, y, W - 1, y), fill='#3a281c')
    # caja del órgano y tubos
    rect(d, (96, 30, 179, 160), WOOD_D, INK)
    d.polygon([(96, 30), (138, 12), (179, 30)], fill=WOOD, outline=INK)
    for i, x in enumerate(range(102, 176, 7)):
        top = 40 + abs(i - 5) * 5
        rect(d, (x, top, x + 4, 128), PIPE)
        d.line((x, top, x, 128), fill=PIPE_L)
        rect(d, (x + 1, 116, x + 3, 119), PIPE_D)
    rect(d, (96, 128, 179, 160), WOOD, INK)
    # teclado (consola)
    rect(d, (KEYS[0] - 2, KEYS[1] - 2, KEYS[2] + 2, KEYS[3] + 3), WOOD_D, INK)
    rect(d, (KEYS[0], KEYS[1], KEYS[2], KEYS[3]), '#efe9d8')
    for x in range(KEYS[0] + 3, KEYS[2], 4):
        d.line((x, KEYS[1], x, KEYS[1] + 3), fill=INK)
    rect(d, (100, 166, 104, FLOOR), WOOD_D)
    # fuelles (de cuero) abajo a la derecha
    rect(d, BELLOWS, '#7a5a40', INK)
    for y in range(BELLOWS[1] + 3, BELLOWS[3], 4):
        d.line((BELLOWS[0] + 1, y, BELLOWS[2] - 1, y), fill='#553823')
    # baranda del coro, a la izquierda
    rect(d, (0, 176, 40, 180), WOOD, INK)
    for x in range(2, 40, 6):
        d.line((x, 181, x, FLOOR - 1), fill=WOOD_D)
    _cache['loft'] = img
    return img.copy()


def shot_handoff(t, frame):
    img = loft_bg()
    cast = Cast()
    # Mohr entra caminando con la letra en la mano
    wt = t - HW_T0
    mhip, feet, mhands, knees = walk_state(HW_X0, max(0.0, wt), HW_N, step_t=HW_T)
    walking_done = wt >= HW_N * HW_T
    give_at, xfer = 20.05, EV['paper-handoff']
    meet = ((mhip[0] + GRUBER_LOFT[0]) / 2 * 2, 158)       # punto de entrega (lógico)
    carry = (4, 11)
    m_r = carry
    if walking_done:
        knees = None
        m_r = blend_hand(carry, reach(mhip, 1, meet), ease(seg(t, give_at, xfer)))
        m_r = blend_hand(m_r, IDLE_R, ease(seg(t, 20.9, 21.3)))
    mhands = dict(mhands)
    mhands['right'] = m_r
    # Gruber con la mano en el teclado; se da vuelta al oír su nombre
    g_look = 1 if t < 19.75 else -1
    if g_look == 1:
        keys = reach(GRUBER_LOFT, 1, (114, 160))
        g_hands = {'right': blend_hand(keys, IDLE_R, ease(seg(t, 19.4, 19.7))), 'left': IDLE_L}
        g_expr = 'neutral'
    else:
        take = reach(GRUBER_LOFT, -1, meet)
        read = (7, 3)
        r = blend_hand(IDLE_R, take, ease(seg(t, 20.15, xfer)))
        r = blend_hand(r, read, ease(seg(t, 20.75, 21.1)))
        finger = (5, -10)
        l = blend_hand(IDLE_L, finger, ease(seg(t, EV['bulb'], EV['bulb'] + 0.3)))
        g_hands = {'right': r, 'left': l}
        g_expr = 'happy' if t >= EV['bulb'] else ('shock' if t >= 19.75 and t < 20.1 else 'neutral')
    cast.actor(mhip, look=1, hands=mhands, feet=feet, knees=knees, acc='collar',
               expr='happy' if t >= 21.3 else 'neutral', blink=blink_at(t))
    pg = cast.actor(GRUBER_LOFT, look=g_look, hands=g_hands, acc='scarf', expr=g_expr, blink=blink_at(t, 1.4))
    pm_hand = None
    stage = cast.paste(img)
    ds = ImageDraw.Draw(stage)
    # el papel: en la mano de Mohr hasta xfer, después en la de Gruber
    # (recalcula las manos con las mismas poses que acaba de dibujar)
    from b7_pixel_primitives import make_pose as _mp
    pm = _mp(mhip, look=1, feet=feet, hand_offsets=mhands, knee_bends=knees)
    holder = pm['right_hand'] if t < xfer else pg['right_hand']
    hx, hy = round(holder[0] * 2), round(holder[1] * 2)
    rect(ds, (hx - 4, hy - 7, hx + 4, hy + 3), PAPER, INK)
    ds.line((hx - 2, hy - 4, hx + 2, hy - 4), fill='#b9a57c')
    ds.line((hx - 2, hy - 1, hx + 1, hy - 1), fill='#b9a57c')
    ds.rectangle((hx - 1, hy - 1, hx, hy), fill=WHITE)
    if t >= EV['bulb']:          # lamparita: ¡una melodía!
        u = ease(seg(t, EV['bulb'], EV['bulb'] + 0.2))
        bx, by = round(pg['head'][0] * 2), round(pg['head'][1] * 2 - 20 - 4 * u)
        px_circle(stage, bx, by, 4, fill=WARM if (frame // 3) % 2 or t > 21.9 else '#fff2b0', outline=INK)
        rect(ds, (bx - 2, by + 4, bx + 2, by + 6), '#9aa4b2')
        if t < EV['bulb'] + 0.5:
            sparkle(stage, bx + 8, by - 4, 2, CREAM)
        rising_notes(stage, (bx + 6, by + 2), t, [21.7, 22.0], GOLD, drift=1, life=1.0)
    return stage


# ---------------------------------------------------------------- dueto en la iglesia
def shot_duet(t, frame):
    img = church_bg()
    listen = ease(seg(t, 23.9, 24.6))
    church_dynamic(img, t, frame, listen=listen)
    up = ease(seg(t, 22.6, 23.4))
    hands = playing_hands(t, STRUM_DUET + [26.2], up)
    sing_m = t >= 23.78 and (frame // 5) % 3 != 2
    sing_g = t >= 23.78 and (frame // 6) % 3 != 1
    g_r = blend_hand(IDLE_R, (1.5, 5.0), ease(seg(t, 27.3, 27.6)))         # mano al pecho: voz grave
    g_look = 1 if 23.0 <= t < 23.5 else -1                                   # mira a Mohr y asiente
    g_lean = -0.08 * ease(seg(t, 27.4, 27.7)) * (1 if t < 28.8 else 1 - ease(seg(t, 28.8, 29.1)))
    cast = Cast()
    pm, pg = duo(cast, t, frame,
                 dict(hands=hands, expr='shock' if sing_m else 'happy', lean=0.04 * strum_dy(t, [26.2])),
                 dict(hands={'right': g_r}, look=g_look, lean=g_lean,
                      expr='shock' if sing_g else ('happy' if t >= 23.5 else 'neutral')))
    stage = cast.paste(img)
    rising_notes(stage, guitar_pos(pm), t, STRUM_DUET + [26.2, 26.35, 26.5], TEAL)
    rising_notes(stage, mouth_pos(pm), t, [24.0, 25.0], CREAM, life=1.1)
    gstarts = [24.4, 25.5] + [27.45, 27.75, 28.05, 28.35]
    rising_notes(stage, mouth_pos(pg), t, gstarts, GOLD, big=True, life=1.6)
    if 26.1 <= t < 27.3:
        out, _ = zoom2(stage, 104, 177)
        return out
    if t >= 27.3:
        out, _ = zoom2(stage, 140, 177)
        return out
    return stage


# ---------------------------------------------------------------- título "Noche de Paz"
TITLE_WORDS = (('NOCHE', 30.5), ('DE', 31.12), ('PAZ', 31.26))


def shot_title(t, frame):
    img = village_bg()
    glow = ease(seg(t, EV['window-glow'], EV['window-glow'] + 0.2))
    church_window(img, glow)
    bell(img, t, EV['bell-2'])
    d = ImageDraw.Draw(img)
    rect(d, DOOR, '#5a3e2e', INK)
    d.point(HANDLE, fill=GOLD)
    if glow > 0:
        rising_notes(img, (130, 148), t, [29.5, 29.9, 30.3, 30.7, 31.1, 31.5], GOLD, drift=-1, life=1.6)
        rising_notes(img, (166, 148), t, [29.7, 30.1, 30.5, 30.9, 31.3], TEAL, drift=1, life=1.6)
    # título: cada palabra aparece cuando se dice
    full = 'NOCHE DE PAZ'
    w, _ = text_size(full, 2, G)
    x0 = (W - w) // 2
    shown = ''
    for word, t0 in TITLE_WORDS:
        if t >= t0:
            shown = (shown + ' ' + word).strip()
    if shown:
        rect(d, (x0 - 6, 98, x0 + w + 6, 124), NAVY, '#232b3d')
        draw_label(d, (x0, 103), shown, CREAM, 2, True, G)
    falling_snow(img, t, seed=8)
    return img


# ---------------------------------------------------------------- mito del órgano roto (relato) y "sin pruebas"
KID_HIP = (30.0, HIP_Y)
CRACK = [(128, 34), (124, 50), (132, 64), (122, 82), (130, 100), (121, 120), (127, 140)]
LEAN_GUITAR = (14, 182)


def leaning_guitar(img):
    d = ImageDraw.Draw(img)
    d.line((14, 158, 18, 188), fill=GUIT_D)                      # mástil apoyado en la baranda
    rect(d, (12, 155, 15, 158), GUIT_D)
    d.ellipse((10, 186, 26, 205), fill=GUIT, outline=INK)
    d.ellipse((12, 182, 22, 194), fill=GUIT, outline=INK)
    d.point((18, 195), fill=INK)
    d.point((19, 195), fill=INK)


def mice(img, t, frame, leave_at=None):
    d = ImageDraw.Draw(img)
    for k, (t0, x0) in enumerate(((EV['mouse-1'], 154), (EV['mouse-2'], 166))):
        if t < t0 - 0.2:
            continue
        x = x0 - round(6 * (1 - ease(seg(t, t0 - 0.2, t0))))
        if leave_at is not None and t >= leave_at:
            x += round((70 + k * 10) * ease(seg(t, leave_at + k * 0.08, leave_at + 0.6)))
            if x > W + 6:
                continue
        nib = (frame // 2) % 2 if (leave_at is None or t < leave_at) else 0
        y = 203
        rect(d, (x - 3, y - 2, x + 2, y + 1), '#8d8a96', INK)
        rect(d, (x - 5 + nib, y - 3, x - 3 + nib, y - 1), '#8d8a96', INK)
        d.point((x - 4 + nib, y - 4), fill='#c7a0a8')
        d.point((x - 5 + nib, y - 2), fill=INK)
        d.line((x + 3, y, x + 6, y - 2), fill='#c7a0a8')
        if leave_at is None or t < leave_at:
            for hole in range(k + 1):
                d.point((BELLOWS[0] + 3 + hole * 3 + k * 10, BELLOWS[1] + 10), fill=INK)


def draw_crack(img, u):
    n = len(CRACK) - 1
    for i in range(n):
        v = clamp(u * n - i)
        if v <= 0:
            break
        a, b = CRACK[i], CRACK[i + 1]
        e = lerp2(a, b, v)
        px_line(img, a[0], a[1], round(e[0]), round(e[1]), INK)
        px_line(img, a[0] + 1, a[1], round(e[0]) + 1, round(e[1]), '#1b1210')


def shot_myth(t, frame):
    img = loft_bg()
    leaning_guitar(img)
    if t >= EV['organ-crack']:
        draw_crack(img, seg(t, EV['organ-crack'], EV['organ-crack'] + 0.35))
    mice(img, t, frame)
    cast = Cast()
    look = 1 if t < 35.3 else -1
    if look == 1:
        hand = blend_hand(IDLE_R, point_to(KID_HIP, 1, (126, 90)), ease(seg(t, 32.25, 32.7)))
        if t >= 34.0:
            hand = blend_hand(hand, point_to(KID_HIP, 1, (160, 196)), ease(seg(t, 34.3, 34.6)))
        hands = {'right': hand}
        expr = 'shock' if 34.1 <= t < 34.6 else 'neutral'
    else:
        hands = {'right': blend_hand(IDLE_R, point_to(KID_HIP, -1, LEAN_GUITAR), ease(seg(t, 35.35, 35.7)))}
        expr = 'neutral'
    cast.actor(KID_HIP, look=look, hands=hands, acc='beanie', expr=expr, blink=blink_at(t, 0.8))
    stage = cast.paste(img)
    # relato: tono sepia ("se contó")
    return sepia(stage, 0.55 * ease(seg(t, 31.9, 32.3)))


def shot_no_proof(t, frame):
    img = loft_bg()
    leaning_guitar(img)
    fade = ease(seg(t, 36.45, 37.0))
    if fade < 1:     # la grieta se borra de abajo hacia arriba
        draw_crack(img, 1 - fade)
    mice(img, t, frame, leave_at=36.45)
    cast = Cast()
    recoil = ease(seg(t, EV['stamp'], EV['stamp'] + 0.12)) - ease(seg(t, 37.3, 37.6))
    shrug = ease(seg(t, 37.45, 37.85))
    hand_r = blend_hand(point_to(KID_HIP, -1, LEAN_GUITAR), IDLE_R, ease(seg(t, 36.3, 36.7)))
    hands = {'right': blend_hand(hand_r, SHRUG_R, shrug), 'left': blend_hand(IDLE_L, SHRUG_L, shrug)}
    look = -1 if t < 36.6 else 1
    cast.actor(KID_HIP, look=look, hands=hands, lean=-0.12 * recoil, acc='beanie',
               expr='shock' if 37.04 <= t < 37.5 else ('happy' if t >= 37.6 else 'neutral'), blink=blink_at(t, 0.8))
    stage = cast.paste(img)
    stage = sepia(stage, 0.55 * (1 - fade))
    if t >= EV['stamp']:
        u = ease(seg(t, EV['stamp'] - 0.02, EV['stamp'] + 0.08))
        d = ImageDraw.Draw(stage)
        txt = 'SIN PRUEBAS'
        w, h = text_size(txt, 2, G)
        x0 = (W - w) // 2
        grow = round(6 * (1 - u))
        rect(d, (x0 - 7 - grow, 74 - grow, x0 + w + 7 + grow, 74 + h + 10 + grow), '#2a1416', RED)
        d.rectangle((x0 - 5 - grow, 76 - grow, x0 + w + 5 + grow, 74 + h + 8 + grow), outline=RED)
        draw_label(d, (x0, 79), txt, '#e06a58', 2, True, G)
        if t < EV['stamp'] + 0.15:     # golpe: sacudida de 1 px
            stage = stage.transform(stage.size, Image.Transform.AFFINE, (1, 0, 1 - 2 * (frame % 2), 0, 1, 0),
                                    resample=Image.Resampling.NEAREST, fillcolor=STONE)
    return stage


# ---------------------------------------------------------------- lo que sí sabemos / pregunta / final
def shot_truth(t, frame):
    img = church_bg()
    church_dynamic(img, t, frame, listen=1.0)
    hands = playing_hands(t, STRUM_TRUTH + [40.6], ease(seg(t, 38.15, 38.4)))
    voices = t >= 41.44
    sing_m = (t >= 38.3 and (frame // 5) % 3 != 2) or voices
    sing_g = (t >= 39.0 and (frame // 6) % 3 != 1) or voices
    cast = Cast()
    pm, pg = duo(cast, t, frame, dict(hands=hands, expr='shock' if sing_m else 'happy'),
                 dict(hands={'right': (1.5, 5.0)}, expr='shock' if sing_g else 'happy',
                      lean=-0.06 * ease(seg(t, 41.44, 41.7))))
    stage = cast.paste(img)
    rising_notes(stage, guitar_pos(pm), t, STRUM_TRUTH + [40.6, 40.75, 40.9], TEAL)
    rising_notes(stage, mouth_pos(pm), t, [41.44, 41.75], CREAM, life=1.2)
    rising_notes(stage, mouth_pos(pg), t, [39.1, 40.0, 41.5, 41.8], GOLD, big=True, life=1.5)
    if t >= 40.4:
        out, _ = zoom2(stage, 122, 177)
        return out
    return stage


def question_stage(t, frame):
    img = church_bg()
    church_dynamic(img, t, frame, listen=1.0 - ease(seg(t, 42.4, 43.0)))
    stop = ease(seg(t, 42.45, 42.75))
    base = playing_hands(t, STRUM_TRUTH)
    shrug = ease(seg(t, 42.9, 43.35)) - ease(seg(t, 44.6, 45.2))
    play_back = ease(seg(t, 45.2, 45.7))
    look = -1 if t < 42.75 else 1
    if look == 1:
        hands = {'right': blend_hand(blend_hand(IDLE_R, SHRUG_R, shrug), (STRUM_R[0], STRUM_R[1] + strum_dy(t, [47.4])), play_back),
                 'left': blend_hand(blend_hand(IDLE_L, SHRUG_L, shrug), FRET_L, play_back)}
    else:
        hands = {'right': blend_hand(base['right'], IDLE_R, stop), 'left': blend_hand(base['left'], IDLE_L, stop)}
    g_look = -1 if t < 43.1 else 1
    nod = 0.06 * math.sin((t - 47.55) * 9) if 47.55 <= t < 47.9 else 0.0
    cast = Cast()
    pm, pg = duo(cast, t, frame, dict(hands=hands, look=look, expr='happy' if t >= 43.35 else 'neutral',
                                      lean=0.05 * shrug),
                 dict(hands={'right': IDLE_R}, look=g_look, expr='happy', lean=nod))
    stage = cast.paste(img)
    if t >= 47.4:
        rising_notes(stage, ((pm['shoulder'][0] + 2) * 2, (pm['shoulder'][1] + 9.5) * 2), t, [47.4], TEAL, drift=1)
    if t >= END_SPEECH:      # final en plano abierto: la reflexión no tapa las caras
        return stage
    out, _ = zoom2(stage, 122, 177)
    return out


def shot_question(t, frame):
    return question_stage(t, frame)


ENDING = EndingPlan(lines=('A VECES ALCANZA', 'CON DOS VOCES.'), start_frame=round(END_SPEECH * FPS),
                    fps=Fraction(FPS, 1), frames_per_character=2, canvas=(W, H), font_scale=1,
                    line_y=(40, 54), margin=20)


def shot_ending(t, frame):
    img = question_stage(t, frame)
    dim = Image.new('RGB', (W, H), '#0b0d16')
    img = Image.blend(img, dim, 0.35 * ease(seg(t, END_SPEECH, END_SPEECH + 0.5)))
    ImageDraw.Draw(img).rectangle((22, 33, 157, 68), fill=NAVY, outline='#232b3d')
    img = ENDING.draw(img, frame)
    return Image.blend(img, Image.new('RGB', (W, H), '#000000'), ease(seg(t, DUR - 0.7, DUR)))


SHOT_FN = {
    'hook': shot_hook, 'village': shot_village, 'letter': shot_letter, 'handoff': shot_handoff,
    'duet': shot_duet, 'title': shot_title, 'myth': shot_myth, 'no-proof': shot_no_proof,
    'truth': shot_truth, 'question': shot_question, 'ending': shot_ending,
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
    if t < END_SPEECH:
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


def measure_captions():
    """Mide todos los subtítulos con el render real (sin escribir video)."""
    for c in CAPTIONS:
        render_frame(round(((c['start'] + c['end']) / 2) * FPS))
    return CAP_MEASURE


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
            [round(i * DUR / 48, 2) for i in range(48)]
        contact_sheet(sys.argv[2], times)
    elif mode == 'video':
        print(render_video(sys.argv[2]))
