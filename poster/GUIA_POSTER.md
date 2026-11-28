# Guía para el póster (usad la plantilla que os dé la profesora)

El póster debe resumir con claridad: **problema, método, resultados principales y conclusiones**.
Ensayad una explicación oral breve y estad preparados para preguntas sobre cualquier parte del código.

| Panel | Qué poner | Figura o dato |
|---|---|---|
| Problema | Kuhn poker, qué se optimiza, por qué importa | Esquema de las reglas (3 cartas, pasar/apostar) |
| Método | Agente tabular, división y muerte por dinero, mutación | Diagrama del ciclo: jugar, dividir, morir |
| Resultados 1 | La población mejora y no es por azar | `explotabilidad_control.png` |
| Resultados 2 | Rendimiento contra baselines | `curva_aprendizaje.png` o la tabla de `evaluacion_final.csv` |
| Resultados 3 | Qué estrategia aparece (faroles, igualar) | `trayectoria_estrategia.png` y `mapa_estrategia_final.png` |
| Análisis | Dónde falla y por qué | `errores_diferencias_nash.png` |
| Conclusiones | 3 ideas y 2 limitaciones | Texto breve |

Consejos: pocas palabras y figuras grandes; la misma paleta de colores en todo el póster; una
frase de titular por figura que diga qué se ve. Los títulos de las figuras generadas están en
español y se pueden regenerar con `python evaluar.py`.
