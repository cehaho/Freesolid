"""Enroulement : la géométrie d'un dessin plat enroulé sur un cylindre.

Un dessin plat se lit dans le repère ``(t, axe)`` : ``x`` le long du tour,
``y`` le long de l'axe. L'enrouler, c'est prendre ``x / R`` pour angle : les
longueurs se gardent sur la face, comme une étiquette qu'on colle.

Chaque contour devient un solide entre deux rayons : deux peaux posées sur
des cylindres et des côtés réglés. Les courbes se tracent dans les
coordonnées des cylindres : le volume est exact, pas approché.

Deux pièges d'OCCT, évités ici : une courbe fermée d'un seul tenant sort
fausse (elle se coupe en quarts), et une peau à contour troué fait planter
FreeCAD (chaque trou est un solide à part, soustrait du premier).

Les imports FreeCAD restent dans les fonctions ; ``radii``, ``unit`` et
``cross`` sont testées en CI.
"""

import math


def unit(v):
    length = math.sqrt(sum(c * c for c in v))
    return [c / length for c in v]


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0]]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def radii(radius, depth, emboss, bore):
    """Rayons de l'outil, le petit d'abord. ``bore`` : la face est celle
    d'un alésage, la matière est autour. ``ValueError`` avec le refus."""
    if not depth > 0:
        raise ValueError("enroulement : la profondeur doit être positive")
    if emboss != bore:  # la forme s'éloigne de l'axe
        return radius, radius + depth
    if depth >= radius - 1e-6:
        raise ValueError("enroulement : la profondeur dépasse le rayon du "
                         "cylindre")
    return radius - depth, radius


def reference(axis):
    """``(haut, devant)`` d'un cylindre d'axe ``axis`` : l'axe dans le sens
    des coordonnées positives, et la direction de l'angle 0, celle qui
    regarde la vue de face (le dessus si l'axe la traverse)."""
    up = unit(axis)
    main = max(range(3), key=lambda i: (round(abs(up[i]), 6), i))
    if up[main] < 0:
        up = [-c for c in up]
    seen = [0.0, 0.0, 1.0] if main == 1 else [0.0, -1.0, 0.0]
    along = dot(seen, up)
    return up, unit([s - along * u for s, u in zip(seen, up)])


def turned(front, up, angle):
    """``front`` tourné de ``angle`` degrés autour de ``up``."""
    side = cross(up, front)
    a = math.radians(angle)
    return [f * math.cos(a) + s * math.sin(a) for f, s in zip(front, side)]


def cylinder_of(face):
    """``(centre, axe, rayon, alésage ?)`` d'une face cylindrique, ou
    None."""
    surface = face.Surface
    if type(surface).__name__ != "Cylinder":
        return None
    u0, u1, v0, v1 = face.ParameterRange
    u, v = (u0 + u1) / 2, (v0 + v1) / 2
    center, axis = surface.Center, surface.Axis
    out = face.valueAt(u, v) - center
    out = out - axis * out.dot(axis)
    return (list(center), unit(list(axis)), surface.Radius,
            face.normalAt(u, v).dot(out) < 0)


def middle_of(face, center, up, front):
    """``(angle, hauteur)`` du milieu d'une face cylindrique : l'angle en
    degrés depuis ``front``, 0 quand elle fait le tour."""
    import FreeCAD as App
    u0, u1, v0, v1 = face.ParameterRange
    point = face.valueAt((u0 + u1) / 2, (v0 + v1) / 2) - App.Vector(*center)
    height = point.dot(App.Vector(*up))
    if u1 - u0 > 2 * math.pi - 1e-6:
        return 0.0, height
    side = cross(up, front)
    return math.degrees(math.atan2(
        point.dot(App.Vector(*side)), point.dot(App.Vector(*front)))), height


def wrap(faces, center, up, front, radius, depth, emboss, bore, mirror=False):
    """Le solide des faces planes ``faces`` (dans le plan XY : x le long du
    tour, y le long de l'axe) enroulées sur le cylindre. ``front`` : la
    direction de ``x = 0``. ``mirror`` : x tourne dans l'autre sens."""
    import FreeCAD as App
    low, high = radii(radius, depth, emboss, bore)
    left = min(face.BoundBox.XMin for face in faces)
    right = max(face.BoundBox.XMax for face in faces)
    if right - left > 2 * math.pi * radius - 1e-3:
        raise ValueError("enroulement : le dessin est plus long que le tour "
                         "du cylindre")
    sign = -1.0 if mirror else 1.0
    # La couture du cylindre se met à l'opposé du milieu du dessin.
    turn = sign * (left + right) / 2 / radius + math.pi
    solids = []
    for face in faces:
        outer, holes = None, []
        for wire in face.Wires:
            solid = _region(wire, radius, sign, turn, low, high)
            if wire.isSame(face.OuterWire):
                outer = solid
            else:
                holes.append(solid)
        for hole in holes:
            outer = outer.cut(hole)
        solids += outer.Solids
    if not solids or not all(s.isValid() for s in solids):
        raise ValueError("enroulement : le modeleur ne sait pas enrouler ce "
                         "dessin")
    out = turned(front, up, math.degrees(turn))
    frame = App.Rotation(App.Vector(*out), App.Vector(*cross(up, out)),
                         App.Vector(*up), "ZXY")
    place = App.Placement(App.Vector(*center), frame)
    for solid in solids:
        solid.Placement = place.multiply(solid.Placement)
    return _joined(solids)


def _joined(solids):
    """Un seul outil : fondu quand des morceaux peuvent se toucher (les
    lettres de certaines polices)."""
    import Part
    if len(solids) == 1:
        return solids[0]
    boxes = [s.BoundBox for s in solids]
    if any(a.intersect(b) for i, a in enumerate(boxes)
           for b in boxes[i + 1:]):
        return solids[0].multiFuse(solids[1:])
    return Part.makeCompound(solids)


def _region(wire, radius, sign, turn, low, high):
    """Le solide d'un contour fermé, entre les rayons ``low`` et ``high``,
    autour de l'axe Z."""
    import Part
    curves = [curve for edge in wire.OrderedEdges
              for curve in _unrolled(edge, radius, sign, turn)]
    skins, sides = [], []
    for value in (low, high):
        surface = Part.Cylinder()
        surface.Radius = value
        edges = [curve.toShape(surface) for curve in curves]
        skin = Part.Face(surface, Part.Wire(Part.__sortEdges__(edges)))
        skin.validate()
        skins.append(skin)
        sides.append(edges)
    walls = [Part.makeRuledSurface(a, b) for a, b in zip(*sides)]
    shell = Part.makeShell(skins + walls)
    if not shell.isClosed():
        shell.sewShape()
    solid = Part.Solid(shell)
    if solid.Volume < 0:
        solid.reverse()
    return solid


def _unrolled(edge, radius, sign, turn):
    """L'arête plane en courbes ``(angle, hauteur)``, sans courbe fermée ni
    arc de plus d'un quart de tour."""
    from FreeCAD import Base
    from Part import Geom2d

    def flat(point):
        return Base.Vector2d(sign * point.x / radius - turn, point.y)
    first, last = edge.ParameterRange
    curve = edge.Curve
    kind = type(curve).__name__
    if kind in ("Line", "LineSegment"):
        return [Geom2d.Line2dSegment(flat(edge.valueAt(first)),
                                     flat(edge.valueAt(last)))]
    count = 1
    if kind in ("Circle", "Ellipse"):
        count = max(1, math.ceil((last - first) / (math.pi / 2) - 1e-9))
    if edge.isClosed():
        count = max(count, 4)
    pieces = []
    for i in range(count):
        spline = curve.toBSpline(first + (last - first) * i / count,
                                 first + (last - first) * (i + 1) / count)
        piece = Geom2d.BSplineCurve2d()
        piece.buildFromPolesMultsKnots(
            [flat(p) for p in spline.getPoles()], spline.getMultiplicities(),
            spline.getKnots(), False, spline.Degree, spline.getWeights())
        pieces.append(piece)
    return pieces
