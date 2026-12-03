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
    return adapter.parity()


def proyecto():
    """Partes, ramas y autores, leídos de la tabla «Reparto del trabajo» del README."""
    import re
    text = open(os.path.join(ROOT, 'README.md'), encoding='utf-8').read()
    section = text.split('## Reparto del trabajo', 1)[1].split('\n## ', 1)[0]
    partes = []
    for line in section.splitlines():
        m = re.match(r'\|\s*(\d+)\.\s*(.+?)\s*\|\s*`([^`]+)`\s*\|\s*(.+?)\s*\|', line)
        if m:
            partes.append({'numero': int(m.group(1)), 'nombre': m.group(2), 'rama': m.group(3),
                           'autor': m.group(4)})
    if len(partes) != 4:
        raise SystemExit(f'README: se esperaban 4 partes en «Reparto del trabajo», hay {len(partes)}')
    return {'partes': partes, 'repositorio': 'https://github.com/Eduardo-Alcobilla/ML-Proyecto'}


ENTORNO_PARES, ENTORNO_SEMILLA = 5000, 42


def entorno():
    """Rivales de referencia (12 probabilidades y explotabilidad exacta) y matriz de duelos
    con paired_match (5000 parejas de manos, semilla 42)."""
    import adapter
    keys = list(adapter.RIVALS)
    matriz = [[adapter.duel(a, b, ENTORNO_PARES, ENTORNO_SEMILLA)['mean_a'] for b in keys] for a in keys]
    return {'rivales': adapter.rivals(), 'claves': keys,
            'duelos': {'n_pairs': ENTORNO_PARES, 'seed': ENTORNO_SEMILLA, 'matriz_mean_a': matriz}}


# parte -> (archivo, función que devuelve el contenido sin el bloque «origen»)
PARTES = {'paridad': ('paridad.json', paridad), 'proyecto': ('proyecto.json', proyecto),
          'entorno': ('entorno.json', entorno)}


def load(name):
    """Lee web/data/<name> sin el bloque «origen» (para comparar con lo que produce el código)."""
    with open(os.path.join(DATA, name), encoding='utf-8') as fh:
        data = json.load(fh)
    data.pop('origen', None)
    return data


def normalize(payload):
    """El contenido tal y como queda al escribirlo y leerlo en JSON."""
    return json.loads(json.dumps(payload, allow_nan=False))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('partes', nargs='*', choices=sorted(PARTES), help='por defecto, todas')
    a = p.parse_args(argv)
    for name in a.partes or PARTES:
        print(f'{name}...')
        filename, build = PARTES[name]
        write(filename, build())
    return 0


if __name__ == '__main__':
    sys.exit(main())
