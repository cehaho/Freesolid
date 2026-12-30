"""Filet d'un trou taraudé, dessiné dans la vue : des traits, pas de matière.

Comme dans les modeleurs courants, un taraudage ne creuse que l'avant-trou.
Le filet est une représentation : une hélice au pas du filetage le long de
l'alésage, et le cercle du diamètre nominal à l'entrée. Rien n'entre dans le
document ni dans les exports ; ces traits ne se cliquent pas.

Les trous se lisent sur la forme finale de la pièce, cylindre par cylindre :
un trou rogné, répété, en symétrie ou déplacé avec son corps garde son
filet. Chaque cylindre remonte à la fonction qui l'a fait, par son axe et
son rayon — un trou lisse au même diamètre n'est donc jamais fileté.

Les calculs sans FreeCAD (``helix_angles``, ``pitch_of``) se testent seuls.
"""

import math

#: Points par tour d'hélice, et tours dessinés au plus par trou : au-delà
#: (long trou à pas fin) le pas dessiné s'élargit, la vue reste légère.
POINTS_PER_TURN = 20
MAX_TURNS = 60
#: L'hélice passe un peu à l'intérieur du trou : les facettes d'un petit
#: cylindre rentrent de quelques centièmes de son rayon et la cacheraient.
INSET = 0.95


def pitch_of(size, major, drill):
    """Pas d'un filetage : lu dans la taille (``M8x1.25``), sinon déduit de
    l'avant-trou (le diamètre nominal moins le pas)."""
    try:
        pitch = float(str(size).split("x")[1])
    except (IndexError, ValueError):
        pitch = major - drill
    return pitch if pitch > 0 else None


def helix_angles(length, pitch):
    """``[(angle, hauteur)…]`` d'une hélice de ``length``."""
    if not (length > 0 and pitch and pitch > 0):
        return []
    turns = length / max(pitch, length / MAX_TURNS)
    count = max(2, int(math.ceil(turns * POINTS_PER_TURN)))
    return [(2 * math.pi * turns * i / count, length * i / count)
            for i in range(count + 1)]


class ThreadLinesMixin:

    def _thread_lines(self, body, skip=()):
        """Polylignes ``[(rang de face, points)…]`` des filets d'un corps,
        dans le repère de sa forme. ``skip`` : faces d'un solide masqué."""
        shape = getattr(body, "Shape", None)
        doc = getattr(body, "Document", None)
        if (shape is None or shape.isNull() or doc is None
                or not any(self._draws_thread(o) for o in doc.Objects)):
            return []
        finder = _Origins(self, doc)
        lines = []
        for index, face in enumerate(shape.Faces):
            if index in skip:
                continue
            key = _cylinder_key(face)
            if key is None:
                continue
            hole = finder.thread_of(body, key)
            if hole is None:
                continue
            for points in self._face_thread(shape, face, hole):
                lines.append((index, points))
        return lines

    @staticmethod
    def _draws_thread(obj):
        return (getattr(obj, "TypeId", "") == "PartDesign::Hole"
                and bool(getattr(obj, "Threaded", False))
                and not getattr(obj, "ModelThread", False))

    def _face_thread(self, shape, face, hole):
        """Hélice et cercles d'entrée d'un alésage taraudé."""
        surface = face.Surface
        radius = float(surface.Radius)
        axis, center = surface.Axis, surface.Center
        u0, u1, v0, v1 = face.ParameterRange
        across = surface.value(u0, v0) - center
        across = across - axis * across.dot(axis)
        across.normalize()
        side = axis.cross(across)
        # Les hauteurs se mesurent sur l'axe, d'un bout à l'autre.
        low, high = sorted((surface.value(u0, v) - center).dot(axis)
                           for v in (v0, v1))
        if not high - low > 1e-6:
            return []

        def closed(height, way):
            probe = center + axis * (height + way * 0.9 * radius)
            return any(s.isInside(probe, 1e-6, True) for s in shape.Solids)

        shut_low, shut_high = closed(low, -1), closed(high, 1)
        major = self._prop_float(hole, "ThreadDiameter") / 2
        start, end = low, high
        if (str(getattr(hole, "DepthType", "")) == "Dimension"
                and shut_low != shut_high):
            # Le fond sans filet se compte depuis le fond : juste aussi
            # sous un lamage, ou quand l'entrée a été rognée.
            plain = max(0.0, self._prop_float(hole, "Depth")
                        - self._prop_float(hole, "ThreadDepth"))
            if shut_low:
                start += plain
            else:
                end -= plain
        whole = (abs(abs(u1 - u0) - 2 * math.pi) < 1e-6
                 and len(face.Edges) == 3)
        pitch = pitch_of(getattr(hole, "ThreadSize", ""), 2 * major,
                         2 * radius)
        out, run = [], []
        for angle, height in helix_angles(end - start, pitch):
            spoke = across * math.cos(angle) + side * math.sin(angle)
            foot = center + axis * (start + height)
            if whole or self._on_face(face, foot + spoke * radius):
                point = foot + spoke * (radius * INSET)
                run.append((point.x, point.y, point.z))
            else:
                out.append(run)
                run = []
        out.append(run)
        if major > radius:
            for height, shut in ((low, shut_low), (high, shut_high)):
                foot = center + axis * height
                if shut or not _has_circle(face, foot, radius):
                    continue
                ring = []
                for i in range(49):
                    angle = 2 * math.pi * i / 48
                    point = foot + (across * math.cos(angle)
                                    + side * math.sin(angle)) * major
                    ring.append((point.x, point.y, point.z))
                out.append(ring)
        return [points for points in out if len(points) > 1]

    @staticmethod
    def _on_face(face, point):
        try:
            return bool(face.isPartOfDomain(*face.Surface.parameter(point)))
        except Exception:  # noqa: BLE001 — point hors de la surface
            return False


def _has_circle(face, center, radius):
    """Un bout net : le trou s'ouvre sur une face plane, par un cercle."""
    for edge in face.Edges:
        curve = getattr(edge, "Curve", None)
        if (getattr(curve, "TypeId", "") == "Part::GeomCircle"
                and edge.isClosed()
                and abs(curve.Radius - radius) < 1e-6
                and (curve.Center - center).Length < 1e-6):
            return True
    return False


def _cylinder_key(face):
    """Rayon et axe d'un cylindre creux, arrondis ; None pour une autre
    face ou un cylindre plein (un arbre)."""
    surface = getattr(face, "Surface", None)
    if getattr(surface, "TypeId", "") != "Part::GeomCylinder":
        return None
    axis, center = surface.Axis, surface.Center
    u0, u1, v0, v1 = face.ParameterRange
    u, v = (u0 + u1) / 2, (v0 + v1) / 2
    out = surface.value(u, v) - center
    out = out - axis * out.dot(axis)
    if face.normalAt(u, v).dot(out) > 0:
        return None
    foot = center - axis * center.dot(axis)
    # Un axe et son opposé sont le même.
    way = next((c for c in (axis.x, axis.y, axis.z) if abs(c) > 1e-6), 1.0)
    if way < 0:
        axis = axis * -1
    # « + 0.0 » : pas de zéro négatif.
    return tuple(round(c, 4) + 0.0 for c in (
        float(surface.Radius), axis.x, axis.y, axis.z,
        foot.x, foot.y, foot.z))


class _Origins:
    """Le trou taraudé qui a fait un cylindre, le temps d'un affichage."""

    def __init__(self, kernel, doc):
        self.kernel = kernel
        self.doc = doc
        self.chains = {}
        self.cylinders = {}
        self.sure = None

    def thread_of(self, body, key):
        found, hole = self._trace(body, key)
        if not found:
            hole = self._only_candidate(key[0])
        if (hole is None or abs(self.kernel._prop_float(hole, "Diameter") / 2
                                - key[0]) > 1e-3):
            return None  # lisse, ou mis à l'échelle : plus ce filetage
        return hole

    def _chain(self, body):
        """Les fonctions du corps, de la première à la pointe."""
        if body.Name not in self.chains:
            chain, step = [], getattr(body, "Tip", None)
            while step is not None and step not in chain:
                chain.append(step)
                step = getattr(step, "BaseFeature", None)
            self.chains[body.Name] = chain[::-1]
        return self.chains[body.Name]

    def _keys(self, feature):
        """``{cylindre: rang de face}`` d'une fonction."""
        if feature.Name not in self.cylinders:
            table = {}
            shape = getattr(feature, "Shape", None)
            if shape is not None and not shape.isNull():
                for index, face in enumerate(shape.Faces):
                    key = _cylinder_key(face)
                    if key is not None:
                        table.setdefault(key, index)
            self.cylinders[feature.Name] = table
        return self.cylinders[feature.Name]

    def _trace(self, body, key):
        """``(origine connue, trou taraudé ou None)``."""
        chain = self._chain(body)
        at = next((i for i, f in enumerate(chain)
                   if key in self._keys(f)), None)
        if at is None:
            return False, None
        feature = chain[at]
        if feature.TypeId == "PartDesign::Hole":
            return True, (feature if self.kernel._draws_thread(feature)
                          else None)
        originals = self._originals(feature)
        if originals:
            return True, next(
                (o for o in originals if self.kernel._draws_thread(o)
                 and abs(self.kernel._prop_float(o, "Diameter") / 2 - key[0])
                 < 1e-3), None)
        if getattr(feature, "FreeSolidBodyOpOf", "") and at:
            # Corps déplacé ou mis à l'échelle : mêmes faces, même ordre.
            base = chain[at - 1]
            if len(base.Shape.Faces) == len(feature.Shape.Faces):
                before = _cylinder_key(
                    base.Shape.Faces[self._keys(feature)[key]])
                if before is not None:
                    return self._trace(body, before)
            return False, None
        if feature.TypeId == "PartDesign::Boolean" or at == 0 and not (
                getattr(feature, "Profile", None)):
            return False, None  # venu d'un autre corps, ou d'une copie
        return True, None

    def _originals(self, feature, seen=()):
        out = []
        if not self.kernel._repeats_features(feature):
            return out
        for source in self.kernel._repeat_sources(feature):
            if source.Name in seen:
                continue
            out.append(source)
            out.extend(self._originals(source, seen + (feature.Name,)))
        return out

    def _only_candidate(self, radius):
        """Copie d'un corps, corps fondu : le trou taraudé de ce rayon,
        à condition qu'aucun autre trou de ce rayon ne soit lisse."""
        if self.sure is None:
            self.sure = {}
            for body in self.doc.Objects:
                if body.TypeId != "PartDesign::Body":
                    continue
                for feature in self._chain(body):
                    for key in self._keys(feature):
                        found, hole = self._trace(body, key)
                        if found:
                            self.sure.setdefault(key[0], []).append(hole)
        holes = self.sure.get(round(radius, 4)) or [None]
        return None if None in holes else holes[0]
