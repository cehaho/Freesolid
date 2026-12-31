"""Géométrie du « Congé plein » : la face centrale disparaît sous un arrondi
tangent aux trois faces (flanc, centrale, flanc), comme le dessus d'une
nervure ou le fond d'une rainure.

Le congé du modeleur échoue au rayon exact ; l'arrondi se construit donc
directement. Une bille touche les trois faces à la fois. Selon les faces, elle
avance (``_Slide`` : cylindre), tourne autour d'un axe (``_Turn`` : tore) ou
grossit depuis le point commun aux trois plans (``_Grow`` : cône). Le
calcul se fait dans une section, où chaque face est une droite ou un cercle ;
les deux coins entre les faces et la bille, prolongés le long du trajet, sont
la matière à ôter (à ajouter au fond d'une rainure).

Le résultat est contrôlé ; une forme douteuse est refusée. Les refus sont des
``ValueError`` en français. Pas d'import FreeCAD au niveau du module.
"""

import math

from engine.facemove import (
    _middle, _smooth, _Topology, _inner_point, kind_of, outward_at)

#: Écart (mm) sous lequel deux points se confondent.
TOL = 1e-5
#: Écart (sinus) sous lequel deux directions se confondent.
ANGLE = 1e-7

APART = "les faces latérales doivent toucher la face centrale"
SHAPES = ("ces trois faces n'ont pas d'arrondi simple — il faut des flancs "
          "plans, ou des faces rondes autour du même axe")
SHORT = "un flanc est trop court pour cet arrondi"
TOUCHING = ("les deux flancs se touchent — choisissez-les de part et d'autre "
            "de la face centrale")
PARTIAL = ("l'arrondi ne couvre pas toute la face centrale — les flancs "
           "doivent la suivre d'un bout à l'autre, sans angle")
FAILED = "le modeleur ne sait pas arrondir ces faces"
END = ("l'arrondi bute sur une face courbe qu'il ne sait pas suivre — posez-le "
       "avant le congé qui borde la face centrale")


# ---------- section : droites et cercles ----------

class _Curve:
    """La trace d'une face dans la section : une droite, ou un cercle.
    ``normal`` va de la face vers la bille."""

    def __init__(self, point, normal, centre=None, radius=None):
        self.point, self.normal = point, normal
        self.centre, self.radius = centre, radius
        if centre is not None:
            inside = _dot(normal, _sub(centre, point)) > 0
            self.side = 1.0 if inside else -1.0

    def distance(self, p):
        """Distance signée, positive du côté de la bille."""
        if self.centre is None:
            return _dot(self.normal, _sub(p, self.point))
        return self.side * (self.radius - _norm(_sub(p, self.centre)))

    def gradient(self, p):
        if self.centre is None:
            return self.normal
        away = _sub(p, self.centre)
        size = _norm(away) or 1.0
        return (-self.side * away[0] / size, -self.side * away[1] / size)

    def foot(self, p):
        """Le point de la courbe le plus proche de ``p``."""
        gap, way = self.distance(p), self.gradient(p)
        return (p[0] - gap * way[0], p[1] - gap * way[1])


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _norm(a):
    return math.hypot(a[0], a[1])


def _solve(rows, right):
    """Système 3 × 3 (règle de Cramer) ; None s'il est dégénéré."""
    def det(m):
        return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
                - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
    whole = det(rows)
    if abs(whole) < 1e-12:
        return None
    return [det([[right[i] if j == k else rows[i][j] for j in range(3)]
                 for i in range(3)]) / whole for k in range(3)]


def inscribed(curves, first, last):
    """``(centre, rayon)`` du cercle tangent aux trois courbes, cherché près
    du segment ``first``-``last`` (la face centrale) ; None sans solution."""
    middle = curves[1]
    width = _norm(_sub(last, first))
    x, y = middle.foot(((first[0] + last[0]) / 2, (first[1] + last[1]) / 2))
    way = middle.gradient((x, y))
    r = width / 2
    x, y = x + r * way[0], y + r * way[1]
    for _ in range(60):
        gaps = [curve.distance((x, y)) - r for curve in curves]
        if max(abs(gap) for gap in gaps) < 1e-12 * max(width, 1.0):
            break
        step = _solve([[*curve.gradient((x, y)), -1.0] for curve in curves],
                      [-gap for gap in gaps])
        if step is None:
            return None
        x, y, r = x + step[0], y + step[1], r + step[2]
    else:
        if max(abs(c.distance((x, y)) - r) for c in curves) > 1e-9 * width:
            return None
    return ((x, y), r) if r > TOL else None


# ---------- trajets de la bille ----------

def _parallel(one, other):
    return one.cross(other).Length < ANGLE


def _on_axis(point, base, axis):
    return (point - base).cross(axis).Length < TOL


class _Slide:
    """La bille avance le long de ``axis``."""

    full = False

    def __init__(self, axis):
        import FreeCAD as App
        self.axis = App.Vector(axis).normalize()
        helper = (App.Vector(1, 0, 0) if abs(self.axis.x) < 0.7
                  else App.Vector(0, 1, 0))
        self.x = self.axis.cross(helper).normalize()
        self.y = self.axis.cross(self.x)

    def curve(self, surface, point, normal):
        kind = kind_of(surface)
        _, at = self.place(point)
        way = (normal.dot(self.x), normal.dot(self.y))
        if kind == "Plane" and abs(normal.dot(self.axis)) < ANGLE:
            return _Curve(at, way)
        if kind == "Cylinder" and _parallel(surface.Axis, self.axis):
            return _Curve(at, way, self.place(surface.Center)[1],
                          surface.Radius)
        return None

    def place(self, point):
        """``(avancée, point de la section)``."""
        return point.dot(self.axis), (point.dot(self.x), point.dot(self.y))

    def point(self, s, at):
        return self.axis * s + self.x * at[0] + self.y * at[1]

    def span(self, edges):
        ends = [self.place(v.Point)[0] for e in edges for v in e.Vertexes]
        return min(ends), max(ends)

    def near(self, s, _):
        return s

    def opened(self, low, high, low_open, high_open, box):
        reach = [self.place(box.getPoint(i))[0] for i in range(8)]
        if low_open:
            low = min(reach) - 1.0
        if high_open:
            high = max(reach) + 1.0
        return low, high

    def corner(self, low, high, section):
        return _section_face(self, low, section).extrude(
            self.axis * (high - low))


class _Turn:
    """La bille tourne autour de l'axe ; la section est (rayon, hauteur)."""

    def __init__(self, base, axis):
        import FreeCAD as App
        self.base = App.Vector(base)
        self.axis = App.Vector(axis).normalize()
        helper = (App.Vector(1, 0, 0) if abs(self.axis.x) < 0.7
                  else App.Vector(0, 1, 0))
        self.x = self.axis.cross(helper).normalize()
        self.y = self.axis.cross(self.x)
        self.full = False

    def curve(self, surface, point, normal):
        kind = kind_of(surface)
        s, at = self.place(point)
        way = (normal.dot(self._radial(s)), normal.dot(self.axis))
        if kind == "Plane":
            return _Curve(at, way) if _parallel(normal, self.axis) else None
        if kind == "Sphere":
            if not _on_axis(surface.Center, self.base, self.axis):
                return None
            return _Curve(at, way, (0.0, self.place(surface.Center)[1][1]),
                          surface.Radius)
        if (kind not in ("Cylinder", "Cone", "Toroid")
                or not _parallel(surface.Axis, self.axis)
                or not _on_axis(surface.Center, self.base, self.axis)):
            return None
        if kind == "Toroid":
            height = (surface.Center - self.base).dot(self.axis)
            return _Curve(at, way, (surface.MajorRadius, height),
                          surface.MinorRadius)
        return _Curve(at, way)

    def _radial(self, s):
        return self.x * math.cos(s) + self.y * math.sin(s)

    def place(self, point):
        away = point - self.base
        x, y = away.dot(self.x), away.dot(self.y)
        return math.atan2(y, x), (math.hypot(x, y), away.dot(self.axis))

    def point(self, s, at):
        return self.base + self._radial(s) * at[0] + self.axis * at[1]

    def span(self, edges):
        """L'arc couvert par les arêtes ; ``full`` s'il fait le tour."""
        arcs = []
        for edge in edges:
            first, last = edge.ParameterRange
            angles = [self.place(edge.valueAt(
                first + (last - first) * i / 12))[0] for i in range(13)]
            turn = sum(_turned(b - a) for a, b in zip(angles, angles[1:]))
            arcs.append((angles[0] if turn > 0 else angles[-1], abs(turn)))
        arcs.sort()
        start, end = arcs[0][0], arcs[0][0]
        gaps = []
        for low, size in arcs:
            if low > end:
                gaps.append((low - end, end, low))
            end = max(end, low + size)
        gaps.append((start + 2 * math.pi - end, end, start + 2 * math.pi))
        gap, low, high = max(gaps)
        if gap < 1e-6:
            self.full = True
            return start, start + 2 * math.pi
        return high - 2 * math.pi, low

    def near(self, s, middle):
        """L'angle ``s``, au tour le plus proche de ``middle``."""
        return middle + _turned(s - middle)

    def opened(self, low, high, low_open, high_open, _):
        free = 2 * math.pi - (high - low)
        # Deux bouts libres se partagent le vide, sans se rejoindre.
        grow = min(0.45 * free, math.pi / 2)
        return low - grow * low_open, high + grow * high_open

    def corner(self, low, high, section):
        return _section_face(self, low, section).revolve(
            self.base, self.axis, math.degrees(high - low))


class _Grow:
    """Trois plans qui se coupent en un point : la bille grossit en s'en
    éloignant. L'avancée est la hauteur sur l'axe du cône ; la section vaut
    pour une hauteur de 1."""

    full = False

    def __init__(self, apex, axis):
        self.apex, self.axis = apex, axis
        import FreeCAD as App
        helper = (App.Vector(1, 0, 0) if abs(axis.x) < 0.7
                  else App.Vector(0, 1, 0))
        self.x = axis.cross(helper).normalize()
        self.y = axis.cross(self.x)

    def curve(self, surface, point, normal):
        _, at = self.place(point)
        way = (normal.dot(self.x), normal.dot(self.y))
        size = _norm(way)
        return _Curve(at, (way[0] / size, way[1] / size))

    def place(self, point):
        away = point - self.apex
        s = away.dot(self.axis)
        scale = s if abs(s) > TOL else TOL
        return s, (away.dot(self.x) / scale, away.dot(self.y) / scale)

    def point(self, s, at):
        return self.apex + (self.axis + self.x * at[0] + self.y * at[1]) * s

    span = _Slide.span

    def near(self, s, _):
        return s

    def opened(self, low, high, low_open, high_open, box):
        reach = [self.place(box.getPoint(i))[0] for i in range(8)]
        if low_open:
            low = max(min(reach) - 1.0, low * 1e-3)
        if high_open:
            high = max(reach) + 1.0
        return low, high

    def corner(self, low, high, section):
        """Le coin entre deux sections semblables : deux plans, un morceau
        de cône, deux bouts."""
        import Part
        ends = [_section_face(self, s, section) for s in (low, high)]
        points = [[self.point(s, at) for at in
                   (section["corner"], section["side"], section["middle"])]
                  for s in (low, high)]
        (p, a, c), (q, b, d) = points
        skin = Part.makeLine(a, b)
        turn = math.degrees(_angle(section["side"], section["middle"]))
        skin = skin.revolve(self.apex, self.axis, turn)
        flats = [Part.Face(Part.makePolygon(loop + [loop[0]]))
                 for loop in ([p, a, b, q], [p, c, d, q])]
        shell = Part.makeShell(ends + flats + list(skin.Faces))
        shell.sewShape()
        solid = Part.makeSolid(shell)
        if solid.Volume < 0:
            solid.reverse()
        return solid


def _turned(angle):
    """L'angle ramené entre -180° et 180°."""
    return math.remainder(angle, 2 * math.pi)


def _angle(one, other):
    return _turned(math.atan2(other[1], other[0])
                   - math.atan2(one[1], one[0]))


def _section_face(path, s, section):
    """La section d'un coin, posée à l'avancée ``s`` : le flanc, la bille,
    la face centrale."""
    import Part

    def at(point):
        return path.point(s, point)

    def edge(curve, start, end):
        if curve.centre is None:
            return Part.makeLine(at(start), at(end))
        half = _sub(((start[0] + end[0]) / 2, (start[1] + end[1]) / 2),
                    curve.centre)
        size = curve.radius / _norm(half)
        return Part.Arc(at(start), at((curve.centre[0] + half[0] * size,
                                       curve.centre[1] + half[1] * size)),
                        at(end)).toShape()

    centre, radius = section["centre"], section["radius"]
    out = _sub(section["corner"], centre)
    size = radius / _norm(out)
    # La bille passe au plus près du coin.
    ball = Part.Arc(
        at(section["side"]),
        at((centre[0] + out[0] * size, centre[1] + out[1] * size)),
        at(section["middle"])).toShape()
    return Part.Face(Part.Wire(Part.__sortEdges__([
        edge(section["flank"], section["corner"], section["side"]), ball,
        edge(section["top"], section["middle"], section["corner"])])))


def _paths(faces):
    """Les trajets possibles d'une bille entre trois faces
    ``(surface, point, normale vers la bille)``."""
    import FreeCAD as App
    rounds = [s for s, _, _ in faces if kind_of(s) != "Plane"]
    if not rounds:
        normals = [n for _, _, n in faces]
        volume = normals[0].dot(normals[1].cross(normals[2]))
        if abs(volume) < ANGLE:
            axis = max((a.cross(b) for a in normals for b in normals),
                       key=lambda v: v.Length)
            return [_Slide(axis)] if axis.Length > ANGLE else []
        rows = [list(n) for n in normals]
        apex = _solve(rows, [n.dot(p) for _, p, n in faces])
        axis = _solve(rows, [1.0, 1.0, 1.0])
        if apex is None or axis is None:
            return []
        return [_Grow(App.Vector(*apex), App.Vector(*axis).normalize())]
    found = []
    for surface in rounds:
        if kind_of(surface) == "Sphere":
            flats = [n for s, _, n in faces if kind_of(s) == "Plane"]
            found += [_Turn(surface.Center, n) for n in flats]
        elif kind_of(surface) in ("Cylinder", "Cone", "Toroid"):
            found.append(_Turn(surface.Center, surface.Axis))
            if kind_of(surface) == "Cylinder":
                found.append(_Slide(surface.Axis))
    return found


# ---------- les trois faces ----------

def _shared(topology, one, other):
    return [e for e, neighbour in topology.around[one] if neighbour == other]


def _convex(topology, edge, one, other):
    """L'arête entre deux faces dépasse-t-elle (True) ou rentre-t-elle ?
    None si les faces se raccordent sans angle."""
    if _smooth(topology.faces, edge, one, other):
        return None
    point = _middle(edge)
    a = outward_at(topology.faces[one], point)
    b = outward_at(topology.faces[other], point)
    first, last = edge.ParameterRange
    along = edge.tangentAt((first + last) / 2)
    into = b.cross(along).normalize()
    face = topology.faces[other]
    step = max(1e-4, min(1e-2, edge.Length * 1e-3))
    import Part
    gaps = [face.distToShape(Part.Vertex(point + into * (step * way)))[0]
            for way in (1, -1)]
    if gaps[1] < gaps[0]:
        into = into * -1
    return into.dot(a) < 0


def _grown(topology, sides, centre):
    """Les groupes de faces, prolongés à leurs voisines tangentes tant
    qu'elles bordent encore l'arrondi."""
    sides = [set(side) for side in sides]
    centre = set(centre)

    def touches(face, group):
        return any(_shared(topology, face, other) for other in group)

    def tangent(face):
        return {other for edge, other in topology.around[face]
                if _smooth(topology.faces, edge, face, other)}

    kind = _kind(topology, sides, centre)
    while True:
        taken = sides[0] | sides[1] | centre
        fresh = None
        for face in sorted(centre):
            for other in sorted(tangent(face) - taken):
                if all(touches(other, side) and any(
                        _convex(topology, edge, near, other) == kind
                        for near in side
                        for edge in _shared(topology, near, other))
                        for side in sides):
                    fresh = (centre, other)
        for side in sides if fresh is None else ():
            for face in sorted(side):
                for other in sorted(tangent(face) - taken):
                    if any(_convex(topology, edge, near, other) == kind
                           for near in centre
                           for edge in _shared(topology, near, other)):
                        fresh = (side, other)
        if fresh is None:
            return sides, centre, kind
        fresh[0].add(fresh[1])


def _kind(topology, sides, centre):
    """True : une arête vive à arrondir (nervure) ; False : un creux."""
    found = set()
    for side in sides:
        edges = [(edge, face, middle) for face in side for middle in centre
                 for edge in _shared(topology, face, middle)]
        if not edges:
            raise ValueError(APART)
        found |= {_convex(topology, *item) for item in edges}
    found.discard(None)
    if len(found) != 1:
        raise ValueError(SHAPES)
    return found.pop()


class _Stretch:
    """Un tronçon : un flanc, la face centrale, l'autre flanc, et le trajet
    de la bille entre eux."""

    def __init__(self, topology, names, path, curves, corners, ball):
        self.names, self.path, self.curves = names, path, curves
        self.corners = corners
        self.centre, self.radius = ball
        self.feet = [curve.foot(self.centre) for curve in curves]
        self.reach = 1.001 * max(_norm(_sub(c, self.centre)) for c in corners)
        self.edges = [_shared(topology, names[i], names[1]) for i in (0, 2)]
        spans = [path.span(edges) for edges in self.edges]
        middle = sum(spans[0]) / 2
        shift = path.near(sum(spans[1]) / 2, middle) - sum(spans[1]) / 2
        spans[1] = (spans[1][0] + shift, spans[1][1] + shift)
        self.spans = spans
        self.low = max(span[0] for span in spans)
        self.high = min(span[1] for span in spans)

    def misfit(self, topology):
        """None si la bille touche vraiment les trois faces ; sinon le
        refus."""
        import Part
        if self.high - self.low < TOL:
            return SHAPES
        if isinstance(self.path, _Grow) and self.low < TOL:
            return TOUCHING
        gaps = []
        # Au milieu, ou plus loin si un trou coupe la face à cet endroit.
        for part in (0.5, 0.25, 0.75, 0.1, 0.9):
            s = self.low + part * (self.high - self.low)
            gaps.append([topology.faces[name].distToShape(Part.Vertex(
                self.path.point(s, foot)))[0] for name, foot
                in zip(self.names, self.feet)])
        near = [min(gap[i] for gap in gaps) < 1e-4 for i in range(3)]
        return None if all(near) else SHORT if near[1] else SHAPES

    def close(self, stretches, box):
        """Les deux bouts : au raccord avec le tronçon voisin, sinon au-delà
        de la pièce."""
        others = [edge for stretch in stretches if stretch is not self
                  for edges in stretch.edges for edge in edges]
        if self.path.full:
            self.ends = (self.low, self.high)
            return
        stops = [[], []]
        middle = (self.low + self.high) / 2
        for edges, span in zip(self.edges, self.spans):
            for vertex in [v for edge in edges for v in edge.Vertexes]:
                s = self.path.near(self.path.place(vertex.Point)[0], middle)
                for end in (0, 1):
                    if abs(s - span[end]) < TOL and any(
                            (v.Point - vertex.Point).Length < TOL
                            for edge in others for v in edge.Vertexes):
                        stops[end].append(s)
        low = max(stops[0]) if stops[0] else self.low
        high = min(stops[1]) if stops[1] else self.high
        self.ends = self.path.opened(low, high, not stops[0], not stops[1],
                                     box)

    def holds(self, point):
        """Le point est-il sur le passage de ce tronçon ?"""
        s, at = self.path.place(point)
        s = self.path.near(s, sum(self.ends) / 2)
        return (self.ends[0] - TOL < s < self.ends[1] + TOL
                and _norm(_sub(at, self.centre)) < self.reach)

    def tools(self):
        """Les deux coins, sur toute la longueur du tronçon."""
        found = []
        for i, corner in ((0, self.corners[0]), (2, self.corners[1])):
            found.append(self.path.corner(*self.ends, {
                "corner": corner, "side": self.feet[i],
                "middle": self.feet[1], "flank": self.curves[i],
                "top": self.curves[1], "centre": self.centre,
                "radius": self.radius}))
        return found


def _stretch(topology, names, outside):
    """Le tronçon de ces trois faces (flanc, centrale, flanc), ou le
    refus."""
    edges = [_shared(topology, names[i], names[1]) for i in (0, 2)]
    if not all(edges):
        return APART
    refusal = SHAPES
    points = [_middle(edges[0][0]), _middle(edges[0][0]),
              _middle(edges[1][0])]
    faces = [(topology.surfaces[name], point, outward_at(
        topology.faces[name], point) * (-1 if outside else 1))
        for name, point in zip(names, points)]
    for path in _paths(faces):
        curves = [path.curve(*face) for face in faces]
        if None in curves:
            continue
        corners = [path.place(points[0])[1], path.place(points[2])[1]]
        ball = inscribed(curves, *corners)
        if ball is None:
            continue
        try:
            stretch = _Stretch(topology, names, path, curves, corners, ball)
            problem = stretch.misfit(topology)
        except Exception:  # noqa: BLE001 - le modeleur refuse ce trajet
            continue
        if problem is None:
            return stretch
        if problem != SHAPES:
            refusal = problem
    return refusal


# ---------- les bouts ----------

def _behind(face, surface, point, box):
    """``(solide, matière dedans ?)`` : ce que borde la surface, prolongée,
    d'une face où l'arrondi bute."""
    import Part
    import FreeCAD as App
    size = 4 * box.DiagonalLength + 10
    normal = outward_at(face, point)
    kind = kind_of(surface)
    if kind == "Plane":
        side = normal.cross(App.Vector(1, 0, 0) if abs(normal.x) < 0.7
                            else App.Vector(0, 1, 0)).normalize()
        up = normal.cross(side)
        ring = [point + side * (size * a) + up * (size * b)
                for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1))]
        return (Part.Face(Part.makePolygon(ring)).extrude(normal * -size),
                True)
    if kind == "Sphere":
        away = point - surface.Center
        return (Part.makeSphere(surface.Radius, surface.Center),
                away.dot(normal) > 0)
    if kind not in ("Cylinder", "Cone"):
        raise ValueError(END)
    axis = App.Vector(surface.Axis).normalize()
    foot = surface.Center + axis * (point - surface.Center).dot(axis)
    away = point - foot
    inside = away.dot(normal) > 0
    if kind == "Cylinder":
        return (Part.makeCylinder(surface.Radius, 2 * size,
                                  foot - axis * size, axis), inside)
    slope = -normal.dot(axis) / normal.dot(away) * away.Length
    low, high = -size, size
    if abs(slope) > 1e-9:
        tip = -away.Length / slope
        if tip < 0:
            low = max(low, tip)
        else:
            high = min(high, tip)
    ends = [away.Length + slope * reach for reach in (low, high)]
    # La pointe du cône, exactement : un rayon de 1e-15 serait refusé.
    ends = [0.0 if radius < TOL else radius for radius in ends]
    return (Part.makeCone(*ends, high - low, foot + axis * low, axis),
            inside)


def _stopped(topology, tool, stretch, group, outside, box):
    """Le coin, arrêté aux faces qui se dressent au bout de la face
    centrale (ou, au fond d'une rainure, là où elle débouche)."""
    done = []
    for edge, _, other in topology.outer({stretch.names[1]}):
        if other in group or other in done:
            continue
        point = _middle(edge)
        if not (stretch.holds(point) or any(
                stretch.holds(v.Point) for v in edge.Vertexes)):
            continue
        convex = _convex(topology, edge, stretch.names[1], other)
        if convex is None:
            raise ValueError(END)
        if convex == outside:
            continue
        done.append(other)
        solid, inside = _behind(topology.faces[other],
                                topology.surfaces[other], point, box)
        # Nervure : hors de la matière d'en face ; rainure : dedans.
        tool = tool.cut(solid) if inside == outside else tool.common(solid)
    return tool


# ---------- le calcul ----------

def full_round(shape, side1, centre, side2):
    """``(forme, [(opération, outil)])`` : la forme arrondie, et ce qu'il
    suffit d'ôter (``Cut``) ou d'ajouter (``Fuse``) pour l'obtenir."""
    import Part
    topology = _Topology(shape)
    picked = [set(side1), set(side2), set(centre)]
    if not all(picked) or len(set().union(*picked)) != sum(
            len(group) for group in picked):
        raise ValueError("choisissez trois faces différentes")
    sides, middles, outside = _grown(topology, picked[:2], picked[2])
    found = [_stretch(topology, (one, middle, two), outside)
             for middle in sorted(middles) for one in sorted(sides[0])
             for two in sorted(sides[1])]
    stretches = [item for item in found if isinstance(item, _Stretch)]
    if not stretches:
        raise ValueError(next((reason for reason in (TOUCHING, SHORT)
                               if reason in found), SHAPES))
    box = shape.BoundBox
    group = sides[0] | sides[1] | middles
    tops = [topology.faces[i] for i in sorted(middles)]
    pieces = []
    try:
        for stretch in stretches:
            stretch.close(stretches, box)
            for tool in stretch.tools():
                if not tool.isValid() or tool.Volume < 0:
                    raise ValueError(FAILED)
                tool = _stopped(topology, tool, stretch, group, outside, box)
                part = tool.common(shape) if outside else tool.cut(shape)
                pieces += [(stretch, solid) for solid in part.Solids
                           if min(solid.distToShape(top)[0]
                                  for top in tops) < TOL
                           and _on_top(solid, stretch)]
        if not pieces:
            raise ValueError(FAILED)
        _covered(topology, pieces, middles, group)
        tool = Part.makeCompound([solid for _, solid in pieces])
        result = shape.cut(tool) if outside else shape.fuse(tool)
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001 - OCCT dit « BRep_API »
        raise ValueError(FAILED) from exc
    expected = shape.Volume + (-1 if outside else 1) * tool.Volume
    if (not result.isValid() or len(result.Solids) != len(shape.Solids)
            or abs(result.Volume - expected) > 1e-5 * shape.Volume):
        raise ValueError(FAILED)
    return result, [("Cut" if outside else "Fuse", tool)]


def _on(stretch, face, which):
    """La face d'un coin est-elle sur la trace ``which`` du tronçon ?"""
    points = [_inner_point(face)] + [v.Point for v in face.Vertexes]
    return all(abs(stretch.curves[which].distance(
        stretch.path.place(point)[1])) < 1e-4 for point in points)


def _on_top(solid, stretch):
    return any(_on(stretch, face, 1) for face in solid.Faces)


def _covered(topology, pieces, middles, group):
    """Les coins doivent prendre toute la face centrale, et ne mordre les
    flancs que là où ils existent."""
    def within(face, name):
        return face.common(topology.faces[name]).Area

    total = 0.0
    for stretch, solid in pieces:
        for face in solid.Faces:
            if _on(stretch, face, 1):
                total += within(face, stretch.names[1])
            else:
                for which in (0, 2):
                    if _on(stretch, face, which):
                        held = sum(within(face, name) for name in group)
                        if held < face.Area * (1 - 1e-4) - TOL:
                            raise ValueError(SHORT)
    wanted = sum(topology.faces[name].Area for name in middles)
    if abs(total - wanted) > 1e-4 * wanted:
        raise ValueError(PARTIAL)
