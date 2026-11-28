# Ejemplos cualitativos

Referencia (Nash, alfa = 1/3): apuesta con J (farol): 0.33, apuesta con Q: 0.00, apuesta con K: 1.00, iguala con Q tras pasar: 0.67, iguala con J ante apuesta: 0.00

## Agente 1: id 2546, generación 77, dinero 38, origen aleatoria

Explotabilidad: 0.216 fichas/mano

Tasas clave: apuesta con J (farol): 0.02, apuesta con Q: 1.00, apuesta con K: 0.95, iguala con Q tras pasar: 0.45, iguala con J ante apuesta: 0.04

```
carta     hist=''   hist='p'   hist='b'  hist='pb'
J            0.02       0.58       0.04       0.00
Q            1.00       0.54       0.49       0.45
K            0.95       0.10       1.00       0.94
(bet con hist '' o 'p'; call con hist 'b' o 'pb')
```

- Contra Nash: ganancia media -0.105; faroles en el 5.7% de las manos, 36% con éxito, ganancia media por farol -0.93
- Contra heurístico: ganancia media -0.116; faroles en el 5.5% de las manos, 0% con éxito, ganancia media por farol -2.00

Manos de ejemplo contra Nash:
- Farol que sale bien: asiento 0 con Q, asiento 1 con J: pasa, apuesta, se retira. Resultado para el agente (asiento 1): +1 fichas.
- Farol que sale mal: asiento 0 con Q, asiento 1 con J: pasa, apuesta, iguala. Resultado para el agente (asiento 1): -2 fichas.
- Apuesta con K que se iguala: asiento 0 con J, asiento 1 con K: apuesta, iguala. Resultado para el agente (asiento 1): +2 fichas.
- Se retira con J ante una apuesta: asiento 0 con J, asiento 1 con K: pasa, apuesta, se retira. Resultado para el agente (asiento 0): -1 fichas.

## Agente 2: id 2517, generación 71, dinero 36, origen aleatoria

Explotabilidad: 0.175 fichas/mano

Tasas clave: apuesta con J (farol): 0.01, apuesta con Q: 0.78, apuesta con K: 0.50, iguala con Q tras pasar: 0.66, iguala con J ante apuesta: 0.00

```
carta     hist=''   hist='p'   hist='b'  hist='pb'
J            0.01       0.38       0.00       0.32
Q            0.78       0.35       0.77       0.66
K            0.50       0.30       0.99       0.95
(bet con hist '' o 'p'; call con hist 'b' o 'pb')
```

- Contra Nash: ganancia media -0.089; faroles en el 3.2% de las manos, 29% con éxito, ganancia media por farol -1.12
- Contra heurístico: ganancia media -0.140; faroles en el 3.4% de las manos, 0% con éxito, ganancia media por farol -2.00

Manos de ejemplo contra Nash:
- Farol que sale bien: asiento 0 con Q, asiento 1 con J: pasa, apuesta, se retira. Resultado para el agente (asiento 1): +1 fichas.
- Farol que sale mal: asiento 0 con Q, asiento 1 con J: pasa, apuesta, iguala. Resultado para el agente (asiento 1): -2 fichas.
- Apuesta con K que se iguala: asiento 0 con Q, asiento 1 con K: pasa, apuesta, iguala. Resultado para el agente (asiento 1): +2 fichas.
- Se retira con J ante una apuesta: asiento 0 con K, asiento 1 con J: apuesta, se retira. Resultado para el agente (asiento 1): -1 fichas.

## Agente 3: id 2533, generación 71, dinero 34, origen aleatoria

Explotabilidad: 0.223 fichas/mano

Tasas clave: apuesta con J (farol): 0.00, apuesta con Q: 0.79, apuesta con K: 0.88, iguala con Q tras pasar: 0.59, iguala con J ante apuesta: 0.15

```
carta     hist=''   hist='p'   hist='b'  hist='pb'
J            0.00       0.39       0.15       0.28
Q            0.79       0.59       0.69       0.59
K            0.88       0.06       0.98       0.95
(bet con hist '' o 'p'; call con hist 'b' o 'pb')
```

- Contra Nash: ganancia media -0.116; faroles en el 3.3% de las manos, 35% con éxito, ganancia media por farol -0.96
- Contra heurístico: ganancia media -0.145; faroles en el 3.2% de las manos, 0% con éxito, ganancia media por farol -2.00

Manos de ejemplo contra Nash:
- Farol que sale bien: asiento 0 con Q, asiento 1 con J: pasa, apuesta, se retira. Resultado para el agente (asiento 1): +1 fichas.
- Farol que sale mal: asiento 0 con Q, asiento 1 con J: pasa, apuesta, iguala. Resultado para el agente (asiento 1): -2 fichas.
- Apuesta con K que se iguala: asiento 0 con K, asiento 1 con Q: apuesta, iguala. Resultado para el agente (asiento 0): +2 fichas.
- Se retira con J ante una apuesta: asiento 0 con K, asiento 1 con J: apuesta, se retira. Resultado para el agente (asiento 1): -1 fichas.
