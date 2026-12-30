"""Rayons par élément d'un congé : lecture et refus, sans FreeCAD."""
import pytest

from engine.multifillet import (
    MultiFilletMixin, common_radius, joined_radius, radii_by_pick, split_radius)


def test_radii_are_split_by_kind():
    assert radii_by_pick([{"edge": 3, "radius": "6,5"},
                          {"face": 2, "radius": 4}]) == ({3: 6.5}, {2: 4.0})
    assert radii_by_pick([]) == ({}, {})


@pytest.mark.parametrize("radii, words", [
    ("x", "liste attendue"),
    ([3], "une arête ou une face"),
    ([{"radius": 2}], "une arête ou une face"),
    ([{"edge": 1, "face": 2, "radius": 2}], "une arête ou une face"),
    ([{"edge": True, "radius": 2}], "une arête ou une face"),
    ([{"edge": 1, "radius": "2*Largeur"}], "pas d'équation"),
    ([{"edge": 1}], "pas d'équation"),
    ([{"edge": 1, "radius": 0}], "positif"),
    ([{"edge": 1, "radius": 2, "radius2": 0}], "positif"),
    ([{"face": 1, "radius": 2, "radius2": 3}], "pas à une face"),
])
def test_bad_radii_are_refused(radii, words):
    with pytest.raises(ValueError, match=words):
        radii_by_pick(radii)


def test_common_radius():
    assert common_radius({1: 2.0, 4: 2.0}) == 2.0
    assert common_radius({1: 2.0, 4: 3.0}) is None
    assert common_radius({}) is None


def test_kept_edges_keep_their_radius():
    edited = MultiFilletMixin._edited_picks
    own = [{"edge": 1, "radius": 5}, {"edge": 2, "radius": 6}]
    assert edited({"edges": [2, 3]}, [1, 2], [], own) == ([2, 3], [], own[1:])
    assert edited({"radius": 4}, [1, 2], [], own) == ([1, 2], [], own)
    assert edited({"face": 7, "radii": []}, [1], [], own) == ([], [7], [])


def test_variable_radius():
    assert radii_by_pick([
        {"edge": 1, "radius": 2, "radius2": "6,5"},
        {"edge": 2, "radius": 3, "radius2": 3}]) == ({1: (2.0, 6.5), 2: 3.0},
                                                     {})
    assert common_radius({1: (2.0, 6.0)}) is None
    assert common_radius({1: 2.0, 2: (2.0, 6.0)}) is None


def test_radius_follows_the_edge():
    a, b, c, d = ((x, 0, 0) for x in (0, 10, 30, 40))
    line, back = (a, d), (d, a)
    # Même arête, raccourcie, tracée dans l'autre sens, coupée en deux.
    assert split_radius(line, (2.0, 6.0), [line]) == [(2.0, 6.0)]
    assert split_radius(line, (2.0, 6.0), [(a, b)]) == [(2.0, 6.0)]
    assert split_radius(line, (2.0, 6.0), [back]) == [(6.0, 2.0)]
    assert split_radius(line, 3.0, [(a, b), (c, d)]) == [3.0, 3.0]
    left, right = split_radius(line, (2.0, 6.0), [(a, b), (d, c)])
    assert left[0] == 2 and right[0] == 6 and 2 < left[1] < right[1] < 6
    # Réunie, elle retrouve ses deux bouts.
    parts = [((a, b), left), ((d, c), right)]
    assert joined_radius(line, parts) == (2.0, 6.0)
    assert joined_radius(back, parts) == (6.0, 2.0)
