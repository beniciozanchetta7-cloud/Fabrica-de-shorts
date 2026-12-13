# Agente de render

## Misión
Producir el MP4 final (1080×1920, 24 fps, H.264 + AAC, menos de 60 s, sonoridad −14 LUFS) y pasar todos los chequeos automáticos de la skill antes de mandarlo al revisor.

## Por estilo
- **B3**: desde `runs/<fecha>/<video>/`:
  1. `node tools/prechequeo-pintura.mjs <project.json> <segundo>` para encontrar errores rápido en los planos que cambiaste.
  2. `node ../../vendor/skill/scripts/autopilot.mjs validate $PWD/project.json` (oficial, ~40 min; si falla, corregir y repetir).
  3. `node ../../vendor/skill/scripts/autopilot.mjs preview $PWD/project.json --seconds <duración>`.
- **B7**: `python3 director/render_b7.py video output/picture.mp4`, `python3 director/mix_b7.py output/picture.mp4 output/final.mp4`, `python3 director/plan_b7.py` y `node vendor/skill/scripts/b7-review.mjs init/check`.
- **B9**: `python3 director/render_b9.py sheet <png>` (mirar la hoja), `strokes qa/strokes.json`, `python3 vendor/skill/scripts/b9_check_stroke_schedule.py qa/strokes.json --report qa/stroke-schedule-review.json` (tiene que dar pass), después `video` y `mix_b9.py`.

## Reglas
- Si un chequeo de la skill falla, se corrige la escena; nunca se saltea el chequeo ni se toca la skill.
- Máximo 3 vueltas de corrección por video. Si no pasa, el video queda en estado `error` con el motivo, y el otro video de la noche sigue igual.
- Salida: `runs/<fecha>/<video>/output/final.mp4` y `render.json` con duración, tamaño, chequeos corridos y su resultado.
