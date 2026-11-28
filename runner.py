"""Registro de experimentos (Parte 3).

Cada ejecución crea `runs/<id>/` con:
  config.json        configuración completa
  metrics.csv        una fila por ronda (columnas: metrics.ROW_FIELDS)
  checkpoints/       round_XXXXX.json cada checkpoint_every rondas y al terminar
  summary.json       régimen, resultados finales, tiempo, commit de git

y añade una línea a `runs/experiments_log.jsonl` (índice para máquinas) y una entrada
a `runs/EXPERIMENTS.md` (índice para personas, con un campo de conclusión a rellenar y
un borrador automático marcado como tal). Ambos índices solo se amplían, nunca se
reescriben, así que lo que se escriba a mano en EXPERIMENTS.md se conserva.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import platform
import subprocess
import time

import metrics
from config import Config
from population import Population

RUNS_DIR = 'runs'
LOG_JSONL = 'experiments_log.jsonl'
LOG_MD = 'EXPERIMENTS.md'
# Campos del resumen que cambian entre ejecuciones idénticas (no forman parte del resultado)
VOLATILE = ('run_id', 'created_at', 'wall_time_s', 'git', 'python', 'run_dir', 'resumed_from')
REPO_DIR = os.path.dirname(os.path.abspath(__file__))


# ------------------------------------------------------------------ utilidades
def git_info():
    """Commit actual y si hay cambios sin confirmar; None si git no está disponible."""
    def git(*args):
        return subprocess.run(['git', *args], cwd=REPO_DIR, capture_output=True, text=True,
                              timeout=10, check=True).stdout.strip()
    try:
        return {'commit': git('rev-parse', 'HEAD'),
                'dirty': bool(git('status', '--porcelain', '--untracked-files=no'))}
    except (OSError, subprocess.SubprocessError):
        return None


def now_iso():
    return dt.datetime.now().isoformat(timespec='seconds')


def new_run_id(config, runs_dir):
    stamp = dt.datetime.now().strftime('%Y%m%d-%H%M%S')
    base = f'{stamp}-{config.name}-{config.digest()}-s{config.seed}'
    run_id, k = base, 1
    while os.path.exists(os.path.join(runs_dir, run_id)):
        k += 1
        run_id = f'{base}-{k}'
    return run_id


def _cell(v):
    return '' if v is None else v


class MetricsWriter:
    """Escribe metrics.csv fila a fila (sobrevive a una interrupción)."""

    def __init__(self, path, rows=()):
        self.fh = open(path, 'w', newline='', encoding='utf-8')
        self.writer = csv.writer(self.fh)
        self.writer.writerow(metrics.ROW_FIELDS)
        for r in rows:
            self.write(r)

    def write(self, row):
        self.writer.writerow([_cell(row[k]) for k in metrics.ROW_FIELDS])
        self.fh.flush()

    def close(self):
        self.fh.close()


def read_metrics(path):
    """Lee metrics.csv como lista de dicts (valores numéricos convertidos)."""
    def conv(v):
        if v == '':
            return None
        for t in (int, float):
            try:
                return t(v)
            except ValueError:
                pass
        return v
    with open(path, newline='', encoding='utf-8') as fh:
        return [{k: conv(v) for k, v in r.items()} for r in csv.DictReader(fh)]


# ------------------------------------------------------------------ resumen
def summarize(pop):
    hist = pop.history
    first, last = hist[0], hist[-1]
    regime, details = pop.regime()
    sizes = [r['size'] for r in hist]
    evals = [r for r in hist if r['mean_exploit'] is not None]
    final = {k: last[k] for k in ('size', 'living_money', 'bank', 'mean_money',
                                  'mean_generation', 'max_generation', 'mean_age',
                                  'diversity', 'labels')}
    final.update({k: last[k] for k in metrics.EVAL_FIELDS})
    return {
        'name': pop.config.name,
        'seed': pop.config.seed,
        'config_digest': pop.config.digest(),
        'config_diff': pop.config.diff(),
        'rounds': pop.round,
        'end_reason': pop.end_reason,
        'survived': pop.end_reason not in ('extinct', 'single_survivor') and last['size'] >= 2,
        'regime': regime,
        'regime_details': details,
        'initial': {k: first[k] for k in ('size', 'living_money', 'diversity',
                                          'mean_exploit', 'mean_nash_dist')},
        'final': final,
        'size_peak': max(sizes),
        'size_min': min(sizes),
        'size_mean': sum(sizes) / len(sizes),
        'total_births': sum(r['births'] for r in hist),
        'total_deaths': sum(r['deaths'] for r in hist),
        'total_culled': sum(r['culled'] for r in hist),
        'total_hands': sum(r['hands'] for r in hist),
        'best_mean_exploit': min((r['mean_exploit'] for r in evals), default=None),
        'conserved': all(r['total_money'] == pop.initial_total for r in hist)
        if pop.config.integer_money else
        all(abs(r['total_money'] - pop.initial_total)
            <= pop.config.conservation_tol * max(1.0, abs(pop.initial_total)) for r in hist),
    }


def _fmt(x, nd=3):
    return '—' if x is None else (f'{x:.{nd}f}' if isinstance(x, float) else str(x))


def draft_conclusion(s):
    """Borrador automático a partir de las cifras del resumen (sin interpretación)."""
    f, i = s['final'], s['initial']
    parts = [f"Régimen «{s['regime']}» ({s['end_reason']}) tras {s['rounds']} rondas.",
             f"Tamaño {i['size']} → {f['size']} (pico {s['size_peak']}, mínimo {s['size_min']}).",
             f"Diversidad {_fmt(i['diversity'])} → {_fmt(f['diversity'])}."]
    if f['mean_exploit'] is not None:
        parts.append(f"Explotabilidad de la estrategia media {_fmt(i['mean_exploit'])} → "
                     f"{_fmt(f['mean_exploit'])} (Nash = 0; heurístico = 0.167).")
        parts.append(f"Estrategia media vs heurístico {_fmt(f['mean_vs_heuristic'])}, "
                     f"vs Nash {_fmt(f['mean_vs_nash'])} fichas/mano.")
    return 'BORRADOR (automático, revisar): ' + ' '.join(parts)


def log_entry(summary, event='run'):
    f = summary['final']
    return {
        'event': event, 'run_id': summary['run_id'], 'date': summary['created_at'],
        'name': summary['name'], 'seed': summary['seed'],
        'config_digest': summary['config_digest'], 'config_diff': summary['config_diff'],
        'git': summary['git'], 'regime': summary['regime'],
        'end_reason': summary['end_reason'], 'rounds': summary['rounds'],
        'final_size': f['size'], 'final_diversity': f['diversity'],
        'final_mean_exploit': f['mean_exploit'], 'final_mean_vs_heuristic': f['mean_vs_heuristic'],
        'final_mean_vs_nash': f['mean_vs_nash'], 'final_mean_nash_dist': f['mean_nash_dist'],
        'conclusion': '', 'conclusion_draft': draft_conclusion(summary),
    }


def append_jsonl(runs_dir, entry):
    with open(os.path.join(runs_dir, LOG_JSONL), 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + '\n')


def append_markdown(runs_dir, text):
    path = os.path.join(runs_dir, LOG_MD)
    new = not os.path.exists(path)
    with open(path, 'a', encoding='utf-8') as fh:
        if new:
            fh.write('# Registro de experimentos\n\nÍndice que crece con cada ejecución '
                     '(`run_experiments.py`). Rellena a mano el campo **Conclusión**; el '
                     '**borrador** es automático y solo resume cifras.\n')
        fh.write(text)


def markdown_entry(summary, event='run'):
    g = summary['git'] or {}
    commit = (g.get('commit') or '')[:10] + (' (con cambios sin confirmar)' if g.get('dirty') else '')
    diff = ', '.join(f'`{k}={v}`' for k, v in summary['config_diff'].items()) or 'configuración base'
    title = 'Reanudación' if event == 'resume' else 'Ejecución'
    return (f"\n## {title} `{summary['run_id']}`\n\n"
            f"- **Fecha:** {summary['created_at']} · **commit:** {commit or '—'} · "
            f"**semilla:** {summary['seed']}\n"
            f"- **Configuración** (`{summary['name']}`, diferencias con la base): {diff}\n"
            f"- **Resultado:** régimen {summary['regime']}, tamaño final {summary['final']['size']}, "
            f"explotabilidad media final {_fmt(summary['final']['mean_exploit'])}\n"
            f"- **Conclusión:** _(pendiente)_\n"
            f"- **Borrador:** {draft_conclusion(summary)}\n")


# ------------------------------------------------------------------ ejecutar
def _drive(pop, run_dir, writer, quiet):
    cfg = pop.config
    ck_dir = os.path.join(run_dir, 'checkpoints')
    os.makedirs(ck_dir, exist_ok=True)

    def on_round(p):
        writer.write(p.history[-1])
        if cfg.checkpoint_every and p.round % cfg.checkpoint_every == 0 and not p.finished:
            p.save_checkpoint(os.path.join(ck_dir, f'round_{p.round:05d}.json'))
        if not quiet and (p.round % max(1, cfg.n_rounds // 10) == 0 or p.finished):
            r = p.history[-1]
            print(f"  ronda {p.round:>5}  tamaño {r['size']:>4}  banco {r['bank']}  "
                  f"diversidad {r['diversity']:.3f}", flush=True)

    t0 = time.perf_counter()
    try:
        pop.run(on_round=on_round)
    finally:
        writer.close()
    elapsed = time.perf_counter() - t0
    pop.save_checkpoint(os.path.join(ck_dir, f'round_{pop.round:05d}.json'))
    return elapsed


def _finish(pop, run_dir, run_id, elapsed, log, resumed_from=None):
    summary = summarize(pop)
    summary.update({'run_id': run_id, 'run_dir': run_dir, 'created_at': now_iso(),
                    'wall_time_s': round(elapsed, 3), 'git': git_info(),
                    'python': platform.python_version(), 'resumed_from': resumed_from})
    with open(os.path.join(run_dir, 'summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write('\n')
    if log:
        event = 'resume' if resumed_from else 'run'
        runs_dir = os.path.dirname(run_dir)
        append_jsonl(runs_dir, log_entry(summary, event))
        append_markdown(runs_dir, markdown_entry(summary, event))
    return summary


def run_experiment(config: Config, runs_dir=RUNS_DIR, run_id=None, log=True, quiet=True):
    """Ejecuta una simulación completa y la registra. Devuelve el resumen."""
    os.makedirs(runs_dir, exist_ok=True)
    run_id = run_id or new_run_id(config, runs_dir)
    run_dir = os.path.join(runs_dir, run_id)
    os.makedirs(run_dir, exist_ok=False)
    config.save(os.path.join(run_dir, 'config.json'))
    pop = Population(config)
    writer = MetricsWriter(os.path.join(run_dir, 'metrics.csv'), pop.history)
    elapsed = _drive(pop, run_dir, writer, quiet)
    return _finish(pop, run_dir, run_id, elapsed, log)


def resume_experiment(checkpoint_path, n_rounds=None, log=True, quiet=True):
    """Reanuda desde un checkpoint de runs/<id>/checkpoints/ en la misma carpeta.
    metrics.csv se reescribe desde el historial del checkpoint, así que las filas
    posteriores a él (de una ejecución interrumpida) se descartan y se recalculan."""
    run_dir = os.path.dirname(os.path.dirname(os.path.abspath(checkpoint_path)))
    pop = Population.load_checkpoint(checkpoint_path, n_rounds=n_rounds)
    pop.config.save(os.path.join(run_dir, 'config.json'))
    writer = MetricsWriter(os.path.join(run_dir, 'metrics.csv'), pop.history)
    elapsed = _drive(pop, run_dir, writer, quiet)
    return _finish(pop, run_dir, os.path.basename(run_dir), elapsed, log,
                   resumed_from=os.path.relpath(checkpoint_path, run_dir))


def stable_summary(summary):
    """Resumen sin los campos que cambian entre ejecuciones idénticas."""
    return {k: v for k, v in summary.items() if k not in VOLATILE}
