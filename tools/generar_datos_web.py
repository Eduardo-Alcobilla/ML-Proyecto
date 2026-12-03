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


# ------------------------------------------------------------------ Parte 4 (evaluación)
EVAL_CONFIG = 'configs/evaluacion.json'
EVAL_SEMILLAS = 5          # como `python evaluar.py` (semillas 100..104)
EVAL_CADA = 20             # evaluar.serie_explotabilidad(cada=20)


def _f(x):
    """float para JSON (NaN -> None)."""
    x = float(x)
    return None if x != x else x


def _leer_csv(path):
    import csv
    with open(path, newline='', encoding='utf-8') as fh:
        return list(csv.DictReader(fh))


def eval_control(cfg, n=EVAL_SEMILLAS):
    """Series de explotabilidad con selección y con el control para n semillas, con
    evaluar.serie_explotabilidad, y el mismo resumen que evaluar.comparar_con_control."""
    import numpy as np
    import evaluar
    from control import PoblacionControl
    from population import Population
    out = {}
    for key, clase, etiqueta in (('control', PoblacionControl, 'control (sin selección)'),
                                 ('seleccion', Population, 'selección por riqueza')):
        series, rondas = [], None
        for s in range(100, 100 + n):
            r, v = evaluar.serie_explotabilidad(cfg.replace(seed=s), clase, cada=EVAL_CADA)
            series.append({'semilla': s, 'rondas': list(r), 'valores': [_f(x) for x in v]})
            rondas = rondas if rondas and len(rondas) >= len(r) else r
        S = np.full((n, len(rondas)), np.nan)
        for i, se in enumerate(series):
            S[i, :len(se['valores'])] = [np.nan if x is None else x for x in se['valores']]
        final = np.array([np.nan if se['valores'][-1] is None else se['valores'][-1] for se in series])
        out[key] = {'etiqueta': etiqueta, 'inicial': _f(S[:, 0].mean()),
                    'final_media': _f(np.nanmean(final)), 'final_desv': _f(np.nanstd(final)),
                    'semillas': n, 'rondas': list(rondas),
                    'media': [_f(x) for x in np.nanmean(S, 0)], 'desv': [_f(x) for x in np.nanstd(S, 0)],
                    'series': series}
    return out


def evaluacion():
    """Resultados de la Parte 4 con el código de evaluar.py, errores.py y metrics.py:
    control sin selección (5 semillas), simulación detallada, evaluación final con IC,
    diferencias con Nash por estado y explotabilidad según el asiento del explotador."""
    import tempfile
    import evaluar
    import errores
    import metrics
    from config import Config
    cfg = Config.load(os.path.join(ROOT, EVAL_CONFIG))
    resumen = {k: cfg.to_dict()[k] for k in ('n_agents', 'n_rounds', 'initial_strategy', 'initial_money',
                                             'divide_threshold', 'sigma', 'hands_per_review',
                                             'population_policy', 'max_population', 'seed')}
    control = eval_control(cfg)

    pob, registro, hist, _ = evaluar.simular(cfg)
    with tempfile.TemporaryDirectory() as tmp:  # evaluacion_final escribe un CSV: se lee de vuelta
        ruta = os.path.join(tmp, 'evaluacion_final.csv')
        evaluar.evaluacion_final(pob, ruta)
        final = [{'rival': r['rival'], 'media': float(r['media']), 'ic_inf': float(r['ic_inf']),
                  'ic_sup': float(r['ic_sup']), 'agentes': int(r['agentes']),
                  'exacta_agente_mas_rico': float(r['exacta_agente_mas_rico'])} for r in _leer_csv(ruta)]
    filas = registro.filas
    simulacion = {
        'pasos': [r['paso'] for r in filas], 'n': [r['n'] for r in filas],
        'diversidad': [_f(r['diversidad']) for r in filas],
        'distancia_nash': [_f(r['distancia_ref']) for r in filas],
        'explotabilidad': [_f(r['extra'].get('explotabilidad', float('nan'))) for r in filas],
        'vs_rivales': {nombre: {'pasos': list(hist.pasos), 'media': [_f(x['media']) for x in rs],
                                'lo': [_f(x['lo']) for x in rs], 'hi': [_f(x['hi']) for x in rs]}
                       for nombre, rs in hist.resultados.items()},
        'final': {'agentes': len(pob.agents), 'fin': pob.end_reason, 'regimen': pob.regime()[0],
                  'rondas': pob.round, 'dinero_inicial': pob.initial_total, 'dinero_final': pob.total_money(),
                  'conservado': all(r['total_money'] == pob.initial_total for r in pob.history),
                  'generacion_max': max((a.generation for a in pob.agents), default=None),
                  'explotabilidad_media': _f(sum(metrics.exploitability(a.strategy) for a in pob.agents)
                                             / max(1, len(pob.agents)))},
    }
    dif = errores.diferencias_con_nash(pob.agents)
    a0, a1 = errores.explotabilidad_por_asiento_media(pob.agents)
    errs = {'diferencias': [[c, h, _f(v)] for (c, h), v in dif.items()],
            'mas_alejados': [[c, h, _f(v)] for (c, h), v in errores.estados_mas_alejados(dif)],
            'explotabilidad_asiento': [_f(a0), _f(a1)]}
    return {'config': resumen, 'config_archivo': EVAL_CONFIG,
            'control': {'semillas': list(range(100, 100 + EVAL_SEMILLAS)), 'cada': EVAL_CADA,
                        'config': resumen, 'condiciones': control},
            'simulacion': simulacion, 'evaluacion_final': final, 'errores': errs}


# parte -> (archivo, función que devuelve el contenido sin el bloque «origen»)
PARTES = {'paridad': ('paridad.json', paridad), 'proyecto': ('proyecto.json', proyecto),
          'entorno': ('entorno.json', entorno), 'evaluacion': ('evaluacion.json', evaluacion)}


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
