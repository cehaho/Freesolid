"""Déplacer une face : décaler, glisser ou tourner des faces de la pièce,
leurs voisines se prolongeant. Surtout utile sur une pièce importée, qui n'a
pas de cotes à changer.

La forme se calcule dans ``engine/facemove.py`` ; elle se range dans
l'historique comme une suppression de face (``_commit_frozen``) et se
recalcule à chaque reconstruction. Les faces, et l'arête qui sert d'axe, se
suivent par un lien caché (``PICKS_PROP``, sans dépendance) : il garde leur
nom topologique quand la pièce change avant elles.

La description (``spec``) porte ``faces`` (numéros, base 0), ``mode`` et ses
réglages : ``distance`` ; ``dx``, ``dy``, ``dz`` ; ``angle`` avec ``axis``
(X, Y, Z, au milieu des faces) ou ``edge``. ``tangent`` : les faces raccordées
sans angle suivent. ``count`` : nombre de faces de la forme numérotée.

Le congé plein (``engine/roundface.py``) se range et se suit de la même
façon : son mode est ``round`` et ses faces sont en trois groupes. Pas
d'import FreeCAD au niveau du module.
"""

import json

#: Lien caché vers les faces choisies, puis l'arête de l'axe.
PICKS_PROP = "FreeSolidMovePicks"

MODES = ("offset", "translate", "rotate")
_SETTINGS = ("faces", "mode", "distance", "dx", "dy", "dz", "axis", "edge",
             "angle", "tangent")

#: Les groupes de faces d'un congé plein : un flanc, la face centrale,
#: l'autre flanc.
ROUND_GROUPS = ("side1", "center", "side2")

#: Combien de calculs récents se gardent : un aperçu puis OK, ou une
#: reconstruction où rien n'a bougé avant la fonction, ne recalculent pas.
_KEPT = 6


def clean_move(values):
    """Les réglages de la création ou de ``set_params`` en description ;
    ``ValueError`` avec le refus à afficher."""
    for key in values:
        if key not in _SETTINGS:
            raise ValueError("propriété non éditable : {}".format(key))
    raw = values.get("faces")
    if not isinstance(raw, (list, tuple)) or not raw:
        raise ValueError("cliquez les faces à déplacer")
    if any(type(face) is not int for face in raw):
        raise ValueError("cliquez les faces à déplacer")
    mode = values.get("mode") or "offset"
    if mode not in MODES:
        raise ValueError("mouvement inconnu : {}".format(mode))
    spec = {"faces": sorted(set(raw)), "mode": mode,
            "tangent": bool(values.get("tangent"))}
    if mode == "offset":
        spec["distance"] = _number(values.get("distance"))
        if not spec["distance"]:
            raise ValueError("la distance ne peut pas être nulle")
    elif mode == "translate":
        for key in ("dx", "dy", "dz"):
            spec[key] = _number(values.get(key))
        if not (spec["dx"] or spec["dy"] or spec["dz"]):
            raise ValueError("indiquez un déplacement")
    else:
        spec["angle"] = _number(values.get("angle"))
        if not spec["angle"] % 360:
            raise ValueError("l'angle ne peut pas être nul")
        if values.get("edge") is not None:
            if type(values["edge"]) is not int:
                raise ValueError("choisissez une arête droite ou circulaire")
            spec["edge"] = values["edge"]
        else:
            axis = str(values.get("axis") or "Z").upper()
            if axis not in ("X", "Y", "Z"):
                raise ValueError("axe inconnu : {}".format(axis))
            spec["axis"] = axis
    return spec


def _number(value):
    """Un nombre tapé (« 6,5 » ou 6.5) ; vide vaut 0."""
    from engine.kernel import parse_user_number
    if value is None or value == "":
        return 0.0
    if isinstance(value, str):
        value = parse_user_number(value)
    if value is None or isinstance(value, bool):
        raise ValueError("déplacer une face : des valeurs numériques, pas "
                         "d'équation")
    return float(value)


class MoveFaceMixin:
    """Op : add_move_face ; sa réédition et son suivi."""

    #: ``[(forme de départ, description, (forme, étapes) ou refus)]``.
    _move_results = None

    def add_move_face(self, faces, mode="offset", distance=None, dx=None,
                      dy=None, dz=None, axis=None, edge=None, angle=None,
                      tangent=False):
        """Déplacer des faces du solide : ``offset`` (``distance``, positive
        vers l'extérieur), ``translate`` (``dx``, ``dy``, ``dz``) ou
        ``rotate`` (``angle`` autour de ``axis`` ou de ``edge``)."""
        tip = self._solid_tip("déplacer une face demande un solide")
        spec = self._move_spec(tip.Shape, {
            "faces": faces, "mode": mode, "distance": distance, "dx": dx,
            "dy": dy, "dz": dz, "axis": axis, "edge": edge, "angle": angle,
            "tangent": tangent})
        return self._add_moved(tip, spec, "Déplacer la face")

    def _add_moved(self, tip, spec, label):
        """Range dans l'historique la fonction que décrit ``spec``."""
        from engine.kernel import KernelError
        text = json.dumps(spec)
        stamps = {"movebase": tip.Name, "move": text}
        result = self._frozen_result(stamps, tip.Shape)
        self._refuse_unmoved(tip.Shape, result)
        body = self._require_body()
        plan = self._move_plan(tip.Shape, text)
        for steps in ([plan, None] if plan else [None]):
            try:
                self._commit_frozen(tip, result, stamps, label,
                                    {"movespec": text}, plan=steps)
                break
            except KernelError:
                if steps is None:
                    raise
        for _, frozen in self._frozen_steps(body.Tip):
            self._set_move_picks(frozen, tip, spec)
        return self.get_tree()

    @staticmethod
    def _move_spec(shape, values):
        """La description contrôlée sur la forme qu'elle numérote."""
        from engine.kernel import KernelError
        try:
            spec = clean_move(values)
        except ValueError as exc:
            raise KernelError(str(exc))
        for face in spec["faces"]:
            if not 0 <= face < len(shape.Faces):
                raise KernelError("face inconnue : {}".format(face))
        if "edge" in spec:
            _edge_axis(shape, spec["edge"])
        spec["count"] = len(shape.Faces)
        return spec

    @staticmethod
    def _refuse_unmoved(before, after):
        """Un déplacement sans effet ne laisse pas de fonction vide."""
        from engine.kernel import KernelError
        if (len(before.Faces) == len(after.Faces)
                and abs(before.Volume - after.Volume)
                < 1e-9 * max(before.Volume, 1.0)
                and all((a.Point - b.Point).Length < 1e-7 for a, b
                        in zip(before.Vertexes, after.Vertexes))
                and abs(before.Area - after.Area) < 1e-7 * before.Area):
            raise KernelError("cette face glisse sur elle-même — la pièce ne "
                              "change pas")

    # ---------- calcul ----------

    def _faces_moved(self, shape, text):
        """La forme de la pièce, ses faces déplacées."""
        return self._moved(shape, text)[0].copy()

    def _move_plan(self, shape, text):
        """Ce qu'il suffit d'ajouter ou d'ôter : ``[(opération, forme)]``,
        ou None (la forme entière sert alors)."""
        steps = self._moved(shape, text)[1]
        return steps and [(kind, tool.copy()) for kind, tool in steps]

    def _move_step(self, frozen, shape, text):
        """À la reconstruction, la forme que ``frozen`` porte dans
        l'historique ; son booléen suit l'opération voulue."""
        from engine.kernel import KernelError
        owner = self._frozen_owner(frozen)
        result = self._faces_moved(shape, text)
        if owner is None:
            return result
        steps = self._frozen_steps(owner)
        plan = self._move_plan(shape, text)
        if plan is None or len(plan) != len(steps):
            if len(steps) == 2:
                plan = [("Fuse", result), ("Common", result)]
            else:
                least = 1e-6 * max(shape.Volume, 1.0)
                lost = shape.cut(result).Volume >= least
                if lost and result.cut(shape).Volume >= least:
                    raise KernelError("la pièce a trop changé pour ce "
                                      "déplacement — rééditez-le")
                plan = [("Common" if lost else "Fuse", result)]
        for (boolean, held), (kind, tool) in zip(steps, plan):
            if held is frozen:
                if boolean.Type != kind:
                    boolean.Type = kind
                return tool
        return result

    def _moved(self, shape, text):
        """Le calcul ; déjà fait sur la même forme, il se reprend (une
        grosse pièce importée demande des secondes)."""
        from engine.facemove import move_faces
        from engine.fullround import full_round
        from engine.kernel import KernelError
        kept = self._move_results or []
        for base, words, result in kept:
            if words == text and base.isSame(shape):
                if isinstance(result, str):
                    raise KernelError(result)
                return result
        spec = json.loads(text)
        try:
            rounded = spec["mode"] == "round"
            for key in _groups(spec):
                for face in spec[key]:
                    if not 0 <= face < len(shape.Faces):
                        raise ValueError(
                            "une face du congé plein a disparu" if rounded
                            else "une face à déplacer a disparu")
            if rounded:
                result = full_round(shape, *(spec[key]
                                             for key in ROUND_GROUPS))
            else:
                result = move_faces(shape, spec["faces"],
                                    _motion(shape, spec), spec["tangent"])
        except ValueError as exc:
            result = str(exc)
        except KernelError as exc:
            result = str(exc)
        self._move_results = [(shape, text, result)] + kept[:_KEPT - 1]
        if isinstance(result, str):
            raise KernelError(result)
        return result

    # ---------- suivi des faces ----------

    @staticmethod
    def _set_move_picks(frozen, base, spec):
        """Range le lien suivi : les faces, puis l'arête de l'axe."""
        if PICKS_PROP not in frozen.PropertiesList:
            frozen.addProperty("App::PropertyLinkSubHidden", PICKS_PROP,
                               "FreeSolid", "Faces déplacées")
            frozen.setEditorMode(PICKS_PROP, 2)
        setattr(frozen, PICKS_PROP, (base, _subs(spec)))

    def _followed_move(self, frozen, base):
        """La description, ses numéros remis à jour d'après le lien quand la
        pièce a changé avant la fonction."""
        from engine.pickrepair import split_sub
        text = frozen.FreeSolidMove
        spec = json.loads(text)
        link = getattr(frozen, PICKS_PROP, None)
        if not link or link[0] is not base:
            return text
        subs = link[1]
        subs = [subs] if isinstance(subs, str) else list(subs or ())
        wanted = _subs(spec)
        if len(subs) != len(wanted) or subs == wanted:
            return text
        numbers = []
        for name, old in zip(subs, wanted):
            pick = split_sub(str(name))
            lost = pick is None or "?" in str(name)
            if lost and len(base.Shape.Faces) != spec.get("count"):
                # Son nom n'existe plus et la pièce n'a plus les mêmes
                # faces : la fonction le dit, plutôt que d'en bouger une
                # autre.
                numbers.append(-1)
                continue
            numbers.append((split_sub(old) if lost else pick)[1] - 1)
        rest = iter(numbers)
        for key in _groups(spec):
            spec[key] = sorted({next(rest) for _ in spec[key]})
        if "edge" in spec:
            spec["edge"] = numbers[-1]
        if -1 in numbers:
            return json.dumps(spec)
        spec["count"] = len(base.Shape.Faces)
        moved = json.dumps(spec)
        if moved != text:
            frozen.FreeSolidMove = moved
        return moved

    def _rebased_move(self, frozen, old, new):
        """Une fonction s'est glissée avant celle-ci : ses faces et son arête
        se retrouvent sur ``new`` par leur géométrie."""
        from engine.surfacefeat.solide import _same_face
        spec = json.loads(self._followed_move(frozen, old))
        before = getattr(old, "Shape", None)
        after = new.Shape
        for key in _groups(spec):
            spec[key] = sorted({_same_face(before, after, f)
                                for f in spec[key]})
        if "edge" in spec:
            spec["edge"] = _same_edge(before, after, spec["edge"])
        spec["count"] = len(after.Faces)
        return spec

    # ---------- arbre et réédition ----------

    def _move_face_state(self, owner):
        """Ligne d'arbre d'un déplacement ou d'un congé plein : les réglages,
        dans les mots de la création ; None pour une autre fonction."""
        if not getattr(owner, "FreeSolidMovespec", ""):
            return None
        frozen = self._frozen_steps(owner)[-1][1]
        if frozen is None:
            return None
        base = self._require_doc().getObject(frozen.FreeSolidMovebase)
        spec = json.loads(self._followed_move(frozen, base)
                          if base is not None else frozen.FreeSolidMove)
        spec.pop("count", None)
        for key in _groups(spec):
            spec[key] = [f for f in spec[key] if f >= 0]
        if spec.get("edge", 0) < 0:
            spec.pop("edge")
        return spec

    def _set_move_face_params(self, owner, values):
        """``set_params`` : les réglages de la création, au complet ou en
        partie, lus sur la pièce au rang de la fonction. Tout ou rien."""
        from engine.kernel import KernelError
        frozen = self._frozen_steps(owner)[-1][1]
        base = self._require_doc().getObject(
            getattr(frozen, "FreeSolidMovebase", ""))
        if base is None:
            raise KernelError("déplacement incomplet — la forme est absente")
        state = self._move_face_state(owner)
        rounded = state["mode"] == "round"
        wanted = {**state, **values}
        if "axis" in values and "edge" not in values:
            wanted.pop("edge", None)
        spec = (self._round_spec if rounded else self._move_spec)(
            base.Shape, wanted)
        text = json.dumps(spec)
        stamps = {"movebase": base.Name, "move": text}
        result = self._frozen_result(stamps, base.Shape)
        self._refuse_unmoved(base.Shape, result)
        self._replace_frozen(owner, base.Shape, result, stamps,
                             {"movespec": text},
                             "Congé plein" if rounded else "Déplacer la face",
                             lambda shape: self._set_move_picks(shape, base,
                                                                spec),
                             self._move_plan(base.Shape, text))
        return self.get_tree()


def _groups(spec):
    """Les listes de faces d'une description."""
    return ROUND_GROUPS if spec["mode"] == "round" else ("faces",)


def _subs(spec):
    """Les noms suivis d'une description : ses faces, puis son arête."""
    return ["Face{}".format(f + 1) for key in _groups(spec)
            for f in spec[key]] + (
        ["Edge{}".format(spec["edge"] + 1)] if "edge" in spec else [])


def _edge_axis(shape, index):
    """(point, direction) d'une arête droite, ou l'axe d'une arête ronde."""
    from engine.kernel import KernelError
    if not 0 <= index < len(shape.Edges):
        raise KernelError("arête inconnue : {}".format(index))
    curve = shape.Edges[index].Curve
    kind = type(curve).__name__
    if kind in ("Line", "LineSegment"):
        first, last = shape.Edges[index].Vertexes[0], (
            shape.Edges[index].Vertexes[-1])
        return first.Point, last.Point - first.Point
    if kind in ("Circle", "ArcOfCircle"):
        return curve.Center, curve.Axis
    raise KernelError("choisissez une arête droite ou circulaire")


def _motion(shape, spec):
    """Le mouvement de ``facemove``, dans le repère de la forme."""
    if spec["mode"] == "offset":
        return {"kind": "offset", "distance": spec["distance"]}
    if spec["mode"] == "translate":
        return {"kind": "translate",
                "vector": [spec["dx"], spec["dy"], spec["dz"]]}
    if "edge" in spec:
        point, axis = _edge_axis(shape, spec["edge"])
        base, axis = list(point), list(axis)
    else:
        axis = {"X": [1, 0, 0], "Y": [0, 1, 0], "Z": [0, 0, 1]}[spec["axis"]]
        bound = shape.Faces[spec["faces"][0]].BoundBox
        for face in spec["faces"][1:]:
            bound = bound.united(shape.Faces[face].BoundBox)
        base = list(bound.Center)
    return {"kind": "rotate", "base": base, "axis": axis,
            "angle": spec["angle"]}


def _same_edge(before, after, index):
    """Le numéro sur ``after`` de l'arête ``index`` de ``before`` : même
    milieu, même longueur ; ``index`` si elle n'y est plus."""
    try:
        edge = before.Edges[index]
    except (AttributeError, IndexError):
        return index
    for i, other in enumerate(after.Edges):
        if (abs(other.Length - edge.Length) < 1e-6
                and (other.CenterOfMass - edge.CenterOfMass).Length < 1e-6):
            return i
    return index
