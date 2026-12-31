"""Symétrie d'un corps : son plan, et l'option « Fusionner ».

Le plan est un plan d'origine, une face plane de la pièce ou un plan de
référence. Une face ou un plan de référence se suit : un lien caché
(``SUPPORT_PROP``, sans dépendance, donc sans boucle possible) garde son nom
topologique, et la symétrie se recale dessus à chaque reconstruction. Quand
la fonction qui portait la face s'en va, la face se retrouve dans le même
plan sur la pièce au rang de la symétrie ; sinon le dernier plan connu reste.

- Sans « Fusionner », la copie est un corps à part : un réseau de corps du
  genre ``mirror`` (``engine/bodypattern.py``).
- Avec, le corps devient lui-même plus sa copie : une fonction de ce corps,
  forme figée rangée dans l'historique (``_commit_frozen``) et recalculée à
  chaque reconstruction, comme une nervure.

La description du plan (``spec``) porte ``base`` et ``normal``, et l'un de
``plane`` (XY, XZ, YZ), ``datum`` (son nom) ou ``faces`` (nombre de faces de
la forme qui portait la face). Pas d'import FreeCAD au niveau du module.
"""

import json

#: Lien caché vers la face ou le plan de référence qui porte la symétrie.
SUPPORT_PROP = "FreeSolidMirrorSupport"

#: Les clés de ``spec`` qui disent d'où vient le plan.
_PLANE_WORDS = ("plane", "datum", "faces", "body", "lost")

#: Écart sous lequel deux plans sont le même.
_TOL = 1e-6


def same_plane(base, normal, point, direction, tol=_TOL):
    """Le plan (``point``, ``direction``) est-il (``base``, ``normal``),
    tourné du même côté ? Des triplets de nombres, normales unitaires."""
    dot = sum(a * b for a, b in zip(normal, direction))
    if dot < 1 - 1e-9:
        return False
    away = sum((p - b) * n for p, b, n in zip(point, base, normal))
    return abs(away) < tol


class BodyMirrorMixin:
    """Plan d'une symétrie de corps ; symétrie fusionnée."""

    # ---------- le plan ----------

    def _mirror_plane_spec(self, base, body, plane, face, datum,
                           holder=None):
        """``(description, lien)`` du plan choisi, dans le repère du corps
        ``body``. ``base`` : la forme dont ``face`` est un numéro.
        ``holder`` : la symétrie rééditée, que le plan de référence doit
        précéder."""
        from engine.kernel import KernelError
        if datum is not None:
            link = self._mirror_datum_link(body, datum)
            if holder is not None:
                self._refuse_later_source(holder, link[0])
            point, normal = self._datum_plane_at(link[0])
            return {"datum": link[0].Name, "base": list(point),
                    "normal": list(normal)}, link
        if face is not None:
            link = self._mirror_face_link(base, face)
            picked = base.Shape.Faces[face]
            return {"faces": len(base.Shape.Faces),
                    "base": list(picked.CenterOfMass),
                    "normal": list(_outward(picked))}, link
        role = self._PLANE_ROLES.get(str(plane).upper())
        if role is None:
            raise KernelError(
                "plan inconnu « {} » — attendu XY, XZ ou YZ".format(plane))
        point, normal = self._link_plane(self._origin_feature(role, body), "")
        return {"plane": str(plane).upper(), "base": list(point),
                "normal": list(normal)}, None

    def _datum_plane_at(self, datum):
        """(point, normale) d'un plan de référence, dans son corps."""
        import FreeCAD as App
        placement = self._local_placement(datum)
        return (placement.Base,
                placement.Rotation.multVec(App.Vector(0, 0, 1)))

    @staticmethod
    def _set_mirror_support(holder, link):
        """Range le lien suivi (None : un plan d'origine)."""
        if SUPPORT_PROP not in holder.PropertiesList:
            if link is None:
                return
            holder.addProperty("App::PropertyLinkSubHidden", SUPPORT_PROP,
                               "FreeSolid", "Plan de symétrie")
            holder.setEditorMode(SUPPORT_PROP, 2)
        setattr(holder, SUPPORT_PROP, link)

    @staticmethod
    def _coplanar_face(shape, base, normal):
        """Numéro de la face plane de ``shape`` dans ce plan, ou None."""
        for index, face in enumerate(shape.Faces):
            if type(face.Surface).__name__ != "Plane":
                continue
            if same_plane(base, normal, list(face.CenterOfMass),
                          list(_outward(face))):
                return index
        return None

    def _followed_mirror_plane(self, holder, spec, at):
        """``spec`` recalée sur ce qui porte le plan. ``at`` : la pièce au
        rang de la symétrie, où une face perdue se cherche."""
        if spec.get("plane"):
            return spec
        link = getattr(holder, SUPPORT_PROP, None)
        source = link[0] if link else None
        if spec.get("datum"):
            if source is None:
                return spec  # supprimé : le dernier plan connu reste
            point, normal = self._datum_plane_at(source)
            return {**spec, "base": list(point), "normal": list(normal)}
        base, normal = spec["base"], spec["normal"]
        shape = getattr(source, "Shape", None)
        if (shape is not None and not shape.isNull()
                and not self._is_disabled(source)):
            face = self._linked_face(shape, link[1], spec)
            if face is not None:
                base, normal = list(face.CenterOfMass), list(_outward(face))
        spec = {**spec, "base": base, "normal": normal}
        spec.pop("lost", None)
        shape = getattr(at, "Shape", None)
        if shape is None or shape.isNull():
            return spec
        found = self._coplanar_face(shape, base, normal)
        if found is None:
            # Désactiver, réordonner : la symétrie part avec sa face.
            return {**spec, "lost": True} if self._picks_strict else spec
        if source is None or self._is_disabled(source):
            self._set_mirror_support(holder,
                                     (at, ["Face{}".format(found + 1)]))
            spec["faces"] = len(shape.Faces)
        return spec

    @staticmethod
    def _linked_face(shape, subs, spec):
        """La face plane que nomme le lien. Un nom perdu (« ?Face3 »,
        FreeCAD 1.1 quand une cote change) garde son numéro tant que la
        forme a autant de faces et que la face regarde du même côté."""
        from engine.pickrepair import split_sub
        name = str(subs[0]) if subs else ""
        pick = split_sub(name)
        if pick is None or pick[0] != "Face" or pick[1] > len(shape.Faces):
            return None
        face = shape.Faces[pick[1] - 1]
        if type(face.Surface).__name__ != "Plane":
            return None
        if "?" in name and (
                len(shape.Faces) != spec.get("faces")
                or sum(a * b for a, b in zip(spec["normal"],
                                             _outward(face))) < 1 - 1e-9):
            return None
        return face

    def _mirror_plane_state(self, holder, spec, at):
        """Le plan dans les mots de la création : ``plane``, ``face`` (sur
        la pièce au rang, None si elle n'y est plus) ou ``datum``."""
        state = {"plane": spec.get("plane"), "face": None}
        if spec.get("datum"):
            datum = self._require_doc().getObject(spec["datum"])
            if datum is not None:
                state["datum"] = datum.Name
                state["datum_label"] = datum.Label
        elif not spec.get("plane"):
            shape = getattr(at, "Shape", None)
            if shape is not None and not shape.isNull():
                state["face"] = self._coplanar_face(shape, spec["base"],
                                                    spec["normal"])
        return state

    # ---------- réseau de corps « mirror » ----------

    def _in_part(self, spec, body):
        """``spec`` passée du repère de ``body`` à celui de la pièce."""
        import FreeCAD as App
        outer = body.getGlobalPlacement()
        return {**spec, "body": body.Name,
                "base": list(outer.multVec(App.Vector(*spec["base"]))),
                "normal": list(outer.Rotation.multVec(
                    App.Vector(*spec["normal"])))}

    def _in_body(self, spec, body):
        """L'inverse de ``_in_part``."""
        import FreeCAD as App
        inner = body.getGlobalPlacement().inverse()
        return {**spec,
                "base": list(inner.multVec(App.Vector(*spec["base"]))),
                "normal": list(inner.Rotation.multVec(
                    App.Vector(*spec["normal"])))}

    def _host_mirror_body(self, spec):
        """Le corps qui porte le plan d'un réseau ``mirror``, ou None (plan
        d'origine, fichier d'avant)."""
        name = spec.get("body")
        return self._require_doc().getObject(name) if name else None

    def _follow_host_mirror(self, host, spec):
        """La spec d'un réseau ``mirror``, son plan recalé."""
        body = self._host_mirror_body(spec)
        if spec.get("plane") or body is None:
            return spec
        moved = self._followed_mirror_plane(
            host, self._in_body(spec, body),
            self._pattern_source_at(host, body))
        moved.pop("lost", None)
        moved = self._in_part(moved, body)
        if json.dumps(moved) != host.FreeSolidBodyPattern:
            host.FreeSolidBodyPattern = json.dumps(moved)
        return moved

    def _host_mirror_state(self, host, spec):
        body = self._host_mirror_body(spec)
        if spec.get("plane") or body is None:
            return {"plane": spec.get("plane")}
        # Une face se montre par son numéro sur le corps actif seulement.
        at = (self._pattern_source_at(host, body)
              if body is self._require_body() else None)
        return self._mirror_plane_state(host, self._in_body(spec, body), at)

    def _set_host_mirror(self, host, spec, picks, previous):
        """Le plan re-choisi d'un réseau ``mirror`` : ``plane``,
        ``mirror_face`` (sur le corps actif, au rang) ou
        ``mirror_datum``."""
        from engine.kernel import KernelError
        chosen = _picked_plane(picks)
        if chosen is None:
            return
        body = self._require_body()
        at = self._pattern_source_at(host, body)
        if chosen["face"] is not None and at is body:
            raise KernelError(
                "{} vient après la répétition".format(body.Label))
        plane, link = self._mirror_plane_spec(at, body, holder=host, **chosen)
        for key in _PLANE_WORDS:
            spec.pop(key, None)
        spec.update(self._in_part(plane, body))
        before = getattr(host, SUPPORT_PROP, None)
        self._set_mirror_support(host, link)
        if SUPPORT_PROP in host.PropertiesList:
            previous.append((SUPPORT_PROP, None, before))

    # ---------- symétrie fusionnée ----------

    def _add_merged_mirror(self, bodies, plane, face, datum):
        """« Fusionner » : le corps devient lui-même plus sa copie."""
        from engine.kernel import KernelError
        sources = self._pattern_source_bodies(bodies)
        if len(sources) != 1:
            raise KernelError("« Fusionner » : un seul corps à la fois")
        body = sources[0]
        self._refuse_gone_body(body)
        if body is not self._require_body():
            if face is not None or datum is not None:
                raise KernelError("« Fusionner » : prenez une face ou un "
                                  "plan de référence du corps à symétriser")
            self._body = body
        tip = self._solid_tip("une symétrie demande un solide")
        spec, link = self._mirror_plane_spec(tip, body, plane, face, datum)
        text = json.dumps(spec)
        stamps = {"mirbase": tip.Name, "mir": text}
        result = self._frozen_result(stamps, tip.Shape)
        self._refuse_same_shape(tip.Shape, result)
        self._commit_frozen(tip, result, stamps, "Symétrie de corps",
                            {"mirspec": text})
        body.Tip.Label = self._numbered(self._t("Symétrie de corps"))
        for _, frozen in self._frozen_steps(body.Tip):
            self._set_mirror_support(frozen, link)
        return self.get_tree()

    @staticmethod
    def _refuse_same_shape(before, after):
        from engine.kernel import KernelError
        if abs(after.Volume - before.Volume) < 1e-6 * max(before.Volume, 1.0):
            raise KernelError("la symétrie ne change pas le corps — il est "
                              "déjà des deux côtés du plan")

    @staticmethod
    def _mirrored_whole(shape, text):
        """``shape`` et sa copie de l'autre côté du plan, en un."""
        import FreeCAD as App
        from engine.kernel import KernelError
        spec = json.loads(text)
        if spec.get("lost"):
            raise KernelError("la face du plan de symétrie a disparu")
        try:
            copy = shape.mirror(App.Vector(*spec["base"]),
                                App.Vector(*spec["normal"]))
            result = shape.fuse(copy).removeSplitter()
        except Exception:  # noqa: BLE001
            result = None
        if (result is None or result.isNull() or not result.Solids
                or not result.isValid()):
            raise KernelError("le modeleur ne sait pas fusionner cette "
                              "symétrie")
        if len(result.Solids) >= 2 * len(shape.Solids):
            raise KernelError("le corps et sa copie ne se touchent pas — "
                              "prenez un plan au contact du corps, ou "
                              "décochez « Fusionner »")
        return result

    def _merged_mirror_failed(self, obj):
        """Vrai si la symétrie fusionnée ou le déplacement de face ``obj``
        ne se recalcule plus."""
        return (bool(getattr(obj, "FreeSolidMirspec", "")
                     or getattr(obj, "FreeSolidMovespec", ""))
                and self._frozen_failed(obj))

    def _merged_mirror_stamps(self, frozen, base):
        """Le plan suivi d'une symétrie fusionnée, pour le calcul."""
        spec = json.loads(frozen.FreeSolidMir)
        moved = self._followed_mirror_plane(frozen, spec, base)
        text = json.dumps(moved)
        if text != frozen.FreeSolidMir and not moved.get("lost"):
            frozen.FreeSolidMir = text
        return {"mir": text}

    def _merged_mirror_state(self, owner):
        """Ligne d'arbre d'une symétrie fusionnée ; None pour une autre
        fonction."""
        if not getattr(owner, "FreeSolidMirspec", ""):
            return None
        frozen = self._frozen_steps(owner)[-1][1]
        if frozen is None:
            return None
        return self._mirror_plane_state(
            frozen, json.loads(frozen.FreeSolidMir),
            self._require_doc().getObject(frozen.FreeSolidMirbase))

    def _set_merged_mirror_params(self, owner, values):
        """``set_params`` d'une symétrie fusionnée : son plan, re-choisi sur
        la pièce à son rang."""
        from engine.kernel import KernelError
        for key in values:
            if key not in ("plane", "mirror_face", "mirror_datum"):
                raise KernelError("propriété non éditable : {}".format(key))
        chosen = _picked_plane(values)
        steps = self._frozen_steps(owner)
        frozen = steps[-1][1]
        base = self._require_doc().getObject(
            getattr(frozen, "FreeSolidMirbase", ""))
        if base is None:
            raise KernelError("symétrie incomplète — la forme est absente")
        if chosen is not None:
            spec, link = self._mirror_plane_spec(
                base, owner.getParentGeoFeatureGroup(), holder=owner,
                **chosen)
            text = json.dumps(spec)
            result = self._mirrored_whole(base.Shape, text)
            self._refuse_same_shape(base.Shape, result)
            for _, shape in steps:
                shape.Shape = result
                self._stamp(shape, mir=text)
                self._set_mirror_support(shape, link)
        self._recompute()
        return self.get_tree()


def _outward(face):
    """Normale d'une face plane, vers l'extérieur de la matière."""
    u0, u1, v0, v1 = face.ParameterRange
    return face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)


def _picked_plane(picks):
    """Le plan re-choisi dans ``set_params``, ou None : les mots de
    ``_mirror_plane_spec``."""
    chosen = {"plane": picks.get("plane"), "face": picks.get("mirror_face"),
              "datum": picks.get("mirror_datum")}
    return chosen if any(v is not None for v in chosen.values()) else None
