#!/usr/bin/env python3
"""Proyecto B3 (TV retro), 9:16 nativo: "La primera tarjeta de Navidad causó escándalo".
Armado a partir de plantillas/B3-build_project.py y del B3 aprobado de runs/2026-12-20/v1-B3: misma paleta, tipografía,
márgenes, zona segura, utilidades, acabado TV y estructura de proyecto; solo cambian escenas, textos y tiempos
(tiempos reales de la voz). Plano de diseño: 1280 x 2275.56. Zona segura: x 77-1126, y 182-1680 (encima de los subtítulos)."""
import os
import re
import json, math, random, sys
from pathlib import Path

RUN = Path(__file__).resolve().parent.parent
TV_CLEAN = '--clean' in sys.argv          # prueba limpia de la interacción más difícil (sin acabado TV)
OUT = RUN / ('project-clean.json' if TV_CLEAN else 'project.json')

words = json.load(open(RUN / 'audio/words.json'))['words']
voice = json.load(open(RUN / 'audio/voz.json'))
LEAD, TAIL = 0.3, 1.2
W = lambda i: words[i]['start'] + LEAD          # tiempo absoluto de inicio de la palabra i
WE = lambda i: words[i]['end'] + LEAD
DUR = math.floor((voice['duracion_s'] - 0.0005 + LEAD + TAIL) * 1000) / 1000   # voz.json redondea a ms: nunca pasarse del audio real

# ---------- subtítulos semánticos (rangos de palabras, en orden; una línea cada uno, <= 24 caracteres) ----------
CUES = [(0, 2), (3, 5), (6, 8), (9, 9), (10, 11), (12, 14),
        (15, 16), (17, 19), (20, 21), (22, 24),
        (25, 28), (29, 30), (31, 32), (33, 34), (35, 36),
        (37, 39), (40, 41),
        (42, 44), (45, 47), (48, 50), (51, 53), (54, 55),
        (56, 58), (59, 60), (61, 63),
        (64, 67), (68, 70),
        (71, 73), (74, 76), (77, 78), (79, 80),
        (81, 83), (84, 87),
        (88, 90), (91, 93),
        (94, 97), (98, 100), (101, 102), (103, 104),
        (105, 106), (107, 108), (109, 110), (111, 112),
        (113, 115), (116, 118), (119, 121)]
captions = []
for k, (a, b) in enumerate(CUES):
    start = W(a)
    end = W(CUES[k + 1][0]) - 0.02 if k + 1 < len(CUES) else DUR - 0.2
    end = min(end, WE(b) + 0.9) if k + 1 < len(CUES) else end
    captions.append({'start': round(start, 3), 'end': round(end, 3), 'text': ' '.join(w['word'] for w in words[a:b + 1]).upper()})
assert ' '.join(c['text'] for c in captions) == ' '.join(w['word'] for w in words).upper()
assert max(len(c['text']) for c in captions) <= 24, max(captions, key=lambda c: len(c['text']))
cue_of = lambda i: next(k for k, (a, b) in enumerate(CUES) if a <= i <= b)

# ---------- paleta y utilidades (iguales a la plantilla) ----------
WHITE, LIGHT, GRAY, MID, DARK, SCREEN, RED, LABEL = '#e7e9eb', '#d0d2d4', '#858990', '#5b5f66', '#2a2d32', '#0b0c0e', '#d24a3c', '#8d9197'
PANEL = '#17191c'
rnd = random.Random(42)

def rect(id, x, y, w, h, fill=WHITE, r=0, **kw): return dict(type='rect', id=id, x=x, y=y, w=w, h=h, radius=r, fill=fill, **kw)
def ell(id, x, y, w, h, fill=WHITE, **kw): return dict(type='ellipse', id=id, x=x, y=y, w=w, h=h, fill=fill, **kw)
def path(id, cmds, fill='none', stroke=WHITE, lw=6, **kw): return dict(type='path', id=id, commands=cmds, fill=fill, stroke=stroke, lineWidth=lw, **kw)
def text(id, s, x, y, size=40, color=LABEL, bold=True, w=1000, **kw): return dict(type='text', id=id, text=s, x=x, y=y, size=size, color=color, bold=bold, w=w, **kw)
def group(id, x, y, children, **kw): return dict(type='group', id=id, x=x, y=y, children=children, **kw)
def motion(role, reason): return {'role': role, 'reason': reason}

def mirror(layers):
    """Espeja horizontalmente dibujos (la escala negativa no está permitida en B3)."""
    out = []
    for l in layers:
        l = dict(l)
        t = l.get('type')
        if t in ('rect', 'ellipse'): l['x'] = -(l['x'] + l['w'])
        elif t == 'path': l['commands'] = [[c[0]] + [(-v if i % 2 == 0 else v) for i, v in enumerate(c[1:])] for c in l['commands']]
        elif t == 'group':
            l['x'] = -l['x']; l['pivotX'] = -l.get('pivotX', 0); l['children'] = mirror(l['children'])
            if 'angle' in l: l['angle'] = -l['angle']
            if l.get('keys'): l['keys'] = [dict(k, **({'angle': -k['angle']} if 'angle' in k else {}), **({'x': -k['x']} if 'x' in k else {})) for k in l['keys']]
        out.append(l)
    return out

def stars(id, n, box, seed):
    r = random.Random(seed); x0, y0, x1, y1 = box
    return group(id, 0, 0, [ell(f'{id}-{i}', r.uniform(x0, x1), r.uniform(y0, y1), s, s, fill=r.choice(['#5b5f66', '#858990', '#3c3f45']))
                            for i, s in enumerate(r.choice([5, 6, 8]) for _ in range(n))])

def pop(t, dur=0.3, s0=0.35):
    """Aparece en t (relativo a la toma) creciendo desde casi cero."""
    return [{'t': 0, 'alpha': 0, 'scaleX': s0, 'scaleY': s0}, {'t': t, 'alpha': 0, 'scaleX': s0, 'scaleY': s0},
            {'t': t + 0.002, 'alpha': 1, 'scaleX': s0, 'scaleY': s0}, {'t': t + dur, 'alpha': 1, 'scaleX': 1, 'scaleY': 1}]
def grow_up(t, dur=0.3):
    """Crece hacia arriba desde su base (origen del grupo)."""
    return [{'t': 0, 'alpha': 0, 'scaleY': 0.3}, {'t': t, 'alpha': 0, 'scaleY': 0.3}, {'t': t + 0.002, 'alpha': 1, 'scaleY': 0.3}, {'t': t + dur, 'alpha': 1, 'scaleY': 1}]
def show_at(t): return [{'t': 0, 'alpha': 0}, {'t': t, 'alpha': 0}, {'t': t + 0.002, 'alpha': 1}]
def hide_at(t): return [{'t': 0, 'alpha': 1}, {'t': t, 'alpha': 1}, {'t': t + 0.01, 'alpha': 0}]

# ---------- dibujos del tema: personas, copas, tarjeta, sobre ----------
def glass(id, x, y, s=1.0, fill=LIGHT):
    """Copa de vino con la base en (x, y): cáliz, tallo y pie en un solo trazo relleno."""
    return group(id, x, y, [path(f'{id}-shape', [['M', -18, -62], ['L', 18, -62], ['Q', 18, -30, 0, -28], ['Q', -18, -30, -18, -62], ['Z'],
                                                 ['M', -3, -30], ['L', 3, -30], ['L', 3, -6], ['L', -3, -6], ['Z'],
                                                 ['M', -13, -8], ['L', 13, -8], ['L', 13, 0], ['L', -13, 0], ['Z']], fill=fill, stroke='none', lw=1)], scaleX=s, scaleY=s)

def box_cmds(x, y, w, h):
    return [['M', x, y], ['L', x + w, y], ['L', x + w, y + h], ['L', x, y + h], ['Z']]
def circle_cmds(cx, cy, r):
    k = 0.5523 * r
    return [['M', cx + r, cy], ['C', cx + r, cy + k, cx + k, cy + r, cx, cy + r], ['C', cx - k, cy + r, cx - r, cy + k, cx - r, cy],
            ['C', cx - r, cy - k, cx - k, cy - r, cx, cy - r], ['C', cx + k, cy - r, cx + r, cy - k, cx + r, cy], ['Z']]

def person(id, x, y, s=1.0, arm_keys=None, arm_reason='', coat=WHITE, flip=False, cup=False, hat=False, arm_angle=None, hand_item=None, legs=True):
    """Persona de pie (cabeza circular sin cara, regla B3). Brazo delantero articulado en el hombro (40, -122).
    cup: copa en la mano que se mantiene derecha aunque el brazo gire (contrarrotación)."""
    arm = [path(f'{id}-arm-a', [['M', 0, 0], ['L', 0, 112]], stroke=coat, lw=24), ell(f'{id}-hand', -14, 110, 28, 28, fill=WHITE)]
    if cup:
        ck = [{'t': k['t'], 'angle': -k['angle']} for k in arm_keys] if arm_keys else None
        arm.append(group(f'{id}-cup', 0, 112, [glass(f'{id}-cupg', 0, 18, 1.0)], **({'keys': ck} if ck else {'angle': -(arm_angle or 0)})))
    if hand_item: arm += hand_item
    ch = [ell(f'{id}-head', -46, -250, 92, 92, fill=WHITE),
          rect(f'{id}-coat', -52, -150, 104, 230, fill=coat, r=36),
          *([path(f'{id}-legs', [['M', -22, 70], ['L', -26, 210], ['M', 22, 70], ['L', 28, 210]], stroke=WHITE, lw=30)] if legs else []),
          path(f'{id}-arm-back', [['M', -40, -120], ['L', -52, -10]], stroke=coat, lw=24)]
    if hat:
        ch += [rect(f'{id}-hat-top', -34, -312, 68, 66, fill=MID, r=6), rect(f'{id}-hat-brim', -56, -252, 112, 12, fill=MID, r=5)]
    g = {}
    if arm_keys: g = {'keys': arm_keys, 'motion': motion('actor', arm_reason)}
    elif arm_angle is not None: g = {'angle': arm_angle}
    ch.append(group(f'{id}-arm', 40, -122, arm, pivotX=0, pivotY=0, **g))
    return group(id, x, y, mirror(ch) if flip else ch, scaleX=s, scaleY=s)

def seated_person(id, x, y, head_keys=None, arm_angle=-0.35):
    """Persona sentada de perfil mirando a la derecha; cabeza circular sin cara (regla B3)."""
    arm = [path(f'{id}-arm-up', [['M', 0, 0], ['Q', 30, 40, 70, 58]], stroke=WHITE, lw=22),
           path(f'{id}-arm-lo', [['M', 70, 58], ['L', 132, 40]], stroke=WHITE, lw=20)]
    ch = [path(f'{id}-chair', [['M', -70, 40], ['L', -60, 250], ['L', 140, 250], ['L', 150, 330], ['M', -60, 250], ['L', -70, 330],
                               ['M', -70, 40], ['Q', -72, -20, -30, -30]], stroke=GRAY, lw=14),
          rect(f'{id}-torso', -40, -10, 92, 190, fill=WHITE, r=40),
          path(f'{id}-thigh', [['M', 0, 170], ['L', 150, 178]], stroke=WHITE, lw=44),
          path(f'{id}-shin', [['M', 150, 178], ['L', 158, 320]], stroke=WHITE, lw=38),
          group(f'{id}-head', -16, -118, [ell(f'{id}-head-shape', 0, 0, 96, 96, fill=WHITE)], pivotX=48, pivotY=100,
                **({'keys': head_keys, 'motion': motion('actor', 'La cabeza se inclina, agobiado por la pila de cartas')} if head_keys else {})),
          group(f'{id}-arm', 20, 30, arm, pivotX=0, pivotY=0, angle=arm_angle)]
    return group(id, x, y, ch)

def card(id, w, h, people=True):
    """La tarjeta de 1843 en chico: marco claro con tres paneles oscuros (el del centro más ancho)."""
    m = max(6, w * 0.04); side = (w - 4 * m) * 0.27; mid = w - 4 * m - 2 * side
    kids = [rect(f'{id}-paper', -w / 2, -h / 2, w, h, fill=LIGHT, r=max(4, w * 0.03)),
            path(f'{id}-panels', box_cmds(-w / 2 + m, -h / 2 + m, side, h - 2 * m) + box_cmds(-w / 2 + 2 * m + side, -h / 2 + m, mid, h - 2 * m) +
                 box_cmds(w / 2 - m - side, -h / 2 + m, side, h - 2 * m), fill=PANEL, stroke='none', lw=1)]
    if people and w >= 200:
        r = w * 0.035; cx0 = -w / 2 + 2 * m + side
        kids += [path(f'{id}-heads', sum((circle_cmds(cx0 + mid * f, -h * 0.12, r) for f in (0.25, 0.5, 0.75)), []), fill=WHITE, stroke='none', lw=1),
                 path(f'{id}-grays', box_cmds(cx0 + mid * 0.12, h * 0.05, mid * 0.76, max(4, h * 0.035)) + circle_cmds(-w / 2 + m + side * 0.5, -h * 0.05, r) +
                      circle_cmds(w / 2 - m - side * 0.5, -h * 0.05, r), fill=GRAY, stroke='none', lw=1)]
    return kids

def envelope(id, cx, cy, w, h, card_group, flap_t=None, **kw):
    """Sobre: fondo, solapa abierta (detrás), tarjeta, bolsillo delantero y solapa cerrada (que se oculta al abrirse)."""
    kids = [rect(f'{id}-back', -w / 2, -h / 2, w, h, fill=MID, r=14),
            path(f'{id}-flap-open', [['M', -w / 2, -h / 2], ['L', 0, -h / 2 - h * 0.5], ['L', w / 2, -h / 2], ['Z']], fill=GRAY, stroke='none', lw=1,
                 **({'keys': show_at(flap_t), 'motion': motion('prop', 'La solapa queda abierta')} if flap_t is not None else {})),
            card_group,
            path(f'{id}-front', [['M', -w / 2, -h / 2 + 8], ['L', 0, h * 0.12], ['L', w / 2, -h / 2 + 8], ['L', w / 2, h / 2], ['L', -w / 2, h / 2], ['Z']],
                 fill=WHITE, stroke=GRAY, lw=4)]
    if flap_t is not None:
        kids.append(path(f'{id}-flap-closed', [['M', -w / 2, -h / 2], ['L', 0, h * 0.14], ['L', w / 2, -h / 2], ['Z']], fill=LIGHT, stroke=GRAY, lw=4, keys=hide_at(flap_t),
                         motion=motion('prop', 'La solapa cerrada se abre')))
    return group(id, cx, cy, kids, **kw)

def mini_cards(prefix, n_cols, n_rows, x0, y0, cw=96, chh=70, gx=18, gy=22):
    """Grilla de copias de la tarjeta (posición de cada una)."""
    return [(f'{prefix}{r * n_cols + c}', x0 + c * (cw + gx) + cw / 2, y0 + r * (chh + gy) + chh / 2) for r in range(n_rows) for c in range(n_cols)]

shots, sfx = [], []
def region(id, role, layer_ids, x, y, w, h, intent):
    x0, y0, x1, y1 = max(x, 78), max(y, 184), min(x + w, 1125), min(y + h, 1678)
    x, y, w, h = x0, y0, x1 - x0, y1 - y0
    return {'id': id, 'role': role, 'layer_ids': layer_ids, 'region': {'x': x, 'y': y, 'w': w, 'h': h}, 'intent': intent}
def ev(id, cue_word, kind, layer_ids, start, end, before, after, purpose):
    ov = [max(0, min(end, c['end']) - max(start, c['start'])) for c in captions]
    cue = cue_of(cue_word) if ov[cue_of(cue_word)] > 0.02 else max(range(len(captions)), key=ov.__getitem__)
    return {'id': id, 'cue_index': cue, 'kind': kind, 'layer_ids': layer_ids, 'start': round(start, 3), 'end': round(end, 3),
            'before': before, 'after': after, 'purpose': purpose}
def S(path, t, gain, **kw): return dict({'kind': 'file', 'path': path, 'time': round(t, 3), 'gain': gain}, **kw)
LIB = 'sfx/biblioteca/audio/'
TICK, TICK4, CLICK, SWISH, ERASE, DROP, GLASS, ERR = (LIB + 'kenney-interface/tick_002.ogg', LIB + 'kenney-interface/tick_004.ogg', LIB + 'kenney-interface/click_002.ogg',
                                                    LIB + 'artisticdude-swishes/swish-1.wav', LIB + 'fupi-erase/erase_0.wav', LIB + 'kenney-interface/drop_002.ogg',
                                                    LIB + 'kenney-interface/glass_002.ogg', LIB + 'kenney-interface/error_004.ogg')

# Límites de toma: al inicio de cada frase (beat) del guion
B = [0, W(9) - 0.12, W(15) - 0.12, W(25) - 0.12, W(37) - 0.12, W(42) - 0.12, W(64) - 0.12, W(71) - 0.12, W(81) - 0.12,
     W(88) - 0.12, W(94) - 0.12, W(105) - 0.12, DUR]
B = [round(b, 3) for b in B]
rel = lambda shot_start, t: round(t - shot_start, 3)
CX = 600
FULL = (90, 190, 1030, 1480)

# ===== TOMA 1 · Gancho: el sobre se abre, sale la tarjeta y tiembla un signo de exclamación (b1) =====
s0, e0 = B[0], B[1]; R = lambda t: rel(s0, t)
ENV_W, ENV_H = 560, 360
T_FLAP, T_OUT0, T_OUT1, T_BANG = R(W(2)), R(W(2)) + 0.12, R(W(4)) + 0.25, R(W(7))
c1 = group('s1-card', 0, 0, card('s1-card-art', ENV_W - 70, ENV_H - 50), pivotX=0, pivotY=0,
           keys=[{'t': 0, 'y': 20}, {'t': T_OUT0, 'y': 20}, {'t': T_OUT1, 'y': -300}],
           motion=motion('prop', 'La tarjeta sale del sobre hacia arriba'))
env1 = envelope('s1-env', CX, 1200, ENV_W, ENV_H, c1, flap_t=T_FLAP, keys=pop(R(W(0)), 0.3), motion=motion('prop', 'Aparece el sobre cerrado'))
bang_keys = pop(T_BANG, 0.2, 0.3)
tq = T_BANG + 0.2; sgn = 1
while tq < R(WE(8)) + 0.25:
    bang_keys.append({'t': round(tq + 0.09, 3), 'angle': 0.14 * sgn}); tq += 0.09; sgn = -sgn
bang_keys.append({'t': round(tq + 0.12, 3), 'angle': 0})
bang = group('s1-bang', 930, 700, [rect('s1-bang-bar', -22, -170, 44, 170, fill=LIGHT, r=22), ell('s1-bang-dot', -24, 24, 48, 48, fill=LIGHT)],
             pivotX=0, pivotY=60, keys=bang_keys, motion=motion('information', 'Un signo de exclamación aparece y tiembla: escándalo'))
sh = {'start': s0, 'end': e0, 'layers': [
    stars('s1-stars', 34, (100, 220, 1100, 1600), 11),
    group('s1-scene', 0, 0, [env1, bang,
                             text('s1-label', 'ESCÁNDALO', 170, 560, size=60, color=WHITE, **{'from': T_BANG + 0.3})])],
    'portrait': {'intent': 'El sobre ocupa el centro bajo del cuadro; la tarjeta sube fuera de él y arriba a la derecha tiembla el signo de exclamación.',
                 'background_ids': ['s1-stars'],
                 'regions': [region('s1-r', 'prop', ['s1-scene'], *FULL, 'Sobre completo, tarjeta afuera, exclamación y rótulo.')]},
    'b3_semantics': {'events': [
        ev('s1-env-in', 0, 'state_change', ['s1-env'], W(0), W(0) + 0.3, 'Cuadro con estrellas, sin objetos', 'Sobre cerrado en el centro', 'Presentar la carta navideña'),
        ev('s1-open', 2, 'action', ['s1-env-flap-closed', 's1-env-flap-open', 's1-card'], s0 + T_FLAP, s0 + T_OUT1, 'Sobre cerrado',
           'Solapa abierta y la tarjeta afuera, arriba del sobre', 'Mostrar la primera tarjeta de Navidad'),
        ev('s1-scandal', 8, 'state_change', ['s1-bang'], s0 + T_BANG, s0 + T_BANG + 0.2 + 0.9, 'Tarjeta sin reacción', 'Signo de exclamación que tiembla al lado de la tarjeta', 'Decir visualmente que causó un escándalo')],
        'graphics': [{'id': 's1-env-flap-closed', 'role': 'artwork', 'event_id': 's1-open'}, {'id': 's1-env-flap-open', 'role': 'artwork', 'event_id': 's1-open'}]}}
shots.append(sh)
sfx += [S(SWISH, W(0), 0.2), S(CLICK, s0 + T_FLAP, 0.3), S(SWISH, s0 + T_OUT0, 0.16), S(ERR, s0 + T_BANG, 0.32)]

# ===== TOMA 2 · Londres, 1843: techos y chimeneas, y el año dígito por dígito (b2) =====
s1, e1 = B[1], B[2]; R = lambda t: rel(s1, t)
BASE = 1380
HOUSES = [(190, 150, 260, 'g'), (330, 160, 340, 'w'), (470, 0, 0, 'dome'), (750, 150, 300, 'g'), (900, 150, 380, 'w'), (1040, 110, 250, 'g')]
houses, chim = [], []
t_h0 = R(W(9))
for k, (hx, hw, hh, kind) in enumerate(HOUSES):
    hid = f's2-h{k}'; t = t_h0 + 0.12 * k
    if kind == 'dome':
        kids = [rect(f'{hid}-body', -120, -230, 240, 230, fill=GRAY, r=4), ell(f'{hid}-dome', -105, -360, 210, 230, fill=LIGHT),
                rect(f'{hid}-drum', -120, -250, 240, 30, fill=GRAY, r=4), rect(f'{hid}-lantern', -16, -420, 32, 70, fill=LIGHT, r=6),
                ell(f'{hid}-ball', -14, -446, 28, 28, fill=LIGHT)]
        hx = 610
    else:
        col = GRAY if kind == 'g' else LIGHT
        kids = [rect(f'{hid}-body', -hw / 2, -hh, hw, hh, fill=col, r=4),
                path(f'{hid}-roof', [['M', -hw / 2 - 12, -hh], ['L', 0, -hh - 90], ['L', hw / 2 + 12, -hh], ['Z']], fill=MID, stroke='none', lw=1),
                rect(f'{hid}-chim', hw * 0.18, -hh - 110, 30, 80, fill=col, r=3),
                rect(f'{hid}-win', -hw * 0.25, -hh * 0.6, hw * 0.2, hh * 0.18, fill=PANEL, r=3),
                rect(f'{hid}-win2', hw * 0.06, -hh * 0.6, hw * 0.2, hh * 0.18, fill=PANEL, r=3)]
        chim.append((hid, hx + hw * 0.18 + 15, BASE - hh - 110))
    houses.append(group(hid, hx, BASE, kids, keys=grow_up(t, 0.25), motion=motion('information', 'Se levanta otra casa de la silueta de Londres')))
T_SMOKE = R(W(12))
smoke = []
for j, (hid, sx, sy) in enumerate(chim[:4]):
    for p in range(2):
        t = T_SMOKE + 0.1 * j + 0.25 * p
        smoke.append(group(f's2-smoke{j}-{p}', sx, sy - 30, [ell(f's2-smoke{j}-{p}-e', -24, -24, 48, 48, fill=GRAY)],
                           keys=[{'t': 0, 'alpha': 0, 'y': sy - 30, 'scaleX': 0.6, 'scaleY': 0.6}, {'t': t, 'alpha': 0, 'y': sy - 30, 'scaleX': 0.6, 'scaleY': 0.6},
                                 {'t': t + 0.002, 'alpha': 1, 'y': sy - 30, 'scaleX': 0.6, 'scaleY': 0.6}, {'t': t + 0.6, 'alpha': 1, 'y': sy - 110 - 40 * p, 'scaleX': 1, 'scaleY': 1}],
                           motion=motion('information', 'Sale humo de las chimeneas de las casas')))
DIG = [('1', 10), ('8', 11), ('4', 12), ('3', 14)]
digits = [group(f's2-d{k}', 410 + 105 * k, 420, [text(f's2-d{k}-t', d, -38, -70, size=150, color=WHITE)], keys=pop(R(W(i)), 0.2, 0.3),
                motion=motion('information', 'Aparece un dígito del año cuando se lo dice')) for k, (d, i) in enumerate(DIG)]
sh = {'start': s1, 'end': e1, 'layers': [
    stars('s2-stars', 30, (100, 220, 1100, 700), 12),
    group('s2-scene', 0, 0, [
        *houses, *smoke,
        rect('s2-ground', 100, BASE, 1000, 10, fill=MID, r=5),
        text('s2-city', 'LONDRES', 470, 560, size=64, color=LIGHT, **{'from': R(W(9))}),
        *digits])],
    'portrait': {'intent': 'Arriba el año 1843 en grande; abajo la silueta de Londres con la cúpula en el centro y humo saliendo de las chimeneas.',
                 'background_ids': ['s2-stars'],
                 'regions': [region('s2-r', 'information', ['s2-scene'], *FULL, 'Año completo, rótulo y silueta entera de la ciudad con su humo.')]},
    'b3_semantics': {'events': [
        ev('s2-city-ev', 9, 'state_change', [h['id'] for h in houses], W(9), s1 + t_h0 + 0.12 * 5 + 0.25, 'Cielo vacío', 'Silueta de techos, chimeneas y una cúpula', 'Ubicar la historia en Londres'),
        ev('s2-year', 11, 'state_change', [d['id'] for d in digits], W(10), W(14) + 0.2, 'Sin fecha', 'El año 1843 completo', 'Fijar el año, dígito por dígito'),
        ev('s2-smoke-ev', 12, 'action', [s['id'] for s in smoke], W(12), s1 + T_SMOKE + 0.1 * 3 + 0.25 + 0.6, 'Chimeneas quietas', 'Humo subiendo de cuatro chimeneas', 'Mostrar una ciudad viva de invierno')],
        'graphics': []}}
shots.append(sh)
sfx += [S(SWISH, W(9), 0.18)] + [S(TICK, W(i), 0.3) for _, i in DIG]

# ===== TOMA 3 · Henry Cole sin tiempo: reloj que corre y pila de cartas que crece (b3) =====
s2, e2 = B[2], B[3]; R = lambda t: rel(s2, t)
COLE = (360, 1160)
DESK_Y = 1172
T_CLOCK0, T_CLOCK1 = R(W(17)), R(W(19)) + 0.3
LET_T = [R(W(20)) + 0.16 * k for k in range(14)]
letters = [group(f's3-let{k}', 790, DESK_Y - 34 * (k + 1), [rect(f's3-let{k}-b', -110, 0, 220, 30, fill=WHITE if k % 2 else LIGHT, r=4),
                                                          path(f's3-let{k}-v', [['M', -104, 4], ['L', 0, 18], ['L', 104, 4]], stroke=GRAY, lw=4)],
                  keys=pop(LET_T[k], 0.14, 0.4), motion=motion('information', 'Se suma otra carta a la pila')) for k in range(14)]
clock_hand = group('s3-clock-hand', 0, 0, [rect('s3-clock-hand-r', -6, -86, 12, 92, fill=WHITE, r=6)],
                   keys=[{'t': 0, 'angle': 0}, {'t': T_CLOCK0, 'angle': 0}, {'t': T_CLOCK1, 'angle': 4 * math.pi}],
                   motion=motion('information', 'La aguja da vueltas rápido: no le alcanza el tiempo'))
clock = group('s3-clock', 230, 520, [ell('s3-clock-face', -120, -120, 240, 240, fill=PANEL, stroke=LIGHT, lineWidth=12),
                                     *[rect(f's3-clock-m{k}', -5 + 92 * math.sin(k * math.pi / 2), -12 - 92 * math.cos(k * math.pi / 2), 10, 24, fill=GRAY, r=4) for k in range(4)],
                                     rect('s3-clock-short', -6, -56, 12, 60, fill=LIGHT, r=6), clock_hand,
                                     ell('s3-clock-pin', -12, -12, 24, 24, fill=GRAY)])
head_keys = [{'t': 0, 'angle': 0}, {'t': R(W(23)), 'angle': 0}, {'t': R(W(24)) + 0.3, 'angle': 0.3}]
sh = {'start': s2, 'end': e2, 'layers': [
    group('s3-scene', 0, 0, [
        rect('s3-floor', 110, 1490, 980, 8, fill=MID, r=4),
        seated_person('s3-cole', *COLE, head_keys=head_keys, arm_angle=-0.3),
        rect('s3-desk-top', 500, DESK_Y, 500, 28, fill=GRAY, r=6),
        rect('s3-desk-leg-l', 520, DESK_Y + 28, 22, 290, fill=GRAY, r=4), rect('s3-desk-leg-r', 958, DESK_Y + 28, 22, 290, fill=GRAY, r=4),
        *letters, clock,
        text('s3-name', 'HENRY COLE', 470, 330, size=60, color=WHITE, **{'from': R(W(15))}),
        text('s3-time', 'SIN TIEMPO', 470, 430, size=48, color=LIGHT, **{'from': R(W(18))})])],
    'portrait': {'intent': 'Cole sentado a la izquierda frente a su escritorio; la pila de cartas crece a su lado más alta que su cabeza y arriba un reloj corre.',
                 'background_ids': [],
                 'regions': [region('s3-r', 'actor', ['s3-scene'], *FULL, 'Cole completo con su silla, escritorio, pila entera de cartas, reloj y rótulos.')]},
    'b3_semantics': {'events': [
        ev('s3-clock-ev', 19, 'state_change', ['s3-clock-hand'], W(17), s2 + T_CLOCK1, 'Reloj quieto', 'La aguja dio dos vueltas', 'Mostrar que no tenía tiempo'),
        ev('s3-pile', 23, 'state_change', [l['id'] for l in letters], W(20), s2 + LET_T[-1] + 0.14, 'Escritorio vacío', 'Pila de cartas más alta que su cabeza', 'Mostrar todas las cartas navideñas que tenía que escribir'),
        ev('s3-slump', 24, 'action', ['s3-cole-head'], W(23), W(24) + 0.3, 'Cabeza derecha', 'Cabeza inclinada, agobiado', 'Mostrar que la tarea lo supera')],
        'graphics': []}}
shots.append(sh)
sfx += [S(TICK4, W(17), 0.3), S(TICK4, W(18), 0.25)] + [S(TICK, s2 + LET_T[k], 0.22) for k in range(0, 14, 3)]

# ===== TOMA 4 · Le encarga al pintor John Horsley un dibujo para imprimir (b4) =====
s3, e3 = B[3], B[4]; R = lambda t: rel(s3, t)
PY = 1330
T_HOR, T_ORDER0, T_ORDER1 = R(W(25)), R(W(28)), R(W(28)) + 0.6
T_PAINT0 = R(W(33))
cole_arm = [{'t': 0, 'angle': 0}, {'t': T_ORDER0, 'angle': 0}, {'t': T_ORDER0 + 0.35, 'angle': -1.25}, {'t': R(W(32)), 'angle': -1.25}, {'t': R(W(32)) + 0.35, 'angle': 0}]
paint_arm = [{'t': 0, 'angle': 0}, {'t': T_PAINT0, 'angle': 0}, {'t': T_PAINT0 + 0.3, 'angle': -1.3}]
tp = T_PAINT0 + 0.3; sg = 1
while tp < R(W(36)) + 0.3:
    paint_arm.append({'t': round(tp + 0.22, 3), 'angle': -1.3 + 0.16 * sg}); tp += 0.22; sg = -sg
brush = [rect('s4-hor-brush', -5, 118, 10, 56, fill=GRAY, r=4)]
CAN = (800, 1050, 250, 220)
pan_t = [T_PAINT0 + 0.35, R(W(34)) + 0.25, R(W(35)) + 0.2]
canvas_panels = [rect('s4-can-pl', CAN[0] + 14, CAN[1] + 14, 58, CAN[3] - 28, fill=PANEL, r=3, keys=show_at(pan_t[1])),
                 rect('s4-can-pc', CAN[0] + 84, CAN[1] + 14, 82, CAN[3] - 28, fill=PANEL, r=3, keys=show_at(pan_t[0])),
                 rect('s4-can-pr', CAN[0] + 178, CAN[1] + 14, 58, CAN[3] - 28, fill=PANEL, r=3, keys=show_at(pan_t[2])),
                 group('s4-can-fam', CAN[0] + 125, CAN[1] + 110, [ell(f's4-can-h{k}', -36 + 26 * k, -12, 20, 20, fill=WHITE) for k in range(3)] +
                       [rect('s4-can-tab', -36, 14, 72, 6, fill=GRAY, r=2)], keys=show_at(pan_t[0] + 0.2))]
sh = {'start': s3, 'end': e3, 'layers': [
    group('s4-scene', 0, 0, [
        rect('s4-floor', 110, PY + 220, 980, 8, fill=MID, r=4),
        person('s4-cole', 230, PY, arm_keys=cole_arm, arm_reason='Cole extiende el brazo hacia el pintor al hacerle el encargo'),
        group('s4-hor', 0, 0, [person('s4-hor-p', 640, PY, coat=LIGHT, arm_keys=paint_arm, arm_reason='El pintor lleva el pincel a la tela y pinta', hand_item=brush)],
              keys=pop(T_HOR, 0.3, 0.6), pivotX=640, pivotY=PY + 210, motion=motion('actor', 'Aparece el pintor John Horsley junto a su caballete')),
        group('s4-easel', 0, 0, [path('s4-easel-legs', [['M', 925, 1010], ['L', 830, 1550], ['M', 925, 1010], ['L', 1020, 1550], ['M', 925, 1010], ['L', 925, 1550]], stroke=GRAY, lw=12),
                                 rect('s4-easel-shelf', 790, CAN[1] + CAN[3], 270, 16, fill=GRAY, r=4),
                                 rect('s4-can', *CAN, fill=LIGHT, r=6), *canvas_panels], keys=pop(T_HOR, 0.3, 0.6), pivotX=925, pivotY=1550),
        dict(type='arrow', id='s4-order', x=276, y=PY - 204, w=318, lineWidth=7, color=LIGHT,
             keys=[{'t': 0, 'progress': 0}, {'t': T_ORDER0, 'progress': 0}, {'t': T_ORDER1, 'progress': 1}],
             motion=motion('information', 'El encargo va de Cole al pintor')),
        text('s4-cole-lbl', 'COLE', 170, 960, size=48, color=LIGHT, **{'from': 0.0}),
        text('s4-hor-lbl', 'HORSLEY', 540, 960, size=48, color=WHITE, **{'from': R(W(31))}),
        text('s4-order-lbl', 'ENCARGO', 330, 1050, size=40, color=LABEL, **{'from': T_ORDER1}),
        text('s4-print-lbl', 'PARA IMPRIMIR', 740, 880, size=44, color=WHITE, **{'from': R(W(35))})])],
    'portrait': {'intent': 'Cole a la izquierda, el pintor en el medio y su caballete a la derecha; una flecha une a Cole con el pintor y en la tela se dibuja la tarjeta.',
                 'background_ids': [],
                 'regions': [region('s4-r', 'actor', ['s4-scene'], *FULL, 'Los dos cuerpos enteros, flecha, caballete con la tela y rótulos.')]},
    'b3_semantics': {'events': [
        ev('s4-painter', 25, 'state_change', ['s4-hor', 's4-easel'], W(25), W(25) + 0.3, 'Cole solo', 'El pintor y su caballete al lado de Cole', 'Presentar al pintor'),
        ev('s4-order-ev', 28, 'relationship', ['s4-order', 's4-cole-arm'], W(28), W(28) + 0.6, 'Cole y el pintor sin conexión', 'Flecha completa de Cole al pintor y el brazo de Cole extendido', 'Mostrar el encargo'),
        ev('s4-paint', 34, 'action', ['s4-hor-p-arm', 's4-can-pl', 's4-can-pc', 's4-can-pr', 's4-can-fam'], W(33), W(36) + 0.3, 'Tela en blanco',
           'El pintor pinta y en la tela aparecen los tres paneles de la tarjeta', 'Mostrar el dibujo que se hace para imprimir')],
        'graphics': [{'id': 's4-order', 'role': 'connector', 'event_id': 's4-order-ev', 'relation': 'Henry Cole le encarga el dibujo a John Horsley', 'directed': True,
                      'source': {'layer_id': 's4-cole-head', 'x': 92, 'y': 46}, 'target': {'layer_id': 's4-hor-p-head', 'x': 0, 'y': 46}}]}}
shots.append(sh)
sfx += [S(SWISH, W(25), 0.18), S(SWISH, W(28), 0.16), S(TICK4, W(31), 0.25)] + [S(TICK, s3 + t, 0.25) for t in pan_t]

# ===== TOMA 5 · La imprenta baja y salen mil copias (b5) =====
s4, e4 = B[4], B[5]; R = lambda t: rel(s4, t)
T_PRESS = R(W(37))
platen = group('s5-platen', 0, 0, [rect('s5-platen-r', 450, 0, 300, 40, fill=LIGHT, r=6), rect('s5-screw', 588, -140, 24, 140, fill=GRAY, r=4)],
               keys=[{'t': 0, 'y': 420}, {'t': T_PRESS, 'y': 420}, {'t': T_PRESS + 0.3, 'y': 618}, {'t': T_PRESS + 0.45, 'y': 618}, {'t': T_PRESS + 0.7, 'y': 440}],
               motion=motion('prop', 'La prensa baja sobre la tarjeta y vuelve a subir'))
GRID = mini_cards('s5-c', 8, 5, 153, 860)
ROW_T = [T_PRESS + 0.7 + 0.13 * r for r in range(5)]
grid5 = [group(cid, x, y, card(f'{cid}-art', 96, 70, people=False), keys=pop(ROW_T[int(cid[4:]) // 8], 0.15, 0.3),
               motion=motion('information', 'Aparece otra copia impresa')) for cid, x, y in GRID]
sh = {'start': s4, 'end': e4, 'layers': [
    group('s5-scene', 0, 0, [
        rect('s5-post-l', 410, 260, 26, 460, fill=GRAY, r=6), rect('s5-post-r', 764, 260, 26, 460, fill=GRAY, r=6),
        rect('s5-beam', 390, 250, 420, 40, fill=GRAY, r=8),
        platen,
        group('s5-card', CX, 714, card('s5-card-art', 240, 80, people=False)),
        rect('s5-bed', 400, 754, 400, 24, fill=GRAY, r=6),
        *grid5,
        text('s5-count', '1.000 COPIAS', 360, 1340, size=64, color=WHITE, **{'from': R(W(40))})])],
    'portrait': {'intent': 'La imprenta arriba al centro baja sobre la tarjeta; debajo se llena una grilla de copias y el rótulo 1.000 COPIAS.',
                 'background_ids': [],
                 'regions': [region('s5-r', 'prop', ['s5-scene'], *FULL, 'Prensa completa, grilla de copias y rótulo.')]},
    'b3_semantics': {'events': [
        ev('s5-press', 37, 'action', ['s5-platen'], W(37), s4 + T_PRESS + 0.7, 'Prensa arriba, tarjeta sola', 'La prensa bajó sobre la tarjeta y volvió', 'Mostrar que la tarjeta se imprime'),
        ev('s5-copies', 41, 'state_change', [g['id'] for g in grid5], s4 + ROW_T[0], s4 + ROW_T[-1] + 0.15, 'Sin copias', 'Grilla llena de copias iguales', 'Mostrar las mil copias')],
        'graphics': []}}
shots.append(sh)
sfx += [S(DROP, s4 + T_PRESS + 0.3, 0.4)] + [S(TICK, s4 + t, 0.22) for t in ROW_T]

# ===== TOMA 6 · La tarjeta por dentro: familia que brinda en el centro, ayuda a los pobres a los costados (b6, b7) =====
s5, e5 = B[5], B[6]; R = lambda t: rel(s5, t)
CARD = (120, 560, 980, 690)                    # x, y, w, h
PL, PC, PR = (140, 580, 260, 650), (420, 580, 380, 650), (820, 580, 260, 650)
T_ZOOM1 = R(W(43)) + 0.4
TABLE_Y = 1000
FAM_T = [R(W(48)), R(W(49)), R(W(50))]
T_TOAST0, T_TOAST1 = R(W(51)), R(W(53)) + 0.2
toast = lambda a0, a1: [{'t': 0, 'angle': a0}, {'t': T_TOAST0, 'angle': a0}, {'t': T_TOAST1, 'angle': a1}]
fam = [person('s6-ad0', 505, 1035, s=0.55, cup=True, arm_keys=toast(-1.2, -2.6), arm_reason='Levanta la copa para brindar', legs=False),
       person('s6-ad1', 610, 1035, s=0.55, cup=True, arm_keys=toast(-1.2, -2.8), arm_reason='Levanta la copa para brindar', legs=False),
       person('s6-ad2', 720, 1035, s=0.55, cup=True, flip=True, arm_keys=toast(-1.2, -2.6), arm_reason='Levanta la copa para brindar', coat=LIGHT, legs=False),
       person('s6-kid0', 556, 1045, s=0.4, arm_angle=-1.6, legs=False), person('s6-kid1', 664, 1045, s=0.4, arm_angle=-1.6, coat=LIGHT, legs=False)]
fam_m = lambda gid, members, px, t: group(gid, 0, 0, members, pivotX=px, pivotY=1150, keys=pop(t, 0.22, 0.5),
                                         motion=motion('information', 'Aparece otro integrante de la familia detrás de la mesa'))
fam_g = [fam_m('s6-fam-a', [fam[0], fam[3]], 530, FAM_T[0]), fam_m('s6-fam-b', [fam[1], fam[4]], 637, FAM_T[1]), fam_m('s6-fam-c', [fam[2]], 720, FAM_T[2])]
table = [rect('s6-table', 440, TABLE_Y, 340, 18, fill=LIGHT, r=4), rect('s6-cloth', 448, TABLE_Y + 18, 324, 140, fill=GRAY, r=4)]
# Panel izquierdo: una persona le da pan a otra
T_SIDES = R(W(56))
T_GIVE0, T_GIVE1 = R(W(59)), R(W(60)) + 0.2
give_keys = [{'t': 0, 'angle': -0.2}, {'t': T_GIVE0, 'angle': -0.2}, {'t': T_GIVE1, 'angle': -1.3}]
take_keys = [{'t': 0, 'angle': -0.3}, {'t': T_GIVE0 + 0.1, 'angle': -0.3}, {'t': T_GIVE1, 'angle': -1.75}]
bread_g = [ell('s6-bread-a', -22, 118, 44, 30, fill=LIGHT, keys=hide_at(T_GIVE1 + 0.05))]
bread_r = [ell('s6-bread-b', -22, 118, 44, 30, fill=LIGHT, keys=show_at(T_GIVE1 + 0.05))]
giver = person('s6-giver', 215, 1075, s=0.5, arm_keys=give_keys, arm_reason='Le alcanza un pan a la otra persona', hand_item=bread_g)
taker = person('s6-taker', 345, 1092, s=0.42, flip=True, coat=GRAY, arm_keys=take_keys, arm_reason='Estira la mano y recibe el pan', hand_item=bread_r)
# Panel derecho: una persona cubre a otra con un abrigo
T_COAT0, T_COAT1 = R(W(61)), R(W(63)) + 0.2
huddle = group('s6-huddle', 870, 1180, [rect('s6-huddle-body', -40, -110, 80, 110, fill=GRAY, r=30), ell('s6-huddle-head', -30, -170, 60, 60, fill=WHITE)])
help_keys = [{'t': 0, 'angle': -2.45}, {'t': T_COAT0, 'angle': -2.45}, {'t': T_COAT1, 'angle': -0.9}]
helper = person('s6-helper', 975, 1075, s=0.5, flip=True, arm_keys=help_keys, arm_reason='Baja los brazos y le pone el abrigo sobre los hombros')
cape = group('s6-cape', 0, 0, [path('s6-cape-s', [['M', -46, 0], ['Q', 0, -20, 46, 0], ['L', 50, 96], ['L', -50, 96], ['Z']], fill=MID, stroke=LIGHT, lw=4)],
             keys=[dict(k, scaleX=0.8, scaleY=0.8) for k in [
                   {'t': 0, 'x': 912, 'y': 900, 'alpha': 0}, {'t': T_SIDES + 0.25, 'x': 912, 'y': 900, 'alpha': 0}, {'t': T_SIDES + 0.252, 'x': 912, 'y': 900, 'alpha': 1},
                   {'t': T_COAT0, 'x': 912, 'y': 900, 'alpha': 1}, {'t': T_COAT1, 'x': 872, 'y': 1062, 'alpha': 1}]],
             motion=motion('prop', 'El abrigo pasa de las manos del que ayuda a los hombros del otro'))
side_l = group('s6-side-l', 0, 0, [giver, taker], keys=pop(T_SIDES, 0.22, 0.5), pivotX=270, pivotY=1182,
               motion=motion('information', 'Se completa el panel izquierdo: dos personas'))
side_r = group('s6-side-r', 0, 0, [huddle, helper], keys=pop(T_SIDES + 0.25, 0.22, 0.5), pivotX=950, pivotY=1182,
               motion=motion('information', 'Se completa el panel derecho: dos personas'))
card6 = group('s6-card', 0, 0, [
    rect('s6-paper', *CARD, fill=LIGHT, r=16),
    path('s6-panels', box_cmds(*PL) + box_cmds(*PC) + box_cmds(*PR), fill=PANEL, stroke='none', lw=1),
    path('s6-floors', box_cmds(PL[0] + 15, 1182, PL[2] - 30, 6) + box_cmds(PR[0] + 15, 1182, PR[2] - 30, 6), fill=MID, stroke='none', lw=1),
    *fam_g, *table, side_l, side_r, cape],
    pivotX=610, pivotY=905,
    keys=[{'t': 0, 'scaleX': 0.45, 'scaleY': 0.45}, {'t': T_ZOOM1, 'scaleX': 1, 'scaleY': 1}],
    motion=motion('information', 'Nos acercamos a la tarjeta hasta que llena el cuadro'))
sh = {'start': s5, 'end': e5, 'layers': [
    group('s6-scene', 0, 0, [card6,
                             text('s6-lbl-c', 'CENTRO: EL BRINDIS', 340, 420, size=56, color=WHITE, **{'from': R(W(44))}),
                             text('s6-lbl-s', 'COSTADOS: AYUDA', 380, 1330, size=52, color=LIGHT, **{'from': T_SIDES + 0.3})])],
    'portrait': {'intent': 'La tarjeta en tres paneles llena el cuadro: la familia brinda en el panel central y en los laterales se da pan y abrigo.',
                 'background_ids': [],
                 'regions': [region('s6-r', 'information', ['s6-scene'], *FULL, 'Tarjeta entera con los tres paneles, sus personas y los rótulos.')]},
    'b3_semantics': {'events': [
        ev('s6-zoom', 44, 'state_change', ['s6-card'], s5, s5 + T_ZOOM1, 'Tarjeta chica en el centro', 'La tarjeta llena el cuadro con sus tres paneles', 'Mirar la tarjeta por dentro'),
        ev('s6-family', 49, 'state_change', ['s6-fam-a', 's6-fam-b', 's6-fam-c'], W(48), W(50) + 0.05, 'Mesa vacía en el panel central', 'Familia entera detrás de la mesa', 'Mostrar a la familia del centro'),
        ev('s6-toast', 53, 'action', ['s6-ad0-arm', 's6-ad1-arm', 's6-ad2-arm', 's6-ad0-cup', 's6-ad1-cup', 's6-ad2-cup'], W(51), s5 + T_TOAST1,
           'Copas apoyadas en la mesa', 'Tres copas levantadas en alto', 'Mostrar el brindis'),
        ev('s6-sides', 58, 'state_change', ['s6-side-l', 's6-side-r', 's6-cape'], W(56), W(56) + 0.26, 'Paneles laterales vacíos', 'Una persona en cada lateral ayudando a otra', 'Ubicar las escenas de los costados'),
        ev('s6-bread', 60, 'action', ['s6-giver-arm', 's6-taker-arm', 's6-bread-a', 's6-bread-b'], W(59), s5 + T_GIVE1 + 0.06, 'Pan en la mano del que ayuda',
           'El pan pasó a la mano del otro', 'Mostrar que se ayuda a los pobres con comida'),
        ev('s6-coat', 63, 'action', ['s6-cape', 's6-helper-arm'], W(61), s5 + T_COAT1, 'Abrigo en las manos del que ayuda', 'Abrigo sobre los hombros de quien tenía frío', 'Mostrar que se ayuda a los pobres con abrigo')],
        'graphics': []}}
shots.append(sh)
sfx += [S(SWISH, s5 + 0.05, 0.2)] + [S(TICK, s5 + t, 0.22) for t in FAM_T] + [S(GLASS, s5 + T_TOAST1, 0.35), S(CLICK, W(56), 0.25), S(TICK4, s5 + T_GIVE1, 0.28), S(SWISH, W(61), 0.14)]

# ===== TOMA 7 · Pero hasta los niños parecían tomar vino: se marcan las copas chicas (b8) =====
s6, e6 = B[6], B[7]; R = lambda t: rel(s6, t)
T_Z7 = R(W(65)) + 0.2
TY7 = 1150
fam7 = [person('s7-ad0', 300, 1180, s=1.0, cup=True, arm_angle=-2.6, legs=False), person('s7-ad2', 960, 1180, s=1.0, cup=True, flip=True, arm_angle=-2.6, coat=LIGHT, legs=False),
        person('s7-kid0', 480, 1230, s=0.7, arm_angle=-1.6, legs=False), person('s7-kid1', 740, 1230, s=0.7, arm_angle=-1.6, coat=LIGHT, legs=False)]
kcups = [(625, TY7), (885, TY7)]
T_C = [R(W(67)), R(W(67)) + 0.35]
rings = [ell(f's7-ring{k}', x - 75, y - 120, 150, 150, fill='none', stroke=GRAY, lineWidth=10, keys=pop(T_C[k], 0.25, 0.4),
             motion=motion('information', 'Un círculo marca la copa chica junto al niño')) for k, (x, y) in enumerate(kcups)]
T_WINE = R(W(68))
wine = [group(f's7-wine{k}', x, y - 30, [path(f's7-wine{k}-s', [['M', -15, -26], ['L', 15, -26], ['Q', 14, -2, 0, 0], ['Q', -14, -2, -15, -26], ['Z']], fill=MID, stroke='none', lw=1)],
              keys=grow_up(T_WINE + 0.2 * k, 0.5), motion=motion('information', 'La copa chica se llena de vino tinto (gris oscuro)')) for k, (x, y) in enumerate(kcups)]
q7 = group('s7-q', CX, 520, [text('s7-q-t', '¿VINO?', -130, -50, size=96, color=WHITE)], keys=pop(R(W(69)), 0.25, 0.3),
           motion=motion('information', 'Aparece la duda: ¿los niños toman vino?'))
panel7 = group('s7-panel', 0, 0, [
    rect('s7-frame', 130, 260, 960, 1320, fill=LIGHT, r=18), rect('s7-bg', 150, 280, 920, 1280, fill=PANEL, r=10),
    *fam7, rect('s7-table', 200, TY7, 820, 26, fill=LIGHT, r=6), rect('s7-cloth', 210, TY7 + 26, 800, 330, fill=GRAY, r=6),
    *[glass(f's7-kc{k}', x, y, 1.0) for k, (x, y) in enumerate(kcups)], *wine, *rings],
    pivotX=610, pivotY=920, keys=[{'t': 0, 'scaleX': 0.6, 'scaleY': 0.6}, {'t': T_Z7, 'scaleX': 1, 'scaleY': 1}],
    motion=motion('information', 'Nos acercamos al panel central de la tarjeta'))
sh = {'start': s6, 'end': e6, 'layers': [
    group('s7-scene', 0, 0, [panel7, q7])],
    'portrait': {'intent': 'El panel central de cerca: dos adultos con copas en alto, dos niños bajitos y delante de ellos dos copas chicas que se marcan con círculos.',
                 'background_ids': [],
                 'regions': [region('s7-r', 'information', ['s7-scene'], *FULL, 'Panel entero con adultos, niños, mesa, copas marcadas y la pregunta.')]},
    'b3_semantics': {'events': [
        ev('s7-zoom', 65, 'state_change', ['s7-panel'], s6, s6 + T_Z7, 'Panel central chico', 'Panel central de cerca, con niños a la vista', 'Acercarse a los niños de la tarjeta'),
        ev('s7-mark', 67, 'state_change', ['s7-ring0', 's7-ring1'], W(67), s6 + T_C[1] + 0.25, 'Copas chicas sin marcar', 'Cada copa chica rodeada por un círculo gris', 'Señalar las copas junto a los niños, sin mostrarlos bebiendo'),
        ev('s7-wine-ev', 69, 'state_change', ['s7-wine0', 's7-wine1'], W(68), s6 + T_WINE + 0.7, 'Copas chicas vacías', 'Copas chicas con vino', 'Mostrar que parecía que los niños tenían vino'),
        ev('s7-doubt', 70, 'state_change', ['s7-q'], W(69), W(69) + 0.25, 'Sin pregunta', 'Rótulo ¿VINO? arriba del panel', 'Plantear lo que parecía la escena')],
        'graphics': [{'id': 's7-wine0-s', 'role': 'artwork', 'event_id': 's7-wine-ev'}, {'id': 's7-wine1-s', 'role': 'artwork', 'event_id': 's7-wine-ev'}]}}
shots.append(sh)
sfx += [S(SWISH, s6 + 0.05, 0.16), S(TICK4, s6 + T_C[0], 0.3), S(TICK4, s6 + T_C[1], 0.3), S(ERR, W(69), 0.28)]

# ===== TOMA 8 · Campaña contra el alcohol: críticos de galera señalan la tarjeta (b9) =====
s7, e7 = B[7], B[8]; R = lambda t: rel(s7, t)
T_SIGN = R(W(73))
sign = group('s8-sign', CX, 560, [rect('s8-sign-pole', -8, 60, 16, 230, fill=GRAY, r=4),
                                  rect('s8-sign-board', -330, -110, 660, 190, fill=LIGHT, r=14),
                                  text('s8-sign-t1', 'CONTRA', -110, -96, size=60, color=DARK),
                                  text('s8-sign-t2', 'EL ALCOHOL', -170, -14, size=60, color=DARK)],
             keys=pop(T_SIGN, 0.3, 0.3), motion=motion('information', 'Aparece el cartel de la campaña contra el alcohol'))
crit_keys = [{'t': 0, 'angle': 0}, {'t': R(W(79)), 'angle': 0}, {'t': R(W(79)) + 0.3, 'angle': -2.45}]
crits = [group('s8-crit-a', 0, 0, [person('s8-c0', 250, 1320, s=0.95, hat=True, arm_keys=crit_keys, arm_reason='El crítico señala la tarjeta, indignado')],
               keys=pop(R(W(77)), 0.25, 0.6), pivotX=250, pivotY=1520, motion=motion('actor', 'Aparece un crítico de galera')),
         group('s8-crit-b', 0, 0, [person('s8-c1', 950, 1320, s=0.95, hat=True, flip=True, coat=LIGHT, arm_keys=crit_keys, arm_reason='El crítico señala la tarjeta, indignado')],
               keys=pop(R(W(78)), 0.25, 0.6), pivotX=950, pivotY=1520, motion=motion('actor', 'Aparece otro crítico de galera'))]
card8 = group('s8-card', CX, 930, card('s8-card-art', 300, 200), keys=[{'t': 0, 'angle': 0}, {'t': R(W(80)), 'angle': 0}, {'t': R(W(80)) + 0.08, 'angle': 0.06},
                                                                     {'t': R(W(80)) + 0.16, 'angle': -0.06}, {'t': R(W(80)) + 0.24, 'angle': 0.04}, {'t': R(W(80)) + 0.32, 'angle': 0}],
              motion=motion('information', 'La tarjeta se sacude bajo las críticas'))
sh = {'start': s7, 'end': e7, 'layers': [
    group('s8-scene', 0, 0, [rect('s8-floor', 110, 1530, 980, 8, fill=MID, r=4), sign, card8, *crits,
                             text('s8-lbl', 'INDIGNADOS', 470, 1100, size=48, color=WHITE, **{'from': R(W(80))})])],
    'portrait': {'intent': 'Arriba el cartel CONTRA EL ALCOHOL; en el medio la tarjeta y abajo, a cada lado, un crítico de galera que la señala.',
                 'background_ids': [],
                 'regions': [region('s8-r', 'actor', ['s8-scene'], *FULL, 'Cartel, tarjeta y los dos críticos de cuerpo entero con el brazo extendido.')]},
    'b3_semantics': {'events': [
        ev('s8-campaign', 74, 'state_change', ['s8-sign'], W(73), W(73) + 0.3, 'Sin cartel', 'Cartel CONTRA EL ALCOHOL arriba', 'Ubicar la campaña contra el alcohol'),
        ev('s8-critics', 78, 'state_change', ['s8-crit-a', 's8-crit-b'], W(77), W(78) + 0.25, 'Tarjeta sola', 'Dos señores de galera a los lados', 'Presentar a los críticos'),
        ev('s8-point', 80, 'action', ['s8-c0-arm', 's8-c1-arm', 's8-card'], W(79), W(80) + 0.32, 'Brazos abajo', 'Los dos señalan la tarjeta y la tarjeta se sacude', 'Mostrar que se indignaron con la tarjeta')],
        'graphics': []}}
shots.append(sh)
sfx += [S(CLICK, W(73), 0.3), S(TICK, W(77), 0.25), S(TICK, W(78), 0.25), S(ERR, W(80), 0.3)]

# ===== TOMA 9 · Era cara (un chelín) y se vendió poco (b10) =====
s8, e8 = B[8], B[9]; R = lambda t: rel(s8, t)
T_COIN0, T_COIN1 = R(W(81)), R(W(81)) + 0.45
coin = group('s9-coin', CX, 560, [ell('s9-coin-e', -150, -150, 300, 300, fill=LIGHT, stroke=GRAY, lineWidth=14),
                                  text('s9-coin-1', '1', -30, -125, size=120, color=DARK), text('s9-coin-t', 'CHELÍN', -95, 10, size=48, color=DARK)],
             keys=[{'t': 0, 'y': 360, 'alpha': 0}, {'t': T_COIN0, 'y': 360, 'alpha': 0}, {'t': T_COIN0 + 0.002, 'y': 360, 'alpha': 1},
                   {'t': T_COIN1, 'y': 600, 'alpha': 1}, {'t': T_COIN1 + 0.12, 'y': 570, 'alpha': 1}, {'t': T_COIN1 + 0.24, 'y': 600, 'alpha': 1}],
             motion=motion('prop', 'Cae la moneda de un chelín, el precio de la tarjeta'))
GRID9 = mini_cards('s9-c', 8, 5, 153, 900)
SOLD = [3, 12, 22, 37]
T_SOLD = [R(W(85)) + 0.15 * k for k in range(4)]
grid9 = []
for cid, x, y in GRID9:
    k = int(cid[4:])
    g = group(cid, x, y, card(f'{cid}-art', 96, 70, people=False))
    if k in SOLD:
        t = T_SOLD[SOLD.index(k)]
        g['keys'] = [{'t': 0, 'x': x, 'alpha': 1}, {'t': t, 'x': x, 'alpha': 1}, {'t': t + 0.4, 'x': x + 60, 'alpha': 1}, {'t': t + 0.41, 'x': x + 60, 'alpha': 0}]
        g['motion'] = motion('information', 'Una de las pocas copias vendidas se va')
    grid9.append(g)
sh = {'start': s8, 'end': e8, 'layers': [
    group('s9-scene', 0, 0, [rect('s9-counter', 200, 770, 800, 16, fill=GRAY, r=6), coin, *grid9,
                             text('s9-cara', 'CARA', 830, 480, size=60, color=WHITE, **{'from': R(W(83))}),
                             text('s9-poco', 'SE VENDIÓ POCO', 340, 1400, size=56, color=LIGHT, **{'from': R(W(86))})])],
    'portrait': {'intent': 'Arriba cae la moneda de un chelín sobre el mostrador; abajo la grilla de copias casi intacta, de la que se van solo cuatro.',
                 'background_ids': [],
                 'regions': [region('s9-r', 'information', ['s9-scene'], *FULL, 'Moneda, mostrador, grilla completa y rótulos.')]},
    'b3_semantics': {'events': [
        ev('s9-price', 82, 'action', ['s9-coin'], W(81), s8 + T_COIN1 + 0.24, 'Mostrador vacío', 'Moneda de 1 chelín apoyada en el mostrador', 'Mostrar que era cara'),
        ev('s9-sold', 86, 'state_change', [f's9-c{k}' for k in SOLD], s8 + T_SOLD[0], s8 + T_SOLD[-1] + 0.41, 'Grilla completa', 'Solo cuatro huecos en la grilla', 'Mostrar que se vendió poco')],
        'graphics': []}}
shots.append(sh)
sfx += [S(DROP, s8 + T_COIN1, 0.45), S(TICK, s8 + T_COIN1 + 0.24, 0.2)] + [S(SWISH, s8 + t, 0.1) for t in T_SOLD[::2]]

# ===== TOMA 10 · Hoy se conocen apenas unas doce: la grilla se apaga y quedan doce (b11) =====
s9, e9 = B[9], B[10]; R = lambda t: rel(s9, t)
KEEP = [1, 6, 9, 14, 17, 20, 26, 28, 31, 33, 35, 38]
REST = [k for k in range(40) if k not in SOLD and k not in KEEP]
order = random.Random(3).sample(REST, len(REST))
T_DIM0, T_DIM1 = R(W(88)), R(W(93))
step = (T_DIM1 - T_DIM0) / len(order)
dim_t = {k: T_DIM0 + step * i for i, k in enumerate(order)}
T_TWELVE = R(W(93))
grid10 = []
for cid, x, y in mini_cards('s10-c', 8, 5, 153, 900):
    k = int(cid[5:])
    if k in SOLD: continue
    g = group(cid, x, y, card(f'{cid}-art', 96, 70, people=False))
    if k in dim_t:
        t = dim_t[k]; g['keys'] = [{'t': 0, 'alpha': 1, 'scaleX': 1, 'scaleY': 1}, {'t': t, 'alpha': 1, 'scaleX': 1, 'scaleY': 1},
                                   {'t': t + 0.12, 'alpha': 0.6, 'scaleX': 0.4, 'scaleY': 0.4}]
        g['motion'] = motion('information', 'Esta copia se apaga: ya no existe')
    else:
        g['keys'] = [{'t': 0, 'scaleX': 1, 'scaleY': 1}, {'t': T_TWELVE, 'scaleX': 1, 'scaleY': 1}, {'t': T_TWELVE + 0.2, 'scaleX': 1.18, 'scaleY': 1.18},
                     {'t': T_TWELVE + 0.45, 'scaleX': 1.1, 'scaleY': 1.1}]
        g['motion'] = motion('information', 'Una de las doce copias que sobreviven se destaca')
    grid10.append(g)
twelve = group('s10-twelve', CX, 560, [text('s10-twelve-t', '12', -80, -110, size=200, color=WHITE)], keys=pop(T_TWELVE, 0.25, 0.3),
               motion=motion('information', 'Aparece el número de copias que se conocen hoy'))
sh = {'start': s9, 'end': e9, 'layers': [
    group('s10-scene', 0, 0, [*grid10, twelve,
                              text('s10-hoy', 'HOY', 540, 300, size=64, color=LIGHT, **{'from': 0.0}),
                              text('s10-lbl', 'SE CONOCEN', 420, 1400, size=56, color=LIGHT, **{'from': R(W(90))})])],
    'portrait': {'intent': 'La misma grilla de copias abajo se apaga una a una hasta que quedan doce brillando; arriba aparece el 12.',
                 'background_ids': [],
                 'regions': [region('s10-r', 'information', ['s10-scene'], *FULL, 'Grilla completa, número grande y rótulos.')]},
    'b3_semantics': {'events': [
        ev('s10-dim', 91, 'state_change', [f's10-c{k}' for k in order], W(88), s9 + T_DIM1 + 0.06, 'Grilla casi llena encendida', 'Solo doce copias encendidas', 'Mostrar que se perdieron casi todas'),
        ev('s10-keep', 93, 'state_change', [f's10-c{k}' for k in KEEP] + ['s10-twelve'], W(93), W(93) + 0.45, 'Copias sobrevivientes sin destacar', 'Doce copias destacadas y el número 12', 'Contar las que se conocen hoy')],
        'graphics': []}}
shots.append(sh)
sfx += [S(TICK, s9 + T_DIM0 + step * i, 0.14) for i in range(0, len(order), 4)] + [S(GLASS, W(93), 0.32)]

# ===== TOMA 11 · 2013: el martillo de la subasta y las 22.000 libras (b12) =====
s10, e10 = B[10], B[11]; R = lambda t: rel(s10, t)
T_RAISE, T_HIT = R(W(98)), R(W(100))
gavel = [rect('s11-gav-handle', -7, 112, 14, 120, fill=GRAY, r=5), rect('s11-gav-head', -46, 222, 92, 50, fill=LIGHT, r=10)]
auc_keys = [{'t': 0, 'angle': -0.3}, {'t': T_RAISE, 'angle': -0.3}, {'t': T_RAISE + 0.3, 'angle': -2.4}, {'t': T_HIT, 'angle': -2.4},
            {'t': T_HIT + 0.12, 'angle': -1.25}, {'t': T_HIT + 0.5, 'angle': -1.25}]
price_keys = pop(R(W(102)), 0.25, 0.3)
for k, tb in enumerate([R(W(103)), R(W(104))]):
    price_keys += [{'t': tb, 'scaleX': 1, 'scaleY': 1}, {'t': tb + 0.12, 'scaleX': 1.12, 'scaleY': 1.12}, {'t': tb + 0.3, 'scaleX': 1, 'scaleY': 1}]
price = group('s11-price', CX, 560, [rect('s11-price-box', -260, -75, 520, 150, fill=DARK, r=18, stroke=LIGHT, lineWidth=5),
                                     text('s11-price-t', '22.000 £', -215, -60, size=100, color=WHITE)],
              keys=price_keys, motion=motion('information', 'Aparece el precio de la subasta y late'))
year = group('s11-year', CX, 300, [text('s11-year-t', '2013', -125, -75, size=130, color=LIGHT), rect('s11-year-line', -130, 92, 260, 8, fill=GRAY, r=4)], keys=pop(R(W(95)), 0.25, 0.3),
             motion=motion('information', 'Aparece el año de la subasta'))
sh = {'start': s10, 'end': e10, 'layers': [
    group('s11-scene', 0, 0, [
        rect('s11-floor', 110, 1545, 980, 8, fill=MID, r=4),
        path('s11-stand', [['M', 300, 1020], ['L', 220, 1545], ['M', 300, 1020], ['L', 380, 1545]], stroke=GRAY, lw=12),
        group('s11-card', 300, 930, card('s11-card-art', 300, 200)),
        rect('s11-podium', 610, 1330, 230, 215, fill=GRAY, r=8), rect('s11-block', 650, 1290, 150, 40, fill=LIGHT, r=8),
        person('s11-auc', 960, 1330, s=1.0, flip=True, coat=LIGHT, arm_keys=auc_keys, arm_reason='El rematador levanta el martillo y golpea', hand_item=gavel),
        year, price])],
    'portrait': {'intent': 'Arriba el año 2013 y el precio; abajo, la tarjeta en su atril a la izquierda y el rematador que golpea el martillo sobre el podio a la derecha.',
                 'background_ids': [],
                 'regions': [region('s11-r', 'actor', ['s11-scene'], *FULL, 'Año, precio, tarjeta en el atril, podio y rematador con el martillo completo.')]},
    'b3_semantics': {'events': [
        ev('s11-year-ev', 96, 'state_change', ['s11-year'], W(95), W(95) + 0.25, 'Sin fecha', 'Año 2013 arriba', 'Saltar a 2013'),
        ev('s11-hammer', 100, 'action', ['s11-auc-arm'], W(98), s10 + T_HIT + 0.12, 'Martillo abajo', 'El martillo golpea el taco del podio', 'Mostrar la subasta'),
        ev('s11-price-ev', 102, 'state_change', ['s11-price'], W(102), W(104) + 0.3, 'Sin precio', 'Cartel 22.000 £ que late', 'Mostrar por cuánto se vendió')],
        'graphics': []}}
shots.append(sh)
sfx += [S(TICK4, W(95), 0.28), S(SWISH, s10 + T_RAISE, 0.14), S(DROP, s10 + T_HIT + 0.12, 0.5), S(GLASS, W(102), 0.32)]

# ===== TOMA 12 · Cierre: vuelve el sobre, la tarjeta queda enmarcada como pieza de museo; pregunta (b13) =====
s11, e11 = B[11], B[12]; R = lambda t: rel(s11, t)
T_UP0, T_UP1 = R(W(105)), R(W(106)) + 0.5
T_FRAME = R(W(108))
c12 = group('s12-card', 0, 0, card('s12-card-art', 360, 230),
            keys=[{'t': 0, 'y': 10, 'scaleX': 1, 'scaleY': 1}, {'t': T_UP0, 'y': 10, 'scaleX': 1, 'scaleY': 1}, {'t': T_UP1, 'y': -750, 'scaleX': 1.5, 'scaleY': 1.5}],
            motion=motion('prop', 'La tarjeta sale del sobre y sube a su marco'))
env12 = envelope('s12-env', CX, 1450, 420, 270, c12, keys=pop(0.02, 0.25), motion=motion('prop', 'Vuelve el sobre del principio'))
frame = group('s12-frame', CX, 700, [rect('s12-frame-o', -310, -215, 620, 430, fill='none', stroke=LIGHT, lineWidth=26, r=6),
                                     rect('s12-frame-i', -284, -189, 568, 378, fill='none', stroke=GRAY, lineWidth=6, r=4)],
              keys=pop(T_FRAME, 0.3, 0.7), motion=motion('information', 'Un marco de museo rodea la tarjeta'))
plaque = group('s12-plaque', CX, 975, [rect('s12-plaque-b', -110, -34, 220, 68, fill=DARK, r=10, stroke=MID, lineWidth=4),
                                        text('s12-plaque-t', '1843', -62, -30, size=50, color=WHITE)], keys=pop(R(W(109)), 0.2, 0.4),
               motion=motion('information', 'La placa de museo con el año'))
T_Q = R(W(113))
q_keys = [{'t': 0, 'alpha': 0, 'scaleX': 0.3, 'scaleY': 0.3}, {'t': T_Q, 'alpha': 0, 'scaleX': 0.3, 'scaleY': 0.3}, {'t': T_Q + 0.01, 'alpha': 1, 'scaleX': 0.3, 'scaleY': 0.3},
          {'t': T_Q + 0.3, 'alpha': 1, 'scaleX': 1, 'scaleY': 1}]
tq = T_Q + 0.3
while tq < R(W(121)) + 0.6:
    q_keys += [{'t': round(tq + 0.35, 3), 'alpha': 1}, {'t': round(tq + 0.36, 3), 'alpha': 0.25}, {'t': round(tq + 0.6, 3), 'alpha': 0.25}, {'t': round(tq + 0.61, 3), 'alpha': 1}]
    tq += 0.6
q_keys += [{'t': R(W(119)), 'scaleX': 1, 'scaleY': 1}, {'t': R(W(119)) + 0.25, 'scaleX': 1.2, 'scaleY': 1.2}, {'t': R(W(119)) + 0.55, 'scaleX': 1, 'scaleY': 1}]
qmark = group('s12-q', 960, 390, [path('s12-q-hook', [['M', -45, -50], ['Q', -45, -110, 10, -110], ['Q', 60, -110, 60, -60], ['Q', 60, -20, 10, 0], ['L', 10, 40]], stroke=WHITE, lw=26),
                                  ell('s12-q-dot', -6, 66, 32, 32, fill=WHITE)], keys=q_keys,
              motion=motion('information', 'Un signo de pregunta parpadea: la pregunta al espectador'))
fortune = group('s12-fortune', CX, 1085, [text('s12-fortune-t', 'UNA FORTUNA', -205, -36, size=64, color=WHITE)], keys=pop(R(W(111)), 0.25, 0.4),
                motion=motion('information', 'Aparece el rótulo: terminó valiendo una fortuna'))
sh = {'start': s11, 'end': e11, 'layers': [
    stars('s12-stars', 30, (100, 220, 1100, 1600), 19),
    group('s12-scene', 0, 0, [env12, frame, plaque, fortune, qmark])],
    'portrait': {'intent': 'El sobre del principio abajo; la tarjeta sube, crece y queda enmarcada al centro con su placa; arriba a la derecha parpadea la pregunta.',
                 'background_ids': ['s12-stars'],
                 'regions': [region('s12-r', 'information', ['s12-scene'], *FULL, 'Sobre, tarjeta enmarcada, placa, rótulo y signo de pregunta.')]},
    'b3_semantics': {'events': [
        ev('s12-env-back', 105, 'state_change', ['s12-env'], s11 + 0.02, s11 + 0.27, 'Cuadro con estrellas, sin objetos', 'El sobre del principio, abierto, abajo', 'Volver al sobre del gancho'),
        ev('s12-rise', 106, 'action', ['s12-card'], W(105), s11 + T_UP1, 'Tarjeta dentro del sobre', 'Tarjeta grande arriba del sobre', 'Volver a la tarjeta del escándalo'),
        ev('s12-museum', 108, 'state_change', ['s12-frame', 's12-plaque'], W(108), W(109) + 0.2, 'Tarjeta sin marco', 'Tarjeta enmarcada con placa 1843', 'Mostrarla como pieza de museo'),
        ev('s12-value', 112, 'state_change', ['s12-fortune'], W(111), W(111) + 0.25, 'Sin rótulo', 'Rótulo UNA FORTUNA', 'Decir que terminó valiendo una fortuna'),
        ev('s12-ask', 116, 'state_change', ['s12-q'], W(113), min(DUR - 0.05, W(121) + 0.6), 'Sin pregunta', 'Signo de pregunta que parpadea y late al decir tarjetas',
           'Pasarle la pregunta al espectador')],
        'graphics': []}}
shots.append(sh)
sfx += [S(SWISH, W(105), 0.18), S(GLASS, W(108), 0.3), S(TICK4, W(109), 0.25), S(CLICK, W(111), 0.28), S(TICK4, W(113), 0.3)]

def tidy(layers, span):
    """Ajusta claves a [0, duración de la toma] y estrictamente crecientes (si dos coinciden, gana la última)."""
    for l in layers:
        if l.get('keys'):
            ks = []
            for k in sorted(l['keys'], key=lambda k: k['t']):
                k = dict(k, t=min(round(max(k['t'], 0), 3), math.floor(span * 1000) / 1000))
                if ks and k['t'] <= ks[-1]['t'] + 1e-6: ks[-1] = dict(ks[-1], **k)
                else: ks.append(k)
            l['keys'] = ks
        for f in ('from', 'to'):
            if f in l: l[f] = min(round(max(l[f], 0), 3), math.floor(span * 1000) / 1000)
        if l.get('type') == 'group': tidy(l['children'], span)
def snap_alpha(layers):
    """Apariciones/desapariciones graduales -> cortes de 0,01 s (un dibujo medio transparente no se lee en el celular)."""
    props = ['x', 'y', 'w', 'angle', 'progress', 'scaleX', 'scaleY']
    for l in layers:
        ks = l.get('keys') or []
        if l.get('id') == 's12-q': ks = []        # el parpadeo de la pregunta es a propósito
        out = []
        for i, k in enumerate(ks):
            out.append(k)
            if i + 1 < len(ks):
                a, b = k, ks[i + 1]
                if 'alpha' in a and 'alpha' in b and b['t'] - a['t'] > 0.03:
                    lo, hi = (a, b) if a['alpha'] < 0.05 <= b['alpha'] else (None, None)
                    up = lo is not None
                    if up or (b['alpha'] < 0.05 <= a['alpha']):
                        t = a['t'] + 0.01 if up else b['t'] - 0.01
                        f = (t - a['t']) / (b['t'] - a['t'])
                        mid = {'t': round(t, 3), 'alpha': b['alpha'] if up else a['alpha']}
                        for pr in props:
                            if pr in a and pr in b: mid[pr] = round(a[pr] + (b[pr] - a[pr]) * f, 4)
                        out.append(mid)
        if ks: l['keys'] = out
        if l.get('type') == 'group': snap_alpha(l['children'])
for s in shots: snap_alpha(s['layers'])
for s in shots: tidy(s['layers'], s['end'] - s['start'])

project = {
    'version': 1, 'style': 'B3', 'width': 1080, 'height': 1920, 'fps': 30,
    'voice': {'path': 'audio/narration.wav', 'lead': LEAD, 'tail': TAIL},
    'captions': captions, 'shots': shots, 'sfx': sorted(sfx, key=lambda s: s['time']),
    'ambience': [{'path': 'sfx/tono-ambiente-sintetizado.wav', 'start': 0, 'end': DUR, 'gain': 0.03, 'fadeIn': 1, 'fadeOut': 1.5}],
    'reference_review': {'author_id': 'fabrica-director-claude', 'capability': {
        'mode': 'sample_target',
        'environment': f"Contenedor Linux en la nube: Node 22, FFmpeg 6.1, @napi-rs/canvas, runtime B1-B4 de la skill, voz {voice['voz']} ({voice['proveedor']}, {voice['modelo']}), alineación: {voice['alineacion']}",
        'limitations': []}},
    'television': {'enabled': not TV_CLEAN, 'intensity': 0.45},
    'portrait': {'safe_area': {'left': 0.06, 'right': 0.12, 'top': 0.08, 'bottom': 0.18}},
}
# Sin música por pedido explícito del usuario (docs/evidencia/usuario-sin-musica.md); CON_MUSICA=1 la vuelve a poner.
if os.environ.get('CON_MUSICA') == '1':
    project['music'] = {'path': 'sfx/biblioteca/audio/music/bgm-cipher.mp3', 'gain': 0.055}
json.dump(project, open(OUT, 'w'), ensure_ascii=False, indent=1)
print(OUT, 'duración', DUR, 'tomas', len(shots), 'subtítulos', len(captions))
