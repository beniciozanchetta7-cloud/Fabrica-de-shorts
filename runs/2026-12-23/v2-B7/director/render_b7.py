#!/usr/bin/env python3
"""Renderer B7 (pixel theater, 9:16 nativo) — v2 2026-12-23: el nene que llamó a Papá Noel y lo atendió un coronel.

Copiado de plantillas/B7/render_b7.py (infraestructura tomada de la versión aprobada en runs/2026-12-22/v1-B7):
misma gramática (lienzo 180x320 ampliado 6x con vecino más cercano, 24 fps, actores en capa 90x160
ampliada 2x, alfabeto B7 + mapa de tildes, banda de subtítulo y=220-242, margen 32). Se reescribieron
solo escenas, textos y tiempos. Una sola lista de eventos (EVENTS) alimenta imagen y sonido; los
tiempos salen de audio/words.json (voz Sadachbia).

Sin música (decisión del usuario 2026-12-13): solo voz, efectos y el tecleo del final.
Ningún cartel, globo o texto se dibuja sobre una cara (ver FACE_BOXES y check).

Uso:
  python3 render_b7.py still T out.png
  python3 render_b7.py sheet out.png [t1,t2,...]
  python3 render_b7.py check            (recorre todos los cuadros en memoria: contactos, subtítulos, caras)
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

_iN1 = wi('Noel')                 # "Papá Noel…" del gancho
_iEMER = wi('emergencia')
_iERR = wi('error')
A = dict(
    fines=ts('fines'), mil=ts('mil'), cinco=ts('cinco'), nene=ts('nene'), llamo=ts('llamó'),
    papa1=ts('Papá'), y1=ts('y', 1, _iN1), atendio1=ts('atendió'), coronel1=ts('coronel'), coronel1_end=te('coronel'),
    una1=ts('Una'), tienda=ts('tienda'), aviso=ts('aviso'), diario=ts('diario'), colorado=ts('Colorado'),
    telefono=ts('teléfono'), papa2=ts('Papá', 2), noel2_end=te('Noel', 2),
    pero=ts('Pero'), numero=ts('número'), salio=ts('salió'), mal=ts('mal'), impreso=ts('impreso'),
    impreso_end=te('impreso'),
    era1=ts('Era'), linea=ts('línea'), directa=ts('directa'), centro=ts('centro'), militar=ts('militar'),
    radares=ts('radares'), radares_end=te('radares'),
    atendio2=ts('Atendió', 2), harry=ts('Harry'), shoup=ts('Shoup'), serio=ts('serio'), como=ts('como'),
    emergencia=ts('emergencia'), emergencia_end=te('emergencia'),
    una2=ts('Una', 1, _iEMER), vocecita=ts('vocecita'), pregunto=ts('preguntó'), mas=ts('más'), si=ts('si'),
    papa3=ts('Papá', 3), noel3_end=te('Noel', 3),
    el_cor=ts('El', 1, _iEMER), entendio=ts('entendió'), error=ts('error'), y_le=ts('y', 1, _iERR),
    siguio=ts('siguió'), juego=ts('juego'), juego_end=te('juego'),
    despues=ts('Después'), pidio=ts('pidió'), equipo=ts('equipo'), contarle=ts('contarle'), cada1=ts('cada'),
    chico=ts('chico'), llamara=ts('llamara'), donde=ts('dónde'), papa4=ts('Papá', 4), noel4_end=te('Noel', 4),
    hasta=ts('Hasta'), dibujaron=ts('dibujaron'), trineo=ts('trineo'), mapa=ts('mapa'), mapa_end=te('mapa'),
    hoy=ts('Hoy'), norad=ts('Norad'), sigue=ts('sigue'), cada2=ts('cada', 2), nochebuena=ts('Nochebuena'),
    todo=ts('Todo'), numero2=ts('número', 2), equivocado=ts('equivocado'), equivocado_end=te('equivocado'),
    que_q=ts('¿Qué', 1, wi('equivocado')), preguntarias=ts('preguntarías'), vos=ts('vos'), papa5=ts('Papá', 5),
)

# ---------------------------------------------------------------- paleta
SPACE, STAR, STAR_D = '#070a14', '#e8e6d8', '#7c8096'
NAVY = '#141a28'
GOLD, GOLD_D = '#e7b94c', '#b8862e'
RED, RED_D = '#c45a4a', '#8e3b30'
GREEN = '#6fbf73'
WOOD, WOOD_D = '#7a5236', '#553823'
OLIVE, OLIVE_D = '#5d6b3f', '#3f4a2a'
PHONE_K = '#22252e'
PHONE_R = '#b83a34'
PAPER, PAPER_D = '#ece4cf', '#b9ad8f'
RADAR, RADAR_D, RADAR_B = '#5fe08a', '#1f5a34', '#0b1f16'
PLEX, PLEX_E = '#9fd2e6', '#d7eef6'
GREASE = '#e0483c'

# ---------------------------------------------------------------- guion de eventos
# Cada evento: id, t (disparo), sfx (archivo), gain (dB); 'dur' opcional = loop recortado con fundidos.
# 'propio/...' = sonido sintetizado por el proyecto (director/sfx_propios.py, en sfx/).
CLOTH1, CLOTH2 = 'kenney-rpg/cloth1.ogg', 'kenney-rpg/cloth2.ogg'
SOFT, SOFT_H, WOODL = ('kenney-impact/impactSoft_medium_000.ogg', 'kenney-impact/impactSoft_heavy_000.ogg',
                       'kenney-impact/impactWood_light_000.ogg')
POP, SHINE, QUEST = 'kenney-interface/glass_002.ogg', 'kenney-interface/glass_004.ogg', 'kenney-interface/question_001.ogg'
CLICK, SCRATCH = 'kenney-interface/click_001.ogg', 'kenney-interface/scratch_004.ogg'
PAPER_OPEN, PAPER_FLIP = 'kenney-rpg/bookOpen.ogg', 'kenney-rpg/bookFlip1.ogg'
SWISH2 = 'artisticdude-swishes/swish-2.wav'
HUM = 'rubberduck-general-100-2/sfx100v2_loop_machine_02.ogg'
TONE = 'kenney-digital/threeTone1.ogg'
RING = 'propio/timbre-telefono.wav'
DIAL = 'propio/disco-telefono.wav'
PING = 'propio/radar-ping.wav'
MARKER = 'propio/marcador.wav'

# Disco: tres giros durante "mil novecientos cincuenta y cinco"
_dial_span = (A['mil'], A['cinco'] + 0.35)
DIAL_STROKES = [round(lerp(_dial_span[0], _dial_span[1], k / 3), 3) for k in range(3)]   # inicio de cada giro
DIAL_GO, DIAL_BACK = 0.32, 0.30          # el dedo gira el disco / el disco vuelve solo

T = dict(
    pick1=round(max(0.35, A['fines'] - 0.25), 3), sign1955=round(A['mil'] + 0.25, 3),
    ring1=round(A['y1'] - 0.05, 3), col_pick1=round(A['atendio1'] + 0.15, 3),
    paper_open=round(A['tienda'] + 0.05, 3), paper_flip=round(A['diario'] - 0.05, 3), ad_glow=A['aviso'],
    zoom_ad=round(A['telefono'] - 0.15, 3),
    num_glow=A['numero'], digit_wobble=A['mal'], digit_flip=round(A['impreso'] + 0.15, 3),
    pulse0=round(A['linea'] - 0.05, 3), pulse1=round(A['centro'] + 0.1, 3), dish=A['militar'], ping1=A['radares'],
    ring2=round(A['atendio2'] - 0.45, 3), col_pick2=round(A['atendio2'] + 0.1, 3), tag=A['harry'],
    brows=A['serio'], alarm=A['emergencia'],
    voice_bubble=A['pregunto'], hop=round(A['papa3'] + 0.05, 3),
    look_rx=A['entendio'], back_rx=round(A['error'] + 0.25, 3), smile=A['siguio'],
    pat1=round(A['juego'] - 0.05, 3), pat2=round(A['juego'] + 0.25, 3), jo=round(A['siguio'] + 0.1, 3),
    point_team=A['pidio'], ringA=round(A['equipo'] - 0.1, 3), pickA=A['contarle'], ringB=round(A['cada1'] - 0.05, 3),
    pickB=A['chico'], ringC=A['llamara'], route=A['donde'],
    draw0=round(A['hasta'] + 0.0, 3),
    hoy_label=A['hoy'], blip0=A['norad'], date_label=A['nochebuena'],
    circle0=A['numero2'], circle1=round(A['equivocado'] + 0.25, 3),
    qmark=A['que_q'], offer=round(A['preguntarias'] - 0.1, 3),
)

SHOTS = [  # id, inicio, fin
    ('hook', 0.0, round(A['una1'] - 0.15, 2)),
    ('ad', round(A['una1'] - 0.15, 2), round(A['pero'] - 0.15, 2)),
    ('misprint', round(A['pero'] - 0.15, 2), round(A['era1'] - 0.15, 2)),
    ('line', round(A['era1'] - 0.15, 2), round(A['atendio2'] - 0.55, 2)),
    ('answer', round(A['atendio2'] - 0.55, 2), round(A['una2'] - 0.15, 2)),
    ('voice', round(A['una2'] - 0.15, 2), round(A['el_cor'] - 0.15, 2)),
    ('smile', round(A['el_cor'] - 0.15, 2), round(A['despues'] - 0.15, 2)),
    ('team', round(A['despues'] - 0.15, 2), round(A['hasta'] - 0.15, 2)),
    ('map', round(A['hasta'] - 0.15, 2), round(A['hoy'] - 0.15, 2)),
    ('today', round(A['hoy'] - 0.15, 2), round(A['todo'] - 0.15, 2)),
    ('typo', round(A['todo'] - 0.15, 2), round(A['que_q'] - 0.2, 2)),
    ('question', round(A['que_q'] - 0.2, 2), END_SPEECH),
    ('ending', END_SPEECH, DUR),
]
SH = {sid: (a, b) for sid, a, b in SHOTS}
T['zoom_map'] = round(T['draw0'] + 0.45, 3)          # primer plano mientras dibuja: el trineo se ve grande
SPLIT_T = round(A['y1'] - 0.1, 3)          # en el gancho: "y lo atendió un coronel" pasa a pantalla dividida

EVENTS = [
    dict(id='receiver-pick', t=T['pick1'], sfx=CLICK, gain=-12),
    *[dict(id=f'dial-{k + 1}', t=round(s + DIAL_GO, 3), sfx=DIAL, gain=-14) for k, s in enumerate(DIAL_STROKES)],
    dict(id='sign-1955', t=T['sign1955'], sfx=SOFT, gain=-9),
    dict(id='hum-1', t=SPLIT_T, sfx=HUM, gain=-34, dur=round(SH['hook'][1] - SPLIT_T, 3)),
    dict(id='ring-1', t=T['ring1'], sfx=RING, gain=-13),
    dict(id='colonel-pick-1', t=T['col_pick1'], sfx=CLICK, gain=-10),
    dict(id='paper-open', t=T['paper_open'], sfx=PAPER_OPEN, gain=-9),
    dict(id='ad-glow', t=T['ad_glow'], sfx=POP, gain=-17),
    dict(id='zoom-ad', t=T['zoom_ad'], sfx=SWISH2, gain=-19),
    dict(id='number-glow', t=T['num_glow'], sfx=POP, gain=-17),
    dict(id='digit-wobble', t=T['digit_wobble'], sfx=SCRATCH, gain=-14),
    dict(id='digit-flip', t=T['digit_flip'], sfx=SOFT_H, gain=-16),
    dict(id='pulse-run', t=T['pulse0'], sfx=SWISH2, gain=-14),
    dict(id='pulse-arrive', t=T['pulse1'], sfx=TONE, gain=-19),
    dict(id='radar-ping-1', t=T['ping1'], sfx=PING, gain=-15),
    dict(id='hum-2', t=SH['answer'][0], sfx=HUM, gain=-34, dur=round(SH['team'][1] - SH['answer'][0], 3)),
    dict(id='ring-2', t=T['ring2'], sfx=RING, gain=-12),
    dict(id='colonel-pick-2', t=T['col_pick2'], sfx=CLICK, gain=-9),
    dict(id='name-tag', t=T['tag'], sfx=POP, gain=-16),
    dict(id='alarm-lamp', t=T['alarm'], sfx=TONE, gain=-17),
    dict(id='voice-bubble', t=T['voice_bubble'], sfx=QUEST, gain=-13),
    dict(id='kid-hop', t=T['hop'] + 0.32, sfx=SOFT, gain=-17),
    dict(id='receiver-away', t=T['look_rx'], sfx=CLOTH1, gain=-15),
    dict(id='receiver-back', t=T['back_rx'], sfx=CLOTH2, gain=-16),
    dict(id='jo-bubble', t=T['jo'], sfx=SHINE, gain=-14),
    dict(id='belly-pat-1', t=T['pat1'], sfx=CLOTH2, gain=-12),
    dict(id='belly-pat-2', t=T['pat2'], sfx=CLOTH2, gain=-13),
    dict(id='point-team', t=T['point_team'], sfx=CLOTH1, gain=-14),
    dict(id='ring-a', t=T['ringA'], sfx=RING, gain=-16),
    dict(id='pick-a', t=T['pickA'], sfx=CLICK, gain=-11),
    dict(id='ring-b', t=T['ringB'], sfx=RING, gain=-17),
    dict(id='pick-b', t=T['pickB'], sfx=CLICK, gain=-11),
    dict(id='ring-c', t=T['ringC'], sfx=RING, gain=-18),
    dict(id='route-dots', t=T['route'], sfx=POP, gain=-19),
]
# El trazo del trineo: un chirrido de lápiz graso por cada trazo dibujado (mismo instante que la imagen)
# Trineo de Papá Noel dibujado con lápiz graso (coordenadas locales 0..24 x 0..12, origen SLEIGH_O):
# renos a la izquierda, arnés, trineo con patín curvado adelante, respaldo alto atrás y Papá Noel adentro.
SLEIGH_O = (99, 145)
_SK = [
    [(24, 12), (12, 12), (10, 11), (10, 9), (11, 8)],             # patín, curvado hacia arriba adelante
    [(15, 12), (15, 10)], [(21, 12), (21, 10)],                   # soportes del patín
    [(13, 7), (13, 10), (23, 10), (23, 3), (21, 3), (21, 6)],     # caja y respaldo alto
    [(13, 7), (16, 7)],                                           # borde de adelante
    [(16, 7), (16, 4), (20, 4), (20, 7)],                         # Papá Noel: cara
    [(16, 4), (18, 0), (20, 4)], [(18, 0), (15, 1)],              # gorro alto con pompón
    [(16, 7), (18, 9), (20, 7)],                                  # barba
    [(11, 8), (7, 7)],                                            # arnés
    [(7, 6), (2, 6), (2, 8), (7, 8), (7, 6)],                     # reno: cuerpo
    [(3, 8), (3, 11)], [(6, 8), (6, 11)],                         # patas
    [(2, 6), (1, 4), (0, 4)],                                     # cuello y cabeza
    [(1, 4), (1, 2), (0, 1)], [(1, 2), (2, 1)],                   # astas
]
SLEIGH_STROKES = [[(SLEIGH_O[0] + x, SLEIGH_O[1] + y) for x, y in st] for st in _SK]
SLEIGH_BOX = (SLEIGH_O[0] - 1, SLEIGH_O[1] - 1, SLEIGH_O[0] + 25, SLEIGH_O[1] + 13)
_DRAW_SPAN = (T['draw0'], SH['map'][1] - 1.25)   # terminado ~1 s antes del corte, sin la mano encima
_lens = [sum(math.dist(a, b) for a, b in zip(s, s[1:])) for s in SLEIGH_STROKES]
_GAP = 0.03
_per = ((_DRAW_SPAN[1] - _DRAW_SPAN[0]) - _GAP * (len(_lens) - 1)) / sum(_lens)
STROKE_TIMES = []
_t = _DRAW_SPAN[0]
for _L in _lens:
    STROKE_TIMES.append((round(_t, 3), round(_t + _L * _per, 3)))
    _t += _L * _per + _GAP
for k, (s0, s1) in enumerate(STROKE_TIMES):
    if _lens[k] >= 4:       # un chirrido por trazo largo (los trazos cortos no suenan aparte)
        EVENTS.append(dict(id=f'marker-{k + 1}', t=s0, sfx=MARKER, gain=-15 - (k % 2)))
T['insert_map'] = round(STROKE_TIMES[-1][1] + 0.2, 3)   # la mano ya bajó: plano detalle del trineo hasta el corte
EVENTS += [
    dict(id='hoy-label', t=T['hoy_label'], sfx=SOFT, gain=-11),
    dict(id='radar-ping-2', t=T['blip0'], sfx=PING, gain=-15),
    dict(id='radar-ping-3', t=round(T['blip0'] + 1.1, 3), sfx=PING, gain=-17),
    dict(id='date-label', t=T['date_label'], sfx=SHINE, gain=-14),
    dict(id='circle-mark', t=T['circle0'], sfx=SCRATCH, gain=-13),
    dict(id='question-pop', t=T['qmark'], sfx=QUEST, gain=-12),
    dict(id='offer-phone', t=T['offer'], sfx=CLOTH1, gain=-14),
]
EVENTS.sort(key=lambda e: e['t'])
EV = {e['id']: e['t'] for e in EVENTS}

# ---------------------------------------------------------------- subtítulos (grupos semánticos cortos)
CAPTION_GROUPS = [
    'A fines de', 'mil novecientos', 'cincuenta y cinco,', 'un nene llamó', 'a Papá Noel…', 'y lo atendió', 'un coronel.',
    'Una tienda', 'había puesto un aviso', 'en un diario', 'de Colorado,', 'con el teléfono', 'de Papá Noel.',
    'Pero el número', 'salió mal impreso.',
    'Era la línea directa', 'de un centro militar', 'de radares.',
    'Atendió el coronel', 'Harry Shoup,', 'serio,', 'como ante', 'una emergencia.',
    'Una vocecita', 'le preguntó,', 'más o menos,', 'si era Papá Noel.',
    'El coronel', 'entendió el error…', 'y le siguió', 'el juego.',
    'Después pidió', 'a su equipo contarle', 'a cada chico', 'que llamara', 'dónde andaba', 'Papá Noel.',
    'Hasta lo dibujaron', 'con su trineo', 'en el mapa.',
    'Hoy Norad', 'lo sigue haciendo', 'cada Nochebuena.',
    'Todo por un número', 'equivocado.',
    '¿Qué le preguntarías', 'vos a Papá Noel?',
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
    return x0, w, h


def zoom2(stage, cx, cy):
    cw, ch = W // 2, H // 2
    x0 = int(clamp(round(cx - cw / 2), 0, W - cw))
    y0 = int(clamp(round(cy - ch / 2), 0, H - ch))
    return stage.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.Resampling.NEAREST), (x0, y0)


def map_faces(dx, dy, k=1, clip=None):
    """Mueve las cajas de cara al reencuadrar (recorte, zoom, panel de pantalla dividida)."""
    out = []
    for (x0, y0, x1, y1) in FACE_BOXES:
        b = ((x0 - dx) * k, (y0 - dy) * k, (x1 - dx) * k + (k - 1), (y1 - dy) * k + (k - 1))
        if clip:
            cx0, cy0, cx1, cy1, ox, oy = clip
            if b[2] < cx0 or b[0] > cx1 or b[3] < cy0 or b[1] > cy1:
                continue
            b = (b[0] - cx0 + ox, b[1] - cy0 + oy, b[2] - cx0 + ox, b[3] - cy0 + oy)
        out.append(b)
    FACE_BOXES[:] = out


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


def snowfall(img, t, box, n=30, seed=0):
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = box
    for i in range(n):
        x = x0 + (i * 37 + seed + t * (4 + i % 4) + 3 * math.sin(t * 1.3 + i)) % (x1 - x0)
        y = y0 + (i * 53 + t * (10 + 4 * (i % 3))) % (y1 - y0)
        d.point((round(x), round(y)), fill='#ffffff' if i % 3 else '#b9c6d8')


def santa_hat(img, x, y, s=1):
    """Gorrito de Papá Noel (ícono, sin texto)."""
    d = ImageDraw.Draw(img)
    d.polygon([(x - 4 * s, y), (x + 4 * s, y), (x + 3 * s, y - 6 * s), (x - 1 * s, y - 7 * s)], fill=RED, outline=INK)
    d.line((x - 4 * s, y, x + 4 * s, y), fill=WHITE)
    d.line((x - 4 * s, y + 1, x + 4 * s, y + 1), fill=WHITE)
    px_circle(img, x - 2 * s, y - 7 * s, 1, fill=WHITE)


def handset(img, hand, look=1, col=PHONE_K):
    """Tubo del teléfono sostenido: la mano queda en el medio del tubo (contacto)."""
    d = ImageDraw.Draw(img)
    hx, hy = round(hand[0]), round(hand[1])
    a = (hx - 2 * look, hy - 5)     # auricular (hacia la oreja)
    b = (hx + 1 * look, hy + 4)     # micrófono (hacia la boca)
    px_line(img, a[0], a[1], b[0], b[1], col)
    px_line(img, a[0] + 1, a[1], b[0] + 1, b[1], col)
    rect(d, (min(a[0], a[0] + 2 * look) - 0, a[1] - 1, max(a[0], a[0] + 2 * look), a[1] + 1), col, INK)
    rect(d, (min(b[0], b[0] + 2 * look), b[1] - 1, max(b[0], b[0] + 2 * look), b[1] + 1), col, INK)
    return b


def coil(img, a, b, col=PHONE_K, n=9):
    for k in range(n):
        p = lerp2(a, b, k / n)
        q = lerp2(a, b, (k + 1) / n)
        sag = 5 * math.sin(math.pi * (k + 0.5) / n)
        off = 1 if k % 2 else -1
        px_line(img, round(p[0]), round(p[1] + sag), round(q[0]) + off, round(q[1] + sag), col)


def ring_lines(img, x, y, frame, col=CREAM):
    d = ImageDraw.Draw(img)
    k = frame % 4
    for s in (-1, 1):
        d.line((x + s * (7 + k % 2), y - 3, x + s * (9 + k % 2), y - 6), fill=col)
        d.line((x + s * (8 + k % 2), y + 1, x + s * (11 + k % 2), y), fill=col)


def desk_phone(img, cx, top, frame, color=PHONE_K, off_hook=False, ringing=False):
    """Teléfono de disco de los 50: base, disco y horquilla. Devuelve el punto de agarre del tubo."""
    d = ImageDraw.Draw(img)
    jig = (1 if frame % 2 else -1) if ringing else 0
    x0, x1 = cx - 8 + jig, cx + 8 + jig
    d.polygon([(x0 + 2, top), (x1 - 2, top), (x1, top + 8), (x0, top + 8)], fill=color, outline=INK)
    px_circle(img, cx + jig, top + 4, 3, outline=CREAM)
    d.point((cx + jig, top + 4), fill=INK)
    d.line((x0 + 2, top - 1, x0 + 2, top), fill=INK)
    d.line((x1 - 2, top - 1, x1 - 2, top), fill=INK)
    if not off_hook:
        rect(d, (x0, top - 3, x1, top - 2), color, INK)
        rect(d, (x0 - 1, top - 4, x0 + 2, top - 1), color, INK)
        rect(d, (x1 - 2, top - 4, x1 + 1, top - 1), color, INK)
    if ringing:
        ring_lines(img, cx, top - 2, frame)
    return (cx, top - 3)


# ---------------------------------------------------------------- actores (capa 2x)


class Cast:
    def __init__(self, scale2=True):
        self.scale2 = scale2
        self.k = 2 if scale2 else 1
        size = (W // 2, H // 2) if scale2 else (W, H)
        self.layer = Image.new('RGBA', size, (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.layer)

    def actor(self, hip, look=1, hands=None, feet=None, lean=0.0, expr='neutral', blink=False,
              acc='beanie', knees=None, brows=False):
        if feet is None:
            feet = {'left': (hip[0] - 2, AFLOOR), 'right': (hip[0] + 2, AFLOOR)}
        p = make_pose(hip, mode='idle', look=look, lean=lean, feet=feet, hand_offsets=hands, knee_bends=knees)
        draw_actor(self.layer, p, look=look, expression=expr, blink=blink)
        d = self.d
        for side in ('left', 'right'):   # punta del pie hacia donde mira (perfil legible)
            fx, fy = round(p[side + '_foot'][0]), round(p[side + '_foot'][1])
            d.point((fx + 3 * look, fy), fill=WHITE if side == 'left' else '#c7cbd1')
        hx, hy = round(p['head'][0]), round(p['head'][1])
        sx, sy = round(p['shoulder'][0]), round(p['shoulder'][1])
        if acc == 'beanie':      # el nene: gorro tejido con pompón y bufanda
            d.rectangle((hx - 4, hy - 6, hx + 4, hy - 4), fill=RED)
            d.line((hx - 4, hy - 4, hx + 4, hy - 4), fill=CREAM)
            d.point((hx - 2 * look, hy - 7), fill=WHITE)
            d.line((sx - 2, sy, sx + 2, sy), fill=TEAL)
            d.line((sx - 2 * look, sy + 1, sx - 3 * look, sy + 3), fill=TEAL)
        elif acc == 'officer':   # coronel: gorra de oficial con visera y barra de condecoraciones
            d.rectangle((hx - 4, hy - 7, hx + 4, hy - 5), fill=OLIVE)
            d.line((hx - 5, hy - 7, hx + 5, hy - 7), fill=OLIVE_D)
            d.line((hx + 2 * look, hy - 4, hx + 6 * look, hy - 4), fill=INK)      # visera
            d.point((hx, hy - 6), fill=GOLD)
            cx, cy = round(lerp(sx, hip[0], 0.25)) + look, round(lerp(sy, hip[1], 0.25))
            for k, col in enumerate((RED, GOLD, TEAL)):
                d.point((cx + k * look, cy), fill=col)
        elif acc == 'garrison':  # soldado: gorro cuartelero y auricular
            d.polygon([(hx - 4, hy - 4), (hx + 4, hy - 4), (hx + 3, hy - 6), (hx - 3, hy - 6)], fill=OLIVE)
            d.line((hx - 4, hy - 4, hx + 4, hy - 4), fill=OLIVE_D)
            d.rectangle((hx - 5 * look, hy - 1, hx - 5 * look, hy + 1), fill='#30343f')
        elif acc == 'headset':   # operador de hoy: vincha con auricular y micrófono
            d.line((hx - 4, hy - 5, hx + 4, hy - 5), fill='#30343f')
            d.rectangle((hx - 5 * look, hy - 1, hx - 5 * look, hy + 1), fill='#30343f')
            d.line((hx - 5 * look, hy + 1, hx - 1 * look, hy + 3), fill='#30343f')
        if brows:                # ceño fruncido (serio)
            d.line((hx - 3, hy - 2, hx - 1, hy - 1), fill=INK)
            d.line((hx + 1, hy - 1, hx + 3, hy - 2), fill=INK)
        k = self.k
        FACE_BOXES.append(((hx - 5) * k, (hy - 5) * k, (hx + 5) * k + k - 1, (hy + 5) * k + k - 1))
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
PALM = (10.5, 2.5)
EAR = (3.5, -6.5)            # tubo en la cara (oreja-boca), local al hombro
BELLY = (3.0, 7.0)

# ================================================================ CASA DEL NENE (1955)
KID_HIP = (43.0, HIP_Y)                  # x lógico 86, mira a la derecha (al teléfono)
HOME_PHONE = (104, 162)                  # centro de la base / borde superior
DIAL_C = (104, 166)
WINDOW = (14, 44, 56, 100)


def home_bg(t, frame):
    if 'home' not in _cache:
        img = Image.new('RGB', (W, H), '#3a3350')
        bayer_gradient(img, 0, FLOOR, hex_rgb('#2e2842'), hex_rgb('#4a4064'))
        d = ImageDraw.Draw(img)
        for y in range(10, FLOOR - 10, 14):                       # papel tapiz
            for x in range((y // 14) % 2 * 7, W, 14):
                d.point((x, y), fill='#56497a')
        rect(d, (0, FLOOR, W - 1, H - 1), WOOD_D)
        d.line((0, FLOOR, W - 1, FLOOR), fill='#a37450')
        for i, x in enumerate(range(-10, W + 20, 22)):
            d.line((x, FLOOR + 1, x - 5 + (i % 2) * 3, H - 1), fill='#4a3220')
        rect(d, (0, FLOOR - 6, W - 1, FLOOR - 1), '#2a2338')       # zócalo
        x0, y0, x1, y1 = WINDOW
        rect(d, (x0 - 3, y0 - 3, x1 + 3, y1 + 3), WOOD, INK)
        rect(d, (x0, y0, x1, y1), '#14203e')
        # mesita
        rect(d, (94, 170, 124, 173), WOOD, INK)
        for x in (97, 121):
            rect(d, (x - 1, 174, x + 1, FLOOR - 1), WOOD_D)
        # arbolito
        for k in range(3):
            y = 150 + k * 14
            wv = 8 + k * 5
            d.polygon([(158 - wv, y + 16), (158, y), (158 + wv, y + 16)], fill='#2f6b45', outline='#1e4a2f')
        rect(d, (156, FLOOR - 6, 160, FLOOR - 1), WOOD_D)
        _cache['home'] = img
    img = _cache['home'].copy()
    x0, y0, x1, y1 = WINDOW
    snowfall(img, t, (x0 + 1, y0 + 1, x1, y1), n=14, seed=5)
    d = ImageDraw.Draw(img)
    d.line((x0 + (x1 - x0) // 2, y0, x0 + (x1 - x0) // 2, y1), fill=WOOD)
    d.line((x0, y0 + (y1 - y0) // 2, x1, y0 + (y1 - y0) // 2), fill=WOOD)
    for k, (ox, oy) in enumerate(((-6, 162), (5, 168), (-10, 178), (9, 186), (0, 176), (-3, 190))):
        on = (k + int(t * 3)) % 3 != 0
        d.point((158 + ox, oy), fill=(RED, GOLD, TEAL)[k % 3] if on else '#3a4350')
    sparkle(img, 158, 148, 1, GOLD)
    return img


def dial_hand(t):
    """Dedo en el disco: gira el agujero desde arriba-izquierda hasta el tope; el disco vuelve solo."""
    for s in DIAL_STROKES:
        if s - 0.18 <= t < s + DIAL_GO + 0.12:
            u = ease(seg(t, s, s + DIAL_GO))
            ang = lerp(-2.4, 0.5, u)
            return (DIAL_C[0] + 3 * math.cos(ang), DIAL_C[1] + 3 * math.sin(ang)), ang
    return None, None


def kid_frame(t, frame, mode):
    """Nene en su casa. mode: 'hook' (descuelga y disca), 'call' (tubo en la oreja), 'paper' (diario),
    'question' (ofrece el tubo al espectador)."""
    img = home_bg(t, frame)
    cast = Cast()
    look, lean, expr = 1, 0.0, 'neutral'
    hands = {}
    hip = KID_HIP
    feet = None
    pick = reach(KID_HIP, 1, (HOME_PHONE[0] + 1, HOME_PHONE[1] - 4))
    off_hook = True
    held = True
    if mode == 'hook':
        g = ease(seg(t, T['pick1'] - 0.35, T['pick1']))
        rh = blend_hand(IDLE_R, pick, g)
        rh = blend_hand(rh, EAR, ease(seg(t, T['pick1'] + 0.05, T['pick1'] + 0.45)))
        off_hook = t >= T['pick1']
        held = off_hook
        dh, _ = dial_hand(t)
        if dh is not None:
            lh = reach(KID_HIP, 1, dh)
            lh = blend_hand(IDLE_L, lh, ease(seg(t, DIAL_STROKES[0] - 0.18, DIAL_STROKES[0])) if t < DIAL_STROKES[0] + 0.01 else 1.0)
        elif DIAL_STROKES[0] - 0.18 <= t < DIAL_STROKES[-1] + DIAL_GO + 0.5:
            lh = reach(KID_HIP, 1, (DIAL_C[0] - 3, DIAL_C[1] - 1))      # mano apoyada junto al disco entre giros
            lh = blend_hand(lh, IDLE_L, ease(seg(t, DIAL_STROKES[-1] + DIAL_GO + 0.12, DIAL_STROKES[-1] + DIAL_GO + 0.5)))
        else:
            lh = IDLE_L
        hands = {'right': rh, 'left': lh}
        expr = 'happy' if t >= A['papa1'] - 0.2 else 'neutral'
        lean = 0.06 * ease(seg(t, A['papa1'] - 0.3, A['papa1']))
    elif mode == 'call':
        hands = {'right': EAR, 'left': IDLE_L}
        expr = 'happy'
        # salto de emoción en "Papá Noel" (los pies despegan y vuelven a apoyar en el mismo lugar)
        hop = math.sin(math.pi * seg(t, T['hop'], T['hop'] + 0.32)) * 2.2
        if A['mas'] - 0.05 <= t < A['si'] - 0.05:      # "más o menos": encoge un hombro
            hands['left'] = blend_hand(IDLE_L, (-7, 6), pulse(t, A['mas'] - 0.05, A['mas'] + 0.15, A['si'] - 0.3, A['si'] - 0.05))
        hip = (KID_HIP[0], HIP_Y - hop)
        feet = {'left': (KID_HIP[0] - 2, AFLOOR - hop), 'right': (KID_HIP[0] + 2, AFLOOR - hop)}
        lean = 0.05
    elif mode == 'paper':
        held = False
        off_hook = False
        hands = None   # se arma en ad_frame
    elif mode == 'question':
        offer = (11.0, -1.0)
        u = ease(seg(t, T['offer'] - 0.25, T['offer'] + 0.15))
        back = ease(seg(t, END_SPEECH + 1.0, END_SPEECH + 1.5))
        rh = blend_hand(blend_hand(EAR, offer, u), EAR, back)
        hands = {'right': rh, 'left': blend_hand(IDLE_L, (-6, 8), u * (1 - back))}
        expr = 'happy'
        lean = 0.04 * u * (1 - back)
        if t >= END_SPEECH + 2.4:                    # gesto final: mira la nieve por la ventana y vuelve
            look = -1 if t < END_SPEECH + 4.2 else 1
            hands = {'right': EAR if look == 1 else (3.5, -6.5), 'left': IDLE_L}
    p = cast.actor(hip, look=look, hands=hands, feet=feet, lean=lean, expr=expr, blink=blink_at(t), acc='beanie')
    stage = cast.paste(img)
    grip = desk_phone(stage, HOME_PHONE[0], HOME_PHONE[1], frame, off_hook=off_hook)
    if held:
        hxy = hand_xy(p, 'right')
        lowend = handset(stage, hxy, look)
        coil(stage, (HOME_PHONE[0] - 8, HOME_PHONE[1] + 6), lowend)
    return stage, p


def sign_1955(img, t):
    s0 = A['mil'] - 0.2
    if t < s0:
        return
    d = ImageDraw.Draw(img)
    u = seg(t, s0, T['sign1955'])
    y = round(lerp(-30, 30, ease(u)))
    if t > T['sign1955']:
        y = 30 - round(3 * math.sin(min(1, (t - T['sign1955']) / 0.25) * math.pi))
    d.line((104, 0, 104, y - 4), fill='#9aa0ab')
    d.line((146, 0, 146, y - 4), fill='#9aa0ab')
    box_label(d, 125, y, '1955', 3, CREAM, WOOD_D, INK)


# ================================================================ BASE MILITAR (sala de radares)
COL_HIP = (40.0, HIP_Y)                  # coronel: x lógico 80, mira a la derecha
RED_PHONE = (101, 165)
DESK = (88, 172, 178, 178)
LAMP = (24, 40)


def base_bg(t, frame, alarm=0.0):
    if 'base' not in _cache:
        img = Image.new('RGB', (W, H), '#1d2a33')
        bayer_gradient(img, 0, FLOOR, hex_rgb('#16212a'), hex_rgb('#2a3a44'))
        d = ImageDraw.Draw(img)
        for y in range(30, FLOOR - 8, 22):                     # paneles de pared
            d.line((0, y, W - 1, y), fill='#233440')
        rect(d, (0, FLOOR, W - 1, H - 1), '#23262e')
        d.line((0, FLOOR, W - 1, FLOOR), fill='#5a6478')
        for y in (FLOOR + 12, 256, 294):
            d.line((0, y, W - 1, y), fill='#2c3038')
        # consola con dos pantallas de radar (al fondo, arriba a la derecha)
        rect(d, (100, 52, 176, 128), '#2b333d', INK)
        rect(d, (102, 54, 174, 60), '#3a4450')
        for cx, cy, r in ((122, 92, 15), (156, 92, 13)):
            px_circle(img, cx, cy, r + 2, fill='#11161c', outline=INK)
            px_circle(img, cx, cy, r, fill=RADAR_B)
            px_circle(img, cx, cy, r // 2, outline=RADAR_D)
            d.line((cx - r, cy, cx + r, cy), fill=RADAR_D)
            d.line((cx, cy - r, cx, cy + r), fill=RADAR_D)
        # escritorio
        rect(d, DESK, '#5b4a3a', INK)
        rect(d, (DESK[0] + 2, DESK[3] + 1, DESK[2] - 2, FLOOR - 1), '#463829', INK)
        d.line((DESK[0] + 30, DESK[3] + 4, DESK[0] + 30, FLOOR - 3), fill='#33291e')
        # lámpara de alarma
        rect(d, (LAMP[0] - 4, LAMP[1] - 1, LAMP[0] + 4, LAMP[1] + 1), '#3a4450', INK)
        _cache['base'] = img
    img = _cache['base'].copy()
    d = ImageDraw.Draw(img)
    for cx, cy, r, sp, off in ((122, 92, 15, 2.2, 0.0), (156, 92, 13, 1.7, 1.3)):
        a = t * sp + off
        for k in range(4):
            aa = a - k * 0.18
            col = RADAR if k == 0 else (RADAR_D if k > 1 else '#3fa862')
            px_line(img, cx, cy, round(cx + r * math.cos(aa)), round(cy + r * math.sin(aa)), col)
        for bi, (ba, br) in enumerate(((0.8, 0.6), (2.9, 0.4), (4.4, 0.8))):
            age = (a - ba) % (2 * math.pi)
            if age < 1.6:
                d.point((round(cx + r * br * math.cos(ba)), round(cy + r * br * math.sin(ba))),
                        fill=RADAR if age < 0.6 else RADAR_D)
    lit = alarm > 0 and (frame // 3) % 2 == 0
    d.pieslice((LAMP[0] - 4, LAMP[1] - 4, LAMP[0] + 4, LAMP[1] + 4), 180, 360, fill=RED if lit else RED_D, outline=INK)
    if lit:
        for k in range(3):
            d.line((LAMP[0] - 8 + k * 8, LAMP[1] - 6 - (k % 2) * 2, LAMP[0] - 7 + k * 7, LAMP[1] - 9 - (k % 2) * 2), fill=RED)
    return img


def name_tag(d, t, t0, cx, txt, col=GOLD):
    if t < t0:
        return
    g = ease(seg(t, t0, t0 + 0.12))
    w, h = text_size(txt, 1, G)
    y = FLOOR + 3 + round(2 * (1 - g))
    box = (cx - w // 2 - 2, y - 1, cx + w // 2 + 2, y + h)
    rect(d, box, NAVY, col)
    draw_label(d, (cx - w // 2, y), txt, CREAM, 1, False, G)
    TEXT_BOXES.append(box)


def colonel_frame(t, frame, mode):
    """Coronel en la sala de radares. mode: 'hook' (atiende en el gancho), 'answer', 'voice', 'smile'."""
    alarm = 1.0 if (mode == 'answer' and A['emergencia'] - 0.05 <= t < SH['answer'][1]) else 0.0
    img = base_bg(t, frame, alarm)
    cast = Cast()
    pick = reach(COL_HIP, 1, (RED_PHONE[0], RED_PHONE[1] - 4))
    brows = True
    expr = 'neutral'
    lean = 0.0
    lh = IDLE_L
    if mode in ('hook', 'answer'):
        tp = T['col_pick1'] if mode == 'hook' else T['col_pick2']
        ringing = (T['ring1'] if mode == 'hook' else T['ring2']) <= t < tp
        g = ease(seg(t, tp - 0.35, tp))
        rh = blend_hand(IDLE_R, pick, g)
        rh = blend_hand(rh, EAR, ease(seg(t, tp + 0.05, tp + 0.45)))
        held = t >= tp
        if mode == 'answer':
            brows = t >= T['brows'] - 0.1 or t < T['col_pick2']
            lean = -0.05 * ease(seg(t, A['como'] - 0.1, A['emergencia']))      # se cuadra
            expr = 'shock' if A['emergencia'] <= t < A['emergencia'] + 0.5 else 'neutral'
            lh = blend_hand(IDLE_L, (-1.5, 13.0), ease(seg(t, A['como'] - 0.1, A['emergencia'])))
    elif mode == 'voice':
        rh, held, ringing = EAR, True, False
        lean = -0.05 * (1 - ease(seg(t, A['pregunto'], A['pregunto'] + 0.3)))
        lean += 0.04 * ease(seg(t, A['pregunto'], A['pregunto'] + 0.3))     # se inclina a escuchar
        expr = 'shock' if t >= A['papa3'] else 'neutral'
    elif mode == 'smile':
        ringing = False
        held = True
        away = (8.0, -3.0)    # aleja el tubo y lo mira: "entendió el error"
        u = pulse(t, T['look_rx'] - 0.1, T['look_rx'] + 0.25, T['back_rx'] - 0.2, T['back_rx'] + 0.1)
        rh = blend_hand(EAR, away, u)
        brows = t < T['smile']
        expr = 'happy' if t >= T['smile'] else ('shock' if u > 0.5 else 'neutral')
        pats = 0.0
        for tt in (T['pat1'], T['pat2']):
            pats = max(pats, pulse(t, tt - 0.15, tt, tt + 0.05, tt + 0.2))
        lh = blend_hand(IDLE_L, blend_hand((4.0, 6.0), BELLY, pats), ease(seg(t, T['smile'], T['smile'] + 0.3)))
        lean = -0.06 * ease(seg(t, T['smile'], T['smile'] + 0.3)) + 0.02 * math.sin(max(0.0, t - T['jo']) * 14) * (t >= T['jo'])
    p = cast.actor(COL_HIP, look=1, hands={'right': rh, 'left': lh}, lean=lean, expr=expr,
                   blink=blink_at(t, 0.6), acc='officer', brows=brows)
    stage = cast.paste(img)
    desk_phone(stage, RED_PHONE[0], RED_PHONE[1], frame, PHONE_R, off_hook=held, ringing=ringing)
    if held:
        hxy = hand_xy(p, 'right')
        lowend = handset(stage, hxy, 1, PHONE_R)
        coil(stage, (RED_PHONE[0] - 8, RED_PHONE[1] + 6), lowend, '#7a2622')
    if mode == 'answer':
        name_tag(ImageDraw.Draw(stage), t, T['tag'], round(COL_HIP[0] * 2), 'CNEL. HARRY SHOUP')
    return stage, p


def split_frame(top, bottom):
    """Pantalla dividida: arriba la casa (y 108-208 del escenario), abajo la base."""
    out = Image.new('RGB', (W, H), NAVY)
    out.paste(top.crop((0, 108, W, 208)), (0, 6))
    out.paste(bottom.crop((0, 108, W, 208)), (0, 112))
    d = ImageDraw.Draw(out)
    d.line((0, 108, W - 1, 108), fill=GOLD)
    d.line((0, 109, W - 1, 109), fill=INK)
    d.line((0, 110, W - 1, 110), fill=GOLD_D)
    return out


def shot_hook(t, frame):
    FACE_BOXES.clear()
    home, _ = kid_frame(t, frame, 'hook')
    if t < SPLIT_T:
        sign_1955(home, t)
        return home
    faces_home = list(FACE_BOXES)
    FACE_BOXES.clear()
    base, _ = colonel_frame(t, frame, 'hook')
    faces_base = list(FACE_BOXES)
    FACE_BOXES[:] = faces_home
    map_faces(0, 0, 1, (0, 108, W, 208, 0, 6))
    a = list(FACE_BOXES)
    FACE_BOXES[:] = faces_base
    map_faces(0, 0, 1, (0, 108, W, 208, 0, 112))
    FACE_BOXES[:] = a + FACE_BOXES
    out = split_frame(home, base)
    d = ImageDraw.Draw(out)
    for cx, y, txt in ((22, 12, '1955'), (22, 116, 'BASE')):
        w, h = text_size(txt, 1, G)
        box = (cx - w // 2 - 2, y - 1, cx + w // 2 + 2, y + h)
        rect(d, box, NAVY, GOLD)
        draw_label(d, (cx - w // 2, y), txt, CREAM, 1, False, G)
        TEXT_BOXES.append(box)
    return out


# ================================================================ EL DIARIO Y EL AVISO
PAPER_HIP = (36.0, HIP_Y)               # en la escena del diario el nene está más a la izquierda (x lógico 72)
PAPER_BOX = (86, 116, 150, 178)        # diario abierto (coordenadas lógicas), a la derecha de la cara del nene
AD_BOX = (114, 146, 148, 175)
NUM_TXT = '3-1225'
WRONG_IDX = 5                          # el último dígito sale mal impreso: 5 -> 8
WRONG_DIGIT = '8'


def newspaper(img, t, open_u=1.0, glow=0.0, digit_state=0.0, circle=0.0, frame=0):
    """Diario de Colorado (genérico, sin marcas). open_u: 0 doblado, 1 abierto."""
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = PAPER_BOX
    xr = round(lerp(x0 + (x1 - x0) // 2, x1, open_u))
    rect(d, (x0, y0, xr, y1), PAPER, INK)
    if open_u < 1:
        d.line((xr - 1, y0 + 1, xr - 1, y1 - 1), fill=PAPER_D)
    if xr - x0 > 40:
        draw_label(d, (x0 + 3, y0 + 2), 'DIARIO', '#2a2f3c', 1, False, G)
    if open_u > 0.6:
        draw_label(d, (x0 + 3, y0 + 11), 'COLORADO', '#2a2f3c', 1, False, G)
    d.line((x0 + 1, y0 + 20, xr - 1, y0 + 20), fill=INK)
    for y in range(y0 + 24, y1 - 3, 4):                 # columnas de texto (líneas grises, sin palabras)
        d.line((x0 + 3, y, x0 + 24, y), fill='#9a927c')
    if open_u >= 1:
        for y in range(y0 + 24, AD_BOX[1] - 2, 4):
            d.line((x0 + 28, y, x1 - 3, y), fill='#9a927c')
        ax0, ay0, ax1, ay1 = AD_BOX
        rect(d, AD_BOX, '#f7f0dc', RED if glow > 0 else INK)
        if glow > 0 and frame % 6 < 4:
            rect(d, (ax0 - 1, ay0 - 1, ax1 + 1, ay1 + 1), None, GOLD)
        # dibujo de Papá Noel (cara redonda, barba y gorro) — sin texto de tienda ni marcas
        cx, cy = ax0 + 9, ay0 + 11
        px_circle(img, cx, cy, 4, fill='#f2c9a8', outline=INK)
        d.polygon([(cx - 5, cy + 1), (cx + 5, cy + 1), (cx + 3, cy + 7), (cx - 3, cy + 7)], fill=WHITE, outline=INK)
        santa_hat(img, cx, cy - 3, 1)
        d.point((cx - 2, cy - 1), fill=INK)
        d.point((cx + 2, cy - 1), fill=INK)
        draw_label(d, (ax0 + 17, ay0 + 4), 'JO', RED, 1, False, G)
        # número de teléfono
        nx, ny = ax0 + 3, ay0 + 20
        x = nx
        for i, ch in enumerate(NUM_TXT):
            col = '#2a2f3c'
            if glow > 0 and i != WRONG_IDX:
                col = '#2a2f3c'
            if i == WRONG_IDX:
                wob = digit_state
                if 0 < wob < 1:          # se tuerce: tiembla de lado a lado
                    dx = (1 if frame % 2 else -1)
                    draw_label(d, (x + dx, ny + (frame % 3 == 0)), ch, '#2a2f3c', 1, False, G)
                elif wob >= 1:
                    draw_label(d, (x, ny), WRONG_DIGIT, RED, 1, False, G)
                    d.point((x + 5, ny + 1), fill=RED)            # manchita de tinta
                    d.point((x + 6, ny + 2), fill=RED_D)
                else:
                    draw_label(d, (x, ny), ch, col, 1, False, G)
                if circle > 0:
                    n = 18
                    for k in range(round(n * circle)):
                        a0 = 2 * math.pi * k / n - 1.2
                        a1 = 2 * math.pi * (k + 1) / n - 1.2
                        px_line(img, round(x + 2 + 5 * math.cos(a0)), round(ny + 4 + 6 * math.sin(a0)),
                                round(x + 2 + 5 * math.cos(a1)), round(ny + 4 + 6 * math.sin(a1)), RED)
            else:
                draw_label(d, (x, ny), ch, col, 1, False, G)
            x += (len(G[ch][0]) + 1)
        TEXT_BOXES.append(AD_BOX)
    TEXT_BOXES.append((x0, y0, xr, y1))      # el diario entero cuenta como cartel: nunca sobre una cara


def ad_frame(t, frame, phase):
    """El nene sostiene el diario abierto con las dos manos en el borde izquierdo."""
    FACE_BOXES.clear()
    img = home_bg(t, frame)
    cast = Cast()
    grip_hi = reach(PAPER_HIP, 1, (PAPER_BOX[0] + 1, PAPER_BOX[1] + 14))
    grip_lo = reach(PAPER_HIP, 1, (PAPER_BOX[0] + 1, PAPER_BOX[1] + 40))
    a0 = SH['ad'][0]
    if phase == 'ad':
        u = ease(seg(t, a0, T['paper_open'] - 0.05))       # sube el diario desde la mesa
        rh = blend_hand(IDLE_R, grip_hi, u)
        lh = blend_hand(IDLE_L, grip_lo, u)
    else:
        rh, lh = grip_hi, grip_lo
    lift = 1 - ease(seg(t, a0, T['paper_open'] - 0.05)) if phase == 'ad' else 0.0
    expr = 'happy' if (phase == 'ad' and t >= A['papa2'] - 0.1) else ('shock' if phase == 'misprint' and t >= T['digit_flip'] else 'neutral')
    p = cast.actor(PAPER_HIP, look=1, hands={'right': rh, 'left': lh}, expr=expr, blink=blink_at(t), acc='beanie')
    stage = cast.paste(img)
    desk_phone(stage, HOME_PHONE[0] + 10, HOME_PHONE[1], frame)            # teléfono colgado en la mesita
    open_u = ease(seg(t, T['paper_open'], T['paper_open'] + 0.35)) if phase == 'ad' else 1.0
    glow = 1.0 if (phase == 'ad' and t >= T['ad_glow']) or (phase == 'misprint' and T['num_glow'] <= t < T['digit_wobble']) else 0.0
    if phase == 'misprint':
        ds = 0.5 if T['digit_wobble'] <= t < T['digit_flip'] else (1.0 if t >= T['digit_flip'] else 0.0)
    elif phase == 'typo':
        ds = 1.0
    else:
        ds = 0.0
    circ = ease(seg(t, T['circle0'], T['circle1'])) if phase == 'typo' else 0.0
    if lift > 0:      # mientras lo levanta, el diario viene de abajo (de la mesa) pegado a las manos
        tmp = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        newspaper(tmp, t, 0.0, 0, 0, 0, frame)
        stage.paste(tmp, (0, round(8 * lift)), tmp)
    else:
        newspaper(stage, t, open_u, glow, ds, circ, frame)
    # pulgares sobre el borde del diario (contacto visible)
    for side in ('right', 'left'):
        hx, hy = hand_xy(p, side)
        stage.putpixel((round(hx) + 1, round(hy) + round(8 * lift)), hex_rgb(WHITE))
    return stage, p


def shot_ad(t, frame):
    stage, _ = ad_frame(t, frame, 'ad')
    if t >= T['zoom_ad']:
        z = ease(seg(t, T['zoom_ad'], T['zoom_ad'] + 0.25))
        if z >= 1:
            out, (x0, y0) = zoom2(stage, 129, 150)
            map_faces(x0, y0, 2)
            TEXT_BOXES[:] = [((a - x0) * 2, (b - y0) * 2, (c - x0) * 2 + 1, (e - y0) * 2 + 1) for a, b, c, e in TEXT_BOXES]
            return out
    return stage


def shot_misprint(t, frame):
    stage, _ = ad_frame(t, frame, 'misprint')
    out, (x0, y0) = zoom2(stage, 129, 150)
    map_faces(x0, y0, 2)
    TEXT_BOXES[:] = [((a - x0) * 2, (b - y0) * 2, (c - x0) * 2 + 1, (e - y0) * 2 + 1) for a, b, c, e in TEXT_BOXES]
    return out


def shot_typo(t, frame):
    return shot_misprint_like(t, frame)


def shot_misprint_like(t, frame):
    stage, _ = ad_frame(t, frame, 'typo')
    out, (x0, y0) = zoom2(stage, 129, 150)
    map_faces(x0, y0, 2)
    TEXT_BOXES[:] = [((a - x0) * 2, (b - y0) * 2, (c - x0) * 2 + 1, (e - y0) * 2 + 1) for a, b, c, e in TEXT_BOXES]
    return out


# ================================================================ LA LÍNEA: del número a la base de radares
POLES = [(18, 120), (62, 112), (106, 104), (150, 96)]


def shot_line(t, frame):
    FACE_BOXES.clear()
    img = Image.new('RGB', (W, H), '#0f1830')
    bayer_gradient(img, 0, 170, hex_rgb('#0b1226'), hex_rgb('#24345c'))
    starfield(img, (0, 0, W - 1, 90), seed=9, frame=frame, dense=0.6)
    d = ImageDraw.Draw(img)
    rect(d, (0, 170, W - 1, H - 1), '#dfe6ef')                      # nieve
    d.line((0, 170, W - 1, 170), fill='#b9c6d8')
    # casita del nene (izquierda, ventana encendida)
    d.polygon([(4, 170), (4, 146), (20, 134), (36, 146), (36, 170)], fill='#5a3a4a', outline=INK)
    d.polygon([(2, 147), (20, 132), (38, 147)], fill='#e9eef4', outline=INK)
    rect(d, (14, 152, 24, 162), GOLD, INK)
    # base militar (derecha): galpón, cerca y antena de radar que gira
    rect(d, (118, 132, 176, 170), '#3d4a3a', INK)
    rect(d, (124, 150, 134, 170), '#2a3328', INK)
    for x in range(140, 174, 8):
        rect(d, (x, 140, x + 4, 146), '#9fc6cc' if (x // 8 + frame // 12) % 3 else GOLD, INK)
    dish_u = ease(seg(t, T['dish'] - 0.2, T['dish'] + 0.2))
    rot = math.cos(t * 3.2)
    cx, cy = 150, 120
    d.line((cx, cy + 4, cx, 132), fill='#8a92a0')
    w = max(1, round(abs(rot) * 11))
    d.ellipse((cx - w, cy - 5, cx + w, cy + 3), fill='#c9ced6' if dish_u > 0 else '#7a828e', outline=INK)
    if T['ping1'] <= t < T['ping1'] + 0.8:
        r = round(lerp(6, 22, seg(t, T['ping1'], T['ping1'] + 0.8)))
        d.arc((cx - r, cy - r, cx + r, cy + r), 200, 340, fill=RADAR)
    for x in range(100, 180, 6):
        d.line((x, 162, x, 170), fill='#6a7488')
    d.line((100, 164, 117, 164), fill='#6a7488')
    # postes y cable (de la casa a la base)
    for (px, py) in POLES:
        d.line((px, py, px, 170), fill=WOOD_D)
        d.line((px - 4, py + 2, px + 4, py + 2), fill=WOOD_D)
    pts = [(36, 150)] + [(px, py + 2) for px, py in POLES[1:-1]] + [(150, 98), (118, 140)]
    wire = []
    for a, b in zip(pts, pts[1:]):
        for k in range(12):
            u = k / 12
            sag = 4 * math.sin(math.pi * u)
            wire.append((lerp(a[0], b[0], u), lerp(a[1], b[1], u) + sag))
    wire.append(pts[-1])
    for a, b in zip(wire, wire[1:]):
        px_line(img, round(a[0]), round(a[1]), round(b[0]), round(b[1]), '#2a2f3c')
    # el pulso de la llamada viaja por el cable
    u = seg(t, T['pulse0'], T['pulse1'])
    if 0 < u < 1:
        i = u * (len(wire) - 1)
        x, y = wire[int(i)]
        for k in range(1, 4):
            j = max(0, int(i) - k * 3)
            img.putpixel((round(wire[j][0]), round(wire[j][1]) - 1), hex_rgb(GOLD_D))
        sparkle(img, x, y - 1, 2, GOLD)
    elif u >= 1 and t < T['pulse1'] + 0.4:
        sparkle(img, 118, 140, 3, GOLD)
    # rótulo genérico de la base (sin siglas)
    if t >= A['centro'] - 0.1:
        g = ease(seg(t, A['centro'] - 0.1, A['centro'] + 0.15))
        box_label(d, 130, round(lerp(20, 34, g)), 'RADARES', 2, CREAM, '#2f3a2c', GOLD)
    # el número del aviso, arriba a la izquierda: de ahí sale la llamada
    box = (6, 26, 62, 46)
    rect(d, box, PAPER, INK)
    TEXT_BOXES.append(box)
    x = 10
    for i, ch in enumerate(NUM_TXT):
        draw_label(d, (x, 33), WRONG_DIGIT if i == WRONG_IDX else ch, RED if i == WRONG_IDX else '#2a2f3c', 1, False, G)
        x += len(G[ch][0]) + 1
    px_line(img, 34, 46, 34, 60, '#2a2f3c')
    px_line(img, 34, 60, 20, 132, '#2a2f3c')
    snowfall(img, t, (0, 60, W - 1, 170), n=24, seed=11)
    return img


# ================================================================ ATIENDE EL CORONEL
def shot_answer(t, frame):
    FACE_BOXES.clear()
    stage, _ = colonel_frame(t, frame, 'answer')
    return stage


def voice_bubble(img, x, y, u, frame):
    """Globo que sale del tubo: gorrito de Papá Noel y signo de pregunta (sin texto citado)."""
    if u <= 0:
        return
    d = ImageDraw.Draw(img)
    w, h = 30, 18
    y = round(y + 3 * (1 - u))
    box = (x - w // 2, y - h, x + w // 2, y)
    rect(d, box, CREAM, INK)
    d.polygon([(x - 10, y), (x - 6, y), (x - 15, y + 5)], fill=CREAM, outline=INK)
    d.line((x - 9, y, x - 7, y), fill=CREAM)
    santa_hat(img, x - 6, y - 4, 1)
    draw_label(d, (x + 4, y - h + 5), '?', RED, 1, False, G)
    if u >= 1 and frame % 8 < 4:
        draw_label(d, (x + 9, y - h + 5), '?', NAVY, 1, False, G)
    TEXT_BOXES.append(box)


def shot_voice(t, frame):
    FACE_BOXES.clear()
    home, _ = kid_frame(t, frame, 'call')
    fh = list(FACE_BOXES)
    FACE_BOXES.clear()
    base, _ = colonel_frame(t, frame, 'voice')
    fb = list(FACE_BOXES)
    FACE_BOXES[:] = fh
    map_faces(0, 0, 1, (0, 108, W, 208, 0, 6))
    a = list(FACE_BOXES)
    FACE_BOXES[:] = fb
    map_faces(0, 0, 1, (0, 108, W, 208, 0, 112))
    FACE_BOXES[:] = a + FACE_BOXES
    out = split_frame(home, base)
    # ondita de la vocecita: sale del tubo del nene (arriba) y baja por la línea
    u = seg(t, A['vocecita'], A['pregunto'])
    if 0 < u < 1:
        d = ImageDraw.Draw(out)
        y = round(lerp(40, 120, u))
        for k in range(3):
            d.arc((112 - 4 - 2 * k, y - 4 - 2 * k, 112 + 4 + 2 * k, y + 4 + 2 * k), 30, 150, fill=CREAM)
    voice_bubble(out, 128, 128, ease(seg(t, T['voice_bubble'] - 0.05, T['voice_bubble'] + 0.15)), frame)
    d = ImageDraw.Draw(out)
    for cx, y, txt in ((22, 12, 'CASA'), (22, 116, 'BASE')):
        w, h = text_size(txt, 1, G)
        box = (cx - w // 2 - 2, y - 1, cx + w // 2 + 2, y + h)
        rect(d, box, NAVY, GOLD)
        draw_label(d, (cx - w // 2, y), txt, CREAM, 1, False, G)
        TEXT_BOXES.append(box)
    return out


def jo_bubble(img, x, y, u, frame):
    if u <= 0:
        return
    d = ImageDraw.Draw(img)
    txt = 'JO JO JO'
    w, h = text_size(txt, 2, G)
    y = round(y + 4 * (1 - u))
    box = (x - w // 2 - 5, y - h - 8, x + w // 2 + 5, y)
    rect(d, box, CREAM, INK)
    d.polygon([(x - 18, y), (x - 10, y), (x - 26, y + 9)], fill=CREAM, outline=INK)
    d.line((x - 17, y, x - 11, y), fill=CREAM)
    jig = (frame // 3) % 2 if u >= 1 else 0
    draw_label(d, (x - w // 2, y - h - 4 - jig), txt, RED, 2, True, G)
    TEXT_BOXES.append(box)


def shot_smile(t, frame):
    FACE_BOXES.clear()
    stage, _ = colonel_frame(t, frame, 'smile')
    out, (x0, y0) = zoom2(stage, 98, 150)
    map_faces(x0, y0, 2)
    TEXT_BOXES[:] = [((a - x0) * 2, (b - y0) * 2, (c - x0) * 2 + 1, (e - y0) * 2 + 1) for a, b, c, e in TEXT_BOXES]
    jo_bubble(out, 126, 82, ease(seg(t, T['jo'] - 0.05, T['jo'] + 0.15)), frame)
    if A['entendio'] <= t < T['back_rx']:          # se da cuenta: chispita sobre la cabeza
        sparkle(out, 64, 34, 3 if frame % 6 < 3 else 2, GOLD)
    return out


# ================================================================ EL EQUIPO ATIENDE A LOS CHICOS
SOLD_A = (61.0, HIP_Y)      # x lógico 122, mira a la izquierda
SOLD_B = (79.0, HIP_Y)      # x lógico 158
PHONES = {'a': (104, 166), 'b': (142, 166), 'c': (170, 166)}
COL_TEAM = (22.0, HIP_Y)    # x lógico 44


def team_stage(t, frame):
    img = base_bg(t, frame)
    cast = Cast()
    # coronel a la izquierda: señala al equipo en "pidió"
    pt = point_to(COL_TEAM, 1, (130, 132))
    u = pulse(t, T['point_team'] - 0.2, T['point_team'] + 0.1, A['contarle'] + 0.2, A['contarle'] + 0.5)
    cast.actor(COL_TEAM, look=1, hands={'right': blend_hand(IDLE_R, pt, u)}, expr='happy',
               blink=blink_at(t, 0.6), acc='officer')
    held = {}
    for key, hip, tp in (('a', SOLD_A, T['pickA']), ('b', SOLD_B, T['pickB'])):
        grab = reach(hip, -1, (PHONES[key][0], PHONES[key][1] - 4))
        g = ease(seg(t, tp - 0.3, tp))
        rh = blend_hand(IDLE_R, grab, g)
        rh = blend_hand(rh, EAR, ease(seg(t, tp + 0.05, tp + 0.4)))
        held[key] = t >= tp
        talk = held[key] and t >= tp + 0.4
        lh = IDLE_L
        if talk and A['donde'] - 0.1 <= t:       # "dónde andaba": señala hacia arriba (el cielo)
            lh = blend_hand(IDLE_L, (-5, -11), pulse(t, A['donde'] - 0.1, A['donde'] + 0.2, A['noel4_end'] + 0.1, A['noel4_end'] + 0.4))
        p = cast.actor(hip, look=-1, hands={'right': rh, 'left': lh}, expr='happy' if talk else 'neutral',
                       blink=blink_at(t, 0.2 if key == 'a' else 0.9), acc='garrison')
        held[key] = (held[key], p)
    stage = cast.paste(img)
    d = ImageDraw.Draw(stage)          # el escritorio tapa las piernas de los soldados (están detrás)
    rect(d, (DESK[0], DESK[1], DESK[2], DESK[3]), '#5b4a3a', INK)
    rect(d, (DESK[0] + 2, DESK[3] + 1, DESK[2] - 2, FLOOR - 1), '#463829', INK)
    d.line((DESK[0] + 30, DESK[3] + 4, DESK[0] + 30, FLOOR - 3), fill='#33291e')
    ringing = {'a': T['ringA'] <= t < T['pickA'], 'b': T['ringB'] <= t < T['pickB'], 'c': t >= T['ringC']}
    for key in ('a', 'b', 'c'):
        h, p = held.get(key, (False, None))
        desk_phone(stage, PHONES[key][0], PHONES[key][1], frame, PHONE_K, off_hook=h, ringing=ringing[key])
        if h:
            hxy = hand_xy(p, 'right')
            lowend = handset(stage, hxy, -1)
            coil(stage, (PHONES[key][0] + 8, PHONES[key][1] + 6), lowend)
    return stage


def shot_team(t, frame):
    FACE_BOXES.clear()
    stage = team_stage(t, frame)
    # "dónde andaba Papá Noel": puntitos de ruta en la pantalla de radar (el trineo que buscan)
    if t >= T['route']:
        d = ImageDraw.Draw(stage)
        n = min(6, 1 + int((t - T['route']) / 0.12))
        for k in range(n):
            ang = -2.2 + k * 0.45
            d.point((round(122 + 10 * math.cos(ang)), round(92 + 10 * math.sin(ang))), fill=GOLD)
        if n == 6:
            sparkle(stage, round(122 + 10 * math.cos(0.05)), round(92 + 10 * math.sin(0.05)), 1, GOLD)
    return stage


# ================================================================ EL MAPA TRANSPARENTE
DRAWER = (63.0, HIP_Y)      # x lógico 126, detrás de la placa
BOARD = (16, 34, 170, 200)


def map_stage(t, frame, with_actor=True):
    img = base_bg(t, frame)
    cast = Cast()
    tip, _ = sleigh_tip(t)
    if tip is not None:
        rh = reach(DRAWER, -1, tip)
    else:
        rh = IDLE_R
    a0 = SH['map'][0]
    rh = blend_hand(IDLE_R, rh, ease(seg(t, a0, T['draw0']))) if t < T['draw0'] else rh
    if t >= STROKE_TIMES[-1][1]:
        rh = blend_hand(reach(DRAWER, -1, SLEIGH_STROKES[-1][-1]), (-3.0, 13.0), ease(seg(t, STROKE_TIMES[-1][1], STROKE_TIMES[-1][1] + 0.2)))   # la mano baja a su costado, lejos del dibujo
    p = cast.actor(DRAWER, look=-1, hands={'right': rh}, expr='happy' if t >= STROKE_TIMES[2][1] else 'neutral',
                   blink=blink_at(t, 0.4), acc='garrison')
    if with_actor:
        stage = cast.paste(img)
        hx, hy = hand_xy(p, 'right')
        d = ImageDraw.Draw(stage)
        d.line((round(hx), round(hy), round(hx) - 2, round(hy) - 3), fill=GREASE)
    else:          # plano detalle de la placa: el soldado queda fuera de cuadro (a la derecha)
        stage = img.copy()
        FACE_BOXES.clear()      # lápiz graso en la mano
    # placa de plexiglás delante (transparente): tinte + bordes + continentes
    over = Image.new('RGB', (W, H), PLEX)
    mask = Image.new('L', (W, H), 0)
    ImageDraw.Draw(mask).rectangle(BOARD, fill=46)
    stage.paste(over, (0, 0), mask)
    d = ImageDraw.Draw(stage)
    d.rectangle(BOARD, outline=PLEX_E)
    d.rectangle((BOARD[0] - 2, BOARD[1] - 2, BOARD[2] + 2, BOARD[3] + 2), outline='#6a7488')
    cont = [(30, 60), (60, 50), (84, 58), (90, 74), (80, 96), (66, 104), (60, 124), (50, 118), (44, 98), (30, 84)]
    d.polygon(cont, outline=TEAL)
    d.polygon([(118, 66), (150, 60), (160, 80), (146, 96), (126, 90)], outline=TEAL)
    for x in range(BOARD[0] + 14, BOARD[2], 22):
        for y in range(BOARD[1] + 6, BOARD[3], 4):
            d.point((x, y), fill='#5a7f92')
    # el trineo dibujado (trazos completos + el trazo en curso)
    for k, (s0, s1) in enumerate(STROKE_TIMES):
        pts = SLEIGH_STROKES[k]
        if t < s0:
            break
        u = seg(t, s0, s1)
        total = _lens[k] * u
        acc = 0.0
        for a, b in zip(pts, pts[1:]):
            L = math.dist(a, b)
            if acc + L <= total:
                px_line(stage, a[0], a[1], b[0], b[1], GREASE)
            else:
                f = (total - acc) / L if L else 0
                if f > 0:
                    px_line(stage, a[0], a[1], round(lerp(a[0], b[0], f)), round(lerp(a[1], b[1], f)), GREASE)
                break
            acc += L
    if t >= STROKE_TIMES[0][0]:
        TEXT_BOXES.append(SLEIGH_BOX)
    if t >= STROKE_TIMES[-1][1]:
        sparkle(stage, SLEIGH_O[0] - 1, SLEIGH_O[1] + 4, 2 if frame % 6 < 3 else 1, GOLD)   # nariz del reno
    return stage, p


def sleigh_tip(t):
    for k, (s0, s1) in enumerate(STROKE_TIMES):
        if s0 <= t < s1:
            pts = SLEIGH_STROKES[k]
            total = _lens[k] * seg(t, s0, s1)
            acc = 0.0
            for a, b in zip(pts, pts[1:]):
                L = math.dist(a, b)
                if acc + L >= total:
                    f = (total - acc) / L if L else 0
                    return (lerp(a[0], b[0], f), lerp(a[1], b[1], f)), k
                acc += L
            return pts[-1], k
        if k + 1 < len(STROKE_TIMES) and s1 <= t < STROKE_TIMES[k + 1][0]:
            nxt = SLEIGH_STROKES[k + 1][0]
            prv = SLEIGH_STROKES[k][-1]
            return lerp2(prv, nxt, ease(seg(t, s1, STROKE_TIMES[k + 1][0]))), k
    return None, None


def shot_map(t, frame):
    FACE_BOXES.clear()
    if t >= T['insert_map']:
        return sleigh_insert(map_stage(t, frame, with_actor=False)[0], frame)
    stage, _ = map_stage(t, frame)
    if t >= T['zoom_map']:
        out, (x0, y0) = zoom2(stage, 118, 150)
        map_faces(x0, y0, 2)
        TEXT_BOXES[:] = [((a - x0) * 2, (b - y0) * 2, (c - x0) * 2 + 1, (e - y0) * 2 + 1) for a, b, c, e in TEXT_BOXES]
        return out
    return stage


def sleigh_insert(stage, frame):
    """Plano detalle 4x (entero, vecino más cercano) de la placa con el trineo terminado: sin cara ni mano en cuadro."""
    x0, y0 = SLEIGH_O[0] - 11, 144                   # recorte 45x80 centrado en el trineo (el soldado queda fuera de este plano)
    crop = stage.crop((x0, y0, x0 + 45, y0 + 80)).resize((W, H), Image.Resampling.NEAREST)
    fill = stage.getpixel((x0 + 3, 168))
    out = Image.new('RGB', (W, H), fill)
    out.paste(crop, (0, 70))
    d = ImageDraw.Draw(out)
    for gx in range(BOARD[0] + 14, BOARD[2], 22):     # puntos de la grilla de la placa, continuados en el relleno
        X = (gx - x0) * 4
        if 0 <= X < W:
            for Y in range(2, 70, 16):
                d.rectangle((X, Y, X + 3, Y + 3), fill='#5a7f92')
    FACE_BOXES.clear()
    TEXT_BOXES.clear()
    return out


# ================================================================ HOY: el radar sigue al trineo
OPER = (20.0, HIP_Y)          # x lógico 40


def sleigh_icon(img, x, y, col=GOLD):
    d = ImageDraw.Draw(img)
    x, y = round(x), round(y)
    d.line((x - 4, y + 2, x + 3, y + 2), fill=col)
    rect(d, (x - 3, y - 1, x + 1, y + 1), RED)
    d.point((x - 1, y - 2), fill=WHITE)
    d.line((x + 2, y, x + 5, y - 1), fill=col)
    rect(d, (x + 6, y - 2, x + 8, y - 1), WOOD)
    d.point((x + 9, y - 3), fill=WOOD_D)


def blip_path(u):
    return (lerp(158, 30, u), 92 - 30 * math.sin(math.pi * u) + 10 * u)


def shot_today(t, frame):
    FACE_BOXES.clear()
    img = Image.new('RGB', (W, H), '#121826')
    bayer_gradient(img, 0, FLOOR, hex_rgb('#0e1420'), hex_rgb('#1e2a3e'))
    d = ImageDraw.Draw(img)
    rect(d, (0, FLOOR, W - 1, H - 1), '#23262e')
    d.line((0, FLOOR, W - 1, FLOOR), fill='#5a6478')
    rect(d, (8, 26, 172, 146), '#1b1e26', INK)                       # pantalla grande moderna
    rect(d, (11, 29, 169, 143), '#0a1b2c')
    for x in range(11, 170, 12):
        d.line((x, 29, x, 143), fill='#10283e')
    for y in range(29, 144, 12):
        d.line((11, y, 169, y), fill='#10283e')
    rng = random.Random(8)
    for _ in range(10):
        cx, cy, r = rng.randrange(24, 158), rng.randrange(44, 132), rng.randrange(6, 13)
        d.ellipse((cx - r, cy - r // 2, cx + r, cy + r // 2), fill='#1f5a44')
    # consola moderna delante
    rect(d, (70, 172, 178, 178), '#6b7584', INK)
    rect(d, (74, 179, 172, FLOOR - 1), '#4b5566', INK)
    for x in range(84, 168, 16):
        rect(d, (x, 160, x + 12, 170), '#1b1e26', INK)
        d.line((x + 2, 165, x + 2 + (int(t * 4) + x) % 9, 165), fill='#71e0b0')
    # el trineo cruza el mapa dejando su ruta
    u = seg(t, T['blip0'], SH['today'][1] + 0.3)
    if u > 0:
        n = int(u * 40)
        for k in range(0, n, 2):
            x, y = blip_path(k / 40)
            d.point((round(x), round(y)), fill=GOLD_D)
        x, y = blip_path(u)
        sleigh_icon(img, x, y)
        if frame % 8 < 5:
            px_circle(img, round(x), round(y), 6, outline=RADAR)
    if t >= T['hoy_label']:
        g = ease(seg(t, T['hoy_label'], T['hoy_label'] + 0.2))
        box_label(d, 34, round(lerp(8, 12, g)), 'HOY', 2, CREAM, '#2f3a2c', GOLD)
    if t >= T['date_label']:
        g = ease(seg(t, T['date_label'], T['date_label'] + 0.2))
        box_label(d, 138, round(lerp(8, 12, g)), '24 DIC.', 2, CREAM, '#7a2a30', GOLD)
        for k in range(5):
            if (frame // 4 + k) % 3:
                sparkle(img, 24 + k * 31, 136 - (k % 2) * 6, 1, CREAM)
    cast = Cast()
    if u > 0:
        bx, by = blip_path(u)
        pt = point_to(OPER, 1, (bx, by))
        g = ease(seg(t, T['blip0'] - 0.1, T['blip0'] + 0.25))
        rh = blend_hand(IDLE_R, pt, g)
    else:
        rh = IDLE_R
    cast.actor(OPER, look=1, hands={'right': rh}, expr='happy' if t >= T['blip0'] else 'neutral',
               blink=blink_at(t, 0.3), acc='headset')
    return cast.paste(img)


# ================================================================ PREGUNTA Y FINAL
def question_stage(t, frame):
    FACE_BOXES.clear()
    stage, p = kid_frame(t, frame, 'question')
    d = ImageDraw.Draw(stage)
    q = ease(seg(t, T['qmark'] - 0.1, T['qmark'] + 0.15))
    if q > 0 and t < END_SPEECH:
        sc = 4 if q >= 1 else 3
        w, h = text_size('?', sc, G)
        draw_label(d, (124 - w // 2, 60), '?', GOLD, sc, True, G)
        TEXT_BOXES.append((124 - w // 2, 60, 124 + w // 2 + sc, 60 + h + sc))
        santa_hat(stage, 124, 56, 2)
    return stage


def shot_question(t, frame):
    return question_stage(t, frame)


ENDING = EndingPlan(lines=('A VECES EL ERROR', 'ES EL REGALO.'), start_frame=round(END_SPEECH * FPS),
                    fps=Fraction(FPS, 1), frames_per_character=2, canvas=(W, H), font_scale=1,
                    line_y=(44, 57), margin=20)   # recuadro arriba, lejos de la cabeza del nene (cabeza desde y=122)
END_BOX = (24, 36, 155, 68)


def shot_ending(t, frame):
    img = question_stage(t, frame)
    dim = Image.new('RGB', (W, H), '#0b0d16')
    img = Image.blend(img, dim, 0.35 * ease(seg(t, END_SPEECH, END_SPEECH + 0.5)))
    ImageDraw.Draw(img).rectangle(END_BOX, fill=NAVY, outline=GOLD_D)
    TEXT_BOXES.append(END_BOX)
    img = ENDING.draw(img, frame, colors=(CREAM, GOLD))
    return Image.blend(img, Image.new('RGB', (W, H), '#000000'), ease(seg(t, DUR - 0.7, DUR)))


SHOT_FN = {
    'hook': shot_hook, 'ad': shot_ad, 'misprint': shot_misprint, 'line': shot_line, 'answer': shot_answer,
    'voice': shot_voice, 'smile': shot_smile, 'team': shot_team, 'map': shot_map, 'today': shot_today,
    'typo': shot_typo, 'question': shot_question, 'ending': shot_ending,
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
