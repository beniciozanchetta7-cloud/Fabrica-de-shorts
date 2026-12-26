#!/usr/bin/env python3
"""Genera b7-plan.json (esquema 1 de b7-review) desde el mismo guion de eventos del renderer (v2 2026-12-26, copiado de runs/2026-12-25/v1-B7)."""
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
CPL = END + (R.ENDING.count - 1) * R.ENDING.frames_per_character / R.FPS     # tipeo completo
WJ, WD, WJH = R.W_JIM, R.W_HUG_D, R.W_HUG_J
CT = R.COIN_T


def evs(prefix):
    return [e['id'] for e in R.EVENTS if e['id'].startswith(prefix)]


# id: intent, actor/objeto, antes, después, anticipación, disparo, respuesta, asentado, acción principal, eventos sfx
BEATS = {
    'hook': ('Gancho: se abre el telón; Della, con su trenza larguísima, muestra unas tijeras junto a la trenza; Jim saca el reloj de bolsillo del chaleco y lo levanta',
             'Telón, Della (trenza, pollerita lila, tijeras), Jim (bombín, chaleco, reloj con cadena)', 'Telón cerrado',
             'Della ofrece la mano hacia Jim; Jim con el reloj en alto, colgando de su cadena', (0.0, T['curtain_open']), T['curtain_open'],
             (T['curtain_open'], 4.9), 5.0,
             iv((T['curtain_open'], T['curtain_open'] + 1.0), (T['snip_show'] - 0.45, T['snip_show'] + 0.5), (A['regalo1'] - 0.2, A['regalo1'] + 0.2),
                (T['watch_out'] - 0.25, T['watch_up'] + 0.8)),
             ['curtain-open', 'scissors-click', 'watch-out', 'watch-tick-1', 'watch-tick-2']),
    'book': ('Un cuento de O. Henry, 1905: Della levanta la tapa del libro en el atril, se pasa una hoja y bajan los carteles O. HENRY y 1905',
             'Della, Jim, libro en el atril, carteles O. HENRY y 1905', 'Libro cerrado', 'Libro abierto, carteles colgados, Jim asiente',
             (SH['book'][0] + 0.1, T['cover'] - 0.15), T['cover'], (T['cover'], T['sign_1905'] + 0.5), 8.4,
             iv((SH['book'][0] + 0.1, T['cover'] + 0.45), (T['sign_henry'] - 0.35, T['sign_henry'] + 0.25), (T['flip_a'], T['flip_a'] + 0.35),
                (T['sign_1905'] - 0.35, T['sign_1905'] + 0.5)),
             ['book-open', 'sign-henry', 'page-flip', 'sign-1905']),
    'coins': ('Nochebuena: en el departamento, Della pone en fila sus monedas (un dólar de plata y tres chicas), baja el cartel $1,87 y suspira',
              'Della, mesa, monedas, estufa encendida, ventana nevada, carteles NOCHEBUENA y $1,87', 'Monedas apiladas',
              'Monedas en fila, Della triste', (CT[0] - 0.55, CT[0] - 0.35), CT[0], (CT[0], 13.0), 13.05,
              iv((T['sign_noche'] - 0.35, T['sign_noche'] + 0.25), (CT[0] - 0.55, CT[-1] + 0.5), (T['sign_money'] - 0.35, T['sign_money'] + 0.25),
                 (T['sigh'], T['sigh'] + 0.4)),
              ['fire-bed-1', 'sign-nochebuena'] + evs('coin-') + ['sign-money', 'sigh']),
    'salon': ('Su tesoro, el pelo: brilla la trenza, Madame la admira y señala que llega abajo de las rodillas; la cámara se acerca (recorte 2x dentro del decorado), Della se da vuelta, Madame corta la trenza (dos tijeretazos), la levanta y le paga un billete de 20; Della se toca el pelo corto',
              'Della, Madame (rodete gris, delantal), tijeras, trenza, billete de 20, espejo, cartel PELUQUERÍA', 'Della con la trenza larga',
              'Della con pelo corto y el billete; la trenza en la mano de Madame', (T['snip1'] - 0.6, T['snip1'] - 0.1), T['snip1'],
              (T['snip1'], T['touch_hair1'] + 0.05), 18.9,
              iv((SH['salon'][0], SH['salon'][0] + 0.6), (T['sparkle'], T['sparkle'] + 0.9), (T['admire'], T['admire'] + 0.25),
                 (T['point'] - 0.2, A['rodillas_end'] + 0.3), (T['snip1'] - 0.6, T['snip2'] + 0.4), (T['bill'] - 0.25, T['take_bill'] + 0.35),
                 (T['touch_hair1'] - 0.25, T['touch_hair1'] + 0.05)),
              ['braid-sparkle', 'madame-admire', 'snip-1', 'snip-2', 'braid-off', 'bill-offer', 'bill-take', 'hair-touch-1']),
    'jewelry': ('Joyería: Della paga con el billete, el joyero saca la cadena de la vitrina y se la da; globo de pensamiento con el reloj de Jim y los retratos del padre y del abuelo',
                'Della (pelo corto), joyero (monóculo, moñito), vitrina, billete, cadena dorada, globo con reloj y dos retratos ovalados', 'Cadena en la vitrina',
                'Della con la cadena en alto; globo con reloj, padre y abuelo', (T['pay'] - 0.4, T['pay']), T['pay'],
                (T['pay'], T['portrait2'] + 0.1), 23.8,
                iv((SH['jewelry'][0], SH['jewelry'][0] + 0.35), (T['pay'] - 0.4, T['pay'] + 0.45), (T['pay'] + 0.05, T['chain_give'] + 0.45),
                   (T['bubble'] - 0.5, T['bubble'] + 0.15), (T['portrait1'] - 0.1, T['portrait1'] + 0.1), (T['portrait2'] - 0.1, T['portrait2'] + 0.1)),
                ['sign-joyeria', 'pay', 'chain-lift', 'chain-give', 'bubble-pop', 'portrait-father', 'portrait-grandfather']),
    'arrival': ('Jim llega: se abre la puerta a la noche nevada, entra con nieve en el bombín, se queda congelado al verla con el pelo corto; saca una cajita, se acerca la cámara (recorte 2x dentro del decorado) y la cajita se abre con dos peinetas de carey',
                'Jim, Della (cadena escondida detrás), puerta, cajita roja, dos peinetas de carey', 'Della sola esperando',
                'Primer plano 2x: peinetas a la vista, Della emocionada', (SH['arrival'][0], T['door_open']), T['door_open'],
                (T['door_open'], T['combs_shine'] + 0.6), 30.65,
                iv((T['door_open'], T['door_open'] + 0.3), (WJ.t0, WJ.t1), (T['freeze'], T['freeze'] + 0.2), (T['touch_hair2'] - 0.25, T['touch_hair2'] + 0.05),
                   (T['box_out'] - 0.3, T['box_out'] + 0.4), (T['zoom_in'], T['zoom_in'] + 0.5), (T['box_open'], T['box_open'] + 0.25),
                   (T['combs_shine'], T['combs_shine'] + 0.6)),
                ['fire-bed-2', 'door-creak', 'threshold-snow'] + evs('jim-step') + ['door-close', 'hair-touch-2', 'box-out', 'box-open', 'combs-shine']),
    'empty': ('Primer plano: Jim da vuelta el bolsillo vacío del chaleco; Della levanta la cadena con el mosquetón vacío; Jim se encoge de hombros (escena casi en silencio)',
              'Jim (bolsillo afuera), Della, cadena sin reloj, cajita con peinetas', 'Della con la cadena escondida',
              'Bolsillo vacío a la vista, cadena sin reloj en alto, sonrisa triste', (SH['empty'][0], T['pocket']), T['pocket'],
              (T['pocket'], T['shrug1'] + 0.5), 32.9,
              iv((SH['empty'][0], T['pocket'] + 0.25), (T['chain_show'] - 0.35, T['chain_show']), (T['shrug1'] - 0.2, T['shrug1'] + 0.5)),
              ['pocket-out', 'chain-show']),
    'useless': ('Los dos regalos no sirven: la cámara se acerca a la mesa (recorte 2x dentro del decorado) con las peinetas y la cadena; los dos los tocan, se encogen de hombros y se sonríen',
                'Della, Jim, mesa, cajita con peinetas, cadena sin reloj', 'Regalos sobre la mesa', 'Se miran y sonríen',
                (T['point_gifts'] - 0.3, T['point_gifts']), T['point_gifts'], (T['point_gifts'], 35.44), 35.45,
                iv((T['point_gifts'] - 0.3, T['point_gifts']), (T['shrug2'] - 0.15, T['shrug2'] + 0.15), (T['smile'], 35.45)),
                ['point-gifts', 'shrug']),
    'hug': ('Los más sabios, los verdaderos Reyes Magos: vuelven al escenario, dan un paso y se abrazan; detrás se encienden una por una tres coronas doradas y la luz los baña; quedan de la mano',
            'Della, Jim, tres coronas de pixeles, luz dorada', 'Coronas apagadas, separados', 'Abrazados bajo tres coronas encendidas, de la mano',
            (T['step_in'], T['hug'] - 0.35), T['hug'], (T['hug'], T['crown3'] + 0.5), 41.0,
            iv((T['step_in'], WJH.t1), (T['hug'] - 0.35, T['hug']), (T['crown1'], T['crown1'] + 0.5), (T['crown2'], T['crown2'] + 0.5),
               (T['crown3'], T['crown3'] + 0.5), (T['turn_front'] - 0.1, T['turn_front'] + 0.3)),
            evs('della-in') + evs('jim-in') + ['hug', 'crown-1', 'crown-2', 'crown-3']),
    'question': ('¿Qué habrías hecho?: el telón se cierra hasta dejar a la pareja en una franja de luz y aparece un ? dorado',
                 'Telón, pareja de la mano, signo ?', 'Telón abierto', 'Telón casi cerrado, ? arriba',
                 (SH['question'][0], T['curtain_close']), T['curtain_close'], (T['curtain_close'], T['qmark'] + 0.15), 42.7,
                 iv((T['curtain_close'], T['curtain_close'] + 0.9), (T['qmark'] - 0.1, T['qmark'] + 0.15)), ['curtain-close', 'question-pop']),
    'ending': ('Reflexión final tipeada después de la última frase', 'Texto pixel arriba, pareja en la franja de luz',
               'Pregunta hecha', 'Reflexión completa pulsando; Della apoya la cabeza en Jim y vuelve',
               (END, END + 0.05), END + 0.05, (END + 0.05, CPL), CPL + 0.2,
               iv((END + 0.05, CPL), (END + 1.0, END + 1.5), (END + 3.6, END + 4.1)), []),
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
    regions = {'hook': (6, 20, 173, 212), 'book': (20, 10, 170, 212), 'coins': (0, 10, 170, 212),
               'salon': (0, 10, 179, 212), 'jewelry': (0, 10, 179, 212), 'arrival': (0, 0, 179, 212),
               'empty': (0, 0, 179, 212), 'useless': (0, 0, 179, 212), 'hug': (20, 20, 160, 212),
               'question': (40, 40, 140, 212), 'ending': (30, 20, 150, 212)}
    run = R.RUN
    files = ['director/render_b7.py', 'director/mix_b7.py', 'director/plan_b7.py',
             'director/lib/b7_pixel_primitives.py', 'director/lib/b7_pure_pixel_kit.py',
             'director/lib/b7_reflective_ending.py', 'audio/narration.wav', 'audio/words.json',
             'qa/caption-bounds-logical.json']
    files += sorted({apath(e['sfx']) for e in R.EVENTS})
    assets = [{'id': aid(f), 'path': f, 'role': 'renderer/source' if f.endswith('.py') else 'production input'} for f in files]
    audio = [{'id': 'narrator', 'kind': 'speech', 'provenance': 'Gemini TTS (gemini-3.1-flash-tts-preview), voz aprobada Sadachbia, generada con tools/voz.py para este video (tiempos: Whisper small local alineado al texto exacto, 120/120 palabras)', 'asset_id': 'asset-narration'},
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
            'recomposition_evidence': 'director/render_b7.py: escenas compuestas de forma nativa en 180x320 (teatro con proscenio, bambalina, telón que se abre y se cierra y platea debajo de la banda; departamento con estufa a la izquierda, ventana nevada alta y puerta a la derecha; peluquería con espejo ovalado y repisa de pelucas; joyería con vitrina larga y globo de pensamiento arriba; primeros planos como recortes 2x dentro del departamento con el piso justo sobre la banda); carteles y globos siempre arriba de las cabezas; actores en capa 2x como la referencia vertical V3',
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
