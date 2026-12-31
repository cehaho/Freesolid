"""Balayage : profil rond sans esquisse, torsion.

Profil rond : un cercle dans une esquisse cachée, accrochée à la
trajectoire et perpendiculaire à elle ; il la suit sans recalcul de notre
part. Son diamètre est une cote du balayage.

Torsion : FreeCAD n'en a pas. Le profil suit une courbe guide cachée, qui
tourne autour de la trajectoire à faible distance (loin d'elle, FreeCAD la
perd dans une courbe serrée). ``_refresh_sweeps`` la recalcule quand la
trajectoire ou l'angle change ; dans FreeCAD seul, elle reste telle quelle.

Pas d'import FreeCAD au niveau du module.
"""

import math

#: Distance de la guide à la trajectoire, mm ; moins dans une courbe serrée.
REACH = 1.0
#: Au-delà, sur un seul trait, FreeCAD perd du volume sans le dire.
MOST = 2880.0
#: Un coin de la trajectoire, en degrés.
CORNER = 1.0
#: Pas d'échantillonnage : degrés de torsion, degrés de courbe, points par
#: arête au moins.
TWIST_STEP, TURN_STEP, POINTS = 7.5, 5.0, 24


class TwistError(ValueError):
    """Une trajectoire qui ne prend pas de torsion."""


def sample_count(twist, turn):
    """Intervalles sur une arête qui tourne de ``turn`` degrés et porte
    ``twist`` degrés de torsion."""
    return max(POINTS, math.ceil(abs(twist) / TWIST_STEP),
               math.ceil(turn / TURN_STEP))


def _walk(edge, count):
    """``count + 1`` (point, tangente) à pas de longueur égal, dans le sens
    où l'arête se parcourt."""
    first, last = edge.ParameterRange
    length = edge.Length
    spots = []
    for i in range(count + 1):
        t = (first if i == 0 else last if i == count
             else edge.getParameterByLength(length * i / count))
        spots.append((edge.valueAt(t), edge.tangentAt(t)))
    if edge.Orientation == "Reversed":
        spots = [(p, d * -1) for p, d in reversed(spots)]
    return spots


def _turn(spots):
    return sum(math.degrees(a[1].getAngle(b[1]))
               for a, b in zip(spots, spots[1:]))


def twist_guide(shape, twist):
    """Le fil qui tourne de ``twist`` degrés autour de la trajectoire
    ``shape``, à pas constant."""
    import Part
    from FreeCAD import Rotation, Vector
    chains = Part.sortEdges(shape.Edges)
    if len(chains) != 1:
        raise TwistError("la torsion demande une trajectoire d'un seul "
                         "tenant")
    wire = Part.Wire(chains[0])
    if wire.isClosed():
        raise TwistError("une trajectoire fermée ne prend pas de torsion")
    edges = wire.OrderedEdges
    total = sum(edge.Length for edge in edges)
    rows = []
    for edge in edges:
        if abs(twist) * edge.Length / total > MOST + 1e-6:
            raise TwistError("torsion trop forte : huit tours au plus sur un "
                             "même trait de la trajectoire")
        turn = _turn(_walk(edge, 4 * POINTS))
        rows.append(_walk(edge, sample_count(
            twist * edge.Length / total, turn)))
    for before, after in zip(rows, rows[1:]):
        if math.degrees(before[-1][1].getAngle(after[0][1])) > CORNER:
            raise TwistError("la torsion demande une trajectoire sans coin "
                             "vif : arrondissez-le par un congé d'esquisse")
    reach = min(REACH, total / 50)
    for edge, row in zip(edges, rows):
        step = edge.Length / (len(row) - 1)
        for a, b in zip(row, row[1:]):
            angle = a[1].getAngle(b[1])
            if angle > 1e-9:
                reach = min(reach, step / angle / 4)
    # Un repère qui suit la trajectoire sans tourner autour d'elle.
    way = rows[0][0][1]
    side = way.cross(min((Vector(1, 0, 0), Vector(0, 1, 0),
                          Vector(0, 0, 1)), key=lambda v: abs(v.dot(way))))
    side.normalize()
    points, done = [], 0.0
    for edge, row in zip(edges, rows):
        for i, (point, tangent) in enumerate(row):
            if way.getAngle(tangent) > 1e-9:
                side = Rotation(way, tangent).multVec(side)
            side = side - tangent * side.dot(tangent)
            side.normalize()
            way = tangent
            if i == 0 and points:
                continue
            share = (done + edge.Length * i / (len(row) - 1)) / total
            points.append(point + Rotation(
                tangent, twist * share).multVec(side) * reach)
        done += edge.Length
    curve = Part.BSplineCurve()
    curve.interpolate(points)
    return Part.Wire([curve.toShape()])


class SweepShapeMixin:
    #: Sur l'esquisse cachée d'un profil rond ; sur la guide de la torsion.
    _SWEEP_ROUND = "FreeSolidSweepRound"
    _SWEEP_TWIST = "FreeSolidSweepTwist"
    #: Sur la guide : l'empreinte de la trajectoire et de l'angle.
    _SWEEP_KEY = "FreeSolidSweepKey"
    #: Cotes que le balayage porte alors : propriété -> clé.
    _SWEEP_SIZES = {"Diameter": "diameter", "Twist": "twist"}

    def _sweep_round(self, obj):
        """L'esquisse cachée du profil rond de ``obj``, ou None."""
        profile = self._as_object(getattr(obj, "Profile", None))
        return profile if getattr(profile, self._SWEEP_ROUND, False) else None

    def _sweep_twist(self, obj):
        """La guide cachée de la torsion de ``obj``, ou None."""
        link = getattr(obj, "AuxiliarySpine", None)
        guide = self._as_object(link) if link else None
        return guide if getattr(guide, self._SWEEP_TWIST, False) else None

    def _sweep_sizes(self, obj):
        """Les cotes d'un balayage : diamètre du profil rond, torsion."""
        return ((("Diameter",) if self._sweep_round(obj) else ())
                + (("Twist",) if self._sweep_twist(obj) else ()))

    @staticmethod
    def _sweep_number(value, message, positive=False):
        """Un nombre, ou le texte d'une équation."""
        from engine.kernel import KernelError, parse_user_number
        if isinstance(value, str):
            number = parse_user_number(value)
            if number is None and value.strip():
                return value
            value = number
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) or (positive and value <= 0)):
            raise KernelError(message)
        return float(value)

    def _sweep_diameter(self, value):
        return self._sweep_number(
            value, "balayage : le diamètre du profil doit être positif",
            positive=True)

    def _sweep_angle(self, value):
        return self._sweep_number(value, "balayage : torsion invalide")

    @staticmethod
    def _check_twist(orientation, round_profile):
        from engine.kernel import KernelError
        if round_profile:
            raise KernelError("la torsion ne change rien à un profil rond")
        if orientation != "follow":
            raise KernelError("la torsion demande un profil qui suit la "
                              "trajectoire")

    def _sweep_size_prop(self, obj, prop, value):
        """Pose la cote ``prop`` sur ``obj`` ; une équation attend
        ``set_params``, qui la pose après. La torsion est un nombre :
        ``PropertyAngle`` ramène à un tour ce qui en fait plusieurs."""
        if prop not in obj.PropertiesList:
            obj.addProperty(*(("App::PropertyLength", prop, "FreeSolid",
                               "Diamètre du profil rond")
                              if prop == "Diameter" else
                              ("App::PropertyFloat", prop, "FreeSolid",
                               "Torsion le long de la trajectoire")))
        if not isinstance(value, str):
            setattr(obj, prop, value)

    def _new_sweep_round(self, body, path, diameter):
        """Le cercle caché, au départ de ``path`` (un objet du corps)."""
        import FreeCAD as App
        import Part
        import Sketcher
        sketch = self._new_thin_helper(body, "Sketcher::SketchObject",
                                       "SweepProfile", "Profil rond")
        sketch.addProperty("App::PropertyBool", self._SWEEP_ROUND,
                           "FreeSolid", "Profil rond d'un balayage")
        setattr(sketch, self._SWEEP_ROUND, True)
        sketch.addGeometry(Part.Circle(
            App.Vector(), App.Vector(0, 0, 1), diameter / 2), False)
        sketch.addConstraint(Sketcher.Constraint("Coincident", 0, 3, -1, 1))
        sketch.addConstraint(Sketcher.Constraint("Diameter", 0, diameter))
        sketch.Visibility = False
        self._aim_sweep_round(sketch, path)
        return sketch

    def _aim_sweep_round(self, sketch, path):
        """Accroche le cercle au bout de la première arête de ``path``. Le
        balayage part des deux côtés d'un profil en milieu de trajectoire :
        n'importe quelle arête convient."""
        self._attach_to_support(sketch, [(path, ("Edge1",))])
        sketch.MapMode = "NormalToEdge"
        sketch.MapPathParameter = 0.0

    def _new_sweep_twist(self, body, path, twist):
        """La guide cachée d'une torsion de ``twist`` degrés."""
        guide = self._new_thin_helper(body, "PartDesign::SubShapeBinder",
                                      "SweepTwist", "Guide de torsion")
        for kind, prop, note in (
                ("App::PropertyBool", self._SWEEP_TWIST,
                 "Guide de la torsion d'un balayage"),
                ("App::PropertyString", self._SWEEP_KEY,
                 "Empreinte de la trajectoire et de l'angle")):
            guide.addProperty(kind, prop, "FreeSolid", note)
        setattr(guide, self._SWEEP_TWIST, True)
        guide.Visibility = False
        try:
            self._shape_sweep_twist(guide, path, twist)
        except Exception:
            self._remove_all([guide])
            raise
        return guide

    def _shape_sweep_twist(self, guide, path, twist):
        """Refait la guide si la trajectoire ou l'angle a changé ; vrai si
        elle a bougé."""
        from engine.kernel import KernelError
        from engine.loftguides import shapes_key
        if path.Shape.isNull() or not path.Shape.Edges:
            raise KernelError("la trajectoire est vide")
        key = "{} {:.9g}".format(shapes_key([path.Shape]), twist)
        if getattr(guide, self._SWEEP_KEY) == key:
            return False
        try:
            guide.Shape = twist_guide(path.Shape, twist)
        except TwistError as exc:
            raise KernelError(str(exc))
        setattr(guide, self._SWEEP_KEY, key)
        return True

    def _insert_sweep_helper(self, obj, helper):
        """Range ``helper`` juste avant ``obj`` ; la pointe ne bouge pas."""
        self._own_thin_helpers(obj, [helper])
        body = obj.getParentGeoFeatureGroup()
        tip = body.Tip
        body.removeObject(helper)
        body.insertObject(helper, obj, False)
        body.Tip = tip

    def _drop_sweep_size(self, obj, prop):
        """La cote ne sert plus : son équation non plus."""
        if prop in obj.PropertiesList:
            obj.setExpression(prop, None)

    def _set_sweep_round_pick(self, obj, picks, values):
        """Profil d'un balayage réédité : ``diameter`` en fait un rond, une
        esquisse le reprend. La cote passe dans ``values`` sous son nom de
        propriété, que ``set_params`` pose. Rend les objets neufs."""
        circle = self._sweep_round(obj)
        if "diameter" not in picks:
            if circle is None:
                self._drop_sweep_size(obj, "Diameter")
            else:
                self._aim_sweep_round(circle, self._as_object(obj.Spine))
            return []
        diameter = self._sweep_diameter(picks["diameter"])
        values["Diameter"] = diameter
        if circle is not None:
            self._aim_sweep_round(circle, self._as_object(obj.Spine))
            return []
        start = 1.0 if isinstance(diameter, str) else diameter
        circle = self._new_sweep_round(obj.getParentGeoFeatureGroup(),
                                       self._as_object(obj.Spine), start)
        self._insert_sweep_helper(obj, circle)
        self._sweep_size_prop(obj, "Diameter", start)
        obj.Profile = circle
        return [circle]

    def _set_sweep_twist_pick(self, obj, picks, spec, values, made):
        """Torsion d'un balayage réédité, après ses autres réglages ;
        ``made`` : les liants qu'ils ont faits. Rend les objets neufs."""
        twist = self._sweep_angle(picks["twist"] or 0) if (
            "twist" in picks) else spec.get("twist", 0)
        if not twist:
            self._drop_sweep_size(obj, "Twist")
            return []
        self._check_twist(picks.get("orientation")
                          or spec.get("orientation"),
                          self._sweep_round(obj) is not None)
        if "twist" in picks:
            values["Twist"] = twist
        old = next((h for h in self._swept_helpers(obj)
                    if getattr(h, self._SWEEP_TWIST, False)), None)
        if old is not None:
            self._set_sweep_guide(obj, old)
            obj.Mode = "Auxiliary"
            return []
        if made:
            self._require_doc().recompute()   # la forme d'un liant neuf
        start = 90.0 if isinstance(twist, str) else twist
        guide = self._new_sweep_twist(obj.getParentGeoFeatureGroup(),
                                      self._as_object(obj.Spine), start)
        self._insert_sweep_helper(obj, guide)
        self._sweep_size_prop(obj, "Twist", start)
        self._set_sweep_guide(obj, guide)
        obj.Mode = "Auxiliary"
        return [guide]

    def _refresh_sweeps(self):
        """Recopie le diamètre des profils ronds, refait les guides de
        torsion. Vrai si l'un a changé."""
        changed = False
        for obj in self._require_doc().Objects:
            if (obj.TypeId not in ("PartDesign::AdditivePipe",
                                   "PartDesign::SubtractivePipe")
                    or getattr(obj, "Suppressed", False)):
                continue
            circle, guide = self._sweep_round(obj), self._sweep_twist(obj)
            if ("Twist" in obj.PropertiesList
                    and obj.Refine != (guide is None)):
                # Affinée, une pièce torsadée se répète mal : des copies
                # manquent ou sont fausses, sans erreur.
                obj.Refine = guide is None
                changed = True
            if guide is not None:
                changed = self._unrefine_copies(obj) or changed
            if circle is None and guide is None:
                continue
            try:
                if circle is not None:
                    diameter = self._sweep_diameter(float(obj.Diameter))
                    if abs(circle.Geometry[0].Radius * 2 - diameter) > 1e-9:
                        circle.setDatum(1, diameter)
                        changed = True
                if guide is not None:
                    changed = self._shape_sweep_twist(
                        guide, self._as_object(obj.Spine),
                        float(obj.Twist)) or changed
                self._frozen_failures.pop(obj.Name, None)
            except Exception as exc:  # noqa: BLE001
                self._frozen_fail(obj, exc)
        return changed

    @staticmethod
    def _unrefine_copies(twisted):
        """Une fonction entre le balayage torsadé et sa répétition affine
        aussi la pièce : elle s'en passe. Vrai si l'une a changé."""
        changed = False
        for pattern in twisted.InList:
            if twisted not in (getattr(pattern, "Originals", None) or ()):
                continue
            step = getattr(pattern, "BaseFeature", None)
            while step is not None and step is not twisted:
                if getattr(step, "Refine", False):
                    step.Refine = False
                    changed = True
                step = getattr(step, "BaseFeature", None)
        return changed

    def _check_sweep_shape(self, obj):
        """Refuse un volume abîmé, que FreeCAD rend sans le dire."""
        from engine.kernel import KernelError
        circle, twist = self._sweep_round(obj), self._sweep_twist(obj)
        if circle is None and twist is None:
            return
        shape = obj.AddSubShape
        if not shape.isNull() and shape.isValid() and shape.Volume > 0:
            self._check_coils(obj)
            return
        if circle is not None:
            raise KernelError(
                "balayage : ce diamètre est trop grand pour une courbe de la "
                "trajectoire")
        raise KernelError("balayage : le modeleur rate cette torsion — "
                          "réduisez l'angle ou adoucissez la trajectoire")

    def _check_coils(self, obj):
        """Refuse un tube ajouté qui se touche : des spires au diamètre de
        leur pas. Un enlèvement le peut, il ne laisse pas de paroi."""
        from engine.kernel import KernelError
        from engine.tubetouch import step_for, touches
        if (obj.TypeId != "PartDesign::AdditivePipe"
                or self._sweep_round(obj) is None):
            return
        import Part
        path = self._as_object(obj.Spine)
        diameter = float(obj.Diameter)
        for chain in Part.sortEdges(path.Shape.Edges):
            wire = Part.Wire(chain)
            step = step_for(wire.Length, diameter)
            points = []
            for edge in wire.OrderedEdges:
                row = [tuple(p) for p in edge.discretize(
                    Number=max(5, math.ceil(edge.Length / step) + 1))]
                if edge.Orientation == "Reversed":
                    row.reverse()
                points += row[1:] if points else row
            if touches(points, diameter):
                raise KernelError(
                    "balayage : le tube se touche lui-même — réduisez le "
                    "diamètre ou écartez les spires")

    def _check_coils_after(self, edited):
        """``edited`` vient de changer : les tubes ronds qui suivent cette
        trajectoire, ou ce balayage."""
        for obj in self._require_doc().Objects:
            if (obj.TypeId == "PartDesign::AdditivePipe"
                    and not getattr(obj, "Suppressed", False)
                    and (obj is edited or edited in obj.OutListRecursive)):
                self._check_coils(obj)
