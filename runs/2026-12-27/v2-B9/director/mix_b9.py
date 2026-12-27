#!/usr/bin/env python3
"""Mezcla B9: voz + toques suaves en eventos con significado (trueno corto recortado, puerta, clics del editor). Sin música (decisión del usuario 2026-12-13).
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


EXTRA = R.RUN / 'sfx/extra/audio'
THUNDER = EXTRA / 'rubberduck-general-100-2/sfx100v2_thunder_01.ogg'
DOOR = EXTRA / 'kenney-rpg/doorClose_1.ogg'


def load(p, keep=None, fade=0.4, skip=0.0):
    """Carga mono 48 kHz; con keep (s) se recorta y se apaga con un fundido corto (edición declarada en director.json)."""
    raw = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', str(p), '-f', 'f32le', '-ac', '1', '-ar', str(SR), '-'],
                         check=True, capture_output=True).stdout
    a = np.frombuffer(raw, np.float32).copy()
    if keep:
        a = a[int(skip * SR):int((skip + keep) * SR)]
        a[:int(0.03 * SR)] *= np.linspace(0, 1, int(0.03 * SR), dtype=np.float32)
        n = min(len(a), int(fade * SR))
        a[-n:] *= np.linspace(1, 0, n, dtype=np.float32)
    return a


def place(buf, clip, t, db):
    i = int(t * SR)
    n = min(len(clip), len(buf) - i)
    buf[i:i + n] += clip[:n] * 10 ** (db / 20)


def sfx_events():
    ev = []
    for sc in R.SCENES:
        for d in sc.drags:
            ev += [('grab-' + d['gid'], d['t0'], 'click_002.ogg', -14), ('drop-' + d['gid'], d['t1'], 'drop_002.ogg', -13)]
        for e in sc.erases:
            ev.append(('borrar-' + e['name'], e['t0'], 'pluck_001.ogg', -17))
        first = {}
        for it in sc.items:
            first.setdefault(it['gid'], it['t0'])
        for gid, f, db in (('ondas', THUNDER, -24), ('lbl-km', 'pluck_001.ogg', -18), ('b-fill', 'click_002.ogg', -18),
                           ('b-x5', 'pluck_001.ogg', -17), ('c-fuera', 'click_002.ogg', -19), ('c-dentro', 'click_002.ogg', -19),
                           ('c-bum', THUNDER, -17), ('d-luz', 'glass_002.ogg', -18), ('d-ejemplo-b', 'pluck_001.ogg', -18),
                           ('d-marca-3', 'confirmation_001.ogg', -19), ('d-circulo-aprox', 'pluck_001.ogg', -18),
                           ('e-ondas', THUNDER, -24), ('e-alcance', 'pluck_001.ogg', -18), ('e-puerta', DOOR, -15),
                           ('e-pregunta', 'confirmation_001.ogg', -19)):
            if gid in first:
                ev.append((gid, first[gid], f, db))
    return ev


def main(picture, out):
    voice = np.zeros(N, np.float32)
    place(voice, load(R.RUN / 'audio/narration.wav'), 0, -1)
    fx = np.zeros(N, np.float32)
    for _, t, f, db in sfx_events():
        clip = load(f, keep=1.8, fade=0.7, skip=0.75) if f == THUNDER else load(f if isinstance(f, Path) else LIB / f)
        place(fx, clip, t, db)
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
