"""Répétition pilotée par esquisse : les fonctions choisies (la dernière
par défaut) recopiées sur chaque point d'une esquisse — comme dans les
modeleurs courants.

Le point de référence est le centre des fonctions répétées ; chaque copie
s'en déplace jusqu'à un point de l'esquisse, dans le plan de l'esquisse
(une fonction posée sur une face y reste). Un point confondu avec la
référence ne fait pas de copie : l'original y est déjà.

La copie d'une fonction est son outil (``AddSubShape``) : ajouté pour un
bossage, retiré pour un enlèvement. La forme est rangée dans l'historique
comme la nervure (``_commit_frozen``) et recalculée à chaque
reconstruction : elle suit l'esquisse et les fonctions répétées. Les
imports FreeCAD restent dans les méthodes ; ``parse_spec`` et
``format_spec`` sont testées en CI.

La répétition pilotée par table suit le même chemin : à la place de
l'esquisse, une table de décalages (X, Y, Z de chaque copie depuis
l'original, dans les axes de la pièce), rangée « @x,y,z/x,y,z ». Le long
d'une courbe : ``engine/curvepattern.py`` ; sur toute une face :
``engine/fillpattern.py``.

Occurrences à sauter (``skip``) : le rang du point ou de la ligne, à partir
de 1 (``engine/skipinstances.py``).
"""

from engine.curvepattern import parse_curve
from engine.fillpattern import parse_fill
from engine.skipinstances import parse_skip

#: Préfixe d'une table de décalages à la place d'une esquisse.
TABLE = "@"


def format_spec(sketch, features, skip=()):
    """« esquisse;fonction1,fonction2 » — rangé sur la forme figée et la
    fonction ; « ;2,5 » derrière quand des occurrences se sautent."""
    spec = "%s;%s" % (sketch, ",".join(str(name) for name in features))
    if skip:
        spec += ";" + ",".join(str(rank) for rank in skip)
    return spec


def parse_spec(spec):
    """(esquisse, [fonctions])."""
    sketch, _, rest = str(spec).partition(";")
    return sketch, [name for name in rest.partition(";")[0].split(",")
                    if name]


def spec_skip(spec):
    """Les rangs sautés de ``spec`` : ``[(i, j)]``. Une courbe et un
    remplissage les gardent avec leurs réglages."""
    source, _, rest = str(spec).partition(";")
    chosen = parse_curve(source) or parse_fill(source)
    if chosen is not None:
        return [tuple(rank) for rank in chosen.get("skip") or ()]
    return [(int(i), 0) for i in rest.partition(";")[2].split(",") if i]


def _coord(value):
    return ("%.6f" % float(value)).rstrip("0").rstrip(".") or "0"


def format_offsets(offsets):
    """« @x,y,z/x,y,z » — la source d'une répétition pilotée par table."""
    return TABLE + "/".join(
        ",".join(_coord(c) for c in (list(row) + [0, 0, 0])[:3])
        for row in offsets)


def parse_offsets(source):
    """[[x, y, z]…] d'une source de table ; None pour une esquisse."""
    if not str(source).startswith(TABLE):
        return None
    rows = []
    for part in str(source)[len(TABLE):].split("/"):
        if part:
            rows.append([float(c) for c in part.split(",")])
    return rows


def check_offsets(offsets):
    """Les lignes d'une table, en [x, y, z] ; message d'erreur sinon."""
    if not isinstance(offsets, (list, tuple)) or not offsets:
        return None, "la table est vide — ajoutez une ligne par copie"
    rows = []
    for row in offsets:
        if not isinstance(row, (list, tuple)) or not 1 <= len(row) <= 3:
            return None, "ligne de table invalide — X, Y, Z attendus"
        try:
            values = [float(c) for c in row]
        except (TypeError, ValueError):
            return None, "ligne de table invalide — X, Y, Z attendus"
        rows.append((values + [0.0, 0.0, 0.0])[:3])
    return rows, None


class SketchPatternMixin:
    """Ops : répétition pilotée par esquisse (création ; la réédition passe
    par ``set_params``)."""

    def _sketch_pattern_points(self, sketch):
        """Les points de l'esquisse, dans le repère de la pièce."""
        from engine.kernel import KernelError
        import FreeCAD
        points = []
        for geo in sketch.Geometry:
            if type(geo).__name__ == "Point":
                points.append(sketch.Placement.multVec(
                    FreeCAD.Vector(geo.X, geo.Y, geo.Z)))
        if not points:
            raise KernelError("l'esquisse n'a aucun point — placez un "
                              "point à chaque copie")
        return points

    def _sketch_pattern_tools(self, names):
        """[(outil, ajout ?)] des fonctions répétées."""
        from engine.kernel import KernelError
        doc = self._require_doc()
        tools = []
        for name in names:
            obj = doc.getObject(name)
            if obj is None:
                raise KernelError("fonction inconnue : {}".format(name))
            if not (obj.isDerivedFrom("PartDesign::FeatureAddSub")
                    or self._repeats_features(obj)):
                raise KernelError(
                    "« {} » n'ajoute ni n'enlève de matière — répétez un "
                    "bossage, un enlèvement ou un perçage".format(obj.Label))
            tools += self._repeated_shapes(obj)
        return tools

    def _sketch_pattern_occurrences(self, spec, base_shape, tools=None):
        """``(centre de l'original, [(rangs, placement)])`` de chaque copie
        ``spec``, sautée ou non, sans celle qui tombe sur l'original.
        ``base_shape`` : la pièce d'avant la répétition."""
        from engine.kernel import KernelError
        import FreeCAD
        name, names = parse_spec(spec)
        tools = tools or self._sketch_pattern_tools(names)
        box = FreeCAD.BoundBox()
        for tool, _ in tools:
            box.add(tool.BoundBox)
        reference = box.Center
        curve = parse_curve(name)
        if curve is not None:
            return reference, [((i, 0), move) for i, move in enumerate(
                self._curve_pattern_moves(base_shape, curve, tools), 1)]
        fill = parse_fill(name)
        offsets = parse_offsets(name)
        if fill is not None:
            reference, shifts = self._fill_occurrences(base_shape, fill,
                                                       tools)
        elif offsets is not None:
            shifts = [((i, 0), FreeCAD.Vector(*row))
                      for i, row in enumerate(offsets, 1)]
        else:
            sketch = self._require_doc().getObject(name)
            if sketch is None or sketch.TypeId != "Sketcher::SketchObject":
                raise KernelError("esquisse inconnue : {}".format(name))
            normal = sketch.Placement.Rotation.multVec(
                FreeCAD.Vector(0, 0, 1))
            shifts = []
            for i, point in enumerate(self._sketch_pattern_points(sketch), 1):
                shift = point - reference
                shifts.append(((i, 0), shift - normal * shift.dot(normal)))
        return reference, [
            (rank, FreeCAD.Placement(shift, FreeCAD.Rotation()))
            for rank, shift in shifts if shift.Length >= 1e-6]

    def _sketch_pattern_moves(self, spec, tools, base_shape):
        """Le placement de chaque copie que ``spec`` fait."""
        from engine.kernel import KernelError
        _, items = self._sketch_pattern_occurrences(spec, base_shape, tools)
        skipped = set(spec_skip(spec))
        moves = [move for rank, move in items if rank not in skipped]
        if items and not moves:
            raise KernelError("toutes les copies sont sautées — gardez-en au "
                              "moins une")
        return moves

    def _earlier_originals(self, owner, features):
        """Les noms des fonctions re-choisies de la répétition ``owner`` ;
        refus de celles qui viennent après elle."""
        from engine.kernel import KernelError
        picked = self._pattern_originals(features)
        group = list(owner.getParentGeoFeatureGroup().Group)
        for original in picked:
            if (original in group
                    and group.index(original) >= group.index(owner)):
                raise KernelError(
                    "{} vient après la répétition".format(original.Label))
        return [obj.Name for obj in picked]

    def _sketch_patterned(self, base_shape, spec):
        """La pièce ``base_shape`` avec les copies ``spec``."""
        from engine.kernel import KernelError
        name, names = parse_spec(spec)
        if not names:
            raise KernelError("choisissez au moins une fonction à répéter")
        tools = self._sketch_pattern_tools(names)
        added, removed = [], []
        for move in self._sketch_pattern_moves(spec, tools, base_shape):
            for tool, additive in tools:
                copy = tool.copy()
                copy.Placement = move.multiply(copy.Placement)
                (added if additive else removed).append(copy)
        if not added and not removed:
            raise KernelError(
                "toutes les copies tombent sur l'original — décalez-les"
                if parse_offsets(name) is not None else
                "tous les points sont sur l'original — placez-en ailleurs")
        try:
            result = base_shape
            if added:
                result = result.fuse(added)
            if removed:
                result = result.cut(removed)
            result = result.removeSplitter()
        except Exception:  # noqa: BLE001
            result = None
        if (result is None or result.isNull() or not result.Solids
                or not result.isValid()):
            raise KernelError("le modeleur ne sait pas poser ces copies")
        if abs(result.Volume - base_shape.Volume) < 1e-9:
            raise KernelError("les copies ne changent pas la pièce — "
                              "les points sont-ils sur la pièce ?")
        return result

    def add_sketch_pattern(self, sketch=None, features=None, skip=None):
        """Recopie ``features`` (sinon la dernière fonction de matière) sur
        chaque point de l'esquisse ``sketch`` (sinon la dernière libre),
        sauf ceux de rang ``skip``."""
        tip = self._solid_tip("une répétition demande un solide")
        source = (self._get_sketch(str(sketch)) if sketch
                  else self._latest_sketch())
        originals = self._pattern_originals(features)
        spec = format_spec(source.Name, [obj.Name for obj in originals],
                           self._single_ranks(skip))
        stamps = {"spatbase": tip.Name, "spat": spec}
        result = self._frozen_result(stamps, tip.Shape)
        tree = self._commit_frozen(tip, result, stamps,
                                   "Répétition pilotée par esquisse",
                                   {"spatspec": spec})
        source.Visibility = False
        return tree

    @staticmethod
    def _single_ranks(skip):
        """Les occurrences à sauter d'une esquisse, d'une table ou d'une
        courbe : un seul rang chacune."""
        return [i for i, j in parse_skip(skip or ()) if not j]

    def add_table_pattern(self, offsets, features=None, skip=None):
        """Recopie ``features`` (sinon la dernière fonction de matière) à
        chaque décalage ``offsets`` ([[x, y, z]…] depuis l'original), sauf
        ceux de rang ``skip``."""
        from engine.kernel import KernelError
        rows, error = check_offsets(offsets)
        if error:
            raise KernelError(error)
        tip = self._solid_tip("une répétition demande un solide")
        originals = self._pattern_originals(features)
        spec = format_spec(format_offsets(rows),
                           [obj.Name for obj in originals],
                           self._single_ranks(skip))
        stamps = {"spatbase": tip.Name, "spat": spec}
        result = self._frozen_result(stamps, tip.Shape)
        return self._commit_frozen(tip, result, stamps,
                                   "Répétition pilotée par table",
                                   {"spatspec": spec})

    def _sketch_pattern_frozen(self, owner):
        """La forme figée d'une répétition pilotée par esquisse."""
        from engine.kernel import KernelError
        for obj in getattr(owner, "Group", None) or ():
            base = getattr(obj, "BaseFeature", None)
            if getattr(base, "FreeSolidSpatbase", ""):
                return base
        raise KernelError("répétition incomplète — la forme est absente")

    def _sketch_pattern_state(self, owner):
        """Ligne d'arbre : son esquisse et ses fonctions ; None pour une
        autre fonction."""
        spec = getattr(owner, "FreeSolidSpatspec", "")
        if not spec:
            return None
        sketch, names = parse_spec(spec)
        if (parse_offsets(sketch) is not None
                or parse_curve(sketch) is not None
                or parse_fill(sketch) is not None):
            return None
        return {"sketch": sketch, "features": names,
                "skip": [list(rank) for rank in spec_skip(spec)]}

    def _table_pattern_state(self, owner):
        """Ligne d'arbre : ses décalages et ses fonctions ; None pour une
        autre fonction."""
        spec = getattr(owner, "FreeSolidSpatspec", "")
        source, names = parse_spec(spec)
        offsets = parse_offsets(source) if spec else None
        if offsets is None:
            return None
        return {"offsets": offsets, "features": names,
                "skip": [list(rank) for rank in spec_skip(spec)]}

    def _set_sketch_pattern_params(self, owner, values):
        """``set_params`` : ``features``, re-choisies ; ``skip``, les
        occurrences à sauter ; ``offsets`` pour une table. La forme se
        recalcule sur la fonction d'avant ; un refus la laisse telle
        quelle."""
        from engine.kernel import KernelError
        if self._curve_pattern_state(owner) is not None:
            return self._set_curve_pattern_params(owner, values)
        if self._fill_pattern_state(owner) is not None:
            return self._set_fill_pattern_params(owner, values)
        frozen = self._sketch_pattern_frozen(owner)
        sketch, names = parse_spec(frozen.FreeSolidSpat)
        table = parse_offsets(sketch) is not None
        for key in values:
            if (key not in ("features", "skip")
                    and not (table and key == "offsets")):
                raise KernelError(
                    "propriété non éditable : {}".format(key))
        skip = [i for i, _ in spec_skip(frozen.FreeSolidSpat)]
        if "offsets" in values:
            rows, error = check_offsets(values["offsets"])
            if error:
                raise KernelError(error)
            sketch = format_offsets(rows)
        if "skip" in values:
            skip = self._single_ranks(values["skip"])
        if table:
            # Une ligne de moins ne laisse pas son rang derrière elle.
            count = len(parse_offsets(sketch))
            skip = [rank for rank in skip if rank <= count]
        if "features" in values:
            names = self._earlier_originals(owner, values["features"])
        spec = format_spec(sketch, names, skip)
        base = self._frozen_chain_base(frozen)
        if base is None:
            raise KernelError("répétition incomplète — la forme est absente")
        return self._restamp_frozen(
            owner, base.Shape, {"spatbase": base.Name, "spat": spec},
            {"spatspec": spec},
            "Répétition pilotée par table" if table
            else "Répétition pilotée par esquisse")
