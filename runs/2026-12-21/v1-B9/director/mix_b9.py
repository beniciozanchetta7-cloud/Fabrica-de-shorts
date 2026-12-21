#!/usr/bin/env python3
"""Mezcla B9: voz + toques suaves en eventos con significado. Sin música (decisión del usuario 2026-12-13).
Uso: python3 mix_b9.py picture.mp4 final.mp4   (sin música: no acepta pista de música)
"""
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


def load(p):
    raw = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', str(p), '-f', 'f32le', '-ac', '1', '-ar', str(SR), '-'],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def place(buf, clip, t, db):
    i = int(t * SR)
    n = min(len(clip), len(buf) - i)
    buf[i:i + n] += clip[:n] * 10 ** (db / 20)


def sfx_events():
    ev = []
    for sc in R.SCENES:
        for d in sc.drags:
            ev += [('grab-' + d['gid'], d['t0'], 'click_002.ogg', -14), ('drop-' + d['gid'], d['t1'], 'drop_002.ogg', -13)]
        for e in sc.erases:      # borrados con significado: se apaga / se corta / se derrite
            if e['name'] in ('apagado', 'corte', 'quema', 'derrite', 'falla', 'abre'):
                ev.append(('borra-' + e['name'], e['t0'], 'pluck_001.ogg' if e['name'] in ('corte', 'quema') else 'click_002.ogg', -19))
        first = {}
        for it in sc.items:
            first.setdefault(it['gid'], it['t0'])
        for gid, f, db in (('x1', 'pluck_001.ogg', -16), ('q1', 'glass_002.ogg', -18), ('cur-a', 'click_002.ogg', -16),
                           ('rayos', 'glass_002.ogg', -19), ('chispa', 'pluck_001.ogg', -16), ('xgap', 'pluck_001.ogg', -16),
                           ('shunt', 'click_002.ogg', -17), ('calor', 'glass_002.ogg', -19), ('puente', 'click_002.ogg', -15),
                           ('lbl-puente', 'confirmation_001.ogg', -18), ('cur', 'click_002.ogg', -16), ('corto', 'pluck_001.ogg', -16),
                           ('cur-led', 'click_002.ogg', -16), ('hueco', 'pluck_001.ogg', -16), ('q2', 'glass_002.ogg', -18)):
            if gid in first:
                ev.append((gid, first[gid], f, db))
    return ev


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
    # loudnorm en dos pasadas (lineal), medido ya en estéreo: la de una pasada quedaba en -15.8 LUFS
    ln = 'aformat=channel_layouts=stereo,loudnorm=I=-14:TP=-1.5:LRA=11'
    meas = subprocess.run(['ffmpeg', '-hide_banner', '-i', str(wav), '-af', ln + ':print_format=json', '-f', 'null', '-'],
                          capture_output=True, text=True, check=True).stderr
    import json as _json
    m = _json.loads(meas[meas.rindex('{'):meas.rindex('}') + 1])
    ln += (f":measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
           f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', str(picture), '-i', str(wav), '-c:v', 'copy',
                    '-af', ln, '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2',
                    '-shortest', '-movflags', '+faststart', str(out)], check=True)
    print(out)


if __name__ == '__main__':
    main(*sys.argv[1:3])
