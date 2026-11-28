import random

from agent import Agent, StateSpace, Strategy
from baselines import CallingStation, HeuristicAgent, RandomAgent, nash_equilibrium
from environment import paired_match, play_hand

if __name__ == '__main__':
    # --- Fase 1: entorno y baselines ---
    agents = {'aleatorio': RandomAgent(), 'siempre_iguala': CallingStation(),
              'heuristico': HeuristicAgent()}
    for name, agent in agents.items():
        print(f'Heurístico vs {name}: {paired_match(HeuristicAgent(), agent, n_pairs=5000, seed=42)}')
    eq0, eq1 = nash_equilibrium()
    print('Equilibrio (asientos fijos), una mano:', play_hand((eq0, eq1), cards=('J', 'K'))[0])

    # --- Fase 2: agente evolutivo ---
    rng = random.Random(0)
    padre = Agent(Strategy.random(StateSpace('fine'), rng), money=10, label='aleatoria')
    hijo_a, hijo_b = padre.divide(rng, sigma=0.05)
    print(f'\nPadre (id {padre.id}, origen {padre.label}): vivo={padre.alive}, dinero={padre.money}')
    for h in (hijo_a, hijo_b):
        print(f'Hijo id {h.id} (origen {h.label}): padre={h.parent_id}, generación={h.generation}, '
              f'linaje={h.lineage}, dinero={h.money}')
    print('Distancia entre las estrategias de los hijos:',
          round(hijo_a.strategy.distance(hijo_b.strategy), 4))
    print('Hijo A vs Heurístico:', paired_match(hijo_a, HeuristicAgent(), n_pairs=1000, seed=1))
    print('Hijo A vs Aleatorio: ', paired_match(hijo_a, RandomAgent(), n_pairs=1000, seed=1))
    print('Hijo B vs Heurístico:', paired_match(hijo_b, HeuristicAgent(), n_pairs=1000, seed=1))
    print('Hijo B vs Aleatorio: ', paired_match(hijo_b, RandomAgent(), n_pairs=1000, seed=1))

    # --- Ver cómo cambia una estrategia al mutar ---
    semilla = Agent(Strategy.from_baseline(HeuristicAgent()), money=1, label='heuristico')
    print('\nEstrategia inicial (heurístico):')
    print(semilla.strategy.table())
    actual = semilla
    for _ in range(30):  # 30 generaciones de deriva pura: sin selección
        actual = actual.divide(rng, sigma=0.05)[0]
    print(f'\nDescendiente tras 30 divisiones (origen {actual.label}, gen {actual.generation}):')
    print(actual.strategy.table())
    print('Distancia respecto a la semilla:',
          round(semilla.strategy.distance(actual.strategy), 3))