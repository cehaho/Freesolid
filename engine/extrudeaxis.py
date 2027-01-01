"""Extrusion le long d'une arête ou d'un axe, et enlèvement qui garde
l'intérieur du profil.

La direction est portée par une ligne cachée, calée sur l'arête ou l'axe à
chaque reconstruction et toujours tournée du côté de la normale de
l'esquisse : « Inverser » garde ainsi son sens. FreeCAD prend cette ligne
pour ``ReferenceAxis`` et compte les profondeurs le long d'elle.

Garder l'intérieur : FreeCAD ne sait enlever que ce que le profil contient.
Un profil caché le remplace, un grand cadre percé du profil, refait quand
l'esquisse ou la pièce change ; dans FreeCAD seul, il reste tel quel. Les
imports FreeCAD restent dans les méthodes.
"""

import math

from engine.refaxes import AXIS_PREFIX, datum_axis_name

#: Plus près que cela du plan de l'esquisse (sinus de l'angle), une
#: direction n'extrude rien d'utile.
FLATTEST = 0.01

#: Fins qui se règlent sur tout le profil : un cadre bien plus grand que la
#: pièce n'y rencontre rien.
_BOUNDED_ENDS = ("suivant", "corps")


def frame_half(reach):
    """Demi-côté du cadre qui déborde ``reach`` : une puissance de deux,
    pour qu'il ne change pas à chaque retouche de la pièce."""
    return 2.0 ** math.ceil(math.log2(max(reach, 1.0) * 1.25))


def keep_inside_problem(cond, cond2=None, thin=False):
    """Pourquoi un enlèvement ne peut pas garder l'intérieur, ou None."""
    if thin:
        return "garder l'intérieur du profil : sans paroi mince"
    if cond in _BOUNDED_ENDS or cond2 in _BOUNDED_ENDS:
        return ("garder l'intérieur du profil : choisissez une profondeur, "
                "« à travers tout », une face ou un sommet")
    return None


class ExtrudeAxisMixin:
    """Méthodes de add_pad, add_pocket et de leur réédition."""

    #: Sur la ligne cachée : « edge », « datum » ou l'axe d'origine.
    _PULL = "FreeSolidPull"
    #: Sur le profil caché : l'esquisse (ou son liant), son empreinte.
    _INSIDE = "FreeSolidInsideOf"
    _INSIDE_KEY = "FreeSolidInsideKey"

    # -- direction ----------------------------------------------------------

    def _pull_line(self, obj):
        """La ligne cachée qui porte la direction de ``obj``, ou None."""
        axis = getattr(obj, "ReferenceAxis", None)
        line = axis[0] if axis else None
        return line if getattr(line, self._PULL, "") else None

    def _pull_way(self, obj):
        """La direction choisie pour ``obj`` (vecteur unité, repère du
        corps, du côté de la normale de l'esquisse), ou None."""
        line = self._pull_line(obj)
        return self._plane_normal(line) if line is not None else None

    def _set_pull(self, obj, base, axis, owner=None):
        """Extrude ``obj`` le long de ``axis`` : ``edge:<n>``, une arête
        droite de ``base`` ; ``datum:<nom>``, un axe de référence ; X, Y ou
        Z. Vide : perpendiculaire à l'esquisse. ``owner`` : ``obj``, quand
        on le réédite ; son axe est plus ancien que lui. Rend la ligne
        neuve, dans une liste."""
        from engine.kernel import KernelError
        axis = str(axis or "").strip()
        line = self._pull_line(obj)
        if not axis:
            if line is not None:
                normal = self._sketch_normal_axis(self._thin_helpers(obj))
                obj.ReferenceAxis = (None if normal is None
                                     else (normal, [""]))
                obj.AlongSketchNormal = True
                self._require_doc().removeObject(line.Name)
            return []
        source, rank = None, -1
        if axis.startswith("edge:"):
            kind = "edge"
            if base is None:
                raise KernelError("direction : la pièce n'a pas encore "
                                  "d'arête à suivre ici — choisissez un axe")
            rank = self._pull_edge(base, axis[len("edge:"):])[0]
            source = base
        elif datum_axis_name(axis) is not None:
            kind = "datum"
            source = self._datum_axis(axis, owner)
        else:
            kind = axis.upper()
            self._origin_axis(kind, obj.getParentGeoFeatureGroup())
        made = []
        if line is None:
            line = self._new_pull_line(obj)
            made.append(line)
        setattr(line, self._PULL, kind)
        line.PullBase = source
        line.PullEdge = rank
        try:
            self._place_pull(obj, line)
        except KernelError:
            self._remove_all(made)
            raise
        obj.ReferenceAxis = (line, [""])
        # La profondeur se compte le long de la direction.
        obj.AlongSketchNormal = False
        return made

    def _new_pull_line(self, obj):
        body = obj.getParentGeoFeatureGroup()
        tip = body.Tip
        line = self._new_thin_helper(body, "PartDesign::Line", "Pull",
                                     "Direction de l'extrusion")
        line.addProperty("App::PropertyString", self._PULL, "FreeSolid",
                         "Direction d'une extrusion")
        line.addProperty("App::PropertyLinkGlobal", "PullBase", "FreeSolid",
                         "Pièce de l'arête, ou axe de référence")
        line.addProperty("App::PropertyInteger", "PullEdge", "FreeSolid",
                         "Arête suivie, à son rang")
        line.MapMode = "Deactivated"
        line.Visibility = False
        self._own_thin_helpers(obj, [line])
        if body.Tip is not tip:
            body.Tip = tip
        return line

    @staticmethod
    def _pull_edge(base, rank):
        """``(numéro, direction)`` de l'arête droite ``rank`` de ``base``."""
        from engine.kernel import KernelError
        edges = base.Shape.Edges
        try:
            index = int(rank)
        except ValueError:
            index = -1
        if not 0 <= index < len(edges):
            raise KernelError("arête inconnue : {}".format(rank))
        edge = edges[index]
        if edge.Curve.TypeId not in ("Part::GeomLine",
                                     "Part::GeomLineSegment"):
            raise KernelError("direction : cliquez une arête droite")
        return index, edge.Vertexes[-1].Point - edge.Vertexes[0].Point

    def _place_pull(self, obj, line):
        """Cale la ligne sur ce qu'elle suit ; vrai si elle a bougé. Sa
        source supprimée, elle reste où elle était."""
        from engine.kernel import KernelError
        App = self._app()
        kind, source = getattr(line, self._PULL), line.PullBase
        body = line.getParentGeoFeatureGroup()
        inward = body.getGlobalPlacement().inverse().Rotation
        if kind in ("edge", "datum"):
            if source is None:
                return False
            if kind == "edge":
                way = self._pull_edge(source, line.PullEdge)[1]
            else:
                way = inward.multVec(source.getGlobalPlacement().Rotation
                                     .multVec(App.Vector(0, 0, 1)))
        else:
            way = App.Vector(*self._AXIS_DIRECTIONS[kind])
        sketch = self._profile_sketch(obj)
        if sketch is None:
            raise KernelError("cette fonction n'a pas d'esquisse pour profil")
        normal = inward.multVec(sketch.getGlobalPlacement().Rotation.multVec(
            App.Vector(0, 0, 1)))
        way.normalize()
        if abs(way.dot(normal)) < FLATTEST:
            raise KernelError("direction : l'arête ou l'axe est parallèle au "
                              "plan de l'esquisse")
        if way.dot(normal) < 0:
            way = way * -1
        here = line.Placement.Rotation.multVec(App.Vector(0, 0, 1))
        if here.getAngle(way) < 1e-9:
            return False
        line.Placement = App.Placement(
            sketch.Placement.Base, App.Rotation(App.Vector(0, 0, 1), way))
        return True

    def _pull_state(self, obj):
        """``{axis, axis_label}`` d'une extrusion, dans les mots de sa
        création : None, perpendiculaire à l'esquisse ; ``edge:`` sans
        numéro, une arête qui n'est plus sur la pièce à son rang."""
        line = self._pull_line(obj)
        if line is None:
            return {"axis": None, "axis_label": None}
        kind, source = getattr(line, self._PULL), line.PullBase
        if kind == "edge" or source is None and kind == "datum":
            rank = self._element_on(getattr(obj, "BaseFeature", None), source,
                                    "Edges", line.PullEdge) if source else None
            return {"axis": "edge:" + ("" if rank is None else str(rank)),
                    "axis_label": None}
        if kind == "datum":
            return {"axis": AXIS_PREFIX + source.Name,
                    "axis_label": source.Label}
        return {"axis": kind, "axis_label": None}

    # -- garder l'intérieur du profil ---------------------------------------

    def _inside_profile(self, obj):
        """Le profil caché d'un enlèvement qui garde l'intérieur, ou None."""
        profile = self._as_object(getattr(obj, "Profile", None))
        return profile if self._INSIDE in getattr(
            profile, "PropertiesList", ()) else None

    def _set_profile_link(self, obj, link):
        """Pose le profil de ``obj``, à travers son profil caché."""
        frame = self._inside_profile(obj)
        if frame is None:
            obj.Profile = link
        else:
            setattr(frame, self._INSIDE,
                    link if isinstance(link, tuple) else (link, [""]))

    def _set_keep_inside(self, obj, keep):
        """L'enlèvement ``obj`` garde ce que son profil entoure et ôte le
        reste, ou l'inverse. Rend le profil caché neuf, dans une liste."""
        from engine.kernel import KernelError
        if not isinstance(keep, bool):
            raise KernelError("garder l'intérieur : booléen attendu")
        frame = self._inside_profile(obj)
        if keep == (frame is not None):
            return []
        if not keep:
            obj.Profile = getattr(frame, self._INSIDE)
            self._require_doc().removeObject(frame.Name)
            return []
        body = obj.getParentGeoFeatureGroup()
        tip = body.Tip
        frame = self._new_thin_helper(body, "PartDesign::SubShapeBinder",
                                      "InsideProfile",
                                      "Profil dont l'intérieur reste")
        frame.addProperty("App::PropertyLinkSub", self._INSIDE, "FreeSolid",
                          "Profil gardé")
        frame.addProperty("App::PropertyString", self._INSIDE_KEY,
                          "FreeSolid", "Empreinte du profil et du cadre")
        frame.Visibility = False
        self._own_thin_helpers(obj, [frame])
        if body.Tip is not tip:
            body.Tip = tip
        link = obj.Profile
        setattr(frame, self._INSIDE, link if isinstance(link, tuple)
                else (link, [""]))
        try:
            self._shape_inside(obj, frame)
        except Exception:
            self._remove_all([frame])
            raise
        obj.Profile = frame
        return [frame]

    def _shape_inside(self, obj, frame):
        """Refait le cadre percé du profil si l'esquisse ou la pièce a
        changé ; vrai s'il a bougé."""
        import Part
        from engine.kernel import KernelError
        from engine.loftguides import shapes_key
        source, subs = getattr(frame, self._INSIDE)
        if source.Shape.isNull():
            source.recompute()   # une esquisse tout juste tracée
        shape = source.Shape
        edges = [shape.getElement(sub) for sub in subs if sub] or shape.Edges
        wires = [Part.Wire(chain) for chain in Part.sortEdges(edges)]
        if not wires or not all(wire.isClosed() for wire in wires):
            raise KernelError("garder l'intérieur du profil : il doit être "
                              "fermé")
        outline = Part.makeCompound(wires)
        plane = outline.findPlane()
        if plane is None:
            raise KernelError("garder l'intérieur du profil : il doit être "
                              "plan")
        center = plane.projectPoint(outline.BoundBox.Center)
        way = self._pull_way(obj)
        slope = 0.0
        if way is not None:
            rise = abs(way.dot(plane.Axis))
            slope = math.sqrt(max(0.0, 1 - rise * rise)) / rise
        reach = max((corner - center).Length for box in
                    [outline.BoundBox] + self._inside_boxes(obj)
                    for corner in (box.getPoint(i) for i in range(8)))
        half = frame_half(reach * (1 + slope))
        key = "{} {:.9g}".format(shapes_key([outline]), half)
        if getattr(frame, self._INSIDE_KEY) == key:
            return False
        across = plane.Axis.cross(min(
            (self._app().Vector(*v) for v in ((1, 0, 0), (0, 1, 0),
                                              (0, 0, 1))),
            key=lambda v: abs(v.dot(plane.Axis))))
        across.normalize()
        up = plane.Axis.cross(across)
        corners = [center + across * (half * a) + up * (half * b)
                   for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1))]
        frame.Shape = Part.makeFace(
            wires + [Part.makePolygon(corners)], "Part::FaceMakerBullseye")
        setattr(frame, self._INSIDE_KEY, key)
        return True

    def _inside_boxes(self, obj):
        """L'encombrement de ce que ``obj`` creuse : la pièce d'avant lui et
        les autres corps, dans le repère de son corps."""
        body = obj.getParentGeoFeatureGroup()
        inward = body.getGlobalPlacement().inverse()
        found = []
        base = getattr(obj, "BaseFeature", None)
        if base is not None and not base.Shape.isNull():
            found.append(base.Shape.BoundBox)
        for cut in self._scope_cuts(obj):
            other = getattr(cut, "BaseFeature", None)
            if other is not None and not other.Shape.isNull():
                found.append(other.Shape.BoundBox.transformed(
                    inward.multiply(cut.getParentGeoFeatureGroup()
                                    .getGlobalPlacement()).Matrix))
        return [box for box in found if box.isValid()]

    def _check_inside_left(self, obj):
        """FreeCAD vide la pièce sans rien dire quand le profil est à côté
        d'elle."""
        from engine.kernel import KernelError
        if self._inside_profile(obj) is None or getattr(
                obj, "Suppressed", False):
            return
        if obj.Shape.isNull() or not obj.Shape.Solids:
            raise KernelError("garder l'intérieur du profil : il ne resterait "
                              "rien, le profil est à côté de la pièce")

    # -- reconstruction -----------------------------------------------------

    def _refresh_extrude_axes(self):
        """Après une reconstruction : les directions suivent leur arête ou
        leur axe, les cadres leur profil. Vrai si l'un a changé."""
        changed = False
        for obj in list(self._require_doc().Objects):
            if (obj.TypeId not in self._EXTRUDE_KINDS
                    or getattr(obj, "Suppressed", False)):
                continue
            line, frame = self._pull_line(obj), self._inside_profile(obj)
            if line is None and frame is None:
                continue
            try:
                if line is not None:
                    changed = self._place_pull(obj, line) or changed
                if frame is not None:
                    changed = self._shape_inside(obj, frame) or changed
                if self._zone_frame(obj) is None:   # sinon, c'est elle qui dit
                    self._frozen_failures.pop(obj.Name, None)
            except Exception as exc:  # noqa: BLE001
                self._frozen_fail(obj, exc)
        return changed
