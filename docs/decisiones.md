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

## 2026-12-11
- IMÁGENES GRATIS: SÍ con Cloudflare Workers AI (FLUX.2 klein 9B). Corrige lo anotado el 2026-12-09: este modelo SÍ acepta imágenes de referencia (hasta 4, achicadas a <512 px).
  - Cuota gratis: 10.000 neuronas por día; en la cuenta gratis no hay cobro, solo se corta hasta el día siguiente.
  - Tope propio: 60 pedidos por día (tools/cloudflare-imagen.mjs, conteo en runs/cloudflare-uso.json).
  - Cuenta: Account ID en el adaptador. El token es un secreto de red de api.cloudflare.com y nunca va en archivos.
- B1: al usuario le gustó el estilo de la muestra (runs/2026-12-11-muestra-B1). "Esta bueno el estilo de video, agregalo a la fábrica".
  - La aprobación formal (`approve`) se registra cuando el revisor independiente termine, como exige la skill.
- FÁBRICA: 3 videos por noche.
  - 2 con estilos de código (B3, B7, B9), rotando para que ninguno salga más de 2 noches seguidas: B3+B7, B9+B3, B7+B9...
  - 1 con un estilo de imágenes (por ahora B1; B2, B4, B5, B6 y B8 a medida que se aprueben sus muestras).
  - El de imágenes va último y por separado: si falla, los otros dos llegan igual al portal.
  - Voz: ElevenLabs gratis se agota en pocos videos al mes; después pasa solo a las voces Gemini aprobadas.
- B3: la estática de la tele cambia cada 0,2 s con fundidos que nunca llegan a cero, para que el control de pintura de la skill tarde minutos y no horas.
- CUPO REAL DE CLOUDFLARE (medido): klein-9b ≈ 470 neuronas por imagen → unas 20 imágenes por día, no 80. El cupo se agotó el 2026-12-11 con la muestra B1.
  - Para la noche: un video de imágenes con 10-15 imágenes entra justo, sin margen para muchas repeticiones.
  - El adaptador ahora frena por neuronas estimadas (9.400 de 10.000).
  - Si hace falta más, probar klein-4b (≈130) para objetos y dejar 9B para el personaje.

## 2026-12-11 (más tarde)
- El usuario SACA de la fábrica los estilos que requieren imágenes generadas: "elimina de la fabrica los estilos que requieren imagenes generadas. Deja solo los estilos con codigo".
  - B1, B2, B4, B5, B6 y B8 quedan deshabilitados. El adaptador de Cloudflare queda en tools/ pero no se usa.
  - La muestra B1 (runs/2026-12-11-muestra-B1) queda archivada sin aprobar.
- FÁBRICA: 2 videos por noche, solo B3, B7 y B9, rotando sin repetir un estilo más de 2 noches seguidas (B3+B7, B9+B3, B7+B9, ...).
- B7 y B9: el usuario DELEGA la aprobación de la muestra: "no me pidas aprobacion de b7 y b9, agregalos directamente a la fabrica sin mi validacion, confio en los agentes que los revisan".
  - Igual se hace la muestra y la revisión independiente que exige la skill.
  - Con revisión aprobada, el `approve` se registra citando esta delegación como aprobación del usuario. Con fallas, se corrigen antes de habilitar.
  - La publicación de cada video sigue requiriendo que el usuario toque "Publicar" en el portal.

## 2026-12-13
- SIN MÚSICA en todos los videos de la fábrica: "no le agregues musica, despues la pongo yo por separado". El video lleva solo voz y efectos; la música la agrega el usuario en TikTok.
  - B7: `mix_b7.py` ya no mete música salvo `CON_MUSICA=1`. Maestro nuevo: `runs/2026-12-11-muestra-B7/output/b7-v4-sin-musica.mp4`.
  - B9: queda sin música (la revisión v2 dio SÍ en imagen).
- PORTAL: el botón ya no es "Publicar" sino "SUBIR A BORRADORES". Nada se publica solo.
  - TikTok Content Posting API, modo Upload (no Direct Post): `POST /v2/post/publish/inbox/video/init/`, permiso `video.upload`, `source: FILE_UPLOAD`.
  - El video llega a la bandeja de TikTok del usuario. Ahí él agrega la música, pega el texto y publica.
  - Límite de TikTok: hasta 5 subidas pendientes en 24 h (alcanza para 2 por noche).
  - El modo Upload no recibe texto ni hashtags: el portal los muestra con un botón Copiar.
- Objetivo del usuario: terminar todo hoy.
- Tareas programadas creadas (2026-12-13):
  - Producción nocturna, 3:00 Buenos Aires: trig_01JKDkqrg5n3a3RPWPYCw4HJ (https://claude.ai/code/routines/trig_01JKDkqrg5n3a3RPWPYCw4HJ).
  - Subidor a borradores, cada hora de 8:07 a 23:07: trig_01K96d51NG3WH1pHQug728f1 (https://claude.ai/code/routines/trig_01K96d51NG3WH1pHQug728f1).
  - Desde acá no se pueden agregar conectores. El usuario tiene que habilitar el de artifacts en cada tarea para que lean y escriban el portal.
- Portal: https://claude.ai/artifact/Cga4pmSCWHJKrCEekWmzEu (slug en config/portal.json).
- 2026-12-13: el usuario autoriza la subida automática: "yo quiero que cuando toque subir a borradores se suba".
  - `.claude/settings.json` permite SOLO `node tools/tiktok.mjs subir|estado`, que sube a borradores y no publica.
  - El subidor horario solo sube los videos que el usuario marcó en el portal.
- TikTok conectado en Sandbox a la cuenta xmasIA. El refresh token dura 180 días (vence alrededor del 2027-06-11). Hay que volver a autorizar antes de esa fecha.
- 2026-12-13: B3 también queda delegado: "termina la validacion de b3 sin mi permiso, confio en que va a salir bien".
  - Con la validación oficial, el preview y el revisor independiente en SÍ, se habilita sin preguntar.

## 2026-12-15 — Tareas en la sesión Motor y llave de TikTok rotativa
- Las tareas programadas nuevas corren dentro de la sesión fija "Motor de la fábrica de shorts" (session_013gaM7bappdgMWCGxQETU4h), que tiene el repo con permiso de push. El usuario autorizó ahí commit/push y subidas a borradores.
  - Producción nocturna: trig_01SuVg57kE3rKrrSetGN1VvX (3:00). Subidor: trig_01KRPCXqHARmhHqnm2LiuXrY (minuto 7, de 8 a 23). Se borraron trig_01JKDkqrg5n3a3RPWPYCw4HJ y trig_01K96d51NG3WH1pHQug728f1.
- TikTok rota el refresh token en cada uso y el viejo deja de servir. Con autorización del usuario, el token vigente vive en el casillero `secretos/tiktok` del portal (regla de lectura y escritura solo para la cuenta dueña, comprobada con asLevel view/admin). tiktok.mjs guarda el token nuevo en TIKTOK_TOKEN_FILE (fuera del repo) y el subidor lo vuelve a guardar en el casillero.
- 2026-12-15: reconexión de TikTok y subida a borradores de 2026-12-13-B7 y 2026-12-13-B9.
- 2026-12-15: B3 habilitado sin aprobación del usuario ("agrega b3 de igual manera, salteate mi aprovacion"). Validación oficial y preview OK. La plantilla B3 ya no pone música (solo con CON_MUSICA=1); la omisión se registra como user_waived con docs/evidencia/usuario-sin-musica.md.
