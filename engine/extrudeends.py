"""Départ et arrivée d'une extrusion qui demandent un objet : partir d'une
face, d'un sommet ou à une distance de l'esquisse, s'arrêter à un sommet ou à un autre
corps.

Un sommet est porté par un plan caché, parallèle à l'esquisse ; un corps,
par un liant caché. Tous deux suivent la pièce. Le départ est natif depuis
FreeCAD 26.3. Les imports FreeCAD restent dans les méthodes ;
``engine.extrude`` traduit les mots du client.
"""

#: Sur l'objet caché : « sommet », « corps », ou ``_DEPARTURE``, le plan du
#: sommet d'où part l'extrusion.
_ARRIVAL_PROP = "FreeSolidArrival"
_DEPARTURE = "départ"

#: Côté de la grille de points qui cherche les faces d'un corps d'arrivée.
_GRID = 6


def ray_meets_box(point, way, low, high, slack=1e-3):
    """La demi-droite partant de ``point`` dans le sens ``way`` passe-t-elle
    dans la boîte ``low``–``high``, élargie de ``slack`` ? Tri rapide avant
    un vrai calcul de distance, bien plus long."""
    near, far = 0.0, float("inf")
    for p, d, a, b in zip(point, way, low, high):
        a, b = a - slack, b + slack
        if abs(d) < 1e-12:
            if not a <= p <= b:
                return False
            continue
        t1, t2 = sorted(((a - p) / d, (b - p) / d))
        near, far = max(near, t1), min(far, t2)
        if near > far:
            return False
    return True


class ExtrudeEndsMixin:
    """Méthodes de add_pad, add_pocket et de leur réédition."""

    #: Ce que ``set_params`` sort des cotes d'une extrusion.
    _EXTRUDE_END_KEYS = ("vertex", "to_body", "start", "start_offset",
                         "start_face", "start_vertex")

    # -- départ -------------------------------------------------------------

    def _start_props(self, obj, base, start, offset, face, vertex=None):
        """Propriétés FreeCAD du départ, ``{}`` si cette version n'en a pas
        et que l'extrusion part de son esquisse. ``base`` : la pièce dont
        ``face`` est une face, ``vertex`` un sommet."""
        from engine.kernel import KernelError, parse_user_number
        from engine.extrude import ExtrudeError, start_settings
        number = (parse_user_number(offset) if isinstance(offset, str)
                  else offset)
        if number is not None and (isinstance(number, bool) or not isinstance(
                number, (int, float))):
            raise KernelError("départ : distance invalide")
        if isinstance(offset, str) and number is None:
            raise KernelError("départ : distance invalide")
        try:
            props = start_settings(start, number, face)
        except (ExtrudeError, TypeError, ValueError) as exc:
            raise KernelError(str(exc))
        if "StartType" not in obj.PropertiesList:
            if props["StartType"] == "Profile plane":
                return {}
            raise KernelError(
                "départ de l'extrusion : FreeCAD {} requis".format("26.3"))
        if start == "sommet":
            helper = self._vertex_plane(
                obj, base, vertex, _DEPARTURE, "Plan de départ",
                "départ : la pièce n'a pas encore de sommet",
                "départ : cliquez le sommet de départ")
            props["StartReference"] = (helper, [""])
            return props
        rank = props.pop("StartReference", None)
        if rank is None:
            props["StartReference"] = None
            return props
        shape = getattr(base, "Shape", None)
        if base is None or shape is None or shape.isNull():
            raise KernelError(
                "départ : la pièce n'a pas encore de face")
        if not 0 <= rank < len(shape.Faces):
            raise KernelError("face inconnue : {}".format(rank))
        # Une face courbe ou penchée ne ferait que déplacer le profil : il
        # ne la suivrait pas.
        surface = shape.Faces[rank].Surface
        sketch = self._profile_sketch(obj)
        if surface.TypeId != "Part::GeomPlane" or (
                sketch is not None and abs(abs(surface.Axis.dot(
                    self._plane_normal(sketch))) - 1) > 1e-6):
            raise KernelError("départ : choisissez une face plane, parallèle "
                              "à l'esquisse")
        props["StartReference"] = (base, ["Face{}".format(rank + 1)])
        return props

    def _start_state(self, obj):
        """``{start, start_offset, start_face, start_vertex}`` d'une
        extrusion."""
        import re
        from engine.extrude import start_state
        offset = getattr(obj, "StartOffset", 0.0)
        start, value = start_state({
            "StartType": getattr(obj, "StartType", None),
            "StartOffset": getattr(offset, "Value", offset)})
        helper = self._departure_of(obj)
        if helper is not None:
            return {"start": "sommet", "start_offset": 0.0,
                    "start_face": None,
                    "start_vertex": self._helper_vertex(helper)}
        face = None
        link = getattr(obj, "StartReference", None) if start == "face" else None
        if link and link[0] is getattr(obj, "BaseFeature", None):
            found = re.search(r"Face(\d+)$", str((link[1] or [""])[0]))
            face = int(found.group(1)) - 1 if found else None
        return {"start": start, "start_offset": value, "start_face": face,
                "start_vertex": None}

    @staticmethod
    def _departure_of(obj):
        """Le plan caché du sommet d'où part ``obj``, ou None."""
        if str(getattr(obj, "StartType", "")) != "Reference":
            return None
        link = getattr(obj, "StartReference", None)
        helper = link[0] if link else None
        return (helper if getattr(helper, _ARRIVAL_PROP, "") == _DEPARTURE
                else None)

    def _helper_vertex(self, helper):
        """Les coordonnées du sommet que porte un plan caché, ou None."""
        try:
            target, name = self._flat_support(helper)[-1]
            point = target.Shape.getElement(name).Point
            return [round(float(c), 9) for c in point]
        except Exception:  # noqa: BLE001 — le sommet a disparu
            return None

    def _start_shift(self, obj, center, normal):
        """Vecteur de l'esquisse à l'endroit d'où part ``obj``, le long de sa
        direction : ``normal``, celle de l'esquisse, ou celle qu'on lui a
        choisie. ``center`` : un point du plan de l'esquisse."""
        way = self._pull_way(obj) or normal
        kind = str(getattr(obj, "StartType", "Profile plane"))
        if kind == "Offset":
            sign = -1.0 if obj.TypeId == "PartDesign::Pocket" else 1.0
            symmetric = str(getattr(obj, "SideType", "")) == "Symmetric"
            if getattr(obj, "Reversed", False) and not symmetric:
                sign = -sign
            return way * (sign * float(obj.StartOffset.Value))
        if kind == "Reference" and getattr(obj, "StartReference", None):
            helper = self._departure_of(obj)
            if helper is not None:
                point = helper.Placement.Base
            else:
                base, subs = obj.StartReference
                point = base.Shape.getElement(subs[0]).CenterOfMass
            return way * ((point - center).dot(normal) / way.dot(normal))
        return normal * 0.0

    # -- arrivée ------------------------------------------------------------

    def _arrival_of(self, obj):
        """L'objet caché qui porte l'arrivée de ``obj``, ou None."""
        kind = str(getattr(obj, "Type", ""))
        link = getattr(obj, {"UpToFace": "UpToFace",
                             "UpToShape": "UpToShape"}.get(kind, ""), None)
        if not link:
            return None
        target = link[0][0] if isinstance(link, list) else link[0]
        return target if getattr(target, _ARRIVAL_PROP, "") else None

    def _arrival_state(self, obj):
        """``{vertex, to_body}`` : le sommet (ses coordonnées) ou le corps
        (``{name, label}``) où s'arrête ``obj``, None sinon."""
        state = {"vertex": None, "to_body": None}
        helper = self._arrival_of(obj)
        if helper is None:
            return state
        if getattr(helper, _ARRIVAL_PROP) == "corps":
            other = self._arrival_body(helper)
            if other is not None:
                state["to_body"] = {"name": other.Name,
                                    "label": self._body_title(other)}
            return state
        state["vertex"] = self._helper_vertex(helper)
        return state

    @staticmethod
    def _arrival_body(helper):
        support = getattr(helper, "Support", None) or []
        return support[0][0] if support else None

    def _arrival_helper(self, obj, base, vertex=None, to_body=None):
        """Le nouvel objet caché d'une arrivée et les propriétés qui y
        mènent : ``(objet, {propriété: valeur})``. ``base`` : la pièce dont
        ``vertex`` est un sommet. Celui d'avant reste, pour un refus ;
        ``_drop_unused_arrivals`` l'ôte."""
        from engine.kernel import KernelError
        body = obj.getParentGeoFeatureGroup()
        if to_body is None:
            helper = self._vertex_plane(
                obj, base, vertex, "sommet", "Plan d'arrivée",
                "jusqu'au sommet : la pièce n'a pas encore de sommet",
                "jusqu'au sommet : cliquez le sommet d'arrivée")
            return helper, {"UpToFace": (helper, [""])}
        other = self._listed_body(to_body)
        if other is body:
            raise KernelError("jusqu'au corps : choisissez un autre corps")
        if body in (other.OutListRecursive or ()):
            raise KernelError(
                "« {} » suit « {} » : il ne peut pas l'arrêter".format(
                    self._body_title(other), self._body_title(body)))
        helper = self._new_arrival(body, "PartDesign::SubShapeBinder",
                                   "corps", "Corps d'arrivée", obj)
        helper.Support = [(other, ("",))]
        helper.recompute()
        return helper, {"UpToShape": [(helper, "")]}

    def _vertex_plane(self, obj, base, vertex, kind, label, no_part,
                      no_pick):
        """Le plan caché, parallèle à l'esquisse de ``obj``, qui passe par
        le sommet de ``base`` le plus proche de ``vertex``. ``no_part`` et
        ``no_pick`` : les refus sans pièce, sans sommet cliqué."""
        from engine.kernel import KernelError
        shape = getattr(base, "Shape", None)
        if base is None or shape is None or shape.isNull():
            raise KernelError(no_part)
        if not isinstance(vertex, (list, tuple)) or len(vertex) != 3:
            raise KernelError(no_pick)
        sketch = self._profile_sketch(obj)
        if sketch is None:
            raise KernelError("cette fonction n'a pas d'esquisse pour profil")
        rank = self._nearest_vertex(shape, vertex)
        helper = self._new_arrival(obj.getParentGeoFeatureGroup(),
                                   "PartDesign::Plane", kind, label, obj)
        helper.AttachmentSupport = [
            (sketch, ""), (base, "Vertex{}".format(rank + 1))]
        helper.MapMode = "ParallelPlane"
        helper.recompute()
        return helper

    def _new_arrival(self, body, type_id, kind, label, owner):
        tip = body.Tip
        helper = self._new_thin_helper(body, type_id, "Arrival", label)
        helper.addProperty("App::PropertyString", _ARRIVAL_PROP, "FreeSolid",
                           "Arrivée d'une extrusion")
        setattr(helper, _ARRIVAL_PROP, kind)
        helper.Visibility = False
        self._own_thin_helpers(owner, [helper])
        if body.Tip is not tip:
            body.Tip = tip
        return helper

    def _drop_unused_arrivals(self, obj):
        """Les objets de départ et d'arrivée que ``obj`` ne prend plus
        partent."""
        if not hasattr(obj, "getParentGeoFeatureGroup"):
            return False
        used = (self._arrival_of(obj), self._departure_of(obj))
        stale = [h for h in self._thin_helpers(obj)
                 if getattr(h, _ARRIVAL_PROP, "") and h not in used]
        for helper in stale:
            for prop, empty in (("UpToFace", None), ("UpToShape", [])):
                link = getattr(obj, prop, None)
                if link and helper in [
                        item[0] if isinstance(item, tuple) else item
                        for item in link]:
                    setattr(obj, prop, empty)
            self._require_doc().removeObject(helper.Name)
        return bool(stale)

    # -- jusqu'au corps : les faces qui arrêtent le profil ------------------

    def _extrude_way(self, obj):
        """``(points du profil au départ, sens)`` d'une extrusion."""
        App = self._app()
        sketch = self._profile_sketch(obj)
        normal = sketch.Placement.Rotation.multVec(App.Vector(0, 0, 1))
        link = obj.Profile
        profile = link[0] if isinstance(link, tuple) else link
        points = self._profile_points(profile.Shape)
        shift = self._start_shift(obj, sketch.Placement.Base, normal)
        away = -1 if obj.TypeId == "PartDesign::Pocket" else 1
        if getattr(obj, "Reversed", False):
            away = -away
        return [p + shift for p in points], (
            self._pull_way(obj) or normal) * away

    @staticmethod
    def _profile_points(shape):
        """Une grille de points dans le profil ``shape``, ou sur ses arêtes
        s'il est ouvert."""
        import Part
        points = []
        try:
            face = (shape if shape.Faces else Part.makeFace(
                shape, "Part::FaceMakerBullseye"))
            for item in face.Faces:
                u0, u1, v0, v1 = item.ParameterRange
                for i in range(_GRID):
                    for j in range(_GRID):
                        u = u0 + (u1 - u0) * (i + 0.5) / _GRID
                        v = v0 + (v1 - v0) * (j + 0.5) / _GRID
                        if item.isPartOfDomain(u, v):
                            points.append(item.valueAt(u, v))
        except Exception:  # noqa: BLE001 — profil ouvert
            pass
        if not points:
            for edge in shape.Edges:
                points += edge.discretize(7)[1:-1]
        return points

    @staticmethod
    def _faces_ahead(shape, points, way):
        """Faces de ``shape`` que le profil rencontre en premier dans le
        sens ``way``, puis celles qu'il rencontre toutes : deux listes
        triées de numéros (base 0)."""
        import Part
        reach = 2 * shape.BoundBox.DiagonalLength + max(
            (p - shape.BoundBox.Center).Length for p in points)
        first, every = [], set()
        faces = []
        for rank, face in enumerate(shape.Faces):
            box = face.BoundBox
            faces.append((rank, face, (box.XMin, box.YMin, box.ZMin),
                          (box.XMax, box.YMax, box.ZMax)))
        for point in points:
            ray = Part.makeLine(point, point + way * reach)
            stops = []
            for rank, face, low, high in faces:
                if not ray_meets_box(point, way, low, high):
                    continue
                gap, pairs, _ = face.distToShape(ray)
                if gap < 1e-6:
                    every.add(rank)
                    stops.append((min((a - point).dot(way)
                                      for a, _ in pairs), rank))
            if stops:
                near = min(stops)[0]
                first.append({r for d, r in stops if d < near + 1e-6})
        if not first:
            return [], []
        # Un point sur une arête commune touche deux faces : celle que
        # tous les points rencontrent suffit.
        shared = set.intersection(*first)
        if shared:
            return [min(shared)], sorted(every)
        return sorted(set.union(*first)), sorted(every)

    def _aim_at_body(self, obj):
        """Pose les faces du corps d'arrivée qui arrêtent le profil.
        FreeCAD ne sait pas s'arrêter sur un solide entier. Vrai si elles
        ont changé."""
        from engine.kernel import KernelError
        helper = self._arrival_of(obj)
        shape = helper.Shape
        if shape.isNull() or not shape.Faces:
            raise KernelError("jusqu'au corps : ce corps n'a pas de volume")
        points, way = self._extrude_way(obj)
        first, every = self._faces_ahead(shape, points, way)
        if not first:
            raise KernelError("jusqu'au corps : le corps choisi n'est pas "
                              "devant le profil — inversez la direction ou "
                              "choisissez un autre corps")
        # Une face suffit : elle arrête tout le profil. Plusieurs : FreeCAD
        # veut aussi celles de derrière, dont il ôte la plus éloignée.
        ranks = first if len(first) == 1 else every
        names = tuple("Face{}".format(r + 1) for r in ranks)
        now = obj.UpToShape
        if now and now[0][0] is helper and tuple(now[0][1]) == names:
            return False
        obj.UpToShape = [(helper, names)]
        return True

    def _check_body_arrival(self, obj):
        """Après reconstruction : l'extrusion s'arrête bien au corps.
        FreeCAD la prolonge parfois à travers lui, sans rien dire."""
        from engine.kernel import KernelError
        helper = self._arrival_of(obj)
        if helper is None or getattr(helper, _ARRIVAL_PROP) != "corps":
            return
        made = getattr(obj, "AddSubShape", None)
        good = made is not None and not made.isNull() and made.Volume > 1e-9
        if good:
            crossed = made.common(helper.Shape).Volume
            good = crossed < 1e-6 * max(1.0, made.Volume)
        if not good:
            raise KernelError(self._BODY_ARRIVAL_FAILED)

    _BODY_ARRIVAL_FAILED = (
        "jusqu'au corps : ce corps n'arrête pas tout le profil — utilisez "
        "« jusqu'à la face »")

    def _refresh_body_arrivals(self):
        """Après une reconstruction : les extrusions qui s'arrêtent à un
        corps visent ses faces d'aujourd'hui. Vrai si l'une a changé."""
        doc = getattr(self, "_doc", None)
        changed = False
        for obj in list(doc.Objects) if doc is not None else ():
            if (obj.TypeId not in self._EXTRUDE_KINDS
                    or str(obj.Type) != "UpToShape"
                    or self._arrival_of(obj) is None):
                continue
            try:
                changed = self._aim_at_body(obj) or changed
            except Exception:  # noqa: BLE001 — le corps n'est plus devant :
                pass           # la fonction le dit à la reconstruction
        return changed
