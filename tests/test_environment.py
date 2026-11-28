import random
import itertools
import pytest
from environment import KuhnPoker, play_hand, paired_match, CARDS
from baselines import RandomAgent, CallingStation, HeuristicAgent, nash_equilibrium

@pytest.mark.parametrize('cards', list(itertools.permutations(CARDS, 2)))
@pytest.mark.parametrize('sequence', [('check','check'), ('bet','fold'), ('bet','call'),
                                     ('check','bet','fold'), ('check','bet','call')])
def test_all_terminal_paths(cards, sequence):
    game = KuhnPoker(cards)
    for action in sequence:
        assert action in game.legal_actions()
        game.step(action)
    assert game.terminal and game.legal_actions() == ()
    assert sum(game.payoff()) == 0
    assert game.pot == sum(game.contributions)
    with pytest.raises(ValueError): game.step('check')


def test_illegal_actions():
    game = KuhnPoker(('J','Q'))
    with pytest.raises(ValueError): game.step('call')
    with pytest.raises(ValueError): game.observe(1)
    game.step('bet')
    with pytest.raises(ValueError): game.step('bet')
    with pytest.raises(ValueError): game.payoff()


def test_hidden_information():
    g1 = KuhnPoker(('J','Q'))
    g2 = KuhnPoker(('J','K'))
    assert g1.observe(0) == g2.observe(0)


def test_specific_payoffs():
    g = KuhnPoker(('J','K'))
    g.step('bet'); g.step('fold')
    assert g.payoff() == (1,-1)
    g = KuhnPoker(('J','K'))
    g.step('bet'); g.step('call')
    assert g.payoff() == (-2,2)


def test_many_hands():
    rng = random.Random(2026)
    agents = [RandomAgent(), CallingStation(), HeuristicAgent(), *nash_equilibrium()]
    for _ in range(20000):
        a, b = rng.sample(agents, 2)
        gains, game = play_hand((a,b), rng=rng)
        assert sum(gains) == 0
        assert game.terminal
        assert game.pot in (2,3,4)
    result = paired_match(RandomAgent(), HeuristicAgent(), 2000, seed=10)
    assert result['hands'] == 4000
    assert result['total_a'] == -result['total_b']
