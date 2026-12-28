#!/usr/bin/env python3
"""Renderer B7 (pixel theater, 9:16 nativo) — v1 2026-12-28: los espaguetis que crecían en los árboles (1957).

Plano de partida: plantillas/B7/render_b7.py (misma gramática aprobada: lienzo 180x320 ampliado 6x con vecino
más cercano, 24 fps, actores en capa 90x160 ampliada 2x, alfabeto B7 + mapa de tildes del proyecto, banda de
subtítulo y=220-242, margen 32). Ayudantes Walk / zoom_mix / hanging_sign / chequeo de caras copiados de la
versión aprobada runs/2026-12-26/v2-B7 (que viene de la misma plantilla). Escenas, textos y tiempos nuevos.
Una sola lista de eventos (EVENTS) alimenta imagen y sonido; los tiempos salen de audio/words.json (voz Achird).

Sin música (decisión del usuario 2026-12-13): voz, efectos de la biblioteca de la skill y el tecleo del final.
Lo que pasa "en la tele" de 1957 se ve en blanco y negro (tinte gris) dentro del marco de madera del televisor.
Ningún cartel, globo o texto se dibuja sobre una cara (FACE_BOXES/TEXT_BOXES; 'check' y 'video' fallan).

Uso:
  python3 render_b7.py still T out.png
  python3 render_b7.py sheet out.png [t1,t2,...]
  python3 render_b7.py check            (recorre todos los cuadros: contactos, subtítulos, caras)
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
FLOOR = 206            # suelo lógico (casa)
AFLOOR = FLOOR / 2     # suelo en la capa de actores (2x)
HIP_Y = AFLOOR - 16.8
BFLOOR = 188           # suelo lógico dentro de la pantalla de la tele (escenas "transmitidas")
ABFLOOR = BFLOOR / 2
BHIP_Y = ABFLOOR - 16.8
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
    cincuenta=ts('cincuenta'), tele1=ts('tele'), espaguetis1=ts('espaguetis'), arboles_end=te('árboles'),
    lo=ts('Lo'), noticiero=ts('noticiero'), serio_end=te('serio'), primero=ts('primero'), abril=ts('abril'),
    una=ts('Una'), suiza=ts('Suiza'), sacaba=ts('sacaba'), fideos=ts('fideos'), ramas=ts('ramas'), ramas_end=te('ramas'),
    un_loc=ts('Un', 1, wi('ramas')), respetado=ts('respetado'), contaba=ts('contaba'), tras=ts('tras'),
    invierno=ts('invierno'), suave=ts('suave'), casi=ts('casi'), desaparecido=ts('desaparecido'),
    desaparecido_end=te('desaparecido'), gorgojo=ts('gorgojo'), espagueti1=ts('espagueti'), espagueti1_end=te('espagueti'),
    se=ts('Se'), vieron=ts('vieron'), ocho=ts('ocho'), personas_end=te('personas'),
    y_alla=ts('allá'), pasta=ts('pasta'), comida=ts('comida'), dias_end=te('días'),
    asi=ts('Así'), cientos=ts('cientos'), llamaron=ts('llamaron'), preguntar=ts('preguntar'), planta=ts('planta'),
    planta_end=te('planta'), la_resp=ts('La', 1, wi('planta')), respuesta_end=te('respuesta'),
    pongan=ts('pongan'), espagueti2=ts('espagueti', 2), lata=ts('lata'), salsa=ts('salsa'), tomate=ts('tomate'),
    esperen=ts('esperen'), mejor_end=te('mejor'),
    era=ts('Era', 2), broma=ts('broma'), inocentes=ts('Inocentes'), inocentes_end=te('Inocentes'), cree=ts('cree'),
    primera=ts('primera'), historia=ts('historia'), tele_last=ts('tele', 2), tele_last_end=te('tele', 2),
    vos=ts('¿Vos'), creido_end=te('creído'),
)

# ---------------------------------------------------------------- paleta
WALL, WALL_L, WALL_D = '#3b3350', '#463d5e', '#2f2942'
CARPET, CARPET_L = '#5a3d3a', '#6d4a45'
WOOD, WOOD_D, WOOD_L = '#7a5236', '#553823', '#9a6e4a'
BEZEL = '#1b1e26'
NAVY = '#141a28'
GOLD = '#e7b94c'
RED = '#c45a4a'
PASTA, PASTA_D = '#f2dfa4', '#c9b072'
CAP_BROWN, CAP_D = '#7d6448', '#59462f'
VEST, VEST_D = '#55703f', '#3d522c'
SUIT, SUIT_L = '#2e3442', '#454d60'
CHALK, BOARD, BOARD_D = '#e6e3d2', '#2f4a3a', '#253b2e'
TOMATO = '#c8402f'
TIN = '#b8bcc4'
TV_GLOW = ['#8fa6cc', '#b7c7e6', '#d7e2f4']

# ---------------------------------------------------------------- planos (cortes en las pausas de la voz)
SHOTS = [  # id, inicio, fin
    ('hook', 0.0, round(A['lo'] - 0.2, 2)),
    ('news', round(A['lo'] - 0.2, 2), round(A['una'] - 0.2, 2)),
    ('harvest', round(A['una'] - 0.2, 2), round(A['un_loc'] - 0.2, 2)),
    ('announcer', round(A['un_loc'] - 0.2, 2), round(A['se'] - 0.2, 2)),
    ('viewers', round(A['se'] - 0.2, 2), round(A['y_alla'] - 0.45, 2)),
    ('pasta', round(A['y_alla'] - 0.45, 2), round(A['asi'] - 0.18, 2)),
    ('dial', round(A['asi'] - 0.18, 2), round(A['preguntar'] + 0.5, 2)),
    ('switchboard', round(A['preguntar'] + 0.5, 2), round(A['la_resp'] - 0.2, 2)),
    ('answer', round(A['la_resp'] - 0.2, 2), round(A['era'] - 0.28, 2)),
    ('droop', round(A['era'] - 0.28, 2), round(A['inocentes'] - 0.3, 2)),
    ('wink', round(A['inocentes'] - 0.3, 2), round(A['vos'] - 0.36, 2)),
    ('question', round(A['vos'] - 0.36, 2), END_SPEECH),
    ('ending', END_SPEECH, DUR),
]
SH = {sid: (a, b) for sid, a, b in SHOTS}


def r3(x):
    return round(x, 3)


T = dict(
    # gancho
    press=0.45, screen_on=0.5, sign_1957=r3(A['cincuenta'] + 0.1), lean_in=r3(A['espaguetis1'] - 0.15),
    cap_touch=r3(A['espaguetis1'] + 0.75), zoom_tv=r3(A['arboles_end'] - 1.2),
    # noticiero
    nod=r3(SH['news'][0] + 0.3), turn_cal=r3(A['noticiero'] - 0.2), flip1=r3(A['serio_end'] - 0.25),
    flip2=r3(A['primero'] - 0.05), circle=r3(A['abril'] + 0.05), look_tv=r3(A['abril'] + 0.35),
    # cosecha
    pull1=r3(A['sacaba'] + 0.05), drop1=r3(A['fideos'] + 0.25), pull2=r3(A['ramas'] - 0.15), drop2=r3(A['ramas'] + 0.45),
    # locutor
    tie=r3(SH['announcer'][0] + 0.3), mic=r3(A['respetado'] + 0.05), walk0=r3(A['contaba'] - 0.25),
    tap1=r3(A['invierno'] + 0.05), melt=r3(A['suave'] + 0.05), tap2=r3(A['casi'] + 0.05),
    bug_gone=r3(A['desaparecido_end'] - 0.05), tap3=r3(A['gorgojo'] + 0.1), harvest_grow=r3(A['espagueti1'] - 0.1),
    # espectadores
    sign_8m=r3(A['ocho'] + 0.3),
    # pasta
    pour=r3(SH['pasta'][0] + 0.52), tin_up=r3(A['pasta'] + 0.2), qmark1=r3(A['comida'] + 0.05), tin_down=r3(A['dias_end'] - 0.15),
    # teléfono
    handset=r3(SH['dial'][0] + 0.32), dial1=r3(A['llamaron'] - 0.2),
    plug1=r3(SH['switchboard'][0] + 0.5), plug2=r3(SH['switchboard'][0] + 1.2), bubble_q=r3(SH['switchboard'][0] + 0.25),
    bubble_plant=r3(A['planta'] - 0.05),
    # respuesta
    hang=r3(A['respuesta_end'] + 0.1), grab=r3(A['pongan'] + 0.2), plant=r3(A['espagueti2'] + 0.55),
    can_grab=r3(A['salsa'] - 0.1), water=r3(A['tomate'] + 0.15), can_down=r3(A['esperen'] + 0.2), arms=r3(A['mejor_end'] - 0.25),
    # broma
    droop=r3(A['broma'] - 0.1), scratch=r3(A['broma'] + 0.35),
    wink=r3(A['inocentes'] + 0.15), zoom_out=r3(A['inocentes_end'] + 0.1), point=r3(A['primera'] - 0.1),
    tv_off=r3(A['tele_last'] + 0.05),
    qbig=r3(A['vos'] + 0.05), palm=r3(A['vos'] + 0.25),
    cap_tip=r3(END_SPEECH + 2.3),
)

# ---------------------------------------------------------------- caminatas (pies plantados en el mundo)


class Walk:
    """Caminata de perfil: pasos alternados, pie de apoyo fijo en el mundo, pie de vuelo con arco."""

    def __init__(self, t0, t1, x0, x1, step=6.0, lift=1.6, floor=AFLOOR):
        self.t0, self.t1, self.x0, self.x1 = t0, t1, x0, x1
        self.dir = 1 if x1 >= x0 else -1
        self.n = max(1, round(abs(x1 - x0) / step))
        self.step = abs(x1 - x0) / self.n
        self.lift = lift
        self.floor = floor
        self.hipy = floor - 16.8

    def plants(self):
        return [round(lerp(self.t0, self.t1, k / self.n), 3) for k in range(1, self.n + 1)]

    def P(self, i):
        return self.x0 + self.dir * self.step * (i + 0.5)

    def at(self, t):
        s = clamp((t - self.t0) / (self.t1 - self.t0)) * self.n
        k = min(int(s), self.n - 1) if s < self.n else self.n
        f = s - k if s < self.n else 0.0
        hipx = self.x0 + self.dir * self.step * s
        fl = self.floor
        if k >= self.n or s <= 0:
            return (hipx, self.hipy), {'left': (hipx - 2, fl), 'right': (hipx + 2, fl)}
        stance = (self.P(k), fl)
        a = self.P(k - 1)
        b = self.P(k + 1)
        swing = (lerp(a, b, ease(f)), fl - self.lift * math.sin(math.pi * f))
        if k == 0:
            swing = (lerp(self.x0 - self.dir * 2, b, ease(f)), swing[1])
            stance = (self.x0 + self.dir * 2, fl)
        if k == self.n - 1:
            swing = (lerp(a, self.x1 + self.dir * 2, ease(f)), swing[1])
        bob = 0.5 * abs(math.sin(math.pi * f))
        hip = (hipx, self.hipy + bob)
        feet = {'left': stance, 'right': swing} if k % 2 == 0 else {'left': swing, 'right': stance}
        return hip, feet


def walk_steps(w, sid, gain, files):
    return [dict(id=f'{sid}-step-{k + 1}', t=tp, sfx=files[k % len(files)], gain=gain - (k % 2))
            for k, tp in enumerate(w.plants())]


W_NEWS = Walk(r3(T['turn_cal'] + 0.25), r3(T['turn_cal'] + 0.85), 50.0, 54.0, step=4.0)
W_ANN = Walk(T['walk0'], r3(T['walk0'] + 1.0), 24.0, 40.0, step=5.4, floor=ABFLOOR)

# ---------------------------------------------------------------- sonidos (biblioteca de la skill, exportada en sfx/biblioteca)
SWITCH_ON = 'kenney-interface/switch_001.ogg'
SWITCH_W = 'kenney-interface/switch_003.ogg'
SOFT = 'kenney-impact/impactSoft_medium_000.ogg'
SOFT2 = 'kenney-impact/impactSoft_medium_001.ogg'
FLIP1, FLIP2, FLIP3 = 'kenney-rpg/bookFlip1.ogg', 'kenney-rpg/bookFlip2.ogg', 'kenney-rpg/bookFlip3.ogg'
CLOTH1, CLOTH2, CLOTH3 = 'kenney-rpg/cloth1.ogg', 'kenney-rpg/cloth2.ogg', 'kenney-rpg/cloth3.ogg'
PLUCK1, PLUCK2 = 'kenney-interface/pluck_001.ogg', 'kenney-interface/pluck_002.ogg'
STEP_C = ['kenney-impact/footstep_carpet_000.ogg', 'kenney-impact/footstep_carpet_001.ogg']
TAP = ['kenney-impact/impactWood_light_001.ogg', 'kenney-impact/impactWood_light_002.ogg', 'kenney-impact/impactWood_light_003.ogg']
DRIP = 'rubberduck-water-40/bubble_02.ogg'
POOF = 'kenney-interface/minimize_001.ogg'
WATER = 'rubberduck-water-40/loop_water_01.ogg'
CLINK = 'kenney-impact/impactGlass_light_000.ogg'
TIN_UP, TIN_DOWN, TIN_CAN = ('kenney-impact/impactTin_medium_000.ogg', 'kenney-impact/impactTin_medium_001.ogg',
                             'kenney-impact/impactTin_medium_002.ogg')
QUEST1, QUEST2 = 'kenney-interface/question_001.ogg', 'kenney-interface/question_002.ogg'
HANDSET = 'owlish-home-202/Phone/Phone1.wav'
RING = 'owlish-home-202/Phone/Phone2.wav'
DIAL = 'kenney-interface/click_003.ogg'
PLUG = 'kenney-rpg/metalClick.ogg'
HANGUP = 'kenney-impact/impactGeneric_light_000.ogg'
PLOP = 'rubberduck-water-40/slime_12.ogg'
WHISTLE = 'joedeshon-slide-whistle/79671__joedeshon__slide-whistle-down-01.wav'
WINK = 'kenney-interface/glass_002.ogg'
TV_OFF = 'kenney-interface/minimize_006.ogg'
BIRDS = 'isaiah-birds/birds-isaiah658_0.ogg'
STREET = 'kresiek-amb-outside/amb_outdoor1_loop.ogg'

DIAL_TICKS = [r3(T['dial1'] + 0.55 + k * 0.07) for k in range(5)]
RINGS = [r3(SH['switchboard'][0] + 0.05 + k * 0.42 + d) for k in range(5) for d in (0.0, 0.12)]
# ventanas de los espectadores: cada una se enciende en su tiempo (lejanas después)
_rng = random.Random(57)
WINDOWS = []
for _row, (_y, _n, _w, _h, _x0, _dx) in enumerate(((150, 6, 9, 9, 10, 28), (106, 8, 6, 6, 8, 21), (78, 11, 3, 3, 6, 16))):
    for _i in range(_n):
        for _k in range(2 if _row < 2 else 1):
            WINDOWS.append(dict(x=_x0 + _i * _dx + _k * (_w + 3), y=_y, w=_w, h=_h, row=_row))
_order = sorted(range(len(WINDOWS)), key=lambda i: (WINDOWS[i]['row'], _rng.random()))
for _k, _i in enumerate(_order):
    WINDOWS[_i]['on'] = r3(SH['viewers'][0] + 0.15 + _k * (3.0 / len(WINDOWS)))
WIN_CLICKS = [WINDOWS[_order[k]]['on'] for k in (0, 3, 7, 12)]

EVENTS = [
    dict(id='tv-press', t=T['press'], sfx=SWITCH_ON, gain=-10),
    dict(id='sign-1957', t=T['sign_1957'], sfx=SOFT, gain=-14),
    dict(id='lean-in', t=T['lean_in'], sfx=CLOTH2, gain=-24),
    dict(id='cap-touch', t=T['cap_touch'], sfx=CLOTH3, gain=-24),
    dict(id='turn-cal', t=T['turn_cal'], sfx=CLOTH2, gain=-24),
    *walk_steps(W_NEWS, 'news', -22, STEP_C),
    dict(id='flip-1', t=T['flip1'], sfx=FLIP3, gain=-14),
    dict(id='flip-2', t=T['flip2'], sfx=FLIP2, gain=-14),
    dict(id='birds-bed', t=SH['harvest'][0], sfx=BIRDS, gain=-30, dur=r3(SH['harvest'][1] - SH['harvest'][0])),
    dict(id='pull-1', t=T['pull1'], sfx=PLUCK1, gain=-12),
    dict(id='drop-1', t=T['drop1'], sfx=SOFT2, gain=-18),
    dict(id='pull-2', t=T['pull2'], sfx=PLUCK2, gain=-12),
    dict(id='drop-2', t=T['drop2'], sfx=SOFT2, gain=-18),
    dict(id='tie', t=T['tie'], sfx=CLOTH1, gain=-22),
    *walk_steps(W_ANN, 'ann', -21, STEP_C),
    dict(id='pointer-pick', t=r3(W_ANN.t1 + 0.1), sfx=TAP[0], gain=-17),
    dict(id='tap-1', t=T['tap1'], sfx=TAP[1], gain=-15),
    dict(id='melt-drip-1', t=r3(T['melt'] + 0.2), sfx=DRIP, gain=-21),
    dict(id='melt-drip-2', t=r3(T['melt'] + 0.55), sfx=DRIP, gain=-23),
    dict(id='tap-2', t=T['tap2'], sfx=TAP[2], gain=-15),
    dict(id='bug-poof', t=T['bug_gone'], sfx=POOF, gain=-16),
    dict(id='tap-3', t=T['tap3'], sfx=TAP[1], gain=-14),
    dict(id='street-bed', t=SH['viewers'][0], sfx=STREET, gain=-31, dur=r3(SH['viewers'][1] - SH['viewers'][0])),
    *[dict(id=f'window-{k + 1}', t=tw, sfx=SWITCH_W, gain=-27 - k) for k, tw in enumerate(WIN_CLICKS)],
    dict(id='sign-8m', t=T['sign_8m'], sfx=SOFT, gain=-14),
    dict(id='teapot-lift', t=r3(T['pour'] - 0.2), sfx=CLINK, gain=-22),
    dict(id='tea-pour', t=T['pour'], sfx=WATER, gain=-24, dur=0.6),
    dict(id='teapot-down', t=r3(T['pour'] + 0.75), sfx=CLINK, gain=-20),
    dict(id='tin-up', t=T['tin_up'], sfx=TIN_UP, gain=-17),
    dict(id='qmark-1', t=T['qmark1'], sfx=QUEST1, gain=-16),
    dict(id='tin-down', t=T['tin_down'], sfx=TIN_DOWN, gain=-16),
    dict(id='handset-up', t=T['handset'], sfx=HANDSET, gain=-12),
    *[dict(id=f'dial-tick-{k + 1}', t=tk, sfx=DIAL, gain=-11) for k, tk in enumerate(DIAL_TICKS)],
    *[dict(id=f'ring-{k + 1}', t=tr, sfx=RING, gain=-25 - (k % 2) * 2) for k, tr in enumerate(RINGS)],
    dict(id='plug-1', t=T['plug1'], sfx=PLUG, gain=-15),
    dict(id='plug-2', t=T['plug2'], sfx=PLUG, gain=-16),
    dict(id='bubble-plant', t=T['bubble_plant'], sfx=QUEST2, gain=-18),
    dict(id='hang-up', t=T['hang'], sfx=HANGUP, gain=-12),
    dict(id='grab-strand', t=T['grab'], sfx=PLUCK2, gain=-16),
    dict(id='plant-plop', t=T['plant'], sfx=PLOP, gain=-14),
    dict(id='can-lift', t=T['can_grab'], sfx=TIN_CAN, gain=-19),
    dict(id='watering', t=T['water'], sfx=WATER, gain=-20, dur=0.65),
    dict(id='can-down', t=T['can_down'], sfx=TIN_DOWN, gain=-18),
    dict(id='arms-cross', t=T['arms'], sfx=CLOTH1, gain=-20),
    dict(id='droop', t=T['droop'], sfx=WHISTLE, gain=-17),
    dict(id='scratch', t=T['scratch'], sfx=CLOTH3, gain=-23),
    dict(id='wink', t=T['wink'], sfx=WINK, gain=-14),
    dict(id='tv-off', t=T['tv_off'], sfx=TV_OFF, gain=-12),
    dict(id='qbig', t=T['qbig'], sfx=QUEST2, gain=-16),
    dict(id='cap-tip', t=T['cap_tip'], sfx=CLOTH2, gain=-24),
]
EVENTS.sort(key=lambda e: e['t'])
EV = {e['id']: e['t'] for e in EVENTS}

# ---------------------------------------------------------------- subtítulos (grupos semánticos cortos)
CAPTION_GROUPS = [
    'En mil novecientos', 'cincuenta y siete,', 'la tele mostró', 'espaguetis creciendo', 'en los árboles.',
    'Lo pasó un noticiero', 'británico serio,', 'un primero de abril.',
    'Una familia en Suiza', 'sacaba fideos', 'de las ramas.',
    'Un locutor respetado', 'contaba que,', 'tras un invierno', 'suave,', 'casi había', 'desaparecido',
    'el gorgojo', 'del espagueti.',
    'Se calcula que', 'lo vieron unos', 'ocho millones', 'de personas.',
    'Y allá la pasta', 'no era comida', 'de todos los días.',
    'Así que cientos', 'llamaron para', 'preguntar cómo tener', 'su propia planta.',
    'La respuesta:', 'pongan un espagueti', 'en una lata', 'de salsa de tomate', 'y esperen lo mejor.',
    'Era su broma', 'del Día de', 'los Inocentes,', 'y se cree que', 'fue la primera', 'en la historia', 'de la tele.',
    '¿Vos te la', 'habrías creído?',
]


CAP_LEAD = {'¿Vos te la': 0.3}     # entra un poco antes para no parpadear (grupo corto)


def build_captions():
    caps, i = [], 0
    for text in CAPTION_GROUPS:
        n = len(text.split())
        chunk = WORDS[i:i + n]
        if ' '.join(w['word'] for w in chunk) != text:
            raise SystemExit(f'Subtítulo no coincide con la voz: {text!r} vs {[w["word"] for w in chunk]}')
        prev_end = caps[-1]['last_end'] if caps else 0.0
        start = max(prev_end + 0.04, chunk[0]['start'] - CAP_LEAD.get(text, 0.12))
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


def map_faces(dx, dy, k=1):
    FACE_BOXES[:] = [((x0 - dx) * k, (y0 - dy) * k, (x1 - dx) * k + (k - 1), (y1 - dy) * k + (k - 1))
                     for (x0, y0, x1, y1) in FACE_BOXES]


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


def tint_bw(img, box, keep=0.25):
    """Tele de 1957: la imagen transmitida se ve en blanco y negro (gris frío, con un poco del color)."""
    x0, y0, x1, y1 = box
    reg = img.crop((x0, y0, x1 + 1, y1 + 1))
    g = reg.convert('L')
    gray = Image.merge('RGB', (g.point(lambda v: int(v * 0.92 + 6)), g.point(lambda v: int(v * 0.95 + 7)),
                               g.point(lambda v: min(255, int(v * 0.98 + 14)))))
    img.paste(Image.blend(gray, reg, keep), (x0, y0))


# ---------------------------------------------------------------- actores (capa 2x)


class Cast:
    def __init__(self):
        self.layer = Image.new('RGBA', (W // 2, H // 2), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.layer)

    def actor(self, hip, look=1, hands=None, feet=None, lean=0.0, expr='neutral', blink=False,
              acc='arthur', knees=None, wink=False, cap_lift=0, face=True):
        if feet is None:
            fl = hip[1] + 16.8
            feet = {'left': (hip[0] - 2, fl), 'right': (hip[0] + 2, fl)}
        p = make_pose(hip, mode='idle', look=look, lean=lean, feet=feet, hand_offsets=hands, knee_bends=knees)
        d = self.d
        hx, hy = round(p['head'][0]), round(p['head'][1])
        sx, sy = round(p['shoulder'][0]), round(p['shoulder'][1])
        px, py = round(p['hip'][0]), round(p['hip'][1])
        if acc == 'operator':     # rodete detrás de la cabeza (se dibuja antes)
            bx = hx - 5 * look
            d.ellipse((bx - 2, hy - 5, bx + 2, hy - 1), fill='#6a4a32', outline='#3e2a1c')
        draw_actor(self.layer, p, look=look, expression=expr, blink=blink)
        for side in ('left', 'right'):   # punta del pie hacia donde mira (perfil legible)
            fx, fy = round(p[side + '_foot'][0]), round(p[side + '_foot'][1])
            d.point((fx + 3 * look, fy), fill=WHITE if side == 'left' else '#c7cbd1')
        if wink:                  # guiño: el ojo de adelante se cierra en una curvita
            ex = hx + 2 * look
            d.line((ex - 1, hy, ex + 1, hy + 1), fill=WHITE)
            d.point((ex + look, hy + 1), fill=WHITE)
            d.line((ex - 1, hy + 1, ex + 1, hy + 1), fill=INK)
            d.point((ex, hy), fill=INK)
        if acc == 'arthur':       # espectador: gorra plana de tweed + chaleco tejido
            cy = hy - cap_lift
            d.polygon([(hx - 5, cy - 2), (hx - 4, cy - 5), (hx - 1, cy - 6), (hx + 3, cy - 6), (hx + 5, cy - 4),
                       (hx + 5, cy - 2)], fill=CAP_BROWN, outline=CAP_D)
            d.line((hx + 3 * look, cy - 2, hx + 8 * look, cy - 1), fill=CAP_D)
            d.point((hx - 2, cy - 4), fill=CAP_D)
            d.point((hx + 2, cy - 5), fill=CAP_D)
            d.polygon([(sx - 2, sy + 1), (sx + 2, sy + 1), (px + 2, py - 1), (px - 2, py - 1)], fill=VEST, outline=VEST_D)
            d.line((sx, sy, px, py), fill=WHITE)
            d.point((sx + look, sy + 3), fill=VEST_D)
            d.point((sx + look, sy + 6), fill=VEST_D)
        elif acc == 'farmer':     # cosechador: sombrero de paja + delantal azul
            d.line((hx - 7, hy - 4, hx + 7, hy - 4), fill='#b8963c')
            d.rectangle((hx - 3, hy - 7, hx + 3, hy - 5), fill='#e0c060', outline='#b8963c')
            ax, ay = round(lerp(sx, px, 0.55)), round(lerp(sy, py, 0.55))
            d.rectangle((ax - 2, ay, ax + 2, ay + 6), fill='#4a6fa5', outline='#30507e')
        elif acc == 'farmwife':   # cosechadora: pañuelo rojo con nudo atrás
            d.polygon([(hx - 5, hy - 1), (hx - 4, hy - 4), (hx - 1, hy - 6), (hx + 1, hy - 6), (hx + 4, hy - 4),
                       (hx + 5, hy - 1), (hx + 3, hy - 3), (hx - 3, hy - 3)], fill=RED, outline='#8e3b30')
            kx = hx - 5 * look
            d.line((kx, hy - 2, kx - 2 * look, hy + 1), fill='#8e3b30')
        elif acc == 'announcer':  # locutor: pelo peinado + saco oscuro con corbata roja
            d.line((hx - 4, hy - 4, hx + 3, hy - 5), fill='#2b2a33')
            d.point((hx - 5, hy - 2), fill='#2b2a33')
            d.polygon([(sx - 3, sy + 1), (sx + 3, sy + 1), (px + 3, py - 1), (px - 3, py - 1)], fill=SUIT, outline='#1b1f29')
            d.line((sx, sy, px, py), fill=WHITE)
            d.line((sx + look, sy + 1, sx + look, sy + 5), fill=RED)
            d.point((sx - look, sy + 1), fill=SUIT_L)
        elif acc == 'operator':   # telefonista: vincha de auriculares + micrófono
            d.line((hx - 5, hy - 1, hx - 4, hy - 5), fill='#3d4250')
            d.line((hx - 4, hy - 5, hx + 4, hy - 5), fill='#3d4250')
            d.line((hx + 4, hy - 5, hx + 5, hy - 1), fill='#3d4250')
            ex = hx - look
            d.rectangle((ex - 1, hy - 1, ex + 1, hy + 1), fill='#3d4250')
            d.line((ex, hy + 1, hx + 3 * look, hy + 4), fill='#3d4250')
            d.point((hx + 3 * look, hy + 4), fill='#9aa0ab')
        if face:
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
CAP_HAND = (3.0, -11.0)       # mano en la visera de la gorra
CROSS_L, CROSS_R = (4.5, 5.5), (-1.5, 5.0)

# ---------------------------------------------------------------- objetos (coordenadas lógicas)


def strand(img, top, length, sway=0.0, col=PASTA, shade=PASTA_D):
    """Un fideo colgando: 1 px de ancho, ondulado, con sombra a la derecha."""
    x0, y0 = top
    prev = None
    for k in range(int(length) + 1):
        x = x0 + sway * (k / max(1, length)) + (1 if (k // 3) % 2 else 0)
        y = y0 + k
        xi, yi = round(x), round(y)
        if 0 <= xi < W - 1 and 0 <= yi < H:
            img.putpixel((xi + 1, yi), hex_rgb(shade))
            img.putpixel((xi, yi), hex_rgb(col))
        prev = (xi, yi)
    return prev


def held_strand(img, hand, length=14, droop=0.0):
    """Fideo sostenido de la punta de arriba (cuelga de la mano)."""
    strand(img, (round(hand[0]), round(hand[1]) + 1), length, sway=-2 + droop)


def tree_crown(img, cx, cy, r, seed, dark='#2f5a34', mid='#3f7444', light='#5a9a52'):
    d = ImageDraw.Draw(img)
    rng = random.Random(seed)
    for ox, oy, rr in ((0, 0, r), (-r * 0.6, r * 0.25, r * 0.7), (r * 0.6, r * 0.2, r * 0.72), (0, -r * 0.45, r * 0.7)):
        px_circle(img, round(cx + ox), round(cy + oy), round(rr), fill=mid, outline=dark)
    for _ in range(int(r * 2.2)):
        a, rr = rng.random() * 6.28, rng.random() * r * 0.9
        x, y = round(cx + math.cos(a) * rr), round(cy + math.sin(a) * rr * 0.8)
        d.point((x, y), fill=light if rng.random() < 0.6 else dark)


def spaghetti_tree(img, cx, ground, r, seed, n_strands, t, frame, skip=(), trunk_h=None, sway_amp=1.0, lens=None):
    d = ImageDraw.Draw(img)
    trunk_h = trunk_h or round(r * 1.5)
    cy = ground - trunk_h - r // 2
    rect(d, (cx - 2, cy, cx + 2, ground), '#6b4a30', '#3e2a1c')
    d.line((cx, cy + r // 2, cx - r // 2, cy - 2), fill='#6b4a30')
    tree_crown(img, cx, cy, r, seed)
    rng = random.Random(seed + 1)
    tops = []
    for k in range(n_strands):
        x = round(cx - r * 0.9 + (2 * r * 0.9) * (k + 0.5) / n_strands + rng.uniform(-1, 1))
        y = round(cy + r * 0.55 + rng.uniform(-2, 2) - abs(x - cx) * 0.25)
        ln = rng.randint(*lens) if lens else rng.randint(max(4, r // 2), max(6, r))
        tops.append((x, y, ln))
        if k in skip:
            continue
        sw = sway_amp * math.sin(t * 2.3 + k * 1.7)
        strand(img, (x, y), ln, sway=sw)
    return tops, cy


def calendar(img, box, page, flip_u=0.0, circle=0.0):
    """Taco de almanaque: mes chico y día grande. page: 0=MAR 30, 1=MAR 31, 2=ABR 1. flip_u: hoja que se levanta."""
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = box
    rect(d, (x0, y0, x1, y1), '#e9e2cc', INK)
    rect(d, (x0, y0, x1, y0 + 4), RED, INK)
    d.point(((x0 + x1) // 2, y0 + 2), fill=INK)
    pages = (('MAR', '30'), ('MAR', '31'), ('ABR', '1'))
    mon, day = pages[min(page, 2)]
    cx = (x0 + x1) // 2
    w, _ = text_size(mon, 1, G)
    draw_label(d, (cx - w // 2, y0 + 7), mon, '#6b6252', 1, False, G)
    w, _ = text_size(day, 2, G)
    draw_label(d, (cx - w // 2, y0 + 17), day, RED if page >= 2 else INK, 2, False, G)
    if circle > 0 and page >= 2:
        n = int(18 * circle)
        for k in range(n):
            a = k / 18 * 2 * math.pi - 1.2
            img.putpixel((round(cx + 9 * math.cos(a)), round(y0 + 24 + 10 * math.sin(a))), hex_rgb(RED))
    if flip_u > 0:                    # la hoja de arriba se levanta y se va (de abajo hacia arriba)
        hh = round((y1 - y0 - 5) * (1 - ease(flip_u)))
        if hh > 0:
            rect(d, (x0, y0 + 5, x1, y0 + 5 + hh), '#f4eedc', INK)
            d.line((x0 + 1, y0 + 5 + hh, x1 - 1, y0 + 5 + hh), fill='#b8ad92')


# ---------------------------------------------------------------- living (casa de 1957)
TVB = (14, 112, 86, 206)       # mueble-tele de madera
SCR = (21, 119, 65, 157)       # pantalla
BTN = (76, 150)                # botón de encendido
KNOB = (76, 131)
CAL = (124, 126, 148, 160)     # almanaque en la pared
ARTHUR_TV = (50.0, HIP_Y)      # parado junto a la tele, mira a la izquierda (x lógico 100)
FIRE_X = None


def room_bg():
    if 'room' in _cache:
        return _cache['room'].copy()
    img = Image.new('RGB', (W, H), WALL)
    px = img.load()
    d = ImageDraw.Draw(img)
    for x in range(0, W, 12):                # empapelado a rayas con florcitas
        d.line((x, 0, x, FLOOR - 1), fill=WALL_L)
        for y in range(6 + (x // 12 % 2) * 9, FLOOR - 30, 18):
            d.point((x + 6, y), fill='#6a5a80')
    rect(d, (0, FLOOR - 14, W - 1, FLOOR - 1), WOOD_D)    # zócalo
    d.line((0, FLOOR - 14, W - 1, FLOOR - 14), fill=WOOD_L)
    rect(d, (0, FLOOR, W - 1, H - 1), CARPET)
    d.line((0, FLOOR, W - 1, FLOOR), fill='#8b6a5a')
    rng = random.Random(3)
    for _ in range(120):
        d.point((rng.randrange(W), rng.randrange(FLOOR + 2, H)), fill=CARPET_L)
    # ventana con cortinas (noche)
    wx0, wy0, wx1, wy1 = 104, 34, 168, 96
    rect(d, (wx0 - 3, wy0 - 3, wx1 + 3, wy1 + 3), WOOD_D)
    rect(d, (wx0, wy0, wx1, wy1), '#141b30')
    for i in range(12):
        px[wx0 + 3 + (i * 19) % 58, wy0 + 3 + (i * 13) % 30] = hex_rgb('#8f94b5' if i % 3 else CREAM)
    for bx, bh in ((106, 18), (118, 26), (132, 14), (144, 22), (156, 16)):
        rect(d, (bx, wy1 - bh, bx + 10, wy1), '#1f2640')
        d.polygon([(bx, wy1 - bh), (bx + 5, wy1 - bh - 5), (bx + 10, wy1 - bh)], fill='#1f2640')
        d.point((bx + 4, wy1 - bh + 6), fill='#d8c27a')
    d.line(((wx0 + wx1) // 2, wy0, (wx0 + wx1) // 2, wy1), fill=WOOD_D)
    for cx0, cx1 in ((wx0 - 6, wx0 + 8), (wx1 - 8, wx1 + 6)):
        rect(d, (cx0, wy0 - 6, cx1, wy1 + 10), '#8e3b46', '#5e2530')
        for x in range(cx0 + 2, cx1, 4):
            d.line((x, wy0 - 5, x, wy1 + 9), fill='#a54a55')
    rect(d, (wx0 - 10, wy0 - 9, wx1 + 10, wy0 - 7), WOOD)
    # cuadrito con un paisaje
    rect(d, (152, 112, 172, 128), WOOD_D)
    rect(d, (154, 114, 170, 126), '#6f8fa8')
    d.polygon([(154, 126), (160, 118), (166, 126)], fill='#4f6b52')
    # mueble-tele (consola de 1957)
    rect(d, TVB, WOOD, INK)
    d.line((TVB[0] + 1, TVB[1] + 1, TVB[2] - 1, TVB[1] + 1), fill=WOOD_L)
    rect(d, (SCR[0] - 3, SCR[1] - 3, SCR[2] + 3, SCR[3] + 3), BEZEL)
    for y in range(166, 200, 3):                       # parlante
        d.line((21, y, 66, y), fill=WOOD_D)
    rect(d, (70, 124, 82, 200), WOOD_D)
    for lx in (18, 80):
        d.line((lx, 206, lx, 202), fill=INK)
    d.line((48, TVB[1], 36, 86), fill='#c7cbd2')     # antena "orejas de conejo"
    d.line((52, TVB[1], 66, 88), fill='#c7cbd2')
    rect(d, (45, TVB[1] - 3, 55, TVB[1]), '#3b3f48')
    d.point((36, 86), fill=WHITE)
    d.point((66, 88), fill=WHITE)
    _cache['room'] = img
    return img.copy()


def tv_controls(img, pressed=False, on=True):
    d = ImageDraw.Draw(img)
    px_circle(img, KNOB[0], KNOB[1], 4, fill='#c9c2b2', outline=INK)
    px_line(img, KNOB[0], KNOB[1], KNOB[0] + 2, KNOB[1] - 3, INK)
    bx, by = BTN
    rect(d, (bx - 3, by - 2 + (1 if pressed else 0), bx + 3, by + 2), TEAL if on else '#8a3a30', INK)
    d.point((bx, 158), fill='#e7b94c' if on else '#3b2818')


def screen_tree(img, box, t, frame):
    """Lo que muestra la pantalla al principio: un árbol con espaguetis colgando."""
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(img)
    rect(d, box, '#a9b7c9')
    for x in range(x0, x1 + 1):
        yy = y1 - 7 - round(2 * math.sin(x * 0.3))
        d.line((x, yy, x, y1), fill='#5d7a5a')
    px_circle(img, x1 - 8, y0 + 7, 3, fill='#f0f0e6')
    cx = (x0 + x1) // 2 - 2
    spaghetti_tree(img, cx, y1 - 6, 9, 5, 7, t, frame, trunk_h=10, sway_amp=0.8)


def screen_news(img, box, t, frame, wink=False, nod=0.0):
    """Estudio del noticiero en la pantalla chica: locutor serio de corbata y bandera británica."""
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(img)
    rect(d, box, '#7d8796')
    fx, fy = x1 - 17, y0 + 4                                   # bandera británica (Union Jack)
    rect(d, (fx, fy, fx + 13, fy + 8), '#2f4f8f')
    d.line((fx, fy, fx + 13, fy + 8), fill=WHITE)
    d.line((fx, fy + 8, fx + 13, fy), fill=WHITE)
    d.line((fx, fy, fx + 13, fy + 8), fill=RED)
    rect(d, (fx + 5, fy, fx + 8, fy + 8), WHITE)
    rect(d, (fx, fy + 3, fx + 13, fy + 5), WHITE)
    d.line((fx + 6, fy, fx + 6, fy + 8), fill=RED)
    d.line((fx + 7, fy, fx + 7, fy + 8), fill=RED)
    d.line((fx, fy + 4, fx + 13, fy + 4), fill=RED)
    rect(d, (x0, y1 - 7, x1, y1), '#4a4f58')                  # escritorio
    hx, hy = x0 + 16, y0 + 17 + round(nod)                    # busto del locutor
    d.polygon([(hx - 8, y1 - 7), (hx - 6, hy + 7), (hx + 6, hy + 7), (hx + 8, y1 - 7)], fill=SUIT)
    d.line((hx, hy + 7, hx, hy + 12), fill=RED)
    d.ellipse((hx - 6, hy - 6, hx + 6, hy + 6), fill=INK)
    d.ellipse((hx - 5, hy - 5, hx + 5, hy + 5), fill=WHITE)
    d.line((hx - 5, hy - 5, hx + 4, hy - 6), fill='#2b2a33')
    for ex in (-2, 2):
        d.line((hx + ex - 1, hy, hx + ex + 1, hy), fill=INK)
        if wink and ex == 2:
            d.line((hx + ex - 1, hy + 1, hx + ex + 1, hy + 1), fill=INK)
        else:
            d.point((hx + ex, hy + 1), fill=INK)
    if wink:
        d.line([(hx - 2, hy + 3), (hx - 1, hy + 4), (hx + 1, hy + 4), (hx + 2, hy + 3)], fill=INK)
    else:
        d.line((hx - 2, hy + 3, hx + 2, hy + 3), fill=INK)
    rect(d, (hx + 9, y1 - 13, hx + 10, y1 - 7), '#2b2f38')    # micrófono de mesa
    rect(d, (hx + 8, y1 - 16, hx + 11, y1 - 13), '#9aa0ab')
    FACE_BOXES.append((hx - 6, hy - 6, hx + 6, hy + 6))


def tv_screen(img, t, frame, mode, on_at=None, off_at=None, **kw):
    """Dibuja la pantalla de la tele del living (siempre en blanco y negro)."""
    d = ImageDraw.Draw(img)
    if mode == 'off' or (on_at is not None and t < on_at):
        rect(d, SCR, '#262a31')
        d.point((SCR[0] + 4, SCR[1] + 3), fill='#4b5160')
        return
    if mode == 'tree':
        screen_tree(img, SCR, t, frame)
    elif mode == 'news':
        screen_news(img, SCR, t, frame, **kw)
    if on_at is not None and t < on_at + 0.3:                 # la imagen aparece desde una línea
        u = ease(seg(t, on_at, on_at + 0.3))
        mid = (SCR[1] + SCR[3]) // 2
        hh = round((SCR[3] - SCR[1]) / 2 * u)
        for y in range(SCR[1], SCR[3] + 1):
            if abs(y - mid) > hh:
                d.line((SCR[0], y, SCR[2], y), fill='#262a31')
        d.line((SCR[0], mid, SCR[2], mid), fill=WHITE)
    if off_at is not None and t >= off_at:                    # se apaga en un punto blanco
        u = seg(t, off_at, off_at + 0.35)
        rect(d, SCR, '#262a31')
        cx, cy = (SCR[0] + SCR[2]) // 2, (SCR[1] + SCR[3]) // 2
        if u < 0.5:
            w = round((SCR[2] - SCR[0]) / 2 * (1 - u * 2))
            d.line((cx - w, cy, cx + w, cy), fill=WHITE)
        elif t < off_at + 1.0:
            img.putpixel((cx, cy), hex_rgb(WHITE))
            if (frame // 3) % 2:
                for p in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    img.putpixel(p, hex_rgb('#9aa0ab'))
    tint_bw(img, SCR, 0.2)


def arthur(cast, hip, t, look=-1, hands=None, lean=0.0, expr='neutral', feet=None, cap_lift=0, knees=None, blink=None):
    return cast.actor(hip, look=look, hands=hands, feet=feet, lean=lean, expr=expr, acc='arthur', knees=knees,
                      blink=blink_at(t) if blink is None else blink, cap_lift=cap_lift)


def shot_hook(t, frame):
    img = room_bg()
    btn = reach(ARTHUR_TV, -1, (BTN[0] + 2, BTN[1]))
    u_in, u_out = ease(seg(t, 0.12, T['press'])), ease(seg(t, T['press'] + 0.2, T['press'] + 0.55))
    right = blend_hand(blend_hand(IDLE_R, btn, u_in), IDLE_R, u_out)
    lean = -0.14 * pulse(t, T['lean_in'], T['lean_in'] + 0.35, T['cap_touch'] + 0.6, T['cap_touch'] + 1.0)
    cap = blend_hand(IDLE_L, CAP_HAND, pulse(t, T['cap_touch'] - 0.25, T['cap_touch'], T['cap_touch'] + 0.35, T['cap_touch'] + 0.65))
    expr = 'shock' if T['lean_in'] <= t < T['cap_touch'] + 0.9 else ('happy' if T['screen_on'] + 0.4 <= t < T['lean_in'] else 'neutral')
    tv_screen(img, t, frame, 'tree', on_at=T['screen_on'])
    tv_controls(img, pressed=T['press'] - 0.05 <= t <= T['press'] + 0.25, on=t >= T['press'])
    hanging_sign(img, t, T['sign_1957'], 112, '1957', scale=3, y_end=22)
    cast = Cast()
    arthur(cast, ARTHUR_TV, t, hands={'right': right, 'left': cap}, lean=lean, expr=expr,
           cap_lift=1 if cap[1] < -6 else 0)
    stage = cast.paste(img)
    return zoom_mix(stage, 44, 150, seg(t, T['zoom_tv'], T['zoom_tv'] + 0.9))


def shot_news(t, frame):
    img = room_bg()
    a, b = SH['news']
    nod = 1.0 * pulse(t, T['nod'], T['nod'] + 0.2, T['nod'] + 0.35, T['nod'] + 0.55)
    tv_screen(img, t, frame, 'news', nod=nod)
    tv_controls(img)
    page = (t >= T['flip1'] + 0.12) + (t >= T['flip2'] + 0.12)
    flip_u = 0.0
    for tf in (T['flip1'], T['flip2']):
        if tf - 0.02 <= t < tf + 0.3:
            flip_u = seg(t, tf, tf + 0.3)
    calendar(img, CAL, page, flip_u if t < T['flip2'] + 0.3 else 0.0, circle=seg(t, T['circle'], T['circle'] + 0.4))
    cast = Cast()
    hip, feet = W_NEWS.at(t)
    look = -1 if t < T['turn_cal'] or t >= T['look_tv'] else 1
    hands = None
    if t >= W_NEWS.t1:
        bottom = reach(hip, 1, (CAL[0] + 6, CAL[3] - 4))
        top = reach(hip, 1, (CAL[0] + 6, CAL[1] + 6))
        hand = IDLE_R
        for tf in (T['flip1'], T['flip2']):
            if tf - 0.35 <= t < tf + 0.35:
                hand = blend_hand(blend_hand(IDLE_R, bottom, ease(seg(t, tf - 0.35, tf - 0.05))), top, ease(seg(t, tf, tf + 0.3)))
        if T['flip1'] + 0.35 <= t < T['flip2'] - 0.35:
            hand = blend_hand(top, IDLE_R, ease(seg(t, T['flip1'] + 0.35, T['flip1'] + 0.6)))
        if t >= T['flip2'] + 0.35:
            hand = blend_hand(top, IDLE_R, ease(seg(t, T['flip2'] + 0.35, T['flip2'] + 0.65)))
        if look == -1:
            hand = IDLE_R
        hands = {'right': hand}
    expr = 'happy' if T['circle'] <= t < T['look_tv'] else ('neutral' if t < T['look_tv'] else 'shock')
    arthur(cast, hip, t, look=look, hands=hands, feet=feet, expr=expr,
           knees={'left': -look, 'right': -look} if W_NEWS.t0 < t < W_NEWS.t1 else None)
    stage = cast.paste(img)
    return zoom_mix(stage, 44, 140, 1 - seg(t, a + 0.75, a + 1.35))


# ---------------------------------------------------------------- escenas transmitidas (dentro del marco de la tele)
TV_SCREEN_FULL = (8, 10, 171, 197)


def tv_frame(img, t, frame):
    """Marco de madera del televisor alrededor de la imagen transmitida (la banda del subtítulo queda abajo)."""
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = TV_SCREEN_FULL
    rect(d, (0, 0, W - 1, y0 - 1), WOOD)
    rect(d, (0, y1 + 1, W - 1, BAND[1] - 1), WOOD)
    rect(d, (0, 0, x0 - 1, BAND[1] - 1), WOOD)
    rect(d, (x1 + 1, 0, W - 1, BAND[1] - 1), WOOD)
    rect(d, (0, BAND[3] + 1, W - 1, H - 1), WOOD_D)                # el mueble sigue debajo de la banda
    for y in range(BAND[3] + 8, H, 9):
        d.line((0, y, W - 1, y), fill='#4a3020')
    d.rectangle((x0 - 2, y0 - 2, x1 + 2, y1 + 2), outline=BEZEL)
    d.rectangle((x0 - 1, y0 - 1, x1 + 1, y1 + 1), outline='#2b2f38')
    for (cx, cy) in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):       # esquinas redondeadas del tubo
        d.point((cx, cy), fill='#2b2f38')
    d.line((1, 1, W - 2, 1), fill=WOOD_L)
    for x in range(14, 90, 4):                                      # parlante
        d.line((x, y1 + 6, x, y1 + 17), fill=WOOD_D)
    for kx in (132, 152):
        px_circle(img, kx, y1 + 11, 5, fill='#c9c2b2', outline=INK)
        px_line(img, kx, y1 + 11, kx + 2, y1 + 7, INK)
    d.point((112, y1 + 11), fill=GOLD if (frame // 12) % 2 else '#b8862e')


def broadcast(img):
    tint_bw(img, TV_SCREEN_FULL, 0.25)


def alps_bg(t):
    key = 'alps'
    if key not in _cache:
        img = Image.new('RGB', (W, H), '#9cc0d8')
        bayer_gradient(img, 0, 120, hex_rgb('#7fa9c8'), hex_rgb('#cfe0e8'))
        d = ImageDraw.Draw(img)
        for (px0, top, px1, col) in ((-20, 46, 80, '#7d8aa0'), (40, 30, 150, '#6f7d94'), (110, 52, 200, '#8592a8')):
            mid = (px0 + px1) // 2
            d.polygon([(px0, 130), (mid, top), (px1, 130)], fill=col, outline='#5a6478')
            d.polygon([(mid - 10, top + 12), (mid, top), (mid + 10, top + 12), (mid + 4, top + 10), (mid - 3, top + 14)],
                      fill='#f2f4f6')
        rect(d, (0, 128, W - 1, H - 1), '#5f8f4e')
        for x in range(W):
            y = round(128 + 3 * math.sin(x * 0.07))
            d.line((x, y, x, 140), fill='#6f9f58')
        rng = random.Random(9)
        for _ in range(150):
            d.point((rng.randrange(W), rng.randrange(140, BFLOOR + 10)), fill='#7fb062')
        for x0 in (130, 150):                                       # chalet a lo lejos
            pass
        rect(d, (150, 112, 168, 128), '#8a5a3a', INK)
        d.polygon([(147, 112), (159, 102), (171, 112)], fill='#5a3a2a', outline=INK)
        rect(d, (157, 118, 161, 128), '#3e2a1c')
        _cache[key] = img
    return _cache[key].copy()


TREE1 = dict(cx=42, ground=BFLOOR, r=20, seed=11, n=9, trunk_h=92, lens=(22, 30))
FARMER = (36.0, BHIP_Y)       # x lógico 72, mira al árbol (izquierda) y después a la canasta
WIFE = (54.0, BHIP_Y)         # x lógico 108, sostiene la canasta, mira a la izquierda
PULLED = (5, 7)               # fideos que se cosechan


def basket(img, center, n_in):
    d = ImageDraw.Draw(img)
    cx, cy = round(center[0]), round(center[1])
    d.polygon([(cx - 9, cy - 1), (cx + 9, cy - 1), (cx + 7, cy + 8), (cx - 7, cy + 8)], fill='#a8783e', outline='#6b4a24')
    for x in range(cx - 7, cx + 8, 3):
        d.line((x, cy, x + (1 if x < cx else -1), cy + 7), fill='#8a5f2e')
    d.line((cx - 8, cy + 3, cx + 8, cy + 3), fill='#c9955a')
    for k in range(n_in):                                             # fideos cosechados asomando
        for j in range(4):
            x = cx - 6 + k * 5 + j
            img.putpixel((x, cy - 1 - (j % 2)), hex_rgb(PASTA))
            img.putpixel((x, cy - 2 + (j % 2)), hex_rgb(PASTA_D))


def shot_harvest(t, frame):
    img = alps_bg(t)
    tr = TREE1
    pulled_now = [k for k, tp in zip(PULLED, (T['pull1'], T['pull2'])) if t >= tp - 0.02]
    tops, crown_y = spaghetti_tree(img, tr['cx'], tr['ground'], tr['r'], tr['seed'], tr['n'], t, frame, skip=pulled_now,
                                   trunk_h=tr['trunk_h'], lens=tr['lens'])
    spaghetti_tree(img, 150, BFLOOR - 20, 14, 21, 6, t, frame, trunk_h=12)
    cast = Cast()
    # canasta en las manos de la cosechadora
    wife_hands = {'left': (6.5, 7.0), 'right': (8.5, 7.0)}
    pw = cast.actor(WIFE, look=-1, hands=wife_hands, expr='happy' if t >= T['drop1'] else 'neutral', acc='farmwife',
                    blink=blink_at(t, 1.1))
    bpos = hand_xy(pw, 'left')
    bcenter = (bpos[0] - 1, bpos[1] + 2)
    hand = IDLE_R
    look = -1
    held = None
    for k, (tp, td) in zip(PULLED, ((T['pull1'], T['drop1']), (T['pull2'], T['drop2']))):
        x, y, ln = tops[k]
        grip = (x, y + ln - 2)
        drop = (bcenter[0], bcenter[1] - 10)
        if tp - 0.4 <= t < td + 0.3:
            if t < tp:
                look = -1
                hand = blend_hand(IDLE_R, reach(FARMER, -1, grip), ease(seg(t, tp - 0.4, tp - 0.05)))
            elif t < td - 0.3:
                look = -1 if t < tp + 0.25 else 1
                g2 = (grip[0], grip[1] + 4)
                if look == -1:
                    hand = blend_hand(reach(FARMER, -1, grip), reach(FARMER, -1, g2), ease(seg(t, tp, tp + 0.2)))
                else:
                    hand = blend_hand(reach(FARMER, 1, (grip[0] + 14, grip[1] + 6)), reach(FARMER, 1, drop),
                                      ease(seg(t, tp + 0.25, td - 0.3)))
                held = k
            elif t < td:
                look = 1
                hand = reach(FARMER, 1, drop)
                held = k
            else:
                look = 1
                hand = blend_hand(reach(FARMER, 1, drop), IDLE_R, ease(seg(t, td, td + 0.3)))
    if t >= T['drop2'] + 0.3:
        look = 1
    pf = cast.actor(FARMER, look=look, hands={'right': hand}, expr='happy' if t >= T['drop1'] - 0.1 else 'neutral',
                    acc='farmer', blink=blink_at(t, 0.4))
    stage = cast.paste(img)
    n_in = (t >= T['drop1']) + (t >= T['drop2'])
    basket(stage, bcenter, n_in + 1)
    if held is not None:
        hx, hy = hand_xy(pf, 'right')
        tp = T['pull1'] if held == PULLED[0] else T['pull2']
        if t < tp + 0.25:   # todavía colgado de la rama: el fideo se estira desde la rama hasta la mano
            x, y, ln = tops[held]
            px_line(stage, x, y, round(hx), round(hy), PASTA)
            px_line(stage, x + 1, y, round(hx) + 1, round(hy), PASTA_D)
        else:
            held_strand(stage, (hx, hy), 12)
    # cae a la canasta
    for k, td in zip(PULLED, (T['drop1'], T['drop2'])):
        if td <= t < td + 0.2:
            v = seg(t, td, td + 0.2)
            strand(stage, (round(bcenter[0]), round(lerp(bcenter[1] - 12, bcenter[1] - 4, v))), round(lerp(10, 3, v)))
    tv_frame(stage, t, frame)
    broadcast(stage)
    return stage


# locutor en el estudio, con micrófono de pie y pizarrón
ANN0 = (24.0, BHIP_Y)
BOARDB = (94, 74, 168, 140)
MICP = (30, 121)
POINTER_L = 34


def studio_bg():
    if 'studio' in _cache:
        return _cache['studio'].copy()
    img = Image.new('RGB', (W, H), '#3a3f4c')
    d = ImageDraw.Draw(img)
    for x in range(0, W, 6):                                         # cortinado del estudio
        d.line((x, 0, x, BFLOOR - 1), fill='#454b5a')
        d.line((x + 3, 0, x + 3, BFLOOR - 1), fill='#30343f')
    rect(d, (0, BFLOOR, W - 1, H - 1), '#2a2d35')
    d.line((0, BFLOOR, W - 1, BFLOOR), fill='#5a606e')
    for x in range(0, W, 16):
        d.line((x, BFLOOR + 1, x - 6, BFLOOR + 10), fill='#33363f')
    # foco del estudio
    rect(d, (14, 14, 40, 24), '#2b2f38', INK)
    d.polygon([(16, 24), (38, 24), (60, 64), (0, 64)], fill='#474d5c')
    # micrófono de pie
    d.line((MICP[0], MICP[1] + 4, MICP[0], BFLOOR), fill='#2b2f38')
    d.line((MICP[0] - 5, BFLOOR, MICP[0] + 5, BFLOOR), fill='#2b2f38')
    rect(d, (MICP[0] - 2, MICP[1] - 3, MICP[0] + 2, MICP[1] + 4), '#9aa0ab', INK)
    # pizarrón con patas y repisa
    x0, y0, x1, y1 = BOARDB
    d.line((x0 + 6, y1, x0 + 2, BFLOOR), fill=WOOD_D)
    d.line((x1 - 6, y1, x1 - 2, BFLOOR), fill=WOOD_D)
    rect(d, (x0 - 3, y0 - 3, x1 + 3, y1 + 3), WOOD, INK)
    rect(d, (x0, y0, x1, y1), BOARD)
    rng = random.Random(2)
    for _ in range(40):
        d.point((rng.randrange(x0, x1), rng.randrange(y0, y1)), fill=BOARD_D)
    rect(d, (x0 - 4, y1 + 3, x1 + 4, y1 + 5), WOOD_D, INK)
    _cache['studio'] = img
    return img.copy()


def weevil(img, x, y, frame, col='#7a4a32', alpha=1.0, walking=True):
    """Gorgojo: cuerpo ovalado, trompa larga, antenas y seis patitas."""
    if alpha <= 0:
        return
    d = ImageDraw.Draw(img)
    x, y = round(x), round(y)
    if alpha < 1 and (frame + x) % 2:
        d.point((x, y), fill=col)
        d.point((x - 2, y + 1), fill=col)
        return
    d.ellipse((x - 4, y - 2, x + 3, y + 2), fill=col, outline='#3e2418')
    d.line((x + 3, y, x + 7, y + 2), fill='#3e2418')
    d.line((x + 5, y + 1, x + 6, y - 2), fill='#3e2418')
    ph = (frame // 3) % 2 if walking else 0
    for k, lx in enumerate((-3, -1, 1)):
        dy = 1 if (k + ph) % 2 else 0
        d.line((x + lx, y + 2, x + lx - 1, y + 4 - dy), fill='#3e2418')
    d.point((x - 1, y - 1), fill='#a8704e')


def board_drawings(img, t, frame):
    """Dibujos de tiza: sol tibio, nieve que se derrite, el gorgojo que se va y la cosecha que crece."""
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = BOARDB
    gy = y1 - 12
    d.line((x0 + 4, gy, x1 - 4, gy), fill=CHALK)
    # arbolito de tiza a la derecha, con fideos que se multiplican al final
    tx = x1 - 18
    d.line((tx, gy, tx, gy - 22), fill=CHALK)
    px_circle(img, tx, gy - 30, 10, outline=CHALK)
    n = 4 + round(6 * ease(seg(t, T['harvest_grow'], T['harvest_grow'] + 0.8)))
    for k in range(n):
        sx = tx - 8 + round(16 * (k + 0.5) / n)
        sy = gy - 24 + abs(sx - tx) // 3
        strand(img, (sx, sy), 5 + (k % 3), col=PASTA, shade=BOARD_D)
    # sol tibio (aparece con el primer toque del puntero)
    sun = (x0 + 16, y0 + 14)
    if t >= T['tap1']:
        r = round(2 + 4 * ease(seg(t, T['tap1'], T['tap1'] + 0.3)))
        px_circle(img, sun[0], sun[1], r, fill='#e7c96a', outline=CHALK)
        if t >= T['melt']:
            for k in range(8):
                a = k * math.pi / 4 + t * 0.8
                px_line(img, round(sun[0] + 8 * math.cos(a)), round(sun[1] + 8 * math.sin(a)),
                        round(sun[0] + 10 * math.cos(a)), round(sun[1] + 10 * math.sin(a)), '#e7c96a')
    # nieve sobre el suelo que se derrite con el invierno suave
    m = ease(seg(t, T['melt'], T['melt'] + 0.9))
    for k, sx in enumerate((x0 + 12, x0 + 26, x0 + 40)):
        r = round(5 * (1 - m))
        if r > 0:
            d.pieslice((sx - r, gy - r, sx + r, gy + r), 180, 360, fill=WHITE, outline=CHALK)
        elif t < T['melt'] + 1.4:
            d.line((sx - 3, gy + 1, sx + 3, gy + 1), fill='#9fc6e0')
    for k, td in enumerate((T['melt'] + 0.2, T['melt'] + 0.55)):     # gotitas
        if td <= t < td + 0.35:
            v = seg(t, td, td + 0.35)
            img.putpixel((x0 + 12 + 14 * k, round(gy - 3 + 4 * v)), hex_rgb('#9fc6e0'))
    # gorgojo: aparece con el segundo toque, camina hacia el borde y desaparece
    if t >= T['tap2']:
        wx = lerp(x0 + 32, x1 - 30, ease(seg(t, T['tap2'] + 0.1, T['bug_gone'] - 0.2)))
        alpha = 1.0 if t < T['bug_gone'] - 0.3 else (0.5 if t < T['bug_gone'] else 0.0)
        weevil(img, wx, gy - 4, frame, alpha=alpha, walking=t < T['bug_gone'] - 0.2)
        if T['bug_gone'] <= t < T['bug_gone'] + 0.3:
            sparkle(img, x1 - 30, gy - 4, 2 + (frame % 2), CHALK)
        if t >= T['tap3']:              # el lugar vacío con una cruz roja y el nombre escrito en tiza
            cx, cy = x1 - 30, gy - 4
            for k in range(-4, 5, 2):
                img.putpixel((cx + k, cy + 3), hex_rgb(CHALK))
            u = ease(seg(t, T['tap3'], T['tap3'] + 0.25))
            if u > 0:
                px_line(img, cx - 5, cy - 5, round(cx - 5 + 10 * u), round(cy - 5 + 10 * u), RED)
            if t >= T['tap3'] + 0.2:
                px_line(img, cx + 5, cy - 5, cx - 5, cy + 5, RED)
            if t >= T['tap3'] + 0.3:
                w, _ = text_size('GORGOJO', 1, G)
                bx = x0 + 6
                draw_label(d, (bx, y1 - 9), 'GORGOJO', CHALK, 1, False, G)
                TEXT_BOXES.append((bx, y1 - 9, bx + w, y1 - 2))


def pointer_tip_target(t):
    """Dónde apoya la punta del puntero (sol, nieve, gorgojo) y cuánto falta para el contacto."""
    x0, y0, x1, y1 = BOARDB
    gy = y1 - 12
    targets = [(T['tap1'], (x0 + 16, y0 + 14)), (T['tap2'], (x0 + 32, gy - 5)), (T['tap3'], (x1 - 30, gy - 5))]
    cur = targets[0]
    for tt, p in targets:
        if t >= tt - 0.4:
            cur = (tt, p)
    tt, p = cur
    away = 1 - ease(seg(t, tt - 0.4, tt)) + ease(seg(t, tt + 0.15, tt + 0.45)) * 0.6
    return p, away


def shot_announcer(t, frame):
    img = studio_bg()
    a, b = SH['announcer']
    board_drawings(img, t, frame)
    cast = Cast()
    hip, feet = W_ANN.at(t)
    look = -1 if t < W_ANN.t0 - 0.1 else 1
    hands = {}
    lean = 0.0
    if t < W_ANN.t0:
        tie_pt = (-3.0, 3.0)    # mano en la corbata ("respetado")
        hands['right'] = blend_hand(IDLE_R, tie_pt, pulse(t, T['tie'] - 0.25, T['tie'], T['tie'] + 0.3, T['tie'] + 0.6))
        lean = 0.1 * pulse(t, T['mic'] - 0.2, T['mic'] + 0.1, W_ANN.t0 - 0.5, W_ANN.t0 - 0.2)
    held = t >= W_ANN.t1 + 0.1
    pick = (BOARDB[0] + 8, BOARDB[3] + 3)
    if W_ANN.t1 - 0.1 <= t < W_ANN.t1 + 0.1:
        hands['right'] = blend_hand(IDLE_R, reach(hip, 1, pick), ease(seg(t, W_ANN.t1 - 0.1, W_ANN.t1 + 0.1)))
    tip = None
    if held:
        S = ((hip[0]) * 2, (hip[1] - 12) * 2)
        p, away = pointer_tip_target(t)
        lift = ease(seg(t, W_ANN.t1 + 0.1, W_ANN.t1 + 0.4))
        dx, dy = p[0] - S[0], p[1] - S[1]
        dist = math.hypot(dx, dy)
        ux, uy = dx / dist, dy / dist
        r = dist - POINTER_L - 4 * away
        if not 6 <= r <= 28.5:
            raise ValueError(f'Puntero fuera del alcance del brazo: r={r:.1f} en t={t:.2f}')
        hand = (S[0] + ux * r, S[1] + uy * r)
        tip = (hand[0] + ux * POINTER_L, hand[1] + uy * POINTER_L)
        h_off = ((hand[0] / 2 - hip[0]), hand[1] / 2 - (hip[1] - 12))
        hands['right'] = blend_hand(reach(hip, 1, pick), h_off, lift)
        if lift < 1:
            tip = None
    expr = 'neutral'
    if T['tap3'] <= t:
        expr = 'sad' if t < T['harvest_grow'] else 'happy'
    p = cast.actor(hip, look=look, hands=hands or None, feet=feet, lean=lean, expr=expr, acc='announcer',
                   blink=blink_at(t, 0.8), knees={'left': -look, 'right': -look} if W_ANN.t0 < t < W_ANN.t1 else None)
    stage = cast.paste(img)
    d = ImageDraw.Draw(stage)
    hx, hy = hand_xy(p, 'right')
    if held:
        if tip is None:      # recién levantado: puntero horizontal en la mano
            tip = (hx + POINTER_L, hy)
        px_line(stage, round(hx), round(hy), round(tip[0]), round(tip[1]), '#c9a46a')
        stage.putpixel((round(tip[0]), round(tip[1])), hex_rgb(WHITE))
    else:
        d.line((BOARDB[0] + 2, BOARDB[3] + 2, BOARDB[0] + 2 + POINTER_L, BOARDB[3] + 2), fill='#c9a46a')
    stage = zoom_mix(stage, 128, 118, seg(t, T['tap1'] - 0.35, T['tap1'] + 0.25) - seg(t, T['harvest_grow'] + 0.1, T['harvest_grow'] + 0.6))
    tv_frame(stage, t, frame)
    broadcast(stage)
    return stage


# ---------------------------------------------------------------- 8 millones de espectadores (calle de noche)


def street_bg(frame):
    img = Image.new('RGB', (W, H), '#0e1426')
    bayer_gradient(img, 0, 120, hex_rgb('#0b1022'), hex_rgb('#1f2748'))
    d = ImageDraw.Draw(img)
    rng = random.Random(41)
    for i in range(40):
        x, y = rng.randrange(W), rng.randrange(0, 70)
        if (frame // 6 + i) % 9:
            d.point((x, y), fill='#8f94b5' if i % 3 else CREAM)
    rows = ((70, 92, '#26203a', '#3a2f4f', 16, 11), (96, 128, '#2c2540', '#4a3b52', 21, 8), (140, 206, '#342b46', '#5a4060', 28, 6))
    for (top, bottom, wall, roof, step, n) in rows:
        for i in range(n + 1):
            x0 = -6 + i * step
            rect(d, (x0, top, x0 + step - 1, bottom), wall, INK)
            d.polygon([(x0, top), (x0 + step // 2, top - step // 3), (x0 + step - 1, top)], fill=roof, outline=INK)
            rect(d, (x0 + step - 6, top - step // 3 - 2, x0 + step - 3, top - 2), '#4a3b52')   # chimenea
        rect(d, (0, bottom, W - 1, bottom + 1), '#1a1626')
    rect(d, (0, 206, W - 1, H - 1), '#23232c')
    d.line((0, 206, W - 1, 206), fill='#5a5a66')
    for x in range(4, W, 24):
        rect(d, (x, 212, x + 10, 213), '#3a3a46')
    rect(d, (150, 150, 152, 206), '#2b2f38')            # farol
    rect(d, (147, 144, 155, 150), '#e7c96a', INK)
    return img


def window_glow(img, w, t, frame):
    d = ImageDraw.Draw(img)
    x, y, ww, hh = w['x'], w['y'], w['w'], w['h']
    if t < w['on']:
        rect(d, (x, y, x + ww - 1, y + hh - 1), '#141826')
        return
    u = seg(t, w['on'], w['on'] + 0.2)
    col = TV_GLOW[(frame // 4 + x) % 3] if u >= 1 else TV_GLOW[2]
    rect(d, (x, y, x + ww - 1, y + hh - 1), col)
    if ww >= 6:
        d.line((x, y + hh // 2, x + ww - 1, y + hh // 2), fill='#5a6a8a')
        d.line((x + ww // 2, y, x + ww // 2, y + hh - 1), fill='#5a6a8a')
        if w['row'] == 0:                       # silueta del espectador mirando la tele
            d.ellipse((x + 1, y + hh - 5, x + 3, y + hh - 3), fill='#1e2438')
            d.line((x + 2, y + hh - 3, x + 2, y + hh - 1), fill='#1e2438')


def shot_viewers(t, frame):
    img = street_bg(frame)
    for w in WINDOWS:
        window_glow(img, w, t, frame)
    hanging_sign(img, t, T['sign_8m'], 90, '8.000.000', scale=2, y_end=24)
    first = WINDOWS[_order[0]]
    cx, cy = first['x'] + 9, first['y'] + 4
    a, b = SH['viewers']
    return zoom_mix(img, cx, cy + 20, 1 - seg(t, a + 0.2, a + 1.6))


# ---------------------------------------------------------------- mesa del té y lata de espaguetis


TABLE_Y = 172
ARTHUR_TABLE = (40.0, HIP_Y)      # x lógico 80, detrás de la mesa


def table_front(img, x0=26, x1=150, cloth=True):
    d = ImageDraw.Draw(img)
    rect(d, (x0, TABLE_Y, x1, TABLE_Y + 4), '#efe9d8' if cloth else WOOD, INK)
    if cloth:
        for x in range(x0 + 2, x1, 6):
            d.point((x, TABLE_Y + 2), fill='#c45a4a')
        rect(d, (x0, TABLE_Y + 5, x1, TABLE_Y + 16), '#e2dac4', INK)
        for x in range(x0 + 3, x1, 6):
            d.line((x, TABLE_Y + 6, x, TABLE_Y + 15), fill='#d4ccb4')
    for lx in (x0 + 6, x1 - 6):
        rect(d, (lx - 1, TABLE_Y + 16, lx + 1, FLOOR), WOOD_D, INK)


def teapot(img, handle, tilt=0.0):
    """Tetera agarrada por el asa: el cuerpo y el pico giran alrededor de la mano."""
    hx, hy = handle
    ca, sa = math.cos(tilt), math.sin(tilt)

    def R(dx, dy):
        return (round(hx + dx * ca - dy * sa), round(hy + dx * sa + dy * ca))
    d = ImageDraw.Draw(img)
    body = [R(dx, dy) for dx, dy in ((-3, -4), (-11, -5), (-14, -1), (-14, 3), (-11, 6), (-3, 6), (-1, 3), (-1, -1))]
    body = [(round(hx - (hx - x)), y) for x, y in body]
    d.polygon(body, fill='#e9e2d4', outline=INK)
    spout = [R(-14, 1), R(-19, -3), R(-20, -4)]
    d.line(spout, fill=INK, width=1)
    d.line([R(-14, 2), R(-19, -2)], fill='#e9e2d4')
    d.line([R(-1, -2), R(1, -1), R(1, 3), R(-1, 4)], fill=INK)
    d.line([R(-10, -6), R(-5, -6)], fill=INK)
    d.point(R(-7, -7), fill=INK)
    d.line([R(-12, 1), R(-4, 1)], fill='#5a7ab0')
    return R(-20, -4)


def cup(img, x, y, fill=0.0):
    d = ImageDraw.Draw(img)
    d.polygon([(x - 4, y - 5), (x + 4, y - 5), (x + 3, y), (x - 3, y)], fill='#f4f0e6', outline=INK)
    d.line((x + 4, y - 4, x + 6, y - 3), fill=INK)
    d.line((x + 6, y - 3, x + 4, y - 1), fill=INK)
    d.line((x - 6, y + 1, x + 6, y + 1), fill='#c7cbd2')
    if fill > 0:
        d.line((x - 3, y - 4, x + 3, y - 4), fill='#8a5a2a')


def spaghetti_tin(img, x, y, ang=0.0, label=True):
    """Lata de espaguetis con salsa (etiqueta roja con fideos dibujados)."""
    d = ImageDraw.Draw(img)
    x, y = round(x), round(y)
    if abs(ang) > 0.3:           # de costado: la mira
        rect(d, (x - 6, y - 4, x + 6, y + 4), TIN, INK)
        rect(d, (x - 4, y - 4, x + 4, y + 4), TOMATO)
        for k in range(3):
            d.line((x - 3, y - 2 + k * 2, x + 3, y - 1 + k * 2), fill=PASTA)
        return
    rect(d, (x - 5, y - 12, x + 5, y), TIN, INK)
    rect(d, (x - 5, y - 9, x + 5, y - 3), TOMATO)
    for k in range(2):
        d.line((x - 3, y - 8 + k * 3, x + 3, y - 7 + k * 3), fill=PASTA)
    d.line((x - 5, y - 12, x + 5, y - 12), fill='#e2e5ea')


def toast_rack(img, x, y):
    d = ImageDraw.Draw(img)
    d.line((x - 8, y, x + 8, y), fill='#9aa0ab')
    for k in range(3):
        rect(d, (x - 6 + k * 5, y - 9, x - 3 + k * 5, y - 1), '#d9a35a', '#8a5f2e')
    for k in range(4):
        d.line((x - 7 + k * 5, y - 10, x - 7 + k * 5, y), fill='#9aa0ab')


def qmark_pop(img, x, y, t, t0, scale=2, col=GOLD):
    if t < t0:
        return
    d = ImageDraw.Draw(img)
    s = scale
    y = y - round(3 * math.sin(min(1, (t - t0) / 0.25) * math.pi))
    w, h = text_size('?', s, G)
    draw_label(d, (x - w // 2, y), '?', col, s, True, G)
    TEXT_BOXES.append((x - w // 2, y, x - w // 2 + w + s, y + h + s))


POT_HANDLE = (62, 160)
CUP_XY = (40, 171)
TIN_XY = (70, 171)


def shot_pasta(t, frame):
    img = room_bg()
    tv_screen(img, t, frame, 'off')
    tv_controls(img, on=False)
    cast = Cast()
    hip = ARTHUR_TABLE
    # tetera: agarra el asa, levanta, inclina y sirve, vuelve a apoyar
    tp = T['pour']
    h_rest = reach(hip, -1, POT_HANDLE)
    h_up = reach(hip, -1, (POT_HANDLE[0] - 2, POT_HANDLE[1] - 8))
    right = blend_hand(IDLE_R, h_rest, ease(seg(t, tp - 0.5, tp - 0.25)))
    right = blend_hand(right, h_up, ease(seg(t, tp - 0.2, tp))) if t >= tp - 0.2 else right
    if t >= tp + 0.55:
        right = blend_hand(h_up, h_rest, ease(seg(t, tp + 0.55, tp + 0.75)))
    if t >= tp + 0.8:
        right = blend_hand(h_rest, IDLE_R, ease(seg(t, tp + 0.8, tp + 1.05)))
    tilt = -0.55 * pulse(t, tp - 0.05, tp + 0.1, tp + 0.45, tp + 0.6)
    # lata: la levanta, la mira de costado, aparece el ?, la deja
    tu, tdn = T['tin_up'], T['tin_down']
    l_rest = reach(hip, -1, (TIN_XY[0], TIN_XY[1] - 6))
    l_up = reach(hip, -1, (TIN_XY[0] - 4, 140))
    left = blend_hand(IDLE_L, l_rest, ease(seg(t, tu - 0.3, tu - 0.05)))
    if t >= tu:
        left = blend_hand(l_rest, l_up, ease(seg(t, tu, tu + 0.3)))
    if t >= tdn - 0.35:
        left = blend_hand(l_up, l_rest, ease(seg(t, tdn - 0.35, tdn)))
    if t >= tdn + 0.05:
        left = blend_hand(l_rest, IDLE_L, ease(seg(t, tdn + 0.05, tdn + 0.3)))
    lean = 0.06 * pulse(t, T['qmark1'] - 0.1, T['qmark1'] + 0.15, tdn - 0.4, tdn - 0.2)
    expr = 'shock' if T['qmark1'] <= t < tdn else 'neutral'
    p = arthur(cast, hip, t, look=-1, hands={'right': right, 'left': left}, lean=lean, expr=expr)
    stage = cast.paste(img)
    table_front(stage)
    toast_rack(stage, 110, 171)
    cup(stage, *CUP_XY, fill=float(t >= tp + 0.2))
    hx, hy = hand_xy(p, 'right')
    holding_pot = tp - 0.25 <= t < tp + 0.8
    spout = teapot(stage, (round(hx), round(hy)) if holding_pot else POT_HANDLE, tilt if holding_pot else 0.0)
    if tp <= t < tp + 0.5 and holding_pot:            # chorro de té del pico a la taza
        px_line(stage, spout[0], spout[1] + 1, CUP_XY[0] + 1, CUP_XY[1] - 5, '#a0673a')
    lx, ly = hand_xy(p, 'left')
    if tu <= t < tdn:
        side = T['qmark1'] - 0.2 <= t < tdn - 0.3
        spaghetti_tin(stage, lx, ly + (0 if side else 6), ang=0.6 if side else 0.0)
    else:
        spaghetti_tin(stage, *TIN_XY)
    if T['qmark1'] <= t < tdn + 0.2:
        qmark_pop(stage, 80, 92, t, T['qmark1'])
    return zoom_mix(stage, 76, 150, 0.55)       # mesa a media distancia: tetera, taza y lata legibles


# ---------------------------------------------------------------- teléfono de disco y central telefónica
PHONE = (58, 170)                 # base del teléfono sobre la mesita
DIAL_C = (58, 165)
CRADLE = (58, 158)
ARTHUR_PHONE = (40.0, HIP_Y)
EAR = (1.5, -9.0)                 # mano con el tubo junto a la oreja (offset local al hombro)


def side_table(img):
    d = ImageDraw.Draw(img)
    rect(d, (36, 173, 84, 176), WOOD, INK)
    rect(d, (40, 177, 80, 186), WOOD_D, INK)
    for lx in (40, 80):
        d.line((lx, 186, lx, FLOOR), fill=INK)


def phone_base(img, dial_ang=0.0, handset_on=True):
    d = ImageDraw.Draw(img)
    x, y = PHONE
    d.polygon([(x - 11, y + 2), (x - 8, y - 9), (x + 8, y - 9), (x + 11, y + 2)], fill='#1c1d22', outline='#000000')
    px_circle(img, DIAL_C[0], DIAL_C[1], 5, fill='#d9d4c6', outline=INK)
    for k in range(8):
        a = k * 0.62 + 0.9 + dial_ang
        img.putpixel((round(DIAL_C[0] + 3.5 * math.cos(a)), round(DIAL_C[1] + 3.5 * math.sin(a))), hex_rgb(INK))
    img.putpixel(DIAL_C, hex_rgb(RED))
    d.line((x - 7, y - 11, x - 7, y - 9), fill='#000000')
    d.line((x + 7, y - 11, x + 7, y - 9), fill='#000000')
    if handset_on:
        handset(img, (x, y - 12), 0.0)


def handset(img, c, ang):
    """Tubo del teléfono: auricular y micrófono en las puntas, centro en la mano."""
    d = ImageDraw.Draw(img)
    ca, sa = math.cos(ang), math.sin(ang)

    def R(dx, dy):
        return (round(c[0] + dx * ca - dy * sa), round(c[1] + dx * sa + dy * ca))
    d.line([R(-8, 0), R(8, 0)], fill='#1c1d22', width=1)
    d.line([R(-8, 1), R(8, 1)], fill='#1c1d22', width=1)
    for e in (-9, 8):
        d.rectangle((min(R(e, -1)[0], R(e + 2, 2)[0]), min(R(e, -1)[1], R(e + 2, 2)[1]),
                     max(R(e, -1)[0], R(e + 2, 2)[0]), max(R(e, -1)[1], R(e + 2, 2)[1])), fill='#1c1d22')
    return R(-9, 2)


def curly_cord(img, a, b):
    n = 14
    for k in range(n + 1):
        u = k / n
        x = lerp(a[0], b[0], u)
        y = lerp(a[1], b[1], u) + 6 * math.sin(math.pi * u) + (1 if k % 2 else -1)
        img.putpixel((round(x), round(y)), hex_rgb('#2b2c33'))


def shot_dial(t, frame):
    img = room_bg()
    tv_screen(img, t, frame, 'off')
    tv_controls(img, on=False)
    side_table(img)
    cast = Cast()
    hip = ARTHUR_PHONE
    th = T['handset']
    grip = reach(hip, -1, (CRADLE[0] + 1, CRADLE[1]))
    right = blend_hand(IDLE_R, grip, ease(seg(t, th - 0.3, th)))
    if t >= th:
        right = blend_hand(grip, EAR, ease(seg(t, th + 0.05, th + 0.4)))
    # disco: dedo en un agujero, gira, suelta y vuelve (tic-tic-tic)
    dial_ang = 0.0
    left = IDLE_L
    for td, ang in ((T['dial1'], 2.4),):
        hole0 = (DIAL_C[0] - 3, DIAL_C[1] - 2)
        if td - 0.3 <= t < td + 0.95:
            if t < td:
                left = blend_hand(IDLE_L, reach(hip, -1, hole0), ease(seg(t, td - 0.3, td)))
            elif t < td + 0.45:
                u = ease(seg(t, td, td + 0.45))
                dial_ang = ang * u
                a0 = math.atan2(hole0[1] - DIAL_C[1], hole0[0] - DIAL_C[0]) + dial_ang
                fp = (DIAL_C[0] + 3.6 * math.cos(a0), DIAL_C[1] + 3.6 * math.sin(a0))
                left = reach(hip, -1, fp)
            else:
                v = seg(t, td + 0.5, td + 0.95)
                dial_ang = ang * (1 - v)
                a0 = math.atan2(hole0[1] - DIAL_C[1], hole0[0] - DIAL_C[0]) + ang
                fp = (DIAL_C[0] + 3.6 * math.cos(a0), DIAL_C[1] + 3.6 * math.sin(a0))
                left = blend_hand(reach(hip, -1, fp), IDLE_L,
                                  ease(seg(t, td + 0.45, td + 0.8)))
    lean = -0.08 * ease(seg(t, T['dial1'] - 0.3, T['dial1'])) + 0.08 * ease(seg(t, T['dial1'] + 1.0, T['dial1'] + 1.3))
    p = arthur(cast, hip, t, look=-1, hands={'right': right, 'left': left}, lean=lean,
               expr='happy' if t >= T['dial1'] + 1.0 else 'neutral')
    stage = cast.paste(img)
    phone_base(stage, dial_ang, handset_on=t < th)
    if t >= th:
        hx, hy = hand_xy(p, 'right')
        ang = lerp(0.0, 1.35, ease(seg(t, th + 0.05, th + 0.4)))
        end = handset(stage, (hx, hy), ang)
        curly_cord(stage, end, (PHONE[0] + 10, PHONE[1] - 2))
    return zoom_mix(stage, 66, 150, 0.6 * ease(seg(t, T['dial1'] - 0.6, T['dial1'] - 0.1)))


PANEL = (8, 70, 116, 200)
OPER = (66.0, HIP_Y)          # telefonista: x lógico 132, mira a la izquierda (al tablero)
SOCKETS = [(18 + c * 18, 104 + r * 18) for r in range(5) for c in range(6)]
_lr = random.Random(77)
LAMP_ON = {i: r3(SH['switchboard'][0] + _lr.uniform(0.0, 1.6)) for i in range(len(SOCKETS))}
PLUG_SOCK = (SOCKETS[17], SOCKETS[23])


def switch_bg():
    if 'switch' in _cache:
        return _cache['switch'].copy()
    img = Image.new('RGB', (W, H), '#3c4652')
    d = ImageDraw.Draw(img)
    for y in range(0, FLOOR, 10):
        d.line((0, y, W - 1, y), fill='#36404b')
    rect(d, (0, FLOOR, W - 1, H - 1), '#2d2a30')
    d.line((0, FLOOR, W - 1, FLOOR), fill='#6a6470')
    x0, y0, x1, y1 = PANEL
    rect(d, (x0, y0, x1, FLOOR), WOOD, INK)
    rect(d, (x0 + 4, y0 + 4, x1 - 4, y1 - 4), '#2b2622', INK)
    rect(d, (x0 - 2, y1, x1 + 6, y1 + 4), WOOD_D, INK)            # repisa con las clavijas
    for k in range(6):
        cx = x0 + 10 + k * 17
        rect(d, (cx - 1, y1 - 2, cx + 1, y1), '#9aa0ab')
        d.line((cx, y1 + 4, cx + 2, FLOOR - 2), fill='#1c1d22')
    for (sx, sy) in SOCKETS:
        px_circle(img, sx, sy, 2, fill='#0c0c10', outline='#6b6252')
    _cache['switch'] = img
    return img.copy()


def potted_plant(img, cx, cy):
    """Maceta con un arbolito de espaguetis (lo que todos querían)."""
    d = ImageDraw.Draw(img)
    d.polygon([(cx - 6, cy), (cx + 6, cy), (cx + 4, cy + 8), (cx - 4, cy + 8)], fill='#b5653a', outline=INK)
    d.line((cx, cy, cx, cy - 8), fill='#6b4a30')
    px_circle(img, cx, cy - 12, 6, fill='#3f7444', outline='#2f5a34')
    for k, x in enumerate((cx - 4, cx - 1, cx + 2, cx + 5)):
        strand(img, (x, cy - 8 + (k % 2)), 4 + (k % 2))


def speech_bubble(img, box, tail):
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = box
    d.rounded_rectangle(box, radius=4, fill='#f1ecdc', outline=INK)
    d.polygon([(tail[0] - 3, y1), (tail[0] + 3, y1), tail], fill='#f1ecdc', outline=INK)
    d.line((tail[0] - 2, y1, tail[0] + 2, y1), fill='#f1ecdc')
    TEXT_BOXES.append(box)


def shot_switchboard(t, frame):
    img = switch_bg()
    d = ImageDraw.Draw(img)
    a, b = SH['switchboard']
    # lámparas de llamada: se encienden una tras otra y titilan (cientos de llamadas)
    plugged = [s for s, tp in zip(PLUG_SOCK, (T['plug1'], T['plug2'])) if t >= tp]
    for i, (sx, sy) in enumerate(SOCKETS):
        on = t >= LAMP_ON[i]
        col = '#3a3020'
        if on:
            col = '#f2c14e' if ((frame // 3) + i) % 4 else '#b8862e'
        if (sx, sy) in plugged:
            col = '#71c4c0'
        rect(d, (sx - 1, sy - 7, sx + 1, sy - 5), col)
    # campanitas que suenan arriba del tablero
    for k, bx in enumerate((26, 62, 98)):
        shake = (1 if (frame + k) % 2 else -1) if any(r <= t < r + 0.1 for r in RINGS) else 0
        px_circle(img, bx + shake, 82, 4, fill=GOLD, outline=INK)
        d.point((bx + shake, 87), fill=INK)
    cast = Cast()
    hand = IDLE_R
    for (s, tp, back) in ((PLUG_SOCK[0], T['plug1'], (PANEL[0] + 10 + 5 * 17, PANEL[3] - 1)),
                          (PLUG_SOCK[1], T['plug2'], (PANEL[0] + 10 + 4 * 17, PANEL[3] - 1))):
        if tp - 0.5 <= t < tp + 0.3:
            tgt = reach(OPER, -1, (s[0] + 3, s[1]))
            hand = blend_hand(IDLE_R, tgt, ease(seg(t, tp - 0.45, tp)))
            if t >= tp:
                hand = blend_hand(tgt, IDLE_R, ease(seg(t, tp + 0.05, tp + 0.3)))
    p = cast.actor(OPER, look=-1, hands={'right': hand}, expr='shock' if t >= T['bubble_plant'] else 'neutral',
                   acc='operator', blink=blink_at(t, 0.6))
    stage = cast.paste(img)
    for (s, tp) in zip(PLUG_SOCK, (T['plug1'], T['plug2'])):     # cables enchufados (y el que viaja en la mano)
        if t >= tp:
            px_line(stage, s[0] + 2, s[1], s[0] + 6, PANEL[3] + 6, '#1c1d22')
            rect(ImageDraw.Draw(stage), (s[0] + 1, s[1] - 1, s[0] + 3, s[1] + 1), '#9aa0ab')
        elif tp - 0.3 <= t:
            hx, hy = hand_xy(p, 'right')
            px_line(stage, round(hx), round(hy), round(hx) + 4, PANEL[3] + 6, '#1c1d22')
            rect(ImageDraw.Draw(stage), (round(hx) - 2, round(hy) - 1, round(hx), round(hy) + 1), '#9aa0ab')
    # globo de las preguntas, arriba a la derecha
    if t >= T['bubble_q']:
        box = (122, 26, 172, 70)
        speech_bubble(stage, box, (140, 88))
        if t < T['bubble_plant']:
            qmark_pop(stage, 147, 38, t, T['bubble_q'], scale=3, col=INK)
        else:
            potted_plant(stage, 147, 52)
            qmark_pop(stage, 164, 30, t, T['bubble_plant'], scale=1, col=INK)
    return stage


# ---------------------------------------------------------------- la respuesta: un fideo en una lata de salsa
ARTHUR_ANS = (43.0, HIP_Y)       # x lógico 86, detrás de la mesa
A_PHONE = (62, 171)
A_CRADLE = (62, 160)
SAUCE = (84, 171)                # lata de salsa abierta
PACKET = (98, 171)
CAN = (116, 171)                 # regadera
CAN_HANDLE = (110, 159)


def sauce_tin(img, x, y):
    d = ImageDraw.Draw(img)
    rect(d, (x - 6, y - 13, x + 6, y), TIN, INK)
    rect(d, (x - 6, y - 10, x + 6, y - 3), TOMATO)
    px_circle(img, x, y - 7, 2, fill='#e85a40', outline='#8e2a1e')
    d.point((x, y - 10), fill='#4f9a5a')
    rect(d, (x - 5, y - 14, x + 5, y - 13), '#9a2a1e')                # salsa adentro (abierta)
    d.line((x - 6, y - 14, x + 6, y - 14), fill='#e2e5ea')


def spaghetti_packet(img, x, y, n=6):
    d = ImageDraw.Draw(img)
    d.polygon([(x - 6, y), (x + 6, y), (x + 5, y - 12), (x - 5, y - 12)], fill='#3f6fb0', outline=INK)
    rect(d, (x - 4, y - 8, x + 4, y - 4), '#f1ecdc')
    for k in range(n):
        d.line((x - 4 + k * 2, y - 12, x - 4 + k * 2 + (k % 2), y - 20), fill=PASTA)


def watering_can(img, handle, tilt=0.0):
    hx, hy = handle
    ca, sa = math.cos(tilt), math.sin(tilt)

    def R(dx, dy):
        return (round(hx + dx * ca - dy * sa), round(hy + dx * sa + dy * ca))
    d = ImageDraw.Draw(img)
    d.polygon([R(-5, 2), R(7, 2), R(7, 11), R(-5, 11)], fill='#5f9aa8', outline=INK)
    d.line([R(-3, 2), R(-1, -1), R(5, -1), R(7, 2)], fill=INK)
    d.line([R(-5, 6), R(-14, 0)], fill=INK)
    d.line([R(-5, 7), R(-14, 1)], fill='#5f9aa8')
    return R(-15, 0)


def planted_strand(img, base, droop=0.0, wob=0.0):
    """El fideo plantado en la salsa: parado, y después se dobla (no crece nada)."""
    x, y = base
    n = 14
    pts = []
    for k in range(n):
        u = k / (n - 1)
        bend = droop * max(0, u - 0.25) / 0.75
        a = -math.pi / 2 + bend * 2.6 + wob * math.sin(u * 3)
        if not pts:
            pts.append((x, y))
        else:
            px0, py0 = pts[-1]
            pts.append((px0 + math.cos(a), py0 + math.sin(a)))
    for (px0, py0) in pts:
        xi, yi = round(px0), round(py0)
        img.putpixel((xi + 1, yi), hex_rgb(PASTA_D))
        img.putpixel((xi, yi), hex_rgb(PASTA))


def answer_stage(t, frame):
    img = room_bg()
    tv_screen(img, t, frame, 'off')
    tv_controls(img, on=False)
    cast = Cast()
    hip = ARTHUR_ANS
    th, tg, tpl = T['hang'], T['grab'], T['plant']
    tcg, tw, tcd, tar = T['can_grab'], T['water'], T['can_down'], T['arms']
    look = -1
    right, left = EAR, IDLE_L
    # colgar el tubo
    cradle = reach(hip, -1, A_CRADLE)
    if t >= th - 0.35:
        right = blend_hand(EAR, cradle, ease(seg(t, th - 0.35, th)))
    if t >= th + 0.05:
        right = blend_hand(cradle, IDLE_R, ease(seg(t, th + 0.05, th + 0.3)))
    # sacar un fideo del paquete y plantarlo en la lata
    strand_state = 'packet'
    top_pk = (PACKET[0] - 2, PACKET[1] - 20)
    above = (SAUCE[0], SAUCE[1] - 32)
    into = (SAUCE[0], SAUCE[1] - 27)
    if tg - 0.5 <= t < tpl + 0.4:
        if t < tg:
            look = 1
            right = blend_hand(IDLE_R, reach(hip, 1, top_pk), ease(seg(t, tg - 0.45, tg)))
        elif t < tg + 0.35:
            look = 1
            right = blend_hand(reach(hip, 1, top_pk), reach(hip, 1, (top_pk[0] - 2, top_pk[1] - 8)), ease(seg(t, tg, tg + 0.35)))
            strand_state = 'hand'
        elif t < tpl:
            look = -1
            right = blend_hand(reach(hip, -1, (above[0] + 2, above[1])), reach(hip, -1, into), ease(seg(t, tpl - 0.35, tpl)))
            strand_state = 'hand'
        else:
            look = -1
            right = blend_hand(reach(hip, -1, into), IDLE_R, ease(seg(t, tpl + 0.1, tpl + 0.4)))
            strand_state = 'planted'
    elif t >= tpl + 0.4:
        strand_state = 'planted'
    # regadera: la agarra, riega la lata, la deja
    water_tilt = 0.0
    holding_can = False
    if tcg - 0.4 <= t < tcd + 0.3:
        hold = reach(hip, 1, CAN_HANDLE)
        over = reach(hip, -1, (SAUCE[0] + 18, SAUCE[1] - 32))
        if t < tcg:
            look = 1
            right = blend_hand(IDLE_R, hold, ease(seg(t, tcg - 0.4, tcg)))
        elif t < tcd - 0.3:
            holding_can = True
            look = 1 if t < tcg + 0.25 else -1
            right = hold if look == 1 else blend_hand(reach(hip, -1, (CAN_HANDLE[0] - 22, CAN_HANDLE[1] - 8)), over,
                                                       ease(seg(t, tcg + 0.25, tw - 0.1)))
            water_tilt = 0.5 * pulse(t, tw - 0.1, tw + 0.05, tw + 0.55, tw + 0.7)
        elif t < tcd:
            holding_can = True
            look = 1
            right = blend_hand(reach(hip, 1, (CAN_HANDLE[0], CAN_HANDLE[1] - 6)), hold, ease(seg(t, tcd - 0.3, tcd)))
        else:
            look = 1 if t < tcd + 0.15 else -1
            right = blend_hand(hold, IDLE_R, ease(seg(t, tcd, tcd + 0.3)))
    if t >= tcd + 0.3:
        look = -1
    # brazos cruzados, a esperar
    if t >= tar - 0.3:
        u = ease(seg(t, tar - 0.3, tar))
        right = blend_hand(right, CROSS_R, u)
        left = blend_hand(IDLE_L, CROSS_L, u)
    return img, cast, hip, look, right, left, strand_state, holding_can, water_tilt


def draw_answer_props(stage, t, frame, p, strand_state, holding_can, water_tilt, droop=0.0, wob=0.0):
    table_front(stage, 20, 150)
    th = T['hang']
    phone_x = A_PHONE
    d = ImageDraw.Draw(stage)
    # teléfono (con el tubo en la mano hasta que cuelga)
    x, y = phone_x
    d.polygon([(x - 9, y + 1), (x - 7, y - 8), (x + 7, y - 8), (x + 9, y + 1)], fill='#1c1d22', outline='#000000')
    px_circle(stage, x, y - 4, 4, fill='#d9d4c6', outline=INK)
    hx, hy = hand_xy(p, 'right')
    if t < th:
        ang = 1.35 if t < th - 0.35 else lerp(1.35, 0.0, ease(seg(t, th - 0.35, th)))
        end = handset(stage, (hx, hy), ang)
        curly_cord(stage, end, (x + 8, y - 2))
    else:
        handset(stage, (x, y - 11), 0.0)
        curly_cord(stage, (x + 8, y - 9), (x + 8, y - 2))
    sauce_tin(stage, *SAUCE)
    spaghetti_packet(stage, *PACKET, n=6 if strand_state == 'packet' else 5)
    if strand_state == 'hand':
        held_strand(stage, (hx, hy), 13)
    elif strand_state == 'planted':
        planted_strand(stage, (SAUCE[0], SAUCE[1] - 14), droop=droop, wob=wob)
    if holding_can:
        spout = watering_can(stage, (round(hx), round(hy) - 1), -water_tilt)
        if water_tilt > 0.3:
            for k in range(4):
                v = ((t * 6 + k / 4) % 1)
                stage.putpixel((round(lerp(spout[0], SAUCE[0] + 2, v)), round(lerp(spout[1], SAUCE[1] - 14, v))),
                               hex_rgb('#9fc6e0'))
    else:
        watering_can(stage, CAN_HANDLE)


def shot_answer(t, frame):
    img, cast, hip, look, right, left, st, holding, wt = answer_stage(t, frame)
    nod = 0.08 * pulse(t, SH['answer'][0] + 0.1, SH['answer'][0] + 0.3, T['hang'] - 0.6, T['hang'] - 0.4)
    p = arthur(cast, hip, t, look=look, hands={'right': right, 'left': left}, lean=nod * look,
               expr='happy' if T['plant'] <= t < T['arms'] - 0.4 else 'neutral')
    stage = cast.paste(img)
    draw_answer_props(stage, t, frame, p, st, holding, wt, wob=0.15 * math.sin(t * 5) * (t < T['can_grab']))
    return zoom_mix(stage, 84, 150, 0.55)       # mesa a media distancia: lata, paquete y regadera legibles


def shot_droop(t, frame):
    img, cast, hip, look, right, left, st, holding, wt = answer_stage(T['arms'] + 0.4, frame)
    look = -1
    lean = -0.1 * ease(seg(t, SH['droop'][0], SH['droop'][0] + 0.3))
    ts_ = T['scratch']
    if t >= ts_ - 0.2:          # se descruza y se rasca la gorra
        u = ease(seg(t, ts_ - 0.2, ts_ + 0.1))
        right = blend_hand(CROSS_R, CAP_HAND, u)
        right = (right[0] + (0.8 if (frame // 3) % 2 and t > ts_ + 0.1 else 0), right[1])
        left = blend_hand(CROSS_L, IDLE_L, u)
    expr = 'neutral' if t < T['droop'] + 0.2 else ('shock' if t < ts_ else 'sad')
    p = arthur(cast, hip, t, look=look, hands={'right': right, 'left': left}, lean=lean, expr=expr,
               cap_lift=1 if t >= ts_ + 0.1 else 0)
    stage = cast.paste(img)
    draw_answer_props(stage, t, frame, p, 'planted', False, 0.0, droop=ease(seg(t, T['droop'], T['droop'] + 0.55)))
    return zoom2(stage, 76, 152)


# ---------------------------------------------------------------- el guiño del locutor y la tele que se apaga


def shot_wink(t, frame):
    img = room_bg()
    a, b = SH['wink']
    off = T['tv_off']
    tv_screen(img, t, frame, 'news', off_at=off, wink=T['wink'] <= t < T['wink'] + 0.6)
    tv_controls(img, on=t < off)
    cast = Cast()
    tp = T['point']
    laugh = T['zoom_out'] + 0.4 <= t < tp
    lean = 0.05 * math.sin((t - T['zoom_out']) * 14) if laugh else 0.0
    hand = blend_hand(IDLE_R, point_to(ARTHUR_TV, -1, (44, 136)), pulse(t, tp - 0.2, tp + 0.1, off + 0.2, off + 0.5))
    expr = 'happy' if t >= T['zoom_out'] + 0.2 and t < off else ('shock' if off <= t < off + 0.6 else ('happy' if t >= off else 'neutral'))
    belly = blend_hand(IDLE_L, (3.0, 6.0), pulse(t, T['zoom_out'] + 0.3, T['zoom_out'] + 0.5, tp - 0.2, tp))
    arthur(cast, ARTHUR_TV, t, hands={'right': hand, 'left': belly}, lean=lean, expr=expr)
    stage = cast.paste(img)
    return zoom_mix(stage, 44, 140, 1 - seg(t, T['zoom_out'], T['zoom_out'] + 0.6))


def question_stage(t, frame):
    img = room_bg()
    tv_screen(img, t, frame, 'off', off_at=None)
    if t < T['tv_off'] + 1.0:
        cx, cy = (SCR[0] + SCR[2]) // 2, (SCR[1] + SCR[3]) // 2
        img.putpixel((cx, cy), hex_rgb(WHITE))
    tv_controls(img, on=False)
    cast = Cast()
    look = -1 if t < T['qbig'] else 1
    palm = blend_hand(IDLE_R, (11.0, 4.0), pulse(t, T['palm'], T['palm'] + 0.35, END_SPEECH + 0.3, END_SPEECH + 0.7))
    tip = T['cap_tip']
    cap = blend_hand(IDLE_L, CAP_HAND, pulse(t, tip - 0.3, tip, tip + 0.5, tip + 0.8))
    lift = 2 if tip <= t < tip + 0.5 else 0
    tilt = 0.06 * pulse(t, T['palm'] + 0.4, T['palm'] + 0.7, END_SPEECH + 0.3, END_SPEECH + 0.7)
    arthur(cast, ARTHUR_TV, t, look=look, hands={'right': palm, 'left': cap}, lean=tilt, expr='happy', cap_lift=lift)
    stage = cast.paste(img)
    if T['qbig'] <= t < END_SPEECH + 0.6:
        q = round(lerp(100, 72, ease(seg(t, T['qbig'], T['qbig'] + 0.35))))
        if t < END_SPEECH + 0.6:
            qmark_pop(stage, 44, q, t, T['qbig'] + 0.35, scale=4, col=GOLD) if t >= T['qbig'] + 0.35 else \
                qmark_pop(stage, 44, q, t, T['qbig'], scale=4, col=GOLD)
    return stage


def shot_question(t, frame):
    return question_stage(t, frame)


ENDING = EndingPlan(lines=('HASTA LA TELE', 'PUEDE BROMEAR.'), start_frame=round(END_SPEECH * FPS),
                    fps=Fraction(FPS, 1), frames_per_character=2, canvas=(W, H), font_scale=1,
                    line_y=(38, 51), margin=20)   # recuadro arriba, lejos de la cabeza (desde y≈120)
END_BOX = (40, 30, 139, 62)


def shot_ending(t, frame):
    img = question_stage(t, frame)
    dim = Image.new('RGB', (W, H), '#0b0d16')
    img = Image.blend(img, dim, 0.35 * ease(seg(t, END_SPEECH, END_SPEECH + 0.5)))
    ImageDraw.Draw(img).rectangle(END_BOX, fill=NAVY, outline=WOOD)
    TEXT_BOXES.append(END_BOX)
    img = ENDING.draw(img, frame, colors=(CREAM, GOLD))
    return Image.blend(img, Image.new('RGB', (W, H), '#000000'), ease(seg(t, DUR - 0.7, DUR)))


SHOT_FN = {
    'hook': shot_hook, 'news': shot_news, 'harvest': shot_harvest, 'announcer': shot_announcer,
    'viewers': shot_viewers, 'pasta': shot_pasta, 'dial': shot_dial, 'switchboard': shot_switchboard,
    'answer': shot_answer, 'droop': shot_droop, 'wink': shot_wink, 'question': shot_question, 'ending': shot_ending,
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
