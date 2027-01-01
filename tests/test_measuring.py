"""Ce que deux éléments mesurés se disent (``engine/measuring.py``)."""

import math

import pytest

from engine.measuring import relate

Z = (0, 0, 1)
X = (1, 0, 0)


def test_two_parallel_axes_give_the_center_distance():
    found = relate(("axis", (0, 0, 0), Z), ("circle", (30, 40, 7), Z))
    assert found["axis_distance"] == pytest.approx(50)
    assert found["centers"] == 2
    assert found["angle"] == pytest.approx(0)


def test_crossed_axes_give_their_common_perpendicular():
    found = relate(("axis", (0, 0, 0), Z), ("axis", (5, 12, 3), X))
    assert found["axis_distance"] == pytest.approx(12)
    assert found["angle"] == pytest.approx(90)


def test_a_rim_and_a_straight_edge_give_no_angle():
    found = relate(("circle", (0, 0, 10), Z), ("line", (-50, 20, 10), X))
    assert found == {"axis_distance": pytest.approx(20), "centers": 1}


def test_an_axis_beside_a_plane_and_through_it():
    beside = relate(("axis", (15, 0, 0), Z), ("plane", (0, 3, 4), X))
    assert beside["axis_distance"] == pytest.approx(15)
    assert beside["angle"] == pytest.approx(0)
    through = relate(("axis", (15, 0, 0), Z), ("plane", (0, 0, 4), Z))
    assert through == {"angle": pytest.approx(90)}


def test_parallel_planes_have_a_straight_gap():
    found = relate(("plane", (0, 0, 0), Z), ("plane", (90, 0, 8), (0, 0, -1)))
    assert found["normal_distance"] == pytest.approx(8)
    assert "axis_distance" not in found


def test_slanted_planes_give_only_their_angle():
    slant = (math.sin(math.radians(30)), 0, math.cos(math.radians(30)))
    assert relate(("plane", (0, 0, 0), Z), ("plane", (0, 0, 8), slant)) == {
        "angle": pytest.approx(30)}


def test_sphere_centers():
    ball = ("point", (3, 4, 0), None)
    assert relate(ball, ("point", (0, 0, 0), None)) == {
        "axis_distance": pytest.approx(5), "centers": 2}
    assert relate(ball, ("axis", (0, 0, 9), Z))[
        "axis_distance"] == pytest.approx(5)
    assert relate(("plane", (0, 0, -2), Z), ball) == {
        "axis_distance": pytest.approx(2), "centers": 1}


def test_a_free_curve_has_only_the_shortest_distance():
    assert relate(None, ("axis", (0, 0, 0), Z)) == {}
