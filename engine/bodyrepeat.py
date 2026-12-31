"""Répéter des corps entiers par une esquisse, une table, le long d'une
courbe ou sur toute une face.

Une fonction de ``engine/bodyops.py`` (``op`` : ``repeat``) : chaque copie
est un corps qui naît d'elle et suit sa source. Où les copies se posent
vient des répétitions de fonctions, sans rien refaire :
``engine/sketchpattern.py``, ``curvepattern.py``, ``fillpattern.py``. Les
corps répétés y tiennent la place des fonctions : le point de référence est
le centre de leur encombrement commun.

Réglages rangés : ``by`` (le genre) ; ``source``, une esquisse ou une table
(``format_offsets``) avec ``skip``, les rangs sautés ; ou ``chosen``, les
réglages d'une courbe ou d'un remplissage, leurs sauts compris ; ``on``, le
corps des arêtes suivies ou de la face remplie.

Pas d'import FreeCAD au niveau du module.
"""

from engine.curvepattern import format_curve
from engine.fillpattern import OFF_FACE, format_fill
from engine.sketchpattern import (
    check_offsets, format_offsets, format_spec, parse_offsets,
)

#: Genres, et le libellé de la ligne de l'arbre.
REPEAT_LABELS = {
    "sketch": "Répétition de corps par esquisse",
    "table": "Répétition de corps par table",
    "curve": "Répétition de corps sur courbe",
    "fill": "Remplissage de corps",
}

#: Ce que chaque genre reçoit, dans les mots de la répétition de fonctions.
REPEAT_KEYS = {
    "sketch": ("sketch", "skip"),
    "table": ("offsets", "skip"),
    "curve": ("curve", "edges", "edge_body", "count", "spacing", "reversed",
              "align", "skip"),
    "fill": ("face", "face_body", "spacing", "margin", "layout", "axis",
             "edge", "skip"),
}

#: Copies au plus, tous corps compris.
MAX_BORN = 1000


def repeat_problem(by, params):
    """Le refus d'un genre ou d'une clé inconnus, ou None."""
    if by not in REPEAT_KEYS:
        return "répétition inconnue « {} » — attendu : {}".format(
            by, ", ".join(REPEAT_KEYS))
    for key in params:
        if key not in REPEAT_KEYS[by]:
            return "propriété non éditable : {}".format(key)
    return None


def repeat_source(spec):
    """La source, comme la range une répétition de fonctions."""
    if spec["by"] == "curve":
        return format_spec(format_curve(spec["chosen"]), ())
    if spec["by"] == "fill":
        return format_spec(format_fill(spec["chosen"]), ())
    return format_spec(spec["source"], (), spec.get("skip") or ())


def rank_key(rank):
    """Le repère d'une copie : « 3 », ou « -1,2 » dans une trame."""
    return ("{},{}" if rank[1] else "{}").format(*rank)


class BodyRepeatMixin:
    """Op : répéter des corps par esquisse, table, courbe ou remplissage."""

    def add_repeat_bodies(self, by, bodies=None, **params):
        """Répéter des corps entiers. ``by`` : ``sketch`` (un point par
        copie de l'esquisse ``sketch``, sinon la dernière libre), ``table``
        (``offsets``), ``curve`` (``curve`` ou ``edges``, celles du corps
        ``edge_body``, ``count``, ``spacing``…) ou ``fill`` (``face``, celle
        du corps ``face_body``, ``spacing``, ``margin``…) : les mots des
        répétitions de fonctions."""
        from engine.kernel import KernelError
        problem = repeat_problem(by, params)
        if problem:
            raise KernelError(problem)
        return self._add_body_op("repeat", bodies, {"by": by, **params})

    # ---------- réglages ----------

    def _repeat_shapes(self, spec, host=None):
        """Les corps répétés, tels qu'ils sont avant ``host``."""
        doc = self._require_doc()
        if host is not None:
            return [self._body_op_base(host, doc.getObject(name)).Shape
                    for name in spec["bodies"]]
        return [doc.getObject(name).Shape for name in spec["bodies"]]

    def _resolve_repeat(self, spec, host=None):
        """Vérifie les réglages demandés (``asked``) et les range."""
        from engine.kernel import KernelError
        asked = spec.pop("asked", {})
        by = spec["by"]
        if by == "sketch":
            if "sketch" in asked or "source" not in spec:
                sketch = (self._get_sketch(str(asked["sketch"]))
                          if asked.get("sketch") else self._latest_sketch())
                if host is not None:
                    self._refuse_later_source(host, sketch)
                spec["source"] = sketch.Name
        elif by == "table":
            if "offsets" in asked or "source" not in spec:
                rows, error = check_offsets(asked.get("offsets"))
                if error:
                    raise KernelError(error)
                spec["source"] = format_offsets(rows)
        else:
            self._resolve_repeat_picks(spec, asked, host)
            return
        if "skip" in asked:
            spec["skip"] = self._single_ranks(asked["skip"])
        if by == "table":
            count = len(parse_offsets(spec["source"]))
            spec["skip"] = [r for r in spec.get("skip") or () if r <= count]

    def _resolve_repeat_picks(self, spec, asked, host):
        """Courbe et remplissage : leurs réglages, sur la pièce au rang."""
        before = spec.get("chosen")
        body = asked.pop("face_body" if spec["by"] == "fill"
                         else "edge_body", None)
        if asked.get("edges") or asked.get("face") is not None \
                or not spec.get("on"):
            spec["on"] = self._edge_body(body).Name
        needs_shape = (spec["by"] == "fill" or asked.get("edges")
                       or (before and before.get("edges")
                           and not asked.get("curve")))
        base = (self._picks_feature(host, spec).Shape if needs_shape
                else None)
        tools = [(shape, True) for shape in self._repeat_shapes(spec, host)]
        if spec["by"] == "fill":
            spec["chosen"] = self._fill_pattern_spec(asked, base, before,
                                                     host)
            return
        if asked.get("curve") and host is not None:
            self._refuse_later_source(
                host, self._pattern_curve(asked["curve"]))
        spec["chosen"] = self._curve_pattern_spec(asked, base, (), before,
                                                  tools)

    def _repeat_tool(self, spec):
        """Le nom de l'esquisse ou de la courbe suivie, ou None."""
        if spec["by"] == "sketch":
            return spec["source"]
        return (spec.get("chosen") or {}).get("curve")

    # ---------- copies ----------

    def _repeat_occurrences(self, spec, shapes, host):
        """``(référence, [(rangs, placement)])``, sautées ou non."""
        from engine.bodypicks import picks_of
        from engine.kernel import KernelError
        base = (self._picks_feature(host, spec).Shape
                if any(picks_of(spec)) else None)
        try:
            return self._sketch_pattern_occurrences(
                repeat_source(spec), base, [(shape, True)
                                            for shape in shapes])
        except KernelError as exc:
            if str(exc) != OFF_FACE:
                raise
            raise KernelError("le corps à répéter ne touche pas cette face "
                              "— choisissez la face où il est posé") from None

    def _repeat_born(self, spec, bases, host):
        """Les corps qui naissent : ``{(source, repère): (forme, nom,
        aspect)}``."""
        from engine.kernel import KernelError
        from engine.sketchpattern import spec_skip
        doc = self._require_doc()
        shapes = {name: base.Shape for name, base in bases.items()}
        _, places = self._repeat_occurrences(spec, shapes.values(), host)
        if not places:
            raise KernelError(
                "toutes les copies tombent sur l'original — décalez-les"
                if spec["by"] == "table" else
                "tous les points sont sur l'original — placez-en ailleurs")
        skipped = set(spec_skip(repeat_source(spec)))
        kept = [(rank, move) for rank, move in places if rank not in skipped]
        if not kept:
            raise KernelError("toutes les copies sont sautées — gardez-en au "
                              "moins une")
        if len(kept) * len(shapes) > MAX_BORN:
            raise KernelError("plus de {} copies — augmentez le pas".format(
                MAX_BORN))
        born = {}
        for name, shape in shapes.items():
            body = doc.getObject(name)
            looks = self._body_looks(body)
            for number, (rank, move) in enumerate(kept, start=2):
                born[(name, rank_key(rank))] = (
                    shape.transformed(move.toMatrix(), True),
                    "{} ({})".format(body.Label, number), looks)
        return born

    def _repeat_points(self, host):
        """Où cliquer chaque copie, sautée ou non (``skipinstances.py``)."""
        spec = self._body_op_spec(host)
        center, places = self._repeat_occurrences(
            spec, self._repeat_shapes(spec, host), host)
        return [{"at": list(rank), "point": list(move.multVec(center))}
                for rank, move in places]

    def _repeat_state(self, spec):
        """Les réglages, dans les mots de la création."""
        by = spec["by"]
        if by in ("sketch", "table"):
            state = {"by": by, "skip": [[r, 0] for r in
                                        spec.get("skip") or ()]}
            if by == "table":
                state["offsets"] = parse_offsets(spec["source"])
            else:
                state["sketch"] = spec["source"]
            return state
        chosen = spec["chosen"]
        state = {**{key: chosen.get(key) for key in REPEAT_KEYS[by]
                    if key not in ("face_body", "edge_body")},
                 "by": by, "skip": chosen.get("skip") or []}
        if by == "fill":
            label = self._axis_label(chosen.get("axis"))
            if label is not None:
                state["axis_label"] = label
            return {**state, **self._pick_owner_state(spec, "face")}
        state["reversed"] = bool(chosen.get("reversed"))
        if chosen.get("edges"):
            state.update(self._pick_owner_state(spec, "edge"))
        if chosen.get("curve"):
            curve = self._require_doc().getObject(chosen["curve"])
            state["curve"] = {
                "name": chosen["curve"],
                "label": getattr(curve, "Label", chosen["curve"]),
                "sketch": getattr(curve, "TypeId", "")
                == "Sketcher::SketchObject"}
        return state

    def _repeat_hosts(self):
        """``[(hôte, réglages)]`` des répétitions de corps d'ici."""
        found = [(o, self._body_op_spec(o)) for o in self._body_op_hosts()]
        return [(o, spec) for o, spec in found
                if spec is not None and spec["op"] == "repeat"]
