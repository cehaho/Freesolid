"""Répartition d'un écart le long d'un profil, sans FreeCAD."""

import pytest

from engine.loftguides import pseudo_inverse, spread


def test_spread_passes_through_the_values():
    at = spread([0.0, 0.3, 0.7], [False] * 3, [1.0, -2.0, 0.5])
    assert at(0.0)[0] == pytest.approx(1.0)
    assert at(0.3)[0] == pytest.approx(-2.0)
    assert at(0.7)[0] == pytest.approx(0.5)
    assert at(1.0)[0] == pytest.approx(1.0)


@pytest.mark.parametrize("s", [0.1, 0.3, 0.55, 0.95])
def test_spread_slope_is_the_derivative(s):
    at = spread([0.05, 0.3, 0.7], [False] * 3, [1.0, -2.0, 0.5])
    step = 1e-6
    numeric = (at(s + step)[0] - at(s - step)[0]) / (2 * step)
    assert at(s)[1] == pytest.approx(numeric, abs=1e-3)


def test_spread_is_straight_between_corners():
    at = spread([0.0, 0.5], [True, True], [0.0, 4.0])
    assert at(0.25)[0] == pytest.approx(2.0)
    assert at(0.75)[0] == pytest.approx(2.0)
    assert at(0.1)[1] == pytest.approx(8.0)


def test_pseudo_inverse():
    a, b, c = pseudo_inverse(4.0, 1.0, 3.0)
    assert 4 * a + 1 * b == pytest.approx(1)
    assert 4 * b + 1 * c == pytest.approx(0)
    # Points alignés sur x : rien en travers.
    assert pseudo_inverse(5.0, 0.0, 0.0) == pytest.approx((0.2, 0.0, 0.0))
    assert pseudo_inverse(0.0, 0.0, 0.0) == (0.0, 0.0, 0.0)
