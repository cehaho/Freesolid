"""Perçage normalisé : une taille (M6, M8…) au lieu d'un diamètre.

FreeCAD porte les tables (filetages ISO à pas gros et fins, jeux de passage de
l'ISO 273, têtes ISO 4762 et ISO 10642) dans ``PartDesign::Hole`` : ce
module ne choisit que les propriétés, il ne recopie aucune cote. Le fichier
reste un perçage FreeCAD ordinaire.

Les mots du formulaire :

- ``std`` : ``libre`` (diamètre saisi), ``passage`` (trou lisse qui laisse
  passer la vis) ou ``taraude`` (avant-trou d'un filetage) ;
- ``size`` : ``M6``, ou ``M8x1`` pour un pas fin ; ``fit`` : l'ajustement du jeu de passage ;
- ``threadDepth`` : la profondeur du filetage d'un trou borgne ;
- ``headCustom`` : le lamage ou le fraisage a ses propres cotes, au lieu de
  celles de la norme.
"""

import re

#: Ajustement d'un jeu de passage -> ``ThreadFit`` (ISO 273).
FITS = {"etroit": "Fine", "normal": "Medium", "large": "Coarse"}

#: Tête -> ``HoleCutType`` : aux cotes saisies, aux cotes de la norme
#: (vis à tête cylindrique six pans creux ; vis à tête fraisée).
HEADS = {"none": ("None", "None"),
         "lamage": ("Counterbore", "ISO 4762"),
         "fraisage": ("Countersink", "ISO 10642")}

STANDARDS = ("libre", "passage", "taraude")
THREAD_TYPE = "ISOMetricProfile"
FINE_TYPE = "ISOMetricFineProfile"
THREAD_CLASS = "6H"

#: Ce que ``set_params`` reçoit en plus des cotes.
KEYS = ("std", "size", "fit", "headCustom")

#: L'ordre où FreeCAD accepte de remettre ces propriétés : le type donne
#: ses tailles, la tête recalcule ses cotes.
_RESTORE_ORDER = ("ThreadType", "ThreadSize", "Threaded", "ThreadClass",
                  "ThreadFit", "Diameter", "HoleCutType",
                  "HoleCutCustomValues", "HoleCutDiameter", "HoleCutDepth",
                  "HoleCutCountersinkAngle", "ThreadDepthType", "ThreadDepth")

_HEAD_PROPS = ("HoleCutDiameter", "HoleCutDepth", "HoleCutCountersinkAngle")

#: Nom dans l'arbre, par standard puis par tête.
_LABELS = {"taraude": "Trou taraudé M{}", "none": "Perçage M{}",
           "lamage": "Lamage M{}", "fraisage": "Fraisage M{}"}


def is_driven(hole):
    """Le diamètre vient-il d'une norme (il ne se saisit plus) ?"""
    return str(getattr(hole, "ThreadType", "None")) != "None"


def head_of(hole):
    """``(tête, cotes saisies)``, ou None pour une tête que le panneau n'a
    pas (contre-perçage, autre norme de vis)."""
    kind = str(getattr(hole, "HoleCutType", ""))
    for word, (custom, normed) in HEADS.items():
        if kind == custom:
            return word, word != "none"
        if kind == normed:
            return word, bool(getattr(hole, "HoleCutCustomValues", False))
    return None


def tapped_blind(hole):
    """Trou taraudé borgne : son filetage a sa profondeur."""
    return (bool(getattr(hole, "Threaded", False))
            and str(getattr(hole, "DepthType", "")) == "Dimension")


def size_word(entry, fine):
    """Taille de FreeCAD (``M8x1.25``, ``M8x1.0``) -> celle du formulaire :
    ``M8`` au pas gros, ``M8x1`` au pas fin."""
    name, _, pitch = str(entry).partition("x")
    return "{}x{:g}".format(name, float(pitch)) if fine else name


def standard_of(hole):
    """``{std, size, fit, headCustom}``, ou None si le panneau ne sait pas
    le dire (filetage en pouces, jeu saisi à la main)."""
    head = head_of(hole)
    if head is None:
        return None
    if not is_driven(hole):
        if getattr(hole, "Threaded", False):
            return None
        return {"std": "libre", "size": None, "fit": None,
                "headCustom": head[1]}
    fits = {value: word for word, value in FITS.items()}
    fit = fits.get(str(getattr(hole, "ThreadFit", "")))
    kind = str(hole.ThreadType)
    if (kind not in (THREAD_TYPE, FINE_TYPE) or fit is None
            or getattr(hole, "UseCustomThreadClearance", False)):
        return None
    tapped = bool(getattr(hole, "Threaded", False))
    return {"std": "taraude" if tapped else "passage",
            "size": size_word(hole.ThreadSize, tapped and kind == FINE_TYPE),
            "fit": None if tapped else fit, "headCustom": head[1]}


class HoleStandardMixin:

    def _set_hole_standard(self, hole, asked, previous=None):
        """Pose ``asked`` (``std``, ``size``, ``fit``, ``cut``,
        ``headCustom`` ; un mot absent garde l'état du perçage). Les
        valeurs d'avant vont dans ``previous`` (``_restore_props``)."""
        from engine.kernel import KernelError, _explain
        now = standard_of(hole)
        if now is None:
            raise KernelError(
                "perçage : cette norme ne se change pas ici")
        cut_now = head_of(hole)[0]
        std = asked.get("std", now["std"])
        cut = asked.get("cut", cut_now)
        fit = asked.get("fit") or now["fit"] or "normal"
        size = asked.get("size") or now["size"]
        custom = asked.get("headCustom", now["headCustom"])
        for word, table in ((std, STANDARDS), (cut, HEADS), (fit, FITS)):
            if not isinstance(word, str) or word not in table:
                raise KernelError(
                    "perçage : « {} » inconnu — attendu : {}".format(
                        word, ", ".join(table)))
        if not isinstance(custom, bool):
            raise KernelError(
                "perçage : cotes de tête personnalisées, booléen attendu")
        if std == "libre":
            custom = True  # sans taille, pas de tête normalisée
        exprs = dict(hole.ExpressionEngine or [])
        kept = {"HoleCutType": str(hole.HoleCutType),
                **{prop: self._prop_float(hole, prop)
                   for prop in _HEAD_PROPS}}
        if previous is not None:
            # ``_restore_props`` remonte la liste : le type en dernier.
            previous.extend(
                (prop, exprs.get(prop), getattr(hole, prop, None))
                for prop in reversed(_RESTORE_ORDER))
        try:
            if std == "libre":
                if is_driven(hole):
                    diameter = float(hole.Diameter)
                    hole.Threaded = False
                    hole.ThreadType = "None"
                    hole.Diameter = diameter
            else:
                hole.setExpression("Diameter", None)
                if std == "passage":
                    # Le pas ne change pas le jeu de passage.
                    size = str(size or "").partition("x")[0]
                self._set_thread_size(hole, size)
                hole.Threaded = std == "taraude"
                if std == "taraude":
                    if THREAD_CLASS in hole.getEnumerationsOfProperty(
                            "ThreadClass"):
                        hole.ThreadClass = THREAD_CLASS
                else:
                    hole.ThreadFit = FITS[fit]
            if cut == "none":
                hole.HoleCutType = "None"
            elif ((cut, custom) != (cut_now, now["headCustom"])
                  or str(hole.HoleCutType) != kept["HoleCutType"]):
                hole.HoleCutType = HEADS[cut][0 if custom else 1]
                if custom and (cut, custom) == (cut_now, now["headCustom"]):
                    # Changer de table de tailles a remis la tête à zéro.
                    for prop in _HEAD_PROPS:
                        setattr(hole, prop, kept[prop])
            if cut != "none" and not custom:
                for prop in _HEAD_PROPS:
                    hole.setExpression(prop, None)
            if std != "taraude":
                hole.setExpression("ThreadDepth", None)
        except KernelError:
            raise
        except Exception as exc:  # noqa: BLE001 — refus de FreeCAD
            raise KernelError(_explain(exc))

    @staticmethod
    def _set_thread_size(hole, size):
        """Pose ``M6`` (pas gros) ou ``M8x1`` (pas fin)."""
        from engine.kernel import KernelError
        word = str(size or "").strip().lower().replace(",", ".")
        for kind in (FINE_TYPE, THREAD_TYPE):
            if ("x" in word) != (kind == FINE_TYPE):
                continue
            if str(hole.ThreadType) != kind:
                hole.ThreadType = kind
            for entry in hole.getEnumerationsOfProperty("ThreadSize") or ():
                if size_word(entry, kind == FINE_TYPE).lower() == word:
                    hole.ThreadSize = entry
                    return
        raise KernelError(
            "perçage : taille « {} » inconnue — attendu : M6, M8…".format(
                size or ""))

    def _set_thread_depth(self, hole, depth=None):
        """Profondeur du filetage d'un trou taraudé borgne ; None : celle du
        trou. Un trou traversant est fileté sur toute sa longueur."""
        if depth is None or not tapped_blind(hole):
            hole.ThreadDepthType = "Hole Depth"
        else:
            hole.ThreadDepthType = "Dimension"
            hole.ThreadDepth = float(depth)

    def _check_thread_depth(self, hole, asked):
        """Refuse un filetage plus profond que le trou : FreeCAD le
        raccourcirait sans le dire. ``asked`` : la valeur demandée."""
        from engine.kernel import KernelError
        if (asked is None or isinstance(asked, str)
                or not tapped_blind(hole)
                or "Depth" in dict(hole.ExpressionEngine or [])):
            return
        if not float(asked) > 0:
            raise KernelError(
                "perçage : la profondeur du filetage doit être positive")
        if float(asked) > self._prop_float(hole, "Depth") + 1e-9:
            raise KernelError(
                "perçage : le filetage dépasse la profondeur du trou")

    # -- nom dans l'arbre -------------------------------------------------

    def _hole_auto_label(self, hole, lang=None):
        """« Trou taraudé M6 », « Lamage M8 »… ; None pour un diamètre
        saisi, qui garde le nom numéroté des autres fonctions."""
        from engine.i18n import label
        state = standard_of(hole)
        if state is None or state["std"] == "libre":
            return None
        kind = ("taraude" if state["std"] == "taraude"
                else head_of(hole)[0])
        return label(_LABELS[kind], lang or self.lang).format(
            state["size"][1:])

    def _hole_label_is_auto(self, hole):
        """Le perçage porte-t-il encore le nom donné à sa création ? Un nom
        choisi ne change plus."""
        from engine.i18n import LANGS
        from engine.vocab import label_for_type
        names = [name for code in LANGS for name in (
            self._hole_auto_label(hole, code),
            label_for_type(hole.TypeId, code)) if name]
        return any(re.fullmatch(re.escape(name) + r"(\d+| — \d+)?",
                                hole.Label or "") for name in names)

    def _name_hole(self, hole):
        """Pose le nom qui suit la taille ; « — 2 » quand il est pris."""
        from engine.vocab import label_for_type
        base = self._hole_auto_label(hole)
        if base is None:
            base = label_for_type(hole.TypeId, self.lang)
            pattern, first = "{}{}", 1
        else:
            pattern, first = "{} — {}", 2
        taken = {o.Label for o in hole.Document.Objects if o is not hole}
        name = base if first == 2 else pattern.format(base, first)
        while name in taken:
            name = pattern.format(base, first)
            first += 1
        hole.Label = name
