#!/usr/bin/env python3
"""Sonidos sintetizados por el proyecto (autoría propia, sin atribución requerida), en ../sfx/.
Solo efectos (nada de melodías ni música):
- timbre-telefono.wav: un timbrazo de teléfono de campanillas de los 50 (martillo a ~20 Hz sobre dos campanas), 1.0 s.
- disco-telefono.wav: el disco que vuelve a su lugar (tic-tic-tic mecánico), 0.35 s.
- radar-ping.wav: ping corto de radar (tono que cae con eco), 0.6 s.
- marcador.wav: chirrido corto de lápiz graso sobre plexiglás, 0.3 s.
Determinístico (semilla fija). Uso: python3 director/sfx_propios.py
"""
import wave
from pathlib import Path

import numpy as np

SR = 48000
OUT = Path(__file__).resolve().parent.parent / 'sfx'
rng = np.random.default_rng(1955)


def save(name, x, peak=0.5):
    x = x / (np.abs(x).max() + 1e-9) * peak
    OUT.mkdir(exist_ok=True)
    with wave.open(str(OUT / name), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype('<i2').tobytes())


def tt(dur):
    return np.arange(int(dur * SR)) / SR


def timbre():
    t = tt(1.05)
    x = np.zeros_like(t)
    for k, f0 in enumerate((1180.0, 1410.0)):           # dos campanas, golpes alternados
        bell = sum(a * np.sin(2 * np.pi * f0 * m * t) for m, a in ((1, 1.0), (2.76, 0.45), (5.4, 0.2)))
        strikes = np.zeros_like(t)
        for s in np.arange(k * 0.025, 0.95, 0.05):
            i = int(s * SR)
            L = min(int(0.05 * SR), len(t) - i)
            strikes[i:i + L] += np.exp(-np.arange(L) / SR / 0.018)
        x += bell * strikes
    env = np.minimum(1, t / 0.01) * np.minimum(1, (1.05 - t) / 0.12)
    return x * env


def disco():
    x = np.zeros(int(0.36 * SR))
    for k in range(5):
        i = int((0.02 + k * 0.065) * SR)
        L = int(0.012 * SR)
        click = rng.normal(0, 1, L) * np.exp(-np.arange(L) / SR / 0.002)
        click += 0.6 * np.sin(2 * np.pi * 2300 * np.arange(L) / SR) * np.exp(-np.arange(L) / SR / 0.003)
        x[i:i + L] += click
    x += 0.04 * rng.normal(0, 1, len(x)) * np.exp(-np.arange(len(x)) / SR / 0.2)    # zumbido del resorte
    return x


def ping():
    t = tt(0.6)
    f = 1500 - 500 * t / 0.6
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.sin(ph) * np.exp(-t / 0.09)
    echo = np.zeros_like(x)
    d = int(0.18 * SR)
    echo[d:] = 0.35 * x[:-d]
    return x + echo


def marcador():
    t = tt(0.3)
    f = 1900 + 300 * np.sin(2 * np.pi * 7 * t)
    ph = 2 * np.pi * np.cumsum(f) / SR
    tone = 0.25 * np.sin(ph) * (0.5 + 0.5 * np.sin(2 * np.pi * 31 * t))
    n = rng.normal(0, 1, len(t))
    n = np.convolve(n, np.ones(4) / 4, mode='same')
    env = np.minimum(1, t / 0.02) * np.minimum(1, (0.3 - t) / 0.06)
    return (tone + 0.35 * n) * env


def main():
    save('timbre-telefono.wav', timbre(), 0.5)
    save('disco-telefono.wav', disco(), 0.45)
    save('radar-ping.wav', ping(), 0.45)
    save('marcador.wav', marcador(), 0.4)
    print(sorted(p.name for p in OUT.glob('*.wav')))


if __name__ == '__main__':
    main()
