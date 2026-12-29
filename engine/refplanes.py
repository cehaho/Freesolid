"""Plans de référence construits sur plusieurs appuis : trois points, une
arête et un angle, une position sur une courbe, un cylindre, deux faces.

Chaque plan garde son mode (``FreeSolidPlaneMode``) et s'accroche par
FreeCAD : il suit la pièce. L'angle se mesure depuis une face ou un plan
d'origine, dont la normale est portée par un objet caché. Un plan décalé
d'une face ou d'un plan d'origine n'a pas de mode (``refgeom.py``). Les
imports FreeCAD restent dans les méthodes ; ``curve_spot`` est testée en
CI.
"""

_MODE_PROP = "FreeSolidPlaneMode"

#: Mode -> ce qu'il prend, dans les mots de la création.
PLANE_MODES = {
    "points": ("vertices",),
    "edge": ("edge", "face", "base", "angle"),
    "normal": ("edge", "curve", "at"),
    "tangent": ("cylinder", "face", "base", "angle", "flip"),
    "middle": ("faces",),
}


def curve_spot(lengths, percent):
    """Où tombe ``percent`` (0 à 100) d'une chaîne d'arêtes de longueurs
    ``lengths`` : ``(rang de l'arête, longueur depuis son début)``."""
    total = sum(lengths)
    left = total * min(max(percent, 0.0), 100.0) / 100.0
    for rank, length in enumerate(lengths):
        if left <= length + 1e-9 or rank == len(lengths) - 1:
            return rank, min(left, length)
        left -= length
    raise ValueError("courbe vide")


class RefPlaneMixin:
    """Méthodes de add_datum_plane et de sa réédition."""

    def _plane_mode(self, obj):
        return str(getattr(obj, _MODE_PROP, "") or "")

    @staticmethod
    def _flat_support(obj):
        """Les appuis d'un objet, un couple ``(objet, élément)`` chacun :
        FreeCAD regroupe ceux d'un même objet."""
        support = (getattr(obj, "AttachmentSupport", None)
                   or getattr(obj, "Support", None) or [])
        flat = []
        for target, subs in support:
            subs = list(subs) if isinstance(subs, (list, tuple)) else [subs]
            flat += [(target, str(sub)) for sub in (subs or [""])]
        return flat

    # -- pose ---------------------------------------------------------------

    def _define_plane(self, plane, tip, mode, **given):
        """Pose ``plane`` selon ``mode``. ``tip`` : la pièce dont viennent
        faces, arêtes et sommets. Ses objets cachés d'avant partent."""
        from engine.kernel import KernelError
        if mode not in PLANE_MODES:
            raise KernelError("type de plan inconnu : {}".format(mode))
        given = {key: value for key, value in given.items()
                 if value is not None}
        for key in given:
            if key not in PLANE_MODES[mode]:
                raise KernelError("propriété non éditable : {}".format(key))
        App = self._app()
        olds = self._thin_helpers(plane)
        support, map_mode, angle, at = getattr(
            self, "_plane_by_" + mode)(plane, tip, **given)
        plane.AttachmentSupport = support
        try:
            plane.MapMode = map_mode
        except ValueError:
            raise KernelError(
                "plan à mi-distance : FreeCAD {} requis".format("26.3"))
        plane.MapPathParameter = at
        plane.AttachmentOffset = App.Placement(
            App.Vector(), App.Rotation(App.Vector(1, 0, 0), angle))
        self._set_plane_mode(plane, mode)
        for old in olds:
            self._require_doc().removeObject(old.Name)

    def _set_plane_mode(self, plane, mode):
        if _MODE_PROP not in plane.PropertiesList:
            if not mode:
                return
            plane.addProperty("App::PropertyString", _MODE_PROP, "FreeSolid",
                              "Façon dont ce plan est défini")
        setattr(plane, _MODE_PROP, mode)

    def _plane_number(self, key, value, default=0.0):
        from engine.kernel import KernelError, parse_user_number
        if value is None:
            return default
        number = parse_user_number(value)
        if number is None:
            raise KernelError("valeur invalide pour {} : {}".format(key,
                                                                    value))
        return float(number)

    @staticmethod
    def _plane_element(tip, kind, rank):
        """La face ou l'arête ``rank`` (base 0) de ``tip``."""
        from engine.kernel import KernelError
        items = tip.Shape.Faces if kind == "face" else tip.Shape.Edges
        if (isinstance(rank, bool) or not isinstance(rank, int)
                or not 0 <= rank < len(items)):
            raise KernelError(
                ("face inconnue : {}" if kind == "face"
                 else "arête inconnue : {}").format(rank))
        return items[rank]

    def _plane_reference(self, plane, tip, face, base):
        """Ce depuis quoi un angle se mesure : ``(appui, normale)``, une
        face plane ou un plan d'origine."""
        from engine.kernel import KernelError
        if face is not None:
            target = self._plane_element(tip, "face", face)
            if target.Surface.TypeId != "Part::GeomPlane":
                raise KernelError("l'angle se mesure depuis une face plane")
            u0, u1, v0, v1 = target.ParameterRange
            return ((tip, "Face{}".format(face + 1)),
                    target.normalAt((u0 + u1) / 2, (v0 + v1) / 2))
        role = self._PLANE_ROLES.get(str(base or "XY").upper())
        if role is None:
            raise KernelError(
                "plan inconnu « {} » — attendu XY, XZ ou YZ".format(base))
        origin = self._origin_feature(role, plane.getParentGeoFeatureGroup())
        return (origin, ""), self._plane_normal(origin)

    def _plane_normal(self, obj):
        return obj.Placement.Rotation.multVec(self._app().Vector(0, 0, 1))

    def _plane_helper(self, plane, type_id, name, label):
        body = plane.getParentGeoFeatureGroup()
        tip = body.Tip
        helper = self._new_thin_helper(body, type_id, name, label)
        helper.Visibility = False
        self._own_thin_helpers(plane, [helper])
        if body.Tip is not tip:
            body.Tip = tip
        return helper

    def _plane_by_points(self, plane, tip, vertices=None):
        from engine.kernel import KernelError
        if not isinstance(vertices, (list, tuple)) or len(vertices) != 3:
            raise KernelError("plan par trois points : cliquez trois sommets")
        ranks = [self._nearest_vertex(tip.Shape, at) for at in vertices]
        a, b, c = [tip.Shape.Vertexes[rank].Point for rank in ranks]
        if (b - a).cross(c - a).Length <= 1e-6 * max(
                1.0, (b - a).Length * (c - a).Length):
            raise KernelError("plan par trois points : les trois sommets "
                              "sont alignés")
        return ([(tip, "Vertex{}".format(r + 1)) for r in ranks],
                "ThreePointsPlane", 0.0, 0.0)

    def _plane_by_edge(self, plane, tip, edge=None, face=None, base=None,
                       angle=None):
        """Contient l'arête droite ; à l'angle 0, parallèle à la face ou au
        plan d'origine."""
        from engine.kernel import KernelError
        if edge is None:
            raise KernelError("plan par une arête : cliquez une arête droite")
        line = self._plane_element(tip, "edge", edge)
        if line.Curve.TypeId != "Part::GeomLine":
            raise KernelError("plan par une arête : cliquez une arête droite")
        angle = self._plane_number("angle", angle)
        source, normal = self._plane_reference(plane, tip, face, base)
        way = line.Vertexes[-1].Point - line.Vertexes[0].Point
        if abs(way.normalize().dot(normal)) > 1e-6:
            raise KernelError("plan par une arête : l'arête doit être "
                              "parallèle à la face ou au plan d'où l'angle "
                              "se mesure")
        corner = next(i for i, v in enumerate(tip.Shape.Vertexes)
                      if v.isSame(line.Vertexes[0]))
        corner = (tip, "Vertex{}".format(corner + 1))
        # FreeCAD oriente un plan sur une arête et une ligne, pas sur une
        # face : une ligne cachée porte la normale.
        helper = self._plane_helper(plane, "PartDesign::Line", "PlaneNormal",
                                    "Normale du plan de référence")
        if face is not None:
            helper.AttachmentSupport = [source, corner]
            helper.MapMode = "FaceNormal"
        else:
            helper.AttachmentSupport = [source]
            helper.MapMode = "ObjectZ"
        helper.recompute()
        return ([corner, (tip, "Edge{}".format(edge + 1)), (helper, "")],
                "OXZ", angle, 0.0)

    def _plane_by_normal(self, plane, tip, edge=None, curve=None, at=None):
        """Perpendiculaire à une arête, une esquisse ou une courbe 3D, à
        ``at`` pour cent de sa longueur."""
        import Part
        from engine.kernel import KernelError
        percent = self._plane_number("at", at)
        if not 0 <= percent <= 100:
            raise KernelError("position sur la courbe : de 0 à 100 %")
        if curve is not None:
            source = self._require_doc().getObject(str(curve))
            if (source is None or source.TypeId not in (
                    "Sketcher::SketchObject", "Part::Feature", "Part::Helix")
                    or source.Shape.isNull() or not source.Shape.Edges
                    or source.Shape.Faces):
                raise KernelError("courbe inconnue : {} (esquisse ou courbe "
                                  "3D)".format(curve))
            if plane.Name in self._tree_order():
                self._refuse_later_source(plane, source)
            edges = source.Shape.Edges
            chains = Part.sortEdges(edges)
            if len(chains) != 1:
                raise KernelError("plan perpendiculaire : la courbe doit "
                                  "être d'un seul tenant")
            chain = chains[0]
        elif edge is not None:
            source = tip
            edges = tip.Shape.Edges
            chain = [self._plane_element(tip, "edge", edge)]
        else:
            raise KernelError("plan perpendiculaire : cliquez une arête, une "
                              "esquisse ou une courbe")
        rank, reach = curve_spot([e.Length for e in chain], percent)
        picked = chain[rank]
        if curve is not None:
            index = next(
                (i for i, e in enumerate(edges) if e.isSame(picked)),
                None)
            if index is None:
                index = min(range(len(edges)), key=lambda i: (
                    edges[i].CenterOfMass - picked.CenterOfMass).Length)
            # Parcourue à l'envers : la longueur se compte de l'autre bout.
            if picked.Orientation == "Reversed":
                reach = picked.Length - reach
            picked = edges[index]
        else:
            index = edge
        first, last = picked.FirstParameter, picked.LastParameter
        spot = (0.0 if reach <= 1e-9 else 1.0
                if reach >= picked.Length - 1e-9
                else (picked.getParameterByLength(reach) - first)
                / (last - first))
        if "FreeSolidPlaneAt" not in plane.PropertiesList:
            plane.addProperty("App::PropertyFloat", "FreeSolidPlaneAt",
                              "FreeSolid", "Position sur la courbe, en %")
        plane.FreeSolidPlaneAt = percent
        return ([(source, "Edge{}".format(index + 1))], "NormalToEdge",
                0.0, spot)

    def _plane_by_middle(self, plane, tip, faces=None):
        """Entre deux faces planes ; elles se croisent : leur bissectrice."""
        from engine.kernel import KernelError
        if (not isinstance(faces, (list, tuple)) or len(faces) != 2
                or faces[0] == faces[1]):
            raise KernelError("plan à mi-distance : cliquez deux faces")
        for rank in faces:
            if self._plane_element(tip, "face", rank).Surface.TypeId != (
                    "Part::GeomPlane"):
                raise KernelError("plan à mi-distance : cliquez deux faces "
                                  "planes")
        return ([(tip, "Face{}".format(rank + 1)) for rank in faces],
                "MidPlane", 0.0, 0.0)

    def _plane_by_tangent(self, plane, tip, cylinder=None, face=None,
                          base=None, angle=None, flip=None):
        """Tangent à une face cylindrique ; à l'angle 0, parallèle à la face
        ou au plan d'origine — sans l'un ni l'autre, le premier plan
        d'origine qui longe le cylindre. ``flip`` : de l'autre côté du
        cylindre."""
        from engine.kernel import KernelError
        if cylinder is None:
            raise KernelError("plan tangent : cliquez une face cylindrique")
        surface = self._plane_element(tip, "face", cylinder).Surface
        if surface.TypeId != "Part::GeomCylinder":
            raise KernelError("plan tangent : cliquez une face cylindrique")
        if face is None and not base:
            base = next(b for b in ("XZ", "XY", "YZ") if abs(
                self._plane_reference(plane, tip, None, b)[1].dot(
                    surface.Axis)) < 0.8)
        angle = self._plane_number("angle", angle)
        source, _ = self._plane_reference(plane, tip, face, base)
        wall = (tip, "Face{}".format(cylinder + 1))
        # FreeCAD pose le plan au point du cylindre le plus proche d'un
        # point donné : un point caché, calé du bon côté.
        helper = self._plane_helper(plane, "PartDesign::Point", "TangentPoint",
                                    "Point de tangence")
        for type_id, prop, text in (
                ("App::PropertyLinkSub", "TangentWall", "Face cylindrique"),
                ("App::PropertyLinkSub", "TangentFrom",
                 "D'où l'angle se mesure"),
                ("App::PropertyFloat", "TangentAngle", "Angle, en degrés"),
                ("App::PropertyBool", "TangentFlip", "De l'autre côté")):
            helper.addProperty(type_id, prop, "FreeSolid", text)
        helper.MapMode = "Deactivated"
        helper.TangentWall = (wall[0], [wall[1]])
        helper.TangentFrom = (source[0], [source[1]])
        helper.TangentAngle = angle
        helper.TangentFlip = bool(flip)
        self._place_tangent_point(helper)
        helper.recompute()
        return [wall, (helper, "")], "TangentPlane", 0.0, 0.0

    def _place_tangent_point(self, helper):
        """Cale le point de tangence sur le cylindre ; vrai s'il a bougé."""
        from engine.kernel import KernelError
        App = self._app()
        target, subs = helper.TangentWall
        wall = target.Shape.getElement(subs[0])
        origin, subs = helper.TangentFrom
        if subs and subs[0]:
            face = origin.Shape.getElement(subs[0])
            u0, u1, v0, v1 = face.ParameterRange
            normal = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
        else:
            normal = self._plane_normal(origin)
        axis = App.Vector(wall.Surface.Axis)
        across = normal - axis * normal.dot(axis)
        if across.Length < 1e-6:
            raise KernelError("plan tangent : la face ou le plan de départ "
                              "est perpendiculaire au cylindre")
        across.normalize()
        across = App.Rotation(axis, helper.TangentAngle).multVec(across)
        if helper.TangentFlip:
            across = across * -1
        center = App.Vector(wall.Surface.Center)
        center = center + axis * (wall.CenterOfMass - center).dot(axis)
        spot = center + across * wall.Surface.Radius
        if (helper.Placement.Base - spot).Length < 1e-9:
            return False
        helper.Placement = App.Placement(spot, App.Rotation())
        return True

    def _refresh_tangent_points(self):
        """Après une reconstruction : les points de tangence suivent leur
        cylindre. Vrai si l'un a bougé."""
        doc = getattr(self, "_doc", None)
        moved = False
        for obj in list(doc.Objects) if doc is not None else ():
            if "TangentWall" not in obj.PropertiesList:
                continue
            try:
                moved = self._place_tangent_point(obj) or moved
            except Exception:  # noqa: BLE001 — le cylindre a disparu : le
                pass           # plan le dit à la reconstruction
        return moved

    # -- lecture et réédition -----------------------------------------------

    def _plane_spec(self, obj, mode):
        """``_reference_spec`` d'un plan à mode : ce qu'il prend, dans les
        mots de sa création, sur la pièce à son rang (None pour ce qui n'y
        est plus)."""
        base = self._reference_rank_base(obj)
        support = self._flat_support(obj)
        spec = {"kind": "plane", "mode": mode}

        def rank(item, prefix, kind):
            target, name = item
            if not (name.startswith(prefix) and name[len(prefix):].isdigit()):
                return None
            return self._element_on(base, target, kind,
                                    int(name[len(prefix):]) - 1)

        def reference(item):
            role = str(getattr(item[0], "Role", ""))
            planes = {r: k for k, r in self._PLANE_ROLES.items()}
            if role in planes:
                spec["base"] = planes[role]
            else:
                spec["face"] = rank(item, "Face", "Faces")

        if mode == "points":
            spec["vertices"] = [
                [round(float(c), 9) for c in t.Shape.getElement(n).Point]
                for t, n in support]
        elif mode == "middle":
            spec["faces"] = [rank(item, "Face", "Faces") for item in support]
        elif mode == "normal":
            item = support[0]
            if item[0].TypeId in ("Sketcher::SketchObject", "Part::Feature",
                                  "Part::Helix"):
                spec["curve"] = item[0].Name
                spec["curve_label"] = item[0].Label
            else:
                spec["edge"] = rank(item, "Edge", "Edges")
            spec["at"] = round(float(obj.FreeSolidPlaneAt), 9)
        elif mode == "edge":
            spec["edge"] = rank(support[1], "Edge", "Edges")
            reference(self._flat_support(support[2][0])[0])
            spec["angle"] = round(float(obj.AttachmentOffset.Rotation
                                        .getYawPitchRoll()[2]), 9)
        elif mode == "tangent":
            spec["cylinder"] = rank(support[0], "Face", "Faces")
            helper = support[1][0]
            origin, subs = helper.TangentFrom
            reference((origin, str(subs[0]) if subs else ""))
            spec["angle"] = round(float(helper.TangentAngle), 9)
            spec["flip"] = bool(helper.TangentFlip)
        return spec

    def _set_plane_params(self, obj, values):
        """``set_params`` d'un plan à mode, ou d'un plan qui en prend un :
        ce qui n'est pas donné reste, sauf au changement de mode."""
        from engine.kernel import KernelError
        before = self._plane_mode(obj)
        mode = str(values.pop("mode", None) or before)
        given = {}
        if mode == before:
            given = {k: v for k, v in (self._reference_spec(obj) or {}).items()
                     if k in PLANE_MODES[mode]}
            # Une face remplace le plan d'origine, une arête la courbe ; et
            # l'inverse.
            for a, b in (("face", "base"), ("edge", "curve")):
                if values.get(a) is not None:
                    given.pop(b, None)
                if values.get(b) is not None:
                    given.pop(a, None)
        given.update(values)
        base = (self._reference_rank_base(obj) if mode == "normal"
                and given.get("edge") is None
                else self._reference_base(obj, "pas de solide pour porter ce "
                                               "plan"))
        if mode not in PLANE_MODES:
            raise KernelError("type de plan inconnu : {}".format(mode))
        self._define_plane(obj, base, mode, **given)
        self._recompute()
        return self.get_tree()

    def _clear_plane_mode(self, obj):
        """Le plan redevient décalé d'une face ou d'un plan d'origine."""
        for helper in self._thin_helpers(obj):
            self._require_doc().removeObject(helper.Name)
        App = self._app()
        obj.MapPathParameter = 0.0
        obj.AttachmentOffset = App.Placement()
        self._set_plane_mode(obj, "")
