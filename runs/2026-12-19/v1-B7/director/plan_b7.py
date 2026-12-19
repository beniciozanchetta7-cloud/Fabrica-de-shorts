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
def _ids(prefix):
    return [e['id'] for e in R.EVENTS if e['id'].startswith(prefix)]


STRUM = R.STRUM_DUET
STRUM_T = R.STRUM_TRUTH
BEATS = {
    'hook': ('Mohr rasguea la guitarra en la iglesia; un signo de pregunta aparece sobre el órgano del coro y él se encoge de hombros',
             'Mohr (cuello clerical, crucecita), guitarra colgada, órgano del coro, signo de pregunta',
             'Mohr quieto con la guitarra colgada', 'Rasgueó, miró el órgano con el "?" y se encogió de hombros',
             (0.15, 0.8), 1.0, (1.0, 6.4), 6.9, [[0.15, 4.6], [4.6, 5.6], [5.2, 6.9]], _ids('strum-h') + ['q-pop']),
    'village': ('Nochebuena de 1818 en Oberndorf: suena la campana, Mohr camina sobre la nieve hasta la iglesia y abre la puerta',
                'Campana, cartel 24 DIC 1818 / OBERNDORF, Mohr, huellas, puerta', 'Pueblo nevado, campana quieta, Mohr a la izquierda',
                'Mohr en la puerta abierta con luz cálida, huellas detrás', (7.0, 7.5), E['bell-1'], (7.5, 12.3), 12.5,
                [[7.5, 9.0], [7.7, 11.3], [10.05, 10.4], [11.35, 12.5]], ['bell-1'] + _ids('snow-step') + ['sign-drop', 'door-open']),
    'letter': ('Mohr abre el cajón del escritorio y saca la letra; aparece 1816 en el papel',
               'Mano de Mohr, perilla del cajón, papel con la letra', 'Mohr mirando la ventana, cajón cerrado',
               'Papel abierto entre las dos manos con 1816, Mohr contento', (12.9, 14.5), E['drawer-open'], (14.6, 16.9), 17.6,
               [[12.9, 13.3], [13.9, 15.1], [15.1, 16.3], [16.64, 17.6]], ['drawer-open', 'paper-grab', 'year-1816']),
    'handoff': ('Mohr camina hasta el organista Gruber, le entrega la letra y a Gruber se le prende la lamparita',
                'Mohr, papel, Gruber (bufanda roja), teclado del órgano, lamparita', 'Gruber de espaldas tocando el teclado',
                'Gruber con el papel y la lamparita prendida, ambos contentos', (20.05, 20.5), E['paper-handoff'], (20.6, 22.0), 22.3,
                [[18.1, 19.62], [19.4, 20.05], [20.05, 21.1], [21.5, 22.3]], _ids('wood-step') + ['paper-handoff', 'bulb']),
    'duet': ('Esa noche cantan los dos en la iglesia: Mohr rasguea la guitarra, Gruber canta grave con la mano en el pecho; la gente se mece',
             'Mohr y guitarra, Gruber, notas, gente en los bancos', 'Mohr baja la guitarra, Gruber a su lado',
             'Dueto en marcha, planos cerrados de Mohr y luego de Gruber', (22.6, 23.4), STRUM[0], (23.8, 28.9), 29.0,
             [[22.6, 23.8], [23.8, 26.1], [26.1, 27.3], [27.3, 29.1]], _ids('strum-d') + ['strum-mohr']),
    'title': ('Esa canción es Noche de Paz: se iluminan las ventanas, salen notas, suena la campana y aparece el título palabra por palabra',
              'Ventanas de la iglesia, notas, campana, título', 'Iglesia de noche con ventanas apagadas',
              'Título NOCHE DE PAZ completo sobre la iglesia, campana meciéndose', (29.1, 29.3), E['window-glow'], (29.3, 31.56), 31.7,
              [[29.3, 30.5], [30.5, 31.9]], ['window-glow', 'bell-2']),
    'myth': ('Relato (en sepia): el narrador señala el órgano, aparece una grieta y ratones muerden los fuelles; después señala la guitarra',
             'Narrador de gorro turquesa, órgano, grieta, ratones, fuelles, guitarra apoyada', 'Coro alto con el órgano entero',
             'Órgano agrietado, ratones en los fuelles, narrador señalando la guitarra', (32.25, 32.7), E['organ-crack'], (34.1, 35.7), 36.2,
             [[32.25, 32.7], [34.0, 35.3], [35.3, 36.2]], ['organ-crack', 'mouse-1', 'mouse-2']),
    'no-proof': ('Pero no hay pruebas: los ratones se van, la grieta se borra, cae el sello SIN PRUEBAS y el narrador se encoge de hombros',
                 'Ratones, grieta, sello, narrador', 'Órgano agrietado en sepia', 'Órgano sano en color, sello SIN PRUEBAS, narrador con las palmas arriba',
                 (36.3, 37.0), E['stamp'], (37.04, 37.85), 38.0, [[36.3, 37.0], [37.04, 37.6], [37.45, 38.1]], ['stamp']),
    'truth': ('Lo que sí sabemos: guitarra y dos voces, el órgano callado al fondo; en "dos voces" cantan los dos a la vez',
              'Mohr y guitarra, Gruber, notas, órgano del coro', 'Mohr con la guitarra lista', 'Los dos cantando juntos en plano cerrado',
              (38.15, 38.4), STRUM_T[0], (38.4, 42.2), 42.3, [[38.15, 40.4], [40.4, 41.44], [41.44, 42.4]], _ids('strum-t') + ['strum-guitarra']),
    'question': ('Pregunta al espectador: Mohr deja de tocar, se da vuelta y se encoge de hombros; Gruber lo mira',
                 'Mohr, Gruber', 'Mohr tocando de perfil', 'Mohr de frente al otro lado con las palmas arriba',
                 (42.45, 42.75), 42.75, (42.9, 43.4), 43.6, [[42.45, 43.35], [43.1, 44.2]], []),
    'ending': ('Reflexión final tipeada después de la última frase; Mohr vuelve a la guitarra y da un último rasgueo, Gruber asiente',
               'Texto pixel, Mohr y guitarra, Gruber', 'Pregunta hecha', 'Reflexión completa pulsando; último rasgueo y asentimiento',
               (44.2, 44.25), 44.25, (44.25, 46.6), 48.0, [[44.25, 45.7], [45.2, 46.6], [47.4, 47.9]], ['last-strum']),
}
STRUM = R.STRUM_DUET
STRUM_T = R.STRUM_TRUTH


NO_SFX = {'question': 'Gesto de encogerse de hombros sin contacto material; la voz lleva la pregunta'}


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
        'hook': (0, 26, 130, 206), 'village': (0, 26, 179, 210), 'letter': (60, 120, 172, 206), 'handoff': (0, 96, 179, 206),
        'duet': (0, 0, 179, 216), 'title': (20, 30, 179, 206), 'myth': (0, 30, 179, 206), 'no-proof': (0, 30, 179, 206),
        'truth': (0, 0, 179, 216), 'question': (0, 0, 179, 216), 'ending': (20, 30, 179, 206)}
    run = R.RUN
    files = ['director/render_b7.py', 'director/mix_b7.py', 'director/plan_b7.py', 'director/lib/b7_pixel_primitives.py',
             'director/lib/b7_pure_pixel_kit.py', 'director/lib/b7_reflective_ending.py', 'audio/narration.wav',
             'audio/words.json', 'qa/caption-bounds-logical.json']
    files += sorted({'sfx/biblioteca/audio/' + e['sfx'] for e in R.EVENTS})
    assets = [{'id': aid(f), 'path': f, 'role': 'renderer/source' if f.endswith('.py') else 'production input'} for f in files]
    audio = [{'id': 'narrator', 'kind': 'speech', 'provenance': 'Gemini TTS (gemini-3.1-flash-tts-preview), voz aprobada Puck, generada con tools/voz.py para este video', 'asset_id': 'asset-narration'},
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
            'recomposition_evidence': 'director/render_b7.py: escenas compuestas de forma nativa en 180x320 (coro alto con órgano arriba a la izquierda y bancos debajo, campanario vertical, órgano de tubos alto en el coro, escritorio con cajón); actores en capa 2x como la referencia vertical V3',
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
