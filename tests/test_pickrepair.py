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


def test_lost_picks_message():
    from engine.guard import lost_picks_message
    from engine.i18n import translate
    whole = lost_picks_message("Congé1", 2, True)
    part = lost_picks_message("Congé1", 1, False)
    assert whole.startswith("Congé1 : ") and part.startswith("Congé1 : ")
    assert "(1)" in part
    assert translate(whole, "en").startswith("Congé1: ")
    assert "are gone (1)" in translate(part, "en")


class _Name:
    def __init__(self, name, uid):
        self.Name, self.Uid = name, uid
        self.Objects = []


def test_notes_do_not_cross_documents():
    """Deux pièces neuves portent le même nom : le relevé de l'une ne vaut
    pas pour l'autre, et un nom libéré perd le sien."""
    from engine.pickrepair import PickRepairMixin
    kernel = PickRepairMixin()
    kernel._assembly = False
    kernel._doc = _Name("Piece", "a")
    kernel._note_picks()
    kernel._picks["Fillet"] = (None, [("Edge", object())])
    fillet = SimpleNamespace(Name="Fillet")
    assert kernel._noted_picks(fillet)[1]
    kernel._doc = _Name("Piece", "b")
    assert kernel._noted_picks(fillet) == (None, [])
    kernel._doc = _Name("Piece", "a")
    kernel._note_picks()
    assert "Fillet" not in kernel._picks
