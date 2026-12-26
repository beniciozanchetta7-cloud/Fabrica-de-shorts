#!/usr/bin/env python3
"""Escribe director/director.json a partir de project.json y audio/voz.json."""
import json, hashlib, sys
from pathlib import Path
RUN = Path(__file__).resolve().parent.parent
p = json.load(open(RUN / 'project.json')); v = json.load(open(RUN / 'audio/voz.json'))
pre = json.load(open(sys.argv[1])) if len(sys.argv) > 1 else []
ACC = [
 'Desde el cuadro 0: edificio con mástil y la bola iluminada; la bola baja, aparecen AÑO NUEVO y NUEVA YORK y un recuadro con un barco que se mece.',
 'Rótulo 1905; el dueño con galera señala su edificio nuevo, aparece su DIARIO en la mano; estallan tres fuegos sobre la azotea, se apagan uno a uno mientras el rótulo pasa a 1907 (duraron unos años) y él se rasca la cabeza con signo de duda.',
 'Taller: se arranca la hoja 31 DIC 1907 del calendario y queda 1 ENE 1908; el herrero arma la bola a martillazos (aro, varillas verticales, horizontales, tablas) con el martillo tocando el aro; rótulos HIERRO y MADERA.',
 'Diagrama: la persona señala la bola; la regla crece y marca 1,5 M; la aguja de la balanza sube y aparece +300 KG; las lamparitas se encienden de a una y aparece 100.',
 'De noche: el reloj llega a las doce y la bola iluminada baja por el mástil hasta la azotea.',
 'La bola de Año Nuevo y un gran signo de pregunta (¿y la idea?); entra un barco de vela al puerto (habría venido de los puertos) y aparece PUERTO.',
 'Aparece 1818 y un plano de la IDEA (bola que cae por un poste): en 1818 solo se inventó la señal; el año pasa a 1833, la torre real de GREENWICH reemplaza al plano y su bola sube y cae dos veces (todos los días); aparece un reloj que llega a la hora en punto.',
 'En la cubierta el marinero mira la torre (bola ya abajo), levanta su reloj de bolsillo; primer plano del reloj cuya aguja queda en hora; rótulo EN HORA.',
 'Pantalla dividida 1907 / 1818: cuenta 3, 2, 1 en un círculo, las dos bolas bajan a la par y aparece un signo igual (la voz lo dice como posible: «tendría su origen»).',
 'Rótulo ¿SABÍAS? («¿Lo sabías?»); la pantallita con la bola y el barco se apaga como una TV vieja hasta un punto y queda un signo de pregunta que parpadea.']
BEATS = ['b1', 'b2+b3', 'b4', 'b5', 'b6', 'b7', 'b8', 'b9', 'b10', 'b11']
d = {
 'video': 'v1-B3', 'fecha': '2026-12-26', 'estilo': 'B3', 'estado': 'listo_para_render',
 'titulo': 'La bola de Año Nuevo se habría inspirado en un truco para barcos',
 'por_que_estilo': 'Asignado por el orquestador (contexto.json: v1 → B3, idea-2). Encaja: es una historia con giro que se arma en paneles de TV retro con objetos claros (edificio con mástil y bola, fuegos, taller, balanza, torre del puerto, barco, reloj de bolsillo) en blanco y grises sobre la pantalla oscura; la pantalla dividida une las dos bolas y el cierre apaga la tele.',
 'formato': {'ratio': '9:16', 'salida': [1080, 1920], 'plano_diseno': [1280, 2275.56], 'fps_proyecto': 30, 'fps_entrega': 24,
             'duracion_s': p['shots'][-1]['end'], 'fin_voz_s': round(v['duracion_s'] + 0.3, 3), 'lead': 0.3, 'tail': 1.2,
             'gramatica_visual': 'sin cambios respecto de plantillas/B3-build_project.py y del B3 aprobado runs/2026-12-24/v1-B3: misma paleta, tipografía, zona segura (x 77-1126, y 182-1680; regiones x 90-1120, y 190-1670), subtítulos de una línea (máx. 24 caracteres), acabado TV intensidad 0.45, safe_area, tidy/snap_alpha, mismo ambiente sintetizado'},
 'duracion_control': 'Tope pedido < 58 s. Ronda 1 (tras el NO del revisor): voz regrabada con Eric, 50,155 s + 0,3 + 1,2 = 51,65 s. Se mantiene «¿Y la idea?». La ronda 0 quedó en ronda0/.',
 'escenas': [{'toma': i + 1, 'beat': BEATS[i], 'inicio': s['start'], 'fin': s['end'], 'accion': ACC[i],
              'eventos_b3': [e['id'] for e in s['b3_semantics']['events']], 'conectores': []} for i, s in enumerate(p['shots'])],
 'lecciones_aplicadas': [
  'Arranque: el edificio, el mástil y la bola iluminada se ven desde el cuadro 0 y la bola empieza a bajar con "baja" (0,86 s).',
  'Rótulos más grandes que en el B3 del 24/12: 80-120 unidades (AÑO NUEVO 112, 1905 120, 1818 140, ¿SABÍAS? 100, DIARIO 60 dentro del diario).',
  'Gestos: el único gesto de mano en la cabeza es "rascarse la cabeza" (duda) cuando se apagan los fuegos, con signo de pregunta; no hay manos en la boca ni brazos en alto que parezcan festejo.',
  'Contactos: el martillo toca el aro en cada golpe; el diario y el reloj de bolsillo están en la mano; las bolas van por su mástil/poste.'],
 'prechequeos': [
  'tools/huecos-b3.mjs: sin huecos > 2,3 s',
  'tools/conectores.mjs: sin conectores en este video',
  'loadProject de la skill OK (audio, subtítulos, ambiente)',
  'checkBStylePortraitPaint de la skill sobre project.json (con acabado TV), por tandas de tomas en paralelo con nice -n 10 (diagnóstico, NO reemplaza validate): ver prechequeo_detalle'],
 'prechequeo_detalle': pre,
 'musica': {'verdict': 'user_waived', 'user_override': {'kind': 'explicit_user_instruction', 'instruction': 'no le agregues musica, despues la pongo yo por separado',
            'evidence': {'file': 'docs/evidencia/usuario-sin-musica.md', 'sha256': hashlib.sha256(open(RUN.parent.parent.parent / 'docs/evidencia/usuario-sin-musica.md', 'rb').read()).hexdigest()}}},
 'creditos': {'voz': f"{v['voz']} ({v['proveedor']}, {v['modelo']}, voice_id {v['id']}) — cupo gratis, generada con tools/voz.py",
              'efectos': 'Kenney Interface Sounds (CC0), Kenney Impact Sounds (campana, CC0), Kenney RPG Audio (hoja, CC0) y artisticdude Swishes (CC0), exportados con audio-library.mjs de la skill; ver sfx/biblioteca/CREDITS.md',
              'ambiente': 'tono sintetizado por el proyecto (director/sintetizar_ambiente.py), sin licencia de terceros',
              'imagenes': 'ninguna generada: todo dibujado con formas del motor B3'},
 'notas': [
  'Sin nombre ni logo de diario (marca): el cartel del diario dice solo DIARIO.',
  'La estática de TV del beat b7 no se usó como transición (no cuenta como acción en B3): el cambio lo hacen el signo de pregunta y el barco que entra al puerto.',
  'b2 y b3 comparten toma (los fuegos que estallan son los mismos que se apagan) para quedar en 10 tomas.',
  'No se dice por qué terminaron los fuegos ni la hora exacta de la señal del puerto (la fuente no lo dice): el reloj solo muestra la hora en punto.', 'Ronda 1: corregidos los dos bloqueantes del revisor (1818 = invención de la señal, 1833 = Greenwich; inspiración dicha como posible) y el menor de los fuegos.',
  'Los rótulos de texto llevan subrayado o marco dibujado porque el planificador B3 no cuenta el texto como movimiento principal.'],
 'proyecto_sha256': hashlib.sha256(open(RUN / 'project.json', 'rb').read()).hexdigest(),
}
json.dump(d, open(RUN / 'director/director.json', 'w'), ensure_ascii=False, indent=1)
print('ok', d['proyecto_sha256'])
