"""Glisser une pièce d'assemblage : ce que la fenêtre doit savoir des
contraintes, les butées, et la position rendue au lâcher.

La fenêtre calcule les positions pendant le geste (``app/assemblydrag.js``) ;
ici, on lui donne les repères des liaisons, puis on contrôle ce qu'elle
rend. Le solveur natif, lui, ignore les butées : elles se vérifient ici.

Mixin de ``Kernel``. Pas d'import FreeCAD au niveau du module.
"""

import math

#: Liaisons natives que la fenêtre sait tenir.
_DRIVEN = frozenset({"Fixed", "Revolute", "Cylindrical", "Slider", "Ball",
                     "Parallel", "Perpendicular", "Angle"})
#: Celles qui couplent deux mouvements, avec leurs rayons ou leur pas. Le
#: solveur natif les mesure depuis la position de départ de chaque
#: résolution : il n'entraîne rien, seule la fenêtre le fait.
_COUPLED = frozenset({"Gears", "Belt", "RackPinion", "Screw"})
_TURNING = frozenset({"Revolute", "Cylindrical"})
_SLIDING = frozenset({"Slider", "Cylindrical"})
_TOL_LIMIT_MM = 1e-3
_TOL_LIMIT_DEG = 1e-2


def excess(value, low, high):
    """De combien ``value`` sort de [low, high] (None : pas de butée)."""
    if low is not None and value < low:
        return value - low
    if high is not None and value > high:
        return value - high
    return 0.0


def turn_excess(angle, low, high):
    """``excess`` pour un angle en degrés, connu à un tour près : le plus
    petit écart, en valeur absolue."""
    return min((excess(angle + turn, low, high)
                for turn in (0.0, 360.0, -360.0)), key=abs)


class JointDriveMixin:

    # -- butées -----------------------------------------------------------

    @staticmethod
    def _joint_range(joint, kinds, low, high):
        """``(min, max)`` posés sur la liaison ; None sans butée."""
        if str(joint.JointType) not in kinds:
            return None
        ends = tuple(
            float(getattr(joint, prop)) if getattr(
                joint, "Enable" + prop, False) else None
            for prop in (low, high))
        return ends if ends != (None, None) else None

    def _joint_limits(self, joint):
        """``(angle, longueur)`` : chacun ``(min, max)`` ou None."""
        return (self._joint_range(joint, _TURNING, "AngleMin", "AngleMax"),
                self._joint_range(joint, _SLIDING, "LengthMin", "LengthMax"))

    def _limit_excess(self, joint, frames=None):
        """``(degrés, mm)`` au-delà des butées ; (0, 0) si tout va bien."""
        turning, sliding = self._joint_limits(joint)
        if turning is None and sliding is None:
            return 0.0, 0.0
        frames = frames or self._joint_frames(joint)
        if frames is None:
            return 0.0, 0.0
        Vector = self._app().Vector
        x, y, z = (frames[0].Rotation.multVec(Vector(*axis))
                   for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1)))
        turned = frames[1].Rotation.multVec(Vector(1, 0, 0))
        angle = math.degrees(math.atan2(turned.dot(y), turned.dot(x)))
        length = (frames[1].Base - frames[0].Base).dot(z)
        return (turn_excess(angle, *turning) if turning else 0.0,
                excess(length, *sliding) if sliding else 0.0)

    def _beyond_limits(self, joint, frames=None):
        degrees, length = self._limit_excess(joint, frames)
        return abs(degrees) > _TOL_LIMIT_DEG or abs(length) > _TOL_LIMIT_MM

    def _enter_limits(self, joint):
        """Ramène la pièce libre entre les butées ; vrai si elle a bougé."""
        if not self._beyond_limits(joint):
            return False
        App = self._app()
        frames = self._joint_frames(joint)
        rank, parts = self._mover(joint)
        if rank is None:
            return False
        degrees, length = self._limit_excess(joint, frames)
        axis = frames[0].Rotation.multVec(App.Vector(0, 0, 1))
        # Bouger la première pièce fait l'inverse sur la mesure.
        way = -1.0 if rank == 1 else 1.0
        self._spin(parts, App.Rotation(axis, way * degrees),
                   frames[rank].Base)
        shift = App.Placement(axis * (way * length), App.Rotation())
        for part in {p.Name: p for p in parts}.values():
            part.Placement = shift.multiply(part.Placement)
        return True

    # -- pour la fenêtre --------------------------------------------------

    def _joint_drive(self, joint):
        """Repères et butées d'une liaison, ou None si la fenêtre ne la
        tient pas pendant le glisser."""
        if getattr(joint, "Suppressed", False):
            return None
        native = str(joint.JointType)
        shape = None
        if native == "Distance":
            shape = self._distance_shape(joint)
            if shape is None:
                return None
        elif native not in _DRIVEN | _COUPLED:
            return None
        ratio = None
        if native in _COUPLED:
            # Seuls les engrenages et la courroie ont un second rayon.
            ratio = [abs(float(joint.Distance)), abs(float(joint.Distance2))]
            if not ratio[0] or (native in ("Gears", "Belt") and not ratio[1]):
                return None
        frames = self._joint_frames(joint)
        if frames is None or self._mate_unmet(joint, limits=False):
            return None
        Vector = self._app().Vector
        turning, sliding = self._joint_limits(joint)
        ends = []
        for (link, _sub), frame in zip(self._read_joint_ends(joint), frames):
            ends.append({
                "component": link.Name, "origin": list(frame.Base),
                "x": list(frame.Rotation.multVec(Vector(1, 0, 0))),
                "z": list(frame.Rotation.multVec(Vector(0, 0, 1)))})
        return {"kind": shape or native.lower(), "ends": ends,
                "turning": turning, "sliding": sliding, "ratio": ratio}

    def _distance_shape(self, joint):
        """Une distance selon ses deux faces : « planes », « plane-axis »,
        « axis-plane », « axes » ; None pour le reste."""
        import Part
        kinds = []
        for link, sub in self._read_joint_ends(joint):
            try:
                surface = Part.getShape(link).getElement(sub).Surface
            except Exception:  # noqa: BLE001 — arête, sommet, face perdue
                return None
            kinds.append({"Part::GeomPlane": "plane",
                          "Part::GeomCylinder": "axis"}.get(surface.TypeId))
        if None in kinds:
            return None
        return {"plane": "planes", "axis": "axes"}[kinds[0]] \
            if kinds[0] == kinds[1] else "-".join(kinds)

    # -- au lâcher --------------------------------------------------------

    def move_components(self, moves):
        """Pose plusieurs composants d'un coup, résout et contrôle.

        ``moves`` : ``[{component, position: [x, y, z],
        rotation: [x, y, z, w]}]``, ce que la fenêtre a calculé pendant un
        glisser. Refusé, rien ne bouge."""
        from engine.kernel import KernelError
        doc = self._require_assembly()
        App = self._app()
        known = self._components(doc)
        fixed = {link.Name for link, _p in self._grounded_placements(doc)}
        places = []
        for move in moves:
            try:
                link = doc.getObject(str(move["component"]))
                position = [float(v) for v in move["position"]]
                rotation = [float(v) for v in move["rotation"]]
            except (KeyError, TypeError, ValueError):
                raise KernelError("déplacement invalide")
            if (len(position) != 3 or len(rotation) != 4
                    or not all(map(math.isfinite, position + rotation))
                    or math.hypot(*rotation) < 1e-6):
                raise KernelError("déplacement invalide")
            if link is None or link not in known:
                raise KernelError("composant inconnu : {}".format(
                    move["component"]))
            self._refuse_copy(link)
            if link.Name in fixed:
                raise KernelError("« {} » est fixé".format(link.Label))
            places.append((link, App.Placement(App.Vector(*position),
                                               App.Rotation(*rotation))))
        state = self._mate_state()
        for link, place in places:
            link.Placement = place
        self._settle_move(state)
        return self.assembly_tree()

    def _settle_move(self, state):
        """Après un déplacement : résout s'il y a des contraintes, sinon
        les copies suivent."""
        doc = self._require_assembly()
        doc.recompute()
        if any(hasattr(o, "JointType") for o in self._joint_group().Group):
            self._solve_after_move(state)
            doc.recompute()
        elif self._follow_component_patterns():
            doc.recompute()
