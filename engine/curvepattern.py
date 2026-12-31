"""Répétition le long d'une courbe : les fonctions choisies (la dernière
par défaut) recopiées le long d'une esquisse, d'une courbe 3D ou d'arêtes
de la pièce qui se suivent — comme dans les modeleurs courants.

- Départ : le point de la courbe le plus proche du centre des fonctions
  répétées. L'original y compte pour la première occurrence ; il garde son
  écart à la courbe, et ses copies aussi.
- Sens : le côté le plus long d'une courbe ouverte (``away``, choisi à la
  création et quand la courbe se re-choisit) ; ``reversed`` prend l'autre.
- Pas : régulier jusqu'au bout de la courbe (tout le tour d'une courbe
  fermée), ou une distance mesurée le long de la courbe (``spacing``).
- Orientation : ``follow`` tourne chaque copie avec la courbe ; ``keep``
  garde celle de l'original. Sur une hélice, suivre est un vissage. Sur une
  autre courbe gauche, la copie tourne avec la tangente, sans vriller
  autour d'elle.

Même chemin que les répétitions pilotées par esquisse et par table
(``engine/sketchpattern.py``) : à la place de l'esquisse, la courbe et ses
réglages en JSON, précédés de « ~ ». Les copies se recalculent à chaque
reconstruction. Les arêtes sont celles de la fonction d'avant.

Les fonctions du module sont pures, testées en CI ; les imports FreeCAD
restent dans les méthodes.
"""

import json

#: Préfixe d'une courbe à la place d'une esquisse de points.
CURVE = "~"

#: Orientation des copies.
ALIGNMENTS = ("follow", "keep")

#: Points par arête courbe où l'orientation se reporte.
_SAMPLES = 48


def format_curve(spec):
    """« ~{…} » — la source d'une répétition le long d'une courbe."""
    return CURVE + json.dumps(spec, sort_keys=True, separators=(",", ":"))


def parse_curve(source):
    """Les réglages d'une source de courbe ; None pour une autre."""
    if not str(source).startswith(CURVE):
        return None
    return json.loads(str(source)[len(CURVE):])


def stations(length, start, count, spacing=None, closed=False,
             backward=False):
    """Abscisses des copies le long d'une courbe de longueur ``length``,
    sans l'original (en ``start``) : ``(abscisses, erreur)``.

    Une abscisse d'une courbe fermée peut dépasser 0 ou ``length`` : elle
    en fait le tour."""
    room = length if closed else (start if backward else length - start)
    if spacing is None:
        step = room / (count if closed else count - 1)
    else:
        step = spacing
    if step < 1e-6:
        return [], ("l'original est au bout de la courbe — inversez le sens")
    reach = step * (count if closed else count - 1)
    # Une courbe fermée finit où elle commence : la dernière copie y
    # tomberait sur l'original.
    if closed and spacing is not None:
        reach = step * (count - 1)
        if reach > length - 1e-6:
            return [], _too_short(count, reach, length)
    elif reach > room + 1e-6:
        return [], _too_short(count, reach, room)
    sign = -1 if backward else 1
    return [start + sign * step * i for i in range(1, count)], None


def _too_short(count, reach, room):
    return ("la courbe est trop courte : {} occurrences demandent {} mm, il "
            "en reste {}".format(count, _mm(reach), _mm(room)))


def _mm(value):
    return ("%.2f" % value).rstrip("0").rstrip(".")


def _matching_edges(old, shape):
    """Les numéros sur ``shape`` de l'arête ``old``, entière, rognée ou
    coupée."""
    from engine.pickrepair import same_edge
    return [i for i, edge in enumerate(shape.Edges) if same_edge(old, edge)]


class _Path:
    """Des arêtes qui se suivent, parcourues d'un bout à l'autre."""

    def __init__(self, edges):
        self.edges = []   # [(arête, dans son sens ?, abscisse du début)]
        total = 0.0
        ends = [(e.valueAt(e.FirstParameter), e.valueAt(e.LastParameter))
                for e in edges]
        for i, edge in enumerate(edges):
            first, last = ends[i]
            if i:
                forward = ((first - here).Length <= (last - here).Length)
            elif len(edges) > 1:
                forward = (min((last - p).Length for p in ends[1])
                           <= min((first - p).Length for p in ends[1]))
            else:
                forward = True
            here = last if forward else first
            self.edges.append((edge, forward, total))
            total += edge.Length
        self.length = total
        begin = ends[0][0] if self.edges[0][1] else ends[0][1]
        self.closed = (begin - here).Length < 1e-6

    def _locate(self, s):
        """(rang, abscisse sur l'arête) du point d'abscisse ``s``."""
        s = s % self.length if self.closed else min(max(s, 0.0), self.length)
        for i in range(len(self.edges) - 1, -1, -1):
            if s >= self.edges[i][2] - 1e-9:
                return i, min(max(s - self.edges[i][2], 0.0),
                              self.edges[i][0].Length)
        return 0, 0.0

    def _at(self, i, along):
        edge, forward, _ = self.edges[i]
        return edge.getParameterByLength(
            along if forward else edge.Length - along)

    def point(self, s):
        i, along = self._locate(s)
        return self.edges[i][0].valueAt(self._at(i, along))

    def tangent_on(self, i, along):
        edge, forward, _ = self.edges[i]
        tangent = edge.derivative1At(self._at(i, along))
        if tangent.Length < 1e-12:
            tangent = edge.tangentAt(self._at(i, along))
        tangent.normalize()
        return tangent if forward else tangent * -1

    def nearest(self, point):
        """L'abscisse du point de la courbe le plus proche de ``point``."""
        import Part
        spot = Part.Vertex(point)
        best = None
        for edge, forward, begin in self.edges:
            distance, pairs, _ = edge.distToShape(spot)
            if best is not None and distance > best[0] - 1e-9:
                continue
            best = (distance, begin + self._along(edge, forward,
                                                  pairs[0][0]))
        return best[1]

    @staticmethod
    def _along(edge, forward, point):
        """L'abscisse sur ``edge`` d'un de ses points."""
        length = edge.Length
        if type(edge.Curve).__name__ == "Line":
            first = edge.valueAt(edge.getParameterByLength(0.0))
            along = (point - first).Length
        else:
            param = edge.Curve.parameter(point)
            low, high = edge.getParameterByLength(0.0), \
                edge.getParameterByLength(length)
            period = getattr(edge.Curve, "period", None)
            if callable(period) and edge.Curve.isPeriodic():
                turn = period()
                while param < min(low, high) - 1e-9:
                    param += turn
                while param > max(low, high) + 1e-9:
                    param -= turn
            down, up = 0.0, length
            rising = high >= low
            for _ in range(60):
                middle = (down + up) / 2
                if (edge.getParameterByLength(middle) < param) == rising:
                    down = middle
                else:
                    up = middle
            along = (down + up) / 2
        return along if forward else length - along

    def _helix(self):
        """La courbe est-elle une hélice ? Gauche, de courbure constante,
        sans pli à ses raccords."""
        values, ends = [], []
        for i, (edge, _, _) in enumerate(self.edges):
            if type(edge.Curve).__name__ in ("Line", "Circle"):
                return False
            spots = [edge.Length * k / 8 for k in range(9)]
            for along in spots:
                values.append(edge.curvatureAt(self._at(i, along)))
            if values[-1] < 1e-9:
                return False
            frames = [self._frame_on(i, a) for a in spots]
            # Une hélice tourne aussi hors de son plan : son binormal.
            if (frames[0][2] - frames[1][2]).Length < 1e-6:
                return False
            ends.append((frames[0], frames[-1]))
        mean = sum(values) / len(values)
        if any(abs(v - mean) > 0.01 * mean for v in values):
            return False
        return all((a[1][k] - b[0][k]).Length < 1e-2
                   for a, b in zip(ends, ends[1:]) for k in (0, 1))

    def _frame_on(self, i, along):
        """(tangente, normale, binormale) sur l'arête ``i``."""
        edge = self.edges[i][0]
        tangent = self.tangent_on(i, along)
        normal = edge.normalAt(self._at(i, along))
        normal = (normal - tangent * normal.dot(tangent)).normalize()
        return tangent, normal, tangent.cross(normal)

    def turns(self, start, targets):
        """La rotation de la courbe entre ``start`` et chaque abscisse de
        ``targets`` (elles s'éloignent toutes du même côté)."""
        import FreeCAD as App
        if self._helix():
            def frame(s):
                t, n, b = self._frame_on(*self._locate(s))
                return App.Rotation(t, n, b, "XYZ")
            back = frame(start).inverted()
            return [frame(s).multiply(back) for s in targets]
        total = App.Rotation()
        out = []
        here = start
        way = 1 if not targets or targets[-1] >= start else -1
        last = None
        for target in targets:
            for tangent in self._tangents(here, target, way):
                if last is not None and (tangent - last).Length > 1e-12:
                    total = App.Rotation(last, tangent).multiply(total)
                last = tangent
            here = target
            out.append(App.Rotation(total))
        return out

    def _tangents(self, start, target, way):
        """Les tangentes de ``start`` à ``target``, dans le sens ``way`` :
        les deux de part et d'autre d'un coin."""
        spots = []
        rounds = [0]
        if self.closed:
            low = int(min(start, target) // self.length)
            high = int(max(start, target) // self.length)
            rounds = range(low, high + 1)
        a, b = min(start, target), max(start, target)
        for turn in rounds:
            for i, (edge, _, begin) in enumerate(self.edges):
                begin += turn * self.length
                low, high = max(a, begin), min(b, begin + edge.Length)
                if high - low <= 1e-7:
                    continue
                steps = (1 if type(edge.Curve).__name__ == "Line"
                         else _SAMPLES)
                spots += [self.tangent_on(
                    i, min(low - begin + (high - low) * k / steps,
                           edge.Length)) for k in range(steps + 1)]
        return spots if way > 0 else spots[::-1]


class CurvePatternMixin:
    """Ops : répétition le long d'une courbe (création ; la réédition passe
    par ``set_params``)."""

    #: Le lien de la forme figée vers les arêtes suivies, et leur forme.
    _CURVE_LINK = "FreeSolidSpatedges"
    _CURVE_SHAPE = "FreeSolidSpatpath"

    def _curve_pattern_path(self, base_shape, spec):
        """La courbe de ``spec``, dans le repère du corps."""
        import Part
        from engine.kernel import KernelError
        edges = spec.get("edges")
        if edges:
            known = base_shape.Edges
            for index in edges:
                if not 0 <= index < len(known):
                    raise KernelError("une arête de la courbe n'existe plus "
                                      "— choisissez-la à nouveau")
            picked = [known[index] for index in edges]
        else:
            curve = self._pattern_curve(spec.get("curve"))
            shape = curve.Shape.copy()
            shape.Placement = (
                self._require_body().getGlobalPlacement().inverse()
                .multiply(curve.getGlobalPlacement())
                .multiply(curve.Placement.inverse())
                .multiply(shape.Placement))
            picked = shape.Edges
        chains = Part.sortEdges(picked)
        if len(chains) != 1:
            raise KernelError("la courbe doit être d'un seul tenant — "
                              "choisissez des arêtes qui se suivent")
        return _Path(chains[0])

    def _pattern_curve(self, name):
        """L'esquisse ou la courbe 3D ``name``."""
        from engine.kernel import KernelError
        curve = self._require_doc().getObject(str(name)) if name else None
        shape = getattr(curve, "Shape", None)
        if (curve is None or curve.TypeId not in (
                "Sketcher::SketchObject", *self._RAIL_CURVES)
                or shape is None or shape.isNull() or not shape.Edges
                or shape.Faces):
            raise KernelError("choisissez une courbe : une esquisse, une "
                              "courbe 3D ou des arêtes qui se suivent")
        return curve

    def _curve_pattern_start(self, base_shape, spec, tools):
        """(courbe, abscisse de l'original)."""
        import FreeCAD as App
        path = self._curve_pattern_path(base_shape, spec)
        box = App.BoundBox()
        for tool, _ in tools:
            box.add(tool.BoundBox)
        return path, path.nearest(box.Center)

    def _curve_pattern_moves(self, base_shape, spec, tools):
        """Le déplacement de chaque copie depuis l'original."""
        import FreeCAD as App
        from engine.kernel import KernelError
        path, start = self._curve_pattern_start(base_shape, spec, tools)
        places, error = stations(
            path.length, start, spec["count"], spec.get("spacing"),
            path.closed, bool(spec.get("away")) != bool(spec.get("reversed")))
        if error:
            raise KernelError(error)
        origin = path.point(start)
        turns = (path.turns(start, places) if spec.get("align") == "follow"
                 else [App.Rotation() for _ in places])
        return [App.Placement(path.point(s) - turn.multVec(origin), turn)
                for s, turn in zip(places, turns)]

    def _curve_pattern_spec(self, values, base_shape, names, before=None,
                            tools=None):
        """Les réglages vérifiés de ``values`` (les mots de la création),
        sur ceux d'avant à la réédition."""
        from engine.kernel import KernelError
        spec = dict(before or {"align": "follow", "reversed": False})
        if values.get("edges"):
            edges = values["edges"]
            if (not isinstance(edges, (list, tuple))
                    or any(type(e) is not int for e in edges)):
                raise KernelError("arêtes invalides")
            spec["edges"] = list(dict.fromkeys(edges))
            spec.pop("curve", None)
        elif values.get("curve"):
            spec["curve"] = self._pattern_curve(values["curve"]).Name
            spec.pop("edges", None)
        elif before is None or "edges" in values or "curve" in values:
            raise KernelError("choisissez une courbe : une esquisse, une "
                              "courbe 3D ou des arêtes qui se suivent")
        if "count" in values:
            try:
                spec["count"] = int(values["count"])
            except (TypeError, ValueError):
                raise KernelError("au moins 2 occurrences")
        if spec.get("count", 0) < 2:
            raise KernelError("au moins 2 occurrences")
        if "spacing" in values:
            spacing = values["spacing"]
            if spacing is None:
                spec.pop("spacing", None)
            else:
                try:
                    spec["spacing"] = float(spacing)
                except (TypeError, ValueError):
                    raise KernelError("réseau : distance invalide")
                if not spec["spacing"] > 0:
                    raise KernelError("réseau : distance invalide")
        if "reversed" in values:
            spec["reversed"] = bool(values["reversed"])
        if "align" in values:
            if values["align"] not in ALIGNMENTS:
                raise KernelError(
                    "orientation inconnue « {} » — attendu : {}".format(
                        values["align"], ", ".join(ALIGNMENTS)))
            spec["align"] = values["align"]
        if "skip" in values:
            spec["skip"] = [[i, 0] for i in self._single_ranks(values["skip"])]
        # Une occurrence de moins ne laisse pas son rang derrière elle.
        spec["skip"] = [rank for rank in spec.get("skip") or ()
                        if rank[0] < spec["count"]]
        if not spec["skip"]:
            del spec["skip"]
        if before is None or "edges" in values or "curve" in values:
            path, start = self._curve_pattern_start(
                base_shape, spec,
                tools or self._sketch_pattern_tools(names))
            spec["away"] = (not path.closed
                            and start > path.length / 2 + 1e-6)
        return spec

    def add_curve_pattern(self, count, curve=None, edges=None, spacing=None,
                          reversed=False, align="follow", features=None,
                          skip=None):
        """Recopie ``features`` (sinon la dernière fonction de matière) le
        long de ``curve`` (une esquisse ou une courbe 3D) ou des arêtes
        ``edges`` de la pièce : ``count`` occurrences, original compris,
        réparties sur la courbe ou tous les ``spacing`` mm, sauf celles de
        rang ``skip``."""
        from engine.sketchpattern import format_spec
        tip = self._solid_tip("une répétition demande un solide")
        names = [obj.Name for obj in self._pattern_originals(features)]
        chosen = self._curve_pattern_spec(
            {"curve": curve, "edges": edges, "count": count,
             "spacing": spacing, "reversed": reversed, "align": align,
             "skip": skip},
            tip.Shape, names)
        spec = format_spec(format_curve(chosen), names)
        stamps = {"spatbase": tip.Name, "spat": spec}
        result = self._frozen_result(stamps, tip.Shape)
        used = self._consumed_sketches()
        tree = self._commit_frozen(tip, result, stamps,
                                   "Répétition le long d'une courbe",
                                   {"spatspec": spec})
        if chosen.get("edges"):
            self._link_curve_edges(self._require_body().Tip, tip, spec)
        source = self._require_doc().getObject(chosen.get("curve") or "")
        if (source is not None and source.Name not in used
                and source.TypeId == "Sketcher::SketchObject"):
            source.Visibility = False
        return tree

    def _curve_pattern_state(self, owner):
        """Ligne d'arbre : sa courbe, ses réglages et ses fonctions ; None
        pour une autre fonction."""
        from engine.sketchpattern import parse_spec
        source, names = parse_spec(getattr(owner, "FreeSolidSpatspec", ""))
        spec = parse_curve(source)
        if spec is None:
            return None
        state = {"count": spec["count"], "spacing": spec.get("spacing"),
                 "reversed": bool(spec.get("reversed")),
                 "align": spec.get("align", "follow"), "features": names,
                 "skip": spec.get("skip") or []}
        if spec.get("edges"):
            state["edges"] = list(spec["edges"])
            return state
        curve = self._require_doc().getObject(spec["curve"])
        state["curve"] = {
            "name": spec["curve"],
            "label": curve.Label if curve is not None else spec["curve"],
            "sketch": getattr(curve, "TypeId", "")
            == "Sketcher::SketchObject"}
        return state

    def _curve_pattern_sketch(self, owner):
        """``{"sketch": nom}`` d'une répétition qui suit une esquisse,
        rangée sous elle ; None sinon."""
        state = self._curve_pattern_state(owner)
        curve = (state or {}).get("curve")
        return {"sketch": curve["name"]} if curve and curve["sketch"] else None

    def _link_curve_edges(self, owner, base, spec):
        """Un lien vers les arêtes suivies, sur chaque forme figée
        d'``owner`` : FreeCAD les y retrouve par leur nom topologique quand
        la pièce change avant la répétition."""
        from engine.sketchpattern import parse_spec
        chosen = parse_curve(parse_spec(spec)[0]) or {}
        for _, shape in self._frozen_steps(owner):
            if shape is not None:
                self._link_frozen_edges(shape, base, chosen.get("edges"))

    def _link_frozen_edges(self, frozen, base, edges):
        import Part
        if self._CURVE_LINK not in frozen.PropertiesList:
            if not edges:
                return
            frozen.addProperty("App::PropertyLinkSubGlobal",
                               self._CURVE_LINK, "FreeSolid",
                               "Arêtes suivies par la répétition")
            frozen.addProperty("Part::PropertyPartShape", self._CURVE_SHAPE,
                               "FreeSolid", "Forme des arêtes suivies")
        setattr(frozen, self._CURVE_LINK, (
            base, ["Edge{}".format(i + 1) for i in edges]) if edges else None)
        setattr(frozen, self._CURVE_SHAPE, Part.makeCompound(
            [base.Shape.Edges[i].copy() for i in edges or ()]))
        frozen.purgeTouched()

    def _curve_pattern_followed(self, frozen):
        """Le tampon ``spat`` de ``frozen``, ses arêtes là où FreeCAD les
        retrouve ; sinon là où leur géométrie se retrouve (un congé qui les
        rogne leur fait perdre leur nom) ; -1 pour une arête disparue."""
        from engine.pickrepair import split_sub
        from engine.sketchpattern import format_spec, parse_spec
        spec = frozen.FreeSolidSpat
        link = getattr(frozen, self._CURVE_LINK, None)
        source, names = parse_spec(spec)
        chosen = parse_curve(source)
        if not link or not chosen or not chosen.get("edges"):
            return spec
        base = link[0]
        known = getattr(frozen, self._CURVE_SHAPE).Edges
        found = []
        for sub, old in zip(link[1], known):
            picked = split_sub(sub)
            if picked is None or str(sub).startswith("?"):
                found += _matching_edges(old, base.Shape) or [-1]
            else:
                found.append(picked[1] - 1)
        found = list(dict.fromkeys(found))
        moved = format_spec(format_curve({**chosen, "edges": found}), names)
        if any(not 0 <= i < len(base.Shape.Edges) for i in found):
            return moved
        if (len(found) != len(known) or any(
                not self._same_edge(base.Shape.Edges[i], old)
                for i, old in zip(found, known)) or found != chosen["edges"]):
            self._link_frozen_edges(frozen, base, found)
        if moved != spec:
            self._stamp(frozen, spat=moved)
            frozen.purgeTouched()
            owner = self._frozen_owner(frozen)
            if owner is not None:
                self._stamp(owner, spatspec=moved)
                owner.purgeTouched()
        return moved

    def _curve_pattern_rebased(self, frozen, before, new):
        """Le tampon ``spat`` de ``frozen`` quand une fonction s'est glissée
        avant la répétition : ses arêtes, retrouvées sur ``new``."""
        from engine.sketchpattern import format_spec, parse_spec
        spec = frozen.FreeSolidSpat
        source, names = parse_spec(spec)
        chosen = parse_curve(source)
        if not chosen or not chosen.get("edges") or before is None:
            return spec
        after = new.Shape
        found = []
        for index in chosen["edges"]:
            found += (_matching_edges(before.Edges[index], after)
                      if index < len(before.Edges) else []) or [index]
        moved = format_spec(format_curve(
            {**chosen, "edges": list(dict.fromkeys(found))}), names)
        owner = self._frozen_owner(frozen)
        if owner is not None:
            self._link_curve_edges(owner, new, moved)
        return moved

    #: Ce que la réédition re-choisit, dans les mots de la création.
    _CURVE_PATTERN_KEYS = ("curve", "edges", "count", "spacing", "reversed",
                           "align", "skip", "features")

    def _set_curve_pattern_params(self, owner, values):
        """``set_params`` d'une répétition le long d'une courbe. Tout ou
        rien : un refus la laisse telle quelle."""
        from engine.kernel import KernelError
        from engine.sketchpattern import format_spec, parse_spec
        for key in values:
            if key not in self._CURVE_PATTERN_KEYS:
                raise KernelError("propriété non éditable : {}".format(key))
        frozen = self._sketch_pattern_frozen(owner)
        source, names = parse_spec(frozen.FreeSolidSpat)
        base = self._frozen_chain_base(frozen)
        if base is None:
            raise KernelError("répétition incomplète — la forme est absente")
        if values.get("curve"):
            self._refuse_later_source(
                owner, self._pattern_curve(values["curve"]))
        if "features" in values:
            names = self._earlier_originals(owner, values["features"])
        chosen = self._curve_pattern_spec(values, base.Shape, names,
                                          before=parse_curve(source))
        spec = format_spec(format_curve(chosen), names)
        before = frozen.FreeSolidSpat
        self._link_curve_edges(owner, base, spec)
        try:
            return self._restamp_frozen(
                owner, base.Shape, {"spatbase": base.Name, "spat": spec},
                {"spatspec": spec}, "Répétition le long d'une courbe")
        except KernelError:
            self._link_curve_edges(owner, base, before)
            raise
