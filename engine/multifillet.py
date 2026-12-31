"""Congé à plusieurs rayons : chaque arête choisie peut avoir le sien, ou
deux : un à chaque bout, l'arrondi passant de l'un à l'autre.

``PartDesign::Fillet`` n'a qu'un rayon. L'enchaîner avec d'autres ne donne
pas la même pièce : le premier arrondi crée des arêtes tangentes que le
suivant prolonge, et un coin à trois rayons ne se construit pas du tout.
``Part::Fillet``, lui, prend un rayon par arête et résout le coin d'un seul
calcul. C'est donc lui qui arrondit, posé sur la fonction d'avant ; un corps
outil le porte, et un booléen range sa forme dans le corps : une
intersection quand il retire de la matière, un ajout quand il en apporte
(angle rentrant), les deux à la suite sinon.

Tout est natif et lié : FreeCAD seul recalcule la pièce. L'arbre ne montre
qu'une ligne, le dernier booléen (``FreeSolidMultifillet`` : le rayon des
arêtes qui n'ont pas le leur).

Une arête qui disparaît ne bloque pas l'opération, comme pour un congé
ordinaire (pickrepair.py) : les autres restent, avec un avertissement ; s'il
n'en reste aucune, la ligne passe en erreur et la pièce se calcule sans
elle. L'arrondi s'appuie alors sur une cale (un petit bloc interne) : en
échec, il empêcherait FreeCAD de recalculer la suite.

Un rayon est un nombre ou, quand il varie, un couple ``(début, fin)``. Le
début d'une arête est celui de sa courbe (son premier paramètre), pas son
premier sommet : c'est là que ``Part::Fillet`` met le premier rayon, et que
commence son tracé dans la vue. Une seule arête varie par suite d'arêtes
tangentes ; les voisines gardent le rayon du bout qu'elles touchent.

Les imports FreeCAD restent dans les méthodes ; les fonctions du module
sont testées en CI.
"""

#: Écart d'angle (cosinus) en dessous duquel deux directions se confondent.
_ALIGNED = 1 - 1e-6

#: Le rayon de chaque arête perdue (``LOST_PROP`` de pickrepair.py).
_LOST_RADII = "FreeSolidLostRadii"
#: Leur rayon de fin ; absent des fichiers d'avant le rayon variable.
_LOST_ENDS = "FreeSolidLostRadii2"
#: Sur la cale d'un arrondi qui n'a plus d'arête.
_SEAT = "FreeSolidFilletSeat"


def radii_by_pick(radii):
    """``[{"edge": 3, "radius": 5}, {"face": 2, "radius": 4}]`` ->
    ``({3: 5.0}, {2: 4.0})`` ; avec ``radius2``, le rayon de fin d'une
    arête, ``{3: (5.0, 8.0)}``. ``ValueError`` avec le refus à afficher."""
    from engine.kernel import parse_user_number
    if not isinstance(radii, (list, tuple)):
        raise ValueError("rayons par élément : liste attendue")
    edges, faces = {}, {}
    for item in radii:
        kinds = ([k for k in ("edge", "face") if k in item]
                 if isinstance(item, dict) else [])
        if len(kinds) != 1 or type(item[kinds[0]]) is not int:
            raise ValueError("rayons par élément : une arête ou une face, "
                             "et son rayon")
        found = edges if kinds[0] == "edge" else faces
        radius = radius_number(item.get("radius"), parse_user_number)
        if item.get("radius2") is not None:
            if found is faces:
                raise ValueError("un rayon variable se donne à une arête, "
                                 "pas à une face")
            radius = one_or_two(radius, radius_number(item["radius2"],
                                                      parse_user_number))
        found[item[kinds[0]]] = radius
    return edges, faces


def radius_number(value, parse):
    """Un rayon tapé (« 6,5 » ou 6.5) en nombre positif."""
    if isinstance(value, str):
        value = parse(value)
    if value is None or isinstance(value, bool):
        raise ValueError("congé à plusieurs rayons : des valeurs numériques, "
                         "pas d'équation")
    if not float(value) > 0:
        raise ValueError("le rayon doit être positif")
    return float(value)


def common_radius(plan):
    """Le rayon unique de ``{arête: rayon}``, ou None s'il y en a
    plusieurs."""
    values = list(plan.values())
    return values[0] if (
        values and not isinstance(values[0], tuple)
        and all(same_radius(v, values[0]) for v in values)) else None


def ends_of(radius):
    """``(début, fin)`` d'un rayon, constant ou variable."""
    return radius if isinstance(radius, tuple) else (radius, radius)


def one_or_two(start, end):
    """Un rayon constant si les deux bouts ont le même, sinon le couple."""
    start, end = float(start), float(end)
    return start if abs(start - end) < 1e-9 else (start, end)


def same_radius(left, right):
    return all(abs(a - b) < 1e-9
               for a, b in zip(ends_of(left), ends_of(right)))


def _along(line, point):
    """Position de ``point`` dans la direction de ``line`` (deux points)."""
    start, end = line
    return sum((e - s) * (p - s) for s, e, p in zip(start, end, point))


def split_radius(line, radius, pieces):
    """Le rayon de chaque morceau d'une arête ``line`` (ses deux bouts).

    Ensemble, ils vont du rayon de début à celui de fin, même si l'arête a
    raccourci ; un morceau tracé dans l'autre sens a ses rayons échangés."""
    if not isinstance(radius, tuple):
        return [radius] * len(pieces)
    spots = [[_along(line, point) for point in piece] for piece in pieces]
    low, high = min(map(min, spots)), max(map(max, spots))

    def at(spot):
        t = (spot - low) / (high - low) if high > low else 0.0
        # Départ et arrivée sans pente, comme l'arrondi de FreeCAD.
        return radius[0] + (radius[1] - radius[0]) * t * t * (3 - 2 * t)
    return [one_or_two(at(a), at(b)) for a, b in spots]


def joined_radius(line, parts):
    """Le rayon d'une arête ``line`` qui réunit ``[(bouts, rayon)]`` : ceux
    des deux bouts les plus éloignés."""
    spots = [(_along(line, point), value) for ends, radius in parts
             for point, value in zip(ends, ends_of(radius))]
    return one_or_two(min(spots, key=lambda s: s[0])[1],
                      max(spots, key=lambda s: s[0])[1])


class MultiFilletMixin:
    """Création, réédition et suivi du congé à plusieurs rayons."""

    #: Nom de la fonction -> (empreinte, nombre d'arêtes de sa base,
    #: [(arête, rayon)], [(numéro, rayon)]) pour le document
    #: ``_fillet_doc`` : de quoi retrouver ses arêtes sur une autre base.
    _fillet_picks = None
    _fillet_doc = None

    # ---------- lecture ----------

    @staticmethod
    def _is_multi_fillet(obj):
        return "FreeSolidMultifillet" in getattr(obj, "PropertiesList", ())

    def _multi_fillets(self):
        return [o for o in self._doc.Objects if self._is_multi_fillet(o)]

    def _fillet_source(self, owner):
        """Le ``Part::Fillet`` d'un congé à plusieurs rayons."""
        from engine.kernel import KernelError
        fillet = self._frozen_steps(owner)[-1][1]
        if fillet is None:
            raise KernelError("congé incomplet — la forme est absente")
        return fillet

    def _multi_fillet_state(self, owner):
        """Pour la réédition : le rayon commun, les arêtes (ids sur la
        pièce à son rang) et celles qui ont leur propre rayon."""
        fillet = self._frozen_steps(owner)[-1][1]
        if fillet is None:
            return None
        radius = float(owner.FreeSolidMultifillet)
        picked = ([] if self._is_seated(fillet) else
                  [(e, ends_of(r)) for e, r in self._fillet_edges(fillet)])
        return {"radius": radius, "edges": [e for e, _ in picked],
                "radii": [{"edge": e, "radius": r1,
                           **({} if r1 == r2 else {"radius2": r2})}
                          for e, (r1, r2) in picked
                          if not same_radius((r1, r2), radius)]}

    @staticmethod
    def _fillet_edges(fillet):
        """``[(arête, rayon)]`` d'un ``Part::Fillet`` (base 0)."""
        return [(int(n) - 1, one_or_two(r1, r2))
                for n, r1, r2 in fillet.Edges]

    # ---------- arêtes et rayons ----------

    @staticmethod
    def _edge_ids(shape):
        """Recherche du numéro (base 0) d'une arête de ``shape``."""
        table = {}
        for i, edge in enumerate(shape.Edges):
            table.setdefault(edge.hashCode(), []).append((i, edge))

        def find(edge):
            return next((i for i, other in table.get(edge.hashCode(), ())
                         if other.isSame(edge)), None)
        return find

    @staticmethod
    def _side_normals(shape, edge, point):
        """Les normales, en ``point``, des faces que borde ``edge``."""
        import Part
        faces = []
        for face in shape.ancestorsOfType(edge, Part.Face):
            if not any(face.isSame(other) for other in faces):
                faces.append(face)
        return [face.normalAt(*face.Surface.parameter(point))
                for face in faces]

    def _is_sharp(self, shape, edge):
        """Une arête qui s'arrondit : entre deux faces, qui font un angle.
        La couture d'un cylindre et le raccord d'un congé n'en sont pas."""
        if edge.Degenerated:
            return False
        middle = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2)
        normals = self._side_normals(shape, edge, middle)
        return len(normals) == 2 and normals[0].dot(normals[1]) < _ALIGNED

    def _smooth_run(self, shape, find, start):
        """Les arêtes que l'arrondi de ``start`` prolonge : celles qui la
        suivent sans angle, entre des faces qui se suivent aussi."""
        import Part
        run, stack = {start}, [start]
        while stack:
            edge = shape.Edges[stack.pop()]
            for vertex in edge.Vertexes:
                point = vertex.Point
                here = edge.tangentAt(edge.Curve.parameter(point))
                sides = self._side_normals(shape, edge, point)
                for other in shape.ancestorsOfType(vertex, Part.Edge):
                    index = find(other)
                    if index is None or index in run or other.Degenerated:
                        continue
                    there = other.tangentAt(other.Curve.parameter(point))
                    if abs(here.dot(there)) < _ALIGNED:
                        continue
                    others = self._side_normals(shape, other, point)
                    if len(others) == len(sides) and all(
                            any(a.dot(b) > _ALIGNED for b in others)
                            for a in sides):
                        run.add(index)
                        stack.append(index)
        return run

    @staticmethod
    def _edge_ends(edge):
        """Le début et la fin de l'arête, dans le sens de sa courbe."""
        return tuple(tuple(edge.valueAt(at)) for at in
                     (edge.FirstParameter, edge.LastParameter))

    def _check_tapers(self, shape, find, plan):
        """Refuse un rayon variable là où il n'a pas deux bouts à lui."""
        from engine.kernel import KernelError
        for edge, radius in plan.items():
            if not isinstance(radius, tuple):
                continue
            run = self._smooth_run(shape, find, edge)
            if len(run & set(plan)) > 1:
                raise KernelError(
                    "dans une suite d'arêtes sans angle, une seule peut être "
                    "choisie quand son rayon varie : les autres suivent")
            # Une boucle : chacun de ses sommets touche deux de ses arêtes.
            touched = {}
            for index in run:
                for at in self._edge_ends(shape.Edges[index]):
                    key = tuple(round(c, 5) for c in at)
                    touched[key] = touched.get(key, 0) + 1
            if all(count == 2 for count in touched.values()):
                raise KernelError("un rayon variable demande une arête avec "
                                  "deux bouts : celle-ci fait une boucle")

    def _fillet_plan(self, shape, radius, edges=None, faces=None, radii=None):
        """``{arête: rayon}`` de ce qui est choisi. Une face vaut toutes ses
        arêtes ; une arête choisie elle-même garde son rayon à elle."""
        from engine.kernel import parse_user_number
        from engine.kernel import KernelError
        edges = [int(e) for e in edges or ()]
        faces = [int(f) for f in faces or ()]
        try:
            by_edge, by_face = radii_by_pick(radii or ())
            radius = radius_number(radius, parse_user_number)
        except ValueError as exc:
            raise KernelError(str(exc))
        if set(by_edge) - set(edges) or set(by_face) - set(faces):
            raise KernelError("un rayon vise un élément qui n'est pas choisi")
        for edge in edges:
            if not 0 <= edge < len(shape.Edges):
                raise KernelError("arête inconnue : {}".format(edge))
        for face in faces:
            if not 0 <= face < len(shape.Faces):
                raise KernelError("face inconnue : {}".format(face))
        find = self._edge_ids(shape)
        plan, clash = {}, False
        for face in faces:
            wanted = by_face.get(face, radius)
            for edge in shape.Faces[face].Edges:
                index = find(edge)
                if index is None or not self._is_sharp(shape, edge):
                    continue
                clash = clash or (index not in edges
                                  and abs(plan.get(index, wanted) - wanted)
                                  > 1e-9)
                plan[index] = wanted
        for edge in edges:
            if self._is_sharp(shape, shape.Edges[edge]):
                plan[edge] = by_edge.get(edge, radius)
            else:
                plan.pop(edge, None)
        if not plan:
            raise KernelError("sélectionnez des arêtes ou une face de la "
                              "pièce")
        if clash:
            raise KernelError(
                "deux faces voisines ont des rayons différents : donnez le "
                "sien à leur arête commune, en la choisissant aussi")
        self._check_tapers(shape, find, plan)
        if common_radius(plan) is None:
            seen = set()
            for edge in plan:
                if edge in seen:
                    continue
                if isinstance(plan[edge], tuple):
                    continue  # seule dans sa suite
                run = self._smooth_run(shape, find, edge)
                seen |= run
                if common_radius({e: plan[e] for e in run
                                  if e in plan}) is None:
                    raise KernelError(
                        "des arêtes qui se suivent sans angle prennent le "
                        "même rayon")
        return plan

    # ---------- construction ----------

    def _round_edges(self, fillet, plan, label=None):
        """Pose ``{arête: rayon}`` et calcule la forme ; refus clair."""
        from engine.guard import failure_message, invalid_dressup_message
        from engine.kernel import KernelError
        fillet.Edges = [(e + 1, *ends_of(plan[e])) for e in sorted(plan)]
        fillet.recompute()
        kind = "PartDesign::Fillet"
        shape = fillet.Shape
        if "Invalid" in fillet.State or shape.isNull() or not shape.Solids:
            label, text = label or self._t("Congé"), fillet.getStatusString()
            raise KernelError(failure_message(label, text, kind)
                              or "{} : {}".format(label, text))
        if not shape.isValid():
            raise KernelError(invalid_dressup_message(kind))

    @staticmethod
    def _fillet_types(before, after):
        """Les booléens qui mènent de ``before`` à ``after``."""
        tolerance = 1e-6 * max(before.Volume, 1.0)
        types = []
        if after.cut(before).Volume >= tolerance:
            types.append("Fuse")
        if before.cut(after).Volume >= tolerance or not types:
            types.append("Common")
        return types

    def _fillet_tool(self, fillet):
        body = self._require_doc().addObject("PartDesign::Body", "FilletBody")
        self._mark_internal(body)
        body.BaseFeature = fillet
        return body

    def _fit_fillet_steps(self, owner, fillet):
        """Accorde les booléens à ce que l'arrondi ajoute et retire. Vrai
        si l'un d'eux a changé."""
        base = self._frozen_steps(owner)[0][0].BaseFeature
        return self._set_fillet_types(owner, fillet, self._fillet_types(
            base.Shape, fillet.Shape))

    def _set_fillet_types(self, owner, fillet, types,
                          helper_label="Congé — ajout"):
        doc = self._require_doc()
        body = owner.getParentGeoFeatureGroup()
        steps = self._frozen_steps(owner)
        if [str(step.Type) for step, _ in steps] == types:
            return False
        tip = body.Tip
        if len(steps) > len(types):
            helper = steps[0][0]
            tools = self._boolean_tools(helper)
            base = helper.BaseFeature
            body.removeObject(helper)
            doc.removeObject(helper.Name)
            owner.BaseFeature = base
            self._remove_named_parts([tool.Name for tool in tools])
        elif len(steps) < len(types):
            helper = doc.addObject("PartDesign::Boolean", "Boolean")
            helper.addProperty("App::PropertyBool", self._THIN_HELPER,
                               "FreeSolid", "Objet auxiliaire")
            setattr(helper, self._THIN_HELPER, True)
            helper.Label = self._t(helper_label)
            body.insertObject(helper, owner, False)
            helper.Type = types[0]
            self._set_boolean_tools(helper, [self._fillet_tool(fillet)])
            self._own_thin_helpers(owner, [helper])
        body.Tip = tip
        owner.Type = types[-1]
        return True

    def _build_multi_fillet(self, base, plan, radius, instead=None):
        """Le congé, posé après la barre du corps actif, sur ``base`` — à
        la place du congé ordinaire ``instead``, s'il est donné."""
        from engine.kernel import KernelError
        body = self._require_body()
        doc = self._require_doc()
        fillet = doc.addObject("Part::Fillet", "MultiFillet")
        self._mark_internal(fillet)
        fillet.Visibility = False
        fillet.Base = base
        owner = tool = None
        try:
            self._round_edges(fillet, plan)
            tool = self._fillet_tool(fillet)
            owner = body.newObject("PartDesign::Boolean", "Boolean")
            owner.Type = "Common"
            self._set_boolean_tools(owner, [tool])
            self._stamp(owner, multifillet=float(radius))
            owner.Label = self._t("Congé")
            if instead is not None:
                self._relink_chain(body, [instead], base)
                doc.removeObject(instead.Name)
            self._fit_fillet_steps(owner, fillet)
            self._recompute()
            self._check_multi_fillet(owner, fillet)
        except KernelError:
            # Sous une transaction, son abandon rend la pièce ; sans elle
            # (appel direct), on range ici.
            if not getattr(self, "_previewing", False) and instead is None:
                if owner is not None:
                    self.delete_feature(owner.Name)
                else:
                    doc.removeObject(fillet.Name)
                    self._recompute()
            raise
        return owner

    def _check_multi_fillet(self, owner, fillet):
        """Le corps porte-t-il bien la forme de l'arrondi ?"""
        from engine.kernel import KernelError
        key = (fillet.Shape.hashCode(), owner.Shape.hashCode())
        if getattr(self, "_fillet_checked", {}).get(owner.Name) == key:
            return
        volume = fillet.Shape.Volume
        if (abs(owner.Shape.Volume - volume) > 1e-6 * max(volume, 1.0)
                or not owner.Shape.isValid()):
            raise KernelError("le modeleur n'a pas pu ranger cette forme dans "
                              "l'historique")
        self.__dict__.setdefault("_fillet_checked", {})[owner.Name] = key

    def _add_multi_fillet(self, radius, edges, faces, radii):
        """``add_fillet`` avec des rayons par élément : ``(arbre, rayon)``.
        L'arbre est None quand ils reviennent au même ``rayon`` partout :
        c'est un congé ordinaire."""
        from engine.kernel import KernelError
        body = self._require_body()
        base = getattr(body, "Tip", None)
        if base is None:
            raise KernelError("pas de solide à habiller")
        plan = self._fillet_plan(base.Shape, radius, edges, faces, radii)
        same = common_radius(plan)
        if same is not None:
            return None, same
        self._build_multi_fillet(base, plan, self._number_or(radius))
        return self.get_tree(), None

    @staticmethod
    def _number_or(value):
        from engine.kernel import parse_user_number
        return float(parse_user_number(value) if isinstance(value, str)
                     else value)

    # ---------- réédition ----------

    _FILLET_KEYS = ("radius", "radii", "edges", "face", "faces")

    def _set_multi_fillet_params(self, owner, values):
        """``set_params`` : le rayon commun, les rayons par élément et les
        éléments eux-mêmes. Ce qui n'est pas donné reste."""
        from engine.kernel import KernelError
        for key in values:
            if key not in self._FILLET_KEYS:
                raise KernelError("propriété non éditable : {}".format(key))
        fillet = self._fillet_source(owner)
        state = self._multi_fillet_state(owner)
        radius = values.get("radius", state["radius"])
        seated = self._is_seated(fillet)
        chosen = bool(set(values) & {"edges", "face", "faces"})
        # Re-choisies, les arêtes perdues sont oubliées ; sinon celles qui
        # avaient le rayon commun prennent le nouveau.
        missing = self._missing_edges(owner)
        still = [] if chosen else [
            (edge, self._checked_radius(radius)
             if same_radius(own, state["radius"]) else own)
            for edge, own in missing]
        if seated and not chosen and not values.get("radii"):
            owner.FreeSolidMultifillet = self._checked_radius(radius)
            self._set_missing(owner, still, self._lost_all(owner))
            self._recompute()
            return self.get_tree()
        edges, faces, radii = self._edited_picks(values, state["edges"], [],
                                                 state["radii"])
        saved = (list(fillet.Edges), owner.FreeSolidMultifillet)
        base = (self._frozen_steps(owner)[0][0].BaseFeature if seated
                else fillet.Base)
        plan = self._fillet_plan(base.Shape, radius, edges, faces, radii)
        everything = self._lost_all(owner)
        try:
            self._seat_on(fillet, base)
            self._round_edges(fillet, plan, owner.Label)
            owner.FreeSolidMultifillet = self._number_or(radius)
            self._set_missing(owner, still)
            self._fit_fillet_steps(owner, fillet)
            self._recompute()
            self._check_multi_fillet(owner, fillet)
        except KernelError as exc:
            fillet.Edges, owner.FreeSolidMultifillet = saved
            try:
                self._set_missing(owner, missing, everything)
                if seated:
                    self._unseat(owner, fillet)
                else:
                    fillet.recompute()
                    self._fit_fillet_steps(owner, fillet)
                self._recompute()
            except KernelError:
                pass  # l'état d'avant était sain : ne pas masquer exc
            raise KernelError(
                "{} — la pièce n'a pas été modifiée".format(exc))
        return self.get_tree()

    @staticmethod
    def _checked_radius(value):
        from engine.kernel import KernelError, parse_user_number
        try:
            return radius_number(value, parse_user_number)
        except ValueError as exc:
            raise KernelError(str(exc))

    @staticmethod
    def _edited_picks(values, edges, faces, radii):
        """Éléments et rayons après réédition. Des éléments re-choisis sans
        nouveaux rayons : ceux qui restent gardent le leur."""
        if set(values) & {"edges", "face", "faces"}:
            edges = list(values.get("edges") or [])
            faces = list(values.get("faces") or [])
            if values.get("face") is not None:
                faces.append(values["face"])
        if "radii" in values:
            return edges, faces, values["radii"]
        return edges, faces, [r for r in radii if r.get("edge") in edges
                              or r.get("face") in faces]

    def _split_fillet_radii(self, obj, values):
        """Un congé ordinaire à qui l'on donne des rayons par élément : il
        laisse sa place, au même rang, à un congé à plusieurs rayons. Rend
        None quand tous reviennent au même : le congé ordinaire suffit."""
        from engine.kernel import KernelError
        for key in values:
            if key not in self._FILLET_KEYS:
                raise KernelError("propriété non éditable : {}".format(key))
        if not values.get("radii"):
            return None
        base = self._pick_base(obj)
        targets = self._dressup_targets(obj) or {}
        faces = list(targets.get("faces") or ())
        if targets.get("face") is not None:
            faces.append(targets["face"])
        edges, faces, radii = self._edited_picks(
            values, targets.get("edges") or [], faces, [])
        if "radius" in values:
            radius = values["radius"]
        elif any(path == "Radius" for path, _ in obj.ExpressionEngine or ()):
            radius = None  # une équation : refusée, pas remplacée en silence
        else:
            radius = float(obj.Radius)
        plan = self._fillet_plan(base.Shape, radius, edges, faces, radii)
        same = common_radius(plan)
        if same is not None and not self._kept_apart:
            picks = {key: values[key] for key in ("edges", "face", "faces")
                     if key in values}
            return self._set_params(obj.Name, {**picks, "radius": same})
        return self._replace_fillet(obj, base, plan,
                                    self._number_or(radius))

    def _replace_fillet(self, obj, base, plan, radius):
        """Pose le congé à plusieurs rayons à la place de ``obj``."""
        return self._replace_feature(obj, lambda: self._build_multi_fillet(
            base, plan, radius, instead=obj))

    def _replace_feature(self, obj, build):
        """La fonction que ``build()`` pose prend la place de ``obj``, son
        nom et son rang. L'abandon de la transaction rend la pièce."""
        from engine.tree import _RANK_PROP
        body = obj.getParentGeoFeatureGroup()
        active, tip = self._body, body.Tip
        label, name = obj.Label, obj.Name
        self._persist_ranks()
        rank = getattr(obj, _RANK_PROP)
        self._body = body
        try:
            body.Tip = obj
            owner = build()
            if tip is not obj:
                body.Tip = tip
        finally:
            self._body = active
        for made in [owner] + self._thin_helpers(owner):
            if _RANK_PROP not in made.PropertiesList:
                made.addProperty("App::PropertyInteger", _RANK_PROP,
                                 "FreeSolid", "Rang dans l'arbre de création")
            setattr(made, _RANK_PROP, rank)
        owner.Label = label
        self._driven_heir = owner.Name
        self._rename_settings(name, owner.Name, {
            "Radius": "radius", "Value": "thickness"})
        self._recompute()
        return self.get_tree()

    # ---------- suivi de la pièce ----------

    def _note_picks(self):
        """Avec les éléments des habillages : les arêtes de chaque congé à
        plusieurs rayons valide."""
        super()._note_picks()
        if self._doc is None or self._assembly:
            return
        if self._fillet_doc != self._doc_key():
            self._fillet_picks, self._fillet_doc = {}, self._doc_key()
        for owner in self._multi_fillets():
            fillet = self._frozen_steps(owner)[-1][1]
            base = getattr(fillet, "Base", None)
            if (base is None or self._is_seated(fillet)
                    or self._fillet_lost(fillet) or base.Shape.isNull()):
                continue
            edges = self._fillet_edges(fillet)
            key = (base.Shape.hashCode(), edges)
            if self._fillet_picks.get(owner.Name, (None,))[0] == key:
                continue
            shapes = base.Shape.Edges
            self._fillet_picks[owner.Name] = (
                key, len(shapes), [(shapes[e], r) for e, r in edges
                                   if 0 <= e < len(shapes)],
                [(e + 1, r) for e, r in edges])

    @staticmethod
    def _fillet_lost(fillet):
        """L'arrondi a-t-il perdu des arêtes, ou échoué ?"""
        links = getattr(fillet, "EdgeLinks", None)
        return "Invalid" in (fillet.State or ()) or bool(links) and any(
            str(sub).startswith("?") for sub in links[1])

    # ---------- arêtes disparues ----------

    def _missing_edges(self, owner):
        """Les arêtes que le congé a perdues : ``[(arête, rayon)]``."""
        edges = [shape for _, shape in self._lost_elements(owner)]
        starts = getattr(owner, _LOST_RADII, ())
        ends = getattr(owner, _LOST_ENDS, None) or starts
        return [(edge, one_or_two(*radii))
                for edge, *radii in zip(edges, starts, ends)]

    def _set_missing(self, owner, missing, everything=False):
        """Retient les arêtes perdues, avec leur rayon ; ``everything`` : il
        n'en reste pas d'autre, la pièce se passe du congé."""
        self._set_lost(owner, [("Edge", edge) for edge, _ in missing],
                       everything)
        for side, name in enumerate((_LOST_RADII, _LOST_ENDS)):
            if name not in owner.PropertiesList:
                if not missing:
                    continue
                owner.addProperty("App::PropertyFloatList", name,
                                  "FreeSolid", "Rayons des arêtes disparues")
                owner.setEditorMode(name, 2)
            setattr(owner, name, [ends_of(r)[side] for _, r in missing])

    @staticmethod
    def _is_seated(fillet):
        """L'arrondi est-il sur sa cale, faute d'arête ?"""
        return _SEAT in getattr(getattr(fillet, "Base", None),
                                "PropertiesList", ())

    def _unseat(self, owner, fillet):
        """Ôte l'arrondi de la pièce : il attend, sain, sur une cale."""
        import Part
        if not self._is_seated(fillet):
            seat = self._require_doc().addObject("Part::Feature",
                                                 "MultiFilletSeat")
            self._mark_internal(seat)
            seat.addProperty("App::PropertyBool", _SEAT, "FreeSolid",
                             "Cale d'un congé sans arête")
            seat.Shape = Part.makeBox(1, 1, 1)
            seat.Visibility = False
            fillet.Base = seat
        fillet.Edges = [(1, 0.1, 0.1)]
        fillet.recompute()
        self._set_fillet_types(owner, fillet, ["Common"])

    def _seat_on(self, fillet, base):
        """Pose l'arrondi sur ``base`` ; sa cale, s'il en avait une, part."""
        seat = fillet.Base if self._is_seated(fillet) else None
        if fillet.Base is not base:
            fillet.Base = base
        if seat is not None:
            self._require_doc().removeObject(seat.Name)

    def _sort_edges(self, picks, shape):
        """``({arête: rayon} sur shape, retrouvées, perdues)``."""
        from engine.pickrepair import match_pick
        parts, kept, lost = {}, [], []
        news = shape.Edges
        for edge, radius in picks:
            found = [int(name[4:]) - 1 for name in match_pick(
                ("Edge", edge), shape, self._picks_exact)]
            (kept if found else lost).append((edge, radius))
            if not found:
                continue
            line = self._edge_ends(edge)
            shares = split_radius(line, radius, [
                self._edge_ends(news[index]) for index in found])
            for index, share in zip(found, shares):
                # Un morceau d'arête compte pour lui ; une arête réunie,
                # pour chacun des siens.
                parts.setdefault(index, []).append(
                    (line, radius) if len(found) == 1
                    else (self._edge_ends(news[index]), share))
        plan = {}
        for index, own in parts.items():
            plan[index] = (joined_radius(self._edge_ends(news[index]), own)
                           if any(isinstance(r, tuple) for _, r in own)
                           else own[0][1])
        return plan, kept, lost

    def _found_edges(self, owner, shape, same_base):
        """``_sort_edges`` des arêtes retenues ; par leur numéro quand
        seules les cotes de la pièce ont changé (``same_base`` : l'arrondi
        part toujours de la même fonction)."""
        noted = (self._fillet_picks or {}).get(owner.Name)
        if noted is None or self._fillet_doc != self._doc_key():
            return None
        _key, count, picks, numbers = noted
        plan, kept, lost = self._sort_edges(picks, shape)
        if (lost and same_base and len(shape.Edges) == count
                and not self._picks_exact):
            return {n - 1: r for n, r in numbers}, picks, []
        return plan, kept, lost

    def _carry_fillet_edges(self, part, old, new):
        """Un travail sur le corps (déplacer, échelle) mène la pièce de
        ``old`` à ``new`` à l'étape ``part`` : les arêtes retenues des congés
        d'après y vont aussi. Il garde les numéros des arêtes."""
        from engine.pickrepair import match_picks
        if (not self._fillet_picks or self._fillet_doc != self._doc_key()
                or old.isNull() or new.isNull()
                or len(old.Edges) != len(new.Edges)):
            return
        group = list(part.getParentGeoFeatureGroup().Group)
        for owner in group[group.index(part) + 1:]:
            noted = self._fillet_picks.get(owner.Name)
            if noted is None:
                continue
            _key, count, picks, numbers = noted
            carried = []
            for edge, radius in picks:
                names = match_picks([("Edge", edge)], old)
                if names:
                    index = int(names[0][4:]) - 1
                    radius = split_radius(self._edge_ends(edge), radius, [
                        self._edge_ends(old.Edges[index])])[0]
                    edge = new.Edges[index]
                carried.append((edge, radius))
            # Sans empreinte : relevé de nouveau dès que le congé est sain,
            # aussi quand l'opération est refusée.
            self._fillet_picks[owner.Name] = (None, count, carried, numbers)

    def _sync_body_op(self, host, *args, **kwargs):
        before = {name: part.Shape
                  for name, part in self._body_op_parts(host).items()}
        changed = super()._sync_body_op(host, *args, **kwargs)
        for name, part in self._body_op_parts(host).items():
            old = before.get(name)
            if old is None:
                old = getattr(part.BaseFeature, "Shape", None)
            if old is not None and old.hashCode() != part.Shape.hashCode():
                self._carry_fillet_edges(part, old, part.Shape)
        return changed

    def _drop_body_op_part(self, part):
        base = getattr(part.BaseFeature, "Shape", None)
        if base is not None:
            self._carry_fillet_edges(part, part.Shape, base)
        super()._drop_body_op_part(part)

    def _refresh_multi_fillets(self):
        """Chaque arrondi part de la fonction juste avant la sienne, et ses
        booléens suivent ce qu'il ajoute ou retire. Vrai si quelque chose a
        changé (à recalculer)."""
        changed = False
        for owner in self._multi_fillets():
            steps = self._frozen_steps(owner)
            fillet = steps[-1][1]
            base = getattr(steps[0][0], "BaseFeature", None)
            shape = getattr(base, "Shape", None)
            if (fillet is None or shape is None or shape.isNull()
                    or "Invalid" in (base.State or ())):
                continue
            try:
                if self._reseat_fillet(owner, fillet, base):
                    changed = True
                elif (not self._is_seated(fillet)
                      and not self._is_disabled(owner)
                      and "Invalid" not in (owner.State or ())):
                    try:
                        self._check_multi_fillet(owner, fillet)
                    except Exception:  # noqa: BLE001
                        if not self._fit_fillet_steps(owner, fillet):
                            raise
                        changed = True
            except Exception as exc:  # noqa: BLE001
                self._frozen_fail(owner, exc)
        return changed

    def _reseat_fillet(self, owner, fillet, base):
        """Rend ses arêtes à un arrondi dont la base a changé, et celles
        qu'il avait perdues si elles reviennent. Vrai s'il a changé."""
        from engine.kernel import KernelError
        disabled = self._is_disabled(owner)
        seated = self._is_seated(fillet)
        missing = self._missing_edges(owner)
        moved = not seated and (fillet.Base is not base
                                or self._fillet_lost(fillet))
        if not (moved or missing):
            return False
        noted = (self._fillet_picks or {}).get(owner.Name)
        back, found, still = self._sort_edges(missing, base.Shape)
        plan, kept, lost = {}, [], []
        if moved:
            sorted_edges = self._found_edges(owner, base.Shape,
                                             fillet.Base is base)
            if sorted_edges is None or (
                    sorted_edges[2] and self._picks_strict and not disabled):
                raise KernelError(
                    "Une arête qu'elle utilisait a disparu. Rééditez la "
                    "fonction pour choisir de nouveau ses arêtes.")
            plan, kept, lost = sorted_edges
        elif not found and (not seated or self._lost_all(owner)):
            return False
        elif not seated:
            plan = dict(self._fillet_edges(fillet))
            kept = [(base.Shape.Edges[e], r) for e, r in plan.items()]
        for edge, radius in back.items():
            plan.setdefault(edge, radius)
        try:
            if plan:
                self._check_tapers(base.Shape, self._edge_ids(base.Shape),
                                   plan)
                self._seat_on(fillet, base)
                self._round_edges(fillet, plan, owner.Label)
                self._fit_fillet_steps(owner, fillet)
        except KernelError:
            if not disabled:
                raise
            # Désactivé, il attend sur sa cale qu'on le rende.
            plan, lost = {}, kept + found + lost
            kept, found = [], []
        if not plan:
            self._unseat(owner, fillet)
        if moved:
            self._follow_elements(owner, "radii", "e", noted, lambda picks: (
                self._sort_edges(picks, base.Shape)[0]), plan)
        # Désactivé, il le reste : il dira ce qu'il a perdu une fois rendu.
        self._set_missing(owner, lost + still, not plan and not disabled)
        self._fillet_picks[owner.Name] = (
            None, len(base.Shape.Edges), kept + found,
            [(e + 1, r) for e, r in plan.items()])
        owner.touch()
        return True

    def _follow_elements(self, owner, own, letter, noted, match, plan):
        """Les arêtes (faces) retenues ont changé de numéro : équations et
        configurations suivent. ``noted`` : ce qui était retenu avant ;
        ``match`` : ``{numéro sur la pièce: valeur}`` de ce qu'on lui donne
        à retrouver ; ``plan`` : ce qui reste."""
        if noted is None:
            return
        numbers = list(noted[3].items() if isinstance(noted[3], dict)
                       else ((n - 1, r) for n, r in noted[3]))
        if len(numbers) != len(noted[2]):
            return
        old = [number for number, _ in numbers]
        if set(old) == set(plan):
            return
        # Chaque élément porte son ancien numéro en guise de valeur.
        found = match([(shape, float(number)) for (shape, _), number
                       in zip(noted[2], old)])
        paths = {}
        leaf = "radius" if own == "radii" else "thickness"
        for number in old:
            to = next((new for new, was in sorted(found.items())
                       if int(was) == number and new in plan), None)
            for end in ("", "2") if own == "radii" else ("",):
                key = "{}.{}{{}}.{}{}".format(own, letter, leaf, end)
                paths[key.format(number)] = (None if to is None
                                             else key.format(to))
        self._rename_settings(owner.Name, owner.Name, paths)

    def _fillet_failed(self, obj):
        """Un congé à plusieurs rayons qui ne se recalcule plus : son
        booléen, lui, se croit à jour."""
        return self._is_multi_fillet(obj) and self._frozen_failed(obj)

    @staticmethod
    def _fillet_message(obj, text):
        """La phrase d'un congé ordinaire : ce qui manque, et quoi faire."""
        prefix = "{} : ".format(obj.Label)
        return text if text.startswith(prefix) else prefix + text

    def _scope_before_delete(self, obj):
        """Ce qui part avec un congé à plusieurs rayons : ses corps outils,
        puis son arrondi."""
        doomed = [obj] + (list(obj.Group)
                          if obj.TypeId == "PartDesign::Body" else [])
        parts = []
        for owner in doomed:
            if not self._is_multi_fillet(owner):
                continue
            steps = self._frozen_steps(owner)
            parts += [tool.Name for step, _ in steps
                      for tool in self._boolean_tools(step)]
            if steps[-1][1] is not None:
                fillet = steps[-1][1]
                parts.append(fillet.Name)
                if self._is_seated(fillet):
                    parts.append(fillet.Base.Name)
        return super()._scope_before_delete(obj) + parts
