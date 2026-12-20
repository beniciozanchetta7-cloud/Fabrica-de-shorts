#!/usr/bin/env python3
"""Proyecto B3 (TV retro), 9:16 nativo: "Por qué todos los copos de nieve tienen 6 puntas".
Armado a partir de plantillas/B3-build_project.py: misma paleta, tipografía, márgenes, zona segura, utilidades,
acabado TV y estructura de proyecto; solo cambian escenas, textos y tiempos (tiempos reales de la voz).
Plano de diseño: 1280 x 2275.56. Zona segura: x 77-1126, y 182-1680 (encima de la banda de subtítulos)."""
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
DUR = round(voice['duracion_s'] + LEAD + TAIL, 3)

# ---------- subtítulos semánticos (rangos de palabras, en orden; una línea cada uno) ----------
CUES = [(0, 4), (5, 9), (10, 12), (13, 15), (16, 19), (20, 22), (23, 25), (26, 28), (29, 31),
        (32, 34), (35, 36), (37, 38), (39, 40), (41, 43), (44, 45), (46, 47),
        (48, 49), (50, 51), (52, 53), (54, 56), (57, 58), (59, 61), (62, 66),
        (67, 68), (69, 71), (72, 74), (75, 78), (79, 81), (82, 85), (86, 88), (89, 91), (92, 93),
        (94, 96), (97, 100), (101, 105), (106, 108), (109, 111)]
captions = []
for k, (a, b) in enumerate(CUES):
    start = W(a)
    end = W(CUES[k + 1][0]) - 0.02 if k + 1 < len(CUES) else DUR - 0.2
    end = min(end, WE(b) + 0.9) if k + 1 < len(CUES) else end
    captions.append({'start': round(start, 3), 'end': round(end, 3), 'text': ' '.join(w['word'] for w in words[a:b + 1]).upper()})
assert ' '.join(c['text'] for c in captions) == ' '.join(w['word'] for w in words).upper()
cue_of = lambda i: next(k for k, (a, b) in enumerate(CUES) if a <= i <= b)

# ---------- paleta y utilidades (iguales a la plantilla) ----------
WHITE, LIGHT, GRAY, MID, DARK, SCREEN, RED, LABEL = '#e7e9eb', '#d0d2d4', '#858990', '#5b5f66', '#2a2d32', '#0b0c0e', '#d24a3c', '#8d9197'
rnd = random.Random(42)

def rect(id, x, y, w, h, fill=WHITE, r=0, **kw): return dict(type='rect', id=id, x=x, y=y, w=w, h=h, radius=r, fill=fill, **kw)
def ell(id, x, y, w, h, fill=WHITE, **kw): return dict(type='ellipse', id=id, x=x, y=y, w=w, h=h, fill=fill, **kw)
def path(id, cmds, fill='none', stroke=WHITE, lw=6, **kw): return dict(type='path', id=id, commands=cmds, fill=fill, stroke=stroke, lineWidth=lw, **kw)
def text(id, s, x, y, size=40, color=LABEL, bold=True, w=1000, **kw): return dict(type='text', id=id, text=s, x=x, y=y, size=size, color=color, bold=bold, w=w, **kw)
def group(id, x, y, children, **kw): return dict(type='group', id=id, x=x, y=y, children=children, **kw)
def motion(role, reason): return {'role': role, 'reason': reason}

def stars(id, n, box, seed):
    r = random.Random(seed); x0, y0, x1, y1 = box
    return group(id, 0, 0, [ell(f'{id}-{i}', r.uniform(x0, x1), r.uniform(y0, y1), s, s, fill=r.choice(['#5b5f66', '#858990', '#3c3f45']))
                            for i, s in enumerate(r.choice([5, 6, 8]) for _ in range(n))])

def pop(t, dur=0.3, s0=0.05):
    """Aparece en t (relativo a la toma) creciendo desde casi cero."""
    return [{'t': 0, 'alpha': 0, 'scaleX': s0, 'scaleY': s0}, {'t': t, 'alpha': 0, 'scaleX': s0, 'scaleY': s0},
            {'t': t + 0.01, 'alpha': 1, 'scaleX': s0, 'scaleY': s0}, {'t': t + dur, 'alpha': 1, 'scaleX': 1, 'scaleY': 1}]

def show_at(t): return [{'t': 0, 'alpha': 0}, {'t': t, 'alpha': 0}, {'t': t + 0.01, 'alpha': 1}]
def hide_at(t): return [{'t': 0, 'alpha': 1}, {'t': t, 'alpha': 1}, {'t': t + 0.01, 'alpha': 0}]

# ---------- dibujos del tema: brazos de copo, copos, adorno, gota, moléculas, hexágonos ----------
def arm(id, x, y, ang, L, th, twigs=((0.45, 0.26), (0.72, 0.18)), color=WHITE, t0=None, dur=0.3, reason=None, tip=False, keys=None):
    """Brazo de copo: barra redondeada desde (x,y) hacia `ang`, con ramitas en V. Crece desde la base si t0."""
    kids = [rect(f'{id}-bar', 0, -th / 2, L, th, fill=color, r=th / 2)]
    for j, (f, s) in enumerate(twigs):
        bx, tl = L * f, L * s
        kids.append(path(f'{id}-tw{j}', [['M', bx, 0], ['L', bx + tl * 0.7, -tl * 0.7], ['M', bx, 0], ['L', bx + tl * 0.7, tl * 0.7]], stroke=color, lw=max(6, th * 0.6)))
    if tip: kids.append(ell(f'{id}-tip', L - th, -th, th * 2, th * 2, fill=color))
    g = {'angle': round(ang, 4)}
    if t0 is not None:
        g['keys'] = [{'t': 0, 'scaleX': 0.02, 'alpha': 0}, {'t': t0, 'scaleX': 0.02, 'alpha': 0}, {'t': t0 + 0.01, 'scaleX': 0.02, 'alpha': 1}, {'t': t0 + dur, 'scaleX': 1, 'alpha': 1}]
        g['motion'] = motion('information', reason)
    elif keys:
        g['keys'] = keys
    return group(id, x, y, kids, **g)

def flake(id, cx, cy, n, L, th, grow=None, reason=None, twigs=((0.45, 0.26), (0.72, 0.18)), tip=False, arm_keys=None, **kw):
    """Copo de n brazos centrado en (cx,cy). grow = lista de tiempos relativos de crecimiento por brazo."""
    kids = [ell(f'{id}-core', -th * 1.1, -th * 1.1, th * 2.2, th * 2.2, fill=WHITE)]
    for k in range(n):
        a = -math.pi / 2 + 2 * math.pi * k / n
        kids.append(arm(f'{id}-a{k}', 0, 0, a, L, th, twigs=twigs, tip=tip, t0=None if grow is None else grow[k], reason=reason,
                        keys=None if arm_keys is None else arm_keys[k]))
    return group(id, cx, cy, kids, **kw)

def hexpts(r, cx=0, cy=0):
    return [(cx + r * math.cos(math.radians(-90 + 60 * i)), cy + r * math.sin(math.radians(-90 + 60 * i))) for i in range(6)]
def hexpath(id, r, cx=0, cy=0, **kw):
    p = hexpts(r, cx, cy)
    return path(id, [['M', *p[0]]] + [['L', *q] for q in p[1:]] + [['Z']], **kw)

CX, BALL_Y, BALL_R, OFL = 600, 820, 330, 230
def ornament(id, flake_kids_extra=(), flake_alpha_keys=None, extra=(), **kw):
    """Adorno navideño colgado: hilo, tapita, bola oscura con borde claro y un copo de 8 puntas adentro."""
    fl = flake(f'{id}-flake', 0, BALL_Y, 8, OFL, 26, **({'keys': flake_alpha_keys} if flake_alpha_keys else {}))
    ch = [path(f'{id}-string', [['M', 0, 196], ['L', 0, 430]], stroke=GRAY, lw=6),
          path(f'{id}-loop', [['M', -18, 432], ['Q', 0, 404, 18, 432]], stroke=GRAY, lw=6),
          rect(f'{id}-cap', -58, 426, 116, 70, fill=GRAY, r=14),
          ell(f'{id}-ball', -BALL_R, BALL_Y - BALL_R, 2 * BALL_R, 2 * BALL_R, fill='#15171a', stroke=LIGHT, lineWidth=10),
          path(f'{id}-shine', [['M', -250, 690], ['Q', -200, 560, -90, 530]], stroke=MID, lw=12),
          fl, *flake_kids_extra, *extra]
    return group(id, CX, 0, ch, pivotX=0, pivotY=196, **kw)

def drop_cmds(s=1.0):
    pts = [['M', 0, -150], ['C', 40, -80, 110, -20, 110, 40], ['C', 110, 110, 60, 160, 0, 160],
           ['C', -60, 160, -110, 110, -110, 40], ['C', -110, -20, -40, -80, 0, -150], ['Z']]
    return [[c[0]] + [v * s for v in c[1:]] for c in pts]

O_R, H_R, OH = 46, 26, 74
H_ANG = math.radians(52.25)
def molecule(id, x, y, ang, **kw):
    """Molécula de agua: O gris grande y dos H claros a 104,5° (bisectriz hacia `ang`)."""
    kids = [ell(f'{id}-o', -O_R, -O_R, 2 * O_R, 2 * O_R, fill=GRAY),
            ell(f'{id}-h1', OH * math.cos(H_ANG) - H_R, OH * math.sin(H_ANG) - H_R, 2 * H_R, 2 * H_R, fill=LIGHT),
            ell(f'{id}-h2', OH * math.cos(-H_ANG) - H_R, OH * math.sin(-H_ANG) - H_R, 2 * H_R, 2 * H_R, fill=LIGHT)]
    return group(id, x, y, kids, angle=round(ang, 4), **kw)

# Anillo hexagonal: molécula i en el vértice i; su H1 apunta por la arista hacia el vértice i+1.
HEX_R = 300
VTX = hexpts(HEX_R)                       # relativo al centro del anillo
def edge_dir(i):
    a, b = VTX[i], VTX[(i + 1) % 6]; return math.atan2(b[1] - a[1], b[0] - a[0])
THETA = [edge_dir(i) - H_ANG for i in range(6)]
def bond_geom(i, ox=0, oy=0):
    """Puente de hidrógeno i: del H1 de la molécula i al borde del O de la molécula i+1. Devuelve puntos y anclas locales."""
    j = (i + 1) % 6; d = edge_dir(i); u = (math.cos(d), math.sin(d))
    p0 = (ox + VTX[i][0] + OH * u[0], oy + VTX[i][1] + OH * u[1])
    p1 = (ox + VTX[j][0] - O_R * u[0], oy + VTX[j][1] - O_R * u[1])
    th = THETA[j]; vx, vy = -u[0] * O_R, -u[1] * O_R            # punto del borde, en el marco local de la molécula j
    lx, ly = vx * math.cos(-th) - vy * math.sin(-th), vx * math.sin(-th) + vy * math.cos(-th)
    return [[round(p0[0], 2), round(p0[1], 2)], [round(p1[0], 2), round(p1[1], 2)]], (H_R, H_R), (round(O_R + lx, 2), round(O_R + ly, 2)), j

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

# Límites de toma: al inicio de cada beat del guion
B = [0, W(16) - 0.12, W(32) - 0.12, W(48) - 0.12, W(59) - 0.12, W(67) - 0.12, W(79) - 0.12, W(94) - 0.12, DUR]
B = [round(b, 3) for b in B]
rel = lambda shot_start, t: round(t - shot_start, 3)

# ===== TOMA 1 · Gancho: adorno con copo de ocho puntas, y una cruz =====
s0, e0 = B[0], B[1]; R = lambda t: rel(s0, t)
grow8 = [R(W(7)) + 0.16 * k for k in range(8)]
drop_in = [{'t': 0, 'alpha': 0, 'angle': 0.25}, {'t': R(W(0)), 'alpha': 0, 'angle': 0.25}, {'t': R(W(0)) + 0.01, 'alpha': 1, 'angle': 0.25},
           {'t': R(W(2)), 'alpha': 1, 'angle': -0.15}, {'t': R(W(4)), 'alpha': 1, 'angle': 0.07}, {'t': R(W(6)), 'alpha': 1, 'angle': 0}]
cross_bar = lambda id, ang, t: group(id, 0, 0, [rect(f'{id}-r', -300, -22, 600, 44, fill=GRAY, r=22, stroke=DARK, lineWidth=8)], angle=ang,
                                    keys=[{'t': 0, 'scaleX': 0.02, 'alpha': 0}, {'t': t, 'scaleX': 0.02, 'alpha': 0}, {'t': t + 0.01, 'scaleX': 0.02, 'alpha': 1}, {'t': t + 0.25, 'scaleX': 1, 'alpha': 1}],
                                    motion=motion('information', 'La cruz tacha el copo de ocho puntas: está mal dibujado'))
o1 = ornament('s1-orn', keys=drop_in, motion=motion('prop', 'El adorno de Navidad aparece colgado y se balancea en su hilo cuando se lo nombra'))
o1['children'][5] = flake('s1-orn-flake', 0, BALL_Y, 8, OFL, 26, grow=grow8, reason='Se dibuja un brazo del copo de ocho puntas')
sh = {'start': s0, 'end': e0, 'layers': [
    stars('s1-stars', 36, (100, 220, 1100, 1600), 11),
    group('s1-scene', 0, 0, [
        o1,
        group('s1-x', CX, BALL_Y, [cross_bar('s1-x-a', math.pi / 4, R(W(13))), cross_bar('s1-x-b', -math.pi / 4, R(W(13)) + 0.22)]),
        text('s1-count', '8 PUNTAS', 420, 1260, size=52, color=LIGHT, **{'from': R(W(11))}),
        text('s1-label', 'MAL DIBUJADO', 400, 1380, size=44, color=LABEL, **{'from': R(W(14))})])],
    'portrait': {'intent': 'El adorno cuelga en el centro y ocupa el cuadro; el copo de ocho puntas se dibuja dentro de la bola y una cruz lo tacha.',
                 'background_ids': ['s1-stars'],
                 'regions': [region('s1-r', 'information', ['s1-scene'], 90, 190, 1030, 1290, 'Adorno completo con hilo, copo de 8 brazos, cruz y rótulos.')]},
    'b3_semantics': {'events': [
        ev('s1-hang', 2, 'state_change', ['s1-orn'], W(0), W(6), 'Cielo vacío con estrellas', 'Adorno navideño colgado en el centro', 'Mostrar el adorno de Navidad del que habla la frase'),
        ev('s1-draw8', 9, 'state_change', [f's1-orn-flake-a{k}' for k in range(8)], W(7), W(7) + 0.16 * 7 + 0.3, 'Bola del adorno vacía', 'Copo de ocho brazos dibujado en la bola', 'Mostrar el copo de ocho puntas del adorno'),
        ev('s1-cross', 13, 'state_change', ['s1-x-a', 's1-x-b'], W(13), W(13) + 0.47, 'Copo de ocho puntas sin marca', 'Cruz gris encima del copo', 'Decir visualmente que ese copo está mal dibujado')],
        'graphics': []}}
shots.append(sh)
sfx += [S(SWISH, W(0), 0.22), S(TICK, W(7), 0.35), S(GLASS, W(7) + 1.4, 0.3), S(ERR, W(13), 0.35)]

# ===== TOMA 2 · Se borra el de ocho, se dibuja el de seis; el responsable es el agua =====
s1, e1 = B[1], B[2]; R = lambda t: rel(s1, t)
FY, FL = 600, 220
ER_X0, ER_X1, ER_T0, ER_DUR = 300, 920, R(W(16)) - 0.05, 0.7
def erase_t(a):          # cuándo pasa el borrador sobre el centro del brazo
    ax = CX + FL * 0.5 * math.cos(a)
    return round(ER_T0 + min(1, max(0, (ax - ER_X0) / (ER_X1 - ER_X0))) * ER_DUR, 3)
arm8_keys = [hide_at(erase_t(-math.pi / 2 + 2 * math.pi * k / 8)) for k in range(8)]
f8 = flake('s2-f8', CX, FY, 8, FL, 24, arm_keys=arm8_keys)
f8['keys'] = hide_at(ER_T0 + ER_DUR)          # el centro se borra al final de la pasada
grow6 = [R(W(19)) + 0.2 * k for k in range(6)]
f6 = flake('s2-f6', CX, FY, 6, FL, 24, grow=grow6, reason='Se dibuja un brazo del copo real de seis puntas', tip=True)
f6['keys'] = show_at(grow6[0])
dots = [group(f's2-tip{k}', CX + (FL + 46) * math.cos(-math.pi / 2 + math.pi * k / 3), FY + (FL + 46) * math.sin(-math.pi / 2 + math.pi * k / 3),
              [ell(f's2-tip{k}-e', -14, -14, 28, 28, fill=LIGHT)], keys=pop(R(W(24)) + 0.08 * k, 0.15),
              motion=motion('information', 'Una marca cuenta cada una de las seis puntas')) for k in range(6)]
DROP_Y = 1300
drop = group('s2-drop', CX, DROP_Y, [path('s2-drop-shape', drop_cmds(1.0), fill=WHITE, stroke='none', lw=1),
                                     path('s2-drop-shine', [['M', -60, 40], ['Q', -60, 100, -20, 120]], stroke=GRAY, lw=10)],
             keys=[{'t': 0, 'y': DROP_Y - 260, 'alpha': 0}, {'t': R(W(27)), 'y': DROP_Y - 260, 'alpha': 0}, {'t': R(W(27)) + 0.01, 'y': DROP_Y - 260, 'alpha': 1},
                   {'t': R(W(28) + 0.3), 'y': DROP_Y, 'alpha': 1}],
             motion=motion('information', 'La gota de agua cae al lugar del responsable'))
ARR_Y0, ARR_Y1 = DROP_Y - 150, FY + FL + 24
sh = {'start': s1, 'end': e1, 'layers': [
    stars('s2-stars', 30, (100, 220, 1100, 1600), 12),
    group('s2-scene', 0, 0, [
        group('s2-eraser', ER_X0, FY, [rect('s2-eraser-top', -60, -110, 120, 120, fill=LIGHT, r=18), rect('s2-eraser-band', -60, 10, 120, 90, fill=GRAY, r=18)],
              keys=[{'t': 0, 'x': ER_X0, 'alpha': 0}, {'t': ER_T0, 'x': ER_X0, 'alpha': 0}, {'t': ER_T0 + 0.01, 'x': ER_X0, 'alpha': 1},
                    {'t': ER_T0 + ER_DUR, 'x': ER_X1, 'alpha': 1}, {'t': ER_T0 + ER_DUR + 0.01, 'x': ER_X1, 'alpha': 0}],
              motion=motion('prop', 'El borrador pasa sobre el copo de ocho puntas')),
        f8, f6, *dots,
        text('s2-six', '6 PUNTAS', 470, 190 + 30, size=52, color=WHITE, **{'from': R(W(24))}),
        dict(type='arrow', id='s2-arrow', x=CX, y=ARR_Y0, w=ARR_Y0 - ARR_Y1, angle=-math.pi / 2, lineWidth=6, color=LIGHT,
             keys=[{'t': 0, 'progress': 0}, {'t': R(W(29)), 'progress': 0}, {'t': R(W(31) + 0.3), 'progress': 1}],
             motion=motion('information', 'Une el agua con el copo de seis puntas: el agua es la responsable')),
        drop,
        text('s2-water', 'AGUA', 545, 1490, size=52, color=LIGHT, **{'from': R(W(31))})])],
    'portrait': {'intent': 'Copo arriba al centro y la gota abajo; una flecha sube de la gota al copo: el responsable se lee de abajo hacia arriba.',
                 'background_ids': ['s2-stars'],
                 'regions': [region('s2-r', 'information', ['s2-scene'], 220, 200, 780, 1360, 'Borrador, copo completo con sus marcas, flecha, gota y rótulo.')]},
    'b3_semantics': {'events': [
        ev('s2-erase', 16, 'action', ['s2-eraser', 's2-f8'] + [f's2-f8-a{k}' for k in range(8)], s1 + ER_T0, s1 + ER_T0 + ER_DUR,
           'Copo de ocho puntas dibujado', 'El borrador pasó y el copo de ocho desapareció', 'Descartar el copo de ocho puntas antes de mostrar el real'),
        ev('s2-draw6', 19, 'state_change', ['s2-f6'] + [f's2-f6-a{k}' for k in range(6)], s1 + grow6[0], s1 + grow6[-1] + 0.3,
           'Cuadro sin copo', 'Copo de seis brazos completo', 'Mostrar cómo son los copos reales'),
        ev('s2-count', 24, 'state_change', [f's2-tip{k}' for k in range(6)], W(24), W(24) + 0.55, 'Copo sin marcas', 'Seis marcas, una en cada punta', 'Contar las seis puntas cuando se dicen'),
        ev('s2-drop-in', 28, 'state_change', ['s2-drop'], W(27), W(28) + 0.3, 'Espacio vacío debajo del copo', 'Gota de agua blanca abajo', 'Presentar al agua como responsable'),
        ev('s2-cause', 31, 'relationship', ['s2-arrow'], W(29), W(31) + 0.3, 'Gota y copo sin conexión', 'Flecha completa de la gota al copo', 'Mostrar que el agua causa las seis puntas')],
        'graphics': [{'id': 's2-arrow', 'role': 'connector', 'event_id': 's2-cause', 'relation': 'el agua es la responsable de que el copo tenga seis puntas', 'directed': True,
                      'source': {'layer_id': 's2-drop-shape', 'x': 0, 'y': -150}, 'target': {'layer_id': 's2-f6-a3-tip', 'x': 48, 'y': 24}}]}}
shots.append(sh)
sfx += [S(ERASE, s1 + ER_T0, 0.35), S(TICK, s1 + grow6[0], 0.3), S(GLASS, W(24), 0.3), S(DROP, W(28) + 0.3, 0.45), S(SWISH, W(29), 0.18)]

# ===== TOMA 3 · Dentro de la gota: moléculas sueltas que se congelan y se enganchan =====
s2, e2 = B[2], B[3]; R = lambda t: rel(s2, t)
RC = (CX, 900)                                     # centro del anillo
lr = random.Random(5)
loose = [(RC[0] + VTX[i][0] * 1.22 + lr.uniform(-40, 40), RC[1] + VTX[i][1] * 1.22 + lr.uniform(-40, 40), THETA[i] + lr.uniform(-1.2, 1.2)) for i in range(6)]
T_FREEZE, T_HOOK0, T_HOOK1 = R(W(35)), R(W(39)), R(W(40) + 0.4)
mols3 = []
for i in range(6):
    lx, ly, la = loose[i]; keys, t, k = [], 0.0, 0
    while t < T_FREEZE:                          # agua líquida: se mueven sueltas
        keys.append({'t': round(t, 3), 'x': round(lx + lr.uniform(-28, 28), 1), 'y': round(ly + lr.uniform(-28, 28), 1), 'angle': round(la + lr.uniform(-0.5, 0.5), 3)})
        t += 0.32; k += 1
    keys += [{'t': T_FREEZE + 0.1, 'x': round(lx, 1), 'y': round(ly, 1), 'angle': round(la, 3)},
             {'t': T_HOOK0, 'x': round(lx, 1), 'y': round(ly, 1), 'angle': round(la, 3)},
             {'t': T_HOOK1, 'x': round(RC[0] + VTX[i][0], 1), 'y': round(RC[1] + VTX[i][1], 1), 'angle': round(THETA[i], 4)}]
    mols3.append(molecule(f's3-m{i}', lx, ly, la, keys=keys, motion=motion('actor', 'La molécula se mueve suelta, se frena al congelarse y se engancha en su lugar')))
b0 = R(W(43))
bonds3, bond_gr3 = [], []
for i in range(6):
    pts, src, tgt, j = bond_geom(i, *RC)
    t0 = b0 + 0.27 * i
    bonds3.append(dict(type='line', id=f's3-bond{i}', points=pts, lineWidth=7, color=WHITE,
                       keys=[{'t': 0, 'progress': 0}, {'t': t0, 'progress': 0}, {'t': t0 + 0.3, 'progress': 1}],
                       motion=motion('information', 'Se dibuja un puente de hidrógeno entre dos moléculas')))
    bond_gr3.append({'id': f's3-bond{i}', 'role': 'connector', 'event_id': 's3-bonds', 'relation': 'puente de hidrógeno: el H de una molécula se engancha al O de la vecina',
                     'directed': False, 'source': {'layer_id': f's3-m{i}-h1', 'x': src[0], 'y': src[1]}, 'target': {'layer_id': f's3-m{j}-o', 'x': tgt[0], 'y': tgt[1]}})
sh = {'start': s2, 'end': e2, 'layers': [
    group('s3-scene', 0, 0, [
        group('s3-drop', RC[0], RC[1], [path('s3-drop-shape', drop_cmds(3.7), fill='#121417', stroke=LIGHT, lw=10),
                                        group('s3-ice', 0, 0, [path('s3-ice-shape', drop_cmds(3.55), fill='#2e3236', stroke=WHITE, lw=4)], keys=show_at(T_FREEZE + 0.05))],
              scaleX=1, scaleY=1, keys=[{'t': 0, 'scaleX': 0.27, 'scaleY': 0.27}, {'t': R(W(32) + 0.45), 'scaleX': 1, 'scaleY': 1}],
              motion=motion('information', 'Entramos en la gota: crece hasta llenar el cuadro')),
        group('s3-mols', 0, 0, [*bonds3, *mols3], keys=show_at(R(W(32) + 0.45))),
        text('s3-freeze', 'SE CONGELA', 430, 210, size=52, color=WHITE, **{'from': T_FREEZE}),
        text('s3-label', 'PUENTES DE HIDRÓGENO', 300, 1560, size=46, color=LIGHT, **{'from': R(W(45))})])],
    'portrait': {'intent': 'La gota llena el cuadro; adentro las moléculas pasan de sueltas a enganchadas y los puentes se dibujan entre ellas.',
                 'background_ids': [],
                 'regions': [region('s3-r', 'information', ['s3-scene'], 85, 190, 1040, 1440, 'Gota entera, las seis moléculas y todos los puentes.')]},
    'b3_semantics': {'events': [
        ev('s3-zoom', 32, 'state_change', ['s3-drop'], s2, W(32) + 0.45, 'Gota chica', 'La gota llena el cuadro', 'Entrar en el agua para ver sus moléculas'),
        ev('s3-liquid', 34, 'action', ['s3-mols'] + [f's3-m{i}' for i in range(6)], W(32) + 0.45, W(35), 'Gota vacía', 'Moléculas moviéndose sueltas', 'Mostrar el agua líquida antes de congelarse'),
        ev('s3-freeze-ev', 36, 'state_change', ['s3-ice'] + [f's3-m{i}' for i in range(6)], W(35), W(35) + 0.15, 'Moléculas moviéndose en gota oscura', 'Moléculas quietas y gota escarchada', 'Mostrar que el agua se congela'),
        ev('s3-hook', 40, 'action', [f's3-m{i}' for i in range(6)], W(39), W(40) + 0.4, 'Moléculas quietas y desordenadas', 'Moléculas juntas, cada una frente a su vecina', 'Mostrar que se enganchan entre sí'),
        ev('s3-bonds', 45, 'relationship', [f's3-bond{i}' for i in range(6)], W(43), W(43) + 0.27 * 5 + 0.3, 'Moléculas juntas sin enlaces', 'Seis puentes blancos entre moléculas vecinas', 'Mostrar los puentes de hidrógeno')],
        'graphics': bond_gr3}}
shots.append(sh)
sfx += [S(SWISH, s2 + 0.05, 0.2), S(GLASS, W(35), 0.3), S(CLICK, W(40), 0.35)] + [S(TICK, s2 + b0 + 0.27 * i, 0.3) for i in (0, 2, 4)]

# ===== TOMA 4 · Los enlaces las ordenan en hexágonos, como un panal =====
s3, e3 = B[3], B[4]; R = lambda t: rel(s3, t)
RING_S = 0.42
def ring(prefix, traced_keys=None, bonds_gr=None, **kw):
    """Anillo de 6 moléculas con sus puentes (coordenadas relativas al centro) y el hexágono que las une."""
    kids = []
    hx = [[round(x, 2), round(y, 2)] for x, y in VTX] + [[round(VTX[0][0], 2), round(VTX[0][1], 2)]]
    kids.append(dict(type='line', id=f'{prefix}-hex', points=hx, lineWidth=10, color=MID, **({'keys': traced_keys, 'motion': motion('information', 'Se traza el hexágono que forman las moléculas')} if traced_keys else {})))
    for i in range(6):
        pts, src, tgt, j = bond_geom(i)
        kids.append(dict(type='line', id=f'{prefix}-bond{i}', points=pts, lineWidth=7, color=WHITE))
        if bonds_gr is not None:
            bonds_gr.append({'id': f'{prefix}-bond{i}', 'role': 'connector', 'relation': 'puente de hidrógeno entre moléculas vecinas', 'directed': False,
                             'source': {'layer_id': f'{prefix}-m{i}-h1', 'x': src[0], 'y': src[1]}, 'target': {'layer_id': f'{prefix}-m{j}-o', 'x': tgt[0], 'y': tgt[1]}})
    kids += [molecule(f'{prefix}-m{i}', round(VTX[i][0], 1), round(VTX[i][1], 1), THETA[i]) for i in range(6)]
    return group(prefix, RC[0], RC[1], kids, **kw)
gr4 = []
r4 = ring('s4-ring', traced_keys=[{'t': 0, 'progress': 0}, {'t': R(W(49)), 'progress': 0}, {'t': R(W(53) + 0.2), 'progress': 1}], bonds_gr=gr4,
          keys=[{'t': 0, 'scaleX': 1, 'scaleY': 1}, {'t': R(W(54)), 'scaleX': 1, 'scaleY': 1}, {'t': R(W(54) + 0.3), 'scaleX': RING_S, 'scaleY': RING_S}],
          motion=motion('information', 'El hexágono se achica para dejar lugar al panal'))
gr4.insert(0, {'id': 's4-ring-hex', 'role': 'artwork', 'relation': 'hexágono que forman las seis moléculas'})
gr4[0].pop('relation')
cell_r = HEX_R * RING_S
def cell(id, cx, cy, t):
    kids = [hexpath(f'{id}-hex', cell_r, stroke=MID, lw=6)] + [ell(f'{id}-o{k}', x - 12, y - 12, 24, 24, fill=GRAY) for k, (x, y) in enumerate(hexpts(cell_r))]
    return group(id, cx, cy, kids, keys=pop(t, 0.2, 0.3), motion=motion('information', 'Aparece otra celda del panal pegada a la primera'))
c0 = R(W(54) + 0.3)
cells = [cell(f's4-cell{k}', RC[0] + math.sqrt(3) * cell_r * math.cos(math.radians(60 * k)), RC[1] + math.sqrt(3) * cell_r * math.sin(math.radians(60 * k)), c0 + 0.15 * k) for k in range(6)]
sh = {'start': s3, 'end': e3, 'layers': [
    group('s4-scene', 0, 0, [
        *cells, r4,
        text('s4-hexlbl', 'HEXÁGONO', 470, 220, size=52, color=WHITE, **{'from': R(W(53))}),
        text('s4-panal', 'COMO UN PANAL', 400, 1500, size=48, color=LIGHT, **{'from': R(W(56))})])],
    'portrait': {'intent': 'El anillo de moléculas en el centro: se traza su hexágono, se achica y alrededor aparecen celdas como en un panal.',
                 'background_ids': [],
                 'regions': [region('s4-r', 'information', ['s4-scene'], 170, 200, 860, 1400, 'Anillo completo y las seis celdas del panal.')]},
    'b3_semantics': {'events': [
        ev('s4-trace', 53, 'state_change', ['s4-ring-hex'], W(49), W(53) + 0.2, 'Seis moléculas enganchadas sin forma marcada', 'Hexágono trazado por los seis centros', 'Mostrar que los enlaces las ordenan en hexágonos'),
        ev('s4-shrink', 54, 'state_change', ['s4-ring'], W(54), W(54) + 0.3, 'Hexágono grande', 'Hexágono chico en el centro', 'Hacer lugar para mostrar el panal'),
        ev('s4-comb', 56, 'state_change', [f's4-cell{k}' for k in range(6)], s3 + c0, s3 + c0 + 0.15 * 5 + 0.2, 'Un solo hexágono', 'Seis celdas alrededor formando un panal', 'Comparar con un panal de abejas')],
        'graphics': gr4}}
shots.append(sh)
sfx += [S(TICK4, W(53) + 0.2, 0.35)] + [S(TICK, s3 + c0 + 0.15 * k, 0.25) for k in (0, 2, 4)]

# ===== TOMA 5 · Ese hexágono diminuto es la semilla del copo =====
s4, e4 = B[4], B[5]; R = lambda t: rel(s4, t)
SEED_R = 60
gr5 = []
r5 = ring('s5-ring', bonds_gr=gr5, scaleX=RING_S, scaleY=RING_S,
          keys=[{'t': 0, 'scaleX': RING_S, 'scaleY': RING_S, 'alpha': 1}, {'t': R(W(60)), 'scaleX': RING_S, 'scaleY': RING_S, 'alpha': 1},
                {'t': R(W(61) + 0.2), 'scaleX': SEED_R / HEX_R, 'scaleY': SEED_R / HEX_R, 'alpha': 1}, {'t': R(W(61) + 0.21), 'scaleX': SEED_R / HEX_R, 'scaleY': SEED_R / HEX_R, 'alpha': 0}],
          motion=motion('information', 'El hexágono se encoge hasta ser diminuto'))
gr5.insert(0, {'id': 's5-ring-hex', 'role': 'artwork'})
cells5 = group('s5-cells', 0, 0, [group(f's5-cell{k}', RC[0] + math.sqrt(3) * cell_r * math.cos(math.radians(60 * k)), RC[1] + math.sqrt(3) * cell_r * math.sin(math.radians(60 * k)),
                                        [hexpath(f's5-cell{k}-hex', cell_r, stroke=MID, lw=6)]) for k in range(6)],
               pivotX=RC[0], pivotY=RC[1],
               keys=[{'t': 0, 'alpha': 1, 'scaleX': 1, 'scaleY': 1}, {'t': R(W(59)), 'alpha': 1, 'scaleX': 1, 'scaleY': 1},
                     {'t': R(W(59) + 0.35), 'alpha': 1, 'scaleX': 1.2, 'scaleY': 1.2}, {'t': R(W(59) + 0.36), 'alpha': 0, 'scaleX': 1.2, 'scaleY': 1.2}],
               motion=motion('information', 'Las celdas vecinas se abren hacia afuera y se van: queda un solo hexágono'))
seed = group('s5-seed', RC[0], RC[1], [ell('s5-seed-glow', -110, -110, 220, 220, fill=DARK), hexpath('s5-seed-hex', SEED_R, fill=WHITE, stroke=LIGHT, lw=6)],
             keys=show_at(R(W(61) + 0.2)))
SEED_LBL = (720, 1180)
sh = {'start': s4, 'end': e4, 'layers': [
    group('s5-scene', 0, 0, [
        cells5, r5, seed,
        dict(type='line', id='s5-link', points=[[SEED_LBL[0], SEED_LBL[1]], [RC[0] + SEED_R * 0.87 + 14, RC[1] + SEED_R * 0.5 + 10]], lineWidth=5, color=LIGHT,
             keys=[{'t': 0, 'progress': 0}, {'t': R(W(64)), 'progress': 0}, {'t': R(W(64) + 0.4), 'progress': 1}],
             motion=motion('information', 'Une el rótulo SEMILLA con el hexágono')),
        text('s5-tiny', 'DIMINUTO', 470, 300, size=44, color=LABEL, **{'from': R(W(61))}),
        group('s5-tag', 0, 0, [rect('s5-tag-box', SEED_LBL[0] - 30, SEED_LBL[1], 300, 84, fill=DARK, r=16, stroke=LIGHT, lineWidth=4), text('s5-seedlbl', 'SEMILLA', SEED_LBL[0] - 8, SEED_LBL[1] + 12, size=56, color=WHITE)], **{'from': R(W(64))})])],
    'portrait': {'intent': 'Queda un hexágono solo en el centro, se encoge hasta ser una semilla blanca y un rótulo abajo a la derecha la nombra.',
                 'background_ids': [],
                 'regions': [region('s5-r', 'information', ['s5-scene'], 170, 260, 860, 1060, 'Hexágono, semilla, línea y rótulo.')]},
    'b3_semantics': {'events': [
        ev('s5-isolate', 59, 'state_change', ['s5-cells'], W(59), W(59) + 0.36, 'Panal de siete celdas', 'Un solo hexágono en el centro', 'Señalar "ese hexágono"'),
        ev('s5-shrink', 61, 'state_change', ['s5-ring', 's5-seed'], W(60), W(61) + 0.21, 'Hexágono de moléculas mediano', 'Hexágono blanco diminuto', 'Mostrar que es diminuto y que es la semilla'),
        ev('s5-name', 64, 'relationship', ['s5-link'], W(64), W(64) + 0.4, 'Semilla sin nombre', 'Línea del rótulo SEMILLA a la semilla', 'Nombrar al hexágono como semilla del copo')],
        'graphics': gr5 + [{'id': 's5-link', 'role': 'connector', 'event_id': 's5-name', 'relation': 'el hexágono diminuto es la semilla del copo', 'directed': False,
                            'source': {'layer_id': 's5-tag-box', 'x': 30, 'y': 0}, 'target': {'layer_id': 's5-seed-hex', 'x': SEED_R * 0.87 + 14, 'y': SEED_R * 0.5 + 10}}]}}
shots.append(sh)
sfx += [S(CLICK, W(59) + 0.1, 0.3), S(GLASS, W(61) + 0.2, 0.32), S(TICK4, W(64), 0.3)]

# ===== TOMA 6 · Crece en la nube y le salen ramas desde las seis esquinas =====
s5, e5 = B[5], B[6]; R = lambda t: rel(s5, t)
GROW_S = 1.35
seed6 = group('s6-seed', RC[0], RC[1], [hexpath('s6-seed-hex', SEED_R, fill=WHITE, stroke=LIGHT, lw=6)],
              keys=[{'t': 0, 'scaleX': 1, 'scaleY': 1}, {'t': R(W(68)), 'scaleX': 1, 'scaleY': 1}, {'t': R(W(68) + 0.45), 'scaleX': GROW_S, 'scaleY': GROW_S}],
              motion=motion('information', 'La semilla crece'))
puffs_l = [ell('s6-cl-a', 130, 980, 300, 220, fill='#33363b'), ell('s6-cl-b', 260, 880, 300, 260, fill='#33363b'), ell('s6-cl-c', 180, 1100, 360, 200, fill='#33363b')]
puffs_r = [ell('s6-cr-a', 760, 960, 330, 230, fill='#33363b'), ell('s6-cr-b', 660, 860, 300, 260, fill='#33363b'), ell('s6-cr-c', 700, 1090, 380, 200, fill='#33363b')]
puffs_t = [ell('s6-ct-a', 380, 560, 520, 260, fill='#2c2f34')]
cloud_keys = lambda s0: [{'t': 0, 'scaleX': s0, 'scaleY': s0, 'alpha': 0}, {'t': R(W(69)), 'scaleX': s0, 'scaleY': s0, 'alpha': 0}, {'t': R(W(69)) + 0.01, 'scaleX': s0, 'scaleY': s0, 'alpha': 1}, {'t': R(W(71) + 0.4), 'scaleX': 1, 'scaleY': 1, 'alpha': 1}]
VR = SEED_R * GROW_S
br0 = R(W(72))
branches = [arm(f's6-br{k}', RC[0] + VR * math.cos(math.radians(-90 + 60 * k)), RC[1] + VR * math.sin(math.radians(-90 + 60 * k)), math.radians(-90 + 60 * k),
                290, 22, twigs=((0.35, 0.3), (0.62, 0.24), (0.85, 0.14)), t0=br0 + 0.24 * k, dur=0.35, reason='Sale una rama desde una esquina del hexágono')
            for k in range(6)]
sh = {'start': s5, 'end': e5, 'layers': [
    group('s6-scene', 0, 0, [
        group('s6-cloud-l', 0, 0, puffs_l, pivotX=345, pivotY=1090, keys=cloud_keys(0.8), motion=motion('information', 'La nube aparece alrededor del cristal')),
        group('s6-cloud-r', 0, 0, puffs_r, pivotX=875, pivotY=1075, keys=cloud_keys(0.8), motion=motion('information', 'La nube aparece alrededor del cristal')),
        group('s6-cloud-t', 0, 0, puffs_t, pivotX=640, pivotY=690, keys=cloud_keys(0.8)),
        *branches, seed6,
        text('s6-cloudlbl', 'EN LA NUBE', 470, 230, size=48, color=LABEL, **{'from': R(W(70))}),
        text('s6-corners', '6 ESQUINAS', 450, 1440, size=52, color=WHITE, **{'from': R(W(77))})])],
    'portrait': {'intent': 'La semilla en el centro de una nube gris; de cada una de sus seis esquinas crece una rama con ramitas.',
                 'background_ids': [],
                 'regions': [region('s6-r', 'information', ['s6-scene'], 120, 200, 980, 1320, 'Nube, semilla y las seis ramas completas.')]},
    'b3_semantics': {'events': [
        ev('s6-grow', 68, 'state_change', ['s6-seed'], W(68), W(68) + 0.45, 'Semilla diminuta', 'Semilla más grande', 'Mostrar que el cristal crece'),
        ev('s6-cloud', 71, 'state_change', ['s6-cloud-l', 's6-cloud-r', 's6-cloud-t'], W(69), W(71) + 0.4, 'Semilla sola en lo oscuro', 'Semilla dentro de una nube', 'Ubicar el crecimiento en la nube'),
        ev('s6-branches', 74, 'state_change', [f's6-br{k}' for k in range(6)], W(72), W(72) + 0.24 * 5 + 0.35, 'Hexágono sin ramas', 'Seis ramas, una por esquina', 'Mostrar las ramas que salen de las seis esquinas')],
        'graphics': []}}
shots.append(sh)
sfx += [S(SWISH, W(69), 0.18)] + [S(TICK, s5 + br0 + 0.24 * k, 0.28) for k in (0, 2, 4)] + [S(TICK4, W(77), 0.3)]

# ===== TOMA 7 · Cada copo distinto, pero todos con seis =====
s6, e6 = B[6], B[7]; R = lambda t: rel(s6, t)
def flake_plate(id, r):
    return [hexpath(f'{id}-plate', r * 0.55, fill=LIGHT, stroke=WHITE, lw=6), hexpath(f'{id}-inner', r * 0.32, stroke=GRAY, lw=6)] + \
           [arm(f'{id}-a{k}', 0, 0, -math.pi / 2 + math.pi * k / 3, r, 16, twigs=()) for k in range(6)]
def flake_fern(id, r):
    return [ell(f'{id}-core', -16, -16, 32, 32, fill=WHITE)] + [arm(f'{id}-a{k}', 0, 0, -math.pi / 2 + math.pi * k / 3, r, 14,
                                                                    twigs=((0.3, 0.3), (0.5, 0.28), (0.7, 0.22), (0.88, 0.12))) for k in range(6)]
def flake_star(id, r):
    return [hexpath(f'{id}-core', 26, fill=WHITE, stroke='none', lw=1)] + [arm(f'{id}-a{k}', 0, 0, -math.pi / 2 + math.pi * k / 3, r, 22, twigs=(), tip=True) for k in range(6)]
def flake_stellar(id, r):
    kids = [ell(f'{id}-core', -20, -20, 40, 40, fill=WHITE)]
    for k in range(6):
        a = -math.pi / 2 + math.pi * k / 3
        kids.append(arm(f'{id}-a{k}', 0, 0, a, r, 14, twigs=((0.5, 0.2),)))
        kids.append(hexpath(f'{id}-pl{k}', 26, r * 0.82 * math.cos(a), r * 0.82 * math.sin(a), fill=LIGHT, stroke='none', lw=1))
    return kids
FR = 185
SPOTS = [(345, 640), (855, 640), (345, 1220), (855, 1220)]
appear = [R(W(79)), R(W(81)), R(W(83)), R(W(85))]
kinds = [flake_plate, flake_fern, flake_star, flake_stellar]
grid = [group(f's7-f{k}', x, y, kinds[k](f's7-f{k}', FR), keys=pop(appear[k], 0.3), motion=motion('information', 'Aparece otro copo con un dibujo distinto'))
        for k, (x, y) in enumerate(SPOTS)]
six_t = [R(W(89)) + 0.3 * k for k in range(4)]
sixes = [group(f's7-six{k}', x, y - FR - 40, [ell(f's7-six{k}-bg', -46, -46, 92, 92, fill=DARK, stroke=LIGHT, lineWidth=5), text(f's7-six{k}-t', '6', -20, -38, size=72, color=WHITE)],
               keys=pop(six_t[k], 0.2, 0.3) + [{'t': R(W(93)), 'scaleX': 1, 'scaleY': 1}, {'t': R(W(93)) + 0.18, 'scaleX': 1.25, 'scaleY': 1.25}, {'t': R(W(93)) + 0.4, 'scaleX': 1, 'scaleY': 1}],
               motion=motion('information', 'Un seis marca la cantidad de puntas de cada copo'))
         for k, (x, y) in enumerate(SPOTS)]
sh = {'start': s6, 'end': e6, 'layers': [
    stars('s7-stars', 30, (100, 220, 1100, 1600), 17),
    group('s7-scene', 0, 0, [*grid, *sixes,
                             text('s7-diff', 'TODOS DISTINTOS', 360, 1490, size=48, color=LABEL, **{'from': R(W(84))})])],
    'portrait': {'intent': 'Cuatro copos distintos en una grilla de 2 x 2; sobre cada uno aparece un seis.',
                 'background_ids': ['s7-stars'],
                 'regions': [region('s7-r', 'information', ['s7-scene'], 130, 300, 960, 1290, 'Los cuatro copos completos con su seis.')]},
    'b3_semantics': {'events': [
        ev('s7-variety', 84, 'state_change', [f's7-f{k}' for k in range(4)], W(79), W(85) + 0.3, 'Cuadro vacío', 'Cuatro copos con dibujos distintos', 'Mostrar que cada copo termina distinto'),
        ev('s7-six', 92, 'state_change', [f's7-six{k}' for k in range(4)], W(89), W(93) + 0.4, 'Copos sin número', 'Un seis sobre cada copo', 'Mostrar que todos repiten el número seis')],
        'graphics': []}}
shots.append(sh)
sfx += [S(CLICK, s6 + t, 0.3) for t in appear] + [S(TICK, s6 + t, 0.28) for t in six_t] + [S(GLASS, W(93), 0.3)]

# ===== TOMA 8 · Cierre: el adorno de ocho es más arte que ciencia. ¿Y el tuyo? =====
s7, e7 = B[7], B[8]; R = lambda t: rel(s7, t)
cnt_t = [R(W(96)) + 0.17 * k for k in range(8)]
T_Q = R(W(106))
counts = [group(f's8-n{k}', round(285 * math.cos(-math.pi / 2 + math.pi * k / 4), 1), round(BALL_Y + 285 * math.sin(-math.pi / 2 + math.pi * k / 4), 1),
                [ell(f's8-n{k}-bg', -24, -24, 48, 48, fill=GRAY), text(f's8-n{k}-t', str(k + 1), -12, -20, size=36, color=WHITE)],
                keys=pop(cnt_t[k], 0.12, 0.3) + [{'t': T_Q, 'alpha': 1}, {'t': T_Q + 0.01, 'alpha': 0}],
                motion=motion('information', 'Se cuenta una de las ocho puntas del adorno')) for k in range(8)]
q_blink = [{'t': 0, 'alpha': 0, 'scaleX': 0.3, 'scaleY': 0.3}, {'t': T_Q, 'alpha': 0, 'scaleX': 0.3, 'scaleY': 0.3}, {'t': T_Q + 0.01, 'alpha': 1, 'scaleX': 0.3, 'scaleY': 0.3},
           {'t': T_Q + 0.3, 'alpha': 1, 'scaleX': 1, 'scaleY': 1}]
tq = T_Q + 0.3
while tq < R(W(111)) + 0.2:
    q_blink += [{'t': round(tq + 0.35, 3), 'alpha': 1}, {'t': round(tq + 0.36, 3), 'alpha': 0.25}, {'t': round(tq + 0.6, 3), 'alpha': 0.25}, {'t': round(tq + 0.61, 3), 'alpha': 1}]
    tq += 0.6
q_blink += [{'t': R(W(110)), 'scaleX': 1, 'scaleY': 1}, {'t': R(W(110)) + 0.25, 'scaleX': 1.2, 'scaleY': 1.2}, {'t': R(W(110)) + 0.55, 'scaleX': 1, 'scaleY': 1}]
qmark = group('s8-q', 0, BALL_Y, [path('s8-q-hook', [[c[0]] + [round(v * 2.6 + (-91 if i % 2 == 0 else -165), 1) for i, v in enumerate(c[1:])] for c in [['M', 0, 30], ['Q', 0, 0, 35, 0], ['Q', 70, 0, 70, 32], ['Q', 70, 58, 40, 70], ['L', 40, 92]]], stroke=WHITE, lw=30), ell('s8-q-dot', 40 * 2.6 - 91 - 22, 117 * 2.6 - 165 - 22, 44, 44, fill=WHITE)], keys=q_blink,
              motion=motion('information', 'El copo deja lugar a un signo de pregunta que parpadea: ¿cuántas tiene el tuyo?'))
o8 = ornament('s8-orn', flake_alpha_keys=hide_at(T_Q), extra=counts + [qmark],
              keys=[{'t': 0, 'alpha': 0, 'angle': -0.22}, {'t': 0.02, 'alpha': 1, 'angle': -0.22}, {'t': R(W(95)), 'alpha': 1, 'angle': 0.12},
                    {'t': R(W(96)) + 0.3, 'alpha': 1, 'angle': 0}],
              motion=motion('prop', 'Vuelve el adorno de ocho puntas, balanceándose'))
def tag(id, label, y, t, color, reason):
    """Rótulo con caja (forma real) que aparece creciendo; centrado en x = CX."""
    w = 44 + len(label) * 35
    return group(id, CX, y, [rect(f'{id}-box', -w / 2, -48, w, 96, fill=DARK, r=18, stroke=MID, lineWidth=4), text(f'{id}-t', label, -w / 2 + 22, -28, size=52, color=color)],
                 keys=pop(t, 0.25, 0.4), motion=motion('information', reason))
sh = {'start': s7, 'end': e7, 'layers': [
    stars('s8-stars', 36, (100, 220, 1100, 1600), 19),
    group('s8-scene', 0, 0, [
        o8,
        group('s8-verdict', 0, 0, [tag('s8-art', 'ARTE: 8 PUNTAS', 1250, R(W(103)), WHITE, 'Aparece el rótulo: el adorno de ocho es arte'),
                                   tag('s8-sci', 'CIENCIA: 6 PUNTAS', 1370, R(W(105)), LABEL, 'Aparece el rótulo: la ciencia dice seis')],
              keys=hide_at(R(W(109)))),
        tag('s8-yours', 'TU ADORNO: ? PUNTAS', 1310, R(W(109)), WHITE, 'La comparación se cambia por la pregunta sobre el adorno del espectador')])],
    'portrait': {'intent': 'El adorno vuelve al centro; se cuentan sus ocho puntas, abajo se compara arte y ciencia y al final la bola queda con un signo de pregunta.',
                 'background_ids': ['s8-stars'],
                 'regions': [region('s8-r', 'information', ['s8-scene'], 90, 190, 1030, 1290, 'Adorno completo, números de conteo, pregunta y rótulos.')]},
    'b3_semantics': {'events': [
        ev('s8-back', 94, 'state_change', ['s8-orn'], s7, W(96), 'Cuadro vacío', 'El adorno de ocho puntas colgado otra vez', 'Volver al adorno del gancho'),
        ev('s8-count', 99, 'state_change', [f's8-n{k}' for k in range(8)], W(96), W(96) + 0.17 * 7 + 0.12, 'Puntas sin contar', 'Números del 1 al 8 en las puntas', 'Contar las ocho puntas del adorno'),
        ev('s8-verdict-ev', 103, 'state_change', ['s8-art', 's8-sci'], W(103), W(105) + 0.1, 'Sin comparación', 'Arte: 8 puntas; ciencia: 6 puntas', 'Mostrar que ese adorno es más arte que ciencia'),
        ev('s8-ask', 106, 'state_change', ['s8-q', 's8-orn-flake', 's8-verdict', 's8-yours'] + [f's8-n{k}' for k in range(8)], W(106), max(W(111) + 0.2, W(110) + 0.55), 'Copo de ocho contado en la bola',
           'Bola con un signo de pregunta que parpadea y late al decir cuántas puntas', 'Pasarle la pregunta al espectador sobre su propio adorno')],
        'graphics': []}}
shots.append(sh)
sfx += [S(SWISH, s7 + 0.02, 0.2)] + [S(TICK, s7 + cnt_t[k], 0.22) for k in (0, 2, 4, 6)] + [S(CLICK, W(103), 0.3), S(CLICK, W(105), 0.3), S(TICK4, W(106), 0.35)]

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
        if l.get('id') == 's8-q': ks = []        # el parpadeo de la pregunta es a propósito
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
    'captions': captions, 'shots': shots, 'sfx': sfx,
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
