"""Les côtés d'une révolution, dans les deux vocabulaires de FreeCAD.

Jusqu'à la 1.1, deux angles se disent ``Type = "TwoAngles"`` et le plan
milieu ``Midplane``. Depuis la 26.3, ``SideType`` dit les deux (« One
side », « Two sides », « Symmetric »), « TwoAngles » est refusé, et une
pièce rouverte a ``Midplane`` à faux même en plan milieu. Tout passe donc
par ici. Pur Python : pas d'import FreeCAD.
"""

#: Propriétés que ``set_second_angle`` et ``set_midplane`` peuvent changer,
#: dans l'ordre où les mémoriser pour les remettre après un refus.
#: ``_restore_props`` les remet à rebours : ``SideType`` en dernier, car
#: remettre ``Midplane`` le change.
SIDE_PROPS = ("SideType", "Midplane", "Type", "Type2", "Angle2")


def _has_side_type(obj):
    return hasattr(obj, "SideType")


def has_second_angle(obj):
    """Vrai quand la révolution tourne des deux côtés du profil."""
    if _has_side_type(obj):
        return str(obj.SideType) == "Two sides"
    return str(getattr(obj, "Type", "")) == "TwoAngles"


def is_midplane(obj):
    """Vrai quand l'angle est réparti des deux côtés du profil."""
    if _has_side_type(obj):
        return str(obj.SideType) == "Symmetric"
    return bool(getattr(obj, "Midplane", False))


def set_second_angle(obj, second):
    """Ouvre la seconde direction à ``second`` degrés, ou la ferme (None)."""
    if not _has_side_type(obj):
        obj.Type = "Angle" if second is None else "TwoAngles"
        if second is not None:
            obj.Angle2 = second
        return
    obj.Type = "Angle"
    if second is not None:
        obj.Type2 = "Angle"
        obj.Angle2 = second
        obj.SideType = "Two sides"
    elif has_second_angle(obj):
        obj.SideType = "One side"


def set_midplane(obj, flag):
    """Pose ou retire le plan milieu, sans toucher à deux angles déjà là
    quand on le retire."""
    if not _has_side_type(obj):
        obj.Midplane = bool(flag)
    elif flag:
        obj.SideType = "Symmetric"
    elif is_midplane(obj):
        obj.SideType = "One side"
