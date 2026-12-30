"""Une fonction qui perd de la matière sans erreur.

Le modeleur réunit parfois mal des formes qui se recoupent de trop près
(un ressort plus gros que son pas, des copies torsadées confondues) : il
rend une forme amputée, sans rien dire. On le voit aux volumes : un ajout
ne peut pas rendre moins que la pièce d'avant, un enlèvement pas plus.

Mixin de ``Kernel``. Pas d'import FreeCAD au niveau du module.
"""

#: Motif noté dans ``_frozen_failures``.
LOST_MATTER = "de la matière manque"

_ADDS = ("PartDesign::AdditivePipe", "PartDesign::AdditiveLoft",
         "PartDesign::AdditiveHelix")
_CUTS = ("PartDesign::SubtractivePipe", "PartDesign::SubtractiveLoft",
         "PartDesign::SubtractiveHelix")
_COPIES = ("PartDesign::LinearPattern", "PartDesign::PolarPattern",
           "PartDesign::Mirrored", "PartDesign::MultiTransform")


_ADDED = ("Additive", "Pad", "Revolution")
_REMOVED = ("Subtractive", "Pocket", "Groove", "Hole")


def source_sign(type_id):
    """1 pour une fonction qui ajoute, -1 pour une qui enlève, 0 sinon."""
    name = type_id.rpartition("::")[2]
    return (1 if name.startswith(_ADDED)
            else -1 if name.startswith(_REMOVED) else 0)


def matter_lost(sign, before, after, tool=0.0):
    """La fonction a-t-elle perdu de la matière ? ``sign`` : 1 pour un
    ajout, -1 pour un enlèvement ; volumes de la pièce avant et après, et
    de la forme ajoutée. Une forme qui se recoupe compte double ce qu'elle
    recouvre : elle n'accuse que si plus de la moitié en manque."""
    slack = 1e-6 * max(before, after, 1.0)
    if sign > 0:
        return after < before - slack or after < tool / 2 - slack
    return after > before + slack


class LostMatterMixin:

    def _check_lost_matter(self):
        """Après reconstruction : note en erreur (``_frozen_failures``) les
        balayages, lissages, hélices et répétitions qui ont perdu de la
        matière. Une forme déjà mesurée ne l'est pas deux fois."""
        seen = self.__dict__.setdefault("_matter_seen", {})
        measured = {}
        for obj in self._require_doc().Objects:
            sign = self._matter_sign(obj)
            if not sign or getattr(obj, "Suppressed", False) \
                    or "Invalid" in (obj.State or ()):
                continue
            try:
                base = getattr(obj, "BaseFeature", None)
                tool = obj.AddSubShape if obj.TypeId in _ADDS else None
                shapes = [obj.Shape, base.Shape if base is not None else None,
                          tool]
                key = (sign, *(s.hashCode() if s is not None else 0
                               for s in shapes))
                lost = seen.get(key)
                if lost is None:
                    after, before, added = (
                        s.Volume if s is not None and not s.isNull() else 0.0
                        for s in shapes)
                    lost = matter_lost(sign, before, after, added)
            except Exception:  # noqa: BLE001 — pas de mesure, pas de verdict
                continue
            measured[key] = lost
            if lost:
                self._frozen_failures.setdefault(obj.Name, LOST_MATTER)
        self._matter_seen = measured

    @staticmethod
    def _matter_sign(obj):
        """1 : la fonction ajoute ; -1 : elle enlève ; 0 : ni l'un ni
        l'autre à coup sûr (une répétition des deux à la fois)."""
        if obj.TypeId in _ADDS:
            return 1
        if obj.TypeId in _CUTS:
            return -1
        if obj.TypeId not in _COPIES:
            return 0
        kinds = {source_sign(o.TypeId) for o in obj.Originals or ()}
        return kinds.pop() if len(kinds) == 1 else 0
