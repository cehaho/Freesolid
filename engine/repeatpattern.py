"""Répéter une répétition : une répétition ou une symétrie existante prise
comme fonction source, comme dans les modeleurs courants.

FreeCAD ne transforme que des fonctions additives ou soustractives
(« Only additive and subtractive features can be transformed ») : une
répétition lui est refusée comme source. Entre les deux se range donc une
étape cachée par fonction répétée (``TOOL_TYPES``), juste avant la nouvelle
répétition. Elle laisse la pièce telle quelle (sa forme est celle de la
fonction d'avant) et porte comme outil toutes les occurrences de la source,
l'original compris. La nouvelle répétition la transforme comme un bossage
ou un enlèvement : direction, plan, occurrences sautées et corps creusés
marchent sans rien savoir d'elle.

La source peut elle-même répéter une répétition, ou être une répétition
pilotée par esquisse, par table ou par une courbe. L'étape suit sa source
à chaque reconstruction (``_refresh_repeat_tools``). Tout est en objets FreeCAD
standard : le fichier s'ouvre dans FreeCAD, où les copies gardent la forme
du dernier calcul, comme une nervure.

Les imports FreeCAD restent dans les méthodes ; ``apart`` est testée en CI.
"""

import json

#: L'étape cachée, selon que la fonction répétée ajoute ou enlève.
TOOL_TYPES = {True: "PartDesign::FeatureAdditivePython",
              False: "PartDesign::FeatureSubtractivePython"}

#: Lien d'une étape cachée vers la répétition qu'elle reprend. Un vrai lien :
#: réordonner, désactiver, parents et enfants le suivent.
SOURCE = "FreeSolidRepeats"
#: Rang, dans cette répétition, de la fonction dont elle porte les copies.
RANK = "FreeSolidRepeatsRank"
#: Empreinte de ce dont dépend l'outil.
SIGNATURE = "FreeSolidRepeatsSig"


def apart(boxes, gap=1e-6):
    """Vrai quand aucune des boîtes ``(xmin, ymin, zmin, xmax, ymax,
    zmax)`` n'en touche une autre."""
    boxes = sorted(boxes)
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if b[0] > a[3] + gap:
                break  # triées par xmin : les suivantes sont plus loin
            if all(b[k] <= a[k + 3] + gap and a[k] <= b[k + 3] + gap
                   for k in (1, 2)):
                return False
    return True


class RepeatPatternMixin:
    """Une répétition ou une symétrie comme fonction répétée."""

    # ---------- ce qu'une répétition répète ----------

    @staticmethod
    def _is_repeat_tool(obj):
        """Une étape cachée qui porte les copies d'une répétition."""
        return SOURCE in getattr(obj, "PropertiesList", ())

    def _repeats_features(self, obj):
        """Une répétition de fonctions (linéaire, circulaire, symétrie,
        pilotée par esquisse ou par table), qui se répète à son tour."""
        return (self._is_feature_pattern(obj)
                or bool(getattr(obj, "FreeSolidSpatspec", "")))

    def _repeat_source(self, obj):
        """La fonction que ``obj`` représente : derrière une étape cachée,
        la répétition qu'elle reprend (None si elle n'existe plus)."""
        return getattr(obj, SOURCE) if self._is_repeat_tool(obj) else obj

    def _repeat_sources(self, pattern):
        """Les fonctions que ``pattern`` répète, telles qu'on les a
        choisies : une répétition à la place de ses étapes cachées."""
        if self._is_feature_pattern(pattern):
            members = [self._repeat_source(o)
                       for o in pattern.Originals or ()]
        else:
            from engine.sketchpattern import parse_spec
            doc = self._require_doc()
            members = [doc.getObject(name) for name in parse_spec(
                pattern.FreeSolidSpatspec)[1]]
        out = []
        for obj in members:
            if obj is not None and obj not in out:
                out.append(obj)
        return out

    def _repeat_leaves(self, obj):
        """Les fonctions de matière au bout de ``obj``, avec les
        répétitions à traverser : ``[(fonction, [répétition…])]``, la plus
        proche de la fonction d'abord."""
        if not self._repeats_features(obj):
            return [(obj, [])]
        return [(leaf, path + [obj]) for source in self._repeat_sources(obj)
                for leaf, path in self._repeat_leaves(source)]

    def _repeat_placements(self, pattern):
        """Placements des occurrences de ``pattern``, l'original d'abord,
        dans le repère de son corps (voir ``_occurrences``)."""
        if self._is_feature_pattern(pattern):
            return self._occurrences(pattern)
        import FreeCAD as App
        from engine.sketchpattern import parse_spec
        spec = pattern.FreeSolidSpatspec
        base = self._frozen_steps(pattern)[0][0].BaseFeature
        return [("move", App.Placement())] + [
            ("move", move) for move in self._sketch_pattern_moves(
                spec, self._sketch_pattern_tools(parse_spec(spec)[1]),
                base.Shape)]

    @staticmethod
    def _at_occurrence(shape, item):
        """Une copie de ``shape`` à l'occurrence ``item``."""
        if item[0] == "mirror":
            return shape.mirror(item[1], item[2])
        copy = shape.copy()
        copy.Placement = item[1].multiply(copy.Placement)
        return copy

    @staticmethod
    def _leaf_adds(leaf):
        """Vrai si la fonction de matière en ajoute ; refus sinon."""
        from engine.bodyscope import is_subtractive_type
        return not is_subtractive_type(leaf.TypeId)

    def _leaf_shape(self, leaf, reach=0.0):
        """La matière que ``leaf`` ajoute ou enlève, dans le repère de son
        corps. ``reach`` : prolongée « à travers tout »."""
        from engine.kernel import KernelError
        tool = getattr(leaf, "AddSubShape", None)
        if (not leaf.isDerivedFrom("PartDesign::FeatureAddSub")
                or tool is None or tool.isNull() or not tool.Solids):
            raise KernelError("« {} » n'a pas de forme à recopier"
                              .format(leaf.Label))
        shape = tool.copy()
        shape.Placement = leaf.Placement.multiply(shape.Placement)
        return self._through_extended(leaf, shape, reach) if reach else shape

    def _leaf_copies(self, leaf, path, reach=0.0):
        """Toutes les copies de ``leaf`` au bout des répétitions
        ``path``."""
        shapes = [self._leaf_shape(leaf, reach)]
        for pattern in path:
            items = self._repeat_placements(pattern)
            shapes = [self._at_occurrence(shape, item)
                      for item in items for shape in shapes]
        return shapes

    @staticmethod
    def _one_tool(shapes):
        """Un seul outil de plusieurs copies : fondues si elles se
        touchent, un booléen se trompe sur des solides qui se
        chevauchent dans le même outil."""
        import Part
        solids = [solid for shape in shapes for solid in shape.Solids]
        if len(solids) == 1:
            return solids[0]
        boxes = [(b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)
                 for b in (solid.BoundBox for solid in solids)]
        if apart(boxes):
            return Part.makeCompound(solids)
        return solids[0].multiFuse(solids[1:])

    def _repeated_shapes(self, obj):
        """``[(outil, ajout ?)]`` de ``obj``, dans le repère de son corps :
        sa matière, ou pour une répétition toutes ses occurrences."""
        return [(self._one_tool(self._leaf_copies(leaf, path)),
                 self._leaf_adds(leaf))
                for leaf, path in self._repeat_leaves(obj)]

    # ---------- les étapes cachées ----------

    def _repeat_tool_leaf(self, tool):
        """``(fonction, [répétition…])`` dont ``tool`` porte les copies ;
        refus si sa source n'existe plus."""
        from engine.kernel import KernelError
        source = self._repeat_source(tool)
        leaves = self._repeat_leaves(source) if source is not None else []
        rank = int(getattr(tool, RANK))
        if rank >= len(leaves):
            raise KernelError("la répétition qu'elle répète n'existe plus")
        return leaves[rank]

    def _repeat_tool_shapes(self, tool, reach=0.0):
        """Les copies que porte ``tool``, une par une."""
        return self._leaf_copies(*self._repeat_tool_leaf(tool), reach)

    def _repeat_tool_signature(self, tool):
        """Empreinte de l'outil : la matière répétée, les placements, le
        repère de l'étape."""
        leaf, path = self._repeat_tool_leaf(tool)
        shape = self._leaf_shape(leaf)
        data = [sorted([round(face.Area, 6)] + [
            round(c, 6) for c in face.CenterOfMass] for face in shape.Faces)]
        for pattern in path:
            for item in self._repeat_placements(pattern):
                data.append([round(v, 9) for v in (
                    item[1].Matrix.A if item[0] == "move"
                    else (*item[1], *item[2]))])
        data.append([round(v, 9) for v in tool.Placement.Matrix.A])
        return json.dumps(data)

    def _fill_repeat_tool(self, tool):
        """Met ``tool`` à jour : la forme de la fonction d'avant, et les
        copies de sa source. Vrai si l'une a changé."""
        base = tool.BaseFeature
        changed = False
        if (base is not None and not base.Shape.isNull()
                and self._put_shape(tool, base.Shape, False)):
            changed = True
        signature = self._repeat_tool_signature(tool)
        if getattr(tool, SIGNATURE, "") != signature:
            shape = self._one_tool(self._repeat_tool_shapes(tool))
            # ``AddSubShape`` est dans le repère de sa fonction.
            shape.Placement = tool.Placement.inverse().multiply(
                shape.Placement)
            tool.AddSubShape = shape
            self._stamp_text(tool, SIGNATURE, signature)
            changed = True
        return changed

    def _new_repeat_tool(self, body, source, rank, adds, after):
        """Une étape cachée posée juste après ``after`` ; la pointe du
        corps est laissée sur elle."""
        body.Tip = after
        tool = self._new_thin_helper(body, TOOL_TYPES[adds], "RepeatTool",
                                     "Copies répétées")
        tool.BaseFeature = after
        tool.addProperty("App::PropertyLink", SOURCE, "FreeSolid",
                         "Répétition reprise")
        setattr(tool, SOURCE, source)
        tool.addProperty("App::PropertyInteger", RANK, "FreeSolid",
                         "Rang de la fonction dans cette répétition")
        setattr(tool, RANK, rank)
        tool.Visibility = False
        body.Tip = tool
        return tool

    def _new_repeat_tools(self, body, sources, after):
        """Ce qu'une répétition prend pour ``Originals`` : les fonctions
        ``sources``, une répétition remplacée par ses étapes cachées,
        posées à la suite de ``after``. Rend ``(originaux, étapes)``."""
        originals, tools = [], []
        for source in sources:
            if not self._repeats_features(source):
                originals.append(source)
                continue
            for rank, (leaf, _) in enumerate(self._repeat_leaves(source)):
                tool = self._new_repeat_tool(
                    body, source, rank, self._leaf_adds(leaf), after)
                after = tool
                originals.append(tool)
                tools.append(tool)
                self._fill_repeat_tool(tool)
        return originals, tools

    def _repeat_tools_of(self, pattern):
        """Les étapes cachées de ``pattern``, dans l'ordre du corps."""
        body = pattern.getParentGeoFeatureGroup()
        return [o for o in getattr(body, "Group", None) or ()
                if self._is_repeat_tool(o)
                and getattr(o, "FreeSolidThinOwner", "") == pattern.Name]

    def _pattern_base(self, pattern):
        """La fonction d'avant une répétition, sous ses étapes cachées."""
        base = getattr(pattern, "BaseFeature", None)
        while base is not None and self._is_repeat_tool(base):
            base = base.BaseFeature
        return base

    def _relay_originals(self, pattern, sources):
        """Ce que ``pattern`` prend pour ``Originals`` quand il répète
        ``sources`` : ses étapes cachées déjà bonnes resservent, celles qui
        manquent se posent juste avant lui. Celles de trop partent à la
        reconstruction (``_refresh_repeat_tools``)."""
        body = pattern.getParentGeoFeatureGroup()
        have = {(self._repeat_source(tool), int(getattr(tool, RANK)),
                 tool.TypeId): tool for tool in self._repeat_tools_of(pattern)
                if self._repeat_source(tool) is not None}
        tip, originals, fresh = body.Tip, [], []
        try:
            for source in sources:
                if not self._repeats_features(source):
                    originals.append(source)
                    continue
                for rank, (leaf, _) in enumerate(
                        self._repeat_leaves(source)):
                    adds = self._leaf_adds(leaf)
                    tool = have.get((source, rank, TOOL_TYPES[adds]))
                    if tool is None:
                        tool = self._new_repeat_tool(
                            body, source, rank, adds, pattern.BaseFeature)
                        pattern.BaseFeature = tool
                        self._own_thin_helpers(pattern, [tool])
                        tool.Suppressed = bool(pattern.Suppressed)
                        self._fill_repeat_tool(tool)
                        fresh.append(tool)
                    originals.append(tool)
        finally:
            body.Tip = tip
        return originals

    def _refresh_repeat_tools(self):
        """Les étapes cachées suivent leur source : ses fonctions, ses
        occurrences, et la pièce d'avant. Vrai si l'une a changé."""
        if self._assembly:
            return False
        changed = False
        for body in self._history_bodies():
            group = list(body.Group)
            tools = [o for o in group if self._is_repeat_tool(o)]
            if not tools:
                continue
            for pattern in group:
                if (not self._is_feature_pattern(pattern)
                        or not self._repeat_tools_of(pattern)):
                    continue
                try:
                    changed = self._sync_repeat_tools(pattern) or changed
                except Exception as exc:  # noqa: BLE001
                    self._frozen_fail(pattern, exc)
        return changed

    def _sync_repeat_tools(self, pattern):
        from engine.kernel import KernelError
        # Une source effacée, ou vidée de ce qu'elle répétait.
        if any(o is None or not self._repeat_leaves(o)
               for o in map(self._repeat_source, pattern.Originals)):
            raise KernelError("la répétition qu'elle répète n'existe plus")
        changed = False
        originals = self._relay_originals(
            pattern, self._repeat_sources(pattern))
        if list(pattern.Originals) != originals:
            pattern.Originals = originals
            changed = True
        body = pattern.getParentGeoFeatureGroup()
        for tool in self._repeat_tools_of(pattern):
            if tool not in originals:
                self._relink_chain(body, [tool], tool.BaseFeature)
                self._require_doc().removeObject(tool.Name)
                changed = True
            elif not self._is_disabled(tool):
                changed = self._fill_repeat_tool(tool) or changed
        return changed
