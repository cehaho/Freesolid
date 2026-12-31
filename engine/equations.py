"""Paramètres et équations : cotes d'une fonction, variables, expressions.

Mixin de ``Kernel``. Pas d'import FreeCAD au niveau du module :
les méthodes importent le noyau à l'appel, pour éviter un cycle.
"""

from engine.extrudeaxis import keep_inside_problem
from engine.holestandard import (
    KEYS as HOLE_STANDARD_KEYS, head_of, is_driven, standard_of, tapped_blind,
)


class EquationsMixin:
    # -- paramètres et équations ------------------------------------------

    #: Properties offered for editing, in display order. A whitelist rather
    #: than full introspection: Pad alone carries a dozen numeric properties
    #: and prompting through Offset/TaperAngle/Length2 buries the one that
    #: matters.
    _EDITABLE_PROPS = ("Length", "LengthFwd", "Radius", "Size", "Angle",
                       "Thickness", "Thickness2", "CapThickness", "Value",
                       "Occurrences",
                       "Diameter", "Depth", "HoleCutDiameter",
                       "HoleCutDepth", "Pitch", "Height", "Twist")

    # Genres dont une propriété porte le nom d'une cote sans en être une :
    # la taille d'affichage d'un plan ou d'un axe de référence (l'interface
    # dessine le sien à la taille de la pièce), la hauteur d'une
    # projection, que le mode « Edges » n'emploie pas.
    _NO_DIMENSIONS = ("PartDesign::Plane", "PartDesign::Line",
                      "Part::ProjectOnSurface")

    _VARSET_NAME = "Variables"


    def set_param(self, feature, prop, value):
        """Set one dimension on one feature, and recompute.

        This is the whole parametric promise in one operation: the UI edits
        the ``length`` of a pad and the part rebuilds. ``prop`` is a neutral
        key (``PARAM_KEYS``), as in ``set_params``. Même atomicité que
        ``set_params`` : un refus ne modifie pas la pièce.
        """
        return self.set_params(feature, {str(prop): value})

    def _set_params(self, feature, values):
        """Set several properties at once, one recompute — the edit panel
        applies (and previews) its whole form atomically.

        Keys are the neutral keys of ``get_params`` (``PARAM_KEYS`` in
        ``engine/vocab.py``) ; a FreeCAD property name the table knows is
        still accepted during the transition, any other key is refused.
        A value may be a number, or a string: a numeric string is a
        number, anything else is an **expression** (``2*Largeur + 5``) —
        an equation, via the expression engine. L'op est ``set_params``
        (driven.py) : elle remplace d'abord par un nombre l'équation d'un
        réglage qui n'est pas une propriété FreeCAD.
        """
        from engine.kernel import (
            KernelError,
            NeedsConfirm,
            _explain,
            parse_neutral_plane,
            parse_user_number,
            shell_too_thick_message,
        )
        doc = self._require_doc()
        obj = doc.getObject(feature)
        if obj is None:
            raise KernelError("fonction inconnue : {}".format(feature))
        if not isinstance(values, dict):
            raise KernelError("values doit être un objet JSON")
        if "FreeSolidBodyOp" in obj.PropertiesList:
            # Déplacer, fractionner, mettre à l'échelle des corps, pièce
            # insérée : les réglages de la création.
            return self._set_body_op_params(obj, dict(values))
        if self._is_reference(obj):
            # Plan, axe, point, repère : ce qui les porte, re-choisi au
            # rang ; le décalage et l'angle d'un plan.
            return self._set_reference_params(obj, dict(values))
        if "FreeSolidTextString" in obj.PropertiesList:
            # Un texte : ses mots de création, et sa face d'appui.
            return self._set_text_params(obj, dict(values))
        if (obj.TypeId == "Sketcher::SketchObject" and values
                and set(values) <= {"plane", "datum", "face"}):
            # Une esquisse : son plan, re-choisi à son rang.
            return self._set_sketch_plane_params(obj, dict(values))
        if getattr(obj, "FreeSolidSpatspec", ""):
            # Une répétition pilotée par esquisse (ses fonctions) ou par
            # table (aussi ses décalages).
            return self._set_sketch_pattern_params(obj, dict(values))
        if getattr(obj, "FreeSolidMirspec", ""):
            # Une symétrie de corps fusionnée : son plan.
            return self._set_merged_mirror_params(obj, dict(values))
        if getattr(obj, "FreeSolidMovespec", ""):
            # Déplacer la face : ses faces, son mouvement ; un congé plein :
            # ses trois faces.
            return self._set_move_face_params(obj, dict(values))
        if self._is_wrap(obj):
            # Un enroulement : sa face, son dessin, ses cotes.
            return self._set_wrap_params(obj, dict(values))
        if getattr(obj, "FreeSolidRibspec", ""):
            # Une nervure : épaisseur, direction, côté.
            return self._set_rib_params(obj, dict(values))
        if getattr(obj, "FreeSolidVchamferspec", ""):
            # Un chanfrein de sommet : ses distances, et son coin.
            return self._set_vertex_chamfer_params(obj, dict(values))
        if self._is_multi_fillet(obj):
            # Un congé à plusieurs rayons : ses rayons, ses éléments.
            return self._set_multi_fillet_params(obj, dict(values))
        if obj.TypeId == "PartDesign::Fillet" and "radii" in values:
            # Un congé ordinaire : des rayons par élément le remplacent.
            values = dict(values)
            done = self._split_fillet_radii(obj, values)
            if done is not None:
                return done
            values.pop("radii")
        if self._is_multi_shell(obj):
            # Une coque à plusieurs épaisseurs : ses faces, ses épaisseurs.
            return self._set_multi_shell_params(obj, dict(values))
        if obj.TypeId == "PartDesign::Thickness" and {
                "thicknesses", "closed"} & set(values):
            # Une coque ordinaire : des épaisseurs par face la remplacent,
            # ou ses ouvertures qui se ferment.
            values = dict(values)
            done = self._split_shell(obj, values)
            if done is not None:
                return done
            values.pop("thicknesses", None)
            values.pop("closed", None)
        if self._combine_spec(obj) is not None:
            # Un « Combiner » : son opération, ses corps outils.
            return self._set_combine_params(obj, dict(values))
        if (getattr(obj, "FreeSolidDeletefaces", "")
                or getattr(obj, "FreeSolidReplacedby", "")):
            # Supprimer ou remplacer une face du solide : ses faces, sa
            # surface, re-choisies au rang.
            return self._set_frozen_face_params(obj, dict(values))
        if getattr(obj, "FreeSolidCutsurface", ""):
            # Une coupe par surface : sa surface outil, son côté, sa bande.
            return self._set_surface_cut_params(obj, dict(values))
        if (obj.TypeId in ("PartDesign::Pad", "PartDesign::Pocket",
                           "PartDesign::Revolution", "PartDesign::Groove")
                and "thin" in values):
            # Le genre de paroi mince : l'activer, la retirer, changer son
            # type ou ses extrémités. Les autres réglages d'abord (les
            # extrémités fermées veulent des profondeurs borgnes).
            values = dict(values)
            thin = values.pop("thin")
            # Garder l'intérieur attend que la paroi mince soit partie.
            inside = ({"keep_inside": values.pop("keep_inside")}
                      if not thin and values.get("keep_inside") else None)
            if values:
                self._set_params(obj.Name, values)
            tree = self._set_thin_wall(obj, thin)
            return self._set_params(obj.Name, inside) if inside else tree
        if (obj.TypeId in self._SWEPT_TYPES and set(values) & {
                "profiles", "ruled", "closed", "start", "end",
                "guides",
                *self._SWEEP_PICKS}):
            # Un lissage ou un balayage : ses profils, sa trajectoire ; les
            # corps concernés et « Fusionner » suivent.
            return self._set_swept_params(obj, dict(values))
        if ("FreeSolidRepeatJson" in obj.PropertiesList and values
                and set(values) <= {"features", "mode"}):
            # Une répétition variable : ses fonctions répétées et son mode
            # (son graphe se réédite dans l'éditeur de graphe).
            return self.edit_repeat_feature(obj.Name,
                                            features=values.get("features"),
                                            mode=values.get("mode"))
        if ("FreeSolidGraphJson" in obj.PropertiesList
                and set(values) == {"mode"}):
            # Une fonction graphe : ajout ou enlèvement, son graphe gardé.
            stored = self.get_graph_feature(obj.Name)
            return self.edit_graph_feature(obj.Name, stored["graph"],
                                           mode=values["mode"])
        if obj.TypeId == "Part::Helix":
            # Une hélice 3D : la garde de la création (FreeCAD ramène un
            # rayon négatif à 0 sans le dire), puis son axe d'origine et son
            # sens, avec ses cotes.
            self._check_helix_curve_values(values)
            if set(values) & {"axis", "left"}:
                return self._set_helix_curve_params(obj, dict(values))
        if (obj.TypeId == "Part::Offset2D" and "boundary" in values
                and self._radiate_binder(obj) is not None):
            # Le contour d'une surface radiée (sa distance seule, peut-être
            # pilotée par une équation, garde la voie des cotes).
            return self._set_surface_params(obj, dict(values), "radiate")
        if self._surface_pick_kind(obj) is not None:
            # Surface plane, prolongement, congé de surface : ce qu'ils
            # prennent (esquisse, surface, bord, arêtes) et leurs cotes.
            return self._set_surface_params(obj, dict(values))
        # Les corps qu'un volume fond, ou qu'un enlèvement — ou une
        # répétition — creuse : pas une cote, ses objets cachés.
        # « Fusionner » d'un volume : après les cotes, qui décident s'il
        # peut ouvrir un corps et ce qu'il touche (``_set_merge``).
        values = dict(values)
        chosen = "bodies" in values
        bodies = values.pop("bodies", None)
        merge = values.pop("merge", None)
        # Arêtes ou faces d'un habillage (congé, chanfrein, coque,
        # dépouille), re-choisies sur la pièce à son rang : des éléments de
        # sa base, pas une cote. Le plan neutre d'une dépouille suit.
        # La face d'arrivée d'une extrusion (« jusqu'à la face ») : une face
        # de la pièce à son rang, posée avec les conditions de fin.
        arrival = (values.pop("face", None)
                   if obj.TypeId in self._EXTRUDE_KINDS else None)
        # Le sommet ou le corps où elle s'arrête, et d'où elle part.
        ends = ({key: values.pop(key) for key in self._EXTRUDE_END_KEYS
                 if key in values}
                if obj.TypeId in self._EXTRUDE_KINDS else {})
        # Sa direction, et si un enlèvement garde l'intérieur du profil.
        pull = ({key: values.pop(key) for key in ("axis", "keep_inside")
                 if key in values}
                if obj.TypeId in self._EXTRUDE_KINDS else {})
        # Deux directions d'une révolution : l'angle de la seconde, ou
        # 0 / None pour revenir à une direction. Posé avant les cotes.
        two_way = ("angle2" in values and obj.TypeId in (
            "PartDesign::Revolution", "PartDesign::Groove"))
        angle2 = values.pop("angle2", None) if two_way else None
        # Son arrêt : un angle ou une face de la pièce à son rang.
        stop = ({key: values.pop(key) for key in ("cond", "face")
                 if key in values}
                if obj.TypeId in ("PartDesign::Revolution",
                                  "PartDesign::Groove") else {})
        picks = {key: values.pop(key) for key in ("edges", "face", "faces")
                 if key in values}
        targets = self._picked_subs(obj, picks) if picks else None
        draft = obj.TypeId == "PartDesign::Draft"
        neutral = values.pop("neutral", None) if draft else None
        # Plan neutre pris sur une face de la pièce à son rang, et sens
        # d'une dépouille.
        neutral_face = (values.pop("neutral_face", None)
                        if draft else None)
        draft_reversed = (values.pop("reversed", None)
                          if draft else None)
        # Positions d'un perçage (face et centres), re-choisies au rang :
        # son esquisse se réécrit, avant les cotes.
        positions = (values.pop("positions", None)
                     if obj.TypeId == "PartDesign::Hole" else None)
        # Sa norme : taille, taraudage, ajustement, tête normalisée. Dès
        # qu'une taille le pilote, le type de tête passe aussi par elle.
        norm = {}
        if obj.TypeId == "PartDesign::Hole":
            norm = {key: values.pop(key) for key in HOLE_STANDARD_KEYS
                    if key in values}
            if "cut" in values and (norm or (is_driven(obj)
                                             and standard_of(obj))):
                norm["cut"] = values.pop("cut")
        # Ce qu'une répétition re-choisit : ses fonctions, sa direction,
        # son sens, son plan, sa deuxième direction.
        pattern = ({key: values.pop(key) for key in self._PATTERN_PICKS
                    if key in values}
                   if self._is_feature_pattern(obj) else {})
        # Ce qu'une répétition de corps re-choisit : ses corps (clé
        # ``sources``), sa direction, son plan, sa deuxième direction.
        hosted = ({key: values.pop(key) for key in self._BODY_PATTERN_PICKS
                   if key in values}
                  if "FreeSolidBodyPattern" in obj.PropertiesList else {})
        # La surface d'un décalage ou d'un épaississement.
        source = (values.pop("source", None)
                  if obj.TypeId == "Part::Offset"
                  and self._is_surface_obj(obj) else None)
        if neutral is not None:
            neutral = parse_neutral_plane(neutral)
        values, asked = self._props_from_keys(obj, values)
        if obj.TypeId == "PartDesign::LinearPattern":
            # En mode « pas » (celui d'avant, ou celui qu'on choisit), la
            # distance est le pas : FreeCAD y recalcule ``Length``.
            spacing = (pattern["mode"] == "spacing" if "mode" in pattern
                       else self._counts_in_pitch(obj))
            if spacing and "Length" in values:
                values["Offset"] = values.pop("Length")
                asked["Offset"] = asked.pop("Length")
        if merge is not None and not self._merge_editable(obj):
            raise KernelError("« Fusionner » ne se change que sur un "
                              "volume ajouté : extrusion, révolution, "
                              "lissage ou balayage")
        if chosen and self._cuts_bodies(obj):
            self._set_cut_bodies(obj, bodies)
        elif chosen and merge is None:
            self._set_fused_bodies(obj, bodies)
        # Atomicité : une expression était stockée AVANT que le recompute
        # ne la valide — un identifiant inconnu (« _ ») laissait la pièce
        # Invalid pour toujours (barre bloquée, cascade « Tool shape is
        # null »). On mémorise l'état pour tout restaurer sur refus.
        exprs_before = dict(obj.ExpressionEngine or [])
        previous = []  # (prop, ancienne expression ou None, ancienne valeur)
        if targets is not None:
            previous.append(("Base", None, obj.Base))
            (self._picks or {}).pop(obj.Name, None)
            if getattr(obj, "FreeSolidLostPicks", None) is not None:
                # Re-choisis : ce qui avait disparu est oublié.
                previous += [(prop, None, getattr(obj, prop)) for prop in (
                    "FreeSolidLostPicks", "FreeSolidLostAll", "Suppressed")]
                self._set_lost(obj, [])
            try:
                obj.Base = (self._pick_base(obj), targets)
            except Exception as exc:  # noqa: BLE001
                self._restore_props(obj, previous)
                raise KernelError(_explain(exc))
        if positions is not None:
            self._set_hole_positions(obj, positions)
        named = bool(norm) and self._hole_label_is_auto(obj)
        if norm:
            try:
                self._set_hole_standard(obj, norm, previous)
            except KernelError:
                self._restore_props(obj, previous)
                raise
            if is_driven(obj) and "Diameter" in values:
                self._restore_props(obj, previous)
                raise KernelError("perçage : la taille donne le diamètre")
        if pattern:
            try:
                self._set_pattern_picks(obj, pattern, values, previous)
            except KernelError:
                self._restore_props(obj, previous)
                raise
            except Exception as exc:  # noqa: BLE001
                self._restore_props(obj, previous)
                raise KernelError(_explain(exc))
        if source is not None:
            try:
                self._set_offset_source(obj, source, previous)
            except KernelError:
                self._restore_props(obj, previous)
                raise
        if hosted:
            try:
                self._set_body_pattern_picks(obj, hosted, values, previous)
            except KernelError:
                self._restore_props(obj, previous)
                raise
            except Exception as exc:  # noqa: BLE001
                self._restore_props(obj, previous)
                raise KernelError(_explain(exc))
        draft_neutral = draft and (targets is not None or neutral is not None
                                   or neutral_face is not None)
        if draft_neutral:
            # Une face choisie comme plan neutre reste la sienne ; sinon le
            # plan neutre se repose sur la face (peut-être nouvelle) : une
            # face parallèle de la base, autre que celle qu'on dépouille.
            kept = (self._draft_neutral_face_id(obj)
                    if neutral is None else None)
            # La marque existe avant d'être retenue : un refus la remet.
            self._mark_draft_neutral_face(obj, kept is not None, force=True)
            previous.append(("NeutralPlane", None, obj.NeutralPlane))
            previous.append(("FreeSolidNeutralFace", None,
                             obj.FreeSolidNeutralFace))
            chosen = neutral_face if neutral_face is not None else kept
            try:
                if chosen is not None:
                    obj.NeutralPlane = self._draft_neutral_face_ref(
                        self._pick_base(obj), chosen, list(obj.Base[1]))
                    self._mark_draft_neutral_face(obj, True)
                else:
                    plane = neutral or self._draft_neutral_token(obj)
                    face = (self._base_face_ids(obj) or [None])[0]
                    obj.NeutralPlane = self._draft_neutral_ref(
                        self._pick_base(obj), plane, face)
                    self._mark_draft_neutral_face(obj, False)
            except KernelError:
                self._restore_props(obj, previous)
                raise
            except Exception as exc:  # noqa: BLE001
                self._restore_props(obj, previous)
                raise KernelError(_explain(exc))
        if draft and draft_reversed is not None:
            previous.append(("Reversed", None, obj.Reversed))
            obj.Reversed = bool(draft_reversed)
        editable = (() if obj.TypeId in self._NO_DIMENSIONS
                    else self._EDITABLE_PROPS)
        thin = self._thin_spec(obj) is not None
        revolved = obj.TypeId in (
            "PartDesign::Revolution", "PartDesign::Groove")
        if obj.TypeId == "PartDesign::Chamfer":
            editable = editable + ("Size2", "ChamferType", "FlipDirection")
        if revolved:
            editable = editable + ("Reversed", "Midplane", "axis",
                                   "FreeSolidThinReversed")
            from engine.revolvesides import stops_at_face
            try:
                if stop:
                    self._set_revolution_end(obj, stop.get("cond"),
                                             stop.get("face"), previous)
                if stops_at_face(obj):
                    if angle2 or values.get("Midplane"):
                        raise KernelError(self._ONE_WAY_TO_FACE)
                    two_way = False
                    values.pop("Midplane", None)
            except KernelError:
                self._restore_props(obj, previous)
                raise
        if two_way:
            try:
                self._set_revolution_two_way(obj, angle2, values, previous)
            except KernelError:
                self._restore_props(obj, previous)
                raise
        shelled = obj.TypeId == "PartDesign::Thickness"
        if shelled:
            editable = editable + ("Reversed",)
        if obj.TypeId == "PartDesign::Hole":
            editable = editable + ("HoleCutType", "DepthType",
                                   "HoleCutCountersinkAngle",
                                   "ThreadDepth")
            # Le type d'abord : FreeCAD y remet les cotes de tête à ses
            # valeurs, celles demandées passent après ; la profondeur du
            # trou avant celle du filetage, qu'elle borne.
            first = ("HoleCutType", "DepthType", "Depth")
            values = {**{p: values[p] for p in first if p in values},
                      **{p: v for p, v in values.items() if p not in first}}
        if obj.TypeId in self._EXTRUDE_KINDS:
            # Conditions de fin : posées ensemble, avant les cotes.
            editable = editable + ("Length2", "FreeSolidThinReversed")
            if "axis" in pull:
                self._set_pull(obj, getattr(obj, "BaseFeature", None),
                               pull["axis"], owner=obj)
            if "keep_inside" in pull:
                if obj.TypeId != "PartDesign::Pocket":
                    raise KernelError("propriété non éditable : keep_inside")
                self._set_keep_inside(obj, pull["keep_inside"])
            options = {prop: values[prop] for prop in values
                       if prop in self._EXTRUDE_OPTIONS}
            if options or arrival is not None or ends:
                values = {prop: value for prop, value in values.items()
                          if prop not in options}
                try:
                    self._set_extrude_options(obj, options, previous,
                                              exprs_before, face=arrival,
                                              ends=ends)
                except KernelError:
                    self._restore_props(obj, previous)
                    self._drop_unused_arrivals(obj)
                    raise
            if self._inside_profile(obj) is not None:
                ending = self._extrude_state(obj) or {}
                problem = keep_inside_problem(
                    ending.get("cond"), ending.get("cond2"),
                    self._thin_spec(obj) is not None)
                if problem:
                    self._restore_props(obj, previous)
                    self._drop_unused_arrivals(obj)
                    raise KernelError(problem)
        if "FreeSolidBodyPattern" in obj.PropertiesList:
            # Réseau de corps : ses cotes sont des propriétés de l'hôte.
            editable = editable + ("Length2", "Occurrences2")
        if obj.TypeId == "PartDesign::LinearPattern":
            editable = editable + ("Occurrences2", "Offset")
            pitch2 = float(getattr(obj, "FreeSolidPitch2", 0) or 0)
            if pitch2 and "Occurrences2" in values:
                try:
                    rows = int(float(values["Occurrences2"]))
                except (TypeError, ValueError):
                    rows = 0
                if rows > 1:
                    # Même pas, nouveau nombre : la longueur totale suit.
                    values = {**values, "Length2": pitch2 * (rows - 1)}
                    editable = editable + ("Length2",)
        for prop, value in values.items():
            prop = str(prop)
            if prop not in editable:
                raise KernelError("propriété non éditable : {}".format(
                    asked.get(prop, prop)))
            if prop == "axis":
                # L'esquisse, à travers le liant d'un autre corps ; l'axe
                # se range dans le corps de la fonction.
                profile = self._profile_sketch(obj)
                if profile is None:
                    self._restore_props(obj, previous)
                    raise KernelError("l'axe de révolution doit être une ligne")
                token = str(value).strip() if value is not None else ""
                try:
                    reference = self._revolution_reference(
                        profile, token, obj.getParentGeoFeatureGroup(), obj)
                except KernelError:
                    self._restore_props(obj, previous)
                    raise
                previous.append(("ReferenceAxis", exprs_before.get("ReferenceAxis"),
                                 getattr(obj, "ReferenceAxis", None)))
                try:
                    obj.ReferenceAxis = reference
                except Exception as exc:  # noqa: BLE001
                    self._restore_props(obj, previous)
                    raise KernelError(_explain(exc))
                continue
            if prop == "Reversed" and shelled:
                # Clé « outward » : vers l'extérieur, l'inverse de FreeCAD.
                if isinstance(value, bool):
                    flag = value
                elif type(value) is int and value in (0, 1):
                    flag = bool(value)
                else:
                    self._restore_props(obj, previous)
                    raise KernelError("sens de la coque : booléen attendu")
                previous.append((prop, None, getattr(obj, prop, None)))
                try:
                    obj.Reversed = not flag
                except Exception as exc:  # noqa: BLE001
                    self._restore_props(obj, previous)
                    raise KernelError(_explain(exc))
                continue
            if prop in ("HoleCutType", "DepthType"):
                table = (self._HOLE_CUTS if prop == "HoleCutType"
                         else self._HOLE_DEPTHS)
                token = str(value).strip() if value is not None else ""
                if token not in table:
                    self._restore_props(obj, previous)
                    raise KernelError(
                        "perçage : « {} » inconnu — attendu : {}".format(
                            token, ", ".join(table)))
                if prop == "HoleCutType":
                    # FreeCAD recalcule les cotes de tête au changement de
                    # type : gardées ici, un refus les rend telles quelles,
                    # après le type (``_restore_props`` remonte la liste).
                    for head in ("HoleCutDiameter", "HoleCutDepth",
                                 "HoleCutCountersinkAngle"):
                        previous.append((head, exprs_before.get(head),
                                         getattr(obj, head, None)))
                previous.append((prop, None, getattr(obj, prop, None)))
                try:
                    setattr(obj, prop, table[token])
                except Exception as exc:  # noqa: BLE001
                    self._restore_props(obj, previous)
                    raise KernelError(_explain(exc))
                continue
            if prop in ("Reversed", "Midplane") and revolved:
                if isinstance(value, bool):
                    flag = value
                elif type(value) is int and value in (0, 1):
                    flag = bool(value)
                else:
                    self._restore_props(obj, previous)
                    raise KernelError("sens de révolution : booléen attendu")
                try:
                    if prop == "Midplane":
                        from engine.revolvesides import (
                            set_midplane, side_props,
                        )
                        previous.extend(
                            (side, exprs_before.get(side),
                             getattr(obj, side, None))
                            for side in side_props(obj))
                        set_midplane(obj, flag)
                    else:
                        previous.append((prop, exprs_before.get(prop),
                                         getattr(obj, prop, None)))
                        setattr(obj, prop, flag)
                except Exception as exc:  # noqa: BLE001
                    self._restore_props(obj, previous)
                    raise KernelError(_explain(exc))
                continue
            if not hasattr(obj, prop):
                raise KernelError("{} n'a pas de propriété {}".format(
                    obj.Label, asked.get(prop, prop)))
            if prop == "ChamferType":
                token = str(value).strip() if value is not None else ""
                if token not in self._CHAMFER_TYPES:
                    self._restore_props(obj, previous)
                    raise KernelError(
                        "type de chanfrein inconnu « {} » — attendu : {}"
                        .format(token, ", ".join(self._CHAMFER_TYPES)))
                previous.append((prop, exprs_before.get(prop),
                                 getattr(obj, prop, None)))
                try:
                    setattr(obj, prop, self._CHAMFER_TYPES[token])
                except Exception as exc:  # noqa: BLE001
                    self._restore_props(obj, previous)
                    raise KernelError(_explain(exc))
                continue
            if prop == "FreeSolidThinReversed":
                # Le côté de la paroi : _sync_thin recopie les décalages.
                if isinstance(value, bool):
                    flag = value
                elif type(value) is int and value in (0, 1):
                    flag = bool(value)
                else:
                    self._restore_props(obj, previous)
                    raise KernelError(
                        "côté de la paroi mince : booléen attendu")
                previous.append((prop, None, getattr(obj, prop, None)))
                try:
                    setattr(obj, prop, flag)
                except Exception as exc:  # noqa: BLE001
                    self._restore_props(obj, previous)
                    raise KernelError(_explain(exc))
                continue
            if prop == "FlipDirection":
                if isinstance(value, bool):
                    flag = value
                elif type(value) is int and value in (0, 1):
                    flag = bool(value)
                else:
                    self._restore_props(obj, previous)
                    raise KernelError(
                        "inverser le chanfrein : booléen attendu")
                previous.append((prop, exprs_before.get(prop),
                                 getattr(obj, prop, None)))
                try:
                    setattr(obj, prop, flag)
                except Exception as exc:  # noqa: BLE001
                    self._restore_props(obj, previous)
                    raise KernelError(_explain(exc))
                continue
            if (prop in ("Thickness", "Thickness2", "CapThickness") and thin
                    and isinstance(value, str)
                    and parse_user_number(value) is None):
                self._restore_props(obj, previous)
                raise KernelError(
                    "épaisseur de paroi : valeur numérique attendue")
            previous.append((prop, exprs_before.get(prop),
                             getattr(obj, prop, None)))
            if prop == "ThreadDepth":
                previous.append(("ThreadDepthType", None,
                                 obj.ThreadDepthType))
                obj.ThreadDepthType = "Dimension"
            if isinstance(value, str):
                number = parse_user_number(value)
                if number is not None:
                    value = number  # « 6,5 » est un nombre, pas une équation
                else:
                    text = self._user_expression(value.strip())
                    try:
                        obj.setExpression(prop, text)
                    except Exception as exc:  # noqa: BLE001
                        self._restore_props(obj, previous)
                        raise KernelError(_explain(exc))
                    continue
            # Valeur numérique : une expression existante reprendrait la
            # main au recompute — on la retire d'abord.
            try:
                obj.setExpression(prop, None)
            except Exception:
                pass
            current = getattr(obj, prop, None)
            if isinstance(current, int) and not isinstance(current, bool):
                value = int(value)
            try:
                setattr(obj, prop, value)
            except Exception as exc:  # noqa: BLE001
                self._restore_props(obj, previous)
                raise KernelError(_explain(exc))
        try:
            if "ThreadDepth" in values:
                asked_depth = values["ThreadDepth"]
                if isinstance(asked_depth, str):
                    asked_depth = parse_user_number(asked_depth)
                self._check_thread_depth(obj, asked_depth)
            if (obj.TypeId == "PartDesign::Hole" and "DepthType" in values
                    and str(obj.DepthType) == "ThroughAll"
                    and getattr(obj, "Threaded", False)):
                # Devenu traversant : fileté sur toute sa longueur.
                previous.append(("ThreadDepthType", None,
                                 obj.ThreadDepthType))
                self._set_thread_depth(obj)
            if named:
                previous.append(("Label", None, obj.Label))
                self._name_hole(obj)
            self._sync_thin(obj)
            if targets is not None and obj.TypeId == "PartDesign::Fillet":
                self._recompute_fillet(obj)
            else:
                self._recompute()
            if merge is not None:
                self._set_merge(obj, merge, bodies if chosen else None)
                self._recompute()
            if obj.TypeId in ("PartDesign::Fillet", "PartDesign::Chamfer"):
                # Rayon ou distance rééditée : même garde qu'à la création.
                invalid = self._invalid_dressup_message(obj)
                if invalid is not None:
                    raise KernelError(invalid)
            if (shelled and not self._lost_all(obj)
                    and not self._settle_shell(obj)):
                raise KernelError(shell_too_thick_message())
            if ((draft_neutral or (draft and draft_reversed is not None))
                    and not self._lost_all(obj)
                    and self._draft_without_effect(obj)):
                raise KernelError(self._DRAFT_NO_EFFECT)
            if self._is_feature_pattern(obj):
                self._check_pattern_dressing(obj)
            self._check_coils_after(obj)
            if obj.TypeId in self._EXTRUDE_KINDS:
                self._check_body_arrival(obj)
                self._check_inside_left(obj)
        except KernelError as exc:
            self._restore_props(obj, previous)
            if stop or obj.TypeId in self._EXTRUDE_KINDS:
                self._drop_unused_arrivals(obj)
            try:
                self._sync_thin(obj)
                self._recompute()
            except KernelError:
                pass  # l'état d'origine était déjà sain : ne pas masquer exc
            if isinstance(exc, NeedsConfirm):
                raise exc  # sa question part avec lui
            raise KernelError(
                "{} — la pièce n'a pas été modifiée".format(exc))
        self._drop_unused_axis_tools()
        if ((stop or obj.TypeId in self._EXTRUDE_KINDS)
                and self._drop_unused_arrivals(obj)):
            self._recompute()
        return self.get_tree()

    def _settle_shell(self, obj):
        """La coque a-t-elle donné un solide évidé et valide ? Sinon, on
        réessaie une fois avec l'intersection des faces décalées
        d'OpenCascade : sur une pièce chanfreinée, le mode par défaut rend
        un solide invalide là où celui-ci réussit."""
        def good():
            shape = getattr(obj, "Shape", None)
            broken = shape is not None and (shape.isNull()
                                            or not shape.isValid())
            return not broken and not self._shell_left_full(obj)
        if good():
            return True
        if not hasattr(obj, "Intersection") or obj.Intersection:
            return False
        obj.Intersection = True
        try:
            self._recompute()
        except Exception:  # noqa: BLE001
            pass
        if good():
            return True
        obj.Intersection = False
        try:
            self._recompute()
        except Exception:  # noqa: BLE001
            pass
        return False

    @staticmethod
    def _shell_left_full(obj):
        """Coque vers l'intérieur qui n'évide rien : trop épaisse, FreeCAD
        l'accepte parfois sans rien retirer (garde de ``add_thickness``)."""
        base = getattr(obj, "BaseFeature", None)
        shape = getattr(base, "Shape", None)
        if (not getattr(obj, "Reversed", False) or shape is None
                or shape.isNull()):
            return False
        return float(obj.Shape.Volume) >= float(shape.Volume) - 1e-3

    @staticmethod
    def _props_from_keys(obj, values):
        """``{clé: valeur}`` -> ``({propriété FreeCAD: valeur},
        {propriété: clé demandée})``. Une clé neutre se traduit selon le
        genre de l'objet ; un nom de propriété que la table connaît passe
        tel quel (transition) ; toute autre clé est refusée, comme deux
        clés qui visent la même propriété (« length » et « Length »)."""
        from engine.kernel import KernelError
        from engine.vocab import param_prop_for, type_key_for
        type_key = type_key_for(getattr(obj, "TypeId", ""))
        props, asked = {}, {}
        for key, value in values.items():
            prop = param_prop_for(type_key, str(key))
            if prop is None:
                raise KernelError("propriété non éditable : {}".format(key))
            if prop in props:
                raise KernelError(
                    "clés en double pour la même cote : {}, {}".format(
                        asked[prop], key))
            props[prop] = value
            asked[prop] = str(key)
        return props, asked

    def _set_revolution_two_way(self, obj, angle2, values, previous):
        """Ouvre (``angle2`` > 0) ou ferme (0, None) la seconde direction
        d'une révolution ; ``values`` : les cotes rééditées en même temps
        (angle, plan milieu), vérifiées avec elle."""
        from engine.kernel import KernelError, _explain, parse_user_number
        from engine.revolvesides import (
            is_midplane, set_second_angle, side_props,
        )
        if isinstance(angle2, str):
            angle2 = parse_user_number(angle2)
        if angle2 is not None and (isinstance(angle2, bool) or not isinstance(
                angle2, (int, float))):
            raise KernelError("angle de révolution invalide")
        second = float(angle2) if angle2 else None
        angle = values.get("Angle", self._prop_float(obj, "Angle"))
        if isinstance(angle, str):
            angle = parse_user_number(angle)
        midplane = bool(values.get("Midplane", is_midplane(obj)))
        if second is not None:
            self._revolution_angles(angle, second, midplane)
        for prop in side_props(obj):
            previous.append((prop, None, getattr(obj, prop, None)))
        try:
            set_second_angle(obj, second)
        except Exception as exc:  # noqa: BLE001
            raise KernelError(_explain(exc))

    @staticmethod
    def _restore_props(obj, previous):
        """Défait ``set_params`` : remet liaisons et valeurs mémorisées."""
        for prop, old_expr, old_value in reversed(previous):
            try:
                obj.setExpression(prop, old_expr)  # None efface la liaison
            except Exception:
                pass
            if old_expr is None and old_value is not None:
                try:
                    setattr(obj, prop, old_value)
                except Exception:
                    pass

    def _editable_props(self, obj):
        """Cotes proposées à l'édition. Le chanfrein ne montre que celles
        du type en cours : une distance, deux distances, ou distance et angle."""
        if getattr(obj, "TypeId", "") in self._NO_DIMENSIONS:
            return ()
        if "FreeSolidBodyPattern" in getattr(obj, "PropertiesList", ()):
            # Réseau de corps : les cotes que l'hôte porte (get_params
            # saute celles qu'il n'a pas).
            return self._EDITABLE_PROPS + ("Length2", "Occurrences2")
        if getattr(obj, "TypeId", "") == "PartDesign::Hole":
            # Perçage : les cotes que son type et sa condition de fin
            # prennent ; le diamètre et la tête d'une norme ne se saisissent
            # pas.
            cut, custom = head_of(obj) or ("", False)
            blind = str(getattr(obj, "DepthType", "")) == "Dimension"
            return ((() if is_driven(obj) else ("Diameter",))
                    + (("Depth",) if blind else ())
                    + (("ThreadDepth",) if tapped_blind(obj) else ())
                    + (("HoleCutDiameter",) if custom else ())
                    + (("HoleCutDepth",) if custom and cut == "lamage"
                       else ())
                    + (("HoleCutCountersinkAngle",)
                       if custom and cut == "fraisage" else ()))
        if getattr(obj, "TypeId", "") in ("PartDesign::Revolution",
                                          "PartDesign::Groove"):
            # Révolution : l'angle de la seconde direction quand elle existe
            # (sa cote se change comme la première ; ``set_params`` la
            # reçoit sous ``angle2``).
            from engine.revolvesides import has_second_angle, stops_at_face
            if stops_at_face(obj):
                # Arrêtée par une face : son angle ne se saisit pas.
                return tuple(p for p in self._EDITABLE_PROPS if p != "Angle")
            two = has_second_angle(obj)
            return self._EDITABLE_PROPS + (("Angle2",) if two else ())
        if getattr(obj, "TypeId", "") in ("PartDesign::AdditivePipe",
                                          "PartDesign::SubtractivePipe"):
            return self._sweep_sizes(obj)
        if getattr(obj, "TypeId", "") in self._EXTRUDE_KINDS:
            # Extrusion : la profondeur du côté 2 quand il existe.
            two = str(getattr(obj, "SideType", "")) == "Two sides"
            return self._EDITABLE_PROPS + (("Length2",) if two else ())
        if getattr(obj, "TypeId", "") == "PartDesign::LinearPattern":
            # La deuxième direction n'apparaît que si elle sert ; en mode
            # « pas », la distance est le pas.
            two = int(getattr(obj, "Occurrences2", 1) or 1) > 1
            props = self._EDITABLE_PROPS + (("Occurrences2",) if two else ())
            if self._counts_in_pitch(obj):
                props = tuple("Offset" if p == "Length" else p for p in props)
            return props
        if getattr(obj, "TypeId", "") != "PartDesign::Chamfer":
            return self._EDITABLE_PROPS
        kind = self._chamfer_kind(obj)
        if kind == "deux":
            return ("Size", "Size2")
        if kind == "angle":
            return ("Size", "Angle")
        return ("Size",)

    def _has_params(self, obj):
        """Vrai quand ``get_params`` propose au moins une cote : l'arbre le
        dit (``has_params``), le menu « Modifier » le suit."""
        return (any(hasattr(obj, prop) for prop in self._editable_props(obj))
                or bool(self._setting_params(obj)))

    def get_params(self, feature):
        """Editable numeric properties of a feature, with current values.

        ``key`` is the neutral key the UI reads and sends back to
        ``set_params``; ``prop`` (the FreeCAD property) stays during the
        transition, for the engine and the plugins.
        """
        from engine.kernel import KernelError
        from engine.vocab import param_key_for, type_key_for
        doc = self._require_doc()
        obj = doc.getObject(feature)
        if obj is None:
            raise KernelError("fonction inconnue : {}".format(feature))
        exprs = self._expression_map(obj)
        type_key = type_key_for(obj.TypeId)
        params = []
        for prop in self._editable_props(obj):
            if not hasattr(obj, prop):
                continue
            value = getattr(obj, prop)
            key = ("length" if prop == "Offset" and self._counts_in_pitch(obj)
                   else param_key_for(type_key, prop) or prop)
            entry = {"key": key, "prop": prop,
                     "value": float(getattr(value, "Value", value))}
            if prop in exprs:
                entry["expr"] = exprs[prop]
            params.append(entry)
        # Les réglages rangés ailleurs que dans une propriété (driven.py).
        known = {entry["key"]: entry for entry in params}
        for entry in self._setting_params(obj):
            if entry["key"] in known:
                if "expr" in entry:
                    known[entry["key"]]["expr"] = entry["expr"]
            else:
                params.append(entry)
        return {"feature": feature, "label": obj.Label, "params": params}

    @staticmethod
    def _valid_identifier(name):
        import re
        return bool(re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", str(name)))

    @staticmethod
    def _check_not_reserved(obj, name):
        """Refuse un nom que les équations liraient comme une unité ou un
        mot à elles (H, T, e, mm, pi) : rien ne pourrait s'en servir."""
        from engine.kernel import KernelError
        try:
            obj.evalExpression("Variables." + name)
        except Exception as exc:  # noqa: BLE001 - inconnu ici : permis
            if "failed to parse" in str(exc).lower():
                raise KernelError(
                    "« {} » est une unité ou un mot réservé des équations — "
                    "prenez un nom plus long".format(name))

    def _varset(self, create=False):
        doc = self._require_doc()
        obj = doc.getObject(self._VARSET_NAME)
        if obj is not None and self._is_internal_tool(obj):
            obj = next((item for item in doc.Objects
                        if item.TypeId == "App::VarSet"
                        and not self._is_internal_tool(item)
                        and item.Label == "Équations"), None)
            if obj is None:
                obj = next((item for item in doc.Objects
                            if item.TypeId == "App::VarSet"
                            and not self._is_internal_tool(item)), None)
        if obj is None and create:
            obj = doc.addObject("App::VarSet", self._VARSET_NAME)
            obj.Label = self._t("Équations")
        return obj

    def _variable_names(self, varset):
        return [p for p in varset.PropertiesList
                if varset.getGroupOfProperty(p) == "Variables"]

    def list_variables(self):
        varset = self._varset()
        if varset is None:
            return {"variables": []}
        return {"variables": [
            {"name": name,
             "value": float(getattr(varset, name))}
            for name in self._variable_names(varset)]}

    def set_variable(self, name, value):
        """Créer ou modifier une variable globale — utilisable ensuite
        dans toute expression : ``Variables.Largeur * 2``."""
        from engine.kernel import (
            KernelError,
            _explain,
        )
        name = str(name).strip()
        if not self._valid_identifier(name):
            raise KernelError(
                "nom invalide « {} » — lettres, chiffres et _ seulement, "
                "sans commencer par un chiffre".format(name))
        varset = self._varset(create=True)
        if name not in varset.PropertiesList:
            self._check_not_reserved(varset, name)
            varset.addProperty("App::PropertyFloat", name, "Variables")
        try:
            setattr(varset, name, float(value))
        except Exception as exc:  # noqa: BLE001
            raise KernelError(_explain(exc))
        self._follow_variables()
        return self.list_variables()

    def delete_variable(self, name):
        from engine.kernel import (
            KernelError,
            _explain,
        )
        varset = self._varset()
        name = str(name).strip()
        if varset is None or name not in self._variable_names(varset):
            raise KernelError("variable inconnue : {}".format(name))
        try:
            varset.removeProperty(name)
        except Exception as exc:  # noqa: BLE001 - encore référencée
            raise KernelError(_explain(exc))
        self._follow_variables()
        return self.list_variables()

    def _follow_variables(self):
        """La pièce suit ses variables. Une fonction que la nouvelle valeur
        casse passe en erreur dans l'arbre, la variable garde sa valeur."""
        from engine.kernel import KernelError
        try:
            self._recompute()
        except KernelError:
            pass

    @staticmethod
    def _expression_map(obj):
        """{property path -> expression}, normalized without leading dot."""
        table = {}
        for path, expr in (getattr(obj, "ExpressionEngine", None) or ()):
            table[str(path).lstrip(".")] = str(expr)
        return table
