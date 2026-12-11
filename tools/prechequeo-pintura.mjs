// Prechequeo local (NO reemplaza `autopilot.mjs validate`): corre los mismos
// chequeos de pintura vertical y de movimiento de la skill, pero solo sobre los
// planos que empiezan a partir de un segundo dado, para encontrar errores
// tardíos sin esperar la validación completa. No modifica nada.
// Uso: node tools/prechequeo-pintura.mjs runs/.../project.json DESDE_SEGUNDOS
import path from 'node:path'; import {pathToFileURL} from 'node:url';
const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const s = f => pathToFileURL(path.join(root, 'vendor/skill/scripts', f)).href;
const {loadProject} = await import(s('autopilot-core.mjs'));
const {painter} = await import(s('autopilot-render.mjs'));
const {checkBStylePortraitPaint} = await import(s('b-style-portrait-paint.mjs'));
const desde = Number(process.argv[3] || 0);
const p = loadProject(path.resolve(process.argv[2]));
const draw = await painter(p, {boundedAssets: true});
const sub = {...p, shots: p.shots.filter(sh => sh.start >= desde - 1e-6)};
console.error(`planos revisados: ${sub.shots.length} de ${p.shots.length} (desde ${desde}s)`);
const t0 = Date.now();
const r = await checkBStylePortraitPaint(sub, draw);
console.log(JSON.stringify({ok: true, planos: r?.shots?.map(x => x.id), segundos: Math.round((Date.now() - t0) / 1000)}));
