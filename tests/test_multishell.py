"""Coque à plusieurs épaisseurs : les fonctions sans FreeCAD."""

import pytest

from engine.kernel import parse_user_number
from engine.multishell import MultiShellMixin, spread, thickness_by_face


def test_epaisseurs_par_face():
    assert thickness_by_face([{"face": 3, "thickness": "2,5"},
                              {"face": 1, "thickness": 4}],
                             parse_user_number) == {3: 2.5, 1: 4.0}
    for bad in ({"face": 1}, {"face": 1, "thickness": "2*H"},
                {"face": 1, "thickness": 0}, {"face": "1", "thickness": 2},
                {"face": True, "thickness": 2}, 4):
        with pytest.raises(ValueError):
            thickness_by_face([bad], parse_user_number)
    with pytest.raises(ValueError):
        thickness_by_face({"face": 1}, parse_user_number)


def test_une_suite_de_faces_a_une_epaisseur():
    runs = {1: {1, 2, 3}, 2: {1, 2, 3}, 5: {5}}.get
    assert spread({1: 4.0, 2: 4.0, 5: 6.0}, runs) == [
        ((1, 2, 3), 4.0), ((5,), 6.0)]
    with pytest.raises(ValueError, match="sans angle"):
        spread({1: 4.0, 2: 3.0}, runs)


def test_ouvrir_une_face_lui_ote_son_epaisseur():
    state = {"thickness": 2.0, "outward": False, "faces": [5],
             "thicknesses": [{"face": 1, "thickness": 4.0},
                             {"face": 2, "thickness": 6.0}]}
    edited = MultiShellMixin()._edited_shell({"faces": [5, 1]}, state)
    assert edited["faces"] == [5, 1]
    assert edited["thicknesses"] == [{"face": 2, "thickness": 6.0}]
    assert MultiShellMixin()._edited_shell(
        {"thickness": 3}, state)["thicknesses"] == state["thicknesses"]
