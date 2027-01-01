"""Cotes d'esquisse dans les configurations.

Une cote d'esquisse n'a pas de propriété à elle : c'est une relation, que
son rang désigne — et le rang change quand on en supprime une autre. Une
configuration la retient donc par son nom (``dim:Sketch.largeur``). Celle
que personne n'a nommée en reçoit un, interne (``_cote3``), que l'écran
tait ; tant qu'elle n'est pas enregistrée, son rang la désigne
(``dim:Sketch.#4``).

Le relevé garde la valeur de FreeCAD : un angle en radians, une distance
horizontale ou verticale avec son signe (le sens tracé). ``shown_value`` et
``datum_from`` font l'aller et retour avec ce que l'écran montre.

Les imports FreeCAD restent dans les fonctions ; les parties pures sont
testées en CI.
"""

import math
import re

PREFIX = "_cote"

#: Type FreeCAD d'une cote -> son genre pour l'interface.
DIM_KINDS = {"Distance": "distance", "DistanceX": "distance_x",
             "DistanceY": "distance_y", "Radius": "radius",
             "Diameter": "diameter", "Angle": "angle"}
#: Celles que le solveur refuse à zéro ou négatives.
_POSITIVE = ("Distance", "Radius", "Diameter")


def is_internal_name(name):
    """Le nom donné ici à une cote : l'écran le tait."""
    return bool(re.fullmatch(re.escape(PREFIX) + r"\d+", name or ""))


def next_name(taken):
    """Le premier nom interne après tous ceux de ``taken`` (ceux de
    l'esquisse et des relevés : une cote neuve n'hérite pas des valeurs
    d'une cote supprimée)."""
    ranks = [int(name[len(PREFIX):]) for name in taken
             if is_internal_name(name)]
    return "{}{}".format(PREFIX, max(ranks, default=0) + 1)


def shown_value(kind, value):
    """La valeur du relevé, comme l'écran la montre ; une cote prise sur
    le tracé porte le bruit du solveur (5,999999999999)."""
    if kind == "Angle":
        value = math.degrees(value)
    elif kind in ("DistanceX", "DistanceY"):
        value = abs(value)
    return round(value, 9)


def datum_from(kind, shown, current):
    """La valeur du relevé pour ce qu'on a tapé ; None si la cote ne peut
    pas la prendre. Une distance garde le sens de ``current``."""
    if kind == "Angle":
        return math.radians(shown)
    if kind in _POSITIVE:
        return shown if shown > 0 else None
    return -abs(shown) if current < 0 else abs(shown)


def renamed_dims(snapshot, sketch, old, new):
    """Le relevé quand la cote ``old`` d'une esquisse s'appelle ``new``."""
    old, new = ("dim:{}.{}".format(sketch, name) for name in (old, new))
    return {new if key == old else key: value
            for key, value in snapshot.items()}


def _piloted(sk):
    """Rangs des cotes que tient une équation."""
    names = {c.Name: i for i, c in enumerate(sk.Constraints) if c.Name}
    out = set()
    for path, _ in sk.ExpressionEngine or ():
        found = re.fullmatch(r"\.?Constraints(?:\[(\d+)\]|\.(.+))", path)
        if found and found.group(1):
            out.add(int(found.group(1)))
        elif found and found.group(2) in names:
            out.add(names[found.group(2)])
    return out


def dims_of(sk):
    """``{nom ou #rang: (rang, type, valeur)}`` des cotes qu'une
    configuration retient : pilotantes, sans équation, visibles."""
    from engine.sketchoffset import is_hidden
    piloted = _piloted(sk)
    return {c.Name or "#{}".format(i): (i, c.Type, float(c.Value))
            for i, c in enumerate(sk.Constraints)
            if c.Type in DIM_KINDS and getattr(c, "Driving", True)
            and i not in piloted and not is_hidden(sk, i)}


def name_dims(sk, taken):
    """Nomme les cotes sans nom ; ``{#rang: nom}``. ``taken`` : les noms
    que les relevés emploient."""
    fresh = {}
    taken = set(taken) | {c.Name for c in sk.Constraints if c.Name}
    touched = "Touched" in (sk.State or ())
    for key, (index, _, _) in dims_of(sk).items():
        if key != "#{}".format(index):
            continue
        fresh[key] = next_name(taken)
        taken.add(fresh[key])
        sk.renameConstraint(index, fresh[key])
    if fresh and not touched:
        sk.purgeTouched()  # un nom ne change pas la forme
    return fresh


def _put_together(sk, datums):
    """Pose ``{rang: valeur}`` d'un seul coup. Une par une, un triangle
    3-4-5 ne deviendrait jamais 30-40-50 : ``setDatum`` résout à chaque
    fois. Des équations constantes passent ensemble, puis s'effacent. Si
    l'esquisse ne se résout pas, les valeurs restent et elle est en
    erreur."""
    if not datums:
        return
    paths = {"Constraints[{}]".format(i): value
             for i, value in datums.items()}
    for path, value in paths.items():
        sk.setExpression(path, "{!r}{}".format(
            value, " rad" if sk.Constraints[int(path[12:-1])].Type == "Angle"
            else ""))
    try:
        sk.recompute()
    finally:
        for path in paths:
            sk.setExpression(path, None)
    sk.touch()


def put_dims(sk, wanted):
    """Donne à l'esquisse les valeurs ``{nom: valeur}`` d'un relevé. Une
    cote de décalage passe à part, ses originaux bloqués : avant les autres
    si elle diminue, après si elle augmente."""
    from engine import sketchoffset
    plain, shrinking, growing = {}, [], []
    for name, (index, _, now) in dims_of(sk).items():
        value = wanted.get(name)
        if value is None or abs(value - now) < 1e-12:
            continue
        group = sketchoffset.followers(sk, sk.Constraints[index].Name)
        if group or sketchoffset.is_internal_name(name):
            (shrinking if value < now else growing).append(
                (index, {i: value for i in [index] + group}))
        else:
            plain[index] = value
    for index, datums in shrinking:
        with sketchoffset.pinned(sk, index):
            _put_together(sk, datums)
    _put_together(sk, plain)
    for index, datums in growing:
        with sketchoffset.pinned(sk, index):
            _put_together(sk, datums)
