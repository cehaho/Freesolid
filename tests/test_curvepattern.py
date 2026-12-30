"""Répétition le long d'une courbe : la description rangée sur la forme
figée, et les abscisses des copies."""

import pytest

from engine.curvepattern import format_curve, parse_curve, stations
from engine.sketchpattern import format_spec, parse_offsets, parse_spec


def test_curve_round_trip():
    spec = {"edges": [3, 5], "count": 4, "align": "follow", "spacing": 12.5}
    source, names = parse_spec(format_spec(format_curve(spec), ["Pocket"]))
    assert parse_curve(source) == spec
    assert names == ["Pocket"]
    assert parse_offsets(source) is None


def test_other_sources_are_not_curves():
    assert parse_curve("Sketch002") is None
    assert parse_curve("@20,0,0") is None


def test_open_curve_spread_from_the_original():
    assert stations(100, 20, 5) == ([40, 60, 80, 100], None)
    assert stations(100, 80, 3, backward=True) == ([40, 0], None)


def test_closed_curve_spread_all_around():
    assert stations(120, 30, 4, closed=True) == ([60, 90, 120], None)


def test_spacing_along_the_curve():
    assert stations(100, 0, 3, spacing=50) == ([50, 100], None)
    assert stations(100, 0, 3, spacing=30, closed=True) == ([30, 60], None)


@pytest.mark.parametrize("args,options", [
    ((100, 0, 4), {"spacing": 50}),
    # Le tour complet retomberait sur l'original.
    ((100, 0, 3), {"spacing": 50, "closed": True}),
    ((100, 100, 3), {}),
])
def test_refusals(args, options):
    places, error = stations(*args, **options)
    assert places == [] and error
