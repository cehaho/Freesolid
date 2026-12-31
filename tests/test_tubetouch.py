"""Un tube qui se touche — sans FreeCAD."""

import math

import pytest

from engine.tubetouch import step_for, touches


def _run(at, length, diameter):
    count = max(4, math.ceil(length / step_for(length, diameter)))
    return [at(i / count) for i in range(count + 1)]


def _spring(diameter, pitch=10, turns=3, radius=12):
    def at(t):
        a = 2 * math.pi * turns * t
        return (radius * math.cos(a), radius * math.sin(a), pitch * turns * t)
    length = turns * math.hypot(pitch, 2 * math.pi * radius)
    return touches(_run(at, length, diameter), diameter)


def _lines(points, diameter):
    out = [points[0]]
    for a, b in zip(points, points[1:]):
        count = max(4, math.ceil(math.dist(a, b)
                                 / step_for(math.dist(a, b), diameter)))
        out += [tuple(p + (q - p) * i / count for p, q in zip(a, b))
                for i in range(1, count + 1)]
    return touches(out, diameter)


# Entre deux spires : le pas, vu de biais — 10 mm donnent 9,913 mm.
@pytest.mark.parametrize("diameter, expected", [
    (3, False), (9.9, False), (9.93, True), (10, True), (12, True)])
def test_ressort(diameter, expected):
    assert _spring(diameter) is expected


def test_long_ressort_fin():
    assert not _spring(2, pitch=3, turns=100)
    assert _spring(3, pitch=3, turns=100)


def test_un_coin_meme_aigu_n_est_pas_un_contact():
    assert not _lines([(0, 0, 0), (50, 0, 0), (50, 50, 0)], 6)
    assert not _lines([(0, 0, 0), (50, 0, 0), (10, 15, 0)], 6)


def test_epingle_dont_les_branches_se_touchent():
    path = [(0, 0, 0), (50, 0, 0), (50, 5, 0), (0, 5, 0)]
    assert _lines(path, 6)
    assert not _lines(path, 4)


def test_anneau_ferme_ou_presque():
    def ring(turn, diameter):
        return touches(_run(lambda t: (
            20 * math.cos(turn * t), 20 * math.sin(turn * t), 0),
            20 * turn, diameter), diameter)
    assert not ring(2 * math.pi, 10)
    # Deux bouts qui se font face, plus près qu'un diamètre.
    assert not ring(2 * math.pi - 0.25, 10)
