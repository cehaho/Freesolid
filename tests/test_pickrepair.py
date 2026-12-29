"""Noms d'éléments d'un habillage (la géométrie : selftest p180)."""

from types import SimpleNamespace

from engine.pickrepair import lost_picks, split_sub


def test_split_sub():
    assert split_sub("Edge5") == ("Edge", 5)
    assert split_sub("?Face2") == ("Face", 2)
    assert split_sub(";#11;:G;XTR;:H1087:7,E.Edge5") == ("Edge", 5)
    assert split_sub("Vertex1") is None
    assert split_sub("") is None


def test_lost_picks():
    def dress(state, subs):
        return SimpleNamespace(State=state, Base=(object(), subs))
    assert not lost_picks(dress(["Up-to-date"], ["Edge5"]))
    assert lost_picks(dress(["Touched", "Invalid"], ["Edge5"]))
    assert lost_picks(dress(["Up-to-date"], ["?Face2"]))
    assert not lost_picks(SimpleNamespace(State=[], Base=None))
