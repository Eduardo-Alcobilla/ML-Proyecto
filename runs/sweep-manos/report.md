# Barrido `sweep-manos`

- Rejilla: {"hands_per_review": [10, 50, 200]}
- Semillas: [0, 1, 2, 3, 4]
- Base (diferencias con Config()): {"name": "barrido", "n_rounds": 1000, "eval_every": 50, "eval_pairs": 500, "checkpoint_every": 250}

Media ± desviación típica entre semillas de los valores al final de cada ejecución. Rendimiento en fichas por mano de la estrategia media de la población (paired_match, semillas de evaluación propias). Explotabilidad exacta: 0 en Nash, 0,167 el heurístico, 0,458 el aleatorio uniforme.

| config | hands_per_review | supervivencia | tamaño final | tamaño medio | diversidad final | media vs aleatorio | media vs heurístico | media vs siempre_iguala | media vs Nash | distancia a Nash | explotabilidad media | explotabilidad del más rico | regímenes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c00 | 10 | 1.00 ± 0.00 | 17.60 ± 1.82 | 18.50 ± 0.04 | 0.231 ± 0.028 | 0.205 ± 0.031 | -0.168 ± 0.069 | 0.064 ± 0.127 | -0.081 ± 0.046 | 0.578 ± 0.189 | 0.213 ± 0.093 | 0.196 ± 0.069 | estabilizacion:5 |
| c01 | 50 | 1.00 ± 0.00 | 17.00 ± 1.00 | 17.16 ± 0.08 | 0.206 ± 0.027 | 0.199 ± 0.037 | -0.142 ± 0.150 | 0.117 ± 0.118 | -0.006 ± 0.064 | 0.486 ± 0.128 | 0.147 ± 0.040 | 0.164 ± 0.060 | estabilizacion:5 |
| c02 | 200 | 1.00 ± 0.00 | 15.80 ± 1.10 | 15.90 ± 0.06 | 0.255 ± 0.036 | 0.168 ± 0.049 | -0.136 ± 0.097 | 0.094 ± 0.063 | -0.068 ± 0.086 | 0.547 ± 0.078 | 0.149 ± 0.038 | 0.166 ± 0.034 | estabilizacion:5 |

![Comparativa](report.png)
