#!/usr/bin/env node
// Subida de videos a los BORRADORES (bandeja) de TikTok con la Content Posting API, modo Upload.
// Nunca publica: el video llega a la bandeja del usuario y él lo termina en la app (música, texto, Publicar).
//
// Claves: SOLO por variables de entorno, cargadas por el usuario en la configuración del entorno.
//   TIKTOK_CLIENT_KEY       (no es secreta, pero va junto)
//   TIKTOK_CLIENT_SECRET    (secreta)
//   TIKTOK_REFRESH_TOKEN    (secreta; dura 365 días)
// Este script nunca imprime ni guarda en archivos ninguna de ellas, ni el access token.
//
// Uso:
//   node tools/tiktok.mjs auth-url <redirect_uri>          → URL para autorizar la cuenta (no es secreta)
//   node tools/tiktok.mjs canjear <code> <redirect_uri> <archivo_salida_fuera_del_repo>
//        → canjea el código y escribe el refresh token SOLO en ese archivo (para que el usuario lo copie al entorno)
//   node tools/tiktok.mjs probar                            → refresca el token y lee el nombre de la cuenta
//   node tools/tiktok.mjs subir <video.mp4>                 → sube a borradores; imprime publish_id y estado
//   node tools/tiktok.mjs estado <publish_id>
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

const API = 'https://open.tiktokapis.com';
// En la nube, correr con NODE_USE_ENV_PROXY=1 para que fetch use el proxy.
const env = (k) => {
  const v = process.env[k];
  if (!v) throw new Error(`Falta la variable de entorno ${k}. La carga el usuario en la configuración del entorno.`);
  return v;
};

async function json(res) {
  const txt = await res.text();
  let body;
  try { body = JSON.parse(txt); } catch { body = { raw: txt.slice(0, 500) }; }
  if (!res.ok || (body.error && body.error.code && body.error.code !== 'ok')) {
    const e = body.error || {};
    throw new Error(`TikTok ${res.status}: ${e.code || ''} ${e.message || body.error_description || body.raw || ''}`.trim());
  }
  return body;
}

async function token(params) {
  const res = await fetch(`${API}/v2/oauth/token/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded', 'Cache-Control': 'no-cache' },
    body: new URLSearchParams(params),
  });
  const body = await json(res);
  if (!body.access_token) throw new Error(`TikTok no devolvió token: ${body.error || ''} ${body.error_description || ''}`);
  return body;
}

async function accessToken() {
  const t = await token({
    client_key: env('TIKTOK_CLIENT_KEY'),
    client_secret: env('TIKTOK_CLIENT_SECRET'),
    grant_type: 'refresh_token',
    refresh_token: env('TIKTOK_REFRESH_TOKEN'),
  });
  if (t.refresh_token && t.refresh_token !== process.env.TIKTOK_REFRESH_TOKEN) {
    // TikTok rota el refresh token: el viejo dejó de servir (invalid_grant, 2026-12-15).
    // Si TIKTOK_TOKEN_FILE apunta a un archivo FUERA del repo, se guarda ahí el nuevo (modo 600).
    const f = process.env.TIKTOK_TOKEN_FILE;
    if (f) fs.writeFileSync(f, `TIKTOK_REFRESH_TOKEN=${t.refresh_token}\n`, { mode: 0o600 });
    else console.error('Aviso: TikTok entregó un refresh token nuevo y no hay TIKTOK_TOKEN_FILE para guardarlo.');
  }
  return t.access_token;
}

async function subir(file) {
  const size = fs.statSync(file).size;
  if (size > 64 * 1024 * 1024) throw new Error('Video de más de 64 MB: hace falta subir en partes');
  const at = await accessToken();
  const init = await json(await fetch(`${API}/v2/post/publish/inbox/video/init/`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${at}`, 'Content-Type': 'application/json; charset=UTF-8' },
    body: JSON.stringify({ source_info: { source: 'FILE_UPLOAD', video_size: size, chunk_size: size, total_chunk_count: 1 } }),
  }));
  const { publish_id, upload_url } = init.data;
  const put = await fetch(upload_url, {
    method: 'PUT',
    headers: { 'Content-Type': 'video/mp4', 'Content-Length': String(size), 'Content-Range': `bytes 0-${size - 1}/${size}` },
    body: fs.readFileSync(file),
  });
  if (!put.ok) throw new Error(`Falló el envío del archivo: HTTP ${put.status} ${(await put.text()).slice(0, 300)}`);
  let st = null;
  for (let i = 0; i < 20; i++) {
    await new Promise((r) => setTimeout(r, 3000));
    st = await estado(publish_id, at);
    if (['SEND_TO_USER_INBOX', 'PUBLISH_COMPLETE', 'FAILED'].includes(st.status)) break;
  }
  console.log(JSON.stringify({ publish_id, estado: st?.status, motivo: st?.fail_reason || null }));
  if (st?.status === 'FAILED') process.exit(2);
}

async function estado(publish_id, at) {
  at = at || (await accessToken());
  const b = await json(await fetch(`${API}/v2/post/publish/status/fetch/`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${at}`, 'Content-Type': 'application/json; charset=UTF-8' },
    body: JSON.stringify({ publish_id }),
  }));
  return b.data;
}

const [cmd, ...a] = process.argv.slice(2);
try {
  if (cmd === 'auth-url') {
    const u = new URL('https://www.tiktok.com/v2/auth/authorize/');
    u.search = new URLSearchParams({
      client_key: env('TIKTOK_CLIENT_KEY'), scope: 'user.info.basic,video.upload', response_type: 'code',
      redirect_uri: a[0], state: crypto.randomBytes(8).toString('hex'),
    });
    console.log(u.toString());
  } else if (cmd === 'canjear') {
    const [code, redirect, out] = a;
    if (!out || path.resolve(out).startsWith(path.resolve(path.dirname(new URL(import.meta.url).pathname), '..'))) {
      throw new Error('El archivo de salida tiene que estar FUERA del repositorio');
    }
    const t = await token({ client_key: env('TIKTOK_CLIENT_KEY'), client_secret: env('TIKTOK_CLIENT_SECRET'),
      code: decodeURIComponent(code), grant_type: 'authorization_code', redirect_uri: redirect });
    fs.writeFileSync(out, `TIKTOK_REFRESH_TOKEN=${t.refresh_token}\n`, { mode: 0o600 });
    console.log(`Listo. Permisos: ${t.scope}. Refresh token válido ${Math.round(t.refresh_expires_in / 86400)} días, escrito solo en el archivo indicado.`);
  } else if (cmd === 'probar') {
    const at = await accessToken();
    const b = await json(await fetch(`${API}/v2/user/info/?fields=display_name`, { headers: { Authorization: `Bearer ${at}` } }));
    console.log(`Conectado a la cuenta: ${b.data.user.display_name}`);
  } else if (cmd === 'subir') {
    await subir(a[0]);
  } else if (cmd === 'estado') {
    console.log(JSON.stringify(await estado(a[0])));
  } else {
    console.log('Comandos: auth-url, canjear, probar, subir, estado');
    process.exit(1);
  }
} catch (e) {
  console.error(String(e.message || e));
  process.exit(1);
}
