# Barrido `sweep-umbral-sigma`

- Rejilla: {"divide_threshold": [30, 40, 60], "sigma": [0.02, 0.05, 0.1]}
- Semillas: [0, 1, 2, 3, 4]
- Base (diferencias con Config()): {"name": "barrido", "n_rounds": 1000, "eval_every": 50, "eval_pairs": 500, "checkpoint_every": 250}

Media ± desviación típica entre semillas de los valores al final de cada ejecución. Rendimiento en fichas por mano de la estrategia media de la población (paired_match, semillas de evaluación propias). Explotabilidad exacta: 0 en Nash, 0,167 el heurístico, 0,458 el aleatorio uniforme.

| config | divide_threshold | sigma | supervivencia | tamaño final | tamaño medio | diversidad final | media vs aleatorio | media vs heurístico | media vs siempre_iguala | media vs Nash | distancia a Nash | explotabilidad media | explotabilidad del más rico | regímenes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c00 | 30 | 0.02 | 1.00 ± 0.00 | 23.60 ± 2.41 | 23.37 ± 0.21 | 0.136 ± 0.029 | 0.189 ± 0.070 | -0.197 ± 0.076 | 0.033 ± 0.113 | -0.062 ± 0.065 | 0.601 ± 0.255 | 0.256 ± 0.099 | 0.272 ± 0.102 | estabilizacion:5 |
| c01 | 30 | 0.05 | 1.00 ± 0.00 | 24.20 ± 2.17 | 23.36 ± 0.08 | 0.249 ± 0.038 | 0.179 ± 0.052 | -0.118 ± 0.105 | 0.129 ± 0.109 | -0.063 ± 0.077 | 0.530 ± 0.118 | 0.191 ± 0.056 | 0.220 ± 0.070 | estabilizacion:5 |
| c02 | 30 | 0.1 | 1.00 ± 0.00 | 22.60 ± 1.14 | 23.38 ± 0.06 | 0.421 ± 0.076 | 0.168 ± 0.037 | -0.144 ± 0.053 | 0.085 ± 0.102 | -0.077 ± 0.076 | 0.533 ± 0.069 | 0.178 ± 0.049 | 0.179 ± 0.037 | estabilizacion:5 |
| c03 | 40 | 0.02 | 1.00 ± 0.00 | 17.40 ± 2.07 | 17.98 ± 0.07 | 0.107 ± 0.011 | 0.194 ± 0.055 | -0.221 ± 0.058 | -0.005 ± 0.121 | -0.040 ± 0.046 | 0.705 ± 0.166 | 0.245 ± 0.073 | 0.254 ± 0.074 | estabilizacion:5 |
| c04 | 40 | 0.05 | 1.00 ± 0.00 | 18.60 ± 1.14 | 18.08 ± 0.17 | 0.223 ± 0.015 | 0.227 ± 0.064 | -0.185 ± 0.133 | 0.032 ± 0.134 | -0.062 ± 0.030 | 0.594 ± 0.117 | 0.201 ± 0.055 | 0.232 ± 0.042 | estabilizacion:5 |
| c05 | 40 | 0.1 | 1.00 ± 0.00 | 17.00 ± 0.71 | 18.05 ± 0.13 | 0.348 ± 0.030 | 0.196 ± 0.054 | -0.137 ± 0.044 | 0.132 ± 0.056 | -0.061 ± 0.066 | 0.548 ± 0.053 | 0.200 ± 0.071 | 0.218 ± 0.064 | estabilizacion:5 |
| c06 | 60 | 0.02 | 1.00 ± 0.00 | 12.60 ± 2.07 | 12.43 ± 0.08 | 0.095 ± 0.021 | 0.163 ± 0.085 | -0.254 ± 0.040 | -0.020 ± 0.111 | -0.110 ± 0.047 | 0.714 ± 0.119 | 0.292 ± 0.041 | 0.280 ± 0.036 | estabilizacion:5 |
| c07 | 60 | 0.05 | 1.00 ± 0.00 | 11.80 ± 1.48 | 12.42 ± 0.05 | 0.215 ± 0.033 | 0.192 ± 0.031 | -0.172 ± 0.105 | 0.059 ± 0.111 | -0.073 ± 0.077 | 0.645 ± 0.143 | 0.211 ± 0.048 | 0.215 ± 0.068 | estabilizacion:5 |
| c08 | 60 | 0.1 | 1.00 ± 0.00 | 12.60 ± 0.55 | 12.41 ± 0.05 | 0.310 ± 0.039 | 0.177 ± 0.135 | -0.161 ± 0.052 | 0.092 ± 0.107 | -0.111 ± 0.100 | 0.619 ± 0.086 | 0.183 ± 0.044 | 0.214 ± 0.084 | estabilizacion:5 |

![Comparativa](report.png)
