#!/usr/bin/env python3
"""Renderer B7 (pixel theater, 9:16 nativo) — v1 2026-12-22: Jingle Bells en órbita.

Copiado de plantillas/B7/render_b7.py: misma gramática (lienzo 180x320 ampliado 6x con vecino
más cercano, 24 fps, actores en capa 90x160 ampliada 2x, alfabeto B7 + mapa de tildes, banda de
subtítulo y=220-242, margen 32). Se reescribieron solo escenas, textos y tiempos.
Una sola lista de eventos (EVENTS) alimenta imagen y sonido; los tiempos salen de
audio/words.json (voz Achird). La melodía de la armónica (MELODY) también es compartida
entre los cuadros (notas, sacudidas) y el audio sintetizado (director/sfx_propios.py).

Uso:
  python3 render_b7.py still T out.png
  python3 render_b7.py sheet out.png [t1,t2,...]
  python3 render_b7.py check            (recorre todos los cuadros en memoria)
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
FLOOR = 206            # suelo lógico
AFLOOR = FLOOR / 2     # suelo en la capa de actores (2x)
HIP_Y = AFLOOR - 16.8
BAND = (0, 220, 179, 242)
CAP_Y = 226
CAP_MARGIN = 32        # ancho máximo 116/180 = 64.4 % (tope 65 %)

# ---------------------------------------------------------------- tipografía (sin cambios de la plantilla)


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


# ---------------------------------------------------------------- palabras de la voz (anclas)
WORDS = json.loads((RUN / 'audio/words.json').read_text())['words']


def _norm(w):
    import unicodedata
    w = unicodedata.normalize('NFD', w.lower())
    return ''.join(c for c in w if c.isalnum() and unicodedata.category(c) != 'Mn')


def wi(token, occ=1, after=0):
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

_iTREM = wi('tremendos!')
A = dict(
    navidena=ts('navideña'), dice=ts('dice'), navidad=ts('Navidad.'), y_un=ts('Y'), sono=ts('sonó'),
    espacio1=ts('espacio.'), es=ts('Es'), mil1=ts('mil'), siete=ts('siete'), paseos=ts('paseos'), trineo=ts('trineo,'),
    nada=ts('nada'), con=ts('Con'), anos=ts('años'), pegada=ts('pegada'), fiestas=ts('fiestas.'),
    en_dic=WORDS[wi('diciembre') - 1]['start'], mil2=ts('mil', 2), stafford=ts('Stafford'), schirra=ts('Schirra'),
    orbitan=ts('orbitan'), gemini=ts('Gemini'), stafford2=ts('Stafford', 2), avisa=ts('avisa'), radio=ts('radio:'),
    veo=ts('veo'), satelite=ts('satélite'), que_parece=ts('que', 1, wi('satélite')), hacernos=ts('hacernos'),
    senas_end=te('señas.'), era=ts('Era'), broma=ts('broma:'), insinuaba=ts('insinuaba'), papa=ts('Papá'),
    noel_end=te('Noel.'), sacan=max(ts('Sacan'), te('Sacan') - 0.45), armonica=ts('armónica'),
    cascabeles=ts('cascabeles,'), tocan=ts('tocan'), jingle=ts('Jingle'), fue=ts('Fue'), primera=ts('primera'),
    instrumentos=ts('instrumentos'), espacio2=ts('espacio.', 2), desde=ts('Desde'), dijeron=ts('dijeron:'),
    son=ts('¡son'), trem_end=te('tremendos!'), una_c=ts('Una', 1, _iTREM), trineos=ts('trineos'),
    termino=ts('terminó'), orbita=ts('órbita.'), que_q=ts('¿Qué', 1, _iTREM), instrumento=ts('instrumento'),
    llevarias=ts('llevarías'),
)

# ---------------------------------------------------------------- paleta
SPACE, STAR, STAR_D = '#070a14', '#e8e6d8', '#7c8096'
OCEAN, OCEAN_L, LAND, CLOUDW, NIGHT = '#2f62b8', '#4f86d6', '#6f8f4e', '#f2f2ee', '#0c1730'
HULL, HULL_L, HULL_D = '#4a5262', '#6a7488', '#2a303c'
CABIN, CABIN_D = '#3a4250', '#2c3340'
PANEL = '#232a36'
NAVY = '#141a28'
GOLD, GOLD_D = '#e7b94c', '#b8862e'
RED, RED_D = '#c45a4a', '#8e3b30'
GREEN = '#6fbf73'
WOOD, WOOD_D = '#7a5236', '#553823'
SNOWC, SNOW_S = '#e9eef4', '#b9c6d8'
CURTAIN, CURTAIN_D, CURTAIN_L = '#8e2f3a', '#5f1d27', '#b2434f'
SILVER = '#c9ced6'

# ---------------------------------------------------------------- melodía compartida (imagen + audio)
# "Jingle Bells" (James Lord Pierpont, 1857; dominio público): estribillo corto.
BEAT = 0.19
MELODY = [  # (pulso de inicio, pulsos, frecuencia Hz)
    (0, 1, 659.26), (1, 1, 659.26), (2, 2, 659.26),
    (4, 1, 659.26), (5, 1, 659.26), (6, 2, 659.26),
    (8, 1, 659.26), (9, 1, 783.99), (10, 1.5, 523.25), (11.5, 0.5, 587.33), (12, 4, 659.26),
]
TUNE_T0 = round(A['jingle'] - 0.30, 3)
TUNE_LEN = 16 * BEAT
NOTE_TIMES = [round(TUNE_T0 + b * BEAT, 3) for b, _, _ in MELODY]

# ---------------------------------------------------------------- guion de eventos
# Cada evento: id, t (disparo), sfx (archivo), gain (dB); 'dur' opcional = loop recortado con fundidos.
# 'propio/...' = sonido sintetizado por el proyecto (director/sfx_propios.py, en sfx/).
CLOTH1, CLOTH2 = 'kenney-rpg/cloth1.ogg', 'kenney-rpg/cloth2.ogg'
SOFT, SOFT_H, WOODL = ('kenney-impact/impactSoft_medium_000.ogg', 'kenney-impact/impactSoft_heavy_000.ogg',
                       'kenney-impact/impactWood_light_000.ogg')
POP, SHINE, QUEST = 'kenney-interface/glass_002.ogg', 'kenney-interface/glass_004.ogg', 'kenney-interface/question_001.ogg'
CLICK, SWITCH, SCRATCH = 'kenney-interface/click_001.ogg', 'kenney-interface/switch_001.ogg', 'kenney-interface/scratch_004.ogg'
SWISH2, SWISH3 = 'artisticdude-swishes/swish-2.wav', 'artisticdude-swishes/swish-3.wav'
HUM = 'rubberduck-general-100-2/sfx100v2_loop_machine_02.ogg'
TROT = 'horse-trotting/Trot.ogg'
TONE = 'kenney-digital/threeTone1.ogg'
SNOWSTEP = 'kenney-impact/footstep_snow_000.ogg'
BELLS = 'propio/cascabeles.wav'
BELLS_LOOP = 'propio/cascabeles-trote.wav'
RADIO = 'propio/radio-estatica.wav'
TUNE = 'propio/armonica-jingle-bells.wav'

T = dict(
    curtain=0.15, shake1=round(A['navidena'] + 0.02, 3), shake2=round(A['navidena'] + 0.45, 3),
    cord=round(A['navidad'] - 0.05, 3), flap=round(A['navidad'] + 0.22, 3),
    release=round(A['y_un'] + 0.15, 3), ring=A['sono'], stars=A['espacio1'],
    sign1857=round(A['mil1'] + 0.30, 3), stop=round(A['con'] - 0.2, 3), jb_sign=round(A['con'] + 0.12, 3),
    tree=A['anos'], garland=A['pegada'], star_grab=round(A['pegada'] + 0.25, 3), star_place=A['fiestas'],
    date=round(A['mil2'] + 0.2, 3), tag_st=A['stafford'], tag_sc=A['schirra'], panel=A['gemini'],
    mic=round(A['stafford2'] + 0.1, 3), static1=A['radio'], bubble=A['satelite'],
    speaker=round(A['que_parece'] - 0.05, 3), blip=A['hacernos'],
    cover=A['broma'], reveal=A['insinuaba'], santa_bells=A['papa'],
    mic_hang=round(A['sacan'] - 0.2, 3), harm_out=A['armonica'], bells_out=A['cascabeles'],
    bells_shake=round(A['cascabeles'] + 0.35, 3),
    banner=A['primera'], icons=A['instrumentos'],
    talk=A['dijeron'], reply=A['son'], slap1=round(A['son'] + 0.45, 3), slap2=round(A['son'] + 0.85, 3),
    split_bells=round(A['una_c'] + 0.2, 3), fly=A['termino'], arrive=A['orbita'],
    qmark=A['que_q'], q_icons=round(A['instrumento'] + 0.1, 3),
)

SHOTS = [  # id, inicio, fin
    ('hook', 0.0, round(A['y_un'] - 0.1, 2)),
    ('rise', round(A['y_un'] - 0.1, 2), round(A['es'] - 0.3, 2)),
    ('sleigh', round(A['es'] - 0.3, 2), round(A['con'] - 0.25, 2)),
    ('holiday', round(A['con'] - 0.25, 2), round(A['en_dic'] - 0.3, 2)),
    ('orbit', round(A['en_dic'] - 0.3, 2), round(A['stafford'] - 0.15, 2)),
    ('crew', round(A['stafford'] - 0.15, 2), round(A['stafford2'] - 0.15, 2)),
    ('radio', round(A['stafford2'] - 0.15, 2), round(A['que_parece'] - 0.1, 2)),
    ('control', round(A['que_parece'] - 0.1, 2), round(A['era'] - 0.15, 2)),
    ('santa', round(A['era'] - 0.15, 2), round(A['sacan'] - 0.25, 2)),
    ('play', round(A['sacan'] - 0.25, 2), round(A['fue'] - 0.05, 2)),
    ('first', round(A['fue'] - 0.05, 2), round(A['desde'] - 0.15, 2)),
    ('tremendos', round(A['desde'] - 0.15, 2), round(A['una_c'] - 0.15, 2)),
    ('split', round(A['una_c'] - 0.15, 2), round(A['que_q'] - 0.25, 2)),
    ('question', round(A['que_q'] - 0.25, 2), END_SPEECH),
    ('ending', END_SPEECH, DUR),
]
SH = {sid: (a, b) for sid, a, b in SHOTS}

EVENTS = [
    dict(id='curtain-open', t=T['curtain'], sfx=CLOTH1, gain=-9),
    dict(id='bell-shake-1', t=T['shake1'], sfx=BELLS, gain=-11),
    dict(id='bell-shake-2', t=T['shake2'], sfx=BELLS, gain=-12),
    dict(id='cord-pull', t=T['cord'], sfx=CLOTH2, gain=-10),
    dict(id='x-flap', t=T['flap'], sfx=SOFT_H, gain=-10),
    dict(id='bell-release', t=T['release'], sfx=SWISH2, gain=-13),
    dict(id='bell-ring', t=T['ring'], sfx=BELLS, gain=-9),
    dict(id='stars-on', t=T['stars'], sfx=SHINE, gain=-15),
    dict(id='hooves', t=SH['sleigh'][0], sfx=TROT, gain=-17, dur=round(T['stop'] + 0.35 - SH['sleigh'][0], 3)),
    dict(id='sleigh-bells', t=SH['sleigh'][0], sfx=BELLS_LOOP, gain=-22, dur=round(T['stop'] + 0.35 - SH['sleigh'][0], 3)),
    dict(id='sign-1857', t=T['sign1857'], sfx=SOFT, gain=-8),
    dict(id='jb-sign', t=T['jb_sign'], sfx=SOFT, gain=-9),
    dict(id='tree-pop', t=T['tree'], sfx=POP, gain=-11),
    dict(id='garland-drop', t=T['garland'], sfx=CLOTH1, gain=-13),
    dict(id='star-place', t=T['star_place'], sfx=SHINE, gain=-12),
    dict(id='date-stamp', t=T['date'], sfx=SOFT_H, gain=-10),
    dict(id='hum-1', t=SH['crew'][0], sfx=HUM, gain=-33, dur=round(SH['control'][0] - SH['crew'][0], 3)),
    dict(id='tag-stafford', t=T['tag_st'], sfx=POP, gain=-15),
    dict(id='tag-schirra', t=T['tag_sc'], sfx=POP, gain=-15),
    dict(id='panel-press', t=T['panel'], sfx=CLICK, gain=-9),
    dict(id='panel-tone', t=round(T['panel'] + 0.06, 3), sfx=TONE, gain=-19),
    dict(id='mic-grab', t=T['mic'], sfx=CLICK, gain=-10),
    dict(id='radio-static-1', t=T['static1'], sfx=RADIO, gain=-15),
    dict(id='bubble-pop', t=T['bubble'], sfx=POP, gain=-16),
    dict(id='speaker-static', t=T['speaker'], sfx=RADIO, gain=-17),
    dict(id='screen-blip', t=T['blip'], sfx=TONE, gain=-20),
    dict(id='hum-2', t=SH['santa'][0], sfx=HUM, gain=-33, dur=round(SH['first'][0] - SH['santa'][0], 3)),
    dict(id='santa-reveal', t=T['reveal'], sfx=SHINE, gain=-13),
    dict(id='santa-bells', t=T['santa_bells'], sfx=BELLS, gain=-13),
    dict(id='mic-hang', t=T['mic_hang'], sfx=CLICK, gain=-11),
    dict(id='harmonica-out', t=T['harm_out'], sfx=CLOTH1, gain=-12),
    dict(id='bells-out', t=T['bells_out'], sfx=CLOTH2, gain=-12),
    dict(id='bells-shake', t=T['bells_shake'], sfx=BELLS, gain=-11),
    dict(id='banner-drop', t=T['banner'], sfx=SOFT_H, gain=-10),
    dict(id='icons-pop', t=T['icons'], sfx=POP, gain=-13),
    dict(id='talk-button', t=T['talk'], sfx=CLICK, gain=-9),
    dict(id='reply-static', t=T['reply'], sfx=RADIO, gain=-21),
    dict(id='desk-slap-1', t=T['slap1'], sfx=WOODL, gain=-9),
    dict(id='desk-slap-2', t=T['slap2'], sfx=WOODL, gain=-11),
    dict(id='split-hooves', t=SH['split'][0], sfx=TROT, gain=-21, dur=1.9),
    dict(id='split-bells', t=T['split_bells'], sfx=BELLS, gain=-11),
    dict(id='bell-fly', t=T['fly'], sfx=SWISH3, gain=-13),
    dict(id='bell-arrive', t=T['arrive'], sfx=SHINE, gain=-12),
    dict(id='question-pop', t=T['qmark'], sfx=QUEST, gain=-12),
    dict(id='question-icons', t=T['q_icons'], sfx=POP, gain=-14),
]
EV = {e['id']: e['t'] for e in EVENTS}

# ---------------------------------------------------------------- subtítulos (grupos semánticos cortos)
CAPTION_GROUPS = [
    'La canción más', 'navideña del mundo', 'no dice ni una vez', 'la palabra Navidad.',
    'Y un día sonó', 'en el espacio.',
    'Es de mil', 'ochocientos', 'cincuenta y siete', 'y habla de paseos', 'en trineo,', 'nada más.',
    'Con los años', 'quedó pegada', 'a las fiestas.',
    'En diciembre', 'de mil novecientos', 'sesenta y cinco,', 'Stafford y Schirra', 'orbitan la Tierra',
    'en la Gemini seis.',
    'Stafford avisa', 'por radio:', 'veo un satélite', 'que parece', 'hacernos señas.',
    'Era una broma:', 'insinuaba', 'que era Papá Noel.',
    'Sacan una armónica', 'chiquita', 'y unos cascabeles,', 'y tocan', 'Jingle Bells.',
    'Fue la primera vez', 'que se tocaron', 'instrumentos', 'en el espacio.',
    'Desde la Tierra', 'les dijeron:', '¡son tremendos!',
    'Una canción', 'de trineos', 'terminó en órbita.',
    '¿Qué instrumento', 'te llevarías', 'al espacio?',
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
_cache = {}


def rect(d, box, fill, outline=None):
    d.rectangle(box, fill=fill, outline=outline)


def sparkle(img, x, y, r, col=TEAL):
    x, y = round(x), round(y)
    px_line(img, x - r, y, x + r, y, col)
    px_line(img, x, y - r, x, y + r, col)
    if r >= 3:
        for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            px_line(img, x + dx, y + dy, x + dx * (r // 2), y + dy * (r // 2), col)
    if 0 <= x < img.width and 0 <= y < img.height:
        img.putpixel((x, y), hex_rgb(WHITE))


def box_label(d, cx, y, txt, scale=2, col=CREAM, bg=NAVY, edge='#232b3d'):
    w, h = text_size(txt, scale, G)
    x0 = int(cx - w / 2)
    rect(d, (x0 - 5, y - 4, x0 + w + 5, y + h + 3), bg, edge)
    draw_label(d, (x0, y), txt, col, scale, True, G)
    return x0, w, h


def zoom2(stage, cx, cy):
    cw, ch = W // 2, H // 2
    x0 = int(clamp(round(cx - cw / 2), 0, W - cw))
    y0 = int(clamp(round(cy - ch / 2), 0, H - ch))
    return stage.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.Resampling.NEAREST), (x0, y0)


def starfield(img, box, seed=3, drift=0.0, dense=1.0, frame=0):
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = box
    rng = random.Random(seed)
    n = int((x1 - x0) * (y1 - y0) / 90 * dense)
    for i in range(n):
        x = x0 + int((rng.randrange(x1 - x0 + 40) - drift) % (x1 - x0 + 1))
        y = rng.randrange(y0, y1 + 1)
        bright = rng.random() < 0.3
        if (frame // 6 + i) % 9:
            d.point((x, y), fill=STAR if bright else STAR_D)


def note(img, x, y, col=CREAM):
    """Nota musical pixel (corchea): cabeza 3x2, plica y banderín."""
    d = ImageDraw.Draw(img)
    x, y = round(x), round(y)
    rect(d, (x, y, x + 2, y + 1), col)
    d.line((x + 2, y - 5, x + 2, y), fill=col)
    d.point((x + 3, y - 5), fill=col)
    d.point((x + 4, y - 4), fill=col)
    d.point((x + 1, y + 2), fill=INK)
    d.point((x + 3, y + 1), fill=INK)


def jingle_bell(img, x, y, r=4, ring=0.0):
    """Cascabel dorado: esfera con ranura y argolla; `ring` dibuja vibración."""
    d = ImageDraw.Draw(img)
    x, y = round(x), round(y)
    px_circle(img, x, y, r, fill=GOLD, outline=INK)
    d.line((x - r + 2, y + 1, x + r - 2, y + 1), fill=INK)
    d.point((x, y + 2), fill=INK)
    d.point((x - r // 2, y - r // 2), fill='#fff0cc')
    px_circle(img, x, y - r - 1, 1, outline=GOLD_D)
    if ring > 0:
        for s in (-1, 1):
            d.line((x + s * (r + 2), y - 2, x + s * (r + 2), y + 1), fill=CREAM)
            if ring > 0.5:
                d.line((x + s * (r + 4), y - 3, x + s * (r + 4), y + 2), fill='#9aa0ab')


def harmonica(img, x, y):
    d = ImageDraw.Draw(img)
    x, y = round(x), round(y)
    rect(d, (x - 3, y - 1, x + 3, y + 1), SILVER, INK)
    for k in (-2, 0, 2):
        d.point((x + k, y), fill='#545a66')


def bell_cluster(img, x, y, frame, shake=0.0):
    """Tira de cascabeles colgando de la mano (x, y): correa y tres cascabeles chicos."""
    d = ImageDraw.Draw(img)
    x, y = round(x), round(y)
    sx = round(2 * shake * (1 if frame % 2 else -1))
    d.line((x, y, x + sx, y + 4), fill=WOOD_D)
    for k, (dx, dy) in enumerate(((-2, 5), (2, 6), (0, 8))):
        bx, by = x + sx + dx, y + dy
        rect(d, (bx - 1, by - 1, bx + 1, by + 1), GOLD, INK)
    if shake > 0.3:
        d.point((x + sx - 4, y + 4), fill=CREAM)
        d.point((x + sx + 4, y + 5), fill=CREAM)


def guitar(img, x, y):
    d = ImageDraw.Draw(img)
    x, y = round(x), round(y)
    px_circle(img, x, y + 4, 4, fill=WOOD, outline=INK)
    px_circle(img, x, y - 2, 3, fill=WOOD, outline=INK)
    d.point((x, y + 3), fill=INK)
    d.line((x, y - 4, x, y - 14), fill=WOOD_D)
    rect(d, (x - 1, y - 17, x + 1, y - 14), WOOD_D)


# ---------------------------------------------------------------- actores (capa 2x)


class Cast:
    def __init__(self, scale2=True):
        self.scale2 = scale2
        size = (W // 2, H // 2) if scale2 else (W, H)
        self.layer = Image.new('RGBA', size, (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.layer)

    def actor(self, hip, look=1, hands=None, feet=None, lean=0.0, expr='neutral', blink=False,
              acc='bowtie', knees=None, patch=None):
        if feet is None:
            feet = {'left': (hip[0] - 2, AFLOOR), 'right': (hip[0] + 2, AFLOOR)}
        p = make_pose(hip, mode='idle', look=look, lean=lean, feet=feet, hand_offsets=hands, knee_bends=knees)
        draw_actor(self.layer, p, look=look, expression=expr, blink=blink)
        d = self.d
        if acc not in ('tophat', 'santa'):   # sentado en un trineo: los pies quedan tapados
            for side in ('left', 'right'):   # punta del pie hacia donde mira (perfil legible)
                fx, fy = round(p[side + '_foot'][0]), round(p[side + '_foot'][1])
                d.point((fx + 3 * look, fy), fill=WHITE if side == 'left' else '#c7cbd1')
        hx, hy = round(p['head'][0]), round(p['head'][1])
        sx, sy = round(p['shoulder'][0]), round(p['shoulder'][1])
        if acc == 'bowtie':      # presentador del teatro: moño rojo y pelo
            d.point((sx - 1, sy), fill=RED)
            d.point((sx + 1, sy), fill=RED)
            d.point((sx, sy), fill=RED_D)
            d.line((hx - 3, hy - 5, hx + 3, hy - 5), fill=INK)
        elif acc == 'tophat':    # cochero de 1857: galera negra con cinta roja y bufanda
            d.line((hx - 5, hy - 5, hx + 5, hy - 5), fill='#15151c')
            d.rectangle((hx - 3, hy - 10, hx + 3, hy - 6), fill='#15151c')
            d.line((hx - 3, hy - 7, hx + 3, hy - 7), fill=RED)
            d.line((sx - 2, sy, sx + 2, sy), fill=RED)
            d.line((sx - 2 * look, sy + 1, sx - 3 * look, sy + 3), fill=RED)
        elif acc == 'comms':     # astronauta: gorro de comunicaciones con auricular y parche de color
            d.rectangle((hx - 4, hy - 5, hx + 4, hy - 4), fill='#e6e0cc')
            d.line((hx - 3, hy - 6, hx + 3, hy - 6), fill='#e6e0cc')
            d.rectangle((hx - 5 * look, hy - 1, hx - 5 * look, hy + 1), fill='#30343f')
            cx, cy = round(lerp(sx, hip[0], 0.3)) + look, round(lerp(sy, hip[1], 0.3))
            d.rectangle((cx, cy, cx + 1, cy + 1), fill=patch or TEAL)
        elif acc == 'headset':   # controlador en Tierra: vincha con auricular, micrófono y corbata
            d.line((hx - 4, hy - 5, hx + 4, hy - 5), fill='#30343f')
            d.rectangle((hx - 5 * look, hy - 1, hx - 5 * look, hy + 1), fill='#30343f')
            d.line((hx - 5 * look, hy + 1, hx - 1 * look, hy + 3), fill='#30343f')
            d.line((sx, sy + 1, sx, sy + 4), fill='#2f5fa8')
        elif acc == 'santa':     # Papá Noel (escala de lejos): gorro rojo con pompón y barba
            d.polygon([(hx - 4, hy - 3), (hx + 4, hy - 3), (hx - 3 * look, hy - 8)], fill=RED)
            d.line((hx - 4, hy - 3, hx + 4, hy - 3), fill=WHITE)
            d.point((hx - 4 * look, hy - 8), fill=WHITE)
            for bx, by in ((-2, 3), (-1, 4), (0, 4), (1, 4), (2, 3), (0, 5)):
                d.point((hx + bx * look + look, hy + by), fill=WHITE)
            d.line((sx, sy + 3, sx + look, sy + 3), fill=RED)
        return p

    def paste(self, stage):
        big = upscale(self.layer, 2) if self.scale2 else self.layer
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


def hand_xy(p, side, k=2):
    return (p[side + '_hand'][0] * k, p[side + '_hand'][1] * k)


def blink_at(t, base=0.37):
    return (t * 0.53 + base) % 3.1 < 0.12


IDLE_L, IDLE_R = (-2, 14.4), (2, 14.4)
SHRUG_L, SHRUG_R = (-9, 4), (9, 4)
PALM = (10.5, 2.5)
MOUTH = (4.5, -6.0)          # mano frente a la boca (local al hombro)
WAVE_A, WAVE_B = (4, -12), (7, -10.5)

# ================================================================ 1-2 · TEATRO (gancho, cascabel que sube)
LEADER_HIP = (42.0, HIP_Y)               # logical x 84
CORD = (100, 136)                        # punta de la cuerda que tira el presentador
SIGN = (104, 62, 160, 84)                # cartel colgante NAVIDAD
BELL_HAND_R = (7.0, 5.0)


def theater_bg(night=0.0, frame=0):
    """Escenario: telón de fondo que se vuelve cielo estrellado (trama ordenada) a medida que `night` sube."""
    key = ('theater', round(night * 8))
    if key in _cache:
        base = _cache[key].copy()
    else:
        base = Image.new('RGB', (W, H), '#28406a')
        bayer_gradient(base, 14, FLOOR, hex_rgb('#1e3358'), hex_rgb('#3a5a86'))
        px = base.load()
        k = round(night * 8) / 8
        if k > 0:
            for y in range(14, FLOOR):
                for x in range(W):
                    th = (((x % 4) * 4 + (y % 4)) * 7 % 16) / 16
                    if k > th:
                        px[x, y] = hex_rgb(SPACE)
        d = ImageDraw.Draw(base)
        # tablado
        rect(d, (0, FLOOR, W - 1, H - 1), WOOD_D)
        d.line((0, FLOOR, W - 1, FLOOR), fill='#a37450')
        for y in (FLOOR + 8, FLOOR + 18, 248, 270, 296):
            d.line((0, y, W - 1, y), fill='#3f2a1a')
        for i, x in enumerate(range(-10, W + 20, 26)):
            d.line((x, FLOOR + 1, x - 6 + (i % 2) * 3, H - 1), fill='#4a3220')
        # cenefa
        rect(d, (0, 0, W - 1, 13), CURTAIN_D)
        for x in range(0, W, 12):
            d.polygon([(x, 13), (x + 12, 13), (x + 6, 18)], fill=CURTAIN_D)
            d.point((x + 6, 17), fill=GOLD_D)
        d.line((0, 13, W - 1, 13), fill=GOLD_D)
        _cache[key] = base.copy()
    if night > 0.05:
        starfield(base, (0, 19, W - 1, FLOOR - 30), seed=7, dense=night, frame=frame)
    return base


def curtains(img, u):
    """Telón rojo: u=0 cerrado, u=1 abierto (los paños quedan a los lados)."""
    d = ImageDraw.Draw(img)
    half = round(lerp(90, 18, ease(u)))
    for side in (-1, 1):
        x0, x1 = (0, half) if side < 0 else (W - 1 - half, W - 1)
        rect(d, (x0, 14, x1, FLOOR + 2), CURTAIN)
        for x in range(x0 + 3, x1, 6):
            d.line((x, 14, x, FLOOR + 2), fill=CURTAIN_D)
            d.line((x + 1, 14, x + 1, FLOOR + 2), fill=CURTAIN_L)
        edge = x1 if side < 0 else x0
        d.line((edge, 14, edge, FLOOR + 2), fill=CURTAIN_D)
        if u > 0.9:   # lazo dorado
            ty = 120
            d.line((x0, ty, x1, ty + 2), fill=GOLD)


def navidad_sign(img, t):
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = SIGN
    d.line((x0 + 6, 14, x0 + 6, y0), fill='#9aa0ab')
    d.line((x1 - 6, 14, x1 - 6, y0), fill='#9aa0ab')
    rect(d, SIGN, CREAM, INK)
    w, h = text_size('NAVIDAD', 1, G)
    draw_label(d, ((x0 + x1 - w) // 2, y0 + 6), 'NAVIDAD', '#2a2f3c', 1, False, G)
    # cuerda: baja del cartel por la izquierda hasta la mano del presentador
    pull = ease(seg(t, T['cord'] - 0.05, T['cord'] + 0.12)) - ease(seg(t, T['flap'] + 0.1, T['flap'] + 0.4))
    cy = CORD[1] + round(4 * pull)
    d.line((CORD[0], y1 // 2 + 40, CORD[0], cy), fill='#d8c8a0')
    d.line((CORD[0], y1 // 2 + 40, x0 + 2, y0 + 4), fill='#d8c8a0')
    rect(d, (CORD[0] - 1, cy, CORD[0] + 1, cy + 2), GOLD_D)
    # la tapa con la X roja cae girando desde arriba del cartel
    f = ease(seg(t, T['cord'], T['flap']))
    if f > 0:
        hh = round((y1 - y0) * f)
        rect(d, (x0, y0, x1, y0 + hh), '#f3e4c2', INK)
        if f >= 1:
            for k in range(3):
                px_line(img, x0 + 8 + k, y0 + 3, x1 - 10 + k, y1 - 3, RED)
                px_line(img, x1 - 8 - k, y0 + 3, x0 + 10 - k, y1 - 3, RED)
            draw_label(d, ((x0 + x1 - w) // 2, y0 + 6), 'NAVIDAD', '#8a8f9c', 1, False, G)
            for k in range(3):
                px_line(img, x0 + 8 + k, y0 + 3, x1 - 10 + k, y1 - 3, RED)
                px_line(img, x1 - 8 - k, y0 + 3, x0 + 10 - k, y1 - 3, RED)
    return cy


def bell_path(t):
    """Posición del cascabel grande después de soltarlo (flota hacia el cielo y se balancea)."""
    r0 = T['release']
    u = ease(seg(t, r0, A['espacio1'] + 0.3))
    p = lerp2((0, 0), (62 - 96, 46 - 160), u)
    bob = math.sin((t - r0) * 2.4) * 2 * u
    return p[0], p[1] + bob


def leader_stage(t, frame, phase):
    night = ease(seg(t, T['ring'], T['stars'] + 0.2)) if phase != 'hook' else 0.0
    img = theater_bg(night, frame)
    cord_y = navidad_sign(img, t)
    cast = Cast()
    look, lean, expr = 1, 0.0, 'neutral'
    held = phase == 'hook' or t < T['release']
    # mano derecha: sostiene el cascabel (sacudidas en "navideña")
    shake = 0.0
    for k in ('shake1', 'shake2'):
        shake = max(shake, 1 - seg(t, T[k], T[k] + 0.35)) if t >= T[k] else shake
    rh = (BELL_HAND_R[0], BELL_HAND_R[1] - 3 * ease(seg(t, 0.9, 1.25)))
    if shake:
        rh = (rh[0] + (1.2 if frame % 2 else -1.2) * shake, rh[1])
    if not held:   # suelta: abre la mano y la baja
        rh = blend_hand(rh, (5, 10), ease(seg(t, T['release'], T['release'] + 0.5)))
    # mano izquierda: busca la cuerda y tira en "Navidad"
    cord = reach(LEADER_HIP, 1, (CORD[0], cord_y + 1))
    lh = blend_hand(IDLE_L, cord, ease(seg(t, A['navidad'] - 0.6, A['navidad'] - 0.2)))
    lh = blend_hand(lh, IDLE_L, ease(seg(t, T['flap'] + 0.4, T['flap'] + 0.8)))
    if phase == 'hook':
        if A['dice'] - 0.1 <= t < A['navidad'] - 0.6:
            lean = -0.05 * ease(seg(t, A['dice'] - 0.1, A['dice'] + 0.3))
            expr = 'neutral'
        if t >= T['flap']:
            expr = 'happy'
        if 0.4 < t < 1.0:
            expr = 'happy'
    else:
        lean = -0.10 * ease(seg(t, T['release'] + 0.2, T['release'] + 0.7))
        expr = 'shock' if t < T['ring'] + 0.5 else 'happy'
    p = cast.actor(LEADER_HIP, look=look, hands={'right': rh, 'left': lh}, lean=lean, expr=expr,
                   blink=blink_at(t), acc='bowtie')
    stage = cast.paste(img)
    bx, by = hand_xy(p, 'right')
    if held:
        ring = shake
        jingle_bell(stage, bx + 1, by + 6, 5, ring)
    else:
        dx, dy = bell_path(t)
        ring = 1.0 if T['ring'] <= t < T['ring'] + 0.5 else 0.0
        jingle_bell(stage, 96 + dx, 160 + dy, 5, ring if frame % 4 < 3 else 0.0)
        if t >= T['stars']:
            sparkle(stage, 96 + dx + 9, 160 + dy - 6, 1 + (frame // 4) % 2, CREAM)
    if phase == 'hook':
        curtains(stage, seg(t, 0.0, 0.8))
    return stage


def shot_hook(t, frame):
    return leader_stage(t, frame, 'hook')


def shot_rise(t, frame):
    return leader_stage(t, frame, 'rise')


# ================================================================ 3-4 · 1857: trineo en la nieve
DRIVER_HIP = (35.0, 92.0)                # sentado (capa 2x): x lógico 70, cadera tapada por el trineo
DRIVER_FEET = {'left': (41.0, 99.0), 'right': (42.5, 99.5)}
REINS_TO = (162, 150)
SEAT_STAR = (58, 176)
TREE_TOP = (46, 148)


def scroll_pos(t):
    """Desplazamiento del paisaje (px lógicos): avanza a 42 px/s y frena antes de 'Con los años'."""
    t0 = SH['sleigh'][0]
    stop, v = T['stop'], 42.0
    if t <= stop:
        return v * (t - t0)
    k = min(t - stop, 0.4)
    return v * (stop - t0) + v * (k - k * k / 0.8)


def horse_moving(t):
    return SH['sleigh'][0] <= t < T['stop'] + 0.3 or SH['split'][0] <= t


def snow_bg(t, frame, scroll):
    img = Image.new('RGB', (W, H), '#5d6f9a')
    bayer_gradient(img, 0, 170, hex_rgb('#3f4f7a'), hex_rgb('#a8b8d0'))
    d = ImageDraw.Draw(img)
    # pinos lejanos (paralaje lento)
    for i in range(9):
        x = int((i * 31 - scroll * 0.3) % 280) - 50
        h = 18 + (i * 7) % 12
        d.polygon([(x, 172), (x + 9, 172 - h), (x + 18, 172)], fill='#2c3d55')
    rect(d, (0, 168, W - 1, FLOOR), '#c9d4e3')
    for x in range(W):
        y = 168 + round(2 * math.sin((x + scroll * 0.5) * 0.08))
        d.line((x, y, x, 172), fill=SNOW_S)
    rect(d, (0, FLOOR - 26, W - 1, H - 1), SNOWC)
    # cerco y huellas (se mueven con el piso)
    for i in range(8):
        x = int((i * 46 - scroll) % 368) - 40
        d.line((x, 176, x, 190), fill=WOOD_D)
        d.line((x + 1, 176, x + 1, 190), fill=WOOD)
    for x0 in range(-40, W + 40, 46):
        pass
    for k in (180, 186):
        for x in range(W):
            if int(x + scroll) % 46 < 46 and int(x + scroll) % 2 == 0:
                d.point((x, k), fill=WOOD_D)
    rng = random.Random(3)
    for _ in range(70):
        x0, y = rng.randrange(400), rng.randrange(FLOOR - 20, H)
        x = int((x0 - scroll) % 400) - 40
        if 0 <= x < W:
            d.point((x, y), fill=SNOW_S)
    return img


def snowfall(img, t, n=46, top=0, bottom=FLOOR):
    d = ImageDraw.Draw(img)
    for i in range(n):
        x = (i * 37 + t * (8 + i % 5) + 6 * math.sin(t * 1.3 + i)) % W
        y = top + (i * 53 + t * (16 + 6 * (i % 3))) % (bottom - top)
        d.point((round(x), round(y)), fill='#ffffff' if i % 3 else SNOW_S)


def draw_horse(img, t, moving, bells=0.0):
    d = ImageDraw.Draw(img)
    ph = (t * 2.2) % 1.0 if moving else 0.0
    bob = round(math.sin(ph * 4 * math.pi)) if moving else 0
    by = 158 + bob
    # patas (pares diagonales del trote): cadera -> rodilla -> casco
    legs = [(148, 0.0), (126, 0.5), (152, 0.5), (122, 0.0)]
    for k, (lx, phase) in enumerate(legs):
        a = math.sin(2 * math.pi * (ph + phase)) if moving else 0.0
        lift = max(0.0, math.cos(2 * math.pi * (ph + phase))) * 5 if moving else 0.0
        hip = (lx, by + 14)
        hoof = (lx + 6 * a, FLOOR - lift)
        knee = (lx + 3 * a + (2 if k < 2 else -1), by + 24 - lift * 0.5)
        col = '#5f3f28' if k >= 2 else WOOD
        for (ax, ay), (bx2, by2) in ((hip, knee), (knee, hoof)):
            px_line(img, round(ax), round(ay), round(bx2), round(by2), col)
            px_line(img, round(ax) + 1, round(ay), round(bx2) + 1, round(by2), col)
        rect(d, (round(hoof[0]) - 1, round(hoof[1]) - 1, round(hoof[0]) + 2, round(hoof[1])), '#2a1c12')
    # cola
    sw = round(2 * math.sin(t * 5)) if moving else 0
    px_line(img, 118, by + 3, 112 + sw, by + 16, '#3b2818')
    px_line(img, 117, by + 4, 111 + sw, by + 17, '#3b2818')
    # cuerpo, cuello y cabeza
    d.ellipse((116, by, 156, by + 18), fill=WOOD, outline=INK)
    d.polygon([(148, by + 4), (156, by - 2), (164, by - 20), (170, by - 16), (160, by + 10)], fill=WOOD, outline=INK)
    d.polygon([(160, by - 22), (168, by - 24), (178, by - 14), (176, by - 10), (166, by - 12)], fill=WOOD, outline=INK)
    d.point((167, by - 19), fill=INK)
    d.polygon([(161, by - 22), (162, by - 27), (164, by - 22)], fill=WOOD_D)
    px_line(img, 156, by - 2, 162, by - 20, '#2a1c12')   # crin
    px_line(img, 157, by - 1, 163, by - 19, '#3b2818')
    # collera con cascabeles
    px_line(img, 151, by + 1, 159, by + 9, '#6b2a22')
    for k, (cx, cy) in enumerate(((152, by + 3), (155, by + 6), (158, by + 9))):
        jx = cx + (round(1.0 * math.sin(t * 25 + k)) if bells > 0 else 0)
        rect(d, (jx - 1, cy - 1, jx + 1, cy + 1), GOLD, INK)
    return (172, by - 17)       # boca (punto de las riendas)


def draw_sleigh_back(img):
    d = ImageDraw.Draw(img)
    rect(d, (50, 162, 60, 198), '#a83c34', INK)          # respaldo
    d.line((51, 163, 59, 163), fill=GOLD)


def draw_sleigh_front(img, t, moving):
    d = ImageDraw.Draw(img)
    d.polygon([(54, 180), (98, 180), (106, 188), (100, 198), (54, 198)], fill='#b8463c', outline=INK)
    d.line((55, 182, 99, 182), fill=GOLD)
    d.line((60, 190, 96, 190), fill='#8e3530')
    for x in (62, 92):
        d.line((x, 199, x, 203), fill='#3b2818')
    d.line((48, 204, 104, 204), fill='#2a1c12')
    d.line((104, 204, 110, 198), fill='#2a1c12')
    d.line((110, 198, 108, 193), fill='#2a1c12')
    d.line((112, 192, 150, 172), fill='#3b2818')        # varas hacia la collera
    if moving:
        for k in range(3):
            x = round(44 - k * 4 - (t * 30 + k * 7) % 6)
            d.point((x, 203 - k), fill=CREAM)


def sleigh_stage(t, frame, holiday=False):
    moving = horse_moving(t)
    scroll = scroll_pos(t) if t < SH['split'][0] else 42.0 * (t - SH['split'][0])
    img = snow_bg(t, frame, scroll)
    d = ImageDraw.Draw(img)
    if holiday:
        tree_u = ease(seg(t, T['tree'], T['tree'] + 0.35))
        if tree_u > 0:
            h = round(56 * tree_u)
            for k in range(3):
                y0 = FLOOR - 6 - h + k * h // 3
                wv = round((8 + k * 6) * tree_u)
                d.polygon([(TREE_TOP[0] - wv, y0 + h // 3 + 2), (TREE_TOP[0], y0), (TREE_TOP[0] + wv, y0 + h // 3 + 2)],
                          fill='#2f6b45', outline='#1e4a2f')
            rect(d, (TREE_TOP[0] - 2, FLOOR - 6, TREE_TOP[0] + 2, FLOOR), WOOD_D)
            if tree_u >= 1:
                for k, (ox, oy) in enumerate(((-6, 14), (5, 22), (-9, 32), (8, 40), (0, 28))):
                    d.point((TREE_TOP[0] + ox, TREE_TOP[1] + oy), fill=(RED, GOLD, TEAL)[k % 3])
    draw_sleigh_back(img)
    mouth = draw_horse(img, t, moving, bells=1.0 if moving else 0.0)
    # cochero: riendas con la derecha; en 'holiday' toma la estrella del asiento y la pone en el árbol
    star_in_hand = False
    look, lean = 1, 0.0
    rh = (9.0, 3.0)
    lh = (8.0, 4.5)
    expr = 'happy' if moving else 'neutral'
    if not holiday and A['nada'] - 0.1 <= t < A['nada'] + 0.9:
        u = ease(seg(t, A['nada'] - 0.1, A['nada'] + 0.2)) - ease(seg(t, A['nada'] + 0.55, A['nada'] + 0.85))
        lh = blend_hand(lh, (-6, 6), u)       # mano libre: "nada más"
        expr = 'neutral'
    if holiday:
        expr = 'happy' if t >= T['tree'] + 0.2 else 'neutral'
        seat = reach(DRIVER_HIP, -1, SEAT_STAR)
        top = reach(DRIVER_HIP, -1, (TREE_TOP[0] + 1, TREE_TOP[1] - 2))
        g0, g1 = T['star_grab'] - 0.35, T['star_grab']
        if t >= g0 - 0.2:
            look = -1
            if t < g1:
                lh = blend_hand((-8, 4.5), seat, ease(seg(t, g0, g1)))
            elif t < T['star_place']:
                lh = blend_hand(seat, top, ease(seg(t, g1 + 0.1, T['star_place'])))
                star_in_hand = True
            else:
                lh = blend_hand(top, (-6, 8), ease(seg(t, T['star_place'] + 0.25, T['star_place'] + 0.6)))
            rh = (-6, 7)
    cast = Cast()
    p = cast.actor(DRIVER_HIP, look=look, hands={'right': rh, 'left': lh}, feet=DRIVER_FEET, lean=lean,
                   expr=expr, blink=blink_at(t, 0.6), acc='tophat', knees={'left': -1, 'right': -1})
    stage = cast.paste(img)
    draw_sleigh_front(stage, t, moving)
    rx, ry = hand_xy(p, 'right')
    if look == 1:
        px_line(stage, round(rx), round(ry), mouth[0], mouth[1], '#3b2818')
        lx, ly = hand_xy(p, 'left')
        px_line(stage, round(lx), round(ly), mouth[0] - 1, mouth[1] + 1, '#2a1c12')
    else:
        px_line(stage, 100, 180, mouth[0], mouth[1], '#3b2818')          # riendas atadas al pescante
        d2 = ImageDraw.Draw(stage)
        d2.line((99, 179, 101, 181), fill=INK)
    # estrella del asiento
    lx, ly = hand_xy(p, 'left')
    if holiday and star_in_hand:
        sparkle(stage, lx, ly - 2, 2, GOLD)
    elif holiday and t >= T['star_place']:
        sparkle(stage, TREE_TOP[0], TREE_TOP[1] - 3, 2 + (frame // 4) % 2, GOLD)
    elif not holiday or t < T['star_grab']:
        sparkle(stage, SEAT_STAR[0], SEAT_STAR[1], 1, GOLD)
    snowfall(stage, t)
    return stage


def shot_sleigh(t, frame):
    img = sleigh_stage(t, frame)
    d = ImageDraw.Draw(img)
    s0 = A['mil1']
    if t >= s0:
        u = seg(t, s0, T['sign1857'])
        y = round(lerp(-30, 34, ease(u)))
        if t > T['sign1857']:
            y = 34 - round(3 * math.sin(min(1, (t - T['sign1857']) / 0.25) * math.pi))
        d.line((70, 0, 70, y - 4), fill='#9aa0ab')
        d.line((110, 0, 110, y - 4), fill='#9aa0ab')
        box_label(d, 90, y, '1857', 3, CREAM, WOOD_D, INK)
    return img


def garland(img, t):
    u = ease(seg(t, T['garland'] - 0.05, T['garland'] + 0.35))
    if u <= 0:
        return
    d = ImageDraw.Draw(img)
    dy = round(lerp(-50, 0, u))
    pts = []
    for x in range(0, W, 2):
        y = 66 + dy + round(10 * math.sin(math.pi * ((x % 60) / 60)))
        pts.append((x, y))
    for (a, b) in zip(pts, pts[1:]):
        d.line((a, b), fill='#2f6b45')
    for i, (x, y) in enumerate(pts[::5]):
        on = (i + int(t * 4)) % 3 != 0
        d.point((x, y + 1), fill=(RED, GOLD, TEAL)[i % 3] if on else '#3a4350')


def shot_holiday(t, frame):
    img = sleigh_stage(t, frame, holiday=True)
    garland(img, t)
    d = ImageDraw.Draw(img)
    u = ease(seg(t, T['jb_sign'] - 0.3, T['jb_sign']))
    if u > 0:
        y = round(lerp(-30, 26, u))
        d.line((40, 0, 40, y - 4), fill='#9aa0ab')
        d.line((140, 0, 140, y - 4), fill='#9aa0ab')
        box_label(d, 90, y, 'JINGLE BELLS', 2, CREAM, '#7a2a30', INK)
    return img


# ================================================================ 5 · órbita (cápsula genérica sobre la Tierra)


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
            shade = u * 0.9 - v * 0.25
            if shade > 0.62 or (shade > 0.48 and (x + y) % 2 == 0):
                col = NIGHT
            px[x + r, y + r] = hex_rgb(col) + (255,)
    _cache[key] = s
    return s


def paste_earth(img, cx, cy, r):
    s = earth_sprite(r)
    img.paste(s, (round(cx - r), round(cy - r)), s)


def capsule(img, x, y, s=1, ang=0.0):
    """Cápsula genérica de dos plazas: cono oscuro + adaptador claro, sin marcas ni banderas."""
    d = ImageDraw.Draw(img)
    ca, sa = math.cos(ang), math.sin(ang)

    def P(a, b):
        return (round(x + (a * ca - b * sa) * s), round(y + (a * sa + b * ca) * s))
    d.polygon([P(-20, -9), P(-10, -7), P(-10, 7), P(-20, 9)], fill='#dcdfe4', outline=INK)
    d.polygon([P(-10, -7), P(6, -4), P(10, -3), P(10, 3), P(6, 4), P(-10, 7)], fill='#2b2f3a', outline=INK)
    d.line([P(-9, -5), P(5, -3)], fill='#4a5262')
    d.point(P(-2, -3), fill='#9fc6cc')
    d.point(P(1, -3), fill='#9fc6cc')


def space_bg(frame, drift=0.0, earth=(90, 268, 75)):
    img = Image.new('RGB', (W, H), SPACE)
    starfield(img, (0, 0, W - 1, H - 1), seed=5, drift=drift, frame=frame)
    if earth:
        paste_earth(img, *earth)
    return img


def cap_pos(t):
    a, b = SH['orbit']
    u = seg(t, a, b + 0.6)
    return lerp(-24, 196, u), 128 - 26 * math.sin(math.pi * u), -0.25 + 0.5 * u


def shot_orbit(t, frame):
    img = space_bg(frame, drift=6 * (t - SH['orbit'][0]))
    x, y, ang = cap_pos(t)
    capsule(img, x, y, 1, ang)
    d = ImageDraw.Draw(img)
    if t >= A['mil2'] - 0.1:
        u = ease(seg(t, A['mil2'] - 0.1, T['date']))
        sc = 2 if u >= 1 else 3
        box_label(d, 90, 40 if u >= 1 else 36, 'DIC. 1965', sc, CREAM, NAVY, GOLD)
    return img


# ================================================================ 6-7-9-10 · cabina en corte
MAIN_WIN = (66, 46, 114, 96)
ST_HIP = (32.0, HIP_Y)    # Stafford (x lógico 64)
SC_HIP = (58.0, HIP_Y)    # Schirra (x lógico 116)
PANEL_BOX = (56, 106, 124, 128)
MIC_HOOK = (70, 127)
GEM_BTN = (108, 124)
TAGS = {'stafford': (ST_HIP, TEAL), 'schirra': (SC_HIP, GOLD)}


def hull_bg():
    if 'hull' in _cache:
        return _cache['hull'].copy()
    img = Image.new('RGB', (W, H), SPACE)
    starfield(img, (0, 0, W - 1, H - 1), seed=5)
    d = ImageDraw.Draw(img)
    outer = [(2, 214), (177, 214), (132, 22), (48, 22)]
    inner = [(10, 206), (169, 206), (127, 30), (53, 30)]
    d.polygon(outer, fill=HULL, outline=INK)
    d.line((48, 23, 132, 23), fill=HULL_L)
    d.polygon(inner, fill=CABIN)
    px = img.load()
    c_d = hex_rgb(CABIN_D)
    for y in range(30, 86):
        k = (86 - y) / 56
        xl = round(lerp(53, 10, (y - 30) / 176)) + 1
        xr = round(lerp(127, 169, (y - 30) / 176)) - 1
        for x in range(xl, xr + 1):
            if k > ((x % 2) * 2 + (y % 2)) / 4 + 0.1:
                px[x, y] = c_d
    for y in (130, 176):
        xl = round(lerp(53, 10, (y - 30) / 176)) + 1
        xr = round(lerp(127, 169, (y - 30) / 176)) - 1
        d.line((xl, y, xr, y), fill=CABIN_D)
    rect(d, PANEL_BOX, PANEL, INK)
    rect(d, (10, FLOOR, 169, FLOOR + 2), HULL_D)
    d.line((10, FLOOR, 169, FLOOR), fill=HULL_L)
    x0, y0, x1, y1 = MAIN_WIN
    d.rounded_rectangle((x0 - 3, y0 - 3, x1 + 3, y1 + 3), radius=8, fill=HULL_D, outline=INK)
    rect(d, (MIC_HOOK[0] - 1, MIC_HOOK[1] - 1, MIC_HOOK[0] + 1, MIC_HOOK[1]), '#8a92a0')
    _cache['hull'] = img
    return img.copy()


def panel_lights(d, t, gem_on=False):
    for k in range(6):
        on = int(t * (1.3 + k * 0.17) + k * 0.7) % 3 != 0
        col = (GREEN, GOLD, RED, TEAL)[k % 4] if on else '#3a4350'
        d.rectangle((72 + k * 5, 124, 73 + k * 5, 125), fill=col)
    rect(d, (GEM_BTN[0] - 2, GEM_BTN[1] - 2, GEM_BTN[0] + 2, GEM_BTN[1]), GOLD if gem_on else '#5a3e2e', INK)
    w, h = text_size('GEMINI 6', 1, G)
    draw_label(d, ((W - w) // 2, 109), 'GEMINI 6', CREAM if gem_on else '#55607a', 1, False, G)


def santa_far(img, x, y, t, frame, colored=1.0, wave=0.0):
    """Papá Noel en trineo visto de lejos: mismo actor B7 a escala 1 (la mitad, por distancia)."""
    d = ImageDraw.Draw(img)
    if colored < 0.5:
        sil = '#20263a'
        d.polygon([(x - 13, y), (x + 9, y), (x + 13, y - 5), (x + 15, y + 2), (x + 9, y + 6), (x - 13, y + 6)], fill=sil)
        rect(d, (x - 4, y - 14, x + 2, y), sil)
        px_circle(img, x - 1, y - 17, 3, fill=sil)
        d.line((x + 15, y + 1, x + 26, y - 2), fill=sil)
        rect(d, (x + 24, y - 6, x + 32, y - 1), sil)
        return
    cast = Cast(scale2=False)
    hand = blend_hand((8, 4), (WAVE_A if frame % 6 < 3 else WAVE_B), wave)
    cast.actor((x, y + 1), look=-1, hands={'right': hand, 'left': (-7, 5)},
               feet={'left': (x - 6, y + 7), 'right': (x - 7, y + 7)}, expr='happy', acc='santa',
               knees={'left': 1, 'right': 1}, blink=blink_at(t, 0.1))
    out = cast.paste(img)
    img.paste(out)
    d = ImageDraw.Draw(img)
    d.polygon([(x - 12, y), (x + 8, y), (x + 12, y - 5), (x + 14, y + 2), (x + 8, y + 7), (x - 12, y + 7)],
              fill='#b8463c', outline=INK)
    d.line((x - 11, y + 2, x + 9, y + 2), fill=GOLD)
    d.line((x - 14, y + 9, x + 12, y + 9), fill='#2a1c12')
    d.line((x + 14, y + 2, x + 24, y - 1), fill='#3b2818')
    rect(d, (x + 22, y - 6, x + 31, y - 1), WOOD, INK)       # reno chico
    d.line((x + 30, y - 6, x + 32, y - 10), fill=WOOD_D)
    d.point((x + 33, y - 10), fill=RED)


def window_view(t, frame, mode):
    x0, y0, x1, y1 = MAIN_WIN
    w, h = x1 - x0 + 1, y1 - y0 + 1
    sub = Image.new('RGB', (w, h), SPACE)
    starfield(sub, (0, 0, w - 1, h - 1), seed=11, drift=8 * t, frame=frame)
    # la Tierra pasa por abajo de la ventanilla (están en órbita)
    ex = w - ((t * 5) % (w + 60)) + 30
    paste_earth(sub, ex, h + 22, 34)
    if mode == 'sat':
        u = seg(t, A['veo'] - 0.1, SH['radio'][1] + 0.2)
        santa_far(sub, round(lerp(-30, w + 20, u)), 24, t, frame, colored=0.0)
    elif mode == 'santa':
        rv = ease(seg(t, T['reveal'] - 0.1, T['reveal'] + 0.3))
        sx = round(lerp(w + 30, w // 2 + 2, ease(seg(t, SH['santa'][0], A['broma'] + 0.2))))
        santa_far(sub, sx, 30, t, frame, colored=rv,
                  wave=ease(seg(t, A['papa'] - 0.2, A['papa'] + 0.1)))
        if T['reveal'] <= t < T['reveal'] + 0.4:
            sparkle(sub, sx - 1, 14, 3, CREAM)
    mask = Image.new('L', (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=6, fill=255)
    return sub, mask


def name_tags(d, t, show=('stafford', 'schirra'), times=None):
    for who in show:
        if times and t < times[who]:
            continue
        hip, col = TAGS[who]
        g = ease(seg(t, times[who], times[who] + 0.12)) if times else 1.0
        cx = round(hip[0] * 2)
        txt = who.upper()
        w, h = text_size(txt, 1, G)
        y = FLOOR + 3 + round(2 * (1 - g))
        rect(d, (cx - w // 2 - 2, y - 1, cx + w // 2 + 2, y + h), NAVY, col)
        draw_label(d, (cx - w // 2, y), txt, CREAM, 1, False, G)


def cabin_stage(t, frame, mode='earth', gem_on=True):
    img = hull_bg()
    sub, mask = window_view(t, frame, mode)
    img.paste(sub, MAIN_WIN[:2], mask)
    d = ImageDraw.Draw(img)
    panel_lights(d, t, gem_on)
    name_tags(d, t)
    return img


def mic_prop(img, hand, frame, talking=False):
    d = ImageDraw.Draw(img)
    hx, hy = round(hand[0]), round(hand[1])
    # cable en espiral desde el gancho del tablero
    n = 8
    for k in range(n):
        a = lerp2(MIC_HOOK, (hx, hy), k / n)
        b = lerp2(MIC_HOOK, (hx, hy), (k + 1) / n)
        off = 1 if k % 2 else -1
        px_line(img, round(a[0]), round(a[1]) + 2, round(b[0]) + off, round(b[1]) + 2, '#30343f')
    rect(d, (hx - 1, hy - 2, hx + 1, hy + 1), '#30343f', INK)
    if talking and frame % 4 < 2:
        d.point((hx + 2, hy - 3), fill=CREAM)


def bubble(img, x, y, content, u=1.0):
    d = ImageDraw.Draw(img)
    if u <= 0:
        return
    w, h = (22, 15) if content != 'jaja' else (34, 15)
    y = round(y + 3 * (1 - u))
    rect(d, (x - w // 2, y - h, x + w // 2, y), CREAM, INK)
    d.polygon([(x - 3, y), (x + 1, y), (x - 5, y + 4)], fill=CREAM, outline=INK)
    d.line((x - 3, y, x, y), fill=CREAM)
    if content == 'sat':    # silueta del "satélite" (trineo) y signo de pregunta
        rect(d, (x - 9, y - 8, x - 1, y - 5), '#20263a')
        d.line((x - 1, y - 7, x + 2, y - 9), fill='#20263a')
        rect(d, (x - 6, y - 11, x - 4, y - 8), '#20263a')
        draw_label(d, (x + 4, y - h + 4), '?', NAVY, 1, False, G)
    elif content == 'jaja':
        draw_label(d, (x - 13, y - h + 4), 'JA JA', RED, 1, False, G)


def shot_crew(t, frame):
    img = cabin_stage(t, frame, 'earth', gem_on=t >= T['panel'])
    cast = Cast()
    up = ease(seg(t, A['orbitan'] - 0.1, A['orbitan'] + 0.3))
    # Stafford saluda al oír su nombre
    w1 = ease(seg(t, T['tag_st'], T['tag_st'] + 0.2)) - ease(seg(t, T['tag_st'] + 0.8, T['tag_st'] + 1.0))
    st_r = blend_hand(IDLE_R, WAVE_A if frame % 6 < 3 else WAVE_B, w1)
    cast.actor(ST_HIP, look=1, hands={'right': st_r}, lean=-0.05 * up, expr='happy' if w1 > 0 else 'neutral',
               acc='comms', patch=TEAL, blink=blink_at(t, 0.2))
    # Schirra saluda y después aprieta el botón del tablero en "Gemini seis"
    w2 = ease(seg(t, T['tag_sc'], T['tag_sc'] + 0.2)) - ease(seg(t, T['tag_sc'] + 0.8, T['tag_sc'] + 1.0))
    sc_l = blend_hand(IDLE_L, WAVE_A if frame % 6 < 3 else WAVE_B, w2)
    btn = reach(SC_HIP, -1, GEM_BTN)
    pr = ease(seg(t, T['panel'] - 0.4, T['panel'])) - ease(seg(t, T['panel'] + 0.35, T['panel'] + 0.7))
    sc_r = blend_hand(IDLE_R, btn, pr)
    cast.actor(SC_HIP, look=-1, hands={'left': sc_l, 'right': sc_r}, lean=-0.05 * up * (1 - pr),
               expr='happy' if (w2 > 0 or t >= T['panel']) else 'neutral', acc='comms', patch=GOLD,
               blink=blink_at(t, 0.9))
    out = cast.paste(img)
    d = ImageDraw.Draw(out)
    name_tags(d, t, times={'stafford': T['tag_st'], 'schirra': T['tag_sc']})
    return out


def crew_cabin_frame(t, frame, mode):
    """Base de 'radio' y 'santa': Stafford con el micrófono, Schirra a su lado."""
    img = cabin_stage(t, frame, mode)
    cast = Cast()
    hook = reach(ST_HIP, 1, MIC_HOOK)
    g = ease(seg(t, T['mic'] - 0.35, T['mic']))
    st_r = blend_hand(IDLE_R, hook, g)
    if t >= T['mic']:
        st_r = blend_hand(hook, MOUTH, ease(seg(t, T['mic'] + 0.05, A['avisa'] + 0.15)))
    st_l = IDLE_L
    if mode == 'sat':
        pt = point_to(ST_HIP, 1, (92, 70))
        st_l = blend_hand(IDLE_L, pt, ease(seg(t, A['satelite'] - 0.25, A['satelite'] + 0.05)))
    if mode == 'santa':
        st_r = MOUTH
    talking = A['avisa'] <= t < A['senas_end'] if mode == 'sat' else False
    p_st = cast.actor(ST_HIP, look=1, hands={'right': st_r, 'left': st_l},
                      expr='shock' if (mode == 'sat' and t >= A['veo']) else ('happy' if mode == 'santa' else 'neutral'),
                      acc='comms', patch=TEAL, blink=blink_at(t, 0.2))
    sc_hands, sc_lean, sc_expr = {}, 0.0, 'neutral'
    if mode == 'sat':
        sc_lean = -0.06 * ease(seg(t, A['veo'], A['veo'] + 0.4))
        sc_expr = 'shock' if t >= A['veo'] + 0.2 else 'neutral'
    if mode == 'santa':
        cov = ease(seg(t, T['cover'] - 0.3, T['cover']))
        sc_hands = {'right': blend_hand(IDLE_R, MOUTH, cov),
                    'left': blend_hand(IDLE_L, (1, 11), cov)}
        sc_lean = 0.04 * math.sin((t - T['cover']) * 22) * cov if t > T['cover'] else 0.0
        sc_expr = 'happy' if t >= T['cover'] - 0.1 else 'neutral'
    cast.actor(SC_HIP, look=-1, hands=sc_hands or None, lean=sc_lean, expr=sc_expr, acc='comms', patch=GOLD,
               blink=blink_at(t, 0.9))
    out = cast.paste(img)
    mic_prop(out, hand_xy(p_st, 'right'), frame, talking)
    return out, p_st


def shot_radio(t, frame):
    out, p = crew_cabin_frame(t, frame, 'sat')
    hx, hy = hand_xy(p, 'right')
    u = ease(seg(t, T['bubble'] - 0.05, T['bubble'] + 0.15))
    bubble(out, round(hx) - 22, round(hy) - 10, 'sat', u)
    if T['static1'] <= t < T['static1'] + 0.6:
        d = ImageDraw.Draw(out)
        for k in range(4):
            x = round(hx) + 4 + ((frame * 5 + k * 7) % 9)
            d.point((x, round(hy) - 4 - k * 2), fill=CREAM)
    return out


def shot_santa(t, frame):
    out, _ = crew_cabin_frame(t, frame, 'santa')
    return out   # plano abierto: se lee Papá Noel en la ventanilla y Schirra tapándose la risa


def shot_play(t, frame):
    img = cabin_stage(t, frame, 'earth')
    cast = Cast()
    # Stafford cuelga el micrófono, saca los cascabeles del bolsillo del pecho y los sacude
    hook = reach(ST_HIP, 1, MIC_HOOK)
    a0 = SH['play'][0]
    st_r = blend_hand(MOUTH, hook, ease(seg(t, a0, T['mic_hang'])))
    st_r = blend_hand(st_r, IDLE_R, ease(seg(t, T['mic_hang'] + 0.1, T['mic_hang'] + 0.45)))
    mic_held = t < T['mic_hang']
    pocket = (3.0, 4.0)
    shake_pos = (8.0, -2.0)
    st_l = blend_hand(IDLE_L, pocket, ease(seg(t, T['bells_out'] - 0.35, T['bells_out'])))
    st_l = blend_hand(st_l, shake_pos, ease(seg(t, T['bells_out'] + 0.05, T['bells_shake'])))
    has_bells = t >= T['bells_out']
    beat_shake = 0.0
    for nt in NOTE_TIMES:
        if nt <= t < nt + 0.15:
            beat_shake = 1.0
    if T['bells_shake'] <= t < T['bells_shake'] + 0.4:
        beat_shake = 1.0
    if beat_shake and has_bells:
        st_l = (st_l[0], st_l[1] + (1.2 if frame % 2 else -1.2))
    # Schirra saca la armónica del bolsillo y se la lleva a la boca
    sc_r = blend_hand(IDLE_R, pocket, ease(seg(t, T['harm_out'] - 0.35, T['harm_out'])))
    sc_r = blend_hand(sc_r, MOUTH, ease(seg(t, T['harm_out'] + 0.05, T['harm_out'] + 0.55)))
    sc_l = blend_hand(IDLE_L, (3.5, -5.0), ease(seg(t, T['harm_out'] + 0.3, T['harm_out'] + 0.7)))
    has_harm = t >= T['harm_out']
    playing = TUNE_T0 <= t < TUNE_T0 + TUNE_LEN
    sway = 0.04 * math.sin((t - TUNE_T0) * 2 * math.pi / (4 * BEAT)) if playing else 0.0
    p_st = cast.actor(ST_HIP, look=1, hands={'right': st_r, 'left': st_l}, lean=sway,
                      expr='happy' if t >= T['bells_shake'] else 'neutral', acc='comms', patch=TEAL,
                      blink=blink_at(t, 0.2))
    p_sc = cast.actor(SC_HIP, look=-1, hands={'right': sc_r, 'left': sc_l}, lean=-sway,
                      expr='happy' if t >= T['harm_out'] + 0.6 else 'neutral', acc='comms', patch=GOLD,
                      blink=blink_at(t, 0.9))
    out = cast.paste(img)
    if mic_held:
        mic_prop(out, hand_xy(p_st, 'right'), frame)
    else:
        d = ImageDraw.Draw(out)
        rect(d, (MIC_HOOK[0] - 1, MIC_HOOK[1], MIC_HOOK[0] + 1, MIC_HOOK[1] + 3), '#30343f', INK)
    if has_harm:
        hx, hy = hand_xy(p_sc, 'right')
        harmonica(out, hx - 2, hy)
    if has_bells:
        bx, by = hand_xy(p_st, 'left')
        bell_cluster(out, bx, by, frame, beat_shake)
    # notas que salen de la armónica y flotan en gravedad cero
    hx, hy = hand_xy(p_sc, 'right')
    for k, nt in enumerate(NOTE_TIMES):
        if t >= nt:
            age = t - nt
            if age < 2.6:
                x = hx - 6 - age * 10 + 4 * math.sin(age * 3 + k)
                y = hy - 6 - age * 16
                note(out, x, y, (CREAM, GOLD, TEAL)[k % 3])
    return out


# ================================================================ 8 · control de misión
CTRL_HIP = (32.0, HIP_Y)                  # x lógico 64
TALK_BTN = (80, 166)
DESK_SLAP = (82, 168)


def control_bg():
    if 'ctrl' in _cache:
        return _cache['ctrl'].copy()
    img = Image.new('RGB', (W, H), '#2e3646')
    px = img.load()
    rng = random.Random(21)
    for y in range(FLOOR):
        for x in range(W):
            if rng.random() < 0.04:
                px[x, y] = hex_rgb('#36405a')
    d = ImageDraw.Draw(img)
    rect(d, (0, FLOOR, W - 1, H - 1), '#23262e')
    d.line((0, FLOOR, W - 1, FLOOR), fill='#5a6478')
    for y in (FLOOR + 12, 256, 294):
        d.line((0, y, W - 1, y), fill='#2c3038')
    # pantalla grande con mapa
    rect(d, (14, 34, 166, 110), '#1b1e26', INK)
    rect(d, (18, 38, 162, 106), '#0f2440')
    rng = random.Random(4)
    for _ in range(9):
        cx, cy, r = rng.randrange(28, 152), rng.randrange(46, 98), rng.randrange(5, 11)
        d.ellipse((cx - r, cy - r // 2, cx + r, cy + r // 2), fill='#2f5a3a')
    for x in range(18, 163, 12):
        d.line((x, 38, x, 106), fill='#16304f')
    for y in range(38, 107, 12):
        d.line((18, y, 162, y), fill='#16304f')
    pts = [(x, 72 + round(18 * math.sin((x - 18) / 144 * 2 * math.pi))) for x in range(18, 163)]
    for a, b in zip(pts[::3], pts[1::3]):
        d.point(a, fill='#71c4c0')
    # consola (a la derecha del controlador)
    rect(d, (70, 168, 176, 174), '#6b7584', INK)
    rect(d, (74, 175, 172, FLOOR), '#4b5566', INK)
    for x in range(96, 168, 14):
        rect(d, (x, 158, x + 10, 167), '#1b1e26', INK)
    rect(d, (120, 186, 150, 198), '#3b424d', INK)            # parlante
    for x in range(123, 149, 3):
        d.line((x, 188, x, 196), fill='#2a2f38')
    _cache['ctrl'] = img
    return img.copy()


def control_dynamic(img, t, frame, two_blips=False):
    d = ImageDraw.Draw(img)
    u = (t * 0.05) % 1
    x = 18 + round(144 * u)
    y = 72 + round(18 * math.sin(u * 2 * math.pi))
    rect(d, (x - 1, y - 1, x + 1, y + 1), CREAM if frame % 6 < 4 else GOLD)
    if two_blips:
        x2 = x + 10
        y2 = 72 + round(18 * math.sin(((x2 - 18) / 144) * 2 * math.pi)) - 6
        if frame % 4 < 3:
            rect(d, (x2 - 1, y2 - 1, x2 + 1, y2 + 1), RED)
    for k, x0 in enumerate(range(96, 168, 14)):
        on = (int(t * 3) + k) % 4
        d.line((x0 + 2, 162, x0 + 2 + on * 2, 162), fill='#71e0b0')


def speaker_waves(img, t0, t, frame, dur=0.6):
    if t0 <= t < t0 + dur:
        d = ImageDraw.Draw(img)
        for k in range(3):
            r = 3 + k * 3 + (frame % 3)
            d.arc((135 - r, 180 - r, 135 + r, 180 + r), 200, 340, fill=CREAM)


def shot_control(t, frame):
    img = control_bg()
    control_dynamic(img, t, frame, two_blips=t >= T['blip'])
    speaker_waves(img, T['speaker'], t, frame)
    cast = Cast()
    lean = 0.08 * ease(seg(t, T['speaker'], T['speaker'] + 0.3))
    sc = ease(seg(t, A['hacernos'] - 0.1, A['hacernos'] + 0.25)) - ease(seg(t, A['senas_end'] + 0.1, A['senas_end'] + 0.35))
    head = (-3.0 + (1 if frame % 4 < 2 else 0), -10.0)
    rh = blend_hand(IDLE_R, head, sc)
    cast.actor(CTRL_HIP, look=1, hands={'right': rh}, lean=lean * (1 - sc), acc='headset',
               expr='shock' if t >= T['blip'] else 'neutral', blink=blink_at(t, 0.5))
    return cast.paste(img)


def shot_tremendos(t, frame):
    img = control_bg()
    control_dynamic(img, t, frame, two_blips=True)
    speaker_waves(img, SH['tremendos'][0], t, frame, 0.8)
    cast = Cast()
    btn = reach(CTRL_HIP, 1, TALK_BTN)
    slap = reach(CTRL_HIP, 1, DESK_SLAP)
    rh = blend_hand(IDLE_R, btn, ease(seg(t, T['talk'] - 0.35, T['talk'])))
    rh = blend_hand(rh, MOUTH, ease(seg(t, T['talk'] + 0.1, T['reply'])))
    laugh = t >= T['reply']
    lean = 0.0
    if laugh:
        for tt in (T['slap1'], T['slap2']):
            if tt - 0.2 <= t < tt + 0.25:
                rh = blend_hand(MOUTH, slap, ease(seg(t, tt - 0.2, tt)) - ease(seg(t, tt + 0.05, tt + 0.25)))
        if t >= T['slap2'] + 0.25:
            rh = MOUTH
        lean = -0.06 + 0.03 * math.sin((t - T['reply']) * 20)
    lh = IDLE_L if not laugh else (2.0, 8.0)
    cast.actor(CTRL_HIP, look=1, hands={'right': rh, 'left': lh}, lean=lean, acc='headset',
               expr='happy' if (laugh or t < T['talk']) else 'neutral', blink=blink_at(t, 0.5))
    out = cast.paste(img)
    bubble(out, 86, 116, 'jaja', ease(seg(t, T['reply'] + 0.1, T['reply'] + 0.3)))
    if t < SH['tremendos'][0] + 1.0:   # las notas todavía salen del parlante
        for k in range(3):
            age = t - SH['tremendos'][0] - k * 0.3
            if 0 <= age < 1.0:
                note(out, 136 - 4 * k + 6 * age, 182 - 30 * age, (CREAM, GOLD, TEAL)[k])
    return out


# ================================================================ 11 · primeros instrumentos
BANNER = ('PRIMEROS', 'INSTRUMENTOS', 'EN EL ESPACIO')


def orbit_with_notes(t, frame, cx=90, cy=150, ang=0.15, t_notes=None):
    img = space_bg(frame, drift=6 * t)
    capsule(img, cx, cy, 2, ang)
    for k, nt in enumerate(NOTE_TIMES):
        if t >= nt and t_notes is not None:
            age = t - nt
            if age < 4.0:
                x = cx + 8 + age * 12 + 5 * math.sin(age * 2 + k)
                y = cy - 14 - age * 14
                note(img, x, y, (CREAM, GOLD, TEAL)[k % 3])
    return img


def shot_first(t, frame):
    a, b = SH['first']
    u = seg(t, a, b)
    img = orbit_with_notes(t, frame, cx=round(lerp(76, 104, u)), cy=150, ang=lerp(0.1, 0.25, u), t_notes=True)
    d = ImageDraw.Draw(img)
    g = ease(seg(t, T['banner'] - 0.3, T['banner']))
    if g > 0:
        y0 = round(lerp(-60, 22, g))
        if t > T['banner']:
            y0 = 22 - round(3 * math.sin(min(1, (t - T['banner']) / 0.25) * math.pi))
        rect(d, (12, y0 - 6, 167, y0 + 54), '#7a2a30', INK)
        d.line((13, y0 - 5, 166, y0 - 5), fill=GOLD)
        for k, line in enumerate(BANNER):
            sc = 2
            w, h = text_size(line, sc, G)
            draw_label(d, ((W - w) // 2, y0 + k * 17), line, CREAM, sc, True, G)
    if t >= T['icons']:
        p = ease(seg(t, T['icons'], T['icons'] + 0.2))
        harmonica(img, round(lerp(104, 128, p)), 116)
        bell_cluster(img, round(lerp(80, 56, p)), 106, frame, 0.0)
        if t < T['icons'] + 0.3:
            sparkle(img, 128, 110, 2, CREAM)
            sparkle(img, 56, 102, 2, CREAM)
    return img


# ================================================================ 12 · pantalla dividida (1857 arriba, 1965 abajo)


def shot_split(t, frame):
    out = Image.new('RGB', (W, H), NAVY)
    top = sleigh_stage(t, frame)
    out.paste(top.crop((0, 108, W, 208)), (0, 6))        # panel superior: trineo
    a, b = SH['split']
    u = seg(t, a, b)
    sp = space_bg(frame, drift=6 * t, earth=(90, 210, 60))
    capsule(sp, round(lerp(70, 100, u)), 118, 2, 0.15)
    out.paste(sp.crop((0, 84, W, 194)), (0, 108))        # panel inferior: cápsula
    d = ImageDraw.Draw(out)
    d.line((0, 106, W - 1, 106), fill=GOLD)
    d.line((0, 107, W - 1, 107), fill=INK)
    for cx, y, txt in ((22, 10, '1857'), (22, 112, '1965')):
        w, h = text_size(txt, 1, G)
        rect(d, (cx - w // 2 - 2, y - 1, cx + w // 2 + 2, y + h), NAVY, GOLD)
        draw_label(d, (cx - w // 2, y), txt, CREAM, 1, False, G)
    # el cascabel de la collera (arriba) suena, se suelta y viaja hasta la cápsula (abajo)
    collar = (155, 158 - 108 + 6 + 6)
    cap = (round(lerp(70, 100, u)) + 2, 118 - 84 + 108 - 6)
    ring = 1.0 if T['split_bells'] <= t < T['split_bells'] + 0.4 else 0.0
    if t < T['fly']:
        jingle_bell(out, collar[0], collar[1], 3, ring if frame % 4 < 3 else 0)
    else:
        v = ease(seg(t, T['fly'], T['arrive']))
        x = lerp(collar[0], cap[0], v)
        y = lerp(collar[1], cap[1], v) - 30 * math.sin(math.pi * v)
        for k in range(1, 4):
            vv = max(0.0, v - k * 0.05)
            tx = lerp(collar[0], cap[0], vv)
            ty = lerp(collar[1], cap[1], vv) - 30 * math.sin(math.pi * vv)
            out.putpixel((round(tx), round(ty)), hex_rgb(GOLD_D if k > 1 else GOLD))
        jingle_bell(out, x, y, 3, 0)
        if t >= T['arrive']:
            sparkle(out, cap[0] + 6, cap[1] - 6, 2 + (frame // 4) % 2, GOLD)
    return out


# ================================================================ 13-14 · pregunta y final


def question_stage(t, frame):
    img = theater_bg(1.0, frame)
    navidad_sign(img, DUR + 99)
    d = ImageDraw.Draw(img)
    q = ease(seg(t, T['qmark'] - 0.1, T['qmark'] + 0.15))
    if q > 0:
        sc = 4 if q >= 1 else 3
        w, h = text_size('?', sc, G)
        draw_label(d, (90 - w // 2, 28), '?', GOLD, sc, True, G)
    if t >= T['q_icons']:
        p = ease(seg(t, T['q_icons'], T['q_icons'] + 0.25))
        harmonica(img, round(lerp(90, 60, p)), 46)
        guitar(img, round(lerp(90, 122, p)), 44)
    cast = Cast()
    palm = ease(seg(t, A['llevarias'] - 0.3, A['llevarias'] + 0.1))
    if t > END_SPEECH + 1.2:
        palm *= 1 - ease(seg(t, END_SPEECH + 1.2, END_SPEECH + 1.6))
    look = 1
    lean = 0.0
    if t >= END_SPEECH + 2.0:   # gesto final: mira arriba hacia el cascabel y vuelve
        lean = -0.08 * (ease(seg(t, END_SPEECH + 2.0, END_SPEECH + 2.5)) - ease(seg(t, END_SPEECH + 3.8, END_SPEECH + 4.3)))
    cast.actor(LEADER_HIP, look=look, hands={'right': blend_hand(IDLE_R, PALM, palm)}, lean=lean,
               expr='happy', blink=blink_at(t), acc='bowtie')
    out = cast.paste(img)
    bx, by = 96 + 62 - 96, 46 + math.sin(t * 2.4) * 2
    jingle_bell(out, 34, by + 20, 5, 0)
    return out


def shot_question(t, frame):
    return question_stage(t, frame)


ENDING = EndingPlan(lines=('UNA BROMA CHICA', 'HIZO HISTORIA.'), start_frame=round(END_SPEECH * FPS),
                    fps=Fraction(FPS, 1), frames_per_character=2, canvas=(W, H), font_scale=1,
                    line_y=(91, 104), margin=20)   # recuadro arriba de la cabeza del presentador (cabeza desde y=122)


def shot_ending(t, frame):
    img = question_stage(t, frame)
    dim = Image.new('RGB', (W, H), '#0b0d16')
    img = Image.blend(img, dim, 0.35 * ease(seg(t, END_SPEECH, END_SPEECH + 0.5)))
    ImageDraw.Draw(img).rectangle((26, 85, 153, 116), fill=NAVY, outline=GOLD_D)
    img = ENDING.draw(img, frame, colors=(CREAM, GOLD))
    return Image.blend(img, Image.new('RGB', (W, H), '#000000'), ease(seg(t, DUR - 0.7, DUR)))


SHOT_FN = {
    'hook': shot_hook, 'rise': shot_rise, 'sleigh': shot_sleigh, 'holiday': shot_holiday, 'orbit': shot_orbit,
    'crew': shot_crew, 'radio': shot_radio, 'control': shot_control, 'santa': shot_santa, 'play': shot_play,
    'first': shot_first, 'tremendos': shot_tremendos, 'split': shot_split, 'question': shot_question,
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
    for c in CAPTIONS:
        render_frame(round(((c['start'] + c['end']) / 2) * FPS))
    return CAP_MEASURE


def render_video(path):
    silent = Path(path).with_suffix('.picture.mp4')
    silent.parent.mkdir(parents=True, exist_ok=True)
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
    elif mode == 'check':
        for f in range(NFRAMES):
            render_frame(f)
        print('ok', NFRAMES, 'cuadros;', len(CAP_MEASURE), 'subtítulos medidos; dur', DUR)
    elif mode == 'video':
        print(render_video(sys.argv[2]))
