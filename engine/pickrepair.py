"""Arêtes et faces d'un habillage, retrouvées quand la chaîne change.

Un congé, un chanfrein, une coque ou une dépouille prend ses éléments sur
la fonction d'avant. Quand une fonction s'insère entre les deux, ou qu'on
en supprime une, FreeCAD les cherche par leur nom topologique dans la
nouvelle base et ne les trouve pas, même quand ils n'ont pas bougé
(« Invalid edge link », 1.1.3 et 26.3). Comme dans les modeleurs courants,
l'habillage doit suivre : on retient la géométrie de ce qu'il prend, et on
la retrouve sur la nouvelle base. Ce qui a vraiment disparu reste perdu.
"""

DRESSUP_TYPES = ("PartDesign::Fillet", "PartDesign::Chamfer",
                 "PartDesign::Thickness", "PartDesign::Draft")

#: Écart admis entre deux positions, en mm.
_TOL = 1e-4

#: Points intérieurs relevés sur une arête, en fraction de sa longueur.
_STEPS = (0.1, 0.3, 0.5, 0.7, 0.9)


def split_sub(sub):
    """« …;H1:7,E.Edge5 » ou « ?Edge5 » -> (« Edge », 5) ; None sinon."""
    name = str(sub).rsplit(".", 1)[-1].lstrip("?")
    for kind in ("Edge", "Face"):
        if name.startswith(kind) and name[len(kind):].isdigit():
            return kind, int(name[len(kind):])
    return None


def _edge_points(edge):
    first, last = edge.FirstParameter, edge.LastParameter
    return [edge.valueAt(first + (last - first) * step) for step in _STEPS]


def _points_on(points, shape):
    """Combien de ``points`` sont posés sur ``shape``."""
    import Part
    return sum(1 for p in points
               if shape.distToShape(Part.Vertex(p))[0] < _TOL)


def _boxes_touch(left, right):
    a, b = left.BoundBox, right.BoundBox
    return (a.XMin <= b.XMax + _TOL and b.XMin <= a.XMax + _TOL
            and a.YMin <= b.YMax + _TOL and b.YMin <= a.YMax + _TOL
            and a.ZMin <= b.ZMax + _TOL and b.ZMin <= a.ZMax + _TOL)


def same_edge(old, new, exact=False):
    """``new`` est-elle ``old``, un morceau d'elle, ou elle prolongée ?
    ``exact`` : la même, sans plus."""
    if not _boxes_touch(old, new):
        return False
    inside = _points_on(_edge_points(new), old) == len(_STEPS)
    covers = _points_on(_edge_points(old), new) == len(_STEPS)
    if exact:
        return inside and covers and abs(old.Length - new.Length) < _TOL
    return inside or covers


def same_face(old, new, exact=False):
    """``new`` est-elle ``old``, rognée ou agrandie ? Même support, même
    côté de la matière, et de l'aire en commun."""
    if (old.Surface.TypeId != new.Surface.TypeId
            or not _boxes_touch(old, new)):
        return False
    if exact and (abs(old.Area - new.Area) > _TOL
                  or (old.CenterOfMass - new.CenterOfMass).Length > _TOL):
        return False
    common = old.common(new)
    for part in common.Faces:
        if part.Area <= _TOL:
            continue
        # Deux faces dos à dos se recouvrent sans être la même.
        u0, u1, v0, v1 = part.ParameterRange
        point = part.valueAt((u0 + u1) / 2, (v0 + v1) / 2)
        normals = [face.normalAt(*face.Surface.parameter(point))
                   for face in (old, new)]
        if normals[0].dot(normals[1]) > 0:
            return True
    return False


def _compared(same, old, new, exact):
    """Une géométrie que le noyau ne sait pas comparer n'est pas la même."""
    try:
        return same(old, new, exact)
    except Exception:  # noqa: BLE001 — arête dégénérée, commun impossible
        return False


def lost_picks(obj):
    """L'habillage a-t-il perdu ses éléments ? En erreur, ou marqués
    manquants : une dépouille de FreeCAD 1.1 se dit à jour sur « ?Face2 »,
    et ne dépouille plus rien."""
    if "Invalid" in (obj.State or ()):
        return True
    base = getattr(obj, "Base", None)
    return bool(base) and any(str(s).startswith("?") for s in base[1])


def match_picks(picks, shape, exact=False):
    """Noms, sur ``shape``, des éléments retenus ``[(genre, forme)]`` ;
    None dès que l'un d'eux n'y est plus."""
    names = []
    for kind, old in picks:
        same = same_edge if kind == "Edge" else same_face
        news = shape.Edges if kind == "Edge" else shape.Faces
        found = ["{}{}".format(kind, i + 1) for i, new in enumerate(news)
                 if _compared(same, old, new, exact)]
        if not found:
            return None
        names += [name for name in found if name not in names]
    return names


class PickRepairMixin:
    #: Nom de l'habillage -> (empreinte, [(genre, forme)]), pour le
    #: document ``_picks_doc``. En mémoire : relevé avant chaque opération.
    _picks = None
    _picks_doc = None
    #: Désactiver ou réactiver une ligne ne doit rien ajouter ni ôter au
    #: choix de l'utilisateur : seul l'élément identique est repris.
    _picks_exact = False

    def _dressups(self):
        return [o for o in self._doc.Objects if o.TypeId in DRESSUP_TYPES]

    def _note_picks(self):
        """Retient la géométrie de ce que prend chaque habillage valide."""
        if self._doc is None or self._assembly:
            return
        if self._picks_doc != self._doc.Name:
            self._picks, self._picks_doc = {}, self._doc.Name
        for obj in self._dressups():
            if lost_picks(obj) or getattr(obj, "Suppressed", False):
                continue
            base = getattr(obj, "Base", None)
            if not base or base[0] is None:
                continue
            shape = getattr(base[0], "Shape", None)
            if shape is None or shape.isNull():
                continue
            subs = [split_sub(s) for s in base[1]]
            key = (shape.hashCode(), tuple(subs))
            known = self._picks.get(obj.Name)
            if known is not None and known[0] == key:
                continue
            try:
                picks = [(kind, (shape.Edges if kind == "Edge"
                                 else shape.Faces)[n - 1])
                         for kind, n in subs]
            except (TypeError, IndexError):
                # Rien de lisible (« ?Edge5 ») : le relevé d'avant vaut
                # toujours mieux.
                continue
            self._picks[obj.Name] = (key, picks)

    def _rebase_picks(self, obj, base):
        """Fait partir l'habillage ``obj`` de ``base``, sur les éléments
        qu'il y retrouve, avant que sa base d'avant soit supprimée :
        FreeCAD 26.3 lui ôterait les deux liens avec elle. Sans rien
        retrouver, il reste tel quel, en erreur au calcul suivant."""
        noted = (self._picks or {}).get(obj.Name)
        shape = getattr(base, "Shape", None)
        if (obj.TypeId not in DRESSUP_TYPES or noted is None
                or self._picks_doc != self._doc.Name
                or not noted[1] or shape is None or shape.isNull()):
            return
        names = match_picks(noted[1], shape, self._picks_exact)
        if names is not None:
            obj.Base = (base, names)

    def _repair_picks(self):
        """Rend leurs éléments aux habillages que le dernier calcul a
        laissés sans, quand la pièce d'avant eux les porte encore. Vrai si
        quelque chose a changé (à recalculer). Le premier de la chaîne
        seulement : les suivants se jugent sur sa forme à jour."""
        if (self._assembly or not self._picks
                or self._picks_doc != self._doc.Name):
            return False
        for obj in self._dressups():
            if not lost_picks(obj) or getattr(obj, "Suppressed", False):
                continue
            noted = self._picks.get(obj.Name)
            base = getattr(obj, "BaseFeature", None) or self._pick_base(obj)
            if (noted is None or not noted[1] or base is None
                    or "Invalid" in (base.State or ())):
                continue
            shape = getattr(base, "Shape", None)
            if shape is None or shape.isNull():
                continue
            names = match_picks(noted[1], shape, self._picks_exact)
            if names is None:
                continue
            now = getattr(obj, "Base", None)
            if (now and now[0] is base
                    and [str(s) for s in now[1]] == names
                    and obj.Name in self._picks_tried):
                continue  # déjà rendus : l'échec vient d'ailleurs
            self._picks_tried.add(obj.Name)
            obj.Base = (base, names)
            return True
        return False

    def _repair_all_picks(self):
        """Recalcule tant qu'un habillage retrouve ses éléments."""
        self._picks_tried = set()
        while self._repair_picks():
            self._doc.recompute()
