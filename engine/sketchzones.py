"""Zones d'une esquisse : les régions entre des traits qui se croisent.

FreeCAD n'extrude que des contours fermés qui ne se coupent pas. Une zone
choisie devient donc un profil caché, une face calculée par nous et refaite
quand l'esquisse change ; dans FreeCAD seul, elle reste telle quelle.

Une zone se retrouve par les traits qui la bordent et le côté où elle est
de chacun : ni une cote changée, ni un trait ajouté ailleurs ne la perdent.
Les imports FreeCAD restent dans les méthodes.
"""

import json


def _opposed(sides, wanted):
    """``sides`` passe de l'autre côté d'un trait de ``wanted``."""
    return any((key, -side) in sides and (key, -side) not in wanted
               for key, side in wanted)


def match_zone(wanted, cells):
    """Le rang, dans ``cells``, de la zone décrite par ``wanted``, ou None
    si l'esquisse ne la contient plus.

    Une description : ``outer`` et ``holes``, listes de ``[trait, côté]`` ;
    ``ranks``, ``[trait, rang du morceau]`` du bord extérieur ; ``at``, un
    point dedans, en parts de l'encombrement des traits."""
    def pairs(cell, *names):
        return {(key, side) for name in names for key, side in cell[name]}

    def best(found):
        if len(found) < 2:
            return found[0] if found else None
        # Les mêmes traits, du même côté : deux pointes d'une ellipse qui
        # dépasse d'un cercle. L'ordre des morceaux, puis la place.
        ranked = [i for i in found if cells[i]["ranks"] == wanted["ranks"]]
        return min(ranked or found, key=lambda i: sum(
            (a - b) ** 2 for a, b in zip(cells[i]["at"], wanted["at"])))

    every = pairs(wanted, "outer", "holes")
    outer = pairs(wanted, "outer")
    found = best([i for i, c in enumerate(cells)
                  if pairs(c, "outer", "holes") == every])
    if found is None:
        # Un trou percé ou ôté dans la zone.
        found = best([i for i, c in enumerate(cells)
                      if pairs(c, "outer") == outer])
    if found is not None:
        return found
    # Un trait de plus à son bord (un congé d'esquisse, un cercle qui la
    # mord) : la seule zone qui garde tous les siens. Coupée en deux par un
    # trait neuf, ou fondue dans sa voisine, elle ne se devine pas.
    near = [i for i, c in enumerate(cells)
            if pairs(c, "outer") & outer
            and not _opposed(pairs(c, "outer", "holes"), every)]
    if len(near) == 1 and outer <= pairs(cells[near[0]], "outer"):
        return near[0]
    return None


class SketchZonesMixin:
    """Calcul des zones, profil caché qui les porte, réédition."""

    #: Sur le profil caché : l'esquisse, les zones (JSON), leur empreinte.
    _ZONES_OF = "FreeSolidZonesOf"
    _ZONES_SPEC = "FreeSolidZones"
    _ZONES_KEY = "FreeSolidZonesKey"

    ZONE_LOST = "la zone choisie n'existe plus dans l'esquisse"

    # -- calcul -------------------------------------------------------------

    def _zone_sources(self, sk):
        """``[(trait, arête)]`` de l'esquisse, dans son plan. Le nom du
        trait (« g5 ») ne change pas quand d'autres s'ajoutent ou partent."""
        if sk.Shape.isNull():
            sk.recompute()   # une esquisse tout juste tracée
        shape = sk.Shape.copy()
        names = dict(sk.Shape.ElementReverseMap or {})
        shape.Placement = sk.Placement.inverse().multiply(shape.Placement)
        return [(str(names.get("Edge%d" % (i + 1), "Edge%d" % (i + 1)))
                 .split(";")[0], edge)
                for i, edge in enumerate(shape.Edges)]

    def _sketch_cells(self, sk):
        """Les zones de l'esquisse ``sk`` (``match_zone`` dit ce qui les
        décrit), avec leur ``face`` dans le plan de l'esquisse."""
        from engine.loftguides import shapes_key
        sources = self._zone_sources(sk)
        key = "{} {}".format([name for name, _ in sources],
                             shapes_key([edge for _, edge in sources]))
        cache = self.__dict__.setdefault("_zone_cells", {})
        if cache.get(sk.Name, (None,))[0] != key:
            cache[sk.Name] = (key, self._split_cells(sources))
        return cache[sk.Name]

    def _split_cells(self, sources):
        import Part
        App = self._app()
        if not sources:
            return []
        box = App.BoundBox()
        for _, edge in sources:
            box.add(edge.BoundBox)
        margin = max(box.DiagonalLength, 1.0)
        ground = Part.makePlane(
            box.XLength + 2 * margin, box.YLength + 2 * margin,
            App.Vector(box.XMin - margin, box.YMin - margin, 0))
        result, pieces = ground.generalFuse([edge for _, edge in sources])
        # Chaque morceau : les traits d'où il vient, son rang le long d'eux.
        origin = {}
        for (name, source), parts in zip(sources, pieces[1:]):
            curve = source.Curve
            placed = []
            for part in parts:
                first, last = part.ParameterRange
                middle = part.valueAt((first + last) / 2)
                at = curve.parameter(middle)
                along = curve.tangent(at)[0].dot(
                    part.Curve.tangent(part.Curve.parameter(middle))[0])
                placed.append((at, part, 1 if along >= 0 else -1))
            placed.sort(key=lambda item: item[0])
            for rank, (_, part, along) in enumerate(placed):
                origin.setdefault(part.hashCode(), []).append(
                    (part, name, rank, along))

        def trace(edge):
            """``(trait, côté, rang)`` de l'arête d'un contour : 1, la zone
            est à gauche du trait."""
            way = 1 if edge.Orientation == "Forward" else -1
            return [(name, way * along, rank)
                    for part, name, rank, along
                    in origin.get(edge.hashCode(), [])
                    if part.isSame(edge)]

        cells = []
        for face in result.Faces:
            if face.normalAt(0, 0).z < 0:
                face = face.reversed()
            # Un trait qui finit dans la zone y fait un fil ouvert.
            wires = [wire for wire in face.Wires if wire.isClosed() and all(
                edge.Orientation in ("Forward", "Reversed")
                for edge in wire.Edges)]
            border = face.OuterWire
            outer = [hit for edge in border.Edges for hit in trace(edge)]
            if not outer:
                continue   # le dehors
            holes = [wire for wire in wires if not wire.isSame(border)]
            inner = [hit for wire in holes for edge in wire.Edges
                     for hit in trace(edge)]
            clean = Part.Face([border] + holes)
            if clean.normalAt(0, 0).z < 0:
                clean.reverse()
            middle = self._point_inside(clean)
            cells.append({
                "face": clean,
                "outer": sorted({(name, side) for name, side, _ in outer}),
                "holes": sorted({(name, side) for name, side, _ in inner}),
                "ranks": sorted([name, rank] for name, _, rank in outer),
                "at": [(middle.x - box.XMin) / margin,
                       (middle.y - box.YMin) / margin]})
        for cell in cells:
            for name in ("outer", "holes"):
                cell[name] = [list(pair) for pair in cell[name]]
        return cells

    @staticmethod
    def _point_inside(face):
        """Un point de la face, son centre quand il est dedans."""
        center = face.CenterOfMass
        if face.isInside(center, 1e-7, False):
            return center
        points, triangles = face.tessellate(
            max(face.BoundBox.DiagonalLength / 50, 1e-3))

        def area(t):
            a, b, c = (points[i] for i in t)
            return (b - a).cross(c - a).Length
        a, b, c = (points[i] for i in max(triangles, key=area))
        return (a + b + c) * (1 / 3)

    def sketch_zones(self, sketch):
        """Les zones de l'esquisse (lecture) : leur taille et de quoi les
        montrer et les cliquer, des triangles et des contours dans la vue.
        ``open`` : l'esquisse entière n'est pas un profil fermé, il faut
        choisir une zone."""
        sk = self._get_sketch(sketch)
        _, cells = self._sketch_cells(sk)
        place = sk.getGlobalPlacement()
        zones = []
        for index, cell in enumerate(cells):
            face = cell["face"].copy()
            box = face.BoundBox
            face.Placement = place.multiply(face.Placement)
            step = max(box.DiagonalLength / 200, 1e-3)
            points, triangles = face.tessellate(step)
            zones.append({
                "index": index, "area": round(cell["face"].Area, 3),
                "size": [round(box.XLength, 3), round(box.YLength, 3)],
                "points": [[p.x, p.y, p.z] for p in points],
                "triangles": [list(t) for t in triangles],
                "outline": [[[p.x, p.y, p.z] for p in
                             wire.discretize(Deflection=step)]
                            for wire in face.Wires]})
        wires = sk.Shape.Wires
        return {"zones": zones,
                "open": not wires or not all(w.isClosed() for w in wires)}

    # -- profil caché -------------------------------------------------------

    def _zone_frame(self, feature):
        """Le profil caché des zones choisies de ``feature``, ou None."""
        frame = self._inside_profile(feature)
        link = (getattr(frame, self._INSIDE) if frame is not None
                else getattr(feature, "Profile", None))
        found = self._as_object(link)
        return found if self._ZONES_OF in getattr(
            found, "PropertiesList", ()) else None

    def _zones_spec(self, sk, zones):
        """Les zones choisies (numéros de ``sketch_zones``), décrites."""
        from engine.kernel import KernelError
        _, cells = self._sketch_cells(sk)
        if not isinstance(zones, (list, tuple)) or any(
                type(i) is not int for i in zones):
            raise KernelError("zones : une liste de numéros attendue")
        chosen = sorted(set(zones))
        if any(not 0 <= i < len(cells) for i in chosen):
            raise KernelError("zone inconnue dans l'esquisse")
        return [{key: cells[i][key]
                 for key in ("outer", "holes", "ranks", "at")}
                for i in chosen]

    def _new_zone_frame(self, body, sk, spec):
        """Un profil caché de ``body`` pour les zones ``spec`` de ``sk``,
        qui peut être dans un autre corps."""
        tip = body.Tip
        frame = self._new_thin_helper(body, "PartDesign::SubShapeBinder",
                                      "ZoneProfile", "Zones d'esquisse")
        try:
            frame.addProperty("App::PropertyLinkGlobal", self._ZONES_OF,
                              "FreeSolid", "Esquisse des zones")
            frame.addProperty("App::PropertyString", self._ZONES_SPEC,
                              "FreeSolid", "Zones choisies")
            frame.addProperty("App::PropertyString", self._ZONES_KEY,
                              "FreeSolid", "Empreinte des zones")
            frame.Visibility = False
            if body.Tip is not tip:
                body.Tip = tip
            setattr(frame, self._ZONES_OF, sk)
            setattr(frame, self._ZONES_SPEC, json.dumps(spec))
            self._shape_zones(frame)
        except Exception:
            self._remove_all([frame])
            raise
        return frame

    def _zone_ranks(self, frame):
        """Les numéros actuels des zones choisies ; une perdue est refusée."""
        from engine.kernel import KernelError
        _, cells = self._sketch_cells(getattr(frame, self._ZONES_OF))
        ranks = [match_zone(wanted, cells) for wanted in
                 json.loads(getattr(frame, self._ZONES_SPEC))]
        if None in ranks:
            raise KernelError(self.ZONE_LOST)
        return sorted(set(ranks))

    def _shape_zones(self, frame):
        """Refait le profil si l'esquisse a changé ; vrai s'il a bougé."""
        import Part
        from engine.kernel import KernelError
        sk = getattr(frame, self._ZONES_OF)
        if sk is None:
            raise KernelError("l'esquisse des zones n'existe plus")
        key, cells = self._sketch_cells(sk)
        body = frame.getParentGeoFeatureGroup()
        place = body.getGlobalPlacement().inverse().multiply(
            sk.getGlobalPlacement())
        spec = getattr(frame, self._ZONES_SPEC)
        key = "{} {} {}".format(
            hash_text(key + spec),
            [round(x, 7) + 0.0 for x in place.Base],
            [round(x, 9) + 0.0 for x in place.Rotation.toMatrix().A])
        if getattr(frame, self._ZONES_KEY) == key:
            return False
        ranks = self._zone_ranks(frame)
        faces = [cells[i]["face"] for i in ranks]
        if len(faces) > 1:
            # Deux zones voisines ne font qu'un profil.
            faces = faces[0].multiFuse(faces[1:]).removeSplitter().Faces
        placed = []
        for face in faces:
            face = face.copy()
            if face.normalAt(0, 0).z < 0:
                face.reverse()
            face.Placement = place.multiply(face.Placement)
            placed.append(face)
        frame.Shape = placed[0] if len(placed) == 1 \
            else Part.makeCompound(placed)
        setattr(frame, self._ZONES_KEY, key)
        return True

    def _refresh_zones(self):
        """Après une reconstruction : les profils par zones suivent leur
        esquisse. Vrai si l'un a changé."""
        changed = False
        for obj in list(self._require_doc().Objects):
            if (obj.TypeId not in self._ZONE_TYPES
                    or getattr(obj, "Suppressed", False)):
                continue
            frame = self._zone_frame(obj)
            if frame is None:
                continue
            try:
                changed = self._shape_zones(frame) or changed
                self._frozen_failures.pop(obj.Name, None)
            except Exception as exc:  # noqa: BLE001
                self._frozen_fail(obj, exc)
        return changed

    def _refreshed_profile(self, obj):
        """Vrai si ``_refresh_zones`` ou ``_refresh_extrude_axes`` juge
        ``obj`` : son erreur n'est pas à effacer par une autre passe."""
        return obj.TypeId in self._ZONE_TYPES and (
            self._zone_frame(obj) is not None
            or self._pull_line(obj) is not None
            or self._inside_profile(obj) is not None)

    _ZONE_TYPES = ("PartDesign::Pad", "PartDesign::Pocket",
                   "PartDesign::Revolution", "PartDesign::Groove")

    # -- réédition ----------------------------------------------------------

    def _zones_used(self, feature):
        """Les numéros des zones de ``feature`` (ligne d'arbre) : None sans
        choix de zones, [] si l'une est perdue."""
        frame = self._zone_frame(feature)
        if frame is None:
            return None
        try:
            return self._zone_ranks(frame)
        except Exception:  # noqa: BLE001 — la ligne le dit déjà en erreur
            return []

    def _zones_lost(self, obj):
        """Vrai si une zone de ``obj`` a disparu de l'esquisse."""
        return obj.TypeId in self._ZONE_TYPES and self._zones_used(obj) == []

    def _drop_zones(self, feature):
        """Rend à ``feature`` toute son esquisse."""
        frame = self._zone_frame(feature)
        if frame is None:
            return
        sk = getattr(frame, self._ZONES_OF)
        body = feature.getParentGeoFeatureGroup()
        copy = self._profile_copy(body, sk)
        if copy is not None:
            self._own_thin_helpers(feature, [copy])
        self._set_profile_link(feature, copy if copy is not None else sk)
        self._require_doc().removeObject(frame.Name)

    def _put_zones(self, feature, sk, spec):
        """Fait des zones ``spec`` de ``sk`` le profil de ``feature``."""
        frame = self._zone_frame(feature)
        if frame is not None:
            setattr(frame, self._ZONES_SPEC, json.dumps(spec))
            self._shape_zones(frame)
            return
        body = feature.getParentGeoFeatureGroup()
        revolved = feature.TypeId in ("PartDesign::Revolution",
                                      "PartDesign::Groove")
        token = self._revolution_axis_token(feature) if revolved else None
        copy = self._profile_copy_of(feature)
        tip = body.Tip
        frame = self._new_zone_frame(body, sk, spec)
        self._own_thin_helpers(feature, [frame])
        self._set_profile_link(feature, frame)
        if copy is not None:
            self._require_doc().removeObject(copy.Name)
        if revolved:
            feature.ReferenceAxis = self._revolution_reference(
                sk, token, body, feature, thin=True)
        elif self._sketch_normal_axis(self._thin_helpers(feature)) is None:
            axis = self._new_normal_axis(body, sk)
            self._own_thin_helpers(feature, [axis])
            if self._pull_line(feature) is None:
                feature.ReferenceAxis = (axis, [""])
        if body.Tip is not tip:
            body.Tip = tip

    def set_profile_zones(self, feature, zones):
        """Réédition : les zones de l'esquisse qu'extrude la fonction ;
        liste vide : toute l'esquisse."""
        from engine.kernel import KernelError
        obj = self._require_doc().getObject(str(feature))
        if obj is None:
            raise KernelError("fonction inconnue : {}".format(feature))
        sk = self._profile_sketch(obj)
        if obj.TypeId not in self._ZONE_TYPES or sk is None:
            raise KernelError("cette fonction n'a pas d'esquisse pour profil")
        if self._thin_spec(obj) is not None:
            raise KernelError(self.ZONES_NO_THIN)
        if zones:
            self._put_zones(obj, sk, self._zones_spec(sk, zones))
        else:
            self._drop_zones(obj)
        self._recompute()
        if "Invalid" in (obj.State or ()):
            raise KernelError("ces zones ne donnent pas de profil valide "
                              "pour cette fonction")
        self._check_inside_left(obj)
        return self.get_tree()

    ZONES_NO_THIN = "zones d'esquisse : sans paroi mince"


def hash_text(text):
    import hashlib
    return hashlib.sha1(text.encode()).hexdigest()
