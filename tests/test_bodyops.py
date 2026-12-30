"""Réglages des fonctions sur les corps entiers, sans FreeCAD."""

import pytest

from engine.bodyops import (clean_params, common_center, member_order,
                            scale_factors)


def _spec(op, params, before=None):
    spec, problem = clean_params(op, params, before)
    assert problem is None, problem
    return spec


@pytest.mark.parametrize("op, params", [
    ("move", {}),                                   # rien à déplacer
    ("move", {"dx": "loin"}),
    ("move", {"dx": 1, "copies": -1}),
    ("move", {"dx": 1, "copies": 1.5}),
    ("move", {"dx": 1, "mode": "glisser"}),
    ("move", {"mode": "rotate", "angle": 0}),
    ("move", {"mode": "rotate", "axis": "W"}),
    ("move", {"mode": "rotate", "edge": -1}),
    ("move", {"mode": "rotate", "about": "ailleurs"}),
    ("scale", {}),
    ("scale", {"factor": 0}),
    ("scale", {"factor": float("nan")}),
    ("scale", {"fx": 2, "fy": 1}),
    ("scale", {"factor": 1e9}),
    ("split", {}),
    ("split", {"plane": "XY", "surface": "Surface"}),
    ("insert", {"x": None}),
    ("move", {"couleur": "rouge"}),
])
def test_refus(op, params):
    spec, problem = clean_params(op, params)
    assert spec is None
    assert problem


def test_reediter_garde_les_autres_reglages():
    before = _spec("move", {"dx": 5, "copies": 2})
    after = _spec("move", {"dy": 3}, before)
    assert (after["dx"], after["dy"], after["copies"]) == (5, 3, 2)


def test_un_axe_remplace_l_arete():
    before = _spec("move", {"mode": "rotate", "edge": 4})
    assert before["edge"] == 4
    after = _spec("move", {"axis": "x"}, before)
    assert (after["edge"], after["axis"]) == (None, "X")


def test_l_arete_d_un_autre_corps_part_avec_elle():
    before = _spec("move", {"mode": "rotate", "edge": 4, "edge_body": "B"})
    assert before["edge_body"] == "B"
    assert _spec("move", {"angle": 30}, before)["edge_body"] == "B"
    # Une arête re-choisie sans corps est du corps actif.
    assert _spec("move", {"edge": 4}, before)["edge_body"] is None
    assert _spec("move", {"axis": "X"}, before)["edge_body"] is None


def test_un_facteur_unique_remplace_les_trois():
    before = _spec("scale", {"fx": 1, "fy": 2, "fz": 3})
    assert scale_factors(before) == (1, 2, 3)
    after = _spec("scale", {"factor": 2}, before)
    assert scale_factors(after) == (2, 2, 2)


def test_un_outil_de_coupe_remplace_l_autre():
    before = _spec("split", {"plane": "yz"})
    assert before["plane"] == "YZ"
    after = _spec("split", {"surface": "Surface"}, before)
    assert (after["plane"], after["surface"]) == (None, "Surface")
    assert _spec("split", {}, before)["plane"] == "YZ"


def test_centre_commun():
    assert common_center([(1, (0, 0, 0)), (3, (4, 0, 8))]) == (3, 0, 6)
    assert common_center([]) == (0, 0, 0)


def test_ordre_des_corps():
    born = {("A", "1"): "A2", ("B", "1"): "B2"}
    assert member_order("split", ["A", "B"], None, born) \
        == ["A", "A2", "B", "B2"]
    assert member_order("move", ["A"], 1, {("A", "1"): "A2"}) == ["A2"]
    assert member_order("move", ["A"], 0, {}) == ["A"]
    assert member_order("insert", [], None, {("file", "1"): "P"}) == ["P"]
