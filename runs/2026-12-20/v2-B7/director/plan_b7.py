#!/usr/bin/env python3
"""Genera b7-plan.json (esquema 1 de b7-review) desde el mismo guion de eventos del renderer."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import render_b7 as R  # noqa: E402


def rid(f):
    return 'foley-' + Path(f).stem.replace(' ', '').replace('_', '-').lower()


def aid(f):
    return 'asset-' + Path(f).stem.replace(' ', '').replace('_', '-').lower() + ('-src' if f.endswith('.py') else '')

S = R.SCALE
E = R.EV

# id, intent, actor/objeto, antes, después, (anticipación), disparo, (respuesta), asentado, acción principal, eventos sfx
def _ids(prefix, t0=None, t1=None):
    # t0/t1: solo eventos dentro de ese tramo (la carrera de Wilbur cruza el corte launch→flight)
    return [e['id'] for e in R.EVENTS if e['id'].startswith(prefix)
            and (t0 is None or e['t'] >= t0) and (t1 is None or e['t'] < t1)]


T, A, LAPS = R.T, R.A, R.LAPS
SH = {sid: (a, b) for sid, a, b in R.SHOTS}


def _pa(sid, *iv):
    return [list(x) for x in iv]


BEATS = {
    'hook': ('Gancho: sello 24/12/1968 y cartel NOCHEBUENA; la nave genérica cruza sobre el horizonte lunar y la Tierra asoma por el borde',
             'Título, cartel, nave sin marcas, horizonte lunar, Tierra', 'Cielo negro con estrellas', 'Título y cartel puestos, la nave cruzando',
             (0.0, 0.3), T['stamp'], (0.35, 3.0), 3.3, _pa('hook', (0.3, 1.5), (1.7, 2.9)), ['hum', 'stamp-date', 'banner']),
    'cabin': ('Los tres astronautas en la cabina se dan vuelta hacia la ventanilla; la Tierra empieza a salir y Anders la señala',
              'Borman, Lovell, Anders (gorro de comunicaciones), ventanilla principal, Tierra', 'Tres mirando hacia atrás', 'Los tres mirando la Tierra que asoma',
              (A['nadie'] - 0.4, A['nadie'] - 0.2), T['peek'], (T['peek'], A['saliendo'] + 0.8), SH['cabin'][1],
              _pa('cabin', (A['nadie'] - 0.2, A['nadie'] + 0.3), (T['peek'], A['saliendo'] + 0.8)), ['earth-peek']),
    'names': ('Cada astronauta saluda al oír su nombre y aparece su cartel',
              'Carteles BORMAN / LOVELL / ANDERS', 'Cabina sin carteles', 'Tres carteles puestos', (T['name_b'] - 0.1, T['name_b']), T['name_b'],
              (T['name_b'], min(T['name_a'] + 0.9, SH['names'][1] - 0.02)), SH['names'][1], _pa('names', (T['name_b'], T['name_b'] + 0.9), (T['name_l'], T['name_l'] + 0.9), (T['name_a'], min(T['name_a'] + 0.9, SH['names'][1] - 0.02))),
              ['tag-borman', 'tag-lovell', 'tag-anders']),
    'orbit': ('APOLO 8: la nave orbita la Luna dejando una estela punteada; rótulo PRIMEROS EN',
              'Luna, nave genérica, estela, rótulos', 'Nave a la izquierda de la Luna', 'Nave dio media vuelta por detrás de la Luna',
              (SH['orbit'][0], T['apolo']), T['apolo'], (T['apolo'], SH['orbit'][1] - 0.2), SH['orbit'][1],
              _pa('orbit', (SH['orbit'][0] + 0.2, SH['orbit'][1] - 0.2)), ['label-apolo', 'orbit-swish', 'label-primeros']),
    'job': ('Su trabajo: Anders sube la cámara a la ventanilla llena de cráteres y dispara; salen fotos de la Luna',
            'Anders, cámara sin marca, ventanilla con la Luna, pila de fotos', 'Cámara abajo', 'Dos fotos de la Luna en la pila',
            (A['su'] + 0.3, A['fotografiar']), T['photo1'], (T['photo1'], T['photo2'] + 0.2), SH['job'][1],
            _pa('job', (A['su'] + 0.1, A['fotografiar']), (T['photo1'], T['photo2'] + 0.2)), ['shutter-1', 'shutter-2']),
    'laps': ('Gag: contador VUELTA 1-2-3; la Tierra sale en el ojo de buey de atrás mientras los tres miran la Luna; Anders sigue fotografiando',
             'Ojo de buey, Tierra, contador, Borman con libreta, Lovell señalando cráteres, Anders con cámara', 'Sin contador',
             'VUELTA 3, la Tierra volvió a esconderse', (LAPS[0] - 0.2, LAPS[0]), LAPS[0], (LAPS[0], LAPS[2] + R.LAP_LEN), SH['laps'][1],
             _pa('laps', *[(x - 0.2, x + R.LAP_LEN * 0.8) for x in LAPS]), ['lap-1', 'lap-2', 'lap-3']),
    'turn': ('Cuarta vuelta: la nave sale de detrás de la Luna dejando su estela y, en el punto del giro, gira con chorros de los propulsores', 'Nave, Luna, estela, contador VUELTA 4, flecha de giro',
             'Nave escondida detrás de la Luna', 'Nave dada vuelta después de recorrer el frente de la órbita', (A['en_cuarta'], T['turn_rcs']), T['turn_rcs'], (T['turn_rcs'], T['turn_rcs'] + R.TURN_LEN),
             SH['turn'][1], _pa('turn', (R.ARC_T0, R.ARC_T1), (T['turn_rcs'], T['turn_rcs'] + R.TURN_LEN)), ['lap-4', 'rcs-1', 'rcs-2']),
    'shout': ('La Tierra sube en la ventanilla; Anders grita (globo con !!) y la señala; Borman y Lovell se dan vuelta',
              'Anders, Borman, Lovell, Tierra, globo', 'Ventanilla con horizonte vacío', 'Los tres frente a la Tierra salida',
              (SH['shout'][0], T['bubble']), T['bubble'], (T['bubble'], A['tierra4'] + 0.6), SH['shout'][1],
              _pa('shout', (SH['shout'][0] + 0.2, A['tierra4'] + 0.6)), ['bubble', 'point-earth']),
    'roll': ('Anders pide con la palma (globo con rollo y ?); Borman y Lovell abren compartimentos, los objetos flotan; Lovell saca el rollo y se lo pasa',
             'Compartimentos, objetos en gravedad cero, rollo a color sin marca', 'Compartimentos cerrados', 'Rollo en la mano de Anders',
             (T['ask'] - 0.1, T['ask']), T['latch_b'], (T['latch_b'], T['handoff']), SH['roll'][1],
             _pa('roll', (T['ask'] - 0.1, T['ask'] + 0.3), (T['latch_b'] - 0.45, T['found'] + 0.3), (T['handoff'] - 0.5, T['handoff'])),
             ['ask-roll', 'latch-borman', 'latch-lovell', 'float-1', 'float-2', 'roll-found', 'roll-handoff']),
    'photo': ('La Tierra se desliza al borde; Anders carga el rollo, da un paso y saca la foto: destello y cuadro congelado dibujado',
              'Anders, cámara, Tierra en la ventanilla, foto dibujada', 'Tierra en el centro de la ventanilla', 'Foto de la Tierra saliendo en pantalla',
              (T['step'], T['flash']), T['flash'], (T['flash'], T['flash'] + 0.45), SH['photo'][1],
              _pa('photo', (T['load'] - 0.2, T['load'] + 0.3), (T['step'], T['step'] + 0.4), (T['flash'], T['flash'] + 0.45)),
              ['roll-load', 'step-1', 'shutter-earth']),
    'legacy': ('Borman señala la pila de fotos de la Luna (crece, rótulo LUNA, se apaga); la foto de la Tierra brilla con rótulo TIERRA y Borman la señala',
               'Pila de fotos, foto de la Tierra, tres astronautas', 'Una foto de la Tierra', 'La foto de la Tierra destacada',
               (T['stack'] - 0.1, T['stack']), T['stack'], (T['stack'], T['glow'] + 0.4), SH['legacy'][1],
               _pa('legacy', (T['stack'] - 0.1, T['stack'] + 0.8), (T['glow'], T['glow'] + 0.4), R.PHOTO_PT), ['stack', 'photo-glow']),
    'question': ('Pregunta: Anders se encoge de hombros y aparece un signo de pregunta', 'Anders, signo ?', 'Los tres mirando la foto',
                 'Signo ? sobre Anders', (T['qpop'] - 0.1, T['qpop']), T['qpop'], (T['qpop'], T['qpop'] + 0.45), SH['question'][1],
                 _pa('question', (T['qpop'], T['qpop'] + 0.45)), ['q-pop']),
    'ending': ('Reflexión final tipeada después de la última frase sobre la escena atenuada', 'Texto pixel, cabina', 'Pregunta hecha',
               'Reflexión completa; fundido a negro', (R.END_SPEECH, R.END_SPEECH + 0.05), R.END_SPEECH + 0.05,
               (R.END_SPEECH + 0.05, R.END_SPEECH + 3.0), R.END_SPEECH + 3.5, _pa('ending', (R.END_SPEECH + 0.05, R.END_SPEECH + 3.0)), []),
}


NO_SFX = {'ending': 'El final tipeado lleva su propio tecleo (b7_reflective_ending.key_samples)'}


def cue_for(a, b):
    cs = [c for c in R.CAPTIONS if c['end'] > a and c['start'] < b]
    if not cs:
        return {'text': '(sin voz: reflexión final tipeada)', 'start': a, 'end': b}
    return {'text': ' '.join(c['text'] for c in cs), 'start': max(a, cs[0]['start']), 'end': min(b, cs[-1]['end'])}


def main():
    bp = R.RUN / 'qa/caption-bounds-logical.json'
    bounds = json.loads(bp.read_text()) if bp.exists() else R.measure_captions()
    ev_by = {e['id']: e for e in R.EVENTS}
    beats = []
    for sid, a, b in R.SHOTS:
        intent, actor, before, after, ant, trig, resp, settle, pa, evs = BEATS[sid]
        sfx = []
        for eid in evs:
            e = ev_by[eid]
            sfx.append({'id': f'sfx-{eid}', 'event_id': sid, 'resource_id': rid(e['sfx']),
                        'offset': round(e['t'] - trig, 3), 'time': e['t'], 'purpose': f'Sonido causal del evento {eid}'})
        beats.append({'id': sid, 'start': a, 'end': b if sid != 'ending' else R.DUR, 'intent': intent, 'actor_object': actor,
                      'before': before, 'after': after, 'cue': cue_for(a, b), 'anticipation': list(ant), 'trigger': trig,
                      'response': list(resp), 'settle': settle, 'principal_action': pa, 'sfx': sfx,
                      **({} if sfx else {'no_sfx_reason': NO_SFX[sid]})})
    caps = []
    for c in R.CAPTIONS:
        bl = bounds[c['id']]
        box = {k: v * S for k, v in bl.items()}
        w = box['right'] - box['left']
        caps.append({'id': c['id'], 'start': c['start'], 'end': c['end'], 'text': c['text'], 'line_count': 1,
                     'drawn_width': w, 'safe_width': (R.W - 2 * R.CAP_MARGIN) * S, 'bounds': box,
                     'left_margin': box['left'], 'right_margin': R.W * S - box['right']})
    cab = (8, 30, 171, 218)
    regions = {'hook': (0, 20, 179, 210), 'cabin': cab, 'names': cab, 'orbit': (20, 20, 179, 218), 'job': cab, 'laps': (8, 4, 171, 218),
               'turn': (20, 4, 179, 200), 'shout': cab, 'roll': cab, 'photo': cab, 'legacy': (8, 12, 171, 218),
               'question': (8, 12, 171, 218), 'ending': (20, 30, 171, 218)}
    run = R.RUN
    files = ['director/render_b7.py', 'director/mix_b7.py', 'director/plan_b7.py', 'director/lib/b7_pixel_primitives.py',
             'director/lib/b7_pure_pixel_kit.py', 'director/lib/b7_reflective_ending.py', 'audio/narration.wav',
             'audio/words.json', 'qa/caption-bounds-logical.json']
    files += sorted({'sfx/biblioteca/audio/' + e['sfx'] for e in R.EVENTS})
    assets = [{'id': aid(f), 'path': f, 'role': 'renderer/source' if f.endswith('.py') else 'production input'} for f in files]
    audio = [{'id': 'narrator', 'kind': 'speech', 'provenance': 'Gemini TTS (gemini-3.1-flash-tts-preview), voz aprobada Zubenelgenubi (inferida, ver audio/voz.json), generada con tools/voz.py para este video', 'asset_id': 'asset-narration'},
             {'id': 'ending-keys', 'kind': 'sfx', 'provenance': 'Tecleo determinístico de b7_reflective_ending.key_samples', 'asset_id': 'asset-b7-reflective-ending-src'}]
    for f in sorted({e['sfx'] for e in R.EVENTS}):
        audio.append({'id': rid(f), 'kind': 'sfx', 'provenance': f'Biblioteca de la skill (CC0): {f}', 'asset_id': aid('sfx/biblioteca/audio/' + f)})
    plan = {
        'schema': 1, 'style': 'B7', 'author_id': 'fabrica-director-claude', 'duration': R.DUR,
        'require_user_acceptance': False,
        'narration': (run / 'narracion.txt').read_text().strip(),
        'beats': beats, 'captions': caps, 'assets': assets, 'audio_resources': audio,
        'portrait_layout': {
            'native_recomposition': True,
            'recomposition_evidence': 'director/render_b7.py: escenas compuestas de forma nativa en 180x320 (cabina en corte vertical: ventanillas arriba, actores sobre el piso, carteles con nombres; tomas exteriores con la Luna al centro; banda de subtítulo abajo); actores en capa 2x como la referencia vertical V3',
            'logical_canvas': {'width': R.W, 'height': R.H}, 'integer_scale': S, 'resampling': 'nearest-neighbor',
            'caption_safe_area': {'left': R.CAP_MARGIN * S, 'top': R.BAND[1] * S, 'right': (R.W - R.CAP_MARGIN) * S, 'bottom': (R.BAND[3] + 1) * S},
            'caption_measurement': {'font': 'Alfabeto B7 aprobado (7 filas) a escala 1 + mapa explícito del proyecto con 2 filas de tildes (Á É Í Ó Ú Ñ Ü ¿ ¡)',
                                    'method': 'Límites reales devueltos por draw_caption de las primitivas (glifo + sombra), por cue, en el render', 'includes_shadow': True},
            'required_action_regions': [{'beat_id': k, 'bounds': {'left': v[0] * S, 'top': v[1] * S, 'right': (v[2] + 1) * S, 'bottom': (v[3] + 1) * S}} for k, v in regions.items()],
        },
    }
    out = run / 'b7-plan.json'
    out.write_text(json.dumps(plan, indent=1, ensure_ascii=False))
    print(out)


if __name__ == '__main__':
    main()
