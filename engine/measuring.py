"""Mesurer : ce que vaut un élément seul, et ce qui sépare deux éléments.

Un élément donne ses cotes (longueur, rayon, aire, angle d'un arc) et sa
référence ``(genre, point, direction)`` :

- ``axis`` : l'axe d'une face ronde ; ``circle`` : celui d'une arête ronde ;
- ``line`` : une arête droite ; ``plane`` : une face plane (sa normale) ;
- ``point`` : le centre d'une sphère, sans direction.

Deux références donnent l'angle, l'entraxe et l'écart droit. Une courbe ou
une surface quelconque n'a pas de référence : il reste sa longueur ou son
aire, et la distance la plus courte. Le module n'importe pas FreeCAD.
"""

import math

#: Sinus en dessous duquel deux directions sont parallèles.
_PARALLEL = 1e-7

_AXES = ("axis", "circle")
_STRAIGHT = ("axis", "circle", "line")


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _norm(a):
    return math.sqrt(_dot(a, a))


def _between(a, b):
    """L'écart entre deux références, prolongées à l'infini ; None si elles
    se croisent forcément (un plan et une droite qui le perce)."""
    (kind_a, p, u), (kind_b, q, v) = a, b
    gap = _sub(q, p)
    if kind_a == "point" and kind_b == "point":
        return _norm(gap)
    if kind_a == "point":
        return _between(b, a)
    if kind_b == "point":
        return (abs(_dot(gap, u)) if kind_a == "plane"
                else _norm(_cross(gap, u)))
    cross = _cross(u, v)
    sine = _norm(cross)
    if kind_a == "plane" or kind_b == "plane":
        if kind_a == kind_b:
            return abs(_dot(gap, u)) if sine < _PARALLEL else None
        normal = u if kind_a == "plane" else v
        return abs(_dot(gap, normal)) if abs(_dot(u, v)) < _PARALLEL else None
    if sine < _PARALLEL:
        return _norm(_cross(gap, u))
    return abs(_dot(gap, cross)) / sine


def _angle(a, b):
    """L'angle en degrés, de 0 à 90. L'axe d'une arête ronde ne compte que
    face à un autre axe : cliquer un cercle puis un bord de la même face
    n'attend pas « 90° »."""
    (kind_a, _, u), (kind_b, _, v) = a, b
    if "point" in (kind_a, kind_b):
        return None
    if "circle" in (kind_a, kind_b) and not (
            kind_a in _AXES and kind_b in _AXES):
        return None
    angle = math.degrees(math.atan2(_norm(_cross(u, v)), abs(_dot(u, v))))
    # La direction d'un plan est sa normale.
    return 90.0 - angle if (kind_a == "plane") != (kind_b == "plane") else angle


def relate(a, b):
    """Ce que deux références se disent : ``angle`` ; ``axis_distance``
    (l'entraxe si ``centers`` vaut 2, l'écart d'un axe ou d'un centre à une
    droite ou un plan s'il vaut 1) ; ``normal_distance``, l'écart droit de
    deux plans ou droites parallèles. Seules les valeurs qui existent."""
    if a is None or b is None:
        return {}
    found = {}
    angle = _angle(a, b)
    if angle is not None:
        found["angle"] = angle
    centers = sum(ref[0] in _AXES + ("point",) for ref in (a, b))
    gap = _between(a, b)
    if gap is None:
        return found
    if centers:
        found["axis_distance"] = gap
        found["centers"] = centers
    elif (angle is not None and angle < 1e-5):
        found["normal_distance"] = gap
    return found


def _ref(kind, point, direction=None):
    direction = None if direction is None else tuple(direction)
    if direction is not None:
        length = _norm(direction)
        direction = tuple(c / length for c in direction)
    return (kind, tuple(point), direction)


def describe_edge(edge):
    """``(cotes, référence)`` d'une arête."""
    found = {"shape": "curve", "length": float(edge.Length)}
    try:
        curve = edge.Curve
        kind = curve.TypeId
    except Exception:  # noqa: BLE001 — courbe que FreeCAD ne sait pas nommer
        return found, None
    if kind in ("Part::GeomLine", "Part::GeomLineSegment"):
        found["shape"] = "line"
        points = [edge.valueAt(edge.FirstParameter),
                  edge.valueAt(edge.LastParameter)]
        return found, _ref("line", points[0], points[1] - points[0])
    if kind == "Part::GeomCircle":
        sweep = math.degrees(abs(edge.LastParameter - edge.FirstParameter))
        full = sweep > 360 - 1e-6
        found.update(shape="circle" if full else "arc",
                     radius=float(curve.Radius), center=list(curve.Center))
        if not full:
            found["sweep"] = sweep
        return found, _ref("circle", curve.Center, curve.Axis)
    return found, None


def describe_face(face):
    """``(cotes, référence)`` d'une face."""
    found = {"shape": "surface", "area": float(face.Area)}
    try:
        surface = face.Surface
        kind = surface.TypeId
    except Exception:  # noqa: BLE001 — surface que FreeCAD ne sait pas nommer
        return found, None
    if kind == "Part::GeomPlane":
        found["shape"] = "plane"
        return found, _ref("plane", surface.Position, surface.Axis)
    if kind == "Part::GeomCylinder":
        found.update(shape="cylinder", radius=float(surface.Radius))
        return found, _ref("axis", surface.Center, surface.Axis)
    if kind == "Part::GeomCone":
        # L'angle d'un cône se cote d'un bord à l'autre (fraisure à 90°).
        found.update(shape="cone", cone_angle=2 * math.degrees(
            abs(surface.SemiAngle)))
        return found, _ref("axis", surface.Center, surface.Axis)
    if kind == "Part::GeomSphere":
        found.update(shape="sphere", radius=float(surface.Radius),
                     center=list(surface.Center))
        return found, _ref("point", surface.Center)
    if kind == "Part::GeomToroid":
        found.update(shape="torus", radius=float(surface.MinorRadius),
                     major_radius=float(surface.MajorRadius))
        return found, _ref("axis", surface.Center, surface.Axis)
    return found, None
