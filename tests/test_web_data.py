"""Los datos precalculados de la web (web/data/*.json) coinciden con lo que produce el código.

Si un test falla tras cambiar el código, regenera los datos:
    python tools/build_web.py && python tools/generar_datos_web.py
"""
import importlib.util
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_PY = os.path.join(ROOT, 'web', 'py')


@pytest.fixture(scope='module')
def gen():
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import build_web
    build_web.build()
    if WEB_PY not in sys.path:
        sys.path.insert(0, WEB_PY)
    spec = importlib.util.spec_from_file_location('generar_datos_web',
                                                  os.path.join(ROOT, 'tools', 'generar_datos_web.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_todos_los_archivos_existen_y_caben(gen):
    for filename, _ in gen.PARTES.values():
        path = os.path.join(gen.DATA, filename)
        assert os.path.exists(path), f'falta web/data/{filename}'
        assert os.path.getsize(path) <= gen.MAX_BYTES


def test_origen_documentado(gen):
    import json
    for filename, _ in gen.PARTES.values():
        with open(os.path.join(gen.DATA, filename), encoding='utf-8') as fh:
            origen = json.load(fh)['origen']
        assert origen['generado_por'] == 'tools/generar_datos_web.py'


@pytest.mark.parametrize('parte', ['proyecto', 'entorno'])
def test_datos_coinciden_con_el_codigo(gen, parte):
    filename, build = gen.PARTES[parte]
    assert gen.load(filename) == gen.normalize(build())


def test_entorno_rivales_y_matriz(gen):
    import adapter
    data = gen.load('entorno.json')
    assert [r['key'] for r in data['rivales']] == list(adapter.RIVALS) == data['claves']
    nash = next(r for r in data['rivales'] if r['key'] == 'nash')
    assert abs(nash['exploitability']) < 1e-12
    m = data['duelos']['matriz_mean_a']
    assert len(m) == 4 and all(len(row) == 4 for row in m)
