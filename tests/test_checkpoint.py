import json

import pytest

import agent as agent_module
from config import Config
from population import Population

CFG = Config(n_agents=12, hands_per_review=10, n_rounds=40, eval_every=7,
             initial_strategy='mezcla', initial_mix={'aleatoria': 0.5, 'heuristico': 0.5})


def snapshot(pop):
    return json.dumps(pop.to_checkpoint(), sort_keys=True)


def test_same_config_and_seed_give_identical_runs():
    a = Population(CFG).run()
    agent_module.reset_ids(500)  # el contador global no debe influir
    b = Population(CFG).run()
    assert snapshot(a) == snapshot(b)
    c = Population(CFG.replace(seed=1)).run()
    assert snapshot(a) != snapshot(c)


@pytest.mark.parametrize('cfg', [
    CFG,
    CFG.replace(initial_money=20.0, divide_threshold=40.0, death_threshold=1.5),
    CFG.replace(population_policy='capped', max_population=14, cap_policy='random'),
    CFG.replace(dead_money_policy='bank', sigma=0.2, min_prob=0.05),
])
@pytest.mark.parametrize('stop_at', [1, 13, 39])
def test_resume_from_checkpoint_is_exact(cfg, stop_at, tmp_path):
    full = Population(cfg).run()
    part = Population(cfg)
    for _ in range(stop_at):
        part.step()
    path = tmp_path / 'ck.json'
    part.save_checkpoint(path)
    del part
    agent_module.reset_ids(9999)
    resumed = Population.load_checkpoint(path).run()
    assert resumed.history == full.history
    assert snapshot(resumed) == snapshot(full)


def test_checkpoint_contents_are_readable():
    pop = Population(CFG)
    for _ in range(3):
        pop.step()
    data = json.loads(json.dumps(pop.to_checkpoint()))
    assert data['round'] == 3 and data['config'] == CFG.to_dict()
    assert data['next_id'] == pop.next_id
    assert set(data['rngs']) == set(pop.rngs)
    a = data['agents'][0]
    assert {'id', 'money', 'parent_id', 'generation', 'lineage', 'alive', 'label',
            'strategy', 'birth_round'} <= set(a)
    assert 'J|pb' in a['strategy']


def test_resume_can_extend_a_completed_run():
    short = Population(CFG.replace(n_rounds=20)).run()
    longer = Population.from_checkpoint(short.to_checkpoint(), n_rounds=40).run()
    full = Population(CFG.replace(n_rounds=40)).run()
    # Igual salvo la evaluación extra que se hizo al terminar en la ronda 20
    strip = lambda h: [{k: v for k, v in r.items() if k in ('size', 'total_money', 'labels',  # noqa: E731
                                                         'diversity', 'births')} for r in h]
    assert strip(longer.history) == strip(full.history)
    assert longer.round == 40


def test_bad_checkpoint_rejected():
    data = Population(CFG).to_checkpoint()
    data['format'] = 'otro'
    with pytest.raises(ValueError, match='formato'):
        Population.from_checkpoint(data)
    data = Population(CFG).to_checkpoint()
    data['agents'][0]['money'] += 5  # dinero alterado: rompe la conservación
    with pytest.raises(AssertionError):
        Population.from_checkpoint(data)
