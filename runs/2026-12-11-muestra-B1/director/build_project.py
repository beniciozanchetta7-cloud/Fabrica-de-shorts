#!/usr/bin/env python3
"""Muestra B1 (dibujo a mano minimalista), 9:16 nativo, ~18 s.
Misma historia que la muestra B3 (primeras 4 oraciones) para comparar estilos con la misma voz.
Arte: personaje y objetos generados con Cloudflare FLUX.2 klein 9B con las referencias oficiales de B1
(arte/gen + recibos), recortados; la estática de la pantalla y el papel los dibuja el código.
Plano de diseño: 1280 x 2275.56. Zona útil: x 77-1126, y 182-1680 (encima de la banda de subtítulos)."""
import json, math
from pathlib import Path
from PIL import Image

RUN = Path(__file__).resolve().parent.parent
OUT = RUN / 'project.json'
words = json.load(open(RUN / 'audio/words.json'))['words']
LEAD, TAIL = 0.3, 0.5
AUDIO_LEN = 17.45
W = lambda i: round(words[i]['start'] + LEAD, 3)
WE = lambda i: round(words[i]['end'] + LEAD, 3)
DUR = round(AUDIO_LEN + LEAD + TAIL, 3)

# ---------- subtítulos (frases cortas, una línea, en minúscula como B1) ----------
CUES = [(0, 5), (6, 8), (9, 11), (12, 14), (15, 16), (17, 18), (19, 22), (23, 25), (26, 28), (29, 31), (32, 36), (37, 40), (41, 45)]
captions = []
for k, (a, b) in enumerate(CUES):
    end = W(CUES[k + 1][0]) - 0.02 if k + 1 < len(CUES) else DUR - 0.15
    if k + 1 < len(CUES): end = min(end, WE(b) + 0.9)
    captions.append({'start': W(a), 'end': round(end, 3), 'text': ' '.join(w['word'] for w in words[a:b + 1])})
assert ' '.join(c['text'] for c in captions) == ' '.join(w['word'] for w in words)

ART = RUN / 'arte/final'
size = {p.stem: Image.open(p).size for p in ART.glob('*.png')}
INK, RED, SOFT = '#191916', '#d94b3d', '#6f7378'

def img(id, name, x, y, w, keys=None, motion=None, **kw):
    iw, ih = size[name]
    l = {'type': 'image', 'id': id, 'path': f'arte/final/{name}.png', 'x': round(x, 2), 'y': round(y, 2), 'w': round(w, 2), 'h': round(w * ih / iw, 2)}
    if keys: l['keys'] = keys
    if keys and any('w' in k for k in keys): l.pop('h')   # si cambia el ancho, la altura sigue la proporción real
    if motion: l['motion'] = {'role': motion[0], 'reason': motion[1]}
    l.update(kw); return l

def h_of(name, w): iw, ih = size[name]; return w * ih / iw
def lean(x, y, fx, fy, pairs):
    """Claves de giro alrededor de un punto local (fx, fy) — p. ej. los pies — sin pivote: B1 gira desde la esquina."""
    out = []
    for t, a in pairs:
        c, s_ = math.cos(a), math.sin(a)
        out.append({'t': round(t, 3), 'angle': round(a, 4), 'x': round(x + fx - (c * fx - s_ * fy), 2), 'y': round(y + fy - (s_ * fx + c * fy), 2)})
    return out
def text(id, s, x, y, size=128, color=INK, bold=True, w=1000, **kw): return dict(type='text', id=id, text=s, x=x, y=y, size=size, color=color, bold=bold, w=w, **kw)
def arrow(id, p0, p1, t0, t1, reason, color=INK, lw=4):
    w, ang = math.hypot(p1[0] - p0[0], p1[1] - p0[1]), math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    return {'type': 'arrow', 'id': id, 'x': p0[0], 'y': p0[1], 'w': round(w, 2), 'angle': round(ang, 4), 'lineWidth': lw, 'color': color,
            'keys': [{'t': 0, 'progress': 0}, {'t': round(t0, 3), 'progress': 0}, {'t': round(t1, 3), 'progress': 1}], 'motion': {'role': 'information', 'reason': reason}}
def grow(cx, cy, name, w0, w1, t0, t1, t_on=None, alpha=True):
    """Claves para que una imagen crezca desde su centro (las imágenes se anclan arriba a la izquierda)."""
    k = lambda t, w, a=1: {'t': round(t, 3), 'x': round(cx - w / 2, 2), 'y': round(cy - h_of(name, w) / 2, 2), 'w': round(w, 2), **({'alpha': a} if alpha else {})}
    ks = [k(0, w0, 0)] if t_on else []
    if t_on: ks += [k(max(0.01, t_on - 0.01), w0, 0), k(t_on, w0, 1)]
    return ks + [k(t0, w0), k(t1, w1)]
def static_layers(prefix, x, y, w, t_from, span, period=0.2):
    """3 patrones de estática que se relevan (nunca se apagan del todo, así siempre se leen)."""
    out = []
    for p in range(3):
        keys, t, k = [], t_from, 0
        while t <= span + 0.001:
            keys.append({'t': round(t, 3), 'alpha': 1 if k % 3 == p else 0.3}); t += period; k += 1
        out.append(img(f'{prefix}-est{p}', f'estatica-{p}', x, y, w, keys=keys, **{'from': round(t_from, 3)}))
    return out
def region(id, role, ids, x, y, w, h, intent):
    x, y = max(78, x), max(184, y); w = min(w, 1125 - x); h = min(h, 1678 - y)
    return {'id': id, 'role': role, 'layer_ids': ids, 'region': {'x': x, 'y': y, 'w': w, 'h': h}, 'intent': intent}

B = [0, W(12) - 0.12, W(23) - 0.12, W(37) - 0.12, DUR]
shots, sfx = [], []

# ===== TOMA 1 · La nieve de la tele vieja tenía un pedacito del Big Bang =====
s, e = B[0], B[1]; R = lambda t: round(t - s, 3)
TVX, TVY, TVW = 110, 1000, 560
burst_c = (930, 520)
shots.append({'start': s, 'end': e, 'layers': [
    text('s1-h1', 'La nieve de la tele', 100, 220),
    text('s1-h2', '…y el Big Bang', 100, 360, color=RED, **{'from': R(W(9))}),
    img('s1-tv', 'tele', TVX, TVY, TVW),
    *static_layers('s1', TVX, TVY, TVW, R(W(1)), e - s),
    img('s1-mira', 'char-mira', 800, 760, 264,
        keys=lean(800, 760, 132, h_of('char-mira', 264), [(0, 0), (R(W(1)), 0), (R(W(4)), -0.09)]),
        motion=('actor', 'Se inclina con curiosidad hacia la tele cuando aparece la nieve'), **{'to': R(W(10))}),
    img('s1-sorpresa', 'char-sorpresa', 690, 900, 400, **{'from': R(W(10))},
        keys=[{'t': R(W(10)), 'y': 960}, {'t': R(W(10) + 0.18), 'y': 880}, {'t': R(W(11) + 0.2), 'y': 930}],
        motion=('actor', 'Salta hacia atrás sorprendido cuando escucha "Big Bang"')),
    arrow('s1-flecha', (560, 1000), (850, 650), R(W(8) + 0.1), R(W(10)), 'Une la nieve de la pantalla con el Big Bang que esconde', color=RED),
    img('s1-bang', 'bigbang', 0, 0, 120, keys=grow(*burst_c, 'bigbang', 110, 360, R(W(10)), R(W(11) + 0.25), t_on=R(W(8))),
        motion=('prop', 'Un puntito de luz aparece y estalla en el Big Bang al nombrarlo')),
], 'portrait': {'intent': 'Título a mano arriba; la tele abajo a la izquierda con su nieve y el personaje a la derecha; la flecha roja sube de la tele al Big Bang arriba a la derecha.',
                'background_ids': [],
                'regions': [region('s1-titulo', 'information', ['s1-h1', 's1-h2'], 90, 200, 1030, 340, 'Título a mano y su remate rojo "…y el Big Bang" completos.'),
                            region('s1-tele', 'prop', ['s1-tv', 's1-est0', 's1-est1', 's1-est2'], 90, 980, 610, 640, 'Tele completa con la nieve en la pantalla.'),
                            region('s1-actor', 'actor', ['s1-mira', 's1-sorpresa'], 640, 740, 480, 935, 'Personaje entero, también en el salto.'),
                            region('s1-relacion', 'information', ['s1-flecha', 's1-bang'], 540, 300, 585, 720, 'Flecha completa y estallido en su tamaño final.')]}})
sfx += [{'kind': 'file', 'path': 'sfx/estatica-tv-sintetizada.wav', 'time': W(1), 'gain': 0.13, 'duration': round(e - W(1), 3), 'fadeOut': 0.3},
        {'kind': 'file', 'path': 'sfx/audio/artisticdude-swishes/swish-1.wav', 'time': W(10), 'gain': 0.18}]

# ===== TOMA 2 · Cuando la tele no sintonizaba ningún canal, aparecía esa lluvia gris =====
s, e = B[1], B[2]; R = lambda t: round(t - s, 3)
meta = json.load(open(ART / 'tele-meta.json')); sx0, sy0, sx1, sy1 = meta['screen']; k = TVW / meta['tele_size'][0]
scr_cx, scr_cy = TVX + (sx0 + sx1) / 2 * k, TVY + (sy0 + sy1) / 2 * k
presses = [W(13), W(15), W(17)]
pairs = [(0, 0)]
for pt in presses: pairs += [(R(pt), 0), (R(pt + 0.12), -0.05), (R(pt + 0.3), 0)]
pairs += [(R(W(19)), 0), (R(W(21)), 0.05)]
press_keys = lean(650, 760, 210, h_of('char-control', 420), pairs)
channels = [('3', presses[0], presses[1]), ('7', presses[1], presses[2]), ('12', presses[2], W(18))]
shots.append({'start': s, 'end': e, 'layers': [
    text('s2-h1', 'Sin señal', 100, 220),
    img('s2-tv', 'tele', TVX, TVY, TVW),
    *[text(f's2-canal{i}', c, scr_cx - 45 * len(c), scr_cy - 80, size=160, color='#e8e9ea', **{'from': R(t0), 'to': R(t1)}) for i, (c, t0, t1) in enumerate(channels)],
    *static_layers('s2', TVX, TVY, TVW, R(W(18)), e - s),
    img('s2-control', 'char-control', 650, 760, 420, keys=press_keys,
        motion=('actor', 'Aprieta el control una y otra vez y después se echa atrás, frustrado, ante la lluvia gris')),
], 'portrait': {'intent': 'La tele a la izquierda cambia de canal con cada apretón del control del personaje, a la derecha, hasta que solo queda la lluvia gris.',
                'background_ids': [],
                'regions': [region('s2-titulo', 'information', ['s2-h1'], 90, 200, 700, 190, 'Título escrito a mano "Sin señal" que anuncia el problema de la escena.'),
                            region('s2-tele', 'prop', ['s2-tv', 's2-canal0', 's2-canal1', 's2-canal2', 's2-est0', 's2-est1', 's2-est2'], 90, 980, 610, 640, 'Tele donde se ven los canales cambiar y después la lluvia gris.'),
                            region('s2-actor', 'actor', ['s2-control'], 560, 690, 565, 985, 'Personaje con el control, incluido el gesto hacia atrás.')]}})
sfx += [{'kind': 'file', 'path': 'sfx/audio/kenney-interface/click_002.ogg', 'time': round(pt + 0.08, 3), 'gain': 0.45} for pt in presses]
sfx += [{'kind': 'file', 'path': 'sfx/estatica-tv-sintetizada.wav', 'time': W(18), 'gain': 0.15, 'duration': round(e - W(18), 3), 'fadeIn': 0.1, 'fadeOut': 0.3}]

# ===== TOMA 3 · Casi toda venía de aparatos eléctricos, de la atmósfera y de la propia tele =====
s, e = B[2], B[3]; R = lambda t: round(t - s, 3)
T3X, T3Y, T3W = 360, 1110, 540
tv_top = (T3X + T3W / 2, T3Y + 150)
targets = {'enchufe': (T3X + 110, T3Y + 185), 'nube': (T3X + T3W / 2 + 80, T3Y + 165), 'tele': (T3X + T3W - 120, T3Y + 185)}
def drop(name, x, y, w, t):
    return [{'t': 0, 'y': y - 60, 'alpha': 0}, {'t': round(R(t) - 0.01, 3), 'y': y - 60, 'alpha': 0}, {'t': R(t), 'y': y - 60, 'alpha': 1}, {'t': R(t + 0.35), 'y': y, 'alpha': 1}]
items = [('enchufe', 'aparatos', 110, 470, 230, W(27), 100, 830), ('nube', 'atmósfera', 480, 420, 300, W(31), 470, 760), ('tele', 'la propia tele', 860, 540, 200, W(34), 830, 760)]
layers3 = [text('s3-h1', '¿De dónde venía?', 100, 220),
           img('s3-tv', 'tele', T3X, T3Y, T3W, keys=[{'t': 0, 'x': T3X - 200}, {'t': 0.5, 'x': T3X}],
               motion=('prop', 'La tele entra al centro del diagrama para recibir las fuentes del ruido')),
           *static_layers('s3', T3X, T3Y + 0, T3W, 0, e - s)]
# la estática acompaña a la tele que entra
for l in layers3[2:]: l['keys'] = [dict(k, y=T3Y) for k in l['keys']]; l['y'] = T3Y; l.pop('from', None)
for l in layers3[2:]: l['from'] = 0.5
regions3 = []
for n, lbl, x, y, w, t, lx, ly in items:
    hh = h_of(n, w)
    p0, p1 = (x + w / 2, ly + 85), targets[n]
    layers3 += [img(f's3-{n}', n, x, y, w, keys=drop(n, x, y, w, t), motion=('information', f'Aparece la fuente "{lbl}" justo cuando se nombra')),
                text(f's3-{n}-lbl', lbl, lx, ly, size=62, color='#3d4046', **{'from': R(t + 0.2)}),
                arrow(f's3-{n}-fl', p0, p1, R(t + 0.3), R(t + 0.65), f'Une "{lbl}" con la tele')]
    x0 = min(x, lx, p0[0], p1[0]) - 40; x1 = max(x + w, lx + 32 * len(lbl), p0[0], p1[0]) + 40
    y0 = y - 90; y1 = max(y + hh, ly + 80, p1[1]) + 40
    regions3.append(region(f's3-r-{n}', 'information', [f's3-{n}', f's3-{n}-lbl', f's3-{n}-fl'], x0, y0, x1 - x0, y1 - y0, f'Fuente "{lbl}", su rótulo y su flecha hasta la tele.'))
shots.append({'start': s, 'end': e, 'layers': layers3,
              'portrait': {'intent': 'Diagrama vertical: tres fuentes arriba aparecen en el orden en que se nombran y bajan con flechas a una sola tele abajo.',
                           'background_ids': [],
                           'regions': [region('s3-titulo', 'information', ['s3-h1'], 90, 200, 1030, 190, 'Pregunta escrita a mano que abre el diagrama de las fuentes del ruido.'),
                                       region('s3-tele', 'prop', ['s3-tv', 's3-est0', 's3-est1', 's3-est2'], T3X - 230, T3Y - 20, T3W + 260, 600, 'Tele de destino con su nieve.'),
                                       *regions3]}})
sfx += [{'kind': 'file', 'path': f'sfx/audio/kenney-rpg/{f}.ogg', 'time': round(t, 3), 'gain': 0.35} for f, t in [('bookFlip1', W(27)), ('bookFlip2', W(31)), ('bookFlip1', W(34))]]

# ===== TOMA 4 · Pero una pequeña parte llegaba de mucho más lejos =====
s, e = B[3], B[4]; R = lambda t: round(t - s, 3)
T4X, T4Y, T4W = 130, 1290, 360
b4 = (250, 560)
shots.append({'start': s, 'end': e, 'layers': [
    text('s4-h1', 'Mucho más lejos', 100, 220, **{'from': R(W(43))}),
    {'type': 'underline', 'id': 's4-sub', 'x': 105, 'y': 375, 'w': 700, 'lineWidth': 7, 'color': RED,
     'keys': [{'t': 0, 'progress': 0}, {'t': R(W(43)), 'progress': 0}, {'t': R(W(45)), 'progress': 1}],
     'motion': {'role': 'information', 'reason': 'Subraya "mucho más lejos" mientras se dice'}},
    img('s4-tv', 'tele', T4X, T4Y, T4W),
    *static_layers('s4', T4X, T4Y, T4W, 0, e - s),
    img('s4-bang', 'bigbang', 0, 0, 100, keys=grow(*b4, 'bigbang', 90, 170, R(W(39)), R(W(40) + 0.2), t_on=R(W(39) - 0.3)),
        motion=('prop', 'Muy lejos aparece el origen de esa pequeña parte')),
    {'type': 'line', 'id': 's4-camino', 'points': [[b4[0] + 10, b4[1] + 90], [b4[0] + 40, 900], [T4X + T4W / 2, T4Y + 60]], 'lineWidth': 4, 'color': RED,
     'keys': [{'t': 0, 'progress': 0}, {'t': R(W(41)), 'progress': 0}, {'t': R(W(43) + 0.2), 'progress': 1}],
     'motion': {'role': 'information', 'reason': 'El largo camino desde lo lejano hasta la tele'}},
    img('s4-arriba', 'char-arriba', 700, 780, 380, keys=[{'t': 0, 'y': 800}, {'t': R(W(38)), 'y': 800}, {'t': R(W(38) + 0.25), 'y': 760}, {'t': R(W(41)), 'y': 780}, {'t': R(W(44)), 'y': 750}],
        motion=('actor', 'Se para en puntas de pie señalando hacia lo lejos')),
], 'portrait': {'intent': 'El origen lejano arriba a la izquierda y la tele chica abajo, unidos por un camino rojo; el personaje a la derecha señala hacia lo lejos.',
                'background_ids': [],
                'regions': [region('s4-titulo', 'information', ['s4-h1', 's4-sub'], 90, 200, 900, 220, 'Título "Mucho más lejos" y su subrayado rojo completos.'),
                            region('s4-tele', 'prop', ['s4-tv', 's4-est0', 's4-est1', 's4-est2'], T4X - 20, T4Y - 20, T4W + 40, 400, 'Tele chica con nieve: el destino de la luz que llega de lejos.'),
                            region('s4-lejos', 'information', ['s4-bang', 's4-camino'], 120, 420, 420, 960, 'Origen lejano y camino completo hasta la tele.'),
                            region('s4-actor', 'actor', ['s4-arriba'], 640, 700, 485, 975, 'Personaje entero, también en puntas de pie.')]}})
sfx += [{'kind': 'file', 'path': 'sfx/audio/kenney-interface/tick_002.ogg', 'time': W(39), 'gain': 0.35},
        {'kind': 'file', 'path': 'sfx/audio/artisticdude-swishes/swish-1.wav', 'time': W(41), 'gain': 0.15}]

def tidy(layers, span):
    lim = math.floor(span * 1000) / 1000
    for l in layers:
        for f in ('from', 'to'):
            if f in l: l[f] = round(min(max(l[f], 0), lim), 3)
        if l.get('keys'):
            ks = {}
            for kk in l['keys']: ks[round(min(max(kk['t'], 0), lim), 3)] = {**ks.get(round(min(max(kk['t'], 0), lim), 3), {}), **kk, 't': round(min(max(kk['t'], 0), lim), 3)}
            l['keys'] = [ks[t] for t in sorted(ks)]
for sh in shots: tidy(sh['layers'], sh['end'] - sh['start'])

project = {
    'version': 1, 'style': 'B1', 'width': 1080, 'height': 1920, 'fps': 30,
    'voice': {'path': 'audio/narration.wav', 'lead': LEAD, 'tail': TAIL},
    'captions': captions, 'shots': shots, 'sfx': sfx,
    'ambience': [{'path': 'sfx/tono-ambiente-sintetizado.wav', 'start': 0, 'end': DUR, 'gain': 0.02, 'fadeIn': 1, 'fadeOut': 1}],
    'music': {'path': 'sfx/audio/music/bgm-cipher.mp3', 'gain': 0.018},
    'reference_review': {'author_id': 'fabrica-director-claude', 'capability': {
        'mode': 'sample_target',
        'environment': 'Contenedor Linux en la nube: Node 22, FFmpeg 6.1, @napi-rs/canvas, runtime B1-B4 de la skill (commit f7604b4); arte con Cloudflare Workers AI FLUX.2 klein 9B (gratis) con las referencias oficiales de B1',
        'limitations': ['Las referencias de B1 se envían achicadas a menos de 512 px (límite de Cloudflare)',
                        'Fuente Caveat incluida en lugar de Chalkboard (no se redistribuye)',
                        'Poses como imágenes enteras: el gesto se logra cambiando de pose y con giros/saltos de la imagen, no con brazos articulados']}},
    'portrait': {'safe_area': {'left': 0.06, 'right': 0.12, 'top': 0.08, 'bottom': 0.18}},
}
json.dump(project, open(OUT, 'w'), ensure_ascii=False, indent=1)
print(OUT, 'duración', DUR, 'tomas', len(shots), 'subtítulos', len(captions))
