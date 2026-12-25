#!/usr/bin/env python3
"""Genera b7-plan.json (esquema 1 de b7-review) desde el mismo guion de eventos del renderer (v1 2026-12-25, copiado de runs/2026-12-23/v2-B7)."""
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
FL = R.FLIPS
CPL = END + (R.ENDING.count - 1) * R.ENDING.frames_per_character / R.FPS     # tipeo completo
WS, WI, WO, WE, WD = R.W_SOLDIER, R.W_TIP_IN, R.W_TIP_OUT, R.W_ENTER, R.W_SHADOW


def evs(prefix):
    return [e['id'] for e in R.EVENTS if e['id'].startswith(prefix)]


# id: intent, actor/objeto, antes, después, anticipación, disparo, respuesta, asentado, acción principal, eventos sfx
BEATS = {
    'crier': ('Gancho: en la plaza el pregonero toca la campana y desenrolla un aviso con una corona de acebo que se tacha; los vecinos se sorprenden',
              'Pregonero (sombrero de tres picos, faja dorada, campana), rollo con corona de acebo, dos vecinos', 'Plaza tranquila, rollo cerrado',
              'Corona tachada en rojo; vecinos con la mano en la cara, se miran', (0.05, 0.25), T['bell'],
              (T['bell'], T['react1'] + 0.2), T['react1'] + 0.4,
              iv((0.05, 1.4), (T['unroll'] - 0.35, T['unroll'] + 0.45), (T['cross1'], T['cross1'] + 0.3), (T['react1'], T['react1'] + 0.55)),
              ['bell-ring', 'scroll-unroll', 'wreath-cross', 'neighbors-gasp']),
    'parliament': ('Junio de 1647: el Parlamento golpea el martillo y se tachan la Navidad (arbolito) y la Pascua (huevo)',
                   'Dos lores con peluca, martillo y taco, cartel JUNIO 1647, cuadro con arbolito y huevo', 'Cuadro con las dos fiestas encendidas',
                   'Arbolito y huevo apagados y tachados', (T['sign1647'] - 0.35, T['sign1647']), T['gavel1'],
                   (T['gavel1'], T['cross_egg'] + 0.3), T['cross_egg'] + 0.45,
                   iv((T['sign1647'] - 0.35, T['sign1647'] + 0.25), (T['paper'] - 0.3, T['paper'] + 0.1), (T['gavel1'] - 0.9, T['gavel1'] + 0.4),
                      (A['fiesta'], A['fiesta'] + 0.4), (T['cross_tree'], T['cross_tree'] + 0.3), (T['gavel2'] - 0.9, T['gavel2'] + 0.1),
                      (T['cross_egg'], T['cross_egg'] + 0.3)),
                   ['sign-1647', 'paper-read', 'gavel-1', 'tree-cross', 'gavel-2', 'egg-cross']),
    'decor': ('Nada de acebo ni hiedra: el vecino descuelga la corona de la puerta y la esconde; la vecina arranca la hiedra del marco',
              'Vecino (sombrero), corona de acebo, vecina (cofia), hiedra del marco de la puerta', 'Corona en la puerta, hiedra en el marco',
              'Corona escondida detrás del vecino, hiedra en la mano de la vecina; plano 2x de la puerta', (T['wreath'] - 0.45, T['wreath']),
              T['wreath'], (T['wreath'], T['ivy'] + 0.4), T['ivy'] + 0.6,
              iv((T['wreath'] - 0.45, T['wreath'] + 1.0), (T['ivy'] - 0.4, T['ivy'] + 0.4)), ['wreath-off', 'ivy-off']),
    'choir': ('Nada de villancicos: tres cantores abren la boca, aparece un globo con una nota y se tacha; cierran el cancionero',
              'Tres cantores, cancionero, globo con nota musical (imagen, sin sonido de canto)', 'Cantores cantando', 'Nota tachada, cantores tristes, cancionero cerrado',
              (SH['choir'][0], T['sing']), T['note'], (T['note'], T['cross_note'] + 0.3), T['book_close'] + 0.3,
              iv((T['sing'], T['book_close'] + 0.3)), ['note-bubble', 'note-cross', 'songbook-close']),
    'soldiers': ('Soldados enviados a cortar los festejos: un soldado entra caminando, levanta la palma y tira abajo los banderines',
                 'Soldado (casco y banda roja, alabarda), dos vecinos que bailan, banderines', 'Vecinos bailando bajo los banderines',
                 'Banderines caídos, vecinos quietos y tristes', (WS.t0, T['stop_hand'] - 0.25), T['stop_hand'],
                 (T['stop_hand'], T['yank'] + 0.35), T['yank'] + 0.6,
                 iv((WS.t0, WS.t1), (T['stop_hand'] - 0.25, T['stop_hand'] + 0.35), (T['yank'] - 0.45, T['yank'] + 0.35)),
                 evs('soldier-step') + ['stop-hand', 'bunting-fall']),
    'kitchen': ('En Londres se llevaban la comida: el soldado entra en puntas de pie, levanta la olla humeante y se va; la familia mira la mesa vacía',
                'Soldado, olla con vapor, chimenea, madre (cofia) y chico (gorrita), mesa con platos vacíos, cartel LONDRES', 'Olla colgada sobre el fuego',
                'Gancho vacío; familia triste mirando', (WI.t0, T['lift'] - 0.45), T['lift'], (T['lift'], WO.t1), WO.t1 + 0.2,
                iv((WI.t0, WI.t1), (T['sign_lon'] - 0.35, T['sign_lon'] + 0.25), (T['lift'] - 0.45, T['lift'] + 0.3), (WO.t0 - 0.25, WO.t1),
                   (T['look_empty'], T['look_empty'] + 0.3)),
                ['fire-bed', 'sign-londres'] + evs('tiptoe-in') + ['pot-lift'] + evs('tiptoe-out') + ['family-look']),
    'people': ('La mayoría no quiso dejar de festejar: los vecinos se miran, niegan con la cabeza y el vecino saca la corona escondida',
               'Tres vecinos, corona de acebo escondida', 'Corona detrás de la espalda', 'Corona en alto, todos sonríen y aplauden',
               (SH['people'][0], T['turn_look']), T['shake'], (T['shake'], T['reveal'] + 0.35), T['reveal'] + 0.6,
               iv((T['turn_look'], T['turn_look'] + 0.6), (T['shake'], T['shake'] + 0.9), (T['reveal'], T['reveal'] + 0.6)),
               ['heads-shake', 'wreath-reveal']),
    'facade': ('Celebraciones a escondidas: de noche una vecina entra a la casa y se cierran las cortinas',
               'Vecina (cofia), puerta, ventanas con cortinas', 'Ventanas encendidas abiertas', 'Cortinas cerradas con sombritas que festejan',
               (WE.t0, WE.t1), round(A['celebraciones'] + 0.5, 3), (round(A['celebraciones'] + 0.5, 3), T['curtain'] + 0.4), T['curtain'] + 0.6,
               iv((WE.t0, WE.t1 + 0.1), (T['curtain'], T['curtain'] + 0.4), (T['curtain'] + 0.4, SH['facade'][1])),
               evs('neighbor-step') + ['door-close', 'curtain-close']),
    'inside': ('Puertas adentro: la familia canta bajito junto a la vela; la sombra de un soldado pasa por la cortina y se quedan quietos',
               'Familia de tres, vela, acebo, sombra del soldado en la cortina', 'Familia cantando', 'Familia quieta, la madre con el dedo en los labios',
               (SH['inside'][0], WD.t0), T['shh'], (T['shh'], WD.t1), round(SH['inside'][1] - 0.02, 3),
               iv((SH['inside'][0], WD.t0 + 0.2), (WD.t0, WD.t1), (T['shh'] - 0.2, T['shh'])), evs('shadow-step') + ['family-shh']),
    'decade': ('Así pasó más de una década: el calendario pasa hojas de 1647 a 1659 y la vela se consume',
               'Calendario de pared, hojas que vuelan, vela', 'Calendario en 1647, vela entera', 'Calendario en 1659, vela casi consumida',
               (SH['decade'][0], FL[0]), FL[0], (FL[0], FL[-1] + 0.35), FL[-1] + 0.5, iv((FL[0], FL[-1] + 0.35)), evs('page-')),
    'king': ('1660: llega el carruaje del rey trotando, se detiene y el rey saluda; los vecinos lo saludan',
             'Carruaje con caballo, rey (corona y capa), cartel 1660, dos vecinos', 'Plaza vacía', 'Carruaje detenido, rey saludando',
             (T['carriage0'], T['carriage_stop']), T['carriage_stop'], (T['carriage_stop'], T['wave'] + 0.45), T['wave'] + 0.5,
             iv((T['carriage0'], T['carriage_stop']), (T['sign1660'] - 0.35, T['sign1660'] + 0.25), (T['wave'] - 0.2, SH['king'][1])),
             ['trot', 'sign-1660', 'king-wave']),
    'return': ('Volvió la Navidad del todo: se abren los postigos, el vecino cuelga la corona en la puerta, suben los banderines y todos saltan',
               'Vecino con la corona, puerta, postigos, banderines, vecinos', 'Postigos cerrados, puerta sin corona', 'Ventanas encendidas con acebo, corona colgada, todos festejan',
               (SH['return'][0] + 0.1, T['hang']), T['hang'], (T['hang'], T['hop'] + 0.5), T['hop'] + 0.7,
               iv((SH['return'][0] + 0.1, T['hang'] + 0.5), (T['shutters'], T['shutters'] + 0.4), (T['hop'] - 0.2, SH['return'][1])),
               ['shutters-open', 'wreath-hang', 'crowd-joy']),
    'toast': ('Hoy: el pregonero del principio, con gorro navideño, levanta la copa, guiña y pregunta con el dedo en los labios; aparece un ? pixel',
              'Pregonero (gorro navideño), copa, dos vecinos que aplauden, signo ?', 'Pregonero con la copa baja',
              'Pregonero con el dedo en los labios, ? arriba', (A['asi2'] - 0.05, T['raise_cup']), T['raise_cup'],
              (T['raise_cup'], T['shh2']), T['shh2'] + 0.2,
              iv((A['asi2'] - 0.05, A['asi2'] + 0.35), (A['festejando'] - 0.1, A['festejando'] + 0.6), (T['raise_cup'], T['raise_cup'] + 0.6),
                 (T['wink'], T['wink'] + 0.45), (T['qmark'] - 0.1, T['qmark'] + 0.15), (T['shh2'] - 0.4, T['shh2'])),
              ['cup-raise', 'cup-clink', 'wink', 'question-pop', 'shh-finger']),
    'ending': ('Reflexión final tipeada después de la última frase', 'Texto pixel arriba, pregonero y vecinos en la plaza',
               'Pregunta hecha', 'Reflexión completa pulsando; el pregonero baja la mano, mira a los vecinos y vuelve',
               (END, END + 0.05), END + 0.05, (END + 0.05, CPL), CPL + 0.2,
               iv((END + 0.05, CPL), (END + 1.2, END + 1.6), (END + 1.95, END + 2.15), (END + 3.55, END + 3.75)), []),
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
        # sin recortes silenciosos: si algo sale del beat, se corrige el renderer (error de noches anteriores)
        bad = [n for n, ok in (('anticipación', a <= ant[0] <= ant[1] <= trig), ('disparo', a <= trig <= end),
                               ('respuesta', trig <= resp[0] <= resp[1] <= settle), ('asentado', settle <= end),
                               ('acción', all(a <= x0 < x1 <= end for x0, x1 in pa))) if not ok]
        if bad:
            raise SystemExit(f'Beat {sid} [{a}, {end}]: fuera de orden/rango: {bad} ant={ant} trig={trig} resp={resp} settle={settle} pa={pa}')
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
    regions = {'crier': (0, 20, 179, 212), 'parliament': (0, 6, 179, 212), 'decor': (0, 20, 179, 212),
               'choir': (0, 60, 179, 212), 'soldiers': (0, 90, 179, 212), 'kitchen': (0, 6, 179, 212),
               'people': (0, 100, 179, 212), 'facade': (40, 60, 179, 212), 'inside': (90, 50, 179, 212),
               'decade': (30, 30, 170, 205), 'king': (0, 6, 179, 212), 'return': (0, 60, 179, 212),
               'toast': (0, 30, 179, 212), 'ending': (20, 30, 179, 212)}
    run = R.RUN
    files = ['director/render_b7.py', 'director/mix_b7.py', 'director/plan_b7.py',
             'director/lib/b7_pixel_primitives.py', 'director/lib/b7_pure_pixel_kit.py',
             'director/lib/b7_reflective_ending.py', 'audio/narration.wav', 'audio/words.json',
             'qa/caption-bounds-logical.json']
    files += sorted({apath(e['sfx']) for e in R.EVENTS})
    assets = [{'id': aid(f), 'path': f, 'role': 'renderer/source' if f.endswith('.py') else 'production input'} for f in files]
    audio = [{'id': 'narrator', 'kind': 'speech', 'provenance': 'Gemini TTS (gemini-3.1-flash-tts-preview), voz aprobada Achird, generada con tools/voz.py para este video (tiempos: Whisper small local alineado al texto exacto, 127/127 palabras con pareja)', 'asset_id': 'asset-narration'},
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
            'recomposition_evidence': 'director/render_b7.py: escenas compuestas de forma nativa en 180x320 (plaza con capilla, casa Tudor con puerta alta y casa de ventanas con postigos; salón del Parlamento con cuadro de las fiestas arriba y mesa larga; cocina con chimenea a la izquierda, ventana alta y mesa a la derecha; calendario de pared a pantalla completa; carruaje con caballo en la plaza); carteles y globos siempre arriba de las cabezas; actores en capa 2x como la referencia vertical V3',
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
