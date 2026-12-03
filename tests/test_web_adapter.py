"""La web ejecuta el mismo código que la línea de comandos: estos tests lo comprueban."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'web', 'py'))
import adapter  # noqa: E402

import agent as agent_module  # noqa: E402
from control import PoblacionControl  # noqa: E402
from population import Population  # noqa: E402

FIXED = dict(n_agents=16, n_rounds=40, seed=3, initial_strategy='mezcla',
             initial_mix={'aleatoria': 0.5, 'nash': 0.5}, hands_per_review=10)


@pytest.mark.parametrize('control', [False, True])
def test_webrun_reproduces_population_exactly(control):
    cfg = adapter.make_config(FIXED)
    cli = (PoblacionControl if control else Population)(cfg).run()
    web = adapter.WebRun(FIXED, control=control)
    while not web.pop.finished:
        web.advance(7)
    assert web.pop.history == cli.history
    assert web.summary()['history_digest'] == adapter.history_digest(cli.history)


def test_parity_matches_stored_data():
    """paridad.json (CPython) frente a este intérprete: discreto exacto y floats con tolerancia.
    La web hace la misma comprobación en Pyodide (comando parity_check)."""
    stored = json.load(open(os.path.join(ROOT, 'web', 'data', 'paridad.json')))
    check = adapter.parity_check(stored)
    assert check['ok'], check
    for name, ref in stored['results'].items():
        assert ref['history_digest'] == adapter.history_digest(ref['history'])
        assert ref['discrete_digest'] == adapter.discrete_digest(ref['history'])


def test_compare_histories_detects_real_differences():
    h = adapter.run_to_end(dict(FIXED, n_rounds=10)).pop.history
    same = adapter.compare_histories(h, [dict(r) for r in h])
    assert same['ok'] and same['max_rel_float_diff'] == 0
    nudged = [dict(r, diversity=r['diversity'] * (1 + 1e-15)) for r in h]
    assert adapter.compare_histories(h, nudged)['ok']  # última cifra: tolerado
    assert adapter.discrete_digest(nudged) == adapter.discrete_digest(h)
    changed = [dict(r) for r in h]
    changed[5]['births'] += 2
    assert not adapter.compare_histories(h, changed)['ok']
    assert adapter.discrete_digest(changed) != adapter.discrete_digest(h)
    far = [dict(r, diversity=r['diversity'] * 1.001) for r in h]
    assert not adapter.compare_histories(h, far)['ok']


def test_frames_are_consistent_with_population():
    run = adapter.WebRun(dict(FIXED, n_rounds=60))
    alive = {a for a, _ in run.first_frame['a']}
    assert {b[0] for b in run.first_frame['b']} == alive
    frames = []
    while not run.pop.finished:
        frames += run.advance(9)
    initial_total = run.pop.initial_total
    for f in frames:
        born = {b[0] for b in f['b']}
        assert all(b[1] in f['v'] for b in f['b'])  # todo nacido viene de una división
        alive = (alive - set(f['d']) - set(f['v'])) | born
        assert alive == {a for a, _ in f['a']}
        assert f['n'] == len(f['a']) == sum(f['lab'])
        assert f['tm'] == initial_total  # conservación del dinero
        paired = [x for p in f['p'] for x in p] + ([f['rest']] if f['rest'] else [])
        assert len(paired) == len(set(paired))
    assert [f['r'] for f in frames] == list(range(1, len(frames) + 1))
    sampled = [f['r'] for f in frames if f['x'] is not None]
    assert sampled[:3] == [10, 20, 30] and sampled[-1] == frames[-1]['r']
    assert run.summary()['conserved']


def test_mean_exploitability_matches_metrics():
    run = adapter.WebRun(FIXED)
    run.advance(5)
    expected = sum(adapter.metrics.exploitability(a.strategy) for a in run.pop.agents) / len(run.pop.agents)
    assert run.mean_exploitability() == pytest.approx(expected)


def test_light_frames_and_limits():
    run = adapter.WebRun(FIXED, light=True)
    assert 'a' not in run.advance(1)[0]
    with pytest.raises(ValueError, match='n_rounds'):
        adapter.make_config({'n_rounds': 401})
    with pytest.raises(ValueError, match='no permitidos'):
        adapter.make_config({'max_population': 1000})
    assert adapter.make_config({}).max_population == adapter.WEB_MAX_POPULATION


def test_dispatch_protocol():
    ok = json.loads(adapter.dispatch('rivals', '{}'))
    assert ok['ok'] and [r['key'] for r in ok['result']] == ['aleatorio', 'siempre_iguala',
                                                             'heuristico', 'nash']
    nash = ok['result'][3]
    assert nash['exploitability'] == pytest.approx(0, abs=1e-12)
    bad = json.loads(adapter.dispatch('no_existe', '{}'))
    assert not bad['ok'] and 'desconocido' in bad['error']
    err = json.loads(adapter.dispatch('run_start', json.dumps({'config': {'n_rounds': 9999}})))
    assert not err['ok'] and 'n_rounds' in err['error']
    start = json.loads(adapter.dispatch('run_start', json.dumps({'config': FIXED})))['result']
    step = json.loads(adapter.dispatch('run_advance', json.dumps({'run': start['run'], 'n': 100})))
    assert step['result']['done'] and step['result']['summary']['conserved']


def test_hand_against_nash_is_legal_and_zero_sum():
    for seed in range(30):
        for seat in (0, 1):
            h = adapter.HandVsNash(seed, seat)
            st = h.state()
            while not st['done']:
                st = h.act(st['legal'][seed % len(st['legal'])])
            assert st['rival_card'] != st['card']
            assert st['payoff'] in (-2, -1, 1, 2)
            assert h.game.payoff()[1 - seat] == -st['payoff']
    h = adapter.HandVsNash(0, 0)
    with pytest.raises(ValueError):
        h.act('call')  # ilegal al empezar


def test_divide_conserves_money_and_keeps_global_ids():
    agent_module.reset_ids(500)
    vec = adapter._aggressive_vector(adapter._strategy('heuristico'))
    out = adapter.divide({'vector': vec, 'money': 41, 'id': 1, 'next_id': 2, 'label': 'x'},
                         sigma=0.1, seed=4)
    kids = out['children']
    assert sum(k['money'] for k in kids) == 41 and [k['id'] for k in kids] == [2, 3]
    assert out['next_id'] == 4 and kids[0]['lineage'] == [1] and kids[0]['label'] == 'x'
    assert out['parent'] == {'alive': False, 'money': 0}
    assert next(agent_module._id_counter) == 500  # el contador global queda como estaba
    again = adapter.divide({'vector': vec, 'money': 41, 'id': 1, 'next_id': 2}, sigma=0.1, seed=4)
    assert again['children'][0]['vector'] == kids[0]['vector']  # misma semilla, mismo resultado


def test_drift_and_strategy_info():
    vec = adapter._aggressive_vector(adapter._strategy('nash'))
    d = adapter.drift(vec, 30, 0.05, 0)
    assert len(d['distance']) == 31 and d['distance'][0] == 0 and d['generation'] == 30
    assert d['exploitability'][0] == pytest.approx(0, abs=1e-12)
    info = adapter._strategy_payload(adapter._from_vector(vec))
    assert info['nash_distance'] == pytest.approx(0)
    with pytest.raises(ValueError):
        adapter._from_vector([0.5] * 11)


def test_duel_uses_paired_match():
    r = adapter.duel('heuristico', 'aleatorio', 500, 1)
    from environment import paired_match
    from baselines import HeuristicAgent, RandomAgent
    assert r == paired_match(HeuristicAgent(), RandomAgent(), n_pairs=500, seed=1)
