#!/usr/bin/env python3
"""Proyecto B3 (TV retro), 9:16 nativo: "Las 12 uvas de Año Nuevo habrían empezado como una burla".
Armado a partir de plantillas/B3-build_project.py y del B3 aprobado de runs/2026-12-23/v1-B3: misma paleta, tipografía,
márgenes, zona segura, utilidades, acabado TV y estructura de proyecto; solo cambian escenas, textos y tiempos
(tiempos reales de la voz). Plano de diseño: 1280 x 2275.56. Zona segura: x 77-1126, y 182-1680 (encima de los subtítulos)."""
import os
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
CUES = [(0, 2), (3, 5), (6, 8), (9, 11),
        (12, 14), (15, 16), (17, 20), (21, 24), (25, 28), (29, 32),
        (33, 36), (37, 39), (40, 43), (44, 45), (46, 48), (49, 51),
        (52, 55), (56, 58), (59, 61), (62, 63), (64, 66),
        (67, 70), (71, 72), (73, 78), (79, 80), (81, 83), (84, 85), (86, 88),
        (89, 91),
        (92, 94), (95, 97), (98, 100), (101, 103), (104, 105),
        (106, 109), (110, 111), (112, 113),
        (114, 116), (117, 118), (119, 121)]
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
def shake(t0, t1, amp=0.06, step=0.11, a0=0.0):
    """Sacudida corta de un grupo (risa, queja) entre t0 y t1."""
    ks = [{'t': 0, 'angle': a0}, {'t': t0, 'angle': a0}]; t = t0; sg = 1
    while t + step < t1:
        t += step; ks.append({'t': round(t, 3), 'angle': a0 + amp * sg}); sg = -sg
    ks.append({'t': round(t + step, 3), 'angle': a0})
    return ks

def box_cmds(x, y, w, h):
    return [['M', x, y], ['L', x + w, y], ['L', x + w, y + h], ['L', x, y + h], ['Z']]
def circle_cmds(cx, cy, r):
    k = 0.5523 * r
    return [['M', cx + r, cy], ['C', cx + r, cy + k, cx + k, cy + r, cx, cy + r], ['C', cx - k, cy + r, cx - r, cy + k, cx - r, cy],
            ['C', cx - r, cy - k, cx - k, cy - r, cx, cy - r], ['C', cx + k, cy - r, cx + r, cy - k, cx + r, cy], ['Z']]
def ctext(id, s, cy, size, color=WHITE, cx=None, **kw):
    """Texto centrado aproximadamente en cx (ancho estimado de mayúsculas en negrita)."""
    cx = 600 if cx is None else cx
    return text(id, s, round(cx - len(s) * size * 0.33), round(cy - size * 0.6), size=size, color=color, **kw)

# ---------- dibujos del tema: personas, uvas, racimo, cajón, diario ----------
def glass(id, x, y, s=1.0, fill=LIGHT):
    """Copa con la base en (x, y): cáliz, tallo y pie en un solo trazo relleno."""
    return group(id, x, y, [path(f'{id}-shape', [['M', -18, -62], ['L', 18, -62], ['Q', 18, -30, 0, -28], ['Q', -18, -30, -18, -62], ['Z'],
                                                 ['M', -3, -30], ['L', 3, -30], ['L', 3, -6], ['L', -3, -6], ['Z'],
                                                 ['M', -13, -8], ['L', 13, -8], ['L', 13, 0], ['L', -13, 0], ['Z']], fill=fill, stroke='none', lw=1)], scaleX=s, scaleY=s)

def bunch_cmds(cx, top, r):
    """Racimo: filas de 4, 3, 2 y 1 uvas, en un solo trazo."""
    out = []
    for row, n in enumerate((4, 3, 2, 1)):
        for j in range(n):
            out += circle_cmds(cx + (j - (n - 1) / 2) * 1.8 * r, top + r + row * 1.6 * r, r)
    return out
def bunch(id, x, y, r=16, fill=LIGHT):
    """Racimo con la punta del tallo en (x, y)."""
    return group(id, x, y, [path(f'{id}-stem', [['M', 0, 0], ['L', 0, 22], ['M', 0, 8], ['Q', 14, -4, 26, 4]], stroke=GRAY, lw=6),
                            path(f'{id}-grapes', bunch_cmds(0, 18, r), fill=fill, stroke='none', lw=1)])
def hand_grapes(id):
    """Racimito chico colgando de la mano (coordenadas del brazo: la mano está en (0, 124))."""
    return [path(f'{id}-g', bunch_cmds(0, 132, 9), fill=LIGHT, stroke=MID, lw=2)]

def person(id, x, y, s=1.0, arm_keys=None, arm_reason='', coat=WHITE, flip=False, cup=False, hat=False, arm_angle=None, hand_item=None, legs=True,
           back_keys=None, back_reason=''):
    """Persona de pie (cabeza circular sin cara, regla B3). Brazo delantero articulado en el hombro (40, -122).
    cup: copa en la mano que se mantiene derecha aunque el brazo gire (contrarrotación).
    back_keys: el brazo de atrás también se articula (hombro en (-40, -122))."""
    arm = [path(f'{id}-arm-a', [['M', 0, 0], ['L', 0, 112]], stroke=coat, lw=24), ell(f'{id}-hand', -14, 110, 28, 28, fill=WHITE)]
    if cup:
        ck = [{'t': k['t'], 'angle': -k['angle']} for k in arm_keys] if arm_keys else None
        arm.append(group(f'{id}-cup', 0, 112, [glass(f'{id}-cupg', 0, 18, 1.0)], **({'keys': ck} if ck else {'angle': -(arm_angle or 0)})))
    if hand_item: arm += hand_item
    ch = [ell(f'{id}-head', -46, -250, 92, 92, fill=WHITE),
          rect(f'{id}-coat', -52, -150, 104, 230, fill=coat, r=36),
          *([path(f'{id}-legs', [['M', -22, 70], ['L', -26, 210], ['M', 22, 70], ['L', 28, 210]], stroke=WHITE, lw=30)] if legs else [])]
    if back_keys:
        ch.append(group(f'{id}-arm2', -40, -122, [path(f'{id}-arm2-a', [['M', 0, 0], ['L', 0, 112]], stroke=coat, lw=24), ell(f'{id}-hand2', -14, 110, 28, 28, fill=WHITE)],
                        pivotX=0, pivotY=0, keys=back_keys, motion=motion('actor', back_reason)))
    else:
        ch.append(path(f'{id}-arm-back', [['M', -40, -120], ['L', -52, -10]], stroke=coat, lw=24))
    if hat:
        ch += [rect(f'{id}-hat-top', -34, -312, 68, 66, fill=MID, r=6), rect(f'{id}-hat-brim', -56, -252, 112, 12, fill=MID, r=5)]
    g = {}
    if arm_keys: g = {'keys': arm_keys, 'motion': motion('actor', arm_reason)}
    elif arm_angle is not None: g = {'angle': arm_angle}
    ch.append(group(f'{id}-arm', 40, -122, arm, pivotX=0, pivotY=0, **g))
    return group(id, x, y, mirror(ch) if flip else ch, scaleX=s, scaleY=s)

def crate(id, x, base, w=190, h=130, t=None):
    """Cajón de uvas: uvas asomando arriba (dentro de su propia altura) y cuerpo con tablas."""
    top = base - h; r = 17; n = int((w - 20) // (2 * r))
    bumps = sum((circle_cmds(-w / 2 + 10 + r + j * ((w - 20 - 2 * r) / max(1, n - 1)), top + r + 2, r) for j in range(n)), [])
    kids = [path(f'{id}-grapes', bumps, fill=LIGHT, stroke='none', lw=1),
            rect(f'{id}-body', -w / 2, top + 26, w, h - 26, fill=GRAY, r=6),
            path(f'{id}-slats', [['M', -w / 2 + 12, top + 26 + (h - 26) / 3], ['L', w / 2 - 12, top + 26 + (h - 26) / 3],
                                 ['M', -w / 2 + 12, top + 26 + 2 * (h - 26) / 3], ['L', w / 2 - 12, top + 26 + 2 * (h - 26) / 3]], stroke=MID, lw=6)]
    kw = {'keys': pop(t, 0.2, 0.4), 'pivotX': 0, 'pivotY': base, 'motion': motion('information', 'Se suma otro cajón de uva a la montaña')} if t is not None else {}
    return group(id, x, 0, kids, **kw)

def plate_grapes(prefix, cx, cy, t0, step, reason):
    """Doce uvas sueltas sobre un plato (filas 5, 4, 3), cada una aparece en su turno."""
    pos = [(cx + (j - 2) * 74, cy) for j in range(5)] + [(cx + (j - 1.5) * 74, cy - 60) for j in range(4)] + [(cx + (j - 1) * 74, cy - 120) for j in range(3)]
    return [group(f'{prefix}{k}', x, y, [ell(f'{prefix}{k}-e', -34, -34, 68, 68, fill=LIGHT if k % 2 else WHITE, stroke=MID, lineWidth=4)],
                  keys=pop(t0 + step * k, 0.15, 0.3), motion=motion('information', reason)) for k, (x, y) in enumerate(pos)]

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
TICK, TICK4, CLICK, SWISH, DROP, GLASS, ERR, BELL, PAGE = (LIB + 'kenney-interface/tick_002.ogg', LIB + 'kenney-interface/tick_004.ogg', LIB + 'kenney-interface/click_002.ogg',
                                                         LIB + 'artisticdude-swishes/swish-1.wav', LIB + 'kenney-interface/drop_002.ogg', LIB + 'kenney-interface/glass_002.ogg',
                                                         LIB + 'kenney-interface/error_004.ogg', LIB + 'kenney-impact/impactBell_heavy_001.ogg', LIB + 'kenney-rpg/bookFlip1.ogg')

# Límites de toma: al inicio de cada frase (beat) del guion; b2 se parte en dos tomas (1909 / la venta)
B = [0, W(12) - 0.12, W(25) - 0.12, W(33) - 0.12, W(52) - 0.12, W(67) - 0.12, W(89) - 0.12, W(92) - 0.12, W(106) - 0.12, W(114) - 0.12, DUR]
B = [round(b, 3) for b in B]
rel = lambda shot_start, t: round(t - shot_start, 3)
CX = 600
FULL = (90, 190, 1030, 1480)
HAND_TO_HEAD = -3.05      # brazo delantero hacia arriba y afuera hasta el costado de la cabeza

# ===== TOMA 1 · Gancho: plato con doce uvas y alguien que se ríe (b1) =====
s0, e0 = B[0], B[1]; R = lambda t: rel(s0, t)
G1 = plate_grapes('s1-g', 470, 1230, R(W(1)), 0.06, 'Aparece otra de las doce uvas en el plato')
T_IN, T_L0 = R(W(6)), R(W(9))
laugh_arm = [{'t': 0, 'angle': -0.2}, {'t': T_L0, 'angle': -0.2}, {'t': T_L0 + 0.3, 'angle': HAND_TO_HEAD}]
laugher = person('s1-p', 0, 0, s=0.9, coat=LIGHT, flip=True, arm_keys=laugh_arm, arm_reason='Se lleva la mano a la cabeza tapándose la risa')
laugh = group('s1-in', 0, 0, [group('s1-shake', 920, 1020, [laugher], pivotX=0, pivotY=190, keys=shake(T_L0 + 0.3, R(e0) - 0.05, 0.07),
                                    motion=motion('actor', 'El cuerpo se sacude de la risa'))],
              keys=pop(T_IN, 0.3, 0.6), pivotX=920, pivotY=1210, motion=motion('actor', 'Aparece alguien al lado del plato'))
ja = group('s1-ja', 810, 640, [text('s1-ja-t', 'JA JA', -110, -40, size=72, color=WHITE)], keys=pop(R(W(11)), 0.2, 0.3),
           motion=motion('information', 'La risa se escribe: es una burla'))
sh = {'start': s0, 'end': e0, 'layers': [
    stars('s1-stars', 30, (100, 220, 1100, 1600), 11),
    group('s1-scene', 0, 0, [
        ell('s1-plate', 150, 1220, 640, 120, fill=GRAY), ell('s1-plate-in', 210, 1238, 520, 80, fill=MID),
        *G1, laugh, ja,
        ctext('s1-title', 'AÑO NUEVO', 380, 76, color=LIGHT, **{'from': R(W(3))})])],
    'portrait': {'intent': 'Abajo a la izquierda el plato con las doce uvas; a la derecha una persona se tapa la risa y arriba aparece JA JA.',
                 'background_ids': ['s1-stars'],
                 'regions': [region('s1-r', 'prop', ['s1-scene'], *FULL, 'Plato entero con las doce uvas, persona de cuerpo entero y rótulos.')]},
    'b3_semantics': {'events': [
        ev('s1-grapes', 1, 'state_change', [g['id'] for g in G1], W(1), W(1) + 0.06 * 11 + 0.15, 'Plato vacío', 'Doce uvas en el plato', 'Presentar las doce uvas de Año Nuevo'),
        ev('s1-who', 6, 'state_change', ['s1-in'], W(6), W(6) + 0.3, 'Plato solo', 'Una persona al lado del plato', 'Preparar la burla'),
        ev('s1-laugh', 10, 'action', ['s1-p-arm', 's1-shake', 's1-ja'], W(9), e0 - 0.05, 'Persona quieta', 'Se tapa la risa, se sacude y aparece JA JA', 'Decir visualmente que empezó como una burla')],
        'graphics': []}}
shots.append(sh)
sfx += [S(TICK, W(1) + 0.06 * k, 0.16) for k in range(0, 12, 3)] + [S(SWISH, W(6), 0.16), S(ERR, W(11), 0.26)]

# ===== TOMA 2 · La historia famosa: en 1909 sobró uva en España (b2, primera mitad) =====
s1, e1 = B[1], B[2]; R = lambda t: rel(s1, t)
DIG = [('1', 18), ('9', 19), ('0', None), ('9', 20)]
dig_t = [R(W(18)), R(W(19)), R(W(19)) + 0.4, R(W(20))]
digits = [group(f's2-d{k}', 420 + 105 * k, 470, [text(f's2-d{k}-t', d, -38, -70, size=150, color=WHITE), rect(f's2-d{k}-u', -40, 100, 80, 10, fill=GRAY, r=5)], keys=pop(dig_t[k], 0.2, 0.3),
                motion=motion('information', 'Aparece un dígito del año cuando se lo dice')) for k, (d, _) in enumerate(DIG)]
ROWS = [(4, 1580), (3, 1450), (2, 1320), (1, 1190)]
crates, k = [], 0
ROW_T = [R(W(13)), R(W(19)), R(W(21)), R(W(21)) + 0.35]
for r, (n, base) in enumerate(ROWS):
    for j in range(n):
        crates.append(crate(f's2-cr{k}', CX + (j - (n - 1) / 2) * 200, base, t=ROW_T[r] + 0.1 * j)); k += 1
sh = {'start': s1, 'end': e1, 'layers': [
    group('s2-scene', 0, 0, [
        ctext('s2-lbl', 'LA HISTORIA FAMOSA', 300, 52, color=LIGHT, **{'from': R(W(12))}),
        *digits,
        ctext('s2-spain', 'ESPAÑA', 720, 72, color=WHITE, **{'from': R(W(24))}),
        rect('s2-ground', 120, 1580, 960, 10, fill=MID, r=5),
        *crates])],
    'portrait': {'intent': 'Arriba el año 1909 y el rótulo ESPAÑA; abajo una montaña de cajones de uva que crece hasta el centro del cuadro.',
                 'background_ids': [],
                 'regions': [region('s2-r', 'information', ['s2-scene'], *FULL, 'Año completo, rótulos y la montaña entera de cajones.')]},
    'b3_semantics': {'events': [
        ev('s2-year', 19, 'state_change', [d['id'] for d in digits], W(18), s1 + dig_t[-1] + 0.2, 'Sin fecha', 'El año 1909 completo', 'Fijar el año de la historia famosa'),
        ev('s2-crates0', 13, 'state_change', [c['id'] for c in crates[:4]], W(13), W(13) + 0.3 + 0.2, 'Suelo vacío', 'Una fila de cajones de uva', 'Empezar la historia famosa con la cosecha'),
        ev('s2-crates1', 19, 'state_change', [c['id'] for c in crates[4:7]], W(19), W(19) + 0.2 + 0.2, 'Una fila de cajones', 'Dos filas de cajones', 'La cosecha crece'),
        ev('s2-crates', 21, 'state_change', [c['id'] for c in crates[7:]], W(21), W(21) + 0.35 + 0.1 + 0.2, 'Dos filas de cajones', 'Montaña de diez cajones de uva', 'Mostrar que sobró uva')],
        'graphics': []}}
shots.append(sh)
sfx += [S(TICK4, s1 + t, 0.26) for t in dig_t] + [S(DROP, s1 + t, 0.18) for t in ROW_T]

# ===== TOMA 3 · La vendieron como uvas de la suerte: el vendedor da una bolsita de uvas (b2, segunda mitad) =====
s2, e2 = B[2], B[3]; R = lambda t: rel(s2, t)
PY = 1330
T_G0 = R(W(27)); T_G1 = T_G0 + 0.45
give_keys = [{'t': 0, 'angle': -0.2}, {'t': T_G0, 'angle': -0.2}, {'t': T_G1, 'angle': -1.3}, {'t': T_G1 + 0.35, 'angle': -1.3}, {'t': T_G1 + 0.7, 'angle': -0.2}]
take_keys = [{'t': 0, 'angle': -0.3}, {'t': T_G0 + 0.1, 'angle': -0.3}, {'t': T_G1, 'angle': -1.3}, {'t': T_G1 + 0.35, 'angle': -1.3}, {'t': T_G1 + 0.7, 'angle': -0.6}]
bag = lambda bid, keys: [group(bid, 0, 0, [rect(f'{bid}-sack', -24, 128, 48, 58, fill=MID, r=10, stroke=LIGHT, lineWidth=4),
                                           path(f'{bid}-gr', bunch_cmds(0, 140, 7), fill=LIGHT, stroke='none', lw=1)], keys=keys,
                               motion=motion('prop', 'La bolsita de doce uvas pasa de una mano a la otra'))]
seller = person('s3-seller', 430, PY, coat=LIGHT, arm_keys=give_keys, arm_reason='El vendedor le alcanza la bolsita al comprador', hand_item=bag('s3-bag-a', hide_at(T_G1 + 0.04)))
buyer = person('s3-buyer', 770, PY, coat=GRAY, flip=True, arm_keys=take_keys, arm_reason='El comprador estira la mano y se lleva la bolsita', hand_item=bag('s3-bag-b', show_at(T_G1 + 0.04)))
clover = [path('s3-clover-l', circle_cmds(-262, -46, 22) + circle_cmds(-238, -46, 22) + circle_cmds(-250, -68, 22) + circle_cmds(-250, -24, 22), fill=GRAY, stroke='none', lw=1),
          path('s3-clover-s', [['M', -250, -30], ['Q', -246, 10, -228, 34]], stroke=GRAY, lw=8)]
sign = group('s3-sign', CX, 600, [rect('s3-sign-pole', -8, 90, 16, 200, fill=GRAY, r=4), rect('s3-sign-board', -330, -120, 660, 210, fill=LIGHT, r=14), *clover,
                                  text('s3-sign-t1', 'UVAS DE', -170, -106, size=64, color=DARK), text('s3-sign-t2', 'LA SUERTE', -170, -20, size=64, color=DARK)],
             keys=pop(R(W(29)), 0.3, 0.3), motion=motion('information', 'Aparece el cartel: uvas de la suerte'))
sh = {'start': s2, 'end': e2, 'layers': [
    group('s3-scene', 0, 0, [rect('s3-floor', 110, PY + 222, 980, 8, fill=MID, r=4),
                             crate('s3-cr0', 200, PY + 210), crate('s3-cr1', 200, PY + 80, w=170),
                             seller, buyer, sign])],
    'portrait': {'intent': 'Arriba el cartel UVAS DE LA SUERTE con un trébol; abajo el vendedor, junto a sus cajones, le pasa una bolsita de uvas al comprador.',
                 'background_ids': [],
                 'regions': [region('s3-r', 'actor', ['s3-scene'], *FULL, 'Cartel, cajones y las dos personas de cuerpo entero con la bolsita.')]},
    'b3_semantics': {'events': [
        ev('s3-sell', 27, 'action', ['s3-seller-arm', 's3-buyer-arm', 's3-bag-a', 's3-bag-b'], W(27), s2 + T_G1 + 0.7, 'Bolsita en la mano del vendedor',
           'La bolsita quedó en la mano del comprador', 'Mostrar que la uva sobrante se vendió'),
        ev('s3-luck', 29, 'state_change', ['s3-sign'], W(29), W(29) + 0.3, 'Sin cartel', 'Cartel UVAS DE LA SUERTE con trébol', 'Decir cómo se la vendió')],
        'graphics': []}}
shots.append(sh)
sfx += [S(SWISH, W(27), 0.15), S(CLICK, s2 + T_G1 + 0.04, 0.3), S(TICK4, W(29), 0.28)]

# ===== TOMA 4 · Pero en 1894 los diarios de Madrid ya lo contaban (b3) =====
s3, e3 = B[3], B[4]; R = lambda t: rel(s3, t)
T_P = R(W(33))
cols = path('s4-cols-s', sum((box_cmds(-330 + 230 * c, -150 + 46 * r, 200, 18) for c in range(3) for r in range(4) if not (c == 2 and r > 1)), []), fill=MID, stroke='none', lw=1)
minute = group('s4-min', 0, 0, [rect('s4-min-r', -5, -62, 10, 66, fill=DARK, r=5)],
               keys=[{'t': 0, 'angle': -1.4}, {'t': R(W(50)), 'angle': -1.4}, {'t': R(W(51)) + 0.4, 'angle': 0}],
               motion=motion('information', 'La aguja llega a las doce: las campanadas'))
pic = group('s4-pic', -120, 200, [ell('s4-clock', -80, -80, 160, 160, fill=WHITE, stroke=DARK, lineWidth=8), rect('s4-hour', -5, -44, 10, 48, fill=DARK, r=5), minute],
            keys=pop(R(W(45)), 0.25, 0.4), motion=motion('information', 'En el diario aparece el dibujo de un reloj'))
pic_g = group('s4-pic-g', 0, 0, [bunch('s4-bunch', 150, 120, r=24, fill=GRAY)], keys=pop(R(W(47)), 0.25, 0.4),
              motion=motion('information', 'Al lado del reloj aparecen las uvas'))
paper = group('s4-paper', CX, 820, [
    rect('s4-sheet', -380, -400, 760, 800, fill=LIGHT, r=8),
    text('s4-mast', 'DIARIO DE MADRID', -320, -380, size=58, color=DARK),
    rect('s4-rule', -350, -300, 700, 8, fill=GRAY, r=3),
    group('s4-date', 230, -240, [rect('s4-date-box', -130, -50, 260, 100, fill='none', stroke=DARK, lineWidth=5, r=8), text('s4-date-t', '1894', -76, -40, size=64, color=DARK)], keys=pop(R(W(37)), 0.2, 0.3),
          motion=motion('information', 'Aparece la fecha del diario')),
    group('s4-cols', 0, 0, [cols], keys=pop(R(W(40)), 0.2, 0.8), motion=motion('information', 'Se llenan las columnas del diario')),
    pic, pic_g],
    keys=[{'t': 0, 'alpha': 0, 'y': 700}, {'t': T_P, 'alpha': 0, 'y': 700}, {'t': T_P + 0.002, 'alpha': 1, 'y': 700}, {'t': T_P + 0.35, 'alpha': 1, 'y': 820}],
    motion=motion('prop', 'Cae un diario viejo sobre la pantalla'))
m1894 = group('s4-m1894', 330, 1440, [ell('s4-m1894-d', -22, -22, 44, 44, fill=WHITE), text('s4-m1894-t', '1894', -72, 34, size=52, color=WHITE)],
              keys=pop(R(W(39)), 0.25, 0.3), motion=motion('information', 'La marca de 1894 aparece antes que 1909 en la línea de tiempo'))
before = group('s4-before', 600, 1360, [text('s4-before-t', 'ANTES', -95, -34, size=56, color=LIGHT),
                                        path('s4-before-a', [['M', 130, 50], ['L', -130, 50], ['M', -100, 28], ['L', -130, 50], ['L', -100, 72]], stroke=LIGHT, lw=8)],
               keys=pop(R(W(39)) + 0.3, 0.25, 0.4), motion=motion('information', 'Rótulo ANTES: 1894 es anterior a 1909'))
sh = {'start': s3, 'end': e3, 'layers': [
    group('s4-scene', 0, 0, [paper,
                             rect('s4-tl', 180, 1435, 840, 10, fill=MID, r=5),
                             group('s4-m1909', 870, 1440, [ell('s4-m1909-d', -22, -22, 44, 44, fill=GRAY), text('s4-m1909-t', '1909', -72, 34, size=52, color=GRAY)]),
                             m1894, before])],
    'portrait': {'intent': 'Un diario de Madrid de 1894 ocupa el centro, con un reloj y uvas dibujados; abajo una línea de tiempo pone 1894 antes que 1909.',
                 'background_ids': [],
                 'regions': [region('s4-r', 'information', ['s4-scene'], *FULL, 'Diario entero, línea de tiempo con sus dos marcas y el rótulo ANTES.')]},
    'b3_semantics': {'events': [
        ev('s4-paper-ev', 33, 'state_change', ['s4-paper'], W(33), W(33) + 0.35, 'Pantalla con la línea de tiempo y 1909', 'Un diario viejo en el centro', 'Traer la prueba de la prensa'),
        ev('s4-date-ev', 37, 'state_change', ['s4-date'], W(37), W(37) + 0.2, 'Diario sin fecha', 'Diario fechado en 1894', 'Fechar el diario'),
        ev('s4-before-ev', 39, 'state_change', ['s4-m1894', 's4-before'], W(39), W(39) + 0.55, 'Solo la marca 1909', '1894 marcado a la izquierda, ANTES', 'Mostrar que 1894 es antes que 1909'),
        ev('s4-cols-ev', 41, 'state_change', ['s4-cols'], W(40), W(40) + 0.2, 'Diario en blanco', 'Columnas de texto', 'Los diarios hablaban del tema'),
        ev('s4-pic-ev', 47, 'state_change', ['s4-pic', 's4-pic-g'], W(45), W(47) + 0.25, 'Sin dibujo', 'Reloj y racimo dibujados en el diario', 'Comer uvas con el reloj'),
        ev('s4-bells', 51, 'action', ['s4-min'], W(50), W(51) + 0.4, 'Aguja antes de las doce', 'Aguja en las doce', 'Las campanadas de medianoche')],
        'graphics': []}}
shots.append(sh)
sfx += [S(PAGE, W(33), 0.4), S(TICK4, W(37), 0.26), S(TICK, W(39), 0.25), S(TICK, W(39) + 0.3, 0.2), S(CLICK, W(45), 0.22), S(TICK, W(47), 0.22), S(BELL, W(51) + 0.4, 0.22)]

# ===== TOMA 5 · Una versión: familias adineradas cenaban uvas con champán (b4) =====
s4, e4 = B[4], B[5]; R = lambda t: rel(s4, t)
TY = 1180
T_T0, T_T1 = R(W(65)), R(W(66)) + 0.3
toast = lambda a0, a1: [{'t': 0, 'angle': a0}, {'t': T_T0, 'angle': a0}, {'t': T_T1, 'angle': a1}]
rich = [group('s5-a-in', 0, 0, [person('s5-a', 340, 1230, s=1.0, hat=True, cup=True, arm_keys=toast(-1.2, -2.6), arm_reason='Levanta la copa de champán', legs=False)],
              keys=pop(R(W(61)), 0.25, 0.5), pivotX=340, pivotY=TY, motion=motion('actor', 'Aparece un señor de galera a la mesa')),
        group('s5-b-in', 0, 0, [person('s5-b', 860, 1230, s=1.0, hat=True, cup=True, flip=True, coat=LIGHT, arm_keys=toast(-1.2, -2.6), arm_reason='Levanta la copa de champán', legs=False)],
              keys=pop(R(W(62)), 0.25, 0.5), pivotX=860, pivotY=TY, motion=motion('actor', 'Aparece otra persona de galera a la mesa'))]
ver = group('s5-ver', CX, 380, [rect('s5-ver-box', -260, -60, 520, 120, fill='none', stroke=GRAY, lineWidth=6, r=14), ctext('s5-ver-t', 'UNA VERSIÓN', 0, 58, cx=0, color=WHITE)],
            keys=pop(R(W(55)), 0.25, 0.4), motion=motion('information', 'Rótulo: es una de las versiones'))
grapes5 = group('s5-bunch-in', 0, 0, [bunch('s5-bunch', CX, TY - 150, r=22)], keys=pop(R(W(64)), 0.25, 0.4), pivotX=CX, pivotY=TY,
                motion=motion('prop', 'Aparece el racimo sobre la mesa'))
sh = {'start': s4, 'end': e4, 'layers': [
    group('s5-scene', 0, 0, [ver, *rich, grapes5,
                             rect('s5-table', 200, TY, 800, 20, fill=LIGHT, r=4), rect('s5-cloth', 212, TY + 20, 776, 300, fill=GRAY, r=6),
                             path('s5-cloth-fold', [['M', 340, TY + 40], ['L', 340, TY + 300], ['M', 600, TY + 40], ['L', 600, TY + 300], ['M', 860, TY + 40], ['L', 860, TY + 300]], stroke=MID, lw=6)])],
    'portrait': {'intent': 'Arriba el rótulo UNA VERSIÓN; abajo una mesa elegante con un racimo y dos personas de galera que levantan copas de champán.',
                 'background_ids': [],
                 'regions': [region('s5-r', 'actor', ['s5-scene'], *FULL, 'Rótulo, mesa entera, racimo y las dos personas con sus copas.')]},
    'b3_semantics': {'events': [
        ev('s5-ver-ev', 55, 'state_change', ['s5-ver'], W(55), W(55) + 0.25, 'Mesa vacía', 'Rótulo UNA VERSIÓN', 'Avisar que es una versión'),
        ev('s5-rich', 61, 'state_change', ['s5-a-in', 's5-b-in'], W(61), W(62) + 0.25, 'Mesa sin nadie', 'Dos personas de galera a la mesa', 'Presentar a las familias adineradas'),
        ev('s5-grapes', 64, 'state_change', ['s5-bunch-in'], W(64), W(64) + 0.25, 'Mesa sin uvas', 'Racimo sobre la mesa', 'Cenaban uvas'),
        ev('s5-toast', 66, 'action', ['s5-a-arm', 's5-b-arm', 's5-a-cup', 's5-b-cup'], W(65), s4 + T_T1, 'Copas sobre la mesa', 'Copas de champán en alto', 'Con champán')],
        'graphics': []}}
shots.append(sh)
sfx += [S(CLICK, W(55), 0.25), S(SWISH, W(61), 0.14), S(SWISH, W(62), 0.12), S(TICK, W(64), 0.25), S(GLASS, s4 + T_T1, 0.32)]

# ===== TOMA 6 · Un grupo va a la Puerta del Sol a comerlas con las campanadas, para burlarse (b5) =====
def tower(p):
    """Torre del reloj de la plaza, con la bola arriba (sin la aguja de minutos)."""
    return [rect(f'{p}-body', 450, 560, 300, 620, fill=GRAY, r=6), rect(f'{p}-cap', 430, 540, 340, 30, fill=LIGHT, r=6),
            rect(f'{p}-turret', 560, 440, 80, 100, fill=GRAY, r=4), rect(f'{p}-mast', 594, 300, 12, 140, fill=MID, r=4),
            path(f'{p}-wins', sum((box_cmds(485 + 80 * c, 880 + 130 * r, 50, 80) for c in range(3) for r in range(2)), []), fill=MID, stroke='none', lw=1),
            ell(f'{p}-face', 500, 600, 200, 200, fill=LIGHT, stroke=WHITE, lineWidth=8), rect(f'{p}-hour', 594, 642, 12, 62, fill=DARK, r=6)]
s5, e5 = B[5], B[6]; R = lambda t: rel(s5, t)
T_E0, T_MOCK = R(W(80)), R(W(85))
eat = [{'t': 0, 'angle': -0.3}, {'t': T_E0, 'angle': -0.3}, {'t': T_E0 + 0.35, 'angle': HAND_TO_HEAD}, {'t': T_E0 + 0.8, 'angle': -0.5},
       {'t': T_MOCK, 'angle': -0.5}, {'t': T_MOCK + 0.3, 'angle': -2.75}]
tw = T_MOCK + 0.3; sg = 1
while tw < R(e5) - 0.2:
    eat.append({'t': round(tw + 0.25, 3), 'angle': -2.75 + 0.18 * sg}); tw += 0.25; sg = -sg
PX6 = [(330, False, WHITE), (600, False, LIGHT), (870, True, WHITE)]
crowd = []
for k, (x, fl, coat) in enumerate(PX6):
    p = person(f's6-p{k}', 0, 0, s=0.8, flip=fl, coat=coat, arm_keys=eat, arm_reason='Se come las uvas y después levanta el brazo, exagerando los gestos finos', hand_item=hand_grapes(f's6-p{k}-hg'))
    sk = group(f's6-p{k}-shake', x, 1420, [p], pivotX=0, pivotY=168, keys=shake(T_MOCK + 0.35, R(e5) - 0.1, 0.06, 0.13),
               motion=motion('actor', 'Se ríe mientras imita la costumbre'))
    crowd.append(group(f's6-p{k}-in', 0, 0, [sk], keys=pop(R(W(69)) + 0.2 * k, 0.25, 0.5), pivotX=x, pivotY=1588,
                       motion=motion('actor', 'Llega otro madrileño a la plaza con sus uvas')))
minute6 = group('s6-min', 600, 700, [rect('s6-min-r', -5, -84, 10, 88, fill=DARK, r=5)],
                keys=[{'t': 0, 'angle': -1.2}, {'t': R(W(81)), 'angle': -1.2}, {'t': R(W(83)) + 0.3, 'angle': 0}],
                motion=motion('information', 'La aguja del reloj de la plaza llega a las doce'))
ball6 = group('s6-ball', 600, 0, [ell('s6-ball-e', -30, -30, 60, 60, fill=LIGHT)],
               keys=[{'t': 0, 'y': 320}, {'t': R(W(76)), 'y': 320}, {'t': R(W(78)) + 0.4, 'y': 410}],
               motion=motion('prop', 'La bola de la Puerta del Sol baja por su mástil'))
ring = group('s6-ring', 600, 700, [path('s6-ring-l', [['M', -150, -70], ['Q', -185, 0, -150, 70], ['M', 150, -70], ['Q', 185, 0, 150, 70]], stroke=WHITE, lw=10)],
             keys=pop(R(W(83)) + 0.3, 0.2, 0.7) + [{'t': R(W(83)) + 0.75, 'scaleX': 1.15, 'scaleY': 1.15}, {'t': R(W(83)) + 1.0, 'scaleX': 1, 'scaleY': 1}],
             motion=motion('information', 'Suenan las campanadas'))
sol = group('s6-sol', CX, 270, [ctext('s6-sol-t', 'PUERTA DEL SOL', 0, 60, cx=0, color=LIGHT), rect('s6-sol-u', -280, 50, 560, 8, fill=GRAY, r=4)], keys=pop(R(W(76)), 0.25, 0.4),
            motion=motion('information', 'Rótulo del lugar'))
ja6 = group('s6-ja', 960, 1120, [text('s6-ja-t', 'JA JA', -100, -36, size=64, color=WHITE)], keys=pop(R(W(86)), 0.2, 0.3),
            motion=motion('information', 'La risa: se están burlando'))
sh = {'start': s5, 'end': e5, 'layers': [
    stars('s6-stars', 26, (100, 220, 1100, 1150), 16),
    group('s6-scene', 0, 0, [*tower('s6-tw'), ball6, minute6, ring, sol, rect('s6-ground', 110, 1590, 980, 8, fill=MID, r=4), *crowd, ja6])],
    'portrait': {'intent': 'De noche en la plaza, la torre del reloj al centro; abajo tres madrileños con uvas comen con las campanadas y después imitan con exageración los gestos finos.',
                 'background_ids': ['s6-stars'],
                 'regions': [region('s6-r', 'actor', ['s6-scene'], *FULL, 'Torre entera con el reloj, rótulo y las tres personas de cuerpo entero.')]},
    'b3_semantics': {'events': [
        ev('s6-group', 70, 'state_change', [c['id'] for c in crowd], W(69), W(69) + 0.4 + 0.25, 'Plaza vacía', 'Tres madrileños con uvas en la plaza', 'Presentar al grupo'),
        ev('s6-place', 76, 'state_change', ['s6-sol', 's6-ball'], W(76), W(78) + 0.4, 'Plaza sin nombre, bola arriba del mástil', 'Rótulo PUERTA DEL SOL y la bola bajó', 'Ubicar la plaza'),
        ev('s6-eat', 80, 'action', [f's6-p{k}-arm' for k in range(3)], W(80), W(80) + 0.8, 'Uvas en la mano', 'Se llevaron las uvas a la boca', 'Comerlas'),
        ev('s6-clock', 83, 'action', ['s6-min', 's6-ring'], W(81), W(83) + 1.0, 'Aguja antes de las doce', 'Aguja en las doce y campanadas sonando', 'Con las campanadas'),
        ev('s6-mock', 85, 'action', [f's6-p{k}-shake' for k in range(3)] + ['s6-ja'], W(85), e5 - 0.1, 'Brazos abajo',
           'Brazos en alto exagerando la finura, se sacuden de risa y aparece JA JA', 'Reírse de esa costumbre')],
        'graphics': []}}
shots.append(sh)
sfx += [S(SWISH, W(69), 0.14), S(TICK, W(69) + 0.2, 0.18), S(TICK, W(69) + 0.4, 0.18), S(CLICK, W(76), 0.22), S(TICK4, W(80) + 0.35, 0.22),
        S(BELL, W(83) + 0.3, 0.3), S(SWISH, W(85), 0.14), S(ERR, W(86), 0.24)]

# ===== TOMA 7 · La broma prendió: el grupo crece (b6) =====
s6, e6 = B[6], B[7]; R = lambda t: rel(s6, t)
front = [person(f's7-f{k}', x, 1420, s=0.8, flip=fl, coat=coat, arm_angle=-2.75, hand_item=hand_grapes(f's7-f{k}-hg')) for k, (x, fl, coat) in enumerate(PX6)]
NEW = [(465, 1420, 0.62, False, GRAY), (735, 1420, 0.62, True, GRAY), (190, 1420, 0.62, False, LIGHT), (1010, 1420, 0.62, True, LIGHT),
       (250, 1290, 0.5, False, GRAY), (950, 1290, 0.5, True, GRAY)]
new = []
for k, (x, y, s, fl, coat) in enumerate(NEW):
    p = person(f's7-n{k}', x, y, s=s, flip=fl, coat=coat, arm_angle=-2.75, hand_item=hand_grapes(f's7-n{k}-hg'))
    new.append(group(f's7-n{k}-in', 0, 0, [p], keys=pop(R(W(90)) + 0.15 * k, 0.2, 0.5), pivotX=x, pivotY=y + 210 * s,
                     motion=motion('actor', 'Se suma otra persona con uvas a la plaza')))
sh = {'start': s6, 'end': e6, 'layers': [
    stars('s7-stars', 26, (100, 220, 1100, 1150), 16),
    group('s7-scene', 0, 0, [*tower('s7-tw'), ell('s7-ball', 570, 380, 60, 60, fill=LIGHT), rect('s7-min', 594, 616, 12, 88, fill=DARK, r=6), rect('s7-ground', 110, 1590, 980, 8, fill=MID, r=4), *new[4:], *new[:4], *front])],
    'portrait': {'intent': 'La misma plaza: a los tres madrileños se les suman, uno por uno, seis personas más con uvas en alto.',
                 'background_ids': ['s7-stars'],
                 'regions': [region('s7-r', 'actor', ['s7-scene'], *FULL, 'Torre y toda la gente de cuerpo entero.')]},
    'b3_semantics': {'events': [
        ev('s7-grow', 91, 'state_change', [n['id'] for n in new], W(90), W(90) + 0.15 * 5 + 0.2, 'Tres personas en la plaza', 'Nueve personas con uvas en alto', 'Mostrar que la broma prendió')],
        'graphics': []}}
shots.append(sh)
sfx += [S(TICK, W(90) + 0.15 * k, 0.18) for k in range(0, 6, 2)]

# ===== TOMA 8 · En 1907 la prensa ya se quejaba: un periodista se agarra la cabeza (b7) =====
s7, e7 = B[7], B[8]; R = lambda t: rel(s7, t)
T_GR = R(W(99))
grab = [{'t': 0, 'angle': -0.25}, {'t': T_GR, 'angle': -0.25}, {'t': T_GR + 0.35, 'angle': HAND_TO_HEAD}]
grab2 = [{'t': 0, 'angle': 0.25}, {'t': T_GR, 'angle': 0.25}, {'t': T_GR + 0.35, 'angle': -HAND_TO_HEAD}]
journo = group('s8-j-shake', 900, 1180, [person('s8-j', 0, 0, coat=LIGHT, arm_keys=grab, arm_reason='El periodista se agarra la cabeza con una mano',
                                                back_keys=grab2, back_reason='y con la otra')],
               pivotX=0, pivotY=210, keys=shake(T_GR + 0.4, T_GR + 1.4, 0.05, 0.12), motion=motion('actor', 'Sacude la cabeza, indignado'))
YD = [('1', 93), ('9', 94), ('0', None), ('7', 95)]
yd_t = [R(W(93)), R(W(94)), R(W(94)) + 0.35, R(W(95))]
ydig = [group(f's8-d{k}', -180 + 90 * k, -170, [text(f's8-d{k}-t', d, -32, -60, size=120, color=DARK), rect(f's8-d{k}-u', -34, 84, 68, 8, fill=GRAY, r=4)], keys=pop(yd_t[k], 0.2, 0.3),
              motion=motion('information', 'Aparece un dígito del año del diario')) for k, (d, _) in enumerate(YD)]
T_P8 = R(W(92))
cols8 = group('s8-cols', 0, 0, [path('s8-cols-s', sum((box_cmds(-250 + 260 * c, -40 + 50 * r, 230, 20) for c in range(2) for r in range(7)), []), fill=MID, stroke='none', lw=1)],
              keys=pop(R(W(97)), 0.2, 0.8), motion=motion('information', 'Se llenan las columnas: la prensa escribe'))
paper8 = group('s8-paper', 410, 800, [rect('s8-sheet', -300, -380, 600, 760, fill=LIGHT, r=8),
                                      text('s8-mast', 'LA PRENSA', -200, -360, size=64, color=DARK), rect('s8-rule', -270, -270, 540, 8, fill=GRAY, r=3),
                                      *ydig, cols8],
               keys=[{'t': 0, 'alpha': 0, 'y': 680}, {'t': T_P8, 'alpha': 0, 'y': 680}, {'t': T_P8 + 0.002, 'alpha': 1, 'y': 680}, {'t': T_P8 + 0.35, 'alpha': 1, 'y': 800}],
               motion=motion('prop', 'Cae otro diario, de 1907'))
lbl8 = group('s8-lbl', CX, 1320, [ctext('s8-lbl-t', '¡YA ES COSTUMBRE!', 0, 60, cx=0, color=WHITE), rect('s8-lbl-u', -330, 52, 660, 8, fill=GRAY, r=4)], keys=pop(R(W(103)), 0.25, 0.4),
             motion=motion('information', 'Rótulo de la queja: ya está arraigada'))
sh = {'start': s7, 'end': e7, 'layers': [
    group('s8-scene', 0, 0, [rect('s8-floor', 110, 1400, 980, 8, fill=MID, r=4), paper8, journo, lbl8])],
    'portrait': {'intent': 'A la izquierda un diario de 1907; a la derecha un periodista de cuerpo entero que se agarra la cabeza; abajo el rótulo de la queja.',
                 'background_ids': [],
                 'regions': [region('s8-r', 'actor', ['s8-scene'], *FULL, 'Diario entero, periodista de cuerpo entero y rótulo.')]},
    'b3_semantics': {'events': [
        ev('s8-paper-ev', 92, 'state_change', ['s8-paper'], W(92), W(92) + 0.35, 'Periodista solo', 'Diario LA PRENSA a su lado', 'Traer la prensa'),
        ev('s8-year', 94, 'state_change', [d['id'] for d in ydig], W(93), s7 + yd_t[-1] + 0.2, 'Diario sin año', 'Año 1907', 'Fechar la queja'),
        ev('s8-cols-ev', 97, 'state_change', ['s8-cols'], W(97), W(97) + 0.2, 'Diario sin texto', 'Columnas de texto', 'La prensa escribe'),
        ev('s8-grab', 100, 'action', ['s8-j-arm', 's8-j-arm2', 's8-j-shake'], W(99), s7 + T_GR + 1.4, 'Brazos abajo', 'Se agarra la cabeza con las dos manos y la sacude',
           'Mostrar la queja'),
        ev('s8-lbl-ev', 103, 'state_change', ['s8-lbl'], W(103), W(103) + 0.25, 'Sin rótulo', 'Rótulo ¡YA ES COSTUMBRE!', 'Lo arraigada que estaba')],
        'graphics': []}}
shots.append(sh)
sfx += [S(PAGE, W(92), 0.4)] + [S(TICK4, s7 + t, 0.22) for t in yd_t] + [S(TICK, W(97), 0.2), S(SWISH, W(99), 0.14), S(ERR, W(100) + 0.2, 0.26), S(CLICK, W(103), 0.24)]

# ===== TOMA 9 · La burla terminó siendo la tradición: familia de hoy con sus uvas (b8) =====
s8, e8 = B[8], B[9]; R = lambda t: rel(s8, t)
TY9 = 1290
T_UP = R(W(113))
up = [{'t': 0, 'angle': -1.0}, {'t': T_UP, 'angle': -1.0}, {'t': T_UP + 0.35, 'angle': -2.6}]
fam9 = []
for k, (x, fl, coat) in enumerate([(330, False, WHITE), (600, False, LIGHT), (870, True, WHITE)]):
    p = person(f's9-p{k}', x, 1330, s=0.75, flip=fl, coat=coat, arm_keys=up, arm_reason='Levanta sus uvas: ya es tradición', hand_item=hand_grapes(f's9-p{k}-hg'), legs=False)
    fam9.append(group(f's9-p{k}-in', 0, 0, [p], keys=pop(R(W(106)) + 0.12 * k, 0.25, 0.5), pivotX=x, pivotY=TY9, motion=motion('actor', 'Aparece otro integrante de la familia de hoy')))
plates9 = path('s9-plates', sum((box_cmds(x - 70, TY9 - 14, 140, 14) for x in (330, 600, 870)), []), fill=WHITE, stroke='none', lw=1)
burla = group('s9-burla', CX, 400, [rect('s9-burla-box', -270, -100, 540, 200, fill='none', stroke=GRAY, lineWidth=6, r=16), ctext('s9-burla-t', 'BURLA', 0, 130, cx=0, color=LIGHT)], keys=pop(R(W(108)), 0.25, 0.4),
              motion=motion('information', 'Aparece la palabra BURLA'))
strike = group('s9-strike', 360, 400, [rect('s9-strike-r', 0, -8, 480, 16, fill=WHITE, r=8)],
               keys=[{'t': 0, 'alpha': 0, 'scaleX': 0.05}, {'t': R(W(110)), 'alpha': 0, 'scaleX': 0.05}, {'t': R(W(110)) + 0.002, 'alpha': 1, 'scaleX': 0.05},
                     {'t': R(W(110)) + 0.3, 'alpha': 1, 'scaleX': 1}], pivotX=0, pivotY=0, motion=motion('information', 'Se tacha BURLA'))
trad = group('s9-trad', CX, 640, [ctext('s9-trad-t', 'TRADICIÓN', 0, 104, cx=0, color=WHITE), rect('s9-trad-u', -300, 66, 600, 10, fill=LIGHT, r=5)], keys=pop(R(W(113)), 0.25, 0.4),
             motion=motion('information', 'Aparece TRADICIÓN en su lugar'))
sh = {'start': s8, 'end': e8, 'layers': [
    group('s9-scene', 0, 0, [burla, strike, trad, *fam9, plates9,
                             rect('s9-table', 190, TY9, 820, 20, fill=LIGHT, r=4), rect('s9-cloth', 202, TY9 + 20, 796, 280, fill=GRAY, r=6)])],
    'portrait': {'intent': 'Arriba la palabra BURLA se tacha y aparece TRADICIÓN; abajo una familia de hoy a la mesa levanta sus uvas.',
                 'background_ids': [],
                 'regions': [region('s9-r', 'information', ['s9-scene'], *FULL, 'Las dos palabras, la mesa entera y las tres personas con sus uvas.')]},
    'b3_semantics': {'events': [
        ev('s9-family', 106, 'state_change', [f['id'] for f in fam9], W(106), W(106) + 0.24 + 0.25, 'Mesa vacía', 'Familia de hoy a la mesa', 'Llegar al presente'),
        ev('s9-burla-ev', 109, 'state_change', ['s9-burla'], W(108), W(108) + 0.25, 'Sin palabra', 'Palabra BURLA', 'Recordar el origen'),
        ev('s9-strike-ev', 110, 'state_change', ['s9-strike'], W(110), W(110) + 0.3, 'BURLA sin tachar', 'BURLA tachada', 'La burla terminó'),
        ev('s9-trad-ev', 113, 'state_change', ['s9-trad'], W(113), W(113) + 0.25, 'Sin reemplazo', 'TRADICIÓN debajo', 'Terminó siendo la tradición'),
        ev('s9-raise', 113, 'action', [f's9-p{k}-arm' for k in range(3)], W(113), W(113) + 0.35, 'Uvas apoyadas', 'Uvas en alto', 'La familia la celebra hoy')],
        'graphics': []}}
shots.append(sh)
sfx += [S(SWISH, W(106), 0.14), S(TICK4, W(108), 0.26), S(ERR, W(110), 0.22), S(GLASS, W(113), 0.3)]

# ===== TOMA 10 · Cierre: ¿en tu casa se comen las doce uvas? contador 1-12 en la esquina (b9) =====
s9, e9 = B[9], B[10]; R = lambda t: rel(s9, t)
T_C0 = R(W(114)); STEP = (R(W(120)) - T_C0) / 11
G10 = plate_grapes('s10-g', 520, 1260, T_C0, STEP, 'Aparece otra uva: se cuentan las doce')
dots = [group(f's10-c{k}', 870 + 44 * (k % 6), 290 + 50 * (k // 6), [ell(f's10-c{k}-e', -16, -16, 32, 32, fill=WHITE)], keys=pop(T_C0 + STEP * k, 0.12, 0.3),
              motion=motion('information', 'El contador de la esquina suma una uva')) for k in range(12)]
num = group('s10-num', 980, 450, [text('s10-num-t', '12', -56, -50, size=90, color=WHITE), rect('s10-num-u', -60, 52, 120, 8, fill=GRAY, r=4)], keys=pop(R(W(120)) + 0.1, 0.2, 0.3),
            motion=motion('information', 'El contador llega a doce'))
T_Q = R(W(121))
q_keys = [{'t': 0, 'alpha': 0, 'scaleX': 0.3, 'scaleY': 0.3}, {'t': T_Q, 'alpha': 0, 'scaleX': 0.3, 'scaleY': 0.3}, {'t': T_Q + 0.01, 'alpha': 1, 'scaleX': 0.3, 'scaleY': 0.3},
          {'t': T_Q + 0.3, 'alpha': 1, 'scaleX': 1, 'scaleY': 1}]
tq = T_Q + 0.3
while tq < R(e9) - 0.7:
    q_keys += [{'t': round(tq + 0.35, 3), 'alpha': 1}, {'t': round(tq + 0.36, 3), 'alpha': 0.25}, {'t': round(tq + 0.6, 3), 'alpha': 0.25}, {'t': round(tq + 0.61, 3), 'alpha': 1}]
    tq += 0.6
qmark = group('s10-q', 330, 560, [path('s10-q-hook', [['M', -45, -50], ['Q', -45, -110, 10, -110], ['Q', 60, -110, 60, -60], ['Q', 60, -20, 10, 0], ['L', 10, 40]], stroke=WHITE, lw=26),
                                  ell('s10-q-dot', -6, 66, 32, 32, fill=WHITE)], keys=q_keys,
              motion=motion('information', 'Un signo de pregunta parpadea: la pregunta al espectador'))
sh = {'start': s9, 'end': e9, 'layers': [
    stars('s10-stars', 24, (100, 700, 1100, 1600), 21),
    group('s10-scene', 0, 0, [
        rect('s10-box', 830, 240, 268, 290, fill='none', stroke=GRAY, lineWidth=6, r=16),
        *dots, num,
        ctext('s10-ask', '¿EN TU CASA?', 380, 64, color=LIGHT, cx=420, **{'from': R(W(114))}),
        qmark,
        ell('s10-plate', 200, 1250, 640, 120, fill=GRAY), ell('s10-plate-in', 260, 1268, 520, 80, fill=MID),
        *G10])],
    'portrait': {'intent': 'Vuelve el plato del principio: las doce uvas aparecen de a una mientras el contador de la esquina suma hasta 12; un signo de pregunta parpadea.',
                 'background_ids': ['s10-stars'],
                 'regions': [region('s10-r', 'information', ['s10-scene'], *FULL, 'Plato con las doce uvas, contador completo, pregunta y signo.')]},
    'b3_semantics': {'events': [
        ev('s10-count', 118, 'state_change', [g['id'] for g in G10] + [d['id'] for d in dots], W(114), W(120) + 0.15, 'Plato y contador vacíos',
           'Doce uvas en el plato y doce marcas en el contador', 'Contar las doce uvas'),
        ev('s10-twelve', 120, 'state_change', ['s10-num'], W(120) + 0.1, W(120) + 0.3, 'Contador sin número', 'Número 12', 'Las doce uvas'),
        ev('s10-ask-ev', 121, 'state_change', ['s10-q'], W(121), DUR - 0.05, 'Sin pregunta', 'Signo de pregunta que parpadea', 'Pasarle la pregunta al espectador')],
        'graphics': []}}
shots.append(sh)
sfx += [S(TICK, s9 + T_C0 + STEP * k, 0.14) for k in range(0, 12, 2)] + [S(GLASS, W(120) + 0.1, 0.28), S(TICK4, W(121), 0.3)]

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
        if l.get('id') == 's10-q': ks = []        # el parpadeo de la pregunta es a propósito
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
# Sin música por pedido explícito del usuario (docs/evidencia/usuario-sin-musica.md).
json.dump(project, open(OUT, 'w'), ensure_ascii=False, indent=1)
print(OUT, 'duración', DUR, 'tomas', len(shots), 'subtítulos', len(captions))
