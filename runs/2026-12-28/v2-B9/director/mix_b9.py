#!/usr/bin/env python3
"""Mezcla B9 (v2 2026-12-28): voz Will + toques suaves de la biblioteca de la skill en eventos con significado.
Sin música (decisión del usuario 2026-12-13): no acepta pista de música.
Uso: python3 mix_b9.py picture.mp4 final.mp4
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import render_b9 as R  # noqa: E402

SR = 48000
N = int(R.DUR * SR)
LIB = R.RUN / 'sfx/biblioteca/audio/kenney-interface'

# gid -> (archivo, dB). El sonido cae en el primer trazo visible del grupo.
CUES = {
    'a-23': ('tick_001.ogg', -20), 'a-59m': ('tick_001.ogg', -20), 'a-59s': ('tick_001.ogg', -20),
    'a-60': ('glass_002.ogg', -18), 'a-circulo': ('pluck_001.ogg', -18),
    'b-casillero': ('pluck_001.ogg', -18), 'b-copas': ('glass_002.ogg', -16),
    'c-giro-corto': ('pluck_001.ogg', -20),
    'c-tic0': ('tick_001.ogg', -21), 'c-tic1': ('tick_001.ogg', -21), 'c-tic2': ('tick_001.ogg', -21),
    'c-tic3': ('tick_001.ogg', -21), 'c-tic4': ('tick_001.ogg', -21), 'c-tic5': ('tick_001.ogg', -21),
    'c-hueco': ('pluck_001.ogg', -19),
    'd-meridiano': ('pluck_001.ogg', -18), 'd-arg': ('glass_002.ogg', -19), 'd-luna': ('glass_002.ogg', -20),
    'e-tachar': ('pluck_001.ogg', -17), 'e-bandera': ('pluck_001.ogg', -19), 'e-recta': ('confirmation_001.ogg', -20),
    'f-60': ('glass_002.ogg', -18), 'f-q': ('pluck_001.ogg', -19), 'f-mono': ('confirmation_001.ogg', -17),
}


def load(p):
    raw = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', str(p), '-f', 'f32le', '-ac', '1', '-ar', str(SR), '-'],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def place(buf, clip, t, db):
    i = max(0, int(t * SR))
    n = min(len(clip), len(buf) - i)
    buf[i:i + n] += clip[:n] * 10 ** (db / 20)


def sfx_events():
    ev = []
    for sc in R.SCENES:
        for d in sc.drags:
            ev += [('grab-' + d['gid'], d['t0'], 'click_002.ogg', -14), ('drop-' + d['gid'], d['t1'], 'drop_002.ogg', -13)]
        for e in sc.erases:
            ev.append(('borrar-' + e['name'], e['t0'], 'click_002.ogg', -18))
        first = {}
        for it in sc.items:
            first.setdefault(it['gid'], it['t0'])
        for gid, (f, db) in CUES.items():
            if gid in first:
                ev.append((gid, max(first[gid], sc.start), f, db))
    return sorted(ev, key=lambda e: e[1])


def main(picture, out):
    voice = np.zeros(N, np.float32)
    place(voice, load(R.RUN / 'audio/narration.wav'), 0, -1)
    fx = np.zeros(N, np.float32)
    for _, t, f, db in sfx_events():
        place(fx, load(LIB / f), t, db)
    mix = voice + fx
    wav = R.RUN / 'audio/mezcla.wav'
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', '-', str(wav)],
                   input=mix.astype(np.float32).tobytes(), check=True)
    # loudnorm en dos pasadas (lineal), medido en estéreo
    ln = 'aformat=channel_layouts=stereo,loudnorm=I=-14:TP=-1.5:LRA=11'
    meas = subprocess.run(['ffmpeg', '-hide_banner', '-i', str(wav), '-af', ln + ':print_format=json', '-f', 'null', '-'],
                          capture_output=True, text=True, check=True).stderr
    m = json.loads(meas[meas.rindex('{'):meas.rindex('}') + 1])
    ln += (f":measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
           f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', str(picture), '-i', str(wav), '-c:v', 'copy',
                    '-af', ln, '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2',
                    '-shortest', '-movflags', '+faststart', str(out)], check=True)
    print(out)


if __name__ == '__main__':
    if len(sys.argv) == 2 and sys.argv[1] == 'eventos':
        print(json.dumps([[g, round(t, 2), f, db] for g, t, f, db in sfx_events()], ensure_ascii=False))
    else:
        main(*sys.argv[1:3])
