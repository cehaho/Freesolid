"""Conditions de fin d'extrusion — sans FreeCAD."""

import pytest

from engine.extrude import (ExtrudeError, cavity_plan, check_cavity,
                            check_new_body, extrude_options, extrude_settings,
                            extrude_state, offset_factor, start_settings,
                            start_state, thin_cap_offsets, thin_offsets,
                            thin_settings)
from engine.extrudeends import ray_meets_box
from engine.refplanes import curve_spot


def test_borgne_par_defaut():
    props = extrude_settings("pad", length=10)
    assert props == {"SideType": "One side", "Type": "Length",
                     "Length": 10.0, "Reversed": False}


def test_jusqu_a_la_face_avec_decalage():
    props = extrude_settings("pad", cond="face", face=4, offset=2)
    assert props["Type"] == "UpToFace"
    assert props["UpToFace"] == 4
    assert props["Offset"] == 2.0
    assert "Length" not in props


def test_facteur_du_decalage():
    # Positif = avant la face ; FreeCAD compte le long de la normale, dans
    # un sens qui change entre extrusion et enlèvement.
    assert offset_factor("pad", 1.0) == 1.0
    assert offset_factor("pad", -1.0) == -1.0
    assert offset_factor("pocket", 1.0) == -1.0
    assert offset_factor("pocket", -1.0) == 1.0
    with pytest.raises(ExtrudeError):
        offset_factor("congé", 1.0)


def test_jusqu_a_la_face_sans_face():
    with pytest.raises(ExtrudeError):
        extrude_settings("pad", cond="face")


def test_a_travers_tout_selon_la_fonction():
    assert extrude_settings("pocket", cond="travers")["Type"] == "ThroughAll"
    assert extrude_settings("pad", cond="dernier")["Type"] == "UpToLast"


def test_plan_milieu():
    props = extrude_settings("pad", length=20, midplane=True)
    assert props["SideType"] == "Symmetric"


def test_deuxieme_direction():
    props = extrude_settings("pad", length=10, cond2="borgne", length2=5,
                             taper2=3)
    assert props["SideType"] == "Two sides"
    assert props["Type2"] == "Length" and props["Length2"] == 5.0
    assert props["TaperAngle2"] == -3.0   # vers l'intérieur


def test_plan_milieu_et_direction_2_s_excluent():
    with pytest.raises(ExtrudeError):
        extrude_settings("pad", length=10, midplane=True,
                         cond2="borgne", length2=5)


def test_depouille_et_inversion():
    props = extrude_settings("pocket", length=8, taper=5, reversed=True)
    assert props["TaperAngle"] == -5.0 and props["Reversed"] is True
    # Un angle négatif dépouille vers l'extérieur.
    assert extrude_settings("pad", length=8, taper=-5)["TaperAngle"] == 5.0


def test_profondeur_nulle_refusee():
    with pytest.raises(ExtrudeError):
        extrude_settings("pad", length=0)


def test_condition_inconnue():
    with pytest.raises(ExtrudeError):
        extrude_settings("pad", cond="spirale", length=3)


def test_paroi_mince_un_cote():
    spec = thin_settings("un", thickness=2)
    assert thin_offsets(spec) == [(2.0, True)]
    assert thin_offsets(thin_settings("un", 2, reversed=True)) == [(-2.0, True)]


def test_paroi_mince_plan_milieu_et_deux_cotes():
    assert thin_offsets(thin_settings("milieu", 4)) == [(-2.0, False),
                                                       (4.0, True)]
    spec = thin_settings("deux", thickness=3, thickness2=1)
    assert thin_offsets(spec) == [(-1.0, False), (4.0, True)]
    spec = thin_settings("deux", thickness=3, thickness2=1, reversed=True)
    assert thin_offsets(spec) == [(-3.0, False), (4.0, True)]


@pytest.mark.parametrize("kwargs", [
    {"type": "un", "thickness": 0},
    {"type": "deux", "thickness": 1},
    {"type": "coque", "thickness": 1},
])
def test_paroi_mince_refusee(kwargs):
    with pytest.raises(ExtrudeError):
        thin_settings(**kwargs)


def test_extremites_fermees_contour_et_cavite():
    assert thin_cap_offsets(thin_settings("un", 2, caps=1)) == (2.0, 0.0)
    assert thin_cap_offsets(thin_settings("un", 2, reversed=True,
                                          caps=1)) == (0.0, -2.0)
    assert thin_cap_offsets(thin_settings("milieu", 2, caps=1)) == (1.0, -1.0)
    assert thin_cap_offsets(thin_settings("deux", 3, 1, caps=1)) == (3.0, -1.0)
    with pytest.raises(ExtrudeError):
        thin_settings("un", 2, caps=-1)


def test_cavite_suit_la_fonction():
    assert cavity_plan("One side", "Pad") == {
        "SideType": "Two sides", "Length": "Pad.Length - Pad.CapThickness",
        "Length2": "-Pad.CapThickness"}
    assert cavity_plan("Symmetric", "Pad")["Length"] == (
        "Pad.Length - 2 * Pad.CapThickness")
    assert cavity_plan("Two sides", "Pad")["Length2"] == (
        "Pad.Length2 - Pad.CapThickness")
    check_cavity("One side", 10, 0, 4)
    with pytest.raises(ExtrudeError):
        check_cavity("One side", 10, 0, 5)
    check_cavity("Two sides", 4, 4, 3)


@pytest.mark.parametrize("kind, state", [
    ("pad", {"cond": "borgne"}),
    ("pad", {"cond": "dernier", "reversed": True, "taper": 4}),
    ("pad", {"cond": "borgne", "midplane": True}),
    ("pad", {"cond": "face", "offset": 1.5}),
    ("pad", {"cond": "suivant", "cond2": "borgne", "taper2": -2}),
    ("pocket", {"cond": "travers", "reversed": True}),
    ("pocket", {"cond": "borgne", "cond2": "travers"}),
])
def test_reedition_aller_retour(kind, state):
    """Ce que la réédition pose se relit à l'identique."""
    full = {"cond": "borgne", "midplane": False, "reversed": False,
            "taper": 0.0, "offset": 0.0, "cond2": None, "taper2": 0.0,
            **state}
    assert extrude_state(kind, extrude_options(kind, **full)) == full


def test_reedition_sans_mot_pour_la_condition():
    """Une condition que le panneau n'a pas : rien à montrer."""
    assert extrude_state("pad", {"Type": "UpToShape"}) is None
    assert extrude_state("pocket", {"SideType": "Symmetric",
                                    "Type": "ThroughAll"}) is None
    assert extrude_state("pad", {"SideType": "Two sides", "Type": "Length",
                                 "Type2": "UpToFace"}) is None


def test_reedition_refuse_le_plan_milieu_non_borgne():
    with pytest.raises(ExtrudeError):
        extrude_options("pad", cond="suivant", midplane=True)
    with pytest.raises(ExtrudeError):
        extrude_options("pocket", cond="dernier", cond2="nulle")


def test_nouveau_corps_en_profondeur_borgne():
    check_new_body()
    check_new_body("borgne", "borgne")
    for cond, cond2 in (("suivant", None), ("face", None),
                        ("borgne", "dernier")):
        with pytest.raises(ExtrudeError):
            check_new_body(cond, cond2)


@pytest.mark.parametrize("kind", ["pad", "pocket"])
def test_jusqu_au_sommet_ou_au_corps(kind):
    """Un objet caché porte l'arrivée ; direction 1 seulement."""
    for cond, native in (("sommet", "UpToFace"), ("corps", "UpToShape")):
        props = extrude_options(kind, cond=cond)
        assert props["Type"] == native
        assert props["Offset"] == 0.0
        assert extrude_state(kind, dict(props, Arrival=cond))["cond"] == cond
        with pytest.raises(ExtrudeError):
            extrude_options(kind, cond2=cond)
    # Sans objet caché : une face ordinaire, et rien pour un corps.
    assert extrude_state(kind, {"Type": "UpToFace"})["cond"] == "face"
    assert extrude_state(kind, {"Type": "UpToShape"}) is None


def test_depart():
    assert start_settings() == {"StartType": "Profile plane",
                                "StartOffset": 0.0}
    assert start_settings("distance", -4) == {"StartType": "Offset",
                                              "StartOffset": -4.0}
    assert start_settings("face", 3, 2) == {
        "StartType": "Reference", "StartOffset": 0.0, "StartReference": 2}
    for wrong in (("ailleurs",), ("face",)):
        with pytest.raises(ExtrudeError):
            start_settings(*wrong)


def test_depart_relu():
    assert start_state({"StartType": "Offset", "StartOffset": -4}) == (
        "distance", -4.0)
    assert start_state({"StartType": "Reference"}) == ("face", 0.0)
    # FreeCAD 1.1 n'a pas ces propriétés.
    assert start_state({"StartType": None}) == ("esquisse", 0.0)


def test_nouveau_corps_sans_face_de_depart():
    check_new_body(start="distance")
    with pytest.raises(ExtrudeError):
        check_new_body(start="face")


def test_place_sur_une_courbe():
    """L'arête où tombe un pourcentage de la longueur, et à quelle distance de
    son début."""
    assert curve_spot([10, 30], 0) == (0, 0.0)
    assert curve_spot([10, 30], 12.5) == (0, 5.0)
    assert curve_spot([10, 30], 62.5) == (1, 15.0)
    assert curve_spot([10, 30], 100) == (1, 30.0)


def test_rayon_dans_la_boite():
    # Le tri rapide de « jusqu'au corps » : ne pas écarter une face que le
    # rayon touche, même de bord ou dans une boîte plate.
    box = ((10, -5, -5), (20, 5, 5))
    assert ray_meets_box((0, 0, 0), (1, 0, 0), *box)
    assert not ray_meets_box((0, 0, 0), (-1, 0, 0), *box)
    assert not ray_meets_box((0, 6, 0), (1, 0, 0), *box)
    assert ray_meets_box((0, 5, 0), (1, 0, 0), *box)
    assert ray_meets_box((15, 0, 0), (0, 0, -1), *box)
    assert ray_meets_box((0, 0, 0), (1, 0, 0), (10, -5, -5), (10, 5, 5))
    assert ray_meets_box((0, 0, 0), (0.8, 0.6, 0), (8, 6, 0), (8, 6, 0))
