#!/usr/bin/env python3
"""Proyecto B3 (TV retro), 9:16 nativo: "La bola de Año Nuevo se habría inspirado en un truco para barcos".
Armado a partir de plantillas/B3-build_project.py y del B3 aprobado de runs/2026-12-24/v1-B3: misma paleta, tipografía,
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
CUES = [(0, 1), (2, 4), (5, 6), (7, 9), (10, 12), (13, 17),
        (18, 19), (20, 22), (23, 27), (28, 29), (30, 32),
        (33, 35), (36, 37), (38, 39),
        (40, 42), (43, 45), (46, 48), (49, 50), (51, 54),
        (55, 59), (60, 62), (63, 64), (65, 68),
        (69, 71), (72, 75),
        (76, 78), (79, 80), (81, 83),
        (84, 85), (86, 87), (88, 91), (92, 95), (96, 98), (99, 100), (101, 104), (105, 107), (108, 111),
        (112, 114), (115, 117), (118, 119),
        (120, 122), (123, 127), (128, 130), (131, 133), (134, 135),
        (136, 137)]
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

# ---------- dibujos del tema ----------
def glass(id, x, y, s=1.0, fill=LIGHT):
    """Copa con la base en (x, y): cáliz, tallo y pie en un solo trazo relleno."""
    return group(id, x, y, [path(f'{id}-shape', [['M', -18, -62], ['L', 18, -62], ['Q', 18, -30, 0, -28], ['Q', -18, -30, -18, -62], ['Z'],
                                                 ['M', -3, -30], ['L', 3, -30], ['L', 3, -6], ['L', -3, -6], ['Z'],
                                                 ['M', -13, -8], ['L', 13, -8], ['L', 13, 0], ['L', -13, 0], ['Z']], fill=fill, stroke='none', lw=1)], scaleX=s, scaleY=s)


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
    if hat == 'gorra':
        ch += [path(f'{id}-cap', [['M', -50, -232], ['Q', 0, -296, 50, -232], ['Z']], fill=MID, stroke='none', lw=1), rect(f'{id}-cap-v', 20, -240, 62, 12, fill=MID, r=5)]
    elif hat:
        ch += [rect(f'{id}-hat-top', -34, -312, 68, 66, fill=MID, r=6), rect(f'{id}-hat-brim', -56, -252, 112, 12, fill=MID, r=5)]
    g = {}
    if arm_keys: g = {'keys': arm_keys, 'motion': motion('actor', arm_reason)}
    elif arm_angle is not None: g = {'angle': arm_angle}
    ch.append(group(f'{id}-arm', 40, -122, arm, pivotX=0, pivotY=0, **g))
    return group(id, x, y, mirror(ch) if flip else ch, scaleX=s, scaleY=s)

def ball(id, r, lamp_fill=WHITE, lamp_keys=None, n_lamps=14):
    """Bola de Año Nuevo centrada en (0, 0): cuerpo, costillas de hierro y lamparitas.
    lamp_keys(k) -> claves de la lamparita k (para encenderlas de a una)."""
    kids = [ell(f'{id}-body', -r, -r, 2 * r, 2 * r, fill=MID, stroke=LIGHT, lineWidth=max(4, r // 14)),
            path(f'{id}-ribs', [['M', -r * 0.92, -r * 0.4], ['L', r * 0.92, -r * 0.4], ['M', -r * 0.92, r * 0.4], ['L', r * 0.92, r * 0.4],
                                ['M', 0, -r], ['Q', -r * 0.75, 0, 0, r], ['M', 0, -r], ['Q', r * 0.75, 0, 0, r]], stroke=GRAY, lw=max(3, r // 18))]
    rr = random.Random(len(id))
    pts = [(0.0, -0.7), (-0.45, -0.55), (0.45, -0.55), (-0.75, -0.15), (-0.25, -0.15), (0.25, -0.15), (0.75, -0.15),
           (-0.7, 0.25), (-0.2, 0.25), (0.2, 0.25), (0.7, 0.25), (-0.4, 0.62), (0.0, 0.7), (0.4, 0.62)][:n_lamps]
    d = max(8, r * 0.17)
    for k, (u, v) in enumerate(pts):
        lamp = ell(f'{id}-l{k}', u * r - d / 2, v * r - d / 2, d, d, fill=lamp_fill)
        if lamp_keys: kids.append(group(f'{id}-lg{k}', 0, 0, [lamp], keys=lamp_keys(k), motion=motion('information', 'Se enciende otra lamparita')))
        else: kids.append(lamp)
    return kids

def ship(id, s=1.0):
    """Barco de vela con la quilla en (0, 0)."""
    return [path(f'{id}-hull', [['M', -160 * s, -64 * s], ['L', 160 * s, -64 * s], ['L', 118 * s, 0], ['L', -118 * s, 0], ['Z']], fill=GRAY, stroke='none', lw=1),
            rect(f'{id}-mast', -6 * s, -280 * s, 12 * s, 218 * s, fill=LIGHT, r=3),
            path(f'{id}-sail', [['M', 10 * s, -270 * s], ['L', 10 * s, -84 * s], ['L', 130 * s, -84 * s], ['Z'],
                                ['M', -10 * s, -240 * s], ['L', -10 * s, -84 * s], ['L', -110 * s, -84 * s], ['Z']], fill=WHITE, stroke='none', lw=1),
            path(f'{id}-flag', [['M', 0, -280 * s], ['L', 44 * s, -266 * s], ['L', 0, -252 * s], ['Z']], fill=RED, stroke='none', lw=1)]

def waves(id, x0, x1, y, amp=12, step=80, color=GRAY):
    cmds = [['M', x0, y]]; x = x0; up = True
    while x + step <= x1:
        cmds.append(['Q', x + step / 2, y - amp if up else y + amp, x + step, y]); x += step; up = not up
    return path(id, cmds, stroke=color, lw=8)

def burst(id, cx, cy, r, t_on, t_off, reason):
    """Fuego artificial: rayos + centro; aparece en t_on y se apaga en t_off."""
    cmds = []
    for k in range(10):
        a = k * math.pi / 5
        cmds += [['M', math.cos(a) * r * 0.3, math.sin(a) * r * 0.3], ['L', math.cos(a) * r, math.sin(a) * r]]
    kids = [path(f'{id}-rays', cmds, stroke=WHITE if r > 100 else LIGHT, lw=10),
            path(f'{id}-tips', sum((circle_cmds(math.cos(k * math.pi / 5 + 0.3) * r * 1.12, math.sin(k * math.pi / 5 + 0.3) * r * 1.12, 8) for k in range(10)), []), fill=LIGHT, stroke='none', lw=1),
            ell(f'{id}-core', -14, -14, 28, 28, fill=WHITE)]
    ks = pop(t_on, 0.3, 0.2) + [{'t': t_off, 'alpha': 1, 'scaleX': 1, 'scaleY': 1}, {'t': t_off + 0.22, 'alpha': 1, 'scaleX': 0.2, 'scaleY': 0.2}, {'t': t_off + 0.23, 'alpha': 0, 'scaleX': 0.2, 'scaleY': 0.2}]
    return group(id, cx, cy, kids, keys=ks, motion=motion('prop', reason))

def qmark_kids(id, color=WHITE, lw=26):
    return [path(f'{id}-hook', [['M', -45, -50], ['Q', -45, -110, 10, -110], ['Q', 60, -110, 60, -60], ['Q', 60, -20, 10, 0], ['L', 10, 40]], stroke=color, lw=lw),
            ell(f'{id}-dot', -6, 66, 32, 32, fill=color)]

def clock(id, r, mkeys, reason, hour_angle=0.0):
    minute = group(f'{id}-min', 0, 0, [rect(f'{id}-min-r', -6, -r * 0.82, 12, r * 0.82 + 6, fill=DARK, r=6)], keys=mkeys, motion=motion('information', reason))
    ticks = sum(([['M', math.sin(k * math.pi / 6) * r * 0.78, -math.cos(k * math.pi / 6) * r * 0.78], ['L', math.sin(k * math.pi / 6) * r * 0.9, -math.cos(k * math.pi / 6) * r * 0.9]] for k in range(12)), [])
    return [ell(f'{id}-face', -r, -r, 2 * r, 2 * r, fill=LIGHT, stroke=WHITE, lineWidth=10), path(f'{id}-ticks', ticks, stroke=MID, lw=6),
            group(f'{id}-hr', 0, 0, [rect(f'{id}-hr-r', -7, -r * 0.5, 14, r * 0.5 + 6, fill=DARK, r=6)], angle=hour_angle), minute,
            ell(f'{id}-pin', -10, -10, 20, 20, fill=DARK)]

def label(id, s, cx, cy, size, t, reason, color=WHITE, frame=False, ul=True):
    """Rótulo grande (se lee en el celular) con subrayado o marco dibujado; aparece en t."""
    wd = len(s) * size * 0.66
    kids = [ctext(f'{id}-t', s, 0, size, cx=0, color=color)]
    if frame: kids.insert(0, rect(f'{id}-box', -wd / 2 - 34, -size * 0.8, wd + 68, size * 1.5, fill='none', stroke=GRAY, lineWidth=7, r=14))
    elif ul: kids.append(rect(f'{id}-u', -wd / 2, size * 0.62, wd, 10, fill=GRAY, r=5))
    if t is None: return group(id, cx, cy, kids)
    return group(id, cx, cy, kids, keys=pop(t, 0.25, 0.4), motion=motion('information', reason))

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

# Límites de toma: al inicio de cada frase (beat) del guion; b2 y b3 (fuegos que se apagan) comparten toma
B = [0, W(18) - 0.12, W(40) - 0.12, W(55) - 0.12, W(69) - 0.12, W(76) - 0.12, W(84) - 0.12, W(112) - 0.12, W(120) - 0.12, W(136) - 0.12, DUR]
B = [round(b, 3) for b in B]
rel = lambda shot_start, t: round(t - shot_start, 3)
CX = 600
FULL = (90, 190, 1030, 1480)
HAND_TO_HEAD = -3.05

# ===== TOMA 1 · Gancho: la bola de Año Nuevo baja por el mástil del edificio; recuadro con un barco (b1) =====
s0, e0 = B[0], B[1]; R = lambda t: rel(s0, t)
T_D0, T_D1 = R(W(3)), R(W(6)) + 0.3
ball1 = group('s1-ball', 350, 0, ball('s1-b', 62), keys=[{'t': 0, 'y': 520}, {'t': T_D0, 'y': 520}, {'t': T_D1, 'y': 700}],
              motion=motion('prop', 'La bola iluminada baja por el mástil'))
bldg1 = [rect('s1-bl-body', 180, 790, 340, 830, fill=GRAY, r=4), rect('s1-bl-cap', 160, 762, 380, 34, fill=LIGHT, r=6),
         path('s1-bl-wins', sum((box_cmds(212 + 78 * c, 850 + 120 * r, 42, 70) for c in range(4) for r in range(6)), []), fill=MID, stroke='none', lw=1),
         rect('s1-mast', 343, 440, 14, 324, fill=LIGHT, r=4)]
T_IN = R(W(15))
inset = group('s1-inset', 0, 0, [rect('s1-in-box', 620, 960, 470, 400, fill=PANEL, stroke=LIGHT, lineWidth=8, r=18),
                                 group('s1-in-ship', 855, 1290, ship('s1-sh', 0.8), keys=shake(T_IN + 0.35, R(e0) - 0.05, 0.05, 0.22),
                                       pivotX=0, pivotY=0, motion=motion('prop', 'El barco se mece en el agua')),
                                 waves('s1-in-wave', 650, 1060, 1300, 10, 70, LIGHT)],
              keys=pop(T_IN, 0.3, 0.4), pivotX=855, pivotY=1160, motion=motion('information', 'Aparece un recuadro con un barco: el truco para barcos'))
sh = {'start': s0, 'end': e0, 'layers': [
    stars('s1-stars', 30, (100, 220, 1100, 1600), 11),
    group('s1-scene', 0, 0, [*bldg1, ball1,
                             label('s1-title', 'AÑO NUEVO', 640, 290, 112, R(W(5)), 'Rótulo AÑO NUEVO'),
                             label('s1-ny', 'NUEVA YORK', 830, 560, 80, R(W(8)), 'Rótulo del lugar', color=LIGHT),
                             inset])],
    'portrait': {'intent': 'Desde el primer cuadro: edificio con mástil y la bola iluminada arriba; la bola baja, arriba AÑO NUEVO y NUEVA YORK, y a la derecha un recuadro con un barco.',
                 'background_ids': ['s1-stars'],
                 'regions': [region('s1-r', 'prop', ['s1-scene'], *FULL, 'Edificio entero con el mástil, la bola, rótulos y el recuadro del barco.')]},
    'b3_semantics': {'events': [
        ev('s1-drop', 3, 'action', ['s1-ball'], W(3), s0 + T_D1, 'Bola arriba del mástil', 'Bola más abajo en el mástil', 'Mostrar la bola que baja cada Año Nuevo'),
        ev('s1-title-ev', 5, 'state_change', ['s1-title'], W(5), W(5) + 0.25, 'Sin rótulo', 'AÑO NUEVO', 'Nombrar la fiesta'),
        ev('s1-ny-ev', 8, 'state_change', ['s1-ny'], W(8), W(8) + 0.25, 'Sin lugar', 'NUEVA YORK', 'Ubicar la bola'),
        ev('s1-inset-ev', 15, 'state_change', ['s1-inset'], W(15), e0 - 0.05, 'Sin barco', 'Recuadro con un barco que se mece', 'Anunciar el truco para barcos')],
        'graphics': []}}
shots.append(sh)
sfx += [S(SWISH, W(3), 0.14), S(TICK4, W(5), 0.26), S(CLICK, W(8), 0.22), S(DROP, W(15), 0.24)]

# ===== TOMA 2 · 1905: el dueño de un diario festeja su edificio con fuegos; se apagan y se rasca la cabeza (b2 + b3) =====
s1, e1 = B[1], B[2]; R = lambda t: rel(s1, t)
T_PT, T_SC = R(W(20)), R(W(39))
y1905 = label('s2-year', '1905', 330, 450, 120, R(W(18)), 'Rótulo del año', frame=True)
y1905['keys'] += [{'t': R(W(38)) - 0.01, 'alpha': 1, 'scaleX': 1, 'scaleY': 1}, {'t': R(W(38)), 'alpha': 0, 'scaleX': 1, 'scaleY': 1}]
arm2 = [{'t': 0, 'angle': -0.2}, {'t': T_PT, 'angle': -0.2}, {'t': T_PT + 0.35, 'angle': -2.4}, {'t': T_SC, 'angle': -2.4}, {'t': T_SC + 0.3, 'angle': HAND_TO_HEAD}]
tt = T_SC + 0.3; sg = 1
while tt + 0.15 < R(e1) - 0.05:
    tt += 0.15; arm2.append({'t': round(tt, 3), 'angle': HAND_TO_HEAD + 0.1 * sg}); sg = -sg
owner = person('s2-p', 330, 1350, coat=LIGHT, hat=True, arm_keys=arm2, arm_reason='Señala su edificio nuevo y, cuando se apagan los fuegos, se rasca la cabeza')
paper2 = group('s2-paper', 230, 1330, [rect('s2-paper-s', -130, -90, 260, 180, fill=WHITE, stroke=MID, lineWidth=5, r=6),
                                      text('s2-paper-t', 'DIARIO', -112, -84, size=60, color=DARK),
                                      path('s2-paper-l', sum((box_cmds(-108, 6 + 26 * k, 216, 10) for k in range(3)), []), fill=MID, stroke='none', lw=1)],
               keys=pop(R(W(27)), 0.25, 0.4), motion=motion('prop', 'En la mano le aparece su diario: es el dueño de un diario'))
bldg2 = [rect('s2-bl-body', 640, 850, 360, 710, fill=GRAY, r=4), rect('s2-bl-cap', 620, 822, 400, 34, fill=LIGHT, r=6),
         path('s2-bl-wins', sum((box_cmds(670 + 80 * c, 900 + 120 * r, 44, 72) for c in range(4) for r in range(5)), []), fill=MID, stroke='none', lw=1)]
T_F = [R(W(29)), R(W(30)) + 0.1, R(W(31))]
T_O = [R(W(36)), R(W(37)), R(W(39))]
fires = [burst('s2-f0', 760, 600, 130, T_F[0], T_O[0], 'Estalla un fuego artificial sobre la azotea y después se apaga'),
         burst('s2-f1', 950, 400, 105, T_F[1], T_O[1], 'Estalla otro fuego y después se apaga'),
         burst('s2-f2', 590, 360, 95, T_F[2], T_O[2], 'Estalla un tercer fuego y después se apaga')]
q2 = group('s2-q', 480, 1000, qmark_kids('s2-qk', LIGHT, 22), keys=pop(T_SC + 0.35, 0.25, 0.3),
           motion=motion('information', 'Signo de duda sobre su cabeza'))
q2['keys'] = [dict(k, scaleX=round(k.get('scaleX', 1) * 0.9, 4), scaleY=round(k.get('scaleY', 1) * 0.9, 4)) for k in q2['keys']]
sh = {'start': s1, 'end': e1, 'layers': [
    stars('s2-stars', 26, (100, 220, 1100, 800), 12),
    group('s2-scene', 0, 0, [rect('s2-floor', 110, 1560, 980, 8, fill=MID, r=4), *bldg2, *fires,
                             y1905, label('s2-year7', '1907', 330, 450, 120, R(W(38)), 'El año pasa a 1907: los fuegos siguieron unos años', frame=True),
                             owner, paper2, q2])],
    'portrait': {'intent': 'A la izquierda el dueño con galera y su diario señala su edificio nuevo; sobre la azotea estallan tres fuegos que después se apagan y él se rasca la cabeza.',
                 'background_ids': ['s2-stars'],
                 'regions': [region('s2-r', 'actor', ['s2-scene'], *FULL, 'Persona de cuerpo entero, edificio entero, los fuegos y el rótulo 1905.')]},
    'b3_semantics': {'events': [
        ev('s2-year-ev', 18, 'state_change', ['s2-year'], W(18), W(18) + 0.25, 'Sin fecha', 'Año 1905', 'Fechar el festejo'),
        ev('s2-point', 21, 'action', ['s2-p-arm'], W(20), W(20) + 0.35, 'Brazo abajo', 'Señala su edificio nuevo', 'Su edificio nuevo'),
        ev('s2-paper-ev', 27, 'state_change', ['s2-paper'], W(27), W(27) + 0.25, 'Mano vacía', 'Diario en la mano', 'Es el dueño de un diario'),
        ev('s2-fire', 29, 'state_change', [f['id'] for f in fires], W(29), W(31) + 0.3, 'Cielo oscuro', 'Tres fuegos sobre la azotea', 'Lanzó fuegos artificiales desde ahí'),
        ev('s2-out', 38, 'state_change', [f['id'] for f in fires] + ['s2-year', 's2-year7'], W(36), W(39) + 0.22, 'Tres fuegos encendidos y 1905', 'Cielo oscuro otra vez y 1907', 'Los fuegos solo duraron unos años'),
        ev('s2-scratch', 39, 'action', ['s2-p-arm', 's2-q'], W(39), e1 - 0.05, 'Señalando el edificio', 'Se rasca la cabeza con un signo de duda', 'Se quedó sin festejo')],
        'graphics': []}}
shots.append(sh)
sfx += [S(TICK4, W(18), 0.26), S(SWISH, W(20), 0.13), S(PAGE, W(27), 0.35)] + [S(DROP, s1 + t, 0.3) for t in T_F] + [S(TICK4, W(38), 0.22), S(ERR, W(39), 0.2), S(TICK, W(39) + 0.35, 0.22)]

# ===== TOMA 3 · Taller, 31 de diciembre de 1907: el herrero arma la bola de hierro y madera (b4) =====
s2, e2 = B[2], B[3]; R = lambda t: rel(s2, t)
PY = 1250; BCX, BCY, BR = 780, 1191, 200
HITS = [R(W(46)), R(W(48)), R(W(50)), R(W(52)), R(W(54))]
hk = [{'t': 0, 'angle': -0.35}, {'t': round(HITS[0] - 0.5, 3), 'angle': -0.35}, {'t': round(HITS[0] - 0.12, 3), 'angle': -2.5}, {'t': HITS[0], 'angle': -1.3}]
for h in HITS[1:]: hk += [{'t': round(h - 0.28, 3), 'angle': -1.3}, {'t': round(h - 0.12, 3), 'angle': -2.5}, {'t': h, 'angle': -1.3}]
hammer = [path('s3-ham-h', [['M', 0, 120], ['L', 0, 212]], stroke=GRAY, lw=14), rect('s3-ham-k', -36, 204, 72, 36, fill=LIGHT, r=6)]
smith = person('s3-p', 330, PY, coat=GRAY, arm_keys=hk, arm_reason='El herrero golpea con el martillo el armazón de la bola', hand_item=hammer)
apron = rect('s3-apron', 330 - 40, PY - 110, 80, 170, fill=MID, r=10)
piece = lambda pid, kids, t, why: group(pid, BCX, BCY, kids, keys=pop(t, 0.15, 0.85), motion=motion('prop', why))
pieces = [piece('s3-wood', [ell('s3-wood-e', -BR + 10, -BR + 10, 2 * BR - 20, 2 * BR - 20, fill='#4a4e55'),
                            path('s3-wood-l', [['M', -150, -110], ['L', 150, -110], ['M', -188, -40], ['L', 188, -40], ['M', -188, 40], ['L', 188, 40], ['M', -150, 110], ['L', 150, 110]], stroke=GRAY, lw=10)],
                HITS[4], 'Se suman las tablas de madera'),
          piece('s3-ring', [ell('s3-ring-e', -BR, -BR, 2 * BR, 2 * BR, fill='none', stroke=LIGHT, lineWidth=14)], HITS[0], 'Primer golpe: aparece el aro de hierro'),
          piece('s3-mer', [path('s3-mer-p', [['M', 0, -BR], ['Q', -150, 0, 0, BR], ['M', 0, -BR], ['Q', 150, 0, 0, BR], ['M', 0, -BR], ['L', 0, BR]], stroke=LIGHT, lw=12)],
                HITS[1], 'Segundo golpe: se suman las varillas verticales'),
          piece('s3-lat', [path('s3-lat-p', [['M', -BR + 6, 0], ['L', BR - 6, 0], ['M', -172, -100], ['L', 172, -100], ['M', -172, 100], ['L', 172, 100]], stroke=LIGHT, lw=12)],
                HITS[2], 'Tercer golpe: las varillas horizontales cierran la bola')]
stand = [rect('s3-stand', BCX - 30, BCY + BR - 6, 60, 1460 - BCY - BR + 6, fill=MID, r=4), rect('s3-stand-b', BCX - 110, 1440, 220, 20, fill=MID, r=4)]
T_FL = R(W(43))
T_TEAR = R(W(44))
cal_old = group('s3-cal-old', 0, -124, [rect('s3-co-bg', -196, 0, 392, 282, fill=WHITE, r=8), ctext('s3-co-d', '31 DIC', 94, 70, cx=0, color=DARK),
                                        ctext('s3-co-y', '1907', 204, 110, cx=0, color=DARK)],
                keys=[{'t': 0, 'scaleY': 1, 'alpha': 1}, {'t': T_TEAR, 'scaleY': 1, 'alpha': 1}, {'t': R(W(45)), 'scaleY': 0.1, 'alpha': 1}, {'t': R(W(45)) + 0.01, 'scaleY': 0.1, 'alpha': 0}],
                pivotX=0, pivotY=0, motion=motion('information', 'Se arranca la hoja del 31 de diciembre de 1907'))
cal_new = group('s3-cal-new', 0, 0, [ctext('s3-cn-d', '1 ENE', -30, 70, cx=0, color=RED), ctext('s3-cn-y', '1908', 80, 110, cx=0, color=DARK)],
                keys=pop(R(W(45)), 0.2, 0.7), motion=motion('information', 'La hoja del calendario pasa a 1908'))
cal = group('s3-cal', 860, 440, [rect('s3-cal-s', -200, -170, 400, 330, fill=LIGHT, r=12), rect('s3-cal-top', -200, -170, 400, 46, fill=GRAY, r=12),
                                 cal_new, cal_old])
sh = {'start': s2, 'end': e2, 'layers': [
    group('s3-scene', 0, 0, [rect('s3-floor', 110, 1460, 980, 8, fill=MID, r=4), cal, *stand, *pieces, smith, apron,
                             label('s3-iron', 'HIERRO', 330, 700, 80, HITS[3], 'Rótulo: la bola es de hierro', color=LIGHT),
                             label('s3-woodl', 'MADERA', 780, 1560, 72, HITS[4], 'Rótulo: y de madera', color=LIGHT)])],
    'portrait': {'intent': 'Taller: arriba el calendario del 31 de diciembre de 1907 que pasa a 1908; abajo el herrero con su martillo arma, golpe a golpe, el armazón de la bola.',
                 'background_ids': [],
                 'regions': [region('s3-r', 'contact', ['s3-scene'], *FULL, 'Calendario, herrero de cuerpo entero, martillo tocando el aro y la bola entera con sus rótulos.')]},
    'b3_semantics': {'events': [
        ev('s3-cal-ev', 44, 'state_change', ['s3-cal-old', 's3-cal-new'], W(44), W(45) + 0.2, 'Hoja 31 DIC 1907', 'Hoja 1 ENE 1908', 'Para recibir mil novecientos ocho'),
        ev('s3-hit', 46, 'action', ['s3-p-arm'], W(46) - 0.5, W(54), 'Martillo apoyado', 'Cinco martillazos sobre el armazón', 'Probó algo raro: construir una bola'),
        ev('s3-build', 50, 'state_change', ['s3-ring', 's3-mer', 's3-lat', 's3-wood'], W(46), W(54) + 0.15, 'Base vacía', 'Bola de varillas de hierro y tablas de madera', 'Una bola de hierro y madera'),
        ev('s3-iron-ev', 52, 'state_change', ['s3-iron'], W(52), W(52) + 0.25, 'Sin rótulo', 'HIERRO', 'Material de hierro'),
        ev('s3-wood-ev', 54, 'state_change', ['s3-woodl'], W(54), W(54) + 0.25, 'Sin rótulo', 'MADERA', 'Y madera')],
        'graphics': []}}
shots.append(sh)
sfx += [S(PAGE, W(44), 0.35), S(TICK4, W(45), 0.24)] + [S(BELL, s2 + h, 0.12) for h in HITS] + [S(CLICK, W(52) + 0.05, 0.2)]

# ===== TOMA 4 · Diagrama: 1,5 m, más de 300 kg y cien lamparitas (b5) =====
s3, e3 = B[3], B[4]; R = lambda t: rel(s3, t)
L0, L1 = R(W(66)), R(W(68)) + 0.35
ball4 = group('s4-ball', 400, 1050, ball('s4-b', 190, lamp_fill=DARK, n_lamps=14) +
              [group('s4-lit', 0, 0, ball('s4-bl', 190, lamp_fill=WHITE, lamp_keys=lambda k: pop(L0 + (L1 - L0) * k / 13, 0.1, 0.4))[2:])])
pointer = person('s4-p', 830, 1290, coat=LIGHT, flip=True,
                 arm_keys=[{'t': 0, 'angle': -0.2}, {'t': R(W(55)), 'angle': -0.2}, {'t': R(W(55)) + 0.35, 'angle': -1.45}],
                 arm_reason='La persona señala la bola: mide casi lo mismo que ella')
brk = group('s4-brk', 150, 1240, [path('s4-brk-p', [['M', -24, -380], ['L', 24, -380], ['M', 0, -380], ['L', 0, 0], ['M', -24, 0], ['L', 24, 0]], stroke=WHITE, lw=8)],
            keys=grow_up(R(W(56)), 0.35), pivotX=0, pivotY=0, motion=motion('information', 'La regla marca la altura de la bola'))
needle = group('s4-needle', 400, 1415, [rect('s4-needle-r', -5, -54, 10, 60, fill=RED, r=4)],
               keys=[{'t': 0, 'angle': -1.2}, {'t': R(W(60)), 'angle': -1.2}, {'t': R(W(63)) + 0.3, 'angle': 1.15}], motion=motion('information', 'La aguja de la balanza sube hasta el tope'))
scale4 = [rect('s4-plat', 170, 1240, 460, 26, fill=LIGHT, r=6), rect('s4-col', 385, 1266, 30, 70, fill=MID), rect('s4-base', 230, 1330, 340, 170, fill=GRAY, r=10),
          ell('s4-dial', 338, 1353, 124, 124, fill=LIGHT, stroke=WHITE, lineWidth=6), needle]
bulb = group('s4-bulb', 0, 0, [ell('s4-bulb-g', 640, 700, 90, 90, fill=WHITE), rect('s4-bulb-b', 663, 784, 44, 34, fill=GRAY, r=4)])
hundred = group('s4-100', 0, 0, [bulb, text('s4-100-t', '100', 750, 690, size=110, color=WHITE), rect('s4-100-u', 750, 830, 210, 10, fill=GRAY, r=5)],
                keys=pop(R(W(67)), 0.25, 0.4), pivotX=800, pivotY=760, motion=motion('information', 'Cien lamparitas'))
sh = {'start': s3, 'end': e3, 'layers': [
    group('s4-scene', 0, 0, [rect('s4-floor', 110, 1500, 980, 8, fill=MID, r=4), *scale4, ball4, pointer, brk,
                             label('s4-m', '1,5 M', 330, 780, 88, R(W(57)), 'La medida: un metro y medio'),
                             label('s4-kg', '+300 KG', 400, 1590, 80, R(W(64)), 'El peso: más de trescientos kilos'),
                             hundred])],
    'portrait': {'intent': 'Diagrama: la bola sobre una balanza junto a una persona para la escala; la regla marca 1,5 M, la aguja sube a +300 KG y las lamparitas se encienden hasta 100.',
                 'background_ids': [],
                 'regions': [region('s4-r', 'information', ['s4-scene'], *FULL, 'Bola, balanza con su aguja, persona de cuerpo entero, regla y los tres rótulos.')]},
    'b3_semantics': {'events': [
        ev('s4-point-ev', 55, 'action', ['s4-p-arm'], W(55), W(55) + 0.35, 'Brazo abajo', 'Señala la bola', 'Presentar la bola junto a una persona'),
        ev('s4-size', 57, 'state_change', ['s4-brk', 's4-m'], W(56), W(57) + 0.25, 'Sin medida', 'Regla y rótulo 1,5 M', 'Medía un metro y medio'),
        ev('s4-weigh', 63, 'action', ['s4-needle', 's4-kg'], W(60), W(64) + 0.25, 'Aguja en cero', 'Aguja al tope y +300 KG', 'Pesaba más de trescientos kilos'),
        ev('s4-lamps', 67, 'state_change', ['s4-lit', 's4-100'], W(66), s3 + L1 + 0.1, 'Lamparitas apagadas', 'Lamparitas encendidas y el número 100', 'Tenía cien lamparitas')],
        'graphics': []}}
shots.append(sh)
sfx += [S(SWISH, W(55), 0.12), S(TICK, W(56), 0.22), S(TICK4, W(57), 0.24), S(CLICK, W(60), 0.2), S(DROP, W(63) + 0.3, 0.26), S(TICK4, W(64), 0.24)] + \
       [S(TICK, s3 + L0 + (L1 - L0) * k / 13, 0.12) for k in range(0, 14, 3)] + [S(GLASS, W(67), 0.28)]

# ===== TOMA 5 · A la medianoche bajó por el mástil (b6) =====
s4, e4 = B[4], B[5]; R = lambda t: rel(s4, t)
T_B0, T_B1 = R(W(72)), R(W(75)) + 0.4
ball5 = group('s5-ball', 600, 0, ball('s5-b', 64), keys=[{'t': 0, 'y': 480}, {'t': T_B0, 'y': 480}, {'t': T_B1, 'y': 916}],
              motion=motion('prop', 'La bola baja por el mástil'))
clk5 = group('s5-clock', 250, 560, clock('s5-c', 130, [{'t': 0, 'angle': -1.0}, {'t': R(W(69)), 'angle': -1.0}, {'t': R(W(71)) + 0.3, 'angle': 0}],
                                          'La aguja del reloj llega a las doce'))
sh = {'start': s4, 'end': e4, 'layers': [
    stars('s5-stars', 30, (100, 220, 1100, 960), 15),
    group('s5-scene', 0, 0, [rect('s5-bl-body', 420, 1010, 360, 650, fill=GRAY, r=4), rect('s5-bl-cap', 400, 980, 400, 34, fill=LIGHT, r=6),
                             path('s5-bl-wins', sum((box_cmds(450 + 80 * c, 1060 + 120 * r, 44, 72) for c in range(4) for r in range(5)), []), fill=MID, stroke='none', lw=1),
                             rect('s5-mast', 593, 400, 14, 582, fill=LIGHT, r=4), ball5, clk5])],
    'portrait': {'intent': 'De noche, el edificio con su mástil largo; el reloj de la izquierda llega a las doce y la bola iluminada baja hasta la azotea.',
                 'background_ids': ['s5-stars'],
                 'regions': [region('s5-r', 'prop', ['s5-scene'], *FULL, 'Reloj entero, mástil completo con la bola y el edificio.')]},
    'b3_semantics': {'events': [
        ev('s5-midnight', 71, 'action', ['s5-c-min'], W(69), W(71) + 0.3, 'Aguja antes de las doce', 'Aguja en las doce', 'A la medianoche'),
        ev('s5-drop', 72, 'action', ['s5-ball'], W(72), s4 + T_B1, 'Bola arriba del mástil', 'Bola abajo, sobre la azotea', 'Bajó por un mástil')],
        'graphics': []}}
shots.append(sh)
sfx += [S(TICK4, W(71) + 0.3, 0.26), S(SWISH, W(72), 0.15), S(BELL, s4 + T_B1, 0.26)]

# ===== TOMA 6 · ¿Y la idea? Venía de los puertos: entra un barco de vela (b7) =====
s5, e5 = B[5], B[6]; R = lambda t: rel(s5, t)
T_S0, T_S1 = R(W(79)), R(W(83)) + 0.4
q6 = group('s6-q', 600, 560, qmark_kids('s6-qk', WHITE, 26), keys=pop(R(W(76)), 0.25, 0.3), motion=motion('information', 'Gran signo de pregunta: ¿y la idea?'))
ship6 = group('s6-ship', 0, 1470, [group('s6-rock', 0, 0, ship('s6-sh', 1.4), keys=shake(T_S0, R(e5) - 0.05, 0.04, 0.25), pivotX=0, pivotY=0,
                                         motion=motion('prop', 'El barco se mece'))],
              keys=[{'t': 0, 'alpha': 0, 'x': 870}, {'t': T_S0, 'alpha': 0, 'x': 870}, {'t': T_S0 + 0.002, 'alpha': 1, 'x': 870}, {'t': T_S1, 'alpha': 1, 'x': 660}],
              motion=motion('actor', 'Un barco de vela entra al puerto'))
sh = {'start': s5, 'end': e5, 'layers': [
    group('s6-scene', 0, 0, [group('s6-oldball', 300, 560, ball('s6-ob', 96)), q6,
                             rect('s6-pier', 110, 1380, 260, 40, fill=GRAY, r=4), rect('s6-pier-p', 150, 1420, 20, 120, fill=MID), rect('s6-pier-p2', 310, 1420, 20, 120, fill=MID),
                             ship6, rect('s6-water', 110, 1470, 980, 60, fill=MID, r=4), waves('s6-wave', 120, 1080, 1470, 12, 80, LIGHT),
                             label('s6-port', 'PUERTO', 640, 900, 96, R(W(83)), 'Rótulo: la idea venía del puerto')])],
    'portrait': {'intent': 'Arriba la bola de Año Nuevo y un gran signo de pregunta; abajo el agua de un puerto con su muelle, entra un barco de vela y aparece PUERTO.',
                 'background_ids': [],
                 'regions': [region('s6-r', 'actor', ['s6-scene'], *FULL, 'Bola y pregunta arriba; muelle, agua y el barco entero abajo.')]},
    'b3_semantics': {'events': [
        ev('s6-q-ev', 77, 'state_change', ['s6-q'], W(76), W(76) + 0.25, 'Bola sola', 'Signo de pregunta al lado', '¿Y la idea?'),
        ev('s6-ship-ev', 81, 'action', ['s6-ship', 's6-rock'], W(79), s5 + T_S1, 'Puerto vacío', 'El barco llegó al puerto', 'Venía de los puertos'),
        ev('s6-port-ev', 83, 'state_change', ['s6-port'], W(83), W(83) + 0.25, 'Sin rótulo', 'PUERTO', 'Nombrar el lugar')],
        'graphics': []}}
shots.append(sh)
sfx += [S(TICK4, W(76), 0.26), S(SWISH, W(79), 0.16), S(CLICK, W(83), 0.22)]

# ===== TOMA 7 · 1818 se inventó la señal (un plano); 1833 Greenwich ya dejaba caer una bola todos los días (b8) =====
s6, e6 = B[6], B[7]; R = lambda t: rel(s6, t)
T_BP, T_BPB, T_33 = R(W(89)), R(W(91)), R(W(96))
YD = ['1', '8', '1', '8']
yd_t = [R(W(85)), R(W(86)), R(W(86)) + 0.35, R(W(87))]
ydig = [group(f's7-d{k}', 690 + 105 * k, 400, [text(f's7-d{k}-t', d, -40, -70, size=140, color=WHITE), rect(f's7-d{k}-u', -42, 104, 84, 10, fill=GRAY, r=5)],
              keys=pop(yd_t[k], 0.2, 0.3) + ([{'t': T_33 - 0.01, 'alpha': 1, 'scaleX': 1, 'scaleY': 1}, {'t': T_33, 'alpha': 0, 'scaleX': 1, 'scaleY': 1}] if k >= 2 else []),
              motion=motion('information', 'Aparece un dígito del año')) for k, d in enumerate(YD)]
n33_t = [T_33, R(W(98))]
n33 = [group(f's7-n{k}', 690 + 105 * (k + 2), 400, [text(f's7-n{k}-t', '3', -40, -70, size=140, color=WHITE), rect(f's7-n{k}-u', -42, 104, 84, 10, fill=LIGHT, r=5)],
             keys=pop(n33_t[k], 0.2, 0.3), motion=motion('information', 'El año pasa a 1833')) for k in range(2)]
bp_sketch = group('s7-bp-sk', 0, 0, [path('s7-bp-pole', [['M', 0, 150], ['L', 0, -170], ['M', -40, -170], ['L', 40, -170]], stroke=WHITE, lw=6),
                                     path('s7-bp-ball', circle_cmds(0, -110, 44), stroke=WHITE, lw=6),
                                     path('s7-bp-arrow', [['M', 90, -130], ['L', 90, 40], ['M', 70, 16], ['L', 90, 40], ['L', 110, 16]], stroke=LIGHT, lw=6)],
                  keys=pop(T_BPB, 0.25, 0.4), motion=motion('information', 'En el plano se dibuja la idea: una bola que cae por un poste'))
blueprint = group('s7-bp', 500, 1120, [rect('s7-bp-sheet', -230, -250, 460, 480, fill='#2f4a6b', stroke=LIGHT, lineWidth=6, r=10),
                                      path('s7-bp-grid', sum(([['M', -210, y], ['L', 210, y]] for y in range(-200, 220, 70)), []), stroke='#47678c', lw=3),
                                      bp_sketch, text('s7-bp-t', 'IDEA', -70, 160, size=56, color=WHITE)],
                  keys=pop(T_BP, 0.25, 0.4) + [{'t': T_33 - 0.01, 'alpha': 1, 'scaleX': 1, 'scaleY': 1}, {'t': T_33, 'alpha': 0, 'scaleX': 1, 'scaleY': 1}],
                  motion=motion('prop', 'Aparece el plano de la señal inventada en 1818'))
U0, U1, F0 = R(W(100)), R(W(101)) + 0.2, R(W(102))
U2, F1 = R(W(105)), R(W(107))
tball = group('s7-ball', 500, 0, [ell('s7-ball-e', -50, -50, 100, 100, fill=LIGHT, stroke=WHITE, lineWidth=6), path('s7-ball-l', [['M', -46, 0], ['L', 46, 0]], stroke=GRAY, lw=6)],
              keys=[{'t': 0, 'y': 830}, {'t': U0, 'y': 830}, {'t': U1, 'y': 580}, {'t': F0, 'y': 580}, {'t': F0 + 0.25, 'y': 830},
                    {'t': U2, 'y': 830}, {'t': U2 + 0.3, 'y': 580}, {'t': F1, 'y': 580}, {'t': F1 + 0.25, 'y': 830}],
              motion=motion('prop', 'La bola sube al tope del poste y se deja caer, una y otra vez'))
tower = group('s7-tower', 0, 0, [rect('s7-tw', 380, 900, 240, 570, fill=GRAY, r=4), rect('s7-tw-cap', 360, 880, 280, 30, fill=LIGHT, r=6), rect('s7-tw-door', 470, 1340, 60, 130, fill=MID, r=6),
                                 path('s7-tw-wins', sum((box_cmds(420 + 110 * c, 960 + 140 * r, 50, 80) for c in range(2) for r in range(2)), []), fill=MID, stroke='none', lw=1),
                                 rect('s7-pole', 494, 520, 12, 362, fill=LIGHT, r=4), rect('s7-bar', 450, 520, 100, 12, fill=LIGHT, r=4), tball],
              keys=grow_up(T_33, 0.3), pivotX=500, pivotY=1470, motion=motion('prop', 'En 1833 la torre de verdad reemplaza al plano'))
clk7 = group('s7-clock', 880, 1000, clock('s7-c', 110, [{'t': 0, 'angle': -1.0}, {'t': R(W(109)), 'angle': -1.0}, {'t': R(W(111)) + 0.3, 'angle': 0}],
                                         'El reloj marca la hora en punto'), keys=pop(R(W(108)), 0.25, 0.4), pivotX=0, pivotY=0, motion=motion('information', 'Aparece un reloj: la hora'))
ship7 = group('s7-ship', 900, 1470, ship('s7-sh', 0.55))
sh = {'start': s6, 'end': e6, 'layers': [
    group('s7-scene', 0, 0, [blueprint, tower, ship7, rect('s7-water', 110, 1470, 980, 60, fill=MID, r=4), waves('s7-wave', 640, 1080, 1470, 10, 70, LIGHT),
                             *ydig, *n33, label('s7-gw', 'GREENWICH', 800, 680, 76, R(W(99)), 'Rótulo del lugar: Greenwich', color=LIGHT), clk7])],
    'portrait': {'intent': 'Arriba se escribe 1818 y aparece el plano de la IDEA de la señal; el año pasa a 1833, la torre de Greenwich reemplaza al plano y su bola sube y cae dos veces; aparece un reloj en punto.',
                 'background_ids': [],
                 'regions': [region('s7-r', 'prop', ['s7-scene'], *FULL, 'Año, plano o torre entera con el poste y la bola, rótulo GREENWICH, reloj y barco.')]},
    'b3_semantics': {'events': [
        ev('s7-year', 86, 'state_change', [d['id'] for d in ydig], W(85), s6 + yd_t[-1] + 0.2, 'Sin fecha', 'Año 1818', 'En mil ochocientos dieciocho'),
        ev('s7-idea', 89, 'state_change', ['s7-bp', 's7-bp-sk'], W(89), W(91) + 0.25, 'Sin nada', 'Plano con la idea de la bola que cae', 'Se inventó la señal'),
        ev('s7-1833', 96, 'state_change', [d['id'] for d in ydig[2:]] + [n['id'] for n in n33] + ['s7-tower', 's7-bp'], W(96), W(98) + 0.2, 'Plano y año 1818', 'Torre real y año 1833', 'En mil ochocientos treinta y tres'),
        ev('s7-gw-ev', 99, 'state_change', ['s7-gw'], W(99), W(99) + 0.25, 'Sin lugar', 'GREENWICH', 'Greenwich'),
        ev('s7-fall', 102, 'action', ['s7-ball'], W(100), W(102) + 0.25, 'Bola abajo', 'La bola subió y cayó al pie del poste', 'Ya dejaba caer una bola'),
        ev('s7-daily', 105, 'action', ['s7-ball'], W(105), W(107) + 0.25, 'Bola abajo', 'La bola volvió a subir y a caer', 'Todos los días'),
        ev('s7-hour', 109, 'action', ['s7-clock', 's7-c-min'], W(108), W(111) + 0.3, 'Sin reloj', 'Reloj en punto', 'Para marcar la hora')],
        'graphics': []}}
shots.append(sh)
sfx += [S(TICK4, s6 + t, 0.24) for t in yd_t] + [S(CLICK, W(89), 0.22), S(TICK, W(91), 0.2), S(SWISH, W(96), 0.14), S(TICK4, W(98), 0.22), S(CLICK, W(99), 0.2),
        S(DROP, W(102) + 0.25, 0.3), S(DROP, W(107) + 0.25, 0.26), S(TICK, W(111) + 0.3, 0.24)]

# ===== TOMA 8 · El marinero mira la torre y pone su reloj de bolsillo en hora (b9) =====
s7, e7 = B[7], B[8]; R = lambda t: rel(s7, t)
T_R = R(W(114))
watch_item = [path('s8-chain', [['M', 0, 124], ['Q', 18, 150, 0, 168]], stroke=LIGHT, lw=4), ell('s8-watch', -22, 150, 44, 44, fill=LIGHT, stroke=WHITE, lineWidth=4)]
sailor = person('s8-p', 760, 1170, coat=WHITE, flip=True, hat='gorra', hand_item=watch_item,
                arm_keys=[{'t': 0, 'angle': -0.25}, {'t': T_R, 'angle': -0.25}, {'t': T_R + 0.35, 'angle': -1.75}],
                arm_reason='El marinero levanta su reloj de bolsillo')
big = group('s8-big', 850, 560, clock('s8-bw', 165, [{'t': 0, 'angle': 1.7}, {'t': R(W(117)), 'angle': 1.7}, {'t': R(W(118)) + 0.4, 'angle': 0}],
                                      'El marinero mueve la aguja de su reloj hasta la hora de la señal') +
            [rect('s8-crown', -16, -200, 32, 34, fill=LIGHT, r=6)],
            keys=pop(R(W(115)), 0.25, 0.3), pivotX=0, pivotY=0, motion=motion('information', 'Primer plano del reloj de bolsillo'))
sh = {'start': s7, 'end': e7, 'layers': [
    group('s8-scene', 0, 0, [rect('s8-tw', 170, 880, 150, 470, fill=GRAY, r=4), rect('s8-tw-cap', 156, 862, 178, 24, fill=LIGHT, r=5),
                             rect('s8-pole', 239, 640, 12, 226, fill=LIGHT, r=3), ell('s8-tball', 214, 806, 62, 62, fill=LIGHT),
                             rect('s8-water', 110, 1340, 980, 50, fill=MID, r=4),
                             path('s8-hull', [['M', 400, 1380], ['L', 1090, 1380], ['L', 1040, 1560], ['L', 450, 1560], ['Z']], fill=GRAY, stroke='none', lw=1),
                             rect('s8-deck', 390, 1372, 700, 14, fill=LIGHT, r=4), sailor, big,
                             label('s8-lbl', 'EN HORA', 850, 840, 80, R(W(118)), 'Rótulo: el reloj quedó en hora', frame=True)])],
    'portrait': {'intent': 'En la cubierta, el marinero mira la torre de la izquierda, donde ya cayó la bola, levanta su reloj de bolsillo y en el primer plano la aguja queda en hora.',
                 'background_ids': [],
                 'regions': [region('s8-r', 'actor', ['s8-scene'], *FULL, 'Torre con la bola abajo, marinero de cuerpo entero en la cubierta, reloj grande y rótulo.')]},
    'b3_semantics': {'events': [
        ev('s8-raise', 114, 'action', ['s8-p-arm'], W(114), W(114) + 0.35, 'Reloj colgando', 'Reloj en alto, frente a él', 'Los marineros'),
        ev('s8-zoom', 115, 'state_change', ['s8-big'], W(115), W(115) + 0.25, 'Sin primer plano', 'Reloj de bolsillo en grande', 'Mirar sus relojes'),
        ev('s8-set', 117, 'action', ['s8-bw-min'], W(117), W(118) + 0.4, 'Aguja atrasada', 'Aguja en la hora de la señal', 'Ponían sus relojes en hora'),
        ev('s8-lbl-ev', 118, 'state_change', ['s8-lbl'], W(118), W(118) + 0.25, 'Sin rótulo', 'EN HORA', 'Quedaron en hora')],
        'graphics': []}}
shots.append(sh)
sfx += [S(SWISH, W(114), 0.13), S(CLICK, W(115), 0.22), S(TICK, W(117), 0.2), S(TICK, W(117) + 0.25, 0.2), S(GLASS, W(118) + 0.4, 0.26)]

# ===== TOMA 9 · Pantalla dividida: la bola de 1907 y la del puerto de 1818 bajan juntas; 3, 2, 1 (b10) =====
s8, e8 = B[8], B[9]; R = lambda t: rel(s8, t)
CT = [R(W(120)), R(W(124)), R(W(128))]
T_DD0, T_DD1 = R(W(128)) + 0.1, R(W(133)) + 0.3
dropk = lambda y0, y1: [{'t': 0, 'y': y0}, {'t': T_DD0, 'y': y0}, {'t': T_DD1, 'y': y1}]
nums = [group(f's9-n{k}', 600, 600, [text(f's9-n{k}-t', d, -46, -90, size=170, color=WHITE)],
              keys=pop(CT[k], 0.15, 0.5) + ([{'t': CT[k + 1] - 0.01, 'alpha': 1, 'scaleX': 1, 'scaleY': 1}, {'t': CT[k + 1], 'alpha': 0, 'scaleX': 1, 'scaleY': 1}] if k < 2 else
                                            [{'t': R(W(133)) - 0.01, 'alpha': 1, 'scaleX': 1, 'scaleY': 1}, {'t': R(W(133)), 'alpha': 0, 'scaleX': 1, 'scaleY': 1}]),
              motion=motion('information', 'Cuenta regresiva')) for k, d in enumerate('321')]
eq = group('s9-eq', 600, 600, [rect('s9-eq-a', -60, -36, 120, 22, fill=WHITE, r=8), rect('s9-eq-b', -60, 14, 120, 22, fill=WHITE, r=8)], keys=pop(R(W(133)), 0.2, 0.4),
           motion=motion('information', 'Signo igual: es la misma señal'))
sh = {'start': s8, 'end': e8, 'layers': [
    group('s9-scene', 0, 0, [
        rect('s9-div', 596, 260, 8, 1400, fill=MID, r=4),
        label('s9-l1907', '1907', 340, 330, 100, None, 'Rótulo del lado izquierdo: Nueva York 1907'),
        label('s9-l1818', '1818', 860, 330, 100, None, 'Rótulo del lado derecho: el puerto en 1818'),
        rect('s9-bl', 200, 1120, 280, 540, fill=GRAY, r=4), rect('s9-bl-cap', 184, 1096, 312, 28, fill=LIGHT, r=5),
        path('s9-bl-wins', sum((box_cmds(225 + 70 * c, 1170 + 120 * r, 40, 70) for c in range(4) for r in range(4)), []), fill=MID, stroke='none', lw=1),
        rect('s9-mast', 334, 640, 12, 460, fill=LIGHT, r=4),
        group('s9-ballny', 340, 0, ball('s9-b', 58), keys=dropk(710, 1036), motion=motion('prop', 'La bola de Nueva York baja')),
        rect('s9-tw', 760, 1120, 200, 540, fill=GRAY, r=4), rect('s9-tw-cap', 744, 1096, 232, 28, fill=LIGHT, r=5),
        rect('s9-pole', 854, 640, 12, 460, fill=LIGHT, r=4),
        group('s9-ballport', 860, 0, [ell('s9-bp-e', -52, -52, 104, 104, fill=LIGHT, stroke=WHITE, lineWidth=6), path('s9-bp-l', [['M', -48, 0], ['L', 48, 0]], stroke=GRAY, lw=6)],
              keys=dropk(710, 1042), motion=motion('prop', 'La bola del puerto baja al mismo ritmo')),
        ell('s9-badge', 480, 480, 240, 240, fill=SCREEN, stroke=WHITE, lineWidth=8), *nums, eq])],
    'portrait': {'intent': 'Pantalla dividida: a la izquierda la bola de Nueva York de 1907, a la derecha la bola del puerto de 1818; cuenta 3, 2, 1, bajan juntas y aparece un signo igual.',
                 'background_ids': [],
                 'regions': [region('s9-r', 'information', ['s9-scene'], *FULL, 'Las dos mitades enteras con sus mástiles, bolas, años y la cuenta.')]},
    'b3_semantics': {'events': [
        ev('s9-count', 124, 'state_change', [n['id'] for n in nums], W(120), W(128) + 0.15, 'Sin cuenta', 'Cuenta 3, 2, 1', 'Cuenta regresiva de Año Nuevo'),
        ev('s9-drop', 131, 'action', ['s9-ballny', 's9-ballport'], s8 + T_DD0, s8 + T_DD1, 'Las dos bolas arriba', 'Las dos bolas abajo, a la par', 'El Año Nuevo se festeja con una señal'),
        ev('s9-eq-ev', 133, 'state_change', ['s9-eq'], W(133), W(133) + 0.2, 'Sin signo', 'Signo igual entre las dos', 'Es una señal para barcos')],
        'graphics': []}}
shots.append(sh)
sfx += [S(TICK4, s8 + t, 0.26) for t in CT] + [S(SWISH, s8 + T_DD0, 0.14), S(BELL, s8 + T_DD1, 0.26)]

# ===== TOMA 10 · Cierre: la pantalla de TV se achica hasta un punto y queda un signo de pregunta (b11) =====
s9, e9 = B[9], B[10]; R = lambda t: rel(s9, t)
T_K0 = R(W(137)); T_K1 = T_K0 + 0.45; T_Q = T_K1 + 0.12
screen = group('s10-screen', 0, 0, [rect('s10-scr', 210, 560, 780, 700, fill=PANEL, stroke=LIGHT, lineWidth=10, r=30),
                                    group('s10-ball', 600, 860, ball('s10-b', 170)), rect('s10-mast', 594, 600, 12, 90, fill=LIGHT, r=4),
                                    group('s10-ship', 600, 1225, ship('s10-sh', 0.42))],
               keys=[{'t': 0, 'scaleX': 1, 'scaleY': 1, 'alpha': 1}, {'t': T_K0, 'scaleX': 1, 'scaleY': 1, 'alpha': 1}, {'t': T_K0 + 0.2, 'scaleX': 1, 'scaleY': 0.03, 'alpha': 1},
                     {'t': T_K1, 'scaleX': 0.03, 'scaleY': 0.03, 'alpha': 1}, {'t': T_K1 + 0.01, 'alpha': 0, 'scaleX': 0.03, 'scaleY': 0.03}],
               pivotX=600, pivotY=910, motion=motion('information', 'La pantalla de TV se apaga: se achica hasta un punto'))
dot = group('s10-dot', 600, 910, [ell('s10-dot-e', -14, -14, 28, 28, fill=WHITE)], keys=[{'t': 0, 'alpha': 0}, {'t': T_K1, 'alpha': 0}, {'t': T_K1 + 0.01, 'alpha': 1},
                                                                                          {'t': T_Q, 'alpha': 1}, {'t': T_Q + 0.01, 'alpha': 0}])

q_keys = [{'t': 0, 'alpha': 0, 'scaleX': 0.4, 'scaleY': 0.4}, {'t': T_Q, 'alpha': 0, 'scaleX': 0.4, 'scaleY': 0.4}, {'t': T_Q + 0.01, 'alpha': 1, 'scaleX': 0.4, 'scaleY': 0.4},
          {'t': T_Q + 0.3, 'alpha': 1, 'scaleX': 1.8, 'scaleY': 1.8}]
tq = T_Q + 0.3
while tq < R(e9) - 0.7:
    q_keys += [{'t': round(tq + 0.35, 3), 'alpha': 1}, {'t': round(tq + 0.36, 3), 'alpha': 0.25}, {'t': round(tq + 0.6, 3), 'alpha': 0.25}, {'t': round(tq + 0.61, 3), 'alpha': 1}]
    tq += 0.6
qmark = group('s10-q', 600, 900, qmark_kids('s10-qk'), keys=q_keys, motion=motion('information', 'Un signo de pregunta parpadea: la pregunta al espectador'))
sh = {'start': s9, 'end': e9, 'layers': [
    group('s10-scene', 0, 0, [label('s10-ask', '¿SABÍAS?', 600, 380, 100, R(W(136)), 'La pregunta al espectador', frame=True), screen, dot, qmark])],
    'portrait': {'intent': 'Arriba ¿SABÍAS?; una pantallita con la bola y el barco se apaga como una TV vieja hasta un punto, y en su lugar parpadea un gran signo de pregunta.',
                 'background_ids': [],
                 'regions': [region('s10-r', 'information', ['s10-scene'], *FULL, 'Rótulo, pantalla entera con la bola y el barco, y el signo de pregunta.')]},
    'b3_semantics': {'events': [
        ev('s10-ask-ev', 136, 'state_change', ['s10-ask'], W(136), W(136) + 0.25, 'Sin pregunta', '¿SABÍAS?', 'Preguntarle al espectador'),
        ev('s10-off', 137, 'state_change', ['s10-screen', 's10-dot'], W(137), s9 + T_K1 + 0.01, 'Pantalla con la bola y el barco', 'Un punto de luz', 'Apagar la tele: fin de la historia'),
        ev('s10-q-ev', 137, 'state_change', ['s10-q'], s9 + T_Q, DUR - 0.05, 'Punto de luz', 'Signo de pregunta que parpadea', '¿Lo sabías?')],
        'graphics': []}}
shots.append(sh)
sfx += [S(TICK4, W(136), 0.26), S(SWISH, W(137), 0.15), S(CLICK, s9 + T_K1, 0.22), S(TICK4, s9 + T_Q, 0.3)]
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
