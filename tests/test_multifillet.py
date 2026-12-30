"""Rayons par élément d'un congé : lecture et refus, sans FreeCAD."""
import pytest

from engine.multifillet import MultiFilletMixin, common_radius, radii_by_pick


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
