# Decisiones del usuario

## 2026-12-09
- OK: usar la skill completa del repositorio público como motor. Está en vendor/skill, fijada a kaomei/stickman-video-director@f7604b4. La skill instalada no se toca.
- OK: repositorio privado de GitHub para el proyecto. Pendiente: el usuario tiene que crearlo y conectarlo.
- SOLO SERVICIOS GRATUITOS. Nada de planes pagos.
  - Voz: ElevenLabs gratis primero. Si se acaban los créditos, usar el TTS de la skill: scripts/gemini-media.mjs speech, con un modelo Flash TTS de Gemini en el nivel gratuito y una clave gratuita de AI Studio.
  - Imágenes: solo motores gratis y sin perder calidad. La API de Gemini no tiene imágenes gratis. Las opciones gratis (Cloudflare FLUX, Hugging Face) no fijan el estilo con imágenes de referencia y perderían calidad. Por eso los estilos con imágenes (B1, B2, B4, B5, B6, B8) quedan DESHABILITADOS por ahora.
  - La fábrica usa los estilos de código puro: B3, B7 y B9.

## Voz: pruebas reales (2026-12-09)
- Gemini: la clave está guardada como secreto de red (header x-goog-api-key) y el proxy la inyecta.
  - Comando que funciona: `NODE_USE_ENV_PROXY=1 GEMINI_API_KEY=proxy-injected node vendor/skill/scripts/gemini-media.mjs speech --model gemini-3.1-flash-tts-preview --voice <Voz> ...`
  - gemini-3.8-flash-tts responde, pero devuelve WAV y el adaptador de la skill espera PCM. Si hace falta, se escribe un adaptador propio en el proyecto.
  - Node necesita NODE_USE_ENV_PROXY=1 para pasar por el proxy.
- ElevenLabs gratis: NO permite voces de la biblioteca por API (paid_plan_required). Solo voces predeterminadas, todas con acento de origen inglés: Eric, Sarah, George y Matilda probadas en español con eleven_multilingual_v2.
