#!/usr/bin/env python3
"""Genera la narración con una voz aprobada (config/voces.json) y deja palabras con tiempos.

Uso: voz.py --texto narracion.txt --salida DIR [--voz NOMBRE] [--historial runs/historial-voces.json]
- Una sola voz por video, sin parámetros de actuación (regla de la skill).
- ElevenLabs: endpoint with-timestamps -> alineación exacta por caracteres.
- Gemini: adaptador de la skill (gemini-media.mjs) + alineación local con Whisper.
- Si ElevenLabs responde sin cupo (quota/paid), cae a una voz aprobada de Gemini.
Las claves las inyecta el proxy; acá solo van valores de relleno.
"""
import argparse, base64, json, os, random, subprocess, sys, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / 'vendor' / 'skill'

def elegir_voz(voces, historial, forzada):
    if forzada:
        return next(v for v in voces if v['nombre'].lower() == forzada.lower())
    ultima = historial[-1]['voz'] if historial else None
    candidatas = [v for v in voces if v['nombre'] != ultima]
    usos = {v['nombre']: sum(1 for h in historial if h['voz'] == v['nombre']) for v in candidatas}
    menor = min(usos.values())
    return random.choice([v for v in candidatas if usos[v['nombre']] == menor])

def palabras_desde_caracteres(al):
    chars, st, en = al['characters'], al['character_start_times_seconds'], al['character_end_times_seconds']
    words, cur, s = [], '', None
    for c, a, b in zip(chars, st, en):
        if c.isspace():
            if cur: words.append({'word': cur, 'start': s, 'end': prev_end}); cur = ''
            continue
        if not cur: s = a
        cur += c; prev_end = b
    if cur: words.append({'word': cur, 'start': s, 'end': prev_end})
    return words

def eleven(v, texto, out):
    body = json.dumps({'text': texto, 'model_id': v['modelo']}).encode()
    req = urllib.request.Request(f"https://api.elevenlabs.io/v1/text-to-speech/{v['voice_id']}/with-timestamps?output_format=mp3_44100_128",
                                 body, {'Content-Type': 'application/json', 'xi-api-key': 'proxy-injected'})
    try:
        d = json.load(urllib.request.urlopen(req, timeout=180))
    except urllib.error.HTTPError as e:
        detalle = e.read()[:300].decode('utf8', 'replace')
        raise RuntimeError(f'elevenlabs HTTP {e.code}: {detalle}')
    mp3 = out / 'narracion-original.mp3'
    mp3.write_bytes(base64.b64decode(d['audio_base64']))
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', str(mp3), '-ar', '44100', '-ac', '1', str(out / 'narration.wav')], check=True)
    return palabras_desde_caracteres(d['alignment']), 'elevenlabs with-timestamps (alineación por caracteres)'

def gemini(v, texto, out):
    txt = out / 'narracion.txt'; txt.write_text(texto, encoding='utf8')
    env = dict(os.environ, NODE_USE_ENV_PROXY='1', GEMINI_API_KEY='proxy-injected')
    raw = out / 'narracion-original.wav'
    r = subprocess.run(['node', str(SKILL / 'scripts/gemini-media.mjs'), 'speech', '--model', v['modelo'], '--voice', v['voice'],
                        '--text', str(txt), '--output', str(raw), '--allow-network'], env=env, capture_output=True, text=True)
    if r.returncode: raise RuntimeError('gemini: ' + (r.stderr or r.stdout)[-300:])
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', str(raw), '-ar', '44100', '-ac', '1', str(out / 'narration.wav')], check=True)
    sys.path.insert(0, str(ROOT / 'tools'))
    from alinear import alinear
    return alinear(out / 'narration.wav', texto), 'whisper small (local) alineado al texto exacto'

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--texto', required=True); p.add_argument('--salida', required=True)
    p.add_argument('--voz'); p.add_argument('--historial', default=str(ROOT / 'runs/historial-voces.json'))
    a = p.parse_args()
    out = Path(a.salida); out.mkdir(parents=True, exist_ok=True)
    if (out / 'narration.wav').exists(): sys.exit('Ya existe narration.wav: no se regenera una voz aceptada.')
    texto = Path(a.texto).read_text(encoding='utf8').strip()
    voces = json.load(open(ROOT / 'config/voces.json', encoding='utf8'))['aprobadas']
    hist_p = Path(a.historial); historial = json.load(open(hist_p)) if hist_p.exists() else []
    v = elegir_voz(voces, historial, a.voz)
    intentos = []
    try:
        words, metodo = (eleven if v['proveedor'] == 'elevenlabs' else gemini)(v, texto, out)
    except RuntimeError as e:
        intentos.append({'voz': v['nombre'], 'error': str(e)})
        if v['proveedor'] != 'elevenlabs' or a.voz: raise
        v = elegir_voz([x for x in voces if x['proveedor'] == 'gemini'], historial, None)
        words, metodo = gemini(v, texto, out)
    json.dump({'words': words, 'method': metodo}, open(out / 'words.json', 'w'), ensure_ascii=False, indent=2)
    dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(out / 'narration.wav')], capture_output=True, text=True).stdout)
    info = {'voz': v['nombre'], 'proveedor': v['proveedor'], 'modelo': v['modelo'], 'id': v.get('voice_id') or v.get('voice'),
            'caracteres': len(texto), 'duracion_s': round(dur, 3), 'alineacion': metodo, 'intentos_fallidos': intentos}
    json.dump(info, open(out / 'voz.json', 'w'), ensure_ascii=False, indent=2)
    historial.append({'voz': v['nombre'], 'salida': str(out)}); hist_p.parent.mkdir(parents=True, exist_ok=True)
    json.dump(historial, open(hist_p, 'w'), ensure_ascii=False, indent=2)
    print(json.dumps(info, ensure_ascii=False))

if __name__ == '__main__':
    main()
