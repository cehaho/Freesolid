"""Répéter un congé, un chanfrein, une dépouille ou une coque seuls.

FreeCAD recopie la matière que l'habillage a ôtée ou ajoutée, sans regarder
ce qu'elle rencontre : loin d'une arête semblable, la copie ne se voit pas,
ou entaille la pièce. Une copie est bonne quand la pièce y est faite comme
autour de l'original ; sinon la répétition est refusée, et le message dit
de répéter aussi la fonction habillée.

Vérifié à la création et à la réédition, pas à chaque reconstruction : un
fichier d'avant s'ouvre et se modifie comme il est. Les répétitions par
esquisse, table, courbe et remplissage refusent déjà tout habillage.

Mixin de ``Kernel``. Pas d'import FreeCAD au niveau du module.
"""

#: Un point est sur la pièce à cette distance près, mm.
ON = 1e-4


def _spots(face):
    """Quelques points à l'intérieur d'une face."""
    u0, u1, v0, v1 = face.ParameterRange
    out = []
    for a, b in ((.5, .5), (.3, .3), (.7, .7), (.3, .7), (.7, .3),
                 (.1, .1), (.9, .9), (.1, .9), (.9, .1)):
        u, v = u0 + a * (u1 - u0), v0 + b * (v1 - v0)
        if face.isPartOfDomain(u, v):
            out.append(face.valueAt(u, v))
        if len(out) == 3:
            break
    return out


class DressCopiesMixin:

    def _dress_alone(self, sources):
        """Les habillages ``sources``, si rien d'autre n'est répété."""
        dressed = [o for o in sources if o.isDerivedFrom("PartDesign::DressUp")]
        return dressed if len(dressed) == len(sources) else []

    def _check_dressed_copies(self, sources, result, items):
        """Refuse la pièce ``result`` si l'habillage d'une de ses copies
        (``items``, voir ``_occurrences``) n'y a pas sa place."""
        from engine.kernel import KernelError
        near = [(face, face.BoundBox) for face in result.Faces]
        for box in (box for _, box in near):
            box.enlarge(ON)

        def shares(spots):
            """Par face de l'habillage : la part de ses points qui sont
            sur la pièce."""
            import Part
            return [sum(any(box.isInside(p) and face.distToShape(
                Part.Vertex(p))[0] <= ON for face, box in near)
                for p in points) / len(points) for points in spots]

        for dress in self._dress_alone(sources):
            base = dress.BaseFeature
            if base is None or getattr(dress, "Suppressed", False):
                continue
            pieces = [base.Shape.cut(dress.Shape), dress.Shape.cut(base.Shape)]
            spots = [points for piece in pieces for solid in piece.Solids
                     for points in map(_spots, solid.Faces) if points]
            wanted = shares(spots)
            for item in items:
                there = shares([[self._spot_at(p, item) for p in points]
                                for points in spots])
                if any(abs(a - b) > 0.5 for a, b in zip(wanted, there)):
                    raise KernelError(
                        "« {} » ne se répète pas seul ici : une copie ne "
                        "trouve pas la même arête ou la même face. Choisissez "
                        "aussi la fonction qu'il habille".format(dress.Label))

    @staticmethod
    def _spot_at(point, item):
        """Un point de l'original, sur l'occurrence ``item``."""
        if item[0] == "mirror":
            _, base, normal = item
            normal = normal / normal.Length
            return point - normal * (2 * (point - base).dot(normal))
        return item[1].multVec(point)

    def _check_pattern_dressing(self, pattern):
        """Une répétition ou une symétrie de fonctions."""
        sources = self._repeat_sources(pattern)
        if (self._dress_alone(sources)
                and not getattr(pattern, "Suppressed", False)):
            self._check_dressed_copies(sources, pattern.Shape,
                                       self._occurrences(pattern)[1:])
