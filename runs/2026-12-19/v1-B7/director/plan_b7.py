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


T_FLIP, TALLY, TOTAL_SEG = R.T_FLIP, R.TALLY, R.TOTAL_SEG
BEATS = {
    'hook': ('Gancho: sello 1903; el chico señala el avioncito de 1903 y baja el ala gigante de un avión de pasajeros genérico; abre los brazos',
             'Chico de gorro turquesa, ícono del Flyer, avión de pasajeros genérico visto de frente, título 1903',
             'Playa con el avioncito en la arena', 'Ala gigante cubriendo el cuadro de lado a lado, chico con los brazos abiertos',
             (0.0, 0.4), E['stamp-1903'], (0.45, 4.3), 5.6, [[0.4, 1.3], [2.6, 3.3], [3.85, 4.3]], ['stamp-1903', 'wing-arrive']),
    'beach': ('17 de diciembre de 1903 en Kitty Hawk: baja el cartel de la fecha, los testigos se dan vuelta y uno lo señala, sopla una ráfaga, los testigos sujetan la gorra y cae el cartel del lugar',
              'Cartel 17 DIC 1903 / KITTY HAWK, testigos con gorra (se dan vuelta; el primero señala la fecha), riel de lanzamiento, viento y arena', 'Playa vacía con el poste',
              'Ambos carteles colgados, testigos de nuevo quietos', (6.0, 6.15), E['sign-date'], (6.4, 11.4), 12.3,
              [[6.15, 6.4], [7.2, 9.35], [9.95, 10.4], [10.65, 10.9]], ['sign-date', 'gust-beach', 'sign-place']),
    'launch': ('Orville acostado boca abajo en el avión de madera y tela (rótulos MADERA y TELA); arranca el motor; Wilbur toma la punta del ala y corre al lado',
               'Orville (gorra y bigote) con la mano en la palanca, Flyer en el riel, hélice, Wilbur (bombín) con la mano en la punta del ala',
               'Avión quieto en el riel, motor apagado', 'Avión rodando por el riel con Wilbur corriendo al lado', (12.5, 13.0), E['engine-1'],
               (13.1, 18.5), 18.6, [[13.1, 15.0], [15.24, 16.2], [16.35, 16.7], [17.3, 18.6]],
               ['engine-1', 'tag-madera', 'tag-tela', 'wing-grip'] + _ids('sand-step', t1=18.6)),
    'flight': ('Despega: Wilbur suelta el ala y festeja, cronómetro hasta 12 S, aterriza; la cinta en la arena mide 37 M',
               'Flyer en el aire, Orville, Wilbur, cronómetro, cinta de medir', 'Avión en el riel a punto de despegar',
               'Avión aterrizado, Orville feliz, rótulo 37 M', (18.6, 19.1), E['takeoff'], (19.14, 22.0), 24.0,
               [[19.14, 19.8], [19.8, 21.52], [21.52, 22.0], [22.5, 24.0]], _ids('sand-step', t0=18.6) + ['takeoff'] + _ids('tick12') + ['landing', 'meter-37']),
    'gag': ('Gag: baja un avión de pasajeros genérico sobre la línea de 37 m y sus alas la superan de punta a punta; los hermanos miran arriba',
            'Línea 37 M, ícono del Flyer, avión de pasajeros genérico, Orville señala, Wilbur se toca la cabeza',
            'Línea de 37 m con los hermanos en cada punta', 'Alas marcadas de punta a punta mucho más anchas que la línea',
            (24.6, 24.9), E['jet-arrive'], (24.9, 27.5), 28.4, [[24.9, 25.5], [26.0, 26.9], [27.2, 27.5]], ['jet-arrive', 'tip-left', 'tip-right']),
    'tally': ('Cuatro vuelos: Wilbur traza cuatro marcas en la arena con un palo; aparece 4 VUELOS y Orville asiente',
              'Wilbur, palo (punta en la arena), marcas, rótulo 4 VUELOS, Orville', 'Arena lisa', 'Cuatro marcas y el rótulo 4 VUELOS',
              (29.7, 29.96), TALLY[0], (29.96, 30.96), 31.2, [[29.76, 30.86], [30.96, 31.3]], _ids('tally') + ['label-4']),
    'wilbur': ('El último vuelo: Wilbur pilotea acostado, el cronómetro llega a 59 S y la distancia a 260 M; aterriza',
               'Wilbur en el Flyer, cronómetro, contador de metros, estela en la arena', 'Avión en el suelo listo',
               'Avión aterrizado con 59 S y 260 M', (31.3, 31.6), E['w-takeoff'], (31.6, 35.72), 36.0,
               [[31.6, 32.2], [32.9, 33.96], [34.12, 35.72], [35.1, 35.6]], ['engine-2', 'w-takeoff', 'clock-59', 'meter-260', 'w-landing']),
    'gust': ('La ráfaga: una nube-villano sopla, el avión se levanta, da una vuelta entera, golpea la arena y queda roto; los hermanos se agarran la cabeza',
             'Nube con cara, Flyer, arena, Orville y Wilbur (manos en la cabeza), retazo de tela', 'Avión entero en la arena',
             'Avión roto; hermanos tristes; la nube se va', (36.45, 37.56), R.T_GUST, (37.56, 39.3), 41.6,
             [[36.45, 37.56], [37.56, 38.02], [38.02, 39.3], [39.5, 41.6]], ['gust', 'flip', 'tumble-hit', 'tumble-hit2', 'crash', 'scrap-flap']),
    'total': ('En total, menos de dos minutos: el reloj suma los cuatro vuelos (12+12+15+59 s) sobre una vuelta de 2 minutos y aparece MENOS DE 2 MIN',
              'Reloj de 2 minutos, segmentos por vuelo, rótulo, avión roto, Orville señala', 'Avión roto en la playa',
              'Reloj sin completar la vuelta y rótulo MENOS DE 2 MIN', (42.5, 42.9), TOTAL_SEG[0], (42.9, 44.7), 45.5,
              [[42.4, 42.8], [42.9, 44.7], [45.3, 45.5]], _ids('seg-') + ['total-label']),
    'question': ('Pregunta: Orville invita señalando el avión, Wilbur se encoge de hombros y aparece un signo de pregunta',
                 'Orville, Wilbur, avión roto, signo ?', 'Hermanos mirando el avión', 'Signo ? sobre el avión, Wilbur con las palmas arriba',
                 (46.9, 47.1), E['q-pop'], (47.15, 47.6), 48.2, [[47.1, 47.6]], ['q-pop']),
    'ending': ('Reflexión final tipeada después de la última frase sobre la escena atenuada',
               'Texto pixel, hermanos y avión roto', 'Pregunta hecha', 'Reflexión completa; fundido a negro',
               (48.3, 48.35), 48.35, (48.35, 51.0), 52.0, [[48.35, 51.0], [53.1, 53.8]], []),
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
    regions = {
        'hook': (0, 10, 179, 210), 'beach': (0, 84, 179, 206), 'launch': (0, 100, 179, 208), 'flight': (0, 20, 179, 218),
        'gag': (0, 30, 179, 218), 'tally': (20, 30, 160, 218), 'wilbur': (0, 20, 179, 210), 'gust': (0, 20, 179, 208),
        'total': (0, 40, 179, 208), 'question': (0, 40, 179, 208), 'ending': (20, 30, 179, 208)}
    run = R.RUN
    files = ['director/render_b7.py', 'director/mix_b7.py', 'director/plan_b7.py', 'director/lib/b7_pixel_primitives.py',
             'director/lib/b7_pure_pixel_kit.py', 'director/lib/b7_reflective_ending.py', 'audio/narration.wav',
             'audio/words.json', 'qa/caption-bounds-logical.json']
    files += sorted({'sfx/biblioteca/audio/' + e['sfx'] for e in R.EVENTS})
    assets = [{'id': aid(f), 'path': f, 'role': 'renderer/source' if f.endswith('.py') else 'production input'} for f in files]
    audio = [{'id': 'narrator', 'kind': 'speech', 'provenance': 'Gemini TTS (gemini-3.1-flash-tts-preview), voz aprobada Sadachbia, generada con tools/voz.py para este video', 'asset_id': 'asset-narration'},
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
            'recomposition_evidence': 'director/render_b7.py: escenas compuestas de forma nativa en 180x320 (cielo alto para títulos, contadores y el avión de pasajeros; mar y dunas en franjas; playa con el Flyer y actores sobre el suelo; banda de subtítulo abajo); actores en capa 2x como la referencia vertical V3',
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
