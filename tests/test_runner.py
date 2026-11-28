import json
import os

from config import Config
from runner import (LOG_JSONL, LOG_MD, read_metrics, resume_experiment, run_experiment,
                    stable_summary)
import metrics

CFG = Config(name='prueba', n_agents=10, hands_per_review=10, n_rounds=30, eval_every=10,
             checkpoint_every=10)


def test_run_creates_folder_and_index(tmp_path):
    runs = tmp_path / 'runs'
    s = run_experiment(CFG, runs_dir=str(runs))
    d = runs / s['run_id']
    assert {'config.json', 'metrics.csv', 'summary.json', 'checkpoints'} <= set(os.listdir(d))
    assert Config.load(d / 'config.json') == CFG
    rows = read_metrics(d / 'metrics.csv')
    assert len(rows) == 31 and list(rows[0]) == list(metrics.ROW_FIELDS)
    assert sorted(os.listdir(d / 'checkpoints')) == ['round_00010.json', 'round_00020.json',
                                                     'round_00030.json']
    summary = json.loads((d / 'summary.json').read_text())
    assert summary['regime'] in metrics.REGIMES and summary['conserved']
    assert summary['config_diff']['name'] == 'prueba'
    entry = json.loads((runs / LOG_JSONL).read_text().splitlines()[0])
    assert entry['run_id'] == s['run_id'] and entry['conclusion'] == ''
    assert entry['conclusion_draft'].startswith('BORRADOR')
    md = (runs / LOG_MD).read_text()
    assert s['run_id'] in md and '**Conclusión:** _(pendiente)_' in md and 'BORRADOR' in md
    run_experiment(CFG, runs_dir=str(runs))
    assert len((runs / LOG_JSONL).read_text().splitlines()) == 2  # se añade, no se reescribe


def test_resume_after_interruption_gives_same_result(tmp_path):
    full = run_experiment(CFG, runs_dir=str(tmp_path / 'a'), run_id='r', log=False)
    run_experiment(CFG, runs_dir=str(tmp_path / 'b'), run_id='r', log=False)
    d = tmp_path / 'b' / 'r'
    # Simula una interrupción tras la ronda 10: se borra todo lo posterior
    for name in ('round_00020.json', 'round_00030.json'):
        os.remove(d / 'checkpoints' / name)
    resumed = resume_experiment(d / 'checkpoints' / 'round_00010.json')
    assert stable_summary(resumed) == stable_summary(full)
    assert (d / 'metrics.csv').read_text() == (tmp_path / 'a' / 'r' / 'metrics.csv').read_text()
    assert resumed['resumed_from'] == os.path.join('checkpoints', 'round_00010.json')
    assert 'Reanudación' in (tmp_path / 'b' / LOG_MD).read_text()
