# Subidor a borradores (cada hora, de 8 a 23, America/Buenos_Aires)

Lo ejecuta una tarea programada en una sesión nueva con este repositorio. Hace SOLO esto:

1. Leer del portal (slug en `config/portal.json`) los `videos` con `estado == "aprobado"`. Si no hay ninguno, terminar sin hacer nada más.
2. Por cada uno (máximo 2 por vuelta; TikTok permite 5 pendientes cada 24 h):
   1. Buscar `bandeja/<id>.mp4` en el repositorio. Si no está, poner `estado: "error"` y `estado_detalle: "No encuentro el archivo para subir"`.
   2. Llave de TikTok (rota en cada uso; la de la variable de entorno ya no sirve):
      - Leer el documento `secretos/tiktok` del portal (casillero que solo puede leer la cuenta dueña). Escribir su campo `refresh_token` en `/root/.tiktok/token.env` como `TIKTOK_REFRESH_TOKEN=<valor>` (modo 600, FUERA del repo). No mostrarlo en el chat ni en commits.
      - Subir: `set -a; . /root/.tiktok/token.env; set +a; TIKTOK_TOKEN_FILE=/root/.tiktok/token.env node tools/tiktok.mjs subir bandeja/<id>.mp4` (NODE_USE_ENV_PROXY=1 lo pone .claude/settings.json; client key y secret siguen en variables de entorno).
      - Después de cada subida (salga bien o mal), volver a leer `/root/.tiktok/token.env` y guardar ese valor en `secretos/tiktok` (`refresh_token`, `actualizado`). Si no se guarda, la próxima vuelta falla y hay que reconectar TikTok.
   3. Si sale bien (`SEND_TO_USER_INBOX`): db_write `update` con `estado: "subido"`, `subido_en` y `publish_id`. Borrar `bandeja/<id>.mp4`.
   4. Si falla: `estado: "error"`, con `estado_detalle` explicado simple (por ejemplo, "TikTok pide volver a autorizar la cuenta").
3. Borrar de `bandeja/` los archivos de videos `descartado`.
4. Commit y push de `bandeja/` si cambió.

Este agente NUNCA usa Direct Post ni publica. Solo usa `/v2/post/publish/inbox/video/init/` (borradores).
