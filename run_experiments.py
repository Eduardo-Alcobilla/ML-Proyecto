"""Lanzar y comparar configuraciones de EvoPoker (Parte 3).

Uso:
  python run_experiments.py run --config configs/quick.json [--set sigma=0.1 ...]
  python run_experiments.py resume runs/<id>/checkpoints/round_00050.json [--n-rounds 400]
  python run_experiments.py sweep --base configs/base.json --grid configs/sweep_grid.json \\
                                  --seeds 0 1 2 3 4 [--jobs 4]
  python run_experiments.py sweep --base configs/quick.json --param sigma=0.02,0.1 --seeds 0 1
  python run_experiments.py report runs/<sweep_id>

Un barrido repite cada combinación de la rejilla con cada semilla, guarda cada ejecución
en runs/<sweep_id>-cXX-sN/ y el informe comparativo en runs/<sweep_id>/ (report.md,
report.csv y report.png si matplotlib está instalado). Con --jobs > 1 las ejecuciones
van en paralelo con multiprocessing; el resultado es el mismo que en serie porque cada
ejecución es determinista y solo depende de su configuración.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import itertools
import json
import math
import multiprocessing
import os
import sys

import runner
from config import Config, ConfigError

REPORT_METRICS = (
    # (clave en el resumen, nombre en el informe)
    ('survived', 'supervivencia'),
    ('final.size', 'tamaño final'),
    ('size_mean', 'tamaño medio'),
    ('final.diversity', 'diversidad final'),
    ('final.mean_vs_random', 'media vs aleatorio'),
    ('final.mean_vs_heuristic', 'media vs heurístico'),
    ('final.mean_vs_calling', 'media vs siempre_iguala'),
    ('final.mean_vs_nash', 'media vs Nash'),
    ('final.mean_nash_dist', 'distancia a Nash'),
    ('final.mean_exploit', 'explotabilidad media'),
    ('final.richest_exploit', 'explotabilidad del más rico'),
)


# ------------------------------------------------------------------ utilidades
def parse_value(text):
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text  # texto sin comillas, p. ej. poorest


def parse_assignments(items):
    out = {}
    for item in items or ():
        if '=' not in item:
            raise SystemExit(f'se esperaba clave=valor, no {item!r}')
        k, v = item.split('=', 1)
        out[k.strip()] = parse_value(v)
    return out


def parse_grid(grid_file, params):
    grid = {}
    if grid_file:
        with open(grid_file, encoding='utf-8') as fh:
            grid.update(json.load(fh))
    for item in params or ():
        k, _, vals = item.partition('=')
        grid[k.strip()] = [parse_value(v) for v in vals.split(',')]
    for k, v in grid.items():
        if not isinstance(v, list) or not v:
            raise SystemExit(f'la rejilla de {k!r} debe ser una lista no vacía')
    if not grid:
        raise SystemExit('el barrido necesita --grid o al menos un --param')
    return grid


def load_config(path, overrides=None):
    cfg = Config.load(path) if path else Config()
    return cfg.replace(**overrides) if overrides else cfg


def get_path(d, dotted):
    for part in dotted.split('.'):
        if d is None:
            return None
        d = d.get(part)
    return d


def mean_sd(values):
    vals = [float(v) for v in values if v is not None]
    if not vals:
        return None, None, 0
    m = math.fsum(vals) / len(vals)
    sd = math.sqrt(math.fsum((v - m) ** 2 for v in vals) / (len(vals) - 1)) if len(vals) > 1 else 0.0
    return m, sd, len(vals)


# ------------------------------------------------------------------ barrido
def expand_grid(base, grid, seeds):
    """Lista de (índice de combinación, parámetros, configuración) con todas las semillas."""
    keys = list(grid)
    jobs = []
    for i, combo in enumerate(itertools.product(*(grid[k] for k in keys))):
        params = dict(zip(keys, combo))
        try:
            cfg = base.replace(**params, name=f'c{i:02d}')
        except ConfigError as e:
            raise SystemExit(f'combinación inválida {params}: {e}') from None
        for seed in seeds:
            jobs.append((i, params, cfg.replace(seed=seed)))
    return jobs


def run_job(job):
    """Trabajo de un barrido (función de módulo para que multiprocessing la importe)."""
    config_dict, runs_dir, run_id = job
    return runner.run_experiment(Config.from_dict(config_dict), runs_dir=runs_dir,
                                 run_id=run_id, log=False)


def sweep(base, grid, seeds, runs_dir=runner.RUNS_DIR, jobs=1, sweep_id=None, quiet=False):
    sweep_id = sweep_id or 'sweep-' + dt.datetime.now().strftime('%Y%m%d-%H%M%S')
    sweep_dir = os.path.join(runs_dir, sweep_id)
    os.makedirs(sweep_dir, exist_ok=False)
    plan = expand_grid(base, grid, seeds)
    tasks = [(cfg.to_dict(), runs_dir, f'{sweep_id}-c{i:02d}-s{cfg.seed}') for i, _, cfg in plan]
    with open(os.path.join(sweep_dir, 'sweep.json'), 'w', encoding='utf-8') as fh:
        json.dump({'sweep_id': sweep_id, 'base': base.to_dict(), 'grid': grid, 'seeds': seeds,
                   'runs': [t[2] for t in tasks], 'created_at': runner.now_iso(),
                   'git': runner.git_info()}, fh, ensure_ascii=False, indent=2)
    if not quiet:
        print(f'{sweep_id}: {len(plan) // len(seeds)} configuraciones × {len(seeds)} semillas '
              f'= {len(tasks)} ejecuciones ({jobs} en paralelo)', flush=True)
    if jobs > 1:
        with multiprocessing.get_context('spawn').Pool(jobs) as pool:
            summaries = []
            for k, s in enumerate(pool.imap(run_job, tasks), 1):
                summaries.append(s)
                if not quiet:
                    print(f'  [{k}/{len(tasks)}] {s["run_id"]}: {s["regime"]}', flush=True)
    else:
        summaries = []
        for k, t in enumerate(tasks, 1):
            summaries.append(run_job(t))
            if not quiet:
                print(f'  [{k}/{len(tasks)}] {t[2]}: {summaries[-1]["regime"]}', flush=True)
    # El índice se escribe aquí, en orden, y no desde los procesos hijos.
    for s in summaries:
        runner.append_jsonl(runs_dir, {**runner.log_entry(s), 'sweep_id': sweep_id})
    rows = build_report(plan, summaries, grid)
    write_report(sweep_dir, rows, grid, base, seeds, sweep_id)
    runner.append_markdown(runs_dir, sweep_markdown_entry(sweep_id, base, grid, seeds, rows))
    return sweep_dir, rows, summaries


# ------------------------------------------------------------------ informe
def build_report(plan, summaries, grid):
    groups = {}
    for (i, params, _), s in zip(plan, summaries):
        groups.setdefault(i, (params, []))[1].append(s)
    rows = []
    for i, (params, ss) in sorted(groups.items()):
        row = {'config': f'c{i:02d}', 'params': params, 'n': len(ss),
               'regimes': dict(sorted(_count(s['regime'] for s in ss).items()))}
        for key, _ in REPORT_METRICS:
            row[key] = mean_sd(get_path(s, key) for s in ss)
        rows.append(row)
    return rows


def _count(items):
    out = {}
    for x in items:
        out[x] = out.get(x, 0) + 1
    return out


def _pm(cell, nd=3):
    m, sd, n = cell
    if m is None:
        return '—'
    return f'{m:.{nd}f} ± {sd:.{nd}f}'


def report_table(rows, grid):
    keys = list(grid)
    head = ['config'] + keys + [name for _, name in REPORT_METRICS] + ['regímenes']
    lines = ['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)]
    for r in rows:
        cells = [r['config']] + [str(r['params'][k]) for k in keys]
        for key, _ in REPORT_METRICS:
            cell = r[key]
            nd = 2 if key in ('survived', 'final.size', 'size_mean') else 3
            txt = _pm(cell, nd)
            if cell[2] and cell[2] < r['n']:
                txt += f' (n={cell[2]})'  # p. ej. sin evaluación en las extintas
            cells.append(txt)
        cells.append(', '.join(f'{k}:{v}' for k, v in r['regimes'].items()))
        lines.append('| ' + ' | '.join(cells) + ' |')
    return '\n'.join(lines)


def write_report(sweep_dir, rows, grid, base, seeds, sweep_id):
    with open(os.path.join(sweep_dir, 'report.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        keys = list(grid)
        w.writerow(['config', *keys, 'n', 'regimes'] +
                   [f'{k}_{s}' for k, _ in REPORT_METRICS for s in ('mean', 'sd', 'n')])
        for r in rows:
            w.writerow([r['config'], *[r['params'][k] for k in keys], r['n'],
                        json.dumps(r['regimes'], ensure_ascii=False)] +
                       ['' if v is None else v for k, _ in REPORT_METRICS for v in r[k]])
    plot_note = ''
    try:
        import analysis
        png = analysis.plot_sweep(rows, grid, os.path.join(sweep_dir, 'report.png'))
        plot_note = f'\n![Comparativa](report.png)\n' if png else \
            '\n_(matplotlib no está instalado: solo tabla de texto)_\n'
    except Exception as e:  # la gráfica es opcional: nunca rompe el barrido
        plot_note = f'\n_(no se pudo generar la gráfica: {e})_\n'
    text = (f'# Barrido `{sweep_id}`\n\n'
            f'- Rejilla: {json.dumps(grid, ensure_ascii=False)}\n'
            f'- Semillas: {seeds}\n'
            f'- Base (diferencias con Config()): {json.dumps(base.diff(), ensure_ascii=False)}\n\n'
            'Media ± desviación típica entre semillas de los valores al final de cada '
            'ejecución. Rendimiento en fichas por mano de la estrategia media de la '
            'población (paired_match, semillas de evaluación propias). Explotabilidad '
            'exacta: 0 en Nash, 0,167 el heurístico, 0,458 el aleatorio uniforme.\n\n'
            + report_table(rows, grid) + '\n' + plot_note)
    with open(os.path.join(sweep_dir, 'report.md'), 'w', encoding='utf-8') as fh:
        fh.write(text)
    return text


def sweep_markdown_entry(sweep_id, base, grid, seeds, rows):
    return (f"\n## Barrido `{sweep_id}`\n\n"
            f"- **Fecha:** {runner.now_iso()} · **semillas:** {seeds}\n"
            f"- **Rejilla:** {json.dumps(grid, ensure_ascii=False)} · **base:** "
            f"{json.dumps(base.diff(), ensure_ascii=False) or 'Config()'}\n"
            f"- **Informe:** [`{sweep_id}/report.md`]({sweep_id}/report.md) · cada "
            f"ejecución tiene su línea en `{runner.LOG_JSONL}`\n"
            f"- **Conclusión:** _(pendiente)_\n"
            f"- **Borrador:** BORRADOR (automático, revisar): {sweep_draft(rows)}\n")


def sweep_draft(rows):
    surv = [(r['config'], r['survived'][0]) for r in rows]
    ex = [(r['config'], r['final.mean_exploit'][0]) for r in rows if r['final.mean_exploit'][0] is not None]
    parts = [f'supervivencia media {math.fsum(v for _, v in surv) / len(surv):.2f}']
    if ex:
        best = min(ex, key=lambda t: t[1])
        worst = max(ex, key=lambda t: t[1])
        parts.append(f'explotabilidad media final entre {best[1]:.3f} ({best[0]}) y '
                     f'{worst[1]:.3f} ({worst[0]})')
    return '; '.join(parts) + '.'


def report_from_dir(sweep_dir):
    """Regenera el informe de un barrido a partir de los summary.json guardados."""
    with open(os.path.join(sweep_dir, 'sweep.json'), encoding='utf-8') as fh:
        meta = json.load(fh)
    runs_dir = os.path.dirname(os.path.abspath(sweep_dir))
    base = Config.from_dict(meta['base'])
    plan = expand_grid(base, meta['grid'], meta['seeds'])
    summaries = []
    for run_id in meta['runs']:
        with open(os.path.join(runs_dir, run_id, 'summary.json'), encoding='utf-8') as fh:
            summaries.append(json.load(fh))
    rows = build_report(plan, summaries, meta['grid'])
    return write_report(sweep_dir, rows, meta['grid'], base, meta['seeds'], meta['sweep_id'])


# ------------------------------------------------------------------ CLI
def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)

    r = sub.add_parser('run', help='una ejecución desde un JSON de configuración')
    r.add_argument('--config', help='JSON de configuración (por defecto, Config())')
    r.add_argument('--set', nargs='*', metavar='CLAVE=VALOR', help='cambios sobre la configuración')
    r.add_argument('--runs-dir', default=runner.RUNS_DIR)
    r.add_argument('--quiet', action='store_true')

    rs = sub.add_parser('resume', help='reanudar desde un checkpoint')
    rs.add_argument('checkpoint')
    rs.add_argument('--n-rounds', type=int, help='alargar hasta este número de rondas')
    rs.add_argument('--quiet', action='store_true')

    sw = sub.add_parser('sweep', help='barrido de una rejilla con varias semillas')
    sw.add_argument('--base', help='JSON de la configuración base')
    sw.add_argument('--grid', help='JSON {parámetro: [valores]}')
    sw.add_argument('--param', nargs='*', metavar='CLAVE=V1,V2', help='rejilla en línea')
    g = sw.add_mutually_exclusive_group()
    g.add_argument('--seeds', nargs='+', type=int)
    g.add_argument('--n-seeds', type=int, default=3)
    sw.add_argument('--jobs', type=int, default=1)
    sw.add_argument('--sweep-id')
    sw.add_argument('--runs-dir', default=runner.RUNS_DIR)

    rp = sub.add_parser('report', help='regenerar el informe de un barrido')
    rp.add_argument('sweep_dir')

    a = p.parse_args(argv)
    try:
        if a.cmd == 'run':
            cfg = load_config(a.config, parse_assignments(a.set))
            s = runner.run_experiment(cfg, runs_dir=a.runs_dir, quiet=a.quiet)
            print(f"\n{s['run_id']}: {s['regime']} ({s['end_reason']}), tamaño final "
                  f"{s['final']['size']}, {s['wall_time_s']} s -> {s['run_dir']}")
        elif a.cmd == 'resume':
            s = runner.resume_experiment(a.checkpoint, n_rounds=a.n_rounds, quiet=a.quiet)
            print(f"\n{s['run_id']} reanudada: {s['regime']} ({s['end_reason']}), "
                  f"ronda {s['rounds']}")
        elif a.cmd == 'sweep':
            base = load_config(a.base)
            seeds = a.seeds if a.seeds is not None else list(range(a.n_seeds))
            grid = parse_grid(a.grid, a.param)
            sweep_dir, rows, _ = sweep(base, grid, seeds, a.runs_dir, a.jobs, a.sweep_id)
            print('\n' + report_table(rows, grid))
            print(f'\nInforme: {os.path.join(sweep_dir, "report.md")}')
        elif a.cmd == 'report':
            print(report_from_dir(a.sweep_dir))
    except ConfigError as e:
        print(f'Configuración inválida: {e}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
