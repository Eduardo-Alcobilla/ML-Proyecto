# Parte 3 — La población: evolución, experimentos y reproducibilidad

## 1. Modelo

Una **población** es una lista de agentes vivos (Parte 2) más el estado de la simulación: ronda actual, banco, contador de ids, ronda de nacimiento de cada agente y un generador aleatorio por función. Cada ronda tiene dos fases separadas:

1. **Jugar** (`play_round`). Los vivos se barajan y se emparejan. Si son impares, descansa el último tras barajar (uno al azar), y su id queda en la fila de la ronda (`resting_id`). Cada pareja juega `hands_per_review` manos **emparejadas**: el mismo reparto dos veces, con asientos y cartas intercambiados, de modo que cada agente juega la misma carta desde los dos asientos. El dinero se actualiza mano a mano con `apply_payoff`.
2. **Revisar** (`review`). Se aplican las reglas de selección a los vivos al empezar la revisión: muerte, división, tope de tamaño y destino del dinero liberado.

Como las dos fases están separadas, `hands_per_review` controla cuánto se juega entre revisiones sin tocar las reglas. El fitness de un agente es su dinero, y el dinero solo pasa de unos agentes a otros (el juego es de suma cero). Por tanto, la selección es **relativa a la población actual** (coevolución), no a un rival fijo.

## 2. Reglas de selección

| Regla | Condición | Efecto |
|---|---|---|
| Muerte | `money <= death_threshold` **o** `money < 2` | `alive=False`, dinero 0; lo que tenía se libera |
| División | `money >= divide_threshold` | `Agent.divide`: el padre sale de la población (`alive=False`, dinero 0) y entran dos hijos con estrategias mutadas de forma independiente |
| Tope (`capped`) | tamaño > `max_population` | se elimina el exceso, a los más pobres (`poorest`, desempate por id menor) o al azar (`random`); su dinero se libera |
| Explosión (`free`) | tamaño > `max_population` | aborto controlado: la simulación termina con `end_reason='explosion'` y un estado válido |

**Quiebra.** El entorno no limita las apuestas por dinero. La regla elegida es que un jugador solo juega una mano si puede cubrir la **pérdida máxima de una mano**, que son 2 fichas (`initial_stack` del entorno, derivado en `config.MAX_LOSS_PER_HAND`). Si un miembro de la pareja no puede cubrirla, la partida se corta. En la revisión muere quien tenga menos de 2 fichas: con menos no podría volver a jugar. Así **el dinero nunca es negativo** y no existen deudas.

**Casos límite**
- *Ambas condiciones a la vez:* imposible, porque la configuración exige `divide_threshold > death_threshold`.
- *Umbral de división demasiado cercano:* la configuración calcula el hijo más pobre de una división justo en el umbral. Con dinero entero es `min(floor(m·split), m − floor(m·split))` con `m = ceil(divide_threshold)`. Si ese hijo moriría en la revisión siguiente, la configuración se rechaza con un error que lo explica. Por eso también se exige `0 < split < 1`.
- *Dinero entero frente a decimal:* lo decide el tipo de `initial_money`. Con enteros, la conservación es exacta y se comprueba con `==`. Con decimales se comprueba con `conservation_tol` (relativa).
- *Recién nacidos con mucho dinero:* un hijo con dinero de sobra no se divide en la misma revisión en que nace, sino en la siguiente. Cada agente se divide como mucho una vez por revisión.
- *Extinción (0 vivos):* es un resultado válido (`end_reason='extinct'`). La simulación termina limpiamente y `run()` no falla. Con *un solo superviviente* tampoco se puede jugar, y la simulación termina con `single_survivor`.

**Dinero de los muertos** (`dead_money_policy`)
- `'redistribute'` (**por defecto**): se reparte a partes iguales entre los vivos tras la revisión. Con enteros, el resto de la división se da de ficha en ficha a vivos elegidos al azar (flujo `selection`), así que el dinero de los vivos no cambia nunca salvo en una extinción, en la que va al banco.
- `'bank'`: se acumula en el banco y sale de la economía.

Se eligió `'redistribute'` por defecto porque con `'bank'` cada muerte con dinero positivo (por ejemplo, 1 ficha de un insolvente) retira dinero del juego. La economía se encoge y la población decrece lentamente por deflación, lo que se mezcla con el efecto de la selección. En los dos casos se cumple el invariante **dinero de los vivos + banco = constante**, que se comprueba en cada ronda (`check_conservation`, error `ConservationError`) y en los tests.

**Efecto del tope sobre el dinero.** Los eliminados liberan su dinero, que con `'redistribute'` vuelve a los vivos. Eso los acerca al umbral de división y aumenta la renovación (nacen y se eliminan más agentes). Con `'bank'`, el tope retira dinero de la economía.

## 3. Configuración

`Config` es un dataclass inmutable con todos los hiperparámetros: semilla, población inicial (número, dinero, estrategia `aleatoria`/`uniforme`/`heuristico`/`siempre_iguala`/`nash`/`mezcla`, con `initial_mix` y `label`), umbrales, parámetros de mutación y división, manos por revisión, rondas, políticas de tamaño y de dinero muerto, frecuencias de evaluación y de checkpoint, `state_space` y los umbrales de la regla de régimen.

- La validación se hace en `__post_init__`, con errores (`ConfigError`) que nombran el campo y el motivo. Cubre tipos, rangos y la coherencia entre campos: umbrales, dinero inicial que mataría a todos, estrategias que solo existen en `'fine'` y fracciones de la mezcla.
- `replace(**cambios)` crea variantes y las vuelve a validar. `save`/`load` usan JSON y los campos desconocidos se rechazan. `diff()` da las diferencias con la base, y `digest()` un hash sin nombre ni semilla para agrupar réplicas.
- El resto del código no tiene números mágicos. La única constante, la pérdida máxima por mano, se deriva del entorno.

## 4. Reproducibilidad

**Semillas.** De la semilla maestra se derivan siete flujos independientes con `random.Random(f'evopoker:{seed}:{nombre}')`: `init`, `pairing`, `cards`, `actions`, `mutation`, `selection` y `metrics`. Python convierte las semillas de texto con SHA-512, así que son deterministas entre procesos (no dependen de `PYTHONHASHSEED`). Cambiar, por ejemplo, la mutación no altera el emparejamiento ni los repartos. La evaluación usa una semilla propia por ronda (`metrics.eval_seed`) y no consume ninguno de esos flujos: **evaluar más o menos a menudo no cambia la evolución** (hay un test que lo comprueba).

**Ids.** El contador de ids es global en `agent.py`. Para no cambiar su API, `Population` guarda su propio `next_id`: antes de crear agentes coloca el contador global en ese valor y después lo devuelve a como estaba. Varias poblaciones en el mismo proceso, o código externo, no interfieren entre sí.

**Checkpoint** (JSON legible, escritura atómica). Contiene la configuración, la ronda, el banco, el total inicial, `next_id`, `end_reason`, todos los agentes vivos (estrategia, dinero, linaje, label, `alive`, ronda de nacimiento), el estado de cada flujo aleatorio (incluido el `gauss_next` de `random`) y el historial de métricas. Los floats de JSON se recuperan exactos. Al cargarlo se vuelve a comprobar la conservación.

**Garantías comprobadas en los tests**
- La misma configuración con la misma semilla da exactamente la misma ejecución, aunque el contador global de ids se haya movido entre medias.
- Ejecutar N rondas seguidas da lo mismo que parar en la ronda k, guardar, borrar la población y reanudar. Se prueba con k = 1, 13 y 39, con dinero entero y decimal, población acotada al azar y política `'bank'`.
- Alargar una ejecución terminada (`n_rounds` mayor) da la misma dinámica que hacerla larga desde el principio.
- El barrido en paralelo (`multiprocessing`, contexto `spawn`) da los mismos resúmenes y los mismos `metrics.csv` que en serie.

Además, en los experimentos de la sección 7 la configuración `divide_threshold=40, sigma=0.05` aparece en dos barridos distintos (`sweep-umbral-sigma-c04` y `sweep-inicio-c02`). Sus `metrics.csv` son idénticos byte a byte.

## 5. Métricas y régimen

Una fila por ronda (`metrics.ROW_FIELDS`, también la ronda 0) con tamaño, nacimientos, muertes, eliminados, dinero liberado, dinero de los vivos, banco, total, dinero medio y máximo, edad y generación medias, generación máxima, diversidad, descendientes vivos por `label` (JSON), agente que descansa, manos jugadas y partidas cortadas.

- **Diversidad:** media de `Strategy.distance` entre todos los pares. Si hay más de `diversity_max_pairs` pares, se estima con pares al azar del flujo `metrics`.
- **Evaluación** (ronda 0, cada `eval_every` rondas y al terminar). Se evalúan la **estrategia media** (media sin ponderar de las probabilidades) y la del **agente más rico**. Para cada una se registra: la ganancia por mano con `paired_match` contra `RandomAgent`, `HeuristicAgent`, `CallingStation` y Nash (el equilibrio fusionado de `Strategy.from_nash()`, que juega bien en ambos asientos), la distancia a `Strategy.from_nash()` y la **explotabilidad exacta**.
- **Explotabilidad.** La distancia a `from_nash()` mide la cercanía a *un* equilibrio (α = 1/3), pero Kuhn tiene una familia continua de ellos. Una población podría llegar a otro equilibrio y seguir lejos de ese. Por eso se añade la explotabilidad: lo que gana por mano una mejor respuesta, en promedio sobre los dos asientos. Se calcula de forma exacta enumerando las 2⁶ estrategias puras del rival en cada asiento. Vale 0 en cualquier equilibrio (el test lo comprueba para α = 0, 0,1, 0,2 y 1/3), 1/6 para el heurístico, 1/3 para `CallingStation` y 0,458 para el aleatorio uniforme. No tiene ruido, a diferencia de `paired_match`.
- **Régimen** (`metrics.detect_regime`). Se analiza la fracción final `regime_window` del tamaño. Hay *extinción* si llega a 0. Hay *crecimiento* o *declive* si se aborta por explosión, o si la recta ajustada cambia más de `regime_growth_tol` (relativo al tamaño medio) **y** explica al menos `regime_trend_r2` de la varianza. Sin el R², una oscilación amplia que empieza baja y acaba alta parecía una tendencia (lo detectó un test). Hay *oscilación* si los residuos tienen un coeficiente de variación mayor que `regime_osc_tol` y cruzan la recta al menos `regime_min_crossings` veces. En otro caso hay *estabilización*. Se añadió *declive* a las cuatro etiquetas pedidas porque es el caso simétrico del crecimiento.

## 6. Registro de experimentos

`run_experiments.py run` crea `runs/<id>/` con `config.json`, `metrics.csv` (escrito fila a fila), `checkpoints/round_XXXXX.json` y `summary.json` (régimen y sus detalles, valores iniciales y finales, picos, totales, tiempo y commit de git con un indicador de cambios sin confirmar). Además, añade una línea a `runs/experiments_log.jsonl` y una entrada a `runs/EXPERIMENTS.md`, con las diferencias respecto a la base, un campo **Conclusión** para rellenar a mano y un **borrador automático** marcado como tal, que solo resume cifras. Los dos índices solo se amplían, así que lo escrito a mano se conserva.

En un barrido, cada ejecución tiene su línea en el `.jsonl`. `EXPERIMENTS.md` recibe una sola entrada por barrido que enlaza a `runs/<sweep_id>/report.md`, para no llenarlo con decenas de entradas casi iguales. `runs/` está en `.gitignore`, salvo los índices, los `summary.json` y los informes de barrido.

`resume` reanuda en la misma carpeta y reescribe `metrics.csv` desde el historial del checkpoint, así que se descartan las filas de una ejecución interrumpida posteriores al checkpoint.

## 7. Primera comparativa

Todas las cifras salen de ejecuciones registradas en `runs/` con el commit `00ce43f`. La base (`configs/sweep_base.json`) tiene 20 agentes, 20 fichas cada uno (400 en total), `death_threshold=0`, `hands_per_review=20`, 1000 rondas y estrategias iniciales aleatorias, y se evalúa cada 50 rondas con 500 pares de manos. Cada configuración se repite con las semillas 0–4. Los valores son media ± desviación típica entre semillas, al final de la ejecución. La explotabilidad es la de la estrategia media.

### 7.1 Umbral de división × tamaño de mutación (`runs/sweep-umbral-sigma`, 45 ejecuciones)

| `divide_threshold` | `sigma` | tamaño medio | diversidad final | explotabilidad final | media vs heurístico |
|---|---|---|---|---|---|
| 30 | 0,02 | 23,37 ± 0,21 | 0,136 ± 0,029 | 0,256 ± 0,099 | −0,197 ± 0,076 |
| 30 | 0,05 | 23,36 ± 0,08 | 0,249 ± 0,038 | 0,191 ± 0,056 | −0,118 ± 0,105 |
| 30 | 0,1 | 23,38 ± 0,06 | 0,421 ± 0,076 | 0,178 ± 0,049 | −0,144 ± 0,053 |
| 40 | 0,02 | 17,98 ± 0,07 | 0,107 ± 0,011 | 0,245 ± 0,073 | −0,221 ± 0,058 |
| 40 | 0,05 | 18,08 ± 0,17 | 0,223 ± 0,015 | 0,201 ± 0,055 | −0,185 ± 0,133 |
| 40 | 0,1 | 18,05 ± 0,13 | 0,348 ± 0,030 | 0,200 ± 0,071 | −0,137 ± 0,044 |
| 60 | 0,02 | 12,43 ± 0,08 | 0,095 ± 0,021 | 0,292 ± 0,041 | −0,254 ± 0,040 |
| 60 | 0,05 | 12,42 ± 0,05 | 0,215 ± 0,033 | 0,211 ± 0,048 | −0,172 ± 0,105 |
| 60 | 0,1 | 12,41 ± 0,05 | 0,310 ± 0,039 | 0,183 ± 0,044 | −0,161 ± 0,052 |

- **Dinámica de la población.** Las 45 ejecuciones sobreviven y se clasifican como *estabilización*. El tamaño lo fija la economía: con 400 fichas que no salen del sistema, el dinero medio por agente queda en torno a 17, 22 y 32 fichas (400 / tamaño medio) para umbrales 30, 40 y 60. Un umbral más alto da una población más pequeña y menos generaciones (la generación media final pasa de 233–252 con umbral 30 a 78–81 con umbral 60).
- **Mutación.** La diversidad crece con `sigma` en los tres umbrales. Con `sigma=0,02` la explotabilidad final es la peor en los tres umbrales (0,245–0,292). Entre 0,05 y 0,1 las diferencias son menores que la dispersión entre semillas.
- **Aprendizaje.** La explotabilidad de la estrategia media inicial es 0,475 (media de las 5 semillas; la de la estrategia uniforme es 0,458). Casi toda la mejora ocurre en las primeras 100 rondas: con umbral 30 y `sigma=0,1` baja a 0,228 en la ronda 100 y a 0,178 en la 1000. Después se estanca.

**Resultado que contradice lo esperado: la población no converge hacia Nash.** Ninguna configuración baja de 0,178 de explotabilidad media al final, por encima del heurístico fijo (1/6 ≈ 0,167). La distancia a `from_nash()` queda entre 0,53 y 0,71. La estrategia media **pierde contra el heurístico** en todas las configuraciones (de −0,118 a −0,254 fichas por mano). El mínimo observado en alguna evaluación intermedia fue 0,088, pero no se mantiene.

### 7.2 ¿Se mantiene Nash si se parte de él? (`runs/sweep-inicio`, umbral 40, `sigma=0,05`)

| Estrategia inicial | explotabilidad en las rondas 0 → 50 → 100 → 250 → 500 → 1000 | final |
|---|---|---|
| `nash` | 0,000 → 0,051 → 0,068 → 0,123 → 0,164 → 0,169 | 0,169 ± 0,045 |
| `heuristico` | 0,167 → 0,155 → 0,150 → 0,113 → 0,127 → 0,160 | 0,160 ± 0,075 |
| `aleatoria` | 0,475 → … → 0,201 | 0,201 ± 0,055 |

Una población que empieza **exactamente** en el equilibrio se aleja de él y acaba al mismo nivel que las demás. El equilibrio no es estable en este proceso. El nivel de unas 0,17–0,20 parece un equilibrio entre la mutación, que aleja, y una selección débil, que no corrige lo suficiente. No depende del punto de partida.

### 7.3 Manos por revisión (`runs/sweep-manos`, umbral 40, `sigma=0,05`)

| `hands_per_review` | generación media final | explotabilidad final |
|---|---|---|
| 10 | 91 | 0,213 ± 0,093 |
| 20 (`sweep-umbral-sigma`, c04) | 162 | 0,201 ± 0,055 |
| 50 | 310 | 0,147 ± 0,040 |
| 200 | 703 | 0,149 ± 0,038 |

Con más manos entre revisiones la explotabilidad final baja hasta el nivel del heurístico, pero no sigue bajando de 50 a 200. Hay que leerlo con cuidado, porque se mezclan dos efectos: más manos dan una estimación del fitness menos ruidosa, pero también mueven más dinero por ronda y producen muchas más generaciones en las mismas 1000 rondas.

### 7.4 Población mixta (`runs/sweep-mezcla`, 24 agentes: 1/3 aleatoria, 1/3 heurística, 1/3 Nash, umbral 40)

- El linaje `aleatoria` desaparece pronto en las 15 ejecuciones: en la ronda 14 de mediana (entre la 8 y la 54).
- En las 15 ejecuciones **un único linaje acaba ocupando toda la población**, pero no siempre Nash: Nash en 9 y heurístico en 6 (por `sigma` 0,02 / 0,05 / 0,1: Nash 4/2/3, heurístico 1/3/2). La fijación ocurre entre la ronda 36 y la 525.
- La explotabilidad final es 0,125 ± 0,038, 0,132 ± 0,032 y 0,192 ± 0,030 para `sigma` 0,02, 0,05 y 0,1. Con `sigma=0,02` llega a estar entre 0,037 y 0,081 en la ronda 100 (por ejemplo, 0,038 con la semilla 0) y después sube.

La selección **sí** elimina las estrategias claramente malas (el linaje aleatorio), pero **no distingue** entre Nash y el heurístico. Con el ruido de evaluación de este experimento, los dos son prácticamente neutrales entre sí. En la ronda 0 de `sweep-inicio`, el heurístico contra Nash dio entre −0,115 y −0,039 fichas por mano según la semilla. Nash contra sí mismo, que vale exactamente 0, dio entre −0,149 y −0,009, lo que da la escala del ruido de cada evaluación con 1000 manos. Un test comprueba con 100 semillas que esa evaluación no tiene sesgo.

### 7.5 Interpretación (hipótesis, no demostradas)

1. **Selección débil cerca del equilibrio.** Nash garantiza no perder, pero no castiga a quien se desvía poco: casi todas las estrategias próximas ganan o pierden muy poco entre sí. Con 20 manos por revisión, esa ventaja queda enterrada en el ruido de las cartas, y la mutación aleja la población del equilibrio más rápido de lo que la selección la devuelve. Apoyan esta hipótesis las secciones 7.2 y 7.3 (más manos dan menos explotabilidad).
2. **Fitness relativo a la población.** El agente prospera si gana *a los demás*, no a una mejor respuesta. Una debilidad que nadie en la población explota no se penaliza. La explotabilidad mide justo esas debilidades, por eso puede seguir alta aunque la población esté estable.
3. **Poblaciones pequeñas.** Con 12–24 agentes la deriva genética es fuerte: un linaje se fija por azar aunque sea neutral (sección 7.4).

## 8. Decisiones descartadas

- **Permitir dinero negativo (deudas).** Se descartó porque un agente endeudado seguiría jugando sin coste real y la muerte perdería sentido. Además, la conservación exigiría que el banco absorbiera las deudas.
- **`'bank'` como política por defecto.** Se descartó porque retira dinero en cada muerte y encoge la economía (sección 2). Sigue disponible como opción.
- **Revisar a los recién nacidos en la misma revisión.** Se descartó porque permitiría divisiones en cascada en una sola ronda y haría depender el resultado del orden de la lista.
- **Usar `hash()` o una sola `Random` para todo.** `hash()` cambia entre procesos. Con un solo generador, cualquier cambio (por ejemplo, evaluar más a menudo) alteraría toda la dinámica.
- **Guardar el checkpoint con `pickle`.** Se descartó porque no es legible y depende de la versión del código. JSON con floats exactos es suficiente.
- **Medir la convergencia solo con la distancia a `from_nash()`.** Se descartó porque penaliza otros equilibrios de la familia. Se mantiene la distancia (se pidió), pero se añade la explotabilidad exacta.
- **Escribir los índices desde los procesos del barrido.** Se descartó porque varios procesos escribiendo a la vez podrían entrelazar líneas. Escribe el proceso principal, en orden.

## 9. Límites conocidos

- La estrategia media es una media sin ponderar de probabilidades. Mide «el agente típico», no la mezcla que juega la población. La del más rico es una sola muestra y tiene mucho ruido.
- La evaluación contra baselines con `paired_match` tiene un ruido de varias centésimas por evaluación (sección 7.4). Para comparar configuraciones es más fiable la explotabilidad, que es exacta.
- El tamaño de la población lo fija el dinero total y el umbral, así que la política `free` casi nunca aborta con los valores por defecto. La salvaguarda existe y está probada, pero no se ha visto en un experimento real.
- Solo hay mutación, sin recombinación. Las estrategias son tabulares y el juego es Kuhn: las conclusiones no se trasladan sin más a juegos mayores.
- La regla de régimen es deliberadamente simple. Sus umbrales son configurables y ninguna ejecución real ha salido de *estabilización*. Las otras etiquetas solo están probadas con series sintéticas.
- 5 semillas por configuración: varias diferencias de las tablas son menores que su desviación típica.
- `Population` usa el contador global de `agent.py` dentro de un contexto. No es seguro con hilos (con procesos sí).

## 10. Verificación

`python -m pytest -q` ejecuta **209 tests**, incluidos los 115 de las Partes 1 y 2 sin cambios. Los nuevos:
- `test_config.py`: validación con mensajes claros, coherencia de umbrales, JSON sin pérdidas, `replace`, `diff` y `digest`.
- `test_population.py`: emparejamiento y descanso aleatorio, manos de suma cero, corte por quiebra, división (el padre desaparece y la conservación es exacta), muerte por umbral y por insolvencia, redistribución exacta con enteros y dentro de tolerancia con decimales, banco, extinción, superviviente único, explosión, población acotada (`poorest` con desempate y `random`), conservación en cada ronda de ejecuciones largas y detección de dinero creado de la nada.
- `test_metrics.py`: estrategia media, diversidad exacta y estimada, explotabilidad (valores conocidos y 0 en toda la familia de Nash), valor del juego −1/18, evaluación determinista y sin sesgo, independencia entre la frecuencia de evaluación y la dinámica, y la regla de régimen.
- `test_checkpoint.py`: reproducibilidad exacta, reanudación en tres puntos con cuatro configuraciones, alargar ejecuciones y checkpoints corruptos.
- `test_runner.py` y `test_sweep.py`: carpetas e índices, reanudación tras una interrupción simulada, rejilla, informe regenerable, CLI y paralelo igual a serie.

El ejemplo corto (`configs/quick.json`, 60 rondas) tardó 0,18 s. Cada ejecución de 1000 rondas del barrido principal tardó 3,3 s de media (máximo 4,1 s), y las de 200 manos por revisión 10,7 s.

## Lectura

Bloembergen, D., Tuyls, K., Hennes, D. y Kaisers, M. (2015). *Evolutionary Dynamics of Multi-Agent Learning: A Survey*. Journal of Artificial Intelligence Research, 53, 659–697.

Revisa la relación entre la teoría de juegos evolutiva (dinámica del replicador y sus variantes con mutación) y el aprendizaje multiagente. Explica por qué una dinámica de selección no tiene por qué converger a un equilibrio de Nash, y cómo la mutación o la exploración desplazan los puntos de reposo. Es el marco para leer los resultados de la sección 7: una población finita y ruidosa con selección débil cerca del equilibrio no tiene por qué quedarse en él.
