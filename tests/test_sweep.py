import json
import os

import pytest

import runner
from config import Config
from run_experiments import expand_grid, main, mean_sd, parse_grid, report_from_dir, sweep

BASE = Config(name='b', n_agents=8, hands_per_review=6, n_rounds=12, eval_every=6,
              eval_pairs=30, checkpoint_every=0)
GRID = {'divide_threshold': [30, 50], 'sigma': [0.02, 0.1]}


def test_expand_grid():
    plan = expand_grid(BASE, GRID, [0, 1, 2])
    assert len(plan) == 4 * 3
    assert {(p['divide_threshold'], p['sigma']) for _, p, _ in plan} == \
        {(30, 0.02), (30, 0.1), (50, 0.02), (50, 0.1)}
    assert all(cfg.seed in (0, 1, 2) and cfg.name == f'c{i:02d}' for i, _, cfg in plan)
    with pytest.raises(SystemExit, match='inválida'):
        expand_grid(BASE, {'divide_threshold': [3]}, [0])


def test_parse_grid_inline_and_file(tmp_path):
    f = tmp_path / 'g.json'
    f.write_text(json.dumps({'sigma': [0.1]}))
    assert parse_grid(str(f), ['hands_per_review=10,20', 'cap_policy=poorest,random']) == \
        {'sigma': [0.1], 'hands_per_review': [10, 20], 'cap_policy': ['poorest', 'random']}


def test_mean_sd():
    assert mean_sd([1, 2, 3]) == (2.0, 1.0, 3)
    assert mean_sd([None, 4]) == (4.0, 0.0, 1)
    assert mean_sd([None]) == (None, None, 0)


def test_sweep_serial_equals_parallel(tmp_path):
    _, rows_s, sums_s = sweep(BASE, GRID, [0, 1], str(tmp_path / 's'), jobs=1,
                              sweep_id='sw', quiet=True)
    _, rows_p, sums_p = sweep(BASE, GRID, [0, 1], str(tmp_path / 'p'), jobs=2,
                              sweep_id='sw', quiet=True)
    assert [runner.stable_summary(s) for s in sums_s] == [runner.stable_summary(s) for s in sums_p]
    assert rows_s == rows_p
    for d in ('s', 'p'):
        a = (tmp_path / 's' / 'sw-c01-s1' / 'metrics.csv').read_text()
        assert a == (tmp_path / d / 'sw-c01-s1' / 'metrics.csv').read_text()


def test_sweep_outputs_and_report(tmp_path):
    runs = tmp_path / 'runs'
    sweep_dir, rows, _ = sweep(BASE, GRID, [0, 1], str(runs), sweep_id='sw', quiet=True)
    assert len(rows) == 4 and all(r['n'] == 2 for r in rows)
    assert {'report.md', 'report.csv', 'sweep.json'} <= set(os.listdir(sweep_dir))
    md = (runs / 'sw' / 'report.md').read_text()
    assert '| c00 |' in md and 'explotabilidad media' in md and '±' in md
    log = (runs / runner.LOG_JSONL).read_text().splitlines()
    assert len(log) == 8 and all(json.loads(x)['sweep_id'] == 'sw' for x in log)
    assert 'Barrido `sw`' in (runs / runner.LOG_MD).read_text()
    assert report_from_dir(str(sweep_dir)) == md  # el informe se regenera igual


def test_cli_run_and_resume(tmp_path, capsys):
    cfg_path = tmp_path / 'c.json'
    BASE.replace(checkpoint_every=6).save(cfg_path)
    runs = tmp_path / 'runs'
    assert main(['run', '--config', str(cfg_path), '--set', 'sigma=0.1', '--runs-dir', str(runs),
                 '--quiet']) == 0
    (run_id,) = [d for d in os.listdir(runs) if os.path.isdir(runs / d)]
    assert Config.load(runs / run_id / 'config.json').sigma == 0.1
    ck = runs / run_id / 'checkpoints' / 'round_00006.json'
    assert main(['resume', str(ck), '--quiet']) == 0
    assert main(['run', '--set', 'divide_threshold=1', '--runs-dir', str(runs)]) == 2
    assert 'inválida' in capsys.readouterr().err
