"""Congé plein : réglages et cercle tangent aux trois faces (sans FreeCAD)."""

import math

import pytest

from engine.fullround import _Curve, inscribed
from engine.moveface import _subs
from engine.roundface import clean_round


def _near(ball, x, y, r):
    (cx, cy), radius = ball
    return max(abs(cx - x), abs(cy - y), abs(radius - r)) < 1e-9


def test_the_three_groups_are_kept_and_followed():
    spec = clean_round({"side1": [4], "center": [2, 1], "side2": [7]})
    assert spec == {"mode": "round", "side1": [4], "center": [1, 2],
                    "side2": [7]}
    assert _subs(spec) == ["Face5", "Face2", "Face3", "Face8"]


@pytest.mark.parametrize("values", [
    {"side1": [1], "center": [2]},
    {"side1": [1], "center": [2], "side2": []},
    {"side1": [1], "center": [2], "side2": [1]},
    {"side1": [1], "center": [2], "side2": [True]},
    {"side1": [1], "center": [2], "side2": [3], "radius": 2},
])
def test_refusals(values):
    with pytest.raises(ValueError):
        clean_round(values)


def test_parallel_sides_give_half_the_width():
    curves = [_Curve((0, 0), (1, 0)), _Curve((0, 20), (0, -1)),
              _Curve((6, 0), (-1, 0))]
    assert _near(inscribed(curves, (0, 20), (6, 20)), 3, 17, 3)


def test_leaning_top_and_drafted_side_stay_tangent():
    lean = math.radians(10)
    curves = [_Curve((0, 0), (math.cos(lean), -math.sin(lean))),
              _Curve((0, 20), (0, -1)), _Curve((8, 0), (-1, 0))]
    (x, y), r = inscribed(curves, (20 * math.tan(lean), 20), (8, 20))
    assert all(abs(c.distance((x, y)) - r) < 1e-9 for c in curves)


def test_a_round_top_touches_from_inside():
    curves = [_Curve((-3, 0), (1, 0)),
              _Curve((0, 20), (0, -1), (0, 10), 10.0), _Curve((3, 0), (-1, 0))]
    assert _near(inscribed(curves, (-3, math.sqrt(91) + 10),
                           (3, math.sqrt(91) + 10)), 0, 17, 3)
