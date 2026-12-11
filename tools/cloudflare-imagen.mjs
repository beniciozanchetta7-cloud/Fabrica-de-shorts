#!/usr/bin/env node
// Adaptador de imágenes gratis: Cloudflare Workers AI (FLUX.2 klein).
// Vive en el proyecto (no modifica la skill). La clave NO se lee de ningún archivo:
// el proxy del entorno la inyecta en las llamadas a api.cloudflare.com.
//
// Uso:
//   node tools/cloudflare-imagen.mjs --prompt-file P.txt --out salida.png \
//     --reference ref1.png [--reference ref2.png ...] [--model klein-9b|klein-4b] \
//     [--width 1024 --height 1024] [--cutout] --allow-network
//
// Reglas copiadas del adaptador oficial de la skill:
//   - una sola llamada por pedido, sin reintentos automáticos;
//   - deja un recibo <salida>.request.json y se niega a pisar una salida o recibo existente;
//   - las referencias se adjuntan como imágenes reales (máximo 4, se achican a <512 px como pide Cloudflare).
// Lleva la cuenta de pedidos del día en runs/cloudflare-uso.json para no pasarse del cupo gratis.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {createRequire} from 'node:module';

const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const ACCOUNT = process.env.CLOUDFLARE_ACCOUNT_ID || '6db6058415b86b7a2881b36a7cddfbc7';
const MODELS = {'klein-4b': '@cf/black-forest-labs/flux-2-klein-4b', 'klein-9b': '@cf/black-forest-labs/flux-2-klein-9b'};
// Cupo gratis: 10.000 neuronas por día (se reinicia 00:00 UTC = 21:00 en Buenos Aires).
// Costo medido el 2026-12-11: klein-9b con 2-3 referencias a 768x1024 ≈ 470 neuronas (21 imágenes agotaron el día).
const NEURONAS_DIA = Number(process.env.CLOUDFLARE_NEURONAS_DIA || 9400);
const COSTO = {'klein-9b': 480, 'klein-4b': 130};

const args = process.argv.slice(2);
const val = f => { const i = args.indexOf(f); return i >= 0 ? args[i + 1] : undefined; };
const all = f => args.flatMap((a, i) => a === f ? [args[i + 1]] : []);
if (!args.includes('--allow-network')) throw new Error('Falta --allow-network (solo con autorización del usuario)');
const promptFile = val('--prompt-file'), out = val('--out');
if (!promptFile || !out) throw new Error('Uso: --prompt-file P.txt --out salida.png --reference ref.png ... --allow-network');
const prompt = fs.readFileSync(promptFile, 'utf8').trim();
const modelKey = val('--model') || 'klein-9b';
if (!MODELS[modelKey]) throw new Error('Modelo inválido: ' + modelKey);
const width = Number(val('--width') || 1024), height = Number(val('--height') || 1024);
const refs = all('--reference').map(r => path.resolve(r));
if (refs.length > 4) throw new Error('Cloudflare acepta como máximo 4 referencias');
for (const r of refs) if (!fs.existsSync(r)) throw new Error('No existe la referencia ' + r);

const output = path.resolve(out), receipt = output + '.request.json';
if (fs.existsSync(output) || fs.existsSync(receipt)) throw new Error('Ya existe la salida o un recibo previo; revisalo antes de reintentar');

const usagePath = path.join(root, 'runs', 'cloudflare-uso.json');
const today = new Date().toISOString().slice(0, 10);
const usage = fs.existsSync(usagePath) ? JSON.parse(fs.readFileSync(usagePath, 'utf8')) : {};
usage[today] = usage[today] || {pedidos: 0, por_modelo: {}};
usage[today].neuronas_estimadas = usage[today].neuronas_estimadas || 0;
if (usage[today].neuronas_estimadas + COSTO[modelKey] > NEURONAS_DIA)
  throw new Error(`Cupo gratis del día casi agotado (${usage[today].neuronas_estimadas} de ${NEURONAS_DIA} neuronas estimadas); se sigue después de las 00:00 UTC`);

const sharp = createRequire(path.join(root, 'vendor/skill/package.json'))('sharp');
const form = new FormData();
form.append('prompt', prompt);
form.append('width', String(width));
form.append('height', String(height));
for (const [i, r] of refs.entries()) {
  const small = await sharp(r).flatten({background: '#ffffff'}).resize(511, 511, {fit: 'inside', withoutEnlargement: true}).png().toBuffer();
  form.append(`input_image_${i}`, new Blob([small], {type: 'image/png'}), `ref${i}.png`);
}

fs.mkdirSync(path.dirname(output), {recursive: true});
const record = {provider: 'cloudflare-workers-ai', model: MODELS[modelKey], width, height, cutout: args.includes('--cutout'),
  references: refs.map(r => path.relative(root, r)), prompt_sha256: crypto.createHash('sha256').update(prompt).digest('hex'),
  requested_at: new Date().toISOString(), request_id: crypto.randomUUID(), status: 'submitted_or_unknown',
  warning: 'Un solo envío; revisar este recibo antes de reintentar'};
fs.writeFileSync(receipt, JSON.stringify(record, null, 2), {flag: 'wx'});
usage[today].pedidos++; usage[today].por_modelo[modelKey] = (usage[today].por_modelo[modelKey] || 0) + 1; usage[today].neuronas_estimadas += COSTO[modelKey];
fs.mkdirSync(path.dirname(usagePath), {recursive: true});
fs.writeFileSync(usagePath, JSON.stringify(usage, null, 2));

try {
  const res = await fetch(`https://api.cloudflare.com/client/v4/accounts/${ACCOUNT}/ai/run/${MODELS[modelKey]}`, {
    method: 'POST', headers: {Authorization: 'Bearer proxy-injected'}, body: form});
  const data = await res.json().catch(() => ({}));
  if (!res.ok || !data.success || !data.result?.image) throw new Error(`Cloudflare respondió ${res.status}: ${JSON.stringify(data.errors || data).slice(0, 300)}`);
  const raw = Buffer.from(data.result.image, 'base64');
  let dims;
  if (record.cutout) {
    const {cutoutOuterBackground} = await import(pathToFileURL(path.join(root, 'vendor/skill/scripts/apimart-image.mjs')).href);
    dims = await cutoutOuterBackground(await sharp(raw).png().toBuffer(), output);
  } else {
    await sharp(raw).png().toFile(output);
  }
  Object.assign(record, {status: 'completed', completed_at: new Date().toISOString(), output: path.relative(root, output), ...(dims || {})});
  fs.writeFileSync(receipt, JSON.stringify(record, null, 2));
  console.log(JSON.stringify({output, receipt, model: modelKey, pedidos_hoy: usage[today].pedidos}));
} catch (error) {
  Object.assign(record, {status: 'failed', error: String(error.message).slice(0, 500)});
  fs.writeFileSync(receipt, JSON.stringify(record, null, 2));
  throw error;
}
