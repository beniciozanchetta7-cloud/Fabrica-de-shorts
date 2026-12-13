# Conectar TikTok (subir a borradores)

La fábrica NUNCA publica. Solo deja el video en tu bandeja de TikTok («borradores» / notificación de la bandeja de entrada). Vos lo abrís, le ponés música, pegás el texto del portal y publicás.

## 1. Crear la app (una vez, gratis)
1. Entrá a https://developers.tiktok.com con tu cuenta de TikTok y tocá **Manage apps → Connect an app**.
2. Nombre: el que quieras (por ejemplo «Fabrica de shorts»). Categoría: Entertainment.
3. En **Products** agregá **Login Kit** y **Content Posting API**. NO actives «Direct Post».
4. En **Scopes** dejá `user.info.basic` y `video.upload`.
5. En Login Kit → **Redirect URI** (Web) poné exactamente: `https://example.com/tiktok`
6. Usá el modo **Sandbox** (arriba a la derecha). Dentro de Sandbox → **Target users** agregá tu propia cuenta de TikTok. Así funciona ya, sin esperar la revisión de TikTok.

## 2. Guardar las claves (vos, nunca en el chat)
En claude.ai → la sesión → menú del entorno (barra de título) → **Edit** → **Environment variables**, agregá:
- `TIKTOK_CLIENT_KEY` = el Client key de la app (Sandbox)
- `TIKTOK_CLIENT_SECRET` = el Client secret de la app (Sandbox)

## 3. Autorizar tu cuenta (una vez cada 180 días)
1. Claude te pasa un enlace de autorización (no es secreto). Lo abrís, aceptás.
2. TikTok te manda a `https://example.com/tiktok?code=...`. Esa página no hace nada: copiás la dirección completa y la pegás en el portal, en «Conectar TikTok».
3. Una sesión nueva canjea el código y te devuelve un archivo con `TIKTOK_REFRESH_TOKEN=...`. Lo copiás a las variables del entorno igual que en el paso 2, y borrás el archivo.

## Límites de TikTok
- Ícono de la app: docs/tiktok/icono-app.png. En Sandbox, Términos y Privacidad apuntan a example.com.
- Hasta 5 subidas pendientes cada 24 h (la fábrica hace 2 por noche).
- El modo borradores no acepta texto ni hashtags: los copiás del portal con el botón «Copiar».
