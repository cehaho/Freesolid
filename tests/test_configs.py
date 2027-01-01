"""Configurations — parties pures."""
from engine.configs import (
    apply_order, clean_config_name, renamed_keys, split_key)
from engine.sketchconfig import (
    datum_from, is_internal_name, next_name, renamed_dims, shown_value)


def test_config_names():
    assert clean_config_name("  Long  ") == "Long"
    assert clean_config_name("   ") is None
    assert len(clean_config_name("x" * 80)) == 40


def test_variables_first_then_values_then_flags():
    snap = {"suppressed:Fillet": True, "prop:Pad.Length": 30.0,
            "var:Largeur": 20.0}
    assert apply_order(snap) == ["var:Largeur", "prop:Pad.Length",
                                 "suppressed:Fillet"]


def test_split_key_keeps_dotted_paths():
    assert split_key("prop:Pad.Length") == ("prop", "Pad", "Length")
    assert split_key("set:Fillet.radii.e3.radius") == (
        "set", "Fillet", "radii.e3.radius")


def test_renamed_keys_follow_the_feature_and_its_elements():
    snap = {"set:Old.radii.e3.radius": 5, "set:Old.radii.e4.radius": 6,
            "prop:Old.Radius": 2, "suppressed:Old": False,
            "prop:Older.Length": 9}
    paths = {"radii.e3.radius": "radii.e7.radius", "radii.e4.radius": None}
    assert renamed_keys(snap, "Old", "New", paths) == {
        "set:New.radii.e7.radius": 5, "prop:New.Radius": 2,
        "suppressed:New": False, "prop:Older.Length": 9}


def test_dimension_names_survive():
    assert next_name([]) == "_cote1"
    assert next_name(["_cote4", "largeur", "_decalage9"]) == "_cote5"
    assert is_internal_name("_cote12")
    assert not is_internal_name("_cote") and not is_internal_name(None)
    snap = {"dim:S.a": 1, "dim:S.ab": 2, "dim:T.a": 3}
    assert renamed_dims(snap, "S", "a", "b") == {
        "dim:S.b": 1, "dim:S.ab": 2, "dim:T.a": 3}


def test_dimension_values_round_trip():
    import math
    assert shown_value("Angle", math.radians(30)) == 30
    assert datum_from("Angle", 180, 1) == math.pi
    assert shown_value("DistanceX", -10) == 10
    assert datum_from("DistanceX", 20, -10) == -20
    assert datum_from("DistanceY", 20, 10) == 20
    assert datum_from("Radius", 0, 5) is None
    assert datum_from("Distance", 3, 5) == 3
