# Parte 2 — El agente y su estrategia (Paso 3: descripción del modelo)

## 1. Modelo

Cada agente es una unidad evolutiva con cuatro componentes: **dinero** (su fitness acumulado y recurso que se reparte al dividirse), **estrategia** (una política tabular), **linaje** (identificador propio, `parent_id`, generación y la tupla de ancestros) y una **etiqueta de origen** (`label`) que indica de qué estrategia inicial desciende y que se hereda en cada división. El agente no sabe nada del entorno salvo lo que expone `Observation`: su carta y el historial público. Cumple la interfaz `act(obs, rng)`, así que se enfrenta directamente a los baselines con `play_hand` y `paired_match`.

## 2. Estado observable y agrupación

Un estado es la tupla `(categoría de mano, historial)`.

- **Fuerza de mano.** En Kuhn hay tres cartas, de modo que la agrupación por defecto (`'fine'`) las deja como tres categorías (J, Q, K). El preset `'coarse'` agrupa J/Q frente a K, y se puede pasar un diccionario propio. La agrupación reduce el número de parámetros y es una palanca para estudiar cuánta resolución necesita la evolución.
- **Historial público** (`''`, `'p'`, `'b'`, `'pb'`). Resume tres cosas a la vez: de quién es el turno, si es la primera decisión o la respuesta a una apuesta (ronda) y si hay apuesta previa. También distingue el asiento, por lo que **una sola estrategia sirve para ambos asientos** y puede representar el equilibrio asimétrico de `nash_equilibrium()`.

Resultado: 12 estados con `'fine'` y 8 con `'coarse'`.

## 3. Representación de la estrategia

`probs[estado][acción]` guarda la probabilidad de cada acción **legal** en ese estado:

| Historial | Acciones |
|---|---|
| `''`, `'p'` | `check`, `bet` |
| `'b'`, `'pb'` | `fold`, `call` |

Invariante comprobado en `validate()`: las claves son exactamente las acciones legales, cada probabilidad está en [0, 1] y cada estado suma 1 (tolerancia 1e-9). La tabla tiene un grado de libertad por estado, 12 en total con `'fine'`. Una `Strategy` es inmutable: mutar devuelve otra nueva.

Se puede inicializar de forma uniforme o aleatoria (Dirichlet(1), uniforme sobre el simplex).

## 4. Decisión

`act` obtiene el estado, toma la distribución restringida a `obs.legal_actions`, la renormaliza y muestrea por función de distribución acumulada con `rng.random()`. Si la estrategia diera masa 0 a todas las acciones legales, se elige uniformemente entre ellas. Así la acción devuelta es siempre legal.

## 5. Mutación

Para cada estado, con probabilidad `rate`, se suma ruido gaussiano `N(0, sigma)` a cada probabilidad, se recorta a ≥ 0 y se renormaliza.

- `sigma`: tamaño de la mutación (0 produce una copia exacta).
- `rate`: fracción de estados que mutan.
- `min_prob`: suelo opcional de exploración, aplicado por mezcla convexa (`(1 − n·min_prob)·p + min_prob`), de modo que la suma sigue siendo exactamente 1. Se garantiza en los estados que mutan.
- Si el recorte deja todo a 0, se parte de la distribución anterior.

Se eligió un ruido aditivo pequeño porque produce un paisaje de búsqueda suave: un hijo se parece a su padre y la distancia media por estado crece con `sigma` (verificado en tests).

## 6. División

`divide` crea dos hijos. Cada uno recibe la estrategia del padre mutada **de forma independiente**, y el dinero se reparte así: el primero recibe `split` del total (por defecto 0.5, con suelo si el dinero es entero) y el segundo el resto. Por construcción `hijo₁ + hijo₂ = padre`, sin pérdida ni creación de dinero. El padre queda con `alive=False` y dinero 0 para que la población no cuente dos veces el mismo dinero. Cada hijo registra `parent_id`, `generation + 1` y `lineage = lineage_padre + (id_padre,)`.

## 7. Identificación y origen de los agentes

- `id` es un contador global por orden de creación (`reset_ids()` lo reinicia). **No** codifica el tipo de estrategia, y los baselines (`RandomAgent`, `HeuristicAgent`, `CallingStation`) no son `Agent`, así que no tienen id.
- El linaje responde a «de qué agente viene»: `parent_id`, `generation` y `lineage`.
- `label` responde a «de qué estrategia inicial viene»: se fija en la generación 0 (p. ej. `'heuristico'`, `'nash'`, `'aleatoria'`) y todos los descendientes lo conservan. Combinando ambos se puede reconstruir la historia de cualquier agente y, con una población, contar cuántos descendientes de cada origen sobreviven.

## 8. Sembrar y visualizar estrategias

Para comparar lo que evoluciona con estrategias conocidas, una `Strategy` puede construirse a partir de un baseline:

- `Strategy.from_baseline(b)`: `RandomAgent` da la uniforme; `PolicyAgent` aporta sus probabilidades; los agentes deterministas (`HeuristicAgent`, `CallingStation`) se interrogan en cada uno de los 12 estados. Solo es válido con el espacio `'fine'`, porque con `'coarse'` no se sabe a qué carta corresponde cada categoría.
- `Strategy.from_nash()`: el equilibrio de `nash_equilibrium()` son dos políticas, una por asiento. Como el historial ya distingue el asiento, se fusionan en una sola estrategia, tomando la del asiento 0 en `''` y `'pb'` y la del asiento 1 en `'p'` y `'b'`.
- `Strategy.table()` muestra la estrategia como una tabla de la probabilidad de la acción agresiva (`bet` o `call`) por carta e historial, y `Strategy.distance()` mide cuánto se aleja una estrategia de otra.

`demo.py` usa estas piezas para mostrar la **deriva pura**: parte del heurístico (J nunca apuesta, K siempre) y deja mutar a un descendiente durante 30 generaciones sin selección. Tras ellas la distancia respecto a la semilla es 0,256 y las probabilidades se han desplazado en todos los estados, por ejemplo J iguala una apuesta con probabilidad 0,47 y K deja de igualar siempre. Es la referencia de lo que hace la mutación por sí sola.

## 9. Decisiones y límites

- Los ids vienen de un contador global; `reset_ids()` permite experimentos reproducibles.
- Todavía no hay selección (quién se divide, quién desaparece) ni población: corresponde a la fase siguiente. Sin ella no se puede decir qué estrategias prevalecen, solo cómo cambian por mutación.
- El dinero actual no limita las apuestas del entorno (que usa fichas fijas por mano); la política de quiebra se decidirá al construir la población.
- `agent.py` depende de `baselines.py` y `environment.py`, pero ninguno de los dos depende de `agent.py`.

## 10. Verificación

`test_agent.py` (86 casos) comprueba: probabilidades válidas tras miles de mutaciones encadenadas (incluidos `sigma` grande y `min_prob`), conservación exacta del dinero (enteros y decimales, varias generaciones), linaje, decisiones legales en los 12 estados y en partidas reales, frecuencias de muestreo coherentes con las probabilidades, integración con `play_hand`/`paired_match`, herencia de `label`, y que `from_baseline` y `from_nash` reproducen las decisiones y probabilidades de los baselines originales.

## Lectura

Risi, S. y Togelius, J. (2017). *Neuroevolution in Games: State of the Art and Open Challenges*. IEEE Transactions on Computational Intelligence and AI in Games, 9(1), 25–41. https://arxiv.org/abs/1410.7326

Es un survey que organiza el uso de la evolución en juegos según el papel de la evolución, la representación, el modo de evolucionar, el fitness y las entradas. Aunque se centra en redes neuronales, la discusión sobre fitness en juegos y ruido de evaluación aplica a una política tabular como la de este proyecto.