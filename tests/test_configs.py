"""Configurations — parties pures."""
from engine.configs import (
    apply_order, clean_config_name, renamed_keys, split_key)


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
