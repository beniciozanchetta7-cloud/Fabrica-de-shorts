#!/usr/bin/env python3
"""Sonidos sintetizados por el proyecto (autoría propia, sin atribución requerida), en ../sfx/:
- cascabeles.wav: una sacudida de cascabeles (parciales inarmónicos con caída rápida).
- cascabeles-trote.wav: 6 s de cascabeles al ritmo del trote (para el loop del trineo).
- radio-estatica.wav: ráfaga de radio (ruido filtrado + chasquido de squelch).
- armonica-jingle-bells.wav: estribillo de "Jingle Bells" (Pierpont, 1857, dominio público)
  con timbre de armónica, usando la MISMA melodía/pulso (MELODY, BEAT) que dibuja las notas.
Determinístico (semilla fija). Uso: python3 director/sfx_propios.py
"""
import sys
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import render_b7 as R  # noqa: E402

SR = 48000
OUT = R.RUN / 'sfx'
rng = np.random.default_rng(1857)


def save(name, x, peak=0.5):
    x = x / (np.abs(x).max() + 1e-9) * peak
    OUT.mkdir(exist_ok=True)
    with wave.open(str(OUT / name), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype('<i2').tobytes())


def shake(dur=0.45, n=14, spread=0.16):
    x = np.zeros(int(dur * SR))
    for _ in range(n):
        t0 = rng.uniform(0, spread)
        i0 = int(t0 * SR)
        L = int(0.12 * SR)
        tt = np.arange(L) / SR
        amp = rng.uniform(0.4, 1.0)
        ping = sum(np.sin(2 * np.pi * f * rng.uniform(0.97, 1.03) * tt + rng.uniform(0, 6)) * a
                   for f, a in ((2900, 1.0), (4150, 0.7), (5300, 0.5), (6900, 0.3)))
        ping *= np.exp(-tt / 0.045) * amp
        m = min(L, len(x) - i0)
        x[i0:i0 + m] += ping[:m]
    x += rng.normal(0, 0.02, len(x)) * np.exp(-np.arange(len(x)) / SR / 0.08)
    return x


def harmonica_note(f, dur):
    tt = np.arange(int(dur * SR)) / SR
    vib = 1 + 0.004 * np.sin(2 * np.pi * 5.2 * tt)
    ph = 2 * np.pi * f * np.cumsum(vib) / SR
    tone = sum((1 / k) * (0.6 if k % 2 == 0 else 1.0) * np.sin(k * ph) for k in range(1, 9))
    tone += 0.03 * rng.normal(0, 1, len(tt))      # aire de la lengüeta
    env = np.minimum(1, tt / 0.03) * np.minimum(1, (dur - tt) / 0.05)
    return tone * env


def main():
    save('cascabeles.wav', shake())
    loop = np.zeros(int(6 * SR))
    for k in range(int(6 / 0.227)):
        s = shake(0.3, 6, 0.05) * (0.6 + 0.4 * (k % 2))
        i = int(k * 0.227 * SR)
        m = min(len(s), len(loop) - i)
        loop[i:i + m] += s[:m]
    save('cascabeles-trote.wav', loop, 0.45)
    L = int(0.7 * SR)
    n = rng.normal(0, 1, L)
    n = np.convolve(n, np.ones(6) / 6, mode='same') - np.convolve(n, np.ones(40) / 40, mode='same')
    crackle = (rng.random(L) < 0.004) * rng.normal(0, 4, L)
    env = np.minimum(1, np.arange(L) / (0.01 * SR)) * np.minimum(1, (L - np.arange(L)) / (0.12 * SR))
    st = (n + crackle) * env
    st[:200] += np.hanning(200) * 3
    save('radio-estatica.wav', st, 0.45)
    total = int((R.TUNE_LEN + 0.3) * SR)
    tune = np.zeros(total)
    for b, beats, f in R.MELODY:
        i = int(b * R.BEAT * SR)
        nt = harmonica_note(f, beats * R.BEAT * 0.95)
        tune[i:i + len(nt)] += nt
        sh = shake(0.25, 5, 0.03) * 0.25
        tune[i:i + len(sh)] += sh[:max(0, min(len(sh), total - i))]
    save('armonica-jingle-bells.wav', tune, 0.5)
    print(sorted(p.name for p in OUT.glob('*.wav')))


if __name__ == '__main__':
    main()
