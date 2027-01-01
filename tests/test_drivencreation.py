"""Équations tapées à la création (engine/drivencreation.py), sans FreeCAD."""

import pytest

from engine import protocol
from engine.drivencreation import (
    has_equations, numbers_only, setting_values,
)

E = {"expr": "2*Variables.L"}


def test_numbers_replace_equations_in_a_copy():
    params = {"radius": 2, "radii": [{"edge": 3, "radius": E}]}
    seen = []

    def number(path, text):
        seen.append((path, text))
        return 7.0
    assert has_equations(params)
    assert numbers_only(params, number) == {
        "radius": 2, "radii": [{"edge": 3, "radius": 7.0}]}
    assert seen == [("radii.e3.radius", "2*Variables.L")]
    assert params["radii"][0]["radius"] is E
    assert not has_equations({"length": 3, "text": "{expr}"})


def test_settings_speak_the_words_of_set_params():
    assert setting_values("add_pad", {
        "length": E, "thin": {"type": "un", "thickness": E}}) == (
            ["length", "thinT"],
            {"length": E["expr"], "thinT": E["expr"]})
    # Une liste part entière ; un rayon, avec ce qu'il vise.
    assert setting_values("add_fillet", {
        "radius": 1, "faces": [2], "radii": [{"face": 2, "radius": E}]}) == (
            ["radii.f2.radius"],
            {"radii": [{"face": 2, "radius": E["expr"]}], "faces": [2]})
    assert setting_values("surface_thicken", {
        "surface": "S", "thickness": E}) == (
            ["distance"], {"distance": E["expr"]})


def test_protocol_accepts_an_equation_only_where_it_is_kept():
    for op, params in (
            ("add_pad", {"length": E}),
            ("add_linear_pattern", {"length": 5, "count": E}),
            ("preview", {"op": "add_pad", "params": {"length": E}})):
        assert protocol.validate_request({"op": op, "params": params})
    for op, params in (
            ("add_pad", {"length": "2*Variables.L"}),
            ("add_pad", {"length": {"expr": 3}}),
            ("add_rect_sketch", {"width": "a", "height": 3}),
            ("array_component", {"component": "c", "count": E})):
        with pytest.raises(protocol.ProtocolError):
            protocol.validate_request({"op": op, "params": params})
