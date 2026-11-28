# Registro de experimentos

Índice que crece con cada ejecución (`run_experiments.py`). Rellena a mano el campo **Conclusión**; el **borrador** es automático y solo resume cifras.

## Ejecución `20261128-170243-rapida-aa6da433-s0`

- **Fecha:** 2026-11-28T17:02:43 · **commit:** 00ce43fb4f · **semilla:** 0
- **Configuración** (`rapida`, diferencias con la base): `name=rapida`, `n_agents=16`, `n_rounds=60`, `eval_every=20`, `checkpoint_every=20`
- **Resultado:** régimen estabilizacion, tamaño final 16, explotabilidad media final 0.304
- **Conclusión:** _(pendiente)_
- **Borrador:** BORRADOR (automático, revisar): Régimen «estabilizacion» (completed) tras 60 rondas. Tamaño 16 → 16 (pico 16, mínimo 12). Diversidad 0.673 → 0.196. Explotabilidad de la estrategia media 0.433 → 0.304 (Nash = 0; heurístico = 0.167). Estrategia media vs heurístico -0.308, vs Nash -0.246 fichas/mano.

## Barrido `sweep-umbral-sigma`

- **Fecha:** 2026-11-28T17:03:23 · **semillas:** [0, 1, 2, 3, 4]
- **Rejilla:** {"divide_threshold": [30, 40, 60], "sigma": [0.02, 0.05, 0.1]} · **base:** {"name": "barrido", "n_rounds": 1000, "eval_every": 50, "eval_pairs": 500, "checkpoint_every": 250}
- **Informe:** [`sweep-umbral-sigma/report.md`](sweep-umbral-sigma/report.md) · cada ejecución tiene su línea en `experiments_log.jsonl`
- **Conclusión:** _(pendiente)_
- **Borrador:** BORRADOR (automático, revisar): supervivencia media 1.00; explotabilidad media final entre 0.178 (c02) y 0.292 (c06).

## Barrido `sweep-inicio`

- **Fecha:** 2026-11-28T17:04:05 · **semillas:** [0, 1, 2, 3, 4]
- **Rejilla:** {"initial_strategy": ["nash", "heuristico", "aleatoria"]} · **base:** {"name": "barrido", "n_rounds": 1000, "eval_every": 50, "eval_pairs": 500, "checkpoint_every": 250}
- **Informe:** [`sweep-inicio/report.md`](sweep-inicio/report.md) · cada ejecución tiene su línea en `experiments_log.jsonl`
- **Conclusión:** _(pendiente)_
- **Borrador:** BORRADOR (automático, revisar): supervivencia media 1.00; explotabilidad media final entre 0.160 (c01) y 0.201 (c02).

## Barrido `sweep-manos`

- **Fecha:** 2026-11-28T17:04:22 · **semillas:** [0, 1, 2, 3, 4]
- **Rejilla:** {"hands_per_review": [10, 50, 200]} · **base:** {"name": "barrido", "n_rounds": 1000, "eval_every": 50, "eval_pairs": 500, "checkpoint_every": 250}
- **Informe:** [`sweep-manos/report.md`](sweep-manos/report.md) · cada ejecución tiene su línea en `experiments_log.jsonl`
- **Conclusión:** _(pendiente)_
- **Borrador:** BORRADOR (automático, revisar): supervivencia media 1.00; explotabilidad media final entre 0.147 (c01) y 0.213 (c00).

## Barrido `sweep-mezcla`

- **Fecha:** 2026-11-28T17:05:20 · **semillas:** [0, 1, 2, 3, 4]
- **Rejilla:** {"sigma": [0.02, 0.05, 0.1]} · **base:** {"name": "mezcla", "n_agents": 24, "initial_strategy": "mezcla", "initial_mix": {"aleatoria": 0.3333333333333333, "heuristico": 0.3333333333333333, "nash": 0.3333333333333333}, "n_rounds": 1000, "eval_every": 50, "eval_pairs": 500, "checkpoint_every": 250}
- **Informe:** [`sweep-mezcla/report.md`](sweep-mezcla/report.md) · cada ejecución tiene su línea en `experiments_log.jsonl`
- **Conclusión:** _(pendiente)_
- **Borrador:** BORRADOR (automático, revisar): supervivencia media 1.00; explotabilidad media final entre 0.125 (c00) y 0.192 (c02).
