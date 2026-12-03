"""Empaqueta el código Python real del proyecto para la demo web (Pyodide).

Copia a web/py/ los módulos que funcionan solo con la biblioteca estándar (sin numpy,
matplotlib ni subprocess) y escribe web/py/manifest.json con el nombre, el tamaño y el
sha256 de cada archivo. La web descarga exactamente esos archivos y los ejecuta en el
navegador: no hay una segunda implementación en JavaScript.

Las copias son artefactos generados (están en .gitignore). Solo web/py/adapter.py, el puente
entre la web y el código, vive en el repositorio. Uso:

    python tools/build_web.py           # copia y escribe el manifiesto
    python tools/build_web.py --check   # solo comprueba que las copias están al día
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_PY = os.path.join(ROOT, 'web', 'py')
MODULES = ('environment', 'baselines', 'agent', 'config', 'population', 'metrics', 'control')
ADAPTER = 'adapter'
# Biblioteca estándar que usan los módulos y que Pyodide incluye. Cualquier otra importación
# (numpy, matplotlib, subprocess...) hace fallar el build, así que no se cuela nada que no
# funcione en el navegador.
STDLIB_OK = {'__future__', 'contextlib', 'dataclasses', 'hashlib', 'itertools', 'json', 'math',
             'os', 'random', 'collections', 'typing', 'functools', 'time'}


def imports_of(path):
    with open(path, encoding='utf-8') as fh:
        tree = ast.parse(fh.read(), filename=path)
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split('.')[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split('.')[0])
    return names


def check_imports(name, path, allowed_project):
    bad = imports_of(path) - STDLIB_OK - set(allowed_project)
    if bad:
        raise SystemExit(f'{name}.py importa {sorted(bad)}: no se puede ejecutar en la web '
                         '(solo biblioteca estándar y los módulos de MODULES)')


def sha256(path):
    with open(path, 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def build(check_only=False):
    os.makedirs(WEB_PY, exist_ok=True)
    files, stale = [], []
    for name in MODULES:
        src = os.path.join(ROOT, f'{name}.py')
        check_imports(name, src, MODULES)
        dst = os.path.join(WEB_PY, f'{name}.py')
        with open(src, 'rb') as fh:
            data = fh.read()
        if not os.path.exists(dst) or open(dst, 'rb').read() != data:
            stale.append(name)
            if not check_only:
                with open(dst, 'wb') as fh:
                    fh.write(data)
        files.append({'name': f'{name}.py', 'bytes': len(data),
                      'sha256': hashlib.sha256(data).hexdigest()})
    adapter = os.path.join(WEB_PY, f'{ADAPTER}.py')
    if os.path.exists(adapter):  # el puente con la web (versionado, no se copia)
        check_imports(ADAPTER, adapter, MODULES)
        files.append({'name': f'{ADAPTER}.py', 'bytes': os.path.getsize(adapter),
                      'sha256': sha256(adapter)})
    manifest = {'modules': [f['name'] for f in files], 'files': files, 'entry': ADAPTER}
    if check_only:
        if stale:
            raise SystemExit(f'copias desactualizadas en web/py: {stale}; ejecuta tools/build_web.py')
        return manifest
    with open(os.path.join(WEB_PY, 'manifest.json'), 'w', encoding='utf-8') as fh:
        json.dump(manifest, fh, indent=2)
        fh.write('\n')
    return manifest


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--check', action='store_true')
    a = p.parse_args(argv)
    m = build(check_only=a.check)
    total = sum(f['bytes'] for f in m['files'])
    print(f"web/py: {len(m['files'])} archivos, {total / 1024:.1f} KB "
          f"({'comprobado' if a.check else 'actualizado'})")
    return 0


if __name__ == '__main__':
    sys.exit(main())
