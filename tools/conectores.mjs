// Diagnóstico: compara las puntas de cada conector B3 con sus anclas (no modifica nada).
// Uso: node tools/conectores.mjs runs/.../project.json
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const S = f => pathToFileURL(path.join(root, 'vendor/skill/scripts', f)).href;
const {keyState} = await import(S('b3-graphics.mjs'));
const {bStyleGeometryAt, bStyleTransformPoint} = await import(S('b-style-motion-geometry.mjs'));
const p = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
function* tree(layers, anc = []) { for (const l of layers || []) { yield {layer: l, ancestors: anc}; if (l.type === 'group') yield* tree(l.children, [...anc, l]); } }
for (const shot of p.shots) {
  const ents = new Map([...tree(shot.layers)].map(e => [e.layer.id, e]));
  for (const g of shot.b3_semantics?.graphics || []) {
    if (g.role !== 'connector') continue;
    const e = ents.get(g.id), t = shot.end - shot.start - 0.01;
    const st = keyState(e.layer, t), w = st.w || 200;
    const loc = st.type === 'arrow' ? [[0, 0], [w, 0]] : st.type === 'line' ? [st.points[0], st.points.at(-1)] :
      [st.commands[0].slice(1, 3), [...st.commands].reverse().find(c => 'LQC'.includes(c[0])).slice(-2)];
    const m = bStyleGeometryAt(e.layer, e.ancestors, t).matrix;
    const [tail, tip] = loc.map(q => bStyleTransformPoint(q, m));
    const anc = a => { const o = ents.get(a.layer_id), geo = bStyleGeometryAt(o.layer, o.ancestors, t), b = geo.local_bounds;
      return {pt: bStyleTransformPoint([a.x, a.y], geo.matrix), box: [b.minX, b.minY, b.maxX, b.maxY].map(Math.round)}; };
    const s = anc(g.source), d = anc(g.target), r = v => v.map(Math.round);
    console.log(`${g.id}: tail ${r(tail)} vs src ${r(s.pt)} (box ${s.box}) | tip ${r(tip)} vs tgt ${r(d.pt)} (box ${d.box}) | dist ${Math.round(Math.hypot(tail[0]-s.pt[0], tail[1]-s.pt[1]))}/${Math.round(Math.hypot(tip[0]-d.pt[0], tip[1]-d.pt[1]))}`);
  }
}
