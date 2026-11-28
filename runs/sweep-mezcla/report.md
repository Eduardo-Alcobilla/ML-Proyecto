# Barrido `sweep-mezcla`

- Rejilla: {"sigma": [0.02, 0.05, 0.1]}
- Semillas: [0, 1, 2, 3, 4]
- Base (diferencias con Config()): {"name": "mezcla", "n_agents": 24, "initial_strategy": "mezcla", "initial_mix": {"aleatoria": 0.3333333333333333, "heuristico": 0.3333333333333333, "nash": 0.3333333333333333}, "n_rounds": 1000, "eval_every": 50, "eval_pairs": 500, "checkpoint_every": 250}

Media ± desviación típica entre semillas de los valores al final de cada ejecución. Rendimiento en fichas por mano de la estrategia media de la población (paired_match, semillas de evaluación propias). Explotabilidad exacta: 0 en Nash, 0,167 el heurístico, 0,458 el aleatorio uniforme.

| config | sigma | supervivencia | tamaño final | tamaño medio | diversidad final | media vs aleatorio | media vs heurístico | media vs siempre_iguala | media vs Nash | distancia a Nash | explotabilidad media | explotabilidad del más rico | regímenes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c00 | 0.02 | 1.00 ± 0.00 | 21.60 ± 1.14 | 21.76 ± 0.14 | 0.117 ± 0.011 | 0.143 ± 0.049 | -0.057 ± 0.046 | 0.179 ± 0.085 | -0.075 ± 0.074 | 0.241 ± 0.031 | 0.125 ± 0.038 | 0.112 ± 0.025 | estabilizacion:5 |
| c01 | 0.05 | 1.00 ± 0.00 | 21.40 ± 0.89 | 21.76 ± 0.09 | 0.220 ± 0.037 | 0.162 ± 0.016 | -0.100 ± 0.089 | 0.145 ± 0.129 | -0.037 ± 0.095 | 0.354 ± 0.056 | 0.132 ± 0.032 | 0.150 ± 0.030 | estabilizacion:5 |
| c02 | 0.1 | 1.00 ± 0.00 | 21.60 ± 1.67 | 21.71 ± 0.04 | 0.405 ± 0.066 | 0.145 ± 0.059 | -0.117 ± 0.053 | 0.105 ± 0.047 | -0.074 ± 0.055 | 0.542 ± 0.069 | 0.192 ± 0.030 | 0.202 ± 0.041 | estabilizacion:5 |

![Comparativa](report.png)
