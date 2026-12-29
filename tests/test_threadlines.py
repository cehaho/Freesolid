"""Filet dessiné d'un trou taraudé : les calculs, sans FreeCAD."""

import math

from engine.holestandard import size_word
from engine.threadlines import (
    MAX_TURNS, POINTS_PER_TURN, helix_angles, pitch_of,
)


def test_le_pas_se_lit_dans_la_taille_ou_se_deduit():
    assert pitch_of("M8x1.25", 8.0, 6.8) == 1.25
    assert pitch_of("1/4", 6.35, 5.1) == 6.35 - 5.1
    assert pitch_of("", 5.0, 5.0) is None


def test_l_helice_monte_d_un_pas_par_tour():
    points = helix_angles(10.0, 1.25)
    assert points[0] == (0.0, 0.0)
    assert abs(points[-1][0] - 8 * 2 * math.pi) < 1e-9
    assert abs(points[-1][1] - 10.0) < 1e-9
    assert len(points) == 8 * POINTS_PER_TURN + 1


def test_un_long_trou_a_pas_fin_reste_leger():
    points = helix_angles(500.0, 0.5)
    assert len(points) <= MAX_TURNS * POINTS_PER_TURN + 1
    assert abs(points[-1][1] - 500.0) < 1e-9


def test_rien_a_dessiner():
    assert helix_angles(0.0, 1.0) == []
    assert helix_angles(-3.0, 1.0) == []
    assert helix_angles(5.0, None) == []


def test_les_tailles_du_formulaire():
    assert size_word("M8x1.25", False) == "M8"
    assert size_word("M8x1.0", True) == "M8x1"
    assert size_word("M10x1.25", True) == "M10x1.25"
