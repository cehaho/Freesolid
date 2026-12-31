"""Équations et valeurs de configuration des réglages sans propriété
FreeCAD : les parties pures d'``engine/driven.py``."""
import pytest

from engine.driven import (
    _KINDS, complete, element_id, fill_elements, is_quiet, matches, walk)

PATTERNS = {row[0]: row[3] for row in _KINDS}


def _paths(value, path=""):
    return {here: leaf for here, _, _, leaf in walk(value, path)}


def test_un_element_porte_son_nom_une_ligne_son_rang():
    assert element_id({"edge": 3, "radius": 2}) == "e3"
    assert element_id({"face": 0}) == "f0"
    assert element_id({"edge": True}) is None
    assert element_id([1, 2]) is None
    assert _paths({"radii": [{"edge": 3, "radius": 5}],
                   "offsets": [[20, 0, 0]], "size": 6}) == {
        "radii.e3.edge": 3, "radii.e3.radius": 5, "offsets.0.0": 20,
        "offsets.0.1": 0, "offsets.0.2": 0, "size": 6}


@pytest.mark.parametrize("kind, path, known", [
    ("fillet", "radii.e12.radius2", True),
    ("fillet", "radii.e12.edge", False),
    ("shell", "thicknesses.f4.thickness", True),
    ("vertex_chamfer", "distances.2", True),
    ("pattern", "offsets.10.1", True),
    ("extrude", "taper2", True),
    ("text", "face", False),
])
def test_seuls_les_nombres_prennent_une_equation(kind, path, known):
    assert matches(PATTERNS[kind], path) is known


def test_un_element_a_la_valeur_commune_est_ajoute_quand_on_le_nomme():
    state = {"radius": 2, "radii": [{"edge": 1, "radius": 5}],
             "_elements": (1, 3)}
    fill_elements(state, {"radii.e3.radius", "radii.e1.radius2",
                          "radii.e9.radius"})
    assert state["radii"] == [{"edge": 1, "radius": 5, "radius2": 5},
                              {"edge": 3, "radius": 2}]


def test_un_releve_sans_l_element_lui_donne_la_valeur_commune():
    plain = {"set:Fillet.radius": 2, "var:L": 1}
    own = {"set:Fillet.radius": 2, "set:Fillet.radii.e3.radius": 6}
    assert complete(plain, [plain, own]) == {
        "set:Fillet.radius": 2, "var:L": 1, "set:Fillet.radii.e3.radius": 2}
    # Le rayon de fin suit d'abord le début de la même arête.
    ends = {**own, "set:Fillet.radii.e3.radius2": 9}
    assert complete(own, [own, ends])["set:Fillet.radii.e3.radius2"] == 6
    # Le reste n'est pas inventé.
    assert complete(plain, [{"set:Text.size": 4}]) == plain


def test_un_reglage_secondaire_nul_ne_se_montre_pas():
    assert is_quiet("extrude", "taper", 0)
    assert not is_quiet("extrude", "taper", 3)
    assert is_quiet("pattern", "offsets.0.2", 0)
    assert not is_quiet("move_face", "distance", 0)
