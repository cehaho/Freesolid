"""Congé plein : la face centrale disparaît sous un arrondi tangent aux trois
faces choisies. Pas de rayon à donner : les faces le fixent.

La forme se calcule dans ``engine/fullround.py``. La fonction se range dans
l'historique, se recalcule et suit ses faces comme un déplacement de face
(``engine/moveface.py``), dont elle est un mode. Pas d'import FreeCAD au
niveau du module.
"""

from engine.moveface import ROUND_GROUPS

_MISSING = {
    "side1": "congé plein : cliquez la première face latérale",
    "center": "congé plein : cliquez la face centrale",
    "side2": "congé plein : cliquez la seconde face latérale",
}


def clean_round(values):
    """Les trois groupes de faces en description ; ``ValueError`` avec le
    refus à afficher."""
    for key in values:
        if key not in ROUND_GROUPS and key != "mode":
            raise ValueError("propriété non éditable : {}".format(key))
    spec = {"mode": "round"}
    for key in ROUND_GROUPS:
        raw = values.get(key)
        if (not isinstance(raw, (list, tuple)) or not raw
                or any(type(face) is not int for face in raw)):
            raise ValueError(_MISSING[key])
        spec[key] = sorted(set(raw))
    chosen = [face for key in ROUND_GROUPS for face in spec[key]]
    if len(set(chosen)) != len(chosen):
        raise ValueError("choisissez trois faces différentes")
    return spec


class FullRoundMixin:
    """Op : add_full_round. Réédition et suivi : ``MoveFaceMixin``."""

    def add_full_round(self, side1, center, side2):
        """Arrondir ``center`` entre ``side1`` et ``side2`` (numéros de
        faces, base 0) ; leurs voisines tangentes suivent."""
        tip = self._solid_tip("un congé plein demande un solide")
        spec = self._round_spec(tip.Shape, {
            "side1": side1, "center": center, "side2": side2})
        return self._add_moved(tip, spec, "Congé plein")

    @staticmethod
    def _round_spec(shape, values):
        """La description contrôlée sur la forme qu'elle numérote."""
        from engine.kernel import KernelError
        try:
            spec = clean_round(values)
        except ValueError as exc:
            raise KernelError(str(exc))
        for key in ROUND_GROUPS:
            for face in spec[key]:
                if not 0 <= face < len(shape.Faces):
                    raise KernelError("face inconnue : {}".format(face))
        spec["count"] = len(shape.Faces)
        return spec
