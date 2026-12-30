"""Arêtes et faces d'un habillage, retrouvées quand la chaîne change.

Un congé, un chanfrein, une coque ou une dépouille prend ses éléments sur
la fonction d'avant. Quand une fonction s'insère entre les deux, ou qu'on
en supprime une, FreeCAD les cherche par leur nom topologique dans la
nouvelle base et ne les trouve pas, même quand ils n'ont pas bougé
(« Invalid edge link », 1.1.3 et 26.3). Comme dans les modeleurs courants,
l'habillage doit suivre : on retient la géométrie de ce qu'il prend, et on
la retrouve sur la nouvelle base.

Ce qui a vraiment disparu ne bloque pas l'opération : l'habillage garde
les éléments qui restent, avec un avertissement ; s'il n'en reste aucun,
il passe en erreur et la suite de la pièce se calcule sans lui. La
géométrie perdue est gardée sur la fonction (``LOST_PROP``, dans le
fichier) : si elle revient, l'habillage la reprend.
"""

#: Sur un habillage : les arêtes et faces qu'il a perdues.
LOST_PROP = "FreeSolidLostPicks"
#: Il les a toutes perdues : ``Suppressed`` le fait traverser, l'arbre le
#: dit en erreur et non désactivé.
LOST_ALL_PROP = "FreeSolidLostAll"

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
    if (old.Surface.TypeId == "Part::GeomBSplineSurface"
            and abs(old.Area - new.Area) < _TOL
            and (old.CenterOfMass - new.CenterOfMass).Length < _TOL):
        return True  # une échelle par axe : le commun n'y est pas sûr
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


def match_pick(pick, shape, exact=False):
    """Noms, sur ``shape``, de l'élément retenu ``(genre, forme, …)`` :
    la première de ses formes qui s'y retrouve."""
    kind, olds = pick[0], pick[1:]
    same = same_edge if kind == "Edge" else same_face
    news = shape.Edges if kind == "Edge" else shape.Faces
    for old in olds:
        found = ["{}{}".format(kind, i + 1) for i, new in enumerate(news)
                 if _compared(same, old, new, exact)]
        if found:
            return found
    return []


def match_picks(picks, shape, exact=False):
    """Noms, sur ``shape``, de tous les éléments retenus ; None dès que
    l'un d'eux n'y est plus."""
    names, _, lost = sort_picks(picks, shape, exact)
    return None if lost else names


def sort_picks(picks, shape, exact=False):
    """``(noms sur shape, éléments retrouvés, éléments perdus)``."""
    names, kept, lost = [], [], []
    for pick in picks:
        found = match_pick(pick, shape, exact)
        (kept if found else lost).append(pick)
        names += [name for name in found if name not in names]
    return names, kept, lost


class PickRepairMixin:
    #: Nom de l'habillage -> (empreinte, [(genre, forme, …)]), pour le
    #: document ``_picks_doc``. En mémoire : relevé avant chaque opération.
    _picks = None
    _picks_doc = None
    #: Désactiver ou réactiver une ligne ne doit rien ajouter ni ôter au
    #: choix de l'utilisateur : seul l'élément identique est repris, et une
    #: fonction qui en perd un est désactivée avec la ligne.
    _picks_exact = False
    #: Réordonner : une fonction qui passerait avant ce qu'elle prend est
    #: refusée, elle ne perd rien.
    _picks_strict = False

    def _doc_key(self):
        """Le document des relevés : deux pièces neuves ont le même nom."""
        return self._doc.Name, str(getattr(self._doc, "Uid", ""))

    def _dressups(self):
        return [o for o in self._doc.Objects if o.TypeId in DRESSUP_TYPES]

    @staticmethod
    def _lost_all(obj):
        """L'habillage a perdu tout ce qu'il prenait."""
        return bool(getattr(obj, LOST_ALL_PROP, False))

    @staticmethod
    def _lost_elements(obj):
        """Ce que l'habillage a perdu : ``[(genre, forme)]``."""
        shape = getattr(obj, LOST_PROP, None)
        if shape is None or shape.isNull():
            return []
        return [(part.ShapeType, part) for part in shape.SubShapes]

    def _set_lost(self, obj, lost, everything=False):
        """Retient sur ``obj`` les éléments perdus (aucun : tout va bien) ;
        ``everything`` : il ne lui en reste pas, la pièce se passe de lui."""
        import Part
        if LOST_PROP not in obj.PropertiesList:
            if not lost:
                return
            obj.addProperty("Part::PropertyPartShape", LOST_PROP,
                            "FreeSolid", "Arêtes et faces disparues")
            obj.addProperty("App::PropertyBool", LOST_ALL_PROP,
                            "FreeSolid", "Plus aucune arête ni face")
            obj.setEditorMode(LOST_PROP, 2)
            obj.setEditorMode(LOST_ALL_PROP, 2)
        setattr(obj, LOST_PROP, Part.makeCompound([p[1] for p in lost])
                if lost else Part.Shape())
        if everything or self._lost_all(obj):
            obj.Suppressed = bool(everything)
        setattr(obj, LOST_ALL_PROP, bool(everything))

    def _lost_problem(self, obj):
        """Ce que l'arbre dit d'un habillage qui a perdu des éléments :
        ``(message, en erreur ?)``, ou None."""
        from engine.guard import lost_picks_message
        from engine.i18n import translate
        if LOST_PROP not in getattr(obj, "PropertiesList", ()):
            return None
        lost = len(self._lost_elements(obj))
        if not lost or self._is_disabled(obj):
            return None
        everything = self._lost_all(obj)
        message = lost_picks_message(obj.Label, lost, everything)
        return translate(message, self.lang), everything

    def _note_picks(self):
        """Retient la géométrie de ce que prend chaque habillage valide."""
        if self._doc is None or self._assembly:
            return
        if self._picks_doc != self._doc_key():
            self._picks, self._picks_doc = {}, self._doc_key()
        dressups = self._dressups()
        # Un nom libéré resservira : son relevé part avec la fonction.
        for name in set(self._picks) - {o.Name for o in dressups}:
            del self._picks[name]
        for obj in dressups:
            if self._lost_all(obj):
                self._picks.pop(obj.Name, None)
                continue
            if lost_picks(obj) or getattr(obj, "Suppressed", False):
                continue
            base = getattr(obj, "Base", None)
            if not base or base[0] is None:
                continue
            shape = getattr(base[0], "Shape", None)
            if shape is None or shape.isNull():
                continue
            subs = [split_sub(s) for s in base[1]]
            key = (base[0].Name, shape.hashCode(), tuple(subs))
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

    def _noted_picks(self, obj):
        """Le relevé de ``obj`` : (empreinte, éléments qu'il a encore)."""
        if self._lost_all(obj) or self._picks_doc != self._doc_key():
            return None, []
        return (self._picks or {}).get(obj.Name) or (None, [])

    def _carry_picks(self, body, after, old, carry):
        """Un travail sur le corps (déplacer, échelle) a mené la pièce
        ``old`` ailleurs (``carry`` : forme -> forme) : ce que prennent les habillages d'après
        ``after`` y va aussi. Un élément né plus bas n'a pas bougé, sauf si
        ce qui le porte suit la pièce : ses deux places comptent."""
        if self._picks_doc != self._doc_key() or old is None or old.isNull():
            return
        group = list(body.Group)
        for obj in group[group.index(after) + 1:]:
            if obj.TypeId not in DRESSUP_TYPES:
                continue
            picks = self._noted_picks(obj)[1]
            if not picks:
                continue
            carried = []
            for pick in picks:
                try:
                    image = carry(pick[1])
                except Exception:  # noqa: BLE001 — forme dégénérée
                    carried.append(pick)
                    continue
                carried.append((pick[0], image) if match_pick(pick, old)
                               else (pick[0], pick[1], image))
            self._picks[obj.Name] = (None, carried)

    def _rebase_picks(self, obj, base):
        """Fait partir l'habillage ``obj`` de ``base``, sur les éléments
        qu'il y retrouve, avant que sa base d'avant soit supprimée :
        FreeCAD 26.3 lui ôterait les deux liens avec elle."""
        if obj.TypeId in DRESSUP_TYPES and not self._is_disabled(obj):
            self._settle_picks(obj, base, moved=True)

    def _settle_picks(self, obj, base, moved=False):
        """Rend à ``obj`` ceux de ses éléments que porte ``base`` et retient
        ceux qui n'y sont plus. Vrai si quelque chose a changé (à
        recalculer). ``moved`` : sa base change, même s'il se dit à jour."""
        shape = getattr(base, "Shape", None)
        if (shape is None or shape.isNull()
                or "Invalid" in (base.State or ())):
            return False
        key, present = self._noted_picks(obj)
        missing = self._lost_elements(obj)
        everything = self._lost_all(obj)
        # Réactivé après avoir tout perdu : il n'a plus rien à lui.
        bare = bool(missing) and not (getattr(obj, "Base", None)
                                      or (None, ()))[1]
        if bare:
            present = []
        broken = moved or bare or lost_picks(obj)
        if not (present or missing) or not (broken or missing):
            return False
        stamp = (base.Name, shape.hashCode())
        if broken and not moved and not bare and key is not None \
                and key[:2] == stamp:
            return False  # sa base n'a pas changé : l'échec vient d'ailleurs
        exact = self._picks_exact
        if broken:
            names, kept, lost = sort_picks(present, shape, exact)
        else:
            names, kept, lost = [str(s) for s in obj.Base[1]], present, []
        if lost and (exact or self._picks_strict):
            return False
        back, found, still = sort_picks(missing, shape, exact)
        if not broken and not found:
            return False
        names += [name for name in back if name not in names]
        lost += still
        # Déjà rendus ainsi pendant ce calcul : l'échec vient d'ailleurs.
        state = stamp + (tuple(names), len(lost))
        if self._picks_tried.get(obj.Name) == state and not moved:
            return False
        self._picks_tried[obj.Name] = state
        if bare and not names and everything and obj.Base[0] is base:
            return False
        obj.Base = (base, names)
        self._set_lost(obj, lost, everything=not names)
        self._picks[obj.Name] = (None, kept + found)
        return True

    def _repair_picks(self):
        """Rend leurs éléments aux habillages que le dernier calcul a
        laissés sans. Le premier de la chaîne seulement : les suivants se
        jugent sur sa forme à jour. Vrai si l'un a changé."""
        if self._assembly:
            return False
        if self._picks_doc != self._doc_key():
            self._picks, self._picks_doc = {}, self._doc_key()
        for obj in self._dressups():
            if self._is_disabled(obj):
                continue
            base = getattr(obj, "BaseFeature", None) or self._pick_base(obj)
            if base is not None and self._settle_picks(obj, base):
                return True
        return False

    #: Ce que chaque habillage a déjà reçu pendant le calcul en cours.
    _picks_tried = {}

    def _repair_all_picks(self):
        """Recalcule tant qu'un habillage retrouve ou perd des éléments."""
        self._picks_tried = {}
        while self._repair_picks():
            self._doc.recompute()
