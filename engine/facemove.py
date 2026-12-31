"""Géométrie de « Déplacer une face » : la forme d'un solide dont des faces
sont décalées, glissées ou tournées, leurs voisines se prolongeant.

Trois méthodes, de la plus sûre à la plus générale :

- la poche, le perçage ou le bossage ENTIER (toutes ses faces choisies) : le
  modeleur retire la fonction (``defeaturing``), et son volume se repose
  ailleurs. Une face qui glisse au-delà de sa propre largeur reste juste ;
- le PRISME, quand le mouvement suit les faces voisines : chaque face balaie
  la matière gagnée ou perdue. Un arrondi tangent à la face choisie part avec
  elle et garde son rayon ;
- les CELLULES sinon : la surface de la face, sa surface déplacée et celles
  des voisines, prolongées, découpent l'espace ; les cellules qui touchent la
  face, entre l'ancienne et la nouvelle position, s'ajoutent ou s'ôtent.

Le résultat est contrôlé (un solide valide, autant de corps, la face à sa
nouvelle place) : une forme douteuse est refusée, jamais rendue. Les refus
sont des ``ValueError`` en français. Pas d'import FreeCAD au niveau du
module.
"""

import math

#: Écart (mm) sous lequel deux points ou deux surfaces se confondent.
TOL = 1e-6
#: Écart d'angle (sinus) sous lequel deux directions se confondent.
ANGLE = 1e-6

_ROUND = ("Cylinder", "Cone", "Sphere", "Toroid")

LOST = ("les faces voisines ne se rejoignent pas à cette position — essayez "
        "un déplacement plus petit")
JOINED = ("un arrondi raccorde cette face à ses voisines et ne peut pas suivre "
          "— cochez « Avec les faces tangentes », ou supprimez l'arrondi "
          "d'abord")

#: Nombre de faces voisines au-delà duquel le calcul prendrait des minutes.
_MOST_WALLS = 60
_MOST_BLENDS = 24


def kind_of(surface):
    return type(surface).__name__


# ---------- lecture de la forme ----------

def surface_of(face):
    """La surface de la face ; un plan écrit en forme libre (lissage, STEP)
    redevient un plan, qui se prolonge."""
    surface = face.Surface
    if kind_of(surface) in ("BSplineSurface", "BezierSurface",
                            "SurfaceOfExtrusion", "SurfaceOfRevolution"):
        try:
            flat = face.findPlane(TOL)
        except Exception:  # noqa: BLE001
            flat = None
        if flat is not None:
            return flat
    return surface


class _Topology:
    """Voisinage des faces d'une forme, par numéros (base 0)."""

    def __init__(self, shape):
        self.faces = shape.Faces
        self.surfaces = [surface_of(face) for face in self.faces]
        owners = {}
        for index, face in enumerate(self.faces):
            for edge in face.Edges:
                bucket = owners.setdefault(edge.hashCode(), [])
                entry = next((e for e in bucket if e[0].isSame(edge)), None)
                if entry is None:
                    entry = (edge, [])
                    bucket.append(entry)
                if index not in entry[1]:
                    entry[1].append(index)
        #: numéro de face -> [(arête, face voisine)]
        self.around = {i: [] for i in range(len(self.faces))}
        for bucket in owners.values():
            for edge, pair in bucket:
                for one in pair:
                    for other in pair:
                        if one != other:
                            self.around[one].append((edge, other))

    def outer(self, group):
        """``[(arête, face du groupe, voisine hors du groupe)]``."""
        return [(edge, inside, other) for inside in group
                for edge, other in self.around[inside] if other not in group]


def outward_at(face, point):
    """Normale de la face, vers l'extérieur, au plus près de ``point``."""
    u, v = face.Surface.parameter(point)
    return face.normalAt(u, v)


def _middle(edge):
    return edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2)


def _smooth(faces, edge, one, other):
    """Les deux faces se raccordent-elles sans angle le long de l'arête ?"""
    try:
        point = _middle(edge)
        a, b = outward_at(faces[one], point), outward_at(faces[other], point)
        return a.dot(b) > 1 - 1e-6
    except Exception:  # noqa: BLE001
        return False


def _on_line(point, base, axis):
    return (point - base).cross(axis).Length < TOL * 10


def same_surface(one, other):
    """Deux surfaces simples confondues, chacune prolongée à l'infini."""
    kind = kind_of(one)
    if kind != kind_of(other):
        return False
    if kind == "Plane":
        return (one.Axis.cross(other.Axis).Length < ANGLE
                and abs((other.Position - one.Position).dot(one.Axis))
                < TOL * 10)
    if kind == "Cylinder":
        return (abs(one.Radius - other.Radius) < TOL * 10
                and one.Axis.cross(other.Axis).Length < ANGLE
                and _on_line(other.Center, one.Center, one.Axis))
    if kind == "Cone":
        return (abs(abs(one.SemiAngle) - abs(other.SemiAngle)) < ANGLE
                and one.Axis.cross(other.Axis).Length < ANGLE
                and (one.Apex - other.Apex).Length < TOL * 10)
    if kind == "Sphere":
        return (abs(one.Radius - other.Radius) < TOL * 10
                and (one.Center - other.Center).Length < TOL * 10)
    if kind == "Toroid":
        return (abs(one.MajorRadius - other.MajorRadius) < TOL * 10
                and abs(one.MinorRadius - other.MinorRadius) < TOL * 10
                and one.Axis.cross(other.Axis).Length < ANGLE
                and (one.Center - other.Center).Length < TOL * 10)
    return False


def whole_surfaces(topology, picked):
    """Les faces choisies, et leurs morceaux : un perçage venu d'un STEP est
    souvent fait de deux moitiés de cylindre, qui bougent ensemble."""
    group, todo = set(picked), list(picked)
    while todo:
        index = todo.pop()
        for _, other in topology.around[index]:
            if other not in group and same_surface(
                    topology.surfaces[index],
                    topology.surfaces[other]):
                group.add(other)
                todo.append(other)
    return group


# ---------- le mouvement ----------

def motion_matrix(motion):
    """La matrice d'un glissement ou d'une rotation."""
    import FreeCAD as App
    matrix = App.Matrix()
    if motion["kind"] == "translate":
        matrix.move(App.Vector(*motion["vector"]))
        return matrix
    base = App.Vector(*motion["base"])
    turn = App.Placement(App.Vector(), App.Rotation(
        App.Vector(*motion["axis"]), float(motion["angle"])), base)
    return turn.toMatrix()


def _moved_surface(face, motion):
    """La surface de la face à sa nouvelle position."""
    surface = surface_of(face).copy()
    if motion["kind"] != "offset":
        surface.transform(motion_matrix(motion))
        return surface
    distance = float(motion["distance"])
    kind = kind_of(surface)
    if kind == "Plane":
        surface.translate(outward_at(face, face.Vertexes[0].Point
                                     if face.Vertexes
                                     else face.CenterOfMass) * distance)
        return surface
    if kind not in _ROUND:
        raise ValueError("une face de forme libre ne se décale pas — "
                         "« Glisser » la déplace")
    point = _inner_point(face)
    normal = outward_at(face, point)
    if kind == "Cone":
        # Un cône décalé garde son angle : il glisse le long de son axe.
        lean = normal.dot(surface.Axis)
        if abs(lean) < ANGLE:
            raise ValueError(LOST)
        surface.translate(surface.Axis * (distance / lean))
        return surface
    if kind == "Cylinder":
        away = point - surface.Center
        away = away - surface.Axis * away.dot(surface.Axis)
        grow = distance if away.dot(normal) > 0 else -distance
        name = "Radius"
    elif kind == "Sphere":
        grow = (distance if (point - surface.Center).dot(normal) > 0
                else -distance)
        name = "Radius"
    else:
        away = point - surface.Center
        away = away - surface.Axis * away.dot(surface.Axis)
        away.normalize()
        ring = surface.Center + away * surface.MajorRadius
        grow = distance if (point - ring).dot(normal) > 0 else -distance
        name = "MinorRadius"
    radius = getattr(surface, name) + grow
    if radius < TOL:
        raise ValueError("le rayon tomberait à zéro — réduisez le décalage")
    setattr(surface, name, radius)
    return surface


def _invariant(face, surface, direction):
    """La surface glisse-t-elle sur elle-même dans cette direction ?"""
    kind = kind_of(surface)
    if kind == "Plane":
        return abs(surface.Axis.dot(direction)) < ANGLE
    if kind == "Cylinder":
        return surface.Axis.cross(direction).Length < ANGLE
    if kind in _ROUND:
        return False
    # Forme libre (paroi d'une gravure) : la direction lui est tangente
    # partout.
    return all(abs(n.dot(direction)) < 1e-5 for n in _normals(face))


def _normals(face, count=8):
    """Des normales prises sur toute la face."""
    u0, u1, v0, v1 = face.ParameterRange
    found = []
    for i in range(count + 1):
        for j in range(count + 1):
            u = u0 + (u1 - u0) * i / count
            v = v0 + (v1 - v0) * j / count
            if face.isPartOfDomain(u, v):
                found.append(face.normalAt(u, v))
    return found or [outward_at(face, _inner_point(face))]


def _inner_point(face):
    """Un point franchement à l'intérieur de la face."""
    u0, u1, v0, v1 = face.ParameterRange
    if all(abs(x) < 1e9 for x in (u0, u1, v0, v1)):
        point = face.Surface.value((u0 + u1) / 2, (v0 + v1) / 2)
        if (face.isInside(point, TOL, False)
                and all(edge.distToShape(_vertex(point))[0] > 1e-4
                        for edge in face.Edges)):
            return point
    points, triangles = face.tessellate(
        max(face.BoundBox.DiagonalLength / 200, 1e-3))
    best, spot = -1.0, face.CenterOfMass
    for a, b, c in triangles:
        area = (points[b] - points[a]).cross(points[c] - points[a]).Length
        if area > best:
            best, spot = area, (points[a] + points[b] + points[c]) / 3
    return face.Surface.value(*face.Surface.parameter(spot))


def _vertex(point):
    import Part
    return Part.Vertex(point)


# ---------- méthode 1 : la fonction entière ----------

def _whole_feature(shape, topology, group):
    """``(pièce sans la fonction, matière ôtée par elle, matière ajoutée)``
    si les faces choisies forment tout un perçage, une poche ou un bossage ;
    None sinon."""
    if len(group) == 1 and kind_of(
            topology.surfaces[next(iter(group))]) == "Plane":
        return None
    try:
        healed = shape.defeaturing([topology.faces[i] for i in sorted(group)])
        if (healed.isNull() or not healed.isValid()
                or len(healed.Solids) != len(shape.Solids)):
            return None
        void = healed.cut(shape)
        bump = shape.cut(healed)
    except Exception:  # noqa: BLE001
        return None
    least = 1e-7 * max(shape.Volume, 1.0)
    parts = [p for p in (void, bump) if p.Volume > least]
    if not parts:
        return None
    moving = [topology.faces[i] for i in group]
    for part in parts:
        around = _Topology(part)
        caps = {i for i, f in enumerate(part.Faces)
                if not _lies_on(f, moving)}
        if not caps:
            return None
        # Deux bouchons qui se touchent : ce volume est la pointe laissée par
        # des faces prolongées, pas une fonction à déplacer.
        if any(other in caps and not same_surface(
                around.surfaces[i], around.surfaces[other])
               for i in caps for _, other in around.around[i]):
            return None
    return (healed, void if void.Volume > least else None,
            bump if bump.Volume > least else None)


def _lies_on(face, others):
    """La face est-elle un morceau de l'une des autres ?"""
    point = _vertex(_inner_point(face))
    return any(other.distToShape(point)[0] < 1e-5 for other in others)


def _wall_direction(part, topology, cap):
    """La direction commune aux parois qui bordent un bouchon, ou None."""
    direction, planes = None, []
    for _, other in topology.around[cap]:
        surface = topology.surfaces[other]
        kind = kind_of(surface)
        if kind == "Plane":
            planes.append(surface.Axis)
            continue
        if kind == "Cylinder":
            along = surface.Axis
        elif kind == "SurfaceOfExtrusion":
            along = surface.Direction
        else:
            return None
        if direction is None:
            direction = along
        elif direction.cross(along).Length > ANGLE:
            return None
    if direction is None:
        for normal in planes[1:]:
            crossed = planes[0].cross(normal)
            if crossed.Length > 1e-3:
                direction = crossed
                break
    if direction is None:
        return None
    direction = direction * (1 / direction.Length)
    if any(abs(normal.dot(direction)) > ANGLE for normal in planes):
        return None
    return direction


def _place_feature(part, healed, moving, matrix, inside):
    """Le volume d'une fonction à sa nouvelle place, ses bouchons prolongés
    jusqu'à la surface de la pièce. ``inside`` : un bossage, dont le pied
    doit rester dans la matière ; sinon un creux, qui doit déboucher."""
    import FreeCAD as App
    around = _Topology(part)
    rotation = App.Placement(matrix).Rotation
    placed = part.transformed(matrix, True)
    pieces = []
    for index, cap in enumerate(part.Faces):
        if _lies_on(cap, moving):
            continue
        moved = cap.transformed(matrix, True)
        normal = cap.normalAt(*_middle_uv(cap))
        plane = around.surfaces[index]
        flat = kind_of(plane) == "Plane"
        points = [v.Point for v in moved.Vertexes] + [
            _middle(edge) for edge in moved.Edges] + [moved.CenterOfMass]
        if flat and all(abs((p - plane.Position).dot(plane.Axis))
                        < TOL * 10 for p in points):
            continue  # glisse dans sa propre surface : rien à prolonger
        along = _wall_direction(part, around, index)
        if along is not None:
            along = rotation.multVec(along)
            if along.dot(rotation.multVec(normal)) < 0:
                along = along * -1
            if flat:
                lean = along.dot(normal)
                if abs(lean) < 1e-3:
                    raise ValueError(LOST)
                reach = max((plane.Position - p).dot(normal) / lean
                            for p in points)
            else:
                reach = cap.BoundBox.DiagonalLength + max(
                    (matrix.multiply(v.Point) - v.Point).Length
                    for v in cap.Vertexes)
            if reach > TOL:
                pieces.append(moved.extrude(along * reach))
                moved = moved.copy()
                moved.translate(along * reach)
            nudge = along * 1e-3
        else:
            nudge = rotation.multVec(normal) * 1e-3
        # Le bouchon, poussé d'un rien, doit être hors de la pièce (creux) ou
        # dedans (bossage) : sinon il reste un fond ou un pied en l'air.
        end = moved.copy()
        end.translate(nudge)
        wrong = end.cut(healed) if inside else end.common(healed)
        if wrong.Area > 1e-4 * max(cap.Area, 1e-3):
            raise ValueError(
                "le bossage dépasserait de la pièce — réduisez le "
                "déplacement" if inside else
                "le creux ne déboucherait plus à cette position — réduisez "
                "le déplacement")
    for piece in pieces:
        placed = placed.fuse(piece)
    return placed


def _middle_uv(face):
    return face.Surface.parameter(_inner_point(face))


def _move_feature(topology, group, whole, motion):
    """``(forme, étapes)`` : la fonction ôtée puis reposée ailleurs."""
    healed, void, bump = whole
    matrix = motion_matrix(motion)
    moving = [topology.faces[i] for i in group]
    result, steps = healed, None
    if bump is not None:
        placed = _place_feature(bump, healed, moving, matrix, True)
        result = result.fuse(placed)
        steps = [("Cut", bump), ("Fuse", placed)]
    if void is not None:
        # Le creux d'un bossage percé débouche dans le bossage déplacé.
        placed = (_place_feature(void, healed, moving, matrix, False)
                  if bump is None else void.transformed(matrix, True))
        result = result.cut(placed)
        steps = [("Fuse", void), ("Cut", placed)] if bump is None else None
    if abs(result.Volume - healed.Volume) < 1e-9 * healed.Volume:
        raise ValueError("ces faces quitteraient la pièce — réduisez le "
                         "déplacement")
    return result, steps


# ---------- méthode 2 : le prisme ----------

def _with_blends(topology, group, direction):
    """Le groupe et les arrondis tangents qui ne suivent pas ``direction`` :
    ils partent avec lui."""
    group, todo = set(group), list(group)
    while todo:
        index = todo.pop()
        for edge, other in topology.around[index]:
            if (other in group
                    or _invariant(topology.faces[other],
                                  topology.surfaces[other], direction)):
                continue
            if _smooth(topology.faces, edge, index, other):
                group.add(other)
                todo.append(other)
    return group


def _sweep_sign(face, direction):
    """+1 si toute la face avance hors de la matière, -1 si elle y entre, 0
    si elle glisse sur elle-même ; None quand elle fait les deux."""
    values = [n.dot(direction) for n in _normals(face)]
    if max(values) < 1e-7 and min(values) > -1e-7:
        return 0
    if min(values) > -1e-7:
        return 1
    if max(values) < 1e-7:
        return -1
    return None


def _swept(shape, topology, group, vector):
    """La forme par balayage, ou None si le mouvement ne suit pas les faces
    voisines."""
    direction = vector * (1 / vector.Length)
    group = _with_blends(topology, group, direction)
    if len(group) == len(topology.faces):
        return None
    if any(not _invariant(topology.faces[other], topology.surfaces[other],
                          direction)
           for _, _, other in topology.outer(group)):
        return None
    adds, cuts = [], []
    for index in sorted(group):
        face = topology.faces[index]
        sign = _sweep_sign(face, direction)
        if sign is None:
            return None
        if sign:
            (adds if sign > 0 else cuts).append(face.extrude(vector))
    if not adds and not cuts:
        raise ValueError("cette face glisse sur elle-même — la pièce ne "
                         "change pas")
    return _combined(shape, adds, cuts)


# ---------- méthode 2 bis : la chaîne épaissie ----------

def with_tangents(topology, picked):
    """Les faces choisies et toutes celles qui s'y raccordent sans angle."""
    group, todo = set(picked), list(picked)
    while todo:
        index = todo.pop()
        for edge, other in topology.around[index]:
            if other not in group and _smooth(topology.faces, edge, index,
                                              other):
                group.add(other)
                todo.append(other)
    return group


def _thickened(shape, topology, group, distance):
    """Décaler une suite de faces raccordées (rainure, poche à coins ronds,
    tôle pliée) : chacune s'épaissit de ``distance``. None si une voisine
    n'est pas d'équerre avec la suite."""
    for edge, one, other in topology.outer(group):
        for part in (0.2, 0.5, 0.8):
            point = edge.valueAt(edge.FirstParameter + part * (
                edge.LastParameter - edge.FirstParameter))
            if abs(outward_at(topology.faces[one], point).dot(
                    outward_at(topology.faces[other], point))) > 1e-5:
                return None
    # Un angle vif dans la suite laisserait un coin vide.
    if any(other in group and not _smooth(topology.faces, edge, one, other)
           and not same_surface(topology.surfaces[one],
                                topology.surfaces[other])
           for one in group for edge, other in topology.around[one]):
        return None
    slabs = []
    for index in sorted(group):
        face, surface = topology.faces[index], topology.surfaces[index]
        if kind_of(surface) == "Plane":
            slabs.append(face.extrude(
                outward_at(face, _inner_point(face)) * distance))
            continue
        slab = (_ring(face, surface, _moved_surface(face, {
            "kind": "offset", "distance": distance}))
            if kind_of(surface) == "Cylinder" else None)
        if slab is None:
            return None
        slabs.append(slab)
    return _combined(shape, *((slabs, []) if distance > 0
                              else ([], slabs)))


def _ring(face, surface, target):
    """Le secteur entre un morceau de cylindre et le même, décalé ; None si
    son contour n'est pas un rectangle déroulé."""
    import Part
    u0, u1, v0, v1 = face.ParameterRange
    if (abs(face.Area - surface.Radius * (u1 - u0) * (v1 - v0))
            > 1e-6 * face.Area):
        return None
    low, high = sorted((surface.Radius, target.Radius))
    corners = [surface.Center + (surface.value(u0, v) - surface.Center
                                 - surface.Axis * (surface.value(u0, v)
                                                   - surface.Center).dot(
                                     surface.Axis)) * (r / surface.Radius)
               + surface.Axis * (surface.value(u0, v) - surface.Center).dot(
                   surface.Axis)
               for r, v in ((low, v0), (high, v0), (high, v1), (low, v1))]
    section = Part.Face(Part.makePolygon(corners + corners[:1]))
    turn = math.degrees(u1 - u0)
    solid = section.revolve(surface.Center, surface.Axis, turn)
    probe = surface.value((u0 + u1) / 2, (v0 + v1) / 2)
    if solid.distToShape(_vertex(probe))[0] > 1e-5:
        solid = section.revolve(surface.Center, surface.Axis, -turn)
    if solid.Volume < 0:
        solid.reverse()
    return solid


# ---------- méthode 3 : les cellules ----------

def _spread(surface, center, reach, face=None):
    """Une face de cette surface, prolongée de ``reach`` autour de
    ``center``."""
    kind = kind_of(surface)
    if kind == "Plane":
        u, v = surface.parameter(center)
        return surface.toShape(u - reach, u + reach, v - reach, v + reach)
    if kind in ("Cylinder", "SurfaceOfExtrusion"):
        u, v = surface.parameter(center)
        if kind == "Cylinder":
            return surface.toShape(0, 2 * math.pi, v - reach, v + reach)
        u0, u1, _, _ = surface.bounds()
        return surface.toShape(u0, u1, v - reach, v + reach)
    if kind == "Cone":
        # D'un seul côté de la pointe : celui de la face.
        tip = surface.parameter(surface.Apex)[1]
        side = (surface.parameter(_inner_point(face))[1] if face is not None
                else surface.parameter(center)[1])
        far = tip + (3 * reach if side > tip else -3 * reach)
        return surface.toShape(0, 2 * math.pi, min(tip, far), max(tip, far))
    if kind in ("Sphere", "Toroid"):
        return surface.toShape()
    return face


def _cells(shape, topology, group, target):
    """La forme par cellules : ``group`` partage une même surface, qui va en
    ``target``."""
    faces = [topology.faces[i] for i in group]
    first = faces[0]
    walls = []
    for _, _, other in topology.outer(group):
        face = topology.faces[other]
        if not any(same_surface(topology.surfaces[other], surface_of(w)) for w in walls):
            walls.append(face)
    if len(walls) > _MOST_WALLS:
        raise ValueError("trop de faces voisines à prolonger — ce mouvement "
                         "ne se calcule pas")
    size = max(f.BoundBox.DiagonalLength for f in faces)
    span = shape.BoundBox.DiagonalLength
    problem = None
    for margin in (size + span / 4, 4 * span):
        try:
            return _cells_within(shape, faces, first, walls, target, margin)
        except _OutOfBox as exc:
            problem = exc
    raise ValueError(LOST) from problem


class _OutOfBox(Exception):
    """Une cellule va jusqu'au bord de la boîte : elle n'est pas fermée."""


def _cells_within(shape, faces, first, walls, target, margin):
    import FreeCAD as App
    import Part
    bound = faces[0].BoundBox
    for face in faces[1:]:
        bound = bound.united(face.BoundBox)
    center = bound.Center
    half = bound.DiagonalLength / 2 + margin
    box = Part.makeBox(2 * half, 2 * half, 2 * half,
                       center - App.Vector(half, half, half))
    reach = 4 * half
    tools = [_spread(surface_of(first), center, reach, first)]
    try:
        tools.append(_spread(target, center, reach, None
                             if kind_of(target) != "Cone" else
                             _cone_guide(first, target)))
        tools += [_spread(surface_of(w), center, reach, w) for w in walls]
        pieces, images = box.generalFuse(tools)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(LOST) from exc
    marks = {}
    for part in images[1]:
        for piece in part.Faces:
            marks.setdefault(piece.hashCode(), []).append(piece)
    side = _side_of(first, target)
    adds, cuts = [], []
    for cell in pieces.Solids:
        role = 0
        for piece in cell.Faces:
            if not any(piece.isSame(m)
                       for m in marks.get(piece.hashCode(), ())):
                continue
            point = _inner_point(piece)
            if not any(f.isInside(point, 1e-5, True) for f in faces):
                continue
            # Côté matière si la cellule regarde comme la face choisie.
            within = piece.normalAt(*piece.Surface.parameter(point)).dot(
                outward_at(first, point)) > 0
            where = side(point)
            if where < 0 and not within:
                role = 1
            elif where > 0 and within:
                role = -1
            if role:
                break
        if not role:
            continue
        edge = cell.BoundBox
        if (edge.DiagonalLength > 0 and min(
                edge.XMin - (center.x - half), edge.YMin - (center.y - half),
                edge.ZMin - (center.z - half), center.x + half - edge.XMax,
                center.y + half - edge.YMax, center.z + half - edge.ZMax)
                < 1e-3):
            raise _OutOfBox()
        (adds if role > 0 else cuts).append(cell)
    if not adds and not cuts:
        raise ValueError(LOST)
    return _combined(shape, adds, cuts)


def _cone_guide(first, target):
    """Une petite face du cône d'arrivée, du même côté de sa pointe."""
    old = surface_of(first)
    v = old.parameter(_inner_point(first))[1] - old.parameter(old.Apex)[1]
    tip = target.parameter(target.Apex)[1]
    ends = sorted((tip + v / 2, tip + v))
    return target.toShape(0, 1, ends[0], ends[1])


def _side_of(first, target):
    """Fonction ``point -> signe`` : négatif du côté matière de la surface
    d'arrivée."""
    start = _inner_point(first)
    old = surface_of(first)
    turned = 1 if (old.normal(*old.parameter(start)).dot(
        outward_at(first, start)) > 0) else -1

    def side(point):
        u, v = target.parameter(point)
        return turned * (point - target.value(u, v)).dot(target.normal(u, v))
    return side


# ---------- les arrondis voisins ----------

def _bordering_blends(topology, group):
    """Les arrondis tangents au groupe, avec les pièces de coin qui les
    relient : ``{numéro: rayon ou None (un coin)}``."""
    found = {}
    todo = [other for edge, one, other in topology.outer(group)
            if _smooth(topology.faces, edge, one, other)]
    while todo:
        index = todo.pop()
        if index in found or index in group:
            continue
        surface = topology.surfaces[index]
        kind = kind_of(surface)
        if kind == "Plane":
            continue
        # Une pièce de coin n'a pas de rayon à elle : les arrondis qu'elle
        # relie la refont.
        found[index] = (surface.Radius if kind == "Cylinder"
                        else surface.MinorRadius if kind == "Toroid"
                        else None)
    return found


def _around_blends(shape, topology, group, blends, motion):
    """Retire les arrondis voisins, déplace la face, puis les refait, du
    même rayon, sur l'arête que la face a retrouvée."""
    refused = ValueError(JOINED)
    if not any(blends.values()) or len(blends) > _MOST_BLENDS:
        raise refused
    joints = []  # (rayon, surface du groupe, surface voisine)
    for index, radius in blends.items():
        if radius is None:
            continue
        sides = {other for edge, other in topology.around[index]
                 if other not in blends
                 and _smooth(topology.faces, edge, index, other)}
        mine = [s for s in sides if s in group]
        rest = [s for s in sides if s not in group]
        if len(mine) != 1 or len(rest) != 1:
            raise refused
        joints.append((radius, topology.faces[mine[0]],
                       topology.surfaces[rest[0]]))
    try:
        sharp = shape.defeaturing([topology.faces[i] for i in blends])
        if (sharp.isNull() or not sharp.isValid()
                or len(sharp.Solids) != len(shape.Solids)):
            raise refused
        bare = _Topology(sharp)
        here = _find(bare, [topology.faces[i] for i in group])
        result = move_faces(sharp, sorted(here), motion)[0]
        for radius in sorted({round(j[0], 9) for j in joints}, reverse=True):
            current = _Topology(result)
            edges = []
            for size, face, wall in joints:
                if abs(size - radius) > 1e-8:
                    continue
                target = _moved_surface(face, motion)
                fresh = [edge for index, surface in enumerate(current.surfaces)
                         if same_surface(surface, target)
                         for edge, other in current.around[index]
                         if same_surface(current.surfaces[other], wall)
                         and not any(edge.isSame(e) for e in edges)]
                if not fresh:
                    raise refused
                edges += fresh
            result = result.makeFillet(radius, edges)
    except ValueError:
        raise refused
    except Exception as exc:  # noqa: BLE001
        raise refused from exc
    return _checked(shape, result)


# ---------- l'ensemble ----------

def _checked(shape, result):
    """Le résultat nettoyé, ou un refus."""
    if (result.isNull() or not result.Solids or not result.isValid()
            or len(result.Solids) != len(shape.Solids)):
        raise ValueError(LOST)
    return _refined(result)


def _refined(shape):
    """La forme, ses morceaux de face réunis. Le nettoyage du modeleur abîme
    parfois une pièce importée (gravures perdues) et modifie la forme qu'on
    lui donne : il travaille sur une copie, gardée si le volume tient."""
    try:
        clean = shape.copy().removeSplitter()
        if (clean.isValid() and len(clean.Solids) == len(shape.Solids)
                and abs(clean.Volume - shape.Volume)
                < 1e-6 * abs(shape.Volume)
                and abs(clean.Area - shape.Area) < 1e-6 * shape.Area):
            return clean
    except Exception:  # noqa: BLE001
        pass
    return shape


def _combined(shape, adds, cuts):
    """``(shape plus adds moins cuts, étapes)``. Le volume est recoupé : un
    booléen qui perd un bout de la pièce sans le dire est refusé."""
    result, steps = shape, []
    for tools, name in ((adds, "fuse"), (cuts, "cut")):
        if not tools:
            continue
        before = result.Volume
        tool = tools[0]
        for other in tools[1:]:
            tool = tool.fuse(other)
        shared = result.common(tool).Volume
        want = before + (tool.Volume - shared if name == "fuse" else -shared)
        for fuzzy in (0.0, 1e-5, 1e-4):
            made = getattr(result, name)([tool], fuzzy)
            if (not made.isNull() and abs(made.Volume - want)
                    <= 1e-5 * max(before, 1.0) + 1e-3 * tool.Volume):
                break
        else:
            raise ValueError("le modeleur n'arrive pas à calculer cette "
                             "forme — essayez une autre valeur")
        result = made
        steps.append((name.capitalize(), tool))
    return result, steps


GONE = ("la face disparaîtrait à cette position — réduisez le déplacement")


def _arrived(result, target):
    """La face déplacée doit se retrouver sur la pièce."""
    if (kind_of(target) in _ROUND + ("Plane",)
            and not any(same_surface(surface_of(face), target)
                        for face in result.Faces)):
        raise ValueError(GONE)
    return result


def _flattened(shape):
    """La forme, ses faces planes écrites en forme libre (lissage, STEP)
    refaites en plans : sinon une face prolongée resterait en morceaux."""
    import Part
    faces, changed = [], False
    for face in shape.Faces:
        flat = surface_of(face)
        if kind_of(flat) == "Plane" and kind_of(face.Surface) != "Plane":
            try:
                face = Part.makeFace(face.Wires, "Part::FaceMakerBullseye")
                changed = True
            except Exception:  # noqa: BLE001
                return shape
        faces.append(face)
    if not changed:
        return shape
    try:
        shell = Part.makeCompound(faces)
        shell.sewShape()
        solids = []
        for part in shell.Shells:
            solid = Part.makeSolid(part)
            if solid.Volume < 0 or solid.Orientation != "Forward":
                part.reverse()
                solid = Part.makeSolid(part)
            solids.append(solid)
        fresh = solids[0] if len(solids) == 1 else Part.makeCompound(solids)
    except Exception:  # noqa: BLE001
        return shape
    if (len(solids) != len(shape.Solids) or not fresh.isValid()
            or any(solid.Volume <= 0 or solid.Orientation != "Forward"
                   for solid in solids)
            or len(fresh.Faces) != len(shape.Faces)
            or abs(fresh.Volume - shape.Volume) > 1e-6 * shape.Volume):
        return shape
    return fresh


def _find(topology, old_faces):
    """Les faces d'une forme changée qui sont encore ``old_faces``."""
    found = set()
    for old in old_faces:
        for index, face in enumerate(topology.faces):
            if index in found or not same_surface(
                    surface_of(old), topology.surfaces[index]):
                continue
            if face.distToShape(old)[0] < 1e-5:
                found.add(index)
    return found


def _by_surface(topology, group):
    """Le groupe rangé par surface : les morceaux d'un même cylindre
    ensemble."""
    rows = []
    for index in sorted(group):
        surface = topology.surfaces[index]
        row = next((r for r in rows if same_surface(
            topology.surfaces[r[0]], surface)), None)
        if row is None:
            rows.append([index])
        else:
            row.append(index)
    return rows


def move_faces(shape, picked, motion, tangent=False):
    """La forme dont les faces ``picked`` (base 0) ont suivi ``motion`` :
    ``{"kind": "offset", "distance"}``, ``{"kind": "translate", "vector"}``
    ou ``{"kind": "rotate", "base", "axis", "angle"}`` (degrés).
    ``tangent`` : les faces raccordées sans angle bougent avec.

    Rend ``(forme, étapes)`` ; les étapes, une ou deux, sont ce qu'il suffit
    d'ajouter (``Fuse``) ou d'ôter (``Cut``) à ``shape`` pour l'obtenir, ou
    None quand la forme ne se résume pas ainsi."""
    import FreeCAD as App
    flat = _flattened(shape)
    if flat is not shape:
        chosen = [shape.Faces[i] for i in picked]
        picked = sorted(_find(_Topology(flat), chosen))
        if not picked:
            raise ValueError(LOST)
        return move_faces(flat, picked, motion, tangent)[0], None
    topology = _Topology(shape)
    if tangent:
        picked = with_tangents(topology, picked)
    group = whole_surfaces(topology, picked)
    if len(group) == len(topology.faces):
        raise ValueError("toutes les faces sont choisies — prenez "
                         "« Déplacer/Copier des corps »")
    kind = motion["kind"]
    if kind != "offset":
        # Un perçage au bord arrondi part avec son arrondi.
        rim = set(_bordering_blends(topology, group))
        for some in ([group, group | rim] if rim else [group]):
            whole = _whole_feature(shape, topology, some)
            if whole is not None:
                result, steps = _move_feature(topology, some, whole, motion)
                return _checked(shape, result), steps
    # Un plan ne bouge que selon sa normale : le reste du vecteur est un
    # glissement dans son propre plan.
    faces = [topology.faces[i] for i in sorted(group)]
    normals = [outward_at(f, _inner_point(f)) for f in faces
               if kind_of(surface_of(f)) == "Plane"]
    vector = None
    if kind == "translate":
        vector = App.Vector(*motion["vector"])
    if (len(normals) == len(faces)
            and all(n.dot(normals[0]) > 1 - 1e-9 for n in normals)):
        if kind == "offset":
            vector = normals[0] * float(motion["distance"])
        elif kind == "translate":
            vector = normals[0] * vector.dot(normals[0])
        if vector is not None and vector.Length < TOL:
            raise ValueError("cette face glisse sur elle-même — la pièce ne "
                             "change pas")
    if vector is not None:
        try:
            result = _swept(shape, topology, group, vector)
        except ValueError:
            raise
        except Exception:  # noqa: BLE001
            result = None
        if result is not None:
            result, steps = _checked(shape, result[0]), result[1]
            for row in _by_surface(topology, group):
                face = topology.faces[row[0]]
                if kind_of(topology.surfaces[row[0]]) == "Plane":
                    _arrived(result, _moved_surface(face, {
                        "kind": "translate", "vector": list(vector)}))
            return result, steps
    if kind == "offset":
        result = _thickened(shape, topology, group, float(motion["distance"]))
        if result is not None:
            result, steps = _checked(shape, result[0]), result[1]
            for row in _by_surface(topology, group):
                _arrived(result, _moved_surface(topology.faces[row[0]],
                                                motion))
            return result, steps
    if any(kind_of(topology.surfaces[one]) != "Plane"
           and kind_of(topology.surfaces[other]) == "Plane"
           and _smooth(topology.faces, edge, one, other)
           for edge, one, other in topology.outer(group)):
        raise ValueError(JOINED)
    blends = _bordering_blends(topology, group)
    if blends:
        return (_around_blends(shape, topology, group, blends, motion),
                None)
    result, steps = shape, []
    rows = [[topology.faces[i] for i in row]
            for row in _by_surface(topology, group)]
    for row in rows:
        target = _moved_surface(row[0], motion)
        if same_surface(surface_of(row[0]), target):
            continue
        current = _Topology(result)
        here = _find(current, row)
        if not here:
            raise ValueError(LOST)
        made, more = _cells(result, current, here, target)
        result = _arrived(_checked(result, made), target)
        steps += more
    if result is shape:
        raise ValueError("cette face glisse sur elle-même — la pièce ne "
                         "change pas")
    return result, steps if len(steps) == 1 else _one_kind(steps)


def _one_kind(steps):
    """Des étapes qui se suivent, en une ou deux ; None sinon (un ajout après
    un retrait : l'ordre compte)."""
    kinds = [kind for kind, _ in steps]
    if kinds == ["Fuse", "Cut"]:
        return steps
    if len(set(kinds)) != 1:
        return None
    tool = steps[0][1]
    for _, other in steps[1:]:
        tool = tool.fuse(other)
    return [(kinds[0], tool)]
