# Esquema de la memoria (solo estructura: el texto lo redactáis vosotros)

La guía de la profesora **prohíbe generar el texto de la memoria con IA**. Solo se permite usar IA
para mejorar la gramática o la claridad de un texto que hayáis escrito vosotros. Este archivo
indica qué debe ir en cada sección y de dónde sacar los datos, sin redactar nada por vosotros.

Reglas de la guía: PDF de **máximo 5 páginas** (las referencias no cuentan), plantilla de LaTeX
que se os dará **sin modificar el formato**, las secciones obligatorias en este orden.

## 1. Introducción y motivación
- Qué problema estudiáis y por qué es interesante (evolución de estrategias en juegos de apuestas).
- Definición precisa de la tarea: qué hace el modelo, cuál es la entrada y cuál la salida (Paso 1).
- Por qué Kuhn poker (reglas mínimas, equilibrio de Nash conocido = referencia objetiva).
- **Datos:** no hay dataset externo, se generan por simulación. Explicad cómo (semillas de
  simulación y de evaluación distintas) y dejad claro que lo habéis consultado con la profesora.

## 2. Revisión bibliográfica breve
- 2 a 4 artículos (no blogs). Candidatos que ya tenéis: Kuhn (1950/1951) y Risi y Togelius (2017).
  Cada uno aporta la lectura de su parte (ver `MEMORIA_PARTE2.md` y la lectura que os asignasteis).
- Qué métodos se usan habitualmente en problemas parecidos y qué resultados obtienen.

## 3. Descripción de los modelos y de los métodos
- Entorno y baselines (parte 1): reglas, acciones, observación sin la carta rival, reparto duplicado.
- Agente (parte 2): estado, estrategia tabular, mutación, división. Justificad cada decisión: por qué
  una tabla por estado, por qué mutación gaussiana, por qué sigma 0,05.
- Población (parte 3): reglas de división y muerte, tope, conservación del dinero, control sin selección.
- Métrica: explotabilidad. Explicad por qué es mejor que la distancia a un Nash concreto (en Kuhn hay
  una familia de equilibrios).
- Fuentes de código: `environment.py`, `baselines.py`, `agent.py`, `population.py`, `metrics.py`, `runner.py`, `evaluacion.py`, `puente_kuhn.py`, `control.py`.

## 4. Resultados experimentales (cuantitativos y cualitativos) con discusión
Cuantitativos (carpeta `resultados/`):
- `curva_aprendizaje.png` y `evaluacion_final.csv`: ganancia contra cada baseline con intervalos de confianza.
- `explotabilidad.png` y `explotabilidad_control.png`: mejora de la población y comparación con el control.
- `runs/` y `python run_experiments.py` (Parte 3): **registro de experimentos** (Paso 5) y barrido de
  hiperparámetros; resumid una tabla en la memoria. `control.csv`: comparación con el control.
- `poblacion.png`: tamaño, diversidad, probabilidades medias y linajes.

Cualitativos:
- `mapa_estrategia_final.png` frente a `mapa_nash.png` y `trayectoria_estrategia.png`.
- `ejemplos_cualitativos.md`: estrategias de los mejores agentes, faroles y manos de ejemplo.

Análisis de errores (Paso 6): qué ocurre y por qué creéis que ocurre.
- `errores_diferencias_nash.png`: en qué estados se aleja la población de Nash.
- `errores_enfrentamientos.png`: ciclos piedra-papel-tijera entre estrategias.
- `errores_varianza.png`: cuántas manos hacen falta para que un resultado sea fiable.
- Los números de cada uno se imprimen al ejecutar `python evaluar.py`.

## 5. Conclusiones y limitaciones
- Qué se ha demostrado (comparad siempre con el control y con las baselines).
- Limitaciones que ya conocéis: Kuhn es un juego muy pequeño; sin raise ni all-in; el dinero del agente
  no limita las apuestas; resultados con pocas semillas; el algoritmo no llega a Nash.
- Trabajo futuro (Leduc, más acciones, coevolución).

## Referencias (no cuentan para las 5 páginas)
