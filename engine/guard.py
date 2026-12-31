"""Phrases claires pour les échecs géométriques connus.

``friendly_error`` reconnaît un fragment du message brut.
``failure_message`` construit la ligne montrée à l'utilisateur : la phrase
utile, et le texte brut entre parenthèses quand il aide au diagnostic —
jamais le générique « command not done », qui n'apprend rien.
``invalid_dressup_message`` refuse un congé ou un chanfrein de forme
invalide ; ``flush_cylinder`` reconnaît le cylindre affleurant qui en est
souvent la cause.

Purs : aucun import du modeleur, testés sans lui.
"""

import re

# (fragment en minuscules, gabarit « {} » = libellé de la fonction).
# Les fragments sont en anglais : c'est ainsi que le modeleur les écrit.
_TRANSLATIONS: tuple[tuple[str, str], ...] = (
    ("multiple solids",
     "{} : Cette fonction créerait un volume séparé du reste de la pièce. "
     "Un corps ne contient qu'un seul solide d'un seul tenant. "
     "Créez un second corps pour le volume détaché, ou modifiez "
     "l'esquisse pour que les volumes se touchent."),
    ("out of the allowed scope",
     "{} : L'esquisse utilise une géométrie qui n'appartient pas à la "
     "pièce active. Importez d'abord cette géométrie dans la pièce, "
     "puis cotez sur cette copie."),
    ("failed to make thick solid",
     "{} : Le modeleur n'a pas pu creuser cette pièce. Cela arrive "
     "quand une arête passe d'un angle vif à une tangence (lissage "
     "d'un carré vers un rond) ou quand l'épaisseur dépasse un rayon. "
     "Essayez une épaisseur plus faible ou la coque vers l'extérieur —"
     " ou creusez par un enlèvement : lissage ou extrusion des profils"
     " décalés de l'épaisseur."),
    ("failed to create a face from constraints",
     "{} : Le remplissage n'a pas pu tendre une surface sur ce contour. Vérifiez qu'il est fermé ; sans tangence, la surface passe plus facilement — la tangence échoue quand les faces voisines sont perpendiculaires à la surface cherchée (bout de tube)."),
    ("fillet not possible on selected shapes",
     "{} : Rien à arrondir ici : les deux faces de cette arête se "
     "prolongent sans angle."),
    ("base feature's toposhape is invalid",
     "{} : La fonction sur laquelle elle s'appuie est désactivée ou en "
     "erreur. Réactivez-la ou corrigez-la d'abord."),
    ("invalid edge link",
     "{} : Une arête qu'elle utilisait a disparu. Rééditez la fonction "
     "pour choisir de nouveau ses arêtes."),
    ("invalid face link",
     "{} : Une face qu'elle utilisait a disparu. Rééditez la fonction "
     "pour choisir de nouveau ses faces."),
    ("wire is not closed",
     "{} : Le contour de l'esquisse n'est pas fermé. Le profil doit "
     "former une boucle fermée pour produire un solide. Fermez le "
     "contour ou supprimez les segments en trop."),
    ("revolve axis intersects the sketch",
     "{} : L'axe de révolution traverse le profil. Écartez le profil de "
     "l'axe ou, pour une paroi mince, changez le côté de l'épaisseur."),
    ("could not revolve the sketch",
     "{} : Le modeleur n'a pas pu tourner ce profil. Jusqu'à une face, le "
     "profil doit la rencontrer en tournant : inversez la direction ou "
     "choisissez une autre face."),
    ("pattern length too small",
     "{} : La distance doit être positive. Pour répéter dans l'autre sens, "
     "cochez « Inverser la direction »."),
)

# Équations : (message brut, gabarit). Premier {} = libellé, les suivants =
# ce que l'expression capture.
_EXPRESSION_ERRORS: tuple[tuple[str, str], ...] = (
    (r"property '([^']+)' not found in 'variables'",
     "{} : Il n'y a pas de variable « {} » — créez-la dans Évaluer, "
     "Équations."),
    (r"property '([^']+)' not found in '[^']*'",
     "{} : « {} » n'est pas connu — une variable s'écrit avec son préfixe, "
     "par exemple Variables.Largeur."),
    (r"failed to parse expression '(.*)'",
     "{} : L'équation « {} » est incomplète ou mal écrite."),
    (r"unit mismatch",
     "{} : L'équation mélange des unités — écrivez les nombres seuls, sans "
     "« mm »."),
    (r"unknown function",
     "{} : L'équation appelle une fonction inconnue."),
    (r"division by zero", "{} : L'équation divise par zéro."),
)

# TypeId → gabarit. Premier {} = libellé, second {} = texte brut.
_OPAQUE_BY_KIND: dict[str, str] = {
    "PartDesign::Fillet":
        "{} : Le rayon est trop grand pour les arêtes choisies — réduisez le rayon. ({})",
    "PartDesign::Chamfer":
        "{} : La distance est trop grande pour les arêtes choisies — réduisez la distance. ({})",
    "PartDesign::Thickness":
        "{} : La coque est impossible : l'épaisseur est trop forte pour cette pièce — réduisez l'épaisseur. ({})",
    "PartDesign::Draft":
        "{} : La dépouille est impossible sur cette face — réduisez l'angle, ou choisissez une autre face ou un autre plan neutre. ({})",
    "PartDesign::Pad":
        "{} : Le profil ne produit aucun volume. ({})",
}

_RAW_SUFFIX = " ({})"
_LABEL_PREFIX = "{} : "


def _without_raw(template: str) -> str:
    if template.endswith(_RAW_SUFFIX):
        return template[: -len(_RAW_SUFFIX)]
    return template


def _explanation(template: str) -> str:
    body = _without_raw(template)
    if body.startswith(_LABEL_PREFIX):
        return body[len(_LABEL_PREFIX):]
    return body


def _fill(template: str, values) -> str:
    """Remplace les ``{}`` dans l'ordre, sans interpréter le texte brut."""
    out = template
    for value in values:
        out = out.replace("{}", str(value), 1)
    return out


def friendly_error(text: str) -> str | None:
    """Explication d'un message brut connu, ou ``None``.

    La recherche est insensible à la casse et porte sur un fragment, pour
    suivre les petites variations de formulation.
    """
    lowered = (text or "").lower()
    for fragment, template in _TRANSLATIONS:
        if fragment in lowered:
            return _explanation(template)
    template, found = _expression_error(text)
    return None if template is None else _fill(_explanation(template), found)


def _expression_error(text):
    """``(gabarit, captures)`` d'une équation refusée, ou ``(None, ())``."""
    for pattern, template in _EXPRESSION_ERRORS:
        match = re.search(pattern, text or "", re.IGNORECASE)
        if match:
            return template, match.groups()
    return None, ()


def lost_picks_message(label: str, lost: int, everything: bool) -> str:
    """Un habillage dont ``lost`` éléments ont disparu, ou tous."""
    if everything:
        return _fill("{} : Les arêtes ou les faces choisies ont toutes "
                     "disparu, la fonction est sans effet. Rééditez-la pour "
                     "en choisir d'autres.", (label,))
    return _fill("{} : Des arêtes ou des faces choisies ont disparu ({}), "
                 "les autres sont gardées.", (label, lost))


def _opaque(kind: str, raw: str, lowered: str) -> bool:
    if not raw or "command not done" in lowered:
        return True
    if kind == "PartDesign::Pad" and (
            "not a solid" in lowered or "no solid" in lowered
            or "empty" in lowered):
        return True
    return False


def failure_message(label: str, text: str, kind: str = "") -> str | None:
    """Ligne « libellé : explication », ou ``None`` si le texte brut reste plus clair."""
    label = "" if label is None else str(label)
    raw = (text or "").strip()
    lowered = raw.lower()
    for fragment, template in _TRANSLATIONS:
        if fragment in lowered:
            return _fill(template, (label,))
    template, found = _expression_error(raw)
    if template is not None:
        return _fill(template, (label, *found))
    template = _OPAQUE_BY_KIND.get(kind or "")
    if template is None or not _opaque(kind, raw, lowered):
        return None
    if raw and "command not done" not in lowered:
        return _fill(template, (label, raw))
    return _fill(_without_raw(template), (label,))


def shell_too_thick_message() -> str:
    """Coque acceptée par le modeleur mais sans enlèvement de matière."""
    return _explanation(_OPAQUE_BY_KIND["PartDesign::Thickness"])


# Congé ou chanfrein que le modeleur dit à jour, mais de forme invalide.
_INVALID_DRESSUP: dict[str, str] = {
    "PartDesign::Fillet":
        "congé impossible sur cette sélection : le résultat serait une "
        "pièce invalide — essayez un rayon plus petit ou d'autres arêtes",
    "PartDesign::Chamfer":
        "chanfrein impossible sur cette sélection : le résultat serait une "
        "pièce invalide — essayez une distance plus petite ou d'autres arêtes",
}

_FLUSH_HINT = (
    "{} — le cylindre affleure exactement une autre face de même rayon ; "
    "élargir l'un des deux de 0,001 mm suffit en général")


def invalid_dressup_message(kind: str, flush: bool = False) -> str:
    """Refus d'un congé (ou d'un chanfrein) de forme invalide.

    ``flush`` ajoute l'indice de l'affleurement (voir ``flush_cylinder``).
    """
    text = _INVALID_DRESSUP.get(kind, _INVALID_DRESSUP["PartDesign::Fillet"])
    return _fill(_FLUSH_HINT, (text,)) if flush else text


def _minus(a, b):
    return tuple(float(x) - float(y) for x, y in zip(a, b))


def _dot(a, b):
    return sum(float(x) * float(y) for x, y in zip(a, b))


def flush_cylinder(center, axis, radius, cylinders, tol: float = 1e-6) -> bool:
    """L'arête circulaire bute-t-elle sur un cylindre qui affleure ?

    ``center``, ``axis``, ``radius`` : le cercle porteur de l'arête.
    ``cylinders`` : les faces cylindriques de la pièce, chacune
    ``(début, fin, rayon)`` — les deux bouts de son axe, des points.

    Vrai quand des faces de même cercle porteur (même axe, même rayon, à
    ``tol`` près) prolongent la paroi des deux côtés du plan de l'arête :
    un cylindre posé au ras d'un arrondi de même rayon. Le congé y casse
    la pièce sans que le modeleur le signale.
    """
    length = _dot(axis, axis) ** 0.5
    if length < tol:
        return False
    unit = tuple(float(x) / length for x in axis)

    def along(point):
        """Abscisse du point sur l'axe de l'arête, ou None hors de l'axe."""
        offset = _minus(point, center)
        t = _dot(offset, unit)
        aside = _minus(offset, tuple(t * u for u in unit))
        return t if _dot(aside, aside) ** 0.5 <= tol else None

    below = above = False
    for start, end, cylinder_radius in cylinders:
        if abs(float(cylinder_radius) - float(radius)) > tol:
            continue
        t0, t1 = along(start), along(end)
        if t0 is None or t1 is None:
            continue
        low, high = min(t0, t1), max(t0, t1)
        below = below or (low < -tol and high >= -tol)
        above = above or (high > tol and low <= tol)
    return below and above
