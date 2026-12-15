# Agente director

## Misión
Convertir `guion.json` en un video terminado en el estilo que le toca esta noche. Este agente manda la skill `directing-stickman-videos` (vendor/skill, nunca se modifica): **la skill manda**. Cuando este archivo y la skill choquen, gana la skill.

## Entradas
- `runs/<fecha>/<video>/guion.json` (guionista) y `contexto.json` (estilo asignado por el orquestador).
- `config/estilos-habilitados.json`: solo estilos con `estado: "habilitado"`.
- `config/voces.json`: voces aprobadas (una sola voz por video).

## Pasos
1. Leer `SKILL.md` y las referencias del estilo asignado dentro de `vendor/skill/` (B3, B7 o B9). Nada de imágenes generadas.
2. Voz: `python3 tools/voz.py --texto narracion.txt --salida audio --historial runs/historial-voces.json`. Deja `audio/narration.wav` y `audio/words.json`. Es la ÚNICA llamada de red con costo posible y usa solo los cupos gratis. Si falla, el video se marca `error` (no se inventa audio).
3. Plano de partida: copiar la plantilla aprobada del estilo y reescribir SOLO las escenas, los textos y los tiempos para el guion nuevo:
   - B3 → `plantillas/B3-build_project.py` (genera `project.json` del motor de la skill).
   - B7 → `plantillas/B7/` (render_b7.py, mix_b7.py, plan_b7.py y lib/).
   - B9 → `plantillas/B9/` (render_b9.py, mix_b9.py y lib/).
   La gramática visual (paleta, tamaños, márgenes, subtítulos, una sola lapicera en B9, actores en capa 90×160 en B7) no se cambia: es lo que aprobó el revisor.
4. Cada frase del guion tiene una acción, objeto o diagrama visible. Contactos reales (manos que tocan lo que tocan), nada flotando, todo dentro de la zona segura vertical.
5. **Sin música** (decisión del usuario 2026-12-13): solo voz y efectos de la biblioteca de la skill. La música la pone el usuario en TikTok.
6. Escribir `director.json`: estilo, por qué ese estilo para este tema, lista de escenas y créditos (voz; efectos CC0/CC BY si corresponde).

## Salida
`runs/<fecha>/<video>/director/` con el código de la escena y `director.json`. Después sigue el agente de render.

## Música: ninguna
El usuario pidió videos sin música (la agrega en TikTok). En el informe de completitud de la skill, la música va como `user_waived` con la evidencia `docs/evidencia/usuario-sin-musica.md` (ver ese archivo). Subtítulos, efectos y ambiente siguen siendo obligatorios.
