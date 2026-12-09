// Diagnóstico: ventanas de movimiento elegibles B3 y huecos > 2,3 s (no modifica nada).
import fs from 'node:fs'; import path from 'node:path'; import {pathToFileURL} from 'node:url';
const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const {planB3Semantics} = await import(pathToFileURL(path.join(root, 'vendor/skill/scripts/b3-semantic-motion.mjs')).href);
const p = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const plan = planB3Semantics(p, {required: true});
const win = plan.shots.flatMap(s => s.eligible_motion_windows).sort((a, b) => a.start - b.start);
let end = 0;
for (const w of win) { if (w.start - end > 2.3) console.log(`HUECO ${end.toFixed(2)}–${w.start.toFixed(2)} (${(w.start - end).toFixed(2)} s) antes de ${w.id}`); end = Math.max(end, w.end); }
const total = p.shots.at(-1).end; if (total - end > 2.3) console.log(`HUECO final ${end.toFixed(2)}–${total} (${(total - end).toFixed(2)} s)`);
