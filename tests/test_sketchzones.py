"""Retrouver une zone d'esquisse après un changement (sans FreeCAD)."""
from engine.sketchzones import match_zone


def cell(outer, holes=(), ranks=None, at=(0, 0)):
    outer = [[name, 1] if isinstance(name, str) else list(name)
             for name in outer]
    return {"outer": outer, "holes": [list(h) for h in holes],
            "ranks": ranks or [[name, 0] for name, _ in outer],
            "at": list(at)}


TOP = cell(["a", "b", ("cut", 1)])
LOW = cell(["c", "b", ("cut", -1)])


def test_same_lines_same_sides():
    assert match_zone(TOP, [LOW, TOP]) == 1


def test_a_new_hole_keeps_the_zone():
    drilled = cell(["a", "b", ("cut", 1)], holes=[("h", -1)])
    assert match_zone(TOP, [drilled, LOW, cell(["h"])]) == 0


def test_a_circle_that_comes_to_cross_the_border():
    before = cell(["a", "b"], holes=[("o", -1)])
    bitten = cell(["a", "b", ("o", -1)])
    assert match_zone(before, [cell(["a", "o"]), bitten]) == 1


def test_a_rounded_corner_keeps_the_zone():
    assert match_zone(TOP, [cell(["a", "b", "r", ("cut", 1)]), LOW]) == 0


def test_split_by_a_new_line_it_is_lost():
    parts = [cell(["a", "b", ("cut", 1), ("n", 1)]),
             cell(["a", "b", ("n", -1)])]
    assert match_zone(TOP, parts) is None


def test_merged_with_its_neighbour_it_is_lost():
    assert match_zone(TOP, [cell(["a", "b", "c"])]) is None


def test_twins_are_told_apart_by_rank_then_place():
    left = cell(["e", ("o", -1)], ranks=[["e", 0], ["o", 1]], at=(0, 0.5))
    right = cell(["e", ("o", -1)], ranks=[["e", 2], ["o", 3]], at=(1, 0.5))
    assert match_zone(right, [left, right]) == 1
    moved = dict(right, ranks=[["e", 9], ["o", 9]], at=[0.9, 0.5])
    assert match_zone(moved, [left, right]) == 1
