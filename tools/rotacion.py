#!/usr/bin/env python3
"""Elige los 2 estilos de la noche entre los habilitados, sin repetir un estilo más de 2 noches seguidas.
Uso: rotacion.py [--fecha AAAA-MM-DD] [--registrar]
Historial: runs/historial-estilos.json  ([{"fecha": ..., "estilos": [...]}, ...])"""
import json, sys, datetime
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
cfg = json.loads((ROOT / 'config/estilos-habilitados.json').read_text())
hab = [k for k, v in cfg['estilos'].items() if v.get('estado') == 'habilitado']
n = cfg['regla_noche']['videos_por_noche']
tope = cfg['regla_noche']['max_noches_seguidas_mismo_estilo']
hist_p = ROOT / 'runs/historial-estilos.json'
hist = json.loads(hist_p.read_text()) if hist_p.exists() else []
fecha = sys.argv[sys.argv.index('--fecha') + 1] if '--fecha' in sys.argv else datetime.date.today().isoformat()
hist = [h for h in hist if h['fecha'] != fecha]

def racha(e):
    r = 0
    for h in reversed(hist):
        if e in h['estilos']: r += 1
        else: break
    return r

def ultima(e):
    for i, h in enumerate(reversed(hist)):
        if e in h['estilos']: return i
    return 10**6

libres = [e for e in hab if racha(e) < tope]
# primero los que hace más que no salen; empate: orden de la rotación sugerida
orden = sorted(libres, key=lambda e: (-ultima(e), hab.index(e)))
elegidos = orden[:n]
if len(elegidos) < n:  # menos estilos habilitados que videos: se repite el que menos racha tiene
    elegidos += sorted(hab, key=racha)[: n - len(elegidos)]
print(json.dumps({'fecha': fecha, 'estilos': elegidos, 'habilitados': hab}))
if '--registrar' in sys.argv:
    hist.append({'fecha': fecha, 'estilos': elegidos})
    hist_p.write_text(json.dumps(hist, ensure_ascii=False, indent=1))
