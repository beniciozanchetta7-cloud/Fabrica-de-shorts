# Fase 0 · Diagnóstico (2026-12-09)

## Entorno (contenedor en la nube)
- Node 22.23 / FFmpeg 6.1 / Python 3.13: OK.
- npm y PyPI: accesibles. canvas + sharp instalados en vendor/skill (copia del proyecto). NumPy, Pillow, OpenCV: instalados en esta sesión (no persisten: hace falta setup script).
- ElevenLabs: conectado (credencial inyectada por el proxy). Plan FREE: 10.000 caracteres/mes, 2.335 usados.
- Bloqueados: api.apimart.ai, open.tiktokapis.com, ads.tiktok.com.

## Hallazgo crítico: la skill instalada es una copia recortada
- Faltan TODOS los videos de referencia, la biblioteca de audio (774 SFX, 31 músicas) y parte de los assets de B5, B6 y B8.
- `autopilot.mjs workflow --style Bx --ratio 9:16` falla en los 6 estilos (primero por referencias combinadas, que reconstruí con tools/split-references.mjs; después por los MP4 de referencia ausentes).
- La skill exige ver las referencias reales y usar la biblioteca de audio. Solución propuesta: usar el repo público completo kaomei/stickman-video-director (commit f7604b4) como motor dentro de vendor/, sin tocar la skill instalada. Pendiente de OK del usuario.

## Candidatas de voz (ElevenLabs, es)
- dlGxemPxFMTY7iXagmOj  Fernando Martínez (es-AR, hombre, narrativa)
- l1zE9xgNpUTaQCZzpNJa  Alberto Rodríguez (es-AR, hombre, seria)
- 2rigMbVWLdqtBSCahJFX  Tatiana Martin (es-AR, mujer, calma)
- qBvury71WUJfVeT1STkG  Samanta (es-AR, mujer, cálida)
