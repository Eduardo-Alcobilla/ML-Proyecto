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
        assert filename.endswith('.json')
        path = os.path.join(gen.DATA, filename)
        assert os.path.exists(path), f'falta web/data/{filename}'
        assert os.path.getsize(path) <= gen.MAX_BYTES


def test_origen_documentado(gen):
    import json
    for filename, _ in gen.PARTES.values():
        with open(os.path.join(gen.DATA, filename), encoding='utf-8') as fh:
            origen = json.load(fh)['origen']
        assert origen['generado_por'] == 'tools/generar_datos_web.py'


def _same(a, b, tol=1e-9):
    """Igualdad exacta salvo en los decimales (tolerancia relativa): las sumas de floats
    cambian en el último bit entre versiones de Python (3.12+ suma con compensación)."""
    if isinstance(a, float) or isinstance(b, float):
        return isinstance(a, (int, float)) and isinstance(b, (int, float)) and \
            abs(a - b) <= tol * max(1.0, abs(a), abs(b))
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(_same(a[k], b[k], tol) for k in a)
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(_same(x, y, tol) for x, y in zip(a, b))
    return a == b


@pytest.mark.parametrize('parte', ['proyecto', 'entorno'])
def test_datos_coinciden_con_el_codigo(gen, parte):
    filename, build = gen.PARTES[parte]
    assert _same(gen.load(filename), gen.normalize(build()))


def test_same_detecta_cambios():
    assert _same({'a': [1.0, 'x']}, {'a': [1.0 + 1e-15, 'x']})
    assert not _same({'a': [1.0]}, {'a': [1.001]})
    assert not _same({'a': 'x'}, {'a': 'y'})


def test_entorno_rivales_y_matriz(gen):
    import adapter
    data = gen.load('entorno.json')
    assert [r['key'] for r in data['rivales']] == list(adapter.RIVALS) == data['claves']
    nash = next(r for r in data['rivales'] if r['key'] == 'nash')
    assert abs(nash['exploitability']) < 1e-12
    m = data['duelos']['matriz_mean_a']
    assert len(m) == 4 and all(len(row) == 4 for row in m)


# ------------------------------------------------------------------ Parte 4 (evaluacion.json)
# Regenerar evaluacion.json cuesta ~50 s; aquí se compara con los CSV que deja `python evaluar.py`
# en resultados/ y se repite una de las series con el código.
def _csv(name):
    import csv
    with open(os.path.join(ROOT, 'resultados', name), newline='', encoding='utf-8') as fh:
        return list(csv.DictReader(fh))


def _close(a, b, tol=1e-9):
    return abs(float(a) - float(b)) <= tol * max(1.0, abs(float(a)), abs(float(b)))


@pytest.fixture(scope='module')
def ev(gen):
    pytest.importorskip('numpy')
    pytest.importorskip('matplotlib')
    return gen.load('evaluacion.json')


def test_evaluacion_control_coincide_con_resultados(ev):
    rows = {r['condicion']: r for r in _csv('control.csv')}
    for key in ('seleccion', 'control'):
        c = ev['control']['condiciones'][key]
        row = rows[c['etiqueta']]
        for k in ('inicial', 'final_media', 'final_desv'):
            assert _close(c[k], row[k]), (key, k)
        assert int(row['semillas']) == c['semillas'] == len(c['series'])


def test_evaluacion_resumen_sale_de_las_series(ev):
    import numpy as np
    for c in ev['control']['condiciones'].values():
        final = np.array([np.nan if s['valores'][-1] is None else s['valores'][-1] for s in c['series']])
        assert _close(np.nanmean(final), c['final_media']) and _close(np.nanstd(final), c['final_desv'])
        assert _close(np.mean([s['valores'][0] for s in c['series']]), c['inicial'])


def test_evaluacion_una_serie_se_reproduce(gen, ev):
    import evaluar
    from config import Config
    from population import Population
    cfg = Config.load(os.path.join(ROOT, gen.EVAL_CONFIG))
    stored = ev['control']['condiciones']['seleccion']['series'][0]
    rondas, valores = evaluar.serie_explotabilidad(cfg.replace(seed=stored['semilla']), Population,
                                                   cada=ev['control']['cada'])
    assert list(rondas) == stored['rondas']
    assert all(_close(a, b) for a, b in zip(valores, stored['valores']))


def test_evaluacion_final_coincide_con_resultados(ev):
    rows = _csv('evaluacion_final.csv')
    assert [r['rival'] for r in rows] == [r['rival'] for r in ev['evaluacion_final']]
    for row, mine in zip(rows, ev['evaluacion_final']):
        for k in ('media', 'ic_inf', 'ic_sup', 'exacta_agente_mas_rico'):
            assert _close(row[k], mine[k]), (row['rival'], k)


def test_evaluacion_curvas_coinciden_con_resultados(ev):
    sim = ev['simulacion']
    rows = _csv('poblacion.csv')
    assert [int(r['paso']) for r in rows] == sim['pasos']
    for k_csv, k in (('explotabilidad', 'explotabilidad'), ('diversidad', 'diversidad'),
                     ('distancia_ref', 'distancia_nash'), ('n', 'n')):
        assert all(_close(r[k_csv], x) for r, x in zip(rows, sim[k])), k
    for r in _csv('evaluacion.csv'):
        s = sim['vs_rivales'][r['baseline']]
        i = s['pasos'].index(int(r['paso']))
        assert _close(r['media'], s['media'][i]) and _close(r['lo'], s['lo'][i]) and _close(r['hi'], s['hi'][i])


def test_evaluacion_honesta(ev):
    """Los números que cuenta la web: la selección baja la explotabilidad, el control no, y
    nadie llega a Nash."""
    c = ev['control']['condiciones']
    assert c['seleccion']['final_media'] < c['seleccion']['inicial'] - 0.1
    assert c['control']['final_media'] > c['control']['inicial'] - 0.05
    assert c['seleccion']['final_media'] > 0.1
    assert ev['simulacion']['final']['conservado']
