#!/usr/bin/env python3
"""Renderer B7 (pixel theater, 9:16 nativo) — v2 2026-12-26: El regalo de los Reyes (O. Henry, 1905).

Infraestructura copiada de la versión aprobada (runs/2026-12-25/v1-B7, que viene de plantillas/B7): misma
gramática (lienzo 180x320 ampliado 6x con vecino más cercano, 24 fps, actores en capa 90x160 ampliada 2x,
alfabeto B7 + mapa de tildes y '$' del proyecto, banda de subtítulo y=220-242, margen 32). Escenas, textos y
tiempos nuevos. Una sola lista de eventos (EVENTS) alimenta imagen y sonido; los tiempos salen de
audio/words.json (voz Sadachbia).

Sin música (decisión del usuario 2026-12-13): solo voz, efectos de la biblioteca de la skill y el tecleo del
final. Nadie toca ni canta.
Ningún cartel, globo o texto se dibuja sobre una cara (FACE_BOXES/TEXT_BOXES; 'check' y 'video' fallan).
Los planos de detalle son recortes 2x dentro del escenario dibujado (zoom2/zoom_mix recortan siempre dentro
del lienzo): nunca se muestra fuera del decorado. Objetos clave grandes: peinetas 11x10 px lógicos (22x20 en
el primer plano), cadena de eslabones de 3 px con sombra, reloj r=7-13.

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



G['$'] = _pad(['00100', '01111', '10100', '01110', '00101', '11110', '00100'])   # mapa explícito del proyecto

LAST_END = WORDS[-1]['end']
END_SPEECH = round(LAST_END + 0.45, 2)      # empieza el final tipeado
DUR = round(END_SPEECH + 5.4, 2)
NFRAMES = int(DUR * FPS)

A = dict(
    ella=ts('Ella'), vendio1=ts('vendió'), pelo1=ts('pelo'), regalo1=ts('regalo'), regalo1_end=te('regalo'),
    el_=ts('Él'), mismo=ts('mismo'), reloj1=ts('reloj'), reloj1_end=te('reloj'),
    es1=ts('Es'), cuento1=ts('cuento'), henry=ts('Henry'), mil=ts('mil'), novecientos=ts('novecientos'),
    cinco=ts('cinco'), cinco_end=te('cinco'),
    es2=ts('Es', 2), nochebuena=ts('Nochebuena'), della=ts('Della'), apenas=ts('apenas'), dolar=ts('dólar'),
    ochenta=ts('ochenta'), siete=ts('siete'), siete_end=te('siete'),
    su_t=ts('Su', 1, wi('siete')), tesoro=ts('tesoro'), pelo2=ts('pelo', 2), que_ll=ts('que'), llega1=ts('llega'),
    debajo=ts('debajo'), rodillas=ts('rodillas'), rodillas_end=te('rodillas'),
    lo_v=ts('Lo', 1, wi('rodillas')), vende=ts('vende'), veinte=ts('veinte'), dolares=ts('dólares'), dolares_end=te('dólares'),
    con_eso=ts('Con', 1, wi('dólares')), compra=ts('compra'), jim1=ts('Jim'), cadena=ts('cadena'), reloj2=ts('reloj', 2),
    herencia=ts('herencia'), padre=ts('padre'), abuelo=ts('abuelo'), abuelo_end=te('abuelo'),
    jim2=ts('Jim', 2), llega2=ts('llega', 2), la_ve=ts('la', 1, wi('Jim', 2)), corto=ts('corto'), regalo2=ts('regalo', 2),
    unas=ts('unas'), peinetas=ts('peinetas'), pelo4=ts('pelo', 4), pelo4_end=te('pelo', 4),
    vendio2=ts('vendió', 2), reloj3=ts('reloj', 3), comprarlas=ts('comprarlas'), comprarlas_end=te('comprarlas'),
    los1=ts('Los'), regalos=ts('regalos'), no_s=ts('no', 1, wi('regalos')), sirven=ts('sirven'), sirven_end=te('sirven'),
    pero=ts('Pero'), cuento2=ts('cuento', 2), dos2=ts('dos', 2), sabios=ts('sabios'), verdaderos=ts('verdaderos'),
    reyes=ts('Reyes'), magos=ts('Magos'), magos_end=te('Magos'),
    que_q=ts('Qué', 1, wi('Magos')), habrias=ts('habrías'), lugar=ts('lugar'),
)

# ---------------------------------------------------------------- paleta
NAVY = '#141a28'
GOLD, GOLD_D = '#e7b94c', '#b8862e'
RED, RED_D = '#c45a4a', '#8e3b30'
CURT, CURT_D, CURT_L = '#9e2b2e', '#6a1a20', '#c0464a'
GREEN, GREEN_D = '#4f9a5a', '#2f6b45'
WOOD, WOOD_D = '#7a5236', '#553823'
STONE, STONE_D = '#6d6f7a', '#4b4d58'
PAPER, PAPER_D = '#ece4cf', '#b9ad8f'
FIRE1, FIRE2 = '#f0a23c', '#e8d36a'
WARM = '#f0c66a'
HAIR, HAIR_L = '#7a4424', '#b0683a'
TORT, TORT_D, TORT_L = '#b8742e', '#5e3214', '#e0a052'     # carey de las peinetas
BILL, BILL_D = '#7fae7a', '#3f6a44'
SILVER, SILVER_D = '#d8dde6', '#8a92a0'

# ---------------------------------------------------------------- guion de eventos
CURTAIN = 'owlish-home-202/Cloth/Cloth_01.wav'
CLOTH1, CLOTH2 = 'kenney-rpg/cloth1.ogg', 'kenney-rpg/cloth2.ogg'
SNIP = 'kenney-rpg/metalClick.ogg'
COINS, COIN = 'kenney-rpg/handleCoins.ogg', 'kenney-rpg/handleCoins2.ogg'
BOOK_OPEN = 'kenney-rpg/bookOpen.ogg'
FLIP1, FLIP2, PAPER_SFX = 'kenney-rpg/bookFlip1.ogg', 'kenney-rpg/bookFlip2.ogg', 'kenney-rpg/bookFlip3.ogg'
SOFT = 'kenney-impact/impactSoft_medium_000.ogg'
STEP_W = ['kenney-impact/footstep_wood_000.ogg', 'kenney-impact/footstep_wood_001.ogg', 'kenney-impact/footstep_wood_002.ogg']
SNOW_STEP = 'kenney-impact/footstep_snow_000.ogg'
CREAK, DOOR_CLOSE = 'kenney-rpg/creak1.ogg', 'kenney-rpg/doorClose_1.ogg'
SHINE, POP = 'kenney-interface/glass_004.ogg', 'kenney-interface/glass_002.ogg'
CHAIN1, CHAIN2 = 'kenney-impact/impactMetal_light_000.ogg', 'kenney-impact/impactMetal_light_001.ogg'
LATCH = 'kenney-rpg/metalLatch.ogg'
QUEST = 'kenney-interface/question_001.ogg'
TICK = 'kenney-interface/tick_002.ogg'
FIRE = 'antum-fire/fire-1.wav'

SHOTS = [  # id, inicio, fin (cortes en las pausas de la voz)
    ('hook', 0.0, round(A['es1'] - 0.2, 2)),
    ('book', round(A['es1'] - 0.2, 2), round(A['es2'] - 0.2, 2)),
    ('coins', round(A['es2'] - 0.2, 2), round(A['su_t'] - 0.2, 2)),
    ('salon', round(A['su_t'] - 0.2, 2), round(A['con_eso'] - 0.2, 2)),
    ('jewelry', round(A['con_eso'] - 0.2, 2), round(A['jim2'] - 0.2, 2)),
    ('arrival', round(A['jim2'] - 0.2, 2), round(A['vendio2'] - 0.25, 2)),
    ('empty', round(A['vendio2'] - 0.25, 2), round(A['los1'] - 0.2, 2)),
    ('useless', round(A['los1'] - 0.2, 2), round(A['pero'] - 0.2, 2)),
    ('hug', round(A['pero'] - 0.2, 2), round(A['que_q'] - 0.2, 2)),
    ('question', round(A['que_q'] - 0.2, 2), END_SPEECH),
    ('ending', END_SPEECH, DUR),
]
SH = {sid: (a, b) for sid, a, b in SHOTS}

T = dict(
    curtain_open=0.05,
    snip_show=round(A['pelo1'] - 0.1, 3),
    watch_out=round(A['mismo'] - 0.25, 3), watch_up=round(A['reloj1'] - 0.1, 3),
    cover=round(A['cuento1'] + 0.05, 3), sign_henry=round(A['henry'] + 0.15, 3), flip_a=round(A['mil'] + 0.05, 3),
    sign_1905=round(A['cinco'] + 0.05, 3),
    sign_noche=round(A['nochebuena'] + 0.1, 3), sign_money=round(A['ochenta'] + 0.15, 3),
    sigh=round(A['siete_end'] + 0.05, 3),
    sparkle=round(A['tesoro'] + 0.05, 3), admire=round(A['pelo2'] + 0.05, 3), point=round(A['debajo'] - 0.05, 3),
    snip1=round(A['vende'] - 0.02, 3), snip2=round(A['vende'] + 0.24, 3),
    bill=round(A['veinte'] + 0.05, 3), take_bill=round(A['dolares'] + 0.05, 3), touch_hair1=round(A['dolares_end'] + 0.0, 3),
    pay=round(A['compra'] + 0.05, 3), chain_lift=round(A['cadena'] - 0.05, 3), chain_give=round(A['reloj2'] - 0.05, 3),
    bubble=round(A['reloj2'] + 0.05, 3), portrait1=round(A['padre'] - 0.05, 3), portrait2=round(A['abuelo'] - 0.05, 3),
    door_open=round(SH['arrival'][0] + 0.05, 3), freeze=None, touch_hair2=round(A['corto'] + 0.05, 3),
    box_out=round(A['regalo2'] - 0.1, 3), box_open=round(A['peinetas'] - 0.05, 3), zoom_in=round(A['unas'] - 0.05, 3),
    combs_shine=round(A['pelo4'] + 0.05, 3),
    pocket=round(A['vendio2'] + 0.05, 3), chain_show=round(A['reloj3'] - 0.1, 3), shrug1=round(A['comprarlas'] + 0.1, 3),
    point_gifts=round(A['regalos'] - 0.1, 3), shrug2=round(A['no_s'] - 0.05, 3), smile=round(A['sirven_end'] + 0.05, 3),
    step_in=round(A['pero'] - 0.05, 3), hug=round(A['cuento2'] + 0.25, 3),
    crown1=round(A['sabios'] + 0.05, 3), crown2=round(A['verdaderos'] + 0.1, 3), crown3=round(A['reyes'] + 0.05, 3),
    turn_front=round(A['magos_end'] + 0.05, 3),
    curtain_close=round(SH['question'][0] + 0.05, 3), qmark=round(A['lugar'] - 0.05, 3),
)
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


# Caminatas (coordenadas de la capa de actores, x lógico = 2x). Pasos de ~0.35-0.5 s (nada apurado).
W_JIM = Walk(round(T['door_open'] + 0.3, 3), round(T['door_open'] + 1.75, 3), 80.0, 60.0, step=5.0)
T['freeze'] = round(W_JIM.t1 + 0.05, 3)
W_HUG_D = Walk(T['step_in'], round(T['step_in'] + 0.5, 3), 34.0, 38.0, step=4.0)
W_HUG_J = Walk(round(T['step_in'] + 0.1, 3), round(T['step_in'] + 0.6, 3), 58.0, 54.0, step=4.0)
COIN_T = [round(A['della'] + 0.35 + k * 0.55, 3) for k in range(4)]   # Della pone cada moneda en la fila

ROOM_SPAN = (SH['arrival'][0], SH['useless'][1])

EVENTS = [
    dict(id='curtain-open', t=T['curtain_open'], sfx=CURTAIN, gain=-17),
    dict(id='scissors-click', t=round(T['snip_show'] + 0.3, 3), sfx=SNIP, gain=-20),
    dict(id='watch-out', t=T['watch_out'], sfx=CLOTH2, gain=-21),
    dict(id='watch-tick-1', t=round(T['watch_up'] + 0.3, 3), sfx=TICK, gain=-12),
    dict(id='watch-tick-2', t=round(T['watch_up'] + 0.8, 3), sfx=TICK, gain=-13),
    dict(id='book-open', t=T['cover'], sfx=BOOK_OPEN, gain=-12),
    dict(id='sign-henry', t=T['sign_henry'], sfx=SOFT, gain=-14),
    dict(id='page-flip', t=T['flip_a'], sfx=FLIP1, gain=-19),
    dict(id='sign-1905', t=T['sign_1905'], sfx=SOFT, gain=-14),
    dict(id='fire-bed-1', t=SH['coins'][0], sfx=FIRE, gain=-29, dur=round(SH['coins'][1] - SH['coins'][0], 3)),
    dict(id='sign-nochebuena', t=T['sign_noche'], sfx=SOFT, gain=-14),
    *[dict(id=f'coin-{k + 1}', t=tc, sfx=COIN, gain=-19 - (k % 2)) for k, tc in enumerate(COIN_T)],
    dict(id='sign-money', t=T['sign_money'], sfx=SOFT, gain=-14),
    dict(id='sigh', t=T['sigh'], sfx=CLOTH1, gain=-23),
    dict(id='braid-sparkle', t=T['sparkle'], sfx=SHINE, gain=-21),
    dict(id='madame-admire', t=T['admire'], sfx=CLOTH2, gain=-22),
    dict(id='snip-1', t=T['snip1'], sfx=SNIP, gain=-13),
    dict(id='snip-2', t=T['snip2'], sfx=SNIP, gain=-14),
    dict(id='braid-off', t=round(T['snip2'] + 0.1, 3), sfx=CLOTH1, gain=-18),
    dict(id='bill-offer', t=T['bill'], sfx=PAPER_SFX, gain=-16),
    dict(id='bill-take', t=T['take_bill'], sfx=PAPER_SFX, gain=-18),
    dict(id='hair-touch-1', t=T['touch_hair1'], sfx=CLOTH2, gain=-23),
    dict(id='sign-joyeria', t=round(SH['jewelry'][0] + 0.35, 3), sfx=SOFT, gain=-15),
    dict(id='pay', t=T['pay'], sfx=PAPER_SFX, gain=-17),
    dict(id='chain-lift', t=T['chain_lift'], sfx=CHAIN1, gain=-17),
    dict(id='chain-give', t=T['chain_give'], sfx=CHAIN2, gain=-17),
    dict(id='bubble-pop', t=T['bubble'], sfx=POP, gain=-18),
    dict(id='portrait-father', t=T['portrait1'], sfx=POP, gain=-20),
    dict(id='portrait-grandfather', t=T['portrait2'], sfx=POP, gain=-20),
    dict(id='fire-bed-2', t=ROOM_SPAN[0], sfx=FIRE, gain=-30, dur=round(ROOM_SPAN[1] - ROOM_SPAN[0], 3)),
    dict(id='door-creak', t=T['door_open'], sfx=CREAK, gain=-15),
    dict(id='threshold-snow', t=round(W_JIM.t0 + 0.05, 3), sfx=SNOW_STEP, gain=-22),
    *walk_steps(W_JIM, 'jim', -19, STEP_W),
    dict(id='door-close', t=round(W_JIM.t1 + 0.1, 3), sfx=DOOR_CLOSE, gain=-19),
    dict(id='hair-touch-2', t=T['touch_hair2'], sfx=CLOTH2, gain=-22),
    dict(id='box-out', t=T['box_out'], sfx=CLOTH1, gain=-19),
    dict(id='box-open', t=T['box_open'], sfx=LATCH, gain=-14),
    dict(id='combs-shine', t=T['combs_shine'], sfx=SHINE, gain=-20),
    dict(id='pocket-out', t=T['pocket'], sfx=CLOTH1, gain=-19),
    dict(id='chain-show', t=T['chain_show'], sfx=CHAIN1, gain=-19),
    dict(id='point-gifts', t=T['point_gifts'], sfx=CLOTH2, gain=-23),
    dict(id='shrug', t=T['shrug2'], sfx=CLOTH1, gain=-20),
    *walk_steps(W_HUG_D, 'della-in', -23, STEP_W),
    *walk_steps(W_HUG_J, 'jim-in', -23, STEP_W[1:]),
    dict(id='hug', t=T['hug'], sfx=CLOTH1, gain=-18),
    dict(id='crown-1', t=T['crown1'], sfx=SHINE, gain=-20),
    dict(id='crown-2', t=T['crown2'], sfx=SHINE, gain=-19),
    dict(id='crown-3', t=T['crown3'], sfx=SHINE, gain=-18),
    dict(id='curtain-close', t=T['curtain_close'], sfx=CURTAIN, gain=-17),
    dict(id='question-pop', t=T['qmark'], sfx=QUEST, gain=-13),
]
EVENTS.sort(key=lambda e: e['t'])
EV = {e['id']: e['t'] for e in EVENTS}

# ---------------------------------------------------------------- subtítulos (grupos semánticos cortos)
CAPTION_GROUPS = [
    'Ella vendió su pelo', 'para hacerle', 'un regalo.', 'Él hizo lo mismo', 'con su reloj.',
    'Es un cuento', 'de O. Henry,', 'de mil novecientos', 'cinco.',
    'Es Nochebuena.', 'Della tiene apenas', 'un dólar con', 'ochenta y siete.',
    'Su tesoro', 'es su pelo,', 'que le llega debajo', 'de las rodillas.',
    'Lo vende', 'por veinte dólares.',
    'Con eso le compra', 'a Jim una cadena', 'para su reloj,', 'herencia de su', 'padre y su abuelo.',
    'Jim llega,', 'la ve con', 'el pelo corto', 'y le da su regalo:', 'unas peinetas', 'para ese pelo.',
    'Vendió el reloj', 'para comprarlas.',
    'Los dos regalos', 'no sirven.',
    'Pero el cuento dice', 'que esos dos son', 'los más sabios:', 'los verdaderos', 'Reyes Magos.',
    '¿Qué habrías hecho', 'en su lugar?',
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



def hanging_sign2(img, t, t_land, cx, txt, scale=3, bg=WOOD_D, y_end=26, rope_top=0, t_up=None):
    """Cartel que baja colgado de dos sogas, rebota y queda arriba (lejos de las caras)."""
    s0 = t_land - 0.35
    if t < s0:
        return
    d = ImageDraw.Draw(img)
    y = round(lerp(-30 + rope_top, y_end, ease(seg(t, s0, t_land))))
    if t > t_land:
        y = y_end - round(3 * math.sin(min(1, (t - t_land) / 0.25) * math.pi))
    if t_up is not None and t >= t_up:      # sube y sale de cuadro (deja lugar al globo)
        y = round(lerp(y_end, -40, ease(seg(t, t_up, t_up + 0.35))))
        if y <= -38:
            return
    w, _ = text_size(txt, scale, G)
    for x in (cx - w // 2 + 2, cx + w // 2 - 2):
        d.line((x, rope_top, x, y - 4), fill='#9aa0ab')
    box_label(d, cx, y, txt, scale, CREAM, bg, INK)


# ---------------------------------------------------------------- actores (capa 2x)


def braid(layer, top, tip, ctrl, n=None):
    """Trenza de 2 px (capa 2x = 4 px lógicos): tramos alternados oscuro/claro, moño teal y punta."""
    d = ImageDraw.Draw(layer)
    L = math.hypot(tip[0] - top[0], tip[1] - top[1])
    n = n or max(6, int(L))
    pts = []
    for k in range(n + 1):
        u = k / n
        x = (1 - u) ** 2 * top[0] + 2 * (1 - u) * u * ctrl[0] + u * u * tip[0]
        y = (1 - u) ** 2 * top[1] + 2 * (1 - u) * u * ctrl[1] + u * u * tip[1]
        pts.append((x, y))
    for k, (x, y) in enumerate(pts[:-2]):
        col = HAIR if (k // 2) % 2 == 0 else HAIR_L
        d.rectangle((round(x) - 1, round(y), round(x), round(y)), fill=col)
    x, y = pts[-2]
    d.point((round(x) - 1, round(y)), fill=TEAL)
    d.point((round(x), round(y)), fill=TEAL)
    x, y = pts[-1]
    d.line((round(x) - 1, round(y), round(x), round(y) + 1), fill=HAIR)
    return pts


def hair_cap(d, hx, hy, look):
    d.polygon([(hx - 5, hy - 1), (hx - 5, hy - 4), (hx - 3, hy - 6), (hx + 3, hy - 6), (hx + 5, hy - 4), (hx + 5, hy - 1),
               (hx + 4, hy - 3), (hx - 4, hy - 3)], fill=HAIR)
    d.line((hx - 2 * look, hy - 5, hx + 2 * look, hy - 4), fill=HAIR_L)


class Cast:
    def __init__(self):
        self.k = 2
        self.layer = Image.new('RGBA', (W // 2, H // 2), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.layer)

    def actor(self, hip, look=1, hands=None, feet=None, lean=0.0, expr='neutral', blink=False,
              acc='jim', knees=None, braid_sway=0.0, snow=0.0, watch_chain=True, pocket_out=False, behind=None):
        if feet is None:
            feet = {'left': (hip[0] - 2, AFLOOR), 'right': (hip[0] + 2, AFLOOR)}
        p = make_pose(hip, mode='idle', look=look, lean=lean, feet=feet, hand_offsets=hands, knee_bends=knees)
        d = self.d
        hx, hy = round(p['head'][0]), round(p['head'][1])
        sx, sy = round(p['shoulder'][0]), round(p['shoulder'][1])
        px, py = round(p['hip'][0]), round(p['hip'][1])
        if acc == 'della_long':   # trenza larga por la espalda, hasta debajo de las rodillas
            top = (hx - 3 * look, hy + 2)
            tip = (px - 2 * look + braid_sway, py + 13)
            p['braid'] = braid(self.layer, top, tip, (hx - 5 * look + braid_sway * 0.3, py - 4))
        if behind:
            behind(self.layer, p)
        draw_actor(self.layer, p, look=look, expression=expr, blink=blink)
        for side in ('left', 'right'):   # punta del pie hacia donde mira (perfil legible)
            fx, fy = round(p[side + '_foot'][0]), round(p[side + '_foot'][1])
            d.point((fx + 3 * look, fy), fill=WHITE if side == 'left' else '#c7cbd1')
        if acc in ('della_long', 'della_short'):    # Della: pelo castaño + pollerita lila
            hair_cap(d, hx, hy, look)
            if acc == 'della_short':
                d.point((hx - 5, hy), fill=HAIR)
                d.point((hx + 5, hy), fill=HAIR)
            d.polygon([(px - 1, py - 3), (px + 1, py - 3), (px + 3, py + 2), (px - 3, py + 2)], fill='#7a5a9a', outline='#4e3a66')
        elif acc == 'jim':        # Jim: bombín + chaleco (con la cadena del reloj mientras lo tiene)
            d.polygon([(hx - 4, hy - 4), (hx - 3, hy - 8), (hx + 3, hy - 8), (hx + 4, hy - 4)], fill='#2b2a33')
            d.line((hx - 6, hy - 4, hx + 6, hy - 4), fill='#2b2a33')
            d.line((hx - 4, hy - 5, hx + 4, hy - 5), fill='#5a4a3a')
            if snow > 0:
                for dx in (-3, -1, 1, 3):
                    d.point((hx + dx, hy - 9), fill=WHITE)
                d.point((hx - 5, hy - 5), fill=WHITE)
                d.point((hx + 5, hy - 5), fill=WHITE)
            d.polygon([(sx - 2, sy + 1), (sx + 2, sy + 1), (px + 2, py - 2), (px - 2, py - 2)], fill='#3e4f6e')
            d.line((sx, sy, px, py), fill=WHITE)
            pkx, pky = px + 2 * look, py - 4
            if watch_chain:
                d.line((px, sy + 5, pkx, pky), fill=GOLD)
            if pocket_out:
                d.rectangle((pkx - 1, pky, pkx + 1, pky + 2), fill=PAPER)
                d.point((pkx, pky + 3), fill=PAPER_D)
            p['pocket'] = (pkx, pky)
        elif acc == 'madame':     # peluquera: rodete gris + delantal blanco
            d.ellipse((hx - 3 * look - 2, hy - 8, hx - 3 * look + 2, hy - 4), fill='#b8b8c4', outline='#6a6a78')
            ax, ay = round(lerp(sx, px, 0.55)), round(lerp(sy, py, 0.55))
            d.rectangle((ax - 2, ay, ax + 2, ay + 6), fill=PAPER, outline='#9a927c')
        elif acc == 'jeweler':    # joyero: monóculo dorado + moñito negro
            ex = hx + 2
            d.ellipse((ex - 2, hy - 2, ex + 2, hy + 2), outline=GOLD)
            d.line((ex + 2, hy + 1, ex + 3, hy + 5), fill=GOLD_D)
            d.polygon([(sx - 3, sy - 1), (sx, sy), (sx - 3, sy + 1)], fill='#16161c')
            d.polygon([(sx + 3, sy - 1), (sx, sy), (sx + 3, sy + 1)], fill='#16161c')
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
UP_R = (6.0, -10.0)
CHEEK = (3.5, -5.0)
BEHIND = (-6.0, 10.0)

# ---------------------------------------------------------------- accesorios grandes (coordenadas lógicas)


def scissors(img, hand, look, open_u):
    """Tijeras plateadas: dos hojas de 8 px que se abren/cierran + dos anillos."""
    d = ImageDraw.Draw(img)
    hx, hy = round(hand[0]), round(hand[1])
    a = 0.12 + 0.45 * open_u
    for s in (-1, 1):
        ex = hx + round(9 * look * math.cos(a)) - 0
        ey = hy - 2 + round(s * 9 * math.sin(a)) - 4
        px_line(img, hx, hy - 2, ex, ey, SILVER)
        px_line(img, hx, hy - 1, ex, ey + 1, SILVER_D)
    for s in (-1, 1):
        px_circle(img, hx - 3 * look, hy + 1 + 2 * s, 2, outline=SILVER)
    d.point((hx, hy - 2), fill=INK)


def pocket_watch(img, cx, cy, r=6, ang=0.0):
    """Reloj de bolsillo dorado: caja, esfera blanca, agujas, corona y argolla."""
    cx, cy = round(cx), round(cy)
    d = ImageDraw.Draw(img)
    px_circle(img, cx, cy - r - 2, 2, outline=GOLD_D)          # argolla
    d.rectangle((cx - 1, cy - r - 1, cx + 1, cy - r), fill=GOLD)  # corona
    px_circle(img, cx, cy, r, fill=GOLD, outline=INK)
    px_circle(img, cx, cy, r - 2, fill='#f6f0dc', outline=GOLD_D)
    for k in range(4):
        a = k * math.pi / 2
        d.point((round(cx + (r - 3) * math.cos(a)), round(cy + (r - 3) * math.sin(a))), fill=INK)
    px_line(img, cx, cy, cx, cy - (r - 3), INK)
    px_line(img, cx, cy, round(cx + (r - 4) * math.cos(ang)), round(cy + (r - 4) * math.sin(ang)), INK)
    if r >= 8:
        d.line((cx - r + 3, cy - r + 4, cx - r + 5, cy - r + 3), fill=WHITE)


def chain_links(img, pts):
    """Cadena dorada de eslabones de 3 px (aro / barra alternados) con sombra oscura: legible en el celular."""
    d = ImageDraw.Draw(img)
    for k, (x, y) in enumerate(pts):
        x, y = round(x), round(y)
        d.point((x + 2, y + 1), fill=INK)
        if k % 2 == 0:
            d.rectangle((x - 1, y - 1, x + 1, y + 1), outline=GOLD)
            d.point((x + 1, y + 1), fill=GOLD_D)
        else:
            d.rectangle((x, y - 1, x, y + 1), fill=GOLD_D)
            d.point((x, y), fill=GOLD)


def chain_hang(img, top, n=10, sway=0.0, clasp=True, fob=True):
    """Cadena que cuelga de una mano: eslabones hacia abajo, barra T arriba y mosquetón vacío abajo."""
    pts = [(top[0] + sway * (k / n) ** 2 * 3, top[1] + 2 + k * 2.4) for k in range(n)]
    d = ImageDraw.Draw(img)
    if fob:
        x, y = round(top[0]), round(top[1])
        d.rectangle((x - 4, y, x + 4, y + 1), fill=GOLD, outline=GOLD_D)
    chain_links(img, pts)
    if clasp:   # mosquetón abierto: acá iría el reloj
        x, y = round(pts[-1][0]), round(pts[-1][1]) + 3
        px_circle(img, x, y, 2, outline=GOLD)
        d.point((x + 2, y - 1), fill=NAVY)
        d.point((x + 2, y), fill=NAVY)
    return pts


def chain_between(img, a, b, sag=6, n=None):
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    n = n or max(4, round(L / 2.4))
    pts = [(lerp(a[0], b[0], k / n), lerp(a[1], b[1], k / n) + sag * math.sin(math.pi * k / n)) for k in range(n + 1)]
    chain_links(img, pts)


def coin(img, x, y, silver=False):
    r = 4 if silver else 3
    px_circle(img, round(x), round(y), r, fill=SILVER if silver else GOLD, outline=INK)
    d = ImageDraw.Draw(img)
    d.point((round(x) - 1, round(y) - 1), fill=WHITE)
    if silver:
        d.line((round(x) - 1, round(y) + 1, round(x) + 1, round(y) + 1), fill=SILVER_D)


def bill(img, cx, cy):
    """Billete verde con un 20 grande (legible a tamaño celular)."""
    d = ImageDraw.Draw(img)
    x0, y0 = round(cx) - 9, round(cy) - 6
    d.rectangle((x0, y0, x0 + 18, y0 + 11), fill=BILL, outline=BILL_D)
    d.rectangle((x0 + 1, y0 + 1, x0 + 17, y0 + 10), outline='#a8d0a0')
    draw_label(d, (x0 + 4, y0 + 2), '20', '#1d3a22', 1, False, G)


def comb(img, x, y):
    """Peineta de carey: lomo arqueado de 11 px con manchas y 6 dientes largos separados (11x10 px)."""
    d = ImageDraw.Draw(img)
    x, y = round(x), round(y)
    d.polygon([(x - 5, y), (x - 5, y - 2), (x - 3, y - 4), (x + 3, y - 4), (x + 5, y - 2), (x + 5, y)], fill=TORT, outline=TORT_D)
    d.point((x - 2, y - 2), fill=TORT_D)
    d.point((x + 2, y - 3), fill=TORT_D)
    d.point((x, y - 3), fill=TORT_L)
    d.point((x + 3, y - 1), fill=TORT_L)
    for k in range(6):
        tx = x - 5 + 2 * k
        d.line((tx, y + 1, tx, y + 6), fill=TORT_L)
        d.point((tx, y + 6), fill=TORT)


def gift_box(img, cx, cy, open_u):
    """Cajita roja con moño dorado; al abrirse muestra las dos peinetas."""
    d = ImageDraw.Draw(img)
    cx, cy = round(cx), round(cy)
    if open_u > 0:
        rise = round(4 * ease(open_u))
        d.polygon([(cx - 12, cy - 3), (cx + 12, cy - 3 - rise - 6), (cx + 12, cy - 3 - rise - 9), (cx - 12, cy - 6)],
                  fill='#c0464a', outline=INK)                                          # tapa abierta hacia atrás (detrás de las peinetas)
        rect(d, (cx - 12, cy - 3, cx + 12, cy + 6), '#5a1a22', INK)        # fondo de la caja (terciopelo)
        up = round(8 * ease(open_u))          # las peinetas asoman enteras (dientes por encima del frente)
        comb(img, cx - 6, cy - 3 - up)
        comb(img, cx + 6, cy - 3 - up)
        rect(d, (cx - 12, cy + 2, cx + 12, cy + 7), '#a8323a', INK)        # frente de la caja
    else:
        rect(d, (cx - 12, cy - 4, cx + 12, cy + 7), '#a8323a', INK)
        d.line((cx, cy - 4, cx, cy + 7), fill=GOLD)
        d.line((cx - 12, cy + 1, cx + 12, cy + 1), fill=GOLD)
        d.polygon([(cx, cy - 4), (cx - 4, cy - 8), (cx - 4, cy - 4)], fill=GOLD)
        d.polygon([(cx, cy - 4), (cx + 4, cy - 8), (cx + 4, cy - 4)], fill=GOLD)


def crown(img, cx, cy, lit, glow=0.0):
    d = ImageDraw.Draw(img)
    cx, cy = round(cx), round(cy)
    pts = [(cx - 9, cy + 6), (cx - 9, cy - 4), (cx - 5, cy + 1), (cx, cy - 7), (cx + 5, cy + 1), (cx + 9, cy - 4), (cx + 9, cy + 6)]
    if lit <= 0:
        d.polygon(pts, fill='#2a2a3a', outline='#4a4a5c')
        return
    if glow > 0:
        r = 13 + round(2 * glow)
        px_circle(img, cx, cy, r, outline='#6a5a30')
    d.polygon(pts, fill=GOLD, outline=GOLD_D)
    d.line((cx - 9, cy + 4, cx + 9, cy + 4), fill=GOLD_D)
    for k, x in enumerate((cx - 5, cx, cx + 5)):
        d.point((x, cy + 4), fill=(RED, TEAL, RED)[k])
    for x, y in ((cx - 9, cy - 5), (cx, cy - 8), (cx + 9, cy - 5)):
        d.point((x, y), fill=WHITE)


# ================================================================ EL TEATRO (marco del cuento)


def theater_bg(t, left_edge=10, right_edge=170, spot=0.0):
    key = 'theater'
    if key not in _cache:
        img = Image.new('RGB', (W, H), '#1a1830')
        bayer_gradient(img, 0, FLOOR, hex_rgb('#16142a'), hex_rgb('#3a3060'))
        d = ImageDraw.Draw(img)
        # telón de fondo pintado: luna y techitos nevados del barrio
        px_circle(img, 132, 56, 9, fill='#e9e2c4')
        px_circle(img, 136, 54, 8, fill='#2a2648')
        for k, (x0, x1, top) in enumerate(((10, 46, 150), (42, 80, 138), (76, 112, 146), (108, 150, 134), (146, 176, 148))):
            rect(d, (x0, top, x1, FLOOR), ('#2a2a48', '#262640', '#2e2c4c')[k % 3])
            d.polygon([(x0 - 3, top), ((x0 + x1) // 2, top - 12), (x1 + 3, top)], fill='#22203a')
            d.line((x0 - 3, top, (x0 + x1) // 2, top - 12), fill='#cfd6e6')
            d.line(((x0 + x1) // 2, top - 12, x1 + 3, top), fill='#cfd6e6')
            for wx in range(x0 + 6, x1 - 4, 12):
                rect(d, (wx, top + 10, wx + 4, top + 16), '#c9a85a' if (wx + k) % 3 else '#3a3a5a')
        for k in range(26):
            d.point(((k * 47) % 170 + 5, (k * 29) % 90 + 28), fill='#b9c2e0' if k % 3 else '#ffffff')
        # tablas del escenario
        rect(d, (0, FLOOR, W - 1, 218), '#6a4630')
        d.line((0, FLOOR, W - 1, FLOOR), fill='#a07050')
        for y in (210, 214):
            d.line((0, y, W - 1, y), fill='#553823')
        for x in range(8, W, 22):
            d.line((x, FLOOR + 1, x, 209), fill='#553823')
        rect(d, (0, 218, W - 1, 219), '#2a1a12')
        # platea: el público (siluetas) debajo de la banda de subtítulos
        rect(d, (0, 243, W - 1, H - 1), '#0b0d16')
        for row, y in enumerate((266, 288, 310)):
            for k in range(9):
                x = 8 + k * 20 + (10 if row % 2 else 0)
                px_circle(img, x, y, 7, fill='#191c2a')
                rect(d, (x - 9, y + 5, x + 9, y + 12), '#191c2a')
        # proscenio dorado y bambalina
        rect(d, (0, 0, 5, FLOOR), GOLD_D, INK)
        rect(d, (174, 0, 179, FLOOR), GOLD_D, INK)
        _cache[key] = img
    img = _cache[key].copy()
    d = ImageDraw.Draw(img)
    if spot > 0:   # luz dorada sobre la pareja
        mask = Image.new('L', (W, H), 0)
        ImageDraw.Draw(mask).polygon([(78, 22), (102, 22), (134, FLOOR + 4), (46, FLOOR + 4)], fill=round(70 * spot))
        img.paste(Image.new('RGB', (W, H), '#f0d27a'), (0, 0), mask)
    for x in range(14, 170, 26):     # candilejas
        lit = WARM if (int(t * 3) + x) % 5 else FIRE2
        rect(d, (x, 216, x + 3, 218), lit)
    curtains(img, left_edge, right_edge)
    # bambalina
    rect(d, (0, 0, W - 1, 20), CURT, INK)
    for x in range(0, W, 12):
        d.chord((x, 14, x + 12, 26), 0, 180, fill=CURT)
        d.arc((x, 14, x + 12, 26), 0, 180, fill=CURT_D)
    d.line((0, 20, W - 1, 20), fill=GOLD)
    for x in range(3, W, 6):
        d.point((x, 21), fill=GOLD_D)
    return img


def curtains(img, xl, xr):
    """Telón rojo con pliegues: izquierdo hasta xl, derecho desde xr."""
    d = ImageDraw.Draw(img)
    xl, xr = round(xl), round(xr)
    for (a, b, side) in ((6, xl, -1), (xr, 173, 1)):
        if b <= a:
            continue
        rect(d, (a, 18, b, FLOOR + 2), CURT)
        width = b - a
        for x in range(a + 2, b, 5):
            d.line((x, 18, x, FLOOR + 2), fill=CURT_D)
            d.line((x + 2, 18, x + 2, FLOOR + 2), fill=CURT_L)
        edge = b if side == -1 else a
        d.line((edge, 18, edge, FLOOR + 2), fill=INK)
        if width > 6:      # cordón dorado que recoge el telón
            ty = 120
            d.line((a + 1, ty, b - 1, ty + 2), fill=GOLD)


def curtain_edges(u):
    """u=0 cerrado (se tocan en el centro), u=1 abierto (recogido a los costados)."""
    e = ease(u)
    return lerp(90, 16, e), lerp(90, 164, e)


DELLA_HOOK = (27.0, HIP_Y)
JIM_HOOK = (63.0, HIP_Y)


def shot_hook(t, frame):
    xl, xr = curtain_edges(seg(t, T['curtain_open'], T['curtain_open'] + 1.0))
    img = theater_bg(t, 6, 173)   # el telón se dibuja arriba de los actores (abajo)
    cast = Cast()
    # Della: tijeras junto a la trenza (en "pelo"); ofrece la otra mano hacia Jim en "regalo"
    snip_hand = blend_hand(IDLE_L, (-5.0, -6.0), ease(seg(t, T['snip_show'] - 0.45, T['snip_show'])))
    offer = ease(seg(t, A['regalo1'] - 0.2, A['regalo1'] + 0.2))
    rh = blend_hand(IDLE_R, (9.0, 2.0), offer)
    pd = cast.actor(DELLA_HOOK, look=1, hands={'left': snip_hand, 'right': rh}, acc='della_long',
                    expr='happy' if t >= A['regalo1'] else 'neutral', blink=blink_at(t),
                    braid_sway=0.6 * math.sin(t * 2.0))
    # Jim: saca el reloj del bolsillo del chaleco en "mismo" y lo levanta en "reloj"
    to_pocket = ease(seg(t, T['watch_out'] - 0.25, T['watch_out']))
    lift = ease(seg(t, T['watch_up'] - 0.35, T['watch_up']))
    pocket_off = (2.5, 8.2)
    jr = blend_hand(blend_hand(IDLE_R, pocket_off, to_pocket), (7.0, -7.0), lift)
    pj = cast.actor(JIM_HOOK, look=-1, hands={'right': jr, 'left': IDLE_L}, acc='jim',
                    expr='happy' if t >= T['watch_up'] + 0.2 else 'neutral', blink=blink_at(t, 1.4))
    stage = cast.paste(img)
    # tijeras en la mano izquierda de Della: se abren y cierran una vez en "pelo"
    sn = seg(t, T['snip_show'], T['snip_show'] + 0.5)
    scissors(stage, hand_xy(pd, 'left'), -1, 1.0 - abs(math.sin(math.pi * sn)) if t >= T['snip_show'] else 0.8)
    # reloj de Jim con la cadena hasta el bolsillo
    if t >= T['watch_out']:
        hx, hy = hand_xy(pj, 'right')
        sw = 2.0 * math.sin((t - T['watch_up']) * 5) * math.exp(-max(0.0, t - T['watch_up']) * 0.8) if t > T['watch_up'] else 0.0
        wx, wy = hx + sw, hy + 9
        pk = (pj['pocket'][0] * 2, pj['pocket'][1] * 2)
        chain_between(stage, pk, (hx, hy), sag=6 + 4 * lift)
        pocket_watch(stage, wx, wy + 1, 8, ang=t * 2)
        ImageDraw.Draw(stage).line((round(hx), round(hy), round(wx), round(wy) - 9), fill=GOLD)
    curtains(stage, xl, xr)
    return stage


# ================================================================ UN CUENTO DE O. HENRY, 1905
DELLA_BOOK = (62.0, HIP_Y)       # a la derecha del atril, mira a la izquierda
JIM_BOOK = (28.0, HIP_Y)
SPINE = (90, 158)


def cover_edge(u):
    return (SPINE[0] + 20 * math.cos(math.pi * u), SPINE[1] - 10 * math.sin(math.pi * u))


def book(img, u, flip):
    d = ImageDraw.Draw(img)
    # atril
    rect(d, (87, 166, 93, FLOOR), WOOD_D, INK)
    rect(d, (78, FLOOR - 3, 102, FLOOR), WOOD_D, INK)
    d.polygon([(66, 166), (114, 166), (112, 160), (68, 160)], fill=WOOD, outline=INK)
    # páginas
    if u > 0:
        rect(d, (SPINE[0], 152, 111, 160), PAPER, INK)
        for y in (154, 156, 158):
            d.line((93, y, 108, y), fill=PAPER_D)
    if u > 0.5:
        rect(d, (69, 152, SPINE[0], 160), PAPER, INK)
        for y in (154, 156, 158):
            d.line((72, y, 87, y), fill=PAPER_D)
    if flip > 0 and flip < 1:   # hoja que pasa
        ex = SPINE[0] + 20 * math.cos(math.pi * flip)
        ey = SPINE[1] - 6 - 8 * math.sin(math.pi * flip)
        d.polygon([(SPINE[0], 152), (round(ex), round(ey) - 6), (round(ex), round(ey) + 2), (SPINE[0], 160)], fill='#f6f0dc', outline=PAPER_D)
    # tapa (gira sobre el lomo)
    ex, ey = cover_edge(u)
    d.polygon([(SPINE[0], 151), (round(ex), round(ey) - 7), (round(ex), round(ey) + 1), (SPINE[0], 160)], fill='#6a2a30', outline=INK)
    if u < 0.4:
        d.line((SPINE[0] + 4, 155, round(ex) - 4, round(ey) - 3), fill=GOLD)


def shot_book(t, frame):
    img = theater_bg(t, 16, 164)
    cast = Cast()
    u = ease(seg(t, T['cover'] - 0.15, T['cover'] + 0.45))
    lift_u = min(u, 0.3)
    grab = reach(DELLA_BOOK, -1, cover_edge(lift_u))
    pre = ease(seg(t, SH['book'][0] + 0.1, T['cover'] - 0.15))
    if u <= 0.3:
        rh = blend_hand(IDLE_R, grab, pre)
    else:
        rh = blend_hand(reach(DELLA_BOOK, -1, cover_edge(0.3)), (5.0, 6.0), ease(seg(t, T['cover'] + 0.1, T['cover'] + 0.4)))
    cast.actor(DELLA_BOOK, look=-1, hands={'right': rh, 'left': IDLE_L}, acc='della_long',
               expr='happy' if t >= T['sign_henry'] else 'neutral', blink=blink_at(t), braid_sway=0.5 * math.sin(t * 2))
    nod = 0.07 * math.sin(math.pi * seg(t, T['sign_1905'], T['sign_1905'] + 0.5))
    cast.actor(JIM_BOOK, look=1, hands={'left': IDLE_L, 'right': blend_hand(IDLE_R, CHEEK, ease(seg(t, A['henry'], A['henry'] + 0.3)))},
               acc='jim', lean=nod, expr='happy' if t >= T['sign_1905'] else 'neutral', blink=blink_at(t, 1.2))
    stage = cast.paste(img)
    book(stage, u, seg(t, T['flip_a'], T['flip_a'] + 0.35))
    hanging_sign2(stage, t, T['sign_1905'], 90, '1905', 3, WOOD_D, 66, rope_top=58)   # baja desde detrás del primero
    hanging_sign2(stage, t, T['sign_henry'], 90, 'O. HENRY', 3, '#3a2a4a', 30, rope_top=21)
    return stage


# ================================================================ EL DEPARTAMENTO (Nochebuena)
WIN = (118, 44, 166, 100)
DOOR = (142, 118, 170, FLOOR - 1)


def room_bg(t, frame, door_u=0.0):
    if 'room' not in _cache:
        img = Image.new('RGB', (W, H), '#3e4c50')
        bayer_gradient(img, 0, FLOOR, hex_rgb('#2c383c'), hex_rgb('#4e5e60'))
        d = ImageDraw.Draw(img)
        for x in range(4, W, 14):           # empapelado gastado
            for y in range(30, 180, 16):
                d.point((x + (y // 16) % 2 * 7, y), fill='#5a6a6a')
        rect(d, (0, 196, W - 1, FLOOR), '#2a2420')        # zócalo
        rect(d, (0, FLOOR, W - 1, H - 1), '#5a3e2a')
        d.line((0, FLOOR, W - 1, FLOOR), fill='#8a6446')
        for y in range(FLOOR + 7, H, 9):
            d.line((0, y, W - 1, y), fill='#47301f')
        # estufita de hierro con caño
        rect(d, (17, 0, 21, 150), '#2a2a30', INK)
        rect(d, (6, 150, 34, FLOOR - 1), '#2a2a30', INK)
        rect(d, (4, 148, 36, 152), '#3a3a42', INK)
        rect(d, (12, 166, 28, 182), '#140c0a', INK)
        # ventana: marco
        rect(d, (WIN[0] - 3, WIN[1] - 3, WIN[2] + 3, WIN[3] + 3), WOOD, INK)
        rect(d, (WIN[0] - 5, WIN[3] + 3, WIN[2] + 5, WIN[3] + 6), WOOD_D, INK)
        # cuadrito en la pared
        rect(d, (52, 60, 76, 80), GOLD_D, INK)
        rect(d, (54, 62, 74, 78), '#6a7e8a')
        d.polygon([(55, 78), (62, 68), (68, 74), (73, 66), (73, 78)], fill='#3a5a4a')
        _cache['room'] = img
    img = _cache['room'].copy()
    d = ImageDraw.Draw(img)
    # fuego que titila en la estufa
    for k in range(3):
        fh = round(5 + 3 * math.sin(t * 9 + k * 1.9))
        fx = 15 + k * 5
        d.polygon([(fx - 2, 181), (fx + 2, 181), (fx + (k % 2), 181 - fh)], fill=FIRE1)
        d.point((fx, 180 - fh // 2), fill=FIRE2)
    # ventana: noche con nieve y una velita en el alféizar
    rect(d, WIN, '#141c34')
    snowfall(img, t, (WIN[0] + 1, WIN[1] + 1, WIN[2], WIN[3]), n=14, seed=7)
    d.line(((WIN[0] + WIN[2]) // 2, WIN[1], (WIN[0] + WIN[2]) // 2, WIN[3]), fill=WOOD)
    d.line((WIN[0], (WIN[1] + WIN[3]) // 2, WIN[2], (WIN[1] + WIN[3]) // 2), fill=WOOD)
    rect(d, (139, WIN[3] - 2, 141, WIN[3] + 2), CREAM)
    d.polygon([(139, WIN[3] - 3), (141, WIN[3] - 3), (140 + (frame // 3) % 2, WIN[3] - 7)], fill=FIRE2)
    # puerta: se abre hacia la izquierda mostrando la noche nevada
    o = ease(door_u)
    if o > 0:
        rect(d, DOOR, '#141c34', INK)
        snowfall(img, t, (DOOR[0] + 1, DOOR[1] + 1, DOOR[2] - 1, DOOR[3] - 1), n=12, seed=11)
        rect(d, (DOOR[0] + 1, FLOOR - 4, DOOR[2] - 1, FLOOR - 1), '#e6ecf4')
        lw = round(lerp(DOOR[2] - DOOR[0], 5, o))
        rect(d, (DOOR[2] - lw, DOOR[1], DOOR[2], DOOR[3]), WOOD, INK)
    else:
        rect(d, DOOR, WOOD, INK)
        rect(d, (DOOR[0] + 4, DOOR[1] + 6, DOOR[2] - 4, DOOR[1] + 36), WOOD_D, INK)
        rect(d, (DOOR[0] + 4, DOOR[1] + 44, DOOR[2] - 4, DOOR[3] - 6), WOOD_D, INK)
        d.point((DOOR[0] + 4, 164), fill=GOLD)
    return img


def table(img, x0, x1, top=172):
    d = ImageDraw.Draw(img)
    rect(d, (x0, top, x1, top + 4), WOOD, INK)
    rect(d, (x0 + 3, top + 5, x0 + 6, FLOOR - 1), WOOD_D, INK)
    rect(d, (x1 - 6, top + 5, x1 - 3, FLOOR - 1), WOOD_D, INK)


DELLA_COINS = (38.0, HIP_Y)
PILE = (62, 169)
ROW = [(76, 169), (83, 170), (89, 170), (95, 170)]


def shot_coins(t, frame):
    img = room_bg(t, frame)
    cast = Cast()
    rest = (6.0, 10.0)
    rh = rest
    held = None
    for k, tc in enumerate(COIN_T):
        if tc - 0.55 <= t < tc + 0.1:
            pick = reach(DELLA_COINS, 1, (PILE[0], PILE[1] - 1))
            put = reach(DELLA_COINS, 1, (ROW[k][0], ROW[k][1] - 1))
            if t < tc - 0.4:
                rh = blend_hand(rest if k == 0 else reach(DELLA_COINS, 1, ROW[k - 1]), pick, ease(seg(t, tc - 0.55, tc - 0.4)))
            elif t < tc:
                rh = blend_hand(pick, put, ease(seg(t, tc - 0.35, tc)))
                held = k
            else:
                rh = put
            break
        if t >= tc + 0.1:
            rh = reach(DELLA_COINS, 1, ROW[k]) if k < 3 else blend_hand(reach(DELLA_COINS, 1, ROW[3]), rest, ease(seg(t, tc + 0.1, tc + 0.5)))
    if t < COIN_T[0] - 0.55:
        rh = blend_hand(rest, reach(DELLA_COINS, 1, (PILE[0], PILE[1] - 1)), 0.0)
    sighing = t >= T['sigh']
    sag = 0.1 * ease(seg(t, T['sigh'], T['sigh'] + 0.4))
    pd = cast.actor(DELLA_COINS, look=1, hands={'right': rh, 'left': blend_hand((-3.0, 12.0), (-1.0, 9.0), sag * 10)},
                    acc='della_long', lean=sag, expr='sad' if sighing else 'neutral', blink=blink_at(t), braid_sway=0.0)
    stage = cast.paste(img)
    table(stage, 50, 130)
    placed = sum(1 for tc in COIN_T if t >= tc)
    pile_n = 4 - placed - (1 if held is not None else 0)
    for k in range(pile_n):
        coin(stage, PILE[0] + (k % 2), PILE[1] - k * 2, silver=(k == pile_n - 1 and placed == 0 and held is None))
    for k in range(placed):
        coin(stage, ROW[k][0], ROW[k][1], silver=(k == 0))
    if held is not None:
        hx, hy = hand_xy(pd, 'right')
        coin(stage, hx, hy + 1, silver=(held == 0))
    hanging_sign2(stage, t, T['sign_money'], 64, '$1,87', 3, WOOD_D, 46, rope_top=26)   # baja desde detrás del primero
    hanging_sign2(stage, t, T['sign_noche'], 90, 'NOCHEBUENA', 2, '#2f3a4c', 12)
    return stage


# ================================================================ LA PELUQUERÍA
MADAME = (36.0, HIP_Y)
DELLA_SALON = (52.0, HIP_Y)


def salon_bg(t, frame):
    if 'salon' not in _cache:
        img = Image.new('RGB', (W, H), '#8a5a66')
        bayer_gradient(img, 0, FLOOR, hex_rgb('#6e4652'), hex_rgb('#9a6a74'))
        d = ImageDraw.Draw(img)
        for x in range(0, W, 10):
            d.line((x, 30, x, 160), fill='#7a4e5a')
        rect(d, (0, 160, W - 1, FLOOR), '#4e3038')
        d.line((0, 160, W - 1, 160), fill=GOLD_D)
        # espejo ovalado
        d.ellipse((10, 46, 58, 120), fill='#c9d2dc', outline=GOLD_D)
        d.ellipse((12, 48, 56, 118), outline=GOLD)
        d.ellipse((15, 51, 53, 115), fill='#8fa6ba')
        d.line((22, 70, 32, 58), fill='#d8e4ee')
        d.line((24, 76, 36, 62), fill='#d8e4ee')
        # repisa con dos cabezas de pelucas
        rect(d, (124, 112, 176, 115), WOOD, INK)
        for cx in (138, 162):
            rect(d, (cx - 2, 104, cx + 2, 112), WOOD_D)
            px_circle(img, cx, 96, 7, fill='#d8ccb0', outline=INK)
            d.chord((cx - 8, 87, cx + 8, 101), 180, 360, fill=HAIR)
            d.line((cx + 7, 95, cx + 8, 108), fill=HAIR)
        # piso a cuadros
        rect(d, (0, FLOOR, W - 1, H - 1), '#2a2228')
        for y in range(FLOOR, H, 8):
            for x in range(((y - FLOOR) // 8) % 2 * 8, W, 16):
                rect(d, (x, y, x + 7, y + 7), '#d8d0c4')
        _cache['salon'] = img
    return _cache['salon'].copy()


def shot_salon(t, frame):
    img = salon_bg(t, frame)
    cast = Cast()
    s0 = SH['salon'][0]
    turned = A['rodillas_end'] + 0.1 <= t < T['bill'] - 0.15      # Della se da vuelta para el corte
    cut = t >= T['snip2']
    look_d = 1 if turned else -1
    if A['debajo'] + 0.2 <= t < A['rodillas_end'] + 0.1:
        look_d = 1                                                     # mira para atrás: su trenza llega abajo de las rodillas
    # mano de Della: toma el billete en "dólares" y después se toca el pelo corto
    take = reach(DELLA_SALON, -1, (94, 156))
    rd = IDLE_R
    if t >= T['take_bill'] - 0.3:
        rd = blend_hand(IDLE_R, take, ease(seg(t, T['take_bill'] - 0.3, T['take_bill'])))
        if t >= T['take_bill']:
            rd = blend_hand(take, (5.0, 8.0), ease(seg(t, T['take_bill'] + 0.05, T['take_bill'] + 0.35)))
    ld = IDLE_L
    if t >= T['touch_hair1'] - 0.25:
        ld = blend_hand(IDLE_L, (-3.0, -11.0), ease(seg(t, T['touch_hair1'] - 0.25, T['touch_hair1'] + 0.05)))
    happy = T['sparkle'] <= t < T['snip1'] - 0.4
    expr_d = 'happy' if happy else ('sad' if t >= T['touch_hair1'] else ('shock' if cut and t < T['bill'] else 'neutral'))
    pd = cast.actor(DELLA_SALON, look=look_d, hands={'right': rd, 'left': ld}, acc='della_short' if cut else 'della_long',
                    expr=expr_d, blink=blink_at(t), braid_sway=0.4 * math.sin(t * 2.2))
    # Madame: admira (mano a la mejilla), señala abajo, corta con las tijeras y paga
    nape = (2 * (pd['head'][0] - 4), 2 * (pd['head'][1] + 8))     # corta a la altura del cuello, lejos de la cara
    cut_r = reach(MADAME, 1, nape)
    hold_l = reach(MADAME, 1, (nape[0], nape[1] + 6))
    mr = (6.0, 8.0)
    ml = IDLE_L
    lean_m = 0.0
    if t >= T['admire']:
        ml = blend_hand(IDLE_L, CHEEK, ease(seg(t, T['admire'], T['admire'] + 0.25)))
    if t >= T['point'] - 0.2:
        ml = blend_hand(CHEEK, (9.0, 9.0), ease(seg(t, T['point'] - 0.2, T['point'] + 0.15)))
        lean_m = 0.12 * pulse(t, T['point'] - 0.2, T['point'] + 0.15, A['rodillas_end'], A['rodillas_end'] + 0.3)
    if t >= T['snip1'] - 0.6:
        g = ease(seg(t, T['snip1'] - 0.6, T['snip1'] - 0.1))
        mr = blend_hand((6.0, 8.0), cut_r, g)
        ml = blend_hand((9.0, 9.0), hold_l, g)
    if cut:
        up = ease(seg(t, T['snip2'] + 0.1, T['snip2'] + 0.4))
        ml = blend_hand(hold_l, (5.0, -9.0), up)                      # levanta la trenza cortada
        mr = blend_hand(cut_r, (6.0, 8.0), up)
    offer = reach(MADAME, 1, (94, 156))
    if t >= T['bill'] - 0.25:
        mr = blend_hand((6.0, 8.0), offer, ease(seg(t, T['bill'] - 0.25, T['bill'] + 0.05)))
        if t >= T['take_bill'] + 0.05:
            mr = blend_hand(offer, (6.0, 8.0), ease(seg(t, T['take_bill'] + 0.05, T['take_bill'] + 0.35)))
    pm = cast.actor(MADAME, look=1, hands={'right': mr, 'left': ml}, acc='madame', lean=lean_m,
                    expr='happy' if T['admire'] <= t < T['snip1'] - 0.6 or t >= T['bill'] else 'neutral', blink=blink_at(t, 0.9))
    if cut:   # trenza cortada colgando de la mano de Madame
        hx, hy = pm['left_hand']
        braid(cast.layer, (hx, hy + 1), (hx + 0.5, hy + 24), (hx + 1.2, hy + 12))
    stage = cast.paste(img)
    # brillo que recorre la trenza en "tesoro"
    if 'braid' in pd and T['sparkle'] <= t < T['sparkle'] + 0.9:
        pts = pd['braid']
        k = min(len(pts) - 1, int(seg(t, T['sparkle'], T['sparkle'] + 0.8) * (len(pts) - 1)))
        sparkle(stage, pts[k][0] * 2 + 3, pts[k][1] * 2, 2, GOLD)
    # tijeras: se cierran en cada corte
    op = 0.9
    for ts_ in (T['snip1'], T['snip2']):
        if ts_ - 0.12 <= t < ts_ + 0.12:
            op = abs(t - ts_) / 0.12 * 0.9
    if t < T['bill'] - 0.25:
        scissors(stage, hand_xy(pm, 'right'), 1, op)
    # billete de 20: aparece en la mano de Madame y pasa a la de Della
    if T['bill'] - 0.25 <= t:
        holder = pm if t < T['take_bill'] else pd
        hx, hy = hand_xy(holder, 'right')
        bill(stage, hx, hy - 2)
    hanging_sign2(stage, t, round(s0 + 0.35, 3), 112, 'PELUQUERÍA', 2, '#4e2a3a', 14)
    # para el corte la cámara se acerca a las dos (recorte 2x dentro del decorado, piso sobre la banda)
    return zoom_mix(stage, 88, 180, seg(t, A['rodillas_end'] + 0.3, A['rodillas_end'] + 0.8))


# ================================================================ LA JOYERÍA
JEWELER = (62.0, HIP_Y)
DELLA_SHOP = (36.0, HIP_Y)
MEET = (98, 156)
DISPLAY = (118, 173)


def shop_bg(t, frame):
    if 'shop' not in _cache:
        img = Image.new('RGB', (W, H), '#24424a')
        bayer_gradient(img, 0, FLOOR, hex_rgb('#1a3036'), hex_rgb('#2e545c'))
        d = ImageDraw.Draw(img)
        for y in (78, 108):            # estantes con estuches
            rect(d, (96, y, 176, y + 3), WOOD, INK)
            for k, x in enumerate(range(100, 172, 14)):
                rect(d, (x, y - 7, x + 9, y - 1), ('#5a1a22', '#1a2a5a', '#3a1a4a')[k % 3], INK)
                d.point((x + 4, y - 4), fill=GOLD if k % 2 else SILVER)
        rect(d, (6, 40, 40, 150), '#1a2a30', INK)       # puerta vidriada de la joyería
        rect(d, (9, 43, 37, 100), '#3a5a66')
        snowfall(img, 0.0, (10, 44, 36, 99), n=6, seed=2)
        rect(d, (0, FLOOR, W - 1, H - 1), '#3a2a24')
        d.line((0, FLOOR, W - 1, FLOOR), fill='#6a4a3a')
        for y in range(FLOOR + 8, H, 10):
            d.line((0, y, W - 1, y), fill='#2e221c')
        _cache['shop'] = img
    img = _cache['shop'].copy()
    for k, (x, y) in enumerate(((104, 70), (132, 100), (160, 70))):
        if (frame // 6 + k) % 5 == 0:
            sparkle(img, x, y, 1, WHITE)
    return img


def counter(img, chain_on):
    d = ImageDraw.Draw(img)
    rect(d, (76, 168, 178, 180), '#9fc7d4', INK)            # vidrio de la vitrina
    rect(d, (78, 174, 176, 179), '#5a1a22')                 # terciopelo
    for x in (90, 150, 164):
        px_circle(img, x, 176, 2, outline=GOLD if x != 150 else SILVER)
    if chain_on:
        chain_links(img, [(DISPLAY[0] - 8 + k * 2.5, DISPLAY[1] + (1 if k % 3 == 0 else 0)) for k in range(8)])
    d.line((78, 170, 120, 170), fill='#e6f2f6')
    rect(d, (76, 181, 178, FLOOR - 1), WOOD, INK)
    for x in range(86, 178, 22):
        rect(d, (x, 185, x + 14, 200), WOOD_D, INK)


def thought_bubble(img, t):
    if t < T['bubble'] - 0.1:
        return
    d = ImageDraw.Draw(img)
    u = ease(seg(t, T['bubble'] - 0.1, T['bubble'] + 0.15))
    box = (14, 24, 166, 92)
    for k, (x, y, r) in enumerate(((66, 112, 2), (72, 104, 3), (80, 96, 4))):
        if u > k / 3:
            px_circle(img, x, y, r, fill=CREAM, outline=INK)
    if u < 0.6:
        return
    d.rounded_rectangle(box, radius=10, fill=CREAM, outline=INK)
    TEXT_BOXES.append((14, 24, 166, 116))
    # el reloj de Jim (grande) con su argolla
    pocket_watch(img, 44, 60, 13, ang=t * 1.5)
    # retratos ovalados: el padre (bigote) y el abuelo (barba gris)
    for k, (cx, tp, hair, beard) in enumerate(((98, T['portrait1'], '#3a2a20', False), (136, T['portrait2'], '#9a9aa6', True))):
        if t < tp - 0.1:
            continue
        v = ease(seg(t, tp - 0.1, tp + 0.1))
        if v < 0.5:
            continue
        d.ellipse((cx - 14, 34, cx + 14, 84), fill=GOLD_D, outline=INK)
        d.ellipse((cx - 12, 36, cx + 12, 82), fill='#e9dcc0')
        d.ellipse((cx - 6, 44, cx + 6, 58), fill='#4a3a3a')            # cabeza en silueta
        d.polygon([(cx - 11, 80), (cx - 9, 66), (cx, 61), (cx + 9, 66), (cx + 11, 80)], fill='#4a3a3a')
        d.rectangle((cx - 6, 42, cx + 6, 46), fill=hair)
        if beard:
            d.polygon([(cx - 5, 54), (cx + 5, 54), (cx, 63)], fill=hair)
        else:
            d.line((cx - 3, 54, cx + 3, 54), fill=CREAM)                # bigote claro sobre la silueta
            d.rectangle((cx - 7, 38, cx + 7, 42), fill='#2a2228')       # galera


def shot_jewelry(t, frame):
    img = shop_bg(t, frame)
    cast = Cast()
    s0 = SH['jewelry'][0]
    meet_d = reach(DELLA_SHOP, 1, MEET)
    meet_j = reach(JEWELER, -1, MEET)
    disp = reach(JEWELER, -1, (DISPLAY[0], DISPLAY[1] - 2))
    hold_d = (6.0, 7.0)
    # Della: paga con el billete en "compra", recibe la cadena en "reloj" y la levanta para mirarla
    rd = blend_hand(hold_d, meet_d, ease(seg(t, T['pay'] - 0.4, T['pay'])))
    if t >= T['pay'] + 0.1:
        rd = blend_hand(meet_d, hold_d, ease(seg(t, T['pay'] + 0.1, T['pay'] + 0.45)))
    if t >= T['chain_give'] - 0.4:
        rd = blend_hand(hold_d, meet_d, ease(seg(t, T['chain_give'] - 0.4, T['chain_give'])))
        if t >= T['chain_give'] + 0.05:
            rd = blend_hand(meet_d, (6.0, -3.0), ease(seg(t, T['chain_give'] + 0.05, T['chain_give'] + 0.45)))
    pd = cast.actor(DELLA_SHOP, look=1, hands={'right': rd, 'left': IDLE_L}, acc='della_short',
                    expr='happy' if t >= T['chain_give'] else 'neutral', blink=blink_at(t))
    # joyero: recibe el billete, lo guarda, saca la cadena de la vitrina y se la da
    rj = (5.0, 8.0)
    if t >= T['pay'] - 0.4:
        rj = blend_hand((5.0, 8.0), meet_j, ease(seg(t, T['pay'] - 0.4, T['pay'])))
    if t >= T['pay'] + 0.05:
        rj = blend_hand(meet_j, disp, ease(seg(t, T['pay'] + 0.05, T['chain_lift'] - 0.1)))
    if t >= T['chain_lift']:
        rj = blend_hand(disp, meet_j, ease(seg(t, T['chain_lift'], T['chain_give'])))
    if t >= T['chain_give'] + 0.1:
        rj = blend_hand(meet_j, (5.0, 8.0), ease(seg(t, T['chain_give'] + 0.1, T['chain_give'] + 0.5)))
    pj = cast.actor(JEWELER, look=-1, hands={'right': rj, 'left': IDLE_L}, acc='jeweler',
                    expr='happy' if t >= T['pay'] else 'neutral', blink=blink_at(t, 1.7))
    stage = cast.paste(img)
    counter(stage, t < T['chain_lift'])
    # billete: de la mano de Della a la del joyero, que lo guarda en la vitrina
    if t < T['pay']:
        hx, hy = hand_xy(pd, 'right')
        bill(stage, hx, hy - 2)
    elif t < T['pay'] + 0.6:
        hx, hy = hand_xy(pj, 'right')
        bill(stage, hx, hy - 2)
    # cadena: en la vitrina, en la mano del joyero y después en la de Della
    if T['chain_lift'] <= t:
        holder = pj if t < T['chain_give'] else pd
        hx, hy = hand_xy(holder, 'right')
        sw = 1.5 * math.sin(t * 4)
        chain_hang(stage, (hx, hy), n=10, sway=sw)
        if T['chain_give'] + 0.4 <= t < T['chain_give'] + 0.9:
            sparkle(stage, hx + 6, hy + 8, 2, GOLD)
    thought_bubble(stage, t)
    hanging_sign2(stage, t, round(s0 + 0.35, 3), 120, 'JOYERÍA', 2, '#1a2a4a', 14, t_up=round(T['bubble'] - 0.5, 3))
    return stage


# ================================================================ JIM LLEGA (departamento)
DELLA_HOME = (38.0, HIP_Y)
BOX_HAND = (10.0, 3.0)
ZC = (98, 180)          # recorte y=100-260: el piso queda justo sobre la banda


def jim_state(t):
    if t < W_JIM.t1:
        hip, feet = W_JIM.at(t)
        return hip, feet, True
    return (W_JIM.x1, HIP_Y), None, False


def home_stage(t, frame, mode):
    """Departamento con Della y Jim (llegada, bolsillo vacío, regalos sobre la mesa)."""
    door_u = 0.0
    if mode == 'arrival':
        door_u = pulse(t, T['door_open'], T['door_open'] + 0.3, W_JIM.t1 + 0.0, W_JIM.t1 + 0.15)
    img = room_bg(t, frame, door_u)
    cast = Cast()
    chain_pts = {}

    def chain_behind(layer, p):     # la cadena escondida en la mano, detrás de la espalda
        hx, hy = p['left_hand']
        chain_pts['b'] = (hx * 2, hy * 2)

    if mode in ('arrival', 'empty'):
        # Della
        touch = ease(seg(t, T['touch_hair2'] - 0.25, T['touch_hair2'] + 0.05)) if mode == 'arrival' else 1.0
        rd = blend_hand(BEHIND, (-3.0, -11.0), touch)
        if mode == 'arrival':
            rd = blend_hand(rd, BEHIND, ease(seg(t, T['box_open'] + 0.3, T['box_open'] + 0.7)))
        else:
            rd = BEHIND
        ld = BEHIND
        show = 0.0
        if mode == 'empty':
            show = ease(seg(t, T['chain_show'] - 0.35, T['chain_show']))
            ld = blend_hand(BEHIND, (5.0, -8.0), show)
        if mode == 'arrival':
            expr_d = 'neutral'
            if t >= T['freeze']:
                expr_d = 'sad'
            if t >= T['box_open'] + 0.05:
                expr_d = 'shock'
            if t >= T['combs_shine']:
                expr_d = 'happy'
        else:
            expr_d = 'happy' if t < T['chain_show'] else ('shock' if t < T['shrug1'] else 'sad')
            if t >= T['shrug1'] + 0.5:
                expr_d = 'happy'
        pd = cast.actor(DELLA_HOME, look=1, hands={'right': rd, 'left': ld}, acc='della_short', expr=expr_d,
                        blink=blink_at(t), behind=chain_behind if show < 0.5 else None)
        # Jim
        hip, feet, walking = jim_state(t) if mode == 'arrival' else ((W_JIM.x1, HIP_Y), None, False)
        pk = (2.5, 8.2)
        if mode == 'arrival':
            freeze = ease(seg(t, T['freeze'], T['freeze'] + 0.2))
            jl = blend_hand((-1.0, 10.0), (-7.0, 2.0), freeze * (1 - ease(seg(t, T['box_out'], T['box_out'] + 0.3))))
            jr = (1.0, 10.0)
            if t >= T['box_out'] - 0.3:
                jr = blend_hand((1.0, 10.0), pk, ease(seg(t, T['box_out'] - 0.3, T['box_out'])))
                if t >= T['box_out']:
                    jr = blend_hand(pk, BOX_HAND, ease(seg(t, T['box_out'], T['box_out'] + 0.4)))
            expr_j = 'shock' if t >= T['freeze'] else 'happy'
            if t >= T['box_out'] + 0.3:
                expr_j = 'happy'
            pocket_out = False
        else:
            jr = blend_hand(BOX_HAND, (8.0, 7.0), ease(seg(t, SH['empty'][0], SH['empty'][0] + 0.3)))
            pocket_hand = (2.0, 8.0)
            jl = blend_hand((-1.0, 10.0), pocket_hand, ease(seg(t, T['pocket'] - 0.3, T['pocket'])))
            if t >= T['pocket'] + 0.25:
                jl = blend_hand(pocket_hand, (7.0, 3.0), ease(seg(t, T['shrug1'] - 0.2, T['shrug1'] + 0.1)))
            pocket_out = t >= T['pocket'] + 0.2
            expr_j = 'sad' if t >= T['pocket'] else 'happy'
            if t >= T['shrug1'] + 0.5:
                expr_j = 'happy'
        lean_j = -0.05 * ease(seg(t, T['shrug1'], T['shrug1'] + 0.2)) if mode == 'empty' else 0.0
        pj = cast.actor(hip, look=-1, hands={'right': jr, 'left': jl}, feet=feet, knees=walk_knees(-1) if walking else None,
                        acc='jim', snow=1.0, watch_chain=False, pocket_out=pocket_out, lean=lean_j, expr=expr_j,
                        blink=blink_at(t, 1.1))
        stage = img
        if show < 0.5 and 'b' in chain_pts:     # cadena detrás de Della: se asoma por debajo de la mano
            stage = stage.copy()
            chain_hang(stage, chain_pts['b'], n=5, clasp=False, fob=False)
        stage = cast.paste(stage)
        if show >= 0.5:      # la cadena sin reloj, en alto: el mosquetón vacío
            hx, hy = hand_xy(pd, 'left')
            chain_hang(stage, (hx, hy), n=10, sway=1.2 * math.sin(t * 4))
        # cajita en la mano de Jim
        if (mode == 'arrival' and t >= T['box_out']) or mode == 'empty':
            hx, hy = hand_xy(pj, 'right')
            ou = ease(seg(t, T['box_open'], T['box_open'] + 0.25)) if mode == 'arrival' else 1.0
            gift_box(stage, hx, hy - 1, ou)
            if mode == 'arrival' and T['combs_shine'] <= t < T['combs_shine'] + 0.6:
                sparkle(stage, hx + 8, hy - 9, 2, GOLD)
        if mode == 'arrival':
            return zoom_mix(stage, ZC[0], ZC[1], seg(t, T['zoom_in'], T['zoom_in'] + 0.5))
        return zoom2(stage, ZC[0], ZC[1])
    # 'useless': los dos regalos sobre la mesa
    pt_d = reach((34.0, HIP_Y), 1, (76, 166))
    pt_j = reach((58.0, HIP_Y), -1, (104, 168))
    point = ease(seg(t, T['point_gifts'] - 0.3, T['point_gifts']))
    shrug = ease(seg(t, T['shrug2'] - 0.15, T['shrug2'] + 0.15))
    smile = t >= T['smile']
    rd = blend_hand(blend_hand(IDLE_R, pt_d, point), (9.0, 1.0), shrug)
    ldd = blend_hand(IDLE_L, (-8.0, 1.0), shrug)
    rj = blend_hand(blend_hand(IDLE_R, pt_j, point), (9.0, 1.0), shrug)
    lj = blend_hand(IDLE_L, (-8.0, 1.0), shrug)
    if smile:
        down = ease(seg(t, T['smile'], T['smile'] + 0.3))
        rd, ldd, rj, lj = (blend_hand(rd, IDLE_R, down), blend_hand(ldd, IDLE_L, down),
                           blend_hand(rj, IDLE_R, down), blend_hand(lj, IDLE_L, down))
    lean = 0.06 * ease(seg(t, T['smile'], T['smile'] + 0.3))
    cast.actor((34.0, HIP_Y), look=1, hands={'right': rd, 'left': ldd}, acc='della_short', lean=lean,
               expr='happy' if smile else 'sad', blink=blink_at(t))
    cast.actor((58.0, HIP_Y), look=-1, hands={'right': rj, 'left': lj}, acc='jim', snow=0.0, watch_chain=False,
               lean=-lean, expr='happy' if smile else 'sad', blink=blink_at(t, 1.2))
    stage = cast.paste(img)
    table(stage, 46, 134)
    gift_box(stage, 76, 168, 1.0)
    chain_links(stage, [(94 + k * 2.5, 171) for k in range(8)])
    d = ImageDraw.Draw(stage)
    px_circle(stage, 115, 171, 2, outline=GOLD)        # mosquetón vacío
    d.point((117, 170), fill=NAVY)
    d.rectangle((91, 169, 92, 173), fill=GOLD)
    # se acerca a la mesa (recorte 2x dentro del decorado): los dos regalos inútiles bien grandes
    return zoom_mix(stage, 92, 180, seg(t, SH['useless'][0] + 0.05, SH['useless'][0] + 0.65))


def shot_arrival(t, frame):
    return home_stage(t, frame, 'arrival')


def shot_empty(t, frame):
    return home_stage(t, frame, 'empty')


def shot_useless(t, frame):
    return home_stage(t, frame, 'useless')


# ================================================================ LOS REYES MAGOS (vuelta al teatro)
CROWNS = [(48, 52, 'crown1'), (90, 42, 'crown2'), (132, 52, 'crown3')]
D_HUG, J_HUG = W_HUG_D.x1, W_HUG_J.x1


def couple(t, cast, hug_u, hold_u, rest_u=0.0):
    """Della y Jim en el centro: se abrazan (manos en la espalda del otro) y después quedan de la mano."""
    if t < W_HUG_D.t1:
        hd, fd = W_HUG_D.at(t)
    else:
        hd, fd = (D_HUG, HIP_Y), None
    if t < W_HUG_J.t1:
        hj, fj = W_HUG_J.at(t)
    else:
        hj, fj = (J_HUG, HIP_Y), None
    sway = 0.03 * math.sin((t - T['hug']) * 2.2) * hug_u
    lean_d = 0.04 * hug_u + sway + 0.08 * rest_u
    lean_j = -0.04 * hug_u + sway
    hug_d1 = reach((D_HUG, HIP_Y), 1, (2 * J_HUG - 6, 150), lean_d)
    hug_d2 = reach((D_HUG, HIP_Y), 1, (2 * J_HUG - 7, 158), lean_d)
    hug_j1 = reach((J_HUG, HIP_Y), -1, (2 * D_HUG + 6, 150), lean_j)
    hug_j2 = reach((J_HUG, HIP_Y), -1, (2 * D_HUG + 7, 158), lean_j)
    mid = (D_HUG + J_HUG, 166)
    hold_d = reach((D_HUG, HIP_Y), 1, mid, lean_d)
    hold_j = reach((J_HUG, HIP_Y), -1, mid, lean_j)
    rd = blend_hand(blend_hand(IDLE_R, hug_d1, hug_u), hold_d, hold_u)
    ld = blend_hand(blend_hand(IDLE_L, hug_d2, hug_u), IDLE_L, hold_u)
    lj = blend_hand(blend_hand(IDLE_L, hug_j2, hug_u), hold_j, hold_u)
    rj = blend_hand(blend_hand(IDLE_R, hug_j1, hug_u), IDLE_R, hold_u)
    happy = hug_u > 0.5 or hold_u > 0
    cast.actor(hd, look=1, hands={'right': rd, 'left': ld}, feet=fd, knees=walk_knees(1) if fd else None, lean=lean_d,
               acc='della_short', expr='happy' if happy else 'neutral', blink=blink_at(t))
    cast.actor(hj, look=-1, hands={'right': rj, 'left': lj}, feet=fj, knees=walk_knees(-1) if fj else None, lean=lean_j,
               acc='jim', watch_chain=False, expr='happy' if happy else 'neutral', blink=blink_at(t, 1.3))


def magi_stage(t, frame, xl=16, xr=164, crowns_on=True):
    lit = [t >= T[k] for _, _, k in CROWNS] if crowns_on else [True] * 3
    spot = ease(seg(t, T['crown1'], T['crown3'] + 0.5)) if crowns_on else 1.0
    img = theater_bg(t, 6, 173, spot=spot)
    d = ImageDraw.Draw(img)
    glow = 0.5 + 0.5 * math.sin(t * 4) if t >= A['magos'] else 0.0
    for (cx, cy, k), on in zip(CROWNS, lit):
        crown(img, cx, cy, 1.0 if on else 0.0, glow)
        if on and crowns_on and T[k] <= t < T[k] + 0.5:
            sparkle(img, cx + 11, cy - 8, 2, WHITE)
    cast = Cast()
    hug_u = ease(seg(t, T['hug'] - 0.35, T['hug']))
    hold_u = ease(seg(t, T['turn_front'] - 0.1, T['turn_front'] + 0.3))
    rest_u = ease(seg(t, END_SPEECH + 1.0, END_SPEECH + 1.5)) - ease(seg(t, END_SPEECH + 3.6, END_SPEECH + 4.1))
    couple(t, cast, hug_u, hold_u, rest_u)
    stage = cast.paste(img)
    curtains(stage, xl, xr)
    return stage


def shot_hug(t, frame):
    return magi_stage(t, frame)


def question_stage(t, frame):
    c = ease(seg(t, T['curtain_close'], T['curtain_close'] + 0.9))
    xl, xr = lerp(16, 58, c), lerp(164, 122, c)
    stage = magi_stage(t, frame, xl, xr, crowns_on=t < T['curtain_close'] + 0.45)
    q = ease(seg(t, T['qmark'] - 0.1, T['qmark'] + 0.15))
    if q > 0 and t < END_SPEECH:
        d = ImageDraw.Draw(stage)
        sc = 5 if q >= 1 else 4
        w, h = text_size('?', sc, G)
        qx, qy = 90 - w // 2, 64 + round(2 * math.sin(t * 3))
        draw_label(d, (qx, qy), '?', GOLD, sc, True, G)
        TEXT_BOXES.append((qx, qy, qx + w + sc, qy + h + sc))
    return stage


def shot_question(t, frame):
    return question_stage(t, frame)


ENDING = EndingPlan(lines=('EL MEJOR REGALO', 'ERA EL OTRO.'), start_frame=round(END_SPEECH * FPS),
                    fps=Fraction(FPS, 1), frames_per_character=2, canvas=(W, H), font_scale=1,
                    line_y=(36, 49), margin=20)   # recuadro arriba, lejos de las cabezas (desde y=122)
END_BOX = (36, 28, 143, 60)


def shot_ending(t, frame):
    img = question_stage(t, frame)
    dim = Image.new('RGB', (W, H), '#0b0d16')
    img = Image.blend(img, dim, 0.35 * ease(seg(t, END_SPEECH, END_SPEECH + 0.5)))
    ImageDraw.Draw(img).rectangle(END_BOX, fill=NAVY, outline=GOLD_D)
    TEXT_BOXES.append(END_BOX)
    img = ENDING.draw(img, frame, colors=(CREAM, GOLD))
    return Image.blend(img, Image.new('RGB', (W, H), '#000000'), ease(seg(t, DUR - 0.7, DUR)))


SHOT_FN = {
    'hook': shot_hook, 'book': shot_book, 'coins': shot_coins, 'salon': shot_salon, 'jewelry': shot_jewelry,
    'arrival': shot_arrival, 'empty': shot_empty, 'useless': shot_useless, 'hug': shot_hug,
    'question': shot_question, 'ending': shot_ending,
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
