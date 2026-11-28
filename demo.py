from environment import paired_match, play_hand
from baselines import RandomAgent, CallingStation, HeuristicAgent, nash_equilibrium

if __name__ == '__main__':
    agents = {'aleatorio': RandomAgent(), 'siempre_iguala': CallingStation(),
              'heuristico': HeuristicAgent()}
    for name, agent in agents.items():
        print(f'Heurístico vs {name}: {paired_match(HeuristicAgent(), agent, n_pairs=5000, seed=42)}')
    eq0, eq1 = nash_equilibrium()
    print('Equilibrio (asientos fijos), una mano:', play_hand((eq0, eq1), cards=('J','K'))[0])
