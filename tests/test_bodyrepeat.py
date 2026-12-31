"""Corps partout : répéter, prendre une face, nommer les fichiers — les
fonctions pures. Le reste passe par FreeCAD (selftest p480 à p484)."""

import pytest

from engine.bodyops import clean_params
from engine.bodypicks import picks_of, with_picks
from engine.bodyrepeat import (
    REPEAT_KEYS, REPEAT_LABELS, rank_key, repeat_problem, repeat_source,
)
from engine.savebodies import file_names, file_stem
from engine.sketchpattern import format_offsets, spec_skip


def test_chaque_genre_a_son_libelle():
    assert set(REPEAT_KEYS) == set(REPEAT_LABELS)


@pytest.mark.parametrize("by, params, dit", [
    ("table", {"offsets": []}, None),
    ("spirale", {}, "répétition inconnue"),
    ("table", {"count": 3}, "propriété non éditable : count"),
])
def test_genre_et_cles_inconnus(by, params, dit):
    problem = repeat_problem(by, params)
    assert problem is None if dit is None else dit in problem


def test_la_source_garde_les_sauts():
    spec = {"by": "table", "source": format_offsets([[10, 0, 0], [20, 0, 0]]),
            "skip": [2]}
    assert repeat_source(spec).startswith(spec["source"])
    assert list(spec_skip(repeat_source(spec))) == [(2, 0)]


def test_repere_d_une_copie():
    assert rank_key((3, 0)) == "3"
    assert rank_key((-1, 2)) == "-1,2"


def test_coupe_par_une_face():
    spec, problem = clean_params("split", {"face": 0, "face_body": "Body"})
    assert problem is None
    assert (spec["face"], spec["face_body"], spec["plane"]) == (
        0, "Body", None)
    spec, problem = clean_params("split", {"face_body": "Body"})
    assert "une face" in problem


@pytest.mark.parametrize("spec, faces, edges", [
    ({"op": "split", "face": 4}, [4], []),
    ({"op": "split", "face": None}, [], []),
    ({"op": "move"}, [], []),
    ({"op": "repeat", "chosen": {"edges": [1, 2]}}, [], [1, 2]),
    ({"op": "repeat", "chosen": {"face": 0, "edge": 3}}, [0], [3]),
])
def test_ce_qui_est_pris(spec, faces, edges):
    assert picks_of(spec) == (faces, edges)
    if faces or edges:
        assert picks_of(with_picks(spec, [f + 1 for f in faces],
                                   [e + 1 for e in edges])) == (
            [f + 1 for f in faces], [e + 1 for e in edges])


def test_noms_de_fichiers():
    assert file_stem(' a/b:c?. ') == "a-b-c-"
    assert file_stem("...") == "-"
    assert file_names("Boîte", ["Pion", "pion", "Couvercle"]) == [
        "Boîte - Pion.FCStd", "Boîte - pion (2).FCStd",
        "Boîte - Couvercle.FCStd"]
