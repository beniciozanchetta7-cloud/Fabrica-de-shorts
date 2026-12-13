# Subidor a borradores (cada hora, de 8 a 23, America/Buenos_Aires)

Lo ejecuta una tarea programada en una sesión nueva con este repositorio. Hace SOLO esto:

1. Leer del portal (slug en `config/portal.json`) los `videos` con `estado == "aprobado"`. Si no hay ninguno, terminar sin hacer nada más.
2. Por cada uno (máximo 2 por vuelta; TikTok permite 5 pendientes cada 24 h):
   1. Buscar `bandeja/<id>.mp4` en el repositorio. Si no está, poner `estado: "error"` y `estado_detalle: "No encuentro el archivo para subir"`.
   2. `node tools/tiktok.mjs subir bandeja/<id>.mp4` (está autorizado en .claude/settings.json, que también pone NODE_USE_ENV_PROXY=1). Las claves (TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET y TIKTOK_REFRESH_TOKEN) están en las variables de entorno. Nunca se imprimen.
   3. Si sale bien (`SEND_TO_USER_INBOX`): db_write `update` con `estado: "subido"`, `subido_en` y `publish_id`. Borrar `bandeja/<id>.mp4`.
   4. Si falla: `estado: "error"`, con `estado_detalle` explicado simple (por ejemplo, "TikTok pide volver a autorizar la cuenta").
3. Borrar de `bandeja/` los archivos de videos `descartado`.
4. Commit y push de `bandeja/` si cambió.

Este agente NUNCA usa Direct Post ni publica. Solo usa `/v2/post/publish/inbox/video/init/` (borradores).
