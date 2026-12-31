"""Axes de référence : leurs définitions à deux appuis, et leur emploi
comme direction ou comme axe d'une autre fonction.

Un axe passe par deux points, par l'intersection de deux plans, par l'axe
d'une face cylindrique ou conique, ou par un point, perpendiculaire à un
plan. FreeCAD l'accroche et il suit la pièce ; seul l'axe d'une face n'a
pas de mode d'accroche : le moteur le pose (``FreeSolidAxisWall``) et le
recale à chaque reconstruction.

Un point est un sommet cliqué (``[x, y, z]``) ou un point de référence
(``{"datum": nom}``) ; un plan, une face plane (son numéro), un plan
d'origine (``"XY"``) ou un plan de référence (``{"datum": nom}``).

Dans une répétition ou une révolution, l'axe de référence ``Axe1`` se dit
``datum:Axe1``, là où se dit un axe d'origine. Les imports FreeCAD restent
dans les méthodes.
"""

AXIS_PREFIX = "datum:"

#: Définitions propres à un axe : la clé de sa création et de sa réédition.
AXIS_DEFINITIONS = ("points", "planes", "cylinder", "normal")

AXIS_WALL = "FreeSolidAxisWall"
#: Sur une ligne cachée : l'arête d'un autre corps qu'elle suit.
OTHER_EDGE = "AxisOtherEdge"
_ROUND = ("Part::GeomCylinder", "Part::GeomCone", "Part::GeomToroid")


def datum_axis_name(axis):
    """Le nom de l'axe de référence que dit ``axis``, None sinon."""
    text = str(axis or "").strip()
    return text[len(AXIS_PREFIX):] if text.startswith(AXIS_PREFIX) else None


def axis_word(axis):
    """``axis`` tel qu'on le garde : « x » devient « X », le nom d'un axe
    de référence reste tel quel."""
    name = datum_axis_name(axis)
    return AXIS_PREFIX + name if name is not None else str(axis).upper()


def picked_datum(item):
    """Le nom d'un élément de référence choisi, None pour autre chose."""
    if isinstance(item, dict) and item.get("datum"):
        return str(item["datum"])
    return None


class RefAxisMixin:
    """Méthodes de add_datum_axis, de sa réédition, et des fonctions qui
    prennent un axe de référence."""

    # -- définitions --------------------------------------------------------

    def _axis_definition(self, key, value, body, solid, owner=None):
        """``(appuis, mode, face)`` d'un axe défini par ``key``. ``solid``
        rend la pièce dont viennent faces et sommets ; ``owner`` : l'axe
        réédité."""
        from engine.kernel import KernelError
        if key == "cylinder":
            tip = solid()
            wall = self._plane_element(tip, "face", value)
            if wall.Surface.TypeId not in _ROUND:
                raise KernelError("axe de référence : cliquez une face "
                                  "cylindrique ou conique")
            return None, "Deactivated", (tip, "Face{}".format(value + 1))
        if not isinstance(value, (list, tuple)) or len(value) != 2:
            raise KernelError("axe de référence : choisissez deux éléments")
        if key == "points":
            (a, start), (b, end) = [
                self._point_pick(item, body, solid, owner) for item in value]
            if (end - start).Length < 1e-7:
                raise KernelError("axe de référence : les deux points sont "
                                  "au même endroit")
            return [a, b], "TwoPointLine", None
        if key == "planes":
            (a, first), (b, second) = [
                self._plane_pick(item, body, solid, owner) for item in value]
            if first.cross(second).Length < 1e-7:
                raise KernelError("axe de référence : les deux plans sont "
                                  "parallèles")
            return [a, b], "IntersectionLine", None
        plane, _ = self._plane_pick(value[0], body, solid, owner)
        point, _ = self._point_pick(value[1], body, solid, owner)
        return [plane, point], "FaceNormal", None

    def _datum_pick(self, name, type_id, body, owner):
        """L'élément de référence ``name`` de ``body``, avant ``owner``."""
        from engine.kernel import KernelError
        obj = self._require_doc().getObject(name)
        if (obj is None or obj.TypeId != type_id
                or self._is_internal_tool(obj) or self._is_thin_helper(obj)):
            raise KernelError("élément de référence inconnu : {}".format(name))
        if obj.getParentGeoFeatureGroup() is not body:
            raise KernelError("{} est dans un autre corps".format(obj.Label))
        self._check_datum_rank(obj, owner)
        return obj

    def _check_datum_rank(self, obj, owner):
        """Un élément de référence dont une fonction peut partir : avant
        elle, ou, à la création, ni reculé ni désactivé."""
        from engine.kernel import KernelError
        if owner is not None:
            self._refuse_later_source(owner, obj)
        elif self._is_rolled_back(obj) or self._is_disabled(obj):
            raise KernelError("{} est reculé ou désactivé".format(obj.Label))

    def _point_pick(self, item, body, solid, owner):
        """``(appui, position)`` d'un sommet ou d'un point de référence."""
        from engine.kernel import KernelError
        name = picked_datum(item)
        if name is not None:
            obj = self._datum_pick(name, "PartDesign::Point", body, owner)
            return (obj, ""), obj.Placement.Base
        if not isinstance(item, (list, tuple)) or len(item) != 3:
            raise KernelError("cliquez un sommet ou un point de référence")
        tip = solid()
        rank = self._nearest_vertex(tip.Shape, item)
        return ((tip, "Vertex{}".format(rank + 1)),
                tip.Shape.Vertexes[rank].Point)

    def _plane_pick(self, item, body, solid, owner):
        """``(appui, normale)`` d'une face plane, d'un plan d'origine ou
        d'un plan de référence."""
        from engine.kernel import KernelError
        name = picked_datum(item)
        if name is not None:
            obj = self._datum_pick(name, "PartDesign::Plane", body, owner)
            return (obj, ""), self._plane_normal(obj)
        if isinstance(item, str):
            role = self._PLANE_ROLES.get(item.upper())
            if role is None:
                raise KernelError("plan inconnu « {} » — attendu XY, XZ ou "
                                  "YZ".format(item))
            obj = self._origin_feature(role, body)
            return (obj, ""), self._plane_normal(obj)
        tip = solid()
        face = self._plane_element(tip, "face", item)
        if face.Surface.TypeId != "Part::GeomPlane":
            raise KernelError("cliquez une face plane ou un plan")
        return (tip, "Face{}".format(item + 1)), face.Surface.Axis

    # -- l'axe d'une face ronde ---------------------------------------------

    def _set_axis_wall(self, axis, wall):
        """Pose ``axis`` sur la face ronde ``wall`` ; None la lui ôte."""
        if AXIS_WALL not in axis.PropertiesList:
            if wall is None:
                return
            axis.addProperty("App::PropertyLinkSub", AXIS_WALL, "FreeSolid",
                             "Face ronde dont c'est l'axe")
        setattr(axis, AXIS_WALL, None if wall is None else (wall[0], [wall[1]]))
        if wall is not None:
            self._place_wall_axis(axis)

    def _place_wall_axis(self, axis):
        """Cale l'axe sur sa face ; vrai s'il a bougé."""
        from engine.kernel import KernelError
        App = self._app()
        link = getattr(axis, AXIS_WALL)
        wall = None
        if link and link[0] is not None and link[1]:
            wall = link[0].Shape.getElement(link[1][0])
        if wall is None or wall.Surface.TypeId not in _ROUND:
            raise KernelError("la face ronde n'est plus là")
        way = App.Vector(wall.Surface.Axis)
        center = App.Vector(wall.Surface.Center)
        center = center + way * (wall.CenterOfMass - center).dot(way)
        here = axis.Placement
        if ((here.Base - center).Length < 1e-9 and here.Rotation.multVec(
                App.Vector(0, 0, 1)).getAngle(way) < 1e-9):
            return False
        axis.Placement = App.Placement(
            center, App.Rotation(App.Vector(0, 0, 1), way))
        return True

    def _axis_spec(self, obj):
        """Ce qui définit un axe à deux appuis ou d'une face ronde, dans
        les mots de sa création, sur la pièce à son rang (None pour ce qui
        n'y est plus). None pour un axe d'un autre genre."""
        base = self._reference_rank_base(obj)

        def rank(target, name):
            return self._element_on(base, target, "Faces", int(name[4:]) - 1)

        link = getattr(obj, AXIS_WALL, None)
        if link and link[0] is not None:
            return {"cylinder": rank(link[0], str(link[1][0]))}
        support = self._flat_support(obj)
        mode = str(obj.MapMode)
        if len(support) != 2:
            return None
        planes = {role: name for name, role in self._PLANE_ROLES.items()}

        def pick(item):
            target, name = item
            if name.startswith("Face"):
                return rank(target, name)
            if name.startswith("Vertex"):
                return [round(float(c), 9)
                        for c in target.Shape.getElement(name).Point]
            role = str(getattr(target, "Role", ""))
            return planes.get(role) or {"datum": target.Name,
                                        "label": target.Label}

        if mode == "TwoPointLine":
            return {"points": [pick(item) for item in support]}
        if mode == "IntersectionLine":
            return {"planes": [pick(item) for item in support]}
        if mode == "FaceNormal":
            # FreeCAD ne garde pas toujours l'ordre donné.
            support.sort(key=lambda item: item[1].startswith("Vertex")
                         or item[0].TypeId == "PartDesign::Point")
            return {"normal": [pick(item) for item in support]}
        return None

    # -- emploi : la direction ou l'axe d'une fonction ----------------------

    def _datum_axis(self, axis, owner=None):
        """L'axe de référence que dit ``axis`` (``datum:Axe1``)."""
        from engine.kernel import KernelError
        name = datum_axis_name(axis)
        obj = self._require_doc().getObject(name)
        if (obj is None or obj.TypeId != "PartDesign::Line"
                or not self._is_reference(obj)
                or getattr(obj, "FreeSolidAxisTool", False)
                or self._is_thin_helper(obj)):
            raise KernelError("axe de référence inconnu : {}".format(name))
        self._check_datum_rank(obj, owner)
        return obj

    def _datum_axis_in(self, axis, body, owner=None):
        """L'objet de ``body`` qui porte l'axe ``axis`` : lui-même, ou, d'un
        autre corps, une ligne cachée calée dessus."""
        source = self._datum_axis(axis, owner)
        if source.getParentGeoFeatureGroup() is body:
            return source
        for obj in body.Group:
            if getattr(obj, "AxisDatum", None) is source:
                return obj
        tip = body.Tip
        line = body.newObject("PartDesign::Line", "AxisLine")
        line.addProperty("App::PropertyBool", "FreeSolidAxisTool",
                         "FreeSolid", "Axe interne d'une fonction")
        line.addProperty("App::PropertyLinkGlobal", "AxisDatum",
                         "FreeSolid", "Axe de référence d'un autre corps")
        line.FreeSolidAxisTool = True
        line.AxisDatum = source
        line.MapMode = "Deactivated"
        line.Visibility = False
        self._place_datum_line(line)
        if body.Tip is not tip:
            body.Tip = tip
        return line

    def _place_datum_line(self, line):
        """Cale la ligne cachée sur son axe ; vrai si elle a bougé."""
        body = line.getParentGeoFeatureGroup()
        placement = body.getGlobalPlacement().inverse().multiply(
            line.AxisDatum.getGlobalPlacement())
        if line.Placement.isSame(placement, 1e-9):
            return False
        line.Placement = placement
        return True

    # -- l'arête d'un autre corps --------------------------------------------

    def _other_edge_line(self, edge, other, body, circular, owner=None):
        """Une ligne cachée de ``body`` calée sur l'arête ``edge`` du corps
        ``other``, qu'elle suit ; ``circular`` : l'axe d'une arête ronde
        convient aussi. ``owner`` : la répétition qu'on réédite, l'arête est
        celle du corps à son rang."""
        from engine.kernel import KernelError
        source = (other.Tip if owner is None
                  else self._pattern_source_at(owner, other))
        edges = source.Shape.Edges if source not in (None, other) else []
        if type(edge) is not int or not 0 <= edge < len(edges):
            raise KernelError("arête inconnue : {}".format(edge))
        used = set(source.OutListRecursive)
        if body in used or used & set(body.Group):
            raise KernelError(
                "« {} » dépend déjà de cette pièce : son arête ne peut pas "
                "la diriger".format(self._body_title(other)))
        sub = "Edge{}".format(edge + 1)
        self._link_line(source, sub, circular)  # refuse une arête courbe
        for obj in body.Group:
            link = getattr(obj, OTHER_EDGE, None)
            if link and link[0] is source and list(link[1]) == [sub]:
                self._place_other_edge(obj)
                return obj
        tip = body.Tip
        line = body.newObject("PartDesign::Line", "AxisLine")
        line.addProperty("App::PropertyBool", "FreeSolidAxisTool",
                         "FreeSolid", "Axe interne d'une fonction")
        line.addProperty("App::PropertyLinkSubGlobal", OTHER_EDGE,
                         "FreeSolid", "Arête d'un autre corps")
        line.FreeSolidAxisTool = True
        setattr(line, OTHER_EDGE, (source, [sub]))
        line.MapMode = "Deactivated"
        line.Visibility = False
        self._place_other_edge(line)
        if body.Tip is not tip:
            body.Tip = tip
        return line

    def _place_other_edge(self, line):
        """Cale la ligne cachée sur son arête ; vrai si elle a bougé.
        L'arête disparue, elle reste où elle était."""
        App = self._app()
        link = getattr(line, OTHER_EDGE)
        try:
            source, (sub,) = link
            base, way = self._link_line(source, sub, True)
        except Exception:  # noqa: BLE001 — l'arête ou sa fonction a disparu
            return False
        moved = line.getParentGeoFeatureGroup().getGlobalPlacement(
            ).inverse().multiply(
                source.getParentGeoFeatureGroup().getGlobalPlacement())
        placement = App.Placement(moved.multVec(base), App.Rotation(
            App.Vector(0, 0, 1), moved.Rotation.multVec(way)))
        if line.Placement.isSame(placement, 1e-9):
            return False
        line.Placement = placement
        return True

    def _other_edge_state(self, line, owner):
        """``{edge, edge_body, edge_label}`` d'une ligne calée sur l'arête
        d'un autre corps (``edge`` None si elle n'y est plus) ; None pour
        autre chose."""
        if OTHER_EDGE not in getattr(line, "PropertiesList", ()):
            return None
        link = getattr(line, OTHER_EDGE)
        if not link or not link[1]:
            return {"edge": None}
        source, subs = link
        other = source.getParentGeoFeatureGroup()
        edge = self._element_at_rank(
            self._pattern_source_at(owner, other), source, subs[0])
        if edge is None:
            return {"edge": None}
        return {"edge": edge, "edge_body": other.Name,
                "edge_label": self._body_title(other)}

    def _refresh_reference_axes(self):
        """Après une reconstruction : les axes d'une face ronde suivent
        leur face, les lignes cachées leur axe. Vrai si l'un a bougé."""
        doc = getattr(self, "_doc", None)
        failures = self.__dict__.setdefault("_frozen_failures", {})
        moved = False
        for obj in list(doc.Objects) if doc is not None else ():
            names = obj.PropertiesList
            if AXIS_WALL in names:
                # Sa fonction supprimée, l'axe reste où il était, comme un
                # plan ou un point.
                failures.pop(obj.Name, None)
                if getattr(obj, AXIS_WALL) is None:
                    continue
                try:
                    moved = self._place_wall_axis(obj) or moved
                except Exception as exc:  # noqa: BLE001 — la face a disparu
                    self._frozen_fail(obj, exc)
            elif "AxisDatum" in names and obj.AxisDatum is not None:
                moved = self._place_datum_line(obj) or moved
            elif OTHER_EDGE in names:
                moved = self._place_other_edge(obj) or moved
        return moved

    def _refuse_used_axis(self, obj):
        """Avant de supprimer ``obj`` : refusé si une autre fonction prend
        pour axe ou direction cet axe de référence (ou l'un de ceux du
        corps ``obj``) : FreeCAD la laisserait sans axe."""
        from engine.kernel import KernelError
        axes = {o.Name: o for o in ([obj] if obj.TypeId != "PartDesign::Body"
                                    else obj.Group)
                if o.TypeId == "PartDesign::Line"}
        if not axes:
            return
        leaving = set(getattr(obj, "Group", None) or ())
        for user in self._require_doc().Objects:
            if user in leaving:
                continue
            words = []
            for prop in ("ReferenceAxis", "Axis", "Direction", "Direction2"):
                link = getattr(user, prop, None)
                if isinstance(link, tuple) and link:
                    state = self._datum_axis_state(link[0])
                    words.append(state[0] if state else None)
            if "FreeSolidBodyPattern" in user.PropertiesList:
                spec = self._body_pattern_spec(user) or {}
                words += [spec.get("axis"), spec.get("axis2")]
            if "FreeSolidBodyOp" in user.PropertiesList:
                spec = self._body_op_spec(user) or {}
                words.append((spec.get("chosen") or {}).get("axis"))
            fill = self._fill_pattern_state(user)
            if fill is not None:
                words.append(fill["axis"])
            for word in words:
                axis = axes.get(datum_axis_name(word))
                if axis is not None:
                    raise KernelError(
                        "« {} » sert d'axe à « {} » — changez d'abord l'axe "
                        "de cette fonction".format(axis.Label, user.Label))

    @staticmethod
    def _attached(obj):
        return str(obj.MapMode) != "Deactivated"

    def _datum_axis_state(self, target):
        """``("datum:Axe1", libellé)`` quand ``target`` porte un axe de
        référence, None sinon."""
        source = (getattr(target, "AxisDatum", None)
                  or getattr(target, "PullBase", None) or target)
        if (getattr(source, "TypeId", "") != "PartDesign::Line"
                or getattr(source, "FreeSolidAxisTool", False)
                or self._is_thin_helper(source)):
            return None
        return AXIS_PREFIX + source.Name, source.Label

    def _axis_label(self, axis):
        """Le libellé de l'axe de référence que dit ``axis``, s'il existe."""
        name = datum_axis_name(axis)
        obj = self._require_doc().getObject(name) if name else None
        return obj.Label if obj is not None else None
