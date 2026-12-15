import os
import re
#!/usr/bin/env python3
"""Proyecto B3 (TV retro), 9:16 nativo: "La nieve de la tele vieja tenía un pedacito del Big Bang".
Lo arma el director a partir del guion aprobado y de los tiempos reales de la voz.
Plano de diseño: 1280 x 2275.56. Zona segura: x 77-1126, y 182-1680 (encima de la banda de subtítulos)."""
import json, math, random, sys
from pathlib import Path

RUN = Path(__file__).resolve().parent.parent
TV_CLEAN = '--clean' in sys.argv          # prueba limpia de la interacción más difícil (sin acabado TV)
OUT = RUN / ('project-clean.json' if TV_CLEAN else 'project.json')

words = json.load(open(RUN / 'audio/words.json'))['words']
voice = json.load(open(RUN / 'audio/voz.json'))
LEAD, TAIL = 0.3, 1.2
# Corrección manual: Whisper ubicó "En" antes de la pausa real (22.60); la voz lo dice justo antes de "los".
words[60]['start'] = round(words[61]['start'] - 0.16, 3)
W = lambda i: words[i]['start'] + LEAD          # tiempo absoluto de inicio de la palabra i
WE = lambda i: words[i]['end'] + LEAD
DUR = round(voice['duracion_s'] + LEAD + TAIL, 3)

# ---------- subtítulos semánticos (rangos de palabras, en orden) ----------
CUES = [(0, 5), (6, 8), (9, 11), (12, 14), (15, 16), (17, 18), (19, 22), (23, 25), (26, 28), (29, 31), (32, 36),
        (37, 40), (41, 45), (46, 49), (50, 51), (52, 55), (56, 59), (60, 63), (64, 65), (66, 67), (68, 69),
        (70, 72), (73, 74), (75, 78), (79, 80), (81, 83), (84, 87), (88, 93), (94, 96), (97, 99),
        (100, 104), (105, 107), (108, 110), (111, 113), (114, 117), (118, 120), (121, 125)]
captions = []
for k, (a, b) in enumerate(CUES):
    start = W(a)
    end = W(CUES[k + 1][0]) - 0.02 if k + 1 < len(CUES) else DUR - 0.2
    end = min(end, WE(b) + 0.9) if k + 1 < len(CUES) else end
    captions.append({'start': round(start, 3), 'end': round(end, 3), 'text': ' '.join(w['word'] for w in words[a:b + 1]).upper()})
assert ' '.join(c['text'] for c in captions) == ' '.join(w['word'] for w in words).upper()
cue_of = lambda i: next(k for k, (a, b) in enumerate(CUES) if a <= i <= b)

# ---------- paleta y utilidades ----------
WHITE, LIGHT, GRAY, MID, DARK, SCREEN, RED, LABEL = '#e7e9eb', '#d0d2d4', '#858990', '#5b5f66', '#2a2d32', '#0b0c0e', '#d24a3c', '#8d9197'
rnd = random.Random(42)

def rect(id, x, y, w, h, fill=WHITE, r=0, **kw): return dict(type='rect', id=id, x=x, y=y, w=w, h=h, radius=r, fill=fill, **kw)
def ell(id, x, y, w, h, fill=WHITE, **kw): return dict(type='ellipse', id=id, x=x, y=y, w=w, h=h, fill=fill, **kw)
def path(id, cmds, fill='none', stroke=WHITE, lw=6, **kw): return dict(type='path', id=id, commands=cmds, fill=fill, stroke=stroke, lineWidth=lw, **kw)
def text(id, s, x, y, size=40, color=LABEL, bold=True, w=1000, **kw): return dict(type='text', id=id, text=s, x=x, y=y, size=size, color=color, bold=bold, w=w, **kw)
def group(id, x, y, children, **kw): return dict(type='group', id=id, x=x, y=y, children=children, **kw)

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

def motion(role, reason): return {'role': role, 'reason': reason}

def crt_flash(id, t_on, t_full, reason, sx0=1.0, sy0=0.02):
    """Encendido del tubo: una franja blanca se abre hasta llenar la pantalla y se apaga dejando ver la nieve."""
    return group(id, 0, 0, [rect(f'{id}-r', 8, 8, 204, 164, fill=LIGHT, r=14)], pivotX=110, pivotY=90,
                 keys=[{'t': 0, 'alpha': 0, 'scaleX': sx0, 'scaleY': sy0}, {'t': max(0.01, t_on - 0.02), 'alpha': 0, 'scaleX': sx0, 'scaleY': sy0},
                       {'t': max(0.02, t_on), 'alpha': 0.9, 'scaleX': sx0, 'scaleY': sy0}, {'t': t_full, 'alpha': 0.9, 'scaleX': 1, 'scaleY': 1},
                       {'t': t_full + 0.3, 'alpha': 0, 'scaleX': 1, 'scaleY': 1}],
                 motion=motion('information', reason))

def snow_reveal(t_full):
    return [{'t': 0, 'alpha': 0}, {'t': t_full, 'alpha': 0}, {'t': t_full + 0.004, 'alpha': 1}]

def snow(id, x, y, w, h, t0, t1, density=46, seed=1):
    """Estática de TV: 3 patrones que se alternan rápido (rol 'signal', no cuenta como acción)."""
    r = random.Random(seed); kids = []
    for p in range(3):
        bars = []
        for c, col in enumerate(['#6e7279', '#a9acb1']):   # cada patrón = 2 trazos (gris medio y claro) con muchas rayitas
            cmds = []
            for i in range(density // 2):
                bx, by, bw, bh = r.uniform(0, w - 30), r.uniform(0, h - 5), r.uniform(8, 34), r.choice([3, 4, 5])
                cmds += [['M', bx, by], ['L', bx + bw, by], ['L', bx + bw, by + bh], ['L', bx, by + bh], ['Z']]
            bars.append(path(f'{id}-p{p}-{c}', cmds, fill=col, stroke='none', lw=1))
        keys, t, k = [], t0, 0
        while t <= t1 + 0.01:
            # 3 patrones que se relevan con fundido cruzado cada 0,2 s: brillo de estática con pocas claves
            keys.append({'t': round(t, 3), 'alpha': 1 if (k % 3) == p else 0.3}); t += 0.2; k += 1   # nunca se apaga del todo
        kids.append(group(f'{id}-p{p}', 0, 0, bars, keys=keys))
    return group(id, x, y, kids)

def tv(id, x, y, s=1.0, screen_children=(), extra=None, **kw):
    """Televisor CRT redondeado (320 x 250 de base), antena en V, patas."""
    ch = [path(f'{id}-leg-l', [['M', 70, 248], ['L', 52, 300]], stroke=GRAY, lw=10),
          path(f'{id}-leg-r', [['M', 250, 248], ['L', 268, 300]], stroke=GRAY, lw=10),
          path(f'{id}-ant', [['M', 118, 4], ['L', 78, -72], ['M', 168, 4], ['L', 214, -78]], stroke=LIGHT, lw=6),
          ell(f'{id}-ant-a', 70, -82, 16, 16, fill=LIGHT), ell(f'{id}-ant-b', 207, -88, 16, 16, fill=LIGHT),
          rect(f'{id}-body', 0, 0, 320, 250, fill=WHITE, r=30),
          rect(f'{id}-screen', 22, 26, 220, 180, fill=SCREEN, r=20),
          ell(f'{id}-knob1', 262, 46, 34, 34, fill=GRAY), ell(f'{id}-knob2', 262, 98, 34, 34, fill=GRAY),
          rect(f'{id}-grille1', 262, 152, 36, 6, fill=GRAY, r=3), rect(f'{id}-grille2', 262, 166, 36, 6, fill=GRAY, r=3),
          rect(f'{id}-grille3', 262, 180, 36, 6, fill=GRAY, r=3)]
    if screen_children: ch.insert(7, group(f'{id}-screen-content', 22, 26, list(screen_children)))
    if extra: ch += extra
    return group(id, x, y, ch, scaleX=s, scaleY=s, **kw)

def seated_person(id, x, y, arm_keys=None, head_keys=None, remote=False):
    """Persona sentada de perfil mirando a la derecha; cabeza circular sin cara (regla B3)."""
    arm = [path(f'{id}-arm-up', [['M', 0, 0], ['Q', 30, 40, 70, 58]], stroke=WHITE, lw=22),
           path(f'{id}-arm-lo', [['M', 70, 58], ['L', 132, 40]], stroke=WHITE, lw=20)]
    if remote:
        arm += [rect(f'{id}-remote', 120, 22, 52, 22, fill=GRAY, r=8), ell(f'{id}-remote-btn', 158, 28, 10, 10, fill=RED)]
    ch = [path(f'{id}-chair', [['M', -70, 40], ['L', -60, 250], ['L', 140, 250], ['L', 150, 330], ['M', -60, 250], ['L', -70, 330],
                               ['M', -70, 40], ['Q', -72, -20, -30, -30]], stroke=GRAY, lw=14),
          rect(f'{id}-torso', -40, -10, 92, 190, fill=WHITE, r=40),
          path(f'{id}-thigh', [['M', 0, 170], ['L', 150, 178]], stroke=WHITE, lw=44),
          path(f'{id}-shin', [['M', 150, 178], ['L', 158, 320]], stroke=WHITE, lw=38),
          group(f'{id}-head', -16, -118, [ell(f'{id}-head-shape', 0, 0, 96, 96, fill=WHITE)], pivotX=48, pivotY=100,
                **({'keys': head_keys, 'motion': motion('actor', 'La cabeza se inclina hacia la pantalla para mostrar atención')} if head_keys else {})),
          group(f'{id}-arm', 20, 30, arm, pivotX=0, pivotY=0,
                **({'keys': arm_keys, 'motion': motion('actor', 'El brazo aprieta el control remoto')} if arm_keys else {}))]
    return group(id, x, y, ch)

def standing(id, x, y, arm_keys=None, arm_reason='', coat=WHITE, flip=False):
    """Científico de pie; bata clara. Brazo derecho articulado en el hombro."""
    s = -1 if flip else 1
    arm = [path(f'{id}-arm-a', [['M', 0, 0], ['L', 0, 120]], stroke=coat, lw=24), ell(f'{id}-hand', -14, 110, 28, 28, fill=WHITE)]
    ch = [ell(f'{id}-head', -46, -250, 92, 92, fill=WHITE),
          rect(f'{id}-coat', -52, -150, 104, 230, fill=coat, r=36),
          path(f'{id}-leg-l', [['M', -22, 70], ['L', -26, 210]], stroke=WHITE, lw=30),
          path(f'{id}-leg-r', [['M', 22, 70], ['L', 28, 210]], stroke=WHITE, lw=30),
          path(f'{id}-arm-back', [['M', -40, -120], ['L', -52, -10]], stroke=coat, lw=24),
          group(f'{id}-arm', 40, -122, arm, pivotX=0, pivotY=0,
                **({'keys': arm_keys, 'motion': motion('actor', arm_reason)} if arm_keys else {}))]
    return group(id, x, y, mirror(ch) if flip else ch)

def burst(id, x, y, keys, reason, size=1.0):
    rays = []
    for i in range(10):
        a = i * math.pi / 5; r0, r1 = 46, 110 if i % 2 == 0 else 82
        rays.append(path(f'{id}-ray{i}', [['M', r0 * math.cos(a), r0 * math.sin(a)], ['L', r1 * math.cos(a), r1 * math.sin(a)]], stroke=WHITE, lw=10))
    core = [ell(f'{id}-glow', -60, -60, 120, 120, fill=MID), ell(f'{id}-core', -34, -34, 68, 68, fill=WHITE)]
    return group(id, x, y, core + rays, scaleX=size, scaleY=size, keys=keys, motion=motion('information', reason))

def stars(id, n, box, seed):
    r = random.Random(seed); x0, y0, x1, y1 = box
    return group(id, 0, 0, [ell(f'{id}-{i}', r.uniform(x0, x1), r.uniform(y0, y1), s, s, fill=r.choice(['#5b5f66', '#858990', '#3c3f45']))
                            for i, s in enumerate(r.choice([5, 6, 8]) for _ in range(n))])

def bird(id, x, y, keys, flip=False):
    b = [ell(f'{id}-body', -34, -18, 68, 40, fill=LIGHT), ell(f'{id}-head', 24, -34, 30, 30, fill=LIGHT),
         path(f'{id}-beak', [['M', 52, -20], ['L', 64, -16], ['L', 52, -12]], fill=GRAY, stroke='none', lw=1),
         path(f'{id}-wing', [['M', -20, -10], ['Q', 0, -48, 20, -10]], fill=GRAY, stroke='none', lw=1),
         path(f'{id}-legs', [['M', -6, 20], ['L', -8, 34], ['M', 8, 20], ['L', 10, 34]], stroke=GRAY, lw=4)]
    g = dict(keys=keys, motion=motion('actor', 'Las palomas salen volando de la antena')) if keys else {}
    return group(id, x, y, mirror(b) if flip else b, **g)

shots, sfx, ambience = [], [], []
def region(id, role, layer_ids, x, y, w, h, intent):
    x0, y0, x1, y1 = max(x, 78), max(y, 184), min(x + w, 1125), min(y + h, 1678)
    x, y, w, h = x0, y0, x1 - x0, y1 - y0
    return {'id': id, 'role': role, 'layer_ids': layer_ids, 'region': {'x': x, 'y': y, 'w': w, 'h': h}, 'intent': intent}
def ev(id, cue_word, kind, layer_ids, start, end, before, after, purpose):
    ov = [max(0, min(end, c['end']) - max(start, c['start'])) for c in captions]
    cue = cue_of(cue_word) if ov[cue_of(cue_word)] > 0.02 else max(range(len(captions)), key=ov.__getitem__)
    return {'id': id, 'cue_index': cue, 'kind': kind, 'layer_ids': layer_ids, 'start': round(start, 3), 'end': round(end, 3),
            'before': before, 'after': after, 'purpose': purpose}

# Límites de toma: al inicio de cada oración del guion
B = [0, W(12) - 0.12, W(23) - 0.12, W(37) - 0.12, W(46) - 0.12, W(60) - 0.12, W(70) - 0.12, W(88) - 0.12, W(100) - 0.12, W(118) - 0.12, DUR]
B = [round(b, 3) for b in B]
rel = lambda shot_start, t: round(t - shot_start, 3)

# ===== TOMA 1 · Gancho: la tele con nieve y el Big Bang escondido (0 – "Cuando") =====
s0, e0 = B[0], B[1]; R = lambda t: rel(s0, t)
burst_keys = [{'t': 0, 'scaleX': 0.15, 'scaleY': 0.15, 'alpha': 0}, {'t': R(W(8)), 'scaleX': 0.15, 'scaleY': 0.15, 'alpha': 0},
              {'t': R(W(8)) + 0.01, 'scaleX': 0.15, 'scaleY': 0.15, 'alpha': 1}, {'t': R(W(8) + 0.25), 'scaleX': 0.3, 'scaleY': 0.3, 'alpha': 1}, {'t': R(W(10)), 'scaleX': 0.3, 'scaleY': 0.3, 'alpha': 1},
              {'t': R(W(11) + 0.15), 'scaleX': 1, 'scaleY': 1, 'alpha': 1}]
S1_ON, S1_FULL = R(W(0)), R(W(0) + 0.5)
sh = {'start': s0, 'end': e0, 'layers': [
    stars('s1-stars', 40, (100, 220, 1100, 900), 11),
    group('s1-scene', 0, 0, [
        text('s1-label', 'TELE SIN SEÑAL', 470, 1590, size=38),
        tv('s1-tv', 330, 980, 1.9, screen_children=[
            group('s1-snow-wrap', 0, 0, [snow('s1-snow', 8, 8, 204, 164, S1_FULL, e0 - s0, seed=3)], keys=snow_reveal(S1_FULL)),
            crt_flash('s1-crt', S1_ON, S1_FULL, 'La pantalla pasa de negra a nieve cuando se nombra la nieve de la tele')]),
        dict(type='arrow', id='s1-arrow', x=634, y=976, w=536, angle=-math.pi / 2, lineWidth=6, color=LIGHT,
             keys=[{'t': 0, 'progress': 0}, {'t': R(W(10)), 'progress': 0}, {'t': R(W(11) + 0.3), 'progress': 1}],
             motion=motion('information', 'Une la nieve de la pantalla con el Big Bang que contiene')),
        burst('s1-burst', 634, 380, burst_keys, 'El Big Bang aparece al nombrarlo, conectado a la tele'),
    ])],
    'portrait': {'intent': 'Tele grande abajo del centro con su nieve; una flecha sube hasta el Big Bang arriba: la relación del gancho se lee de abajo hacia arriba.',
                 'background_ids': ['s1-stars'],
                 'regions': [region('s1-r', 'information', ['s1-scene'], 140, 220, 1000, 1440, 'Tele, flecha y estallido completos, incluida la escala final del estallido.')]},
    'b3_semantics': {'events': [
        ev('s1-snow-on', 0, 'state_change', ['s1-crt', 's1-snow-wrap'], W(0), W(0) + 0.5, 'Pantalla de la tele negra', 'Pantalla llena de nieve gris', 'Mostrar cuál es la "nieve de la tele vieja" de la que habla la frase'),
        ev('s1-link', 10, 'relationship', ['s1-arrow'], W(10), W(11) + 0.3, 'Tele con nieve y un puntito de luz arriba, sin conexión', 'Flecha completa desde la pantalla hacia arriba', 'Anticipar que en la nieve hay algo que viene de otro lugar'),
        ev('s1-bang', 10, 'state_change', ['s1-burst'], W(8), W(11) + 0.15, 'Cielo con estrellas sin estallido', 'Estallido del Big Bang completo arriba de la flecha', 'Mostrar el Big Bang como destino de la relación del gancho')],
        'graphics': [{'id': 's1-arrow', 'role': 'connector', 'event_id': 's1-link', 'relation': 'la nieve de la pantalla contiene luz del Big Bang',
                      'directed': True, 'source': {'layer_id': 's1-tv-body', 'x': 160, 'y': 0}, 'target': {'layer_id': 's1-burst-glow', 'x': 60, 'y': 120}}]}}
shots.append(sh)
sfx += [{'kind': 'file', 'path': 'sfx/estatica-tv-sintetizada.wav', 'time': round(W(0), 3), 'gain': 0.05, 'duration': round(e0 - W(0), 3), 'fadeOut': 0.3},
        {'kind': 'file', 'path': 'sfx/biblioteca/audio/artisticdude-swishes/swish-1.wav', 'time': round(W(10), 3), 'gain': 0.25}]

# ===== TOMA 2 · Living: el control cambia de canal y aparece la lluvia gris =====
s1, e1 = B[1], B[2]; R = lambda t: rel(s1, t)
press = W(16)
arm_keys = [{'t': 0, 'angle': 0.0}, {'t': R(press - 0.25), 'angle': 0.0}, {'t': R(press + 0.05), 'angle': -0.18}, {'t': R(press + 0.35), 'angle': 0.0},
            {'t': R(W(17) - 0.05), 'angle': 0.0}, {'t': R(W(17) + 0.2), 'angle': -0.18}, {'t': R(W(17) + 0.45), 'angle': 0.0}]
ch_labels = []
for i, (lbl, a, b) in enumerate([('CANAL 3', 0, press), ('CANAL 4', press + 0.05, W(17) + 0.2), ('CANAL 5', W(17) + 0.2, W(19))]):
    ch_labels.append(group(f's2-ch{i}', 0, 0, [rect(f's2-ch{i}-bg', 20, 60, 180, 56, fill='#1c1e22', r=10), text(f's2-ch{i}-t', lbl, 40, 70, size=34, color=LIGHT)],
                           **{'from': R(a), 'to': R(b)}))
S2_ON, S2_FULL = R(W(19) - 0.1), R(W(21))
sh = {'start': s1, 'end': e1, 'layers': [
    group('s2-room', 0, 0, [
        path('s2-floor', [['M', 90, 1520], ['L', 1110, 1520]], stroke=DARK, lw=6),
        path('s2-window', [['M', 150, 420], ['L', 330, 420], ['L', 330, 600], ['L', 150, 600], ['Z'], ['M', 240, 420], ['L', 240, 600], ['M', 150, 510], ['L', 330, 510]], stroke=LIGHT, lw=8),
        ell('s2-moon', 270, 440, 34, 34, fill=LIGHT),
        text('s2-time', '03:00', 860, 450, size=44, color=LIGHT)]),
    group('s2-scene', 0, 0, [
        seated_person('s2-person', 250, 1180, arm_keys=arm_keys, remote=True),
        tv('s2-tv', 700, 1080, 1.25, screen_children=ch_labels + [
            group('s2-snow-wrap', 0, 0, [snow('s2-snow', 8, 8, 204, 164, S2_FULL, e1 - s1, seed=5)], keys=snow_reveal(S2_FULL)),
            crt_flash('s2-crt', S2_ON, S2_FULL, sx0=0.05, sy0=0.05, reason='Sin canal, la pantalla se llena de lluvia gris')]),
        text('s2-label', 'SIN SEÑAL', 770, 1580, size=36, **{'from': R(W(20))})])],
    'portrait': {'intent': 'Escena de living a las tres: la persona con el control a la izquierda y la tele a la derecha; el cambio de canal y la nieve se leen en la pantalla.',
                 'background_ids': ['s2-room'],
                 'regions': [region('s2-r', 'contact', ['s2-scene'], 100, 900, 1020, 760, 'Brazo, control y pantalla juntos para que el apretar y el cambio se vean en el mismo cuadro.')]},
    'b3_semantics': {'events': [
        ev('s2-press', 16, 'action', ['s2-person-arm'], press - 0.25, W(17) + 0.45, 'Brazo quieto con el control', 'El brazo apretó el control dos veces', 'Mostrar a alguien buscando un canal que no sintoniza'),
        ev('s2-rain', 21, 'state_change', ['s2-crt', 's2-snow-wrap'], W(19) - 0.1, W(21), 'Pantalla con número de canal', 'Pantalla cubierta de lluvia gris', 'Mostrar que sin canal aparece la lluvia gris')],
        'graphics': []}}
shots.append(sh)
sfx += [{'kind': 'file', 'path': 'sfx/biblioteca/audio/kenney-interface/click_002.ogg', 'time': round(press + 0.05, 3), 'gain': 0.5},
        {'kind': 'file', 'path': 'sfx/biblioteca/audio/kenney-interface/click_002.ogg', 'time': round(W(17) + 0.2, 3), 'gain': 0.5},
        {'kind': 'file', 'path': 'sfx/estatica-tv-sintetizada.wav', 'time': round(W(19), 3), 'gain': 0.06, 'duration': round(e1 - W(19), 3), 'fadeOut': 0.2}]

# ===== TOMA 3 · Diagrama: de dónde venía casi toda la nieve =====
s2, e2 = B[2], B[3]; R = lambda t: rel(s2, t)
def source(id, x, y, kids, label, t_in, node_x=85):
    return group(id, x, y, kids + [text(f'{id}-lbl', label, -10, 150, size=34, color=LIGHT), ell(f'{id}-node', node_x - 10, 205, 20, 20, fill=LIGHT)],
                 keys=[{'t': 0, 'alpha': 0, 'y': y + 30}, {'t': R(t_in), 'alpha': 0, 'y': y + 30}, {'t': R(t_in + 0.35), 'alpha': 1, 'y': y}],
                 motion=motion('information', f'Aparece la fuente "{label}" cuando se nombra'))
plug = [rect('s3-plug-body', 30, 20, 110, 90, fill=WHITE, r=18), path('s3-plug-pins', [['M', 60, 20], ['L', 60, -10], ['M', 110, 20], ['L', 110, -10]], stroke=WHITE, lw=10),
        path('s3-plug-cable', [['M', 85, 110], ['Q', 85, 140, 120, 140]], stroke=GRAY, lw=8)]
cloud = [ell('s3-cloud-a', 0, 30, 110, 80, fill=WHITE), ell('s3-cloud-b', 60, 0, 120, 110, fill=WHITE), ell('s3-cloud-c', 140, 30, 90, 80, fill=WHITE),
         path('s3-bolt', [['M', 110, 100], ['L', 90, 140], ['L', 118, 140], ['L', 100, 180]], stroke=RED, lw=8)]
mini = [tv('s3-mini', 20, 10, 0.5), path('s3-loop', [['M', 0, 40], ['Q', -40, 140, 60, 150]], stroke=GRAY, lw=6)]
t_a, t_b, t_c = W(27), W(31), W(34)
arrows = []
def arrow(id, p0, p1, t_in, reason):
    w, ang = math.hypot(p1[0] - p0[0], p1[1] - p0[1]), math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    return dict(type='arrow', id=id, x=p0[0], y=p0[1], w=round(w, 2), angle=round(ang, 4), lineWidth=6, color=LIGHT,
                keys=[{'t': 0, 'progress': 0}, {'t': R(t_in + 0.4), 'progress': 0}, {'t': R(t_in + 0.9), 'progress': 1}], motion=motion('information', reason))
TVX, TVY, TVS = 470, 1180, 1.05
tv_pt = lambda lx, ly: (TVX + lx * TVS, TVY + ly * TVS)
sh = {'start': s2, 'end': e2, 'layers': [
    group('s3-scene', 0, 0, [
        text('s3-title', 'DE DÓNDE VENÍA LA NIEVE', 160, 260, size=56, color=WHITE),
        tv('s3-tv', TVX, TVY, TVS, screen_children=[snow('s3-snow', 8, 8, 204, 164, 0, e2 - s2, seed=9)],
           keys=[{'t': 0, 'y': TVY + 120, 'alpha': 0}, {'t': 0.1, 'y': TVY + 120, 'alpha': 1}, {'t': R(W(25)), 'y': TVY}],
           motion=motion('information', 'La tele sube al centro del diagrama para recibir las fuentes del ruido')),
        source('s3-src-plug', 170, 560, plug, 'APARATOS', t_a),
        source('s3-src-cloud', 520, 500, cloud, 'ATMÓSFERA', t_b, node_x=115),
        source('s3-src-tv', 880, 580, mini, 'LA TELE', t_c, node_x=100),
        arrow('s3-arr-plug', (170 + 85, 560 + 215), tv_pt(60, 20), t_a, 'Une los aparatos con la tele que capta su ruido'),
        arrow('s3-arr-cloud', (520 + 115, 500 + 215), tv_pt(160, 0), t_b, 'Une la atmósfera con la tele'),
        arrow('s3-arr-tv', (880 + 100, 580 + 215), tv_pt(280, 20), t_c, 'Une la propia tele con su pantalla'),
        text('s3-mostly', 'CASI TODA', 520, 1540, size=40, color=LABEL)])],
    'portrait': {'intent': 'Diagrama vertical: tres fuentes arriba que aparecen en orden y bajan con flechas hasta una sola tele abajo.',
                 'background_ids': [],
                 'regions': [region('s3-r', 'information', ['s3-scene'], 120, 230, 1000, 1430, 'Fuentes, flechas y tele visibles completas durante cada aparición.')]},
    'b3_semantics': {'events': [
        ev('s3-tv-in', 23, 'state_change', ['s3-tv'], s2 + 0.1, W(25), 'Cuadro vacío con el título', 'Tele con nieve en el centro de abajo', 'Poner la tele como destino de las fuentes que se van a nombrar'),
        ev('s3-plug', 27, 'relationship', ['s3-src-plug', 's3-arr-plug'], t_a, t_a + 0.95, 'Solo la tele con nieve', 'Enchufe "APARATOS" unido a la tele con una flecha', 'Mostrar la primera fuente del ruido'),
        ev('s3-cloud', 31, 'relationship', ['s3-src-cloud', 's3-arr-cloud'], t_b, t_b + 0.95, 'Una fuente unida a la tele', 'Nube "ATMÓSFERA" unida a la tele', 'Mostrar la segunda fuente del ruido'),
        ev('s3-self', 35, 'relationship', ['s3-src-tv', 's3-arr-tv'], t_c, t_c + 0.95, 'Dos fuentes unidas a la tele', 'La propia tele también apunta a la pantalla', 'Mostrar que la tele misma produce parte del ruido')],
        'graphics': [
            {'id': 's3-arr-plug', 'role': 'connector', 'event_id': 's3-plug', 'relation': 'los aparatos eléctricos meten ruido en la tele', 'directed': True,
             'source': {'layer_id': 's3-src-plug-node', 'x': 10, 'y': 10}, 'target': {'layer_id': 's3-tv-body', 'x': 60, 'y': 20}},
            {'id': 's3-arr-cloud', 'role': 'connector', 'event_id': 's3-cloud', 'relation': 'la atmósfera mete ruido en la tele', 'directed': True,
             'source': {'layer_id': 's3-src-cloud-node', 'x': 10, 'y': 10}, 'target': {'layer_id': 's3-tv-body', 'x': 160, 'y': 0}},
            {'id': 's3-arr-tv', 'role': 'connector', 'event_id': 's3-self', 'relation': 'la propia tele genera parte de su ruido', 'directed': True,
             'source': {'layer_id': 's3-src-tv-node', 'x': 10, 'y': 10}, 'target': {'layer_id': 's3-tv-body', 'x': 280, 'y': 20}}]}}
shots.append(sh)
for t in (t_a, t_b, t_c):
    sfx.append({'kind': 'file', 'path': 'sfx/biblioteca/audio/kenney-interface/tick_002.ogg', 'time': round(t + 0.2, 3), 'gain': 0.45})

# ===== TOMA 4 · Una pequeña parte llegaba de mucho más lejos =====
s3, e3 = B[3], B[4]; R = lambda t: rel(s3, t)
dot_keys = [{'t': 0, 'y': 330, 'alpha': 0}, {'t': R(W(41) - 0.2) - 0.01, 'y': 330, 'alpha': 0}, {'t': R(W(41) - 0.2), 'y': 330, 'alpha': 1}, {'t': R(W(45) + 0.3), 'y': 1240, 'alpha': 1}]
sh = {'start': s3, 'end': e3, 'layers': [
    stars('s4-stars', 60, (90, 200, 1110, 1000), 21),
    group('s4-scene', 0, 0, [
        group('s4-far', 0, 0, [ell('s4-far-a', 560, 230, 90, 90, fill='#3a3d42'), ell('s4-far-b', 584, 254, 42, 42, fill=LIGHT)]),
        dict(type='line', id='s4-path', points=[[605, 320], [605, 1272]], lineWidth=4, color=MID,
             keys=[{'t': 0, 'progress': 0}, {'t': R(W(37)), 'progress': 0}, {'t': R(W(40)), 'progress': 1}],
             motion=motion('information', 'El camino largo desde muy lejos hasta la tele')),
        group('s4-photon', 590, 330, [ell('s4-photon-dot', 0, 0, 30, 30, fill=WHITE)], keys=dot_keys,
              motion=motion('information', 'La pequeña parte viaja desde lo lejano hasta la antena')),
        tv('s4-tv', 500, 1300, 0.7, screen_children=[snow('s4-snow', 8, 8, 204, 164, 0, e3 - s3, seed=13)]),
        text('s4-label', 'MUCHO MÁS LEJOS', 380, 1580, size=40, color=LIGHT, **{'from': R(W(43))})])],
    'portrait': {'intent': 'Composición alta: un punto lejano arriba y la tele chica abajo; el largo recorrido vertical muestra la distancia.',
                 'background_ids': ['s4-stars'],
                 'regions': [region('s4-r', 'information', ['s4-scene'], 300, 200, 650, 1460, 'Todo el recorrido del punto desde arriba hasta la antena de la tele.')]},
    'b3_semantics': {'events': [
        ev('s4-route', 40, 'relationship', ['s4-path'], W(37), W(40), 'Punto lejano y tele sin conexión', 'Línea completa del punto lejano a la tele', 'Mostrar que una parte del ruido llega desde muy lejos'),
        ev('s4-travel', 43, 'action', ['s4-photon'], W(41) - 0.2, W(45) + 0.3, 'Partícula arriba, junto al punto lejano', 'Partícula llegó a la antena de la tele', 'Mostrar que esa parte viaja y llega a la tele')],
        'graphics': [{'id': 's4-path', 'role': 'connector', 'event_id': 's4-route', 'relation': 'una pequeña parte del ruido llega desde muy lejos hasta la tele', 'directed': False,
                      'source': {'layer_id': 's4-far-a', 'x': 45, 'y': 90}, 'target': {'layer_id': 's4-tv-ant', 'x': 150, 'y': -40}}]}}
shots.append(sh)
sfx.append({'kind': 'file', 'path': 'sfx/biblioteca/audio/artisticdude-swishes/swish-1.wav', 'time': round(W(45) + 0.2, 3), 'gain': 0.2})

# ===== TOMA 5 · Fondo cósmico de microondas: el universo recién nacido =====
s4, e4 = B[4], B[5]; R = lambda t: rel(s4, t)
rings = []
for i in range(3):
    t_in = W(53) + i * 0.25
    rings.append(group(f's5-ring{i}', 640, 900, [ell(f's5-ring{i}-e', -120, -120, 240, 240, fill='none', stroke=LIGHT if i == 0 else GRAY, lineWidth=6)],
                       scaleX=0.4, scaleY=0.4,
                       keys=[{'t': 0, 'scaleX': 0.4, 'scaleY': 0.4, 'alpha': 0}, {'t': R(t_in) - 0.01, 'scaleX': 0.4, 'scaleY': 0.4, 'alpha': 0}, {'t': R(t_in), 'scaleX': 0.4, 'scaleY': 0.4, 'alpha': 1},
                             {'t': R(t_in + 1.6), 'scaleX': 2.4 + i * 0.6, 'scaleY': 2.4 + i * 0.6, 'alpha': 0.55}],
                       motion=motion('information', 'La luz del universo recién nacido se expande hacia afuera')))
sh = {'start': s4, 'end': e4, 'layers': [
    stars('s5-stars', 50, (90, 220, 1110, 1500), 31),
    group('s5-scene', 0, 0, [
        group('s5-title', 0, 0, [text('s5-t1', 'FONDO CÓSMICO', 260, 300, size=72, color=WHITE), text('s5-t2', 'DE MICROONDAS', 300, 390, size=56, color=LABEL)],
              keys=[{'t': 0, 'alpha': 0}, {'t': R(W(48)), 'alpha': 0}, {'t': R(W(48) + 0.4), 'alpha': 1}]),
        burst('s5-burst', 640, 900, [{'t': 0, 'scaleX': 0.1, 'scaleY': 0.1}, {'t': R(W(46)), 'scaleX': 0.1, 'scaleY': 0.1}, {'t': R(W(49)), 'scaleX': 0.75, 'scaleY': 0.75}],
              'El origen del universo crece en el centro cuando se presenta el fondo cósmico'),
        *rings,
        text('s5-label', 'UNIVERSO RECIÉN NACIDO', 300, 1580, size=40, color=LIGHT, **{'from': R(W(57))})])],
    'portrait': {'intent': 'Título arriba, el estallido en el centro y anillos que se abren hasta casi llenar el cuadro vertical.',
                 'background_ids': ['s5-stars'],
                 'regions': [region('s5-r', 'information', ['s5-scene'], 90, 280, 1030, 1380, 'Título, estallido y anillos completos durante toda la expansión.')]},
    'b3_semantics': {'events': [
        ev('s5-origin', 48, 'state_change', ['s5-burst'], W(46), W(49), 'Punto pequeño en el centro', 'Estallido grande en el centro', 'Presentar el origen de esa luz cuando se nombra el fondo cósmico'),
        ev('s5-expand', 53, 'state_change', [f's5-ring{i}' for i in range(3)], W(53), W(53) + 0.5 + 1.6, 'Estallido sin anillos', 'Anillos de luz abiertos alrededor del estallido', 'Mostrar la luz que dejó el universo al nacer expandiéndose')],
        'graphics': []}}
shots.append(sh)
sfx.append({'kind': 'file', 'path': 'sfx/biblioteca/audio/artisticdude-swishes/swish-1.wav', 'time': round(W(53), 3), 'gain': 0.18})

# ===== TOMA 6 · Años sesenta: dos científicos y una antena =====
s5, e5 = B[5], B[6]; R = lambda t: rel(s5, t)
point_keys = [{'t': 0, 'angle': 0.0}, {'t': R(W(64)), 'angle': 0.0}, {'t': R(W(65) + 0.3), 'angle': -2.0}]
q_keys = [{'t': 0, 'alpha': 0, 'y': 980, 'scaleX': 0.3, 'scaleY': 0.3}, {'t': R(W(68)), 'alpha': 1, 'y': 980, 'scaleX': 0.3, 'scaleY': 0.3}, {'t': R(W(69) + 0.2), 'alpha': 1, 'y': 930, 'scaleX': 1, 'scaleY': 1}]
horn = [path('s6-horn-shape', [['M', 0, 170], ['L', 420, 0], ['L', 420, 340], ['Z']], fill=WHITE, stroke='none', lw=1),
        rect('s6-horn-mouth', 405, 0, 30, 340, fill=LIGHT, r=10),
        path('s6-horn-stand', [['M', 120, 230], ['L', 90, 420], ['M', 300, 300], ['L', 330, 420], ['M', 60, 420], ['L', 360, 420]], stroke=GRAY, lw=12)]
sh = {'start': s5, 'end': e5, 'layers': [
    group('s6-scene', 0, 0, [
        group('s6-year', 0, 0, [text('s6-year-t', 'AÑOS 60', 430, 290, size=84, color=WHITE), rect('s6-year-line', 430, 395, 330, 6, fill=RED, r=3)],
              keys=[{'t': 0, 'alpha': 0, 'y': 40}, {'t': R(W(61)), 'alpha': 0, 'y': 40}, {'t': R(W(62) + 0.2), 'alpha': 1, 'y': 0}],
              motion=motion('information', 'Fija la época cuando se dice "en los años sesenta"')),
        group('s6-antenna', 600, 640, horn),
        standing('s6-sci-a', 260, 1320, arm_keys=point_keys, arm_reason='Un científico señala la antena que encontró la señal'),
        standing('s6-sci-b', 450, 1330, coat=LIGHT),
        group('s6-q', 360, 980, [path('s6-q-hook', [['M', 0, 30], ['Q', 0, 0, 35, 0], ['Q', 70, 0, 70, 32], ['Q', 70, 58, 40, 70], ['L', 40, 92]], stroke=LIGHT, lw=14),
                                  ell('s6-q-dot', 31, 108, 18, 18, fill=LIGHT)], keys=q_keys, pivotX=35, pivotY=60,
              motion=motion('actor', 'Los signos de pregunta muestran que no la estaban buscando')),
        text('s6-label', 'SIN BUSCARLA', 640, 1590, size=40, color=LABEL, **{'from': R(W(68))})])],
    'portrait': {'intent': 'La época arriba; la antena de cuerno grande a la derecha y los dos científicos abajo a la izquierda, mirando hacia ella.',
                 'background_ids': [],
                 'regions': [region('s6-r', 'actor', ['s6-scene'], 130, 260, 990, 1400, 'Científicos de cuerpo entero, brazo que señala y antena completa.')]},
    'b3_semantics': {'events': [
        ev('s6-era', 62, 'state_change', ['s6-year'], W(61), W(62) + 0.2, 'Escena sin fecha', 'Rótulo "AÑOS 60" visible', 'Ubicar la historia en el tiempo'),
        ev('s6-point', 65, 'action', ['s6-sci-a-arm'], W(64), W(65) + 0.3, 'Brazo del científico abajo', 'Brazo levantado señalando la antena', 'Mostrar quiénes encontraron la señal y con qué'),
        ev('s6-surprise', 69, 'state_change', ['s6-q'], W(68), W(69) + 0.2, 'Científicos sin reacción', 'Signo de pregunta sobre ellos', 'Mostrar que el hallazgo fue sin querer')],
        'graphics': []}}
shots.append(sh)
sfx.append({'kind': 'file', 'path': 'sfx/biblioteca/audio/kenney-interface/tick_004.ogg', 'time': round(W(69), 3), 'gain': 0.4})

# ===== TOMA 7 · La antena, el ruido que no se va y las palomas =====
s6, e6 = B[6], B[7]; R = lambda t: rel(s6, t)
knob_keys = [{'t': 0, 'angle': 0}, {'t': R(W(76)), 'angle': 0}, {'t': R(W(77) + 0.2), 'angle': 1.2}, {'t': R(W(78) + 0.2), 'angle': -0.6}]
wave_pts = lambda amp, ph: [[20 + i * 14, 70 + amp * math.sin(i * 0.9 + ph) * (0.6 + 0.4 * ((i * 7919) % 5) / 5)] for i in range(30)]
wave = []
for k in range(4):
    keys, t = [], 0.0
    while t <= e6 - s6:
        keys.append({'t': round(t, 3), 'alpha': 1 if int(round(t / 0.2)) % 4 == k else 0.25}); t += 0.2
    wave.append(dict(type='line', id=f's7-wave{k}', points=wave_pts(34, k * 1.3), lineWidth=4, color=LIGHT, keys=keys))
fly_a = [{'t': 0, 'x': 0, 'y': 0, 'alpha': 1}, {'t': R(W(80)), 'x': 0, 'y': 0, 'alpha': 1}, {'t': R(W(83) + 0.2), 'x': -560, 'y': -200, 'alpha': 1}, {'t': R(W(83) + 0.2) + 0.01, 'x': -560, 'y': -200, 'alpha': 0}]  # se pierde de vista al llegar al borde de la zona
fly_b = [{'t': 0, 'x': 0, 'y': 0, 'alpha': 1}, {'t': R(W(81)), 'x': 0, 'y': 0, 'alpha': 1}, {'t': R(W(83) + 0.5), 'x': -320, 'y': -170, 'alpha': 1}, {'t': R(W(83) + 0.5) + 0.01, 'x': -320, 'y': -170, 'alpha': 0}]
still = [{'t': 0, 'alpha': 0, 'y': 40}, {'t': R(W(84)), 'alpha': 1, 'y': 40}, {'t': R(W(85)), 'alpha': 1, 'y': 0}]
sh = {'start': s6, 'end': e6, 'layers': [
    group('s7-scene', 0, 0, [
        group('s7-antenna', 520, 330, [path('s7-horn-shape', [['M', 0, 150], ['L', 380, 0], ['L', 380, 300], ['Z']], fill=WHITE, stroke='none', lw=1),
                                       rect('s7-horn-mouth', 365, 0, 28, 300, fill=LIGHT, r=10)]),
        group('s7-incoming', 960, 380, [path(f's7-in{k}', [['M', 40 + 34 * k, 0], ['Q', 10 + 34 * k, 100, 40 + 34 * k, 200]], stroke=LIGHT, lw=6) for k in range(3)],
              keys=[{'t': 0, 'x': 830, 'alpha': 0}, {'t': R(W(71)) - 0.01, 'x': 830, 'alpha': 0}, {'t': R(W(71)), 'x': 830, 'alpha': 1}, {'t': R(W(74) + 0.1), 'x': 770, 'alpha': 1}],
              motion=motion('information', 'Las ondas del ruido entran en la boca de la antena')),
        group('s7-birds', 830, 470, [group('s7-bird-a-wrap', 0, 0, [bird('s7-bird-a', 0, 0, None)], keys=fly_a,
                                           motion=motion('actor', 'La primera paloma sale de la antena')),
                                     group('s7-bird-b-wrap', 60, 90, [bird('s7-bird-b', 0, 0, None, flip=True)], keys=fly_b,
                                           motion=motion('actor', 'La segunda paloma sale de la antena'))]),
        group('s7-meter', 200, 860, [rect('s7-meter-body', 0, 0, 480, 300, fill=LIGHT, r=28), rect('s7-meter-screen', 24, 24, 432, 170, fill=SCREEN, r=14),
                                     group('s7-meter-wave', 20, 40, wave), text('s7-meter-lbl', 'RUIDO', 160, 220, size=40, color=DARK),
                                     group('s7-knob', 400, 230, [ell('s7-knob-e', -34, -34, 68, 68, fill=GRAY), rect('s7-knob-mark', -4, -32, 8, 30, fill=WHITE, r=3)],
                                           keys=knob_keys, motion=motion('prop', 'Giran la perilla para sacar el ruido'))]),
        standing('s7-sci', 860, 1420, arm_keys=[{'t': 0, 'angle': 0}, {'t': R(W(75)), 'angle': 0}, {'t': R(W(76) + 0.1), 'angle': 1.1}],
                 arm_reason='El científico estira el brazo hacia la perilla del medidor', flip=True),
        group('s7-still', 0, 0, [text('s7-still-t', 'SIGUE AHÍ', 300, 1230, size=56, color=RED), rect('s7-still-line', 300, 1300, 300, 6, fill=RED, r=3)], keys=still,
              motion=motion('information', 'Marca que el ruido seguía después de todo')),
    ])],
    'portrait': {'intent': 'Antena arriba con las palomas, medidor con el ruido en el medio y el científico abajo a la derecha que gira la perilla.',
                 'background_ids': [],
                 'regions': [region('s7-r', 'contact', ['s7-scene'], 100, 200, 1020, 1460, 'Antena, salida completa de las palomas, mano del científico y perilla del medidor.')]},
    'b3_semantics': {'events': [
        ev('s7-catch', 72, 'state_change', ['s7-incoming'], W(71), W(74) + 0.1, 'Antena sola, sin ondas', 'Ondas llegando a la boca de la antena', 'Mostrar que la antena captaba un ruido'),
        ev('s7-reach', 74, 'action', ['s7-sci-arm'], W(75), W(76) + 0.1, 'Brazo del científico abajo', 'Brazo estirado hacia el medidor', 'Mostrar que intentan eliminar el ruido'),
        ev('s7-turn', 78, 'action', ['s7-knob'], W(76), W(78) + 0.2, 'Perilla en su lugar', 'Perilla girada de un lado al otro', 'Mostrar el intento de sacar el ruido sin lograrlo'),
        ev('s7-birds', 83, 'action', ['s7-bird-a-wrap', 's7-bird-b-wrap'], W(80), W(83) + 0.5, 'Dos palomas dentro de la antena', 'Las palomas se fueron volando', 'Mostrar que hasta sacaron a las palomas'),
        ev('s7-persist', 87, 'state_change', ['s7-still'], W(84), W(85), 'Medidor con ruido, sin marca', 'Rótulo rojo "SIGUE AHÍ" bajo el ruido', 'Remarcar que el ruido no se fue')],
        'graphics': [{'id': f's7-wave{k}', 'role': 'signal', 'relation': 'ruido en el medidor'} for k in range(4)]}}
for g in sh['b3_semantics']['graphics']: g.pop('relation')
shots.append(sh)
sfx += [{'kind': 'file', 'path': 'sfx/biblioteca/audio/kenney-interface/switch_003.ogg', 'time': round(W(77), 3), 'gain': 0.4},
        {'kind': 'file', 'path': 'sfx/estatica-tv-sintetizada.wav', 'time': round(s6 + 0.1, 3), 'gain': 0.035, 'duration': round(e6 - s6 - 0.2, 3), 'fadeIn': 0.3, 'fadeOut': 0.3},
        {'kind': 'file', 'path': 'sfx/biblioteca/audio/isaiah-birds/birds-isaiah658_0.ogg', 'time': round(W(80), 3), 'gain': 0.35, 'offset': 0.0, 'duration': 1.6, 'fadeIn': 0.05, 'fadeOut': 0.4}]

# ===== TOMA 8 · El eco del Big Bang y el Premio Nobel =====
s7, e7 = B[7], B[8]; R = lambda t: rel(s7, t)
ANT_X, ANT_Y = 640, 1100
_d = (ANT_X + 45 - 300, ANT_Y + 45 - 820); _n = math.hypot(*_d); _u = (_d[0] / _n, _d[1] / _n)
ECHO_LOCAL = (60 + 60 * _u[0], 60 + 60 * _u[1])            # borde del brillo del estallido, en coordenadas del brillo
ECHO_SRC = (300 + 0.8 * 60 * _u[0], 820 + 0.8 * 60 * _u[1])  # el mismo punto en el lienzo (estallido a escala 0.8)
def arrow_pts(id, p0, p1, keys, reason):
    w, ang = math.hypot(p1[0] - p0[0], p1[1] - p0[1]), math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    return dict(type='arrow', id=id, x=round(p0[0], 2), y=round(p0[1], 2), w=round(w, 2), angle=round(ang, 4), lineWidth=6, color=LIGHT,
                keys=keys, motion=motion('information', reason))
medal_keys = [{'t': 0, 'y': 380, 'alpha': 0}, {'t': R(W(97)), 'y': 380, 'alpha': 0}, {'t': R(W(99) + 0.1), 'y': 560, 'alpha': 1}]
sh = {'start': s7, 'end': e7, 'layers': [
    stars('s8-stars', 30, (90, 220, 600, 800), 41),
    group('s8-scene', 0, 0, [
        burst('s8-burst', 300, 820, [{'t': 0, 'scaleX': 0.6, 'scaleY': 0.6}, {'t': R(W(89)), 'scaleX': 0.6, 'scaleY': 0.6}, {'t': R(W(90)), 'scaleX': 0.8, 'scaleY': 0.8}],
              'El Big Bang se reafirma cuando se dice que era su eco', size=0.6),
        group('s8-antenna', ANT_X, ANT_Y, [path('s8-stand', [['M', 200, 200], ['L', 230, 330]], stroke=GRAY, lw=12),
                                           rect('s8-base', 170, 320, 120, 22, fill=GRAY, r=8),
                                           path('s8-horn-shape', [['M', 230, 230], ['L', 0, 90], ['L', 90, 0], ['Z']], fill=WHITE, stroke='none', lw=1)]),
        arrow_pts('s8-echo', ECHO_SRC, (ANT_X + 45, ANT_Y + 45),
             keys=[{'t': 0, 'progress': 0}, {'t': R(W(90)), 'progress': 0}, {'t': R(W(93)), 'progress': 1}],
             reason='El eco del Big Bang llega hasta la antena'),
        group('s8-medal', 760, 380, [path('s8-ribbon', [['M', 40, -120], ['L', 70, 20], ['M', 140, -120], ['L', 110, 20]], stroke=RED, lw=18),
                                     ell('s8-medal-disc', 0, 0, 180, 180, fill=WHITE), ell('s8-medal-in', 22, 22, 136, 136, fill=LIGHT),
                                     text('s8-medal-t', 'NOBEL', 40, 72, size=34, color=DARK)],
              keys=medal_keys, motion=motion('prop', 'La medalla del Nobel cae sobre la escena')),
        text('s8-label', 'ECO DEL BIG BANG', 160, 1590, size=40, color=LIGHT, **{'from': R(W(90))})])],
    'portrait': {'intent': 'Big Bang arriba a la izquierda, la antena abajo a la derecha recibe la flecha del eco; la medalla baja en el espacio libre de arriba a la derecha.',
                 'background_ids': ['s8-stars'],
                 'regions': [region('s8-r', 'information', ['s8-scene'], 120, 230, 1000, 1430, 'Estallido, flecha completa, antena y medalla.')]},
    'b3_semantics': {'events': [
        ev('s8-echo-ev', 90, 'relationship', ['s8-echo', 's8-burst'], W(89), W(93), 'Big Bang y antena sin conexión', 'Flecha completa del Big Bang a la antena', 'Explicar que el ruido era el eco del Big Bang'),
        ev('s8-nobel', 98, 'state_change', ['s8-medal'], W(97), W(99) + 0.1, 'Escena sin medalla', 'Medalla del Nobel colgando arriba', 'Mostrar el premio que les valió el hallazgo')],
        'graphics': [{'id': 's8-echo', 'role': 'connector', 'event_id': 's8-echo-ev', 'relation': 'el eco del Big Bang llega a la antena', 'directed': True,
                      'source': {'layer_id': 's8-burst-glow', 'x': ECHO_LOCAL[0], 'y': ECHO_LOCAL[1]}, 'target': {'layer_id': 's8-horn-shape', 'x': 45, 'y': 45}}]}}
shots.append(sh)
sfx.append({'kind': 'file', 'path': 'sfx/biblioteca/audio/kenney-rpg/handleCoins.ogg', 'time': round(W(99), 3), 'gain': 0.3, 'duration': 0.6, 'fadeOut': 0.2})

# ===== TOMA 9 · Cada vez que mirabas la nieve, veías el comienzo de todo =====
s8, e8 = B[8], B[9]; R = lambda t: rel(s8, t)
spark = burst('s9-spark', 110, 90, [{'t': 0, 'scaleX': 0.12, 'scaleY': 0.12, 'alpha': 0}, {'t': R(W(114)), 'scaleX': 0.12, 'scaleY': 0.12, 'alpha': 0},
                                     {'t': R(W(114)) + 0.01, 'scaleX': 0.12, 'scaleY': 0.12, 'alpha': 1},
                                     {'t': R(W(116)), 'scaleX': 0.45, 'scaleY': 0.45, 'alpha': 1}], 'Dentro de la nieve aparece el comienzo de todo', size=0.45)
sh = {'start': s8, 'end': e8, 'layers': [
    group('s9-room', 0, 0, [path('s9-floor', [['M', 90, 1520], ['L', 1110, 1520]], stroke=DARK, lw=6), text('s9-time', '03:00', 860, 450, size=44, color=LIGHT)]),
    group('s9-scene', 0, 0, [
        seated_person('s9-person', 250, 1180, head_keys=[{'t': 0, 'angle': 0}, {'t': R(W(105)), 'angle': 0}, {'t': R(W(107)), 'angle': 0.22}]),
        tv('s9-tv', 650, 1000, 1.4, screen_children=[snow('s9-snow', 8, 8, 204, 164, 0, e8 - s8, seed=17), spark]),
        text('s9-label', 'EL COMIENZO DE TODO', 520, 1590, size=38, color=LIGHT, **{'from': R(W(115))})])],
    'portrait': {'intent': 'Vuelta al living: la persona se inclina hacia la tele grande y dentro de la nieve aparece una chispa del Big Bang.',
                 'background_ids': ['s9-room'],
                 'regions': [region('s9-r', 'actor', ['s9-scene'], 100, 820, 1020, 840, 'Persona, cabeza que se inclina y pantalla completa con la chispa.')]},
    'b3_semantics': {'events': [
        ev('s9-lean', 107, 'action', ['s9-person-head'], W(105), W(107), 'Cabeza derecha', 'Cabeza inclinada hacia la pantalla', 'Mostrar que alguien mira la nieve con atención'),
        ev('s9-spark-ev', 115, 'state_change', ['s9-spark'], W(114), W(116), 'Pantalla solo con nieve', 'Una chispa del Big Bang dentro de la nieve', 'Cerrar la idea: en la nieve había un poquito del comienzo de todo')],
        'graphics': []}}
shots.append(sh)
sfx += [{'kind': 'file', 'path': 'sfx/estatica-tv-sintetizada.wav', 'time': round(s8 + 0.05, 3), 'gain': 0.045, 'duration': round(e8 - s8 - 0.1, 3), 'fadeIn': 0.3, 'fadeOut': 0.3},
        {'kind': 'file', 'path': 'sfx/biblioteca/audio/kenney-interface/tick_004.ogg', 'time': round(W(115), 3), 'gain': 0.4}]

# ===== TOMA 10 · Cierre: ¿llegaste a ver esa lluvia en tu casa? =====
s9, e9 = B[9], B[10]; R = lambda t: rel(s9, t)
house = [path('s10-roof', [['M', 0, 300], ['L', 330, 40], ['L', 660, 300], ['Z']], fill=GRAY, stroke='none', lw=1),
         rect('s10-wall', 40, 300, 580, 520, fill=WHITE, r=10),
         rect('s10-window', 120, 400, 420, 300, fill=SCREEN, r=12),
         rect('s10-door', 270, 720, 120, 100, fill=GRAY, r=8)]
sh = {'start': s9, 'end': e9, 'layers': [
    stars('s10-stars', 40, (90, 200, 1110, 600), 51),
    group('s10-scene', 0, 0, [
        group('s10-house', 300, 620, house + [tv('s10-tv', 200, 470, 0.55, screen_children=[snow('s10-snow', 8, 8, 204, 164, 0, e9 - s9, seed=23)])]),
        group('s10-q', 920, 520, [text('s10-q-t', '?', 0, 0, size=180, color=WHITE)],
              keys=[{'t': 0, 'alpha': 0, 'y': 560}, {'t': R(W(118)), 'alpha': 0, 'y': 560}, {'t': R(W(120)), 'alpha': 1, 'y': 500}],
              motion=motion('information', 'La pregunta final aparece sobre la casa')),
        group('s10-glow', 420, 1020, [rect('s10-glow-r', 0, 0, 420, 300, fill='#ffffff', r=12)],
              pivotX=210, pivotY=150, keys=[{'t': 0, 'alpha': 0.12, 'scaleX': 0.02, 'scaleY': 0.02}, {'t': R(W(121)), 'alpha': 0.12, 'scaleX': 0.02, 'scaleY': 0.02}, {'t': R(W(122) + 0.2), 'alpha': 0.12, 'scaleX': 1, 'scaleY': 1}],
              motion=motion('information', 'La ventana se ilumina con la luz de la tele al nombrar esa lluvia')),
        text('s10-label', 'EN TU CASA', 520, 1590, size=40, color=LIGHT, **{'from': R(W(123))})])],
    'portrait': {'intent': 'Una casa de noche con la tele con nieve en la ventana; la pregunta aparece al costado y la ventana se ilumina.',
                 'background_ids': ['s10-stars'],
                 'regions': [region('s10-r', 'information', ['s10-scene'], 260, 400, 860, 1260, 'Casa completa, ventana con la tele y signo de pregunta.')]},
    'b3_semantics': {'events': [
        ev('s10-ask', 119, 'state_change', ['s10-q'], W(118), W(120), 'Casa sin pregunta', 'Signo de pregunta grande junto a la casa', 'Abrir la pregunta final al espectador'),
        ev('s10-light', 122, 'state_change', ['s10-glow'], W(121), W(122) + 0.2, 'Ventana oscura con la tele', 'Ventana iluminada por la tele', 'Relacionar la lluvia de la tele con la casa de quien mira')],
        'graphics': []}}
shots.append(sh)
sfx += [{'kind': 'file', 'path': 'sfx/biblioteca/audio/kenney-interface/click_002.ogg', 'time': round(W(119), 3), 'gain': 0.4}]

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
        if re.search(r'-snow-p\d$|^s7-wave\d$', l.get('id', '')): ks = []   # la estática se funde a propósito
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

def snow_patterns(layers):
    for l in layers:
        if l.get('type') == 'group':
            if re.search(r'-snow-p\d$', l['id']): yield l['id']
            yield from snow_patterns(l['children'])
for s in shots:
    g = s.setdefault('b3_semantics', {}).setdefault('graphics', [])
    have = {x['id'] for x in g}
    g += [{'id': i, 'role': 'signal', 'relation': 'estática de la tele sin canal (ruido visual, no es acción)'} for i in snow_patterns(s['layers']) if i not in have]

project = {
    'version': 1, 'style': 'B3', 'width': 1080, 'height': 1920, 'fps': 30,
    'voice': {'path': 'audio/narration.wav', 'lead': LEAD, 'tail': TAIL},
    'captions': captions, 'shots': shots, 'sfx': sfx,
    'ambience': [{'path': 'sfx/tono-ambiente-sintetizado.wav', 'start': 0, 'end': DUR, 'gain': 0.03, 'fadeIn': 1, 'fadeOut': 1.5}],
    'reference_review': {'author_id': 'fabrica-director-claude', 'capability': {
        'mode': 'sample_target',
        'environment': 'Contenedor Linux en la nube: Node 22, FFmpeg 6.1, @napi-rs/canvas, runtime B1-B4 de la skill (commit f7604b4), Whisper small local, voz Gemini TTS',
        'limitations': []}},
    'television': {'enabled': not TV_CLEAN, 'intensity': 0.45},
    'portrait': {'safe_area': {'left': 0.06, 'right': 0.12, 'top': 0.08, 'bottom': 0.18}},
}
# Sin música por pedido explícito del usuario (docs/evidencia/usuario-sin-musica.md); CON_MUSICA=1 la vuelve a poner.
if os.environ.get('CON_MUSICA') == '1':
    project['music'] = {'path': 'sfx/biblioteca/audio/music/bgm-cipher.mp3', 'gain': 0.055}
json.dump(project, open(OUT, 'w'), ensure_ascii=False, indent=1)
print(OUT, 'duración', DUR, 'tomas', len(shots), 'subtítulos', len(captions))
