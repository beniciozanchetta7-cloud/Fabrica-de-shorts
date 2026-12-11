#!/usr/bin/env python3
"""Genera b7-plan.json (esquema 1 de b7-review) desde el mismo guion de eventos del renderer."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import render_b7 as R  # noqa: E402

S = R.SCALE
E = R.EV

# id, intent, actor/objeto, antes, después, (anticipación), disparo, (respuesta), asentado, acción principal, eventos sfx
BEATS = {
    'tv-on': ('Prender la tele vieja y mostrar que en la nieve hay un pedacito del Big Bang',
              'Chico de gorro turquesa, botón de la tele, chispa turquesa', 'Tele apagada, chico quieto al lado',
              'Tele con nieve, chispa flotando arriba, chico sonriente', (0.15, 0.55), E['tv-power'], (0.62, 3.8), 4.1,
              [[0.15, 1.6], [1.6, 2.4], [2.25, 4.3]], ['tv-power', 'snow-on', 'star-rise']),
    'dial': ('Girar la perilla: ningún canal sintoniza y aparece la lluvia gris',
             'Mano del chico sobre la perilla, pantalla', 'Nieve fija, mano suelta',
             'Lluvia gris cayendo en la pantalla, mano soltó la perilla', (4.5, 4.9), E['knob-1'], (5.2, 8.0), 8.3,
             [[4.5, 7.3], [6.95, 8.4]], ['knob-1', 'knob-2', 'knob-3', 'rain']),
    'sources': ('Mostrar de dónde viene casi toda la nieve: aparatos, atmósfera y la propia tele',
                'Chico que señala, licuadora, nube con relámpago, tele', 'Chico mirando la tele',
                'Las tres fuentes mandaron ruido a la pantalla; chico de nuevo hacia la tele', (9.7, 10.0),
                E['src-blender'], (10.0, 13.2), 13.4, [[9.7, 11.0], [11.3, 12.3], [12.5, 13.5]],
                ['src-blender', 'src-cloud', 'src-tv']),
    'far': ('Una pequeña parte llega de mucho más lejos: un punto baja desde una estrella hasta la antena',
            'Punto turquesa, estrella lejana, antena del techo', 'Casa de noche, cámara baja',
            'Punto llegó a la antena, destello', (13.6, 15.0), 15.2, (15.2, 16.9), 17.1, [[13.6, 14.9], [15.0, 17.1]],
            ['far-dot-arrive']),
    'cmb': ('El fondo cósmico: un estallido se expande y se enfría en el mapa ovalado que llega a la Tierra',
            'Estallido, anillo que crece, óvalo moteado, Tierra', 'Espacio negro', 'Óvalo del fondo cósmico y ondas llegando a la Tierra',
            (17.2, 17.4), E['big-bang'], (17.4, 21.0), 22.5, [[17.4, 19.6], [19.6, 21.0], [21.2, 22.6]],
            ['big-bang', 'cmb-forms']),
    'scientists': ('Dos científicos en 1964 llegan a la antena de cuerno y se topan con un ruido sin buscarlo',
                   'Científica de anteojos, científico de moño, antena de cuerno', 'Campo vacío con la antena',
                   'Ambos sorprendidos frente a la antena, uno se rasca la cabeza', (22.8, 24.6), E['horn-signal'],
                   (25.7, 27.2), 27.2, [[22.8, 24.75], [24.75, 25.7], [25.7, 27.3]],
                   [f'step-a{n}' for n in range(1, 7)] + [f'step-b{n}' for n in range(1, 7)] + ['horn-signal']),
    'receiver': ('Intentan eliminar el ruido girando la perilla del receptor; la aguja sigue bailando',
                 'Mano de la científica en la perilla, aguja, osciloscopio, colega', 'Receptor con ruido',
                 'Ruido igual; ella triste, él niega con la cabeza', (27.4, 27.75), E['rx-knob-1'], (27.9, 30.3), 30.3,
                 [[27.4, 29.9], [29.6, 30.4]], ['rx-knob-1', 'rx-knob-2', 'rx-knob-3', 'rx-hiss']),
    'pigeons': ('Hasta sacaron a unas palomas: la escoba entra en la boca del cuerno y salen volando',
                'Científico con escoba, boca del cuerno, dos palomas', 'Palomas adentro, escoba afuera',
                'Palomas volando lejos, escoba retirada', (30.55, 30.9), E['broom-push'], (31.2, 32.3), 32.3,
                [[30.55, 31.9], [31.2, 32.4]], ['broom-push', 'pigeon-1', 'pigeon-2']),
    'still-noise': ('El ruido seguía ahí: aguja todavía oscilando y los dos se desaniman',
                    'Aguja, científica, científico', 'Esperanza tras sacar las palomas',
                    'Ruido sigue; ella cabizbaja, él se encoge de hombros', (32.45, 32.9), 32.9, (32.9, 34.1), 34.2,
                    [[32.9, 33.6], [33.2, 34.1]], ['rx-still']),
    'nobel': ('Era el eco del Big Bang: la onda entra en la antena, saltan de alegría y reciben la medalla del Nobel',
              'Destello en el cielo, onda, boca del cuerno, científicos, medalla', 'Antena de noche',
              'Medalla en la mano de la científica, colega aplaude', (34.8, 35.0), E['echo-arrive'], (35.9, 37.7), 38.4,
              [[34.8, 36.6], [36.8, 38.5]], ['echo-arrive', 'jump-land', 'medal-catch']),
    'return': ('Volver a casa: el chico se acerca a la nieve y un punto se vuelve un pequeño comienzo de todo',
               'Chico, pantalla, punto que estalla', 'Chico lejos de la tele', 'Mini estallido en la pantalla, chico contento',
               (38.6, 39.2), E['dot-glow'], (41.5, 43.4), 43.6, [[38.6, 39.86], [39.86, 40.4], [41.5, 43.6]],
               ['home-step1', 'home-step2', 'home-snow', 'dot-glow', 'mini-bang']),
    'question': ('Pregunta al espectador: el chico se da vuelta y ofrece la palma', 'Chico, mano abierta',
                 'Chico mirando la tele', 'Chico mirando al espectador con la palma abierta', (43.8, 44.0), 44.0,
                 (44.4, 45.6), 45.8, [[44.0, 45.0], [45.2, 45.6]], []),
    'ending': ('Reflexión final tipeada después de la última frase', 'Texto pixel, chico, tele',
               'Pregunta hecha', 'Reflexión completa pulsando; chico mira la tele y baja la mano', (46.3, 46.4), 46.4,
               (46.4, 48.8), 49.5, [[46.4, 48.8], [47.9, 48.2], [49.0, 49.5]], []),
}


NO_SFX = {'question': 'Gesto suave de palma abierta sin contacto material; la voz y la música llevan la pregunta',
          'ending': 'El tecleo del final se mezcla desde ENDING.events (recurso ending-keys); no hay otro contacto material'}


def cue_for(a, b):
    cs = [c for c in R.CAPTIONS if c['end'] > a and c['start'] < b]
    if not cs:
        return {'text': '(sin voz: reflexión final tipeada)', 'start': a, 'end': b}
    return {'text': ' '.join(c['text'] for c in cs), 'start': max(a, cs[0]['start']), 'end': min(b, cs[-1]['end'])}


def main():
    bounds = json.loads((R.RUN / 'qa/caption-bounds-logical.json').read_text())
    ev_by = {e['id']: e for e in R.EVENTS}
    beats = []
    for sid, a, b in R.SHOTS:
        intent, actor, before, after, ant, trig, resp, settle, pa, evs = BEATS[sid]
        sfx = []
        for eid in evs:
            e = ev_by[eid]
            sfx.append({'id': f'sfx-{eid}', 'event_id': sid, 'resource_id': 'tv-static' if e['sfx'] == 'STATIC' else 'foley-' + Path(e['sfx']).stem,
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
        'tv-on': (20, 100, 120, 206), 'dial': (0, 0, 179, 216), 'sources': (20, 50, 178, 206), 'far': (20, 10, 160, 206),
        'cmb': (8, 60, 172, 206), 'scientists': (0, 100, 178, 206), 'receiver': (10, 100, 178, 206),
        'pigeons': (0, 0, 179, 216), 'still-noise': (10, 100, 178, 206), 'nobel': (20, 30, 178, 206),
        'return': (0, 0, 179, 216), 'question': (20, 100, 140, 206), 'ending': (20, 30, 160, 206)}
    run = R.RUN
    files = ['director/render_b7.py', 'director/mix_b7.py', 'director/plan_b7.py', 'director/lib/b7_pixel_primitives.py',
             'director/lib/b7_pure_pixel_kit.py', 'director/lib/b7_reflective_ending.py', 'audio/narration.wav',
             'audio/words.json', 'sfx/estatica-tv-sintetizada.wav', 'sfx/biblioteca/audio/music/bgm-bit-quest.mp3',
             'qa/caption-bounds-logical.json']
    files += sorted({'sfx/biblioteca/audio/' + e['sfx'] for e in R.EVENTS if e['sfx'] != 'STATIC'})
    assets = [{'id': 'asset-' + Path(f).stem.replace('_', '-').lower() + ('-src' if f.endswith('.py') else ''), 'path': f,
               'role': 'renderer/source' if f.endswith('.py') else 'production input'} for f in files]
    audio = [{'id': 'narrator', 'kind': 'speech', 'provenance': 'Gemini TTS voz Zubenelgenubi, grabación aprobada de la muestra B3 reutilizada sin cambios', 'asset_id': 'asset-narration'},
             {'id': 'bgm', 'kind': 'music', 'provenance': 'Kevin MacLeod "Bit Quest", CC BY 4.0, biblioteca de la skill', 'asset_id': 'asset-bgm-bit-quest'},
             {'id': 'tv-static', 'kind': 'sfx', 'provenance': 'Estática sintetizada por el proyecto', 'asset_id': 'asset-estatica-tv-sintetizada'},
             {'id': 'ending-keys', 'kind': 'sfx', 'provenance': 'Tecleo determinístico de b7_reflective_ending.key_samples', 'asset_id': 'asset-b7-reflective-ending-src'}]
    for f in sorted({e['sfx'] for e in R.EVENTS if e['sfx'] != 'STATIC'}):
        st = Path(f).stem
        audio.append({'id': 'foley-' + st, 'kind': 'sfx', 'provenance': f'Biblioteca de la skill: {f}', 'asset_id': 'asset-' + st.replace('_', '-').lower()})
    plan = {
        'schema': 1, 'style': 'B7', 'author_id': 'fabrica-director-claude', 'duration': R.DUR,
        'require_user_acceptance': False,
        'narration': (run / 'narracion.txt').read_text().strip(),
        'beats': beats, 'captions': caps, 'assets': assets, 'audio_resources': audio,
        'portrait_layout': {
            'native_recomposition': True,
            'recomposition_evidence': 'director/render_b7.py: escenas compuestas de forma nativa en 180x320 (tele a la izquierda y chico a su derecha, ventana alta, antena de cuerno vertical, receptor apilado); actores en capa 2x como la referencia vertical V3',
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
