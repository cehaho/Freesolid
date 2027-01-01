"""Répétition d'un ou plusieurs composants : linéaire ou autour d'un axe.

Les copies sont des composants comme les autres (``App::Link``), fixés au
bâti pour le solveur : une contrainte posée sur une copie amène l'autre
pièce. Un objet caché garde la définition ; après chaque résolution, les
copies reprennent leur place par rapport à la pièce d'origine et à l'axe.

``Source`` est la première pièce répétée, ``MoreSources`` les suivantes
(absente des fichiers d'avant) ; ``Copies`` range les copies pièce par
pièce, dans le même ordre.

Mixin de ``Kernel``. Pas d'import FreeCAD au niveau du module.
"""

import json
import math

#: Marque une répétition ; porte sa définition en JSON.
PATTERN_PROP = "FreeSolidComponentPattern"
KINDS = ("linear", "circular")
#: Garde-fou : chaque occurrence est un objet du document.
MAX_COUNT = 500


def is_component_pattern(obj):
    """Vrai pour une répétition ; un lien répond des propriétés de ce qu'il
    vise, d'où le type d'abord."""
    return obj.TypeId == "App::FeaturePython" and hasattr(obj, PATTERN_PROP)


def pattern_ranks(count, skip=()):
    """Les rangs des copies : 1 à ``count`` - 1, sans ceux ôtés."""
    gone = set(skip)
    return [i for i in range(1, count) if i not in gone]


def circular_step(count, angle):
    """Angle entre deux occurrences : un tour complet se partage en
    ``count``, un arc va de la première à la dernière."""
    if abs(abs(angle) - 360.0) < 1e-9:
        return angle / count
    return angle / (count - 1)


class ComponentPatternMixin:

    # -- lecture ----------------------------------------------------------

    @staticmethod
    def _component_patterns(doc):
        return [o for o in doc.Objects if is_component_pattern(o)]

    def _pattern_of_copy(self, link):
        """La répétition dont ``link`` est une copie, ou None."""
        return next((p for p in self._component_patterns(link.Document)
                     if link in p.Copies), None)

    @staticmethod
    def _read_pattern(pattern):
        """``(définition, [(pièce d'origine, rangs ôtés, copies)])``."""
        spec = json.loads(getattr(pattern, PATTERN_PROP))
        sources = [pattern.Source] + list(
            getattr(pattern, "MoreSources", ()))
        skips = [spec["skip"]] + spec.get("more_skip", [])
        copies, sets = list(pattern.Copies), []
        for source, skip in zip(sources, skips):
            size = len(pattern_ranks(spec["count"], skip))
            sets.append((source, skip, copies[:size]))
            copies = copies[size:]
        return spec, sets

    @staticmethod
    def _write_pattern(pattern, spec, sets):
        """Range pièces, rangs ôtés et copies ; sans pièce, la répétition
        disparaît."""
        if not sets:
            pattern.Document.removeObject(pattern.Name)
            return
        spec = dict(spec, skip=sets[0][1],
                    more_skip=[skip for _s, skip, _c in sets[1:]])
        if len(sets) > 1 and not hasattr(pattern, "MoreSources"):
            pattern.addProperty("App::PropertyLinkListGlobal", "MoreSources",
                                "FreeSolid")
        setattr(pattern, PATTERN_PROP, json.dumps(spec))
        pattern.Source = sets[0][0]
        if hasattr(pattern, "MoreSources"):
            pattern.MoreSources = [source for source, _k, _c in sets[1:]]
        pattern.Copies = [c for _s, _k, copies in sets for c in copies]

    def _pattern_label(self, sources):
        names = [source.Label for source in sources]
        if len(names) > 3:
            names = names[:3] + ["…"]
        return self._t("Répétition — {}").format(", ".join(names))

    def _pattern_copies(self, doc):
        """Noms de toutes les copies."""
        return {c.Name for p in self._component_patterns(doc)
                for c in p.Copies}

    def _refuse_copy(self, link):
        from engine.kernel import KernelError
        if self._pattern_of_copy(link) is not None:
            raise KernelError(
                "« {} » est une copie : elle suit la pièce d'origine".format(
                    link.Label))

    @staticmethod
    def _component_axis(link, sub):
        """``(point, direction)`` dans l'assemblage : arête droite ou
        circulaire, face ronde, normale d'une face plane. None sinon."""
        import Part
        element = Part.getShape(link).getElement(str(sub))
        if element.ShapeType == "Edge":
            curve = element.Curve
            if curve.TypeId in ("Part::GeomLine", "Part::GeomLineSegment"):
                first, last = (element.valueAt(p)
                               for p in element.ParameterRange)
                return first, (last - first).normalize()
            if hasattr(curve, "Axis") and hasattr(curve, "Center"):
                return curve.Center, curve.Axis
        elif element.ShapeType == "Face":
            surface = element.Surface
            if surface.TypeId == "Part::GeomPlane":
                return element.CenterOfMass, element.normalAt(0, 0)
            if hasattr(surface, "Axis"):
                return surface.Center, surface.Axis
        return None

    @staticmethod
    def _pattern_axis_ref(pattern):
        """``(composant, sous-élément)`` ou ``(None, None)``."""
        ref = pattern.Axis
        if not ref or ref[0] is None:
            return None, None
        return ref[0], (str(ref[1][0]) if ref[1] else "")

    def _pattern_axis(self, pattern):
        """L'axe d'une répétition ; None s'il est perdu (pièce changée,
        composant supprimé)."""
        link, sub = self._pattern_axis_ref(pattern)
        try:
            return self._component_axis(link, sub)
        except Exception:  # noqa: BLE001 — élément disparu
            return None

    def _pattern_moves(self, spec, axis):
        """``{rang: déplacement}`` ; None si l'axe manque."""
        App = self._app()
        ranks = range(1, spec["count"])
        if spec["axis"]:
            if axis is None:
                return None
            point, direction = axis
            if spec["reverse"]:
                direction = direction * -1
            if spec["kind"] == "circular":
                step = circular_step(spec["count"], spec["angle"])
                return {i: App.Placement(App.Vector(), App.Rotation(
                    direction, step * i), point) for i in ranks}
            pitch = direction * spec["step"]
        else:
            pitch = App.Vector(spec["dx"], spec["dy"], spec["dz"])
        return {i: App.Placement(pitch * i, App.Rotation()) for i in ranks}

    # -- suivre l'origine -------------------------------------------------

    def _follow_component_patterns(self):
        """Remet les copies à leur place. Vrai si l'une a bougé."""
        moved = False
        for pattern in self._component_patterns(self._require_assembly()):
            spec, sets = self._read_pattern(pattern)
            moves = self._pattern_moves(spec, self._pattern_axis(pattern))
            if moves is None:
                continue
            for source, skip, copies in sets:
                if source is None:
                    continue
                for copy, rank in zip(copies,
                                      pattern_ranks(spec["count"], skip)):
                    place = moves[rank].multiply(source.Placement)
                    if not copy.Placement.isSame(place, 1e-7):
                        copy.Placement = place
                        moved = True
        return moved

    # -- créer, modifier --------------------------------------------------

    def _pattern_sources(self, component, others, own=()):
        """Les pièces à répéter, sans doublon. ``own`` : ce qui suit déjà la
        répétition éditée, qu'elle ne peut pas répéter."""
        from engine.kernel import KernelError
        doc = self._require_assembly()
        known, links = self._components(doc), []
        for name in [component] + list(others or ()):
            link = doc.getObject(str(name))
            if link is None or link not in known:
                raise KernelError("composant inconnu : {}".format(name))
            if link in own:
                raise KernelError("« {} » est une copie de cette "
                                  "répétition".format(link.Label))
            if link not in links:
                links.append(link)
        return links

    def _derived_copies(self, pattern):
        """Les copies d'une répétition, et les copies de ces copies."""
        found, todo = [], [pattern]
        while todo:
            for copy in todo.pop().Copies:
                if copy in found:
                    continue
                found.append(copy)
                todo += [p for p in self._component_patterns(copy.Document)
                         if any(source is copy for source, _k, _c
                                in self._read_pattern(p)[1])]
        return found

    def _pattern_spec(self, sources, count, kind, axis, sub, step, angle,
                      reverse, dx, dy, dz, own=()):
        """``(définition, élément, axe)``, vérifiés ; ``own`` : copies de la
        répétition éditée."""
        from engine.kernel import KernelError
        doc = self._require_assembly()
        total = int(count)
        if total < 2:
            raise KernelError("au moins 2 occurrences")
        if total * len(sources) > MAX_COUNT:
            raise KernelError("au plus {} occurrences".format(MAX_COUNT))
        if kind not in KINDS:
            raise KernelError("répétition inconnue : {}".format(kind))
        spec = {"kind": kind, "count": total, "axis": bool(axis),
                "step": float(step), "angle": float(angle),
                "reverse": bool(reverse), "dx": float(dx), "dy": float(dy),
                "dz": float(dz)}
        if not all(math.isfinite(spec[k])
                   for k in ("step", "angle", "dx", "dy", "dz")):
            raise KernelError("valeur invalide")
        ref = found = None
        if axis:
            link = doc.getObject(str(axis))
            if link is None or link not in self._components(doc):
                raise KernelError("composant inconnu : {}".format(axis))
            if link in own:
                raise KernelError("l'axe ne peut pas venir d'une copie de "
                                  "cette répétition")
            try:
                found = self._component_axis(link, sub)
            except Exception:  # noqa: BLE001 — sous-élément inconnu
                found = None
            if found is None:
                raise KernelError(
                    "choisissez une arête droite ou circulaire, une face "
                    "plane ou une face cylindrique")
            ref = (link, [str(sub)])
        if kind == "circular":
            if ref is None:
                raise KernelError("répétition circulaire : choisissez un axe")
            if not 0 < abs(spec["angle"]) <= 360:
                raise KernelError("l'angle doit être entre 0 et 360°")
        elif ref is not None and spec["step"] == 0:
            raise KernelError("le pas ne peut pas être nul")
        return spec, ref, found

    def array_component(self, component, count, dx=0.0, dy=0.0, dz=0.0,
                        kind="linear", axis_component=None, axis_sub=None,
                        step=0.0, angle=360.0, reverse=False, others=None):
        """Répète ``component`` et ``others`` : ``count`` occurrences,
        l'original compris.

        Linéaire au pas (dx, dy, dz), ou ``step`` mm le long de l'élément
        ``axis_sub`` d'un composant ; circulaire autour de lui. Les copies
        suivent leur pièce d'origine."""
        doc = self._require_assembly()
        sources = self._pattern_sources(component, others)
        spec, ref, _axis = self._pattern_spec(
            sources, count, kind, axis_component, axis_sub, step, angle,
            reverse, dx, dy, dz)
        pattern = doc.addObject("App::FeaturePython", "ComponentPattern")
        pattern.addProperty("App::PropertyString", PATTERN_PROP,
                            "FreeSolid", "", 4)  # 4 : cachée
        for type_, name in (("App::PropertyLinkGlobal", "Source"),
                            ("App::PropertyLinkListGlobal", "Copies"),
                            ("App::PropertyLinkSubGlobal", "Axis")):
            pattern.addProperty(type_, name, "FreeSolid")
        pattern.Label = self._pattern_label(sources)
        self._fill_pattern(pattern, spec, ref,
                           [(source, [], []) for source in sources])
        return self.assembly_tree()

    def _fill_pattern(self, pattern, spec, ref, sets):
        """Pose la définition, ajoute ou retire les copies, résout."""
        from engine.kernel import KernelError
        doc = self._require_assembly()
        before = list(pattern.Copies)
        pattern.Axis = ref
        filled = []
        for source, skip, copies in sets:
            wanted = len(pattern_ranks(spec["count"], skip))
            copies = copies[:wanted]
            while len(copies) < wanted:
                copy = doc.addObject("App::Link", "Component")
                copy.LinkedObject = source.LinkedObject
                copy.Label = self._t("{} ({})").format(
                    source.Label, len(copies) + 2)
                copy.Placement = source.Placement
                self._assembly_object().addObject(copy)
                self._ground(copy)
                copies.append(copy)
            filled.append((source, skip, copies))
        self._write_pattern(pattern, spec, filled)
        self._drop_copies([c for c in before if c not in pattern.Copies])
        unmet = self._unmet_mates()
        self._follow_component_patterns()
        doc.recompute()
        self._solve_assembly()
        if self._unmet_mates() - unmet:
            raise KernelError("répétition refusée : une contrainte posée sur "
                              "une copie ne tient plus")
        doc.recompute()

    def _require_pattern(self, pattern):
        from engine.kernel import KernelError
        obj = self._require_assembly().getObject(str(pattern))
        if obj is None or not is_component_pattern(obj):
            raise KernelError("répétition introuvable : {}".format(pattern))
        return obj

    def component_pattern_params(self, pattern):
        """Lecture : ce qu'une répétition a pris, pour la rééditer."""
        obj = self._require_pattern(pattern)
        spec, sets = self._read_pattern(obj)
        link, sub = self._pattern_axis_ref(obj)
        for key in ("axis", "skip", "more_skip"):
            spec.pop(key, None)
        return dict(spec, pattern=obj.Name, label=obj.Label,
                    components=[s.Name for s, _k, _c in sets if s],
                    axis_component=link.Name if link else None, axis_sub=sub)

    def _edited_pattern(self, obj, component, others, count, *shape):
        """``(définition, élément, axe, pièces)`` d'une répétition modifiée.
        Une pièce gardée garde ses copies et celles qu'on a ôtées."""
        from engine.kernel import KernelError
        _old, sets = self._read_pattern(obj)
        if component is None:
            sources = [source for source, _k, _c in sets]
            if None in sources:
                raise KernelError("la pièce d'origine a disparu")
        else:
            sources = self._pattern_sources(component, others,
                                            own=self._derived_copies(obj))
        spec, ref, axis = self._pattern_spec(sources, count, *shape,
                                             own=obj.Copies)
        known = {s.Name: (skip, copies) for s, skip, copies in sets if s}
        kept = []
        for source in sources:
            skip, copies = known.get(source.Name, ([], []))
            skip = [i for i in skip if i < spec["count"]]
            if not pattern_ranks(spec["count"], skip):
                skip = []
            kept.append((source, skip, copies))
        return spec, ref, axis, kept

    def edit_component_pattern(self, pattern, count, dx=0.0, dy=0.0, dz=0.0,
                               kind="linear", axis_component=None,
                               axis_sub=None, step=0.0, angle=360.0,
                               reverse=False, component=None, others=None):
        """Modifie une répétition ; les copies gardées gardent leurs
        contraintes, celles qu'on avait supprimées le restent. Sans
        ``component``, les mêmes pièces."""
        obj = self._require_pattern(pattern)
        old = [s for s, _k, _c in self._read_pattern(obj)[1] if s]
        spec, ref, _axis, sets = self._edited_pattern(
            obj, component, others, count, kind, axis_component, axis_sub,
            step, angle, reverse, dx, dy, dz)
        if obj.Label == self._pattern_label(old):
            label = self._pattern_label([s for s, _k, _c in sets])
            if label != obj.Label:
                obj.Label = label
        self._fill_pattern(obj, spec, ref, sets)
        return self.assembly_tree()

    def preview_component_pattern(self, component, count, dx=0.0, dy=0.0,
                                  dz=0.0, kind="linear", axis_component=None,
                                  axis_sub=None, step=0.0, angle=360.0,
                                  reverse=False, others=None, pattern=None):
        """Lecture : où iraient les copies, sans rien poser. ``pattern`` :
        la répétition qu'on modifie. Chaque copie est un déplacement de sa
        pièce d'origine, comme pendant un glisser."""
        shape = (kind, axis_component, axis_sub, step, angle, reverse,
                 dx, dy, dz)
        if pattern is None:
            sources = self._pattern_sources(component, others)
            spec, _ref, axis = self._pattern_spec(sources, count, *shape)
            sets = [(source, [], []) for source in sources]
        else:
            spec, _ref, axis, sets = self._edited_pattern(
                self._require_pattern(pattern), component, others, count,
                *shape)
        moves = self._pattern_moves(spec, axis)
        return {"copies": [
            {"component": source.Name, "shift": list(moves[rank].Base),
             "spin": list(moves[rank].Rotation.Q)}
            for source, skip, _copies in sets
            for rank in pattern_ranks(spec["count"], skip)]}

    # -- supprimer --------------------------------------------------------

    def _drop_component(self, link):
        """Un composant part, avec ses contraintes et sa fixation."""
        self._drop_component_joints(link)
        link.Document.removeObject(link.Name)

    def _drop_copies(self, copies):
        """Des copies partent, que leur répétition ne tient déjà plus.
        Répétée à son tour, une copie emporte ses propres copies."""
        doc = self._require_assembly()
        for name in [c.Name for c in copies]:
            copy = doc.getObject(name)
            if copy is not None:
                self._drop_patterns_from(copy)
                self._drop_component(copy)

    def _drop_patterns_from(self, link):
        """``link`` s'en va : il quitte les répétitions où il est pièce
        d'origine, avec ses copies. Les autres pièces y restent."""
        doc = link.Document
        for name in [p.Name for p in self._component_patterns(doc)]:
            pattern = doc.getObject(name)
            if pattern is None:
                continue
            spec, sets = self._read_pattern(pattern)
            gone = [c for s, _k, copies in sets if s is link for c in copies]
            if gone:
                self._write_pattern(pattern, spec, [
                    one for one in sets if one[0] is not link])
                self._drop_copies(gone)

    def _drop_copy_rank(self, pattern, copy):
        """Une copie ôtée : les autres gardent leur place. Une pièce sans
        plus aucune copie quitte la répétition."""
        spec, sets = self._read_pattern(pattern)
        kept = []
        for source, skip, copies in sets:
            if copy in copies:
                rank = pattern_ranks(spec["count"], skip)[copies.index(copy)]
                skip = skip + [rank]
                copies = [c for c in copies if c is not copy]
            if copies:
                kept.append((source, skip, copies))
        self._write_pattern(pattern, spec, kept)

    def _delete_in_assembly(self, obj):
        """Avant la suppression de ``obj``. Vrai si tout est déjà fait."""
        if is_component_pattern(obj):
            copies = list(obj.Copies)
            obj.Document.removeObject(obj.Name)
            self._drop_copies(copies)
            return True
        if obj.TypeId != "App::Link":
            return False
        self._drop_patterns_from(obj)
        pattern = self._pattern_of_copy(obj)
        if pattern is not None:
            self._drop_copy_rank(pattern, obj)
        self._drop_component_joints(obj)
        return False

    # -- arbre et vue -----------------------------------------------------

    def _pattern_rows(self, doc):
        """Les répétitions pour l'arbre de l'assemblage. ``sets`` : les
        copies de chaque pièce d'origine."""
        rows = []
        for pattern in self._component_patterns(doc):
            spec, sets = self._read_pattern(pattern)
            rows.append({
                "name": pattern.Name, "label": pattern.Label,
                "sets": [{"source": source.Name if source else None,
                          "copies": [c.Name for c in copies]}
                         for source, _skip, copies in sets],
                "copies": [c.Name for c in pattern.Copies],
                "lost": spec["axis"] and self._pattern_axis(pattern) is None})
        return rows

    def assembly_edges(self):
        """Lecture : les arêtes de chaque composant, à sa place — le temps
        de choisir un axe. « EdgeN+1 », comme les faces."""
        from . import protocol
        doc = self._require_assembly()
        vector = self._app().Vector
        known, result = {}, []
        for obj in self._components(doc):
            target = obj.LinkedObject
            shape = getattr(target, "Shape", None)
            if shape is None or not shape.Edges:
                continue
            key = (target.Document.Name, target.Name)
            if key not in known:
                known[key] = self._object_edge_lines(shape)
            where = obj.Placement.multVec
            result.append({"name": obj.Name, "label": obj.Label,
                           "edges": protocol.pack_edges(
                               (i, [tuple(where(vector(*p))) for p in points])
                               for i, points, *_rest in known[key])})
        return {"components": result}
