"""Répétition de remplissage : la description rangée sur la forme figée,
les places de la trame, et les occurrences sautées des répétitions
pilotées."""

import math

import pytest

from engine.curvepattern import format_curve
from engine.fillpattern import fill_places, format_fill, parse_fill
from engine.sketchpattern import (
    format_offsets, format_spec, parse_offsets, parse_spec, spec_skip,
)
from engine.skipinstances import parse_skip


def test_fill_round_trip():
    spec = {"face": 5, "layout": "hex", "spacing": 10.0, "margin": 2.0,
            "axis": "datum:DatumLine", "skip": [[-1, 2]]}
    text = format_spec(format_fill(spec), ["Pocket"])
    source, names = parse_spec(text)
    assert parse_fill(source) == spec
    assert names == ["Pocket"]
    assert parse_offsets(source) is None
    assert spec_skip(text) == [(-1, 2)]
    assert parse_fill("Sketch002") is None


def test_skip_of_the_other_patterns():
    assert spec_skip("Sketch;Pocket,Pad") == []
    text = format_spec("Sketch", ["Pocket", "Pad"], [2, 5])
    assert parse_spec(text) == ("Sketch", ["Pocket", "Pad"])
    assert spec_skip(text) == [(2, 0), (5, 0)]
    text = format_spec(format_offsets([[1, 0, 0]]), ["Pad"], [1])
    assert parse_offsets(parse_spec(text)[0]) == [[1, 0, 0]]
    assert spec_skip(text) == [(1, 0)]
    curve = format_curve({"edges": [3], "count": 4, "skip": [[2, 0]]})
    assert spec_skip(format_spec(curve, ["Pad"])) == [(2, 0)]


def test_only_a_fill_has_negative_ranks():
    from engine.kernel import KernelError
    assert parse_skip([[-1, 0], [0, -2]], signed=True) == [(-1, 0), (0, -2)]
    with pytest.raises(KernelError):
        parse_skip([[-1, 0]])
    with pytest.raises(KernelError):
        parse_skip([[0, 0]], signed=True)


def test_square_places():
    places = dict(fill_places("square", 10, (-10, -10, 20, 10)))
    assert len(places) == 4 * 3 - 1
    assert places[(2, 1)] == (20, 10)
    assert (0, 0) not in places


def test_hex_places_are_one_step_from_their_neighbours():
    places = dict(fill_places("hex", 10, (-30, -30, 30, 30)))
    places[(0, 0)] = (0.0, 0.0)
    for rank in ((1, 0), (0, 1), (-1, 1), (-1, 0), (0, -1), (1, -1)):
        assert math.hypot(*places[rank]) == pytest.approx(10)
    spots = list(places.values())
    assert min(math.dist(a, b) for i, a in enumerate(spots)
               for b in spots[:i]) == pytest.approx(10)


def test_ranks_do_not_move_when_the_face_grows():
    for layout in ("hex", "square", "rings"):
        small = dict(fill_places(layout, 10, (-15, -15, 15, 15)))
        large = dict(fill_places(layout, 10, (-40, -30, 40, 50)))
        assert small and all(large[rank] == at for rank, at in small.items())


def test_rings_keep_the_step():
    places = fill_places("rings", 10, (-30, -30, 30, 30))
    spots = [(0.0, 0.0)] + [at for (ring, _), at in places if ring <= 3]
    assert len(spots) == 1 + 6 + 12 + 18
    assert min(math.dist(a, b) for i, a in enumerate(spots)
               for b in spots[:i]) == pytest.approx(10)


@pytest.mark.parametrize("layout", ["hex", "square", "rings"])
def test_far_too_many_places(layout):
    assert fill_places(layout, 0.1, (-50, -50, 50, 50)) is None
