#!/usr/bin/env python3
"""Renderer B7 (pixel theater, 9:16 nativo) — v1 2026-12-25: cuando Inglaterra prohibió la Navidad.

Infraestructura copiada de la versión aprobada (plantillas/B7 + runs/2026-12-23/v2-B7): misma gramática
(lienzo 180x320 ampliado 6x con vecino más cercano, 24 fps, actores en capa 90x160 ampliada 2x, alfabeto
B7 + mapa de tildes, banda de subtítulo y=220-242, margen 32). Escenas, textos y tiempos nuevos. Una sola
lista de eventos (EVENTS) alimenta imagen y sonido; los tiempos salen de audio/words.json (voz Achird).

Sin música (decisión del usuario 2026-12-13): solo voz, efectos de la biblioteca de la skill y el tecleo del
final. Los villancicos se muestran (globo con nota tachada) pero no suenan.
Ningún cartel, globo o texto se dibuja sobre una cara (FACE_BOXES/TEXT_BOXES; 'check' y 'video' fallan).
Los planos de detalle son recortes 2x dentro del escenario dibujado (zoom2 recorta siempre dentro del
lienzo) o escenas propias de pantalla completa: nunca se muestra fuera del decorado.

Uso:
  python3 render_b7.py still T out.png
  python3 render_b7.py sheet out.png [t1,t2,...]
  python3 render_b7.py check            (recorre todos los cuadros: contactos, subtítulos, caras, beats)
  python3 render_b7.py video out.mp4    (deja out.picture.mp4 y qa/caption-bounds-logical.json)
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
from b7_reflective_ending import EndingPlan, key_samples  # noqa: E402,F401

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
G['…'] = _pad(['00000', '00000', '00000', '00000', '00000', '00000', '10101'])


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


def pulse(t, a, b, c, d):
    """Sube de a->b, se mantiene, baja de c->d."""
    return ease(seg(t, a, b)) - ease(seg(t, c, d))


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

A = dict(
    hubo=ts('Hubo'), inglaterra=ts('Inglaterra'), navidad1=ts('Navidad'), prohibida=ts('prohibida'),
    prohibida_end=te('prohibida'),
    fue=ts('Fue'), junio=ts('junio'), mil1=ts('mil'), siete=ts('siete'), siete_end=te('siete'),
    el_parl=ts('El'), parlamento=ts('Parlamento'), decidio=ts('decidió'), navidad2=ts('Navidad', 2),
    ya=ts('ya'), fiesta=ts('fiesta'), fiesta_end=te('fiesta'),
    y_pascua=ts('Y', 1, wi('fiesta')), pascua=ts('Pascua'), tampoco=ts('tampoco'), tampoco_end=te('tampoco'),
    nada1=ts('Nada'), adornos=ts('adornos'), acebo=ts('acebo'), hiedra=ts('hiedra'), hiedra_end=te('hiedra'),
    nada2=ts('Nada', 2), villancicos=ts('villancicos'), villancicos_end=te('villancicos'),
    habia=ts('Había'), soldados=ts('soldados'), enviados=ts('enviados'), cortar=ts('cortar'), misas=ts('misas'),
    festejos=ts('festejos'), festejos_end=te('festejos'),
    en_l=ts('En', 1, wi('festejos')), londres=ts('Londres'), hasta1=ts('hasta'), llevaban=ts('llevaban'),
    comida=ts('comida'), cocinando=ts('cocinando'), navidad3=ts('Navidad', 3), navidad3_end=te('Navidad', 3),
    pero=ts('Pero'), mayoria=ts('mayoría'), gente=ts('gente'), no_q=ts('no', 1, wi('gente')), quiso=ts('quiso'),
    dejar=ts('dejar'), festejar1=ts('festejar'), festejar1_end=te('festejar'),
    hubo2=ts('Hubo', 2), celebraciones=ts('celebraciones'), escondidas1=ts('escondidas'),
    puertas=ts('puertas'), adentro=ts('adentro'), adentro_end=te('adentro'),
    y_asi=ts('Y', 1, wi('adentro')), paso=ts('pasó'), decada=ts('década'), decada_end=te('década'),
    hasta2=ts('Hasta', 2), mil2=ts('mil', 2), sesenta=ts('sesenta'), volvio1=ts('volvió'), rey=ts('rey'),
    rey_end=te('rey'),
    y_con=ts('y', 1, wi('rey')), volvio2=ts('volvió', 2), navidad4=ts('Navidad', 4), del_t=ts('del'),
    todo=ts('todo'), todo_end=te('todo'),
    asi2=ts('Así', 2), hoy=ts('hoy'), festejando=ts('festejando'), festeja=ts('festejá'), ganas=ts('ganas'),
    ganas_end=te('ganas'),
    te_q=ts('¿Te'), habrias=ts('habrías'), animado=ts('animado'), festejar2=ts('festejar', 2),
    escondidas2=ts('escondidas', 2),
)

# ---------------------------------------------------------------- paleta
NAVY = '#141a28'
GOLD, GOLD_D = '#e7b94c', '#b8862e'
RED, RED_D = '#c45a4a', '#8e3b30'
GREEN, GREEN_D = '#4f9a5a', '#2f6b45'
HOLLY_R = '#d9463c'
WOOD, WOOD_D = '#7a5236', '#553823'
STONE, STONE_D = '#6d6f7a', '#4b4d58'
PLASTER, PLASTER_D = '#d8ccb0', '#b4a684'
BEAM = '#4a3322'
STEEL, STEEL_D = '#b9c0cc', '#7d8594'
COAT = '#a8443a'
PAPER, PAPER_D = '#ece4cf', '#b9ad8f'
FIRE1, FIRE2 = '#f0a23c', '#e8d36a'
WARM = '#f0c66a'

# ---------------------------------------------------------------- guion de eventos
# Cada evento: id, t (disparo), sfx (archivo de la biblioteca exportada), gain (dB); 'dur' = loop recortado.
BELL = 'kenney-impact/impactBell_heavy_000.ogg'
SCROLL = 'kenney-rpg/bookOpen.ogg'
FLIP1, FLIP2 = 'kenney-rpg/bookFlip1.ogg', 'kenney-rpg/bookFlip2.ogg'
GAVEL = 'kenney-impact/impactWood_heavy_000.ogg'
SOFT, SOFT_H = 'kenney-impact/impactSoft_medium_000.ogg', 'kenney-impact/impactSoft_heavy_000.ogg'
CLOTH1, CLOTH2 = 'kenney-rpg/cloth1.ogg', 'kenney-rpg/cloth2.ogg'
STEP_W = ['kenney-impact/footstep_wood_000.ogg', 'kenney-impact/footstep_wood_001.ogg', 'kenney-impact/footstep_wood_002.ogg']
STEP_C = ['kenney-impact/footstep_concrete_000.ogg', 'kenney-impact/footstep_concrete_001.ogg']
POT = 'kenney-rpg/metalPot1.ogg'
FIRE = 'antum-fire/fire-1.wav'
CREAK = 'kenney-rpg/creak1.ogg'
CLINK, POP, SHINE = 'kenney-interface/glass_001.ogg', 'kenney-interface/glass_002.ogg', 'kenney-interface/glass_004.ogg'
QUEST, SCRATCH = 'kenney-interface/question_001.ogg', 'kenney-interface/scratch_004.ogg'
TROT = 'horse-trotting/Trot.ogg'
CROWD = 'expl0it3r-applause/applause-clapping-church-crowd-immersive.wav'
SWISH = 'artisticdude-swishes/swish-2.wav'

SHOTS = [  # id, inicio, fin (cortes en las pausas de la voz)
    ('crier', 0.0, round(A['fue'] - 0.2, 2)),
    ('parliament', round(A['fue'] - 0.2, 2), round(A['nada1'] - 0.2, 2)),
    ('decor', round(A['nada1'] - 0.2, 2), round(A['nada2'] - 0.2, 2)),
    ('choir', round(A['nada2'] - 0.2, 2), round(A['habia'] - 0.2, 2)),
    ('soldiers', round(A['habia'] - 0.2, 2), round(A['en_l'] - 0.2, 2)),
    ('kitchen', round(A['en_l'] - 0.2, 2), round(A['pero'] - 0.2, 2)),
    ('people', round(A['pero'] - 0.2, 2), round(A['hubo2'] - 0.2, 2)),
    ('facade', round(A['hubo2'] - 0.2, 2), round(A['puertas'] - 0.15, 2)),
    ('inside', round(A['puertas'] - 0.15, 2), round(A['y_asi'] - 0.2, 2)),
    ('decade', round(A['y_asi'] - 0.2, 2), round(A['hasta2'] - 0.2, 2)),
    ('king', round(A['hasta2'] - 0.2, 2), round(A['y_con'] - 0.15, 2)),
    ('return', round(A['y_con'] - 0.15, 2), round(A['asi2'] - 0.2, 2)),
    ('toast', round(A['asi2'] - 0.2, 2), END_SPEECH),
    ('ending', END_SPEECH, DUR),
]
SH = {sid: (a, b) for sid, a, b in SHOTS}

T = dict(
    bell=0.3, unroll=round(A['inglaterra'] - 0.05, 3), cross1=round(A['prohibida'] + 0.1, 3),
    react1=round(A['prohibida'] + 0.35, 3),
    sign1647=round(A['junio'] + 0.2, 3), paper=round(A['mil1'] + 0.1, 3),
    gavel1=round(A['decidio'] + 0.05, 3), cross_tree=round(A['fiesta'] + 0.1, 3),
    gavel2=round(A['pascua'] - 0.05, 3), cross_egg=round(A['tampoco'] + 0.1, 3),
    wreath=round(A['acebo'] - 0.05, 3), ivy=round(A['hiedra'] - 0.05, 3), zoom_decor=round(A['adornos'] - 0.1, 3),
    sing=round(A['nada2'] - 0.05, 3), note=round(A['nada2'] + 0.25, 3), cross_note=round(A['villancicos'] + 0.15, 3),
    book_close=round(A['villancicos_end'] - 0.1, 3),
    walk0=round(SH['soldiers'][0] + 0.1, 3), stop_hand=round(A['cortar'] - 0.05, 3),
    yank=round(A['festejos'] - 0.05, 3),
    sign_lon=round(A['londres'] + 0.1, 3), tip0=round(A['londres'] - 0.05, 3), lift=round(A['llevaban'] + 0.05, 3),
    look_empty=round(A['navidad3'] - 0.1, 3),
    turn_look=round(A['pero'] + 0.05, 3), shake=round(A['no_q'] - 0.05, 3), reveal=round(A['festejar1'] - 0.05, 3),
    enter0=round(SH['facade'][0] + 0.15, 3), curtain=round(A['escondidas1'] - 0.1, 3),
    shadow0=round(A['adentro'] - 0.2, 3), shh=round(A['adentro'] - 0.05, 3),
    flip0=round(SH['decade'][0] + 0.25, 3), flip1=round(A['decada'] + 0.15, 3),
    sign1660=round(A['mil2'] + 0.2, 3), carriage_stop=round(A['rey'] - 0.25, 3), wave=round(A['rey'] + 0.05, 3),
    shutters=round(A['volvio2'] - 0.05, 3), hang=round(A['navidad4'] - 0.05, 3), hop=round(A['todo'] - 0.1, 3),
    raise_cup=round(A['festeja'] - 0.1, 3), wink=round(A['ganas'] + 0.05, 3), qmark=round(A['te_q'] - 0.05, 3),
    shh2=round(A['escondidas2'] - 0.1, 3),
)
# el carruaje entra trotando (empieza a moverse al inicio del plano)
T['carriage0'] = round(SH['king'][0] + 0.1, 3)
# calendario: 12 hojas de 1647 a 1659 en "Y así pasó más de una década" (las primeras lentas, después rápidas)
YEARS = list(range(1647, 1660))
FLIPS = []
for _k in range(len(YEARS) - 1):
    _u = (_k + 1) / (len(YEARS) - 1)
    FLIPS.append(round(lerp(T['flip0'], T['flip1'], _u ** 0.8), 3))

# ---------------------------------------------------------------- caminatas (pies plantados en el mundo)


class Walk:
    """Caminata de perfil: pasos alternados, pie de apoyo fijo en el mundo, pie de vuelo con arco."""

    def __init__(self, t0, t1, x0, x1, step=6.0, lift=1.6):
        self.t0, self.t1, self.x0, self.x1 = t0, t1, x0, x1
        self.dir = 1 if x1 >= x0 else -1
        self.n = max(1, round(abs(x1 - x0) / step))
        self.step = abs(x1 - x0) / self.n
        self.lift = lift

    def look(self):
        return self.dir

    def plants(self):
        """Tiempos de apoyo (cada vez que un pie toca el suelo)."""
        return [round(lerp(self.t0, self.t1, k / self.n), 3) for k in range(1, self.n + 1)]

    def P(self, i):
        return self.x0 + self.dir * self.step * (i + 0.5)

    def at(self, t):
        s = clamp((t - self.t0) / (self.t1 - self.t0)) * self.n
        k = min(int(s), self.n - 1) if s < self.n else self.n
        f = s - k if s < self.n else 0.0
        hipx = self.x0 + self.dir * self.step * s
        if k >= self.n:              # parado al final: pies juntos debajo de la cadera
            return (hipx, HIP_Y), {'left': (hipx - 2, AFLOOR), 'right': (hipx + 2, AFLOOR)}
        if s <= 0:
            return (hipx, HIP_Y), {'left': (hipx - 2, AFLOOR), 'right': (hipx + 2, AFLOOR)}
        stance = (self.P(k), AFLOOR)
        a = self.P(k - 1)
        b = self.P(k + 1)
        swing = (lerp(a, b, ease(f)), AFLOOR - self.lift * math.sin(math.pi * f))
        # primer y último paso: arrancan/terminan con los pies juntos
        if k == 0:
            swing = (lerp(self.x0 - self.dir * 2, b, ease(f)), swing[1])
            stance = (self.x0 + self.dir * 2, AFLOOR)
        if k == self.n - 1:
            swing = (lerp(a, self.x1 + self.dir * 2, ease(f)), swing[1])
        bob = 0.5 * abs(math.sin(math.pi * f))
        hip = (hipx, HIP_Y + bob)
        if k % 2 == 0:
            feet = {'left': stance, 'right': swing}
        else:
            feet = {'left': swing, 'right': stance}
        return hip, feet


def walk_steps(w, sid, gain, files):
    return [dict(id=f'{sid}-step-{k + 1}', t=tp, sfx=files[k % len(files)], gain=gain - (k % 2))
            for k, tp in enumerate(w.plants())]


# Caminatas usadas (en coordenadas de la capa de actores, x lógico = 2x)
W_SOLDIER = Walk(T['walk0'], round(A['cortar'] - 0.35, 3), -6.0, 34.0, step=6.0)
W_TIP_IN = Walk(round(SH['kitchen'][0] + 0.1, 3), round(A['llevaban'] - 0.35, 3), -6.0, 26.0, step=4.0, lift=2.2)
W_TIP_OUT = Walk(round(A['comida'] + 0.25, 3), round(A['navidad3_end'] - 0.05, 3), 26.0, -10.0, step=4.0, lift=2.2)
W_ENTER = Walk(T['enter0'], round(A['celebraciones'] + 0.4, 3), 84.0, 58.0, step=6.0)
W_SHADOW = Walk(T['shadow0'], round(SH['inside'][1] - 0.05, 3), 40.0, 96.0, step=6.0)

EVENTS = [
    dict(id='bell-ring', t=T['bell'], sfx=BELL, gain=-21),
    dict(id='scroll-unroll', t=T['unroll'], sfx=SCROLL, gain=-10),
    dict(id='wreath-cross', t=T['cross1'], sfx=SCRATCH, gain=-14),
    dict(id='neighbors-gasp', t=T['react1'], sfx=CLOTH2, gain=-17),
    dict(id='sign-1647', t=T['sign1647'], sfx=SOFT, gain=-14),
    dict(id='paper-read', t=T['paper'], sfx=FLIP1, gain=-15),
    dict(id='gavel-1', t=T['gavel1'], sfx=GAVEL, gain=-14),
    dict(id='tree-cross', t=T['cross_tree'], sfx=SCRATCH, gain=-14),
    dict(id='gavel-2', t=T['gavel2'], sfx=GAVEL, gain=-15),
    dict(id='egg-cross', t=T['cross_egg'], sfx=SCRATCH, gain=-14),
    dict(id='wreath-off', t=T['wreath'], sfx=CLOTH1, gain=-13),
    dict(id='ivy-off', t=T['ivy'], sfx=CLOTH2, gain=-13),
    dict(id='note-bubble', t=T['note'], sfx=POP, gain=-17),
    dict(id='note-cross', t=T['cross_note'], sfx=SCRATCH, gain=-14),
    dict(id='songbook-close', t=T['book_close'], sfx=FLIP2, gain=-15),
    *walk_steps(W_SOLDIER, 'soldier', -18, STEP_C),
    dict(id='stop-hand', t=T['stop_hand'], sfx=CLOTH1, gain=-14),
    dict(id='bunting-fall', t=round(T['yank'] + 0.25, 3), sfx=SOFT_H, gain=-18),
    dict(id='fire-bed', t=SH['kitchen'][0], sfx=FIRE, gain=-27, dur=round(SH['kitchen'][1] - SH['kitchen'][0], 3)),
    dict(id='sign-londres', t=T['sign_lon'], sfx=SOFT, gain=-14),
    *walk_steps(W_TIP_IN, 'tiptoe-in', -24, STEP_W),
    dict(id='pot-lift', t=T['lift'], sfx=POT, gain=-17),
    *walk_steps(W_TIP_OUT, 'tiptoe-out', -24, STEP_W),
    dict(id='family-look', t=T['look_empty'], sfx=CLOTH2, gain=-18),
    dict(id='heads-shake', t=T['shake'], sfx=CLOTH1, gain=-18),
    dict(id='wreath-reveal', t=T['reveal'], sfx=SHINE, gain=-15),
    *walk_steps(W_ENTER, 'neighbor', -18, STEP_C),
    dict(id='door-close', t=round(A['celebraciones'] + 0.5, 3), sfx=CREAK, gain=-17),
    dict(id='curtain-close', t=T['curtain'], sfx=CLOTH1, gain=-14),
    *walk_steps(W_SHADOW, 'shadow', -25, STEP_C),
    dict(id='family-shh', t=T['shh'], sfx=CLOTH2, gain=-19),
    *[dict(id=f'page-{k + 1}', t=tf, sfx=(FLIP2 if k % 2 else FLIP1), gain=-23 - (k % 3)) for k, tf in enumerate(FLIPS)],
    dict(id='trot', t=T['carriage0'], sfx=TROT, gain=-19, dur=round(T['carriage_stop'] - T['carriage0'] + 0.1, 3)),
    dict(id='sign-1660', t=T['sign1660'], sfx=SOFT, gain=-14),
    dict(id='king-wave', t=T['wave'], sfx=CLOTH1, gain=-16),
    dict(id='shutters-open', t=T['shutters'], sfx=CREAK, gain=-15),
    dict(id='wreath-hang', t=T['hang'], sfx=CLOTH2, gain=-14),
    dict(id='crowd-joy', t=round(T['hop'] - 0.1, 3), sfx=CROWD, gain=-24, dur=round(SH['return'][1] - T['hop'] + 0.3, 3)),
    dict(id='cup-raise', t=T['raise_cup'], sfx=SWISH, gain=-18),
    dict(id='cup-clink', t=round(T['raise_cup'] + 0.3, 3), sfx=CLINK, gain=-13),
    dict(id='wink', t=T['wink'], sfx=SHINE, gain=-18),
    dict(id='question-pop', t=T['qmark'], sfx=QUEST, gain=-13),
    dict(id='shh-finger', t=T['shh2'], sfx=CLOTH2, gain=-17),
]
EVENTS.sort(key=lambda e: e['t'])
EV = {e['id']: e['t'] for e in EVENTS}

# ---------------------------------------------------------------- subtítulos (grupos semánticos cortos)
CAPTION_GROUPS = [
    'Hubo un tiempo', 'en que en Inglaterra', 'la Navidad', 'estaba prohibida.',
    'Fue en junio', 'de mil seiscientos', 'cuarenta y siete.',
    'El Parlamento', 'decidió que', 'la Navidad', 'ya no sería', 'una fiesta.',
    'Y la Pascua tampoco.',
    'Nada de adornos', 'de acebo', 'ni de hiedra.', 'Nada de villancicos.',
    'Había soldados', 'enviados a cortar', 'las misas', 'y los festejos.',
    'En Londres,', 'hasta se llevaban', 'la comida que', 'se estaba cocinando', 'para la Navidad.',
    'Pero la mayoría', 'de la gente', 'no quiso dejar', 'de festejar.',
    'Hubo celebraciones', 'a escondidas,', 'puertas adentro.',
    'Y así pasó', 'más de una década.',
    'Hasta que en mil', 'seiscientos sesenta', 'volvió el rey,', 'y con él volvió', 'la Navidad del todo.',
    'Así que, si hoy', 'estás festejando,', 'festejá con ganas.',
    '¿Te habrías animado', 'a festejar', 'a escondidas?',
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
FACE_BOXES = []        # caras dibujadas en el cuadro actual (coordenadas lógicas finales)
TEXT_BOXES = []        # carteles/globos/texto dibujados en el cuadro actual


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
    box = (x0 - 5, y - 4, x0 + w + 5, y + h + 3)
    rect(d, box, bg, edge)
    draw_label(d, (x0, y), txt, col, scale, True, G)
    TEXT_BOXES.append(box)
    return box


def hanging_sign(img, t, t_land, cx, txt, scale=3, bg=WOOD_D, y_end=26):
    """Cartel que baja colgado de dos sogas, rebota y queda arriba (lejos de las caras)."""
    s0 = t_land - 0.35
    if t < s0:
        return
    d = ImageDraw.Draw(img)
    y = round(lerp(-30, y_end, ease(seg(t, s0, t_land))))
    if t > t_land:
        y = y_end - round(3 * math.sin(min(1, (t - t_land) / 0.25) * math.pi))
    w, _ = text_size(txt, scale, G)
    for x in (cx - w // 2 + 2, cx + w // 2 - 2):
        d.line((x, 0, x, y - 4), fill='#9aa0ab')
    box_label(d, cx, y, txt, scale, CREAM, bg, INK)


def zoom2(stage, cx, cy):
    cw, ch = W // 2, H // 2
    x0 = int(clamp(round(cx - cw / 2), 0, W - cw))
    y0 = int(clamp(round(cy - ch / 2), 0, H - ch))
    out = stage.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.Resampling.NEAREST)
    map_faces(x0, y0, 2)
    TEXT_BOXES[:] = [((a - x0) * 2, (b - y0) * 2, (c - x0) * 2 + 1, (e - y0) * 2 + 1) for a, b, c, e in TEXT_BOXES]
    return out


def zoom_mix(stage, cx, cy, u):
    """Acercamiento progresivo (u 0→1) que termina en el 2x exacto: recorte siempre dentro del lienzo."""
    if u <= 0:
        return stage
    if u >= 1:
        return zoom2(stage, cx, cy)
    k = lerp(1.0, 2.0, ease(u))
    cw, ch = W / k, H / k
    x0 = clamp(cx - cw / 2, 0, W - cw)
    y0 = clamp(cy - ch / 2, 0, H - ch)
    out = stage.crop((round(x0), round(y0), round(x0 + cw), round(y0 + ch))).resize((W, H), Image.Resampling.NEAREST)
    sx, sy = W / round(cw), H / round(ch)
    FACE_BOXES[:] = [((a - round(x0)) * sx, (b - round(y0)) * sy, (c - round(x0) + 1) * sx, (e - round(y0) + 1) * sy)
                     for a, b, c, e in FACE_BOXES]
    TEXT_BOXES[:] = [((a - round(x0)) * sx, (b - round(y0)) * sy, (c - round(x0) + 1) * sx, (e - round(y0) + 1) * sy)
                     for a, b, c, e in TEXT_BOXES]
    return out


def map_faces(dx, dy, k=1, clip=None):
    out = []
    for (x0, y0, x1, y1) in FACE_BOXES:
        b = ((x0 - dx) * k, (y0 - dy) * k, (x1 - dx) * k + (k - 1), (y1 - dy) * k + (k - 1))
        out.append(b)
    FACE_BOXES[:] = out


def snowfall(img, t, box, n=30, seed=0):
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = box
    for i in range(n):
        x = x0 + (i * 37 + seed + t * (4 + i % 4) + 3 * math.sin(t * 1.3 + i)) % (x1 - x0)
        y = y0 + (i * 53 + t * (10 + 4 * (i % 3))) % (y1 - y0)
        d.point((round(x), round(y)), fill='#ffffff' if i % 3 else '#b9c6d8')


def red_x(img, box, u):
    """Cruz roja que se traza en dos golpes (u 0→1)."""
    if u <= 0:
        return
    x0, y0, x1, y1 = box
    a = clamp(u * 2)
    px_line(img, x0, y0, round(lerp(x0, x1, a)), round(lerp(y0, y1, a)), RED)
    px_line(img, x0 + 1, y0, round(lerp(x0 + 1, x1 + 1, a)), round(lerp(y0, y1, a)), RED)
    if u > 0.5:
        b = clamp(u * 2 - 1)
        px_line(img, x1, y0, round(lerp(x1, x0, b)), round(lerp(y0, y1, b)), RED)
        px_line(img, x1 + 1, y0, round(lerp(x1 + 1, x0 + 1, b)), round(lerp(y0, y1, b)), RED)


def wreath(img, cx, cy, r=6, dim=False):
    """Corona de acebo: anillo verde con hojas y bayas rojas."""
    g, gd, b = (GREEN, GREEN_D, HOLLY_R) if not dim else ('#5d6661', '#3f4642', '#7a5a58')
    px_circle(img, round(cx), round(cy), r, outline=gd)
    px_circle(img, round(cx), round(cy), r - 1, outline=g)
    px_circle(img, round(cx), round(cy), r - 2, outline=gd)
    d = ImageDraw.Draw(img)
    for k in range(8):
        a = k * math.pi / 4
        d.point((round(cx + (r - 1) * math.cos(a)), round(cy + (r - 1) * math.sin(a))), fill=gd)
    for dx in (-1, 1):
        d.point((round(cx + dx), round(cy + r - 1)), fill=b)
    d.point((round(cx), round(cy + r)), fill=b)
    d.point((round(cx), round(cy + r - 2)), fill=b)


def holly_sprig(img, x, y):
    d = ImageDraw.Draw(img)
    d.polygon([(x - 4, y), (x - 1, y - 2), (x, y + 1)], fill=GREEN)
    d.polygon([(x + 4, y), (x + 1, y - 2), (x, y + 1)], fill=GREEN)
    d.point((x, y - 1), fill=HOLLY_R)
    d.point((x - 1, y), fill=HOLLY_R)


def ivy(img, pts, dim=False):
    d = ImageDraw.Draw(img)
    for a, b in zip(pts, pts[1:]):
        px_line(img, round(a[0]), round(a[1]), round(b[0]), round(b[1]), '#3c6e3a' if not dim else '#4a524c')
    for k, (x, y) in enumerate(pts):
        if k % 1 == 0:
            d.point((round(x) + (1 if k % 2 else -1), round(y)), fill='#6fb35f' if not dim else '#5d6661')


def bunting(img, a, b, sag=6, drop=0.0):
    """Banderines festivos colgados entre a y b; drop>0 suelta el extremo b (cae)."""
    d = ImageDraw.Draw(img)
    bx = lerp(b[0], a[0] + 4, drop)
    by = lerp(b[1], a[1] + 34, drop)
    pts = []
    for k in range(13):
        u = k / 12
        pts.append((lerp(a[0], bx, u), lerp(a[1], by, u) + sag * math.sin(math.pi * u) * (1 - drop)))
    for p, q in zip(pts, pts[1:]):
        px_line(img, round(p[0]), round(p[1]), round(q[0]), round(q[1]), '#cfc6b4')
    for k in range(1, 12, 2):
        x, y = pts[k]
        col = (RED, GOLD, GREEN, TEAL)[(k // 2) % 4]
        d.polygon([(round(x) - 2, round(y)), (round(x) + 2, round(y)), (round(x), round(y) + 4)], fill=col)
    return pts


# ---------------------------------------------------------------- actores (capa 2x)


class Cast:
    def __init__(self):
        self.k = 2
        self.layer = Image.new('RGBA', (W // 2, H // 2), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.layer)

    def actor(self, hip, look=1, hands=None, feet=None, lean=0.0, expr='neutral', blink=False,
              acc='hat', knees=None, wink=False, behind=None):
        if feet is None:
            feet = {'left': (hip[0] - 2, AFLOOR), 'right': (hip[0] + 2, AFLOOR)}
        p = make_pose(hip, mode='idle', look=look, lean=lean, feet=feet, hand_offsets=hands, knee_bends=knees)
        d = self.d
        hx, hy = round(p['head'][0]), round(p['head'][1])
        sx, sy = round(p['shoulder'][0]), round(p['shoulder'][1])
        if acc == 'king':       # capa roja detrás del cuerpo
            d.polygon([(sx - 2 * look, sy), (sx - 5 * look, sy + 14), (sx - 1 * look, sy + 14)], fill=RED_D)
        if behind:
            behind(self.layer, p)
        draw_actor(self.layer, p, look=look, expression=expr, blink=blink)
        for side in ('left', 'right'):   # punta del pie hacia donde mira (perfil legible)
            fx, fy = round(p[side + '_foot'][0]), round(p[side + '_foot'][1])
            d.point((fx + 3 * look, fy), fill=WHITE if side == 'left' else '#c7cbd1')
        if acc == 'tricorn':     # pregonero: sombrero de tres picos y faja dorada
            d.polygon([(hx - 6, hy - 4), (hx + 6, hy - 4), (hx + 3, hy - 8), (hx - 3, hy - 8)], fill='#23202a', outline=INK)
            d.line((hx - 6, hy - 4, hx + 6, hy - 4), fill=GOLD_D)
            d.line((sx - 2, sy + 1, sx + 3, sy + 6), fill=GOLD)
        elif acc == 'santa':     # pregonero de hoy: gorro navideño y la misma faja
            d.polygon([(hx - 5, hy - 4), (hx + 5, hy - 4), (hx + 2 - 2 * look, hy - 10), (hx - 3 * look, hy - 8)], fill=RED, outline=INK)
            d.line((hx - 5, hy - 4, hx + 5, hy - 4), fill=WHITE)
            d.line((hx - 5, hy - 5, hx + 5, hy - 5), fill=WHITE)
            d.rectangle((hx - 4 * look - 1, hy - 10, hx - 4 * look + 1, hy - 8), fill=WHITE)
            d.line((sx - 2, sy + 1, sx + 3, sy + 6), fill=GOLD)
        elif acc == 'hat':       # vecino: sombrero de copa baja y ala ancha + bufanda
            d.rectangle((hx - 3, hy - 9, hx + 3, hy - 5), fill='#2b2a33')
            d.line((hx - 6, hy - 4, hx + 6, hy - 4), fill='#2b2a33')
            d.line((hx - 3, hy - 5, hx + 3, hy - 5), fill=GOLD_D)
            d.line((sx - 2, sy, sx + 2, sy), fill=TEAL)
        elif acc == 'bonnet':    # vecina: cofia blanca y delantal
            d.polygon([(hx - 5, hy - 2), (hx - 4, hy - 6), (hx + 4, hy - 6), (hx + 5, hy - 2)], fill=CREAM, outline='#9a927c')
            ax, ay = round(lerp(sx, hip[0], 0.55)), round(lerp(sy, hip[1], 0.55))
            d.rectangle((ax - 2, ay, ax + 2, ay + 5), fill=PAPER, outline='#9a927c')
        elif acc == 'cap':       # chico: gorrita verde y bufanda roja
            d.rectangle((hx - 4, hy - 6, hx + 4, hy - 4), fill=GREEN_D)
            d.line((hx + 2 * look, hy - 4, hx + 6 * look, hy - 4), fill=GREEN_D)
            d.line((sx - 2, sy, sx + 2, sy), fill=RED)
        elif acc == 'wig':       # lord del Parlamento: peluca blanca con rulos y cuello blanco
            for dx, dy in ((-5, -3), (-6, 0), (-6, 3), (5, -3), (6, 0), (6, 3), (-3, -5), (0, -6), (3, -5)):
                d.rectangle((hx + dx - 1, hy + dy - 1, hx + dx + 1, hy + dy + 1), fill=CREAM)
            d.line((sx - 3, sy + 1, sx + 3, sy + 1), fill=WHITE)
            d.point((sx, sy + 2), fill=WHITE)
        elif acc == 'morion':    # soldado: casco de acero con cresta y banda roja cruzada
            d.polygon([(hx - 7, hy - 3), (hx + 7, hy - 3), (hx + 4, hy - 6), (hx - 4, hy - 6)], fill=STEEL, outline=STEEL_D)
            d.line((hx - 2, hy - 8, hx + 2, hy - 8), fill=STEEL)
            d.line((hx - 3, hy - 7, hx + 3, hy - 7), fill=STEEL_D)
            px_line(self.layer, sx - 2 * look, sy + 1, round(lerp(sx, hip[0], 0.7)) + 2 * look, round(lerp(sy, hip[1], 0.7)), COAT)
        elif acc == 'king':      # rey: corona dorada con joyas (la capa va detrás)
            d.polygon([(hx - 4, hy - 4), (hx - 4, hy - 9), (hx - 2, hy - 6), (hx, hy - 10), (hx + 2, hy - 6), (hx + 4, hy - 9), (hx + 4, hy - 4)],
                      fill=GOLD, outline=GOLD_D)
            d.point((hx, hy - 6), fill=RED)
            d.line((sx - 3, sy, sx + 3, sy), fill=WHITE)
        if wink:                 # guiño: el ojo del lado de la mirada se cierra
            ex = hx + 2 * look
            d.point((ex + look, hy + 1), fill=WHITE)
            d.line((ex - 1, hy + 1, ex + 1, hy + 1), fill=INK)
        FACE_BOXES.append(((hx - 5) * 2, (hy - 5) * 2, (hx + 5) * 2 + 1, (hy + 5) * 2 + 1))
        return p

    def paste(self, stage):
        out = stage.convert('RGBA')
        out.alpha_composite(upscale(self.layer, 2))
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


def blend_hand(a, b, u):
    return (lerp(a[0], b[0], u), lerp(a[1], b[1], u))


def hand_xy(p, side, k=2):
    return (p[side + '_hand'][0] * k, p[side + '_hand'][1] * k)


def blink_at(t, base=0.37):
    return (t * 0.53 + base) % 3.1 < 0.12


def walk_knees(look):
    return {'left': -look, 'right': -look}


IDLE_L, IDLE_R = (-2, 14.4), (2, 14.4)
UP_R = (6.0, -11.0)          # brazo arriba (campana, copa, saludo)
LIPS = (2.5, -6.0)           # dedo en los labios ("shh")
CHEEK = (3.5, -5.0)
BEHIND = (-7.0, 10.0)        # mano escondida detrás de la espalda

# ================================================================ LA PLAZA (1647)


def plaza_bg(t, frame, festive=0.0, shutters_open=0.0, night=False):
    key = ('plaza', night)
    if key not in _cache:
        img = Image.new('RGB', (W, H), '#8aa2c0')
        if night:
            bayer_gradient(img, 0, 120, hex_rgb('#0d1428'), hex_rgb('#26365a'))
        else:
            bayer_gradient(img, 0, 120, hex_rgb('#6f86a8'), hex_rgb('#b9c6d6'))
        d = ImageDraw.Draw(img)
        # capilla con campanario (izquierda)
        rect(d, (0, 70, 46, FLOOR), STONE, INK)
        rect(d, (12, 30, 34, 70), STONE, INK)
        d.polygon([(10, 30), (23, 12), (36, 30)], fill='#4e3a40', outline=INK)
        rect(d, (19, 40, 27, 52), '#2a2a34', INK)
        d.arc((19, 36, 27, 44), 180, 360, fill=INK)
        rect(d, (14, 150, 32, FLOOR), '#3a2a22', INK)
        d.arc((14, 142, 32, 158), 180, 360, fill=INK)
        for y in range(80, FLOOR, 9):
            d.line((1, y, 45, y), fill=STONE_D)
        # casa del medio (entramado Tudor) con puerta y ventana
        rect(d, (48, 66, 126, FLOOR), PLASTER, INK)
        d.polygon([(44, 68), (87, 40), (130, 68)], fill='#5a3a30', outline=INK)
        for x in (48, 74, 100, 126):
            d.line((x, 68, x, FLOOR), fill=BEAM)
        d.line((48, 110, 126, 110), fill=BEAM)
        d.line((48, 68, 74, 110), fill=BEAM)
        d.line((126, 68, 100, 110), fill=BEAM)
        # casa de la derecha
        rect(d, (128, 74, 179, FLOOR), '#c9b996', INK)
        d.polygon([(124, 76), (154, 52), (184, 76)], fill='#4f3328', outline=INK)
        for x in (128, 154):
            d.line((x, 76, x, FLOOR), fill=BEAM)
        d.line((128, 116, 179, 116), fill=BEAM)
        # nieve en los techos
        d.line((44, 68, 87, 40), fill=WHITE)
        d.line((87, 40, 130, 68), fill=WHITE)
        d.line((124, 76, 154, 52), fill=WHITE)
        d.line((154, 52, 180, 72), fill=WHITE)
        d.line((10, 30, 23, 12), fill=WHITE)
        # empedrado
        rect(d, (0, FLOOR, W - 1, H - 1), '#5a5560')
        d.line((0, FLOOR, W - 1, FLOOR), fill='#8a8590')
        for y in range(FLOOR + 6, H, 8):
            off = (y // 8) % 2 * 6
            for x in range(off, W, 12):
                d.line((x, y, x + 8, y), fill='#4a4550')
        if night:
            dark = Image.new('RGB', (W, H), '#0b1020')
            mask = Image.new('L', (W, H), 0)
            ImageDraw.Draw(mask).rectangle((0, 0, W, H), fill=110)
            img.paste(dark, (0, 0), mask)
        _cache[key] = img
    img = _cache[key].copy()
    d = ImageDraw.Draw(img)
    # puerta de la casa del medio (y=118-206) y ventanas con postigos
    rect(d, DOOR, WOOD, INK)
    d.line((DOOR[0] + 12, DOOR[1] + 2, DOOR[0] + 12, DOOR[3] - 2), fill=WOOD_D)
    d.point((DOOR[2] - 3, 166), fill=GOLD)
    for (x0, y0, x1, y1) in WINDOWS:
        lit = WARM if (night or shutters_open > 0) else '#3a4660'
        rect(d, (x0, y0, x1, y1), lit, INK)
        d.line(((x0 + x1) // 2, y0, (x0 + x1) // 2, y1), fill=BEAM)
        wv = (x1 - x0) // 2
        o = ease(shutters_open)
        lw = round(lerp(wv, 2, o))
        if lw > 0:   # postigos de madera (cerrados) que se abren hacia afuera
            rect(d, ((x0 + x1) // 2 - lw, y0, (x0 + x1) // 2, y1), WOOD_D, INK)
            rect(d, ((x0 + x1) // 2, y0, (x0 + x1) // 2 + lw, y1), WOOD_D, INK)
        if o >= 1:
            rect(d, (x0 - 3, y0, x0 - 1, y1), WOOD_D, INK)
            rect(d, (x1 + 1, y0, x1 + 3, y1), WOOD_D, INK)
            if festive > 0:
                holly_sprig(img, (x0 + x1) // 2, y1 + 2)
    snowfall(img, t, (0, 0, W - 1, FLOOR - 2), n=22, seed=3)
    return img


DOOR = (100, 120, 124, FLOOR - 1)
WINDOWS = [(54, 78, 70, 98), (140, 84, 166, 104), (54, 124, 70, 140)]
CRIER = (25.0, HIP_Y)      # x lógico 50
NB_A = (64.0, HIP_Y)       # vecino (sombrero), x lógico 128
NB_B = (78.0, HIP_Y)       # vecina (cofia), x lógico 156
SCROLL_X = (66, 102)       # rollo del pregonero (x lógico)
SCROLL_TOP = 128


def crier_scroll(img, u, cross):
    """El rollo se desenrolla hacia abajo desde la mano del pregonero; muestra una corona de acebo."""
    d = ImageDraw.Draw(img)
    x0, x1 = SCROLL_X
    y0 = SCROLL_TOP
    y1 = round(y0 + 3 + 44 * ease(u))
    rect(d, (x0, y0 - 2, x1, y0 + 1), WOOD_D, INK)        # rodillo de arriba
    rect(d, (x0 + 2, y0 + 2, x1 - 2, y1), PAPER, INK)
    rect(d, (x0, y1, x1, y1 + 2), WOOD_D, INK)            # rodillo de abajo
    if u > 0.7:
        cx, cy = (x0 + x1) // 2, y0 + 24
        wreath(img, cx, cy, 8, dim=cross > 0.5)
        red_x(img, (cx - 10, cy - 10, cx + 10, cy + 10), cross)
    TEXT_BOXES.append((x0, y0 - 2, x1, y1 + 2))


def bell_in_hand(img, hand, frame, ringing):
    d = ImageDraw.Draw(img)
    hx, hy = round(hand[0]), round(hand[1])
    sw = (1 if frame % 4 < 2 else -1) if ringing else 0
    d.line((hx, hy, hx, hy + 2), fill=WOOD_D)
    d.polygon([(hx - 3 + sw, hy + 7), (hx + 3 + sw, hy + 7), (hx + 2, hy + 2), (hx - 2, hy + 2)], fill=GOLD, outline=GOLD_D)
    d.point((hx + sw * 2, hy + 8), fill=GOLD_D)


def shot_crier(t, frame):
    img = plaza_bg(t, frame)
    cast = Cast()
    ring = pulse(t, 0.05, 0.25, 1.15, 1.4)
    lh = blend_hand(IDLE_L, (-7.0, -9.0), ring)            # campana arriba (mano izquierda, hacia atrás)
    grip = reach(CRIER, 1, (SCROLL_X[0] + 2, SCROLL_TOP))
    rh = blend_hand(IDLE_R, grip, ease(seg(t, T['unroll'] - 0.35, T['unroll'])))
    p = cast.actor(CRIER, look=1, hands={'left': lh, 'right': rh}, expr='neutral' if t < A['prohibida'] else 'sad',
                   blink=blink_at(t), acc='tricorn')
    react = ease(seg(t, T['react1'], T['react1'] + 0.2))
    turn = t >= T['react1'] + 0.35
    cast.actor(NB_A, look=1 if turn else -1, hands={'left': blend_hand(IDLE_L, CHEEK, react), 'right': IDLE_R},
               expr='shock' if react > 0.5 else 'neutral', blink=blink_at(t, 1.1), acc='hat')
    cast.actor(NB_B, look=-1, hands={'right': blend_hand(IDLE_R, CHEEK, react), 'left': IDLE_L},
               expr='shock' if react > 0.5 else 'neutral', blink=blink_at(t, 2.0), acc='bonnet')
    stage = cast.paste(img)
    bell_in_hand(stage, hand_xy(p, 'left'), frame, 0.2 < t < 1.3)
    u = seg(t, T['unroll'], T['unroll'] + 0.45)
    if t >= T['unroll'] - 0.35:
        hx, hy = hand_xy(p, 'right')
        if u <= 0:   # rollo cerrado en la mano, subiendo
            rect(ImageDraw.Draw(stage), (round(hx) - 1, round(hy) - 2, round(hx) + 30, round(hy) + 1), WOOD_D, INK)
            TEXT_BOXES.append((round(hx) - 1, round(hy) - 2, round(hx) + 30, round(hy) + 1))
        else:
            crier_scroll(stage, u, ease(seg(t, T['cross1'], T['cross1'] + 0.3)))
    return stage


# ================================================================ EL PARLAMENTO
LORD1 = (34.0, HIP_Y)      # x lógico 68, golpea el martillo
LORD2 = (66.0, HIP_Y)      # x lógico 132, lee el papel
BLOCK = (90, 166)          # taco del martillo sobre la mesa
BOARD = (96, 54, 172, 104)  # cuadro con el arbolito y el huevo


def hall_bg(t, frame):
    if 'hall' not in _cache:
        img = Image.new('RGB', (W, H), '#3b2b2b')
        bayer_gradient(img, 0, FLOOR, hex_rgb('#2a1f22'), hex_rgb('#4c3434'))
        d = ImageDraw.Draw(img)
        for x in range(0, W, 30):                  # paneles de madera
            rect(d, (x + 2, 112, x + 27, 160), '#4a3230', '#2a1c1c')
        for x in range(8, W, 30):                  # ventanales góticos
            rect(d, (x, 10, x + 14, 34), '#5a6a8a', INK)
            d.line((x + 7, 10, x + 7, 34), fill=INK)
        rect(d, (0, FLOOR, W - 1, H - 1), '#3a2a24')
        d.line((0, FLOOR, W - 1, FLOOR), fill='#6a4a3a')
        for y in range(FLOOR + 8, H, 10):
            d.line((0, y, W - 1, y), fill='#2e221c')
        _cache['hall'] = img
    return _cache['hall'].copy()


def tree_icon(img, cx, base, dim):
    d = ImageDraw.Draw(img)
    g, gd = (GREEN, GREEN_D) if not dim else ('#5d6661', '#3f4642')
    for k in range(3):
        y = base - 26 + k * 8
        wv = 5 + k * 3
        d.polygon([(cx - wv, y + 9), (cx, y), (cx + wv, y + 9)], fill=g, outline=gd)
    rect(d, (cx - 1, base - 2, cx + 1, base), WOOD_D)
    if not dim:
        for k, (ox, oy) in enumerate(((-3, -12), (3, -6), (-5, -4), (2, -16))):
            d.point((cx + ox, base + oy), fill=(RED, GOLD, TEAL, RED)[k])
        sparkle(img, cx, base - 27, 1, GOLD)


def egg_icon(img, cx, cy, dim):
    d = ImageDraw.Draw(img)
    d.ellipse((cx - 7, cy - 10, cx + 7, cy + 9), fill='#e9c7d8' if not dim else '#77707a', outline=INK)
    d.line((cx - 6, cy - 2, cx + 6, cy - 2), fill=TEAL if not dim else '#5d6661')
    d.line((cx - 6, cy + 2, cx + 6, cy + 2), fill=GOLD if not dim else '#5d6661')
    for x in range(cx - 4, cx + 5, 3):
        d.point((x, cy), fill=RED if not dim else '#5d6661')


def shot_parliament(t, frame):
    img = hall_bg(t, frame)
    d = ImageDraw.Draw(img)
    # cuadro con las dos fiestas
    rect(d, (BOARD[0] - 2, BOARD[1] - 2, BOARD[2] + 2, BOARD[3] + 2), GOLD_D, INK)
    rect(d, BOARD, '#e9dfc6')
    d.line(((BOARD[0] + BOARD[2]) // 2, BOARD[1], (BOARD[0] + BOARD[2]) // 2, BOARD[3]), fill='#b9ad8f')
    tcx, ecx = BOARD[0] + 19, BOARD[2] - 19
    tree_icon(img, tcx, BOARD[3] - 12, t >= T['cross_tree'] + 0.15)
    egg_icon(img, ecx, BOARD[1] + 26, t >= T['cross_egg'] + 0.15)
    red_x(img, (tcx - 12, BOARD[1] + 8, tcx + 12, BOARD[3] - 8), ease(seg(t, T['cross_tree'], T['cross_tree'] + 0.3)))
    red_x(img, (ecx - 12, BOARD[1] + 8, ecx + 12, BOARD[3] - 8), ease(seg(t, T['cross_egg'], T['cross_egg'] + 0.3)))
    cast = Cast()
    # lord 1: levanta el martillo y golpea el taco en "decidió" y otra vez en "Pascua"
    hit = reach(LORD1, 1, BLOCK)
    up = (9.0, -8.0)
    rh = IDLE_R
    for tg in (T['gavel1'], T['gavel2']):
        if tg - 0.9 <= t < tg + 0.6:
            if t < tg - 0.3:
                rh = blend_hand(hit, up, ease(seg(t, tg - 0.9, tg - 0.45)))
            elif t < tg:
                rh = blend_hand(up, hit, ease(seg(t, tg - 0.2, tg)) ** 2)
            else:
                rh = hit
            break
        rh = hit if t >= T['gavel1'] - 1.2 or t >= SH['parliament'][0] + 0.8 else blend_hand(IDLE_R, hit, ease(seg(t, SH['parliament'][0], SH['parliament'][0] + 0.8)))
    p1 = cast.actor(LORD1, look=1, hands={'right': rh, 'left': IDLE_L}, expr='neutral', blink=blink_at(t), acc='wig',
                    lean=0.04 * pulse(t, T['gavel1'] - 0.25, T['gavel1'], T['gavel1'] + 0.1, T['gavel1'] + 0.4))
    # lord 2: levanta un papel y lo lee en "mil seiscientos"; asiente en "fiesta"
    pu = ease(seg(t, T['paper'] - 0.3, T['paper']))
    lh2 = blend_hand(IDLE_L, (-6.0, 1.0), pu)
    rh2 = blend_hand(IDLE_R, (-3.0, 1.0), pu)
    nod = 0.08 * math.sin(math.pi * seg(t, A['fiesta'], A['fiesta'] + 0.4))
    p2 = cast.actor(LORD2, look=-1, hands={'left': lh2, 'right': rh2}, expr='neutral', blink=blink_at(t, 1.3),
                    acc='wig', lean=-nod)
    stage = cast.paste(img)
    d = ImageDraw.Draw(stage)
    # mesa larga delante (tapa piernas: están de pie detrás)
    rect(d, (0, 168, W - 1, 176), WOOD, INK)
    rect(d, (4, 177, W - 5, FLOOR - 1), WOOD_D, INK)
    for x in range(20, W, 40):
        d.line((x, 178, x, FLOOR - 2), fill='#3e2818')
    rect(d, (BLOCK[0] - 5, BLOCK[1] + 1, BLOCK[0] + 5, 167), '#3e2818', INK)          # taco
    # martillo en la mano (mango + cabeza)
    hx, hy = hand_xy(p1, 'right')
    hx, hy = round(hx), round(hy)
    d.line((hx - 4, hy + 1, hx + 1, hy), fill=WOOD_D)
    rect(d, (hx + 1, hy - 3, hx + 4, hy + 2), '#6a4428', INK)
    if T['gavel1'] <= t < T['gavel1'] + 0.12 or T['gavel2'] <= t < T['gavel2'] + 0.12:
        for k in (-1, 1):
            d.line((BLOCK[0] + 6 * k, 160, BLOCK[0] + 9 * k, 157), fill=CREAM)
    # papel del lord 2 entre sus manos (debajo de su cara)
    if pu > 0:
        a, b = hand_xy(p2, 'left'), hand_xy(p2, 'right')
        x0, x1 = round(min(a[0], b[0])) - 2, round(max(a[0], b[0])) + 2
        y0 = round(min(a[1], b[1])) - 6
        rect(d, (x0, y0, x1, y0 + 12), PAPER, INK)
        for y in range(y0 + 3, y0 + 11, 3):
            d.line((x0 + 2, y, x1 - 2, y), fill='#9a927c')
    hanging_sign(stage, t, T['sign1647'], 66, 'JUNIO 1647', 2, WOOD_D, 16)
    return stage


# ================================================================ ADORNOS: acebo e hiedra
NB_M = (46.0, HIP_Y)       # vecino (x lógico 92) frente a la puerta
NB_W = (70.0, HIP_Y)       # vecina (x lógico 140)
WREATH_DOOR = (112, 150)
IVY_PTS = [(124 + (k % 2), 124 + 6 * k) for k in range(8)]


def shot_decor(t, frame):
    img = plaza_bg(t, frame)
    cast = Cast()
    took = t >= T['wreath']
    on_door = not took
    grab = reach(NB_M, 1, WREATH_DOOR)
    a = ease(seg(t, T['wreath'] - 0.45, T['wreath']))
    rh = blend_hand(IDLE_R, grab, a)
    if took:
        rh = blend_hand(grab, (-6.5, 11.0), ease(seg(t, T['wreath'] + 0.1, T['wreath'] + 0.55)))   # la esconde detrás
    hid = t >= T['wreath'] + 0.45
    look_m = 1 if t < T['wreath'] + 0.35 else (-1 if t < T['wreath'] + 1.0 else 1)    # mira si alguien vio
    wpos = {}

    def held_wreath(layer, p):
        if took and hid:            # corona detrás del cuerpo: se dibuja antes que el actor
            hx, hy = p['right_hand']
            wpos['b'] = (hx * 2, hy * 2)

    pm = cast.actor(NB_M, look=look_m if hid else 1, hands={'right': rh if look_m == 1 or not hid else (6.5, 11.0)},
                    expr='sad' if took else 'neutral', blink=blink_at(t), acc='hat')
    # vecina: tira de la hiedra del marco de la puerta
    ivy_hand = reach(NB_W, -1, (IVY_PTS[3][0] + 1, IVY_PTS[3][1]))
    b = ease(seg(t, T['ivy'] - 0.4, T['ivy']))
    lh = blend_hand(IDLE_R, ivy_hand, b)
    pulled = t >= T['ivy']
    if pulled:
        lh = blend_hand(ivy_hand, (5.0, 6.0), ease(seg(t, T['ivy'], T['ivy'] + 0.4)))
    pw = cast.actor(NB_W, look=-1, hands={'right': lh}, expr='sad' if pulled else 'neutral', blink=blink_at(t, 1.6),
                    acc='bonnet')
    # dibujo: la corona va antes que los actores si está detrás
    stage = img
    if took and hid:
        hx, hy = hand_xy(pm, 'right')
        tmp = stage.copy()
        wreath(tmp, hx, hy + 3, 6)
        stage = tmp
    stage = cast.paste(stage)
    if on_door:
        wreath(stage, WREATH_DOOR[0], WREATH_DOOR[1], 6)
    elif not hid:
        hx, hy = hand_xy(pm, 'right')
        wreath(stage, hx, hy + 3, 6)
    if not pulled:
        ivy(stage, IVY_PTS)
    else:
        hx, hy = hand_xy(pw, 'right')
        u = ease(seg(t, T['ivy'], T['ivy'] + 0.4))
        pts = [(lerp(px, hx + (k - 3) * 0.6, u), lerp(py, hy + abs(k - 3) * 2.2, u)) for k, (px, py) in enumerate(IVY_PTS)]
        ivy(stage, pts)
    # se acerca a la puerta mientras descuelgan los adornos (recorte 2x dentro del decorado)
    return zoom_mix(stage, 114, 178, seg(t, T['zoom_decor'], T['zoom_decor'] + 0.6))


# ================================================================ VILLANCICOS
SINGERS = [(28.0, HIP_Y, 'bonnet'), (46.0, HIP_Y, 'hat'), (64.0, HIP_Y, 'cap')]


def note_bubble(img, cx, y, u, cross, frame):
    if u <= 0:
        return
    d = ImageDraw.Draw(img)
    w, h = 34, 30
    y = round(y + 3 * (1 - u))
    box = (cx - w // 2, y - h, cx + w // 2, y)
    rect(d, box, CREAM, INK)
    d.polygon([(cx - 6, y), (cx + 2, y), (cx - 10, y + 7)], fill=CREAM, outline=INK)
    d.line((cx - 5, y, cx + 1, y), fill=CREAM)
    # nota musical (corchea) grande
    nx, ny = cx - 3, y - 9
    d.ellipse((nx - 4, ny - 2, nx + 1, ny + 2), fill=NAVY)
    d.line((nx + 1, ny, nx + 1, ny - 16), fill=NAVY)
    d.line((nx + 2, ny, nx + 2, ny - 16), fill=NAVY)
    d.line((nx + 2, ny - 16, nx + 8, ny - 11), fill=NAVY)
    d.line((nx + 2, ny - 15, nx + 8, ny - 10), fill=NAVY)
    red_x(img, (cx - 12, y - h + 4, cx + 12, y - 4), cross)
    TEXT_BOXES.append(box)


def shot_choir(t, frame):
    img = plaza_bg(t, frame)
    cast = Cast()
    singing = T['sing'] <= t < T['cross_note'] + 0.1
    stop = t >= T['cross_note'] + 0.1
    ps = []
    for k, (x, y, acc) in enumerate(SINGERS):
        mouth = 'shock' if singing and (frame // 5 + k) % 3 else ('sad' if stop else 'neutral')
        bob = 0.6 * math.sin((t - T['sing']) * 9 + k) if singing else 0.0
        if k == 1:      # el del medio sostiene el cancionero abierto con las dos manos
            book = ease(seg(t, T['book_close'], T['book_close'] + 0.3))
            hands = {'left': blend_hand((7.0, 4.0), IDLE_L, book), 'right': blend_hand((10.0, 4.0), IDLE_R, book)}
        else:
            hands = {'left': IDLE_L, 'right': IDLE_R}
        ps.append(cast.actor((x, y - bob), look=1, hands=hands, expr=mouth, blink=blink_at(t, k), acc=acc,
                             lean=0.03 if singing else 0.0, feet={'left': (x - 2, AFLOOR), 'right': (x + 2, AFLOOR)}))
    stage = cast.paste(img)
    d = ImageDraw.Draw(stage)
    a, b = hand_xy(ps[1], 'left'), hand_xy(ps[1], 'right')
    if t < T['book_close'] + 0.15:
        x0, x1 = round(min(a[0], b[0])), round(max(a[0], b[0]))
        y0 = round(min(a[1], b[1])) - 6
        rect(d, (x0 - 1, y0, x1 + 1, y0 + 8), '#7a2a30', INK)
        rect(d, (x0, y0 + 1, x1, y0 + 6), PAPER)
        d.line(((x0 + x1) // 2, y0 + 1, (x0 + x1) // 2, y0 + 6), fill='#9a927c')
    else:
        x, y = round(b[0]), round(b[1])
        rect(d, (x - 1, y - 7, x + 2, y + 1), '#7a2a30', INK)      # cancionero cerrado colgando de la mano
    note_bubble(stage, 92, 104, ease(seg(t, T['note'] - 0.05, T['note'] + 0.15)),
                ease(seg(t, T['cross_note'], T['cross_note'] + 0.3)), frame)
    return stage


# ================================================================ LOS SOLDADOS CORTAN EL FESTEJO
DANCER_A = (62.0, HIP_Y)
DANCER_B = (78.0, HIP_Y)
BUNT_A, BUNT_B = (84, 134), (178, 104)   # banderines atados a un poste (x=84) y a la casa
SOLDIER_END = W_SOLDIER.x1


def halberd(img, hand, look):
    hx, hy = round(hand[0]), round(hand[1])
    px_line(img, hx, hy - 34, hx, hy + 30, WOOD_D)
    d = ImageDraw.Draw(img)
    d.polygon([(hx, hy - 40), (hx + 2 * look, hy - 34), (hx - 2 * look, hy - 34)], fill=STEEL, outline=STEEL_D)
    d.polygon([(hx, hy - 32), (hx + 5 * look, hy - 34), (hx + 5 * look, hy - 28), (hx, hy - 29)], fill=STEEL, outline=STEEL_D)


def shot_soldiers(t, frame):
    img = plaza_bg(t, frame)
    yank = T['yank']
    cast = Cast()
    hip, feet = W_SOLDIER.at(t)
    stop = ease(seg(t, T['stop_hand'] - 0.25, T['stop_hand']))
    rh = blend_hand((6.0, 6.0), (13.0, -4.0), stop)          # palma levantada: "¡alto!"
    grab = reach(hip, 1, (BUNT_A[0] - 1, BUNT_A[1] + 2)) if t >= yank - 0.6 else None
    if grab is not None:
        g = ease(seg(t, yank - 0.45, yank))
        rh = blend_hand(rh, grab, g)
        if t >= yank:
            rh = blend_hand(grab, (10.0, 4.0), ease(seg(t, yank, yank + 0.3)))
    ps = cast.actor(hip, look=1, hands={'right': rh, 'left': (1.0, 6.0)}, feet=feet,
                    knees=walk_knees(1), expr='neutral', blink=blink_at(t), acc='morion')
    # bailarines: saltan tomados de la mano hasta el "¡alto!"; después quietos y tristes
    froze = t >= T['stop_hand'] + 0.1
    for k, (hipd, acc, lk) in enumerate(((DANCER_A, 'hat', 1), (DANCER_B, 'bonnet', -1))):
        hop = 0.0 if froze else 2.0 * abs(math.sin((t - SH['soldiers'][0]) * 6.0 + k * 0.4))
        hh = (hipd[0], hipd[1] - hop)
        ft = {'left': (hipd[0] - 2, AFLOOR - hop), 'right': (hipd[0] + 2, AFLOOR - hop)}
        if not froze:
            hands = {'right': (7.0, 4.0), 'left': (-5.0, -6.0)}
        else:
            hands = {'right': blend_hand((7.0, 4.0), CHEEK, ease(seg(t, T['stop_hand'] + 0.1, T['stop_hand'] + 0.35))), 'left': IDLE_L}
        look = lk if not froze else -1
        expr = 'happy' if not froze else ('shock' if t < yank + 0.3 else 'sad')
        cast.actor(hh, look=look, hands=hands, feet=ft, expr=expr, blink=blink_at(t, k + 2), acc=acc)
    stage = cast.paste(img)
    # banderines: el soldado tira del extremo izquierdo y caen
    drop = ease(seg(t, yank, yank + 0.35))
    d = ImageDraw.Draw(stage)
    rect(d, (BUNT_A[0] + 1, BUNT_A[1] - 2, BUNT_A[0] + 2, FLOOR - 1), WOOD_D)          # poste
    bunting(stage, BUNT_B, BUNT_A, 6, drop)
    halberd(stage, hand_xy(ps, 'left'), 1)
    return stage


# ================================================================ LONDRES: SE LLEVAN LA COMIDA
HEARTH = (40, 120, 100, FLOOR)        # chimenea (x lógico)
POT_HOOK = (70, 146)                  # punto de agarre del asa de la olla
MOM = (64.0, HIP_Y)                   # x lógico 128
KID = (80.0, HIP_Y)                   # x lógico 160
TABLE = (106, 174, 178, 178)


def room_bg(t, frame, fire=1.0, curtains=0.0):
    if 'room' not in _cache:
        img = Image.new('RGB', (W, H), '#5a4030')
        bayer_gradient(img, 0, FLOOR, hex_rgb('#3e2b22'), hex_rgb('#6a4a36'))
        d = ImageDraw.Draw(img)
        for x in range(0, W, 9):
            d.line((x, 0, x, FLOOR), fill='#4e3628')
        d.line((0, 30, W - 1, 30), fill=BEAM)
        rect(d, (0, 26, W - 1, 30), BEAM)
        rect(d, (0, FLOOR, W - 1, H - 1), '#5a3e2a')
        d.line((0, FLOOR, W - 1, FLOOR), fill='#8a6446')
        for y in range(FLOOR + 7, H, 9):
            d.line((0, y, W - 1, y), fill='#47301f')
        # chimenea de piedra
        x0, y0, x1, y1 = HEARTH
        rect(d, (x0 - 6, y0 - 70, x1 + 6, y1), STONE, INK)
        for y in range(y0 - 64, y1, 8):
            d.line((x0 - 5, y, x1 + 5, y), fill=STONE_D)
        rect(d, (x0 - 8, y0 - 6, x1 + 8, y0), '#5a4a42', INK)          # repisa
        rect(d, (x0 + 4, y0 + 8, x1 - 4, y1), '#1a1210', INK)          # boca de la chimenea
        # ventana (derecha, arriba)
        rect(d, (WIN[0] - 3, WIN[1] - 3, WIN[2] + 3, WIN[3] + 3), WOOD, INK)
        _cache['room'] = img
    img = _cache['room'].copy()
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = HEARTH
    if fire > 0:      # fuego que titila
        for k in range(5):
            fx = x0 + 10 + k * 9
            fh = round((8 + 5 * math.sin(t * 9 + k * 1.7)) * fire)
            d.polygon([(fx - 4, y1 - 3), (fx + 4, y1 - 3), (fx + (k % 2), y1 - 3 - fh)], fill=FIRE1)
            d.polygon([(fx - 2, y1 - 3), (fx + 2, y1 - 3), (fx, y1 - 3 - fh // 2)], fill=FIRE2)
        for k in range(3):
            d.line((x0 + 12 + k * 14, y1 - 2, x0 + 20 + k * 14, y1 - 4), fill=WOOD_D)
    # ventana: noche con nieve; cortinas
    rect(d, WIN, '#1a2440')
    snowfall(img, t, (WIN[0] + 1, WIN[1] + 1, WIN[2], WIN[3]), n=10, seed=7)
    d.line(((WIN[0] + WIN[2]) // 2, WIN[1], (WIN[0] + WIN[2]) // 2, WIN[3]), fill=WOOD)
    cw = round(lerp(4, (WIN[2] - WIN[0]) // 2, ease(curtains)))
    rect(d, (WIN[0], WIN[1], WIN[0] + cw, WIN[3]), '#8a3a34', INK)
    rect(d, (WIN[2] - cw, WIN[1], WIN[2], WIN[3]), '#8a3a34', INK)
    return img


WIN = (112, 52, 166, 104)


def pot(img, grip, steam_t, frame, held):
    d = ImageDraw.Draw(img)
    gx, gy = round(grip[0]), round(grip[1])
    d.arc((gx - 8, gy - 2, gx + 8, gy + 10), 180, 360, fill='#2a2a30')      # asa
    rect(d, (gx - 9, gy + 4, gx + 9, gy + 16), '#2e3038', INK)
    d.line((gx - 9, gy + 5, gx + 9, gy + 5), fill='#5a5e6a')
    for k in range(3):        # vapor
        ph = (steam_t * 1.4 + k * 0.33) % 1.0
        sx = gx - 5 + k * 5 + round(2 * math.sin(steam_t * 5 + k))
        sy = gy - round(ph * 16)
        if ph < 0.85:
            d.point((sx, sy), fill='#d8dde6')
            d.point((sx + 1, sy - 2), fill='#aeb6c4')


def shot_kitchen(t, frame):
    img = room_bg(t, frame)
    d = ImageDraw.Draw(img)
    cast = Cast()
    if t < W_TIP_OUT.t0:
        hip, feet = W_TIP_IN.at(t)
        look = 1
    else:
        hip, feet = W_TIP_OUT.at(t)
        look = -1
    lifted = t >= T['lift']
    grab_r = reach(W_TIP_IN.at(T['lift'])[0], 1, (POT_HOOK[0] - 3, POT_HOOK[1]))
    grab_l = reach(W_TIP_IN.at(T['lift'])[0], 1, (POT_HOOK[0] + 3, POT_HOOK[1]))
    sneak = (4.0, 2.0)
    if t < W_TIP_OUT.t0:
        g = ease(seg(t, T['lift'] - 0.45, T['lift']))
        up = ease(seg(t, T['lift'], T['lift'] + 0.3)) * 3.0
        rh = blend_hand(sneak, (grab_r[0], grab_r[1] - up), g)
        lh = blend_hand((-1.0, 4.0), (grab_l[0], grab_l[1] - up), g)
        turn = seg(t, W_TIP_OUT.t0 - 0.25, W_TIP_OUT.t0)
    else:
        rh, lh = (grab_l[0], grab_l[1] - 3.0), (grab_r[0], grab_r[1] - 3.0)
    ps = cast.actor(hip, look=look, hands={'right': rh, 'left': lh}, feet=feet, knees=walk_knees(look),
                    lean=0.12 * look if not lifted else 0.04 * look, expr='happy' if lifted else 'neutral',
                    blink=blink_at(t), acc='morion')
    # familia en la mesa: miran la olla, se sorprenden y quedan mirando la mesa vacía
    shock = t >= T['lift'] + 0.1
    look_f = -1
    sadness = t >= T['look_empty']
    for k, (hipf, acc) in enumerate(((MOM, 'bonnet'), (KID, 'cap'))):
        hands = {'left': blend_hand(IDLE_L, (-6.0, 4.0), ease(seg(t, T['lift'] + 0.1, T['lift'] + 0.35))) if shock else IDLE_L,
                 'right': IDLE_R}
        if sadness:
            hands = {'left': blend_hand((-6.0, 4.0), IDLE_L, ease(seg(t, T['look_empty'], T['look_empty'] + 0.3))), 'right': IDLE_R}
        expr = 'sad' if sadness else ('shock' if shock else 'happy')
        cast.actor(hipf, look=look_f if not sadness or k == 0 else 1, hands=hands, expr=expr, blink=blink_at(t, k + 3), acc=acc)
    stage = cast.paste(img)
    d = ImageDraw.Draw(stage)
    # mesa con platos vacíos delante de la familia
    rect(d, TABLE, WOOD, INK)
    for x in (TABLE[0] + 4, TABLE[2] - 6):
        rect(d, (x, TABLE[3] + 1, x + 2, FLOOR - 1), WOOD_D)
    for x in (122, 150, 168):
        d.ellipse((x - 5, TABLE[1] - 3, x + 5, TABLE[1] + 1), fill='#e6e2d6', outline='#9a927c')
    # olla: colgada del gancho hasta que la levanta; después en las manos del soldado
    d.line((POT_HOOK[0], HEARTH[1] + 8, POT_HOOK[0], POT_HOOK[1] - 2), fill='#2a2a30')
    if not lifted:
        pot(stage, POT_HOOK, t, frame, False)
    else:
        a, b = hand_xy(ps, 'right'), hand_xy(ps, 'left')
        pot(stage, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), t, frame, True)
    hanging_sign(stage, t, T['sign_lon'], 120, 'LONDRES', 2, '#2f3a4c', 10)
    return stage


# ================================================================ LA GENTE NO QUISO DEJAR DE FESTEJAR
PEOPLE = [(30.0, 'bonnet'), (52.0, 'hat'), (72.0, 'cap')]


def shot_people(t, frame):
    img = plaza_bg(t, frame)
    cast = Cast()
    rev = T['reveal']
    ps = []
    for k, (x, acc) in enumerate(PEOPLE):
        hip = (x, HIP_Y)
        # se miran entre ellos en "Pero la mayoría"
        look = 1 if k == 0 else -1
        if t >= T['turn_look'] + 0.1 * k and k == 1:
            look = -1 if t < T['turn_look'] + 0.6 else 1
        # niegan con la cabeza en "no quiso" (mirada izquierda/derecha dos veces)
        sh = seg(t, T['shake'] + 0.05 * k, T['shake'] + 0.05 * k + 0.8)
        if 0 < sh < 1:
            look = 1 if int(sh * 4) % 2 == 0 else -1
        expr = 'happy' if t >= rev else 'neutral'
        hands = {'left': IDLE_L, 'right': IDLE_R}
        if k == 1:     # el vecino de sombrero tiene la corona escondida detrás y la muestra
            hands['right'] = blend_hand(BEHIND, UP_R, ease(seg(t, rev, rev + 0.35)))
            look = 1 if t >= rev else look
        if k != 1 and t >= rev + 0.2:      # los otros aplauden despacito
            c = 0.5 + 0.5 * math.sin((t - rev) * 12)
            hands = {'left': blend_hand((4.0, 6.0), (6.0, 6.0), c), 'right': blend_hand((6.0, 6.0), (4.0, 6.0), c)}
        ps.append(cast.actor(hip, look=look, hands=hands, expr=expr, blink=blink_at(t, k + 0.5), acc=acc))
    hidden = t < rev + 0.1
    stage = img
    if hidden:     # corona detrás del cuerpo
        stage = img.copy()
        hx, hy = hand_xy(ps[1], 'right')
        wreath(stage, hx, hy + 2, 6)
    stage = cast.paste(stage)
    if not hidden:
        hx, hy = hand_xy(ps[1], 'right')
        wreath(stage, hx, hy - 4, 6)
        if t >= rev + 0.3:
            sparkle(stage, hx + 9, hy - 10, 2 if frame % 6 < 3 else 1, GOLD)
    return stage


# ================================================================ A ESCONDIDAS (fachada y adentro)


def shot_facade(t, frame):
    img = plaza_bg(t, frame, night=True)
    cast = Cast()
    hip, feet = W_ENTER.at(t)
    inside = t >= A['celebraciones'] + 0.45
    door_open = W_ENTER.t1 - 0.6 <= t < A['celebraciones'] + 0.5
    stage = img
    if door_open:
        d = ImageDraw.Draw(stage)
        rect(d, DOOR, WARM, INK)
    if not inside:
        cast.actor(hip, look=-1, feet=feet, knees=walk_knees(-1), hands={'left': (-1.0, 8.0), 'right': (5.0, 2.0)},
                   expr='happy', blink=blink_at(t), acc='bonnet')
        stage = cast.paste(stage)
        hx, hy = (hip[0] + 5 * -1) * 2, (hip[1] - 12 + 2) * 2      # canasta con acebo en la mano
        d = ImageDraw.Draw(stage)
    if door_open and t >= W_ENTER.t1 - 0.1:
        d = ImageDraw.Draw(stage)
        rect(d, (DOOR[0], DOOR[1], DOOR[0] + 6, DOOR[3]), WOOD, INK)    # hoja de la puerta abierta
    # ventanas encendidas; la cortina se cierra en "a escondidas"
    d = ImageDraw.Draw(stage)
    c = ease(seg(t, T['curtain'], T['curtain'] + 0.4))
    for (x0, y0, x1, y1) in WINDOWS[:2]:
        cw = round(lerp(2, (x1 - x0) // 2, c))
        rect(d, (x0 + 1, y0 + 1, x0 + cw, y1 - 1), '#8a3a34')
        rect(d, (x1 - cw, y0 + 1, x1 - 1, y1 - 1), '#8a3a34')
    if t >= T['curtain'] + 0.4:    # sombritas de la familia contra la cortina (siguen festejando)
        for k, x in enumerate((60, 64)):
            bob = round(abs(math.sin(t * 5 + k)))
            px_circle(stage, x, 88 - bob, 2, fill='#5a2420')
    return stage


def shot_inside(t, frame):
    img = room_bg(t, frame, fire=0.35, curtains=1.0)
    cast = Cast()
    freeze = W_SHADOW.t0 + 0.2 <= t
    ps = []
    for k, (x, acc) in enumerate(((57.0, 'bonnet'), (70.0, 'hat'), (83.0, 'cap'))):
        sing = not freeze
        bob = 0.5 * math.sin(t * 7 + k) if sing else 0.0
        hands = {'left': IDLE_L, 'right': IDLE_R}
        if k == 0:
            hands['right'] = blend_hand(IDLE_R, LIPS, ease(seg(t, T['shh'] - 0.2, T['shh'])))
        look = -1 if (freeze and k > 0) else (1 if k == 0 else -1)
        expr = ('shock' if (frame // 6 + k) % 3 == 0 else 'happy') if sing else ('neutral' if k == 0 else 'shock')
        ps.append(cast.actor((x, HIP_Y - bob), look=look if k else 1, hands=hands, expr=expr,
                             blink=blink_at(t, k), acc=acc))
    stage = img
    # sombra del soldado que pasa afuera, proyectada en la cortina por el farol
    if t >= W_SHADOW.t0 - 0.1:
        hip, feet = W_SHADOW.at(t)
        sh = Cast()
        sh.actor(hip, look=1, feet=feet, knees=walk_knees(1), hands={'left': (1.0, 6.0), 'right': (4.0, 8.0)},
                 acc='morion')
        FACE_BOXES.pop()          # la sombra no tiene cara visible
        lay = sh.layer
        sil = Image.new('RGBA', lay.size, (0, 0, 0, 0))
        alpha = lay.split()[3].point(lambda v: 160 if v else 0)
        col = Image.new('RGBA', lay.size, (40, 14, 12, 255))
        sil.paste(col, (0, 0), alpha)
        # se ve solo dentro de la ventana (la sombra cae sobre la cortina), reducida y arriba
        sil2 = upscale(sil, 2).crop((0, 0, W, H))
        win = Image.new('L', (W, H), 0)
        ImageDraw.Draw(win).rectangle((WIN[0] + 1, WIN[1] + 1, WIN[2] - 1, WIN[3] - 1), fill=255)
        shadow = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        shadow.paste(sil2, (0, WIN[1] - 120))
        a = shadow.split()[3]
        a = Image.composite(a, Image.new('L', (W, H), 0), win)
        shadow.putalpha(a)
        base = stage.convert('RGBA')
        base.alpha_composite(shadow)
        stage = base.convert('RGB')
    stage = cast.paste(stage)
    d = ImageDraw.Draw(stage)
    # mesita con la vela y una ramita de acebo
    rect(d, (100, 178, 170, 182), WOOD, INK)
    for x in (104, 164):
        rect(d, (x, 183, x + 2, FLOOR - 1), WOOD_D)
    rect(d, (127, 168, 130, 177), CREAM, INK)
    fl = (frame // 3) % 2
    d.polygon([(127, 167), (130, 167), (128 + fl, 162)], fill=FIRE2)
    holly_sprig(stage, 146, 176)
    holly_sprig(stage, 118, 176)
    return stage


# ================================================================ PASAN LOS AÑOS (calendario)


def shot_decade(t, frame):
    img = Image.new('RGB', (W, H), '#5a4030')
    bayer_gradient(img, 0, H, hex_rgb('#3e2b22'), hex_rgb('#6a4a36'))
    d = ImageDraw.Draw(img)
    for x in range(0, W, 18):
        d.line((x, 0, x, H), fill='#4e3628')
    rect(d, (0, 196, W - 1, 202), WOOD, INK)            # estante
    # calendario grande colgado de un clavo
    n = sum(1 for f in FLIPS if t >= f + 0.12)
    year = YEARS[n]
    cx0, cy0, cx1, cy1 = 40, 50, 140, 160
    d.line((90, 40, 70, 50), fill='#9a927c')
    d.line((90, 40, 110, 50), fill='#9a927c')
    d.point((90, 40), fill=INK)
    rect(d, (cx0, cy0, cx1, cy1), PAPER, INK)
    rect(d, (cx0, cy0, cx1, cy0 + 14), RED_D, INK)
    for x in range(cx0 + 10, cx1, 16):
        rect(d, (x, cy0 - 3, x + 3, cy0 + 3), '#9aa0ab', INK)
    w, h = text_size(str(year), 4, G)
    draw_label(d, ((cx0 + cx1) // 2 - w // 2, cy0 + 34), str(year), '#2a2f3c', 4, False, G)
    for k in range(4):
        d.line((cx0 + 12, cy0 + 82 + k * 6, cx1 - 12, cy0 + 82 + k * 6), fill='#b9ad8f')
    TEXT_BOXES.append((cx0, cy0, cx1, cy1))
    # hoja que se va volando (hacia arriba y a la derecha)
    for k, f in enumerate(FLIPS):
        u = seg(t, f, f + 0.35)
        if 0 < u < 1:
            x = round(lerp(cx0, cx1 + 30, u))
            y = round(lerp(cy0 + 10, cy0 - 30, u) + 10 * math.sin(u * math.pi))
            wv = round(lerp(cx1 - cx0, 20, u))
            d.polygon([(x, y), (x + wv, y + 4), (x + wv - 6, y + 40 - round(20 * u)), (x - 4, y + 36 - round(20 * u))],
                      fill=PAPER, outline='#9a927c')
    # vela que se consume a medida que pasan los años
    u = n / (len(YEARS) - 1)
    ch = round(lerp(34, 6, u))
    rect(d, (150, 196 - ch, 156, 195), CREAM, INK)
    fl = (frame // 3) % 2
    d.polygon([(151, 195 - ch), (155, 195 - ch), (153 + fl, 189 - ch)], fill=FIRE2)
    for k in range(min(n, 8)):            # cera derretida en el estante
        d.point((147 - k % 3, 195 - k // 3), fill=CREAM)
    holly_sprig(img, 24, 194)
    return img


# ================================================================ 1660: VUELVE EL REY
CARR_STOP = 140.0          # x lógico del centro del carruaje al detenerse


def carriage_x(t):
    u = ease(seg(t, T['carriage0'], T['carriage_stop']) ** 0.85)
    return lerp(W + 70, CARR_STOP, u)


def horse(img, x, y, t, moving):
    """Caballo pixel de perfil (mira a la izquierda), patas alternadas al trote; capa 2x como los actores."""
    lay = Image.new('RGBA', (W // 2, H // 2), (0, 0, 0, 0))
    _horse(lay, x / 2, y / 2, t, moving)
    base = img.convert('RGBA')
    base.alpha_composite(upscale(lay, 2))
    img.paste(base.convert('RGB'))


def _horse(img, x, y, t, moving):
    d = ImageDraw.Draw(img)
    x, y = round(x), round(y)
    rect(d, (x - 12, y - 14, x + 10, y - 4), '#e4ddd0', INK)          # cuerpo
    d.polygon([(x - 12, y - 12), (x - 18, y - 24), (x - 14, y - 26), (x - 8, y - 14)], fill='#e4ddd0', outline=INK)
    rect(d, (x - 24, y - 28, x - 14, y - 22), '#e4ddd0', INK)          # cabeza
    d.point((x - 20, y - 26), fill=INK)
    d.line((x - 15, y - 30, x - 14, y - 27), fill='#e4ddd0')
    d.line((x - 13, y - 24, x - 9, y - 14), fill='#7a6a5a')            # crin
    d.line((x + 10, y - 12, x + 14, y - 4), fill='#7a6a5a')            # cola
    ph = t * 9 if moving else 0.0
    for k, lx in enumerate((x - 10, x - 6, x + 4, x + 8)):
        sw = round(3 * math.sin(ph + k * math.pi / 2)) if moving else 0
        lift = 1 if moving and math.sin(ph + k * math.pi / 2) > 0.3 else 0
        d.line((lx, y - 4, lx + sw, y - lift), fill='#c9c1b4')


def shot_king(t, frame):
    img = plaza_bg(t, frame)
    cx = carriage_x(t)
    moving = t < T['carriage_stop']
    cast = Cast()
    # vecinos a la izquierda: miran al carruaje, se sorprenden y sonríen al ver al rey
    for k, (x, acc) in enumerate(((10.0, 'hat'), (21.0, 'bonnet'))):
        see = t >= T['wave']
        hands = {'left': IDLE_L, 'right': blend_hand(IDLE_R, UP_R, ease(seg(t, T['wave'] + 0.15 * (k + 1), T['wave'] + 0.15 * (k + 1) + 0.3)))}
        cast.actor((x, HIP_Y), look=1, hands=hands, expr='happy' if see else ('shock' if t > A['sesenta'] else 'neutral'),
                   blink=blink_at(t, k), acc=acc)
    # rey dentro del carruaje (solo se ve el torso por la ventana)
    king_hip = (cx / 2 + 1, HIP_Y - 10)
    wave = 0.0
    if t >= T['wave'] - 0.2:
        wave = ease(seg(t, T['wave'] - 0.2, T['wave'] + 0.1))
    wv = math.sin(max(0.0, t - T['wave']) * 10) * 2.0 * wave
    rh = blend_hand(IDLE_R, (-6.0 + wv, -11.0), wave)
    pk = cast.actor(king_hip, look=-1, hands={'right': rh, 'left': IDLE_L}, expr='happy' if wave > 0.3 else 'neutral',
                    blink=blink_at(t, 2.2), acc='king', feet={'left': (king_hip[0] - 2, king_hip[1] + 17.85), 'right': (king_hip[0] + 2, king_hip[1] + 17.85)})
    stage = cast.paste(img)
    d = ImageDraw.Draw(stage)
    # carruaje: caja con ventana abierta (el rey se ve por arriba), ruedas que giran
    bx0, bx1 = round(cx - 22), round(cx + 22)
    rect(d, (bx0, 168, bx1, 192), '#7a2a30', INK)
    rect(d, (bx0 + 2, 170, bx1 - 2, 190), '#8e3540')
    d.line((bx0, 168, bx1, 168), fill=GOLD)
    d.line((bx0 + 4, 180, bx1 - 4, 180), fill=GOLD_D)
    d.polygon([(bx0 - 2, 168), (bx0 + 6, 160), (bx0 + 6, 168)], fill='#7a2a30', outline=INK)
    rect(d, (bx0 + 4, 134, bx0 + 6, 168), '#7a2a30', INK)             # columnas del techo
    rect(d, (bx1 - 6, 134, bx1 - 4, 168), '#7a2a30', INK)
    rect(d, (bx0 + 2, 128, bx1 - 2, 134), '#7a2a30', INK)
    d.polygon([(cx - 6, 128), (cx, 122), (cx + 6, 128)], fill=GOLD, outline=GOLD_D)
    ang = (CARR_STOP - cx) / 9.0
    for wx in (bx0 + 9, bx1 - 9):
        px_circle(stage, wx, 196, 9, outline=INK)
        px_circle(stage, wx, 196, 8, outline=WOOD_D)
        for k in range(4):
            a = ang + k * math.pi / 4
            px_line(stage, round(wx - 7 * math.cos(a)), round(196 - 7 * math.sin(a)),
                    round(wx + 7 * math.cos(a)), round(196 + 7 * math.sin(a)), WOOD_D)
        d.point((wx, 196), fill=GOLD)
    # caballo adelante (a la izquierda) unido con varas
    hxp = bx0 - 22
    d.line((bx0, 184, hxp + 18, 186), fill=WOOD_D)            # vara del carruaje al arnés
    horse(stage, hxp, FLOOR, t, moving)
    hanging_sign(stage, t, T['sign1660'], 132, '1660', 3, '#7a2a30', 22)
    return stage


# ================================================================ VUELVE LA NAVIDAD DEL TODO
HANGER = (46.0, HIP_Y)


def shot_return(t, frame):
    open_u = seg(t, T['shutters'], T['shutters'] + 0.4)
    img = plaza_bg(t, frame, festive=1.0 if t >= T['shutters'] + 0.4 else 0.0, shutters_open=open_u)
    cast = Cast()
    hang = reach(HANGER, 1, WREATH_DOOR)
    g = ease(seg(t, SH['return'][0] + 0.1, T['hang']))
    rh = blend_hand((6.0, 4.0), hang, g)
    if t >= T['hang']:
        rh = blend_hand(hang, UP_R, ease(seg(t, T['hang'] + 0.2, T['hang'] + 0.5)))
    hopping = t >= T['hop']
    ps = []
    for k, (hip, acc, lk) in enumerate(((HANGER, 'hat', 1), ((72.0, HIP_Y), 'bonnet', -1), ((84.0, HIP_Y), 'cap', -1))):
        hop = 2.4 * abs(math.sin((t - T['hop']) * 7 + k)) if hopping else 0.0
        hh = (hip[0], hip[1] - hop)
        ft = {'left': (hip[0] - 2, AFLOOR - hop), 'right': (hip[0] + 2, AFLOOR - hop)}
        if k == 0:
            hands = {'right': rh, 'left': IDLE_L if not hopping else (-6.0, -10.0)}
            look = 1 if t < T['hang'] + 0.3 else -1
        else:
            hands = {'left': IDLE_L, 'right': IDLE_R} if not hopping else {'left': (-6.0, -10.0), 'right': UP_R}
            look = lk
        ps.append(cast.actor(hh, look=look, hands=hands, feet=ft, expr='happy', blink=blink_at(t, k), acc=acc))
    stage = cast.paste(img)
    if t < T['hang']:        # la corona en la mano, camino a la puerta
        hx, hy = hand_xy(ps[0], 'right')
        wreath(stage, hx, hy + 3, 6)
    else:
        wreath(stage, WREATH_DOOR[0], WREATH_DOOR[1], 6)
        if t < T['hang'] + 0.5:
            sparkle(stage, WREATH_DOOR[0] + 8, WREATH_DOOR[1] - 8, 2, GOLD)
    ivy(stage, IVY_PTS)
    rise = ease(seg(t, T['hop'] - 0.2, T['hop'] + 0.3))
    bunting(stage, (0, round(lerp(150, 112, rise))), (98, round(lerp(150, 104, rise))), 6, 0.0)
    bunting(stage, (128, round(lerp(150, 118, rise))), (179, round(lerp(150, 110, rise))), 5, 0.0)
    return stage


# ================================================================ HOY: FESTEJÁ CON GANAS + PREGUNTA
TOASTER = (36.0, HIP_Y)       # el pregonero del principio (x lógico 72), ahora con gorro navideño


def cup(img, hand):
    d = ImageDraw.Draw(img)
    hx, hy = round(hand[0]), round(hand[1])
    d.polygon([(hx - 3, hy - 7), (hx + 3, hy - 7), (hx + 2, hy - 2), (hx - 2, hy - 2)], fill='#d9c27a', outline=GOLD_D)
    d.line((hx - 2, hy - 6, hx + 2, hy - 6), fill=RED)           # vino
    d.line((hx, hy - 2, hx, hy + 1), fill=GOLD_D)
    d.line((hx - 2, hy + 2, hx + 2, hy + 2), fill=GOLD_D)


def toast_stage(t, frame):
    img = plaza_bg(t, frame, festive=1.0, shutters_open=1.0)
    cast = Cast()
    up = ease(seg(t, T['raise_cup'], T['raise_cup'] + 0.3))
    lower = ease(seg(t, T['shh2'] - 0.4, T['shh2'] - 0.1))
    show = ease(seg(t, A['asi2'] - 0.05, A['asi2'] + 0.35))       # "Así que": muestra la copa al espectador
    rh = blend_hand(blend_hand(blend_hand(IDLE_R, (8.0, 4.0), show), UP_R, up), (8.0, 4.0), lower)
    lh = blend_hand(IDLE_L, LIPS, ease(seg(t, T['shh2'] - 0.2, T['shh2'])))
    back = ease(seg(t, END_SPEECH + 1.2, END_SPEECH + 1.6))
    lh = blend_hand(lh, IDLE_L, back)
    look = 1
    if t >= END_SPEECH + 2.0:          # gesto final: mira a los vecinos que festejan y vuelve al espectador
        look = -1 if t < END_SPEECH + 3.6 else 1
    winking = T['wink'] <= t < T['wink'] + 0.45
    sway = 0.06 * math.sin(math.pi * seg(t, A['festejando'] - 0.1, A['festejando'] + 0.6))   # se balancea en "festejando"
    p = cast.actor(TOASTER, look=look, hands={'right': rh, 'left': lh}, expr='happy', blink=blink_at(t), acc='santa',
                   wink=winking, lean=sway)
    for k, (x, acc) in enumerate(((64.0, 'bonnet'), (80.0, 'cap'))):
        c = 0.5 + 0.5 * math.sin(t * 10 + k * 1.3)
        hands = {'left': blend_hand((4.0, 6.0), (6.0, 6.0), c), 'right': blend_hand((6.0, 6.0), (4.0, 6.0), c)}
        cast.actor((x, HIP_Y), look=-1, hands=hands, expr='happy', blink=blink_at(t, k + 1.4), acc=acc)
    stage = cast.paste(img)
    cup(stage, hand_xy(p, 'right'))
    if T['raise_cup'] + 0.3 <= t < T['raise_cup'] + 0.6:
        hx, hy = hand_xy(p, 'right')
        sparkle(stage, hx + 5, hy - 9, 2, GOLD)
    if winking:
        hx, hy = round(p['head'][0] * 2), round(p['head'][1] * 2)
        sparkle(stage, hx + 16, hy - 6, 2, GOLD)
    wreath(stage, WREATH_DOOR[0], WREATH_DOOR[1], 6)
    bunting(stage, (0, 112), (98, 104), 6, 0.0)
    bunting(stage, (128, 118), (179, 110), 5, 0.0)
    q = ease(seg(t, T['qmark'] - 0.1, T['qmark'] + 0.15))
    if q > 0 and t < END_SPEECH:
        d = ImageDraw.Draw(stage)
        sc = 5 if q >= 1 else 4
        w, h = text_size('?', sc, G)
        qx, qy = 130 - w // 2, 40 + round(2 * math.sin(t * 3))
        draw_label(d, (qx, qy), '?', GOLD, sc, True, G)
        TEXT_BOXES.append((qx, qy, qx + w + sc, qy + h + sc))
    return stage


def shot_toast(t, frame):
    return toast_stage(t, frame)


ENDING = EndingPlan(lines=('LAS GANAS DE FESTEJAR', 'NO SE PROHIBEN.'), start_frame=round(END_SPEECH * FPS),
                    fps=Fraction(FPS, 1), frames_per_character=2, canvas=(W, H), font_scale=1,
                    line_y=(44, 57), margin=20)   # recuadro arriba, lejos de las cabezas (desde y=118)
END_BOX = (24, 36, 155, 68)


def shot_ending(t, frame):
    img = toast_stage(t, frame)
    dim = Image.new('RGB', (W, H), '#0b0d16')
    img = Image.blend(img, dim, 0.35 * ease(seg(t, END_SPEECH, END_SPEECH + 0.5)))
    ImageDraw.Draw(img).rectangle(END_BOX, fill=NAVY, outline=GOLD_D)
    TEXT_BOXES.append(END_BOX)
    img = ENDING.draw(img, frame, colors=(CREAM, GOLD))
    return Image.blend(img, Image.new('RGB', (W, H), '#000000'), ease(seg(t, DUR - 0.7, DUR)))


SHOT_FN = {
    'crier': shot_crier, 'parliament': shot_parliament, 'decor': shot_decor, 'choir': shot_choir,
    'soldiers': shot_soldiers, 'kitchen': shot_kitchen, 'people': shot_people, 'facade': shot_facade,
    'inside': shot_inside, 'decade': shot_decade, 'king': shot_king, 'return': shot_return,
    'toast': shot_toast, 'ending': shot_ending,
}

CAP_MEASURE = {}
OVERLAPS = []


def caption_at(t):
    for c in CAPTIONS:
        if c['start'] <= t < c['end']:
            return c
    return None


def _hit(a, b):
    return not (a[2] < b[0] or a[0] > b[2] or a[3] < b[1] or a[1] > b[3])


def render_frame(frame):
    t = frame / FPS
    FACE_BOXES.clear()
    TEXT_BOXES.clear()
    for sid, a, b in SHOTS:
        if a <= t < b or (sid == 'ending' and t >= a):
            img = SHOT_FN[sid](t, frame)
            break
    d = ImageDraw.Draw(img)
    c = caption_at(t)
    if t < END_SPEECH:
        d.rectangle(BAND, fill=NAVY)
        d.line((0, BAND[1], W - 1, BAND[1]), fill='#232b3d')
        TEXT_BOXES.append(BAND)
    if c:
        x, y, w, h = draw_caption(img, c['text'], y=CAP_Y, margin=CAP_MARGIN, color=CREAM, glyphs=G)
        CAP_MEASURE[c['id']] = dict(left=x, top=y, right=x + w, bottom=y + h)
    for fb in FACE_BOXES:            # regla de la fábrica: ningún texto/cartel/globo tapa una cara
        if fb[1] >= H or fb[3] < 0 or fb[2] < 0 or fb[0] >= W:
            continue
        for tb in TEXT_BOXES:
            if _hit(fb, tb):
                OVERLAPS.append((round(t, 3), sid, fb, tb))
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
    if OVERLAPS:
        raise SystemExit(f'Texto sobre una cara en {len(OVERLAPS)} cuadros, p. ej. {OVERLAPS[0]}')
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
        if OVERLAPS:
            print('TEXTO SOBRE CARA:', len(OVERLAPS), OVERLAPS[:5])
            sys.exit(1)
        print('caras despejadas en todos los cuadros')
    elif mode == 'video':
        print(render_video(sys.argv[2]))
    else:
        raise SystemExit(f'Modo desconocido: {mode!r} (still, sheet, check, video)')
