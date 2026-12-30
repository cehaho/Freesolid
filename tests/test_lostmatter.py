"""Matière perdue par une fonction — sans FreeCAD."""

from engine.lostmatter import matter_lost, source_sign


def test_un_ajout_ne_retire_rien():
    assert matter_lost(1, before=2000, after=941)
    assert not matter_lost(1, before=2000, after=2000)
    assert not matter_lost(1, before=2000, after=4657)


def test_une_forme_qui_se_recoupe_un_peu_n_est_pas_perdue():
    assert not matter_lost(1, before=0, after=17000, tool=18000)
    assert matter_lost(1, before=8000, after=9067, tool=25806)


def test_un_enlevement_n_ajoute_rien():
    assert matter_lost(-1, before=100, after=101)
    assert not matter_lost(-1, before=100, after=100)


def test_sens_de_la_fonction_repetee():
    assert source_sign("PartDesign::AdditivePipe") == 1
    assert source_sign("PartDesign::Hole") == -1
    assert source_sign("PartDesign::Fillet") == 0
