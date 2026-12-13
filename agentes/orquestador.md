# Orquestador nocturno (3:00, America/Buenos_Aires)

Lo ejecuta una tarea programada que abre una sesión nueva de Claude Code en la nube con este repositorio. Sigue estos pasos en orden. Cada agente es un subagente separado (herramienta Agent) que recibe SOLO su archivo de instrucciones y las rutas de entrada; el revisor nunca es el mismo agente que dibujó.

## Reglas que no se rompen
- Nada se publica. Lo máximo que hace la fábrica es dejar el video en el portal en estado `pendiente`. La subida a borradores la decide el usuario.
- Solo servicios gratuitos. Las únicas llamadas con cupo son la voz (ElevenLabs gratis o Gemini gratis). Nada de imágenes generadas.
- Claves solo en variables de entorno o secretos de red. Nunca en archivos ni en la salida.
- La skill `vendor/skill` no se modifica. La skill manda.
- Si algo falla, ese video queda en `error` en el portal con el motivo, y el otro video sigue.

## Pasos
1. Preparar: `bash tools/setup.sh` (instala el motor de la skill fijado y las dependencias). Fecha `F` = hoy en Buenos Aires.
2. Estilos de la noche: `python3 tools/rotacion.py` → imprime los 2 estilos (de `config/estilos-habilitados.json`, solo `habilitado`, sin repetir un estilo más de 2 noches seguidas; historial en `runs/historial-estilos.json`).
3. Contexto: leer del portal (slug en `config/portal.json`) con db_query/db_list:
   - `comentarios` con `leido: false`;
   - los últimos 30 `videos` (tema y estado).
   Escribir `runs/F/contexto.json` con estilos de la noche, temas recientes (no repetir) y comentarios. Marcar los comentarios como `leido: true` después de escribir el contexto (db_write con ifVersion).
4. Tendencias (`agentes/tendencias.md`) → `runs/F/ideas.json` con al menos 4 ideas.
5. Por cada uno de los 2 estilos (carpeta `runs/F/v1-<estilo>` y `runs/F/v2-<estilo>`), con ideas distintas:
   1. Guionista (`agentes/guionista.md`) → `guion.json`, `narracion.txt`.
   2. Director (`agentes/director.md`) → voz, escenas.
   3. Render (`agentes/render.md`) → `output/final.mp4`.
   4. Revisor independiente (`agentes/revisor.md`) → `qa/revisor.json`. Con NO: volver al director con los bloqueantes (máx. 2 vueltas).
6. Entregar al portal, por cada video:
   - Subir el MP4 con upload_asset (slug del portal) → `video_asset` = opaque_id.
   - Copiar el MP4 a `bandeja/<id>.mp4` (el subidor lo necesita; se borra cuando ya está en TikTok o se descarta).
   - db_write `set` en `videos/<id>` con id = `F-<estilo>`, estado `pendiente` (o `error` con `estado_detalle`), y todos los campos de `config/portal.json`.
   - Créditos: la voz y cualquier efecto CC BY.
7. Registrar: agregar la noche a `runs/historial-estilos.json` y `runs/historial-voces.json`, `runs/F/resumen.json` (qué salió, cuánto tardó, errores). Commit y push a main.
8. Avisar: notificación push corta con "2 videos listos en el portal" o el error.

## Tiempo
B3 valida en ~40 min. Si a las 7:30 un video no terminó, se corta, se marca `error` con el motivo y se entrega lo que haya.
