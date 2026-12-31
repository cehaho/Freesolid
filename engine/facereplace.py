"""Remplacer une face du solide par une surface : la géométrie.

Seule la face choisie va à la surface, le long de sa normale. Au-dessus
d'elle, la matière s'ajoute en prisme ; en dessous, elle part jusqu'à la
surface. Les parois qui descendent de la face se raccourcissent avec elle ;
ce qui monte à son bord (l'autre aile d'une équerre, un bossage) reste.
Un résultat douteux est refusé. Pas d'import FreeCAD au niveau du module.
"""

from engine.facemove import (
    TOL, _checked, _combined, _middle, _Topology, outward_at,
)

UNCOVERED = ("la surface ne remplace pas cette face — elle doit couvrir "
             "toute la face")
TOO_MUCH = ("remplacer cette face emporterait d'autres parties de la pièce — "
            "choisissez une surface plus proche de la face")
FAILED = "le modeleur ne sait pas remplacer cette face par cette surface"


def _descends(topology, edge, other, normal):
    """La face voisine part-elle vers le bas depuis cette arête ? Sinon
    (elle monte, ou prolonge la face à plat), elle doit rester."""
    face = topology.faces[other]
    point = _middle(edge)
    tangent = edge.tangentAt((edge.FirstParameter + edge.LastParameter) / 2)
    across = outward_at(face, point).cross(tangent)
    if across.Length < 1e-9:
        return False
    across.normalize()
    step = 0.05 * min(edge.Length, face.BoundBox.DiagonalLength)
    for _ in range(12):
        for sign in (1, -1):
            near = point + across * sign * step
            near = face.Surface.value(*face.Surface.parameter(near))
            if ((near - point).Length > step / 2
                    and face.isInside(near, TOL, False)):
                return (near - point).dot(normal) < -1e-9
        step /= 2
    return False


def _taken(shape, topology, index, normal, above, reach):
    """Les morceaux de la pièce entre la face et la surface plus basse."""
    face = topology.faces[index]
    over = shape.common(above)
    if not over.Solids:
        return []
    walls = [edge.extrude(normal * -reach)
             for edge, other in topology.around[index]
             if not _descends(topology, edge, other, normal)]
    if walls:
        over = over.generalFuse(walls)[0]
    pieces = [piece for piece in over.Solids
              if piece.common(face).Area > 1e-6 * face.Area]
    points = [v.Point for v in face.Vertexes] + face.tessellate(0.1)[0]
    top = max(p.dot(normal) for p in points)
    slack = 1e-3 if face.Surface.TypeId == "Part::GeomPlane" else 0.1
    for piece in pieces:
        heights = [p.dot(normal) for p in piece.tessellate(0.1)[0]]
        if max(heights) > top + slack:
            raise ValueError(TOO_MUCH)
    return pieces


def replace_face(shape, index, surface):
    """``shape``, sa face ``index`` portée à ``surface``. ``ValueError`` avec
    la raison quand la forme serait fausse."""
    topology = _Topology(shape)
    face = topology.faces[index]
    u0, u1, v0, v1 = face.ParameterRange
    normal = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
    reach = 2 * shape.BoundBox.united(surface.BoundBox).DiagonalLength
    try:
        above = surface.extrude(normal * 3 * reach)
        below = surface.extrude(normal * -3 * reach)
        up = face.extrude(normal * reach)
        for column in (up, face.extrude(normal * -reach)):
            covered = (column.common(above).Volume
                       + column.common(below).Volume)
            if abs(covered - column.Volume) > 1e-4 * column.Volume:
                raise ValueError(UNCOVERED)
        tiny = 1e-9 * max(shape.Volume, 1.0)
        adds = [s for s in up.common(below).Solids if s.Volume > tiny]
        cuts = [s for s in _taken(shape, topology, index, normal, above,
                                  reach) if s.Volume > tiny]
        if not adds and not cuts:
            return shape
        result, _ = _combined(shape, adds, cuts)
        if len(result.Solids) != len(shape.Solids):
            raise ValueError(TOO_MUCH)
        return _checked(shape, result)
    except Exception as exc:  # noqa: BLE001 — OCCT, ou un refus
        if str(exc) in (UNCOVERED, TOO_MUCH):
            raise
        raise ValueError(FAILED) from exc
