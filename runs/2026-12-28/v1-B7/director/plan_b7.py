#!/usr/bin/env python3
"""Genera b7-plan.json (esquema 1 de b7-review) desde el mismo guion de eventos del renderer.
v1 2026-12-28 (espaguetis en los árboles). Estructura copiada de plantillas/B7/plan_b7.py vía runs/2026-12-26/v2-B7."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import render_b7 as R  # noqa: E402

S = R.SCALE
T, A, SH = R.T, R.A, R.SH


def rid(f):
    return 'foley-' + Path(f).stem.replace(' ', '').replace('_', '-').lower()


def apath(f):
    return 'sfx/biblioteca/audio/' + f


def aid(f):
    return 'asset-' + Path(f).stem.replace(' ', '').replace('_', '-').lower() + ('-src' if f.endswith('.py') else '')


def iv(*x):
    return [[round(a, 3), round(b, 3)] for a, b in x]


def evs(prefix):
    return [e['id'] for e in R.EVENTS if e['id'].startswith(prefix)]


END = R.END_SPEECH
CPL = END + (R.ENDING.count - 1) * R.ENDING.frames_per_character / R.FPS     # tipeo completo
WN, WA = R.W_NEWS, R.W_ANN

# id: intent, actor/objeto, antes, después, anticipación, disparo, respuesta, asentado, acción principal, eventos sfx
BEATS = {
    'hook': ('1957: Arthur aprieta el botón de la tele de consola; aparece un árbol con espaguetis colgando, baja el cartel 1957, se acerca asombrado y se toca la gorra; la cámara entra a la pantalla',
             'Arthur (gorra plana, chaleco tejido), botón de la tele, pantalla, cartel 1957', 'Tele apagada', 'Pantalla con el árbol de espaguetis en primer plano',
             (0.12, T['press'] - 0.02), T['press'], (T['press'], T['cap_touch'] + 0.65), 5.6,
             iv((0.12, T['press'] + 0.55), (T['sign_1957'] - 0.35, T['sign_1957'] + 0.25), (T['lean_in'] - 0.1, T['lean_in'] + 0.35),
                (T['cap_touch'] - 0.25, T['cap_touch'] + 0.65), (T['zoom_tv'] + 0.7, 5.6)),
             ['tv-press', 'sign-1957', 'lean-in', 'cap-touch']),
    'news': ('Noticiero británico serio: en la tele un locutor de corbata con la bandera; Arthur va al almanaque y arranca dos hojas hasta ABR 1, que queda marcado en rojo',
             'Locutor en la pantalla, Arthur, almanaque de pared', 'Almanaque en MAR 30', 'Almanaque en ABR 1 con círculo rojo; Arthur mira la tele',
             (T['turn_cal'], T['flip1'] - 0.02), T['flip1'], (T['flip1'], T['circle'] + 0.4), 9.95,
             iv((T['nod'], T['nod'] + 0.55), (T['turn_cal'], WN.t1), (WN.t1 + 0.1, T['flip1'] + 0.35), (T['flip2'] - 0.35, T['flip2'] + 0.65),
                (T['circle'], T['look_tv'] + 0.2)),
             ['turn-cal'] + evs('news-step') + ['flip-1', 'flip-2']),
    'harvest': ('En la tele (blanco y negro): una familia en Suiza cosecha fideos del árbol; él tira de un fideo, se suelta de la rama y lo pone en la canasta que sostiene ella, dos veces',
                'Cosechador (sombrero de paja, delantal), cosechadora (pañuelo rojo) con canasta, árbol de espaguetis, Alpes', 'Canasta casi vacía',
                'Dos fideos más en la canasta; los dos contentos', (T['pull1'] - 0.4, T['pull1'] - 0.02), T['pull1'], (T['pull1'], T['drop2'] + 0.3), 13.75,
                iv((T['pull1'] - 0.4, T['drop1'] + 0.3), (T['pull2'] - 0.4, T['drop2'] + 0.3)),
                ['birds-bed', 'pull-1', 'drop-1', 'pull-2', 'drop-2']),
    'announcer': ('Un locutor respetado se acomoda la corbata, habla al micrófono, camina al pizarrón y con el puntero dibuja: sol tibio, la nieve se derrite, el gorgojo se va y desaparece, cruz roja y GORGOJO; el arbolito se llena de fideos',
                  'Locutor (saco y corbata roja), micrófono de pie, pizarrón, puntero, dibujos de tiza', 'Pizarrón con nieve y un árbol pelado',
                  'Nieve derretida, gorgojo tachado, árbol lleno de fideos; locutor contento',
                  (T['tap1'] - 0.4, T['tap1'] - 0.02), T['tap1'], (T['tap1'], T['harvest_grow'] + 0.8), 21.0,
                  iv((T['tie'] - 0.25, T['tie'] + 0.6), (T['mic'] - 0.2, T['mic'] + 0.1), (WA.t0, WA.t1 + 0.4), (T['tap1'] - 0.4, T['melt'] + 0.9),
                     (T['tap2'] - 0.4, T['bug_gone'] + 0.3), (T['tap3'] - 0.4, T['tap3'] + 0.45), (T['harvest_grow'], T['harvest_grow'] + 0.8)),
                  ['tie'] + evs('ann-step') + ['pointer-pick', 'tap-1', 'melt-drip-1', 'melt-drip-2', 'tap-2', 'bug-poof', 'tap-3']),
    'viewers': ('Ocho millones lo vieron: la cámara sale de una ventana y se encienden con brillo de tele las ventanas de toda la calle; baja el cartel 8.000.000',
                'Ventanas de las casas, cartel 8.000.000', 'Una ventana encendida', 'Todas las ventanas con tele encendida; cartel arriba',
                (SH['viewers'][0], R.WINDOWS[R._order[0]]['on'] - 0.01), R.WINDOWS[R._order[0]]['on'],
                (R.WINDOWS[R._order[0]]['on'], max(w['on'] for w in R.WINDOWS) + 0.2), 24.5,
                iv((SH['viewers'][0] + 0.15, SH['viewers'][0] + 3.2), (T['sign_8m'] - 0.35, T['sign_8m'] + 0.25)),
                ['street-bed'] + evs('window') + ['sign-8m']),
    'pasta': ('Té británico y la pasta como algo raro: Arthur sirve té de la tetera a la taza, levanta una lata de espaguetis, la mira de costado (aparece ?) y la deja',
              'Arthur, tetera, taza, lata de espaguetis', 'Taza vacía, lata en la mesa', 'Taza servida; lata otra vez en la mesa',
              (T['pour'] - 0.5, T['pour'] - 0.02), T['pour'], (T['pour'], T['tin_down'] + 0.3), 27.6,
              iv((T['pour'] - 0.5, T['pour'] + 1.05), (T['tin_up'] - 0.3, T['tin_down'] + 0.3)),
              ['teapot-lift', 'tea-pour', 'teapot-down', 'tin-up', 'qmark-1', 'tin-down']),
    'dial': ('Llaman: Arthur levanta el tubo del teléfono de disco, se lo lleva a la oreja y marca: el disco gira con el dedo y vuelve haciendo tic',
             'Arthur, teléfono de disco, tubo con cable rulo', 'Tubo colgado', 'Tubo en la oreja, número marcado, Arthur sonríe',
             (T['handset'] - 0.3, T['handset'] - 0.02), T['handset'], (T['handset'], T['dial1'] + 0.95), 29.8,
             iv((T['handset'] - 0.3, T['handset'] + 0.4), (T['dial1'] - 0.3, T['dial1'] + 0.95), (T['dial1'] + 1.0, T['dial1'] + 1.3)),
             ['handset-up'] + evs('dial-tick')),
    'switchboard': ('Cientos de llamadas: en la central se prenden las lamparitas y suenan los timbres; la telefonista enchufa dos clavijas; el globo pasa de ? a una maceta con un arbolito de espaguetis',
                    'Telefonista (auriculares y rodete), tablero con lamparitas y clavijas, campanitas, globo', 'Tablero apagado',
                    'Tablero lleno de llamadas, dos líneas conectadas, globo con la plantita',
                    (T['plug1'] - 0.45, T['plug1'] - 0.02), T['plug1'], (T['plug1'], T['bubble_plant'] + 0.3), 32.0,
                    iv((SH['switchboard'][0], T['plug1'] + 0.3), (T['plug2'] - 0.45, T['plug2'] + 0.3), (T['bubble_plant'] - 0.05, T['bubble_plant'] + 0.3),
                       (T['bubble_plant'] + 0.3, 32.05)),
                    evs('ring') + ['plug-1', 'plug-2', 'bubble-plant']),
    'answer': ('La respuesta: Arthur cuelga, saca un fideo del paquete y lo planta en la lata de salsa de tomate, lo riega con la regadera, la deja y se cruza de brazos a esperar',
               'Arthur, teléfono, paquete de espaguetis, lata de salsa abierta, regadera', 'Fideo en el paquete, tubo en la oreja',
               'Fideo plantado y regado en la lata; Arthur de brazos cruzados', (T['hang'] - 0.35, T['hang'] - 0.02), T['hang'],
               (T['hang'], T['arms']), 37.4,
               iv((SH['answer'][0] + 0.1, SH['answer'][0] + 0.3), (T['hang'] - 0.6, T['hang'] + 0.3), (T['grab'] - 0.45, T['plant'] + 0.4),
                  (T['can_grab'] - 0.4, T['can_down'] + 0.3), (T['arms'] - 0.3, T['arms'] + 0.05), (37.4, 37.85)),
               ['hang-up', 'grab-strand', 'plant-plop', 'can-lift', 'watering', 'can-down', 'arms-cross']),
    'droop': ('No crece nada: el fideo plantado se dobla y se cae; Arthur se sorprende, se pone triste y se rasca la gorra',
              'Fideo plantado, Arthur', 'Fideo parado en la lata', 'Fideo doblado; Arthur rascándose la gorra',
              (SH['droop'][0], T['droop'] - 0.02), T['droop'], (T['droop'], T['scratch'] + 0.3), 39.25,
              iv((SH['droop'][0], SH['droop'][0] + 0.3), (T['droop'], T['droop'] + 0.55), (T['scratch'] - 0.2, 39.25)),
              ['droop', 'scratch']),
    'wink': ('Era una broma: en la tele el locutor guiña un ojo; la cámara se aleja, Arthur se ríe, señala la tele y la tele se apaga en un punto blanco',
             'Locutor en la pantalla, Arthur, tele', 'Locutor serio en la pantalla', 'Tele apagada con punto blanco; Arthur sonriente',
             (SH['wink'][0], T['wink'] - 0.02), T['wink'], (T['wink'], T['tv_off'] + 0.5), 43.45,
             iv((T['wink'], T['wink'] + 0.6), (T['zoom_out'] + 0.3, T['point'] + 0.1), (T['point'] - 0.2, T['point'] + 0.4),
                (T['tv_off'] - 0.2, T['tv_off'] + 0.5)),
             ['wink', 'tv-off']),
    'question': ('¿Vos te la habrías creído?: sube un ? dorado sobre la tele apagada y Arthur se da vuelta y ofrece la palma',
                 'Signo ?, Arthur', 'Tele apagada', '? arriba de la tele; Arthur mirando al espectador con la palma abierta',
                 (SH['question'][0], T['qbig'] - 0.02), T['qbig'], (T['qbig'], T['palm'] + 0.7), 45.1,
                 iv((T['qbig'], T['qbig'] + 0.35), (T['palm'], T['palm'] + 0.7)), ['qbig']),
    'ending': ('Reflexión final tipeada después de la última frase', 'Texto pixel arriba, Arthur junto a la tele apagada',
               'Pregunta hecha', 'Reflexión completa pulsando; Arthur se saca la gorra un instante y la vuelve a poner',
               (END, END + 0.05), END + 0.05, (END + 0.05, CPL), CPL + 0.2,
               iv((END + 0.05, CPL), (END + 0.3, END + 0.7), (T['cap_tip'] - 0.3, T['cap_tip'] + 0.8)), ['cap-tip']),
}

NO_SFX = {}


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
        intent, actor, before, after, ant, trig, resp, settle, pa, ev = BEATS[sid]
        end = b if sid != 'ending' else R.DUR
        bad = [n for n, ok in (('anticipación', a <= ant[0] <= ant[1] <= trig), ('disparo', a <= trig <= end),
                               ('respuesta', trig <= resp[0] <= resp[1] <= settle), ('asentado', settle <= end),
                               ('acción', all(a <= x0 < x1 <= end for x0, x1 in pa))) if not ok]
        if bad:
            raise SystemExit(f'Beat {sid} [{a}, {end}]: fuera de orden/rango: {bad} ant={ant} trig={trig} resp={resp} settle={settle} pa={pa}')
        sfx = []
        for eid in ev:
            e = ev_by[eid]
            if not a - 0.01 <= e['t'] <= end:
                raise SystemExit(f'Sonido {eid} ({e["t"]}) fuera del beat {sid} [{a}, {end}]')
            sfx.append({'id': f'sfx-{eid}', 'event_id': sid, 'resource_id': rid(e['sfx']),
                        'offset': round(e['t'] - trig, 3), 'time': e['t'], 'purpose': f'Sonido causal del evento {eid}'})
        beats.append({'id': sid, 'start': a, 'end': end, 'intent': intent, 'actor_object': actor,
                      'before': before, 'after': after, 'cue': cue_for(a, b),
                      'anticipation': [round(x, 3) for x in ant], 'trigger': round(trig, 3),
                      'response': [round(x, 3) for x in resp], 'settle': round(settle, 3), 'principal_action': pa,
                      'sfx': sfx, **({} if sfx else {'no_sfx_reason': NO_SFX[sid]})})
    used = {e for b in BEATS.values() for e in b[9]}
    missing = [e['id'] for e in R.EVENTS if e['id'] not in used]
    if missing:
        raise SystemExit(f'Eventos de sonido sin beat: {missing}')
    # inactividad principal (regla de 2,5 s) sobre todo el video
    ivs = sorted(x for b in beats for x in b['principal_action'])
    gap, cur = 0.0, 0.0
    for x0, x1 in ivs:
        gap = max(gap, x0 - cur)
        cur = max(cur, x1)
    gap = max(gap, R.DUR - cur)
    if gap > 2.5:
        raise SystemExit(f'Inactividad principal {gap:.2f} s > 2.5 s')
    caps = []
    for c in R.CAPTIONS:
        bl = bounds[c['id']]
        box = {k: v * S for k, v in bl.items()}
        w = box['right'] - box['left']
        caps.append({'id': c['id'], 'start': c['start'], 'end': c['end'], 'text': c['text'], 'line_count': 1,
                     'drawn_width': w, 'safe_width': (R.W - 2 * R.CAP_MARGIN) * S, 'bounds': box,
                     'left_margin': box['left'], 'right_margin': R.W * S - box['right']})
    regions = {'hook': (14, 20, 140, 212), 'news': (14, 80, 152, 212), 'harvest': (8, 10, 171, 197),
               'announcer': (8, 10, 171, 197), 'viewers': (0, 10, 179, 212), 'pasta': (0, 40, 179, 212),
               'dial': (0, 60, 179, 212), 'switchboard': (8, 20, 175, 212), 'answer': (0, 40, 179, 212),
               'droop': (0, 0, 179, 212), 'wink': (0, 40, 179, 212), 'question': (10, 60, 130, 212), 'ending': (30, 25, 150, 212)}
    run = R.RUN
    files = ['director/render_b7.py', 'director/mix_b7.py', 'director/plan_b7.py',
             'director/lib/b7_pixel_primitives.py', 'director/lib/b7_pure_pixel_kit.py',
             'director/lib/b7_reflective_ending.py', 'audio/narration.wav', 'audio/words.json',
             'qa/caption-bounds-logical.json']
    files += sorted({apath(e['sfx']) for e in R.EVENTS})
    assets = [{'id': aid(f), 'path': f, 'role': 'renderer/source' if f.endswith('.py') else 'production input'} for f in files]
    audio = [{'id': 'narrator', 'kind': 'speech', 'provenance': 'Gemini TTS (gemini-3.1-flash-tts-preview), voz aprobada Achird, generada con tools/voz.py para este video (tiempos: Whisper small local alineado al texto exacto, 123/123 palabras)', 'asset_id': 'asset-narration'},
             {'id': 'ending-keys', 'kind': 'sfx', 'provenance': 'Tecleo determinístico de b7_reflective_ending.key_samples', 'asset_id': 'asset-b7-reflective-ending-src'}]
    for f in sorted({e['sfx'] for e in R.EVENTS}):
        lic = 'CC BY 3.0' if 'joedeshon' in f else 'CC0'
        audio.append({'id': rid(f), 'kind': 'sfx', 'provenance': f'Biblioteca de la skill ({lic}): {f}', 'asset_id': aid(apath(f))})
    plan = {
        'schema': 1, 'style': 'B7', 'author_id': 'fabrica-director-claude', 'duration': R.DUR,
        'require_user_acceptance': False,
        'narration': (run / 'narracion.txt').read_text().strip(),
        'beats': beats, 'captions': caps, 'assets': assets, 'audio_resources': audio,
        'portrait_layout': {
            'native_recomposition': True,
            'recomposition_evidence': 'director/render_b7.py: escenas compuestas de forma nativa en 180x320 (living de 1957 con tele de consola abajo a la izquierda, ventana con cortinas arriba y almanaque a la derecha; escenas "transmitidas" dentro de un marco de tele vertical en blanco y negro: cosecha en los Alpes con árbol alto y canasta, estudio con micrófono de pie y pizarrón; calle de noche con tres hileras de casas apiladas; mesa del té y de la lata a media distancia; teléfono de disco en mesita; central telefónica con tablero alto y globo arriba); carteles y globos arriba de las cabezas; actores en capa 2x como la referencia vertical V3',
            'logical_canvas': {'width': R.W, 'height': R.H}, 'integer_scale': S, 'resampling': 'nearest-neighbor',
            'caption_safe_area': {'left': R.CAP_MARGIN * S, 'top': R.BAND[1] * S, 'right': (R.W - R.CAP_MARGIN) * S, 'bottom': (R.BAND[3] + 1) * S},
            'caption_measurement': {'font': 'Alfabeto B7 aprobado (7 filas) a escala 1 + mapa explícito del proyecto con 2 filas de tildes (Á É Í Ó Ú Ñ Ü ¿ ¡)',
                                    'method': 'Límites reales devueltos por draw_caption de las primitivas (glifo + sombra), por cue, en el render', 'includes_shadow': True},
            'required_action_regions': [{'beat_id': k, 'bounds': {'left': v[0] * S, 'top': v[1] * S, 'right': (v[2] + 1) * S, 'bottom': (v[3] + 1) * S}} for k, v in regions.items()],
        },
    }
    out = run / 'b7-plan.json'
    out.write_text(json.dumps(plan, indent=1, ensure_ascii=False))
    print(out, '| inactividad principal máx', round(gap, 2), 's')


if __name__ == '__main__':
    main()
