#!/usr/bin/env python3
"""Tiempos por palabra del TEXTO EXACTO aprobado, usando Whisper local solo para medir tiempos.
Las palabras salen del guion (nunca de la transcripción); Whisper aporta los tiempos.
Las palabras sin pareja se interpolan entre vecinas."""
import difflib, re, sys, unicodedata
from pathlib import Path

def norm(w):
    w = unicodedata.normalize('NFD', w.lower())
    return re.sub(r'[^a-z0-9ñ]', '', ''.join(c for c in w if unicodedata.category(c) != 'Mn'))

def alinear(audio, texto, modelo='small'):
    import whisper
    m = whisper.load_model(modelo, device='cpu')
    r = m.transcribe(str(audio), language='es', word_timestamps=True, fp16=False, verbose=False, initial_prompt=texto)
    asr = [w for s in r['segments'] for w in s.get('words', []) if w['end'] > w['start']]
    script = texto.split()
    a, b = [norm(w) for w in script], [norm(w['word']) for w in asr]
    times = [None] * len(script)
    for blk in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            w = asr[blk.b + k]; times[blk.a + k] = (w['start'], w['end'])
    known = [i for i, t in enumerate(times) if t]
    if not known: raise RuntimeError('Whisper no reconoció el audio')
    for i, t in enumerate(times):
        if t: continue
        prev = max([k for k in known if k < i], default=None); nxt = min([k for k in known if k > i], default=None)
        s = times[prev][1] if prev is not None else 0.0
        e = times[nxt][0] if nxt is not None else times[prev][1] + 0.4
        n0 = prev if prev is not None else -1; n1 = nxt if nxt is not None else len(script)
        span = (e - s) / (n1 - n0 - 1 or 1); j = i - n0 - 1
        times[i] = (s + span * j, s + span * (j + 1))
    return [{'word': w, 'start': round(t[0], 3), 'end': round(t[1], 3), 'matched': i in known} for i, (w, t) in enumerate(zip(script, times))]

if __name__ == '__main__':
    import json
    print(json.dumps(alinear(sys.argv[1], Path(sys.argv[2]).read_text(encoding='utf8')), ensure_ascii=False, indent=1))
