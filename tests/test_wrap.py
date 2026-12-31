"""Enroulement : les fonctions sans FreeCAD (engine/wrap.py, wrapgeom.py)."""

import pytest

from engine.wrap import clean_wrap
from engine.wrapgeom import radii, reference, turned


def _parse(text):
    try:
        return float(text.replace(",", "."))
    except ValueError:
        return None


def test_description_d_une_esquisse():
    spec = clean_wrap({"face": 2, "sketch": "Sketch", "depth": "1,5"}, _parse)
    assert spec["depth"] == 1.5 and spec["emboss"] and not spec["flip"]
    assert spec["text"] == ""


@pytest.mark.parametrize("values, words", [
    ({"sketch": "Sketch"}, "face cylindrique"),
    ({"face": True, "sketch": "Sketch"}, "face cylindrique"),
    ({"face": 1}, "choisissez"),
    ({"face": 1, "text": "  "}, "choisissez"),
    ({"face": 1, "text": "A", "sketch": "Sketch"}, "pas les deux"),
    ({"face": 1, "text": "A", "depth": 0}, "profondeur"),
    ({"face": 1, "text": "A", "size": -1}, "hauteur"),
    ({"face": 1, "text": "A", "angle": "abc"}, "angle"),
    ({"face": 1, "text": "A", "autre": 1}, "non éditable"),
])
def test_refus(values, words):
    with pytest.raises(ValueError, match=words):
        clean_wrap(values, _parse)


def test_rayons():
    assert radii(20, 1, True, False) == (20, 21)
    assert radii(20, 1, False, False) == (19, 20)
    assert radii(20, 1, True, True) == (19, 20)
    assert radii(20, 1, False, True) == (20, 21)
    with pytest.raises(ValueError):
        radii(20, 20, False, False)
    assert radii(20, 25, True, False) == (20, 45)


@pytest.mark.parametrize("axis, up, front", [
    ((0, 0, -1), (0, 0, 1), (0, -1, 0)),
    ((1, 0, 0), (1, 0, 0), (0, -1, 0)),
    ((0, -1, 0), (0, 1, 0), (0, 0, 1)),
])
def test_repere(axis, up, front):
    got = reference(axis)
    assert got[0] == pytest.approx(up) and got[1] == pytest.approx(front)


def test_angle():
    # De la vue de face vers la droite, vu de face.
    assert turned((0, -1, 0), (0, 0, 1), 90) == pytest.approx((1, 0, 0))
