"""Parte 4: población de CONTROL sin selección.

Idéntica a `Population` (mismas reglas de muerte, división, mutación y emparejamiento), salvo
que antes de cada revisión se baraja el dinero entre los agentes vivos. Así quién muere y quién
se divide ya no depende de lo bien que jugó cada estrategia, sino del azar, y el dinero total
se conserva igual. Si la explotabilidad mejora con selección y NO con el control, la mejora se
debe a la selección y no a la mutación o a la deriva.
"""
from population import Population


class PoblacionControl(Population):
    def review(self):
        if len(self.agents) > 1:
            dinero = [a.money for a in self.agents]
            self.rngs['selection'].shuffle(dinero)   # flujo propio: no altera el resto
            for a, m in zip(self.agents, dinero):
                a.money = m
        return super().review()
