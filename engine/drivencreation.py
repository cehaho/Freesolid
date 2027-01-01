"""Équations tapées à la création d'une fonction.

Dans les paramètres d'une création, ``{"expr": "2*Variables.L"}`` tient la
place d'un nombre : ``add_pad(length={"expr": "2*Variables.L"})``. Aucune
création n'en sait rien : l'équation est évaluée avant, la fonction naît
avec son nombre, puis ``set_params`` (driven.py) y range l'équation, dans
la même transaction. Un aperçu s'arrête au nombre.

Les mots d'une création sont ceux de ``set_params``, sauf ceux de
``_RENAMED``. Pas d'import FreeCAD ; les fonctions du module sont testées
en CI.
"""

import math

from engine.driven import (
    _WHOLE, element_id, matches, plain_copy,
)

#: Le mot de la création -> celui de la réédition, là où ils diffèrent.
_RENAMED = {
    "thin.thickness": "thinT", "thin.thickness2": "thinT2",
    "thin.caps": "thinCapT",
    "cut_diameter": "cutDiameter", "cut_depth": "cutDepth",
    "cut_angle": "cutAngle", "thread_depth": "threadDepth",
}
#: De même pour une seule création.
_RENAMED_IN = {"surface_thicken": {"thickness": "distance"}}


def is_equation(value):
    return (isinstance(value, dict) and set(value) == {"expr"}
            and isinstance(value["expr"], str))


def _equations(value, path=""):
    """``(chemin, contenant, clé)`` de chaque équation de ``value``."""
    items = value.items() if isinstance(value, dict) else enumerate(value)
    for key, item in list(items):
        here = "{}{}".format(path, element_id(item) or key)
        if is_equation(item):
            yield here, value, key
        elif isinstance(item, (dict, list)):
            yield from _equations(item, here + ".")


def has_equations(params):
    return isinstance(params, dict) and any(_equations(params))


def numbers_only(params, number):
    """``params`` où chaque équation devient ``number(chemin, texte)``."""
    out = plain_copy(params)
    for path, holder, key in _equations(out):
        holder[key] = number(path, holder[key]["expr"])
    return out


def setting_values(op, params):
    """``(chemins, valeurs)`` : les équations de ``params`` dans les mots de
    ``set_params``. Une liste part entière, ses autres nombres compris."""
    texts = plain_copy(params)
    names = {**_RENAMED, **_RENAMED_IN.get(op, {})}
    paths, values = [], {}
    for path, holder, key in _equations(texts):
        holder[key] = holder[key]["expr"]
        named = names.get(path, path)
        paths.append(named)
        top = named.split(".")[0]
        values[top] = holder[key] if top == named else texts[top]
    if "radii" in values:
        # Le rayon d'une face ne se lit qu'avec le choix des arêtes.
        values.update((key, texts[key]) for key in ("edges", "face", "faces")
                      if texts.get(key) is not None)
    return paths, values


class DrivenCreationMixin:
    """Le passage du nombre à l'équation, autour d'une création."""

    def equation_value(self, text):
        """La valeur d'une équation, avant que sa fonction n'existe."""
        from engine.kernel import KernelError
        doc = self._require_doc()
        if self._assembly or not doc.Objects:
            raise KernelError("équation : elle se tape dans une pièce")
        # N'importe quel objet l'évalue : rien ne s'y nomme sans le sien.
        return {"value": self._setting_value(
            doc.Objects[0], self._user_expression(text))}

    def _creation_numbers(self, op, params):
        """``params`` en nombres seuls, vérifiés comme ceux d'une requête."""
        from engine import protocol
        from engine.kernel import KernelError
        if not has_equations(params):
            return params
        spec = protocol.OPS[op]
        kinds = {**getattr(spec, "kinds", {}),
                 **getattr(spec, "optional", {})}

        def number(path, text):
            value = self.equation_value(text)["value"]
            whole = (kinds.get(path) is int
                     or path.rsplit(".", 1)[-1] in _WHOLE)
            return int(math.floor(value + 1e-9)) if whole else value
        plain = numbers_only(params, number)
        try:
            protocol.check_params(op, plain)
        except protocol.ProtocolError as exc:
            raise KernelError(str(exc))
        return plain

    def _create_driven(self, op, params):
        """La création ``op``, puis ses équations sur ce qu'elle a fait."""
        from engine.kernel import KernelError
        doc = self._require_doc()
        before = {obj.Name for obj in doc.Objects}
        result = getattr(self, op)(**self._creation_numbers(op, params))
        paths, values = setting_values(op, params)
        made = [obj for obj in doc.Objects if obj.Name not in before]
        owner = next((obj for obj in made if not self._is_thin_helper(obj)
                      and all(self._takes_setting(obj, path)
                              for path in paths)), None)
        if owner is None:
            raise KernelError(
                "équation : cette cote ne la garde pas — tapez un nombre")
        tree = self.set_params(owner.Name, values)
        return {**result, **tree} if isinstance(result, dict) else tree

    def _takes_setting(self, obj, path):
        """``path`` est-il une cote de ``obj`` pour ``set_params`` ?"""
        row = self._setting_kind(obj)
        return (row is not None and matches(row[3], path)
                or any(entry["key"] == path
                       for entry in self.get_params(obj.Name)["params"]))
