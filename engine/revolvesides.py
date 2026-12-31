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

#: ``Type`` d'une révolution qui s'arrête sur une face.
TO_FACE = "UpToFace"

#: Refus : le profil est déjà dans le plan de la face d'arrivée.
FACE_AT_START = "profil dans le plan de la face d'arrivée"


def _has_side_type(obj):
    return hasattr(obj, "SideType")


def side_props(obj):
    """``SIDE_PROPS`` de ``obj``. Depuis la 26.3, réécrire ``Midplane``,
    même inchangé, remet ``SideType`` sur un seul côté : l'annulation d'un
    refus fermerait la seconde direction. On n'y touche pas."""
    return tuple(p for p in SIDE_PROPS
                 if p != "Midplane" or not _has_side_type(obj))


def has_second_angle(obj):
    """Vrai quand la révolution tourne des deux côtés du profil."""
    if _has_side_type(obj):
        return str(obj.SideType) == "Two sides"
    return str(getattr(obj, "Type", "")) == "TwoAngles"


def stops_at_face(obj):
    """Vrai quand la révolution s'arrête sur une face (``UpToFace``)."""
    return str(getattr(obj, "Type", "")) == TO_FACE


def can_stop_at_face(obj):
    """FreeCAD 1.1 vide la pièce, sans erreur, quand un enlèvement par
    révolution s'arrête sur une face, et y donne à un ajout la forme de
    toute la pièce : refusé avant la 26.3."""
    return _has_side_type(obj)


def circle_meets_plane(point, base, axis, origin, normal, slack=1e-6):
    """Le cercle que décrit ``point`` autour de l'axe (``base``, ``axis``
    unitaire) coupe-t-il le plan (``origin``, ``normal`` unitaire) ?
    Des triplets."""
    def dot(a, b):
        return sum(x * y for x, y in zip(a, b))
    arm = [p - b for p, b in zip(point, base)]
    along = dot(arm, axis)
    center = [b + along * a for b, a in zip(base, axis)]
    radius = max(0.0, dot(arm, arm) - along * along) ** 0.5
    tilt = dot(normal, axis)
    reach = radius * max(0.0, 1.0 - tilt * tilt) ** 0.5
    gap = dot([c - o for c, o in zip(center, origin)], normal)
    return abs(gap) <= reach + slack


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
