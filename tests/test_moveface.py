"""Déplacer une face : contrôle des réglages (sans FreeCAD)."""

import pytest

from engine.moveface import _subs, clean_move


def test_offset_accepts_a_typed_number():
    assert clean_move({"faces": [4, 2, 4], "distance": "-2,5"}) == {
        "faces": [2, 4], "mode": "offset", "distance": -2.5,
        "tangent": False}


def test_only_the_settings_of_the_mode_are_kept():
    spec = clean_move({"faces": [1], "mode": "translate", "dx": 3,
                       "distance": 5, "angle": 8, "edge": 2})
    assert spec == {"faces": [1], "mode": "translate", "dx": 3.0, "dy": 0.0,
                    "dz": 0.0, "tangent": False}


def test_an_edge_wins_over_the_axis():
    spec = clean_move({"faces": [1], "mode": "rotate", "angle": 5,
                       "axis": "X", "edge": 7})
    assert spec["edge"] == 7 and "axis" not in spec
    assert _subs(spec) == ["Face2", "Edge8"]


@pytest.mark.parametrize("values", [
    {"faces": []},
    {"faces": [True], "distance": 1},
    {"faces": [1], "distance": 0},
    {"faces": [1], "distance": "largeur"},
    {"faces": [1], "mode": "translate"},
    {"faces": [1], "mode": "rotate", "angle": 360},
    {"faces": [1], "mode": "rotate", "angle": 5, "axis": "W"},
    {"faces": [1], "mode": "twist"},
    {"faces": [1], "distance": 1, "radius": 2},
])
def test_refusals(values):
    with pytest.raises(ValueError):
        clean_move(values)
