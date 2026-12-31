"""Équations et configurations des réglages sans propriété FreeCAD.

Une cote qui est une vraie propriété (``Length``, ``Radius``…) prend une
équation avec ``setExpression`` (equations.py). Le décalage d'un plan, une
échelle, le rayon d'une arête d'un congé, la taille d'un texte sont rangés
dans une description (JSON, tampon, placement) : ce module leur donne la
même chose, sans que la fonction le sache.

Chaque réglage a un chemin, dans les mots de ``set_params`` : ``offset``,
``distances.0``, ``radii.e3.radius`` (l'arête 3), ``radii.f2.radius`` (la
face 2). ``_KINDS`` dit, par genre de fonction, quels chemins sont des
nombres et comment lire l'état. L'équation se range sur la fonction
(``FreeSolidEquations``, JSON ``{chemin: texte}``). ``set_params``
l'évalue et ne donne qu'un nombre au code de la fonction ; à chaque
reconstruction, ``_drive`` la réévalue et, si la valeur a changé, repasse
par ce même code. Une configuration dépose de même des nombres voulus
(``FreeSolidWanted``) : ils attendent là si la fonction est désactivée ou
sous la barre de retour.

Pas d'import FreeCAD ; les fonctions du module sont testées en CI.
"""

import copy
import json
import math
import re

EQUATIONS_PROP = "FreeSolidEquations"
WANTED_PROP = "FreeSolidWanted"

#: Ce qu'une réécriture arrondit (les descriptions gardent 6 à 9 chiffres).
_CLOSE = 1e-6


# -- chemins ----------------------------------------------------------------

def element_id(item):
    """``e3`` / ``f2`` d'un élément ``{"edge": 3, …}``, ou None."""
    if isinstance(item, dict):
        for key in ("edge", "face"):
            if type(item.get(key)) is int:
                return key[0] + str(item[key])
    return None


def walk(value, path=""):
    """``(chemin, contenant, clé, feuille)`` de chaque feuille de
    ``value`` : une liste compte ses lignes, ou nomme ses éléments."""
    if isinstance(value, dict):
        items = [(key, str(key)) for key in value]
    elif isinstance(value, list):
        items = [(i, element_id(item) or str(i))
                 for i, item in enumerate(value)]
    else:
        return
    for key, name in items:
        here = "{}.{}".format(path, name) if path else name
        if isinstance(value[key], (dict, list)):
            yield from walk(value[key], here)
        else:
            yield here, value, key, value[key]


def under(path, key):
    """``path`` est-il ``key``, ou rangé dessous ?"""
    return path == key or path.startswith(key + ".")


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def close(a, b):
    return abs(a - b) <= max(_CLOSE, 1e-9 * abs(a))


def plain_copy(value):
    """Copie en listes et dictionnaires (un tuple devient une liste)."""
    if isinstance(value, dict):
        return {key: plain_copy(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain_copy(item) for item in value]
    return copy.copy(value)


def fill_elements(state, paths):
    """Ajoute à ``state`` les éléments de ``paths`` qui ont la valeur
    commune : un congé, une coque ne les relèvent pas, une équation ou une
    configuration les nomme."""
    for path in sorted(paths):
        parts = path.split(".")
        if len(parts) != 3 or parts[0] not in ("radii", "thicknesses"):
            continue
        name, element, leaf = parts
        one = leaf.rstrip("2")
        kind = {"e": "edge", "f": "face"}.get(element[:1])
        if name not in state or kind is None or not element[1:].isdigit():
            continue
        number = int(element[1:])
        if number not in state.get("_elements", ()):
            continue
        found = next((item for item in state[name]
                      if item.get(kind) == number), None)
        if found is None:
            found = {kind: number, one: state[one]}
            state[name].append(found)
        if leaf != one:
            found.setdefault(leaf, found[one])


def complete(snapshot, others):
    """Un relevé de configuration, complété des éléments que ``others``
    seuls nomment : celui qui n'y a pas sa valeur a la valeur commune."""
    out = dict(snapshot)
    names = {key for other in others for key in other} - set(snapshot)
    for key in sorted(names):
        found = re.fullmatch(
            r"(set:[^.]+)\.(radii|thicknesses)\.([ef]\d+)\.([a-z]+)2?", key)
        if not found:
            continue
        owner, table, element, leaf = found.groups()
        for source in ("{}.{}.{}.{}".format(owner, table, element, leaf),
                       "{}.{}".format(owner, leaf)):
            if source in snapshot:
                out[key] = snapshot[source]
                break
    return out


# -- genres -----------------------------------------------------------------
# Une ligne : (nom, à qui, état lu, chemins des nombres). ``k`` est le noyau.

def _pick(source, *keys):
    return {key: source[key] for key in keys if source.get(key) is not None}


def _reference(k, obj):
    try:
        spec = k._reference_spec(obj) or {}
    except Exception:  # noqa: BLE001 - un appui disparu se dit ailleurs
        return {}
    return _pick(spec, "offset", "angle", "at", "point")


def _text(k, obj):
    return {"size": obj.FreeSolidTextSize, "depth": obj.FreeSolidTextDepth,
            "x": obj.FreeSolidTextX, "y": obj.FreeSolidTextY}


def _distances(k, obj):
    from engine.vertexchamfer import parse_spec
    return {"distances": parse_spec(obj.FreeSolidVchamferspec)[1]}


def _move(k, obj):
    return _pick(k._move_face_state(obj) or {},
                 "distance", "dx", "dy", "dz", "angle")


def _rib(k, obj):
    return _pick(k._rib_state(obj) or {}, "thickness")


def _wrap(k, obj):
    # Les cotes d'un texte seulement quand il y en a un.
    spec = k._wrap_spec(obj)
    return _pick(spec, "depth", *(
        ("size", "angle", "offset", "turn") if spec["text"] else ()))


def _fillet(k, obj):
    state = k._multi_fillet_state(obj) or {}
    return {**_pick(state, "radius", "radii"),
            "_elements": state.get("edges", ())}


def _shell(k, obj):
    state = k._multi_shell_state(obj) or {}
    opened = set(state.get("faces", ()))
    base = k._frozen_steps(obj)[0][0].BaseFeature
    shape = getattr(base, "Shape", None)
    count = 0 if shape is None or shape.isNull() else len(shape.Faces)
    return {**_pick(state, "thickness", "thicknesses"),
            "_elements": [i for i in range(count) if i not in opened]}


def _nothing(k, obj):
    return {}


def _pattern(k, obj):
    state = (k._table_pattern_state(obj) or k._curve_pattern_state(obj)
             or k._fill_pattern_state(obj) or {})
    return _pick(state, "offsets", "count", "spacing", "margin")


def _body_op(k, obj):
    spec = k._body_op_spec(obj) or {}
    if spec.get("op") == "scale":
        return _pick(spec, *(("factor",) if spec.get("fx") is None
                             else ("fx", "fy", "fz")))
    if spec.get("op") == "insert":
        return _pick(spec, "x", "y", "z")
    if spec.get("op") == "repeat":
        return _pick(k._repeat_state(spec),
                     "offsets", "count", "spacing", "margin")
    if spec.get("op") != "move":
        return {}
    turned = spec.get("mode") == "rotate"
    return _pick(spec, "copies",
                 *(("angle",) if turned else ("dx", "dy", "dz")))


def _thin(k, obj):
    thin = k._thin_spec(obj)
    if thin is None:
        return {}
    state = {"thinT": thin["thickness"]}
    if thin["type"] == "deux":
        state["thinT2"] = thin["thickness2"]
    if thin["caps"] > 0:
        state["thinCapT"] = thin["caps"]
    return state


def _extrude(k, obj):
    state = k._extrude_state(obj)
    if state is None:
        return _thin(k, obj)
    caps = (k._thin_spec(obj) or {}).get("caps") or 0
    out = {} if caps else {"taper": state["taper"]}
    if state.get("cond2") and not caps:
        out["taper2"] = state["taper2"]
    if state.get("cond") == "face":
        out["offset"] = state["offset"]
    if state.get("start") == "distance":
        out["start_offset"] = state["start_offset"]
    return {**out, **_thin(k, obj)}


def _revolution(k, obj):
    from engine.revolvesides import has_second_angle
    return {**({"angle2": k._prop_float(obj, "Angle2")}
               if has_second_angle(obj) else {}), **_thin(k, obj)}


def _linear(k, obj):
    count = int(getattr(obj, "Occurrences2", 1) or 1)
    if count < 2:
        return {}
    length = (float(getattr(obj, "FreeSolidPitch2", 0) or 0)
              or k._prop_float(obj, "Length2"))
    return {"count2": count, "length2": length}


def _surface(k, obj):
    spec = k._surface_spec(obj) or {}
    if spec.get("kind") not in ("extend", "fillet", "mid", "freeform"):
        return {}
    return _pick(spec, "distance", "radius", "thickness", "pushes")


def _cut(k, obj):
    return _pick(k._surface_cut_spec(obj) or {}, "thickness")


def _stamp(name):
    return lambda k, obj: bool(getattr(obj, name, ""))


def _type(*names):
    return lambda k, obj: obj.TypeId in names


def _prop(name):
    return lambda k, obj: name in obj.PropertiesList


_THIN = ("thinT", "thinT2", "thinCapT")

#: L'ordre est celui de l'aiguillage de ``set_params``.
_KINDS = (
    ("body_op", _prop("FreeSolidBodyOp"), _body_op,
     ("dx", "dy", "dz", "angle", "copies", "factor", "fx", "fy", "fz",
      "x", "y", "z", r"offsets\.\d+\.\d+", "count", "spacing", "margin")),
    ("reference", lambda k, obj: k._is_reference(obj), _reference,
     ("offset", "angle", "at", r"point\.\d+")),
    ("text", _prop("FreeSolidTextString"), _text,
     ("size", "depth", "x", "y")),
    ("pattern", _stamp("FreeSolidSpatspec"), _pattern,
     (r"offsets\.\d+\.\d+", "count", "spacing", "margin")),
    ("move_face", _stamp("FreeSolidMovespec"), _move,
     ("distance", "dx", "dy", "dz", "angle")),
    ("rib", _stamp("FreeSolidRibspec"), _rib, ("thickness",)),
    ("wrap", _stamp("FreeSolidWrapspec"), _wrap,
     ("depth", "size", "angle", "offset", "turn")),
    ("vertex_chamfer", _stamp("FreeSolidVchamferspec"), _distances,
     (r"distances\.\d+",)),
    ("fillet", _prop("FreeSolidMultifillet"), _fillet,
     ("radius", r"radii\.[ef]\d+\.radius2?")),
    ("plain_fillet", _type("PartDesign::Fillet"), _nothing,
     (r"radii\.[ef]\d+\.radius2?",)),
    ("shell", _prop("FreeSolidMultishell"), _shell,
     ("thickness", r"thicknesses\.f\d+\.thickness")),
    ("plain_shell", _type("PartDesign::Thickness"), _nothing,
     (r"thicknesses\.f\d+\.thickness",)),
    ("surface_cut", _stamp("FreeSolidCutsurface"), _cut, ("thickness",)),
    ("extrude", _type("PartDesign::Pad", "PartDesign::Pocket"), _extrude,
     ("taper", "taper2", "offset", "start_offset") + _THIN),
    ("revolution", _type("PartDesign::Revolution", "PartDesign::Groove"),
     _revolution, ("angle2",) + _THIN),
    ("linear", _type("PartDesign::LinearPattern"), _linear,
     ("count2", "length2")),
    ("surface", lambda k, obj: k._surface_pick_kind(obj) in (
        "extend", "fillet", "mid", "freeform"), _surface,
     ("distance", "radius", "thickness", r"pushes\.\d+\.3")),
)

#: Nombres entiers : une équation y perd ses décimales.
_WHOLE = frozenset({"count", "count2", "copies"})

#: Réglages secondaires : à zéro et sans équation, ni la liste des cotes ni
#: le tableau des configurations ne les montrent.
_QUIET = {
    "extrude": {"taper", "taper2", "offset"}, "reference": {"angle"},
    "text": {"x", "y"}, "move_face": {"dx", "dy", "dz"},
    "wrap": {"angle", "offset", "turn"},
    "body_op": {"dx", "dy", "dz", "x", "y", "z", "copies", "margin"},
    "pattern": {"margin"},
}

#: Le congé, la coque ordinaires qui deviennent « à plusieurs » : le mot de
#: la valeur commune, celui des éléments, la propriété.
_SPLITS = {"plain_fillet": ("radius", "radii", "Radius"),
           "plain_shell": ("thickness", "thicknesses", "Value")}


def matches(patterns, path):
    return any(re.fullmatch(pattern, path) for pattern in patterns)


def is_quiet(kind, path, value):
    """Un réglage à zéro qui n'a pas à encombrer les listes."""
    if kind == "pattern" and path.startswith("offsets."):
        return abs(value) < 1e-9
    return path in _QUIET.get(kind, ()) and abs(value) < 1e-9


class DrivenMixin:
    """Équations rangées sur la fonction, valeurs voulues d'une
    configuration."""

    #: La fonction que ``_drive`` réécrit : la reconstruction ne refuse
    #: alors que pour elle, et l'arbre ne se relit pas.
    _driving = None
    #: Celle que ``set_params`` réédite : ``_drive`` la laisse tranquille.
    _driven_hold = None
    #: Le congé ou la coque qui a pris la place de la fonction rééditée.
    _driven_heir = None
    #: Éléments (``e3``, ``f2``) qui gardent leur valeur à eux, même égale à
    #: la commune : une équation les pilote.
    _kept_apart = frozenset()

    # ---------- lecture ----------

    def _setting_kind(self, obj):
        """Le genre (ligne de ``_KINDS``) d'une fonction, ou None."""
        return next((row for row in _KINDS if row[1](self, obj)), None)

    @staticmethod
    def _setting_table(obj, prop=EQUATIONS_PROP):
        """``{chemin: équation}`` (ou nombre voulu) rangé sur ``obj``."""
        try:
            table = json.loads(getattr(obj, prop, "") or "{}")
        except (TypeError, ValueError):
            return {}
        return table if isinstance(table, dict) else {}

    @staticmethod
    def _store_settings(obj, table, prop=EQUATIONS_PROP):
        if prop not in obj.PropertiesList:
            if not table:
                return
            obj.addProperty("App::PropertyString", prop, "FreeSolid",
                            "Réglages pilotés")
            obj.setEditorMode(prop, 2)
        text = json.dumps(table, sort_keys=True) if table else ""
        if getattr(obj, prop) != text:
            setattr(obj, prop, text)

    def _settings(self, obj, named=()):
        """``(genre, état, {chemin: nombre})`` d'une fonction ; ``named`` :
        des chemins d'éléments à montrer même à la valeur commune."""
        row = self._setting_kind(obj)
        if row is None:
            return None, {}, {}
        kind, _, read, patterns = row
        state = plain_copy(read(self, obj))
        fill_elements(state, set(named) | set(self._setting_table(obj)))
        state.pop("_elements", None)
        numbers = {path: float(value) for path, _, _, value in walk(state)
                   if is_number(value) and matches(patterns, path)}
        return kind, state, numbers

    def _setting_value(self, obj, text):
        """La valeur d'une équation, sur ``obj``."""
        from engine.kernel import KernelError, _explain
        try:
            value = obj.evalExpression(text)
        except Exception as exc:  # noqa: BLE001
            raise KernelError("équation « {} » : {}".format(
                text, _explain(exc)))
        value = getattr(value, "Value", value)
        if not is_number(value) or not math.isfinite(value):
            raise KernelError(
                "équation « {} » : elle ne donne pas un nombre".format(text))
        return float(value)

    def _setting_number(self, obj, path, text):
        value = self._setting_value(obj, text)
        if path.rsplit(".", 1)[-1] in _WHOLE:
            return int(math.floor(value + 1e-9))
        return value

    # ---------- réédition ----------

    def set_params(self, feature, values):
        """``_set_params`` (equations.py), où tout nombre peut être une
        équation : elle est évaluée ici, rangée sur la fonction, et sa
        valeur seule passe. Une clé peut aussi être un chemin
        (``radii.e3.radius``), celui de ``get_params``."""
        doc = self._require_doc()
        obj = doc.getObject(feature)
        if obj is None or not isinstance(values, dict) or self._driving:
            return self._set_params(feature, values)
        row = self._setting_kind(obj)
        if row is None:
            return self._set_params(feature, values)
        plain, table, later = self._split_equations(obj, row, values)
        before = self._setting_table(obj)
        paths = self._followed_paths(obj, row[0], table, plain)
        self._driven_heir = None
        with self._holding(obj, table):
            tree = self._set_params(feature, plain)
        owner = doc.getObject(self._driven_heir or feature)
        if owner is None or not (table or before or later
                                 or self._setting_table(owner, WANTED_PROP)):
            return tree
        if later:
            # Le reste de l'équation d'une cote FreeCAD, après les nombres.
            with self._holding(owner, table):
                self._set_params(owner.Name, later)
        table = {new: text for path, text in table.items()
                 for new in paths.get(path, (path,))}
        numbers = self._settings(owner, table)[2]
        self._store_settings(owner, {path: text for path, text
                                     in table.items() if path in numbers})
        self._store_settings(owner, {}, WANTED_PROP)
        if self._drive():
            # Une équation qui lit une cote qu'on vient de changer.
            self._recompute()
        failure = self._driven_failures.get(owner.Name)
        if failure:
            from engine.kernel import KernelError
            raise KernelError(failure)
        return self.get_tree()

    def _holding(self, obj, table):
        """Le temps d'une réédition : ``_drive`` ne touche pas ``obj``, et
        ses éléments pilotés restent distincts."""
        from contextlib import contextmanager

        @contextmanager
        def held():
            was = self._driven_hold, self._kept_apart
            self._driven_hold = obj.Name
            self._kept_apart = frozenset(
                path.split(".")[1] for path in table if path.count(".") == 2)
            try:
                yield
            finally:
                self._driven_hold, self._kept_apart = was
        return held()

    def _split_equations(self, obj, row, values):
        """``(valeurs en nombres, {chemin: équation}, reste)`` : les textes
        de ``values`` aux chemins d'un nombre sont évalués."""
        from engine.kernel import KernelError, parse_user_number
        kind, _, _, patterns = row
        table = self._setting_table(obj)
        _, state, numbers = self._settings(obj)
        plain, later = {}, {}

        def settle(path, holder, key, text):
            """Pose la valeur de ``text`` et retient son équation."""
            number = parse_user_number(text)
            if number is None:
                text = self._user_expression(text.strip())
                table[path] = text
                number = self._setting_number(obj, path, text)
            holder[key] = number

        for key, value in values.items():
            if "." in str(key):
                continue
            for path in [p for p in table if under(p, key) or (
                    key == "thin" and p in _THIN)]:
                del table[path]
            plain[key] = value = plain_copy(value)
            if isinstance(value, str):
                if value.strip() and matches(patterns, key):
                    settle(key, plain, key, value)
                continue
            for path, holder, name, leaf in list(walk(value, key)):
                path = path[5:] if path.startswith("thin.") else path
                if (isinstance(leaf, str) and leaf.strip()
                        and matches(patterns, path)):
                    settle(path, holder, name, leaf)
        for path, value in values.items():
            if "." not in str(path):
                continue
            top = path.split(".")[0]
            if path not in numbers or not (isinstance(value, str)
                                           or is_number(value)):
                raise KernelError("propriété non éditable : {}".format(path))
            table.pop(path, None)
            if top not in plain:
                plain[top] = state[top]
            for here, holder, name, _ in list(walk(plain, "")):
                if here == path:
                    if isinstance(value, str):
                        settle(path, holder, name, value)
                    else:
                        holder[name] = value
        self._pair_elements(kind, state, plain, table)
        if kind in _SPLITS:
            self._split_common(obj, kind, plain, table, settle)
        if (kind == "revolution" and plain.get("angle2")
                and isinstance(plain.get("angle"), str)
                and parse_user_number(plain["angle"]) is None):
            # Les deux angles se vérifient ensemble, en nombres.
            later["angle"] = plain["angle"]
            plain["angle"] = self._setting_value(
                obj, self._user_expression(plain["angle"].strip()))
        return plain, table, later

    @staticmethod
    def _pair_elements(kind, state, plain, table):
        """Le rayon (l'épaisseur) commun change seul : les éléments pilotés
        gardent la leur, même égale à la commune."""
        for common, own in (("radius", "radii"),
                            ("thickness", "thicknesses")):
            if (kind in ("fillet", "shell") and common in plain
                    and not {own, "edges", "face", "faces"} & set(plain)
                    and any(under(path, own) for path in table)):
                plain[own] = state[own]

    def _split_common(self, obj, kind, plain, table, settle):
        """Un congé (une coque) ordinaire reçoit des valeurs par élément, ou
        la coque se ferme :
        l'équation de sa valeur commune passe dans ``table``."""
        common, own, prop = _SPLITS[kind]
        if not plain.get(own) and plain.get("closed") is not True:
            return
        native = self._expression_map(obj).get(prop)
        if isinstance(plain.get(common), str):
            settle(common, plain, common, plain[common])
        elif common not in plain:
            value = getattr(obj, prop)
            plain[common] = float(getattr(value, "Value", value))
            if native:
                table[common] = native

    def _followed_paths(self, obj, kind, table, plain):
        """``{chemin: chemins}`` : l'équation d'une face d'un congé va à
        chacune de ses arêtes, seules retenues."""
        faces = [p for p in table if re.fullmatch(r"radii\.f\d+\.radius", p)]
        if not faces or kind not in ("fillet", "plain_fillet"):
            return {}
        if kind == "fillet":
            base = self._frozen_steps(obj)[0][0].BaseFeature
            picks = {"edges": self._multi_fillet_state(obj)["edges"]}
        else:
            base = self._pick_base(obj)
            picks = self._dressup_targets(obj) or {}
        if {"edges", "face", "faces"} & set(plain):
            picks = plain
        chosen = list(picks.get("faces") or ())
        if picks.get("face") is not None:
            chosen.append(picks["face"])
        # Une valeur témoin par équation dit quelles arêtes la prennent.
        texts = sorted({table[path] for path in faces})
        radii = [{"face": int(path.split(".")[1][1:]),
                  "radius": texts.index(table[path]) + 2.0}
                 for path in faces]
        own = [{"edge": item["edge"], "radius": 1.0}
               for item in plain.get("radii") or () if "edge" in item]
        plan = self._fillet_plan(base.Shape, 1.0, picks.get("edges"), chosen,
                                 radii + own)
        return {path: ["radii.e{}.radius".format(edge)
                       for edge, value in sorted(plan.items())
                       if value == item["radius"]]
                for path, item in zip(faces, radii)}

    # ---------- reconstruction ----------

    _driven_failures = {}

    def _drive(self):
        """Réévalue les équations rangées et pose ce qu'une configuration
        attend. Vrai si une fonction a changé ; les refus vont dans
        ``_driven_failures``."""
        if self._driving:
            return False
        doc = self._require_doc()
        names = [o.Name for o in doc.Objects
                 if getattr(o, EQUATIONS_PROP, "")
                 or getattr(o, WANTED_PROP, "")]
        self._driven_failures = {}
        if not names:
            return False
        rolled = self._rolled_names()
        moved, tried = False, {}
        for _ in range(6):
            changed, failures = False, {}
            for name in names:
                obj = doc.getObject(name)
                if (obj is None or name == self._driven_hold
                        or name in rolled or self._is_disabled(obj)):
                    continue
                try:
                    diff = self._setting_gap(obj)
                    if diff and tried.get(name) != diff:
                        self._put_settings(obj, diff)
                        tried[name] = diff
                        changed = moved = True
                    self._store_settings(obj, {}, WANTED_PROP)
                except Exception as exc:  # noqa: BLE001
                    failures[name] = self._setting_refusal(exc)
            if not changed:
                break
        self._driven_failures = failures
        return moved

    @staticmethod
    def _setting_refusal(exc):
        from engine.kernel import _explain
        return _explain(exc).replace(
            " — la pièce n'a pas été modifiée", "").replace(
            " — la gravure n'a pas été modifiée", "")

    def _setting_gap(self, obj):
        """``{chemin: valeur}`` de ce qui n'est pas comme voulu."""
        wanted = self._setting_table(obj, WANTED_PROP)
        table = self._setting_table(obj)
        numbers = self._setting_numbers(obj, wanted)
        targets = {path: value for path, value in wanted.items()
                   if path in numbers and path not in table}
        targets.update((path, self._setting_number(obj, path, text))
                       for path, text in table.items() if path in numbers)
        return {path: value for path, value in targets.items()
                if not close(value, numbers[path])}

    def _put_settings(self, obj, diff):
        """Pose ``{chemin: nombre}`` par le code de la fonction."""
        kind, state, _ = self._settings(obj, diff)
        values = {}
        for path, value in diff.items():
            top = path.split(".")[0]
            if path.rsplit(".", 1)[-1] in _WHOLE:
                value = int(round(value))
            if path == top:
                values[top] = value  # aussi une cote FreeCAD (``size2``)
                continue
            values[top] = state[top]
            for here, holder, name, _ in list(walk(state[top], top)):
                if here == path:
                    holder[name] = value
        table = {**self._setting_table(obj), **diff}
        self._pair_elements(kind, state, values, table)
        self._driving = obj.Name
        try:
            with self._holding(obj, table):
                self._set_params(obj.Name, values)
        finally:
            self._driving = None

    # ---------- listes et configurations ----------

    def _setting_params(self, obj):
        """Les lignes de ``get_params`` : ``{key, prop, value, expr}``."""
        from engine.vocab import param_prop_for, type_key_for
        kind, _, numbers = self._settings(obj)
        table = self._setting_table(obj)
        type_key = type_key_for(obj.TypeId)
        return [{"key": path, "prop": param_prop_for(type_key, path) or path,
                 "value": value,
                 **({"expr": table[path]} if path in table else {})}
                for path, value in numbers.items()
                if path in table or not is_quiet(kind, path, value)]

    def _native_settings(self, obj):
        """``{clé: nombre}`` des cotes FreeCAD qu'une configuration pose par
        ``set_params`` : hors ``_EDITABLE_PROPS``, une propriété en
        entraîne d'autres."""
        from engine.vocab import param_key_for, type_key_for
        exprs = self._expression_map(obj)
        type_key = type_key_for(obj.TypeId)
        out = {}
        for prop in self._editable_props(obj):
            if (prop in self._EDITABLE_PROPS or prop in exprs
                    or not hasattr(obj, prop)):
                continue
            key = ("length" if prop == "Offset"
                   and self._counts_in_pitch(obj)
                   else param_key_for(type_key, prop) or prop)
            value = getattr(obj, prop)
            out[key] = float(getattr(value, "Value", value))
        return out

    def _setting_numbers(self, obj, named=()):
        """Tous les réglages qu'une configuration range en ``set:``."""
        return {**self._native_settings(obj),
                **self._settings(obj, named)[2]}

    def _is_configurable(self, obj):
        return not (self._is_internal_tool(obj) or self._is_thin_helper(obj))

    # ---------- renumérotation ----------

    def _rename_settings(self, old, new, paths):
        """Des réglages changent de nom — ``paths`` : ancien chemin ->
        nouveau, ou None s'il n'existe plus — ou de fonction (``old``,
        ``new`` : noms). Équations et configurations suivent."""
        obj = self._require_doc().getObject(new)

        def moved(table):
            return {paths.get(path, path): value
                    for path, value in table.items()
                    if paths.get(path, path) is not None}
        if obj is not None:
            for prop in (EQUATIONS_PROP, WANTED_PROP):
                table = self._setting_table(obj, prop)
                if table:
                    self._store_settings(obj, moved(table), prop)
        self._rename_config_settings(old, new, paths)
