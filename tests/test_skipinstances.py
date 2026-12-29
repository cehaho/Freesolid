"""Occurrences à sauter : rangs demandés, copies de corps sautées."""

import pytest

from engine.kernel import KernelError
from engine.skipinstances import (
    body_skip_entries, body_skip_ranks, parse_skip,
)


def test_rangs_tries_sans_doublon():
    assert parse_skip([[2, 1], [1], 3, [1, 0]]) == [(1, 0), (2, 1), (3, 0)]
    assert parse_skip([]) == []


@pytest.mark.parametrize("skip", [
    "1", [[0, 0]], [0], [[1, 2, 3]], [[-1, 0]], [[1.5, 0]], [[True, 0]], [[]],
])
def test_rangs_refuses(skip):
    with pytest.raises(KernelError):
        parse_skip(skip)


def test_corps_sautes_ensemble_ou_seuls():
    entries = body_skip_entries([], ["A", "B"], [(1, 0), (2, 1)], True)
    assert entries == ["A#1,0", "A#2,1", "B#1,0", "B#2,1"]
    # Une copie supprimée à la main, d'un seul corps : pas une occurrence
    # sautée, et elle le reste quand la liste change.
    entries.append("A#3,0")
    assert body_skip_ranks(entries, ["A", "B"]) == [(1, 0), (2, 1)]
    assert body_skip_entries(entries, ["A", "B"], [], True) == ["A#3,0"]
    # Circulaire : un seul rang par repère.
    assert body_skip_entries([], ["A"], [(2, 0)], False) == ["A#2"]
    assert body_skip_ranks(["A#2"], ["A"]) == [(2, 0)]
