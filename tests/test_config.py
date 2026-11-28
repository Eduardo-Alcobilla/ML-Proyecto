import json

import pytest

from config import MAX_LOSS_PER_HAND, Config, ConfigError


def test_default_config_is_valid_and_integer():
    cfg = Config()
    assert cfg.integer_money
    assert MAX_LOSS_PER_HAND == 2


def test_json_roundtrip_exact(tmp_path):
    cfg = Config(seed=7, initial_money=12.5, divide_threshold=30.0, sigma=0.1,
                 initial_strategy='mezcla', initial_mix={'nash': 0.25, 'aleatoria': 0.75})
    assert Config.from_json(cfg.to_json()) == cfg
    path = tmp_path / 'c.json'
    cfg.save(path)
    loaded = Config.load(path)
    assert loaded == cfg and not loaded.integer_money
    assert json.loads(path.read_text())['seed'] == 7


def test_replace_creates_validated_variant():
    base = Config()
    v = base.replace(sigma=0.2, seed=3)
    assert v.sigma == 0.2 and v.seed == 3 and base.sigma == 0.05
    assert v.diff() == {'sigma': 0.2, 'seed': 3}
    with pytest.raises(ConfigError, match='sigma'):
        base.replace(sigma=-1)
    with pytest.raises(ConfigError, match='desconocidos'):
        base.replace(sigmaa=1)


def test_unknown_field_in_file_rejected():
    with pytest.raises(ConfigError, match='desconocidos'):
        Config.from_dict({'seed': 1, 'foo': 2})


def test_digest_ignores_seed_and_name():
    a = Config(seed=1, name='x')
    assert a.digest() == Config(seed=2, name='y').digest()
    assert a.digest() != Config(sigma=0.3).digest()


@pytest.mark.parametrize('changes, field', [
    ({'n_agents': 1}, 'n_agents'),
    ({'hands_per_review': 3}, 'hands_per_review'),
    ({'hands_per_review': 0}, 'hands_per_review'),
    ({'split': 0}, 'split'),
    ({'split': 1}, 'split'),
    ({'rate': 1.5}, 'rate'),
    ({'min_prob': 0.5}, 'min_prob'),
    ({'state_space': 'medio'}, 'state_space'),
    ({'initial_strategy': 'cfr'}, 'initial_strategy'),
    ({'population_policy': 'x'}, 'population_policy'),
    ({'dead_money_policy': 'x'}, 'dead_money_policy'),
    ({'cap_policy': 'x'}, 'cap_policy'),
    ({'max_population': 10}, 'max_population'),  # n_agents=20 > 10
    ({'n_rounds': 0}, 'n_rounds'),
    ({'seed': 1.5}, 'seed'),
    ({'initial_money': float('nan')}, 'initial_money'),
    ({'eval_every': -1}, 'eval_every'),
    ({'regime_window': 0}, 'regime_window'),
])
def test_invalid_values_have_clear_errors(changes, field):
    with pytest.raises(ConfigError, match=field):
        Config(**changes)


def test_threshold_rules():
    # Ambas condiciones a la vez: imposible por construcción
    with pytest.raises(ConfigError, match='mayor que'):
        Config(divide_threshold=10, death_threshold=10, initial_money=12)
    # Umbral de división demasiado cercano: los hijos nacerían muertos
    with pytest.raises(ConfigError, match='demasiado cerca'):
        Config(divide_threshold=12, death_threshold=6, initial_money=8)
    # Hijo con menos de la pérdida máxima de una mano (insolvente)
    with pytest.raises(ConfigError, match='demasiado cerca'):
        Config(divide_threshold=3, death_threshold=0, initial_money=2)
    # Umbral decimal con dinero entero: se divide a partir de ceil(umbral)
    cfg = Config(divide_threshold=13.5, death_threshold=6, initial_money=10)
    assert cfg.poorest_child_at_threshold() == 7
    # Dinero inicial que mataría a todos
    with pytest.raises(ConfigError, match='initial_money'):
        Config(initial_money=1)
    with pytest.raises(ConfigError, match='initial_money'):
        Config(initial_money=5, death_threshold=5, divide_threshold=40)


def test_mix_validation():
    with pytest.raises(ConfigError, match='sumar 1'):
        Config(initial_strategy='mezcla', initial_mix={'nash': 0.5, 'aleatoria': 0.4})
    with pytest.raises(ConfigError, match='desconocida'):
        Config(initial_strategy='mezcla', initial_mix={'cfr': 1.0})
    with pytest.raises(ConfigError, match='initial_mix'):
        Config(initial_strategy='mezcla')
    with pytest.raises(ConfigError, match='initial_mix'):
        Config(initial_mix={'nash': 1.0})
    with pytest.raises(ConfigError, match="state_space='fine'"):
        Config(initial_strategy='heuristico', state_space='coarse')
    Config(initial_strategy='aleatoria', state_space='coarse')  # válida
