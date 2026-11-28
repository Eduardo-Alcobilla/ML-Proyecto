# EvoPoker — Entorno y baselines (Kuhn Poker)

Implementación propia, sin dependencias para el motor. Dos jugadores, tres cartas J/Q/K, ante de 1 ficha y una única apuesta fija de 1 ficha. No implementa Texas Hold'em ni Leduc.

## Instalación y ejecución

```bash
python -m pip install -r requirements.txt
python demo.py
python -m pytest -q
```

## API

```python
from environment import play_hand, paired_match
from baselines import RandomAgent, HeuristicAgent

rewards, state = play_hand((RandomAgent(), HeuristicAgent()))
print(rewards, state.history, state.pot)
print(paired_match(RandomAgent(), HeuristicAgent(), n_pairs=5000, seed=42))
```

El método `act(obs, rng)` recibe **solo** la carta propia y el historial público, no la carta del rival. `legal_actions` contiene las opciones legales. El método `step` rechaza movimientos ilegales. `payoff` devuelve ganancias **netas**, de suma cero.

Las manos emparejadas invierten los asientos y también el orden de las cartas, de modo que cada agente conserva su carta al cambiar de asiento. Esto controla parte de la varianza, aunque no garantiza independencia estadística ni elimina todo el azar.

`nash_equilibrium()` devuelve dos agentes distintos: el primero es para asiento 0 y el segundo para asiento 1. No deben intercambiarse sin adaptar sus políticas. Son una estrategia de referencia, no una implementación de CFR.

## Integración con el algoritmo genético

El compañero puede crear `PolicyAgent({(card, history): probability, ...})`, con `card in JQK`, `history in ('','p','b','pb')`. Solo son relevantes las seis claves de cada asiento que se pueden alcanzar en ese asiento; las restantes se ignoran. Para evitar sobreajuste, evaluar también contra rivales y repartos no usados durante el entrenamiento.

## Fuentes

- H. W. Kuhn, *A Simplified Two-Person Poker* (1950/1951): https://sites.math.rutgers.edu/~zeilberg/akherim/PokerPapers/Kuhn1951.pdf
- Google DeepMind, OpenSpiel, implementación Python: https://github.com/google-deepmind/open_spiel/blob/master/open_spiel/python/games/kuhn_poker.py
- OpenSpiel docs: https://openspiel.readthedocs.io/en/latest/

Código de este paquete escrito de forma independiente para el proyecto.

## Parte 2: agente evolutivo (`agent.py`)

Un `Agent` tiene dinero, una estrategia tabular y un linaje. Puede decidir, mutar y dividirse en dos hijos. Cumple la interfaz `act(obs, rng)`, así que se usa directamente con `play_hand` y `paired_match`.

```python
import random
from agent import Agent, Strategy, StateSpace
from baselines import HeuristicAgent
from environment import paired_match

rng = random.Random(0)

# 1) Agente de generación 0, con estrategia aleatoria y una etiqueta de origen
padre = Agent(Strategy.random(StateSpace('fine'), rng), money=10, label='aleatoria')

# 2) División: dos hijos con estrategia mutada (sigma = tamaño de la mutación) y dinero repartido
hijo_a, hijo_b = padre.divide(rng, sigma=0.05)
print(hijo_a.parent_id, hijo_a.generation, hijo_a.lineage, hijo_a.label, hijo_a.money)

# 3) Jugar contra un baseline
print(paired_match(hijo_a, HeuristicAgent(), n_pairs=1000, seed=1))

# 4) Sembrar con una estrategia conocida y ver cómo cambia al mutar
semilla = Agent(Strategy.from_baseline(HeuristicAgent()), money=1, label='heuristico')
print(semilla.strategy.table())
```

### Piezas

| Clase / función | Qué hace |
|---|---|
| `StateSpace` | Define el estado: `(categoría de mano, historial público)`. `'fine'` usa una categoría por carta (12 estados); `'coarse'` agrupa J/Q frente a K (8 estados). |
| `Strategy` | `probs[estado][acción]`: probabilidad de cada acción **legal**; cada estado suma 1. Inmutable. |
| `Strategy.uniform()` / `.random(space, rng)` | Estrategias iniciales: uniforme o aleatoria (Dirichlet(1)). |
| `Strategy.from_baseline(b)` | Convierte `HeuristicAgent`, `CallingStation`, `RandomAgent` o un `PolicyAgent` en una `Strategy` (solo con `'fine'`). |
| `Strategy.from_nash()` | El equilibrio de `nash_equilibrium()` fusionado en una sola estrategia (política del asiento 0 en `''`/`'pb'`, del asiento 1 en `'p'`/`'b'`). |
| `Strategy.mutated(sigma, rng, rate, min_prob)` | Devuelve una estrategia nueva: ruido gaussiano, recorte a ≥ 0 y renormalización. |
| `Strategy.distance(otra)` | Distancia L1 media por estado: mide cuánto se parecen dos estrategias. |
| `Strategy.table()` | Texto con la probabilidad de la acción agresiva (`bet` o `call`) por carta e historial. |
| `Agent.act(obs, rng)` | Muestrea una acción según la estrategia, siempre entre las legales. |
| `Agent.divide(rng, sigma, rate, min_prob, split)` | Crea dos hijos con la estrategia del padre mutada de forma independiente y reparte el dinero sin pérdidas. El padre queda `alive=False` con dinero 0. |
| `Agent.apply_payoff(delta)` | Suma la ganancia neta de una mano al dinero. |

### Identificar a un agente y su origen

- `id`: número único asignado por orden de creación. **No** indica el tipo de estrategia. Los baselines no son `Agent` y no tienen id.
- `parent_id`, `generation`, `lineage`: de qué agente viene, cuántas divisiones lleva y la cadena de ancestros.
- `label`: texto libre que se pone al crear el agente de generación 0 (por ejemplo `'heuristico'`) y que los hijos heredan. Sirve para saber de qué estrategia inicial desciende cada agente.

### Notas

- `agent.py` importa de `baselines.py` (para `from_baseline`/`from_nash`) y de `environment.py`.
- Sin selección, mutar de forma repetida solo produce deriva aleatoria. `demo.py` lo muestra partiendo del heurístico. Para saber qué estrategias prevalecen hace falta una población con selección, que llega en la siguiente fase.
- `demo.py` recorre las dos fases y muestra la deriva de una estrategia; `python -m pytest -q` ejecuta los tests de ambas (`test_environment.py` y `test_agent.py`).