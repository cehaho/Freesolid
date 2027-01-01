"""Fonctions volumiques : corps, extrusions, révolutions, habillages.

Fondre d'autres corps dans un volume : ``engine/bodyfuse.py`` ; les
creuser par un enlèvement : ``engine/bodyscope.py``.

Mixin de ``Kernel``. Pas d'import FreeCAD au niveau du module :
les méthodes importent le noyau à l'appel, pour éviter un cycle.
"""

import re

from engine.refaxes import datum_axis_name


class SolidsMixin:
    # -- fonctions volumiques ---------------------------------------------

    _THIN_HELPER = "FreeSolidThinHelper"
    _SKETCH_AXES = {"vertical": "V_Axis", "horizontal": "H_Axis"}
    _AXIS_ROLES = {"X": "X_Axis", "Y": "Y_Axis", "Z": "Z_Axis"}
    _CHAMFER_TYPES = {
        "egale": "Equal distance",
        "deux": "Two distances",
        "angle": "Distance and Angle",
    }
    #: Correspondance panneau -> énumération FreeCAD du type de lamage.
    _HOLE_CUTS = {"none": "None", "lamage": "Counterbore",
                  "fraisage": "Countersink"}

    def add_body(self, name=None):
        """Nouveau corps dans la pièce — il devient le corps actif.

        Un corps regroupe ses fonctions, matérialisé ici par un Body.
        Les fonctions suivantes s'empilent dans ce corps. Un nom donné
        (autre que « Corps ») reste dans le dossier des corps ; sinon le
        corps y prend celui de sa dernière fonction.
        """
        doc = self._require_doc()
        body = doc.addObject("PartDesign::Body", "Body")
        name = str(name or "").strip()
        if name and name not in ("Corps", self._t("Corps")):
            self._name_body(body, name)
        else:
            body.Label = self._t("Corps")
        self._body = body
        doc.recompute()
        return self.get_tree()

    def set_active_body(self, body):
        """Changer de corps actif — les fonctions s'appliquent à lui."""
        from engine.kernel import KernelError
        doc = self._require_doc()
        obj = doc.getObject(str(body))
        if obj is None or obj.TypeId != "PartDesign::Body":
            raise KernelError("corps inconnu : {}".format(body))
        self._refuse_gone_body(obj)
        self._body = obj
        return self.get_tree()

    def _refuse_gone_body(self, obj):
        """Refuse un corps ôté à la position de la barre : supprimé par
        une fonction, ou fondu dans un autre (``_absorbed_bodies``)."""
        from engine.kernel import KernelError
        host = self._absorbed_bodies().get(obj.Name)
        if host is not None:
            raise KernelError("« {} » est fondu dans « {} » par une "
                              "fonction — reculez la barre au-dessus "
                              "d'elle".format(
                                  self._body_title(obj),
                                  self._body_title(host)))
        if obj.Name in self._consumed_bodies():
            raise KernelError("« {} » est creusé en entier par une "
                              "fonction — reculez la barre au-dessus "
                              "d'elle".format(self._body_title(obj)))
        if obj.Name in self._removed_names():
            raise KernelError("{} est supprimé par une fonction — reculez "
                              "la barre au-dessus d'elle".format(obj.Label))

    def _absorbed_bodies(self):
        """Corps fondus dans un autre à la position de la barre : les
        outils d'un combiner actif sous le Tip de son corps — « Combiner »,
        ou celui, caché, d'un volume qui fusionne plusieurs corps
        (``_fuse_bodies``). ``{nom du corps fondu: corps qui le porte}``."""
        absorbed = {}
        for host in self._history_bodies():
            group = list(host.Group)
            tip = getattr(host, "Tip", None)
            if tip not in group:
                continue
            for obj in group[:group.index(tip) + 1]:
                if (obj.TypeId != "PartDesign::Boolean"
                        or getattr(obj, "Suppressed", False)):
                    continue
                for tool in getattr(obj, "Group", None) or ():
                    if tool.TypeId == "PartDesign::Body":
                        absorbed[tool.Name] = host
        return absorbed

    def _consumed_bodies(self):
        """Corps vidés à la position de la barre : bâtis (une pointe sans
        erreur) mais sans solide — un enlèvement les a creusés en entier.
        Comme dans les modeleurs courants, ce n'est plus un corps
        volumique : il quitte le dossier, et revient quand la fonction
        cesse d'agir. Un corps neuf, sans pointe, reste."""
        consumed = set()
        for body in self._history_bodies():
            tip = getattr(body, "Tip", None)
            if tip is None or "Invalid" in (tip.State or ()):
                continue
            if not self._body_has_solid(body):
                consumed.add(body.Name)
        return consumed

    # -- corps qu'une fonction fond ou creuse (``bodies``) ------------------

    def _listed_body(self, name):
        """Un corps nommé par une fonction (où fusionner, à fondre, à
        creuser) : présent à la barre."""
        from engine.kernel import KernelError
        obj = self._require_doc().getObject(str(name))
        if (obj is None or obj.TypeId != "PartDesign::Body"
                or self._is_internal_tool(obj)):
            raise KernelError("corps inconnu : {}".format(name))
        self._refuse_gone_body(obj)
        return obj

    def _listed_bodies(self, names, body, held=()):
        """Les corps de la liste ``names``, sans ``body`` ni doublon.
        ``held`` : ceux que la fonction tient déjà — la barre a pu les ôter
        du dossier, ``_listed_body`` les refuserait."""
        from engine.kernel import KernelError
        if not isinstance(names, (list, tuple)):
            raise KernelError("bodies : une liste de corps attendue")
        found = []
        for name in names:
            other = (next((b for b in held if b.Name == str(name)), None)
                     or self._listed_body(name))
            if other is not body and other not in found:
                found.append(other)
        return found

    def _other_bodies(self, body):
        """Les autres corps présents à la barre, et bâtis : ceux qu'une
        fonction de ``body`` peut fondre ou creuser sans liste."""
        removed = self._removed_names()
        return [other for other in self._history_bodies()
                if other is not body and other.Name not in removed
                and getattr(other, "Tip", None) is not None]

    def set_body_color(self, body, color, solid=None):
        """Couleur d'affichage d'un corps, persistée dans le .FCStd.

        Headless : pas de ViewObject. Propriété custom ``FreeSolidColor``.
        ``color`` = ``#rrggbb``, ou ``None`` / ``""`` pour le défaut.
        ``solid`` : un seul des solides d'un corps qui en garde plusieurs.
        """
        from engine.kernel import (
            KernelError,
            parse_body_color,
        )
        doc = self._require_doc()
        obj = doc.getObject(str(body))
        if obj is None or obj.TypeId != "PartDesign::Body":
            raise KernelError("corps inconnu : {}".format(body))
        value = parse_body_color(color)
        if solid is not None:
            self._set_solid(obj, solid, color=value)
            return self.get_tree()
        if "FreeSolidColor" not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", "FreeSolidColor",
                            "FreeSolid", "Couleur d'affichage")
        obj.FreeSolidColor = value
        if "FreeSolidTinted" in obj.PropertiesList:
            obj.FreeSolidTinted = False  # choisie : la matière n'y touche plus
        return self.get_tree()

    #: Corps outils qu'un combiner sous la barre a lâchés (noms, JSON).
    _PARKED_TOOLS = "FreeSolidParkedTools"

    def _sync_bar_booleans(self):
        """Un combiner sous la barre de retour dont un corps outil n'existe
        pas encore à ce rang (Tip vide) casserait, et son corps avec lui :
        FreeCAD recalcule aussi ce qui suit le Tip, et ne recalcule plus un
        corps dont une fonction casse. Il lâche donc ses outils, gardés par
        leur nom, et les reprend revenu au-dessus de la barre."""
        import json
        for body in self._history_bodies():
            group = list(body.Group)
            tip = getattr(body, "Tip", None)
            limit = group.index(tip) if tip in group else -1
            for rank, obj in enumerate(group):
                if obj.TypeId != "PartDesign::Boolean":
                    continue
                parked = getattr(obj, self._PARKED_TOOLS, "")
                tools = list(getattr(obj, "Group", None) or ())
                if rank > limit:
                    # Corps de l'utilisateur seulement : les outils internes
                    # (formes figées, suppressions) ont leur forme, et
                    # leurs fonctions lisent ``Group``.
                    if any(t.TypeId == "PartDesign::Body"
                           and getattr(t, "Tip", None) is None
                           and not self._is_internal_tool(t)
                           for t in tools):
                        if self._PARKED_TOOLS not in obj.PropertiesList:
                            obj.addProperty("App::PropertyString",
                                            self._PARKED_TOOLS, "FreeSolid",
                                            "Corps outils lâchés sous la "
                                            "barre")
                            obj.setEditorMode(self._PARKED_TOOLS, 2)
                        setattr(obj, self._PARKED_TOOLS,
                                json.dumps([t.Name for t in tools]))
                        obj.Group = []
                elif parked:
                    setattr(obj, self._PARKED_TOOLS, "")
                    # Un corps pris depuis par un autre combiner y reste,
                    # comme un corps qui s'est mis à dépendre de celui-ci
                    # (il y a été fondu, barre levée) : la reprise
                    # bouclerait le graphe.
                    back = [t for t in self._parked_tools(obj, parked)
                            if t is not body
                            and body not in (t.OutListRecursive or ())
                            and not any(
                                o.TypeId == "PartDesign::Boolean"
                                and t in (o.Group or ()) for o in t.InList)]
                    if back:
                        self._set_boolean_tools(obj, tools + back)

    def _parked_tools(self, obj, parked=None):
        """Les corps qu'un combiner a lâchés sous la barre."""
        import json
        parked = (getattr(obj, self._PARKED_TOOLS, "")
                  if parked is None else parked)
        try:
            names = json.loads(parked) if parked else []
        except ValueError:
            names = []
        doc = self._require_doc()
        return [t for t in (doc.getObject(str(n)) for n in names)
                if t is not None]

    def _boolean_tools(self, obj):
        """Les corps outils d'un combiner, même lâchés sous la barre."""
        return [t for t in list(getattr(obj, "Group", None) or ())
                + self._parked_tools(obj)
                if t.TypeId == "PartDesign::Body"]

    def add_boolean(self, tool=None, type="cut", tools=None):
        """Combiner des corps — Soustraire / Ajouter / Intersection.

        S'applique au corps actif ; ``tools`` : les corps outils (``tool`` :
        un seul). Un ``PartDesign::Body`` outil est absorbé (comportement
        PartDesign). Un outil qu'un plugin réclame (``boolean_tool``) ne
        l'est pas : le plugin rend un corps outil dérivé, qu'il tient à
        jour lui-même. L'intersection garde la matière commune à tous les
        corps (``_apply_combine``).
        """
        from engine.kernel import KernelError
        body = self._require_body()
        kind = self._combine_kind(type)
        names = self._combine_names(tool, tools)
        made = []
        feature = None
        tip = body.Tip
        try:
            found = self._combine_tools(names, body, made)
            feature = body.newObject("PartDesign::Boolean", "Boolean")
            feature.Label = self._numbered(
                self._t(self._COMBINE_LABELS[kind]))
            self._apply_combine(feature, kind, found)
            self._report_progress({"cut": "Soustraire", "fuse": "Ajouter",
                                   "common": "Intersection"}[kind])
            self._recompute()
        except KernelError:
            if feature is not None:
                steps = [feature] + self._combine_helpers(feature)
                body.Tip = tip
                self._remove_all(steps)
            self._remove_all(made)
            raise
        return self.get_tree()

    _COMBINE_TYPES = {"cut": "Cut", "fuse": "Fuse", "common": "Common"}
    _COMBINE_LABELS = {"cut": "Combiner — Soustraire",
                       "fuse": "Combiner — Ajouter",
                       "common": "Combiner — Intersection"}

    def _combine_kind(self, kind):
        from engine.kernel import KernelError
        if str(kind) not in self._COMBINE_TYPES:
            raise KernelError(
                "opération inconnue « {} » — attendu cut, fuse ou "
                "common".format(kind))
        return str(kind)

    @staticmethod
    def _combine_names(tool, tools):
        """Les noms des corps outils, sans doublon : ``tools``, ou ``tool``
        seul."""
        from engine.kernel import KernelError
        if tools is None:
            tools = [] if tool is None else [tool]
        if not isinstance(tools, (list, tuple)):
            raise KernelError("tools : une liste de corps attendue")
        names = list(dict.fromkeys(str(name) for name in tools))
        if not names:
            raise KernelError("combiner : choisissez au moins un corps outil")
        return names

    def _combine_tools(self, names, body, made, own=None):
        """Les corps outils nommés, contrôlés. ``made`` reçoit les objets
        que les plugins dérivent, à ôter si la suite échoue ; ``own`` : le
        combiner réédité, dont les outils ne sont pas refusés."""
        from engine.kernel import KernelError
        doc = self._require_doc()
        held = self._combine_bodies(own) if own is not None else []
        found = []
        for name in names:
            tool = doc.getObject(name)
            hooked = self._plugins.run_boolean_tool(self, tool)
            if hooked is not None:
                tool = hooked
                if getattr(tool, "BaseFeature", None) is not None:
                    made.append(tool.BaseFeature)
                made.append(tool)
            elif tool is None or tool.TypeId != "PartDesign::Body":
                raise KernelError("corps outil inconnu : {}".format(name))
            elif tool not in held:
                # Déjà fondu : FreeCAD l'ôterait sans bruit de son combiner.
                if own is None:
                    self._refuse_gone_body(tool)
                self._refuse_held_body(tool, own=own)
            if tool is body:
                raise KernelError(
                    "un corps ne se combine pas avec lui-même — choisissez "
                    "un autre corps outil")
            if body in (tool.OutListRecursive or ()):
                # Une copie de réseau de corps suit sa source : l'absorber
                # dans la source bouclerait le graphe, sans erreur visible.
                raise KernelError(
                    "« {} » suit le corps actif : les combiner ici le ferait "
                    "dépendre de lui-même — activez « {} » et prenez ce corps "
                    "comme outil".format(tool.Label, tool.Label))
            found.append(tool)
        return found

    def _combine_helpers(self, obj):
        """Les étapes cachées d'une intersection, une par corps outil après
        le premier."""
        return [h for h in self._thin_helpers(obj)
                if h.TypeId == "PartDesign::Boolean"]

    def _combine_bodies(self, obj):
        """Tous les corps outils d'un « Combiner », étapes cachées
        comprises."""
        return [tool for step in [obj] + self._combine_helpers(obj)
                for tool in self._boolean_tools(step)]

    def _apply_combine(self, obj, kind, tools):
        """Pose l'opération et les corps outils d'un « Combiner ».

        Soustraire, Ajouter : tous les outils dans le même booléen. Une
        intersection FreeCAD à plusieurs outils garde ce que le corps a de
        commun avec leur réunion, pas la matière commune à tous : chaque
        outil après le premier a donc son étape cachée, juste après la
        fonction, qui la suit (désactiver, supprimer, barre de retour)."""
        body = obj.getParentGeoFeatureGroup()
        helpers = self._combine_helpers(obj)
        # Un corps ne tient que dans un booléen : tous se vident d'abord.
        for step in [obj] + helpers:
            if self._PARKED_TOOLS in step.PropertiesList:
                setattr(step, self._PARKED_TOOLS, "")
            step.Group = []
        obj.Type = self._COMBINE_TYPES[kind]
        split = 1 if kind == "common" else len(tools)
        self._set_boolean_tools(obj, tools[:split])
        rest = tools[split:]
        extra = helpers[len(rest):]
        if extra:
            base = extra[0].BaseFeature
            if body.Tip in extra:
                body.Tip = base
            self._relink_chain(body, extra, base)
            self._remove_all(extra)
        for helper, tool in zip(helpers, rest):
            self._set_boolean_tools(helper, [tool])
        if len(rest) > len(helpers):
            self._add_combine_helpers(body, obj, rest[len(helpers):])

    def _add_combine_helpers(self, body, obj, tools):
        """Les étapes cachées de plus : la pointe y passe le temps de
        l'insertion, les fonctions suivantes se rebranchent sur elles, puis
        elle revient (voir ``_insert_fuse``)."""
        anchor = self._tip_with_helpers(obj)
        tip = body.Tip
        body.Tip = anchor
        try:
            for tool in tools:
                helper = self._new_thin_helper(
                    body, "PartDesign::Boolean", "CombineStep",
                    self._COMBINE_LABELS["common"])
                helper.Type = "Common"
                self._set_boolean_tools(helper, [tool])
                self._own_thin_helpers(obj, [helper])
                helper.Suppressed = bool(getattr(obj, "Suppressed", False))
        finally:
            if tip is not anchor:
                body.Tip = tip

    def _combine_spec(self, obj):
        """Ce qu'un « Combiner » prend (ligne d'arbre) : son opération et
        ses corps outils (None si l'un vient d'un module), ou None pour un
        autre booléen — une fonction graphe ou une répétition variable,
        dont l'opération est enregistrée avec leur graphe."""
        if (obj.TypeId != "PartDesign::Boolean"
                or any(getattr(obj, prop, "") for prop in (
                    "FreeSolidCutsurface", "FreeSolidVchamferspec",
                    "FreeSolidRibspec", "FreeSolidSpatspec", "FreeSolidMirspec",
                    "FreeSolidMultifillet", "FreeSolidMultishell",
                    "FreeSolidDeletefaces", "FreeSolidReplacedby",
                    "FreeSolidMovespec",
                    "FreeSolidScopeOf", "FreeSolidGraphJson",
                    "FreeSolidRepeatJson", self._THIN_HELPER))):
            return None
        kind = {v: k for k, v in self._COMBINE_TYPES.items()}.get(
            str(obj.Type))
        tools = self._combine_bodies(obj)
        if kind is None or not tools:
            return None
        derived = any(self._is_internal_tool(t) for t in tools)
        return {"type": kind,
                "tools": None if derived else [
                    {"name": t.Name, "label": self._body_title(t)}
                    for t in tools]}

    def _set_combine_params(self, obj, values):
        """``set_params`` d'un « Combiner », comme à la création : son
        opération (``type``) et ses corps outils (``tools``, ou ``tool``),
        que ceux d'avant rendent. Tout ou rien."""
        from engine.kernel import KernelError, _explain
        for key in values:
            if key not in ("type", "tool", "tools"):
                raise KernelError("propriété non éditable : {}".format(key))
        before = {v: k for k, v in self._COMBINE_TYPES.items()}[str(obj.Type)]
        kind = self._combine_kind(values.get("type") or before)
        old_tools = self._combine_bodies(obj)
        label = obj.Label
        made = []
        try:
            tools = old_tools
            if "tool" in values or "tools" in values:
                if any(self._is_internal_tool(t) for t in old_tools):
                    raise KernelError("le corps outil vient d'un module : "
                                      "il ne se re-choisit pas")
                tools = self._combine_tools(
                    self._combine_names(values.get("tool"),
                                        values.get("tools")),
                    obj.getParentGeoFeatureGroup(), made, own=obj)
            # Un nom donné par l'utilisateur reste ; celui par défaut suit
            # l'opération.
            if kind != before and re.fullmatch(re.escape(
                    self._t(self._COMBINE_LABELS[before])) + r"\d*", label):
                obj.Label = self._numbered(
                    self._t(self._COMBINE_LABELS[kind]))
            self._apply_combine(obj, kind, tools)
            self._recompute()
        except Exception as exc:  # noqa: BLE001
            obj.Label = label
            self._apply_combine(obj, before, old_tools)
            self._remove_all(made)
            try:
                self._recompute()
            except KernelError:
                pass  # l'état d'avant était sain : ne pas masquer exc
            message = (str(exc) if isinstance(exc, KernelError)
                       else _explain(exc))
            raise KernelError(
                "{} — la pièce n'a pas été modifiée".format(message))
        return self.get_tree()

    @staticmethod
    def _set_boolean_tools(feature, tools):
        """Les corps outils d'un combiner — l'API a changé selon les
        versions."""
        try:
            feature.addObjects(list(tools))
        except AttributeError:
            try:
                for tool in tools:
                    feature.addObject(tool)
            except AttributeError:
                feature.Group = list(tools)

    def add_pad(self, length=None, sketch=None, reversed=False,
                midplane=False, thin=None, merge=True, body=None,
                bodies=None, axis=None, zones=None, **conditions):
        """Extrusion. ``conditions`` : voir ``engine.extrude`` —
        cond, face, offset, taper, cond2, length2, face2, offset2, taper2 ;
        ``vertex``, ``to_body``, ``start``, ``start_offset``,
        ``start_face`` : voir ``engine.extrudeends``.
        ``axis`` : la direction, une arête droite du corps actif ou un axe
        (``engine.extrudeaxis``) ; sans elle, la normale de l'esquisse.
        ``thin`` : paroi mince, voir ``engine.extrude.thin_settings``.
        ``zones`` : des zones de l'esquisse (``engine.sketchzones``).
        ``merge`` faux : un nouveau corps ; ``body`` : le corps où
        fusionner, le corps actif par défaut ; ``bodies`` : d'autres corps
        qui s'y fondent — sans ``body`` ni ``bodies``, ceux qu'elle touche
        (``_result_body``)."""
        from engine.kernel import KernelError
        if sketch is not None:
            profile = self._get_sketch(sketch)
        else:
            profile = self._latest_sketch()
        active = self._body
        body, made, fused = self._result_body([profile], merge, body,
                                              conditions, bodies)
        tip = body.Tip  # les faces visées appartiennent à l'état d'avant
        helpers = []
        pad = None
        try:
            spec, helpers = self._thin_profile(body, profile, thin)
            helpers += self._profile_helpers(body, profile, helpers, zones)
            pad = body.newObject("PartDesign::Pad", "Pad")
            self._link_profile(pad, profile, helpers)
            helpers += self._set_pull(pad, tip if body is active else None,
                                      axis)
            helpers += self._apply_extrude(
                pad, "pad", tip, length=length, reversed=reversed,
                midplane=midplane, **conditions)
            pad.Label = self._t("Extrusion")
            if spec is not None:
                self._mark_thin(pad, spec)
            self._own_thin_helpers(pad, helpers)
            if spec is not None and spec["caps"]:
                helpers += self._thin_cavity(body, pad, profile, spec)
            helpers += self._fuse_result(body, pad, fused)
            self._recompute()
            self._check_body_arrival(pad)
        except KernelError:
            # Le corps neuf part en dernier, vidé d'abord.
            self._remove_all(([body] if made else [])
                             + ([pad] if pad is not None else []) + helpers)
            raise
        self._body = body
        return self.get_tree()

    def _profile_helpers(self, body, profile, helpers, zones=None):
        """Objets cachés d'un profil rangé hors de son esquisse :

        - une esquisse d'un autre corps entre par un liant (l'esquisse
          reste où elle est, avec son appui et ses autres fonctions) ;
        - un profil par liant (paroi mince comprise) prend sa direction
          sur un axe qui suit la normale de l'esquisse : FreeCAD prendrait
          celle du plan du liant, parfois à l'opposé.

        ``helpers`` : les liants de paroi mince déjà faits ; ``zones`` :
        celles choisies dans l'esquisse, un profil caché."""
        from engine.kernel import KernelError
        made = []
        if zones and helpers:
            raise KernelError(self.ZONES_NO_THIN)
        if zones:
            copy = self._new_zone_frame(body, profile,
                                        self._zones_spec(profile, zones))
        else:
            copy = None if helpers else self._profile_copy(body, profile)
        if copy is not None:
            made.append(copy)
        if helpers or made:
            made.insert(0, self._new_normal_axis(body, profile))
        return made

    def _new_normal_axis(self, body, sketch):
        """L'axe caché qui suit la normale de ``sketch``."""
        axis = self._new_thin_helper(body, "PartDesign::Line",
                                     "SketchNormal",
                                     "Normale de l'esquisse")
        axis.AttachmentSupport = [(sketch, "")]
        axis.MapMode = "ObjectZ"
        axis.Visibility = False
        return axis

    def _profile_copy(self, body, sketch, label="Profil lié"):
        """Le liant caché qui fait entrer dans ``body`` une esquisse d'un
        autre corps, ou None si elle y est déjà."""
        if sketch.getParentGeoFeatureGroup() is body:
            return None
        binder = self._new_thin_binder(body, sketch, 0.0, False, label)
        binder.addProperty("App::PropertyBool", "FreeSolidProfileCopy",
                           "FreeSolid", "Copie liée d'une esquisse")
        binder.FreeSolidProfileCopy = True
        return binder

    def _link_profile(self, feature, profile, helpers):
        """Profil et direction d'une extrusion : l'esquisse, ou le dernier
        liant de ``helpers`` le long de l'axe de normale."""
        binders = [h for h in helpers
                   if h.TypeId == "PartDesign::SubShapeBinder"]
        feature.Profile = binders[-1] if binders else profile
        axis = self._sketch_normal_axis(helpers)
        # Une direction choisie l'emporte sur la normale.
        if axis is not None and self._pull_line(feature) is None:
            feature.ReferenceAxis = (axis, [""])

    def _sketch_normal_axis(self, helpers):
        return next((h for h in helpers if h.TypeId == "PartDesign::Line"
                     and not getattr(h, self._PULL, "")), None)

    def _first_profile(self, feature):
        """Le lien ``Profile`` ; pour un lissage relié à rebours, celui du
        premier profil choisi ; pour un enlèvement qui garde l'intérieur,
        celui que son profil caché entoure ; pour des zones choisies, leur
        esquisse."""
        if getattr(feature, self._LOFT_TURNED, False):
            return self._loft_links(feature)[0]
        zones = self._zone_frame(feature)
        if zones is not None:
            return getattr(zones, self._ZONES_OF)
        frame = self._inside_profile(feature)
        if frame is not None:
            return getattr(frame, self._INSIDE)
        return getattr(feature, "Profile", None)

    def _profile_copy_of(self, feature):
        """Le liant d'une esquisse d'un autre corps, profil de ``feature``."""
        linked = self._as_object(self._first_profile(feature))
        if getattr(linked, "FreeSolidProfileCopy", False):
            return linked
        return None

    #: Objets d'une paroi mince : hors arbre, ils suivent leur fonction
    #: (``FreeSolidThinOwner`` = son nom ; une chaîne, pas un lien — un lien
    #: de la fonction vers sa cavité, placée après elle, ferait un cycle).

    def _is_thin_helper(self, obj):
        return bool(getattr(obj, self._THIN_HELPER, False))

    def _new_thin_helper(self, body, type_id, name, label):
        obj = body.newObject(type_id, name)
        obj.addProperty("App::PropertyBool", self._THIN_HELPER,
                        "FreeSolid", "Objet de paroi mince")
        setattr(obj, self._THIN_HELPER, True)
        obj.Label = self._t(label)
        return obj

    def _new_thin_binder(self, body, source, offset, fill, label):
        binder = self._new_thin_helper(
            body, "PartDesign::SubShapeBinder", "ThinProfile", label)
        try:
            binder.Support = [(source, ("",))]
        except TypeError:
            binder.Support = (source, [""])
        binder.OffsetJoinType = "Intersection"  # coins vifs
        binder.OffsetOpenResult = True  # profil ouvert : un côté
        binder.OffsetFill = fill
        binder.Offset = offset
        if offset:
            binder.addProperty("App::PropertyFloat", self._WANTED_OFFSET,
                               "FreeSolid", "Décalage demandé")
            setattr(binder, self._WANTED_OFFSET, offset)
        binder.Visibility = False
        return binder

    #: Décalage voulu d'un liant, positif vers l'extérieur. Absent des
    #: pièces d'avant : leur paroi garde le côté qu'elles ont montré.
    _WANTED_OFFSET = "FreeSolidWantedOffset"

    def _refresh_circle_offsets(self):
        """FreeCAD 26.3 décale un cercle seul du mauvais côté selon
        l'orientation de son plan (le Plan de face, par exemple) : le signe
        de ``Offset`` se cale sur le résultat. Vrai si l'un a changé."""
        moved = False
        for obj in list(self._require_doc().Objects):
            wanted = getattr(obj, self._WANTED_OFFSET, 0.0)
            if not wanted:
                continue
            try:
                support = obj.Support[0][0].Shape
                subs = self._binder_subs(obj)
                if len(subs) == 1:   # un contour choisi, un cercle seul
                    support = support.getElement(subs[0])
                elif subs:
                    continue
                edges = support.Edges
                if (len(edges) != 1 or not edges[0].isClosed()
                        or edges[0].Curve.TypeId != "Part::GeomCircle"):
                    continue
                shape = obj.Shape
                grown = (not shape.isNull()
                         and "Invalid" not in (obj.State or ())
                         and shape.BoundBox.DiagonalLength
                         > support.BoundBox.DiagonalLength + 1e-7)
                if grown != (wanted > 0):
                    obj.Offset = -float(obj.Offset)
                    moved = True
            except Exception:  # noqa: BLE001 — profil disparu : la
                continue       # fonction le dira à la reconstruction
        return moved

    def _own_thin_helpers(self, feature, helpers):
        for helper in helpers:
            if "FreeSolidThinOwner" not in helper.PropertiesList:
                helper.addProperty("App::PropertyString",
                                   "FreeSolidThinOwner", "FreeSolid",
                                   "Fonction de cette paroi mince")
            helper.FreeSolidThinOwner = feature.Name

    def _thin_profile(self, body, profile, thin):
        """Paroi mince : le profil devient une bande d'épaisseur constante.

        Un ou deux ``SubShapeBinder`` décalés (objets natifs, recalculés
        quand l'esquisse change) tiennent la bande dans le corps ; la
        fonction l'extrude comme n'importe quel profil, avec toutes ses
        conditions de fin. Extrémités fermées : le profil est le contour
        extérieur plein, la cavité vient après (``_thin_cavity``).
        Renvoie ``(spec, liants)`` — ``(None, [])`` sans paroi mince.
        """
        from engine.kernel import (
            KernelError,
            _explain,
        )
        if not thin:
            return None, []
        from engine.extrude import (
            ExtrudeError, thin_cap_offsets, thin_offsets, thin_settings)
        if not isinstance(thin, dict):
            raise KernelError("paroi mince : objet attendu")
        try:
            spec = thin_settings(**thin)
        except (ExtrudeError, TypeError, ValueError) as exc:
            raise KernelError(str(exc))
        if spec["caps"]:
            profile.recompute()   # une esquisse tout juste tracée
            wires = getattr(profile.Shape, "Wires", None) or []
            if not wires or not all(w.isClosed() for w in wires):
                raise KernelError(
                    "extrémités fermées : le profil doit être fermé")
            steps = [(thin_cap_offsets(spec)[0], False)]
        else:
            steps = thin_offsets(spec)
        doc = self._require_doc()
        helpers = []
        source = profile
        try:
            for offset, fill in steps:
                source = self._new_thin_binder(
                    body, source, offset, fill, "Profil de paroi mince")
                helpers.append(source)
            doc.recompute()
        except Exception as exc:  # noqa: BLE001
            self._remove_all(helpers)
            raise KernelError(_explain(exc))
        return spec, helpers

    def _thin_cavity(self, body, feature, profile, spec):
        """Extrémités fermées : la cavité, un enlèvement caché entre les
        deux bouts, dont les profondeurs suivent la fonction."""
        from engine.kernel import (
            KernelError,
            _explain,
        )
        from engine.extrude import ExtrudeError, thin_cap_offsets
        self._check_caps_conditions(feature)
        try:
            self._check_cavity(feature)
        except ExtrudeError as exc:
            raise KernelError(str(exc))
        helpers = []
        try:
            binder = self._new_thin_binder(
                body, profile, thin_cap_offsets(spec)[1], False,
                "Profil de paroi mince")
            helpers.append(binder)
            cavity = self._new_thin_helper(
                body, "PartDesign::Pocket", "ThinCavity",
                "Cavité de paroi mince")
            helpers.append(cavity)
            self._own_thin_helpers(feature, helpers)
            cavity.Profile = binder
            axis = getattr(feature, "ReferenceAxis", None)
            if axis and axis[0] is not None:
                cavity.ReferenceAxis = axis   # la direction de la fonction
            self._plan_cavity(feature, cavity)
        except Exception as exc:  # noqa: BLE001
            self._remove_all(helpers)
            raise KernelError(_explain(exc))
        return helpers

    def _check_caps_conditions(self, feature):
        """Extrémités fermées : la cavité se règle sur des profondeurs
        borgnes, sans dépouille."""
        from engine.kernel import KernelError
        side = str(getattr(feature, "SideType", "One side"))
        borgne = (feature.Type == "Length"
                  and (side != "Two sides" or feature.Type2 == "Length"))
        tapered = any(abs(float(getattr(feature, prop, 0) or 0)) > 1e-9
                      for prop in ("TaperAngle", "TaperAngle2"))
        if self._pull_line(feature) is not None:
            raise KernelError("extrémités fermées : extrusion "
                              "perpendiculaire à l'esquisse")
        if not borgne or tapered:
            raise KernelError(
                "extrémités fermées : profondeur borgne, sans dépouille")

    def _plan_cavity(self, feature, cavity):
        """Cavité d'une paroi fermée : ses côtés, son sens et ses
        profondeurs suivent la fonction (``cavity_plan``)."""
        from engine.extrude import cavity_plan
        plan = cavity_plan(str(getattr(feature, "SideType", "One side")),
                           feature.Name)
        cavity.SideType = plan["SideType"]
        # L'enlèvement part à l'opposé de l'extrusion.
        cavity.Reversed = not feature.Reversed
        if "StartType" in feature.PropertiesList:
            # Elle part du même endroit.
            cavity.StartType = feature.StartType
            cavity.StartOffset = feature.StartOffset
            cavity.StartReference = feature.StartReference
        for prop in ("Length", "Length2"):
            cavity.setExpression(prop, plan.get(prop))

    def _check_cavity(self, feature):
        from engine.extrude import check_cavity
        def mm(prop):
            value = getattr(feature, prop, 0.0)
            return float(getattr(value, "Value", value))
        check_cavity(str(getattr(feature, "SideType", "One side")),
                     mm("Length"), mm("Length2"), mm("CapThickness"))

    def _mark_thin(self, feature, spec):
        """Épaisseurs sur la fonction : rééditables par ``set_params``."""
        props = [("FreeSolidThinType", "App::PropertyString"),
                 ("FreeSolidThinReversed", "App::PropertyBool"),
                 ("Thickness", "App::PropertyLength")]
        if spec["type"] == "deux":
            props.append(("Thickness2", "App::PropertyLength"))
        if spec["caps"]:
            props.append(("CapThickness", "App::PropertyLength"))
        for prop, prop_type in props:
            if prop not in feature.PropertiesList:
                feature.addProperty(prop_type, prop, "FreeSolid",
                                    "Paroi mince")
        feature.FreeSolidThinType = spec["type"]
        feature.FreeSolidThinReversed = spec["reversed"]
        feature.Thickness = spec["thickness"]
        if spec["type"] == "deux":
            feature.Thickness2 = spec["thickness2"]
        if spec["caps"]:
            feature.CapThickness = spec["caps"]

    def _thin_spec(self, obj):
        """Paroi mince d'une fonction (dict de ``thin_settings``) ou None."""
        kind = getattr(obj, "FreeSolidThinType", "")
        if not kind:
            return None
        def mm(prop):
            value = getattr(obj, prop, 0.0)
            return float(getattr(value, "Value", value))
        return {"type": kind, "thickness": mm("Thickness"),
                "thickness2": mm("Thickness2") if kind == "deux" else 0.0,
                "reversed": bool(getattr(obj, "FreeSolidThinReversed",
                                         False)),
                "caps": mm("CapThickness")}

    def _thin_chain(self, obj):
        """Liants de paroi mince d'une fonction (du premier au dernier) et
        l'esquisse source : ``([], None)`` pour une fonction pleine."""
        profile = self._first_profile(obj)
        linked = profile[0] if isinstance(profile, tuple) else profile
        chain = []
        while linked is not None and self._is_thin_helper(linked):
            chain.insert(0, linked)
            support = getattr(linked, "Support", None) or []
            linked = support[0][0] if support else None
        return chain, (linked if chain else None)

    def _thin_helpers(self, obj):
        """Tous les objets cachés d'une paroi mince, dans l'ordre du corps."""
        chain, _ = self._thin_chain(obj)
        group = getattr(obj.getParentGeoFeatureGroup(), "Group", None) or []
        return [o for o in group
                if o in chain or getattr(o, "FreeSolidThinOwner", "") == obj.Name]

    def _thin_owner(self, obj):
        """La fonction d'un objet caché de paroi mince, sinon l'objet."""
        owner = getattr(obj, "FreeSolidThinOwner", "") if obj else ""
        found = self._doc.getObject(owner) if owner else None
        return found or obj

    def _tip_with_helpers(self, obj):
        """Barre de retour sur une fonction : après sa cavité éventuelle."""
        features = [h for h in self._thin_helpers(obj) + [obj]
                    if h.isDerivedFrom("PartDesign::Feature")]
        if not features:
            return obj
        # La dernière dans le corps — un auxiliaire peut précéder sa
        # fonction (ajout d'un remplacement de face mixte).
        order = {o.Name: i for i, o in enumerate(
            getattr(obj.getParentGeoFeatureGroup(), "Group", None) or [])}
        return max(features, key=lambda o: order.get(o.Name, -1))

    def _sync_thin(self, obj):
        """Recopie les épaisseurs de la fonction dans ses liants, et ses
        conditions de fin dans sa cavité."""
        from engine.kernel import KernelError
        from engine.extrude import (
            ExtrudeError, thin_cap_offsets, thin_offsets, thin_settings)
        spec = self._thin_spec(obj)
        chain, _ = self._thin_chain(obj)
        if spec is None or not chain:
            return
        try:
            spec = thin_settings(**spec)
            if spec["caps"]:
                self._check_caps_conditions(obj)
                self._check_cavity(obj)
                outer, inner = thin_cap_offsets(spec)
                binders = [h for h in self._thin_helpers(obj)
                           if h.TypeId == "PartDesign::SubShapeBinder"
                           and not getattr(h, "FreeSolidArrival", "")]
                steps = [(outer, False), (inner, False)]
                chain = binders
                # Conditions rééditées : la cavité suit les côtés et le sens.
                for cavity in self._thin_helpers(obj):
                    if cavity.TypeId == "PartDesign::Pocket":
                        self._plan_cavity(obj, cavity)
            else:
                steps = thin_offsets(spec)
        except ExtrudeError as exc:
            raise KernelError(str(exc))
        if len(steps) != len(chain):
            raise KernelError("paroi mince incomplète : profil décalé absent")
        for binder, (offset, fill) in zip(chain, steps):
            binder.OffsetFill = fill
            binder.Offset = offset
            if self._WANTED_OFFSET in binder.PropertiesList:
                setattr(binder, self._WANTED_OFFSET, offset)

    def _set_thin_wall(self, obj, thin):
        """Réédition du genre de paroi mince d'une extrusion, d'une
        révolution ou d'un enlèvement : l'activer, la retirer (``thin``
        None), ou changer son type et ses extrémités fermées. Les liants décalés et la cavité
        sont refaits depuis l'esquisse ; l'axe de normale, le liant d'une
        esquisse d'un autre corps et ce qui fond d'autres corps restent.
        Le dispatch annule la transaction sur refus : tout ou rien."""
        from engine.kernel import KernelError
        from engine.extrudeaxis import keep_inside_problem
        body = obj.getParentGeoFeatureGroup()
        doc = self._require_doc()
        if thin is not None and not isinstance(thin, dict):
            raise KernelError("paroi mince : objet attendu")
        revolved = obj.TypeId in ("PartDesign::Revolution",
                                  "PartDesign::Groove")
        if obj.TypeId != "PartDesign::Pad":
            self._refuse_caps(thin)
        # L'axe d'une révolution se relit avant que son profil change.
        token = self._revolution_axis_token(obj) if revolved else None
        chain, root = self._thin_chain(obj)
        if not chain:
            root, subs = self._profile_of(obj)
            if thin and self._zone_frame(obj) is not None:
                raise KernelError(self.ZONES_NO_THIN)
            if thin and self._inside_profile(obj) is not None:
                raise KernelError(keep_inside_problem(None, thin=True))
        else:
            subs = self._binder_subs(chain[0])
        if root is None:
            raise KernelError("cette fonction n'a pas d'esquisse pour profil")
        owned = self._thin_helpers(obj)
        copy = self._profile_copy_of(obj)
        olds = [h for h in owned
                if h is not copy
                and (h in chain or (h.TypeId == "PartDesign::SubShapeBinder"
                                   and not getattr(h, "FreeSolidProfileCopy",
                                                   False)
                                   and not getattr(h, "FreeSolidArrival", "")
                                   and self._is_thin_helper(h)))]
        cavities = [h for h in owned if h.TypeId == "PartDesign::Pocket"
                    and self._is_thin_helper(h)]
        axis = None if revolved else self._sketch_normal_axis(owned)
        # La cavité quitte la chaîne du corps (la fonction suivante se
        # raccroche à la fonction), puis les liants partent.
        for cavity in cavities:
            body.removeObject(cavity)
            doc.removeObject(cavity.Name)
        if not thin:
            if root.getParentGeoFeatureGroup() is not body and copy is None:
                copy = self._profile_copy(body, root)
                self._own_thin_helpers(obj, [copy])
            obj.Profile = copy if copy is not None else root
        for old in olds:
            doc.removeObject(old.Name)
        if not thin:
            obj.FreeSolidThinType = ""
            if "CapThickness" in obj.PropertiesList:
                obj.CapThickness = 0
            if subs:
                self._take_contours(obj, root, subs)
            self._recompute()
            return self.get_tree()
        sketch = getattr(copy, "Support", None)
        sketch = sketch[0][0] if sketch else root
        spec, helpers = self._thin_profile(body, sketch, thin)
        if axis is None and not revolved:
            axis = self._new_normal_axis(body, sketch)
            helpers.insert(0, axis)
        self._own_thin_helpers(obj, helpers)
        if revolved:
            obj.Profile = helpers[-1]
            obj.ReferenceAxis = self._revolution_reference(
                sketch, token, body, obj, thin=True)
        else:
            self._link_profile(obj, sketch, helpers + [axis])
        self._mark_thin(obj, spec)
        if not spec["caps"] and "CapThickness" in obj.PropertiesList:
            obj.CapThickness = 0
        if copy is not None:
            # Le liant de l'esquisse d'un autre corps ne sert plus : les
            # liants décalés la prennent directement.
            doc.removeObject(copy.Name)
        if spec["caps"]:
            # La cavité vient juste après la fonction, même rééditée au
            # milieu du corps : le corps l'insère après sa barre.
            tip = body.Tip
            body.Tip = obj
            self._thin_cavity(body, obj, sketch, spec)
            cavity = next(h for h in self._thin_helpers(obj)
                          if h.TypeId == "PartDesign::Pocket")
            body.Tip = cavity if tip is obj else tip
        if subs:
            self._take_contours(obj, sketch, subs)
        self._recompute()
        if "Invalid" in (obj.State or ()) or obj.Shape.isNull():
            raise KernelError("la paroi mince ne se construit pas sur ce "
                              "profil")
        self._check_thin_nested(obj)
        return self.get_tree()

    def _remove_all(self, objects):
        doc = self._require_doc()
        for obj in reversed(objects):
            try:
                doc.removeObject(obj.Name)
            except Exception:
                pass

    def _apply_extrude(self, obj, kind, tip, vertex=None, to_body=None,
                       start=None, start_offset=None, start_face=None,
                       start_vertex=None, **params):
        """Pose les propriétés calculées par ``engine.extrude``. Renvoie
        les objets cachés du départ (sommet) et de l'arrivée (sommet,
        corps)."""
        from engine.kernel import KernelError
        from engine.extrude import ARRIVALS, ExtrudeError, extrude_settings
        try:
            props = extrude_settings(kind, **params)
        except (ExtrudeError, TypeError, ValueError) as exc:
            raise KernelError(str(exc))
        side = props.pop("SideType")
        if "SideType" in obj.PropertiesList:
            obj.SideType = side
        elif side == "Symmetric":
            obj.Midplane = True          # FreeCAD 1.0 : pas de SideType
        elif side == "Two sides":
            raise KernelError(
                "deuxième direction : FreeCAD {} requis".format("1.1"))
        for name, value in props.items():
            if name.startswith("UpToFace"):
                if tip is None:
                    raise KernelError(
                        "jusqu'à la face : la pièce n'a pas encore de face")
                value = (tip, ["Face{}".format(int(value) + 1)])
            setattr(obj, name, value)
        cond = params.get("cond")
        if cond == "corps" and to_body is None:
            raise KernelError("jusqu'au corps : cliquez le corps d'arrivée")
        for name, value in self._start_props(
                obj, tip, start, start_offset, start_face,
                start_vertex).items():
            setattr(obj, name, value)
        departure = self._departure_of(obj)
        helpers = [] if departure is None else [departure]
        if props.get("Offset"):
            self._set_face_offset(obj, props["Offset"])
        if cond not in ARRIVALS:
            return helpers
        try:
            helper, links = self._arrival_helper(
                obj, tip, vertex, to_body if cond == "corps" else None)
            for name, value in links.items():
                setattr(obj, name, value)
            if cond == "corps":
                self._aim_at_body(obj)
        except KernelError:
            self._remove_all([h for h in self._thin_helpers(obj)
                              if getattr(h, "FreeSolidArrival", "")])
            raise
        return helpers + [helper]

    #: Décalage demandé avant la face d'arrivée (négatif : au-delà).
    _FACE_OFFSET = "FreeSolidFaceOffset"

    def _set_face_offset(self, obj, wanted):
        """Pose le décalage client de la face d'arrivée : gardé tel quel,
        et ``Offset`` au signe le plus courant ; ``_refresh_face_offsets``
        le cale ensuite sur le résultat."""
        if self._FACE_OFFSET not in obj.PropertiesList:
            obj.addProperty("App::PropertyFloat", self._FACE_OFFSET,
                            "FreeSolid", "Décalage avant la face", 4)
        setattr(obj, self._FACE_OFFSET, float(wanted))
        obj.Offset = -float(wanted)

    def _refresh_face_offsets(self):
        """FreeCAD pousse la face d'arrivée au-delà quand le centre du
        profil tombe dessus, en deçà quand il tombe à côté : le signe de
        ``Offset`` se cale sur le résultat. Vrai si l'un a changé."""
        moved = False
        for obj in self._require_doc().Objects:
            wanted = getattr(obj, self._FACE_OFFSET, 0.0)
            if (not wanted or str(getattr(obj, "Type", "")) != "UpToFace"
                    or abs(abs(float(obj.Offset)) - abs(wanted)) > 1e-9):
                continue
            beyond = self._stops_beyond(obj)
            if beyond is not None and beyond != (wanted < 0):
                obj.Offset = -float(obj.Offset)
                moved = True
        return moved

    def _client_offset(self, obj):
        """Le décalage de ``obj`` dans les mots du panneau : positif avant
        la face, négatif au-delà."""
        size = abs(float(obj.Offset))
        beyond = self._stops_beyond(obj)
        if beyond is None:
            beyond = float(obj.Offset) > 0
        return -size if beyond else size

    def _stops_beyond(self, obj):
        """Vrai si ``obj`` dépasse sa face d'arrivée, faux s'il s'arrête
        avant, None si rien ne le dit."""
        if "Invalid" in (getattr(obj, "State", None) or ()) \
                or not float(obj.Offset):
            return None
        try:
            base, subs = obj.UpToFace
            face = base.Shape.getElement(subs[0])
            if face.Surface.TypeId != "Part::GeomPlane":
                # Une face courbe ne s'atteint que dessus.
                return float(obj.Offset) > 0
            normal = face.normalAt(0, 0)
            origin = face.CenterOfMass
            center = obj.Profile[0].Shape.BoundBox.Center
            sketch = self._profile_sketch(obj)
            if sketch is not None:
                # Vu de l'endroit d'où part la fonction, pas de l'esquisse.
                center = center + self._start_shift(
                    obj, center, sketch.Placement.Rotation.multVec(
                        self._app().Vector(0, 0, 1)))
            if (center - origin).dot(normal) > 0:
                normal = normal * -1
            reach = max(
                (obj.Placement.multVec(v.Point) - origin).dot(normal)
                for v in obj.AddSubShape.Vertexes)
        except Exception:  # noqa: BLE001 — rien de mesurable
            return None
        return None if abs(reach) < 1e-7 else reach > 0

    #: Conditions d'une extrusion que ``set_params`` réédite : propriété
    #: (``Type`` et ``Type2`` reçoivent la condition de la création) ->
    #: paramètre de ``engine.extrude.extrude_options``.
    _EXTRUDE_OPTIONS = {"Type": "cond", "Type2": "cond2",
                        "Midplane": "midplane", "Reversed": "reversed",
                        "TaperAngle": "taper", "TaperAngle2": "taper2",
                        "Offset": "offset"}
    _EXTRUDE_KINDS = {"PartDesign::Pad": "pad", "PartDesign::Pocket": "pocket"}

    def _extrude_state(self, obj):
        """Conditions de fin d'une extrusion ou d'un enlèvement, dans les
        mots de la création (``engine.extrude.extrude_state``), plus
        ``face`` : la face d'arrivée, numéro d'une face de la pièce à son
        rang (None sans elle), le sommet ou le corps d'arrivée
        (``_arrival_state``), le départ (``_start_state``), la direction
        (``_pull_state``) et ``keep_inside``. None sinon."""
        from engine.extrude import extrude_state
        kind = self._EXTRUDE_KINDS.get(getattr(obj, "TypeId", ""))
        if kind is None:
            return None
        props = {}
        for prop in ("SideType", "Type", "Type2", "Reversed", "TaperAngle",
                     "TaperAngle2", "Offset"):
            value = getattr(obj, prop, None)
            props[prop] = getattr(value, "Value", value)
        if "SideType" not in obj.PropertiesList:
            # FreeCAD 1.0 : un booléen pour le plan milieu.
            props["SideType"] = ("Symmetric" if getattr(obj, "Midplane", False)
                                 else "One side")
        props["Arrival"] = getattr(self._arrival_of(obj), "FreeSolidArrival",
                                   None)
        state = extrude_state(kind, props)
        if state is not None:
            state.update(self._arrival_state(obj))
            state.update(self._start_state(obj))
            state.update(self._pull_state(obj))
            state["keep_inside"] = self._inside_profile(obj) is not None
            if state["offset"]:
                state["offset"] = self._client_offset(obj)
            state["face"] = self._arrival_face(obj)
            # Premier volume de son corps : aucun « jusqu'à » ne l'arrête.
            state["alone"] = getattr(obj, "BaseFeature", None) is None
        return state

    @staticmethod
    def _arrival_face(obj):
        """La face d'arrivée de ``obj`` (« jusqu'à la face ») : son numéro
        (base 0) sur la pièce à son rang, celle d'où la création l'a
        cliquée. None sans face, ou sur un autre objet."""
        import re
        link = getattr(obj, "UpToFace", None)
        if link and getattr(link[0], "FreeSolidArrival", "") == "face":
            # Une révolution : le plan caché calé sur la face.
            link = (link[0].AttachmentSupport or [None])[0]
        if not link or link[0] is not getattr(obj, "BaseFeature", None):
            return None
        subs = link[1] or ()
        found = re.search(r"Face(\d+)$", str(subs[0])) if subs else None
        return int(found.group(1)) - 1 if found else None

    def _set_extrude_options(self, obj, options, previous, exprs_before,
                             face=None, ends=None):
        """Pose les conditions rééditées (``options`` : propriété de
        ``_EXTRUDE_OPTIONS`` -> valeur) par-dessus celles de la fonction.
        ``face`` : la face d'arrivée re-choisie, numéro d'une face de la
        pièce à son rang. ``ends`` : le sommet ou le corps d'arrivée et le
        départ, re-choisis (``_EXTRUDE_END_KEYS``). ``previous`` reçoit de
        quoi tout défaire (``set_params``)."""
        from engine.kernel import KernelError, _explain, parse_user_number
        from engine.extrude import ExtrudeError, extrude_options
        state = self._extrude_state(obj)
        if state is None:
            raise KernelError(
                "{} : conditions de fin que la réédition ne sait pas "
                "changer".format(obj.Label))
        was = {key: state.pop(key) for key in
               ("face", "alone", "axis", "axis_label", "keep_inside")
               + self._EXTRUDE_END_KEYS}
        was["cond"] = state["cond"]
        ends = dict(ends or {})
        for prop, value in options.items():
            name = self._EXTRUDE_OPTIONS[prop]
            if name in ("midplane", "reversed"):
                if not isinstance(value, bool) and not (
                        type(value) is int and value in (0, 1)):
                    raise KernelError("sens de l'extrusion : booléen attendu")
                value = bool(value)
            elif name in ("taper", "taper2", "offset"):
                number = (parse_user_number(value) if isinstance(value, str)
                          else value)
                if isinstance(number, bool) or not isinstance(
                        number, (int, float)):
                    raise KernelError(
                        "{} : valeur numérique attendue".format(name))
                value = float(number)
            elif name == "cond2":
                value = str(value) if value else None
            else:
                value = str(value)
            state[name] = value
        try:
            props = extrude_options(
                self._EXTRUDE_KINDS[obj.TypeId], **state)
        except ExtrudeError as exc:
            raise KernelError(str(exc))
        if face is not None:
            if props.get("Type") != "UpToFace":
                raise KernelError("face d'arrivée : la condition de fin "
                                  "n'est pas « jusqu'à la face »")
            base = getattr(obj, "BaseFeature", None)
            shape = getattr(base, "Shape", None)
            if base is None or shape is None or shape.isNull():
                raise KernelError(
                    "jusqu'à la face : la pièce n'a pas encore de face")
            if (type(face) is not int
                    or not 0 <= face < len(shape.Faces)):
                raise KernelError("face inconnue : {}".format(face))
            props["UpToFace"] = (base, ["Face{}".format(face + 1)])
        cond = state["cond"]
        base = getattr(obj, "BaseFeature", None)
        keys = ("start", "start_offset", "start_face", "start_vertex")
        if set(keys) & set(ends):
            start = {key: ends.get(key, was[key]) for key in keys}
            props.update(self._start_props(
                obj, base, start["start"], start["start_offset"],
                start["start_face"] if start["start"] == "face" else None,
                start["start_vertex"]))
        for key, name in (("vertex", "sommet"), ("to_body", "corps")):
            if ends.get(key) is not None and cond != name:
                raise KernelError("arrivée : la condition de fin ne prend "
                                  "pas ce choix")
        moved = (ends.get("vertex") is not None
                 or ends.get("to_body") is not None)
        if cond in ("sommet", "corps") and (moved or was["cond"] != cond):
            if cond == "corps" and not ends.get("to_body"):
                raise KernelError(
                    "jusqu'au corps : cliquez le corps d'arrivée")
            _, links = self._arrival_helper(
                obj, base, ends.get("vertex"),
                ends.get("to_body") if cond == "corps" else None)
            props.update(links)
        elif cond == "face" and was["cond"] == "sommet" and face is None:
            raise KernelError("jusqu'à la face : cliquez la face d'arrivée")
        for prop, link in (("Type", "UpToFace"), ("Type2", "UpToFace2")):
            if (props.get(prop) == "UpToFace" and link not in props
                    and not getattr(obj, link, None)):
                raise KernelError(
                    "jusqu'à la face : cliquez la face d'arrivée")
        side = props.pop("SideType")
        if "SideType" in obj.PropertiesList:
            props = {"SideType": side, **props}
        elif side == "Two sides":
            raise KernelError(
                "deuxième direction : FreeCAD {} requis".format("1.1"))
        else:
            props["Midplane"] = side == "Symmetric"
        for prop, value in props.items():
            previous.append((prop, exprs_before.get(prop),
                             getattr(obj, prop, None)))
            try:
                obj.setExpression(prop, None)
            except Exception:  # noqa: BLE001
                pass
            if prop == "Offset" and (value or getattr(
                    obj, self._FACE_OFFSET, 0.0)):
                previous.append((self._FACE_OFFSET, None,
                                 getattr(obj, self._FACE_OFFSET, 0.0)))
                self._set_face_offset(obj, value)
                continue
            try:
                setattr(obj, prop, value)
            except Exception as exc:  # noqa: BLE001
                raise KernelError(_explain(exc))
        if cond == "corps":
            self._aim_at_body(obj)

    def add_pocket(self, length=None, through=False, reversed=False,
                   sketch=None, midplane=False, cond=None, thin=None,
                   bodies=None, axis=None, keep_inside=False, zones=None,
                   **conditions):
        """Enlèvement extrudé de la dernière esquisse.

        Sans longueur (ou ``through``) : « À travers tout », l'option
        par défaut d'un enlèvement. ``cond`` et les autres conditions :
        voir ``engine.extrude``. ``bodies`` : les autres corps qu'il
        creuse, sans liste ceux qu'il traverse (``_cut_others``).
        ``axis`` : sa direction, comme l'extrusion. ``keep_inside`` : il
        garde ce que le profil entoure et ôte le reste ; sans ``bodies``,
        du corps actif seulement. ``zones`` : des zones de l'esquisse.
        """
        from engine.kernel import KernelError
        from engine.extrudeaxis import keep_inside_problem
        if cond is None:
            cond = "travers" if (through or length is None) else "borgne"
        if keep_inside:
            problem = keep_inside_problem(cond, conditions.get("cond2"),
                                          bool(thin))
            if problem:
                raise KernelError(problem)
            # Tout ce qui entoure le profil y passerait.
            bodies = [] if bodies is None else bodies
        body = self._require_body()
        tip = body.Tip
        profile = (self._get_sketch(sketch) if sketch is not None
                   else self._latest_sketch())
        if isinstance(thin, dict) and thin.get("caps"):
            raise KernelError(
                "extrémités fermées : réservées à l'extrusion")
        spec, helpers = self._thin_profile(body, profile, thin)
        try:
            helpers += self._profile_helpers(body, profile, helpers, zones)
        except Exception:
            self._remove_all(helpers)
            raise
        pocket = body.newObject("PartDesign::Pocket", "Pocket")
        self._link_profile(pocket, profile, helpers)
        try:
            helpers += self._set_pull(pocket, tip, axis)
            helpers += self._set_keep_inside(pocket, bool(keep_inside))
            helpers += self._apply_extrude(
                pocket, "pocket", tip, cond=cond, length=length,
                reversed=reversed, midplane=midplane, **conditions)
        except KernelError:
            self._remove_all([pocket] + helpers)
            raise
        pocket.Label = self._t("Enlèvement extrudé")
        if spec is not None:
            self._mark_thin(pocket, spec)
        self._own_thin_helpers(pocket, helpers)
        try:
            self._recompute()
            self._check_body_arrival(pocket)
            self._check_inside_left(pocket)
            self._cut_others(body, pocket, bodies)
            self._check_cuts(pocket)
        except KernelError:
            self._undo_cut_others(pocket)
            self._remove_all([pocket] + helpers)
            raise
        return self.get_tree()

    def add_datum_plane(self, base=None, face=None, offset=0.0, angle=0.0,
                        mode=None, **given):
        """Plan de référence : décalé (et incliné) d'un plan d'origine ou
        d'une face — le prérequis des pièces qui ne s'empilent pas sur
        les trois plans. ``mode`` : une autre façon de le définir, ses
        appuis dans ``given`` (``engine.refplanes.PLANE_MODES``)."""
        from engine.kernel import KernelError
        body = self._require_body()
        doc = self._require_doc()
        App = self._app()
        if mode not in (None, "offset"):
            return self._add_plane_by(body, mode, base=base, face=face,
                                      angle=angle or None, **given)
        if given:
            raise KernelError("propriété non éditable : {}".format(
                sorted(given)[0]))
        plane = body.newObject("PartDesign::Plane", "DatumPlane")
        if face is not None:
            tip = getattr(body, "Tip", None)
            if tip is None:
                raise KernelError("pas de solide pour porter ce plan")
            support = [(tip, ("Face{}".format(int(face) + 1),))]
        else:
            role = self._PLANE_ROLES.get(str(base or "XY").upper())
            if role is None:
                raise KernelError(
                    "plan inconnu « {} » — attendu XY, XZ ou YZ".format(base))
            support = [(self._origin_feature(role), ("",))]
        try:
            plane.AttachmentSupport = support
        except AttributeError:
            plane.Support = support
        plane.MapMode = "FlatFace"
        plane.AttachmentOffset = App.Placement(
            App.Vector(0, 0, float(offset)),
            App.Rotation(App.Vector(1, 0, 0), float(angle)))
        plane.Label = self._t("Plan de référence")
        try:
            self._recompute()
        except KernelError:
            doc.removeObject(plane.Name)
            raise
        return self.get_tree()

    def _add_plane_by(self, body, mode, **given):
        from engine.kernel import KernelError, _explain
        # Une esquisse ou une courbe porte un plan sans pièce.
        tip = (body.Tip if given.get("curve") is not None
               else self._solid_tip("pas de solide pour porter ce plan"))
        plane = body.newObject("PartDesign::Plane", "DatumPlane")
        try:
            self._define_plane(plane, tip, mode, **given)
            plane.Label = self._t("Plan de référence")
            self._recompute()
        except Exception as exc:  # noqa: BLE001
            helpers = self._thin_helpers(plane)
            self._remove_all(helpers + [plane])
            if isinstance(exc, KernelError):
                raise
            raise KernelError(_explain(exc))
        return self.get_tree()

    def add_loft(self, sketches, subtractive=False, ruled=False,
                 closed=False, merge=True, body=None, bodies=None,
                 start="none", end="none", guides=()):
        """Lissage (ou enlèvement) entre plusieurs profils —
        typiquement des esquisses posées sur des plans de référence.
        ``start``, ``end`` : « normal » fait partir la matière du premier
        profil, ou arriver sur le dernier, perpendiculairement à son plan
        (``engine/loftends.py``). ``guides`` : esquisses ou courbes 3D par
        où passe la matière (``engine/loftguides.py``).
        ``merge``, ``body``, ``bodies`` : comme l'extrusion
        (``_result_body``) ; un enlèvement creuse le corps actif, et
        ``bodies`` ou, sans liste, les corps qu'il traverse
        (``_cut_others``)."""
        from engine.kernel import (
            KernelError,
            label_for_type,
        )
        active = self._require_body()
        if not isinstance(sketches, (list, tuple)) or len(sketches) < 2:
            raise KernelError("un lissage demande au moins deux profils")
        ends = {"start": start, "end": end}
        self._check_loft_ends(ends, ruled, closed)
        self._check_loft_guides(guides, ends, ruled, closed)
        profiles = [self._get_sketch(str(n)) for n in sketches]
        guides = self._loft_guide_names(guides or [],
                                        [p.Name for p in profiles])
        if subtractive:
            body, made, fused = active, False, []
        else:
            body, made, fused = self._result_body(profiles, merge, body,
                                                  bodies=bodies)
        type_id = ("PartDesign::SubtractiveLoft" if subtractive
                   else "PartDesign::AdditiveLoft")
        helpers = []
        loft = None
        try:
            # Une esquisse d'un autre corps entre par un liant caché.
            links = []
            for sketch in profiles:
                copy = self._loft_copy(body, sketch)
                if copy is not None:
                    helpers.append(copy)
                links.append(copy or sketch)
            loft = body.newObject(type_id, type_id.split("::")[-1])
            loft.Profile = links[0]
            try:
                loft.Sections = links[1:]
            except TypeError:
                loft.Sections = [(p, ("",)) for p in links[1:]]
            loft.Ruled = bool(ruled)
            loft.Closed = bool(closed)
            loft.Label = label_for_type(type_id, self.lang)
            self._own_thin_helpers(loft, helpers)
            helpers += self._set_loft_ends(loft, ends)
            helpers += self._set_loft_guides(loft, guides)
            helpers += self._fuse_result(body, loft, fused)
            self._recompute()
            self._check_loft_result(loft, ends, guides)
            if subtractive:
                self._cut_others(body, loft, bodies)
        except Exception:
            if loft is not None:
                self._undo_cut_others(loft)
            self._remove_all(([body] if made else []) + helpers
                             + ([loft] if loft is not None else []))
            raise
        self._body = body
        return self.get_tree()

    #: Comment le profil d'un balayage tourne le long de sa trajectoire :
    #: il la suit, garde sa direction de départ, suit la courbure (une
    #: hélice) ou une courbe guide.
    _SWEEP_ORIENTATIONS = {"follow": "Standard", "fixed": "Fixed",
                           "curvature": "Frenet", "guide": "Auxiliary"}
    #: Coins vifs de la trajectoire. Sans traitement (« none », le défaut
    #: de FreeCAD), une trajectoire à angle droit perd en silence tout ce
    #: qui suit le coin : gardé pour les balayages d'avant, pas proposé.
    _SWEEP_CORNERS = {"miter": "Right corner", "round": "Round corner",
                      "none": "Transformed"}

    #: Courbes 3D qu'un balayage prend pour trajectoire ou courbe guide.
    _RAIL_CURVES = ("Part::Feature", "Part::Helix")

    @staticmethod
    def _sweep_choice(table, value):
        from engine.kernel import KernelError
        if str(value) not in table:
            raise KernelError(
                "balayage : option inconnue « {} » — attendu : {}".format(
                    value, ", ".join(table)))
        return table[str(value)]

    def _sweep_failure(self, pipe, exc):
        """Le refus d'un balayage : avec une courbe guide, FreeCAD dit
        seulement « command not done »."""
        from engine.kernel import KernelError
        if (pipe is None or str(getattr(pipe, "Mode", "")) != "Auxiliary"
                or "Invalid" not in (pipe.State or ())):
            return exc
        if self._sweep_twist(pipe) is not None:
            return KernelError(
                "balayage : le modeleur rate cette torsion — réduisez "
                "l'angle ou adoucissez la trajectoire")
        return KernelError(
            "balayage : la courbe guide ne couvre pas toute la trajectoire "
            "— prolongez-la un peu au-delà des deux bouts")

    def _set_sweep_guide(self, pipe, guide):
        """La courbe guide d'un balayage. ``AuxiliaryCurvilinear`` à faux :
        en 26.3, vrai (son défaut) gonfle le balayage hors de son profil."""
        self._set_link(pipe, "AuxiliarySpine", guide)
        pipe.AuxiliaryCurvilinear = False

    def add_sweep(self, profile=None, spine=None, subtractive=False,
                  merge=True, body=None, bodies=None, orientation="follow",
                  guide=None, corner="miter", diameter=None, twist=None):
        """Balayage (ou enlèvement) : un profil suit une
        trajectoire — deux esquisses, souvent sur des plans différents.
        ``orientation`` : ``_SWEEP_ORIENTATIONS`` ; ``guide`` : l'esquisse
        ou la courbe 3D qui oriente le profil (elle ne change pas sa
        taille) ; ``corner`` : ``_SWEEP_CORNERS``.
        ``diameter``, sans ``profile`` : un profil rond centré sur la
        trajectoire ; ``twist`` : le profil tourne de tant de degrés du
        départ à l'arrivée (``engine/sweepshape.py``).
        ``merge``, ``body``, ``bodies`` : comme l'extrusion
        (``_result_body``) ; un enlèvement creuse le corps actif, et
        ``bodies`` ou, sans liste, les corps qu'il traverse
        (``_cut_others``)."""
        from engine.kernel import (
            KernelError,
            label_for_type,
        )
        active = self._require_body()
        doc = self._require_doc()
        mode = self._sweep_choice(self._SWEEP_ORIENTATIONS, orientation)
        transition = self._sweep_choice(self._SWEEP_CORNERS, corner)
        if profile and diameter is not None:
            raise KernelError("balayage : une esquisse de profil ou un "
                              "diamètre, pas les deux")
        if not profile and diameter is None:
            raise KernelError("balayage : choisissez un profil, ou donnez le "
                              "diamètre d'un profil rond")
        if not profile:
            diameter = self._sweep_diameter(diameter)
        twist = self._sweep_angle(twist or 0)
        if twist:
            self._check_twist(orientation, not profile)
            mode = "Auxiliary"
        section = self._get_sketch(str(profile)) if profile else None
        # La trajectoire : une esquisse OU une courbe 3D (Part::Feature).
        path = self._sweep_rail(spine)
        if section is path:
            raise KernelError("profil et trajectoire doivent être "
                              "différents")
        rail = self._sweep_guide(
            guide, section.Name if section is not None else "",
            path.Name) if orientation == "guide" else None
        sketches = [o for o in (section, path, rail) if getattr(
            o, "TypeId", "") == "Sketcher::SketchObject"]
        if subtractive:
            body, made, fused = active, False, []
        else:
            body, made, fused = self._result_body(sketches, merge, body,
                                                  bodies=bodies)
        type_id = ("PartDesign::SubtractivePipe" if subtractive
                   else "PartDesign::AdditivePipe")
        binders = []
        helpers = []
        pipe = None

        def entering(source, label, curve_label):
            """``source``, ou le liant qui la fait entrer dans le corps."""
            if source.TypeId in self._RAIL_CURVES:
                # PartDesign n'accepte que des liens internes au corps
                # (« out of the allowed scope » sinon) : un SubShapeBinder
                # importe la courbe 3D dans le corps.
                binder = self._curve_binder(body, source, curve_label)
                binders.append(binder)
                doc.recompute()
                return binder
            # Esquisse d'un autre corps : un liant caché, comme le profil.
            copy = self._profile_copy(body, source, label)
            if copy is None:
                return source
            helpers.append(copy)
            return copy

        try:
            path = entering(path, "Trajectoire liée", "Trajectoire — {}")
            if rail is not None:
                rail = entering(rail, "Courbe guide liée",
                                "Courbe guide — {}")
            if section is None:
                copy = None
                section = self._new_sweep_round(body, path, diameter)
                helpers.append(section)
            else:
                copy = self._profile_copy(body, section)
            if twist:
                doc.recompute()   # la forme d'un liant
                rail = self._new_sweep_twist(body, path, twist)
                helpers.append(rail)
            if copy is not None:
                helpers.insert(0, copy)
                # FreeCAD ne prend en entier que le profil d'une esquisse ;
                # d'un liant, une seule face : le profil doit être d'un
                # seul tenant, ou une partie serait perdue.
                doc.recompute()
                if len(copy.Shape.Faces) != 1:
                    raise KernelError(
                        "balayage dans un autre corps : le profil doit "
                        "être d'un seul tenant")
            pipe = body.newObject(type_id, type_id.split("::")[-1])
            pipe.Profile = (copy, ["Face1"]) if copy is not None else section
            self._set_link(pipe, "Spine", path)
            if rail is not None:
                self._set_sweep_guide(pipe, rail)
            pipe.Mode = mode
            pipe.Transition = transition
            pipe.Label = label_for_type(type_id, self.lang)
            if not profile:
                self._sweep_size_prop(pipe, "Diameter", diameter)
            if twist:
                self._sweep_size_prop(pipe, "Twist", twist)
                pipe.Refine = False   # voir ``_refresh_sweeps``
            # Les liants partent avec le balayage, celui de la courbe 3D
            # compris : un corps neuf n'en garde rien.
            self._own_thin_helpers(
                pipe, helpers + binders)
            helpers += self._fuse_result(body, pipe, fused)
            self._recompute()
            self._check_sweep_shape(pipe)
            if subtractive:
                self._cut_others(body, pipe, bodies)
        except Exception as exc:
            refusal = self._sweep_failure(pipe, exc)
            if pipe is not None:
                self._undo_cut_others(pipe)
            self._remove_all(([body] if made else [])
                             + binders + helpers
                             + ([pipe] if pipe is not None else []))
            raise refusal
        self._body = body
        return self.get_tree()

    def _sweep_rail(self, name):
        """L'esquisse ou la courbe 3D ``name`` : une trajectoire ou une
        courbe guide."""
        from engine.kernel import KernelError
        rail = self._require_doc().getObject(str(name)) if name else None
        if (rail is None
                or rail.TypeId not in ("Sketcher::SketchObject",
                                       *self._RAIL_CURVES)
                or not getattr(rail, "Shape", None)
                or not rail.Shape.Edges):
            raise KernelError(
                "trajectoire inconnue : {} (esquisse ou courbe 3D)".format(
                    name))
        return rail

    def _sweep_guide(self, name, profile, spine):
        """La courbe guide ``name``, autre que le profil et la trajectoire
        (leurs noms)."""
        from engine.kernel import KernelError
        if not name:
            raise KernelError("balayage : choisissez la courbe guide")
        if str(name) in (profile, spine):
            raise KernelError("la courbe guide doit être différente du "
                              "profil et de la trajectoire")
        return self._sweep_rail(name)

    def _curve_binder(self, body, curve, label):
        """Le liant qui fait entrer une courbe 3D dans ``body``."""
        binder = body.newObject("PartDesign::SubShapeBinder", "SpineBinder")
        try:
            binder.Support = [(curve, ("",))]
        except TypeError:
            binder.Support = (curve, [""])
        binder.Label = self._t(label).format(curve.Label)
        return binder

    #: Lissages et balayages : leurs profils, leur trajectoire, se
    #: re-choisissent à la réédition (``_set_swept_params``).
    _SWEPT_TYPES = ("PartDesign::AdditiveLoft", "PartDesign::SubtractiveLoft",
                    "PartDesign::AdditivePipe", "PartDesign::SubtractivePipe")

    def _swept_source(self, obj, link):
        """L'esquisse ou la courbe 3D derrière un lien de ``obj`` : à
        travers le liant caché qui la fait entrer dans son corps."""
        target = self._as_object(link)
        if (getattr(target, "TypeId", "") == "PartDesign::SubShapeBinder"
                and getattr(target, "FreeSolidThinOwner", "") == obj.Name):
            support = getattr(target, "Support", None)
            if not support:
                return target  # une section calculée d'un lissage guidé
            first = support[0] if isinstance(support, list) else support
            return self._as_object(first)
        return target

    def _swept_spec(self, obj):
        """Ce que l'arbre dit d'un lissage (``profiles`` dans l'ordre,
        ``ruled``, ``closed``) ou d'un balayage (``profile``, ou
        ``diameter`` d'un profil rond, ``spine``, ``twist``) :
        ``{name, label}`` de chaque esquisse, à travers ses liants. None
        pour une autre fonction, ou un balayage à plusieurs sections."""
        if obj.TypeId not in self._SWEPT_TYPES:
            return None

        def entry(link):
            source = self._swept_source(obj, link)
            if source is None:
                return None
            out = {"name": source.Name, "label": source.Label}
            if source.TypeId in self._RAIL_CURVES:
                out["curve"] = True   # une courbe 3D, du dossier des surfaces
            return out

        if "Loft" in obj.TypeId:
            profiles = [entry(link) for link in self._loft_links(obj)]
            if None in profiles:
                return None
            return {"kind": "loft", "profiles": profiles,
                    "ruled": bool(obj.Ruled), "closed": bool(obj.Closed),
                    **self._loft_ends(obj),
                    "guides": [entry(link)
                               for link in self._loft_guides(obj)]}
        if getattr(obj, "Sections", None):
            return None
        circle, twist = self._sweep_round(obj), self._sweep_twist(obj)
        profile = None if circle else entry(obj.Profile)
        spine = entry(obj.Spine)
        if (profile is None and circle is None) or spine is None:
            return None

        def word(table, value):
            return next((key for key, prop in table.items()
                         if prop == str(value)), None)

        # Une orientation que la création n'offre pas (fichier fait dans
        # FreeCAD) : None, la réédition la laisse.
        spec = {"kind": "sweep", "profile": profile, "spine": spine,
                "orientation": word(self._SWEEP_ORIENTATIONS, obj.Mode),
                "corner": word(self._SWEEP_CORNERS, obj.Transition)}
        if circle is not None:
            spec["diameter"] = float(obj.Diameter)
        if twist is not None:
            spec.update(orientation="follow", twist=float(obj.Twist))
        elif spec["orientation"] == "guide":
            spec["guide"] = entry(obj.AuxiliarySpine)
        return spec

    def _swept_helpers(self, obj):
        """Les liants cachés de ``obj`` : esquisse d'un autre corps, courbe
        3D d'une trajectoire."""
        body = obj.getParentGeoFeatureGroup()
        return [o for o in (getattr(body, "Group", None) or [])
                if o.TypeId == "PartDesign::SubShapeBinder"
                and getattr(o, "FreeSolidThinOwner", "") == obj.Name]

    def _swept_link(self, obj, name, label, spine=False):
        """Le lien de ``obj`` vers l'esquisse ``name`` (ou, pour une
        trajectoire, une courbe 3D) : elle-même dans son corps, sinon un
        liant caché — celui qu'elle a déjà, ou un neuf posé juste avant
        elle. Renvoie ``(cible, liant neuf ou None)``."""
        from engine.kernel import KernelError
        doc = self._require_doc()
        source = doc.getObject(str(name)) if name else None
        kinds = (("Sketcher::SketchObject", *self._RAIL_CURVES) if spine
                 else ("Sketcher::SketchObject",))
        if (source is None or source.TypeId not in kinds
                or not getattr(source, "Shape", None)
                or not source.Shape.Edges):
            raise KernelError(
                "trajectoire inconnue : {} (esquisse ou courbe 3D)".format(name)
                if spine else "esquisse inconnue : {}".format(name))
        self._refuse_later_source(obj, source)
        body = obj.getParentGeoFeatureGroup()
        if source.getParentGeoFeatureGroup() is body:
            return source, None
        for helper in self._swept_helpers(obj):
            if self._swept_source(obj, helper) is source:
                return helper, None
        if source.TypeId in self._RAIL_CURVES:
            # Comme à la création : la courbe 3D entre par un liant.
            helper = self._curve_binder(
                body, source, "Courbe guide — {}" if label
                == "Courbe guide liée" else "Trajectoire — {}")
        else:
            copy_of = (self._loft_copy if "Loft" in obj.TypeId
                       else self._profile_copy)
            helper = copy_of(body, source, label)
        self._own_thin_helpers(obj, [helper])
        # Avant la fonction, comme à la création ; la pointe ne bouge pas.
        tip = body.Tip
        body.removeObject(helper)
        body.insertObject(helper, obj, False)
        body.Tip = tip
        return helper, helper

    def _set_swept_params(self, obj, values):
        """``set_params`` d'un lissage — ``profiles`` (noms d'esquisses, dans
        l'ordre du lissage), ``ruled``, ``closed``, ``start``, ``end``,
        ``guides`` — ou d'un balayage — ``profile``, ``spine``, ``orientation``, ``guide``,
        ``corner``, ``diameter`` (un profil rond remplace l'esquisse),
        ``twist`` (0 : sans). Une esquisse d'un autre corps entre par un liant caché,
        comme à la création ; celui d'un profil retiré part.
        Les autres clés (corps concernés, « Fusionner ») suivent par
        ``set_params``. Tout ou rien."""
        from engine.kernel import KernelError, _explain
        loft = "Loft" in obj.TypeId
        keys = (("profiles", "ruled", "closed", "start", "end", "guides")
                if loft
                else self._SWEEP_PICKS)
        values = dict(values)
        picks = {key: values.pop(key) for key in keys if key in values}
        doc = self._require_doc()
        turned = loft and bool(getattr(obj, self._LOFT_TURNED, False))
        if loft:
            self._turn_loft(obj, False)
        props = (("Profile", "Sections", "Ruled", "Closed") if loft
                 else ("Profile", "Spine", "AuxiliarySpine",
                       "AuxiliaryCurvilinear", "Mode", "Transition"))
        if loft and self._loft_sources(obj):
            props += (self._GUIDE_PROFILES, self._GUIDE_CURVES,
                      self._GUIDE_KEY)
        saved = [(prop, getattr(obj, prop)) for prop in props]
        exprs = dict(obj.ExpressionEngine or [])
        sizes = [(prop, exprs.get(prop), float(getattr(obj, prop)))
                 for prop in self._SWEEP_SIZES if prop in obj.PropertiesList]
        if loft and not self._loft_sources(obj):
            saved += [(self._GUIDE_PROFILES, []), (self._GUIDE_CURVES, [])]
        made = []
        try:
            if loft:
                guides = [entry["name"] for entry in
                          (self._swept_spec(obj) or {}).get("guides", [])]
                before = [self._swept_source(obj, link).Name
                          for link in self._loft_links(obj)]
                if {"profiles", "start", "end", "guides"} & set(picks):
                    # Les profils reprennent leur place, le temps de choisir.
                    self._set_loft_guides(obj, [])
                ends = {**self._loft_ends(obj), **{
                    side: picks[side] for side in ("start", "end")
                    if side in picks}}
                names = picks.get("profiles")
                if names is not None:
                    if (not isinstance(names, (list, tuple))
                            or len(names) < 2):
                        raise KernelError(
                            "un lissage demande au moins deux profils")
                    if len(set(map(str, names))) != len(names):
                        raise KernelError(
                            "lissage : un profil ne se prend qu'une fois")
                    links = []
                    for name in names:
                        link, new = self._swept_link(obj, name, "Profil lié")
                        made += [new] if new is not None else []
                        links.append(link)
                    obj.Profile = links[0]
                    try:
                        obj.Sections = links[1:]
                    except TypeError:
                        obj.Sections = [(p, ("",)) for p in links[1:]]
                for key, prop in (("ruled", "Ruled"), ("closed", "Closed")):
                    if key in picks:
                        if not isinstance(picks[key], bool):
                            raise KernelError(
                                "{} : booléen attendu".format(key))
                        setattr(obj, prop, picks[key])
                self._check_loft_ends(ends, obj.Ruled, obj.Closed)
                wanted = picks.get("guides", guides) or []
                self._check_loft_guides(wanted, ends, obj.Ruled, obj.Closed)
                wanted = self._loft_guide_names(
                    wanted, [str(n) for n in names or before])
                if {"profiles", "start", "end", "guides"} & set(picks):
                    made += self._set_loft_ends(obj, ends)
                    made += self._set_loft_guides(obj, wanted)
                # À rebours comme avant : les fonctions d'après gardent
                # les numéros de ses faces.
                self._turn_loft(obj, turned)
            else:
                spec = self._swept_spec(obj) or {}
                profile = str(picks.get("profile")
                              or (spec.get("profile") or {}).get("name", ""))
                if picks.get("profile") and "diameter" in picks:
                    raise KernelError("balayage : une esquisse de profil ou "
                                      "un diamètre, pas les deux")
                spine = str(picks.get("spine")
                            or spec.get("spine", {}).get("name", ""))
                if "diameter" in picks:
                    profile = ""
                if profile == spine:
                    raise KernelError("profil et trajectoire doivent être "
                                      "différents")
                if picks.get("profile"):
                    link, new = self._swept_link(obj, profile, "Profil lié")
                    if new is not None:
                        made.append(new)
                    if link.TypeId == "PartDesign::SubShapeBinder":
                        # D'un liant, FreeCAD ne balaie qu'une face : le
                        # profil doit être d'un seul tenant.
                        doc.recompute()
                        if len(link.Shape.Faces) != 1:
                            raise KernelError(
                                "balayage dans un autre corps : le profil "
                                "doit être d'un seul tenant")
                        link = (link, ["Face1"])
                    obj.Profile = link
                if "spine" in picks:
                    link, new = self._swept_link(obj, spine,
                                                 "Trajectoire liée",
                                                 spine=True)
                    if new is not None:
                        made.append(new)
                    self._set_link(obj, "Spine", link)
                made += self._set_sweep_round_pick(obj, picks, values)
                made += self._set_sweep_options(obj, picks, spec, profile,
                                                spine)
                made += self._set_sweep_twist_pick(obj, picks, spec, values,
                                                   made)
            if values:
                self._set_params(obj.Name, values)
            else:
                self._recompute()
            if loft:
                self._check_loft_result(obj, ends, wanted)
            else:
                self._check_sweep_shape(obj)
        except Exception as exc:  # noqa: BLE001
            if not loft:
                exc = self._sweep_failure(obj, exc)
            else:
                self._turn_loft(obj, False)
            for prop, value in saved:
                try:
                    setattr(obj, prop, value)
                except Exception:  # noqa: BLE001
                    pass
            self._restore_props(obj, sizes)
            if not loft and self._sweep_round(obj) is not None:
                self._aim_sweep_round(self._sweep_round(obj),
                                      self._as_object(obj.Spine))
            if loft:
                self._turn_loft(obj, turned)
            for helper in made:
                try:
                    doc.removeObject(helper.Name)
                except Exception:  # noqa: BLE001
                    pass
            try:
                self._recompute()
            except KernelError:
                pass  # l'état d'avant était sain : ne pas masquer exc
            message = (str(exc) if isinstance(exc, KernelError)
                       else _explain(exc))
            if message.endswith("la pièce n'a pas été modifiée"):
                raise KernelError(message)
            raise KernelError(
                "{} — la pièce n'a pas été modifiée".format(message))
        # Les liants des profils retirés partent.
        used = {self._as_object(link) for link in
                [obj.Profile] + list(getattr(obj, "Sections", None) or [])
                + [getattr(obj, "Spine", None),
                   getattr(obj, "AuxiliarySpine", None)]}
        used |= set(self._loft_sources(obj)) if loft else set()
        dropped = [h for h in self._swept_helpers(obj)
                   + [h for h in self._thin_helpers(obj)
                      if getattr(h, self._SWEEP_ROUND, False)]
                   if h not in used]
        # Une copie d'extrémité avant l'esquisse liée qu'elle suit.
        ends_dropped = loft and self._drop_loft_ends(obj)
        self._remove_all([h for h in dropped if h in doc.Objects])
        if dropped or ends_dropped:
            self._recompute()
        return self.get_tree()

    #: Clés de ``set_params`` d'un balayage.
    _SWEEP_PICKS = ("profile", "spine", "orientation", "guide", "corner",
                    "diameter", "twist")

    def _set_sweep_options(self, obj, picks, spec, profile, spine):
        """Orientation, courbe guide et coins re-choisis d'un balayage dont
        ``profile`` et ``spine`` sont les noms. Rend les liants neufs."""
        if "corner" in picks:
            obj.Transition = self._sweep_choice(
                self._SWEEP_CORNERS, picks["corner"])
        word = picks.get("orientation") or spec.get("orientation")
        mode = (self._sweep_choice(self._SWEEP_ORIENTATIONS, word)
                if word else str(obj.Mode))
        made = []
        if mode == "Auxiliary":
            guide = str(picks.get("guide")
                        or (spec.get("guide") or {}).get("name", ""))
            self._sweep_guide(guide, profile, spine)
            if "guide" in picks:
                link, new = self._swept_link(obj, guide, "Courbe guide liée",
                                             spine=True)
                self._set_sweep_guide(obj, link)
                made += [new] if new is not None else []
        elif getattr(obj, "AuxiliarySpine", None):
            obj.AuxiliarySpine = None
        obj.Mode = mode
        return made

    def add_helix(self, pitch, height, sketch=None, angle=0.0):
        """Hélice additive (ressort, filet réel) — le profil tourne autour
        de l'axe vertical de son esquisse, comme la révolution. ``angle``
        (°) l'évase en cône, comme à la réédition."""
        from engine.kernel import KernelError
        body = self._require_body()
        doc = self._require_doc()
        if float(pitch) <= 0 or float(height) <= 0:
            raise KernelError("pas et hauteur doivent être positifs")
        if not -90.0 < float(angle) < 90.0:
            raise KernelError("l'angle d'une hélice est entre -90° et 90°")
        profile = (self._get_sketch(sketch) if sketch is not None
                   else self._latest_sketch())
        helix = body.newObject("PartDesign::AdditiveHelix", "AdditiveHelix")
        helix.Profile = profile
        helix.ReferenceAxis = (profile, ["V_Axis"])
        helix.Pitch = float(pitch)
        helix.Height = float(height)
        helix.Angle = float(angle)
        helix.Label = self._t("Hélice")
        try:
            self._recompute()
        except KernelError:
            doc.removeObject(helix.Name)
            raise
        return self.get_tree()

    def _revolution_reference(self, profile, axis, body=None,
                              feature=None, made=None, thin=False):
        """Référence d'axe : axe d'esquisse, ligne, ou axe d'origine — dans
        ``body`` (le corps actif par défaut). Une esquisse d'un autre corps
        n'y est pas : son axe passe par une ligne cachée accrochée à elle
        (``made`` reçoit les nouvelles, ``feature`` garde la sienne) ;
        ``thin`` : de même pour une paroi mince."""
        from engine.kernel import KernelError
        body = body or self._require_body()
        # Une paroi mince : le profil est un liant, et FreeCAD 1.1 ne
        # trouve plus les axes de l'esquisse ; même détour.
        linked = (thin or profile.getParentGeoFeatureGroup() is not body
                  or (feature is not None
                      and self._zone_frame(feature) is not None)
                  or (feature is not None and bool(self._thin_chain(feature)[0])
                      and self._thin_spec(feature) is not None))
        token = str(axis or "vertical").strip() or "vertical"
        if token in self._SKETCH_AXES:
            if linked:
                return (self._sketch_axis_line(body, profile, token,
                                               feature, made), [""])
            return (profile, [self._SKETCH_AXES[token]])
        if token.upper() in self._AXIS_ROLES:
            return (self._origin_axis(token, body), [""])
        if datum_axis_name(token) is not None:
            return (self._datum_axis_in(token, body, feature), [""])
        if token.startswith("edge:"):
            # Une arête droite de la pièce, comptée à partir de 0 sur la
            # pièce au rang de la fonction — comme dans les modeleurs
            # courants, où l'on clique l'arête qui sert d'axe.
            base = (getattr(feature, "BaseFeature", None)
                    if feature is not None else getattr(body, "Tip", None))
            rank = self._revolution_edge_rank(base, token.split(":", 1)[1])
            # Une ligne cachée calée sur l'arête la porte : le lien direct
            # à une arête née de l'extrusion se perd quand sa cote change
            # (FreeCAD 1.1 n'en retrouve plus le nom).
            return (self._edge_axis_datum(base, rank, body), [""])
        if token.startswith("line:"):
            try:
                gid = int(token.split(":", 1)[1])
            except ValueError:
                gid = -1
            geometry = list(getattr(profile, "Geometry", []) or [])
            if gid < 0 or gid >= len(geometry):
                raise KernelError("l'axe de révolution doit être une ligne")
            geo = geometry[gid]
            if getattr(geo, "TypeId", "") != "Part::GeomLineSegment":
                raise KernelError("l'axe de révolution doit être une ligne")
            # La géométrie de construction n'est pas dans la forme de
            # l'esquisse, ni l'esquisse dans un autre corps : une ligne de
            # référence, cachée, la porte.
            if linked or self._is_construction(profile, gid, geo):
                return (self._axis_datum(profile, gid, body), [""])
            edge = 0
            for index, item in enumerate(geometry):
                if self._is_construction(profile, index, item):
                    continue
                edge += 1
                if index == gid:
                    return (profile, ["Edge{}".format(edge)])
            raise KernelError("l'axe de révolution doit être une ligne")
        raise KernelError(
            "axe de révolution inconnu « {} »".format(token))

    @staticmethod
    def _revolution_edge(base, rank):
        """L'arête droite ``rank`` (base 0) de la pièce ``base``."""
        from engine.kernel import KernelError
        shape = getattr(base, "Shape", None)
        edges = list(getattr(shape, "Edges", []) or []) if shape else []
        if not edges:
            raise KernelError("aucune arête : la pièce est vide")
        try:
            index = int(rank)
        except (TypeError, ValueError):
            index = -1
        if index < 0 or index >= len(edges):
            raise KernelError("arête inconnue : {}".format(rank))
        edge = edges[index]
        curve = getattr(edge, "Curve", None)
        if "Line" not in type(curve).__name__:
            raise KernelError("l'axe de révolution doit être une arête droite")
        return edge

    def _revolution_edge_rank(self, base, rank):
        """``rank`` vérifié : une arête droite de ``base``."""
        self._revolution_edge(base, rank)
        return int(rank)

    def _edge_axis_datum(self, base, rank, body=None):
        """Ligne de référence cachée, calée sur l'arête ``rank`` de
        ``base`` ; ``_refresh_edge_axes`` la recale après chaque
        reconstruction de la pièce."""
        body = body or self._require_body()
        for obj in body.Group:
            if (getattr(obj, "FreeSolidAxisTool", False)
                    and "AxisEdge" in obj.PropertiesList
                    and getattr(obj, "AxisBase", None) == base
                    and int(obj.AxisEdge) == int(rank)):
                self._place_edge_axis_datum(obj)
                return obj
        tip = getattr(body, "Tip", None)
        datum = body.newObject("PartDesign::Line", "AxisLine")
        datum.addProperty("App::PropertyBool", "FreeSolidAxisTool",
                          "FreeSolid", "Axe interne d'une révolution")
        datum.addProperty("App::PropertyLink", "AxisBase",
                          "FreeSolid", "Pièce dont l'arête sert d'axe")
        datum.addProperty("App::PropertyInteger", "AxisEdge",
                          "FreeSolid", "Arête d'axe, à son rang")
        datum.FreeSolidAxisTool = True
        datum.AxisBase = base
        datum.AxisEdge = int(rank)
        datum.MapMode = "Deactivated"
        try:
            datum.Visibility = False
        except Exception:
            pass
        self._place_edge_axis_datum(datum)
        if tip is not None and getattr(body, "Tip", None) is not tip:
            body.Tip = tip
        return datum

    def _place_edge_axis_datum(self, datum):
        """Cale la ligne sur son arête ; vrai si elle a bougé."""
        edge = self._revolution_edge(datum.AxisBase, int(datum.AxisEdge))
        p1 = edge.Vertexes[0].Point
        direction = edge.Vertexes[-1].Point.sub(p1)
        app = self._app()
        placement = app.Placement(
            p1, app.Rotation(app.Vector(0, 0, 1), direction))
        if datum.Placement.isSame(placement, 1e-9):
            return False
        datum.MapMode = "Deactivated"
        datum.Placement = placement
        return True

    def _refresh_edge_axes(self):
        """Après une reconstruction : les axes portés par une arête
        suivent la pièce (sa cote a pu changer). Vrai si l'un a bougé."""
        doc = getattr(self, "_doc", None)
        if doc is None:
            return False
        moved = self._refresh_reference_axes()
        for obj in list(doc.Objects):
            if not (getattr(obj, "FreeSolidAxisTool", False)
                    and "AxisEdge" in obj.PropertiesList):
                continue
            try:
                moved = self._place_edge_axis_datum(obj) or moved
            except Exception:  # noqa: BLE001 — l'arête a disparu : la
                pass           # fonction le dira à la reconstruction
        return moved

    def _sketch_axis_line(self, body, profile, token, feature=None,
                          made=None):
        """L'axe vertical ou horizontal d'une esquisse d'un autre corps :
        une ligne cachée accrochée à elle, qui suit sa fonction. Celle de
        ``feature`` resert à la réédition."""
        line = next((h for h in (self._thin_helpers(feature)
                                 if feature is not None else [])
                     if getattr(h, "FreeSolidSketchAxis", "")), None)
        if line is None:
            line = self._new_thin_helper(body, "PartDesign::Line",
                                         "SketchAxis", "Axe de l'esquisse")
            line.addProperty("App::PropertyString", "FreeSolidSketchAxis",
                             "FreeSolid", "Axe d'esquisse porté")
            line.Visibility = False
            if feature is not None:
                self._own_thin_helpers(feature, [line])
            if made is not None:
                made.append(line)
        line.AttachmentSupport = [(profile, "")]
        line.MapMode = "ObjectY" if token == "vertical" else "ObjectX"
        # « ObjectY » pose la ligne vers -Y de l'esquisse : retournée, elle
        # suit son axe vertical, et la révolution tourne du même côté.
        line.MapReversed = token == "vertical"
        line.FreeSolidSketchAxis = token
        return line

    def _axis_datum(self, profile, gid, body=None):
        """Ligne de référence cachée, calée sur une ligne de l'esquisse."""
        body = body or self._require_body()
        for obj in body.Group:
            if not getattr(obj, "FreeSolidAxisTool", False):
                continue
            if (getattr(obj, "AxisSketch", None) == profile
                    and int(getattr(obj, "AxisGeo", -1)) == int(gid)):
                self._place_axis_datum(obj, profile, gid)
                return obj
        tip = getattr(body, "Tip", None)
        datum = body.newObject("PartDesign::Line", "AxisLine")
        if "FreeSolidAxisTool" not in datum.PropertiesList:
            datum.addProperty("App::PropertyBool", "FreeSolidAxisTool",
                              "FreeSolid", "Axe interne d'une révolution")
            datum.addProperty("App::PropertyLink", "AxisSketch",
                              "FreeSolid", "Esquisse portée")
            datum.addProperty("App::PropertyInteger", "AxisGeo",
                              "FreeSolid", "Géométrie d'axe")
        datum.FreeSolidAxisTool = True
        datum.AxisSketch = profile
        datum.AxisGeo = int(gid)
        datum.MapMode = "Deactivated"
        try:
            datum.Visibility = False
        except Exception:
            pass
        self._place_axis_datum(datum, profile, gid)
        if tip is not None and getattr(body, "Tip", None) is not tip:
            body.Tip = tip
        return datum

    def _place_axis_datum(self, datum, profile, gid):
        from engine.kernel import KernelError
        geometry = list(getattr(profile, "Geometry", []) or [])
        if gid < 0 or gid >= len(geometry):
            raise KernelError("l'axe de révolution doit être une ligne")
        geo = geometry[gid]
        if getattr(geo, "TypeId", "") != "Part::GeomLineSegment":
            raise KernelError("l'axe de révolution doit être une ligne")
        p1 = profile.Placement.multVec(geo.StartPoint)
        p2 = profile.Placement.multVec(geo.EndPoint)
        direction = p2.sub(p1)
        if float(direction.Length) < 1e-9:
            raise KernelError("l'axe de révolution doit être une ligne")
        app = self._app()
        datum.MapMode = "Deactivated"
        datum.Placement = app.Placement(
            p1, app.Rotation(app.Vector(0, 0, 1), direction))

    def _sync_revolution_axes(self):
        """Recale les axes internes avant le recalcul du solide."""
        doc = getattr(self, "_doc", None)
        if doc is None:
            return
        for obj in list(doc.Objects):
            if not getattr(obj, "FreeSolidAxisTool", False):
                continue
            sketch = getattr(obj, "AxisSketch", None)
            if sketch is None:
                continue
            self._place_axis_datum(obj, sketch, int(getattr(obj, "AxisGeo", -1)))

    def _drop_unused_axis_tools(self):
        doc = self._require_doc()
        used = set()
        for obj in doc.Objects:
            for prop in ("ReferenceAxis", "Axis", "Direction", "Direction2"):
                try:
                    target = getattr(obj, prop, None)[0]
                except Exception:
                    continue
                if getattr(target, "FreeSolidAxisTool", False):
                    used.add(target.Name)
        for obj in list(doc.Objects):
            if getattr(obj, "FreeSolidAxisTool", False) and obj.Name not in used:
                try:
                    doc.removeObject(obj.Name)
                except Exception:
                    pass

    @staticmethod
    def _as_object(link):
        """Lien simple ou sous-lien ``(objet, [sous])`` → l'objet."""
        if isinstance(link, (list, tuple)) and link:
            return link[0]
        return link

    def _revolution_axis_token(self, obj):
        """Jeton d'axe relu sur la fonction (vertical par défaut)."""
        profile = (self._profile_sketch(obj)   # à travers un liant
                   or self._as_object(getattr(obj, "Profile", None)))
        ref = getattr(obj, "ReferenceAxis", None)
        try:
            target, subs = ref[0], ref[1]
        except Exception:
            return "vertical"
        sub = ""
        try:
            sub = str(list(subs)[0]) if subs else ""
        except Exception:
            sub = ""
        profile_name = getattr(profile, "Name", "") or ""
        target_name = getattr(target, "Name", "") or ""
        if (getattr(target, "FreeSolidAxisTool", False)
                and "AxisEdge" in target.PropertiesList):
            return "edge:{}".format(int(target.AxisEdge))
        datum = self._datum_axis_state(target)
        if datum is not None:
            return datum[0]
        if getattr(target, "FreeSolidAxisTool", False):
            return "line:{}".format(int(getattr(target, "AxisGeo", -1)))
        if getattr(target, "FreeSolidSketchAxis", ""):
            return str(target.FreeSolidSketchAxis)
        if (sub.startswith("Edge") and target_name != profile_name
                and target.isDerivedFrom("PartDesign::Feature")):
            # Une arête de la pièce : son numéro au rang de la fonction.
            rank = self._element_at_rank(
                getattr(obj, "BaseFeature", None), target, sub)
            return "edge:{}".format(rank) if rank is not None else "vertical"
        if target_name and target_name == profile_name:
            if sub == "H_Axis":
                return "horizontal"
            if sub.startswith("Edge"):
                try:
                    wanted = int(sub[4:])
                except ValueError:
                    return "vertical"
                edge = 0
                for index, geo in enumerate(getattr(profile, "Geometry", []) or []):
                    if self._is_construction(profile, index, geo):
                        continue
                    edge += 1
                    if edge == wanted:
                        return "line:{}".format(index)
                return "vertical"
            return "vertical"
        for token, role in self._AXIS_ROLES.items():
            if target_name == role or target_name.startswith(role):
                return token
        return "vertical"

    def _revolution_state(self, obj):
        from engine.revolvesides import (
            can_stop_at_face, has_second_angle, is_midplane, stops_at_face)
        profile = self._profile_sketch(obj)   # à travers un liant
        to_face = stops_at_face(obj)
        axis = self._revolution_axis_token(obj)
        return {
            "axis": axis,
            # Le nom affiché de l'axe de référence, sinon None.
            "axis_label": self._axis_label(axis),
            "angle": self._prop_float(obj, "Angle"),
            "reversed": bool(getattr(obj, "Reversed", False)),
            "midplane": is_midplane(obj),
            # Deux directions : l'angle de la seconde, sinon None.
            "angle2": (self._prop_float(obj, "Angle2")
                       if has_second_angle(obj) else None),
            "profile": getattr(profile, "Name", "") or "",
            # « angle », ou « face » : elle s'arrête sur une face de la
            # pièce à son rang.
            "cond": "face" if to_face else "angle",
            "face": self._arrival_face(obj) if to_face else None,
            # Rien avant elle, ou un FreeCAD qui ne sait pas : pas de face.
            "to_face": (getattr(obj, "BaseFeature", None) is not None
                        and can_stop_at_face(obj)),
        }

    def _face_stop(self, obj, base, face):
        """La référence ``UpToFace`` d'une révolution qui s'arrête sur la
        face ``face`` (base 0) de ``base``, la pièce d'avant elle. Une face
        plane passe par un plan caché calé sur elle : le modeleur la
        prolonge alors sous un profil plus grand qu'elle, au lieu de la
        contourner."""
        from engine.kernel import KernelError
        from engine.revolvesides import can_stop_at_face
        if not can_stop_at_face(obj):
            raise KernelError(
                "révolution jusqu'à la face : FreeCAD {} requis".format(
                    "26.3"))
        shape = getattr(base, "Shape", None)
        if base is None or shape is None or shape.isNull():
            raise KernelError(
                "jusqu'à la face : la pièce n'a pas encore de face")
        if face is None:
            raise KernelError("jusqu'à la face : cliquez la face d'arrivée")
        if type(face) is not int or not 0 <= face < len(shape.Faces):
            raise KernelError("face inconnue : {}".format(face))
        name = "Face{}".format(face + 1)
        if shape.Faces[face].Surface.TypeId != "Part::GeomPlane":
            return (base, [name])
        helper = self._new_arrival(obj.getParentGeoFeatureGroup(),
                                   "PartDesign::Plane", "face",
                                   "Plan d'arrivée", obj)
        helper.AttachmentSupport = [(base, name)]
        helper.MapMode = "FlatFace"
        helper.recompute()
        return (helper, [""])

    def _check_face_stops(self):
        """Après reconstruction : chaque révolution arrêtée par une face
        l'est sur tout son profil. Sinon FreeCAD tourne au-delà, ou vide la
        pièce, sans rien dire : notée en erreur (``_frozen_failures``)."""
        from engine.revolvesides import FACE_AT_START, stops_at_face
        for obj in self._require_doc().Objects:
            if (obj.TypeId in ("PartDesign::Revolution", "PartDesign::Groove")
                    and stops_at_face(obj)
                    and not getattr(obj, "Suppressed", False)
                    and "Invalid" not in (obj.State or ())):
                if self._starts_on_face(obj):
                    self._frozen_failures[obj.Name] = FACE_AT_START
                elif not self._reaches_face(obj):
                    self._frozen_failures[obj.Name] = "face d'arrivée manquée"

    def _starts_on_face(self, obj):
        """Le profil de ``obj`` est-il déjà dans le plan de sa face
        d'arrivée ? FreeCAD y tourne de trois quarts de tour ou plus, au
        lieu d'un demi, sans rien dire."""
        try:
            target, _subs = obj.UpToFace
            if not getattr(target, "FreeSolidArrival", ""):
                return False
            normal = target.Placement.Rotation.multVec(
                self._app().Vector(0, 0, 1))
            profile = self._as_object(obj.Profile).Shape
            return all(abs((p - target.Placement.Base).dot(normal)) < 1e-6
                       for edge in profile.Edges
                       for p in edge.discretize(7))
        except Exception:  # noqa: BLE001 — rien de sûr : FreeCAD tranche
            return False

    def _reaches_face(self, obj):
        """Tout le profil de ``obj`` rencontre-t-il, en tournant, sa face
        d'arrivée ? Le plan d'une face plane compte entier."""
        import Part
        from engine.revolvesides import circle_meets_plane
        try:
            if not obj.Shape.Solids:
                return False
            target, subs = obj.UpToFace
            profile = self._as_object(obj.Profile).Shape
            points = self._profile_points(profile)
            for edge in profile.Edges:
                points += edge.discretize(7)
            base, axis = obj.Base, obj.Axis
            axis = axis / axis.Length
            if getattr(target, "FreeSolidArrival", ""):
                normal = target.Placement.Rotation.multVec(
                    self._app().Vector(0, 0, 1))
                return all(circle_meets_plane(
                    p, base, axis, target.Placement.Base, normal)
                    for p in points)
            face = target.Shape.getElement(subs[0])
        except Exception:  # noqa: BLE001 — rien de sûr : FreeCAD tranche
            return True
        for point in points:
            center = base + axis * (point - base).dot(axis)
            radius = (point - center).Length
            ring = (Part.makeCircle(radius, center, axis) if radius > 1e-7
                    else Part.Vertex(center))
            if face.distToShape(ring)[0] > 1e-5:
                return False
        return True

    def _set_revolution_end(self, obj, cond, face, previous):
        """Réédition de l'arrêt : ``cond`` (« angle », « face » ou None,
        inchangée) et ``face``, sur la pièce au rang de ``obj``."""
        from engine.kernel import KernelError, _explain
        from engine.revolvesides import (
            TO_FACE, set_midplane, set_second_angle, side_props,
            stops_at_face)
        was = stops_at_face(obj)
        if cond not in (None, "angle", "face"):
            raise KernelError("condition de fin inconnue : {}".format(cond))
        to_face = was if cond is None else cond == "face"
        if not to_face:
            if face is not None:
                raise KernelError("face d'arrivée : la condition de fin "
                                  "n'est pas « jusqu'à la face »")
            if not was:
                return
        for prop in side_props(obj) + ("UpToFace",):
            previous.append((prop, None, getattr(obj, prop, None)))
        try:
            if to_face:
                if face is not None or not was:
                    obj.UpToFace = self._face_stop(
                        obj, getattr(obj, "BaseFeature", None), face)
                set_midplane(obj, False)
                set_second_angle(obj, None)
                obj.Type = TO_FACE
            else:
                obj.Type = "Angle"
                obj.UpToFace = None
        except KernelError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise KernelError(_explain(exc))

    def _sketch_line_axes(self, sk):
        """Lignes de l'esquisse proposées comme axe de révolution."""
        lines = []
        try:
            geometry = list(sk.Geometry)
        except Exception:
            return lines
        for gid, geo in enumerate(geometry):
            if getattr(geo, "TypeId", "") != "Part::GeomLineSegment":
                continue
            lines.append({
                "id": int(gid),
                "construction": bool(self._is_construction(sk, gid, geo)),
                "x1": round(float(geo.StartPoint.x), 2),
                "y1": round(float(geo.StartPoint.y), 2),
                "x2": round(float(geo.EndPoint.x), 2),
                "y2": round(float(geo.EndPoint.y), 2),
            })
        return lines

    def _revolved(self, type_id, angle, sketch, axis=None,
                  reversed=False, midplane=False, merge=True, body=None,
                  bodies=None, angle2=None, cond=None, face=None,
                  thin=None, zones=None):
        """Révolution ou gorge : même axe, ajout ou enlèvement.

        Sans axe, l'axe vertical de l'esquisse — le profil se dessine à
        côté. ``axis`` peut être ``horizontal``, ``line:<id>`` (une ligne
        de l'esquisse, de construction de préférence) ou ``X``, ``Y``, ``Z``.
        ``merge``, ``body``, ``bodies`` : comme l'extrusion
        (``_result_body``) ; une gorge creuse le corps actif, et ``bodies``
        ou, sans liste, les corps qu'elle traverse (``_cut_others``).
        ``angle2`` : deux directions, l'angle de la seconde (la somme ne
        dépasse pas un tour). ``axis`` peut aussi être ``edge:<n>``, une
        arête droite de la pièce. ``cond`` « face » : elle s'arrête sur
        ``face``, une face de la pièce, au lieu d'un angle. ``thin`` :
        paroi mince, voir ``engine.extrude.thin_settings``. ``zones`` : des
        zones de l'esquisse (``engine.sketchzones``).
        """
        from engine.kernel import KernelError, label_for_type
        from engine.revolvesides import (
            TO_FACE, set_midplane, set_second_angle)
        active = self._require_body()
        degrees, second = self._revolution_angles(angle, angle2, midplane)
        if cond not in (None, "angle", "face"):
            raise KernelError("condition de fin inconnue : {}".format(cond))
        to_face = cond == "face"
        if to_face and (second is not None or midplane):
            raise KernelError(self._ONE_WAY_TO_FACE)
        self._refuse_caps(thin)
        profile = (self._get_sketch(sketch) if sketch is not None
                   else self._latest_sketch())
        if type_id == "PartDesign::Revolution":
            if to_face and not merge:
                raise KernelError(self._NEW_BODY_BY_ANGLE)
            body, made, fused = self._result_body(
                [profile], merge, body, {"cond": "face"} if to_face else None,
                bodies=bodies)
        else:
            body, made, fused = active, False, []
        tip = body.Tip  # la face visée appartient à l'état d'avant
        helpers = []
        feature = None
        try:
            spec, helpers = self._thin_profile(body, profile, thin)
            if zones and helpers:
                raise KernelError(self.ZONES_NO_THIN)
            if zones:
                copy = self._new_zone_frame(
                    body, profile, self._zones_spec(profile, zones))
            else:
                copy = (helpers[-1] if helpers
                        else self._profile_copy(body, profile))
            if copy is not None and copy not in helpers:
                helpers.append(copy)
            reference = self._revolution_reference(profile, axis, body,
                                                   made=helpers,
                                                   thin=spec is not None
                                                   or bool(zones))
            feature = body.newObject(type_id, type_id.split("::")[-1])
            feature.Profile = copy or profile
            feature.ReferenceAxis = reference
            feature.Angle = degrees
            if spec is not None:
                self._mark_thin(feature, spec)
            if to_face:
                feature.UpToFace = self._face_stop(feature, tip, face)
                feature.Type = TO_FACE
            if second is not None:
                set_second_angle(feature, second)
            if reversed:
                feature.Reversed = True
            if midplane:
                set_midplane(feature, True)
            feature.Label = label_for_type(type_id, self.lang)
            self._own_thin_helpers(feature, helpers)
            helpers += [h for h in self._thin_helpers(feature)
                        if h not in helpers]   # le plan d'arrivée
            helpers += self._fuse_result(body, feature, fused)
            self._drop_unused_axis_tools()
            self._recompute()
            if type_id == "PartDesign::Groove":
                self._cut_others(body, feature, bodies)
                self._check_cuts(feature)
        except Exception:
            if feature is not None:
                self._undo_cut_others(feature)
            self._remove_all(([body] if made else []) + helpers
                             + ([feature] if feature is not None else []))
            self._drop_unused_axis_tools()
            raise
        self._body = body
        return self.get_tree()

    _ONE_WAY_TO_FACE = ("révolution jusqu'à la face : une seule direction, "
                        "sans plan milieu")
    _NEW_BODY_BY_ANGLE = ("nouveau corps : la révolution se donne par son "
                          "angle, aucune face ne l'arrête")

    @staticmethod
    def _refuse_caps(thin):
        """Les extrémités fermées d'une paroi mince : l'extrusion seule."""
        from engine.kernel import KernelError
        if isinstance(thin, dict) and thin.get("caps"):
            raise KernelError(
                "extrémités fermées : réservées à l'extrusion")

    @staticmethod
    def _revolution_angles(angle, angle2=None, midplane=False):
        """``(angle, angle2 ou None)`` vérifiés : chacun dans ]0, 360], la
        somme dans un tour, pas de plan milieu avec deux directions."""
        from engine.kernel import KernelError

        def degrees(value):
            try:
                number = float(value)
            except (TypeError, ValueError):
                raise KernelError("angle de révolution invalide")
            if not (number > 0 and number <= 360):
                raise KernelError("angle de révolution invalide")
            return number

        first = degrees(angle)
        if angle2 is None:
            return first, None
        second = degrees(angle2)
        if midplane:
            raise KernelError(
                "révolution : plan milieu et deux directions s'excluent")
        if first + second > 360 + 1e-9:
            raise KernelError(
                "révolution : les deux angles dépassent un tour")
        return first, second

    def add_revolution(self, angle=360.0, sketch=None, axis=None,
                       reversed=False, midplane=False, merge=True,
                       body=None, bodies=None, angle2=None, cond=None,
                       face=None, thin=None, zones=None):
        """Révolution. ``merge`` faux : un nouveau corps ; ``body`` : le
        corps où fusionner ; ``bodies`` : d'autres corps qui s'y fondent ;
        ``angle2`` : deux directions ; ``cond`` « face » et ``face`` :
        jusqu'à une face ; ``thin`` : paroi mince."""
        return self._revolved(
            "PartDesign::Revolution", angle, sketch, axis=axis,
            reversed=reversed, midplane=midplane, merge=merge, body=body,
            bodies=bodies, angle2=angle2, cond=cond, face=face, thin=thin,
            zones=zones)

    def add_groove(self, angle=360.0, sketch=None, axis=None,
                   reversed=False, midplane=False, bodies=None, angle2=None,
                   cond=None, face=None, thin=None, zones=None):
        """Enlèvement par révolution. ``bodies`` : les autres corps qu'il
        creuse, sans liste ceux qu'il traverse (``_cut_others``)."""
        return self._revolved(
            "PartDesign::Groove", angle, sketch, axis=axis,
            reversed=reversed, midplane=midplane, bodies=bodies,
            angle2=angle2, cond=cond, face=face, thin=thin, zones=zones)

    def _last_solid_feature(self):
        """The feature a pattern/mirror duplicates: the latest one that
        adds or removes matter. A dress-up counts: alone, it only repeats
        where the part is alike (``engine/dresscopies.py``).
        """
        from engine.kernel import KernelError
        body = self._require_body()
        features = [o for o in body.Group
                    if o.isDerivedFrom("PartDesign::FeatureAddSub")
                    and not self._is_repeat_tool(o)]
        if not features:
            raise KernelError("aucune fonction à répéter — créez d'abord "
                              "un bossage ou un enlèvement de matière")
        return features[-1]

    def _pattern_catalog(self, body=None):
        """Catalogue {nom: {in_body, is_addsub, label}} du document ;
        ``in_body`` : dans ``body`` (le corps actif par défaut) ;
        ``is_addsub`` : ce qui se répète, une autre répétition comprise."""
        body = body or self._require_body()
        doc = self._require_doc()
        in_body = {o.Name for o in body.Group}
        catalog = {}
        for obj in doc.Objects:
            is_addsub = False
            try:
                is_addsub = (self._repeats_features(obj)
                             or obj.isDerivedFrom("PartDesign::FeatureAddSub")
                             and not self._is_repeat_tool(obj))
            except Exception:
                is_addsub = False
            catalog[obj.Name] = {
                "in_body": obj.Name in in_body,
                "is_addsub": is_addsub,
                "label": obj.Label,
            }
        return catalog

    def _pattern_originals(self, features):
        """Fonctions à répéter : ``features`` ou la dernière additive."""
        from engine.kernel import resolve_pattern_originals
        if features is None:
            return [self._last_solid_feature()]
        names = resolve_pattern_originals(features, self._pattern_catalog())
        doc = self._require_doc()
        return [doc.getObject(name) for name in names]

    def _transform(self, type_id, configure, features=None, scope=None):
        """Répétition ou symétrie des fonctions ``features`` du corps
        actif. ``scope`` : autres corps que ses enlèvements de matière
        creusent aussi ; sans liste, ceux que ses occurrences traversent
        (``engine/bodyscope.py``)."""
        from engine.kernel import (
            KernelError,
            label_for_type,
        )
        body = self._require_body()
        doc = self._require_doc()
        originals = self._pattern_originals(features)
        before = body.Tip
        # Une répétition répétée passe par des étapes cachées
        # (engine/repeatpattern.py).
        originals, tools = self._new_repeat_tools(body, originals, before)
        feature = body.newObject(type_id, type_id.split("::")[-1])
        if tools:
            feature.BaseFeature = tools[-1]
            self._own_thin_helpers(feature, tools)
        feature.Originals = originals
        try:
            configure(feature)
        except KernelError:
            self._drop_failed_feature(body, doc, feature, before)
            self._remove_all(tools)
            raise
        feature.Label = label_for_type(type_id, self.lang)
        # FreeCAD 1.0 laisse le Tip sur l'original après newObject d'un
        # Transformed : la répétition existe alors sans devenir le solide
        # du corps (volume inchangé). Un Body n'a qu'un solide — les copies
        # disjointes sont jetées ; on pose le Tip pour que la fusion compte.
        previous = before if tools else body.Tip
        body.Tip = feature
        try:
            self._recompute()
            self._check_pattern_dressing(feature)
            self._mark_scope_instances(feature)
            self._cut_others(body, feature, scope)
        except KernelError:
            # Refusée : la pointe revient où elle était, sinon le corps
            # resterait sans solide.
            self._drop_scope(feature)
            body.Tip = previous
            doc.removeObject(feature.Name)
            self._remove_all(tools)
            raise
        return self.get_tree()

    def add_mirror(self, plane="YZ", features=None, scope=None, face=None,
                   datum=None):
        """Symétrie d'une ou plusieurs fonctions par rapport à un plan
        d'origine (XY/XZ/YZ = Dessus/Face/Droite) ou, comme dans les
        modeleurs courants, à une face plane de la pièce (``face`` :
        numéro 0-based) ou à un plan de référence du corps (``datum`` :
        son nom) — l'un ou l'autre prioritaire sur ``plane``.

        ``features`` : noms des fonctions à symétriser. Absent : la
        dernière fonction additive ou soustractive du corps actif.
        ``scope`` : corps concernés, voir ``_transform``.
        """
        from engine.kernel import KernelError
        if datum is not None:
            link = self._mirror_datum_link(self._require_body(), datum)
        elif face is not None:
            tip = self._require_body().Tip
            if tip is None:
                raise KernelError("aucune face : la pièce est vide")
            link = self._mirror_face_link(tip, face)
        else:
            role = self._PLANE_ROLES.get(str(plane).upper())
            if role is None:
                raise KernelError(
                    "plan inconnu « {} » — attendu XY, XZ ou YZ".format(plane))
            link = (self._origin_feature(role), [""])

        def configure(feature):
            feature.MirrorPlane = link
        return self._transform("PartDesign::Mirrored", configure,
                               features=features, scope=scope)

    def _mirror_datum_link(self, body, datum):
        """Plan de symétrie : un plan de référence du corps ``body``."""
        from engine.kernel import KernelError
        obj = self._require_doc().getObject(str(datum))
        if (obj is None or obj.TypeId != "PartDesign::Plane"
                or obj.getParentGeoFeatureGroup() != body):
            raise KernelError(
                "plan de référence inconnu : {}".format(datum))
        return (obj, [""])

    @staticmethod
    def _mirror_face_link(base, face):
        """Plan de symétrie pris sur une face plane de ``base``."""
        from engine.kernel import KernelError
        faces = base.Shape.Faces if base is not None else []
        if type(face) is not int or not 0 <= face < len(faces):
            raise KernelError("face inconnue : {}".format(face))
        try:
            planar = faces[face].findPlane() is not None
        except Exception:  # noqa: BLE001
            planar = False
        if not planar:
            raise KernelError("symétrie : choisissez une face plane")
        return (base, ["Face{}".format(face + 1)])

    def _origin_axis(self, axis, body=None):
        from engine.kernel import KernelError
        role = self._AXIS_ROLES.get(str(axis).upper())
        if role is None:
            raise KernelError(
                "axe inconnu « {} » — attendu X, Y ou Z".format(axis))
        return self._origin_feature(role, body)

    def _pattern_direction(self, axis, edge, edge_body=None, circular=False):
        """Direction d'une répétition : arête droite de la pièce (numéro
        d'arête 0-based), ou du corps ``edge_body``, sinon axe d'origine.
        ``circular`` : l'axe d'une arête ronde de ce corps convient."""
        from engine.kernel import KernelError
        if edge is not None:
            body, other = self._require_body(), self._edge_body(edge_body)
            if other is not body:
                return (self._other_edge_line(edge, other, body, circular),
                        [""])
            tip = self._require_body().Tip
            if tip is None:
                raise KernelError("aucune arête : la pièce est vide")
            return (tip, ["Edge{}".format(int(edge) + 1)])
        if datum_axis_name(axis) is not None:
            return (self._datum_axis_in(axis, self._require_body()), [""])
        return (self._origin_axis(axis), [""])

    def add_linear_pattern(self, length, count, axis="X", features=None,
                           edge=None, spacing=False, reversed=False,
                           length2=None, count2=None, axis2=None, edge2=None,
                           reversed2=False, scope=None, skip=None,
                           edge_body=None):
        """Réseau linéaire d'une ou plusieurs fonctions le long d'un axe
        ou d'une arête droite — et, avec ``count2``, d'une deuxième
        direction (``axis2`` ou ``edge2``, ``length2``) : un quadrillage.

        ``length`` : longueur totale (par défaut) ou, avec ``spacing``,
        pas entre deux occurrences (de même pour ``length2``).
        ``features`` : noms des fonctions à répéter. Absent : la dernière
        fonction additive ou soustractive. ``scope`` : corps concernés,
        voir ``_transform``. ``skip`` : occurrences à sauter
        (``engine/skipinstances.py``). ``edge_body`` : le corps de ``edge``,
        s'il n'est pas l'actif ; la répétition suit cette arête.
        """
        from engine.kernel import KernelError
        direction = self._pattern_direction(axis, edge, edge_body)
        occurrences = int(count)
        if occurrences < 2:
            raise KernelError("au moins 2 occurrences")
        second = None
        if count2 is not None and int(count2) > 1:
            if length2 is None or float(length2) <= 0:
                raise KernelError("indiquez la distance de la direction 2")
            second = (self._pattern_direction(axis2 or "Y", edge2),
                      int(count2), float(length2))

        def configure(feature):
            feature.Direction = direction
            if spacing and "Mode" in feature.PropertiesList:
                feature.Mode = "Spacing"
                feature.Offset = float(length)
            elif spacing:
                feature.Length = float(length) * (occurrences - 1)
            else:
                feature.Length = float(length)
            feature.Occurrences = occurrences
            if reversed:
                feature.Reversed = True
            if second is not None:
                link, count_2, extent = second
                feature.Direction2 = link
                # Longueur totale toujours : en mode « pas », FreeCAD ne
                # recalcule pas la liste des écarts quand le nombre change
                # par script (une rangée se superpose). Le pas est gardé
                # pour la réédition du nombre.
                feature.Occurrences2 = count_2
                if spacing:
                    feature.Length2 = extent * (count_2 - 1)
                    self._stamp(feature, pitch2=extent)
                else:
                    feature.Length2 = extent
                if reversed2:
                    feature.Reversed2 = True
            if skip:
                setattr(feature, *self._skip_value(feature, skip))
        return self._transform("PartDesign::LinearPattern", configure,
                               features=features, scope=scope)

    def add_polar_pattern(self, count, angle=360.0, axis="Z", features=None,
                          edge=None, reversed=False, scope=None, skip=None,
                          edge_body=None):
        """Réseau circulaire d'une ou plusieurs fonctions autour d'un
        axe d'origine, d'une arête droite ou de l'axe d'une arête
        circulaire (``edge``).

        ``features`` : noms des fonctions à répéter. Absent : la dernière
        fonction additive ou soustractive du corps actif. ``scope`` :
        corps concernés, voir ``_transform``. ``skip`` : occurrences à
        sauter (``engine/skipinstances.py``). ``edge_body`` : le corps de
        ``edge``, s'il n'est pas l'actif ; la répétition suit cette arête.
        """
        from engine.kernel import KernelError
        axis_ref = self._pattern_direction(axis, edge, edge_body,
                                           circular=True)
        occurrences = int(count)
        if occurrences < 2:
            raise KernelError("au moins 2 occurrences")

        def configure(feature):
            feature.Axis = axis_ref
            if reversed:
                feature.Reversed = True
            feature.Angle = float(angle)
            feature.Occurrences = occurrences
            if skip:
                setattr(feature, *self._skip_value(feature, skip))
        return self._transform("PartDesign::PolarPattern", configure,
                               features=features, scope=scope)

    #: Répétitions de fonctions qui se rééditent au rang.
    _PATTERN_KINDS = ("PartDesign::LinearPattern", "PartDesign::PolarPattern",
                      "PartDesign::Mirrored")
    #: Clés de ``set_params`` qu'une répétition re-choisit (``count2``,
    #: soit ``Occurrences2``, en plus, à l'activation de la direction 2).
    _PATTERN_PICKS = ("features", "axis", "edge", "edge_body", "reversed",
                      "plane",
                      "mirror_face", "mirror_datum",
                      "mode", "dir2", "axis2", "edge2", "reversed2",
                      "length2", "skip")

    #: Ce que compte la « Distance » d'un réseau linéaire, dans les mots
    #: de la création : le pas entre deux occurrences, ou la longueur
    #: totale.
    _PATTERN_MODES = {"spacing": "Spacing", "extent": "Extent"}

    @staticmethod
    def _counts_in_pitch(obj):
        """Réseau linéaire en mode « pas » : FreeCAD y ignore ``Length``
        (qu'il recalcule), la distance est ``Offset``."""
        return (getattr(obj, "TypeId", "") == "PartDesign::LinearPattern"
                and str(getattr(obj, "Mode", "")) == "Spacing")

    def _is_feature_pattern(self, obj):
        return (getattr(obj, "TypeId", "") in self._PATTERN_KINDS
                and "FreeSolidBodyPattern" not in obj.PropertiesList)

    def _element_at_rank(self, base, target, sub):
        """Numéro sur ``base`` (la pièce au rang) d'une face ou d'une
        arête ``sub`` (« Face3 », « Edge2 ») de ``target`` : le même, si
        ``target`` est la base ; sinon celui de l'élément identique. None
        s'il n'y est plus."""
        name = str(sub)
        kind = "Face" if name.startswith("Face") else (
            "Edge" if name.startswith("Edge") else "")
        if not kind or not name[len(kind):].isdigit() or base is None:
            return None
        index = int(name[len(kind):]) - 1
        if target is base:
            return index
        try:
            element = getattr(target.Shape, kind + "s")[index]
            return next((i for i, other in enumerate(
                getattr(base.Shape, kind + "s")) if other.isSame(element)),
                None)
        except Exception:  # noqa: BLE001
            return None

    def _pattern_link_state(self, link, base, owner=None):
        """Direction ou axe d'une répétition : ``{"axis": "X", "edge":
        None}`` pour un axe d'origine, ``"datum:Axe1"`` et son
        ``axis_label`` pour un axe de référence, ``{"axis": None, "edge": n}`` pour
        une arête de la pièce à son rang (None si elle n'y est plus) ;
        d'un autre corps que celui d'``owner``, avec ``edge_body``."""
        axes = {role: axis for axis, role in self._AXIS_ROLES.items()}
        try:
            target, subs = link
        except (TypeError, ValueError):
            return {"axis": None, "edge": None}
        role = axes.get(getattr(target, "Role", ""))
        if role:
            return {"axis": role, "edge": None}
        datum = self._datum_axis_state(target)
        if datum is not None:
            return {"axis": datum[0], "edge": None, "axis_label": datum[1]}
        other = self._other_edge_state(target, owner)
        if other is not None:
            return {"axis": None, **other}
        subs = list(subs) if isinstance(subs, (list, tuple)) else [subs]
        return {"axis": None, "edge": self._element_at_rank(
            base, target, subs[0] if subs else "")}

    def _pattern_state(self, obj):
        """Ce qu'une répétition de fonctions re-choisit, dans les mots de
        sa création : ses fonctions, sa direction (axe ou arête de la
        pièce à son rang) et son sens ; le plan d'une symétrie ; la
        deuxième direction d'un réseau linéaire."""
        if not self._is_feature_pattern(obj):
            return None
        base = self._pattern_base(obj)
        state = {"features": [o.Name for o in self._repeat_sources(obj)]}
        if obj.TypeId == "PartDesign::Mirrored":
            planes = {role: plane for plane, role in self._PLANE_ROLES.items()}
            link = obj.MirrorPlane or (None, [])
            target = link[0]
            state["plane"] = planes.get(getattr(target, "Role", ""))
            state["face"] = None
            if getattr(target, "TypeId", "") == "PartDesign::Plane":
                state["datum"] = target.Name
                state["datum_label"] = target.Label
            elif state["plane"] is None and target is not None:
                subs = link[1] if len(link) > 1 else []
                subs = list(subs) if isinstance(subs, (list, tuple)) else [subs]
                state["face"] = self._element_at_rank(
                    base, target, subs[0] if subs else "")
            return state
        linear = obj.TypeId == "PartDesign::LinearPattern"
        state.update(self._pattern_link_state(
            obj.Direction if linear else obj.Axis, base, obj))
        state["reversed"] = bool(obj.Reversed)
        state["skip"] = self._skip_state(obj)
        if linear:
            state["mode"] = ("spacing" if self._counts_in_pitch(obj)
                             else "extent")
            count2 = int(getattr(obj, "Occurrences2", 1) or 1)
            state["dir2"] = count2 > 1
            if count2 > 1:
                second = self._pattern_link_state(obj.Direction2, base)
                pitch2 = float(getattr(obj, "FreeSolidPitch2", 0) or 0)
                state.update({
                    "axis2": second["axis"], "edge2": second["edge"],
                    "reversed2": bool(obj.Reversed2), "count2": count2,
                    "length2": pitch2 or float(obj.Length2)})
                if "axis_label" in second:
                    state["axis2_label"] = second["axis_label"]
        return state

    def _pattern_link_at(self, obj, axis, edge, edge_body=None):
        """Direction re-choisie au rang : une arête droite de la pièce à
        son rang (sa base), ou du corps ``edge_body``, sinon un axe
        d'origine."""
        from engine.kernel import KernelError
        if edge is not None:
            body = obj.getParentGeoFeatureGroup()
            other = self._edge_body(edge_body) if edge_body else body
            if other is not body:
                return (self._other_edge_line(
                    edge, other, body,
                    obj.TypeId == "PartDesign::PolarPattern", obj), [""])
            base = self._pattern_base(obj)
            edges = base.Shape.Edges if base is not None else []
            if type(edge) is not int or not 0 <= edge < len(edges):
                raise KernelError("arête inconnue : {}".format(edge))
            return (base, ["Edge{}".format(edge + 1)])
        body = obj.getParentGeoFeatureGroup()
        if datum_axis_name(axis) is not None:
            return (self._datum_axis_in(axis, body, obj), [""])
        return (self._origin_axis(axis, body), [""])

    def _set_pattern_picks(self, obj, picks, values, previous):
        """Ce qu'une répétition re-choisit (``_PATTERN_PICKS``) ; chaque
        propriété changée entre dans ``previous``, pour le refus."""
        from engine.kernel import KernelError, resolve_pattern_originals

        def put(prop, value):
            previous.append((prop, None, getattr(obj, prop, None)))
            setattr(obj, prop, value)

        def flag(key):
            value = picks[key]
            if not isinstance(value, bool):
                raise KernelError("{} : booléen attendu".format(key))
            return value

        if "features" in picks:
            body = obj.getParentGeoFeatureGroup()
            doc = self._require_doc()
            names = resolve_pattern_originals(
                picks["features"], self._pattern_catalog(body))
            group = list(body.Group)
            for name in names:
                original = doc.getObject(name)
                if group.index(original) >= group.index(obj):
                    raise KernelError(
                        "{} vient après la répétition".format(original.Label))
            put("Originals", self._relay_originals(
                obj, [doc.getObject(name) for name in names]))
        mirror = obj.TypeId == "PartDesign::Mirrored"
        if "plane" in picks:
            if not mirror:
                raise KernelError(
                    "propriété non éditable : {}".format("plane"))
            role = self._PLANE_ROLES.get(str(picks["plane"]).upper())
            if role is None:
                raise KernelError("plan inconnu « {} » — attendu XY, XZ ou "
                                  "YZ".format(picks["plane"]))
            put("MirrorPlane", (self._origin_feature(
                role, obj.getParentGeoFeatureGroup()), [""]))
        if "mirror_face" in picks:
            if not mirror:
                raise KernelError(
                    "propriété non éditable : {}".format("mirror_face"))
            put("MirrorPlane", self._mirror_face_link(
                self._pattern_base(obj), picks["mirror_face"]))
        if "mirror_datum" in picks:
            if not mirror:
                raise KernelError(
                    "propriété non éditable : {}".format("mirror_datum"))
            put("MirrorPlane", self._mirror_datum_link(
                obj.getParentGeoFeatureGroup(), picks["mirror_datum"]))
        rest = [key for key in picks
                if key not in ("features", "plane", "mirror_face",
                               "mirror_datum")]
        if mirror and rest:
            raise KernelError("propriété non éditable : {}".format(rest[0]))
        linear = obj.TypeId == "PartDesign::LinearPattern"
        if "mode" in picks:
            if not linear:
                raise KernelError("propriété non éditable : {}".format("mode"))
            mode = self._PATTERN_MODES.get(str(picks["mode"]))
            if mode is None:
                raise KernelError(
                    "mode inconnu « {} » — attendu : {}".format(
                        picks["mode"], ", ".join(self._PATTERN_MODES)))
            if mode != str(obj.Mode):
                put("Mode", mode)
        if "axis" in picks or "edge" in picks:
            link = self._pattern_link_at(obj, picks.get("axis") or "X",
                                         picks.get("edge"),
                                         picks.get("edge_body"))
            put("Direction" if linear else "Axis", link)
        if "reversed" in picks:
            put("Reversed", flag("reversed"))
        if "skip" in picks:
            put(*self._skip_value(obj, picks["skip"]))
        second = [key for key in picks
                  if key in ("dir2", "axis2", "edge2", "reversed2", "length2")]
        if second and not linear:
            raise KernelError("propriété non éditable : {}".format(second[0]))
        if second:
            self._set_pattern_second(obj, picks, values, put, flag)

    def _set_pattern_second(self, obj, picks, values, put, flag):
        """Deuxième direction d'un réseau linéaire : l'activer (``dir2``,
        avec ``count2`` et ``length2``), la retirer, changer son axe, son
        sens, sa distance. ``length2`` est le pas si le réseau compte en
        pas, comme à la création, sinon la longueur totale."""
        from engine.kernel import KernelError
        two = int(getattr(obj, "Occurrences2", 1) or 1) > 1
        want = flag("dir2") if "dir2" in picks else two
        if not want:
            if two:
                put("Occurrences2", 1)
                return
            # Sans deuxième direction, ni activée : rien de la sienne.
            for key in ("axis2", "edge2", "reversed2", "length2"):
                if key in picks:
                    raise KernelError(
                        "propriété non éditable : {}".format(key))
            return
        opening = not two
        if opening or "axis2" in picks or "edge2" in picks:
            put("Direction2", self._pattern_link_at(
                obj, picks.get("axis2") or "Y", picks.get("edge2")))
        if "reversed2" in picks:
            put("Reversed2", flag("reversed2"))
        count = int(getattr(obj, "Occurrences2", 1) or 1)
        if opening:
            try:
                count = int(float(values.pop("Occurrences2")))
            except (KeyError, TypeError, ValueError):
                count = 0
            if count < 2:
                raise KernelError("au moins 2 occurrences")
            put("Occurrences2", count)
        elif "Occurrences2" in values:
            try:
                count = int(float(values["Occurrences2"]))
            except (TypeError, ValueError):
                pass
        if "length2" in picks:
            try:
                extent = float(picks["length2"])
            except (TypeError, ValueError):
                extent = 0
            if extent <= 0:
                raise KernelError("indiquez la distance de la direction 2")
            spacing = (str(getattr(obj, "Mode", "")) == "Spacing" if opening
                       else bool(getattr(obj, "FreeSolidPitch2", 0)))
            if spacing:
                self._stamp(obj, pitch2=extent)
                put("Length2", extent * (count - 1))
            else:
                put("Length2", extent)
        elif opening:
            raise KernelError("indiquez la distance de la direction 2")

    def add_thickness(self, face=None, thickness=None, faces=None,
                      outward=False, thicknesses=None, closed=False):
        """Coque : évide la pièce, les faces choisies deviennent des
        ouvertures. Vers l'intérieur par défaut ; ``outward`` ajoute
        l'épaisseur à l'extérieur (la pièce d'origine devient le vide).
        ``thicknesses`` : l'épaisseur propre de certaines faces,
        ``[{"face": id, "thickness": e}]`` ; ``closed`` : aucune face
        ouverte, un vide enfermé (multishell.py)."""
        from engine.kernel import (
            KernelError,
            label_for_type,
            shell_too_thick_message,
        )
        picked = [int(f) for f in (faces or [])]
        if not picked and face is not None:
            picked = [int(face)]
        if closed and picked:
            raise KernelError("coque fermée : aucune face à ouvrir")
        if not picked and not closed:
            raise KernelError(
                "coque : cliquez au moins une face à ouvrir")
        if thickness is None or float(thickness) <= 0:
            raise KernelError("coque : épaisseur invalide")
        if thicknesses or closed:
            tree = self._add_multi_shell(picked, thickness, thicknesses,
                                         outward, closed)
            if tree is not None:
                return tree
        body = self._require_body()
        doc = self._require_doc()
        tip = getattr(body, "Tip", None)
        if tip is None:
            raise KernelError("pas de solide à habiller")
        previous_tip = tip
        feature = body.newObject("PartDesign::Thickness", "Thickness")
        feature.Base = (tip, ["Face{}".format(f + 1) for f in picked])
        feature.Value = float(thickness)
        feature.Reversed = not outward   # FreeCAD : Reversed = vers l'intérieur
        feature.Label = label_for_type("PartDesign::Thickness", self.lang)
        try:
            self._recompute()
        except KernelError:
            self._drop_failed_feature(body, doc, feature, previous_tip)
            raise
        # Une épaisseur supérieure à la pièce est parfois acceptée sans
        # rien évider (le volume ne baisse pas), ou le solide sort
        # invalide : on réessaie autrement, puis on refuse, comme un échec.
        if not self._settle_shell(feature):
            if not getattr(self, "_previewing", False):
                self._drop_failed_feature(body, doc, feature, previous_tip)
                self._recompute()
            raise KernelError(shell_too_thick_message())
        return self.get_tree()

    def _tip_face_parallel_to(self, tip, plane, exclude_face=None):
        """Face de ``tip`` parallèle à XY/XZ/YZ, hors ``exclude_face``.

        PartDesign::Draft (FreeCAD 1.0 / OCCT) ignore souvent un plan
        d'origine XZ/YZ comme plan neutre pour une face de calotte ; une
        face du solide de même orientation fonctionne. Repli : plan
        d'origine via ``_origin_feature``.
        """
        shape = getattr(tip, "Shape", None)
        if shape is None or shape.isNull():
            return None
        axis = {"XY": 2, "XZ": 1, "YZ": 0}[plane]
        exclude = None if exclude_face is None else int(exclude_face)
        for index, face in enumerate(shape.Faces):
            if exclude is not None and index == exclude:
                continue
            u0, u1, v0, v1 = face.ParameterRange
            normal = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
            component = (normal.x, normal.y, normal.z)[axis]
            if abs(component) > 0.9:
                return (tip, ["Face{}".format(index + 1)])
        return None

    def _draft_neutral_token(self, obj):
        """Plan neutre relu sur la dépouille : ``XY``, ``XZ`` ou ``YZ``.

        ``add_draft`` y pose un plan d'origine, ou une face du Tip
        parallèle au plan choisi : on relit le rôle du plan, ou l'axe de la
        normale de la face. ``XY`` par défaut, comme ``add_draft``.
        """
        ref = getattr(obj, "NeutralPlane", None)
        try:
            target, subs = ref[0], ref[1]
        except Exception:
            return "XY"
        for token, role in self._PLANE_ROLES.items():
            if getattr(target, "Role", "") == role:
                return token
        try:
            sub = str(list(subs)[0]) if subs else ""
            face = target.Shape.getElement(sub)
            u0, u1, v0, v1 = face.ParameterRange
            normal = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
        except Exception:
            return "XY"
        for token, component in (("XY", normal.z), ("XZ", normal.y),
                                 ("YZ", normal.x)):
            if abs(component) > 0.9:
                return token
        return "XY"

    def _draft_neutral_ref(self, tip, plane, face):
        """Plan neutre d'une dépouille de la face ``face`` de ``tip``.

        XY : plan d'origine (comportement historique, OK pour les parois).
        XZ/YZ : une face de ``tip`` parallèle — les plans d'origine XZ/YZ
        sont un no-op OCCT sur les faces de calotte (FreeCAD 1.0).
        """
        origin = (self._origin_feature(self._PLANE_ROLES[plane]), [""])
        if plane == "XY":
            return origin
        return self._tip_face_parallel_to(
            tip, plane, exclude_face=face) or origin

    @staticmethod
    def _face_subs_on(base, faces):
        """Ids de faces de ``base`` -> ``FaceN`` (sans doublon)."""
        from engine.kernel import KernelError
        shape = getattr(base, "Shape", None)
        subs = []
        for face in faces:
            if (type(face) is not int or shape is None
                    or not 0 <= face < len(shape.Faces)):
                raise KernelError("face inconnue : {}".format(face))
            name = "Face{}".format(face + 1)
            if name not in subs:
                subs.append(name)
        return subs

    @staticmethod
    def _draft_neutral_face_ref(base, face, drafted):
        """Plan neutre pris sur une face plane de ``base``, qui n'est pas
        une de celles qu'on dépouille (``drafted`` : leurs ``FaceN``)."""
        from engine.kernel import KernelError
        faces = getattr(getattr(base, "Shape", None), "Faces", [])
        if type(face) is not int or not 0 <= face < len(faces):
            raise KernelError("face inconnue : {}".format(face))
        name = "Face{}".format(face + 1)
        if name in drafted:
            raise KernelError(
                "le plan neutre ne peut pas être une face dépouillée")
        try:
            planar = faces[face].findPlane() is not None
        except Exception:  # noqa: BLE001
            planar = False
        if not planar:
            raise KernelError("plan neutre : choisissez une face plane")
        return (base, [name])

    @staticmethod
    def _mark_draft_neutral_face(obj, on, force=False):
        """Retient que le plan neutre est une face choisie, pas la face
        parallèle qu'``add_draft`` prend pour un plan d'origine : la
        réédition la relit telle quelle. ``force`` : crée la marque même
        éteinte."""
        if "FreeSolidNeutralFace" not in obj.PropertiesList:
            if not (on or force):
                return
            obj.addProperty("App::PropertyBool", "FreeSolidNeutralFace",
                            "FreeSolid")
            obj.setEditorMode("FreeSolidNeutralFace", 2)
        obj.FreeSolidNeutralFace = bool(on)

    def _draft_neutral_face_id(self, obj):
        """Face choisie comme plan neutre (id sur la base), sinon None."""
        if not getattr(obj, "FreeSolidNeutralFace", False):
            return None
        try:
            subs = list(obj.NeutralPlane[1])
            name = str(subs[0]).rsplit(".", 1)[-1]
            return int(name[4:]) - 1 if name.startswith("Face") else None
        except Exception:  # noqa: BLE001
            return None

    @staticmethod
    def _draft_without_effect(obj):
        """La dépouille ne change rien à la pièce : sa face ne se dépouille
        pas par rapport à ce plan neutre."""
        base = getattr(obj, "BaseFeature", None)
        try:
            return abs(float(obj.Shape.Volume)
                       - float(base.Shape.Volume)) < 1e-9
        except Exception:  # noqa: BLE001 - forme absente : pas ce refus-là
            return False

    #: Refus d'une dépouille sans effet (création et réédition).
    _DRAFT_NO_EFFECT = (
        "cette face ne peut pas être dépouillée par rapport à ce "
        "plan neutre — choisissez un autre plan neutre ou une autre face")

    def add_draft(self, face=None, angle=None, neutral="XY", faces=None,
                  neutral_face=None, reversed=False):
        """Dépouille d'une ou plusieurs faces (``face`` ou ``faces``).

        Comme dans les modeleurs courants, le plan neutre est une face
        plane de la pièce (``neutral_face``, prioritaire) ou un plan
        d'origine (``neutral`` : XY/XZ/YZ). ``reversed`` inverse le sens.
        """
        from engine.kernel import (
            KernelError,
            label_for_type,
            parse_neutral_plane,
        )
        body = self._require_body()
        doc = self._require_doc()
        tip = getattr(body, "Tip", None)
        if tip is None:
            raise KernelError("pas de solide à dépouiller")
        if angle is None:
            raise KernelError("{} : paramètre(s) manquant(s) : {}".format(
                "add_draft", "angle"))
        picked = list(faces) if faces else ([] if face is None else [face])
        if not picked:
            raise KernelError("dépouille : cliquez au moins une face")
        subs = self._face_subs_on(tip, picked)
        if neutral_face is not None:
            neutral_ref = self._draft_neutral_face_ref(tip, neutral_face,
                                                       subs)
        else:
            plane = parse_neutral_plane(neutral)
            neutral_ref = self._draft_neutral_ref(tip, plane, picked[0])
        volume_before = float(body.Shape.Volume)
        previous_tip = tip
        feature = body.newObject("PartDesign::Draft", "Draft")
        feature.Base = (tip, subs)
        feature.Angle = float(angle)
        feature.NeutralPlane = neutral_ref
        feature.Reversed = bool(reversed)
        self._mark_draft_neutral_face(feature, neutral_face is not None)
        feature.Label = label_for_type("PartDesign::Draft", self.lang)
        try:
            self._recompute()
        except KernelError:
            if getattr(body, "Tip", None) is feature or body.Tip is None:
                body.Tip = previous_tip
            doc.removeObject(feature.Name)
            raise
        volume_after = float(body.Shape.Volume)
        if abs(volume_after - volume_before) < 1e-9:
            # Sous aperçu, l'abort de la transaction restaure tout ; un
            # removeObject d'une fonction aboutie DANS la transaction
            # serait rejoué par l'abort — double-nettoyage qui peut
            # ressusciter des objets (doublons observés dans l'arbre).
            if not getattr(self, "_previewing", False):
                body.Tip = previous_tip
                doc.removeObject(feature.Name)
                self._recompute()
            raise KernelError(self._DRAFT_NO_EFFECT)
        return self.get_tree()

    @staticmethod
    def _dressup_pick_subs(edges=None, face=None, faces=None):
        """Arêtes et faces cliquées (ids) -> ``EdgeN`` puis ``FaceN``. Comme
        dans les modeleurs courants, les deux se mélangent : une face vaut
        toutes ses arêtes. Refus clair si rien n'est choisi."""
        from engine.kernel import KernelError
        picked = list(faces or []) + ([] if face is None else [face])
        subs = []
        for prefix, ids in (("Edge", edges or []), ("Face", picked)):
            for i in ids:
                name = "{}{}".format(prefix, int(i) + 1)
                if name not in subs:
                    subs.append(name)
        if not subs:
            raise KernelError(
                "sélectionnez des arêtes ou une face de la pièce")
        return subs

    def _dressup(self, type_id, prop, value, face=None, edges=None,
                 faces=None):
        """Fillet/chamfer share everything but the property they drive.

        The dress-up references the picked edges and faces on the Tip
        feature — the shape the viewport tessellated, so the numbering
        matches by construction. A face means every edge of that face.
        """
        from engine.kernel import KernelError, label_for_type
        body = self._require_body()
        doc = self._require_doc()
        tip = getattr(body, "Tip", None)
        if tip is None:
            raise KernelError("pas de solide à habiller")
        subs = self._dressup_pick_subs(edges, face, faces)
        feature = body.newObject(type_id, type_id.split("::")[-1])
        feature.Base = (tip, subs)
        setattr(feature, prop, float(value))
        feature.Label = label_for_type(type_id, self.lang)
        try:
            self._recompute_fillet(feature)
        except KernelError:
            self._drop_failed_feature(body, doc, feature, tip)
            raise
        self._refuse_invalid_dressup(body, doc, feature, tip)
        return self.get_tree()

    def _recompute_fillet(self, feature):
        """Recalcule un congé dont on vient de choisir les arêtes. Raté, il
        est réessayé avec les autres arcs du même cercle : un bord rond que
        le modeleur a coupé en arcs (lissage carré vers rond) ne s'arrondit
        pas toujours arc par arc, alors que le bord entier passe. Raté
        encore, il garde ses arêtes et la première erreur."""
        from engine.kernel import KernelError
        failure = None
        try:
            self._recompute()
            if self._invalid_dressup_message(feature) is None:
                return
        except KernelError as exc:
            failure = exc
        base, subs = feature.Base
        wider = self._whole_circle_subs(base.Shape, subs)
        if wider:
            feature.Base = (base, wider)
            try:
                self._recompute()
                if self._invalid_dressup_message(feature) is None:
                    return
            except KernelError:
                pass
            feature.Base = (base, list(subs))
            try:
                self._recompute()
            except KernelError:
                pass  # l'échec d'origine, rendu plus bas
        if failure is not None:
            raise failure

    @staticmethod
    def _whole_circle_subs(shape, subs):
        """``subs`` et les arcs qui complètent, sur une même face, le cercle
        des arcs choisis ; None s'il n'y en a pas."""
        import Part
        names = [str(sub).rsplit(".", 1)[-1] for sub in subs]
        edges = list(shape.Edges)
        chosen = {int(name[4:]) - 1 for name in names
                  if name.startswith("Edge") and name[4:].isdigit()}
        rounds = {i for i, e in enumerate(edges)
                  if getattr(e.Curve, "TypeId", "") == "Part::GeomCircle"}

        def same_circle(a, b):
            return (abs(a.Radius - b.Radius) < 1e-6
                    and (a.Center - b.Center).Length < 1e-6
                    and a.Axis.cross(b.Axis).Length < 1e-9)

        def share_face(a, b):
            others = shape.ancestorsOfType(b, Part.Face)
            return any(f.isSame(g) for f in shape.ancestorsOfType(a, Part.Face)
                       for g in others)

        more = [i for i in sorted(rounds - chosen)
                if any(same_circle(edges[i].Curve, edges[j].Curve)
                       and share_face(edges[i], edges[j])
                       for j in chosen & rounds)]
        return names + ["Edge{}".format(i + 1) for i in more] if more else None

    def _invalid_dressup_message(self, feature):
        """Refus d'un congé ou d'un chanfrein de forme invalide, ou None.

        Le modeleur peut marquer la fonction à jour avec une forme cassée
        (fil qui se recoupe, volume faux) : ``isValid()`` le voit, l'état
        non.
        """
        from engine.guard import invalid_dressup_message
        shape = feature.Shape
        if not shape.isNull() and shape.isValid():
            return None
        base, subs = feature.Base
        return invalid_dressup_message(
            feature.TypeId, self._dressup_flush(base, subs))

    def _dressup_flush(self, base, subs):
        """Une arête choisie, arc ou cercle, bute-t-elle sur un cylindre de
        même cercle porteur qui affleure ? Sert au message, rien d'autre."""
        from engine.guard import flush_cylinder
        try:
            shape = base.Shape
            edges = [edge for sub in subs
                     for edge in shape.getElement(str(sub)).Edges]
            cylinders = []
            for face in shape.Faces:
                surface = face.Surface
                if surface.TypeId != "Part::GeomCylinder":
                    continue
                v0, v1 = face.ParameterRange[2:]  # le long de l'axe
                cylinders.append((tuple(surface.Center + surface.Axis * v0),
                                  tuple(surface.Center + surface.Axis * v1),
                                  surface.Radius))
            return any(
                flush_cylinder(tuple(edge.Curve.Center),
                               tuple(edge.Curve.Axis), edge.Curve.Radius,
                               cylinders)
                for edge in edges if edge.Curve.TypeId == "Part::GeomCircle")
        except Exception:  # noqa: BLE001 - l'indice ne masque pas le refus
            return False

    def _refuse_invalid_dressup(self, body, doc, feature, tip):
        """Retire et refuse un congé ou un chanfrein de forme invalide."""
        from engine.kernel import KernelError
        message = self._invalid_dressup_message(feature)
        if message is None:
            return
        # Sous aperçu, l'abort de la transaction restaure tout (voir
        # add_draft) : pas de removeObject d'une fonction recalculée.
        if not getattr(self, "_previewing", False):
            self._drop_failed_feature(body, doc, feature, tip)
            self._recompute()
        raise KernelError(message)

    def add_fillet(self, radius, face=None, edges=None, faces=None,
                   radii=None):
        """Congé. ``radii`` : le rayon propre de certains éléments choisis,
        ``[{"edge": id, "radius": r}, {"face": id, "radius": r}]`` ; une
        arête peut finir sur un autre rayon (``radius2``). Les autres
        prennent ``radius`` (multifillet.py)."""
        if radii:
            picked = list(faces or []) + ([] if face is None else [face])
            tree, radius = self._add_multi_fillet(radius, edges, picked,
                                                  radii)
            if tree is not None:
                return tree
        return self._dressup("PartDesign::Fillet", "Radius", radius,
                             face=face, edges=edges, faces=faces)

    #: Jeton du panneau → énumération FreeCAD ``ChamferType``.

    def _chamfer_kind(self, obj):
        """``egale``, ``deux`` ou ``angle`` — ``egale`` si la propriété manque."""
        current = str(getattr(obj, "ChamferType", "") or "")
        for token, label in self._CHAMFER_TYPES.items():
            if current == label:
                return token
        return "egale"

    @staticmethod
    def _prop_float(obj, name):
        value = getattr(obj, name, 0)
        return float(getattr(value, "Value", value))

    #: Condition de fin d'un perçage : mot de la création -> ``DepthType``.
    _HOLE_DEPTHS = {"travers": "ThroughAll", "borgne": "Dimension"}

    def _hole_state(self, obj):
        """Perçage relu pour la réédition, dans les mots de la création :
        ``{cut, cond, diameter, depth, cutDiameter, cutDepth, cutAngle}``, sa norme
        ``{std, size, fit, headCustom, threadDepth}`` — une cote que le type
        ne prend pas vaut None. None pour un perçage d'un type ou d'une
        norme que le panneau n'a pas."""
        from engine.holestandard import head_of, standard_of, tapped_blind
        depths = {value: word for word, value in self._HOLE_DEPTHS.items()}
        cond = depths.get(str(getattr(obj, "DepthType", "")))
        standard = standard_of(obj)
        if standard is None or cond is None:
            return None
        cut = head_of(obj)[0]
        def size(prop, wanted):
            value = self._prop_float(obj, prop) if wanted else 0.0
            return value if value > 0 else None
        return {
            "cut": cut, "cond": cond,
            "diameter": size("Diameter", True),
            "depth": size("Depth", cond == "borgne"),
            "cutDiameter": size("HoleCutDiameter", cut != "none"),
            "cutDepth": size("HoleCutDepth", cut == "lamage"),
            "cutAngle": size("HoleCutCountersinkAngle", cut == "fraisage"),
            **standard,
            "threadDepth": size("ThreadDepth", tapped_blind(obj)),
        }

    #: Habillages dont les arêtes (ou la face) se re-choisissent.
    _DRESSUP_PICKS = ("PartDesign::Fillet", "PartDesign::Chamfer")

    @staticmethod
    def _dressup_targets(obj):
        """Ce qu'un congé ou un chanfrein arrondit : ``{"edges": [ids]}``,
        ``{"face": id}``, ou ``{"edges": [...], "faces": [...]}`` quand il
        en mélange ; ids comptés sur la forme de sa base (la pièce
        à son rang) ; None si ses éléments ne se lisent pas ainsi."""
        base = getattr(obj, "Base", None)
        subs = list(base[1]) if base else []
        edges, faces = [], []
        for sub in subs:
            name = str(sub).rsplit(".", 1)[-1]
            for prefix, found in (("Edge", edges), ("Face", faces)):
                if name.startswith(prefix) and name[len(prefix):].isdigit():
                    found.append(int(name[len(prefix):]) - 1)
                    break
            else:
                return None
        if edges and not faces:
            return {"edges": edges}
        if len(faces) == 1 and not edges:
            return {"face": faces[0]}
        if faces:
            # Des arêtes et des faces, ou plusieurs faces.
            return {"edges": edges, "faces": faces}
        if getattr(obj, "FreeSolidLostAll", False):
            return {"edges": []}  # tout a disparu : la zone revient vide
        return None

    #: Ce qui se re-choisit à la réédition, par genre : les clés de
    #: ``set_params`` qui remplacent les éléments de sa base.
    _BASE_PICKS = {
        "PartDesign::Fillet": ("edges", "face", "faces"),
        "PartDesign::Chamfer": ("edges", "face", "faces"),
        "PartDesign::Thickness": ("faces",),
        "PartDesign::Draft": ("face", "faces"),
    }

    @staticmethod
    def _pick_base(obj):
        """La forme sur laquelle se comptent les éléments d'un habillage :
        sa base (la pièce à son rang)."""
        base = getattr(obj, "Base", None)
        return base[0] if base else getattr(obj, "BaseFeature", None)

    @staticmethod
    def _base_face_ids(obj):
        """Faces de la base d'une coque ou d'une dépouille, en ids ; None
        si elle porte autre chose que des faces."""
        base = getattr(obj, "Base", None)
        ids = []
        for sub in (list(base[1]) if base else []):
            name = str(sub).rsplit(".", 1)[-1]
            if not (name.startswith("Face") and name[4:].isdigit()):
                return None
            ids.append(int(name[4:]) - 1)
        return ids

    def _picked_subs(self, obj, picks):
        """Éléments re-choisis à la réédition (``edges``, ``face``,
        ``faces``) -> sous-éléments de la base, comme à la création. Une
        clé que la fonction ne prend pas est refusée comme une cote."""
        from engine.kernel import KernelError
        allowed = self._BASE_PICKS.get(obj.TypeId, ())
        for key in picks:
            if key not in allowed:
                raise KernelError("propriété non éditable : {}".format(key))
        if obj.TypeId == "PartDesign::Thickness":
            return self._face_subs(obj, picks["faces"],
                                   "coque : cliquez au moins une face à ouvrir")
        if obj.TypeId == "PartDesign::Draft":
            faces = picks.get("faces") or (
                [picks["face"]] if "face" in picks else [])
            return self._face_subs(obj, faces,
                                   "dépouille : cliquez au moins une face")
        return self._dressup_subs(obj, picks.get("edges"), picks.get("face"),
                                  picks.get("faces"))

    def _face_subs(self, obj, faces, empty):
        """Faces re-choisies (ids sur la base) -> ``FaceN``. ``empty`` : le
        refus d'une liste vide."""
        from engine.kernel import KernelError
        shape = getattr(self._pick_base(obj), "Shape", None)
        if not isinstance(faces, (list, tuple)) or not faces:
            raise KernelError(empty)
        subs = []
        for face in faces:
            if (type(face) is not int or shape is None
                    or not 0 <= face < len(shape.Faces)):
                raise KernelError("face inconnue : {}".format(face))
            name = "Face{}".format(face + 1)
            if name not in subs:
                subs.append(name)
        return subs

    def _dressup_subs(self, obj, edges=None, face=None, faces=None):
        """Éléments re-choisis d'un congé ou d'un chanfrein -> noms
        ``EdgeN`` / ``FaceN`` de sa base, comme à la création : des
        arêtes et des faces, mélangées. Refus clair sinon."""
        from engine.kernel import KernelError
        shape = getattr(self._pick_base(obj), "Shape", None)
        picked = list(faces or []) + ([] if face is None else [face])
        for ids in (edges, faces):
            if ids is not None and not isinstance(ids, (list, tuple)):
                raise KernelError(
                    "sélectionnez des arêtes ou une face de la pièce")
        for edge in edges or []:
            if (type(edge) is not int or shape is None
                    or not 0 <= edge < len(shape.Edges)):
                raise KernelError("arête inconnue : {}".format(edge))
        for one in picked:
            if (type(one) is not int or shape is None
                    or not 0 <= one < len(shape.Faces)):
                raise KernelError("face inconnue : {}".format(one))
        return self._dressup_pick_subs(edges, None, picked)

    def _chamfer_state(self, obj):
        """État relu pour l'arbre et la réédition."""
        return {
            "type": self._chamfer_kind(obj),
            "size": self._prop_float(obj, "Size"),
            "size2": self._prop_float(obj, "Size2"),
            "angle": self._prop_float(obj, "Angle"),
            "flip": bool(getattr(obj, "FlipDirection", False)),
        }

    def add_chamfer(self, size, face=None, edges=None,
                    size2=None, angle=None, chamfer_type="egale", flip=False,
                    faces=None):
        """Chanfrein : distance égale, deux distances, ou distance et angle.

        ``chamfer_type`` vaut ``egale`` (défaut, le geste historique),
        ``deux`` (``size`` et ``size2``) ou ``angle`` (``size`` et ``angle``
        en degrés, strictement entre 0 et 90). ``flip`` échange les deux
        côtés — sans effet quand les deux côtés sont égaux.
        """
        from engine.kernel import KernelError
        kind = str(chamfer_type or "egale")
        if kind not in self._CHAMFER_TYPES:
            raise KernelError(
                "type de chanfrein inconnu « {} » — attendu : {}".format(
                    kind, ", ".join(self._CHAMFER_TYPES)))
        try:
            distance = float(size)
        except (TypeError, ValueError):
            raise KernelError("distance de chanfrein invalide")
        if distance <= 0:
            raise KernelError("distance de chanfrein invalide")
        second = None
        degrees = None
        if kind == "deux":
            try:
                second = float(size2)
            except (TypeError, ValueError):
                raise KernelError("seconde distance de chanfrein invalide")
            if second <= 0:
                raise KernelError("seconde distance de chanfrein invalide")
        elif kind == "angle":
            try:
                degrees = float(angle)
            except (TypeError, ValueError):
                degrees = None
            if degrees is None or not (0 < degrees < 90):
                raise KernelError(
                    "angle de chanfrein invalide — entre 0 et 90 degrés, exclus")
        body = self._require_body()
        doc = self._require_doc()
        tip = getattr(body, "Tip", None)
        if tip is None:
            raise KernelError("pas de solide à habiller")
        subs = self._dressup_pick_subs(edges, face, faces)
        feature = body.newObject("PartDesign::Chamfer", "Chamfer")
        feature.Base = (tip, subs)
        feature.ChamferType = self._CHAMFER_TYPES[kind]
        feature.Size = distance
        if second is not None:
            feature.Size2 = second
        if degrees is not None:
            feature.Angle = degrees
        feature.FlipDirection = bool(flip) and kind != "egale"
        feature.Label = self._t("Chanfrein")
        try:
            self._recompute()
        except KernelError:
            self._drop_failed_feature(body, doc, feature, tip)
            raise
        self._refuse_invalid_dressup(body, doc, feature, tip)
        return self.get_tree()

    def add_hole(self, diameter, depth=None, through=False, cut="none",
                 cut_diameter=None, cut_depth=None, cut_angle=None,
                 face=None, points=None, bodies=None, dims=None,
                 size=None, tapped=False, fit=None, thread_depth=None):
        """Perçage.

        Avec ``face`` et ``points`` (les centres cliqués sur la face, en
        coordonnées monde) : une esquisse est posée sur la face, un cercle
        par point, et le perçage la consomme — le geste « face, clics,
        OK ». Sinon le profil est la dernière esquisse non utilisée : ses
        cercles positionnent les trous. Dans les deux cas le diamètre
        saisi remplace celui des cercles. Borgne ou à travers tout,
        lamage ou fraisage optionnel. ``bodies`` : comme l'enlèvement
        extrudé. ``dims`` : un booléen par point ; un point vrai a été
        tapé au clavier, ses deux coordonnées deviennent des cotes depuis
        l'origine de l'esquisse (comme une position cotée dans les
        modeleurs courants).

        ``size`` (« M6 ») : perçage normalisé, la norme donne le diamètre
        (``diameter`` ne sert plus) — celui de l'avant-trou si ``tapped``,
        sinon le jeu de passage selon ``fit`` (etroit, normal, large). La
        tête suit la norme, sauf si ``cut_diameter`` est donné.
        ``thread_depth`` : profondeur du filetage d'un trou borgne (celle
        du trou par défaut).
        """
        from engine.kernel import (
            KernelError,
            label_for_type,
        )
        body = self._require_body()
        doc = self._require_doc()
        cut_type = self._HOLE_CUTS.get(str(cut))
        if cut_type is None:
            raise KernelError(
                "type inconnu « {} » — attendu : none, lamage ou "
                "fraisage".format(cut))
        if float(diameter) <= 0:
            raise KernelError("le diamètre doit être positif")
        if not size and (tapped or fit or thread_depth is not None):
            raise KernelError("perçage : choisissez une taille")
        if points:
            if face is None:
                raise KernelError("perçage : la face des positions manque")
            profile = self._hole_positions_sketch(face, points, diameter,
                                                  dims)
        else:
            profile = self._latest_sketch()
        hole = body.newObject("PartDesign::Hole", "Hole")
        hole.Profile = profile
        hole.Threaded = False
        hole.Diameter = float(diameter)
        if through or depth is None:
            hole.DepthType = "ThroughAll"
        else:
            hole.DepthType = "Dimension"
            hole.Depth = float(depth)
        if not size:
            hole.HoleCutType = cut_type
        else:
            try:
                self._set_hole_standard(hole, {
                    "std": "taraude" if tapped else "passage",
                    "size": size, "fit": fit or "normal", "cut": cut,
                    "headCustom": bool(cut_diameter)})
                self._check_thread_depth(hole, thread_depth)
                self._set_thread_depth(hole, thread_depth)
            except KernelError:
                doc.removeObject(hole.Name)
                if points:
                    doc.removeObject(profile.Name)
                raise
            if not cut_diameter:
                cut_type = "None"  # la tête a déjà les cotes de la norme
        if cut_type != "None" and cut_diameter:
            hole.HoleCutDiameter = float(cut_diameter)
        if cut_type == "Counterbore" and cut_depth:
            hole.HoleCutDepth = float(cut_depth)
        if cut_type == "Countersink" and cut_angle:
            try:
                hole.HoleCutCountersinkAngle = float(cut_angle)
            except AttributeError:
                pass  # renommée selon les versions ; l'angle par défaut sert
        if size:
            self._name_hole(hole)
        else:
            hole.Label = label_for_type("PartDesign::Hole", self.lang)
        try:
            self._recompute()
            self._cut_others(body, hole, bodies)
            self._check_cuts(hole)
        except KernelError:
            self._undo_cut_others(hole)
            doc.removeObject(hole.Name)
            if points:
                doc.removeObject(profile.Name)
            raise
        return self.get_tree()

    def _hole_positions(self, hole):
        """Positions d'un perçage posé par « face, clics » : ``{"face": id,
        "points": [[x, y, z]…]}`` — la face de sa base où son esquisse est
        posée, et les centres de ses cercles (monde). None si l'esquisse
        porte autre chose que des cercles, n'est pas posée sur une face de
        sa base, ou sert aussi à une autre fonction : ses positions ne se
        re-choisissent pas, l'esquisse se réédite."""
        profile = getattr(hole, "Profile", None)
        sketch = profile[0] if profile else None
        base = getattr(hole, "BaseFeature", None)
        if (sketch is None or base is None
                or sketch.TypeId != "Sketcher::SketchObject"):
            return None
        support = (getattr(sketch, "AttachmentSupport", None)
                   or getattr(sketch, "Support", None) or [])
        if len(support) != 1:
            return None
        target, subs = support[0]
        subs = list(subs) if isinstance(subs, (list, tuple)) else [subs]
        name = str(subs[0]) if len(subs) == 1 else ""
        if (target is not base or not name.startswith("Face")
                or not name[4:].isdigit()):
            return None
        if any(user is not hole and user.TypeId.startswith("PartDesign::")
               and user.TypeId != "PartDesign::Body"
               for user in sketch.InList):
            return None
        place = sketch.getGlobalPlacement()
        points, dims = [], []
        dimensioned = self._dimensioned_centers(sketch)
        for index, geometry in enumerate(sketch.Geometry):
            if sketch.getConstruction(index):
                continue
            if geometry.TypeId != "Part::GeomCircle":
                return None
            center = place.multVec(geometry.Center)
            points.append([round(center.x, 9), round(center.y, 9),
                           round(center.z, 9)])
            dims.append(index in dimensioned)
        if not points:
            return None
        normal = place.Rotation.multVec(self._app().Vector(0, 0, 1))
        found = {"face": int(name[4:]) - 1, "points": points,
                 "normal": [round(normal.x, 9), round(normal.y, 9),
                            round(normal.z, 9)]}
        if any(dims):
            found["dims"] = dims
        return found

    @staticmethod
    def _dimensioned_centers(sketch):
        """Les cercles dont le centre est coté dans les deux sens depuis
        l'origine de l'esquisse (cote, ou point sur l'axe quand elle vaut
        zéro) : les positions tapées d'un perçage."""
        across, along = set(), set()
        for c in sketch.Constraints:
            if (c.Type in ("DistanceX", "DistanceY")
                    and (c.First, c.FirstPos) == (-1, 1)
                    and c.SecondPos == 3):
                (across if c.Type == "DistanceX" else along).add(c.Second)
            elif (c.Type == "PointOnObject" and c.FirstPos == 3
                    and c.Second in (-1, -2)):
                (across if c.Second == -2 else along).add(c.First)
        return across & along

    def _set_hole_positions(self, hole, positions):
        """Positions re-choisies d'un perçage : son esquisse se repose sur
        la face (de sa base) et ne garde qu'un cercle par point, comme à la
        création. Le transactionnel de ``set_params`` défait tout sur
        refus."""
        from engine.kernel import KernelError
        import Part
        if self._hole_positions(hole) is None:
            raise KernelError(
                "propriété non éditable : {}".format("positions"))
        if not isinstance(positions, dict):
            raise KernelError("perçage : la face des positions manque")
        face, points = positions.get("face"), positions.get("points")
        dims = self._hole_dims(positions.get("dims"), points)
        base = hole.BaseFeature
        if type(face) is not int:
            raise KernelError("perçage : la face des positions manque")
        if not 0 <= face < len(base.Shape.Faces):
            raise KernelError("face inconnue : {}".format(face))
        if not isinstance(points, (list, tuple)) or not points:
            raise KernelError("perçage : cliquez au moins une position")
        coords = []
        for point in points:
            if not isinstance(point, (list, tuple)) or len(point) != 3:
                raise KernelError("perçage : une position est [x, y, z]")
            try:
                coords.append([float(c) for c in point])
            except (TypeError, ValueError):
                raise KernelError("perçage : une position est [x, y, z]")
        sketch = hole.Profile[0]
        self._attach_to_support(
            sketch, [(base, ("Face{}".format(face + 1),))])
        sketch.recompute()
        V = self._app().Vector
        to_local = sketch.getGlobalPlacement().inverse()
        radius = self._prop_float(hole, "Diameter") / 2
        sketch.deleteAllGeometry()
        while getattr(sketch, "ExternalGeometry", None):
            sketch.delExternal(0)
        for point in coords:
            local = to_local.multVec(V(*point))
            sketch.addGeometry(Part.Circle(
                V(local.x, local.y, 0), V(0, 0, 1), radius), False)
        self._dimension_hole_centers(sketch, dims)
        self._link_hole_centers(sketch, skip=self._typed(dims))

    @staticmethod
    def _hole_dims(dims, points):
        """``dims`` d'un perçage : une liste de booléens, au plus un par
        point (les absents valent faux)."""
        from engine.kernel import KernelError
        if dims is None:
            return []
        if (not isinstance(dims, (list, tuple))
                or any(type(d) is not bool for d in dims)
                or len(dims) > len(points or [])):
            raise KernelError("perçage : « dims » est une liste de vrai ou "
                              "faux, une par position")
        return list(dims)

    @staticmethod
    def _typed(dims):
        return {gid for gid, flag in enumerate(dims) if flag}

    def _dimension_hole_centers(self, sketch, dims):
        """Les centres tapés au clavier (``dims``) sont cotés depuis
        l'origine de l'esquisse, dans les deux sens — un point sur l'axe
        quand la cote vaudrait zéro."""
        import Sketcher
        for gid in sorted(self._typed(dims)):
            center = sketch.Geometry[gid].Center
            for value, kind, axis in ((center.x, "DistanceX", -2),
                                      (center.y, "DistanceY", -1)):
                if abs(value) < 1e-9:
                    sketch.addConstraint(Sketcher.Constraint(
                        "PointOnObject", gid, 3, axis))
                else:
                    sketch.addConstraint(Sketcher.Constraint(
                        kind, -1, 1, gid, 3, value))

    def _hole_positions_sketch(self, face, points, diameter, dims=None):
        """Esquisse sur ``face`` avec un cercle par point (monde → plan)."""
        from engine.kernel import KernelError
        import Part
        body = self._require_body()
        doc = self._require_doc()
        sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
        body.addObject(sketch)
        sketch.Label = self._t("Esquisse")
        self._attach_to_face(sketch, face)
        sketch.recompute()
        V = self._app().Vector
        to_local = sketch.getGlobalPlacement().inverse()
        try:
            dims = self._hole_dims(dims, points)
        except KernelError:
            doc.removeObject(sketch.Name)
            raise
        for point in points:
            if not isinstance(point, (list, tuple)) or len(point) != 3:
                doc.removeObject(sketch.Name)
                raise KernelError("perçage : une position est [x, y, z]")
            local = to_local.multVec(V(*(float(c) for c in point)))
            sketch.addGeometry(Part.Circle(
                V(local.x, local.y, 0), V(0, 0, 1), float(diameter) / 2), False)
        self._dimension_hole_centers(sketch, dims)
        self._link_hole_centers(sketch, skip=self._typed(dims))
        return sketch

    def _link_hole_centers(self, sketch, skip=()):
        """Un centre posé pile au centre d'une arête circulaire de la face
        (le clic s'y est aimanté) y reste lié : l'arête entre dans
        l'esquisse comme géométrie externe, le centre lui est coïncident.
        Comme dans les modeleurs courants, le trou suit alors le bossage
        quand une cote le déplace. Sans arête au même centre, le point
        reste libre ; un lien refusé n'empêche pas le perçage. ``skip`` :
        les cercles dont le centre est coté (tapé), qui ne se lient pas."""
        import Sketcher
        from engine.sketchref import FIRST_EXTERNAL, external_count
        support = (getattr(sketch, "AttachmentSupport", None)
                   or getattr(sketch, "Support", None) or [])
        if len(support) != 1:
            return
        base, subs = support[0]
        subs = list(subs) if isinstance(subs, (list, tuple)) else [subs]
        name = str(subs[0]) if len(subs) == 1 else ""
        if not (name.startswith("Face") and name[4:].isdigit()):
            return
        try:
            shape = base.Shape
            face = shape.Faces[int(name[4:]) - 1]
        except (AttributeError, IndexError):
            return
        # Les arêtes circulaires posées dans le plan de la face — les
        # siennes et celles des faces au même plan (positions sur deux
        # embases), comme dans les modeleurs courants.
        try:
            normal = face.normalAt(0, 0)
            origin = face.Vertexes[0].Point
        except (AttributeError, IndexError):
            return
        rounds = []
        for index, edge in enumerate(shape.Edges):
            curve = edge.Curve
            if getattr(curve, "TypeId", "") != "Part::GeomCircle":
                continue
            if (abs((curve.Center - origin).dot(normal)) > 1e-6
                    or abs(abs(curve.Axis.dot(normal)) - 1) > 1e-6):
                continue
            rounds.append((curve.Center, index))
        place = sketch.getGlobalPlacement()
        linked = {}
        for gid, geometry in enumerate(sketch.Geometry):
            if geometry.TypeId != "Part::GeomCircle" or gid in skip:
                continue
            center = place.multVec(geometry.Center)
            index = next((k for c, k in rounds
                          # Le client reçoit les centres arrondis au µm.
                          if c.distanceToPoint(center) < 1e-5), None)
            if index is None:
                continue
            try:
                if index not in linked:
                    sketch.addExternal(base.Name, "Edge{}".format(index + 1))
                    # Le rang de la référence ajoutée : ExternalGeometry
                    # compte les objets liés, pas leurs arêtes.
                    linked[index] = FIRST_EXTERNAL - (
                        external_count(sketch) - 1)
                sketch.addConstraint(Sketcher.Constraint(
                    "Coincident", gid, 3, linked[index], 3))
            except Exception:  # noqa: BLE001 - le lien est un plus
                continue
