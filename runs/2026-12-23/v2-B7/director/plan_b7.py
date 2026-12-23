#!/usr/bin/env python3
"""Genera b7-plan.json (esquema 1 de b7-review) desde el mismo guion de eventos del renderer (v2 2026-12-23)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import render_b7 as R  # noqa: E402

S = R.SCALE
T, A, SH = R.T, R.A, R.SH


def rid(f):
    if f.startswith('propio/'):
        return 'propio-' + Path(f).stem
    return 'foley-' + Path(f).stem.replace(' ', '').replace('_', '-').lower()


def apath(f):
    return 'sfx/' + f[len('propio/'):] if f.startswith('propio/') else 'sfx/biblioteca/audio/' + f


def aid(f):
    return 'asset-' + Path(f).stem.replace(' ', '').replace('_', '-').lower() + ('-src' if f.endswith('.py') else '')


def iv(*x):
    return [[round(a, 3), round(b, 3)] for a, b in x]


E = R.EV
END = R.END_SPEECH
DS = R.DIAL_STROKES
ST = R.STROKE_TIMES
CPL = END + (R.ENDING.count - 1) * R.ENDING.frames_per_character / R.FPS     # tipeo completo
# id: intent, actor/objeto, antes, después, anticipación, disparo, respuesta, asentado, acción principal, eventos sfx
BEATS = {
    'hook': ('Gancho: 1955, el nene descuelga y disca a Papá Noel; pantalla dividida y en la base el coronel atiende el teléfono rojo',
             'Nene (gorro rojo y bufanda), teléfono de disco; coronel (gorra de oficial), teléfono rojo', 'Teléfono colgado, nene quieto',
             'Nene con el tubo en la oreja, ilusionado; coronel serio con el tubo rojo en la oreja',
             (DS[0] - 0.18, DS[0]), T['ring1'], (T['ring1'], T['col_pick1'] + 0.45), T['col_pick1'] + 0.6,
             iv((T['pick1'] - 0.35, T['pick1'] + 0.45), (DS[0] - 0.18, DS[-1] + R.DIAL_GO + 0.5), (A['mil'] - 0.2, T['sign1955'] + 0.25),
                (A['papa1'] - 0.3, A['papa1']), (R.SPLIT_T, T['col_pick1'] + 0.45)),
             ['receiver-pick', 'dial-1', 'dial-2', 'dial-3', 'sign-1955', 'hum-1', 'ring-1', 'colonel-pick-1']),
    'ad': ('Una tienda puso un aviso en un diario de Colorado con el teléfono de Papá Noel: el nene levanta y abre el diario; se enciende el aviso',
           'Nene, diario (DIARIO / COLORADO), aviso con dibujo de Papá Noel y número', 'Diario doblado abajo',
           'Diario abierto, aviso resaltado en primer plano', (SH['ad'][0], T['paper_open'] - 0.05), T['paper_open'],
           (T['paper_open'], T['ad_glow'] + 0.3), T['zoom_ad'] + 0.25,
           iv((SH['ad'][0], T['paper_open'] + 0.35), (T['ad_glow'] - 0.05, T['ad_glow'] + 0.3), (T['zoom_ad'], T['zoom_ad'] + 0.25),
              (A['papa2'] - 0.1, A['papa2'] + 0.2)),
           ['paper-open', 'ad-glow', 'zoom-ad']),
    'misprint': ('El número salió mal impreso: se resalta, el último dígito tiembla y cambia a un 8 rojo con mancha de tinta',
                 'Número del aviso, último dígito', 'Número 3-1225', 'Número 3-1228 con el 8 en rojo',
                 (T['num_glow'], T['digit_wobble']), T['digit_wobble'], (T['digit_wobble'], T['digit_flip'] + 0.2),
                 T['digit_flip'] + 0.3, iv((T['num_glow'], T['digit_flip'] + 0.3)),
                 ['number-glow', 'digit-wobble', 'digit-flip']),
    'line': ('Era la línea directa de un centro militar de radares: el pulso de la llamada viaja por el cable desde la casa hasta la base; gira la antena',
             'Número equivocado, cable entre postes, pulso dorado, base con antena de radar', 'Cable quieto',
             'El pulso llegó a la base; la antena emite su onda', (SH['line'][0], T['pulse0']), T['pulse0'],
             (T['pulse0'], T['pulse1'] + 0.4), T['ping1'] + 0.4,
             iv((T['pulse0'], T['pulse1'] + 0.4), (T['dish'] - 0.2, T['dish'] + 0.2), (A['centro'] - 0.1, A['centro'] + 0.15),
                (T['ping1'], T['ping1'] + 0.5)),
             ['pulse-run', 'pulse-arrive', 'radar-ping-1']),
    'answer': ('Atiende el coronel Harry Shoup, serio, como ante una emergencia: suena el teléfono rojo, lo levanta, se cuadra y se enciende la alarma',
               'Coronel, teléfono rojo, cartel CNEL. HARRY SHOUP, lámpara de alarma', 'Teléfono rojo sonando',
               'Coronel cuadrado con el tubo en la oreja; lámpara roja encendida', (T['col_pick2'] - 0.35, T['col_pick2']),
               T['col_pick2'], (T['col_pick2'], T['alarm'] + 0.5), T['alarm'] + 0.6,
               iv((SH['answer'][0], T['col_pick2'] + 0.45), (T['tag'], T['tag'] + 0.12), (A['como'] - 0.1, A['emergencia']),
                  (A['emergencia'] - 0.05, SH['answer'][1])),
               ['hum-2', 'ring-2', 'colonel-pick-2', 'name-tag', 'alarm-lamp']),
    'voice': ('Una vocecita pregunta si es Papá Noel: pantalla dividida, la onda baja del nene a la base, globo con gorrito y signo de pregunta; el nene salta',
              'Nene con el tubo, coronel con el tubo, globo (ícono, sin texto citado)', 'Coronel cuadrado escuchando',
              'Globo con gorrito y ?; nene aterriza del saltito', (A['vocecita'], A['pregunto']), T['voice_bubble'],
              (T['voice_bubble'], T['hop'] + 0.32), T['hop'] + 0.5,
              iv((A['vocecita'], A['pregunto'] + 0.3), (A['mas'] - 0.05, A['si'] - 0.05), (T['hop'], T['hop'] + 0.32)),
              ['voice-bubble', 'kid-hop']),
    'smile': ('El coronel entiende el error y le sigue el juego: aleja el tubo, lo mira, lo vuelve a la oreja, sonríe, se palmea la panza y JO JO JO',
              'Coronel (primer plano), tubo rojo, globo JO JO JO', 'Coronel serio', 'Coronel sonriente con la mano en la panza',
              (T['look_rx'] - 0.1, T['look_rx']), T['look_rx'], (T['look_rx'], T['jo'] + 0.15), T['pat2'] + 0.2,
              iv((T['look_rx'] - 0.1, T['back_rx'] + 0.1), (T['smile'], T['smile'] + 0.3), (T['jo'] - 0.05, T['jo'] + 0.15),
                 (T['pat1'] - 0.15, T['pat2'] + 0.2)),
              ['receiver-away', 'receiver-back', 'jo-bubble', 'belly-pat-1', 'belly-pat-2']),
    'team': ('Pide a su equipo contarle a cada chico dónde anda Papá Noel: señala, suenan los teléfonos y dos soldados atienden y señalan el cielo',
             'Coronel, dos soldados (gorro cuartelero), tres teléfonos, ruta dorada en el radar', 'Teléfonos colgados',
             'Dos soldados hablando, tercer teléfono sonando, ruta marcada en el radar', (T['point_team'] - 0.2, T['point_team']),
             T['pickA'], (T['pickA'], T['pickB'] + 0.4), A['noel4_end'] + 0.4,
             iv((T['point_team'] - 0.2, A['contarle'] + 0.5), (T['ringA'], T['pickA'] + 0.4), (T['ringB'], T['pickB'] + 0.4),
                (T['ringC'], SH['team'][1]), (A['donde'] - 0.1, A['noel4_end'] + 0.4)),
             ['point-team', 'ring-a', 'pick-a', 'ring-b', 'pick-b', 'ring-c', 'route-dots']),
    'map': ('Lo dibujaron con su trineo en el mapa: detrás de la placa transparente un soldado traza con lápiz graso el trineo y el reno',
            'Soldado, lápiz graso, placa de plexiglás con mapa', 'Placa sin dibujo', 'Trineo (patín curvado, respaldo, Papá Noel con gorro) y reno dibujados en rojo; plano detalle 4x sin mano ni cara, ~1 s antes del corte',
            (SH['map'][0], T['draw0']), T['draw0'], (T['draw0'], ST[-1][1]), ST[-1][1] + 0.4,
            iv((SH['map'][0], ST[-1][1] + 0.4), (T['zoom_map'], T['zoom_map'] + 0.1), (T['insert_map'], T['insert_map'] + 0.1)),
            [e['id'] for e in R.EVENTS if e['id'].startswith('marker-')]),
    'today': ('Hoy Norad lo sigue haciendo cada Nochebuena: en una pantalla moderna el trineo cruza el mapa y el operador lo señala',
              'Pantalla moderna, ícono de trineo, operador con auricular, carteles HOY y 24 DIC.', 'Mapa vacío',
              'Trineo cruzando con su ruta; 24 DIC.', (SH['today'][0], T['blip0']), T['blip0'],
              (T['blip0'], T['date_label'] + 0.2), T['date_label'] + 0.4,
              iv((T['hoy_label'], T['hoy_label'] + 0.2), (T['blip0'] - 0.1, SH['today'][1])),
              ['hoy-label', 'radar-ping-2', 'radar-ping-3', 'date-label']),
    'typo': ('Todo por un número equivocado: vuelve el aviso y un círculo rojo rodea el 8',
             'Número del aviso, círculo rojo', 'Número con el 8 rojo', '8 rodeado en rojo',
             (SH['typo'][0], T['circle0']), T['circle0'], (T['circle0'], T['circle1']), T['circle1'] + 0.2,
             iv((T['circle0'], T['circle1'])), ['circle-mark']),
    'question': ('Pregunta al espectador: aparece un ? dorado con gorrito y el nene le ofrece el tubo al espectador',
                 'Nene, tubo, signo ? con gorrito', 'Nene con el tubo en la oreja', 'Nene ofreciendo el tubo',
                 (T['qmark'] - 0.1, T['qmark']), T['qmark'], (T['qmark'], T['offer'] + 0.15), T['offer'] + 0.3,
                 iv((T['qmark'] - 0.1, T['qmark'] + 0.15), (T['offer'] - 0.25, T['offer'] + 0.15)),
                 ['question-pop', 'offer-phone']),
    'ending': ('Reflexión final tipeada después de la última frase', 'Texto pixel arriba, nene con el tubo',
               'Pregunta hecha', 'Reflexión completa pulsando; el nene vuelve el tubo a la oreja, mira la nieve y vuelve',
               (END, END + 0.05), END + 0.05, (END + 0.05, CPL), CPL + 0.2,
               iv((END + 0.05, CPL), (END + 1.0, END + 1.5), (END + 2.35, END + 2.5), (END + 4.15, END + 4.3)), []),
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
        end = b if sid != 'ending' else R.DUR
        ant = (max(ant[0], a), max(ant[1], a))           # la anticipación queda dentro del beat
        settle = min(settle, end)                       # el asentado no puede pasar el fin del beat
        resp = (resp[0], min(resp[1], settle))
        pa = [[x0, min(x1, end)] for x0, x1 in pa if x0 < end]
        sfx = []
        for eid in evs:
            e = ev_by[eid]
            sfx.append({'id': f'sfx-{eid}', 'event_id': sid, 'resource_id': rid(e['sfx']),
                        'offset': round(e['t'] - trig, 3), 'time': e['t'], 'purpose': f'Sonido causal del evento {eid}'})
        beats.append({'id': sid, 'start': a, 'end': b if sid != 'ending' else R.DUR, 'intent': intent, 'actor_object': actor,
                      'before': before, 'after': after, 'cue': cue_for(a, b),
                      'anticipation': [round(x, 3) for x in ant], 'trigger': round(trig, 3),
                      'response': [round(x, 3) for x in resp], 'settle': round(settle, 3), 'principal_action': pa,
                      'sfx': sfx, **({} if sfx else {'no_sfx_reason': NO_SFX[sid]})})
    caps = []
    for c in R.CAPTIONS:
        bl = bounds[c['id']]
        box = {k: v * S for k, v in bl.items()}
        w = box['right'] - box['left']
        caps.append({'id': c['id'], 'start': c['start'], 'end': c['end'], 'text': c['text'], 'line_count': 1,
                     'drawn_width': w, 'safe_width': (R.W - 2 * R.CAP_MARGIN) * S, 'bounds': box,
                     'left_margin': box['left'], 'right_margin': R.W * S - box['right']})
    regions = {'hook': (0, 6, 179, 212), 'ad': (60, 20, 179, 212), 'misprint': (0, 20, 179, 212),
               'line': (0, 20, 179, 212), 'answer': (40, 30, 179, 212), 'voice': (60, 6, 179, 212),
               'smile': (0, 20, 179, 212), 'team': (20, 40, 179, 212), 'map': (0, 30, 179, 212),
               'today': (0, 6, 179, 212), 'typo': (0, 20, 179, 212), 'question': (60, 40, 179, 212),
               'ending': (20, 30, 179, 212)}
    run = R.RUN
    files = ['director/render_b7.py', 'director/mix_b7.py', 'director/plan_b7.py', 'director/sfx_propios.py',
             'director/lib/b7_pixel_primitives.py', 'director/lib/b7_pure_pixel_kit.py',
             'director/lib/b7_reflective_ending.py', 'audio/narration.wav', 'audio/words.json',
             'qa/caption-bounds-logical.json']
    files += sorted({apath(e['sfx']) for e in R.EVENTS})
    assets = [{'id': aid(f), 'path': f, 'role': 'renderer/source' if f.endswith('.py') else 'production input'} for f in files]
    audio = [{'id': 'narrator', 'kind': 'speech', 'provenance': 'Gemini TTS (gemini-3.1-flash-tts-preview), voz aprobada Sadachbia, generada con tools/voz.py para este video (tiempos: Whisper local + ajuste por silencios del tramo inicial)', 'asset_id': 'asset-narration'},
             {'id': 'ending-keys', 'kind': 'sfx', 'provenance': 'Tecleo determinístico de b7_reflective_ending.key_samples', 'asset_id': 'asset-b7-reflective-ending-src'}]
    for f in sorted({e['sfx'] for e in R.EVENTS}):
        prov = (f'Sintetizado por el proyecto con director/sfx_propios.py: {f}' if f.startswith('propio/')
                else f'Biblioteca de la skill (CC0): {f}')
        audio.append({'id': rid(f), 'kind': 'sfx', 'provenance': prov, 'asset_id': aid(apath(f))})
    plan = {
        'schema': 1, 'style': 'B7', 'author_id': 'fabrica-director-claude', 'duration': R.DUR,
        'require_user_acceptance': False,
        'narration': (run / 'narracion.txt').read_text().strip(),
        'beats': beats, 'captions': caps, 'assets': assets, 'audio_resources': audio,
        'portrait_layout': {
            'native_recomposition': True,
            'recomposition_evidence': 'director/render_b7.py: escenas compuestas de forma nativa en 180x320 (casa con ventana alta, mesita y teléfono; pantalla dividida casa arriba / base abajo; diario sostenido a la derecha de la cara con primer plano del aviso; línea de postes de la casa a la base; sala de radares con consola arriba y escritorio; placa transparente con el soldado detrás; pantalla moderna arriba y operador abajo); actores en capa 2x como la referencia vertical V3',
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
