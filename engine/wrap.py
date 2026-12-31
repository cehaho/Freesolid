"""Enroulement : une esquisse ou un texte enroulé sur une face
cylindrique, en relief ou en creux.

La forme se calcule dans ``engine/wrapgeom.py``. Elle se range dans une
fonction additive (relief) ou soustractive (creux) dont le moteur pose la
forme et l'outil, comme la nervure : une répétition ou une symétrie la
recopie comme un bossage ou un enlèvement. Elle se recalcule à chaque
reconstruction, depuis la fonction d'avant, sa face et son esquisse.

Une esquisse se pose sur un plan parallèle à l'axe : elle s'enroule du côté
où ce plan se trouve. Quand il contient l'axe, c'est le côté vers lequel il
regarde ; ``flip`` prend l'autre. Un texte se place par son angle autour de
l'axe et son décalage le long de lui, depuis le milieu de la face.

La face se suit par un lien caché (``PICK_PROP``, sans dépendance), qui
garde son nom topologique ; perdue, elle se retrouve au même cylindre. Les
imports FreeCAD restent dans les méthodes ; ``clean_wrap`` est testée en CI.
"""

import json

from engine.repeatpattern import TOOL_TYPES

#: Lien caché vers la face cylindrique, sur la fonction d'avant.
PICK_PROP = "FreeSolidWrapPick"
#: Le cylindre de cette face, en JSON : il la retrouve si son nom se perd.
SEAT_PROP = "FreeSolidWrapSeat"

#: Cote -> propriété de la fonction.
SIZES = {"depth": "FreeSolidWrapdepth", "size": "FreeSolidWrapsize",
         "angle": "FreeSolidWrapangle", "offset": "FreeSolidWrapoffset",
         "turn": "FreeSolidWrapturn"}
_DEFAULTS = {"depth": 1.0, "size": 8.0, "angle": 0.0, "offset": 0.0,
             "turn": 0.0}
_CHOICES = ("face", "sketch", "text", "font", "emboss", "flip")

LABELS = {True: "Enroulement en relief", False: "Enroulement en creux"}

#: Combien de calculs récents se gardent (aperçu puis OK, reconstruction
#: où rien n'a bougé avant la fonction).
_KEPT = 6


def clean_wrap(values, parse):
    """Les réglages de la création ou de ``set_params``, contrôlés ;
    ``ValueError`` avec le refus à afficher. ``parse`` lit un nombre
    tapé."""
    for key in values:
        if key not in SIZES and key not in _CHOICES:
            raise ValueError("propriété non éditable : {}".format(key))
    face = values.get("face")
    if type(face) is not int:
        raise ValueError("enroulement : cliquez une face cylindrique")
    text = str(values.get("text") or "")
    sketch = str(values.get("sketch") or "")
    if text and sketch:
        raise ValueError("enroulement : une esquisse ou un texte, pas les "
                         "deux")
    if not text.strip() and not sketch:
        raise ValueError("enroulement : choisissez une esquisse ou tapez un "
                         "texte")
    spec = {"face": face, "sketch": sketch, "text": text,
            "font": str(values.get("font") or ""),
            "emboss": bool(values.get("emboss", True)),
            "flip": bool(values.get("flip"))}
    for key, default in _DEFAULTS.items():
        value = values.get(key)
        if value is None:
            value = default
        elif isinstance(value, str):
            value = parse(value)
        if value is None or isinstance(value, bool):
            raise ValueError("enroulement : valeur invalide pour {}".format(
                key))
        spec[key] = float(value)
    if not spec["depth"] > 0:
        raise ValueError("enroulement : la profondeur doit être positive")
    if text and not spec["size"] > 0:
        raise ValueError("enroulement : la hauteur du texte doit être "
                         "positive")
    return spec


class WrapMixin:
    """Op : add_wrap ; sa réédition et son suivi."""

    #: ``[(pièce d'avant, dessin, description, (forme, outil) ou refus)]``.
    _wrap_results = None

    def add_wrap(self, face, sketch=None, text=None, depth=1.0, emboss=True,
                 flip=False, size=8.0, angle=0.0, offset=0.0, turn=0.0,
                 font=None):
        """Enrouler l'esquisse ``sketch`` ou ``text`` sur la face
        cylindrique ``face``, en relief (``emboss``) ou en creux.

        ``flip`` : l'esquisse va de l'autre côté du cylindre. D'un texte :
        ``size``, sa hauteur ; ``angle``, sa place autour de l'axe ;
        ``offset``, son décalage le long de l'axe ; ``turn``, sa rotation
        sur la face. Sans esquisse ni texte : la dernière esquisse libre."""
        tip = self._solid_tip("un enroulement demande un solide")
        if not sketch and not text:
            sketch = self._latest_sketch().Name
        spec = self._clean_wrap({
            "face": face, "sketch": sketch, "text": text, "depth": depth,
            "emboss": emboss, "flip": flip, "size": size, "angle": angle,
            "offset": offset, "turn": turn, "font": font})
        self._build_wrap(tip, spec)
        return self.get_tree()

    def _clean_wrap(self, values):
        from engine.kernel import KernelError, parse_user_number
        try:
            return clean_wrap(values, parse_user_number)
        except ValueError as exc:
            raise KernelError(str(exc))

    def _build_wrap(self, base, spec, instead=None):
        """La fonction, posée sur ``base`` après la barre du corps actif —
        à la place de ``instead``, si elle est donnée."""
        from engine.kernel import KernelError
        result, tool = self._wrap_parts(base.Shape, spec)
        body = self._require_body()
        doc = self._require_doc()
        owner = body.newObject(TOOL_TYPES[spec["emboss"]], "Wrap")
        owner.BaseFeature = base
        body.Tip = owner
        self._store_wrap(owner, base, spec)
        self._put_wrap(owner, result, tool)
        owner.Label = self._numbered(self._t(LABELS[spec["emboss"]]))
        if instead is not None:
            self._relink_chain(body, [instead], owner)
            doc.removeObject(instead.Name)
        try:
            self._recompute()
        except KernelError:
            if instead is None:
                self._drop_failed_feature(body, doc, owner, base)
                self._recompute()
            raise
        if spec["sketch"]:
            self._get_sketch(spec["sketch"]).Visibility = False
        return owner

    @staticmethod
    def _put_wrap(owner, result, tool):
        """Pose la forme, et l'outil dans le repère de la fonction."""
        owner.Shape = result
        tool = tool.copy()
        tool.Placement = owner.Placement.inverse().multiply(tool.Placement)
        owner.AddSubShape = tool

    def _store_wrap(self, owner, base, spec):
        """Range la description sur la fonction : les choix en JSON, chaque
        cote dans sa propriété, la face dans le lien suivi."""
        from engine.wrapgeom import cylinder_of
        self._stamp(owner, wrapspec=json.dumps(
            {key: spec[key] for key in _CHOICES if key != "face"}),
            **{"wrap" + key: float(spec[key]) for key in SIZES})
        if PICK_PROP not in owner.PropertiesList:
            owner.addProperty("App::PropertyLinkSubHidden", PICK_PROP,
                              "FreeSolid", "Face enroulée")
            owner.setEditorMode(PICK_PROP, 2)
        self._note_wrap_face(owner, base, spec["face"], cylinder_of(
            base.Shape.Faces[spec["face"]]))

    def _note_wrap_face(self, owner, base, face, seat):
        name = "Face{}".format(face + 1)
        link = getattr(owner, PICK_PROP, None)
        if not link or link[0] is not base or list(link[1]) != [name]:
            setattr(owner, PICK_PROP, (base, [name]))
        text = json.dumps(seat)
        if getattr(owner, SEAT_PROP, "") != text:
            self._stamp_text(owner, SEAT_PROP, text)

    # ---------- calcul ----------

    def _wrap_parts(self, shape, spec):
        """(pièce avec l'enroulement, matière ajoutée ou ôtée). Déjà fait
        sur la même pièce et le même dessin, il se reprend."""
        from engine.kernel import KernelError
        drawing = (self._get_sketch(spec["sketch"]).Shape
                   if spec["sketch"] else None)
        kept = self._wrap_results or []
        for base, drawn, words, result in kept:
            if words == spec and base.isSame(shape) and (
                    drawn is drawing or drawn is not None
                    and drawing is not None and drawn.isSame(drawing)):
                break
        else:
            try:
                result = self._wrapped(shape, spec, drawing)
            except (ValueError, KernelError) as exc:
                result = str(exc)
            self._wrap_results = [
                (shape, drawing, dict(spec), result)] + kept[:_KEPT - 1]
        if isinstance(result, str):
            raise KernelError(result)
        return result[0].copy(), result[1].copy()

    def _wrapped(self, shape, spec, drawing):
        from engine.wrapgeom import cylinder_of, wrap
        if not 0 <= spec["face"] < len(shape.Faces):
            raise ValueError("face inconnue : {}".format(spec["face"]))
        face = shape.Faces[spec["face"]]
        seat = cylinder_of(face)
        if seat is None:
            raise ValueError("enroulement : cliquez une face cylindrique")
        center, axis, radius, bore = seat
        if spec["sketch"]:
            faces, up, front = self._wrap_sketch(spec, drawing, center, axis)
        else:
            faces, up, front = self._wrap_text(spec, face, center, axis)
        try:
            tool = wrap(faces, center, up, front, radius, spec["depth"],
                        spec["emboss"], bore, bore and not spec["sketch"])
            result = (shape.fuse(tool) if spec["emboss"]
                      else shape.cut(tool))
        except ValueError:
            raise
        except Exception as exc:  # noqa: BLE001 — refus d'OCCT, sans mot
            raise ValueError("enroulement : le modeleur ne sait pas enrouler "
                             "ce dessin") from exc
        self._check_wrap(shape, result, tool, spec["emboss"])
        return _refined(result), tool

    @staticmethod
    def _check_wrap(before, after, tool, emboss):
        """Refuse un dessin à côté de la face, une pièce coupée en
        morceaux, ou un booléen qui a perdu de la matière."""
        gain = after.Volume - before.Volume
        if not emboss:
            gain = -gain
        slack = 1e-6 * max(before.Volume, 1.0)
        if len(after.Solids) > len(before.Solids):
            raise ValueError(
                "enroulement : le dessin déborde de la face" if emboss else
                "enroulement : le creux coupe la pièce en morceaux")
        if gain <= 1e-9 * max(before.Volume, 1.0):
            raise ValueError("enroulement : le dessin ne touche pas la face")
        if (not after.isValid() or gain > tool.Volume * (1 + 1e-3) + slack):
            raise ValueError("enroulement : le modeleur ne sait pas enrouler "
                             "ce dessin")

    def _wrap_sketch(self, spec, drawing, center, axis):
        """``(faces à plat, haut, devant)`` d'une esquisse : elle garde sa
        place dans la pièce, vue le long de la normale de son plan."""
        import FreeCAD as App
        import Part
        from engine.wrapgeom import cross
        sketch = self._get_sketch(spec["sketch"])
        if drawing is None or drawing.isNull() or not drawing.Edges:
            raise ValueError("enroulement : l'esquisse est vide")
        normal = sketch.Placement.Rotation.multVec(App.Vector(0, 0, 1))
        up, middle = App.Vector(*axis), App.Vector(*center)
        if abs(normal.dot(up)) > 1e-6:
            raise ValueError("enroulement : le plan de l'esquisse doit être "
                             "parallèle à l'axe du cylindre")
        away = (sketch.Placement.Base - middle).dot(normal)
        front = normal * -1 if away < -1e-6 else normal
        if spec["flip"]:
            front = front * -1
        front = front - up * front.dot(up)
        front.normalize()
        # x le long du tour, y le long de l'axe, z vers le dehors.
        frame = App.Placement(middle, App.Rotation(
            App.Vector(*cross(list(up), list(front))), up, front, "ZXY"))
        flat = drawing.copy()
        flat.Placement = App.Placement(
            App.Vector(0, 0, -(sketch.Placement.Base - middle).dot(front)),
            App.Rotation()).multiply(frame.inverse()).multiply(
                flat.Placement)
        try:
            wires = [Part.Wire(edges)
                     for edges in Part.sortEdges(flat.Edges)]
        except Exception:  # noqa: BLE001
            wires = []
        if not wires or not all(wire.isClosed() for wire in wires):
            raise ValueError("enroulement : l'esquisse doit avoir des "
                             "contours fermés")
        try:
            faces = Part.makeFace(wires, "Part::FaceMakerBullseye").Faces
        except Exception:  # noqa: BLE001
            faces = []
        if not faces or not all(face.isValid() for face in faces):
            raise ValueError("enroulement : les contours de l'esquisse se "
                             "croisent")
        return faces, list(up), list(front)

    def _wrap_text(self, spec, face, center, axis):
        """``(faces à plat, haut, devant)`` d'un texte, centré sur son
        angle."""
        import FreeCAD as App
        from engine.wrapgeom import middle_of, reference, turned
        up, front = reference(axis)
        angle, height = middle_of(face, center, up, front)
        flat = self._glyph_faces(spec["text"], spec["size"],
                                 spec["font"] or None)
        flat.rotate(App.Vector(0, 0, 0), App.Vector(0, 0, 1), spec["turn"])
        flat.translate(App.Vector(0, height + spec["offset"], 0))
        return flat.Faces, up, turned(front, up, angle + spec["angle"])

    # ---------- suivi ----------

    @staticmethod
    def _is_wrap(obj):
        return bool(getattr(obj, "FreeSolidWrapspec", ""))

    def _wrap_spec(self, owner, follow=False):
        """La description rangée sur ``owner``. ``follow`` : sa face, à son
        numéro d'aujourd'hui sur la fonction d'avant (-1 : disparue)."""
        spec = json.loads(owner.FreeSolidWrapspec)
        spec.update((key, float(getattr(owner, prop)))
                    for key, prop in SIZES.items())
        spec["face"] = self._wrap_face(owner) if follow else -1
        return spec

    def _wrap_face(self, owner):
        """La face enroulée, sur la fonction d'avant : son nom suivi, sinon
        une face du même cylindre ; -1 quand il n'y en a plus."""
        from engine.pickrepair import split_sub
        from engine.wrapgeom import cylinder_of
        base = owner.BaseFeature
        faces = base.Shape.Faces if base is not None else []
        seat = json.loads(getattr(owner, SEAT_PROP, "") or "null")

        def near(face, exact):
            found = cylinder_of(face)
            if found is None or seat is None or found[3] != seat[3]:
                return False
            return not exact or _same_cylinder(found, seat)
        link = getattr(owner, PICK_PROP, None)
        if link and link[0] is base and link[1]:
            pick = split_sub(str(link[1][0]))
            if (pick is not None and "?" not in str(link[1][0])
                    and 0 < pick[1] <= len(faces)
                    and near(faces[pick[1] - 1], False)):
                return pick[1] - 1
        return next((i for i, face in enumerate(faces) if near(face, True)),
                    -1)

    def _refresh_wrap(self, owner):
        """Recalcule l'enroulement ; vrai si sa forme a changé."""
        from engine.kernel import KernelError
        from engine.wrapgeom import cylinder_of
        base = getattr(owner, "BaseFeature", None)
        if (getattr(owner, "Suppressed", False) or base is None
                or getattr(base, "Shape", None) is None
                or base.Shape.isNull()):
            return False
        spec = self._wrap_spec(owner, follow=True)
        if spec["face"] < 0:
            raise KernelError("la face cylindrique a disparu")
        result, tool = self._wrap_parts(base.Shape, spec)
        self._note_wrap_face(owner, base, spec["face"],
                             cylinder_of(base.Shape.Faces[spec["face"]]))
        if not self._frozen_moved(owner.Shape, result):
            return False
        self._put_wrap(owner, result, tool)
        return True

    # ---------- arbre et réédition ----------

    def _wrap_state(self, owner):
        """Ligne d'arbre : les réglages, dans les mots de la création ; None
        pour une autre fonction."""
        if not self._is_wrap(owner):
            return None
        spec = self._wrap_spec(owner, follow=True)
        if spec["face"] < 0:
            spec["face"] = None
        spec.pop("font")
        return spec

    def _wrap_sketch_state(self, owner):
        """``{"sketch": nom}`` d'un enroulement d'esquisse, sinon None."""
        if not self._is_wrap(owner):
            return None
        name = json.loads(owner.FreeSolidWrapspec)["sketch"]
        return {"sketch": name} if name else None

    def _set_wrap_params(self, owner, values):
        """``set_params`` : ce qui n'est pas donné reste. Tout ou rien."""
        from engine.kernel import KernelError
        base = owner.BaseFeature
        if base is None:
            raise KernelError("enroulement incomplet — la forme est absente")
        old = self._wrap_spec(owner, follow=True)
        wanted = {**old, **values}
        # Une esquisse remplace le texte, et l'inverse.
        if values.get("sketch") and "text" not in values:
            wanted["text"] = ""
        if values.get("text") and "sketch" not in values:
            wanted["sketch"] = ""
        if wanted["face"] == -1:
            wanted["face"] = None
        spec = self._clean_wrap(wanted)
        if spec["emboss"] != old["emboss"]:
            return self._swap_wrap(owner, base, spec)
        result, tool = self._wrap_parts(base.Shape, spec)
        saved = (owner.Shape.copy(), owner.AddSubShape.copy())
        self._store_wrap(owner, base, spec)
        self._put_wrap(owner, result, tool)
        try:
            self._recompute()
        except KernelError:
            if old["face"] >= 0:
                self._store_wrap(owner, base, old)
            owner.Shape, owner.AddSubShape = saved
            try:
                self._recompute()
            except KernelError:
                pass  # l'erreur d'origine se dit
            raise
        for name, shown in ((old["sketch"], True), (spec["sketch"], False)):
            sketch = name and self._require_doc().getObject(name)
            if sketch and old["sketch"] != spec["sketch"]:
                sketch.Visibility = shown
        return self.get_tree()

    def _swap_wrap(self, owner, base, spec):
        """Du relief au creux, ou l'inverse : FreeCAD range l'un et l'autre
        dans deux types de fonctions, une neuve prend la place."""
        import re
        from engine.kernel import KernelError
        if self._repeating(owner):
            raise KernelError("« {} » est répété : supprimez la répétition "
                              "avant de changer relief et creux".format(
                                  owner.Label))
        default = self._t(LABELS[not spec["emboss"]])
        named = not re.fullmatch(re.escape(default) + r"\d*", owner.Label)
        self._replace_feature(owner, lambda: self._swapped_wrap(
            owner, base, spec))
        if not named:
            made = self._wrap_swapped
            made.Label = self._numbered(self._t(LABELS[spec["emboss"]]))
        return self.get_tree()

    def _swapped_wrap(self, owner, base, spec):
        self._wrap_swapped = self._build_wrap(base, spec, instead=owner)
        return self._wrap_swapped


def _same_cylinder(a, b):
    """Deux ``(centre, axe, rayon, alésage ?)`` : le même cylindre ?"""
    from engine.wrapgeom import cross, dot
    gap = [p - q for p, q in zip(a[0], b[0])]
    return (abs(a[2] - b[2]) < 1e-6 and abs(dot(a[1], b[1])) > 1 - 1e-9
            and dot(*[cross(gap, a[1])] * 2) < 1e-10)


def _refined(shape):
    """La forme sans les coutures entre faces d'un même support, si le
    nettoyage la laisse juste."""
    try:
        clean = shape.copy().removeSplitter()
        if (clean.isValid() and len(clean.Solids) == len(shape.Solids)
                and abs(clean.Volume - shape.Volume)
                <= 1e-7 * max(shape.Volume, 1.0)):
            return clean
    except Exception:  # noqa: BLE001 — la forme d'avant convient
        pass
    return shape
