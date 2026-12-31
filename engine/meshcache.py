"""Les facettes déjà calculées, gardées tant que la forme ne change pas.

Mailler une pièce et calculer ses normales est le plus long de
l'affichage ; masquer un corps ou changer une couleur ne le demande pas.

Module pur : testé en CI sans FreeCAD.
"""


#: Dessins dont les facettes sont gardées : l'actuel, et les deux d'avant.
#: Un corps masqué puis montré, un aperçu abandonné : rien n'est refait.
KEPT = 3


class MeshCache:
    """Une entrée par forme et réglages. La forme est retenue avec ses
    facettes, son identité reste donc la sienne."""

    def __init__(self):
        self._passes = [[]]

    def next_pass(self):
        """Un nouveau dessin commence : ce qui n'a pas resservi depuis
        ``KEPT`` dessins s'oublie."""
        self._passes = [[], *self._passes[:KEPT - 1]]

    def get(self, shape, settings, build):
        """Les facettes de ``shape`` pour ``settings`` : celles qu'on a,
        sinon ``build()``. À ne pas modifier, elles resservent."""
        for entries in self._passes:
            for entry in entries:
                if entry[1] == settings and entry[0].isEqual(shape):
                    if entries is not self._passes[0]:
                        self._passes[0].append(entry)
                    return entry[2]
        mesh = build()
        self._passes[0].append((shape, settings, mesh))
        return mesh
