"""Genera los datos precalculados de la demo web (web/data/*.json) con el código real.

    python tools/generar_datos_web.py            # todo
    python tools/generar_datos_web.py paridad    # solo algunas partes

Cada archivo incluye un bloque "origen" con la configuración, las semillas y el commit.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'web', 'data')
sys.path[:0] = [ROOT, os.path.join(ROOT, 'web', 'py')]
MAX_BYTES = 400 * 1024


def commit():
    try:
        return subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=ROOT, capture_output=True,
                              text=True, check=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def write(name, payload):
    os.makedirs(DATA, exist_ok=True)
    payload = {'origen': {'generado_por': 'tools/generar_datos_web.py', 'commit': commit(),
                          'python': sys.version.split()[0]}, **payload}
    text = json.dumps(payload, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    if len(text.encode()) > MAX_BYTES:
        raise SystemExit(f'{name}: {len(text) // 1024} KB supera el límite de 400 KB')
    with open(os.path.join(DATA, name), 'w', encoding='utf-8') as fh:
        fh.write(text + '\n')
    print(f'  web/data/{name}: {len(text) / 1024:.1f} KB')


def paridad():
    import adapter
    write('paridad.json', adapter.parity())


PARTES = {'paridad': paridad}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('partes', nargs='*', choices=sorted(PARTES), help='por defecto, todas')
    a = p.parse_args(argv)
    for name in a.partes or PARTES:
        print(f'{name}...')
        PARTES[name]()
    return 0


if __name__ == '__main__':
    sys.exit(main())
