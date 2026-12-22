#!/usr/bin/env python3
"""Genera b7-plan.json (esquema 1 de b7-review) desde el mismo guion de eventos del renderer (v1 2026-12-22)."""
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
# id: intent, actor/objeto, antes, después, anticipación, disparo, respuesta, asentado, acción principal, eventos sfx
BEATS = {
    'hook': ('Gancho: se abre el telón, el presentador sacude el cascabel y tacha con una tapa la palabra NAVIDAD',
             'Presentador (moño rojo), cascabel dorado en su mano derecha, cuerda y cartel NAVIDAD', 'Telón cerrado',
             'Cartel NAVIDAD tapado con una X roja; presentador contento con el cascabel',
             (A['navidad'] - 0.6, A['navidad'] - 0.1), T['cord'], (T['cord'], T['flap'] + 0.4), T['flap'] + 0.8,
             iv((0.0, 0.8), (T['shake1'] - 0.3, T['shake2'] + 0.4), (A['dice'] - 0.1, A['dice'] + 0.3),
                (A['navidad'] - 0.6, T['flap'] + 0.8)),
             ['curtain-open', 'bell-shake-1', 'bell-shake-2', 'cord-pull', 'x-flap']),
    'rise': ('Y un día sonó en el espacio: suelta el cascabel, sube, suena y el fondo se vuelve cielo estrellado',
             'Presentador, cascabel, telón de fondo', 'Cascabel en la mano, fondo azul de teatro',
             'Cascabel arriba entre estrellas; presentador mira hacia arriba',
             (SH['rise'][0], T['release']), T['release'], (T['release'], T['stars'] + 0.3), T['stars'] + 0.6,
             iv((SH['rise'][0], T['stars'] + 0.6), (T['stars'] + 0.6, SH['rise'][1])),
             ['bell-release', 'bell-ring', 'stars-on']),
    'sleigh': ('1857: un cochero de galera va en trineo tirado por un caballo; cae el cartel 1857',
               'Cochero (galera y bufanda), caballo al trote, trineo, cartel 1857', 'Cambio de escena: paisaje nevado',
               'Trineo avanzando; cochero se encoge en "nada más"', (A['mil1'], T['sign1857'] - 0.05), T['sign1857'],
               (T['sign1857'], T['sign1857'] + 0.3), T['sign1857'] + 0.4,
               iv((SH['sleigh'][0], SH['sleigh'][1])),
               ['hooves', 'sleigh-bells', 'sign-1857']),
    'holiday': ('Con los años quedó pegada a las fiestas: frena el trineo, cartel JINGLE BELLS, crece un arbolito, '
                'cae la guirnalda y el cochero pone la estrella',
                'Cochero, estrella del asiento, arbolito, guirnalda, cartel', 'Trineo andando, estrella en el asiento',
                'Árbol con estrella y guirnalda alrededor del trineo', (T['star_grab'] - 0.35, T['star_grab']),
                T['star_place'], (T['star_place'], T['star_place'] + 0.6), T['star_place'] + 0.7,
                iv((SH['holiday'][0], T['jb_sign'] + 0.2), (T['tree'] - 0.05, T['tree'] + 0.4),
                   (T['garland'] - 0.05, SH['holiday'][1])),
                ['jb-sign', 'tree-pop', 'garland-drop', 'star-place']),
    'orbit': ('Diciembre de 1965: una cápsula genérica cruza sobre la Tierra; sello DIC. 1965',
              'Cápsula sin marcas, Tierra pixel, rótulo', 'Espacio', 'Cápsula pasando, rótulo DIC. 1965',
              (A['mil2'] - 0.1, T['date'] - 0.05), T['date'], (T['date'], T['date'] + 0.3), T['date'] + 0.4,
              iv((SH['orbit'][0], SH['orbit'][1])), ['date-stamp']),
    'crew': ('Stafford y Schirra en la cabina: cada uno saluda con su nombre, miran la Tierra y Schirra aprieta GEMINI 6',
             'Stafford (parche turquesa), Schirra (parche dorado), botón y rótulo GEMINI 6, ventanilla',
             'Cabina con rótulo apagado', 'Rótulo GEMINI 6 encendido; los dos contentos', (T['panel'] - 0.4, T['panel']),
             T['panel'], (T['panel'], T['panel'] + 0.7), T['panel'] + 0.8,
             iv((SH['crew'][0], T['tag_sc'] + 1.0), (A['orbitan'] - 0.1, A['orbitan'] + 0.4),
                (T['panel'] - 0.4, SH['crew'][1])),
             ['hum-1', 'tag-stafford', 'tag-schirra', 'panel-press', 'panel-tone']),
    'radio': ('Stafford toma el micrófono y avisa por radio; por la ventanilla cruza una silueta y la señala',
              'Mano de Stafford, micrófono con cable, ventanilla, silueta, globo', 'Micrófono colgado',
              'Stafford con el micrófono señalando la silueta; Schirra sorprendido', (T['mic'] - 0.35, T['mic']), T['mic'],
              (T['mic'], A['satelite'] + 0.3), A['satelite'] + 0.4,
              iv((SH['radio'][0], A['avisa'] + 0.2), (A['avisa'] + 0.2, A['veo'] + 0.4), (A['veo'], SH['radio'][1])),
              ['mic-grab', 'radio-static-1', 'bubble-pop']),
    'control': ('En el control de misión el controlador escucha la radio, aparece otro punto en la pantalla y se rasca la cabeza',
                'Controlador (auricular y corbata), parlante, pantalla con dos puntos', 'Un solo punto en el mapa',
                'Dos puntos en el mapa; controlador confundido', (SH['control'][0], T['speaker']), T['speaker'],
                (T['speaker'], A['senas_end']), A['senas_end'] + 0.35,
                iv((SH['control'][0], SH['control'][1])), ['speaker-static', 'screen-blip']),
    'santa': ('Era una broma: por la ventanilla la silueta resulta ser Papá Noel que saluda; Schirra se tapa la risa',
              'Papá Noel pixel en trineo, Schirra, Stafford con micrófono', 'Silueta oscura',
              'Papá Noel a color saludando; Schirra riéndose tapándose la boca', (T['cover'] - 0.3, T['cover']),
              T['reveal'], (T['reveal'], A['noel_end']), A['noel_end'] + 0.2,
              iv((SH['santa'][0], SH['santa'][1])), ['hum-2', 'santa-reveal', 'santa-bells']),
    'play': ('Sacan una armónica y cascabeles y tocan Jingle Bells; las notas flotan en gravedad cero',
             'Schirra y armónica, Stafford y tira de cascabeles, notas', 'Manos vacías, micrófono en la mano',
             'Los dos tocando, notas flotando', (T['harm_out'] - 0.35, T['harm_out']), R.TUNE_T0,
             (R.TUNE_T0, SH['play'][1]), SH['play'][1],
             iv((SH['play'][0], SH['play'][1])),
             ['mic-hang', 'harmonica-out', 'bells-out', 'bells-shake']),
    'first': ('Primera vez que se tocaron instrumentos en el espacio: cae el cartel y aparecen la armónica y los cascabeles junto a la cápsula',
              'Cartel rojo, cápsula, notas, íconos de los instrumentos', 'Cápsula con notas saliendo',
              'Cartel PRIMEROS INSTRUMENTOS EN EL ESPACIO con los dos instrumentos', (T['banner'] - 0.3, T['banner']),
              T['banner'], (T['banner'], T['icons'] + 0.3), T['icons'] + 0.4,
              iv((SH['first'][0], SH['first'][1])), ['banner-drop', 'icons-pop']),
    'tremendos': ('Desde la Tierra responden: el controlador aprieta el botón para hablar, se ríe y golpea la consola',
                  'Controlador, botón, consola, globo JA JA', 'Controlador escuchando', 'Controlador riéndose',
                  (T['talk'] - 0.35, T['talk']), T['talk'], (T['reply'], T['slap2'] + 0.25), T['slap2'] + 0.4,
                  iv((SH['tremendos'][0], SH['tremendos'][0] + 1.0), (T['talk'] - 0.35, SH['tremendos'][1])),
                  ['talk-button', 'reply-static', 'desk-slap-1', 'desk-slap-2']),
    'split': ('Pantalla dividida 1857 / 1965: el cascabel del caballo suena, se suelta y viaja hasta la cápsula en órbita',
              'Trineo y caballo (arriba), cápsula (abajo), cascabel', 'Cascabel en la collera',
              'Cascabel junto a la cápsula', (T['fly'] - 0.3, T['fly']), T['fly'], (T['fly'], T['arrive'] + 0.3),
              T['arrive'] + 0.5, iv((SH['split'][0], SH['split'][1])),
              ['split-hooves', 'split-bells', 'bell-fly', 'bell-arrive']),
    'question': ('Pregunta al espectador: aparece un signo de pregunta con una armónica y una guitarra; el presentador ofrece la palma',
                 'Presentador, signo ?, armónica, guitarra', 'Escenario estrellado', 'Palma abierta al espectador',
                 (T['qmark'] - 0.1, T['qmark']), T['qmark'], (T['qmark'], A['llevarias'] + 0.1), A['llevarias'] + 0.2,
                 iv((SH['question'][0], END)), ['question-pop', 'question-icons']),
    'ending': ('Reflexión final tipeada después de la última frase', 'Texto pixel, presentador, cascabel',
               'Pregunta hecha', 'Reflexión completa pulsando; presentador baja la mano, mira al cascabel y vuelve',
               (END, END + 0.05), END + 0.05, (END + 0.05, END + 2.4), END + 4.3,
               iv((END + 0.05, END + 2.5), (END + 2.0, END + 4.3)), []),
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
    full = (0, 14, 179, 218)
    regions = {'hook': (0, 14, 179, 218), 'rise': (20, 14, 179, 218), 'sleigh': (0, 20, 179, 218),
               'holiday': (0, 14, 179, 218), 'orbit': (0, 20, 179, 218), 'crew': (8, 22, 171, 218),
               'radio': (8, 22, 171, 218), 'control': (10, 30, 179, 218), 'santa': (8, 22, 171, 218),
               'play': (8, 22, 171, 218), 'first': (8, 14, 171, 218), 'tremendos': (10, 30, 179, 218),
               'split': full, 'question': (20, 14, 171, 218), 'ending': (20, 14, 171, 218)}
    run = R.RUN
    files = ['director/render_b7.py', 'director/mix_b7.py', 'director/plan_b7.py', 'director/sfx_propios.py',
             'director/lib/b7_pixel_primitives.py', 'director/lib/b7_pure_pixel_kit.py',
             'director/lib/b7_reflective_ending.py', 'audio/narration.wav', 'audio/words.json',
             'qa/caption-bounds-logical.json']
    files += sorted({apath(e['sfx']) for e in R.EVENTS})
    assets = [{'id': aid(f), 'path': f, 'role': 'renderer/source' if f.endswith('.py') else 'production input'} for f in files]
    audio = [{'id': 'narrator', 'kind': 'speech', 'provenance': 'Gemini TTS (gemini-3.1-flash-tts-preview), voz aprobada Achird, generada con tools/voz.py para este video', 'asset_id': 'asset-narration'},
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
            'recomposition_evidence': 'director/render_b7.py: escenas compuestas de forma nativa en 180x320 (escenario de teatro con cartel colgante y cuerda; trineo y caballo sobre la nieve con carteles arriba; cabina en corte vertical con ventanilla arriba y actores sobre el piso; control de misión con pantalla arriba y consola; pantalla dividida 1857 arriba / 1965 abajo); actores en capa 2x como la referencia vertical V3',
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
