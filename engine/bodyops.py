"""Travail sur les corps entiers : déplacer, tourner, copier, fractionner,
mettre à l'échelle, insérer une pièce, répéter (``engine/bodyrepeat.py``).

Chaque fonction est une ligne de l'arbre (un ``App::FeaturePython`` sans
code, l'hôte) qui porte ses réglages en JSON (``FreeSolidBodyOp``). Elle
agit par deux sortes d'objets cachés, recalculés à chaque reconstruction
depuis ce qui la précède (``_refresh_body_ops``) :

- une étape dans le corps qu'elle change (``PartDesign::
  FeatureAdditivePython`` dont le moteur pose la forme, comme la nervure) :
  la chaîne du corps passe par elle, les fonctions suivantes du corps
  partent du corps déplacé, mis à l'échelle ou coupé ;
- un corps qui naît avec elle : une copie, l'autre côté d'une coupe, un
  corps d'une pièce insérée. Sa base est une forme posée par le moteur ; il
  se modifie ensuite comme un autre.

Tout est en objets FreeCAD standard. Les corps nés ici se marquent comme
les copies d'un réseau de corps (``FreeSolidPatternCopy``,
``FreeSolidPatternOf``) : la barre de retour, le dossier et la suppression
les traitent pareil.

Les fonctions du module se testent sans FreeCAD ; les méthodes du mixin
importent le noyau à l'appel.
"""

import json
import math

from engine.bodypicks import BodyPicksMixin, picks_of
from engine.bodyrepeat import (
    REPEAT_LABELS, BodyRepeatMixin, repeat_problem,
)
from engine.insertfollow import InsertFollowMixin, source_names
from engine.pickrepair import match_pick, split_sub

BODYOP_PROP = "FreeSolidBodyOp"
#: Sur une étape cachée ou la base d'un corps né : le nom de l'hôte.
BODYOP_OF = "FreeSolidBodyOpOf"

BODYOP_LABELS = {
    # Court : le dossier montre « Déplacer/Copier1[2] » en entier.
    "move": "Déplacer/Copier",
    "scale": "Échelle",
    "split": "Fractionner",
    "insert": "Pièce insérée",
    "repeat": "Répétition de corps",
}

#: Réglages de chaque fonction, et leur valeur par défaut.
_DEFAULTS = {
    "move": {"mode": "translate", "dx": 0.0, "dy": 0.0, "dz": 0.0,
             "angle": 90.0, "axis": "Z", "edge": None, "edge_body": None,
             "about": "centroid", "copies": 0},
    "scale": {"factor": 1.0, "fx": None, "fy": None, "fz": None,
              "about": "centroid"},
    "split": {"plane": None, "datum": None, "surface": None,
              "face": None, "face_body": None},
    # ``only`` : le nom, dans le fichier, du seul corps à prendre.
    "insert": {"path": "", "x": 0.0, "y": 0.0, "z": 0.0, "follow": True,
               "only": None},
}

_MAX_COPIES = 1000


def _finite(value):
    """``value`` en nombre fini, ou None."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if abs(number) < 1e9 else None


def clean_params(op, params, before=None):
    """Réglages complets d'une fonction : ``params`` sur ceux d'avant
    (``before``, une réédition) ou sur les valeurs par défaut.

    Retour : ``(réglages, None)`` ou ``(None, message du refus)``.
    """
    if op == "repeat":
        params = dict(params)
        by = (before or {}).get("by") or params.pop("by", None)
        problem = repeat_problem(by, params)
        return (None, problem) if problem else (
            {**(before or {}), "by": by, "asked": params}, None)
    known = _DEFAULTS[op]
    for key in params:
        if key not in known:
            return None, "propriété non éditable : {}".format(key)
    out = {**known, **{k: v for k, v in (before or {}).items() if k in known}}
    params = dict(params)
    if op == "split":
        # Un seul outil : celui qu'on donne remplace l'autre.
        owner = params.pop("face_body", None)
        given = {k: v for k, v in params.items() if v not in (None, "")}
        if len(given) > 1:
            return None, "fractionner : un seul plan ou une seule surface"
        if given:
            out = {**known, **given}
            if "face" in given:
                out["face_body"] = owner
        if all(v is None for v in out.values()):
            return None, ("fractionner : choisissez un plan, une face ou une "
                          "surface")
        if out["plane"]:
            out["plane"] = str(out["plane"]).upper()
        return out, None
    if op == "move" and "axis" in params and "edge" not in params:
        params["edge"] = None
    if op == "move" and "edge" in params:
        # Une arête re-choisie sans corps est du corps actif.
        params.setdefault("edge_body", None)
    if op == "scale":
        if "factor" in params and not {"fx", "fy", "fz"} & set(params):
            params.update(fx=None, fy=None, fz=None)
    out.update(params)
    if op == "insert":
        for key in ("x", "y", "z"):
            out[key] = _finite(out[key])
            if out[key] is None:
                return None, "position invalide"
        out["follow"] = bool(out["follow"])
        return out, None
    if out["about"] not in ("centroid", "origin"):
        return None, "centre inconnu : {}".format(out["about"])
    if op == "scale":
        axes = [out[k] for k in ("fx", "fy", "fz")]
        if any(v is not None for v in axes):
            axes = [_finite(v) for v in axes]
            if any(v is None or v <= 0 for v in axes):
                return None, "le facteur d'échelle doit être positif"
            out.update(zip(("fx", "fy", "fz"), axes))
        else:
            out["factor"] = _finite(out["factor"])
            if out["factor"] is None or out["factor"] <= 0:
                return None, "le facteur d'échelle doit être positif"
        if max(scale_factors(out)) > 1e4 or min(scale_factors(out)) < 1e-4:
            return None, "le facteur d'échelle va de 0,0001 à 10 000"
        if all(abs(f - 1) < 1e-12 for f in scale_factors(out)):
            return None, "un facteur de 1 ne change rien"
        return out, None
    # Déplacer, tourner, copier.
    if out["mode"] not in ("translate", "rotate"):
        return None, "mode inconnu : {}".format(out["mode"])
    copies = _finite(out["copies"])
    if copies is None or copies != int(copies) or not (
            0 <= copies <= _MAX_COPIES):
        return None, "nombre de copies invalide"
    out["copies"] = int(copies)
    for key in ("dx", "dy", "dz", "angle"):
        out[key] = _finite(out[key])
    if out["mode"] == "translate":
        shift = [out[k] for k in ("dx", "dy", "dz")]
        if None in shift:
            return None, "déplacement invalide"
        if max(abs(v) for v in shift) < 1e-9:
            return None, "indiquez un déplacement"
    else:
        if out["angle"] is None or abs(out["angle"]) < 1e-9:
            return None, "indiquez un angle"
        out["axis"] = str(out["axis"] or "Z").upper()
        if out["edge"] is not None:
            if type(out["edge"]) is not int or out["edge"] < 0:
                return None, "arête inconnue : {}".format(out["edge"])
        elif out["axis"] not in ("X", "Y", "Z"):
            return None, "axe inconnu : {}".format(out["axis"])
    if out["edge"] is None:
        out["edge_body"] = None
    return out, None


def scale_factors(params):
    """Les facteurs (x, y, z) d'une mise à l'échelle."""
    if params.get("fx") is not None:
        return params["fx"], params["fy"], params["fz"]
    return (params["factor"],) * 3


def common_center(pieces):
    """Centre de masse commun de ``pieces`` : ``[(volume, (x, y, z))]``."""
    total = sum(volume for volume, _ in pieces)
    if not total:
        return (0.0, 0.0, 0.0)
    return tuple(sum(volume * center[i] for volume, center in pieces) / total
                 for i in range(3))


def member_order(op, sources, copies, born):
    """Les corps que le dossier nomme d'après la fonction, dans l'ordre :
    les deux côtés d'une coupe se suivent, les copies viennent seules.
    ``born`` : ``{(source, repère): corps}``."""
    if op == "split":
        out = []
        for name in sources:
            out.append(name)
            out.extend(body for (source, _), body in born.items()
                       if source == name)
        return out
    if op in ("insert", "repeat") or copies:
        return list(born.values())
    return list(sources)


class BodyOpsMixin(BodyRepeatMixin, BodyPicksMixin, InsertFollowMixin):
    """Ops : déplacer/copier, échelle, fractionner, insérer une pièce."""

    # ---------- création ----------

    def add_move_bodies(self, bodies=None, **params):
        """Déplacer, tourner ou copier des corps entiers."""
        return self._add_body_op("move", bodies, params)

    def add_scale_bodies(self, bodies=None, **params):
        """Mettre des corps à l'échelle, autour de leur centre de masse
        commun (``about="centroid"``) ou de l'origine."""
        return self._add_body_op("scale", bodies, params)

    def add_split_bodies(self, bodies=None, **params):
        """Couper des corps en deux par un plan, une surface ou une face de
        la pièce (``face``, celle du corps ``face_body``, sinon du corps
        actif), prolongée quand elle est plane, cylindrique, conique,
        sphérique ou torique. Le corps garde un côté, l'autre devient un
        corps."""
        return self._add_body_op("split", bodies, params)

    def add_part(self, path, x=0.0, y=0.0, z=0.0, only=None):
        """Insérer les corps d'un autre fichier dans la pièce. Leur
        géométrie est gardée ici : la pièce s'ouvre sans l'autre fichier,
        relu quand il change (``engine/insertfollow.py``). ``only`` : le nom
        du seul corps à prendre (``engine/savebodies.py``)."""
        from engine.kernel import KernelError
        if self._assembly:
            raise KernelError("dans un assemblage, insérez un composant")
        path = self._user_path(path, (".FCStd",), must_exist=True)
        return self._add_body_op("insert", [], {
            "path": path, "x": x, "y": y, "z": z, "only": only})

    def _add_body_op(self, op, bodies, params):
        import os
        from engine.kernel import KernelError
        self._require_body()
        spec, problem = clean_params(op, params)
        if problem:
            raise KernelError(problem)
        spec["op"] = op
        if op == "insert":
            spec["bodies"] = []
        else:
            names = ([self._require_body().Name] if bodies is None
                     else bodies)
            spec["bodies"] = [b.Name for b in
                              self._listed_bodies(names, None)]
            if not spec["bodies"]:
                raise KernelError("choisissez au moins un corps")
        if op == "move" and spec["edge"] is not None:
            spec["edge_body"] = spec["edge_body"] or self._require_body().Name
        self._resolve_body_op(spec)
        doc = self._require_doc()
        empty = not self._body_has_solid(self._require_body())
        noted = dict(self._picks or {})
        host = doc.addObject("App::FeaturePython", "BodyOp")
        host.Label = (os.path.splitext(os.path.basename(spec["path"]))[0]
                      if op == "insert" else self._body_op_kind(spec))
        host.addProperty("App::PropertyString", BODYOP_PROP, "FreeSolid",
                         "Travail sur des corps (JSON)")
        host.addProperty("App::PropertyLinkGlobal", "FreeSolidTool",
                         "FreeSolid", "Plan ou surface de coupe")
        self._store_body_op(host, spec)
        try:
            self._sync_body_op(host, force=True)
            self._recompute()
        except KernelError:
            self._drop_body_op(host)
            self._picks = noted
            self._recompute()
            raise
        if op == "insert" and empty:
            # Dans une pièce encore vide, on travaille sur le corps inséré.
            self._body = next(iter(self._body_pattern_copies(host).values()))
        return self.get_tree()

    # ---------- réglages ----------

    def _body_op_hosts(self):
        return [o for o in self._require_doc().Objects
                if BODYOP_PROP in o.PropertiesList]

    @staticmethod
    def _body_op_spec(host):
        try:
            spec = json.loads(getattr(host, BODYOP_PROP, "") or "")
        except (TypeError, ValueError):
            return None
        return (spec if isinstance(spec, dict)
                and spec.get("op") in BODYOP_LABELS else None)

    def _body_op_kind(self, spec):
        """Le nom du genre d'une fonction."""
        return self._t(REPEAT_LABELS[spec["by"]] if spec["op"] == "repeat"
                       else BODYOP_LABELS[spec["op"]])

    def _store_body_op(self, host, spec):
        setattr(host, BODYOP_PROP, json.dumps(spec))
        self._link_body_picks(host, spec)
        tool = (self._repeat_tool(spec) if spec["op"] == "repeat"
                else spec.get("datum") or spec.get("surface"))
        # Un vrai lien : désactiver le plan ou la surface emporte la coupe.
        host.FreeSolidTool = (self._require_doc().getObject(tool)
                              if tool else None)

    def _resolve_body_op(self, spec, host=None):
        """Traduit ce que ``spec`` désigne dans la pièce : la ligne d'une
        rotation autour d'une arête, le plan d'une coupe. ``host`` : la
        fonction qu'on réédite, pour lire la pièce à son rang."""
        from engine.kernel import KernelError
        if spec["op"] == "move":
            spec["line"] = None
            if spec["mode"] == "rotate" and spec["edge"] is not None:
                spec["line"] = list(self._body_edge_line(
                    spec["edge_body"], spec["edge"], host))
        if spec["op"] == "repeat":
            self._resolve_repeat(spec, host)
        if spec["op"] != "split":
            return
        if spec["face"] is not None:
            spec["cut"] = None
            # Toujours nommé : le corps actif change.
            spec["on"] = self._edge_body(spec["face_body"]).Name
            spec["face_body"] = spec["on"]
            faces = self._picks_feature(host, spec).Shape.Faces
            if type(spec["face"]) is not int or not (
                    0 <= spec["face"] < len(faces)):
                raise KernelError("face inconnue : {}".format(spec["face"]))
            return
        if spec["plane"]:
            spec["cut"] = list(self._global_plane(spec["plane"]))
            return
        spec["cut"] = None
        if spec["datum"]:
            tool = self._require_doc().getObject(str(spec["datum"]))
            if tool is None or tool.TypeId != "PartDesign::Plane":
                raise KernelError("plan de référence introuvable")
        else:
            tool = self._get_surface(str(spec["surface"]))
            if not tool.Shape.Faces:
                raise KernelError("choisissez une surface, pas une courbe")
        if host is not None:
            self._refuse_later_source(host, tool)
        elif self._is_rolled_back(tool) or self._is_disabled(tool):
            raise KernelError("{} est reculé ou désactivé".format(tool.Label))

    def _body_edge_line(self, name, edge, host=None):
        """(point, direction) de l'arête droite ``edge`` du corps ``name``,
        dans le repère de la pièce ; ``host`` : au rang de cette fonction."""
        return self._body_line_at(host, None, edge, self._edge_body(name))

    def _set_body_op_params(self, host, values):
        """``set_params`` : les réglages de la création, ``bodies`` compris,
        lus sur la pièce au rang de la fonction. Un refus la laisse telle
        quelle."""
        from engine.kernel import KernelError
        before = self._body_op_spec(host)
        if before is None:
            raise KernelError("fonction inconnue : {}".format(host.Name))
        op = before["op"]
        values = dict(values)
        reload = bool(values.pop("reload", False)) if op == "insert" else False
        names = values.pop("bodies", None) if op != "insert" else None
        if "path" in values:
            values["path"] = self._user_path(
                values["path"], (".FCStd",), must_exist=True)
            reload = True
        spec, problem = clean_params(op, values, before)
        if problem:
            raise KernelError(problem)
        spec.update(op=op, bodies=before["bodies"])
        if op == "insert":
            spec["stamp"] = before.get("stamp")
        if names is not None:
            if not isinstance(names, (list, tuple)):
                raise KernelError("bodies : une liste de corps attendue")
            alive = self._rank_inventory(host)["bodies"]
            for name in names:
                if name not in alive:
                    raise KernelError("corps inconnu : {}".format(name))
            spec["bodies"] = list(dict.fromkeys(names))
            if not spec["bodies"]:
                raise KernelError("choisissez au moins un corps")
        if op == "move" and spec["edge"] is not None:
            spec["edge_body"] = spec["edge_body"] or self._require_body().Name
        same_line = op == "move" and all(
            spec[k] == before.get(k) for k in ("mode", "edge")) and (
                # Un fichier d'avant ne dit pas le corps : le corps actif.
                spec["edge_body"] == (before.get("edge_body")
                                      or spec["edge_body"]))
        if same_line:
            # L'arête d'avant n'a pas à se relire : elle a pu bouger.
            spec["line"] = before.get("line")
        else:
            self._resolve_body_op(spec, host)
        shapes = self._inserted_snapshot(host) if op == "insert" else []
        picks = self._body_picks_snapshot(host)
        tool = host.FreeSolidTool
        self._store_body_op(host, spec)
        try:
            self._sync_body_op(host, force=True, reload=reload,
                               moved=before if op == "insert" else None)
            self._recompute()
        except KernelError:
            setattr(host, BODYOP_PROP, json.dumps(before))
            host.FreeSolidTool = tool
            self._restore_body_picks(host, picks)
            if op != "insert":
                self._sync_body_op(host, force=True)
            self._restore_inserted(shapes)
            self._recompute()
            raise
        self._keep_active_body()
        return self.get_tree()

    # ---------- étapes cachées et corps nés ----------

    def _body_op_parts(self, host):
        """Les étapes cachées d'une fonction : ``{corps: étape}``."""
        parts = {}
        for body in self._history_bodies():
            for obj in body.Group:
                if (getattr(obj, BODYOP_OF, "") == host.Name
                        and not self._is_pattern_base(obj)):
                    parts[body.Name] = obj
        return parts

    def _body_op_base(self, host, body):
        """La fonction de ``body`` juste avant ``host``."""
        from engine.kernel import KernelError
        part = self._body_op_parts(host).get(body.Name)
        base = (part.BaseFeature if part is not None
                else self._pattern_source_at(host, body))
        shape = getattr(base, "Shape", None)
        if (base is None or base is body or shape is None or shape.isNull()
                or not shape.Solids):
            raise KernelError("« {} » n'a pas de volume à ce rang".format(
                self._body_title(body)))
        return base

    def _sync_body_op(self, host, force=False, reload=False, moved=None):
        """Aligne étapes et corps nés sur les réglages de ``host`` et sur
        ce qui le précède ; vrai si quelque chose a changé. ``force`` :
        reposer les formes même quand elles se ressemblent. ``moved`` : les
        réglages d'avant d'une pièce insérée, pour la redéposer sans relire
        son fichier."""
        spec = self._body_op_spec(host)
        doc = self._require_doc()
        if spec is None or any(doc.getObject(n) is None
                               for n in spec["bodies"]):
            return False
        born = self._body_pattern_copies(host)
        if spec["op"] == "insert":
            if born and not reload:
                return self._shift_inserted(born, spec, moved)
            return self._sync_inserted(
                host, spec, moved,
                renamed=moved is not None and moved["path"] != spec["path"])
        spec = self._follow_body_picks(host, spec)
        bases = {name: self._body_op_base(host, doc.getObject(name))
                 for name in spec["bodies"]}
        steps, wanted = self._body_op_shapes(host, spec, bases)
        parts = self._body_op_parts(host)
        doomed = [body for key, body in born.items() if key not in wanted]
        self._confirm_dropped_copies(host, doomed)
        changed = False
        for body in doomed:
            self._remove_body_copy(body)
            changed = True
        for name, part in parts.items():
            if name not in steps:
                self._drop_body_op_part(part)
                changed = True
        for name, shape in steps.items():
            part = parts.get(name)
            if part is None:
                body = doc.getObject(name)
                part = self._add_body_op_part(host, body, bases[name], shape)
                carry = self._body_op_carry(spec, bases.values())
                if carry is not None:
                    self._carry_picks(body, part, bases[name].Shape, carry)
                changed = True
            elif not getattr(part, "Suppressed", False):
                if self._put_shape(part, shape, force):
                    part.AddSubShape = part.Shape
                    changed = True
        for number, (key, (shape, title, looks)) in enumerate(
                wanted.items(), start=1):
            body = born.get(key)
            if body is None:
                self._add_born_body(host, key, number, shape, title, looks)
                changed = True
            elif self._put_shape(self._born_shape(body), shape, force):
                changed = True
        return changed

    @classmethod
    def _put_shape(cls, obj, shape, force):
        """Pose ``shape`` sur ``obj`` si elle diffère ; vrai si posée."""
        if not force and not obj.Shape.isNull() and (
                cls._faces_signature(obj.Shape)
                == cls._faces_signature(shape)):
            return False
        obj.Shape = _stable_names(shape)
        return True

    @staticmethod
    def _faces_signature(shape):
        """Empreinte des faces : aire et centre de chacune."""
        return sorted((round(f.Area, 6),) + tuple(
            round(c, 6) for c in f.CenterOfMass) for f in shape.Faces)

    def _born_shape(self, body):
        """La forme posée par le moteur, base d'un corps né d'une
        fonction."""
        return self._require_doc().getObject(body.FreeSolidPatternParts)

    def _add_body_op_part(self, host, body, base, shape):
        """L'étape cachée de ``host`` dans ``body``, juste après ``base`` :
        la pointe y passe le temps de l'insertion, puis revient."""
        from engine.rib import RIB_TYPE
        tip = body.Tip
        body.Tip = base
        part = body.newObject(RIB_TYPE, "BodyOpStep")
        part.BaseFeature = base
        part.Label = "{} · {}".format(host.Label, body.Label)
        part.addProperty("App::PropertyBool", self._THIN_HELPER, "FreeSolid",
                         "Étape cachée d'un travail sur des corps")
        setattr(part, self._THIN_HELPER, True)
        self._stamp_text(part, "FreeSolidThinOwner", host.Name,
                         "Fonction propriétaire")
        self._stamp_text(part, BODYOP_OF, host.Name)
        part.Shape = _stable_names(shape)
        part.AddSubShape = part.Shape
        body.Tip = part if tip is base else tip
        return part

    def _add_born_body(self, host, key, number, shape, title, looks):
        """Un corps né de ``host`` : sa base est ``shape``."""
        doc = self._require_doc()
        frozen = doc.addObject("Part::Feature", "BodyOpShape")
        self._mark_body_pattern_tool(frozen)
        frozen.Shape = _stable_names(shape)
        body = doc.addObject("PartDesign::Body", "Body")
        body.Label = title
        body.BaseFeature = frozen
        self._stamp_text(body, "FreeSolidPatternCopy",
                         copy_key_of(host.Name, key))
        self._stamp_text(body, "FreeSolidPatternParts", frozen.Name)
        for prop, kind, value in looks:
            if prop not in body.PropertiesList:
                body.addProperty(kind, prop, "FreeSolid")
            setattr(body, prop, value)
        for child in body.Group:
            if child.TypeId == "PartDesign::FeatureBase":
                child.Label = "{} ({})".format(host.Label, number)
                self._stamp_text(child, "FreeSolidPatternOf", host.Name)
                self._stamp_text(child, BODYOP_OF, host.Name)
        if self._is_disabled(host):
            for child in body.Group:
                self._set_disabled(child, True, host)
        return body

    @staticmethod
    def _body_looks(body):
        """Couleur et matière d'un corps, que son double reprend."""
        return [(prop, body.getTypeIdOfProperty(prop), getattr(body, prop))
                for prop in ("FreeSolidColor", "FreeSolidTinted",
                             "FreeSolidMaterial", "FreeSolidDensity")
                if prop in body.PropertiesList]

    def _drop_body_op_part(self, part):
        """Retire une étape cachée : la suite du corps repart de ce qu'elle
        avait avant elle."""
        body = part.getParentGeoFeatureGroup()
        base = part.BaseFeature
        if base is not None:
            self._carry_picks(body, part, part.Shape,
                              same_rank(part.Shape, base.Shape))
        if body.Tip is part:
            body.Tip = base
        self._relink_chain(body, [part], base)
        if base is not None:
            self._relink_picks(body, part, base)
        self._require_doc().removeObject(part.Name)

    @staticmethod
    def _relink_picks(body, part, base):
        """Rend à ``base`` les faces et arêtes prises sur ``part`` : un
        déplacement ou une échelle garde leur numéro."""
        for obj in body.Group:
            for prop in ("Base", "AttachmentSupport"):
                if prop not in obj.PropertiesList:
                    continue
                link = getattr(obj, prop)
                if prop == "Base" and isinstance(link, tuple) \
                        and len(link) == 2 and link[0] is part:
                    obj.Base = (base, link[1])
                elif prop == "AttachmentSupport" and any(
                        o is part for o, _ in link or ()):
                    obj.AttachmentSupport = [
                        (base if o is part else o, subs) for o, subs in link]

    def _drop_body_op(self, host):
        """Retire la fonction, ses étapes et les corps nés d'elle."""
        born = list(self._body_pattern_copies(host).values())
        for body in born:
            self._refuse_repeated(body)
        for part in self._body_op_parts(host).values():
            self._drop_body_op_part(part)
        for body in born:
            self._remove_body_copy(body)
        self._require_doc().removeObject(host.Name)

    def _refuse_body_op_source(self, body):
        """Un corps que prend une fonction de ce module ne part pas sous
        elle ; un corps né d'elle ne part qu'avec elle."""
        from engine.kernel import KernelError
        for host in self._body_op_hosts():
            spec = self._body_op_spec(host) or {}
            if (body.Name in (spec.get("bodies") or ())
                    or any(picks_of(spec)) and body.Name == spec.get("on")):
                raise KernelError("« {} » est pris par « {} » — supprimez "
                                  "d'abord cette fonction".format(
                                      body.Label, host.Label))

    def _refuse_born_body(self, body):
        from engine.kernel import KernelError
        for host in self._body_op_hosts():
            if body in self._body_pattern_copies(host).values():
                raise KernelError("« {} » vient de « {} » — ôtez-le avec "
                                  "« Supprimer des corps »".format(
                                      self._body_title(body), host.Label))

    def _refresh_body_ops(self):
        """Après une reconstruction : chaque fonction suit ce qui la
        précède ; vrai si l'une a changé. Celle qui ne se recalcule plus
        garde ses formes et passe en erreur."""
        changed = False
        for host in self._body_op_hosts():
            spec = self._body_op_spec(host)
            if spec is None or spec["op"] == "insert" \
                    or self._is_disabled(host):
                continue
            try:
                changed = self._sync_body_op(host) or changed
            except Exception as exc:  # noqa: BLE001
                self._frozen_fail(host, exc)
        return changed

    # ---------- formes ----------

    def _body_op_shapes(self, host, spec, bases):
        """``({corps: forme de son étape}, {(source, repère): (forme, nom,
        aspect)})`` d'une fonction, depuis les fonctions ``bases`` d'avant."""
        doc = self._require_doc()
        shapes = {name: base.Shape for name, base in bases.items()}
        if spec["op"] == "scale":
            matrix, uniform = self._scale_matrix(spec, shapes.values())
            return {name: self._scaled(shape, matrix, uniform)
                    for name, shape in shapes.items()}, {}
        if spec["op"] == "repeat":
            return {}, self._repeat_born(spec, bases, host)
        if spec["op"] == "split":
            face = (None if spec.get("face") is None else
                    self._picks_feature(host, spec).Shape.Faces[spec["face"]])
            steps, born = {}, {}
            for name, shape in shapes.items():
                body = doc.getObject(name)
                kept, other = self._split_shape(spec, shape, body, face)
                steps[name] = kept
                born[(name, "1")] = (other, body.Label,
                                     self._body_looks(body))
            return steps, born
        placement = self._move_placement(spec, shapes.values())
        if not spec["copies"]:
            return {name: shape.transformed(placement.toMatrix(), True)
                    for name, shape in shapes.items()}, {}
        born = {}
        for name, shape in shapes.items():
            body = doc.getObject(name)
            looks = self._body_looks(body)
            step = placement
            for index in range(1, spec["copies"] + 1):
                born[(name, str(index))] = (
                    shape.transformed(step.toMatrix(), True),
                    "{} ({})".format(body.Label, index + 1), looks)
                step = placement.multiply(step)
        return {}, born

    def _body_op_carry(self, spec, bases):
        """Où la fonction mène ce qu'elle change, ``forme -> forme`` ; None
        quand elle ne bouge rien (copies, coupe)."""
        shapes = [base.Shape for base in bases]
        uniform = True
        if spec["op"] == "scale":
            matrix, uniform = self._scale_matrix(spec, shapes)
        elif spec["op"] == "move" and not spec["copies"]:
            matrix = self._move_placement(spec, shapes).toMatrix()
        else:
            return None
        if uniform:
            return lambda shape: shape.transformed(matrix, True, True)
        return lambda shape: shape.transformGeometry(matrix)

    @staticmethod
    def _op_center(spec, shapes):
        """Le point fixe : l'origine, ou le centre de masse commun."""
        import FreeCAD as App
        if spec["about"] == "origin":
            return App.Vector()
        return App.Vector(*common_center(
            [(solid.Volume, tuple(solid.CenterOfMass))
             for shape in shapes for solid in shape.Solids]))

    def _move_placement(self, spec, shapes):
        import FreeCAD as App
        if spec["mode"] == "translate":
            return App.Placement(
                App.Vector(spec["dx"], spec["dy"], spec["dz"]),
                App.Rotation())
        if spec.get("line"):
            center, axis = (App.Vector(*v) for v in spec["line"])
        else:
            center = self._op_center(spec, shapes)
            axis = App.Vector(*[float(spec["axis"] == a) for a in "XYZ"])
        return App.Placement(App.Vector(), App.Rotation(axis, spec["angle"]),
                             center)

    def _scale_matrix(self, spec, shapes):
        """(matrice, facteur unique ?) d'une mise à l'échelle."""
        import FreeCAD as App
        factors = scale_factors(spec)
        center = self._op_center(spec, shapes)
        matrix = App.Matrix()
        matrix.move(center * -1)
        matrix.scale(*factors)
        matrix.move(center)
        return matrix, max(factors) - min(factors) < 1e-12

    @staticmethod
    def _scaled(shape, matrix, uniform):
        from engine.kernel import KernelError
        try:
            result = (shape.transformed(matrix, True, True) if uniform
                      else shape.transformGeometry(matrix))
        except Exception:  # noqa: BLE001
            result = None
        if (result is None or result.isNull() or not result.Solids
                or not result.isValid()):
            raise KernelError("le modeleur ne sait pas mettre ce corps à "
                              "l'échelle")
        return result

    def _split_shape(self, spec, shape, body, face=None):
        """Les deux côtés de ``shape`` : contre la normale de l'outil (la
        part que garde le corps), puis dans son sens. D'une ``face`` ronde :
        l'extérieur, puis l'intérieur."""
        import FreeCAD as App
        import Part
        from engine.kernel import KernelError
        doc = self._require_doc()
        reach = 4 * shape.BoundBox.DiagonalLength + 1
        sheet = None
        half = None if face is None else _inside_of(face, shape, reach)
        if half is not None:
            pass
        elif face is not None and not _is_flat(face):
            # Une face quelconque ne se prolonge pas : elle coupe telle
            # quelle, si elle traverse.
            sheet = face
        elif spec.get("surface"):
            sheet = doc.getObject(spec["surface"])
            if sheet is None or not sheet.Shape.Faces:
                raise KernelError("surface inconnue : {}".format(
                    spec["surface"]))
            sheet = sheet.Shape
        if sheet is not None:
            normal = self._surface_normal(sheet)
            if normal.Length < 1e-9:
                raise KernelError("la surface n'a pas de côté défini — elle "
                                  "se referme sur elle-même")
            normal.normalize()
            half = sheet.extrude(
                normal * (reach + 4 * sheet.BoundBox.DiagonalLength))
        elif half is None:
            if face is not None:
                from engine.bodymirror import _outward
                point, normal = face.CenterOfMass, _outward(face)
            elif spec.get("datum"):
                plane = doc.getObject(spec["datum"])
                if plane is None:
                    raise KernelError("plan de référence introuvable")
                placement = plane.getGlobalPlacement()
                point = placement.Base
                normal = placement.Rotation.multVec(App.Vector(0, 0, 1))
            else:
                point, normal = (App.Vector(*v) for v in spec["cut"])
            middle = shape.BoundBox.Center
            middle = middle - normal * (middle - point).dot(normal)
            turn = App.Rotation(App.Vector(0, 0, 1), normal)
            corner = middle - turn.multVec(App.Vector(reach, reach, 0))
            half = Part.makeBox(2 * reach, 2 * reach, reach)
            half.Placement = App.Placement(corner, turn)
        crossed = True
        try:
            kept, other = (self._only_solids(shape.cut(half)),
                           self._only_solids(shape.common(half)))
            if sheet is not None:
                crossed = self._crosses(shape, sheet, half)
        except Exception:  # noqa: BLE001
            raise KernelError("le modeleur ne sait pas couper « {} » "
                              "ici".format(self._body_title(body))) from None
        floor = 1e-6 * shape.Volume
        if (kept is None or other is None or not crossed
                or kept.Volume < floor or other.Volume < floor):
            raise KernelError(
                "la surface ne traverse pas « {} » de part en part".format(
                    self._body_title(body))
                if sheet is not None or face is not None
                and not _is_flat(face) else
                "le plan ne traverse pas « {} »".format(
                    self._body_title(body)))
        return kept, other

    @staticmethod
    def _crosses(shape, sheet, half):
        """La surface sépare-t-elle vraiment la matière ? Chaque morceau
        qu'elle découpe est tout entier d'un côté ou de l'autre."""
        pieces = shape.generalFuse([sheet])[0].Solids
        if len(pieces) <= len(shape.Solids):
            return False
        for piece in pieces:
            share = piece.common(half).Volume / piece.Volume
            if 1e-6 < share < 1 - 1e-6:
                return False
        return True

    @staticmethod
    def _only_solids(shape):
        import Part
        solids = shape.Solids
        if not solids:
            return None
        return solids[0] if len(solids) == 1 else Part.makeCompound(solids)

    # ---------- pièce insérée ----------

    def _inserted_path(self, spec):
        """Le fichier d'une pièce insérée : son chemin, sinon le fichier du
        même nom à côté de la pièce."""
        import ntpath
        import os
        from engine.kernel import KernelError
        own = getattr(self._require_doc(), "FileName", "") or ""
        tries = [spec["path"]]
        if own:
            tries.append(os.path.join(os.path.dirname(own),
                                      ntpath.basename(spec["path"])))
        for path in tries:
            try:
                return self._user_path(path, (".FCStd",), must_exist=True)
            except KernelError:
                continue
        raise KernelError("fichier introuvable : {}".format(spec["path"]))

    def _read_part_bodies(self, path):
        """Les corps ``{name, label, shape, names, looks}`` d'un .FCStd,
        tels que sa barre de retour les laisse ; à défaut de corps, les
        formes finales de l'atelier Part. Gardés tant que le fichier ne
        change pas : l'aperçu les redemande à chaque saisie."""
        import os
        from engine.kernel import KernelError, _explain
        App = self._app()
        doc = self._require_doc()

        def same(other):
            return bool(other) and os.path.normcase(
                os.path.normpath(other)) == os.path.normcase(
                os.path.normpath(path))

        if same(getattr(doc, "FileName", "")):
            raise KernelError("une pièce ne s'insère pas dans elle-même")
        stat = os.stat(path)
        stamp = (path, stat.st_mtime_ns, stat.st_size)
        cached = getattr(self, "_part_bodies_read", None)
        if cached is not None and cached[0] == stamp:
            return cached[1]
        for other in list(App.listDocuments().values()):
            if other is not doc and same(getattr(other, "FileName", "")):
                App.closeDocument(other.Name)
        source = None
        try:
            try:
                source = App.openDocument(path, True)
            except Exception as exc:  # noqa: BLE001
                raise KernelError(_explain(exc))
            found = self._bodies_of(source, path)
        finally:
            if source is not None:
                App.closeDocument(source.Name)
            App.setActiveDocument(doc.Name)
        self._part_bodies_read = (stamp, found)
        return found

    def _bodies_of(self, source, path):
        """Les corps d'une pièce ouverte, ce que rend
        ``_read_part_bodies``."""
        from engine.files import _baked, part_leaves
        from engine.kernel import KernelError
        found = []
        bodies = [o for o in source.Objects
                  if o.TypeId == "PartDesign::Body"
                  and not self._is_internal_tool(o)]
        if bodies:
            # Le noyau lit cette pièce le temps de la lire.
            saved = (self._doc, self._body)
            self._doc, self._body = source, bodies[0]
            try:
                for name in self._alive_inventory()["bodies"]:
                    body = source.getObject(name)
                    shape = body.Shape.copy()
                    shape.Placement = body.getGlobalPlacement()
                    found.append((name, self._body_title(body), shape,
                                  self._body_looks(body)))
            finally:
                self._doc, self._body = saved
        else:
            for leaf in part_leaves(source.Objects):
                if leaf.Shape.Solids:
                    shape = leaf.Shape.copy()
                    shape.Placement = leaf.getGlobalPlacement()
                    found.append((leaf.Name, leaf.Label, shape, []))
        if not found:
            raise KernelError(
                "ni corps PartDesign ni solide dans {}".format(path))
        return [{"name": name, "label": label, "looks": looks,
                 "names": source_names(shape),
                 "shape": _plain(_baked(shape))}
                 for name, label, shape, looks in found]

    # ---------- arbre ----------

    def _body_op_host_at(self, obj):
        """L'hôte dont ``obj`` est l'étape cachée ou la base, ou None."""
        name = getattr(obj, BODYOP_OF, "") if obj is not None else ""
        return self._require_doc().getObject(name) if name else None

    def _body_op_title(self, host, body):
        """Nom du dossier d'un corps que ``host`` a changé ou fait naître :
        celui de la fonction, numéroté quand elle en a plusieurs."""
        spec = self._body_op_spec(host) or {}
        born = {key: copy.Name for key, copy in
                self._body_pattern_copies(host).items()}
        names = member_order(spec.get("op"), spec.get("bodies") or (),
                             spec.get("copies"), born)
        if len(names) < 2 or body.Name not in names:
            return host.Label
        return "{}[{}]".format(host.Label, names.index(body.Name) + 1)

    def _body_op_state(self, host):
        """Les réglages, dans les mots de la création."""
        import ntpath
        spec = self._body_op_spec(host)
        if spec is None:
            return None
        if spec["op"] == "repeat":
            return {**self._repeat_state(spec),
                    "bodies": list(spec["bodies"])}
        state = {k: spec.get(k) for k in _DEFAULTS[spec["op"]]}
        if spec["op"] == "split" and spec.get("face") is not None:
            state.update(self._pick_owner_state(spec, "face"))
        state["bodies"] = list(spec["bodies"])
        if state.get("edge_body"):
            state.update(self._edge_owner_state(state["edge_body"]))
        tool = host.FreeSolidTool
        if tool is not None:
            state["tool_label"] = tool.Label
        if spec["op"] == "insert":
            state["follow"] = spec.get("follow") is not False
            state["file"] = ntpath.basename(spec["path"])
            state["file_state"] = self._inserted_state(host, spec)
        return state

    def _body_op_ghost(self, host):
        """Les corps que l'aperçu montre : ceux qui naissent, sinon ceux
        qui changent."""
        born = list(self._body_pattern_copies(host).values())
        doc = self._require_doc()
        return born or [doc.getObject(n) for n in self._body_op_parts(host)]

    def _body_op_preview(self, host):
        """Le maillage de l'aperçu ; une répétition y met où sont ses
        copies, pour celles qu'on saute."""
        mesh = self._bodies_mesh(self._body_op_ghost(host))
        if self._body_op_spec(host)["op"] == "repeat":
            mesh["occurrences"] = self._instance_points(host)
        return mesh

    def _body_op_rows(self, entry):
        """Lignes d'arbre : ``body_op`` (le genre), ``op_state`` (les
        réglages) et ``copies`` (les corps nés d'elle)."""
        rows = []
        for host in self._body_op_hosts():
            spec = self._body_op_spec(host)
            if spec is None:
                continue
            item = entry(host)
            item["kind"] = self._body_op_kind(spec)
            item["body_op"] = spec["op"]
            item["op_state"] = self._body_op_state(host)
            born = self._body_pattern_copies(host).values()
            item["copies"] = [self._body_title(b) for b in born]
            item["rolled_back"] = self._is_rolled_back(host)
            touched = list(born) + list(self._body_op_parts(host).values())
            if any("Invalid" in (o.State or ()) for o in touched):
                item["error"] = True
            rows.append(item)
        return rows


def _is_flat(face):
    return type(face.Surface).__name__ == "Plane"


def _inside_of(face, shape, reach):
    """L'intérieur de la surface entière que porte ``face`` (cylindre,
    cône, sphère, tore), assez long pour ``shape`` ; None pour une autre."""
    import Part
    surface, kind = face.Surface, type(face.Surface).__name__
    if kind == "Sphere":
        return Part.makeSphere(surface.Radius, surface.Center)
    if kind == "Toroid":
        return Part.makeTorus(surface.MajorRadius, surface.MinorRadius,
                              surface.Center, surface.Axis)
    if kind == "Cylinder":
        axis = surface.Axis
        middle = surface.Center + axis * (
            shape.BoundBox.Center - surface.Center).dot(axis)
        return Part.makeCylinder(surface.Radius, 2 * reach,
                                 middle - axis * reach, axis)
    if kind == "Cone":
        # La nappe qui porte la face, depuis sa pointe.
        axis = surface.Axis
        if (face.CenterOfMass - surface.Apex).dot(axis) < 0:
            axis = axis * -1
        length = reach + (shape.BoundBox.Center - surface.Apex).Length
        return Part.makeCone(0, length * math.tan(abs(surface.SemiAngle)),
                             length, surface.Apex, axis)
    return None


def copy_key_of(host, key):
    """Repère d'un corps né d'une fonction (``bodypattern.copy_key``)."""
    from engine.bodypattern import copy_key
    return copy_key(host, *key)


def same_rank(old, new):
    """``forme -> forme`` : la face ou l'arête de ``new`` au rang qu'elle a
    dans ``old``. Un déplacement ou une échelle garde les rangs."""
    def carry(part):
        kind = part.ShapeType
        olds, news = ((old.Edges, new.Edges) if kind == "Edge"
                      else (old.Faces, new.Faces))
        names = match_pick((kind, part), old)
        if len(olds) != len(news) or not names:
            return part
        return news[split_sub(names[0])[1] - 1]
    return carry


def _stable_names(shape):
    """La forme à poser, avec des noms de faces et d'arêtes qui tiennent.

    FreeCAD 1.x renumérote ces noms quand une cote change en amont : un
    congé posé après l'étape perdait son arête. Sans noms, il la retrouve
    par son rang. Depuis la 26, les noms tiennent et valent mieux."""
    import FreeCAD as App
    return _plain(shape) if App.Version()[0] == "1" else shape


def _plain(shape):
    """La géométrie seule : les noms topologiques d'un autre document ne
    veulent rien dire dans celui-ci."""
    import Part
    out = Part.Shape()
    out.importBrepFromString(shape.exportBrepToString())
    return out
