#!/usr/bin/env python3
"""Renderer local del video v2 2026-12-20 (B7 pixel theater, 9:16 nativo): "La Nochebuena en que la Tierra salió".

Copia de plantillas/B7/render_b7.py (vía el director/ del v1-B7 2026-12-19 aprobado): misma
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


# ---------------------------------------------------------------- tiempos anclados a la voz (audio/words.json)
WORDS = json.loads((RUN / 'audio/words.json').read_text())['words']


def _norm(w):
    import unicodedata
    w = unicodedata.normalize('NFD', w.lower())
    return ''.join(c for c in w if c.isalnum() and unicodedata.category(c) != 'Mn')


def wi(token, occ=1, after=0):
    """Índice de la occ-ésima palabra `token` desde el índice `after`."""
    n = 0
    for i in range(after, len(WORDS)):
        if _norm(WORDS[i]['word']) == _norm(token):
            n += 1
            if n == occ:
                return i
    raise SystemExit(f'Palabra no encontrada en la voz: {token!r}')


def ts(token, occ=1, after=0):
    return WORDS[wi(token, occ, after)]['start']


def te(token, occ=1, after=0):
    return WORDS[wi(token, occ, after)]['end']


LAST_END = WORDS[-1]['end']
END_SPEECH = round(LAST_END + 0.45, 2)      # empieza el final tipeado
DUR = round(END_SPEECH + 5.4, 2)
NFRAMES = int(DUR * FPS)

# anclas de cada beat
_iSU = wi('Su')
_iLA2 = wi('ya', 1, _iSU) - 2              # "La Tierra ya había salido" (wi('La') caía en "la Luna.": _norm ignora mayúsculas)
_iCUARTA = wi('cuarta')
_iPIDIO = wi('Pidió')
_iCASI = wi('casi')
_iFUERON2 = wi('Fueron', 1, _iCASI)
A = dict(
    tres=ts('tres'), nadie=ts('nadie'), saliendo=ts('saliendo'),
    borman=ts('Borman'), lovell=ts('Lovell'), anders=ts('Anders'), apolo=ts('Apolo'), fueron=ts('fueron'),
    primeros=ts('primeros'), vueltas=ts('vueltas'), luna1=ts('Luna'),
    su=ts('Su'), fotografiar=ts('fotografiar'), la_tierra_ya=WORDS[_iLA2]['start'], tres2=ts('tres', 1, _iLA2),
    veces=ts('veces'), sin=ts('sin'), viera=ts('viera'),
    en_cuarta=WORDS[_iCUARTA - 2]['start'], giro=ts('giró'), anders2=ts('Anders', 1, _iCUARTA),
    miren=ts('¡Miren'), ahi=ts('¡Ahí'), tierra4=ts('Tierra!', 1, wi('¡Ahí')),
    pidio=ts('Pidió'), rollo=ts('rollo'), rapido=ts('rápido.'), revolvieron=ts('Revolvieron'), uno=ts('uno.'),
    uno_end=te('uno.'),
    la_casi=WORDS[_iCASI - 2]['start'], escapa=ts('escapa,'), pero=ts('pero'), sacar=ts('sacar'), foto=ts('foto.'),
    fueron2=WORDS[_iFUERON2]['start'], estudiar=ts('estudiar'), recordado=ts('recordado'), foto2=ts('foto', 1, _iFUERON2),
    tierra_fin=ts('Tierra.', 1, _iFUERON2), que=ts('¿Qué', 1, _iFUERON2), gritado=ts('gritado'),
)

# ---------------------------------------------------------------- paleta (espacio, Luna gris, Tierra azul, cabina)
SPACE, SPACE_L = '#070a14', '#10162a'
STAR, STAR_D = '#e8e6d8', '#7c8096'
MOON, MOON_D, MOON_L, MOON_K = '#8c8c94', '#5d5d67', '#b3b3ba', '#46464f'
OCEAN, OCEAN_L, LAND, CLOUDW, NIGHT = '#2f62b8', '#4f86d6', '#6f8f4e', '#f2f2ee', '#0c1730'
HULL, HULL_L, HULL_D = '#4a5262', '#6a7488', '#2a303c'
CABIN, CABIN_D, CABIN_L = '#3a4250', '#2c3340', '#4c5566'
PANEL = '#232a36'
NAVY = '#141a28'
GOLD = '#e7b94c'
RED = '#c45a4a'
GREEN = '#6fbf73'
CAMERA, CAMERA_D = '#9aa0aa', '#545a66'
PHOTO = '#f1ead6'

# ---------------------------------------------------------------- guion de eventos
# Cada evento: id, t (disparo), sfx (archivo de la biblioteca exportada), gain (dB); 'dur' opcional
# recorta un loop (con fundido). Imagen y sonido leen esta misma lista.
STAMP = 'kenney-impact/impactWood_heavy_000.ogg'
POP, OK, TICK = 'kenney-interface/glass_002.ogg', 'kenney-interface/confirmation_001.ogg', 'kenney-interface/tick_001.ogg'
QUEST = 'kenney-interface/question_001.ogg'
CAM1, CAM2 = 'owlish-home-202/Camera/Camera_01.wav', 'owlish-home-202/Camera/Camera_02.wav'
AIR1, AIR2, AIR3 = ('rubberduck-general-100-2/sfx100v2_air_01.ogg', 'rubberduck-general-100-2/sfx100v2_air_02.ogg',
                    'rubberduck-general-100-2/sfx100v2_air_03.ogg')
HUM = 'rubberduck-general-100-2/sfx100v2_loop_machine_02.ogg'
LATCH, MCLICK = 'kenney-rpg/metalLatch.ogg', 'kenney-rpg/metalClick.ogg'
CLOTH1, CLOTH2 = 'kenney-rpg/cloth1.ogg', 'kenney-rpg/cloth2.ogg'
ITEMS1, ITEMS2 = 'rubberduck-general-100-2/sfx100v2_items_01.ogg', 'rubberduck-general-100-2/sfx100v2_items_02.ogg'
SOFT, METAL = 'kenney-impact/impactSoft_medium_000.ogg', 'kenney-impact/impactMetal_light_000.ogg'
BEEP3 = 'kenney-digital/lowThreeTone.ogg'

# disparos derivados de las anclas
T = dict(
    stamp=0.30, banner=1.30, peek=A['nadie'] + 0.1,
    turn_win=A['nadie'] - 0.05, earth_tease=A['saliendo'],
    name_b=A['borman'], name_l=A['lovell'], name_a=A['anders'],
    apolo=A['apolo'], primeros=A['primeros'],
    photo1=A['fotografiar'] + 0.25, photo2=A['fotografiar'] + 0.95,
    turn_rcs=A['giro'] - 0.2, bubble=A['miren'] + 0.02, point=A['ahi'],
    ask=A['rollo'] - 0.1, latch_b=A['revolvieron'] + 0.05, latch_l=A['revolvieron'] + 0.35,
    found=A['uno'] + 0.05, handoff=A['uno_end'] + 0.45,
    load=A['la_casi'] + 0.35, step=A['pero'] - 0.2, flash=A['foto'] + 0.05,
    stack=A['estudiar'] + 0.2, glow=A['recordado'] + 0.15, qpop=A['que'] + 0.25,
)
_lap_t0, _lap_t1 = A['la_tierra_ya'] + 0.2, A['viera'] + 0.25
LAPS = [round(lerp(_lap_t0, _lap_t1, k / 3), 3) for k in range(3)]   # salida k (la Tierra asoma en el ojo de buey de atrás)
LAP_LEN = (_lap_t1 - _lap_t0) / 3

EVENTS = [
    dict(id='hum', t=0.0, sfx=HUM, gain=-34, dur=END_SPEECH + 2.5),
    dict(id='stamp-date', t=T['stamp'], sfx=STAMP, gain=-13),
    dict(id='banner', t=T['banner'], sfx=POP, gain=-18),
    dict(id='earth-peek', t=T['peek'], sfx=QUEST, gain=-20),
    dict(id='tag-borman', t=T['name_b'], sfx=TICK, gain=-15),
    dict(id='tag-lovell', t=T['name_l'], sfx=TICK, gain=-15),
    dict(id='tag-anders', t=T['name_a'], sfx=TICK, gain=-15),
    dict(id='label-apolo', t=T['apolo'], sfx=POP, gain=-17),
    dict(id='orbit-swish', t=T['apolo'] + 0.3, sfx=AIR2, gain=-20),
    dict(id='label-primeros', t=T['primeros'], sfx=OK, gain=-17),
    dict(id='shutter-1', t=T['photo1'], sfx=CAM1, gain=-12),
    dict(id='shutter-2', t=T['photo2'], sfx=CAM1, gain=-14),
    dict(id='rcs-1', t=T['turn_rcs'], sfx=AIR3, gain=-15),
    dict(id='rcs-2', t=T['turn_rcs'] + 0.45, sfx=AIR1, gain=-18),
    dict(id='bubble', t=T['bubble'], sfx=POP, gain=-13),
    dict(id='point-earth', t=T['point'], sfx=CLOTH2, gain=-17),
    dict(id='ask-roll', t=T['ask'], sfx=QUEST, gain=-17),
    dict(id='latch-borman', t=T['latch_b'], sfx=LATCH, gain=-12),
    dict(id='latch-lovell', t=T['latch_l'], sfx=MCLICK, gain=-12),
    dict(id='float-1', t=T['latch_b'] + 0.25, sfx=ITEMS1, gain=-20),
    dict(id='float-2', t=T['latch_l'] + 0.3, sfx=CLOTH1, gain=-18),
    dict(id='roll-found', t=T['found'], sfx=OK, gain=-15),
    dict(id='roll-handoff', t=T['handoff'], sfx=SOFT, gain=-16),
    dict(id='roll-load', t=T['load'], sfx=MCLICK, gain=-14),
    dict(id='step-1', t=T['step'], sfx=SOFT, gain=-22),
    dict(id='shutter-earth', t=T['flash'], sfx=CAM2, gain=-9),
    dict(id='stack', t=T['stack'], sfx=ITEMS2, gain=-20),
    dict(id='photo-glow', t=T['glow'], sfx=OK, gain=-15),
    dict(id='q-pop', t=T['qpop'], sfx=POP, gain=-13),
]
for _k, _t in enumerate(LAPS):
    EVENTS.append(dict(id=f'lap-{_k + 1}', t=_t, sfx=TICK, gain=-13))
EVENTS.append(dict(id='lap-4', t=A['en_cuarta'] + 0.3, sfx=BEEP3, gain=-20))
EVENTS.sort(key=lambda e: e['t'])
EV = {e['id']: e['t'] for e in EVENTS}

SHOTS = [  # id, inicio, fin
    ('hook', 0.0, A['tres'] - 0.08),
    ('cabin', A['tres'] - 0.08, A['borman'] - 0.15),
    ('names', A['borman'] - 0.15, A['apolo'] - 0.25),
    ('orbit', A['apolo'] - 0.25, A['su'] - 0.1),
    ('job', A['su'] - 0.1, A['la_tierra_ya'] - 0.05),
    ('laps', A['la_tierra_ya'] - 0.05, A['en_cuarta'] - 0.05),
    ('turn', A['en_cuarta'] - 0.05, A['anders2'] - 0.1),
    ('shout', A['anders2'] - 0.1, A['pidio'] - 0.1),
    ('roll', A['pidio'] - 0.1, A['la_casi'] - 0.05),
    ('photo', A['la_casi'] - 0.05, A['fueron2'] - 0.1),
    ('legacy', A['fueron2'] - 0.1, A['que'] - 0.05),
    ('question', A['que'] - 0.05, END_SPEECH),
    ('ending', END_SPEECH, DUR),
]

# ---------------------------------------------------------------- subtítulos
CAPTION_GROUPS = [
    'En Nochebuena', 'de mil novecientos', 'sesenta y ocho,', 'tres astronautas', 'vieron algo', 'que nadie',
    'había visto:', 'la Tierra saliendo.',
    'Borman, Lovell', 'y Anders,', 'del Apolo ocho,', 'fueron los primeros', 'en dar vueltas', 'alrededor',
    'de la Luna.',
    'Su trabajo era', 'fotografiar la Luna.', 'La Tierra ya', 'había salido', 'tres veces,', 'sin que nadie',
    'la viera.',
    'En la cuarta vuelta,', 'la nave giró', 'y Anders gritó:', '¡Miren eso!', '¡Ahí sale', 'la Tierra!',
    'Pidió un rollo', 'a color, rápido.', 'Revolvieron', 'la cabina', 'buscando uno.',
    'La Tierra casi', 'se les escapa,', 'pero Anders', 'llegó a sacar', 'la foto.',
    'Fueron a estudiar', 'la Luna,', 'y lo más recordado', 'es una foto', 'de la Tierra.',
    '¿Qué habrías', 'gritado', 'en su lugar?',
]


def build_captions():
    caps, i = [], 0
    for text in CAPTION_GROUPS:
        n = len(text.split())
        chunk = WORDS[i:i + n]
        if ' '.join(w['word'] for w in chunk) != text:
            raise SystemExit(f'Subtítulo no coincide con la voz: {text!r} vs {[w["word"] for w in chunk]}')
        start = max(chunk[0]['start'], chunk[0]['end'] - 0.45)
        caps.append(dict(text=text, start=round(start, 3), last_end=chunk[-1]['end']))
        i += n
    if i != len(WORDS):
        raise SystemExit('Faltan palabras en los subtítulos')
    caps[0]['start'] = 0.0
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


def box_label(d, cx, y, txt, scale=2, col=CREAM, bg=NAVY, edge='#232b3d'):
    w, h = text_size(txt, scale, G)
    x0 = int(cx - w / 2)
    rect(d, (x0 - 5, y - 4, x0 + w + 5, y + h + 3), bg, edge)
    draw_label(d, (x0, y), txt, col, scale, True, G)
    return x0, w, h


_cache = {}


def starfield(img, box, seed=3, drift=0.0, dense=1.0):
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = box
    rng = random.Random(seed)
    n = int((x1 - x0) * (y1 - y0) / 90 * dense)
    for _ in range(n):
        x = x0 + int((rng.randrange(x1 - x0 + 40) - drift) % (x1 - x0 + 1))
        y = rng.randrange(y0, y1 + 1)
        d.point((x, y), fill=STAR if rng.random() < 0.3 else STAR_D)


# ---------------------------------------------------------------- la Tierra (disco pixel, media cara iluminada)


def earth_sprite(r):
    key = ('earth', r)
    if key in _cache:
        return _cache[key]
    s = Image.new('RGBA', (2 * r + 1, 2 * r + 1), (0, 0, 0, 0))
    px = s.load()
    for y in range(-r, r + 1):
        for x in range(-r, r + 1):
            if x * x + y * y > r * r + r * 0.6:
                continue
            u, v = x / r, y / r
            land = math.sin(u * 5.1 + 1.3) * math.cos(v * 4.3 - 0.4) + 0.5 * math.sin(u * 9 + v * 7) > 0.55
            cloud = math.sin(u * 7.3 - v * 3.1 + 2.0) * math.sin(v * 9.7 + u * 2.2) > 0.45
            col = CLOUDW if cloud else (LAND if land else (OCEAN_L if (x + y) % 5 == 0 else OCEAN))
            # terminador: la mitad de abajo queda en sombra (como se ve sobre el horizonte lunar)
            shade = v * 0.95 + u * 0.3
            if shade > 0.35:
                col = NIGHT
            elif shade > 0.18 and (x + y) % 2 == 0:
                col = NIGHT
            px[x + r, y + r] = hex_rgb(col) + (255,)
    _cache[key] = s
    return s


def paste_earth(img, cx, cy, r):
    s = earth_sprite(r)
    img.paste(s, (round(cx - r), round(cy - r)), s)


def moon_horizon(img, box, t, curve=0.004, base=None, scroll=0.0):
    """Horizonte lunar curvo dentro de `box`, con cráteres que se deslizan (la nave avanza)."""
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = box
    base = y1 - 14 if base is None else base
    cx = (x0 + x1) / 2
    for x in range(x0, x1 + 1):
        y = round(base + curve * (x - cx) ** 2)
        if y <= y1:
            d.line((x, y, x, y1), fill=MOON)
            d.point((x, y), fill=MOON_L)
    rng = random.Random(9)
    for _ in range(14):
        wx = rng.randrange(400)
        x = x0 + int((wx - scroll) % 400) - 40
        yy = rng.randrange(4, 30)
        r = rng.randrange(2, 5)
        y = round(base + curve * (x - cx) ** 2) + yy // 2 + 2
        if x0 + r < x < x1 - r and y + 1 < y1:
            d.ellipse((x - r, y - r // 2, x + r, y + r // 2), fill=MOON_D)
            d.line((x - r + 1, y - r // 2, x + r - 1, y - r // 2), fill=MOON_K)


def crater_field(img, box, scroll):
    """Superficie lunar vista desde arriba (cráteres que pasan), recortada a `box`."""
    x0, y0, x1, y1 = map(round, box)
    sub = Image.new('RGB', (x1 - x0 + 1, y1 - y0 + 1), MOON)
    d = ImageDraw.Draw(sub)
    w, h = sub.size
    rng = random.Random(17)
    for _ in range(max(4, w * h // 120)):
        wx, y, r = rng.randrange(300), rng.randrange(0, h), rng.randrange(2, 7)
        x = int((wx - scroll) % 300) - 30
        d.ellipse((x - r, y - r, x + r, y + r), fill=MOON_D)
        d.arc((x - r, y - r, x + r, y + r), 200, 340, fill=MOON_K)
        d.point((x + r // 2, y + r // 2), fill=MOON_L)
    img.paste(sub, (x0, y0))


def view(box, draw_fn, shape='round'):
    """Dibuja una vista al espacio recortada por una ventanilla (máscara pixel, sin suavizado)."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0 + 1, y1 - y0 + 1
    sub = Image.new('RGB', (w, h), SPACE)
    draw_fn(sub, w, h)
    mask = Image.new('L', (w, h), 0)
    md = ImageDraw.Draw(mask)
    if shape == 'circle':
        md.ellipse((0, 0, w - 1, h - 1), fill=255)
    else:
        md.rounded_rectangle((0, 0, w - 1, h - 1), radius=6, fill=255)
    return sub, mask


# ---------------------------------------------------------------- cabina en corte (escenario fijo)
FLOOR = 206
AFLOOR = FLOOR / 2
HIP_Y = AFLOOR - 16.8
MAIN_WIN = (92, 50, 143, 110)
BACK_WIN = (30, 66, 60, 96)             # ojo de buey de atrás (círculo)
LOCK_B = (14, 136, 32, 158)             # compartimento de Borman (pared izquierda)
LOCK_L = (56, 132, 70, 150)             # compartimento de Lovell (atrás, entre los dos)
HIPS = {'borman': (22.0, HIP_Y), 'lovell': (44.5, HIP_Y), 'anders': (66.0, HIP_Y)}
TAG_COL = {'borman': TEAL, 'lovell': GOLD, 'anders': RED}


def hull_bg():
    if 'hull' in _cache:
        return _cache['hull'].copy()
    img = Image.new('RGB', (W, H), SPACE)
    starfield(img, (0, 0, W - 1, H - 1), seed=5)
    d = ImageDraw.Draw(img)
    outer = [(2, 214), (177, 214), (138, 26), (42, 26)]
    inner = [(10, 206), (169, 206), (133, 34), (47, 34)]
    d.polygon(outer, fill=HULL, outline=INK)
    d.line((42, 27, 138, 27), fill=HULL_L)
    d.polygon(inner, fill=CABIN)
    bayer_gradient_poly(img, inner)
    # paneles y remaches
    for y in (60, 118, 176):
        xl = round(lerp(47, 10, (y - 34) / 172)) + 1
        xr = round(lerp(133, 169, (y - 34) / 172)) - 1
        d.line((xl, y, xr, y), fill=CABIN_D)
    d.rectangle((60, 112, 150, 124), fill=PANEL, outline=INK)       # tablero bajo la ventanilla
    # piso de la cabina (asientos plegados)
    d.rectangle((10, FLOOR, 169, FLOOR + 2), fill=HULL_D)
    d.line((10, FLOOR, 169, FLOOR), fill=HULL_L)
    # marco de la ventanilla principal y del ojo de buey
    x0, y0, x1, y1 = MAIN_WIN
    d.rounded_rectangle((x0 - 3, y0 - 3, x1 + 3, y1 + 3), radius=8, fill=HULL_D, outline=INK)
    bx0, by0, bx1, by1 = BACK_WIN
    d.ellipse((bx0 - 3, by0 - 3, bx1 + 3, by1 + 3), fill=HULL_D, outline=INK)
    for bx in (bx0 - 1, bx1 - 1):
        d.point((bx, (by0 + by1) // 2), fill=HULL_L)
    _cache['hull'] = img
    return img.copy()


def bayer_gradient_poly(img, poly):
    """Sombra con trama ordenada de 2x2 hacia arriba de la cabina (sin degradé suave)."""
    px = img.load()
    c_d = hex_rgb(CABIN_D)
    for y in range(34, 90):
        k = (90 - y) / 56
        xl = round(lerp(47, 10, (y - 34) / 172)) + 1
        xr = round(lerp(133, 169, (y - 34) / 172)) - 1
        for x in range(xl, xr + 1):
            th = ((x % 2) * 2 + (y % 2)) / 4
            if k > th + 0.1:
                px[x, y] = c_d


def panel_lights(d, t):
    for k in range(8):
        on = int(t * (1.3 + k * 0.17) + k * 0.7) % 3 != 0
        col = (GREEN, GOLD, RED, TEAL)[k % 4] if on else '#3a4350'
        d.rectangle((66 + k * 10, 116, 67 + k * 10, 117), fill=col)
    d.line((66, 120, 144, 120), fill='#323b4a')


def locker(d, box, u, content=True):
    """Compartimento: tapa con bisagra a la izquierda que se abre (u 0→1)."""
    x0, y0, x1, y1 = box
    rect(d, box, CABIN_D, INK)
    if u > 0.05:
        rect(d, (x0 + 1, y0 + 1, x1 - 1, y1 - 1), '#161b24')
        if content:
            d.rectangle((x0 + 3, y1 - 5, x1 - 3, y1 - 2), fill='#4d5a3c')
    w = round((x1 - x0) * (1 - 0.85 * u))
    rect(d, (x0, y0, x0 + w, y1), HULL_L if u > 0.05 else CABIN_L, INK)
    hx = x0 + w - 2
    d.line((hx, (y0 + y1) // 2 - 2, hx, (y0 + y1) // 2 + 2), fill=CREAM)
    return (hx, (y0 + y1) // 2)


def name_tags(d, t, show=('borman', 'lovell', 'anders'), times=None):
    for who in show:
        if times and t < times[who]:
            continue
        g = ease(seg(t, times[who], times[who] + 0.12)) if times else 1.0
        cx = round(HIPS[who][0] * 2)
        txt = who.upper()
        w, h = text_size(txt, 1, G)
        y = FLOOR + 3 + round(2 * (1 - g))
        rect(d, (cx - w // 2 - 2, y - 1, cx + w // 2 + 2, y + h), NAVY, TAG_COL[who])
        draw_label(d, (cx - w // 2, y), txt, CREAM, 1, False, G)


class Cast:
    def __init__(self):
        self.layer = Image.new('RGBA', (W // 2, H // 2), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.layer)

    def actor(self, who, hip=None, look=1, hands=None, feet=None, lean=0.0, expr='neutral', blink=False, knees=None):
        hip = HIPS[who] if hip is None else hip
        if feet is None:
            feet = {'left': (hip[0] - 2, AFLOOR), 'right': (hip[0] + 2, AFLOOR)}
        p = make_pose(hip, mode='idle', look=look, lean=lean, feet=feet, hand_offsets=hands, knee_bends=knees)
        draw_actor(self.layer, p, look=look, expression=expr, blink=blink)
        for side in ('left', 'right'):       # punta del pie hacia donde mira
            fx, fy = round(p[side + '_foot'][0]), round(p[side + '_foot'][1])
            self.d.point((fx + 3 * look, fy), fill=WHITE if side == 'left' else '#c7cbd1')
        hx, hy = round(p['head'][0]), round(p['head'][1])
        d = self.d
        # gorro de comunicaciones (genérico) con auriculares, y un parche de color en el pecho
        d.rectangle((hx - 4, hy - 5, hx + 4, hy - 4), fill='#e6e0cc')
        d.line((hx - 3, hy - 6, hx + 3, hy - 6), fill='#e6e0cc')
        d.rectangle((hx - 5 * look, hy - 1, hx - 5 * look, hy + 1), fill='#30343f')
        d.line((hx - 5 * look, hy + 1, hx - 2 * look, hy + 3), fill='#30343f')     # micrófono
        sx, sy = p['shoulder']
        cx, cy = round(lerp(sx, hip[0], 0.3)) + look, round(lerp(sy, hip[1], 0.3))
        d.rectangle((cx, cy, cx + 1, cy + 1), fill=TAG_COL[who])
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


def hand_xy(p, side):
    return (p[side + '_hand'][0] * 2, p[side + '_hand'][1] * 2)


IDLE_L, IDLE_R = (-2, 14.4), (2, 14.4)
SHRUG_L, SHRUG_R = (-9, 4), (9, 4)
WAVE = (5, -12)
CAM_UP_R, CAM_UP_L = (7.5, -6.0), (6.0, -4.5)     # cámara a la altura de la cara
PALM = (10.5, 2.5)


def blink_at(t, base=0.37):
    return (t * 0.53 + base) % 3.1 < 0.12


def camera_prop(img, x, y, look=1, flash=0.0):
    """Cámara genérica sin marca: cuerpo gris, lente oscura hacia donde mira."""
    d = ImageDraw.Draw(img)
    x, y = round(x), round(y)
    rect(d, (x - 4, y - 3, x + 4, y + 2), CAMERA, INK)
    d.line((x - 3, y - 2, x + 3, y - 2), fill='#c9ced6')
    lx = x + 5 * look
    rect(d, (min(lx, lx + 2 * look), y - 2, max(lx, lx + 2 * look), y + 1), CAMERA_D, INK)
    d.point((x - 2 * look, y - 4), fill=CAMERA_D)
    if flash > 0:
        sparkle(img, lx + 3 * look, y - 1, 2 + round(2 * flash), WHITE)


def film_roll(img, x, y, scale=1):
    """Rollo de película a color sin marca: lata con franjas de colores."""
    d = ImageDraw.Draw(img)
    x, y = round(x), round(y)
    s = scale
    rect(d, (x - 3 * s, y - 3 * s, x + 2 * s, y + 3 * s), '#3b3f48', INK)
    for k, c in enumerate((RED, GOLD, GREEN, OCEAN_L)):
        d.rectangle((x - 2 * s, y - 2 * s + k * s * 3 // 2, x + 1 * s, y - 2 * s + k * s * 3 // 2 + max(0, s - 1)),
                    fill=c)
    d.rectangle((x + 3 * s, y - 1 * s, x + 5 * s, y + 1 * s), fill='#c9b07a')


def photo_card(img, cx, cy, w, h, kind='luna', glow=0.0):
    d = ImageDraw.Draw(img)
    x0, y0 = round(cx - w / 2), round(cy - h / 2)
    x1, y1 = x0 + w - 1, y0 + h - 1
    rect(d, (x0, y0, x1, y1), PHOTO, INK)
    ix0, iy0, ix1, iy1 = x0 + 2, y0 + 2, x1 - 2, y1 - (5 if h > 20 else 3)
    if kind == 'luna':
        crater_field(img, (ix0, iy0, ix1, iy1), 10 * (cx % 7))
    else:   # la escena dibujada de la Tierra saliendo (no es la foto real)
        rect(d, (ix0, iy0, ix1, iy1), SPACE)
        r = max(3, (ix1 - ix0) // 6)
        paste_earth(img, (ix0 + ix1) / 2 + r, iy0 + (iy1 - iy0) * 0.42, r)
        moon_horizon(img, (ix0, iy0, ix1, iy1), 0, curve=0.9 / max(8, ix1 - ix0), base=iy1 - (iy1 - iy0) // 4)
        rect(d, (x0, y0, x1, y1), None, INK)
    if glow > 0:
        for k, (sx, sy) in enumerate(((x0 - 3, y0 + 3), (x1 + 3, y0 + 6), (x1 - 2, y1 + 3))):
            if glow > k * 0.25:
                sparkle(img, sx, sy, 2, GOLD)


# ---------------------------------------------------------------- vistas por las ventanillas


def main_view(t, mode, u=0.0):
    x0, y0, x1, y1 = MAIN_WIN

    def fn(sub, w, h):
        starfield(sub, (0, 0, w - 1, h - 1), seed=11, drift=t * 2)
        if mode == 'surface':          # mirando hacia abajo: la Luna llena la ventanilla
            crater_field(sub, (0, 0, w - 1, h - 1), t * 9)
            return
        if mode == 'empty':
            moon_horizon(sub, (0, 0, w - 1, h - 1), t, curve=0.006, base=h - 12, scroll=t * 9)
            return
        # la Tierra sobre el horizonte: u controla subida (rise) o deslizamiento (escape)
        if mode == 'rise':
            ex, ey = w * 0.55, lerp(h + 12, h * 0.38, u)
        elif mode == 'escape':
            ex, ey = lerp(w * 0.55, w + 6, u), h * 0.38 - 4 * u
        elif mode == 'center':
            ex, ey = w * 0.5, h * 0.40
        else:
            ex, ey = w * 0.6, lerp(h + 12, h * 0.75, u)
        paste_earth(sub, ex, ey, 9)
        moon_horizon(sub, (0, 0, w - 1, h - 1), t, curve=0.006, base=h - 12, scroll=t * 9)
    return view(MAIN_WIN, fn, 'round'), (x0, y0)


def back_view(t, earth_u):
    """Ojo de buey de atrás: la Tierra asoma (earth_u 0→1→0) sin que nadie la vea."""
    def fn(sub, w, h):
        starfield(sub, (0, 0, w - 1, h - 1), seed=23, dense=1.3)
        if earth_u > 0:
            paste_earth(sub, w * 0.5, lerp(h + 7, h * 0.45, earth_u), 6)
        moon_horizon(sub, (0, 0, w - 1, h - 1), t, curve=0.02, base=h - 8, scroll=t * 6)
    return view(BACK_WIN, fn, 'circle'), BACK_WIN[:2]


def cabin_stage(t, mode='empty', u=0.0, back_u=0.0, lockers=(0.0, 0.0)):
    img = hull_bg()
    (sub, mask), pos = main_view(t, mode, u)
    img.paste(sub, pos, mask)
    (sub, mask), pos = back_view(t, back_u)
    img.paste(sub, pos, mask)
    d = ImageDraw.Draw(img)
    panel_lights(d, t)
    hb = locker(d, LOCK_B, lockers[0])
    hl = locker(d, LOCK_L, lockers[1], content=False)
    if t >= T['name_a'] + 0.3:       # los carteles con nombres quedan puestos en la cabina
        name_tags(d, t)
    return img, hb, hl


# ---------------------------------------------------------------- 1. gancho: 24/12/1968, horizonte lunar, la nave pasa
def capsule_icon(img, x, y, s=1.0, ang=0.0, puff=0.0):
    """Nave genérica: cono de mando + módulo de servicio cilíndrico, sin marcas. ang en radianes (0 = punta a la derecha)."""
    d = ImageDraw.Draw(img)
    ca, sa = math.cos(ang), math.sin(ang)

    def P(px_, py_):
        return (round(x + (px_ * ca - py_ * sa) * s), round(y + (px_ * sa + py_ * ca) * s))
    d.polygon([P(-14, -6), P(-2, -6), P(-2, 6), P(-14, 6)], fill='#b8bcc4', outline=INK)     # servicio
    d.polygon([P(-16, -3), P(-14, -4), P(-14, 4), P(-16, 3)], fill='#6d7280', outline=INK)     # tobera
    d.polygon([P(-2, -6), P(9, -1), P(9, 1), P(-2, 6)], fill='#dcdfe4', outline=INK)           # cono
    d.point(P(2, -1), fill='#3a4a62')
    d.point(P(2, 0), fill='#3a4a62')
    if puff > 0:
        for k in range(3):
            q = P(-6 + 3 * k, -9 - round(4 * puff) - k)
            d.point(q, fill=CREAM)
            q = P(-6 + 3 * k, 9 + round(4 * puff) + k)
            d.point(q, fill=CREAM)


def shot_hook(t, frame):
    img = Image.new('RGB', (W, H), SPACE)
    starfield(img, (0, 0, W - 1, FLOOR), seed=2, drift=t * 1.5)
    moon_horizon(img, (0, 0, W - 1, H - 1), t, curve=0.0045, base=176, scroll=t * 6)
    # la Tierra asoma apenas por el borde derecho del horizonte
    peek = ease(seg(t, 1.7, 2.9))      # asoma apenas por el borde (silencioso; la salida con sonido es en la cabina)
    if peek > 0:
        sub = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        paste_earth(sub, 150, round(lerp(196, 178, peek)), 12)
        mask = Image.new('L', (W, H), 0)
        md = ImageDraw.Draw(mask)
        for x in range(W):
            y = round(176 + 0.0045 * (x - 90) ** 2)
            md.line((x, 0, x, y - 1), fill=255)
        img.paste(sub, (0, 0), Image.composite(sub.getchannel('A'), Image.new('L', (W, H), 0), mask))
        moon_horizon(img, (0, 0, W - 1, H - 1), t, curve=0.0045, base=176, scroll=t * 6) if peek < 0 else None
    # la nave cruza
    capsule_icon(img, lerp(-20, 150, seg(t, 0.0, 5.0)), 120 + 3 * math.sin(t * 1.6), 1.6)
    d = ImageDraw.Draw(img)
    if t >= EV['stamp-date'] - 0.05:
        g = ease(seg(t, EV['stamp-date'] - 0.05, EV['stamp-date'] + 0.08))
        sc = 3 if g < 1 else 2
        box_label(d, 90, 30 if sc == 2 else 27, '24/12/1968', sc, CREAM)
    if t >= EV['banner']:
        g = ease(seg(t, EV['banner'], EV['banner'] + 0.2))
        y = round(lerp(44, 58, g))
        box_label(d, 90, y, 'NOCHEBUENA', 1, GOLD)
        sparkle(img, 50, y + 3, 2, GOLD)
        sparkle(img, 130, y + 3, 2, GOLD)
    return img


# ---------------------------------------------------------------- 1b. en la cabina: se dan vuelta hacia la ventanilla
def shot_cabin(t, frame):
    rise = ease(seg(t, EV['earth-peek'], A['saliendo'] + 0.8))
    img, _, _ = cabin_stage(t, 'tease', rise)
    cast = Cast()
    for k, who in enumerate(('borman', 'lovell', 'anders')):
        turn = t >= A['nadie'] - 0.2 + k * 0.15
        hands = {'right': IDLE_R}
        expr = 'neutral'
        if turn:
            expr = 'shock' if t < A['saliendo'] + 0.4 else 'happy'
        if who == 'anders' and t >= A['saliendo'] - 0.1:
            hands['right'] = blend_hand(IDLE_R, point_to(HIPS[who], 1, (118, 92)), ease(seg(t, A['saliendo'] - 0.1, A['saliendo'] + 0.2)))
        cast.actor(who, look=1 if turn else -1, hands=hands, expr=expr, blink=blink_at(t, k))
    return cast.paste(img)


# ---------------------------------------------------------------- 2. nombres: cada uno saluda al oír su nombre
NAMES_END = {sid: b for sid, a, b in SHOTS}['names']   # fin del plano names


def shot_names(t, frame):
    img, _, _ = cabin_stage(t, 'empty')
    d = ImageDraw.Draw(img)
    times = {'borman': T['name_b'], 'lovell': T['name_l'], 'anders': T['name_a']}
    name_tags(d, t, times=times)
    cast = Cast()
    for k, who in enumerate(('borman', 'lovell', 'anders')):
        tt = times[who]
        # el saludo termina antes del corte a la órbita (el de Anders quedaba cortado por el plano)
        w_end = min(tt + 0.95, NAMES_END - 0.02)
        wv = ease(seg(t, tt - 0.05, tt + 0.15)) * (1 - ease(seg(t, w_end - 0.25, w_end)))
        hand = blend_hand(IDLE_R, WAVE, wv)
        hand = (hand[0] + (1.2 * math.sin((t - tt) * 14) if 0 < wv < 1.01 and wv > 0.6 else 0), hand[1])
        cast.actor(who, look=-1 if who == 'anders' else 1, hands={'right': hand},
                   expr='happy' if t >= tt else 'neutral', blink=blink_at(t, k))
    return cast.paste(img)


# ---------------------------------------------------------------- 3. órbita: la nave da vueltas a la Luna
MOON_C = (90, 128, 46)


def orbit_pos(a):
    cx, cy, r = MOON_C
    return cx + (r + 24) * math.cos(a), cy + (r * 0.55 + 10) * math.sin(a)


def moon_disc(img, laps_u=0.0):
    d = ImageDraw.Draw(img)
    cx, cy, r = MOON_C
    d.ellipse((cx - r - 1, cy - r - 1, cx + r + 1, cy + r + 1), fill=INK)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=MOON)
    for dx, dy, rr in ((-18, -14, 7), (10, -22, 5), (16, 8, 9), (-8, 18, 6), (-26, 6, 4), (26, -6, 4), (2, 0, 3)):
        d.ellipse((cx + dx - rr, cy + dy - rr, cx + dx + rr, cy + dy + rr), fill=MOON_D)
        d.arc((cx + dx - rr, cy + dy - rr, cx + dx + rr, cy + dy + rr), 200, 340, fill=MOON_K)
    # sombra del lado de atrás (trama)
    px = img.load()
    for y in range(cy - r, cy + r + 1):
        for x in range(cx - r, cx + r + 1):
            if (x - cx) ** 2 + (y - cy) ** 2 <= r * r and (x - cx) > r * 0.35 and (x + y) % 2 == 0:
                px[x, y] = hex_rgb(MOON_D)


def orbit_scene(t, a, ang_extra=0.0, puff=0.0, trail_from=None):
    img = Image.new('RGB', (W, H), SPACE)
    starfield(img, (0, 0, W - 1, H - 1), seed=31)
    paste_earth(img, 152, 52, 7)                     # la Tierra, lejos
    x, y = orbit_pos(a)
    behind = math.sin(a) < 0
    d = ImageDraw.Draw(img)
    if trail_from is not None:                       # estela punteada de la órbita recorrida
        n = int((a - trail_from) / 0.08)
        for k in range(max(0, n)):
            aa = trail_from + k * 0.08
            if math.sin(aa) >= 0 or True:
                qx, qy = orbit_pos(aa)
                if k % 2 == 0:
                    d.point((round(qx), round(qy)), fill=STAR_D)
    tang = math.atan2((MOON_C[2] * 0.55 + 10) * math.cos(a), -(MOON_C[2] + 24) * math.sin(a))
    if behind:
        capsule_icon(img, x, y, 1.5, tang + ang_extra, puff)
        moon_disc(img)
    else:
        moon_disc(img)
        capsule_icon(img, x, y, 1.5, tang + ang_extra, puff)
    return img


def shot_orbit(t, frame):
    a0 = SHOTS[3][1]
    a = math.pi * 0.85 - 2 * math.pi * 0.9 * seg(t, a0 + 0.2, SHOTS[3][2] - 0.2) * -1
    img = orbit_scene(t, a, trail_from=math.pi * 0.85)
    d = ImageDraw.Draw(img)
    if t >= EV['label-apolo']:
        g = ease(seg(t, EV['label-apolo'], EV['label-apolo'] + 0.12))
        box_label(d, 90, 24 + round(4 * (1 - g)), 'APOLO 8', 2, CREAM)
    if t >= EV['label-primeros']:
        g = ease(seg(t, EV['label-primeros'], EV['label-primeros'] + 0.12))
        box_label(d, 90, 196 + round(3 * (1 - g)), 'PRIMEROS EN', 1, GOLD)
        box_label(d, 90, 208 + round(3 * (1 - g)) - 2, 'ORBITAR LA LUNA', 1, GOLD) if False else None
    return img


# ---------------------------------------------------------------- 4. el trabajo: fotografiar la Luna (Anders con la cámara)
def anders_camera(cast, t, look=1, hip=None, up=1.0, expr='neutral', other=None):
    who = 'anders'
    hip = HIPS[who] if hip is None else hip
    hr = blend_hand(IDLE_R, CAM_UP_R, up)
    hl = blend_hand(IDLE_L, CAM_UP_L, up)
    hands = {'right': hr, 'left': hl}
    if other:
        hands.update(other)
    p = cast.actor(who, hip=hip, look=look, hands=hands, expr=expr, blink=blink_at(t, 2))
    return p


def moon_stack(img, n, x=154, y=196, dim=0.0):
    """Pila de fotos de la Luna sobre el tablero lateral (crece con cada disparo)."""
    for k in range(n):
        photo_card(img, x + (k % 2), y - 3 * k, 18, 14, 'luna')
    if dim > 0 and n:
        d = ImageDraw.Draw(img)
        top = y - 3 * (n - 1) - 7
        for yy in range(top, y + 8):
            for xx in range(x - 9, x + 11):
                if (xx + yy) % 2 == 0 and dim > 0.5:
                    d.point((xx, yy), fill='#3a4250')


def photos_taken(t):
    shots = [T['photo1'], T['photo2']] + [LAPS[k] + LAP_LEN * 0.55 for k in range(3)]
    return sum(1 for s in shots if t >= s + 0.15), shots


def shot_job(t, frame):
    img, _, _ = cabin_stage(t, 'surface')
    cast = Cast()
    cast.actor('borman', look=1, expr='neutral', blink=blink_at(t, 0))
    cast.actor('lovell', look=1, hands={'right': blend_hand(IDLE_R, point_to(HIPS['lovell'], 1, (118, 80)), ease(seg(t, A['su'] + 0.1, A['su'] + 0.4)) * (1 - ease(seg(t, A['fotografiar'] - 0.1, A['fotografiar'] + 0.2))))},
               expr='neutral', blink=blink_at(t, 1))
    up = ease(seg(t, A['su'] + 0.3, A['fotografiar']))
    p = anders_camera(cast, t, up=up)
    stage = cast.paste(img)
    n, shots = photos_taken(t)
    fl = max([1 - seg(t, s, s + 0.15) if t >= s else 0 for s in shots] + [0])
    hx, hy = hand_xy(p, 'right')
    camera_prop(stage, hx, hy, 1, fl)
    moon_stack(stage, n)
    return stage


# ---------------------------------------------------------------- 5. tres vueltas: la Tierra asoma atrás y nadie la ve
def lap_u(t):
    for k, s in enumerate(LAPS):
        if s - 0.2 <= t < s + LAP_LEN * 0.8:
            return ease(seg(t, s - 0.2, s + 0.35)) * (1 - ease(seg(t, s + LAP_LEN * 0.45, s + LAP_LEN * 0.8))), k + 1
    return 0.0, sum(1 for s in LAPS if t >= s)


def lap_counter(d, n, gold=False):
    box_label(d, 90, 10, f'VUELTA {n}', 1, GOLD if gold else CREAM)


def shot_laps(t, frame):
    u, k = lap_u(t)
    img, _, _ = cabin_stage(t, 'surface', back_u=u)
    d = ImageDraw.Draw(img)
    n = sum(1 for s in LAPS if t >= s)
    if n:
        lap_counter(d, n)
    cast = Cast()
    # todos miran la Luna (a la derecha); Borman lee el plan, Lovell señala cráteres
    pb = cast.actor('borman', look=1, hands={'right': (6, 6), 'left': (4, 7)}, expr='neutral', blink=blink_at(t, 0))
    pl = 0.5 + 0.5 * math.sin(t * 2.4)
    cast.actor('lovell', look=1, hands={'right': blend_hand(IDLE_R, point_to(HIPS['lovell'], 1, (120, 84)), pl)},
               expr='neutral', blink=blink_at(t, 1))
    p = anders_camera(cast, t, up=1.0)
    stage = cast.paste(img)
    # la libreta de Borman (en contacto con las dos manos)
    bx, by = hand_xy(pb, 'right')
    rect(ImageDraw.Draw(stage), (round(bx) - 3, round(by) - 5, round(bx) + 1, round(by) + 1), PHOTO, INK)
    nn, shots = photos_taken(t)
    fl = max([1 - seg(t, s, s + 0.15) if t >= s else 0 for s in shots] + [0])
    hx, hy = hand_xy(p, 'right')
    camera_prop(stage, hx, hy, 1, fl)
    moon_stack(stage, nn)
    # gag: un "?" chiquito junto al ojo de buey cuando la Tierra está arriba y nadie mira
    if u > 0.8:
        draw_label(ImageDraw.Draw(stage), (BACK_WIN[2] + 4, BACK_WIN[1] - 2), '?', TEAL, 1, True, G)
    return stage


# ---------------------------------------------------------------- 6. cuarta vuelta: la nave gira
TURN_LEN = 0.8   # el giro termina antes del corte a "Anders gritó"


# "En la cuarta vuelta": la nave sale de detrás de la Luna (borde derecho) y recorre el frente
# de la órbita hasta el punto del giro; así no hay hueco sin acción entre el gag y el giro.
ARC_A0, ARC_A1 = -math.pi * 0.35, math.pi * 0.5
ARC_T0 = SHOTS[6][1] + 0.1          # arranca apenas entra el plano
ARC_T1 = T['turn_rcs']              # llega justo cuando encienden los propulsores


def turn_angle(t):
    a = lerp(ARC_A0, ARC_A1, seg(t, ARC_T0, ARC_T1))
    return a + 0.12 * seg(t, ARC_T1, SHOTS[6][2])     # deriva lenta mientras gira


def shot_turn(t, frame):
    a = turn_angle(t)
    rot = math.pi * ease(seg(t, EV['rcs-1'], EV['rcs-1'] + TURN_LEN))
    puff = 1.0 if EV['rcs-1'] <= t < EV['rcs-1'] + TURN_LEN else 0.0
    img = orbit_scene(t, a, rot, puff, trail_from=ARC_A0)
    d = ImageDraw.Draw(img)
    lap_counter(d, 4, gold=True)
    if t >= EV['rcs-1'] + 0.1:
        g = ease(seg(t, EV['rcs-1'] + 0.1, EV['rcs-1'] + TURN_LEN))
        x, y = orbit_pos(a)
        # flecha de giro alrededor de la nave
        for k in range(int(10 * g)):
            aa = -math.pi / 2 + k * 0.32
            d.point((round(x + 15 * math.cos(aa)), round(y + 15 * math.sin(aa))), fill=TEAL)
    return img


# ---------------------------------------------------------------- 7. "¡Miren eso!": la Tierra sale por la ventanilla
def bubble(img, x, y, content, u=1.0):
    d = ImageDraw.Draw(img)
    if u <= 0:
        return
    w, h = 20, 15
    y = round(y + 3 * (1 - u))
    rect(d, (x - w // 2, y - h, x + w // 2, y), CREAM, INK)
    d.polygon([(x - 3, y), (x + 1, y), (x - 5, y + 4)], fill=CREAM, outline=INK)
    d.line((x - 3, y, x, y), fill=CREAM)
    if content == '!':
        draw_label(d, (x - 1, y - h + 4), '!', RED, 1, False, G)
        draw_label(d, (x + 3, y - h + 4), '!', RED, 1, False, G)
    elif content == 'roll':
        film_roll(img, x - 3, y - h // 2, 1)
        draw_label(d, (x + 4, y - h + 4), '?', NAVY, 1, False, G)


def shot_shout(t, frame):
    rise = ease(seg(t, SHOTS[7][1] + 0.2, A['tierra4'] + 0.6))
    img, _, _ = cabin_stage(t, 'rise', rise)
    n, _ = photos_taken(t)
    cast = Cast()
    look_b = t >= A['ahi'] - 0.1
    look_l = t >= A['ahi'] + 0.05
    cast.actor('borman', look=1 if look_b else -1, expr='shock' if look_b else 'neutral', blink=blink_at(t, 0))
    cast.actor('lovell', look=1 if look_l else -1,
               hands={'right': blend_hand(IDLE_R, CAM_UP_R if False else (3, -12.5), ease(seg(t, A['ahi'] + 0.3, A['ahi'] + 0.6)))},
               expr='shock' if look_l else 'neutral', blink=blink_at(t, 1))
    pt = ease(seg(t, T['point'], T['point'] + 0.25))
    p = anders_camera(cast, t, up=1 - ease(seg(t, SHOTS[7][1], SHOTS[7][1] + 0.3)),
                      expr='shock' if t < A['tierra4'] else 'happy',
                      other={'left': blend_hand(IDLE_L, point_to(HIPS['anders'], 1, (124, 70)), pt)} if pt > 0 else None)
    stage = cast.paste(img)
    hx, hy = hand_xy(p, 'right')
    camera_prop(stage, hx, hy, 1)
    moon_stack(stage, n)
    bu = ease(seg(t, T['bubble'], T['bubble'] + 0.15))
    if t < A['pidio'] - 0.2:
        bubble(stage, 140, 128, '!', bu)
    return stage


# ---------------------------------------------------------------- 8. el rollo a color: revuelven la cabina
FLOATERS = [  # objeto, compartimento, deriva (dx, dy por s), color
    ('lapiz', 'b', (9, -11), GOLD), ('libreta', 'b', (16, -6), PHOTO), ('bolsa', 'b', (5, -15), '#9a7a5a'),
    ('cuchara', 'l', (-4, -13), CAMERA), ('media', 'l', (11, -9), '#d0d4dc'),
]


def draw_floater(d, kind, x, y, col, t):
    x, y = round(x), round(y)
    if kind == 'lapiz':
        d.line((x - 3, y + 1, x + 3, y - 1), fill=col)
        d.point((x + 3, y - 1), fill=INK)
    elif kind == 'libreta':
        rect(d, (x - 3, y - 2, x + 3, y + 2), col, INK)
    elif kind == 'bolsa':
        rect(d, (x - 2, y - 3, x + 2, y + 2), col, INK)
    elif kind == 'cuchara':
        d.line((x - 3, y, x + 1, y), fill=col)
        d.rectangle((x + 2, y - 1, x + 3, y + 1), fill=col)
    else:
        d.line((x - 2, y - 2, x - 2, y + 1), fill=col)
        d.line((x - 2, y + 1, x + 2, y + 1), fill=col)


def roll_scene(t, frame, after=False):
    lb = ease(seg(t, T['latch_b'] - 0.15, T['latch_b'] + 0.05))
    ll = ease(seg(t, T['latch_l'] - 0.15, T['latch_l'] + 0.05))
    if after:
        lb = ll = 1.0
    mode, u = ('rise', 1.0)
    if t >= A['la_casi']:
        mode, u = 'escape', ease(seg(t, A['la_casi'] + 0.2, A['foto'] + 0.2)) * 0.62
    img, hb, hl = cabin_stage(t, mode, u, lockers=(lb, ll))
    d = ImageDraw.Draw(img)
    for kind, which, (vx, vy), col in FLOATERS:
        t0 = (T['latch_b'] if which == 'b' else T['latch_l']) + 0.1
        if t < t0:
            continue
        dt = t - t0
        ox, oy = ((LOCK_B[2] - 2, (LOCK_B[1] + LOCK_B[3]) // 2) if which == 'b' else
                  ((LOCK_L[0] + LOCK_L[2]) // 2, LOCK_L[1] + 4))
        # deriva frenada (gravedad cero), con leve vaivén; nunca entra en la banda de subtítulo
        k = 1 - math.exp(-dt * 0.9)
        x = ox + vx * k * 2.2 + 1.5 * math.sin(dt * 2 + vx)
        y = max(40, oy + vy * k * 2.2 + 1.2 * math.cos(dt * 1.7 + vy))
        draw_floater(d, kind, x, y, col, t)
    return img, hb, hl


def shot_roll(t, frame):
    img, hb, hl = roll_scene(t, frame)
    n, _ = photos_taken(t)
    cast = Cast()
    # Borman abre su compartimento (mano en la manija) y busca
    reach_b = ease(seg(t, T['latch_b'] - 0.45, T['latch_b'] - 0.15))
    # la mano toma la manija cerrada, tira (la tapa se abre) y entra a revolver
    hb0 = (LOCK_B[2] - 2, (LOCK_B[1] + LOCK_B[3]) // 2)
    inside_b = (LOCK_B[2] - 6, (LOCK_B[1] + LOCK_B[3]) // 2 + 3 + round(2 * math.sin(t * 9)))
    hand_b = blend_hand(IDLE_R, reach(HIPS['borman'], -1, hb0), reach_b) if reach_b > 0 else IDLE_R
    if t >= T['latch_b'] + 0.05:
        hand_b = blend_hand(hand_b, reach(HIPS['borman'], -1, inside_b), ease(seg(t, T['latch_b'] + 0.05, T['latch_b'] + 0.3)))
    turned_b = t >= T['latch_b'] - 0.6
    cast.actor('borman', look=-1 if turned_b else 1, hands={'right': hand_b},
               expr='shock' if t < T['found'] else 'happy', blink=blink_at(t, 0))
    # Lovell abre el suyo, saca el rollo y se lo pasa a Anders
    reach_l = ease(seg(t, T['latch_l'] - 0.45, T['latch_l'] - 0.15))
    turned_l = t >= T['latch_l'] - 0.6
    hl_target = reach(HIPS['lovell'], -1, (LOCK_L[2] - 2, (LOCK_L[1] + LOCK_L[3]) // 2)) if turned_l else IDLE_R
    hand_l = blend_hand(IDLE_R, hl_target, reach_l)
    roll_pos = None
    look_l = -1 if turned_l else 1
    if t >= T['found'] - 0.25:         # mete la mano en el compartimento y saca el rollo
        inside = (LOCK_L[2] - 4, (LOCK_L[1] + LOCK_L[3]) / 2 + 2)
        hand_l = blend_hand(hl_target, reach(HIPS['lovell'], -1, inside), ease(seg(t, T['found'] - 0.25, T['found'])))
        if t >= T['found']:
            up = ease(seg(t, T['found'], T['found'] + 0.3))
            hand_l = blend_hand(reach(HIPS['lovell'], -1, inside), (4, -12), up)
    give_mid = (HIPS['lovell'][0] + HIPS['anders'][0], (HIP_Y - 10) * 2)    # punto de entrega entre los dos (lógico)
    if t >= T['handoff'] - 0.5:
        look_l = 1
        hand_l = blend_hand((4, -12), reach(HIPS['lovell'], 1, give_mid), ease(seg(t, T['handoff'] - 0.5, T['handoff'])))
    pl = cast.actor('lovell', look=look_l, hands={'right': hand_l}, expr='happy' if t >= T['found'] else 'shock',
                    blink=blink_at(t, 1))
    if T['found'] <= t:
        roll_pos = hand_xy(pl, 'right')
    # Anders se da vuelta, pide con la palma y recibe el rollo
    palm = ease(seg(t, T['ask'] - 0.1, T['ask'] + 0.25))
    a_hands = {'right': IDLE_R, 'left': blend_hand(IDLE_L, (-PALM[0] * -1, PALM[1]), palm)}
    if t >= T['handoff'] - 0.5:
        a_hands['left'] = blend_hand(a_hands['left'], reach(HIPS['anders'], -1, give_mid), ease(seg(t, T['handoff'] - 0.5, T['handoff'])))
    pa = cast.actor('anders', look=-1 if t >= T['ask'] - 0.3 else 1, hands=a_hands,
                    expr='shock' if t < T['found'] else 'happy', blink=blink_at(t, 2))
    stage = cast.paste(img)
    hx, hy = hand_xy(pa, 'right')
    camera_prop(stage, hx, hy, -1 if t >= T['ask'] - 0.3 else 1)
    moon_stack(stage, n)
    if t >= T['handoff']:
        roll_pos = hand_xy(pa, 'left')
    if roll_pos:
        film_roll(stage, roll_pos[0], roll_pos[1] - 2)
    bu = ease(seg(t, T['ask'], T['ask'] + 0.15)) * (1 - ease(seg(t, T['found'], T['found'] + 0.1)))
    if bu > 0:
        bubble(stage, 132, 128, 'roll', bu)
    return stage


# ---------------------------------------------------------------- 9. la foto: la Tierra casi se escapa
A_STEP_X = HIPS['anders'][0] + 3.5


def shot_photo(t, frame):
    img, _, _ = roll_scene(t, frame, after=True)
    n, _ = photos_taken(t)
    cast = Cast()
    cast.actor('borman', look=1, expr='shock' if t < T['flash'] else 'happy', blink=blink_at(t, 0))
    cast.actor('lovell', look=1, hands={'right': blend_hand(IDLE_R, (3, -12.5), ease(seg(t, A['escapa'], A['escapa'] + 0.3)))},
               expr='shock' if t < T['flash'] else 'happy', blink=blink_at(t, 1))
    # Anders: carga el rollo (contacto con la cámara), da un paso a la derecha y apunta
    st = ease(seg(t, T['step'], T['step'] + 0.35))
    hip = (lerp(HIPS['anders'][0], A_STEP_X, st), HIP_Y + 0.6 * math.sin(math.pi * st))
    feet = {'left': (lerp(HIPS['anders'][0] - 2, A_STEP_X - 2, ease(seg(t, T['step'] + 0.15, T['step'] + 0.35))), AFLOOR),
            'right': (lerp(HIPS['anders'][0] + 2, A_STEP_X + 2, ease(seg(t, T['step'], T['step'] + 0.2))),
                      AFLOOR - 2.5 * math.sin(math.pi * seg(t, T['step'], T['step'] + 0.2)))}
    up = ease(seg(t, T['load'] + 0.3, T['step'] + 0.4))
    load = 1 - ease(seg(t, T['load'] - 0.2, T['load'])) if t < T['load'] else 0.0
    other = {'left': blend_hand(CAM_UP_L, (5.5, 0.5), load + (1 - up) * (t < T['load']))} if t < T['load'] + 0.3 else None
    p = anders_camera(cast, t, hip=hip, up=max(up, 0.45), expr='shock' if t < T['flash'] else 'happy', other=other)
    cast.d.point((0, 0), fill=(0, 0, 0, 0))
    _ = feet
    stage = cast.paste(img)
    hx, hy = hand_xy(p, 'right')
    fl = 1 - seg(t, T['flash'], T['flash'] + 0.2) if t >= T['flash'] else 0.0
    camera_prop(stage, hx, hy, 1, fl)
    if t < T['load']:
        film_roll(stage, hx - 6, hy + 1)
    moon_stack(stage, n)
    if T['flash'] <= t < T['flash'] + 0.12:           # destello de la toma
        stage = Image.blend(stage, Image.new('RGB', (W, H), '#fff6dd'), 0.55)
    if t >= T['flash'] + 0.15:                         # cuadro congelado: la escena dibujada
        g = ease(seg(t, T['flash'] + 0.15, T['flash'] + 0.45))
        photo_card(stage, 90, round(lerp(84, 80, g)), round(lerp(40, 62, g)), round(lerp(34, 54, g)), 'tierra')
    return stage


# ---------------------------------------------------------------- 10. lo más recordado: la foto de la Tierra
def legacy_stage(t, frame):
    img, _, _ = cabin_stage(t, 'center', lockers=(1.0, 1.0))
    n, _ = photos_taken(t)
    extra = int(6 * ease(seg(t, T['stack'], T['stack'] + 0.8)))
    moon_stack(img, n + extra, dim=ease(seg(t, T['glow'], T['glow'] + 0.3)))
    if t >= T['stack'] + 0.2:
        box_label(ImageDraw.Draw(img), 154, 196 - 3 * (n + extra) - 22, 'LUNA', 1, CREAM)
    g = ease(seg(t, T['glow'], T['glow'] + 0.35))
    photo_card(img, 90, 80 - round(4 * g), round(lerp(62, 70, g)), round(lerp(54, 60, g)), 'tierra', glow=g)
    if g > 0.9:
        box_label(ImageDraw.Draw(img), 90, 18, 'TIERRA', 1, GOLD)
    return img


PHOTO_PT = (A['foto2'] - 0.1, A['tierra_fin'] + 0.5)   # Borman señala la foto en "una foto de la Tierra"


def legacy_cast(t, img, shrug=0.0, q=False):
    cast = Cast()
    pt = ease(seg(t, T['stack'] - 0.1, T['stack'] + 0.2)) * (1 - ease(seg(t, T['glow'] - 0.1, T['glow'] + 0.2)))
    # "es una foto de la Tierra": Borman pasa de la pila de la Luna a señalar la foto de la Tierra
    # (sin contacto, brazo de largo fijo; la línea del brazo cae dentro del cuadro de la foto)
    fp = ease(seg(t, PHOTO_PT[0], PHOTO_PT[0] + 0.25)) * (1 - ease(seg(t, PHOTO_PT[1] - 0.25, PHOTO_PT[1])))
    hb = blend_hand(IDLE_R, point_to(HIPS['borman'], 1, (150, 170)), pt)
    hf = blend_hand(IDLE_L, point_to(HIPS['borman'], 1, (90, 90)), fp)   # brazo blanco: se lee sobre el compartimento
    cast.actor('borman', look=1, hands={'right': hb, 'left': hf}, expr='neutral' if t < T['glow'] else 'happy', blink=blink_at(t, 0))
    cast.actor('lovell', look=1, expr='neutral' if t < T['glow'] else 'happy', blink=blink_at(t, 1))
    hands = {'right': blend_hand(IDLE_R, SHRUG_R, shrug), 'left': blend_hand(IDLE_L, SHRUG_L, shrug)}
    pa = cast.actor('anders', look=-1 if t >= T['glow'] + 0.4 else 1, hands=hands, expr='happy' if t >= T['glow'] else 'neutral',
               blink=blink_at(t, 2))
    stage = cast.paste(img)
    # la cámara queda colgando de la correa en el hombro de Anders (no flota)
    sx, sy = pa['shoulder'][0] * 2, pa['shoulder'][1] * 2
    px_line(stage, round(sx), round(sy), round(sx) + 3, round(sy) + 12, INK)
    camera_prop(stage, sx + 4, sy + 15, 1)
    return stage


def shot_legacy(t, frame):
    return legacy_cast(t, legacy_stage(t, frame))


def question_stage(t, frame):
    img = legacy_stage(t, frame)
    shrug = ease(seg(t, T['qpop'] + 0.1, T['qpop'] + 0.45))
    stage = legacy_cast(t, img, shrug)
    if t >= EV['q-pop']:
        u = ease(seg(t, EV['q-pop'], EV['q-pop'] + 0.25))
        y = round(140 - 8 * (1 - u) + (2 * math.sin((t - EV['q-pop']) * 6) if t > EV['q-pop'] + 0.25 else 0))
        draw_label(ImageDraw.Draw(stage), (128, y - 46), '?', TEAL, 3, True, G)
    return stage


def shot_question(t, frame):
    return question_stage(t, frame)


ENDING = EndingPlan(lines=('FUERON POR LA LUNA', 'Y VIERON SU CASA.'), start_frame=round(END_SPEECH * FPS),
                    fps=Fraction(FPS, 1), frames_per_character=2, canvas=(W, H), font_scale=1,
                    line_y=(140, 154), margin=20)


def shot_ending(t, frame):
    img = question_stage(t, frame)
    dim = Image.new('RGB', (W, H), '#0b0d16')
    img = Image.blend(img, dim, 0.35 * ease(seg(t, END_SPEECH, END_SPEECH + 0.5)))
    ImageDraw.Draw(img).rectangle((22, 133, 157, 168), fill=NAVY, outline='#232b3d')
    img = ENDING.draw(img, frame)
    return Image.blend(img, Image.new('RGB', (W, H), '#000000'), ease(seg(t, DUR - 0.7, DUR)))


SHOT_FN = {
    'hook': shot_hook, 'cabin': shot_cabin, 'names': shot_names, 'orbit': shot_orbit, 'job': shot_job,
    'laps': shot_laps, 'turn': shot_turn, 'shout': shot_shout, 'roll': shot_roll, 'photo': shot_photo,
    'legacy': shot_legacy, 'question': shot_question, 'ending': shot_ending,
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
