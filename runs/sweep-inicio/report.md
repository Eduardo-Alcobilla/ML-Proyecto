# Barrido `sweep-inicio`

- Rejilla: {"initial_strategy": ["nash", "heuristico", "aleatoria"]}
- Semillas: [0, 1, 2, 3, 4]
- Base (diferencias con Config()): {"name": "barrido", "n_rounds": 1000, "eval_every": 50, "eval_pairs": 500, "checkpoint_every": 250}

Media ± desviación típica entre semillas de los valores al final de cada ejecución. Rendimiento en fichas por mano de la estrategia media de la población (paired_match, semillas de evaluación propias). Explotabilidad exacta: 0 en Nash, 0,167 el heurístico, 0,458 el aleatorio uniforme.

| config | initial_strategy | supervivencia | tamaño final | tamaño medio | diversidad final | media vs aleatorio | media vs heurístico | media vs siempre_iguala | media vs Nash | distancia a Nash | explotabilidad media | explotabilidad del más rico | regímenes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c00 | nash | 1.00 ± 0.00 | 17.80 ± 1.10 | 18.09 ± 0.16 | 0.243 ± 0.027 | 0.186 ± 0.086 | -0.130 ± 0.078 | 0.143 ± 0.059 | -0.025 ± 0.081 | 0.430 ± 0.044 | 0.169 ± 0.045 | 0.185 ± 0.066 | estabilizacion:5 |
| c01 | heuristico | 1.00 ± 0.00 | 18.40 ± 1.82 | 18.09 ± 0.13 | 0.225 ± 0.019 | 0.132 ± 0.080 | -0.076 ± 0.066 | 0.194 ± 0.057 | -0.080 ± 0.080 | 0.430 ± 0.075 | 0.160 ± 0.075 | 0.186 ± 0.116 | estabilizacion:5 |
| c02 | aleatoria | 1.00 ± 0.00 | 18.60 ± 1.14 | 18.08 ± 0.17 | 0.223 ± 0.015 | 0.227 ± 0.064 | -0.185 ± 0.133 | 0.032 ± 0.134 | -0.062 ± 0.030 | 0.594 ± 0.117 | 0.201 ± 0.055 | 0.232 ± 0.042 | estabilizacion:5 |

![Comparativa](report.png)
