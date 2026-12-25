#!/usr/bin/env python3
"""Mezcla B7 (v1 2026-12-25, igual a la aprobada de runs/2026-12-23/v2-B7 y 2026-12-22/v1-B7): voz + SFX de la lista EVENTS + tecleo del final. Sin música (decisión 2026-12-13): la rama CON_MUSICA no se usa.
Uso: python3 mix_b7.py picture.mp4 final.mp4
"""
import os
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


def src(name):
    """'propio/x.wav' = sonido sintetizado por el proyecto (sfx/); lo demás, biblioteca exportada."""
    return RUN / 'sfx' / name[len('propio/'):] if name.startswith('propio/') else LIB / name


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

    t = np.arange(N) / SR
    m = np.zeros(N, np.float32)
    if os.environ.get('CON_MUSICA') == '1':   # solo si el usuario la pide: decisión 2026-12-13, la música la pone en TikTok
        music = load(LIB / 'music/bgm-bit-quest.mp3')[:N]
        music = np.pad(music, (0, N - len(music)))
        gain_db = -5 - 9 * speaking
        gain_db = np.where(t > R.END_SPEECH, -5 + 4 * np.clip((t - R.END_SPEECH) / 0.8, 0, 1), gain_db)
        m = music * db(gain_db)
        m *= np.clip(t / 0.6, 0, 1) * np.clip((R.DUR - t) / 1.4, 0, 1)

    sfx = np.zeros(N, np.float32)
    for e in R.EVENTS:
        if e['sfx'] == 'STATIC':
            static = load(RUN / 'sfx/estatica-tv-sintetizada.wav')
            n = int(e['dur'] * SR)
            clip = np.resize(static, n)
            fade = np.minimum(1, np.minimum(np.arange(n), n - np.arange(n)) / (0.15 * SR))
            place(sfx, clip * fade, e['t'], db(e['gain']))
        elif 'dur' in e:   # loop recortado (motor): se repite si hace falta y cierra con fundidos
            n = int(e['dur'] * SR)
            clip = np.resize(load(src(e['sfx'])), n)
            fade = np.minimum(1, np.minimum(np.arange(n), n - np.arange(n)) / (0.2 * SR))
            place(sfx, clip * fade, e['t'], db(e['gain']))
        else:
            place(sfx, load(src(e['sfx'])), e['t'], db(e['gain']))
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
    # Sonoridad -14 LUFS: ganancia + limitador (loudnorm de una pasada quedaba en ~-15.8 LUFS
    # porque el pico no le dejaba subir). Se mide en estéreo, igual que el archivo final.
    def lufs(chain):
        err = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(stems / 'mezcla.wav'),
                              '-af', chain + ',ebur128=peak=true', '-f', 'null', '-'],
                             check=True, capture_output=True, text=True).stderr
        tail = err[err.rindex('Summary:'):]
        return float(tail.split('I:')[1].split('LUFS')[0])
    base = 'aformat=channel_layouts=stereo,aresample=48000'
    gain = -14.0 - lufs(base)
    for _ in range(4):
        ln = f'{base},volume={gain:.2f}dB,alimiter=limit=0.79:attack=2:release=60:level=false'
        got = lufs(ln)
        if abs(got + 14.0) <= 0.2:
            break
        gain += -14.0 - got
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', str(picture), '-i', str(stems / 'mezcla.wav'),
                    '-c:v', 'copy', '-af', ln, '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2', '-shortest',
                    '-movflags', '+faststart', str(out)], check=True)
    for name in ('voz', 'musica', 'sfx', 'mezcla'):
        if name != 'mezcla':
            subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '1',
                            '-i', str(stems / f'{name}.f32'), str(stems / f'{name}.wav')], check=True)
        (stems / f'{name}.f32').unlink()
    print(out)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
