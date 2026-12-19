#!/usr/bin/env python3
"""Renderer local del video v1 2026-12-19 (B7 pixel theater, 9:16 nativo): "El primer vuelo fue más corto que un ala".

Copia de plantillas/B7/render_b7.py (versión del v2-B7 2026-12-16 aprobado): misma
gramática visual (lienzo lógico 180x320, ampliado 6x con vecino más cercano a
1080x1920, 24 fps; actores en capa 90x160 ampliada 2x; escenografía y letra en la
grilla de 1 px; mismo alfabeto, banda y márgenes de subtítulo). Solo cambian
escenas, textos y tiempos. Una sola lista de eventos (EVENTS) alimenta imagen y sonido.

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
                                 draw_caption, make_pose, draw_actor, upscale, limb)
from b7_pure_pixel_kit import px_line, px_circle, hex_rgb, bayer_gradient  # noqa: E402
from b7_reflective_ending import EndingPlan, key_samples  # noqa: E402

FPS = 24
W, H, SCALE = 180, 320, 6
END_SPEECH = 48.3      # empieza el final tipeado (última palabra termina 47.86 s)
DUR = 53.8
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

# ---------------------------------------------------------------- paleta (mañana fría y ventosa en la playa)
SKY_T, SKY_B = '#26324c', '#5d7593'
SEA, SEA_L = '#2c4a66', '#5f86a6'
DUNE, DUNE_D, DUNE_L = '#6b5a3c', '#54462e', '#8a7550'
SAND, SAND_D, SAND_L = '#8c744a', '#6e5a38', '#a88f60'
GRASS = '#5f7046'
WOOD, WOOD_D, WOOD_L = '#7a5236', '#553823', '#9a6e4a'
CLOTH, CLOTH_D = '#efe4c6', '#c9b98f'
NAVY = '#141a28'
GOLD = '#e7b94c'
RED = '#c45a4a'
JET, JET_D, JET_L = '#a9b2c0', '#6d7686', '#d3d9e2'
CLOUD, CLOUD_D = '#8d97ab', '#5b6478'
PROP = '#c9b07a'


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
# Cada evento: id, t (disparo), sfx (archivo de la biblioteca exportada), gain (dB); 'dur' opcional
# recorta un loop (con fundido). Imagen y sonido leen esta misma lista.
WHEAVY, WLIGHT = 'kenney-impact/impactWood_heavy_000.ogg', 'kenney-impact/impactWood_light_000.ogg'
PLANK0, PLANK1 = 'kenney-impact/impactPlank_medium_000.ogg', 'kenney-impact/impactPlank_medium_001.ogg'
SOFT = 'kenney-impact/impactSoft_medium_000.ogg'
AIR1, AIR2, AIR3 = ('rubberduck-general-100-2/sfx100v2_air_01.ogg', 'rubberduck-general-100-2/sfx100v2_air_02.ogg',
                    'rubberduck-general-100-2/sfx100v2_air_03.ogg')
ENGINE = 'rubberduck-general-100-2/sfx100v2_loop_machine_01.ogg'
TICK, POP, OK = 'kenney-interface/tick_001.ogg', 'kenney-interface/glass_002.ogg', 'kenney-interface/confirmation_001.ogg'
CLOTH1, CLOTH2 = 'kenney-rpg/cloth1.ogg', 'kenney-rpg/cloth2.ogg'

# tiempos clave (anclados a audio/words.json)
T_TAKEOFF, T_LAND, T_STOP = 19.14, 21.52, 21.95
T_GUST, T_FLIP, T_BREAK = 37.56, 38.02, 39.30
TALLY = [29.96, 30.22, 30.48, 30.74]
W_TAKEOFF, W_LAND = 31.6, 35.6

EVENTS = [
    dict(id='stamp-1903', t=0.45, sfx=WHEAVY, gain=-12),
    dict(id='wing-arrive', t=2.70, sfx=AIR2, gain=-15),
    dict(id='sign-date', t=6.40, sfx=WLIGHT, gain=-14),
    dict(id='gust-beach', t=9.95, sfx=AIR1, gain=-13),
    dict(id='sign-place', t=10.90, sfx=WHEAVY, gain=-17),
    dict(id='engine-1', t=13.10, sfx=ENGINE, gain=-24, dur=T_STOP - 13.10),
    dict(id='tag-madera', t=15.24, sfx=POP, gain=-17),
    dict(id='tag-tela', t=15.80, sfx=POP, gain=-17),
    dict(id='wing-grip', t=16.70, sfx=CLOTH1, gain=-13),
    dict(id='takeoff', t=T_TAKEOFF, sfx=AIR2, gain=-16),
    dict(id='landing', t=T_LAND, sfx=SOFT, gain=-10),
    dict(id='meter-37', t=24.00, sfx=OK, gain=-16),
    dict(id='jet-arrive', t=24.90, sfx=AIR1, gain=-16),
    dict(id='tip-left', t=26.14, sfx=POP, gain=-15),
    dict(id='tip-right', t=26.62, sfx=POP, gain=-15),
    dict(id='label-4', t=30.96, sfx=OK, gain=-16),
    dict(id='engine-2', t=31.30, sfx=ENGINE, gain=-24, dur=36.0 - 31.30),
    dict(id='w-takeoff', t=W_TAKEOFF, sfx=AIR3, gain=-14),
    dict(id='clock-59', t=33.96, sfx=OK, gain=-17),
    dict(id='meter-260', t=35.72, sfx=OK, gain=-17),
    dict(id='w-landing', t=W_LAND, sfx=SOFT, gain=-12),
    dict(id='gust', t=T_GUST, sfx=AIR1, gain=-9),
    dict(id='flip', t=T_FLIP, sfx=CLOTH2, gain=-11),
    dict(id='tumble-hit', t=38.62, sfx=PLANK0, gain=-11),
    dict(id='tumble-hit2', t=38.95, sfx=PLANK1, gain=-14),
    dict(id='crash', t=T_BREAK, sfx=WHEAVY, gain=-8),
    dict(id='scrap-flap', t=40.40, sfx=CLOTH1, gain=-18),
    dict(id='total-label', t=45.30, sfx=OK, gain=-15),
    dict(id='q-pop', t=47.15, sfx=POP, gain=-13),
]
# cuenta de 12 s del primer vuelo: un tic por segundo contado (acelerado)
for _k in range(1, 13):
    EVENTS.append(dict(id=f'tick12-{_k}', t=round(T_TAKEOFF + (T_LAND - T_TAKEOFF) * _k / 12, 3), sfx=TICK, gain=-14))
# marcas en la arena: el palo toca la arena en cada una
for _k, _t in enumerate(TALLY):
    EVENTS.append(dict(id=f'tally-{_k + 1}', t=_t, sfx=WLIGHT, gain=-17))
# cuenta total: cuatro segmentos del reloj
TOTAL_SEG = [42.90, 43.40, 43.90, 44.40]
for _k, _t in enumerate(TOTAL_SEG):
    EVENTS.append(dict(id=f'seg-{_k + 1}', t=_t, sfx=TICK, gain=-13))

# carrera de Wilbur junto al ala (pie que se apoya = sonido)
RUN_T0, RUN_T, RUN_N = 17.30, 0.30, 7
WALK_L = 8.5
V_PLANE = 2 * WALK_L / RUN_T          # px lógicos/s: el avión rueda a la velocidad de la carrera
for _n in range(1, RUN_N + 1):
    EVENTS.append(dict(id=f'sand-step{_n}', t=round(RUN_T0 + _n * RUN_T, 3),
                       sfx=f'kenney-impact/footstep_snow_00{_n % 4}.ogg', gain=-16))
EVENTS.sort(key=lambda e: e['t'])
EV = {e['id']: e['t'] for e in EVENTS}

SHOTS = [  # id, inicio, fin
    ('hook', 0.0, 6.0), ('beach', 6.0, 12.5), ('launch', 12.5, 18.6), ('flight', 18.6, 24.6),
    ('gag', 24.6, 28.6), ('tally', 28.6, 31.3), ('wilbur', 31.3, 36.1), ('gust', 36.1, 42.1),
    ('total', 42.1, 46.9), ('question', 46.9, END_SPEECH), ('ending', END_SPEECH, DUR),
]

# ---------------------------------------------------------------- subtítulos
CAPTION_GROUPS = [
    'El primer vuelo', 'con motor', 'de la historia', 'fue más corto', 'que las alas', 'de un avión', 'de pasajeros.',
    'Diecisiete', 'de diciembre', 'de mil', 'novecientos tres.',
    'Una playa ventosa', 'en Kitty Hawk,', 'Estados Unidos.',
    'Orville Wright', 'va acostado', 'en un avión', 'de madera y tela.',
    'Su hermano Wilbur', 'corre al lado.',
    'El avión despega', 'y, doce segundos', 'después,', 'aterriza.',
    'Recorrió', 'treinta y siete', 'metros.',
    'Menos que las alas', 'de punta a punta', 'de un avión', 'de pasajeros', 'grande.',
    'Ese día hicieron', 'cuatro vuelos.',
    'En el último,', 'Wilbur voló', 'casi un minuto', 'y unos doscientos', 'sesenta metros.',
    'Pero poco después,', 'una ráfaga', 'volcó el avión', 'y lo rompió.',
    'Nunca más', 'volvió a volar.',
    'El avión', 'que cambió', 'la historia', 'voló, en total,', 'menos de', 'dos minutos.',
    '¿Te hubieras', 'subido?',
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


def frame_of(t):
    return int(round(t * FPS))


def box_label(d, cx, y, txt, scale=2, col=CREAM, bg=NAVY, edge='#232b3d'):
    w, h = text_size(txt, scale, G)
    x0 = int(cx - w / 2)
    rect(d, (x0 - 5, y - 4, x0 + w + 5, y + h + 3), bg, edge)
    draw_label(d, (x0, y), txt, col, scale, True, G)
    return x0, w, h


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
        if abs(lean) < 0.6:   # punta del pie hacia donde mira (perfil legible); acostado no
            for side in ('left', 'right'):
                fx, fy = round(p[side + '_foot'][0]), round(p[side + '_foot'][1])
                self.d.point((fx + 3 * look, fy), fill=WHITE if side == 'left' else '#c7cbd1')
        hx, hy = round(p['head'][0]), round(p['head'][1])
        d = self.d
        if acc == 'beanie':      # narrador: gorro de lana turquesa con pompón (identidad B7 aprobada)
            d.rectangle((hx - 4, hy - 5, hx + 4, hy - 4), fill=TEAL)
            d.line((hx - 4, hy - 3, hx + 4, hy - 3), fill='#4f9c98')
            d.point((hx, hy - 6), fill=CREAM)
        elif acc == 'cap':       # Orville: gorra marrón con visera y bigote
            d.rectangle((hx - 4, hy - 5, hx + 3, hy - 4), fill='#8a6a44')
            d.line((hx - 4, hy - 3, hx + 4, hy - 3), fill='#6b5034')
            d.line((hx + 2 * look, hy - 3, hx + 6 * look, hy - 3), fill='#6b5034')
            d.line((hx - 1 + look, hy + 2, hx + 1 + look, hy + 2), fill='#4a3426')
        elif acc == 'derby':     # Wilbur: bombín gris oscuro con cinta
            d.rectangle((hx - 3, hy - 7, hx + 3, hy - 5), fill='#4a4550')
            d.line((hx - 3, hy - 5, hx + 3, hy - 5), fill='#8a7a64')
            d.line((hx - 5, hy - 4, hx + 5, hy - 4), fill='#4a4550')
        elif acc == 'hat':       # testigos de la estación de salvamento: gorra azul de marino
            d.rectangle((hx - 4, hy - 5, hx + 4, hy - 4), fill='#2f4a6e')
            d.line((hx - 4, hy - 3, hx + 5 * look, hy - 3), fill='#1d2f48')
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
SHRUG_L, SHRUG_R = (-9, 4), (9, 4)
HEAD_L, HEAD_R = (-4, -12.5), (4, -12.5)     # manos en la cabeza (contacto con el cráneo)
HATHOLD = (1.5, -13.6)                       # mano sujetando la gorra contra el viento
CHEER_L, CHEER_R = (-6, -12), (6, -12)


def walk_state(x0, t, steps, look=1, step_t=0.3):
    """Caminata/carrera de perfil: pie de apoyo fijo en el mundo, pie libre en arco."""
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


_cache = {}

# ---------------------------------------------------------------- playa de Kitty Hawk (fondo con paneo)


def sky_bg():
    if 'sky' in _cache:
        return _cache['sky'].copy()
    img = Image.new('RGB', (W, H), SKY_T)
    bayer_gradient(img, 0, 120, hex_rgb(SKY_T), hex_rgb(SKY_B))
    d = ImageDraw.Draw(img)
    for cx, cy, r in ((30, 64, 9), (44, 60, 11), (58, 66, 8), (126, 40, 8), (140, 36, 10), (154, 42, 7)):
        d.ellipse((cx - r, cy - r // 2, cx + r, cy + r // 2), fill='#6e83a0')
    rect(d, (0, 118, W - 1, 134), SEA)
    _cache['sky'] = img
    return img.copy()


def beach_bg(t, cam=0.0, hill=True):
    """cam: desplazamiento horizontal de cámara en px lógicos (paneo que sigue al avión)."""
    img = sky_bg()
    d = ImageDraw.Draw(img)
    # olas (se mueven con el viento y un poco con el paneo)
    for i in range(14):
        x = int((i * 29 + t * 9 - cam * 0.15) % (W + 20)) - 10
        y = 121 + (i * 5) % 11
        d.line((x, y, x + 6, y), fill=SEA_L)
    # dunas con paralaje
    par = cam * 0.35
    for x in range(W):
        wx = x + par
        y = int(150 + 7 * math.sin(wx * 0.045) + 4 * math.sin(wx * 0.13 + 1))
        if hill:
            y = min(y, int(140 + 0.012 * (wx - 40) ** 2)) if -60 < wx < 140 else y
        d.line((x, y, x, FLOOR - 1), fill=DUNE)
        d.point((x, y), fill=DUNE_L)
        if int(wx) % 23 in (0, 3):
            d.line((x, y - 3, x, y - 1), fill=GRASS)
    for x in range(W):
        wx = x + cam * 0.6
        y = int(178 + 3 * math.sin(wx * 0.07))
        d.line((x, y, x, FLOOR - 1), fill=DUNE_D)
    # arena del suelo (textura fija al mundo: se desliza con el paneo)
    rect(d, (0, FLOOR, W - 1, H - 1), SAND)
    d.line((0, FLOOR, W - 1, FLOOR), fill=SAND_L)
    rng = random.Random(21)
    for _ in range(140):
        wx, y = rng.randrange(400), rng.randrange(FLOOR + 2, H)
        x = int((wx - cam) % 400)
        if x < W:
            d.point((x, y), fill=SAND_D if y % 3 else SAND_L)
    return img


def wind_streaks(img, t, strength, seed=4, direction=-1, top=40, bottom=FLOOR + 8):
    """Ráfagas: rayas y granos de arena que cruzan en la dirección del viento."""
    if strength <= 0:
        return
    rng = random.Random(seed)
    d = ImageDraw.Draw(img)
    n = int(26 * strength)
    for i in range(n):
        sp = rng.uniform(90, 160)
        y = rng.randrange(top, bottom)
        x0 = rng.randrange(W + 40)
        x = (x0 + direction * t * sp) % (W + 40) - 20
        ln = rng.randrange(4, 10)
        if y > FLOOR - 30:
            d.point((int(x), y), fill=SAND_L)
        else:
            d.line((int(x), y, int(x) - direction * ln, y), fill='#9fb0c6')


# ---------------------------------------------------------------- el Flyer (vista lateral, madera y tela)
SPR_W, SPR_H, SPR_AX, SPR_AY = 144, 72, 72, 68     # anclaje = centro de los patines


def flyer_sprite(prop_phase=None, broken=False):
    key = ('flyer', None if prop_phase is None else round(prop_phase % math.pi, 2), broken)
    if key in _cache:
        return _cache[key]
    spr = Image.new('RGBA', (SPR_W, SPR_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(spr)

    def P(x, y):
        return (SPR_AX + x, SPR_AY + y)

    def wing(x0, y0, x1, y1):
        d.rectangle(P(x0, y0) + P(x1, y1), fill=CLOTH, outline=INK)
        for x in range(x0 + 6, x1 - 2, 8):                  # costillas de madera bajo la tela
            d.point(P(x, y0 + 2), fill=CLOTH_D)

    if not broken:
        # patines y soportes
        d.line(P(-40, 0) + P(40, 0), fill=WOOD_D)
        d.line(P(40, 0) + P(48, -6), fill=WOOD_D)
        for x in (-30, 10, 30):
            d.line(P(x, -1) + P(x, -27), fill=WOOD)
        # timón trasero y largueros
        d.line(P(-46, -29) + P(-64, -36), fill=WOOD)
        d.line(P(-46, -57) + P(-64, -50), fill=WOOD)
        d.rectangle(P(-70, -54) + P(-64, -32), fill=CLOTH, outline=INK)
        d.line(P(-67, -53) + P(-67, -33), fill=CLOTH_D)
        # hélice (detrás de las alas): gira
        if prop_phase is None:
            d.line(P(-51, -55) + P(-51, -31), fill=PROP)
        else:
            L = round(12 * abs(math.cos(prop_phase)))
            d.line(P(-52, -43 - 12) + P(-52, -43 + 12), fill='#5a5244')
            d.line(P(-51, -43 - L) + P(-51, -43 + L), fill=PROP)
        # alas
        wing(-46, -59, 46, -55)
        wing(-46, -31, 46, -27)
        for x in (-42, -28, -14, 0, 14, 28, 42):
            d.line(P(x, -54) + P(x, -32), fill=WOOD_L)
        # motor sobre el ala de abajo
        d.rectangle(P(-4, -37) + P(6, -32), fill='#4a4550', outline=INK)
        # timón de profundidad delantero (doble) y sus brazos
        d.line(P(46, -29) + P(56, -38), fill=WOOD)
        d.line(P(46, -57) + P(56, -46), fill=WOOD)
        d.line(P(48, -6) + P(58, -37), fill=WOOD)
        d.rectangle(P(52, -48) + P(70, -45), fill=CLOTH, outline=INK)
        d.rectangle(P(52, -40) + P(70, -37), fill=CLOTH, outline=INK)
    else:
        # roto: alas quebradas, puntales sueltos, tela rasgada, timón caído
        d.line(P(-40, 0) + P(-4, -2), fill=WOOD_D)
        d.line(P(4, 0) + P(40, -3), fill=WOOD_D)
        d.polygon([P(-48, -14), P(-6, -26), P(-6, -22), P(-48, -10)], fill=CLOTH, outline=INK)
        d.polygon([P(0, -27), P(44, -20), P(44, -16), P(0, -23)], fill=CLOTH, outline=INK)
        d.polygon([P(-44, -34), P(-4, -44), P(-2, -40), P(-42, -30)], fill=CLOTH, outline=INK)
        d.polygon([P(4, -46), P(40, -56), P(42, -52), P(6, -42)], fill=CLOTH, outline=INK)
        for a, b in (((-30, -13), (-26, -33)), ((-14, -18), (-16, -38)), ((12, -24), (20, -48)), ((30, -19), (26, -26))):
            d.line(P(*a) + P(*b), fill=WOOD_L)
        d.line(P(36, -18) + P(50, -34), fill=WOOD_L)          # puntal que sobresale
        d.rectangle(P(-4, -30) + P(6, -25), fill='#4a4550', outline=INK)
        d.polygon([P(-70, -4), P(-58, -10), P(-56, -6), P(-68, 0)], fill=CLOTH, outline=INK)   # timón en la arena
        d.line(P(-56, -8) + P(-44, -12), fill=WOOD)
        d.polygon([P(50, -2), P(68, -6), P(68, -3), P(50, 1)], fill=CLOTH, outline=INK)        # elevador caído
        for x, y in ((-22, -36), (-21, -35), (22, -38), (23, -37)):                            # agujeros en la tela
            d.point(P(x, y), fill=INK)
    _cache[key] = spr
    return spr


def paste_flyer(img, x, y, prop_phase=None, angle=0.0, broken=False):
    """x, y: centro de los patines en px lógicos. angle en grados (giro del vuelco)."""
    spr = flyer_sprite(prop_phase, broken)
    if abs(angle) < 0.5:
        img.paste(spr, (round(x - SPR_AX), round(y - SPR_AY)), spr)
        return
    # gira alrededor del centro del avión (no del patín)
    cy = y - 31
    rot = spr.rotate(angle, resample=Image.Resampling.NEAREST, expand=True)
    img.paste(rot, (round(x - rot.width / 2), round(cy - rot.height / 2 + (SPR_AY - 31 - SPR_H / 2))), rot)


def rail(img, x0, x1, cam=0.0):
    """Riel de lanzamiento de madera sobre la arena (fijo al mundo)."""
    d = ImageDraw.Draw(img)
    a, b = round(x0 - cam), round(x1 - cam)
    if b < 0 or a > W:
        return
    d.line((max(0, a), FLOOR - 1, min(W - 1, b), FLOOR - 1), fill=WOOD_D)
    d.line((max(0, a), FLOOR, min(W - 1, b), FLOOR), fill=WOOD)
    for wx in range(int(x0), int(x1), 12):
        x = round(wx - cam)
        if 0 <= x < W:
            d.line((x, FLOOR + 1, x + 3, FLOOR + 1), fill=WOOD_D)


def pilot(cast, x, y, acc, expr='neutral', blink=False, head_up=0.0):
    """Piloto acostado boca abajo sobre el ala de abajo (cadera en la cuna), manos en la palanca."""
    lean = math.pi / 2 - 0.35 - 0.12 * head_up
    hip = ((x - 14) / 2, (y - 31) / 2 - 0.5)
    feet = {'left': (hip[0] - 17, hip[1] + 1.2), 'right': (hip[0] - 16.4, hip[1] + 0.8)}
    hands = {'right': (3.0, 4.4), 'left': (2.2, 4.6)}
    p = cast.actor(hip, look=1, hands=hands, feet=feet, lean=lean, expr=expr, blink=blink, acc=acc,
                   knees={'left': 1, 'right': 1})
    return p


def lever(img, p, y):
    """Palanca de mando: va de la mano del piloto al ala (contacto visible)."""
    hx, hy = round(p['right_hand'][0] * 2), round(p['right_hand'][1] * 2)
    px_line(img, hx, hy, hx + 1, y - 31, WOOD_D)
    ImageDraw.Draw(img).rectangle((hx - 1, hy - 1, hx, hy), fill=WHITE)


def mini_flyer(img, x, y, col=CLOTH):
    """Ícono del Flyer a escala de diagrama (22 px)."""
    d = ImageDraw.Draw(img)
    d.line((x - 8, y, x + 8, y), fill=WOOD_D)
    d.line((x - 9, y - 3, x + 9, y - 3), fill=col)
    d.line((x - 9, y - 8, x + 9, y - 8), fill=col)
    for xx in (x - 8, x, x + 8):
        d.line((xx, y - 7, xx, y - 4), fill=WOOD_L)
    d.line((x + 10, y - 6, x + 13, y - 6), fill=col)
    d.line((x - 13, y - 8, x - 13, y - 3), fill=col)


def airliner(img, cx, cy, span, shadow=True):
    """Avión de pasajeros genérico visto de frente (sin marca): fuselaje, alas con diedro, 4 motores."""
    d = ImageDraw.Draw(img)
    r = max(6, round(span * 0.055))
    half = span / 2
    tipy = cy - span * 0.05
    for s in (-1, 1):
        root_top, root_bot = (cx + s * r * 0.6, cy - 2), (cx + s * r * 0.6, cy + 3)
        tip = (cx + s * half, tipy)
        d.polygon([root_top, tip, (tip[0], tip[1] + 2), root_bot], fill=JET, outline=JET_D)
        for k in (0.30, 0.56):
            ex = cx + s * half * k
            ey = lerp(cy + 3, tipy + 2, k) + 4
            d.ellipse((ex - 4, ey - 4, ex + 4, ey + 4), fill=JET_D, outline=INK)
            d.ellipse((ex - 2, ey - 2, ex + 2, ey + 2), fill='#2b303a')
    d.polygon([(cx - 2, cy - r), (cx - 1, cy - r - span * 0.16), (cx + 1, cy - r - span * 0.16), (cx + 2, cy - r)],
              fill=JET, outline=JET_D)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=JET_L, outline=JET_D)
    d.line((cx - r + 3, cy - 2, cx + r - 3, cy - 2), fill='#3a4a62')          # parabrisas
    for s in (-1, 1):
        d.line((cx + s * r * 0.4, cy + r, cx + s * r * 0.5, cy + r + 6), fill=JET_D)   # tren
    if shadow:
        sw = round(half)
        d.line((max(0, round(cx - sw)), FLOOR + 3, min(W - 1, round(cx + sw)), FLOOR + 3), fill=SAND_D)


def ground_meter(img, x0, x1, y, label, u=1.0, col=CREAM):
    """Cinta de medir sobre la arena con topes y rótulo."""
    d = ImageDraw.Draw(img)
    xe = round(lerp(x0, x1, u))
    d.line((x0, y - 3, x0, y + 3), fill=col)
    if u > 0:
        for x in range(x0, xe + 1):
            if (x - x0) % 4 != 3:
                d.point((x, y), fill=col)
    if u >= 1:
        d.line((x1, y - 3, x1, y + 3), fill=col)
        if label:
            w, h = text_size(label, 1, G)
            draw_label(d, ((x0 + x1 - w) // 2, y + 4), label, col, 1, True, G)


def counter_box(img, x, y, value, unit, col=CREAM):
    d = ImageDraw.Draw(img)
    txt = f'{value} {unit}'
    w, h = text_size('000 ' + unit, 2, G)
    rect(d, (x - 4, y - 4, x + w + 4, y + h + 3), NAVY, '#232b3d')
    tw, _ = text_size(txt, 2, G)
    draw_label(d, (x + w - tw, y), txt, col, 2, True, G)


# ---------------------------------------------------------------- 1. gancho: 1903 y el ala gigante
KID_HIP = (30.0, HIP_Y)
MINI_X = 106


def shot_hook(t, frame):
    img = beach_bg(t)
    d = ImageDraw.Draw(img)
    mini_flyer(img, MINI_X, FLOOR - 1)
    # el ala del avión de pasajeros baja desde arriba y cubre el cuadro de lado a lado
    u = ease(seg(t, EV['wing-arrive'] - 0.1, EV['wing-arrive'] + 0.55))
    if u > 0:
        airliner(img, 98, round(lerp(-50, 92, u)), 330, shadow=u >= 1)
    # título 1903 (golpe de sello)
    if t >= EV['stamp-1903'] - 0.05:
        g = ease(seg(t, EV['stamp-1903'] - 0.05, EV['stamp-1903'] + 0.08))
        sc = 4 if g < 1 else 3
        box_label(d, 90, 18 if sc == 3 else 14, '1903', sc, CREAM)
    # el chico señala el avioncito y después el ala, y abre los brazos: "las alas"
    cast = Cast()
    hand_r = blend_hand(IDLE_R, point_to(KID_HIP, 1, (MINI_X, FLOOR - 4)), ease(seg(t, 0.9, 1.3)))
    hand_l = IDLE_L
    expr = 'neutral'
    if t >= 2.6:
        hand_r = blend_hand(hand_r, point_to(KID_HIP, 1, (130, 80)), ease(seg(t, 2.75, 3.1)))
        expr = 'shock'
    if t >= 3.8:
        wide = ease(seg(t, 3.85, 4.25))
        hand_r = blend_hand(hand_r, (13.2, -2), wide)
        hand_l = blend_hand(IDLE_L, (-13.2, -2), wide)
        expr = 'shock' if t < 4.9 else 'happy'
    look = 1
    cast.actor(KID_HIP, look=look, hands={'right': hand_r, 'left': hand_l}, acc='beanie', expr=expr,
               blink=blink_at(t, 0.8))
    stage = cast.paste(img)
    wind_streaks(stage, t, 0.35)
    return stage


# ---------------------------------------------------------------- 2. playa ventosa: fecha y lugar, testigos
WITNESSES = [(50.0, HIP_Y), (63.0, HIP_Y), (76.0, HIP_Y)]


def signpost(img, t):
    d = ImageDraw.Draw(img)
    rect(d, (8, 96, 11, FLOOR), WOOD_D)
    if t >= EV['sign-date'] - 0.25:
        u = ease(seg(t, EV['sign-date'] - 0.25, EV['sign-date']))
        y = round(lerp(84, 98, u))
        rect(d, (4, y, 80, y + 14), WOOD, INK)
        d.line((5, y + 1, 79, y + 1), fill=WOOD_L)
        draw_label(d, (9, y + 3), '17 DIC 1903', CREAM, 1, True, G)
    if t >= 10.65:
        u = ease(seg(t, 10.65, EV['sign-place']))
        y = round(lerp(98, 116, u))
        for x in (12, 70):
            d.line((x, 112, x, y), fill='#c7cbd2')
        rect(d, (6, y, 78, y + 12), WOOD_D, INK)
        d.line((7, y + 1, 77, y + 1), fill=WOOD)
        draw_label(d, (11, y + 2), 'KITTY HAWK', CREAM, 1, True, G)


def shot_beach(t, frame):
    img = beach_bg(t)
    signpost(img, t)
    rail(img, 96, 200)
    gust = ease(seg(t, EV['gust-beach'] - 0.1, EV['gust-beach'] + 0.3)) * (1 - 0.6 * ease(seg(t, 11.4, 12.2)))
    cast = Cast()
    for k, hip in enumerate(WITNESSES):
        hold = ease(seg(t, EV['gust-beach'] + 0.05 + k * 0.08, EV['gust-beach'] + 0.35 + k * 0.08))
        hold *= 1 - ease(seg(t, 11.9 + k * 0.1, 12.3 + k * 0.1))
        look = 1 if t < 7.2 + k * 0.4 else -1
        # al oír la fecha los testigos se dan vuelta y el primero señala el cartel 17 DIC 1903 (llena 6.4→9.95 con acción);
        # solo el de la izquierda señala: el brazo de los otros cruzaría la cara del vecino
        pt = ease(seg(t, 7.3, 7.6)) * (1 - ease(seg(t, 9.0, 9.35))) if k == 0 else 0.0
        rest = blend_hand(IDLE_R, point_to(hip, -1, (20, 150)), pt)  # hacia el poste del cartel: el brazo queda bajo la cabeza y se lee
        hands = {'right': blend_hand(rest, HATHOLD, hold), 'left': IDLE_L}
        cast.actor(hip, look=look, hands=hands, lean=-0.07 * gust * look, acc='hat',
                   expr='shock' if 10.0 <= t < 10.6 else 'neutral', blink=blink_at(t, k * 0.9))
    stage = cast.paste(img)
    wind_streaks(stage, t, 0.3 + 0.9 * gust)
    return stage


# ---------------------------------------------------------------- 3-4. lanzamiento y primer vuelo (cámara sigue al avión)
PLANE_SCREEN_X = 104
RAIL_X0 = 40


def plane_world_x(t):
    if t < RUN_T0:
        return PLANE_SCREEN_X
    if t < T_LAND:
        return PLANE_SCREEN_X + V_PLANE * (t - RUN_T0)
    # después de aterrizar se frena
    x_land = PLANE_SCREEN_X + V_PLANE * (T_LAND - RUN_T0)
    dt = min(t, T_STOP) - T_LAND
    k = V_PLANE / (2 * (T_STOP - T_LAND))
    return x_land + V_PLANE * dt - k * dt * dt


def plane_height(t):
    if t < T_TAKEOFF or t >= T_LAND:
        return 0.0
    up = ease(seg(t, T_TAKEOFF, T_TAKEOFF + 0.6))
    down = ease(seg(t, T_LAND - 0.55, T_LAND))
    return (14 + 3 * math.sin((t - T_TAKEOFF) * 5.5)) * up * (1 - down)


def camera_x(t):
    return plane_world_x(t) - PLANE_SCREEN_X


WING_TIP = (-44, -57)            # punta del ala de arriba (relativa al patín)
W_STAND = (PLANE_SCREEN_X - 44) / 2 - 9.5     # cadera de Wilbur sosteniendo la punta del ala


def first_flight_stage(t, frame):
    cam = camera_x(t)
    img = beach_bg(t, cam)
    rail(img, RAIL_X0, PLANE_SCREEN_X + 40 + 36, cam)
    d = ImageDraw.Draw(img)
    px = PLANE_SCREEN_X                              # en pantalla
    y0 = FLOOR - 2 - plane_height(t)
    spin = t >= EV['engine-1'] and t < T_STOP + 0.3
    phase = (t - EV['engine-1']) * 31 if spin else None
    if not (t < EV['engine-1']):
        if t >= T_STOP:
            phase = None
    paste_flyer(img, px, y0, phase)
    # rótulos "MADERA" y "TELA" (launch)
    if 15.24 <= t < 18.4:
        if t >= EV['tag-madera']:
            draw_label(d, (6, 112), 'MADERA', CREAM, 1, True, G)
            px_line(img, 44, 116, px - 28 - 1, y0 - 45, CREAM)
        if t >= EV['tag-tela']:
            draw_label(d, (130, 100), 'TELA', CREAM, 1, True, G)
            px_line(img, 142, 108, px + 22, y0 - 57, CREAM)
    cast = Cast()
    # Orville acostado en el ala de abajo; levanta la cabeza feliz al aterrizar
    happy = t >= T_LAND + 0.2
    po = pilot(cast, px, y0, 'cap', expr='happy' if happy else ('shock' if T_TAKEOFF <= t < T_TAKEOFF + 0.5 else 'neutral'),
               blink=blink_at(t, 0.2), head_up=ease(seg(t, T_LAND + 0.1, T_LAND + 0.5)))
    # Wilbur: quieto sosteniendo el ala; corre al lado; suelta en el despegue y festeja
    wx_world0 = W_STAND + cam / 2 if t < RUN_T0 else W_STAND
    rt = t - RUN_T0
    if rt < 0:
        hip, feet, hands, knees = (W_STAND, HIP_Y), None, {}, None
        grip = reach(hip, 1, (px + WING_TIP[0], y0 + WING_TIP[1]))
        hands = {'right': blend_hand(IDLE_R, grip, ease(seg(t, 16.35, EV['wing-grip']))), 'left': IDLE_L}
        expr = 'neutral'
    else:
        x0 = W_STAND + 0.5 * WALK_L + PLANE_SCREEN_X / 2 * 0   # mundo (capa 2x), partida = posición quieta
        hip_w, feet_w, hands, knees = walk_state(x0, rt, RUN_N, step_t=RUN_T)
        sh = cam / 2
        hip = (hip_w[0] - sh, hip_w[1])
        feet = {k: (v[0] - sh, v[1]) for k, v in feet_w.items()}
        hands = dict(hands)
        if t < T_TAKEOFF - 0.05:
            hands['right'] = reach(hip, 1, (px + WING_TIP[0], y0 + WING_TIP[1]))
        else:
            hands['right'] = blend_hand(IDLE_R, CHEER_R, ease(seg(t, T_TAKEOFF, T_TAKEOFF + 0.35)))
            if t >= RUN_T0 + RUN_N * RUN_T:
                hands['left'] = blend_hand(IDLE_L, CHEER_L, ease(seg(t, 19.4, 19.7)))
                knees = None
        expr = 'happy' if t >= T_TAKEOFF else 'neutral'
    if hip[0] > -12:
        cast.actor(hip, look=1, hands=hands, feet=feet, knees=knees, acc='derby', expr=expr, blink=blink_at(t, 1.3))
    stage = cast.paste(img)
    lever(stage, po, y0)
    return stage, cam


def shot_launch(t, frame):
    stage, _ = first_flight_stage(t, frame)
    return stage


def shot_flight(t, frame):
    stage, cam = first_flight_stage(t, frame)
    d = ImageDraw.Draw(stage)
    # cronómetro: 12 s del primer vuelo (contados acelerados mientras vuela)
    if t >= T_TAKEOFF - 0.2:
        n = int(12 * seg(t, T_TAKEOFF, T_LAND) + 1e-6)
        counter_box(stage, 8, 26, n, 'S', GOLD if n == 12 else CREAM)
    # cinta: de la salida (fuera de cuadro, a la izquierda) hasta el patín trasero: 37 m
    if t >= 22.4:
        u = ease(seg(t, 22.5, 23.9))
        xe = PLANE_SCREEN_X - 40
        dd = d
        for x in range(0, round(xe * u) + 1):
            if x % 4 != 3:
                dd.point((x, FLOOR + 6), fill=CREAM)
        dd.line((0, FLOOR + 3, 3, FLOOR + 6), fill=CREAM)          # flecha: sigue fuera de cuadro
        dd.line((0, FLOOR + 9, 3, FLOOR + 6), fill=CREAM)
        if u >= 1:
            dd.line((xe, FLOOR + 3, xe, FLOOR + 9), fill=CREAM)
        val = round(37 * u)
        draw_label(dd, (24, FLOOR + 10), f'{val} M', GOLD if val == 37 else CREAM, 2, True, G)
    wind_streaks(stage, t, 0.4)
    return stage


# ---------------------------------------------------------------- 5. gag: 37 m contra las alas de un avión de pasajeros
ORV_GAG, WIL_GAG = (23.0, HIP_Y), (67.0, HIP_Y)
LINE_Y = FLOOR + 8


def gag_stage(t, frame):
    img = beach_bg(t)
    mini_flyer(img, 124, FLOOR - 1)
    ground_meter(img, 46, 134, LINE_Y, '37 M')
    u = ease(seg(t, EV['jet-arrive'], EV['jet-arrive'] + 0.6))
    span = 160
    if u > 0:
        airliner(img, 90, round(lerp(-40, 82, u)), span, shadow=u >= 1)
    d = ImageDraw.Draw(img)
    tipy = round(82 - span * 0.05)
    for tid, x in (('tip-left', 90 - span // 2), ('tip-right', 90 + span // 2)):
        if t >= EV[tid]:
            v = ease(seg(t, EV[tid], EV[tid] + 0.25))
            yb = round(lerp(tipy + 3, LINE_Y, v))
            for y in range(tipy + 3, yb, 3):
                d.point((x, y), fill=GOLD)
            if v >= 1:
                d.line((x - 2, LINE_Y, x + 2, LINE_Y), fill=GOLD)
            if t < EV[tid] + 0.35:
                sparkle(img, x, tipy, 2, CREAM)
    if t >= EV['tip-right'] + 0.3:     # flecha de envergadura de punta a punta
        y = LINE_Y + 18
        d.line((90 - span // 2, y, 90 + span // 2, y), fill=GOLD)
        for s in (-1, 1):
            x = 90 + s * span // 2
            d.line((x, y, x - 2 * s, y - 2), fill=GOLD)
            d.line((x, y, x - 2 * s, y + 2), fill=GOLD)
    cast = Cast()
    look_up = t >= 25.1
    o_hand = blend_hand(IDLE_R, point_to(ORV_GAG, 1, (90 - span // 2 + 6, tipy)), ease(seg(t, 26.0, 26.3)))
    o_hand = blend_hand(o_hand, IDLE_R, ease(seg(t, 27.6, 27.9)))
    w_hand = blend_hand(IDLE_R, HEAD_R, ease(seg(t, 27.2, 27.5)))
    cast.actor(ORV_GAG, look=-1 if t >= 26.0 and t < 27.6 else 1, hands={'right': o_hand}, acc='cap',
               expr='shock' if look_up else 'neutral', blink=blink_at(t, 0.2))
    cast.actor(WIL_GAG, look=-1, hands={'right': w_hand}, acc='derby',
               expr='shock' if look_up and t < 27.2 else ('sad' if look_up else 'neutral'), blink=blink_at(t, 1.3))
    stage = cast.paste(img)
    return stage


def shot_gag(t, frame):
    return gag_stage(t, frame)


# ---------------------------------------------------------------- 6a. "cuatro vuelos": Wilbur marca la arena con un palo
WIL_TALLY = (52.0, HIP_Y)
ORV_TALLY = (24.0, HIP_Y)
TALLY_X = [118, 124, 130, 136]
TALLY_TOP, TALLY_BOT = FLOOR + 3, FLOOR + 12


def shot_tally(t, frame):
    img = beach_bg(t)
    d = ImageDraw.Draw(img)
    for k, tt in enumerate(TALLY):
        if t >= tt + 0.12:
            d.rectangle((TALLY_X[k], TALLY_TOP, TALLY_X[k] + 1, TALLY_BOT), fill=CREAM)
    # punta del palo: va a cada marca, la traza de arriba hacia abajo
    tip = (TALLY_X[0] - 6, TALLY_TOP - 4)
    for k, tt in enumerate(TALLY):
        if t >= tt - 0.2:
            a = (TALLY_X[k], TALLY_TOP)
            b = (TALLY_X[k], TALLY_BOT)
            prev = tip
            tip = lerp2(prev, a, ease(seg(t, tt - 0.2, tt)))
            if t >= tt:
                tip = lerp2(a, b, ease(seg(t, tt, tt + 0.12)))
    if t >= TALLY[-1] + 0.3:
        tip = lerp2(tip, (TALLY_X[-1] + 6, TALLY_TOP - 6), ease(seg(t, TALLY[-1] + 0.3, TALLY[-1] + 0.6)))
    # mano a 2/3 del palo: el palo mide 40 px y la mano lo sostiene arriba
    shoulder = (WIL_TALLY[0] * 2, (WIL_TALLY[1] - 12) * 2)
    dx, dy = tip[0] - shoulder[0], tip[1] - shoulder[1]
    n = math.hypot(dx, dy)
    hand = (shoulder[0] + dx / n * 27, shoulder[1] + dy / n * 27)
    top = (hand[0] - dx / n * 8, hand[1] - dy / n * 8)
    cast = Cast()
    cast.actor(WIL_TALLY, look=1, hands={'right': reach(WIL_TALLY, 1, hand, 0.0)}, lean=0.0, acc='derby',
               expr='happy' if t >= TALLY[-1] else 'neutral', blink=blink_at(t, 1.3))
    nod = 0.06 * math.sin((t - TALLY[-1]) * 9) if TALLY[-1] <= t < TALLY[-1] + 0.35 else 0.0
    cast.actor(ORV_TALLY, look=1, acc='cap', lean=nod, expr='happy' if t >= TALLY[-1] else 'neutral',
               blink=blink_at(t, 0.2))
    stage = cast.paste(img)
    px_line(stage, round(top[0]), round(top[1]), round(tip[0]), round(tip[1]), WOOD_L)
    px_line(stage, round(top[0]) + 1, round(top[1]), round(tip[0]) + 1, round(tip[1]), WOOD_D)
    ImageDraw.Draw(stage).rectangle((round(hand[0]) - 1, round(hand[1]) - 1, round(hand[0]), round(hand[1])), fill=WHITE)
    if t >= EV['label-4']:
        g = ease(seg(t, EV['label-4'], EV['label-4'] + 0.1))
        box_label(ImageDraw.Draw(stage), 90, 40 + round(4 * (1 - g)), '4 VUELOS', 2, CREAM)
    return stage


# ---------------------------------------------------------------- 6b. el cuarto vuelo: Wilbur, casi un minuto, 260 m
def w_height(t):
    up = ease(seg(t, W_TAKEOFF, W_TAKEOFF + 0.6))
    down = ease(seg(t, W_LAND - 0.5, W_LAND))
    return (16 + 4 * math.sin((t - W_TAKEOFF) * 4.2)) * up * (1 - down)


def shot_wilbur(t, frame):
    v = 120 if t < W_LAND else 120 * (1 - ease(seg(t, W_LAND, W_LAND + 0.45)))
    cam = (t - 31.3) * 120 if t < W_LAND else (W_LAND - 31.3) * 120 + 120 * 0.45 * 0.5 * ease(seg(t, W_LAND, W_LAND + 0.45))
    _ = v
    img = beach_bg(t, cam)
    y0 = FLOOR - 2 - w_height(t)
    spin = t < 36.0
    paste_flyer(img, PLANE_SCREEN_X, y0, (t - 31.3) * 31 if spin else None)
    cast = Cast()
    pw = pilot(cast, PLANE_SCREEN_X, y0, 'derby', expr='happy' if t >= 33.2 else 'neutral', blink=blink_at(t, 1.3),
               head_up=ease(seg(t, 33.2, 33.6)))
    stage = cast.paste(img)
    lever(stage, pw, y0)
    # cronómetro (hasta 59 s) y distancia (hasta 260 m)
    sec = int(59 * ease(seg(t, 32.9, EV['clock-59'])))
    counter_box(stage, 8, 26, sec, 'S', GOLD if sec == 59 else CREAM)
    if t >= 34.0:
        m = int(260 * seg(t, 34.12, EV['meter-260']))
        counter_box(stage, 8, 48, m, 'M', GOLD if m == 260 else CREAM)
    if t >= 34.12:     # la estela en la arena se estira con la distancia
        dd = ImageDraw.Draw(stage)
        xe = PLANE_SCREEN_X - 40
        for x in range(0, xe + 1):
            if x % 4 != 3:
                dd.point((x, FLOOR + 6), fill=CREAM)
    wind_streaks(stage, t * 2.2, 0.55)
    return stage


# ---------------------------------------------------------------- 7. la ráfaga vuelca el avión
GUST_PX = 118
ORV_G, WIL_G = (12.0, HIP_Y), (26.0, HIP_Y)


def cloud_villain(img, x, y, puff, blow):
    d = ImageDraw.Draw(img)
    for dx, dy, r in ((-12, 2, 9), (0, -4, 12), (12, 2, 9), (-4, 6, 8), (8, 7, 8)):
        d.ellipse((x + dx - r, y + dy - r, x + dx + r, y + dy + r), fill=CLOUD_D)
    for dx, dy, r in ((-12, 2, 8), (0, -4, 11), (12, 2, 8), (-4, 6, 7), (8, 7, 7)):
        d.ellipse((x + dx - r, y + dy - r, x + dx + r, y + dy + r), fill=CLOUD)
    # cara: cejas de villano, ojos, mejillas infladas, boca en O cuando sopla
    d.line((x - 7, y - 7, x - 3, y - 5), fill=INK)
    d.line((x + 7, y - 7, x + 3, y - 5), fill=INK)
    d.rectangle((x - 5, y - 4, x - 4, y - 3), fill=INK)
    d.rectangle((x + 4, y - 4, x + 5, y - 3), fill=INK)
    if puff > 0:
        for s in (-1, 1):
            d.ellipse((x + s * 9 - 3, y - 1, x + s * 9 + 3, y + 5), fill='#a6afc1')
    if blow:
        d.ellipse((x + 8, y + 2, x + 13, y + 7), fill=INK)
    else:
        d.line((x - 3, y + 4, x + 3, y + 4), fill=INK)


def tumble_state(t):
    """Posición (patín), ángulo y si está roto, del vuelco por la ráfaga."""
    if t < T_FLIP:
        lift = 2 * ease(seg(t, T_GUST, T_FLIP)) * (1 if t >= T_GUST else 0)
        return GUST_PX, FLOOR - 2 - lift, -4 * ease(seg(t, T_GUST, T_FLIP)), False
    if t < T_BREAK:
        u = seg(t, T_FLIP, T_BREAK)
        ang = -360 * ease(u)
        x = GUST_PX + 26 * u
        hop = 26 * math.sin(math.pi * min(1.0, u / 0.48)) if u < 0.48 else 9 * math.sin(math.pi * (u - 0.48) / 0.52)
        return x, FLOOR - 2 - hop, ang, False
    return GUST_PX + 26, FLOOR - 1, 0.0, True


def gust_stage(t, frame, after=False):
    img = beach_bg(t)
    x, y, ang, broken = tumble_state(t) if not after else (GUST_PX + 26, FLOOR - 1, 0.0, True)
    paste_flyer(img, x, y, None, ang, broken)
    d = ImageDraw.Draw(img)
    if broken and t < 41.9 and not after:          # retazo de tela que flamea suelto
        fx, fy = round(x - 30), FLOOR - 4
        fl = (frame // 3) % 2
        d.polygon([(fx, fy), (fx - 6, fy - 3 - fl), (fx - 5, fy + 1)], fill=CLOTH, outline=INK)
    return img


def shot_gust(t, frame):
    img = gust_stage(t, frame)
    # la nube-villano entra, infla los cachetes y sopla
    enter = ease(seg(t, 36.45, 37.1))
    leave = ease(seg(t, 40.3, 41.1))
    cx, cy = round(lerp(-30, 40, enter)), round(60 - 70 * leave)
    blowing = EV['gust'] <= t < 39.6
    if cy > -25:
        cloud_villain(img, cx, cy, puff=1 if 37.1 <= t < EV['gust'] else 0, blow=blowing)
    strength = ease(seg(t, EV['gust'], EV['gust'] + 0.2)) * (1 - ease(seg(t, 39.4, 40.0)))
    if blowing:
        d = ImageDraw.Draw(img)
        for k in range(4):     # rachas que salen de la boca hacia el avión
            u = ((t - EV['gust']) * 2.2 + k * 0.25) % 1
            a = (cx + 14, cy + 6)
            b = (lerp(a[0], 150, u), lerp(a[1], 168, u))
            px_line(img, round(b[0] - 8), round(b[1] - 3), round(b[0]), round(b[1]), '#cfd8e6')
        _ = d
    cast = Cast()
    shock = t >= T_FLIP
    head = ease(seg(t, T_BREAK + 0.2, T_BREAK + 0.5))
    lower = ease(seg(t, 41.2, 41.6))
    for hip, acc, base in ((ORV_G, 'cap', 0.2), (WIL_G, 'derby', 1.3)):
        hands = {'right': blend_hand(IDLE_R, HEAD_R, head * (1 - lower)),
                 'left': blend_hand(IDLE_L, HEAD_L, head * (1 - lower))}
        if EV['gust'] <= t < T_BREAK and acc == 'cap':
            hands['right'] = blend_hand(IDLE_R, HATHOLD, ease(seg(t, EV['gust'], EV['gust'] + 0.25)))
        lean = 0.08 * strength
        expr = 'sad' if t >= 40.2 else ('shock' if shock else 'neutral')
        cast.actor(hip, look=1, hands=hands, lean=lean, acc=acc, expr=expr, blink=blink_at(t, base))
    stage = cast.paste(img)
    wind_streaks(stage, t, 0.2 + 1.2 * strength, direction=1)
    if T_BREAK <= t < T_BREAK + 0.15:     # golpe: sacudida de 1 px
        stage = stage.transform(stage.size, Image.Transform.AFFINE, (1, 0, 1 - 2 * (frame % 2), 0, 1, 0),
                                resample=Image.Resampling.NEAREST, fillcolor=SAND)
    return stage


# ---------------------------------------------------------------- 8. en total, menos de dos minutos / pregunta / final
DIAL = (90, 62, 18)
FLIGHT_S = [12, 12, 15, 59]


def stopwatch(img, t):
    d = ImageDraw.Draw(img)
    cx, cy, r = DIAL
    rect(d, (cx - 2, cy - r - 5, cx + 2, cy - r - 2), JET_D)
    d.ellipse((cx - r - 1, cy - r - 1, cx + r + 1, cy + r + 1), fill=INK)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill='#e9e3d0')
    acc = 0
    cols = [TEAL, TEAL, TEAL, GOLD]
    for k, s in enumerate(FLIGHT_S):
        if t >= TOTAL_SEG[k]:
            u = ease(seg(t, TOTAL_SEG[k], TOTAL_SEG[k] + 0.3))
            a0 = -90 + 360 * acc / 120
            a1 = a0 + 360 * s / 120 * u
            d.pieslice((cx - r + 2, cy - r + 2, cx + r - 2, cy + r - 2), a0, a1, fill=cols[k], outline=INK)
        acc += s
    for k in range(12):   # marcas de 10 s (vuelta completa = 2 minutos)
        a = math.radians(-90 + 30 * k)
        d.point((round(cx + (r - 1) * math.cos(a)), round(cy + (r - 1) * math.sin(a))), fill=INK)
    d.line((cx, cy - r, cx, cy - r + 3), fill=RED)       # marca de los 2 minutos


def total_stage(t, frame):
    img = gust_stage(t, frame, after=True)
    d = ImageDraw.Draw(img)
    if t >= 42.5:
        stopwatch(img, t)
    if t >= EV['total-label']:
        g = ease(seg(t, EV['total-label'], EV['total-label'] + 0.1))
        box_label(d, 90, 92 + round(3 * (1 - g)), 'MENOS DE 2 MIN', 1, GOLD)
    return img


def shot_total(t, frame):
    img = total_stage(t, frame)
    cast = Cast()
    o_hand = blend_hand(IDLE_R, point_to(ORV_G, 1, (GUST_PX + 26, FLOOR - 30)), ease(seg(t, 42.4, 42.8)))
    o_hand = blend_hand(o_hand, IDLE_R, ease(seg(t, 44.4, 44.8)))
    cast.actor(ORV_G, look=1, hands={'right': o_hand}, acc='cap', expr='neutral', blink=blink_at(t, 0.2))
    look_w = -1 if 43.0 <= t < 44.6 else 1
    cast.actor(WIL_G, look=look_w, acc='derby', expr='neutral' if t < 45.3 else 'happy', blink=blink_at(t, 1.3))
    return cast.paste(img)


def question_stage(t, frame):
    img = total_stage(t, frame)
    cast = Cast()
    shrug = ease(seg(t, 47.2, 47.6)) - ease(seg(t, 50.5, 51.0))
    invite = ease(seg(t, 47.1, 47.45))
    o_hand = blend_hand(IDLE_R, point_to(ORV_G, 1, (GUST_PX + 26, FLOOR - 30)), invite)
    cast.actor(ORV_G, look=1, hands={'right': o_hand}, acc='cap', expr='happy', blink=blink_at(t, 0.2))
    w_hands = {'right': blend_hand(IDLE_R, SHRUG_R, shrug), 'left': blend_hand(IDLE_L, SHRUG_L, shrug)}
    cast.actor(WIL_G, look=-1 if t < 47.0 else 1, hands=w_hands, acc='derby', expr='happy', blink=blink_at(t, 1.3))
    stage = cast.paste(img)
    if t >= EV['q-pop']:
        u = ease(seg(t, EV['q-pop'], EV['q-pop'] + 0.25))
        y = round(132 - 8 * (1 - u) + (2 * math.sin((t - EV['q-pop']) * 6) if t > EV['q-pop'] + 0.25 else 0))
        draw_label(ImageDraw.Draw(stage), (GUST_PX + 22, y), '?', TEAL, 3, True, G)
    return stage


def shot_question(t, frame):
    return question_stage(t, frame)


ENDING = EndingPlan(lines=('TODO GRAN VUELO', 'EMPIEZA CORTO.'), start_frame=round(END_SPEECH * FPS),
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
    'hook': shot_hook, 'beach': shot_beach, 'launch': shot_launch, 'flight': shot_flight,
    'gag': shot_gag, 'tally': shot_tally, 'wilbur': shot_wilbur, 'gust': shot_gust,
    'total': shot_total, 'question': shot_question, 'ending': shot_ending,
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
