"""Répétition de composants : linéaire ou autour d'un axe.

Les copies sont des composants comme les autres (``App::Link``), fixés au
bâti pour le solveur : une contrainte posée sur une copie amène l'autre
pièce. Un objet caché garde la définition ; après chaque résolution, les
copies reprennent leur place par rapport à la pièce d'origine et à l'axe.

Mixin de ``Kernel``. Pas d'import FreeCAD au niveau du module.
"""

import json
import math

#: Marque une répétition ; porte sa définition en JSON.
PATTERN_PROP = "FreeSolidComponentPattern"
KINDS = ("linear", "circular")
#: Garde-fou : chaque copie est un objet du document.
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

    def _pattern_moves(self, pattern):
        """Le déplacement de chaque copie, dans l'ordre ; None si l'axe est
        perdu (pièce changée, composant supprimé)."""
        App = self._app()
        spec = json.loads(getattr(pattern, PATTERN_PROP))
        ranks = pattern_ranks(spec["count"], spec["skip"])
        if spec["axis"]:
            link, sub = self._pattern_axis_ref(pattern)
            try:
                axis = self._component_axis(link, sub)
            except Exception:  # noqa: BLE001 — élément disparu
                axis = None
            if axis is None:
                return None
            point, direction = axis
            if spec["reverse"]:
                direction = direction * -1
            if spec["kind"] == "circular":
                step = circular_step(spec["count"], spec["angle"])
                return [App.Placement(App.Vector(), App.Rotation(
                    direction, step * i), point) for i in ranks]
            pitch = direction * spec["step"]
        else:
            pitch = App.Vector(spec["dx"], spec["dy"], spec["dz"])
        return [App.Placement(pitch * i, App.Rotation()) for i in ranks]

    # -- suivre l'origine -------------------------------------------------

    def _follow_component_patterns(self):
        """Remet les copies à leur place. Vrai si l'une a bougé."""
        moved = False
        for pattern in self._component_patterns(self._require_assembly()):
            moves = self._pattern_moves(pattern)
            if moves is None or pattern.Source is None:
                continue
            for copy, move in zip(pattern.Copies, moves):
                place = move.multiply(pattern.Source.Placement)
                if not copy.Placement.isSame(place, 1e-7):
                    copy.Placement = place
                    moved = True
        return moved

    # -- créer, modifier --------------------------------------------------

    def _pattern_spec(self, source, count, kind, axis, sub, step, angle,
                      reverse, dx, dy, dz, own=()):
        """Définition vérifiée ; ``own`` : copies de la répétition éditée."""
        from engine.kernel import KernelError
        doc = self._require_assembly()
        total = int(count)
        if total < 2:
            raise KernelError("au moins 2 occurrences")
        if total > MAX_COUNT:
            raise KernelError("au plus {} occurrences".format(MAX_COUNT))
        if kind not in KINDS:
            raise KernelError("répétition inconnue : {}".format(kind))
        spec = {"kind": kind, "count": total, "axis": bool(axis),
                "step": float(step), "angle": float(angle),
                "reverse": bool(reverse), "dx": float(dx), "dy": float(dy),
                "dz": float(dz), "skip": []}
        if not all(math.isfinite(spec[k])
                   for k in ("step", "angle", "dx", "dy", "dz")):
            raise KernelError("valeur invalide")
        ref = None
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
        return spec, ref

    def array_component(self, component, count, dx=0.0, dy=0.0, dz=0.0,
                        kind="linear", axis_component=None, axis_sub=None,
                        step=0.0, angle=360.0, reverse=False):
        """Répète un composant : ``count`` occurrences, l'original compris.

        Linéaire au pas (dx, dy, dz), ou ``step`` mm le long de l'élément
        ``axis_sub`` d'un composant ; circulaire autour de lui. Les copies
        suivent la pièce d'origine."""
        from engine.kernel import KernelError
        doc = self._require_assembly()
        link = doc.getObject(str(component))
        if link is None or link not in self._components(doc):
            raise KernelError("composant inconnu : {}".format(component))
        spec, ref = self._pattern_spec(
            link, count, kind, axis_component, axis_sub, step, angle,
            reverse, dx, dy, dz)
        pattern = doc.addObject("App::FeaturePython", "ComponentPattern")
        pattern.addProperty("App::PropertyString", PATTERN_PROP,
                            "FreeSolid", "", 4)  # 4 : cachée
        for type_, name in (("App::PropertyLinkGlobal", "Source"),
                            ("App::PropertyLinkListGlobal", "Copies"),
                            ("App::PropertyLinkSubGlobal", "Axis")):
            pattern.addProperty(type_, name, "FreeSolid")
        pattern.Source = link
        pattern.Label = self._t("Répétition — {}").format(link.Label)
        self._fill_pattern(pattern, spec, ref)
        return self.assembly_tree()

    def _fill_pattern(self, pattern, spec, ref):
        """Pose la définition, ajoute ou retire les copies, résout."""
        from engine.kernel import KernelError
        doc = self._require_assembly()
        source = pattern.Source
        setattr(pattern, PATTERN_PROP, json.dumps(spec))
        pattern.Axis = ref
        copies = list(pattern.Copies)
        wanted = len(pattern_ranks(spec["count"], spec["skip"]))
        for copy in copies[wanted:]:
            self._drop_component(copy)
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
        pattern.Copies = copies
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
        spec = json.loads(getattr(obj, PATTERN_PROP))
        link, sub = self._pattern_axis_ref(obj)
        spec.pop("axis")
        spec.pop("skip")
        return dict(spec, pattern=obj.Name, label=obj.Label,
                    component=obj.Source.Name if obj.Source else None,
                    axis_component=link.Name if link else None, axis_sub=sub)

    def edit_component_pattern(self, pattern, count, dx=0.0, dy=0.0, dz=0.0,
                               kind="linear", axis_component=None,
                               axis_sub=None, step=0.0, angle=360.0,
                               reverse=False):
        """Modifie une répétition ; les copies gardées gardent leurs
        contraintes, celles qu'on avait supprimées le restent."""
        from engine.kernel import KernelError
        obj = self._require_pattern(pattern)
        if obj.Source is None:
            raise KernelError("la pièce d'origine a disparu")
        spec, ref = self._pattern_spec(
            obj.Source, count, kind, axis_component, axis_sub, step, angle,
            reverse, dx, dy, dz, own=obj.Copies)
        old = json.loads(getattr(obj, PATTERN_PROP))
        spec["skip"] = [i for i in old["skip"] if i < spec["count"]]
        if not pattern_ranks(spec["count"], spec["skip"]):
            spec["skip"] = []
        self._fill_pattern(obj, spec, ref)
        return self.assembly_tree()

    # -- supprimer --------------------------------------------------------

    def _drop_component(self, link):
        """Un composant part, avec ses contraintes et sa fixation."""
        self._drop_component_joints(link)
        link.Document.removeObject(link.Name)

    def _drop_pattern(self, pattern):
        copies = list(pattern.Copies)
        for copy in copies:
            # Répétée à son tour, la copie emporte cette répétition.
            self._drop_patterns_from(copy)
        pattern.Document.removeObject(pattern.Name)
        for copy in copies:
            self._drop_component(copy)

    def _drop_patterns_from(self, link):
        for pattern in self._component_patterns(link.Document):
            if pattern.Source is link:
                self._drop_pattern(pattern)

    def _delete_in_assembly(self, obj):
        """Avant la suppression de ``obj``. Vrai si tout est déjà fait."""
        if is_component_pattern(obj):
            self._drop_pattern(obj)
            return True
        if obj.TypeId != "App::Link":
            return False
        self._drop_patterns_from(obj)
        pattern = self._pattern_of_copy(obj)
        if pattern is not None:
            # Une copie ôtée : les autres gardent leur place.
            spec = json.loads(getattr(pattern, PATTERN_PROP))
            ranks = pattern_ranks(spec["count"], spec["skip"])
            copies = list(pattern.Copies)
            spec["skip"].append(ranks[copies.index(obj)])
            copies.remove(obj)
            setattr(pattern, PATTERN_PROP, json.dumps(spec))
            pattern.Copies = copies
            if not copies:
                pattern.Document.removeObject(pattern.Name)
        self._drop_component_joints(obj)
        return False

    # -- arbre et vue -----------------------------------------------------

    def _pattern_rows(self, doc):
        """Les répétitions pour l'arbre de l'assemblage."""
        return [{"name": p.Name, "label": p.Label,
                 "source": p.Source.Name if p.Source else None,
                 "copies": [c.Name for c in p.Copies],
                 "lost": self._pattern_moves(p) is None}
                for p in self._component_patterns(doc)]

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
