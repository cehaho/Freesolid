"""Contraintes aux extrémités d'un lissage : quitter le premier profil,
arriver sur le dernier, perpendiculairement à son plan.

Le lissage de FreeCAD n'a pas d'option de tangence. On double le profil du
bout : une copie liée, cachée, posée à ``_LOFT_END_GAP`` du profil le long
de sa normale. La surface passe par les deux, donc part droit ; l'écart
mesuré à la normale reste sous 0,05° pour une pièce de 2 mm, et sous
0,002° dès 40 mm. Tout est natif : la copie suit l'esquisse, et une
expression la garde du côté du profil voisin quand un plan bouge.

Mixin de ``Kernel``. Pas d'import FreeCAD au niveau du module.
"""


class LoftEndsMixin:
    #: Valeurs de ``start`` et ``end``.
    _LOFT_ENDS = ("none", "normal")
    #: Distance entre un profil et sa copie, en mm.
    _LOFT_END_GAP = 0.001
    #: Marque d'une copie : « start » ou « end ».
    _LOFT_END = "FreeSolidLoftEnd"
    #: Sur un lissage : ses profils sont reliés du dernier au premier.
    _LOFT_TURNED = "FreeSolidLoftTurned"

    def _loft_links(self, obj):
        """Les profils d'un lissage, dans l'ordre, sans les copies cachées
        de ses extrémités ni les sections calculées sur ses guides."""
        guided = getattr(obj, self._GUIDE_PROFILES, None)
        if guided:
            return list(guided)
        links = [obj.Profile] + list(obj.Sections or [])
        if getattr(obj, self._LOFT_TURNED, False):
            links.reverse()
        return [link for link in links
                if not getattr(self._as_object(link), self._LOFT_END, "")]

    def _turn_loft(self, obj, turned):
        """Relie les profils de ``obj`` dans l'ordre choisi, ou à rebours
        (``turned``)."""
        if self._LOFT_TURNED not in obj.PropertiesList:
            obj.addProperty("App::PropertyBool", self._LOFT_TURNED,
                            "FreeSolid", "Profils reliés à rebours")
            obj.setEditorMode(self._LOFT_TURNED, 2)
        if bool(getattr(obj, self._LOFT_TURNED)) == bool(turned):
            return
        links = []
        for link in reversed([obj.Profile] + list(obj.Sections or [])):
            subs = [s for s in (link[1] if isinstance(link, (list, tuple))
                                and len(link) > 1 else ()) if s]
            links.append((self._as_object(link), subs or [""]))
        obj.Profile = links[0]
        obj.Sections = links[1:]
        setattr(obj, self._LOFT_TURNED, bool(turned))

    def _refresh_loft_sense(self, turned):
        """Remet à l'endroit les lissages que FreeCAD rend retournés.

        Selon le sens de ses profils, un lissage qui commence un corps
        sort en solide retourné : bon volume, mais un congé ou un
        chanfrein sur lui donne une pièce invalide. Relié à rebours, il a
        la même forme, à l'endroit, mais d'autres numéros de faces : pas
        touché dès que quelque chose le suit (une esquisse sur son bout
        passerait à l'autre). Un lissage d'avant, sans la marque, attend
        sa réédition. ``turned`` : ceux déjà vus par ce recalcul, une fois
        suffit. Vrai si l'un a changé."""
        changed = False
        for obj in self._require_doc().Objects:
            if (self._LOFT_TURNED not in obj.PropertiesList
                    or obj.Name in turned
                    or getattr(obj, "Suppressed", False)
                    or "Invalid" in (obj.State or ())
                    or any(user.TypeId != "PartDesign::Body"
                           for user in obj.InList)):
                continue
            solids = obj.Shape.Solids
            if solids and all(s.Orientation == "Reversed" for s in solids):
                turned.add(obj.Name)
                self._turn_loft(obj, not getattr(obj, self._LOFT_TURNED))
                changed = True
        return changed

    def _loft_ends(self, obj):
        """``{"start": …, "end": …}`` d'un lissage."""
        marks = {getattr(self._as_object(link), self._LOFT_END, "")
                 for link in list(obj.Sections or [])}
        return {side: "normal" if side in marks else "none"
                for side in ("start", "end")}

    def _loft_copy(self, body, sketch, label="Profil lié"):
        """``_profile_copy`` pour un lissage : des contours, pas de face.
        En 26.3, une copie à face compte deux fois le trou d'un profil
        percé, et le lissage est faux ou refusé."""
        copy = self._profile_copy(body, sketch, label)
        if copy is not None:
            copy.MakeFace = False
        return copy

    def _check_loft_result(self, obj, ends, guides=()):
        """Refuse un solide abîmé par une extrémité ou une guide : le noyau
        rate parfois, sans le dire, un enlèvement qui frôle une paroi."""
        from engine.kernel import KernelError
        if obj.Shape.isValid():
            return
        if guides:
            raise KernelError("le modeleur rate cette forme avec ces courbes "
                              "guides : écartez-les des parois voisines")
        if "normal" in ends.values():
            raise KernelError(
                "le modeleur rate cette forme avec des extrémités "
                "contraintes : essayez sans, ou écartez les profils des "
                "parois voisines")

    def _check_loft_ends(self, ends, ruled, closed):
        from engine.kernel import KernelError
        for side, value in ends.items():
            if value not in self._LOFT_ENDS:
                raise KernelError(
                    "extrémité d'un lissage inconnue « {} » — attendu : none "
                    "ou normal".format(value))
        if "normal" not in ends.values():
            return
        if ruled:
            raise KernelError("un lissage droit n'a pas de contrainte aux "
                              "extrémités")
        if closed:
            raise KernelError("un lissage en boucle fermée n'a pas "
                              "d'extrémités à contraindre")

    def _set_loft_ends(self, obj, ends):
        """Pose les contraintes ``ends`` sur les profils actuels de ``obj``.
        Rend les objets cachés neufs ; les anciens ne servent plus, à
        l'appelant de les ôter (``_drop_loft_ends``)."""
        from engine.kernel import KernelError
        self._turn_loft(obj, False)
        profiles = [self._as_object(link) for link in self._loft_links(obj)]
        made = []
        links = list(profiles)
        try:
            for side, near, far in (("end", -1, -2), ("start", 0, 1)):
                if ends.get(side) != "normal":
                    continue
                stub = self._loft_end(obj, profiles[near], profiles[far],
                                      side, made)
                links.insert(1 if side == "start" else len(links) - 1, stub)
            self._set_link(obj, "Sections", links[1:])
        except Exception as exc:  # noqa: BLE001
            self._remove_all(made)
            if isinstance(exc, KernelError):
                raise
            raise KernelError(str(exc))
        return made

    def _loft_end(self, obj, profile, neighbour, side, made):
        """La copie de ``profile``, décalée vers ``neighbour``."""
        body = obj.getParentGeoFeatureGroup()
        source = self._swept_source(obj, profile)
        frame = profile
        if source is not profile:
            # D'un autre corps : la normale de l'esquisse, vue du corps du
            # lissage, par un axe caché accroché à elle.
            frame = self._new_thin_helper(body, "PartDesign::Line",
                                          "SketchNormal",
                                          "Normale de l'esquisse")
            made.append(frame)
            frame.AttachmentSupport = [(source, "")]
            frame.MapMode = "ObjectZ"
            frame.Visibility = False
        stub = self._new_thin_binder(body, profile, 0.0, False,
                                     "Extrémité de lissage")
        made.append(stub)
        stub.MakeFace = False  # comme ``_loft_copy``
        stub.addProperty("App::PropertyString", self._LOFT_END, "FreeSolid",
                         "Extrémité de lissage contrainte")
        setattr(stub, self._LOFT_END, side)
        normal = "{}.Placement.Rotation * vector(0; 0; 1)".format(frame.Name)
        toward = "{}.Shape.BoundBox.Center - {}.Shape.BoundBox.Center".format(
            neighbour.Name, profile.Name)
        # Du côté du profil voisin ; à égalité (même plan), la normale.
        stub.setExpression("Placement", (
            "create(<<placement>>; {n} * (vdot({n}; {t}) > -0.000001 ? {g} : "
            "-{g}); create(<<rotation>>; 0; 0; 0))").format(
                n=normal, t=toward, g=self._LOFT_END_GAP))
        self._own_thin_helpers(obj, made)
        # Avant le lissage, qui s'en sert ; la pointe ne bouge pas.
        tip = body.Tip
        for helper in made:
            body.removeObject(helper)
            body.insertObject(helper, obj, False)
        body.Tip = tip
        return stub

    def _drop_loft_ends(self, obj):
        """Ôte les objets cachés des extrémités que ``obj`` n'emploie plus.
        Vrai s'il y en avait."""
        used = {self._as_object(link) for link in obj.Sections or []}
        stubs = [h for h in self._thin_helpers(obj)
                 if getattr(h, self._LOFT_END, "") and h not in used]
        self._remove_all(stubs)
        axes = [h for h in self._thin_helpers(obj)
                if h.TypeId == "PartDesign::Line" and not any(
                    getattr(user, self._LOFT_END, "") for user in h.InList)]
        self._remove_all(axes)
        return bool(stubs or axes)
