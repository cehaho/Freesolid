"""Coque à plusieurs épaisseurs : certaines faces ont la leur.

``PartDesign::Thickness`` n'a qu'une épaisseur. On la garde pour l'épaisseur
commune, sur une pièce retouchée d'avance : là où la paroi doit être plus
épaisse, une dalle est ôtée du côté où elle grandit ; plus mince, une dalle
est ajoutée de l'autre. La coque de cette pièce a alors son vide au bon
endroit ; il reste à lui rendre les premières dalles et à lui ôter les
autres. Les dalles se posent l'une après l'autre, chacune sur la pièce que
la précédente a laissée : un angle rentrant entre deux faces épaisses est
juste.

La chaîne (``SubShapeBinder``, ``Surface::Sewing``, ``Part::Extrusion`` ou
``Part::Offset``, booléens, ``Part::Thickness``) est native et liée : FreeCAD seul recalcule la
pièce. Elle finit sur un ``Part::Refine``, la « racine », qui retient aussi
les faces choisies et leurs épaisseurs. Le corps la prend comme l'arrondi
d'un congé à plusieurs rayons (multifillet.py) : une intersection vers
l'intérieur, un ajout puis une intersection vers l'extérieur ; l'arbre ne
montre que le dernier booléen (``FreeSolidMultishell`` : l'épaisseur
commune).

Fermée, sans face ouverte, la coque ôte à la pièce sa peau décalée
(``Part::Offset``) au lieu de passer par ``Part::Thickness``, qui veut une
ouverture. Le modeleur oublie parfois un vide, ou en rend un trop près du
bord, sans rien dire : la peau est mesurée (``_skin_fits``).

Des faces qui se suivent sans angle ont la même épaisseur. Une dalle droite
suffit quand les faces voisines sont d'équerre ; en dépouille, elle est
agrandie puis rognée par la pièce, ou faite par une coque ouverte partout
ailleurs.

Les imports FreeCAD restent dans les méthodes ; les fonctions du module
sont testées en CI.
"""

#: Écart d'angle (cosinus) en dessous duquel deux normales se confondent.
_ALIGNED = 1 - 1e-6
#: Cosinus en dessous duquel deux faces sont d'équerre.
_SQUARE = 1e-6

#: Sur la racine : (fonction d'avant, faces choisies), leur épaisseur (0 :
#: ouverte), les objets de la chaîne et le tracé dont elle est faite.
_FACES = "FreeSolidShellFaces"
_VALUES = "FreeSolidShellValues"
_PARTS = "FreeSolidShellParts"
_LAYOUT = "FreeSolidShellLayout"
_SEAT = "FreeSolidShellSeat"
_CLOSED = "FreeSolidShellClosed"
#: Sur la ligne : l'épaisseur de chaque face perdue (0 : ouverte).
_LOST_VALUES = "FreeSolidLostThicknesses"


def thickness_number(value, parse):
    """Une épaisseur tapée (« 2,5 » ou 2.5) en nombre positif."""
    if isinstance(value, str):
        value = parse(value)
    if value is None or isinstance(value, bool):
        raise ValueError("coque à plusieurs épaisseurs : des valeurs "
                         "numériques, pas d'équation")
    if not float(value) > 0:
        raise ValueError("coque : épaisseur invalide")
    return float(value)


def thickness_by_face(items, parse):
    """``[{"face": 3, "thickness": 5}]`` -> ``{3: 5.0}``. ``ValueError``
    avec le refus à afficher."""
    if not isinstance(items, (list, tuple)):
        raise ValueError("épaisseurs par face : liste attendue")
    found = {}
    for item in items:
        if not isinstance(item, dict) or type(item.get("face")) is not int:
            raise ValueError("épaisseurs par face : une face, et son "
                             "épaisseur")
        found[item["face"]] = thickness_number(item.get("thickness"), parse)
    return found


def spread(own, runs):
    """Étend l'épaisseur de chaque face choisie aux faces qui la suivent
    sans angle : ``[(faces de la suite, épaisseur)]``. ``runs`` : face ->
    sa suite. ``ValueError`` si une suite reçoit deux épaisseurs."""
    groups = {}
    for face in sorted(own):
        run = tuple(sorted(runs(face)))
        if abs(groups.setdefault(run, own[face]) - own[face]) > 1e-9:
            raise ValueError("des faces qui se suivent sans angle prennent "
                             "la même épaisseur")
    return sorted(groups.items())


class MultiShellMixin:
    """Création, réédition et suivi de la coque à plusieurs épaisseurs."""

    #: Ligne -> (empreinte, nombre de faces de sa base, [(face, épaisseur)],
    #: [(numéro, épaisseur)]) pour le document ``_shell_doc``.
    _shell_picks = None
    _shell_doc = None

    # ---------- lecture ----------

    @staticmethod
    def _is_multi_shell(obj):
        return "FreeSolidMultishell" in getattr(obj, "PropertiesList", ())

    def _multi_shells(self):
        return [o for o in self._doc.Objects if self._is_multi_shell(o)]

    def _shell_root(self, owner):
        """La forme calculée que prend la ligne."""
        return self._frozen_steps(owner)[-1][1]

    @staticmethod
    def _shell_closed(root):
        """La coque est-elle voulue sans face ouverte ?"""
        return bool(getattr(root, _CLOSED, False))

    @staticmethod
    def _shell_seated(root):
        """La racine est-elle sur sa cale, faute de face ouverte ?"""
        return _SEAT in getattr(getattr(root, "Source", None),
                                "PropertiesList", ())

    @staticmethod
    def _shell_plan_of(root):
        """``{face: épaisseur}`` (0 : ouverte) ; None si une face manque."""
        from engine.pickrepair import split_sub
        link = getattr(root, _FACES, None)
        plan = {}
        for sub, value in zip(link[1] if link else (),
                              getattr(root, _VALUES, ())):
            found = split_sub(sub)
            if found is None or str(sub).startswith("?"):
                return None
            plan[found[1] - 1] = value
        return plan

    def _multi_shell_state(self, owner):
        """Pour la réédition, dans les mots de la création."""
        root = self._shell_root(owner)
        if root is None:
            return None
        plan = ({} if self._shell_seated(root)
                else self._shell_plan_of(root) or {})
        return {**({"closed": True} if self._shell_closed(root) else {}),
                "outward": bool(owner.FreeSolidShelloutward),
                "thickness": float(owner.FreeSolidMultishell),
                "faces": [f for f, value in plan.items() if not value],
                "thicknesses": [{"face": f, "thickness": value}
                                for f, value in plan.items() if value]}

    # ---------- faces et tracé ----------

    @staticmethod
    def _face_sides(shape):
        """Pour chaque face : ``[(arête, face voisine)]``."""
        import Part
        faces = shape.Faces
        table = {}
        for i, face in enumerate(faces):
            table.setdefault(face.hashCode(), []).append(i)
        sides = {i: [] for i in range(len(faces))}
        for edge in shape.Edges:
            if edge.Degenerated:
                continue
            around = {i for face in shape.ancestorsOfType(edge, Part.Face)
                      for i in table.get(face.hashCode(), ())
                      if faces[i].isSame(face)}
            for i in around:
                sides[i] += [(edge, j) for j in around if j != i]
        return sides

    @staticmethod
    def _edge_normals(edge, *faces):
        """``[(point, normales des faces)]`` à trois endroits de l'arête."""
        first, last = edge.FirstParameter, edge.LastParameter
        points = [edge.valueAt(first + (last - first) * step)
                  for step in (0.1, 0.5, 0.9)]
        return [(p, [f.normalAt(*f.Surface.parameter(p)) for f in faces])
                for p in points]

    def _shell_groups(self, shape, own, opened, sides):
        """``[(faces, épaisseur)]`` des faces qui ont la leur, avec celles
        qui les suivent sans angle."""
        from engine.kernel import KernelError
        faces = shape.Faces

        def run(start):
            seen, stack = {start}, [start]
            while stack:
                here = stack.pop()
                for edge, other in sides[here]:
                    if other in seen or other in opened:
                        continue
                    if all(a.dot(b) > _ALIGNED for _, (a, b) in
                           self._edge_normals(edge, faces[here],
                                              faces[other])):
                        seen.add(other)
                        stack.append(other)
            return seen
        try:
            return spread(own, run)
        except ValueError as exc:
            raise KernelError(str(exc))

    def _slab_way(self, shape, group, depth, inward, sides):
        """Comment faire la dalle de ``group`` : ``(façon, marge)``.

        « droite » (la face poussée), « large » (agrandie de la marge, puis
        rognée par la pièce), « suivie » (la surface épaissie) ou
        « autour » (une coque ouverte partout ailleurs)."""
        faces = shape.Faces
        lean, hollow = 0.0, False
        for index in group:
            for edge, other in sides[index]:
                if other in group:
                    continue
                for point, (mine, its) in self._edge_normals(
                        edge, faces[index], faces[other]):
                    cos = min(abs(mine.dot(its)), 1.0)
                    if cos > _SQUARE:
                        lean = max(lean, cos / max(1 - cos * cos,
                                                   1e-9) ** 0.5)
                    hollow = hollow or shape.isInside(
                        point + (mine - its) * 1e-3, 1e-7, True)
        flat = (len(group) == 1
                and faces[group[0]].Surface.TypeId == "Part::GeomPlane")
        if not lean:
            return ("droite" if flat else "suivie"), 0.0
        if flat and inward and not hollow and lean < 4:
            return "large", round(depth * lean * 1.05 + 0.01, 4)
        return "autour", 0.0

    def _shell_layout(self, shape, plan, thickness, outward, reference):
        """Le tracé de la chaîne sur ``shape`` : ``[(faces, profondeur,
        vers l'intérieur ?, à rendre ?, façon, marge)]``."""
        from engine.kernel import KernelError
        sides = self._face_sides(shape)
        opened = {f for f, value in plan.items() if not value}
        own = {f: value for f, value in plan.items() if value}
        groups = self._shell_groups(shape, own, opened, sides)
        if (len(groups) == 1 and len(own) < len(groups[0][0])
                and len(groups[0][0]) + len(opened) == len(shape.Faces)):
            raise KernelError(
                "cette face suit toutes les autres sans angle : elles ont la "
                "même épaisseur. Faites le congé après la coque")
        if abs(reference - thickness) > 1e-9:
            # Partir d'une autre épaisseur : les faces ordinaires ont alors
            # leurs dalles aussi.
            taken = opened.union(*(set(g) for g, _ in groups))
            rest = {f: thickness for f in range(len(shape.Faces))
                    if f not in taken}
            groups += self._shell_groups(shape, rest, opened, sides)
        slabs = []
        for group, value in groups:
            depth = value - reference
            if abs(depth) < 1e-9:
                continue
            inward = (depth > 0) != outward
            slabs.append((group, abs(depth), inward, depth > 0)
                         + self._slab_way(shape, group, abs(depth), inward,
                                          sides))
        return slabs

    @staticmethod
    def _layout_key(shape, plan, slabs, reference):
        """Ce qui, s'il change, demande de refaire la chaîne : les liens de
        FreeCAD suivent les cotes, pas la façon de faire une dalle."""
        import json
        faces = shape.Faces

        def normal(index):
            face = faces[index]
            u0, u1, v0, v1 = face.ParameterRange
            return [round(c, 4) + 0.0 for c in face.normalAt(
                (u0 + u1) / 2, (v0 + v1) / 2)]
        return json.dumps([
            len(faces), sorted(plan.items()), reference,
            [[list(group), depth, inward, back, way, margin,
              normal(group[0]) if way in ("droite", "large") else None]
             for group, depth, inward, back, way, margin in slabs]])

    # ---------- construction ----------

    def _shell_chain(self, base, plan, thickness, outward, reference):
        """Construit la chaîne : ``(dernier objet, objets, tracé)``. En cas
        d'échec, rien ne reste et ``KernelError`` part."""
        from engine.kernel import KernelError
        from engine.pickrepair import same_face
        doc = self._require_doc()
        shape = base.Shape
        slabs = self._shell_layout(shape, plan, thickness, outward, reference)
        key = self._layout_key(shape, plan, slabs, reference)
        parts = []

        def make(type_id, name, **props):
            obj = doc.addObject(type_id, name)
            parts.append(obj)
            self._mark_internal(obj)
            obj.Visibility = False
            for prop, value in props.items():
                setattr(obj, prop, value)
            return done(obj)

        def done(obj):
            obj.recompute()
            made = obj.Shape
            if ("Invalid" in (obj.State or ()) or made.isNull()
                    or not made.isValid()):
                raise KernelError(self._shell_refusal())
            return obj

        def on(current, wanted):
            """Les faces ``wanted`` de la pièce, sur ``current``."""
            if current is base:
                return ["Face{}".format(f + 1) for f in wanted]
            news = current.Shape.Faces
            names = ["Face{}".format(i + 1) for i, new in enumerate(news)
                     if any(same_face(shape.Faces[f], new) for f in wanted)]
            if not names:
                raise KernelError(self._shell_refusal())
            return names

        def slab(current, names, depth, inward, way, margin):
            if way == "autour":
                others = ["Face{}".format(i + 1)
                          for i in range(len(current.Shape.Faces))
                          if "Face{}".format(i + 1) not in names]
                return make("Part::Thickness", "ShellSlab",
                            Faces=(current, others), Join="Intersection",
                            Value=-depth if inward else depth)
            face = make("PartDesign::SubShapeBinder", "ShellFace",
                        Relative=False, Support=[(current, tuple(names))],
                        OffsetJoinType="Intersection", Offset=margin)
            if way == "suivie":
                if len(names) > 1:
                    # Le décalage veut une seule peau, pas des faces.
                    import Surface  # noqa: F401 — enregistre le type
                    face = make("Surface::Sewing", "ShellFace", ShapeList=[
                        (face, tuple("Face{}".format(i + 1) for i in
                                     range(len(face.Shape.Faces))))])
                made = make("Part::Offset", "ShellSlab", Source=face,
                            Fill=True, Join="Intersection",
                            Value=-depth if inward else depth)
                if self._slab_inside(made, current) != inward:
                    made.Value = -made.Value
                    done(made)
                return made
            made = make("Part::Extrusion", "ShellSlab", Base=face,
                        DirMode="Normal", Solid=True, LengthFwd=depth)
            if self._slab_inside(made, current) != inward:
                made.Reversed = True
                done(made)
            if way == "large":
                made = make("Part::MultiCommon", "ShellSlab",
                            Shapes=[made, current])
            return made

        try:
            current, back, off = base, [], []
            for group, depth, inward, returned, way, margin in slabs:
                made = slab(current, on(current, group), depth, inward, way,
                            margin)
                (back if returned else off).append(made)
                if inward:
                    current = make("Part::Cut", "ShellStep", Base=current,
                                   Tool=made, Refine=True)
                else:
                    current = make("Part::MultiFuse", "ShellStep",
                                   Shapes=[current, made], Refine=True)
                if len(current.Shape.Solids) != 1:
                    raise KernelError(self._shell_refusal())
            opened = [f for f, value in plan.items() if not value]
            depth = reference if outward else -reference
            if opened:
                wall = make("Part::Thickness", "ShellWall",
                            Faces=(current, on(current, opened)),
                            Value=depth, Join="Intersection")
            else:
                skin = make("Part::Offset", "ShellSkin", Source=current,
                            Value=depth, Join="Intersection")
                if not self._skin_fits(current.Shape, skin.Shape, depth):
                    raise KernelError(self._shell_refusal())
                outer, inner = ((skin, current) if outward
                                else (current, skin))
                wall = make("Part::Cut", "ShellWall", Base=outer, Tool=inner)
            if back:
                wall = make("Part::MultiFuse", "ShellStep",
                            Shapes=[wall] + back)
            for made in off:
                wall = make("Part::Cut", "ShellStep", Base=wall, Tool=made)
            solid = wall.Shape
            if not solid.Solids or not outward and (
                    solid.Volume >= shape.Volume - 1e-3):
                raise KernelError(self._shell_refusal())
        except Exception as exc:
            self._drop_shell_parts([part.Name for part in parts])
            if isinstance(exc, KernelError):
                raise
            raise KernelError(self._shell_refusal()) from exc
        return wall, parts, key

    @staticmethod
    def _shell_refusal():
        return ("coque : le modeleur ne sait pas donner ces épaisseurs à "
                "cette pièce — essayez une épaisseur plus faible, ou faites "
                "les congés après la coque")

    @staticmethod
    def _skin_fits(piece, skin, depth):
        """La peau décalée de ``depth`` (négatif : vers l'intérieur) est-elle
        juste ? Aucun de ses points n'est plus près de ``piece`` que
        ``depth``, et chaque face de ``piece`` y a son vis-à-vis, sauf là où
        une autre face est plus proche."""
        import Part
        size, slack = abs(depth), 1e-4 * max(1.0, abs(depth))

        def middle(face):
            u0, u1, v0, v1 = face.ParameterRange
            for a, b in ((.5, .5), (.3, .3), (.7, .3), (.3, .7), (.7, .7),
                         (.1, .5), (.9, .5), (.5, .1), (.5, .9)):
                u, v = u0 + (u1 - u0) * a, v0 + (v1 - v0) * b
                if face.isPartOfDomain(u, v):
                    return face.valueAt(u, v), face.normalAt(u, v)
            return None

        around = Part.makeCompound(piece.Faces)
        across = Part.makeCompound(skin.Faces)

        def gap(point, shape):
            return Part.Vertex(point).distToShape(shape)[0]
        points = [vertex.Point for vertex in skin.Vertexes]
        points += [edge.valueAt((edge.FirstParameter + edge.LastParameter)
                                / 2)
                   for edge in skin.Edges if not edge.Degenerated]
        points += [found[0] for found in map(middle, skin.Faces) if found]
        if any(gap(point, around) < size - slack for point in points):
            return False
        for found in map(middle, piece.Faces):
            if found is None:
                continue
            facing = found[0] + found[1] * depth
            if (gap(facing, around) > size - slack
                    and gap(facing, across) > slack):
                return False
        return True

    @staticmethod
    def _slab_inside(slab, piece):
        """La dalle est-elle du côté de la matière ?"""
        inside = slab.Shape.common(piece.Shape).Volume
        return inside > slab.Shape.Volume / 2

    def _drop_shell_parts(self, names):
        doc = self._require_doc()
        for name in reversed(list(names)):
            if doc.getObject(name) is not None:
                doc.removeObject(name)

    def _fill_shell(self, root, base, plan, thickness, outward):
        """Pose sur ``root`` la coque de ``base`` ; l'ancienne chaîne part.
        Un échec la laisse telle quelle."""
        from engine.kernel import KernelError
        # Le modeleur échoue parfois depuis une épaisseur et pas une autre.
        others = sorted({v for v in plan.values() if v} - {thickness})
        made = failure = None
        for reference in [thickness] + others[:1] + others[1:][-1:]:
            try:
                made = self._shell_chain(base, plan, thickness, outward,
                                         reference)
                break
            except KernelError as exc:
                failure = failure or exc
        if made is None:
            raise failure
        wall, parts, key = made
        self._set_shell_source(root, wall, parts)
        setattr(root, _FACES, (base, ["Face{}".format(f + 1) for f in plan]))
        setattr(root, _VALUES, [float(v) for v in plan.values()])
        setattr(root, _LAYOUT, key)
        self._set_shell_closed(root, all(plan.values()))
        if "Invalid" in (root.State or ()) or not root.Shape.isValid():
            raise KernelError(self._shell_refusal())

    def _set_shell_source(self, root, source, parts):
        old = list(getattr(root, _PARTS, ()))
        root.Source = source
        root.recompute()
        setattr(root, _PARTS, [part.Name for part in parts])
        self._drop_shell_parts(old)

    @staticmethod
    def _set_shell_closed(root, closed):
        if _CLOSED not in root.PropertiesList:
            if not closed:
                return
            root.addProperty("App::PropertyBool", _CLOSED, "FreeSolid",
                             "Coque sans face ouverte")
            root.setEditorMode(_CLOSED, 2)
        setattr(root, _CLOSED, closed)

    def _new_shell_root(self):
        root = self._require_doc().addObject("Part::Refine", "MultiShell")
        self._mark_internal(root)
        root.Visibility = False
        for kind, name, text in (
                ("App::PropertyLinkSub", _FACES, "Faces choisies"),
                ("App::PropertyFloatList", _VALUES, "Leur épaisseur"),
                ("App::PropertyStringList", _PARTS, "Objets de la coque"),
                ("App::PropertyString", _LAYOUT, "Tracé de la coque")):
            root.addProperty(kind, name, "FreeSolid", text)
            root.setEditorMode(name, 2)
        return root

    def _unseat_shell(self, owner, root):
        """Ôte la coque de la pièce : elle attend, saine, sur une cale."""
        import Part
        if not self._shell_seated(root):
            seat = self._require_doc().addObject("Part::Feature",
                                                 "MultiShellSeat")
            self._mark_internal(seat)
            seat.addProperty("App::PropertyBool", _SEAT, "FreeSolid",
                             "Cale d'une coque sans face")
            seat.Shape = Part.makeBox(1, 1, 1)
            seat.Visibility = False
            setattr(root, _FACES, None)
            setattr(root, _VALUES, [])
            setattr(root, _LAYOUT, "")
            self._set_shell_source(root, seat, [seat])
        self._set_fillet_types(owner, root, ["Common"])

    def _fit_shell_steps(self, owner, root, outward):
        """Vers l'extérieur, la paroi s'ajoute à la pièce, puis elle seule
        reste."""
        return self._set_fillet_types(
            owner, root, ["Fuse", "Common"] if outward else ["Common"],
            "Coque — ajout")

    def _build_multi_shell(self, base, plan, thickness, outward,
                           instead=None):
        """La coque, posée après la barre du corps actif, sur ``base`` — à
        la place de la coque ordinaire ``instead``, si elle est donnée."""
        from engine.kernel import KernelError
        body = self._require_body()
        doc = self._require_doc()
        root = self._new_shell_root()
        owner = None
        try:
            self._fill_shell(root, base, plan, thickness, outward)
            owner = body.newObject("PartDesign::Boolean", "Boolean")
            owner.Type = "Common"
            self._set_boolean_tools(owner, [self._fillet_tool(root)])
            self._stamp(owner, multishell=float(thickness),
                        shelloutward=int(outward))
            owner.Label = self._t("Coque")
            if instead is not None:
                self._relink_chain(body, [instead], base)
                doc.removeObject(instead.Name)
            self._fit_shell_steps(owner, root, outward)
            self._recompute()
            self._check_multi_fillet(owner, root)
        except KernelError:
            # Sous une transaction, son abandon rend la pièce ; sans elle
            # (appel direct), on range ici.
            if not getattr(self, "_previewing", False) and instead is None:
                if owner is not None:
                    self.delete_feature(owner.Name)
                else:
                    parts = list(getattr(root, _PARTS, ()))
                    doc.removeObject(root.Name)
                    self._drop_shell_parts(parts)
                    self._recompute()
            raise
        return owner

    def _shell_plan(self, shape, faces, thickness, thicknesses,
                    closed=False):
        """``({face: épaisseur}, commune)`` de ce qui est choisi ;
        ``closed`` : sans face ouverte."""
        from engine.kernel import KernelError, parse_user_number
        try:
            common = thickness_number(thickness, parse_user_number)
            own = thickness_by_face(thicknesses or (), parse_user_number)
        except ValueError as exc:
            raise KernelError(str(exc))
        opened = ([] if closed
                  else list(dict.fromkeys(int(f) for f in faces or ())))
        if not opened and not closed:
            raise KernelError("coque : cliquez au moins une face à ouvrir")
        for face in opened + list(own):
            if not 0 <= face < len(shape.Faces):
                raise KernelError("face inconnue : {}".format(face))
        if set(opened) & set(own):
            raise KernelError("une face ouverte n'a pas d'épaisseur")
        plan = {face: 0.0 for face in opened}
        plan.update((face, value) for face, value in own.items()
                    if abs(value - common) > 1e-9
                    or "f{}".format(face) in self._kept_apart)
        return plan, common

    def _add_multi_shell(self, faces, thickness, thicknesses, outward,
                         closed=False):
        """``add_thickness`` avec des épaisseurs par face, ou fermée. None
        quand elles reviennent toutes à la commune et qu'une face s'ouvre :
        une coque ordinaire suffit."""
        from engine.kernel import KernelError
        base = getattr(self._require_body(), "Tip", None)
        if base is None:
            raise KernelError("pas de solide à habiller")
        plan, common = self._shell_plan(base.Shape, faces, thickness,
                                        thicknesses, closed)
        if not closed and not any(plan.values()):
            return None
        self._build_multi_shell(base, plan, common, bool(outward))
        return self.get_tree()

    # ---------- réédition ----------

    _SHELL_KEYS = ("thickness", "thicknesses", "faces", "outward", "closed")

    def _edited_shell(self, values, state):
        """L'état ``state`` une fois ``values`` posées. Des faces à ouvrir
        re-choisies ôtent leur épaisseur à celles qui s'ouvrent."""
        from engine.kernel import KernelError
        for key in values:
            if key not in self._SHELL_KEYS:
                raise KernelError("propriété non éditable : {}".format(key))
        merged = {**state, **values}
        if not isinstance(merged.get("closed", False), bool):
            raise KernelError("coque fermée : booléen attendu")
        if values.get("faces") and not values.get("closed"):
            merged["closed"] = False  # une face s'ouvre
        merged["closed"] = merged.get("closed", False)
        if "faces" in values and "thicknesses" not in values:
            merged["thicknesses"] = [
                item for item in state["thicknesses"]
                if item["face"] not in (values["faces"] or ())]
        return merged

    def _set_multi_shell_params(self, owner, values):
        """``set_params`` : ce qui n'est pas donné reste."""
        from engine.kernel import KernelError
        state = self._multi_shell_state(owner)
        if state is None:
            raise KernelError("coque incomplète — la forme est absente")
        wanted = self._edited_shell(values, state)
        root = self._shell_root(owner)
        seated = self._shell_seated(root)
        missing = self._missing_faces(owner)
        everything = self._lost_all(owner)
        # Re-choisies, les faces perdues sont oubliées.
        still = [(face, value) for face, value in missing
                 if ("thicknesses" if value else "faces") not in values
                 and (value or not wanted["closed"])]
        outward = bool(wanted["outward"])
        base = self._frozen_steps(owner)[0][0].BaseFeature
        if seated and "faces" not in values and not wanted["closed"]:
            raise KernelError("coque : cliquez au moins une face à ouvrir")
        plan, common = self._shell_plan(base.Shape, wanted["faces"],
                                        wanted["thickness"],
                                        wanted["thicknesses"],
                                        wanted["closed"])
        before = ({f: v for f, v in (self._shell_plan_of(root) or {}).items()},
                  state["thickness"], state["outward"])

        def put(plan, common, outward, lost, all_lost):
            self._fill_shell(root, base, plan, common, outward)
            owner.FreeSolidMultishell = common
            owner.FreeSolidShelloutward = int(outward)
            self._set_missing_faces(owner, lost, all_lost)
            self._fit_shell_steps(owner, root, outward)
            self._recompute()
            self._check_multi_fillet(owner, root)
        try:
            put(plan, common, outward, still, False)
        except KernelError as exc:
            try:
                if seated:
                    self._set_missing_faces(owner, missing, everything)
                    self._unseat_shell(owner, root)
                    owner.FreeSolidMultishell = before[1]
                    owner.FreeSolidShelloutward = int(before[2])
                    self._recompute()
                else:
                    put(*before, missing, everything)
            except KernelError:
                pass  # l'état d'avant était sain : ne pas masquer exc
            raise KernelError(
                "{} — la pièce n'a pas été modifiée".format(exc))
        return self.get_tree()

    def _split_shell(self, obj, values):
        """Une coque ordinaire à qui l'on donne des épaisseurs par face, ou
        que l'on ferme : elle laisse sa place à une coque à plusieurs
        épaisseurs. None quand toutes reviennent à la commune."""
        from engine.kernel import KernelError
        if any(path == "Value" for path, _ in obj.ExpressionEngine or ()):
            common = None  # une équation : refusée, pas remplacée en silence
        else:
            common = float(obj.Value)
        wanted = self._edited_shell(values, {
            "thickness": common, "outward": not obj.Reversed,
            "faces": self._base_face_ids(obj) or [], "thicknesses": []})
        if not wanted["thicknesses"] and not wanted["closed"]:
            return None
        base = self._pick_base(obj)
        if base is None:
            raise KernelError("pas de solide à habiller")
        plan, common = self._shell_plan(base.Shape, wanted["faces"],
                                        wanted["thickness"],
                                        wanted["thicknesses"],
                                        wanted["closed"])
        if not wanted["closed"] and not any(plan.values()):
            return None
        return self._replace_feature(obj, lambda: self._build_multi_shell(
            base, plan, common, bool(wanted["outward"]), instead=obj))

    # ---------- suivi de la pièce ----------

    def _note_picks(self):
        """Avec les autres habillages : les faces de chaque coque à
        plusieurs épaisseurs valide."""
        super()._note_picks()
        if self._doc is None or self._assembly:
            return
        if self._shell_doc != self._doc_key():
            self._shell_picks, self._shell_doc = {}, self._doc_key()
        for owner in self._multi_shells():
            root = self._shell_root(owner)
            link = getattr(root, _FACES, None)
            if not link or self._shell_broken(root):
                continue
            shape = link[0].Shape
            plan = self._shell_plan_of(root)
            if shape.isNull() or not plan:
                continue
            key = (shape.hashCode(), plan)
            if self._shell_picks.get(owner.Name, (None,))[0] == key:
                continue
            faces = shape.Faces
            self._shell_picks[owner.Name] = (
                key, len(faces), [(faces[f], v) for f, v in plan.items()
                                  if 0 <= f < len(faces)], dict(plan))

    def _shell_broken(self, root):
        """Une étape de la chaîne a-t-elle échoué, ou perdu sa face ?"""
        doc = self._require_doc()
        chain = [doc.getObject(name) for name in getattr(root, _PARTS, ())]
        if any(part is None or "Invalid" in (part.State or ())
               for part in chain + [root]):
            return True
        for part in chain:
            links = (getattr(part, "Support", None) or ()
                     if part.TypeId == "PartDesign::SubShapeBinder"
                     else [part.Faces] if part.TypeId == "Part::Thickness"
                     else ())
            if any(str(sub).startswith("?") for link in links
                   for sub in link[1]):
                return True
        return (not self._shell_seated(root)
                and self._shell_plan_of(root) is None)

    def _missing_faces(self, owner):
        """Les faces perdues : ``[(face, épaisseur)]``."""
        return list(zip((shape for _, shape in self._lost_elements(owner)),
                        getattr(owner, _LOST_VALUES, ())))

    def _set_missing_faces(self, owner, missing, everything=False):
        """Retient les faces perdues, avec leur épaisseur ; ``everything`` :
        plus aucune n'est ouverte, la pièce se passe de la coque."""
        self._set_lost(owner, [("Face", face) for face, _ in missing],
                       everything)
        if _LOST_VALUES not in owner.PropertiesList:
            if not missing:
                return
            owner.addProperty("App::PropertyFloatList", _LOST_VALUES,
                              "FreeSolid", "Épaisseurs des faces disparues")
            owner.setEditorMode(_LOST_VALUES, 2)
        setattr(owner, _LOST_VALUES, [float(v) for _, v in missing])

    def _sort_faces(self, picks, shape):
        """``({face: épaisseur} sur shape, retrouvées, perdues)``."""
        from engine.pickrepair import match_pick
        plan, kept, lost = {}, [], []
        # Les faces ouvertes d'abord : elles gagnent sur une épaisseur.
        for face, value in sorted(picks, key=lambda pick: bool(pick[1])):
            found = match_pick(("Face", face), shape, self._picks_exact)
            (kept if found else lost).append((face, value))
            for name in found:
                plan.setdefault(int(name[4:]) - 1, value)
        return plan, kept, lost

    def _found_faces(self, owner, shape, same_base):
        """``_sort_faces`` des faces retenues ; par leur numéro quand seules
        les cotes de la pièce ont changé."""
        noted = (self._shell_picks or {}).get(owner.Name)
        if noted is None or self._shell_doc != self._doc_key():
            return None
        _key, count, picks, numbers = noted
        plan, kept, lost = self._sort_faces(picks, shape)
        if (lost and same_base and len(shape.Faces) == count
                and not self._picks_exact):
            return dict(numbers), picks, []
        return plan, kept, lost

    def _carry_fillet_edges(self, part, old, new):
        """Un travail sur le corps mène la pièce de ``old`` à ``new`` : les
        faces retenues des coques d'après y vont aussi."""
        from engine.pickrepair import match_pick
        super()._carry_fillet_edges(part, old, new)
        if (not self._shell_picks or self._shell_doc != self._doc_key()
                or old.isNull() or new.isNull()
                or len(old.Faces) != len(new.Faces)):
            return
        group = list(part.getParentGeoFeatureGroup().Group)
        for owner in group[group.index(part) + 1:]:
            noted = self._shell_picks.get(owner.Name)
            if noted is None:
                continue
            _key, count, picks, numbers = noted
            carried = []
            for face, value in picks:
                names = match_pick(("Face", face), old)
                carried.append((new.Faces[int(names[0][4:]) - 1]
                                if names else face, value))
            self._shell_picks[owner.Name] = (None, count, carried, numbers)

    def _refresh_multi_shells(self):
        """Chaque coque part de la fonction juste avant la sienne, et sa
        chaîne se refait quand elle ne convient plus. Vrai si quelque chose
        a changé (à recalculer)."""
        changed = False
        for owner in self._multi_shells():
            steps = self._frozen_steps(owner)
            root = steps[-1][1]
            base = getattr(steps[0][0], "BaseFeature", None)
            shape = getattr(base, "Shape", None)
            if (root is None or shape is None or shape.isNull()
                    or "Invalid" in (base.State or ())):
                continue
            try:
                if self._reseat_shell(owner, root, base):
                    changed = True
                elif (not self._shell_seated(root)
                      and not self._is_disabled(owner)
                      and "Invalid" not in (owner.State or ())):
                    self._check_multi_fillet(owner, root)
            except Exception as exc:  # noqa: BLE001
                self._frozen_fail(owner, exc)
        return changed

    def _shell_outdated(self, owner, root, base):
        """La chaîne ne convient-elle plus à ``base`` ? Vérifié une fois par
        forme de la pièce."""
        import json
        link = getattr(root, _FACES, None)
        if not link or link[0] is not base or self._shell_broken(root):
            return True
        seen = self.__dict__.setdefault("_shell_checked", {})
        stamp = (self._doc_key(), base.Shape.hashCode(),
                 getattr(root, _LAYOUT))
        if seen.get(owner.Name) == stamp:
            return False
        plan = self._shell_plan_of(root)
        reference = json.loads(getattr(root, _LAYOUT))[2]
        slabs = self._shell_layout(
            base.Shape, plan, float(owner.FreeSolidMultishell),
            bool(owner.FreeSolidShelloutward), reference)
        if self._layout_key(base.Shape, plan, slabs,
                            reference) != getattr(root, _LAYOUT):
            return True
        if self._shell_closed(root) and not self._closed_fits(root):
            return True
        seen[owner.Name] = stamp
        return False

    def _closed_fits(self, root):
        """Une cote a changé : la peau d'une coque fermée est-elle encore
        juste ?"""
        doc = self._require_doc()
        skin = next(part for part in map(doc.getObject, getattr(root, _PARTS))
                    if part.TypeId == "Part::Offset" and not part.Fill)
        return self._skin_fits(skin.Source.Shape, skin.Shape,
                               float(skin.Value))

    def _reseat_shell(self, owner, root, base):
        """Refait une coque dont la base a changé, et lui rend les faces
        perdues qui reviennent. Vrai si elle a changé."""
        from engine.kernel import KernelError
        disabled = self._is_disabled(owner)
        seated = self._shell_seated(root)
        missing = self._missing_faces(owner)
        moved = not seated and self._shell_outdated(owner, root, base)
        if not (moved or missing):
            return False
        noted = (self._shell_picks or {}).get(owner.Name)
        back, found, still = self._sort_faces(missing, base.Shape)
        plan, kept, lost = {}, [], []
        link = getattr(root, _FACES, None)
        same = bool(link) and link[0] is base
        closed = self._shell_closed(root)
        if moved:
            linked = self._shell_plan_of(root) if same else None
            if closed and not getattr(root, _VALUES, ()):
                pass  # aucune face choisie : rien à retrouver
            elif linked and max(linked) < len(base.Shape.Faces):
                # Les liens tiennent : seule la façon de faire a changé.
                plan = linked
                kept = [(base.Shape.Faces[f], v) for f, v in plan.items()]
            else:
                sorted_faces = self._found_faces(owner, base.Shape, same)
                if sorted_faces is None or (
                        sorted_faces[2] and self._picks_strict
                        and not disabled):
                    raise KernelError(
                        "Une face qu'elle utilisait a disparu. Rééditez la "
                        "fonction pour choisir de nouveau ses faces.")
                plan, kept, lost = sorted_faces
        elif not found:
            return False
        elif not seated:
            plan = self._shell_plan_of(root)
            kept = [(base.Shape.Faces[f], v) for f, v in plan.items()]
        for face, value in back.items():
            plan.setdefault(face, value)
        # Fermée, elle tient sans face ouverte.
        opened = closed or any(not value for value in plan.values())
        if seated and not opened:
            return False
        if opened:
            try:
                self._fill_shell(root, base, plan,
                                 float(owner.FreeSolidMultishell),
                                 bool(owner.FreeSolidShelloutward))
                self._fit_shell_steps(owner, root,
                                      bool(owner.FreeSolidShelloutward))
            except KernelError:
                if not disabled:
                    raise
                opened = False  # elle attend sur sa cale qu'on la rende
        if not opened:
            lost, kept, found = kept + found + lost, [], []
            self._unseat_shell(owner, root)
        if moved:
            self._follow_elements(owner, "thicknesses", "f", noted,
                                  lambda picks: self._sort_faces(
                                      picks, base.Shape)[0], plan)
        # Désactivée, elle le reste : elle dira ce qu'elle a perdu ensuite.
        self._set_missing_faces(owner, lost + still,
                                not opened and not disabled)
        self._shell_picks[owner.Name] = (
            None, len(base.Shape.Faces), kept + found, dict(plan))
        owner.touch()
        return True

    def _scope_before_delete(self, obj):
        """Ce qui part avec une coque à plusieurs épaisseurs : ses corps
        outils, sa racine, puis sa chaîne."""
        doomed = [obj] + (list(obj.Group)
                          if obj.TypeId == "PartDesign::Body" else [])
        parts = []
        for owner in doomed:
            if not self._is_multi_shell(owner):
                continue
            steps = self._frozen_steps(owner)
            parts += [tool.Name for step, _ in steps
                      for tool in self._boolean_tools(step)]
            root = steps[-1][1]
            if root is not None:
                parts += [root.Name] + list(getattr(root, _PARTS, ()))[::-1]
        return super()._scope_before_delete(obj) + parts
