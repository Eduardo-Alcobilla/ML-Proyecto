# EvoPoker — Entorno y baselines (Kuhn Poker)

Implementación propia, sin dependencias para el motor. Dos jugadores, tres cartas J/Q/K, ante de 1 ficha y una única apuesta fija de 1 ficha. No implementa Texas Hold'em ni Leduc.

## Instalación y ejecución

```bash
python -m pip install -r requirements.txt
python demo.py                 # Partes 1 y 2
python demo_population.py      # Parte 3: una población evolucionando
python -m pytest -q
# opcional, solo para gráficas: python -m pip install -r requirements-optional.txt
```

## Demo web

**https://eduardo-alcobilla.github.io/ML-Proyecto/** (rama `demo-web`)

Una web estática (HTML, CSS y JavaScript sin dependencias) con seis pestañas: visión general, entorno,
agente, población, laboratorio y evaluación. Las pestañas 1 a 3 ejecutan **el código Python real** del
repositorio en el navegador con [Pyodide](https://pyodide.org/) (v314.0.8, desde jsDelivr) dentro de un
Web Worker; no hay ninguna copia de la lógica en JavaScript. La pestaña 4 muestra resultados
precalculados con el mismo código.

| Archivo | Qué hace |
|---|---|
| `tools/build_web.py` | Copia `environment`, `baselines`, `agent`, `config`, `population`, `metrics` y `control` a `web/py/` (sin tocarlos) y escribe `web/py/manifest.json` con sus sha256 |
| `web/py/adapter.py` | Traduce entre JSON y las clases del proyecto; envuelve `Population.step()` para exportar fotogramas sin cambiar su comportamiento |
| `tools/generar_datos_web.py` | Genera `web/data/*.json` llamando a `evaluar.py`, `errores.py`, `metrics.py` y al adaptador |
| `tests/test_build_web.py`, `tests/test_web_adapter.py`, `tests/test_web_data.py` | Copias exactas, paridad del adaptador con `Population`/`PoblacionControl` (historial y digest de una configuración fija) y datos de `web/data/` iguales a lo que produce el código |
| `.github/workflows/pages.yml` | En cada push a `demo-web` (o a mano): tests, `build_web.py` y despliegue de `web/` en Pages |

Probarla en local (desde `file://` no funciona: el Worker y `fetch` necesitan un servidor):

```bash
python tools/build_web.py
cd web && python -m http.server 8000     # y abrir http://localhost:8000
```

Regenerar los datos precalculados (unos 60 s; la parte de evaluación necesita `requirements-optional.txt`):

```bash
python tools/build_web.py
python tools/generar_datos_web.py                 # todo
python tools/generar_datos_web.py entorno paridad # solo algunas partes
```

Activar la publicación (una sola vez, en GitHub):

1. **Settings → Pages → Build and deployment → Source: «GitHub Actions»**.
2. Como se publica desde una rama que no es la principal: **Settings → Environments → github-pages →
   Deployment branches and tags** → añadir la regla `demo-web` (por defecto el entorno `github-pages`
   solo acepta la rama por defecto y el despliegue fallaría).
3. Lanzar el workflow «Demo web (GitHub Pages)» desde la pestaña Actions o hacer push a `demo-web`.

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
- Sin selección, mutar de forma repetida solo produce deriva aleatoria. `demo.py` lo muestra partiendo del heurístico. La población con selección es la Parte 3.
- `demo.py` recorre las dos fases y muestra la deriva de una estrategia; `python -m pytest -q` ejecuta los tests de ambas (`test_environment.py` y `test_agent.py`).

## Parte 3: población, experimentos y reproducibilidad

```bash
python demo_population.py                                        # 400 rondas, ~1 s
python run_experiments.py run --config configs/quick.json        # < 1 s, deja runs/<id>/
python run_experiments.py run --config configs/base.json --set sigma=0.1 divide_threshold=60
python run_experiments.py resume runs/<id>/checkpoints/round_00050.json [--n-rounds 400]
python run_experiments.py sweep --base configs/sweep_base.json --grid configs/sweep_grid.json \
                                --seeds 0 1 2 3 4 --jobs 4       # 45 ejecuciones, ~40 s con 4 procesos
python run_experiments.py sweep --base configs/quick.json --param hands_per_review=10,50 sigma=0.02,0.1
python run_experiments.py report runs/<sweep_id>                 # regenera el informe
```

```python
from config import Config
from population import Population

cfg = Config(seed=3, n_agents=20, initial_strategy='mezcla',
             initial_mix={'aleatoria': 0.5, 'nash': 0.5})
pop = Population(cfg)
pop.step()                          # una ronda: play_round() + review()
pop.run()                           # hasta n_rounds o hasta que termine
print(pop.end_reason, pop.regime()[0], pop.history[-1]['size'])
pop.save_checkpoint('ck.json')
otra = Population.load_checkpoint('ck.json', n_rounds=400).run()
```

### Módulos

| Módulo | Qué contiene |
|---|---|
| `config.py` | `Config`: dataclass inmutable con todos los hiperparámetros, validación, `replace()`, `save`/`load` en JSON, `diff()` y `digest()`. |
| `population.py` | `Population`: rondas con fase de juego (`play_round`) y de revisión (`review`), reglas de selección, conservación del dinero y checkpoints. |
| `metrics.py` | Estrategia media, diversidad, explotabilidad exacta, evaluación contra baselines y detección de régimen. |
| `runner.py` | Carpeta `runs/<id>/` por ejecución e índices `runs/experiments_log.jsonl` y `runs/EXPERIMENTS.md`. |
| `run_experiments.py` | CLI: `run`, `resume`, `sweep` (serie o paralelo) y `report`. |
| `analysis.py` | Gráficas opcionales (matplotlib). Nada más lo importa. |

El motor sigue sin dependencias: matplotlib solo se usa en `analysis.py`, y si no está instalado los informes salen solo en texto.

### Reglas

- **Ronda:** emparejamiento al azar (si son impares, descansa uno al azar y queda registrado). Cada pareja juega `hands_per_review` manos emparejadas. El dinero se actualiza mano a mano, y la partida se corta si alguien no puede cubrir la pérdida máxima de una mano (2 fichas).
- **Muerte:** `money <= death_threshold` o `money < 2` (insolvente).
- **División:** `money >= divide_threshold`. El padre sale de la población y entran sus dos hijos, que no se revisan hasta la ronda siguiente.
- **Dinero de los muertos:** `dead_money_policy='redistribute'` (por defecto: a partes iguales entre los vivos, exacto con enteros) o `'bank'`.
- **Tamaño:** `population_policy='free'` aborta de forma controlada al superar `max_population`. `'capped'` elimina el exceso (`cap_policy='poorest'` o `'random'`), y su dinero sigue la política anterior.
- **Invariante:** dinero de los vivos + banco = constante. Se comprueba en cada ronda (`check_conservation`).
- **Fin limpio:** `completed`, `extinct`, `single_survivor` (sin pareja no se puede jugar) o `explosion`.

Los detalles, las alternativas descartadas y la primera comparativa están en [`MEMORIA_PARTE3.md`](MEMORIA_PARTE3.md).


## Parte 4 — Evaluación, análisis y presentación

Se ejecuta sobre la población de la Parte 3 sin modificarla.

```bash
python evaluar.py                      # configs/evaluacion.json + 5 semillas de control -> resultados/
python evaluar.py --rondas 100 --semillas 2 --salida resultados_rapido
```

| Archivo | Qué hace |
|---|---|
| `evaluacion.py` | Genérico: intervalos de confianza, ganancia con reparto duplicado, curvas de aprendizaje, matriz de enfrentamientos, ciclos, tasa de faroles, varianza |
| `puente_kuhn.py` | Conecta `Agent`/`Strategy` con `evaluacion.py`; ganancia exacta entre agentes y explotabilidad por asiento |
| `control.py` | `PoblacionControl`: igual que `Population` pero con el dinero barajado (sin selección) |
| `cualitativo.py` | Manos de ejemplo, faroles, trayectoria de la estrategia |
| `errores.py` | Análisis de errores: estados alejados de Nash, asiento, ciclos, varianza |
| `evaluar.py` | Punto de entrada; genera `resultados/` |
| `memoria/ESQUEMA.md`, `poster/GUIA_POSTER.md` | Estructura de la memoria y guía del póster (sin texto redactado) |

Decisiones: la métrica principal es la **explotabilidad exacta** (la de `metrics.exploitability`),
porque en Kuhn hay una familia de equilibrios y la distancia a uno solo puede engañar. Las
evaluaciones usan semillas distintas de las de la simulación y el par de manos conserva la carta de
cada agente. El control sin selección demuestra que la mejora viene de la selección.

Resultado con la config por defecto (5 semillas): explotabilidad 0,50 → 0,22 ± 0,06 con selección
y 0,50 → 0,52 ± 0,07 en el control.

## Reparto del trabajo

| Parte | Rama | Autor |
|---|---|---|
| 1. Entorno y baselines | `parte1-entorno` | Miquel |
| 2. Agente | `parte2-agente` | Miguel |
| 3. Población | `parte3-poblacion` | Edu |
| 4. Evaluación, análisis y presentación | `parte4-evaluacion-v2` | Saül |

Cada rama contiene su parte y las anteriores; `main` no se ha modificado.
