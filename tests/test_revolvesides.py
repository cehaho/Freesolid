"""Les côtés d'une révolution : FreeCAD 1.1 (« TwoAngles », ``Midplane``)
et 26.3 (``SideType``)."""

import pytest

from engine.revolvesides import (
    has_second_angle, is_midplane, set_midplane, set_second_angle,
)


class Avant:
    """1.1 : pas de ``SideType``."""

    def __init__(self):
        self.Type, self.Angle2, self.Midplane = "Angle", 0.0, False


class Depuis:
    """26.3 : « TwoAngles » n'est plus accepté."""

    def __init__(self):
        self.SideType, self.Type2 = "One side", "Angle"
        self.Angle2, self.Midplane = 0.0, False
        self._type = "Angle"

    @property
    def Type(self):
        return self._type

    @Type.setter
    def Type(self, value):
        if value == "TwoAngles":
            raise ValueError("not part of the enumeration")
        self._type = value


@pytest.mark.parametrize("genre", [Avant, Depuis])
def test_second_angle_opens_and_closes(genre):
    obj = genre()
    assert not has_second_angle(obj)
    set_second_angle(obj, 60)
    assert has_second_angle(obj) and obj.Angle2 == 60
    assert not is_midplane(obj)
    set_second_angle(obj, None)
    assert not has_second_angle(obj)


@pytest.mark.parametrize("genre", [Avant, Depuis])
def test_midplane_on_and_off(genre):
    obj = genre()
    set_midplane(obj, True)
    assert is_midplane(obj) and not has_second_angle(obj)
    set_midplane(obj, False)
    assert not is_midplane(obj)


@pytest.mark.parametrize("genre", [Avant, Depuis])
def test_closing_one_leaves_the_other(genre):
    obj = genre()
    set_second_angle(obj, 60)
    set_midplane(obj, False)
    assert has_second_angle(obj)
    obj = genre()
    set_midplane(obj, True)
    set_second_angle(obj, None)
    assert is_midplane(obj)


def test_reopened_midplane_is_read_from_side_type():
    # 26.3 remet ``Midplane`` à faux en ouvrant la pièce.
    obj = Depuis()
    obj.SideType = "Symmetric"
    assert is_midplane(obj)
