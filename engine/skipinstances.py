"""Occurrences à sauter d'une répétition, comme dans les modeleurs courants.

Une occurrence se nomme par ses rangs, l'original en ``[0, 0]`` :
``[i, j]``, ``j`` sur la deuxième direction (0 sans elle, et pour une
répétition circulaire). L'original ne se saute pas.

- Répétition de fonctions : FreeCAD garde ces rangs lui-même depuis la
  26.3 (``SuppressedPositions`` d'un réseau linéaire, ``SuppressedIndices``
  d'un réseau circulaire). Avant, il n'a rien d'équivalent : refusé.
- Répétition de corps : la copie n'est pas faite (``skip`` de la spec de
  ``engine/bodypattern.py``), sur toutes les versions.
- Répétition par esquisse, table, courbe ou remplissage : la copie n'est pas
  faite, sur toutes les versions. Le rang est celui du point ou de la ligne
  de la table, à partir de 1 ; ceux d'un remplissage peuvent être négatifs
  (``engine/fillpattern.py``).

Les fonctions du module sont pures ; les imports FreeCAD restent dans les
méthodes.
"""


def parse_skip(skip, signed=False):
    """Rangs demandés, sans doublon et triés : ``[(i, j)]`` ; ``signed`` :
    ils peuvent être négatifs."""
    from engine.kernel import KernelError
    if not isinstance(skip, (list, tuple)):
        raise KernelError("occurrences à sauter : liste de rangs attendue")
    ranks = set()
    for entry in skip:
        entry = [entry] if type(entry) is int else entry
        if (not isinstance(entry, (list, tuple)) or len(entry) not in (1, 2)
                or any(type(n) is not int or (n < 0 and not signed)
                       for n in entry)):
            raise KernelError("occurrences à sauter : liste de rangs attendue")
        rank = (entry[0], entry[1] if len(entry) == 2 else 0)
        if rank == (0, 0):
            raise KernelError("l'original d'une répétition ne se saute pas")
        ranks.add(rank)
    return sorted(ranks)


def rank_of_key(key):
    """Rangs d'une copie de corps d'après son repère (« 2 », « 2,1 »)."""
    first, _, second = str(key).partition(",")
    return int(first), int(second or 0)


def body_skip_ranks(entries, sources):
    """Rangs sautés pour tous les corps ``sources`` d'une répétition de
    corps ; ``entries`` : son ``skip``, « Corps#2,1 »."""
    by_source = {name: set() for name in sources}
    for entry in entries:
        source, _, key = entry.rpartition("#")
        if source in by_source:
            by_source[source].add(rank_of_key(key))
    return sorted(set.intersection(*by_source.values())) if by_source else []


def body_skip_entries(entries, sources, ranks, linear):
    """Le ``skip`` qui saute ``ranks`` pour tous les corps. Une copie
    supprimée à la main d'un seul des corps répétés le reste."""
    shared = set(body_skip_ranks(entries, sources))
    kept = [entry for entry in entries
            if rank_of_key(entry.rpartition("#")[2]) not in shared]
    # « 2,0 » devient « 2 » sans deuxième direction (``_rekey_copies``).
    asked = ["{}#{}".format(source, "{},{}".format(*rank) if linear
                            else rank[0])
             for source in sources for rank in ranks]
    return kept + [entry for entry in asked if entry not in kept]


class SkipInstancesMixin:
    """Occurrences à sauter : lire, poser, situer dans la vue."""

    def _can_skip(self):
        """FreeCAD sait-il sauter une occurrence d'une fonction répétée ?"""
        major, minor = (int(v) for v in self._app().Version()[:2])
        return (major, minor) >= (26, 3)

    @staticmethod
    def _skip_prop(pattern):
        """(propriété des rangs sautés, un seul rang par occurrence)."""
        if pattern.TypeId == "PartDesign::LinearPattern":
            return "SuppressedPositions", False
        return "SuppressedIndices", True

    def _skip_value(self, pattern, skip):
        """(propriété, valeur) qui saute ``skip`` dans ``pattern``."""
        from engine.kernel import KernelError
        prop, single = self._skip_prop(pattern)
        ranks = parse_skip(skip)
        if prop not in pattern.PropertiesList:
            raise KernelError(
                "sauter des occurrences d'une fonction demande FreeCAD 26.3 "
                "ou plus récent")
        if single:
            return prop, [i for i, j in ranks if j == 0]
        return prop, ranks

    def _skipped_ranks(self, pattern):
        """Rangs que FreeCAD saute dans une répétition de fonctions."""
        if pattern.TypeId == "PartDesign::Mirrored":
            return []
        prop, single = self._skip_prop(pattern)
        value = getattr(pattern, prop, None) or ()
        return [(int(i), 0) for i in value] if single else [
            (int(i), int(j)) for i, j in value]

    def _skip_state(self, pattern):
        """Rangs sautés d'une répétition de fonctions, pour la réédition :
        ceux des occurrences qu'elle a, l'original à part."""
        first = int(pattern.Occurrences)
        second = int(getattr(pattern, "Occurrences2", 1) or 1)
        return sorted([i, j] for i, j in self._skipped_ranks(pattern)
                      if i < first and j < second and (i, j) != (0, 0))

    # ---------- où elles sont ----------

    def _instance_points(self, pattern):
        """Où cliquer chaque occurrence, sautée ou non, l'original à part :
        ``[{"at": [i, j], "point": [x, y, z]}]``, dans le repère de la
        pièce. Vide quand on ne sait pas les situer, ou pas les sauter."""
        try:
            if "FreeSolidBodyPattern" in pattern.PropertiesList:
                return self._body_instance_points(pattern)
            if "FreeSolidBodyOp" in pattern.PropertiesList:
                return self._repeat_points(pattern)
            if getattr(pattern, "FreeSolidSpatspec", ""):
                return self._driven_instance_points(pattern)
            if (pattern.TypeId == "PartDesign::Mirrored"
                    or not self._can_skip()):
                return []
            seed = self._seed_center(pattern.Originals[0])
            outer = pattern.getParentGeoFeatureGroup().getGlobalPlacement()
            return [{"at": list(rank), "point": list(
                        outer.multVec(item[1].multVec(seed)))}
                    for rank, item in self._ranked_occurrences(pattern)
                    if rank != (0, 0)]
        except Exception:  # noqa: BLE001 — l'aperçu vaut mieux sans points
            return []

    @staticmethod
    def _seed_center(feature):
        """Centre de la fonction répétée, dans son corps : celui de son
        esquisse, sinon de la matière qu'elle ajoute ou enlève."""
        profile = getattr(feature, "Profile", None)
        sketch = profile[0] if isinstance(profile, tuple) else profile
        shape = getattr(sketch, "Shape", None)
        if shape is not None and not shape.isNull():
            return shape.BoundBox.Center
        return feature.Placement.multVec(feature.AddSubShape.BoundBox.Center)

    def _driven_instance_points(self, pattern):
        """Celles d'une répétition par esquisse, table, courbe ou
        remplissage."""
        frozen = self._sketch_pattern_frozen(pattern)
        center, items = self._sketch_pattern_occurrences(
            pattern.FreeSolidSpatspec, self._frozen_chain_base(frozen).Shape)
        outer = pattern.getParentGeoFeatureGroup().getGlobalPlacement()
        return [{"at": list(rank),
                 "point": list(outer.multVec(move.multVec(center)))}
                for rank, move in items]

    def _body_instance_points(self, host):
        spec = self._body_pattern_spec(host) or {}
        if spec.get("kind") == "mirror":
            return []
        source = self._require_doc().getObject(spec["sources"][0])
        center = source.getGlobalPlacement().multVec(
            self._pattern_source_at(host, source).Shape.BoundBox.Center)
        wanted = self._body_pattern_wanted(host, {**spec, "skip": []})
        return [{"at": list(rank_of_key(key)),
                 "point": list(placement.multVec(center))}
                for (name, key), (_, placement) in wanted.items()
                if name == source.Name]
