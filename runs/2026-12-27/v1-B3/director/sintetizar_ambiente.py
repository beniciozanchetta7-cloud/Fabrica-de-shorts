#!/usr/bin/env python3
"""Tono de ambiente sintetizado por el proyecto (sin licencia de terceros): zumbido grave suave + soplo filtrado.
Uso: python3 director/sintetizar_ambiente.py  (escribe sfx/tono-ambiente-sintetizado.wav, 60 s, 48 kHz mono)."""
import wave
from pathlib import Path
import numpy as np
RUN = Path(__file__).resolve().parent.parent
SR, DUR = 48000, 60.0
t = np.arange(int(SR * DUR)) / SR
rng = np.random.default_rng(7)
noise = rng.standard_normal(t.size)
k = np.ones(400) / 400                      # pasa-bajos simple: soplo de aire, no siseo
air = np.convolve(noise, k, mode='same') * 6
hum = 0.5 * np.sin(2 * np.pi * 55 * t) + 0.25 * np.sin(2 * np.pi * 110 * t + 0.7)
lfo = 0.8 + 0.2 * np.sin(2 * np.pi * 0.07 * t)
x = (0.35 * hum + 0.65 * air) * lfo
x = x / np.max(np.abs(x)) * 0.5
out = RUN / 'sfx/tono-ambiente-sintetizado.wav'
out.parent.mkdir(parents=True, exist_ok=True)
with wave.open(str(out), 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((x * 32767).astype('<i2').tobytes())
print(out)
