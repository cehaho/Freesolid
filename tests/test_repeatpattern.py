"""Répéter une répétition : ce qui se teste sans FreeCAD."""

from engine.bodyscope import BodyScopeMixin, is_subtractive_type
from engine.repeatpattern import SOURCE, TOOL_TYPES, apart


def _box(x, y=0, z=0, size=1):
    return (x, y, z, x + size, y + size, z + size)


def test_apart_when_nothing_touches():
    assert apart([])
    assert apart([_box(0)])
    assert apart([_box(4), _box(0), _box(2)])
    # Même abscisse, séparées autrement.
    assert apart([_box(0), _box(0, y=2), _box(0, z=2)])


def test_not_apart_when_touching_or_overlapping():
    assert not apart([_box(0), _box(1)])
    assert not apart([_box(0), _box(5), _box(0.5, 0.5, 0.5)])
    # Une longue boîte touche la dernière, pas la suivante.
    assert not apart([(0, 0, 0, 10, 1, 1), _box(2, y=5), _box(8)])


def test_the_removing_step_counts_as_a_cut():
    assert is_subtractive_type(TOOL_TYPES[False])
    assert not is_subtractive_type(TOOL_TYPES[True])


def test_a_hidden_step_is_not_a_cut_of_its_own():
    class Tool:
        TypeId = TOOL_TYPES[False]
        PropertiesList = [SOURCE]

    assert not BodyScopeMixin._is_cut_source(Tool)
