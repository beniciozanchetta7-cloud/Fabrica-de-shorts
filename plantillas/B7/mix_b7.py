import os
#!/usr/bin/env python3
"""Mezcla de la muestra B7: voz + música (con ducking) + SFX de la lista EVENTS + tecleo del final.
Uso: python3 mix_b7.py picture.mp4 final.mp4
"""
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.argv_backup = list(sys.argv)
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import render_b7 as R  # noqa: E402

SR = 48000
N = int(R.DUR * SR)
RUN = R.RUN
LIB = RUN / 'sfx/biblioteca/audio'


def load(path):
    raw = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', str(path), '-f', 'f32le', '-ac', '1', '-ar', str(SR), '-'],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def db(x):
    return 10 ** (x / 20)


def movavg(x, k):
    c = np.cumsum(np.concatenate([[0.0], x.astype(np.float64)]))
    y = (c[k:] - c[:-k]) / k
    pad = len(x) - len(y)
    return np.pad(y, (pad // 2, pad - pad // 2), mode='edge').astype(np.float32)


def place(buf, clip, t, gain=1.0):
    i = int(round(t * SR))
    if i >= len(buf):
        return
    n = min(len(clip), len(buf) - i)
    buf[i:i + n] += clip[:n] * gain


def main(picture, out):
    voice = np.zeros(N, np.float32)
    v = load(RUN / 'audio/narration.wav')
    place(voice, v, 0.0)
    # envolvente de voz (para ducking)
    env = np.abs(voice)
    k = int(0.25 * SR)
    env = movavg(env, k)
    speaking = np.clip(env / (env.max() * 0.15), 0, 1)
    sm = int(0.4 * SR)
    speaking = movavg(speaking, sm)

    music = load(LIB / 'music/bgm-bit-quest.mp3')[:N]
    music = np.pad(music, (0, N - len(music)))
    t = np.arange(N) / SR
    gain_db = -5 - 9 * speaking                      # debajo de la voz
    gain_db = gain_db + 7 * np.clip((19.0 - t) / 1.5, 0, 1)   # la intro del tema es más suave: compensar
    gain_db = np.where(t > 46.0, -5 + 4 * np.clip((t - 46.0) / 0.8, 0, 1), gain_db)        # sube tras la última frase
    m = music * db(gain_db)
    m *= np.clip(t / 0.6, 0, 1) * np.clip((R.DUR - t) / 1.4, 0, 1)
    if os.environ.get('CON_MUSICA') != '1':   # decisión 2026-12-13: la música la agrega el usuario en TikTok
        m = np.zeros_like(m)

    sfx = np.zeros(N, np.float32)
    static = load(RUN / 'sfx/estatica-tv-sintetizada.wav')
    for e in R.EVENTS:
        if e['sfx'] == 'STATIC':
            n = int(e['dur'] * SR)
            clip = np.resize(static, n)
            fade = np.minimum(1, np.minimum(np.arange(n), n - np.arange(n)) / (0.15 * SR))
            place(sfx, clip * fade, e['t'], db(e['gain']))
        else:
            place(sfx, load(LIB / e['sfx']), e['t'], db(e['gain']))
    for ev in R.ENDING.events(SR):
        place(sfx, np.array(R.key_samples(ev['glyph_index'], SR, 0.10), np.float32), ev['sample'] / SR, 1.0)

    mix = voice * db(-1) + m + sfx
    peak = np.abs(mix).max()
    if peak > 0.89:
        mix *= 0.89 / peak
    stems = RUN / 'audio/stems'
    stems.mkdir(exist_ok=True)
    for name, data in (('voz', voice), ('musica', m), ('sfx', sfx), ('mezcla', mix)):
        (stems / f'{name}.f32').write_bytes(data.astype(np.float32).tobytes())
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '1',
                    '-i', str(stems / 'mezcla.f32'), str(stems / 'mezcla.wav')], check=True)
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', str(picture), '-i', str(stems / 'mezcla.wav'),
                    '-c:v', 'copy', '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2', '-shortest',
                    '-movflags', '+faststart', str(out)], check=True)
    for name in ('voz', 'musica', 'sfx', 'mezcla'):
        if name != 'mezcla':
            subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '1',
                            '-i', str(stems / f'{name}.f32'), str(stems / f'{name}.wav')], check=True)
        (stems / f'{name}.f32').unlink()
    print(out)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
