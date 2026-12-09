# Decisiones del usuario

## 2026-12-09
- OK: usar la skill completa del repositorio público como motor. Está en vendor/skill, fijada a kaomei/stickman-video-director@f7604b4. La skill instalada no se toca.
- OK: repositorio privado de GitHub para el proyecto. Pendiente: el usuario tiene que crearlo y conectarlo.
- SOLO SERVICIOS GRATUITOS. Nada de planes pagos.
  - Voz: ElevenLabs gratis primero. Si se acaban los créditos, usar el TTS de la skill: scripts/gemini-media.mjs speech, con un modelo Flash TTS de Gemini en el nivel gratuito y una clave gratuita de AI Studio.
  - Imágenes: solo motores gratis y sin perder calidad. La API de Gemini no tiene imágenes gratis. Las opciones gratis (Cloudflare FLUX, Hugging Face) no fijan el estilo con imágenes de referencia y perderían calidad. Por eso los estilos con imágenes (B1, B2, B4, B5, B6, B8) quedan DESHABILITADOS por ahora.
  - La fábrica usa los estilos de código puro: B3, B7 y B9.
