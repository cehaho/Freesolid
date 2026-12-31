"""Surfaces et solide : couper par une surface, supprimer ou remplacer une
face, surface médiane.

Sous-mixin de ``SurfaceMixin`` (voir ``__init__.py``). Pas d'import
FreeCAD au niveau du module : les méthodes importent le noyau à l'appel.
"""

import json

from engine.moveface import PICKS_PROP


class SurfaceSolidMixin:
    @staticmethod
    def _surface_normal(shape):
        """Normale moyenne d'une peau (pondérée par l'aire des faces)."""
        import FreeCAD as App
        total = App.Vector(0, 0, 0)
        for face in shape.Faces:
            u0, u1, v0, v1 = face.ParameterRange
            normal = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
            total = total + normal * face.Area
        return total

    def add_surface_cut(self, surface, flip=False, thickness=None):
        """Couper le solide avec une surface : tout ce qui est du côté de
        la normale (ou de l'autre, ``flip``) part. La surface balaie un
        demi-espace (extrusion paramétrique), combiné en soustraction dans
        l'historique — la coupe suit la surface quand elle change.
        ``thickness`` : seule une bande de cette épaisseur part (la surface
        épaissie, ``Part::Offset`` rempli) — épaissir en enlevant."""
        from engine.kernel import KernelError
        body = self._require_body()
        doc = self._require_doc()
        shape = getattr(body, "Shape", None)
        if shape is None or not shape.Solids:
            raise KernelError("couper avec une surface demande un solide")
        src = self._get_surface(surface)
        if not src.Shape.Faces:
            raise KernelError("couper demande une surface, pas une courbe")
        if thickness is not None:
            thickness = abs(float(thickness))
            if thickness < 1e-9:
                raise KernelError("l'épaisseur ne peut pas être nulle")
        before = shape.Volume
        half = self._surface_cut_half(src, shape, flip, thickness)
        tool_body = doc.addObject("PartDesign::Body", "SurfaceCutBody")
        self._mark_internal(tool_body)
        tool_body.BaseFeature = half

        def discard():
            # Le corps outil range un « BaseFeature » interne : le retirer
            # aussi, sinon il reste orphelin et invalide.
            names = [o.Name for o in (getattr(tool_body, "Group", None)
                                      or [])]
            for name in names + [tool_body.Name, half.Name]:
                try:
                    doc.removeObject(name)
                except Exception:
                    pass

        try:
            doc.recompute()
            self.add_boolean(tool=tool_body.Name, type="cut")
        except KernelError:
            discard()
            raise
        tip = body.Tip
        after = body.Shape.Volume if body.Shape.Solids else 0.0
        problem = None
        if abs(after - before) < 1e-6 * max(before, 1.0):
            problem = ("la surface épaissie ne touche pas le solide"
                       if thickness is not None else
                       "la surface ne coupe pas le solide — elle doit le "
                       "traverser de part en part")
        elif after < 1e-6 * before:
            problem = ("la surface enlève tout le solide — inversez le côté")
        if problem:
            self._drop_failed_feature(body, doc, tip, tip.BaseFeature)
            discard()
            self._recompute()
            raise KernelError(problem)
        tip.Label = self._t("Épaissir en enlevant" if thickness is not None
                            else "Couper avec une surface")
        self._stamp(tip, cutsurface=src.Name, cutflip=int(bool(flip)),
                    cutthick=float(thickness or 0.0))
        return self.get_tree()

    @staticmethod
    def _defeatured(base_shape, faces):
        """Le solide sans ses faces ``faces`` (indices base 0) — les faces
        voisines se prolongent pour refermer la matière."""
        from engine.kernel import KernelError
        picked = []
        for face in faces:
            if face < 0 or face >= len(base_shape.Faces):
                raise KernelError("face inconnue : {}".format(face))
            picked.append(base_shape.Faces[face])
        try:
            result = base_shape.defeaturing(picked)
        except Exception:  # noqa: BLE001
            result = None
        if (result is None or result.isNull() or not result.Solids
                or not result.isValid()):
            raise KernelError("le modeleur ne sait pas retirer ces faces "
                              "— essayez-les une par une, ou une face qui "
                              "touche moins de voisines")
        return result

    def add_delete_face(self, faces):
        """Supprimer des faces du solide : le trou se referme par les faces
        voisines (perçage, congé, bossage retirés). La forme suit les
        fonctions d'avant : elle est recalculée à chaque reconstruction."""
        from engine.kernel import KernelError
        tip = self._solid_tip("supprimer une face demande un solide")
        indices = sorted({int(f) for f in faces or ()})
        if not indices:
            raise KernelError("cliquez les faces à supprimer")
        stamps = {"defeatbase": tip.Name,
                  "defeatfaces": ";".join(str(i) for i in indices)}
        result = self._frozen_result(stamps, tip.Shape)
        return self._commit_frozen(
            tip, result, stamps, "Supprimer la face",
            {"deletefaces": stamps["defeatfaces"]})

    def add_replace_face(self, face, surface):
        """Remplacer une face du solide par une surface : la matière
        s'étend ou se retire jusqu'à la surface, qui doit couvrir la face."""
        tip = self._solid_tip("remplacer une face demande un solide")
        src = self._get_surface(surface)
        stamps = {"replacebase": tip.Name, "replaceface": int(face),
                  "replacesurface": src.Name}
        result = self._frozen_result(stamps, tip.Shape)
        return self._commit_frozen(
            tip, result, stamps, "Remplacer la face",
            {"replacedface": int(face) + 1, "replacedby": src.Name})

    def _solid_tip(self, message):
        from engine.kernel import KernelError
        body = self._require_body()
        tip = body.Tip
        shape = getattr(body, "Shape", None)
        if tip is None or shape is None or not shape.Solids:
            raise KernelError(message)
        return tip

    def _frozen_result(self, stamps, base_shape):
        """Forme calculée d'une suppression ou d'un remplacement de face."""
        from engine.kernel import KernelError
        if "vchamfer" in stamps:
            return self._vertex_chamfered(base_shape, stamps["vchamfer"])
        if "rib" in stamps:
            return self._rib_shape(base_shape, stamps["rib"])
        if "move" in stamps:
            return self._faces_moved(base_shape, stamps["move"])
        if "mir" in stamps:
            return self._mirrored_whole(base_shape, stamps["mir"])
        if "spat" in stamps:
            return self._sketch_patterned(base_shape, stamps["spat"])
        if "defeatfaces" in stamps:
            faces = [int(f) for f in str(stamps["defeatfaces"]).split(";")
                     if f != ""]
            return self._defeatured(base_shape, faces)
        face = int(stamps["replaceface"])
        if face < 0 or face >= len(base_shape.Faces):
            raise KernelError("face inconnue : {}".format(face))
        src = self._require_doc().getObject(str(stamps["replacesurface"]))
        if src is None or not src.Shape.Faces:
            raise KernelError("surface inconnue : {}".format(
                stamps["replacesurface"]))
        return self._replaced(base_shape, face, src.Shape)

    @staticmethod
    def _replaced(base_shape, face_index, surface_shape):
        """Le solide dont la face, elle seule, va jusqu'à la surface."""
        from engine.facereplace import replace_face
        from engine.kernel import KernelError
        try:
            return replace_face(base_shape, face_index, surface_shape)
        except ValueError as exc:
            raise KernelError(str(exc)) from exc

    def _commit_frozen(self, tip, result, stamps, label, feature_stamps,
                       plan=None):
        """Range une forme calculée dans l'historique : un booléen d'ajout
        (la matière ne fait que croître), d'intersection (elle ne fait que
        diminuer) — ou les deux à la suite, quand elle fait les deux.
        ``plan`` : ``[(opération, forme)]`` quand on sait déjà ce qu'il
        suffit d'ajouter ou d'ôter, bien plus vite calculé qu'avec la pièce
        entière."""
        from engine.kernel import KernelError
        body = self._require_body()
        doc = self._require_doc()
        before = tip.Shape
        tolerance = 1e-6 * max(before.Volume, 1.0)
        if plan is not None:
            steps = [(kind.lower(), tool) for kind, tool in plan]
        elif before.cut(result).Volume < tolerance:
            steps = [("fuse", result)]
        elif result.cut(before).Volume < tolerance:
            steps = [("common", result)]
        else:
            steps = [("fuse", result), ("common", result)]
        created = []
        features = []
        # Tant que ses étapes ne sont pas toutes rangées, un déplacement de
        # face ne se recalcule pas : la seconde croirait partir de la
        # première, où ses faces ne sont plus.
        if "move" in stamps:
            self._frozen_pending = created
        # De même, l'ajout seul n'a pas encore son intersection : ce n'est
        # pas une fonction passée de l'autre côté (``_refit_frozen``).
        self._frozen_committing = True

        def discard():
            for feature in reversed(features):
                try:
                    self._drop_failed_feature(body, doc, feature,
                                              feature.BaseFeature)
                except Exception:
                    pass
            for obj in reversed(created):
                names = [o.Name for o in (getattr(obj, "Group", None) or [])]
                for name in names + [obj.Name]:
                    try:
                        doc.removeObject(name)
                    except Exception:
                        pass

        try:
            for step, tool in steps:
                frozen = doc.addObject("Part::Feature", "FrozenShape")
                self._mark_internal(frozen)
                frozen.Shape = tool
                self._stamp(frozen, **stamps)
                tool_body = doc.addObject("PartDesign::Body", "FrozenBody")
                self._mark_internal(tool_body)
                tool_body.BaseFeature = frozen
                created += [frozen, tool_body]
                doc.recompute()
                self.add_boolean(tool=tool_body.Name, type=step)
                features.append(body.Tip)
        except KernelError:
            self._frozen_pending = ()
            self._frozen_committing = False
            discard()
            self._recompute()
            raise
        finally:
            self._frozen_pending = ()
            self._frozen_committing = False
        if abs(body.Shape.Volume - result.Volume) > tolerance:
            discard()
            self._recompute()
            raise KernelError("le modeleur n'a pas pu ranger cette forme dans "
                              "l'historique")
        owner = features[-1]
        owner.Label = self._numbered(self._t(label))
        self._stamp(owner, **feature_stamps)
        for helper in features[:-1]:
            # L'ajout d'un cas mixte : auxiliaire caché de la fonction,
            # une seule ligne dans l'arbre.
            helper.Label = self._t(label + " — ajout")
            helper.addProperty("App::PropertyBool", self._THIN_HELPER,
                               "FreeSolid", "Objet auxiliaire")
            setattr(helper, self._THIN_HELPER, True)
            helper.addProperty("App::PropertyString", "FreeSolidThinOwner",
                               "FreeSolid", "Fonction propriétaire")
            helper.FreeSolidThinOwner = owner.Name
        if features[:-1]:
            # Avant ce rattachement, la deuxième forme prenait l'ajout pour
            # sa base (``_rebase_frozen``) : les deux partent de ``tip``.
            for frozen in created[::2]:
                self._stamp(frozen, **stamps)
        return self.get_tree()

    def _frozen_steps(self, owner):
        """``[(booléen, forme figée), …]`` d'une suppression ou d'un
        remplacement de face : l'ajout auxiliaire d'un cas mixte d'abord,
        la fonction elle-même ensuite."""
        body = owner.getParentGeoFeatureGroup()
        helpers = [o for o in body.Group
                   if getattr(o, "FreeSolidThinOwner", "") == owner.Name]
        steps = []
        for boolean in helpers + [owner]:
            tools = self._boolean_tools(boolean)
            steps.append((boolean, tools[0].BaseFeature if tools else None))
        return steps

    def _frozen_owner(self, frozen):
        """La fonction (suppression ou remplacement de face, chanfrein de
        sommet) dont le booléen prend la forme figée ``frozen``, ou None."""
        doc = self._require_doc()
        for body in self._history_bodies():
            for boolean in body.Group:
                if boolean.TypeId != "PartDesign::Boolean":
                    continue
                if not any(getattr(tool, "BaseFeature", None) is frozen
                           for tool in self._boolean_tools(boolean)):
                    continue
                owner = getattr(boolean, "FreeSolidThinOwner", "")
                return doc.getObject(owner) if owner else boolean
        return None

    def _frozen_chain_base(self, frozen):
        """La fonction juste avant la fonction figée de ``frozen`` dans son
        corps — celle d'où sa forme part —, ou None."""
        owner = self._frozen_owner(frozen)
        if owner is None:
            return None
        return getattr(self._frozen_steps(owner)[0][0], "BaseFeature", None)

    def _rebase_frozen(self, frozen, old, new):
        """Une fonction s'est glissée avant la fonction figée (posée sous la
        barre reculée, ou réordonnée) : sa forme part maintenant de
        ``new``. Ses faces ou son sommet, numérotés sur ``old``, sont
        retrouvés sur ``new`` par leur géométrie ; ce qui n'y est plus
        garde son numéro (l'erreur se verra). Les tampons des formes
        figées de la fonction et de la fonction elle-même suivent. Rend
        ceux du calcul (``_frozen_result``)."""
        from engine.vertexchamfer import format_spec, parse_spec
        owner = self._frozen_owner(frozen)
        before = getattr(old, "Shape", None)
        after = new.Shape
        if getattr(frozen, "FreeSolidSpatbase", ""):
            # Une répétition pilotée par esquisse ne numérote rien sur la
            # pièce : elle part seulement de la nouvelle fonction d'avant.
            # Le long d'arêtes ou sur une face, elle les retrouve.
            spec = self._spat_rebased(frozen, before, new)
            stamps = {"spatbase": new.Name, "spat": spec}
            owned = {"spatspec": spec}
            result = {"spat": spec}
        elif getattr(frozen, "FreeSolidMirbase", ""):
            # Une symétrie suit sa face par un lien, pas par un numéro.
            stamps = {"mirbase": new.Name}
            owned = {}
            result = self._merged_mirror_stamps(frozen, new)
        elif getattr(frozen, "FreeSolidMovebase", ""):
            spec = self._rebased_move(frozen, old, new)
            text = json.dumps(spec)
            stamps = {"movebase": new.Name, "move": text}
            owned = {"movespec": text}
            result = {"move": text}
            for _, shape in (self._frozen_steps(owner) if owner is not None
                             else [(None, frozen)]):
                if shape is not None:
                    self._set_move_picks(shape, new, spec)
        elif getattr(frozen, "FreeSolidRibbase", ""):
            # Une nervure ne numérote rien sur la pièce : elle part
            # seulement de la nouvelle fonction d'avant.
            spec = frozen.FreeSolidRib
            stamps = {"ribbase": new.Name, "rib": spec}
            owned = {"ribspec": spec}
            result = {"rib": spec}
        elif getattr(frozen, "FreeSolidVchamferbase", ""):
            vertex, distances = parse_spec(frozen.FreeSolidVchamfer)
            spec = format_spec(_same_vertex(before, after, vertex),
                               distances)
            stamps = {"vchamferbase": new.Name, "vchamfer": spec}
            owned = {"vchamferspec": spec}
            result = {"vchamfer": spec}
        elif getattr(frozen, "FreeSolidDefeatbase", ""):
            faces = ";".join(
                str(_same_face(before, after, int(f)))
                for f in str(frozen.FreeSolidDefeatfaces).split(";")
                if f != "")
            stamps = {"defeatbase": new.Name, "defeatfaces": faces}
            owned = {"deletefaces": faces}
            result = {"defeatfaces": faces}
        else:
            face = _same_face(before, after, int(frozen.FreeSolidReplaceface))
            surface = frozen.FreeSolidReplacesurface
            stamps = {"replacebase": new.Name, "replaceface": face,
                      "replacesurface": surface}
            owned = {"replacedface": face + 1, "replacedby": surface}
            result = {"replaceface": face, "replacesurface": surface}
        shapes = ([shape for _, shape in self._frozen_steps(owner)]
                  if owner is not None else [frozen])
        for shape in shapes:
            if shape is not None:
                self._stamp(shape, **stamps)
        if owner is not None:
            self._stamp(owner, **owned)
        return result

    def _set_frozen_face_params(self, owner, values):
        """``set_params`` d'une suppression (``faces``) ou d'un
        remplacement de face (``face``, ``surface``) du solide, re-choisis
        sur la pièce à son rang. La forme se recalcule sur la fonction
        d'avant ; le booléen suit : un ajout, une intersection, ou les deux
        à la suite quand elle fait les deux. Tout ou rien."""
        from engine.kernel import KernelError
        deleting = bool(getattr(owner, "FreeSolidDeletefaces", ""))
        allowed = ("faces",) if deleting else ("face", "surface")
        for key in values:
            if key not in allowed:
                raise KernelError("propriété non éditable : {}".format(key))
        doc = self._require_doc()
        frozen = self._frozen_steps(owner)[-1][1]
        base = doc.getObject(frozen.FreeSolidDefeatbase if deleting
                             else frozen.FreeSolidReplacebase)
        if deleting:
            indices = sorted({int(f) for f in values.get("faces") or ()})
            if not indices:
                raise KernelError("cliquez les faces à supprimer")
            stamps = {"defeatbase": base.Name,
                      "defeatfaces": ";".join(str(i) for i in indices)}
            owned = {"deletefaces": stamps["defeatfaces"]}
        else:
            face = int(values.get("face", frozen.FreeSolidReplaceface))
            surface = frozen.FreeSolidReplacesurface
            if "surface" in values:
                src = self._get_surface(str(values["surface"]))
                self._refuse_later_source(owner, src)
                surface = src.Name
            stamps = {"replacebase": base.Name, "replaceface": face,
                      "replacesurface": surface}
            owned = {"replacedface": face + 1, "replacedby": surface}
        return self._restamp_frozen(
            owner, base.Shape, stamps, owned,
            "Supprimer la face" if deleting else "Remplacer la face")

    def _restamp_frozen(self, owner, before, stamps, owned, label):
        """La forme figée d'``owner`` recalculée sur ``before`` avec de
        nouveaux tampons ; ceux de la fonction (``owned``) suivent. Tout ou
        rien."""
        self._replace_frozen(owner, before,
                             self._frozen_result(stamps, before),
                             stamps, owned, label)
        return self.get_tree()

    def _replace_frozen(self, owner, before, result, stamps, owned, label,
                        follow=None, plan=None):
        """Range une nouvelle forme calculée dans une fonction figée
        existante : l'ajout, l'intersection ou les deux se choisissent à
        nouveau. ``follow(forme)`` : ce qui reste à poser sur chaque forme.
        ``plan`` : comme pour ``_commit_frozen``. Tout ou rien."""
        from engine.kernel import KernelError, _explain
        doc = self._require_doc()
        steps = self._frozen_steps(owner)
        tolerance = 1e-6 * max(before.Volume, 1.0)
        if plan is not None and len(steps) == 2 and len(plan) == 1:
            plan = None  # deux étapes déjà là : l'ajout, l'intersection
        if len(steps) == 1 and plan is None:
            lost = before.cut(result).Volume >= tolerance
            gained = result.cut(before).Volume >= tolerance
            plan = ([("Fuse", result), ("Common", result)]
                    if lost and gained
                    else [("Common" if lost else "Fuse", result)])
        elif plan is None:
            plan = [("Fuse", result), ("Common", result)]
        saved = [(boolean, "Type", boolean.Type) for boolean, _ in steps] + [
            (owner, "FreeSolid" + key.capitalize(),
             getattr(owner, "FreeSolid" + key.capitalize()))
            for key in owned]
        for _, shape in steps:
            saved.append((shape, "Shape", shape.Shape.copy()))
            saved += [(shape, "FreeSolid" + key.capitalize(),
                       getattr(shape, "FreeSolid" + key.capitalize()))
                      for key in stamps]
            if PICKS_PROP in shape.PropertiesList:
                saved.append((shape, PICKS_PROP, getattr(shape, PICKS_PROP)))
        made = []
        try:
            if len(steps) < len(plan):
                # Elle ajoute et retire de la matière : un ajout auxiliaire
                # se pose avant elle, qui devient l'intersection.
                made = self._insert_frozen_fuse(
                    owner, result, stamps, label)
                steps.insert(0, (made[0], made[2]))
            for (boolean, shape), (kind, tool) in zip(steps, plan):
                if boolean.Type != kind:
                    boolean.Type = kind
                shape.Shape = tool
                self._stamp(shape, **stamps)
                if follow is not None:
                    follow(shape)
            self._stamp(owner, **owned)
            self._recompute()
            if abs(owner.Shape.Volume - result.Volume) > tolerance:
                raise KernelError("le modeleur n'a pas pu ranger cette "
                                  "forme dans l'historique")
        except Exception as exc:  # noqa: BLE001
            body = owner.getParentGeoFeatureGroup()
            if made:
                tip = body.Tip
                body.removeObject(made[0])
                for obj in made:
                    try:
                        doc.removeObject(obj.Name)
                    except Exception:  # noqa: BLE001
                        pass
                body.Tip = tip
            for obj, prop, value in saved:
                if obj not in made:
                    setattr(obj, prop, value)
            try:
                self._recompute()
            except KernelError:
                pass
            message = (str(exc) if isinstance(exc, KernelError)
                       else _explain(exc))
            raise KernelError(
                "{} — la pièce n'a pas été modifiée".format(message))

    def _refit_frozen(self, frozen, before, result):
        """Après reconstruction : la fonction figée de ``frozen`` rend-elle
        encore ``result`` ? Une surface de remplacement passée de l'autre
        côté de la face ôte de la matière au lieu d'en ajouter : le booléen
        change d'opération, ou reçoit son ajout auxiliaire quand il lui
        faut les deux. Vrai si l'historique a changé."""
        owner = self._frozen_owner(frozen)
        if (self._frozen_committing or owner is None
                or self._is_disabled(owner)
                or self._is_rolled_back(owner)
                or "Invalid" in (owner.State or ())):
            return False
        tolerance = 1e-6 * max(before.Volume, 1.0)
        if abs(owner.Shape.Volume - result.Volume) <= tolerance:
            return False
        steps = self._frozen_steps(owner)
        if len(steps) != 1:
            return False  # l'ajout puis l'intersection rendent toute forme
        lost = before.cut(result).Volume >= tolerance
        gained = result.cut(before).Volume >= tolerance
        kind = "Common" if lost else "Fuse"
        if lost and gained:
            stamps = {
                key: getattr(frozen, "FreeSolid" + key.capitalize())
                for key in ("defeatbase", "defeatfaces", "replacebase",
                            "replaceface", "replacesurface")
                if "FreeSolid" + key.capitalize() in frozen.PropertiesList}
            self._insert_frozen_fuse(
                owner, result, stamps, "Supprimer la face"
                if "defeatfaces" in stamps else "Remplacer la face")
        elif owner.Type == kind:
            return False
        if owner.Type != kind:
            owner.Type = kind
        return True

    def _insert_frozen_fuse(self, owner, result, stamps, label):
        """L'ajout auxiliaire d'une forme figée, posé juste avant
        ``owner`` : ``[booléen, corps outil, forme]``."""
        doc = self._require_doc()
        body = owner.getParentGeoFeatureGroup()
        frozen = doc.addObject("Part::Feature", "FrozenShape")
        self._mark_internal(frozen)
        frozen.Shape = result
        self._stamp(frozen, **stamps)
        tool_body = doc.addObject("PartDesign::Body", "FrozenBody")
        self._mark_internal(tool_body)
        tool_body.BaseFeature = frozen
        helper = doc.addObject("PartDesign::Boolean", "Boolean")
        tip = body.Tip
        body.insertObject(helper, owner, False)
        body.Tip = tip
        helper.Type = "Fuse"
        self._set_boolean_tools(helper, [tool_body])
        helper.Label = self._t(label + " — ajout")
        helper.addProperty("App::PropertyBool", self._THIN_HELPER,
                           "FreeSolid", "Objet auxiliaire")
        setattr(helper, self._THIN_HELPER, True)
        helper.addProperty("App::PropertyString", "FreeSolidThinOwner",
                           "FreeSolid", "Fonction propriétaire")
        helper.FreeSolidThinOwner = owner.Name
        return [helper, tool_body, frozen]

    def _set_mid_params(self, obj, values):
        """Surface médiane : ses deux faces en vis-à-vis (``faces``, base
        0), ou toutes les parois plus minces que ``thickness``."""
        from engine.kernel import KernelError
        base = self._require_doc().getObject(obj.FreeSolidMidbase)
        if "faces" in values:
            pair = [int(f) for f in values["faces"] or ()]
            if len(pair) != 2 or pair[0] == pair[1]:
                raise KernelError("cliquez les deux faces en vis-à-vis de "
                                  "la paroi")
            spec = "%d;%d" % tuple(pair)
        elif "thickness" in values:
            thickness = values["thickness"]
            if thickness is None or float(thickness) <= 0:
                raise KernelError("indiquez l'épaisseur de paroi maximale")
            spec = "auto:%.9g" % float(thickness)
        else:
            return
        obj.Shape = self._mid_from_spec(base.Shape, spec)
        self._stamp(obj, midfaces=spec)

    def surface_mid(self, faces=None, thickness=None):
        """Surface médiane d'une paroi. Deux faces cliquées en vis-à-vis :
        planes parallèles et cylindres concentriques exacts, faces
        quelconques par une surface interpolée sur les points milieux.
        Sans faces : toutes les paires de la pièce plus proches que
        ``thickness`` (paroi mince). Recalculée à chaque reconstruction."""
        from engine.kernel import KernelError
        tip = self._solid_tip("une surface médiane demande un solide")
        pair = [int(f) for f in faces or ()]
        if pair:
            if len(pair) != 2 or pair[0] == pair[1]:
                raise KernelError("cliquez les deux faces en vis-à-vis de "
                                  "la paroi")
            spec = "%d;%d" % tuple(pair)
        else:
            if thickness is None or float(thickness) <= 0:
                raise KernelError("indiquez l'épaisseur de paroi maximale")
            spec = "auto:%.9g" % float(thickness)
        stamps = {"midbase": tip.Name, "midfaces": spec}
        shape = self._mid_from_spec(tip.Shape, spec)
        doc = self._require_doc()
        feature = doc.addObject("Part::Feature", "Surface")
        feature.Label = self._t("Surface médiane")
        feature.Shape = shape
        self._stamp(feature, **stamps)
        doc.recompute()
        return self.get_tree()

    def _mid_from_spec(self, base_shape, spec):
        from engine.kernel import KernelError
        import Part
        spec = str(spec)
        if not spec.startswith("auto:"):
            return self._mid_shape(base_shape,
                                   [int(f) for f in spec.split(";")])
        limit = float(spec[5:])
        pairs = self._mid_pairs(base_shape, limit)
        if not pairs:
            raise KernelError("aucune paire de faces en vis-à-vis plus "
                              "proche que l'épaisseur indiquée")
        return Part.Compound([self._mid_shape(base_shape, list(p))
                              for p in pairs])

    @staticmethod
    def _mid_pairs(base_shape, limit):
        """Paires de faces d'une paroi mince : plans antiparallèles qui se
        recouvrent, cylindres coaxiaux — écart au plus ``limit``."""
        faces = base_shape.Faces
        pairs = []
        used = set()
        for i, a in enumerate(faces):
            for j in range(i + 1, len(faces)):
                if i in used or j in used:
                    continue
                b = faces[j]
                ta, tb = a.Surface.TypeId, b.Surface.TypeId
                if ta != tb or ta not in ("Part::GeomPlane",
                                          "Part::GeomCylinder"):
                    continue
                gap = a.distToShape(b)[0]
                if gap < 1e-6 or gap > limit + 1e-9:
                    continue
                if ta == "Part::GeomPlane":
                    na = a.normalAt(*a.Surface.parameter(a.CenterOfMass))
                    nb = b.normalAt(*b.Surface.parameter(b.CenterOfMass))
                    if na.dot(nb) > -0.999:
                        continue
                    # L'écart des plans égale l'écart des faces : elles se
                    # font face (pas seulement voisines par un coin).
                    plane_gap = abs((b.CenterOfMass - a.CenterOfMass).dot(na))
                    if abs(plane_gap - gap) > 1e-6:
                        continue
                else:
                    ca, cb = a.Surface, b.Surface
                    if (abs(abs(ca.Axis.dot(cb.Axis)) - 1) > 1e-6
                            or (cb.Center - ca.Center).cross(ca.Axis).Length
                            > 1e-6):
                        continue
                pairs.append((i, j))
                used.update((i, j))
        return pairs

    @classmethod
    def _mid_shape(cls, base_shape, pair):
        """Peau à mi-chemin de deux faces : décalage exact pour des plans
        parallèles ou des cylindres concentriques, sinon surface interpolée
        sur les milieux d'une grille de points."""
        from engine.kernel import KernelError
        for f in pair:
            if f < 0 or f >= len(base_shape.Faces):
                raise KernelError("face inconnue : {}".format(f))
        first, second = (base_shape.Faces[f] for f in pair)
        gap = first.distToShape(second)[0]
        if gap < 1e-6:
            raise KernelError("les deux faces se touchent — choisissez les "
                              "deux côtés d'une paroi")
        if cls._offset_pair(first, second):
            for value in (-gap / 2, gap / 2):
                try:
                    candidate = first.makeOffsetShape(value, 1e-6)
                except Exception:  # noqa: BLE001
                    continue
                if (candidate.Faces and abs(candidate.distToShape(second)[0]
                                            - gap / 2)
                        < 1e-3 * max(gap, 1.0)):
                    return candidate
        return cls._mid_general(first, second)

    @staticmethod
    def _offset_pair(first, second):
        """Vrai si une face est un décalé de l'autre : plans parallèles,
        cylindres coaxiaux."""
        ta, tb = first.Surface.TypeId, second.Surface.TypeId
        if ta != tb:
            return False
        if ta == "Part::GeomPlane":
            return abs(abs(first.Surface.Axis.dot(second.Surface.Axis))
                       - 1) < 1e-9
        if ta == "Part::GeomCylinder":
            ca, cb = first.Surface, second.Surface
            return (abs(abs(ca.Axis.dot(cb.Axis)) - 1) < 1e-9
                    and (cb.Center - ca.Center).cross(ca.Axis).Length < 1e-6)
        return False

    @staticmethod
    def _mid_general(first, second, count=9):
        """Milieux de la grille de la première face et de leurs projetés
        sur la seconde, interpolés en B-spline."""
        from engine.kernel import KernelError
        import Part
        u0, u1, v0, v1 = first.ParameterRange
        grid = []
        try:
            for i in range(count):
                row = []
                for j in range(count):
                    u = u0 + (u1 - u0) * i / (count - 1)
                    v = v0 + (v1 - v0) * j / (count - 1)
                    point = first.valueAt(u, v)
                    vertex = Part.Vertex(point)
                    other = vertex.distToShape(second)[1][0][1]
                    row.append((point + other) * 0.5)
                grid.append(row)
            surface = Part.BSplineSurface()
            surface.interpolate(grid)
            result = surface.toShape()
        except Exception:  # noqa: BLE001
            result = None
        if result is None or result.isNull() or not result.isValid():
            raise KernelError("surface médiane : le modeleur ne sait pas "
                              "suivre ces deux faces")
        return result

    def _surface_cut_half(self, src, shape, flip, thickness):
        """L'outil d'une coupe par surface : le demi-espace que la surface
        balaie du côté de sa normale (ou de l'autre, ``flip``), ou la
        bande de ``thickness`` qu'elle occupe épaissie. ``shape`` : le
        solide à couper, pour la portée du demi-espace."""
        from engine.kernel import KernelError
        doc = self._require_doc()
        if thickness:
            half = doc.addObject("Part::Offset", "SurfaceCutThick")
            self._mark_internal(half)
            half.Source = src
            half.Value = -thickness if flip else thickness
            half.Fill = True
            return half
        normal = self._surface_normal(src.Shape)
        if normal.Length < 1e-9:
            raise KernelError("la surface n'a pas de côté défini — elle se "
                              "referme sur elle-même")
        normal.normalize()
        half = doc.addObject("Part::Extrusion", "SurfaceCutHalf")
        self._mark_internal(half)
        half.Base = src
        half.DirMode = "Custom"
        half.Dir = normal * -1 if flip else normal
        half.LengthFwd = max(1000.0, 4 * shape.BoundBox.DiagonalLength
                             + 4 * src.Shape.BoundBox.DiagonalLength)
        half.Solid = True
        return half

    @staticmethod
    def _surface_cut_tool(obj):
        """Le corps outil d'une coupe par surface et son outil (demi-espace
        ou bande épaisse)."""
        from engine.kernel import KernelError
        tool_body = next((o for o in (getattr(obj, "Group", None) or [])
                          if o.TypeId == "PartDesign::Body"), None)
        half = getattr(tool_body, "BaseFeature", None)
        if half is None:
            raise KernelError("coupe incomplète — le corps outil est absent")
        return tool_body, half

    def _set_surface_cut_params(self, obj, values):
        """``set_params`` d'une coupe par surface, comme à la création :
        sa surface outil (``surface``), le côté (``flip``), la bande
        épaisse (``thickness`` ; 0 ou None : tout un côté). L'outil se
        refait quand la surface ou le genre change ; tout ou rien."""
        from engine.kernel import KernelError, _explain
        for key in values:
            if key not in ("surface", "flip", "thickness"):
                raise KernelError("propriété non éditable : {}".format(key))
        doc = self._require_doc()
        tool_body, half = self._surface_cut_tool(obj)
        banded = half.TypeId == "Part::Offset"
        src = half.Source if banded else half.Base
        if "surface" in values:
            src = self._get_surface(values["surface"])
            if not src.Shape.Faces:
                raise KernelError("couper demande une surface, pas une "
                                  "courbe")
            self._refuse_later_source(obj, src)
        flip = bool(values.get("flip", obj.FreeSolidCutflip))
        thickness = (values["thickness"] if "thickness" in values
                     else float(obj.FreeSolidCutthick or 0.0))
        thickness = abs(float(thickness or 0.0))
        if "thickness" in values and values["thickness"] is not None \
                and thickness < 1e-9:
            raise KernelError("l'épaisseur ne peut pas être nulle")
        base = getattr(obj, "BaseFeature", None)
        shape = base.Shape if base is not None else obj.Shape
        stamps = [(name, getattr(obj, name)) for name in
                  ("FreeSolidCutsurface", "FreeSolidCutflip",
                   "FreeSolidCutthick")]
        made = None
        rebuild = (src is not (half.Source if banded else half.Base)
                   or banded != bool(thickness))
        try:
            if rebuild:
                made = self._surface_cut_half(src, shape, flip, thickness)
                tool_body.BaseFeature = made
            elif banded:
                half.Value = -thickness if flip else thickness
            elif flip != bool(obj.FreeSolidCutflip):
                half.Dir = half.Dir * -1
            self._stamp(obj, cutsurface=src.Name, cutflip=int(flip),
                        cutthick=thickness)
            self._recompute()
            self._check_surface_cut(obj, shape, thickness)
        except Exception as exc:  # noqa: BLE001
            for name, value in stamps:
                setattr(obj, name, value)
            if made is not None:
                tool_body.BaseFeature = half
                try:
                    doc.removeObject(made.Name)
                except Exception:  # noqa: BLE001
                    pass
            elif rebuild:
                pass  # l'outil d'avant n'a pas été touché
            elif banded:
                half.Value = (-1 if stamps[1][1] else 1) * stamps[2][1]
            elif flip != bool(stamps[1][1]):
                half.Dir = half.Dir * -1
            try:
                self._recompute()
            except KernelError:
                pass  # l'état d'avant était sain : ne pas masquer exc
            message = (str(exc) if isinstance(exc, KernelError)
                       else _explain(exc))
            raise KernelError(
                "{} — la pièce n'a pas été modifiée".format(message))
        if made is not None:
            doc.removeObject(half.Name)
            self._recompute()
        return self.get_tree()

    @staticmethod
    def _check_surface_cut(obj, shape, thickness):
        """Une coupe par surface enlève de la matière, sans tout enlever."""
        from engine.kernel import KernelError
        before = shape.Volume if shape.Solids else 0.0
        after = obj.Shape.Volume if obj.Shape.Solids else 0.0
        if abs(after - before) < 1e-6 * max(before, 1.0):
            raise KernelError("la surface épaissie ne touche pas le solide"
                              if thickness else
                              "la surface ne coupe pas le solide — elle doit "
                              "le traverser de part en part")
        if after < 1e-6 * before:
            raise KernelError("la surface enlève tout le solide — inversez "
                              "le côté")

    def edit_surface_cut(self, feature, flip, thickness=None):
        """Rééditer une coupe par surface : garder l'autre côté ; pour une
        surface épaissie, son épaisseur."""
        from engine.kernel import KernelError
        obj = self._require_doc().getObject(str(feature))
        if obj is None or not getattr(obj, "FreeSolidCutsurface", ""):
            raise KernelError("coupe par surface inconnue : {}".format(
                feature))
        tool_body = next((o for o in (getattr(obj, "Group", None) or [])
                          if o.TypeId == "PartDesign::Body"), None)
        half = getattr(tool_body, "BaseFeature", None)
        if half is None:
            raise KernelError("coupe incomplète — le corps outil est absent")
        flip = bool(flip)
        if half.TypeId == "Part::Offset":
            value = abs(float(thickness if thickness is not None
                              else half.Value))
            if value < 1e-9:
                raise KernelError("l'épaisseur ne peut pas être nulle")
            half.Value = -value if flip else value
            obj.FreeSolidCutflip = int(flip)
            obj.FreeSolidCutthick = value
        elif flip != bool(obj.FreeSolidCutflip):
            half.Dir = half.Dir * -1
            obj.FreeSolidCutflip = int(flip)
        self._recompute()
        return self.get_tree()

    @staticmethod
    def _surface_cut_spec(obj):
        """Paramètres d'une coupe par surface (ligne d'arbre), ou None."""
        name = getattr(obj, "FreeSolidCutsurface", "")
        if not name:
            return None
        spec = {"surface": name, "flip": bool(obj.FreeSolidCutflip)}
        thick = float(getattr(obj, "FreeSolidCutthick", 0.0) or 0.0)
        if thick > 0:
            spec["thickness"] = thick
        return spec


def _same_face(before, after, index):
    """Le numéro sur ``after`` de la face ``index`` de ``before`` : même
    aire, même centre ; sinon, entamée (un perçage posé avant), celle qui la
    recouvre le plus ; ``index`` si elle n'y est plus."""
    try:
        face = before.Faces[index]
    except (AttributeError, IndexError):
        return index
    tolerance = 1e-6 * max(face.Area, 1.0)
    for i, other in enumerate(after.Faces):
        if (abs(other.Area - face.Area) < tolerance
                and (other.CenterOfMass - face.CenterOfMass).Length < 1e-6):
            return i
    return _overlapping(face, after, index)


def _overlapping(face, after, index):
    """Le numéro sur ``after`` de la face qui partage la surface de ``face``
    et en recouvre le plus ; ``index`` sans aucune."""
    from engine.facemove import same_surface, surface_of
    surface = surface_of(face)
    best = tolerance = 1e-6 * max(face.Area, 1.0)
    for i, other in enumerate(after.Faces):
        try:
            if not same_surface(surface, surface_of(other)):
                continue
            shared = face.common(other).Area
        except Exception:  # noqa: BLE001 - surface que le modeleur refuse
            continue
        if shared > best + tolerance:
            best, index = shared, i
    return index


def _same_vertex(before, after, index):
    """Le numéro sur ``after`` du sommet ``index`` de ``before`` : même
    point ; ``index`` s'il n'y est plus."""
    try:
        point = before.Vertexes[index].Point
    except (AttributeError, IndexError):
        return index
    for i, other in enumerate(after.Vertexes):
        if (other.Point - point).Length < 1e-6:
            return i
    return index
