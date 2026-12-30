"""Courbes guides d'un lissage : la matière passe par elles.

Le lissage de FreeCAD ne prend que des profils. On calcule donc les sections
intermédiaires : celles du lissage sans guide, déformées pour passer par les
guides, posées dans des objets cachés que le lissage natif relie. Le lissage
reste une fonction native : fusion, enlèvement et corps concernés sont ceux
des autres. ``_refresh_loft_guides`` recalcule les sections quand un profil
ou une guide change ; dans FreeCAD seul, elles restent telles quelles.

Déformation d'une section, d'après l'écart ``d`` de chaque guide au lissage
sans guide : la transformation affine la plus légère qui donne ces écarts
(un rond reste rond ou devient ovale, une arête droite reste droite) ; avec
une seule guide, le point opposé ne bouge pas. Ce qu'elle ne peut pas
donner, à partir de quatre guides, se répartit le long du contour.

``SectionField`` est de la géométrie pure sur des formes ``Part``. Pas
d'import FreeCAD au niveau du module.
"""

import hashlib
import math

#: Distance admise entre une guide et un profil qu'elle doit toucher, mm.
CONTACT = 0.01
#: Intervalles entre deux profils, le plus petit nombre qui suit les
#: guides ; points par arête d'une section.
STEPS = (16, 32)
POINTS = 16
#: Degré d'une section d'un seul tenant, mm d'écart admis pour elle. C'est
#: la forme que FreeCAD donne à un cercle dans un lissage : ses sections
#: voisines dans la même forme gardent une surface légère, dix fois plus
#: rapide à afficher.
DEGREE = 14
FIT = 1e-4


class GuideError(ValueError):
    """Une guide ou un profil que le calcul ne prend pas."""


def spread(positions, breaks, values):
    """Répartit ``values`` (des nombres) le long d'un contour fermé de
    longueur 1, connus aux ``positions`` croissantes. Rend ``f(s)`` ->
    (valeur, pente) : dérivable, sauf aux positions ``breaks`` (un coin vif
    du profil), où le trait est libre de casser."""
    count = len(positions)

    def gap(i):
        return (positions[(i + 1) % count] - positions[i]) % 1.0 or 1.0

    secants = [(values[(i + 1) % count] - values[i]) / gap(i)
               for i in range(count)]
    slopes = []
    for i in range(count):
        before, after = gap(i - 1), gap(i)
        slopes.append((secants[i - 1] * after + secants[i] * before)
                      / (before + after))

    def at(s):
        s %= 1.0
        i = max((k for k in range(count) if positions[k] <= s),
                default=count - 1)
        width = gap(i)
        t = ((s - positions[i]) % 1.0) / width
        j = (i + 1) % count
        a, b = values[i], values[j]
        ma = width * (secants[i] if breaks[i] else slopes[i])
        mb = width * (secants[i] if breaks[j] else slopes[j])
        value = (a * (1 + 2 * t) * (1 - t) ** 2 + ma * t * (1 - t) ** 2
                 + b * t * t * (3 - 2 * t) + mb * t * t * (t - 1))
        slope = (6 * (b - a) * t * (1 - t) + ma * (1 - t) * (1 - 3 * t)
                 + mb * t * (3 * t - 2)) / width
        return value, slope
    return at


def pseudo_inverse(a, b, c):
    """Pseudo-inverse de la matrice symétrique ``[[a, b], [b, c]]`` :
    ``(a', b', c')``. Points presque alignés : une seule direction."""
    middle = (a + c) / 2
    radius = math.hypot((a - c) / 2, b)
    big, small = middle + radius, middle - radius
    if big <= 0:
        return 0.0, 0.0, 0.0
    if small > 1e-3 * big:
        det = big * small
        return c / det, -b / det, a / det
    angle = math.atan2(2 * b, a - c) / 2
    x, y = math.cos(angle), math.sin(angle)
    return x * x / big, x * y / big, y * y / big


def bezier_nodes(degree=DEGREE):
    """Paramètres (0 à 1) où passer pour une courbe d'un seul tenant."""
    return [(1 - math.cos(math.pi * i / degree)) / 2
            for i in range(degree + 1)]


_BEZIER = {}


def bezier_matrix(degree=DEGREE):
    """Matrice qui donne les pôles d'une courbe d'un seul tenant d'après
    ses points aux ``bezier_nodes``."""
    if degree not in _BEZIER:
        size = degree + 1
        rows = [[math.comb(degree, k) * t ** k * (1 - t) ** (degree - k)
                 for k in range(size)]
                + [float(i == k) for k in range(size)]
                for i, t in enumerate(bezier_nodes(degree))]
        for i in range(size):
            pivot = max(range(i, size), key=lambda k: abs(rows[k][i]))
            rows[i], rows[pivot] = rows[pivot], rows[i]
            head = rows[i][i]
            rows[i] = [x / head for x in rows[i]]
            for k in range(size):
                if k != i and rows[k][i]:
                    factor = rows[k][i]
                    rows[k] = [x - factor * y
                               for x, y in zip(rows[k], rows[i])]
        _BEZIER[degree] = [row[size:] for row in rows]
    return _BEZIER[degree]


class SectionField:
    """Un contour des profils (l'extérieur, ou un trou) et ses guides."""

    def __init__(self, wires):
        import Part
        self._contacts = {}
        faces = []
        for face in Part.makeLoft(wires, False, False).Faces:
            u0, u1, v0, v1 = face.ParameterRange
            faces.append((face.Surface, u0, u1, v0, v1))
        self.first, self.last = faces[0][3], faces[0][4]

        def ends(face):
            surface, u0, u1 = face[:3]
            return (surface.value(u0, self.first),
                    surface.value(u1, self.first))

        # Les faces bout à bout : (face, prise à l'envers).
        chain, rest = [(faces[0], False)], faces[1:]
        tail = ends(faces[0])[1]
        while rest:
            _, index, back = min(
                ((end - tail).Length, i, k)
                for i, face in enumerate(rest)
                for k, end in enumerate(ends(face)))
            face = rest.pop(index)
            chain.append((face, bool(back)))
            tail = ends(face)[1 - back]
        self.faces = chain
        lengths = [self._edge(j, self.first).Length
                   + self._edge(j, self.last).Length
                   for j in range(len(chain))]
        total = sum(lengths)
        self.widths = [length / total for length in lengths]
        self.starts = [sum(self.widths[:j]) for j in range(len(chain))]
        # Où chaque profil se trouve le long du lissage.
        surface = chain[0][0][0]
        u = chain[0][0][1]
        self.levels = [self.first]
        for wire in wires[1:-1]:
            self.levels.append(self._level(surface, u, wire))
        self.levels.append(self.last)

    def _level(self, surface, u, wire):
        import Part
        low, high = self.first, self.last

        def far(v):
            return Part.Vertex(surface.value(u, v)).distToShape(wire)[0]
        count = 64
        best = min(range(count + 1),
                   key=lambda i: far(low + (high - low) * i / count))
        step = (high - low) / count
        a = max(low, low + (best - 1) * step)
        b = min(high, low + (best + 1) * step)
        for _ in range(50):
            m, n = a + (b - a) * 0.382, a + (b - a) * 0.618
            if far(m) < far(n):
                b = n
            else:
                a = m
        return (a + b) / 2

    def _edge(self, j, v):
        """L'arête de la face ``j`` au niveau ``v``, exacte."""
        (surface, u0, u1, _, _), _ = self.faces[j]
        return surface.vIso(v).toShape(u0, u1)

    def _u(self, j, t):
        (_, u0, u1, _, _), back = self.faces[j]
        return u0 + (u1 - u0) * ((1 - t) if back else t)

    def _split(self, s):
        """Place ``s`` (0 à 1) sur le contour : (face, fraction)."""
        s %= 1.0
        for j in reversed(range(len(self.faces))):
            if s >= self.starts[j] - 1e-12:
                return j, min(1.0, max(0.0, (s - self.starts[j])
                                       / self.widths[j]))
        return 0, 0.0

    def point(self, s, v):
        j, t = self._split(s)
        return self.faces[j][0][0].value(self._u(j, t), v)

    def contact(self, guide, level):
        """(distance, place) du point du profil ``level`` le plus proche de
        ``guide``."""
        key = id(guide), level
        if key not in self._contacts:
            self._contacts[key] = self._contact(guide, self.levels[level])
        return self._contacts[key]

    def _contact(self, guide, v):
        best = None
        for j in range(len(self.faces)):
            edge = self._edge(j, v)
            distance, pairs, _ = edge.distToShape(guide)
            if best is not None and distance > best[0] - 1e-9:
                continue
            (_, u0, u1, _, _), back = self.faces[j]
            t = (edge.Curve.parameter(pairs[0][0]) - u0) / (u1 - u0)
            t = min(1.0, max(0.0, 1 - t if back else t))
            best = distance, (self.starts[j] + self.widths[j] * t) % 1.0
        return best

    def corner(self, s):
        """Vrai si le profil de départ a un coin vif en ``s``."""
        for start in self.starts:
            if min(abs(s - start), 1 - abs(s - start)) < 1e-6:
                a = self._tangent(start - 1e-9)
                b = self._tangent(start)
                return a.getAngle(b) > math.radians(1)
        return False

    def _tangent(self, s):
        j, t = self._split(s)
        (surface, u0, u1, _, _), back = self.faces[j]
        return surface.getDN(self._u(j, t), self.first, 1, 0) * (
            (u0 - u1) if back else (u1 - u0))

    # ---------- sections ----------

    def stations(self, steps):
        """Les niveaux des sections, profils compris : (niveau, rang du
        profil ou None, avancement de 0 à 1)."""
        out = []
        for i, (low, high) in enumerate(zip(self.levels, self.levels[1:])):
            for k in range(steps):
                v = low + (high - low) * k / steps
                out.append((v, i if k == 0 else None))
        out.append((self.last, len(self.levels) - 1))
        span = self.last - self.first
        return [(v, i, (v - self.first) / span) for v, i in out]

    def sections(self, guides, normals, steps):
        """Les fils des sections. ``guides`` : [] garde le lissage tel
        quel ; ``normals`` : celles du premier et du dernier profil."""
        import Part
        places = [[self.contact(guide, i)[1]
                   for i in range(len(self.levels))] for guide in guides]
        for row in places:
            for i in range(1, len(row)):
                # Au plus court autour du contour.
                row[i] = row[i - 1] + (row[i] - row[i - 1] + 0.5) % 1 - 0.5
        out, before = [], None
        for v, profile, progress in self.stations(steps):
            if profile is not None:
                out.append(Part.Wire([self._edge(j, v)
                                      for j in range(len(self.faces))]))
                if profile == 0:
                    before = None
                continue
            field = None
            if guides:
                normal = normals[0] * (1 - progress) + normals[1] * progress
                normal.normalize()
                field, before = self._field(guides, places, v, normal,
                                            before)
            out.append(Part.Wire([self._deformed(j, v, field)
                                  for j in range(len(self.faces))]))
        return out

    def _where(self, row, v):
        """Place d'une guide au niveau ``v``, entre ses contacts."""
        for i in range(len(self.levels) - 1):
            low, high = self.levels[i], self.levels[i + 1]
            if v <= high or i == len(self.levels) - 2:
                t = (v - low) / (high - low)
                return row[i] * (1 - t) + row[i + 1] * t
        return row[-1]

    def _field(self, guides, places, v, normal, before):
        """Le déplacement de la section ``v`` : une fonction (point, place)
        -> (vecteur, dérivée d'une tangente)."""
        from FreeCAD import Vector
        spots = [self._where(row, v) for row in places]
        base = [self.point(s, v) for s in spots]
        gaps = []
        for k, guide in enumerate(guides):
            near = base[k] + (before[k] if before else Vector())
            gaps.append(crossing(guide, base[k], normal, near) - base[k])
        ring = [self.point(i / 64, v) for i in range(64)]
        center = Vector()
        for p in ring:
            center += p * (1 / 64)
        ex = base[0] - center
        ex = ex - normal * ex.dot(normal)
        if ex.Length < 1e-9:
            ex = ring[0] - center
            ex = ex - normal * ex.dot(normal)
        ex.normalize()
        ey = normal.cross(ex)

        def flat(p):
            return (p - center).dot(ex), (p - center).dot(ey)

        if len(guides) == 1:
            # Le point opposé ne bouge pas.
            fixed = max(ring, key=lambda p: (p - base[0]).Length)
            points = [flat(base[0]), flat(fixed)]
            moves = [gaps[0], Vector()]
        else:
            points, moves = [flat(p) for p in base], gaps
        n = len(points)
        mx = sum(p[0] for p in points) / n
        my = sum(p[1] for p in points) / n
        mean, along_x, along_y = Vector(), Vector(), Vector()
        a = b = c = 0.0
        for (x, y), move in zip(points, moves):
            x, y = x - mx, y - my
            mean += move * (1 / n)
            a, b, c = a + x * x, b + x * y, c + y * y
            along_x += move * x
            along_y += move * y
        ia, ib, ic = pseudo_inverse(a, b, c)
        gx = along_x * ia + along_y * ib
        gy = along_x * ib + along_y * ic

        def affine(p):
            x, y = flat(p)
            return mean + gx * (x - mx) + gy * (y - my)

        rest = [gap - affine(p) for gap, p in zip(gaps, base)]
        extra = None
        if len(guides) > 1 and max(r.Length for r in rest) > 1e-7:
            order = sorted(range(n), key=lambda k: spots[k] % 1.0)
            at = [spots[k] % 1.0 for k in order]
            if any(y - x < 1e-6 for x, y in zip(at, at[1:])):
                raise GuideError("deux courbes guides se touchent")
            sharp = [self.corner(s) for s in at]
            extra = [spread(at, sharp, [rest[k][axis] for k in order])
                     for axis in range(3)]

        def move(p, s):
            out = affine(p)
            if extra:
                out = out + Vector(*[f(s)[0] for f in extra])
            return out

        def turn(tangent, s, width):
            out = gx * tangent.dot(ex) + gy * tangent.dot(ey)
            if extra:
                out = out + Vector(*[f(s)[1] * width for f in extra])
            return out

        def area(points):
            spots = [flat(p) for p in points]
            return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1)
                       in zip(spots, spots[1:] + spots[:1]))

        # Une section retournée : la guide traverse le côté opposé.
        moved = [p + move(p, i / 64) for i, p in enumerate(ring)]
        if area(moved) * area(ring) <= 1e-3 * area(ring) ** 2:
            raise GuideError("ces courbes guides donnent une surface qui se "
                             "recoupe")
        return (move, turn), gaps

    def _deformed(self, j, v, field):
        import Part
        if field is None:
            return self._edge(j, v)
        move, turn = field
        (surface, u0, u1, _, _), back = self.faces[j]
        scale = (u0 - u1) if back else (u1 - u0)
        start, width = self.starts[j], self.widths[j]

        def at(t):
            p = surface.value(self._u(j, t), v)
            return p + move(p, start + width * t)

        light = _light_curve(at)
        if light is not None:
            return light.toShape()
        points, tangents = [], []
        for i in range(POINTS + 1):
            t = i / POINTS
            u = self._u(j, t)
            points.append(at(t))
            if i in (0, POINTS):
                tangent = surface.getDN(u, v, 1, 0) * scale
                # Aux bouts, la pente du côté de cette arête.
                inside = start + width * min(max(t, 1e-9), 1 - 1e-9)
                tangents.append(tangent + turn(tangent, inside, width))
        curve = Part.BSplineCurve()
        curve.interpolate(Points=points,
                          Parameters=[i / POINTS for i in range(POINTS + 1)],
                          InitialTangent=tangents[0],
                          FinalTangent=tangents[1], Scale=False)
        return curve.toShape()


def _light_curve(at):
    """La courbe ``at(t)`` (t de 0 à 1) en un trait droit ou d'un seul
    tenant ; None si elle ne s'y prête pas."""
    import Part
    from FreeCAD import Vector
    points = [at(t) for t in bezier_nodes()]
    first, last = points[0], points[-1]
    if all((p - (first * (1 - t) + last * t)).Length < 1e-7
           for p, t in zip(points, bezier_nodes())):
        poles = [first, last]
    else:
        poles = []
        for row in bezier_matrix():
            pole = Vector()
            for factor, p in zip(row, points):
                pole += p * factor
            poles.append(pole)
        poles[0], poles[-1] = first, last
    curve = Part.BSplineCurve()
    size = len(poles)
    curve.buildFromPolesMultsKnots(poles, [size, size], [0.0, 1.0], False,
                                   size - 1)
    tests = (0.01, 0.04, 0.13, 0.22, 0.31, 0.42, 0.55, 0.64, 0.73, 0.84,
             0.93, 0.98)
    if any((curve.value(t) - at(t)).Length > FIT for t in tests):
        return None
    return curve


def crossing(guide, origin, normal, near):
    """Où ``guide`` traverse le plan (``origin``, ``normal``), au plus près
    de ``near``."""
    best = None
    for edge in guide.Edges:
        first, last = edge.ParameterRange
        count = 48

        def height(t, edge=edge):
            return (edge.valueAt(t) - origin).dot(normal)
        ts = [first + (last - first) * i / count for i in range(count + 1)]
        heights = [height(t) for t in ts]
        found = [t for t, h in zip(ts, heights) if abs(h) < 1e-9]
        for i in range(count):
            a, b, start = ts[i], ts[i + 1], heights[i]
            if start * heights[i + 1] >= 0:
                continue
            for _ in range(50):
                middle = (a + b) / 2
                if start * height(middle) <= 0:
                    b = middle
                else:
                    a = middle
            found.append((a + b) / 2)
        for t in found:
            p = edge.valueAt(t)
            if best is None or (p - near).Length < (best - near).Length:
                best = p
    if best is None:
        raise GuideError("une courbe guide ne va pas d'un profil à l'autre")
    return best


def guide_wires(shapes):
    """Une guide par trait continu de ``shapes``."""
    import Part
    out = []
    for shape in shapes:
        for edges in Part.sortEdges(shape.Edges):
            wire = Part.Wire(edges)
            if wire.isClosed():
                raise GuideError("une courbe guide ne se ferme pas sur "
                                 "elle-même")
            out.append(wire)
    return out


def guided_sections(profiles, guides, steps=None):
    """Les sections (des composés de fils) du lissage de ``profiles`` (des
    formes d'esquisses) guidé par ``guides``. ``steps`` : le nombre
    d'intervalles entre deux profils, sinon le plus petit de ``STEPS``
    qui suit les guides."""
    import Part
    rails = guide_wires(guides)
    # Contours : l'extérieur d'abord, comme les trous dans leur ordre.
    rows = []
    for shape in profiles:
        wires = [Part.Wire(edges) for edges in Part.sortEdges(shape.Edges)]
        if not wires or not all(w.isClosed() for w in wires):
            raise GuideError("un profil n'est pas un contour fermé")
        rows.append(sorted(wires, key=lambda w: -w.BoundBox.DiagonalLength))
    if len({len(row) for row in rows}) != 1:
        raise GuideError("les profils n'ont pas le même nombre de contours")
    normals = [Part.Face(row[0]).normalAt(0, 0) for row in (rows[0],
                                                            rows[-1])]
    way = rows[-1][0].BoundBox.Center - rows[0][0].BoundBox.Center
    normals = [n if n.dot(way) >= 0 else n * -1 for n in normals]
    fields = [SectionField(list(column)) for column in zip(*rows)]
    owned = [[] for _ in fields]
    for rail in rails:
        for profile in range(len(profiles)):
            distances = [field.contact(rail, profile)[0] for field in fields]
            if min(distances) > CONTACT:
                raise GuideError(
                    "une courbe guide ne touche pas tous les profils "
                    "(écart {} mm)".format(round(min(distances), 3)))
            if profile == 0:
                owner = distances.index(min(distances))
        owned[owner].append(rail)
    size = max(shape.BoundBox.DiagonalLength for shape in profiles)
    tries = (steps,) if steps else STEPS
    for count in tries:
        columns = [field.sections(mine, normals, count)
                   for field, mine in zip(fields, owned)]
        try:
            for wires, mine in zip(columns, owned):
                if mine:
                    _check_followed(wires, mine, max(CONTACT, size * 5e-4))
        except GuideError:
            if count == tries[-1]:
                raise
            continue
        return [Part.Compound(list(row)) for row in zip(*columns)]
    return []


def _check_followed(wires, rails, tolerance):
    """Refuse une surface qui ne suit pas ses guides entre deux sections
    (un angle vif, une ondulation trop serrée)."""
    import Part
    skin = Part.makeLoft(wires, False, False)
    if not skin.isValid():
        raise GuideError("ces courbes guides donnent une surface qui se "
                         "recoupe")
    ends = [wires[0], wires[-1]]
    for rail in rails:
        for edge in rail.Edges:
            first, last = edge.ParameterRange
            for i in range(41):
                p = edge.valueAt(first + (last - first) * i / 40)
                vertex = Part.Vertex(p)
                if vertex.distToShape(skin)[0] <= tolerance:
                    continue
                if _beyond(p, ends):
                    continue
                raise GuideError("une courbe guide a un angle vif ou tourne "
                                 "trop court")


def _beyond(point, ends):
    """Vrai si ``point``, d'une guide plus longue que le lissage, est
    au-delà du premier ou du dernier profil."""
    import Part
    for wire, other in (ends, ends[::-1]):
        face = Part.Face(wire)
        normal = face.normalAt(0, 0)
        base = wire.BoundBox.Center
        inside = (other.BoundBox.Center - base).dot(normal)
        if (point - base).dot(normal) * inside < 0:
            return True
    return False


def shapes_key(shapes):
    """Empreinte des formes dont dépendent les sections : des points de
    leurs arêtes. Le texte BREP change d'un recalcul à l'autre sans que la
    géométrie bouge (maillage, drapeaux de contrôle)."""
    digest = hashlib.sha1()
    for shape in shapes:
        for edge in shape.Edges:
            first, last = edge.ParameterRange
            for i in range(33):
                p = edge.valueAt(first + (last - first) * i / 32)
                # + 0.0 : -0.0 et 0.0 sont le même point.
                digest.update("{:.6f} {:.6f} {:.6f};".format(
                    *(round(x, 6) + 0.0 for x in p)).encode())
        digest.update(b"|")
    return digest.hexdigest()


class LoftGuidesMixin:
    #: Sur le lissage : ses profils et ses guides (les sections calculées
    #: ont pris leur place), l'empreinte de leurs formes.
    _GUIDE_PROFILES = "FreeSolidLoftProfiles"
    _GUIDE_CURVES = "FreeSolidLoftGuides"
    _GUIDE_KEY = "FreeSolidLoftKey"
    #: Sur une section calculée.
    _GUIDE_SECTION = "FreeSolidLoftSection"

    def _loft_guides(self, obj):
        """Les courbes guides de ``obj`` (esquisses, ou liants)."""
        return list(getattr(obj, self._GUIDE_CURVES, None) or [])

    def _loft_sources(self, obj):
        """Ce dont un lissage guidé tire ses sections : profils, guides."""
        return (list(getattr(obj, self._GUIDE_PROFILES, None) or [])
                + self._loft_guides(obj))

    def _check_loft_guides(self, guides, ends, ruled, closed):
        from engine.kernel import KernelError
        if not guides:
            return
        if ruled or closed or "normal" in ends.values():
            raise KernelError(
                "les courbes guides ne vont pas avec un lissage droit, une "
                "boucle fermée ou une contrainte aux extrémités")

    def _loft_guide_names(self, guides, profiles):
        """Les noms des guides demandées, contrôlés."""
        from engine.kernel import KernelError
        if not isinstance(guides, (list, tuple)):
            raise KernelError("courbes guides : liste attendue")
        names = [str(name) for name in guides]
        if len(set(names)) != len(names):
            raise KernelError("une courbe guide ne se prend qu'une fois")
        if set(names) & set(profiles):
            raise KernelError("une courbe guide doit être différente des "
                              "profils")
        return names

    def _set_loft_guides(self, obj, names):
        """Fait passer ``obj``, sur ses profils actuels, par les courbes
        ``names`` ([] : aucune). Rend les objets cachés neufs."""
        from engine.kernel import KernelError
        body = obj.getParentGeoFeatureGroup()
        profiles = [self._as_object(link) for link in self._loft_links(obj)]
        made = []
        if not names:
            if self._loft_sources(obj):
                setattr(obj, self._GUIDE_CURVES, [])
                setattr(obj, self._GUIDE_PROFILES, [])
                self._place_loft_sections(obj, profiles)
            return made
        try:
            curves = []
            for name in names:
                link, new = self._swept_link(obj, name, "Courbe guide liée",
                                             spine=True)
                made += [new] if new is not None else []
                curves.append(link)
            self._require_doc().recompute()   # les formes des liants
            sections = self._guide_sections(profiles, curves)
            tip = body.Tip
            helpers = []
            for shape in sections:
                helper = self._new_thin_helper(
                    body, "PartDesign::SubShapeBinder", "LoftSection",
                    "Section de lissage")
                made.append(helper)
                helper.addProperty("App::PropertyBool", self._GUIDE_SECTION,
                                   "FreeSolid", "Section calculée")
                setattr(helper, self._GUIDE_SECTION, True)
                helper.Visibility = False
                helper.Shape = shape
                body.removeObject(helper)
                body.insertObject(helper, obj, False)
                helpers.append(helper)
            body.Tip = tip
            self._own_thin_helpers(obj, made)
            for prop, kind, note in (
                    (self._GUIDE_PROFILES, "App::PropertyLinkList",
                     "Profils du lissage guidé"),
                    (self._GUIDE_CURVES, "App::PropertyLinkList",
                     "Courbes guides"),
                    (self._GUIDE_KEY, "App::PropertyString",
                     "Empreinte des profils et des guides")):
                if prop not in obj.PropertiesList:
                    obj.addProperty(kind, prop, "FreeSolid", note)
                    obj.setEditorMode(prop, 2)
            setattr(obj, self._GUIDE_PROFILES, profiles)
            setattr(obj, self._GUIDE_CURVES, curves)
            setattr(obj, self._GUIDE_KEY, shapes_key(
                [o.Shape for o in profiles + curves]))
            self._place_loft_sections(obj, helpers)
        except Exception as exc:  # noqa: BLE001
            self._remove_all(made)
            if isinstance(exc, KernelError):
                raise
            raise KernelError(str(exc))
        return made

    @staticmethod
    def _guide_sections(profiles, curves, steps=None):
        from engine.kernel import KernelError, _explain
        try:
            return guided_sections([o.Shape for o in profiles],
                                   [o.Shape for o in curves], steps)
        except GuideError as exc:
            raise KernelError("lissage : {}".format(exc))
        except Exception as exc:  # noqa: BLE001
            raise KernelError(
                "lissage : ces courbes guides ne donnent pas de surface "
                "({})".format(_explain(exc)))

    def _place_loft_sections(self, obj, sections):
        if getattr(obj, self._LOFT_TURNED, False):
            setattr(obj, self._LOFT_TURNED, False)
        obj.Profile = sections[0]
        self._set_link(obj, "Sections", list(sections[1:]))

    def _drop_loft_guides(self, obj):
        """Ôte les sections calculées que ``obj`` n'emploie plus. Vrai s'il
        y en avait."""
        used = {self._as_object(link)
                for link in [obj.Profile] + list(obj.Sections or [])}
        old = [h for h in self._swept_helpers(obj)
               if getattr(h, self._GUIDE_SECTION, False) and h not in used]
        self._remove_all(old)
        return bool(old)

    def _refresh_loft_guides(self):
        """Recalcule les sections des lissages guidés dont un profil ou une
        guide a changé. Vrai si l'une a bougé."""
        changed = False
        for obj in self._require_doc().Objects:
            curves = self._loft_guides(obj)
            if not curves or getattr(obj, "Suppressed", False):
                continue
            profiles = list(getattr(obj, self._GUIDE_PROFILES))
            shapes = [o.Shape for o in profiles + curves]
            try:
                if any(s.isNull() for s in shapes):
                    raise ValueError("un profil ou une courbe guide est vide")
                key = shapes_key(shapes)
                if key == getattr(obj, self._GUIDE_KEY):
                    self._frozen_failures.pop(obj.Name, None)
                    continue
                helpers = [self._as_object(link) for link in
                           [obj.Profile] + list(obj.Sections)]
                if getattr(obj, self._LOFT_TURNED, False):
                    helpers.reverse()
                # Autant de sections qu'à la création.
                sections = self._guide_sections(
                    profiles, curves,
                    (len(helpers) - 1) // (len(profiles) - 1))
                for helper, shape in zip(helpers, sections):
                    helper.Shape = shape
                setattr(obj, self._GUIDE_KEY, key)
                self._frozen_failures.pop(obj.Name, None)
                changed = True
            except Exception as exc:  # noqa: BLE001
                self._frozen_fail(obj, exc)
        return changed
