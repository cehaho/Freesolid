"""Répétition de remplissage : les fonctions choisies (la dernière par
défaut) recopiées sur toute une face plane — comme dans les modeleurs
courants.

- Trame : ``hex`` en quinconce (chaque copie a six voisines), ``square``
  en carré, ``rings`` en cercles autour de l'original (six copies de plus à
  chaque cercle). L'original en fait partie, et ne bouge pas.
- Pas : la distance de centre à centre.
- Marge : la distance laissée libre entre une copie et le bord de la face,
  ses trous compris. Une copie qui n'y tient pas en entier n'est pas faite.
- Direction de la trame : une arête droite, un axe d'origine ou un axe de
  référence, ramenés dans la face ; sinon l'axe X (Y sur une face
  perpendiculaire à X).

Une occurrence se nomme par ses rangs dans la trame, l'original en
``[0, 0]`` : ils peuvent être négatifs, et ne changent pas quand la face
grandit. En cercles : ``[cercle, place sur le cercle]``.

Même chemin que les répétitions pilotées par esquisse et par table
(``engine/sketchpattern.py``) : à la place de l'esquisse, la face et les
réglages en JSON, précédés de « # ». Les copies se recalculent à chaque
reconstruction. La face et l'arête sont celles de la fonction d'avant.

Les fonctions du module sont pures, testées en CI ; les imports FreeCAD
restent dans les méthodes.
"""

import json
import math

from engine.refaxes import axis_word, datum_axis_name
from engine.skipinstances import parse_skip

#: Préfixe d'un remplissage à la place d'une esquisse de points.
FILL = "#"

LAYOUTS = ("hex", "square", "rings")

#: Copies au plus : au-delà, chaque reconstruction, et l'affichage
#: surtout, prend des minutes.
MAX_COPIES = 500
#: Places de la trame essayées au plus.
_MAX_PLACES = 20000

OFF_FACE = ("la fonction à répéter ne touche pas cette face — choisissez "
            "la face où elle est posée")


def format_fill(spec):
    """« #{…} » — la source d'une répétition de remplissage."""
    return FILL + json.dumps(spec, sort_keys=True, separators=(",", ":"))


def parse_fill(source):
    """Les réglages d'un remplissage ; None pour une autre source."""
    if not str(source).startswith(FILL):
        return None
    return json.loads(str(source)[len(FILL):])


def fill_places(layout, step, box):
    """Les places de la trame dans ``box`` (xmin, ymin, xmax, ymax), depuis
    l'original en (0, 0), sans lui : ``[((i, j), (x, y))]``. None quand il
    y en a beaucoup trop."""
    xmin, ymin, xmax, ymax = box
    places = []
    if layout == "rings":
        reach = max(math.hypot(x, y) for x in (xmin, xmax)
                    for y in (ymin, ymax))
        rings = int(reach / step + 1e-9)
        if 3 * rings * (rings + 1) > _MAX_PLACES:
            return None
        for ring in range(1, rings + 1):
            for k in range(6 * ring):
                angle = math.pi * k / (3 * ring)
                places.append(((ring, k), (ring * step * math.cos(angle),
                                           ring * step * math.sin(angle))))
    else:
        lean, rise = ((0.5, math.sqrt(3) / 2) if layout == "hex"
                      else (0.0, 1.0))
        if ((xmax - xmin) / step + 1) * (
                (ymax - ymin) / (rise * step) + 1) > _MAX_PLACES:
            return None
        for j in range(math.ceil(ymin / (rise * step) - 1e-9),
                       math.floor(ymax / (rise * step) + 1e-9) + 1):
            shift = lean * j
            for i in range(math.ceil(xmin / step - shift - 1e-9),
                           math.floor(xmax / step - shift + 1e-9) + 1):
                if (i, j) != (0, 0):
                    places.append(((i, j), ((i + shift) * step,
                                            j * rise * step)))
    return [(rank, (x, y)) for rank, (x, y) in places
            if xmin - 1e-9 <= x <= xmax + 1e-9
            and ymin - 1e-9 <= y <= ymax + 1e-9]


def neighbours(layout, step):
    """Les voisines de l'original, à un demi-tour près."""
    if layout == "square":
        return [(step, 0.0), (0.0, step), (step, step), (step, -step)]
    # En cercles, deux voisines se présentent dans toutes les directions.
    turns = 12 if layout == "rings" else 3
    return [(step * math.cos(math.pi * k / turns),
             step * math.sin(math.pi * k / turns)) for k in range(turns)]


class _Region:
    """Où une copie tient sur la face ``face``."""

    def __init__(self, face, tools):
        import FreeCAD as App
        import Part
        from engine.kernel import KernelError
        u0, u1, v0, v1 = face.ParameterRange
        self.normal = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
        box = App.BoundBox(face.BoundBox)
        for tool in tools:
            box.add(tool.BoundBox)
        # Ce que les fonctions répétées prennent sur le plan de la face.
        size = 4 * box.DiagonalLength + 1
        sheet = Part.makePlane(size, size, App.Vector(-size / 2, -size / 2, 0))
        sheet.Placement = App.Placement(
            face.valueAt((u0 + u1) / 2, (v0 + v1) / 2),
            App.Rotation(App.Vector(0, 0, 1), self.normal)).multiply(
                sheet.Placement)
        marks = [part for tool in tools for part in tool.common(sheet).Faces]
        if not marks:
            raise KernelError(OFF_FACE)
        self.mark = Part.makeCompound(marks)
        self.center = self.mark.BoundBox.Center
        self.radius = max(
            self._reach(edge, self.center) for edge in self.mark.Edges)
        self.round = (len(marks) == 1 and len(self.mark.Edges) == 1
                      and type(self.mark.Edges[0].Curve).__name__ == "Circle")
        # L'original a déjà troué la face : son contour n'est pas un bord.
        shells = Part.makeCompound([s for tool in tools for s in tool.Shells])
        outer = face.OuterWire
        self.edges, inner = [], []
        for wire in face.Wires:
            kept = [e for e in wire.Edges if not self._lies_on(e, shells)]
            self.edges += kept
            if kept and not wire.isSame(outer):
                inner.append(wire)
        if not self.edges:
            raise KernelError("la fonction à répéter couvre déjà toute la "
                              "face")
        self.border = Part.makeCompound(self.edges)
        self.inside = Part.Face([outer] + inner) if inner else Part.Face(outer)

    @staticmethod
    def _reach(edge, center):
        """La plus grande distance de ``center`` à ``edge``, par excès."""
        if type(edge.Curve).__name__ == "Line":
            return max((v.Point - center).Length for v in edge.Vertexes)
        points = edge.discretize(33)
        # Entre deux points relevés, la courbe s'écarte d'au plus un pas.
        slack = (0.0 if type(edge.Curve).__name__ == "Circle"
                 and (edge.Curve.Center - center).Length < 1e-9
                 else edge.Length / 32)
        return max((p - center).Length for p in points) + slack

    @staticmethod
    def _lies_on(edge, shells):
        import Part
        return all(shells.distToShape(Part.Vertex(p))[0] < 1e-5
                   for p in edge.discretize(5))

    def touches(self, shift):
        """Une copie décalée de ``shift`` toucherait-elle l'original ?"""
        if self.round:
            return shift.Length < 2 * self.radius + 1e-6
        copy = self.mark.copy()
        copy.translate(shift)
        return copy.distToShape(self.mark)[0] < 1e-6

    def holds(self, shift, margin):
        """La copie décalée de ``shift`` tient-elle dans la face, à
        ``margin`` de ses bords ?"""
        import Part
        # Une copie tangente au bord donnerait une matière sans épaisseur.
        gap = max(margin - 1e-6, 1e-4)
        spot = Part.Vertex(self.center + shift)
        away = spot.distToShape(self.border)[0]
        if away < self.radius + gap:
            if self.round:
                return False
            copy = self.mark.copy()
            copy.translate(shift)
            if copy.distToShape(self.border)[0] < gap:
                return False
            spot = copy.Vertexes[0]
        return spot.distToShape(self.inside)[0] < 1e-6


class FillPatternMixin:
    """Ops : répétition de remplissage (création ; la réédition passe par
    ``set_params``)."""

    #: Le lien de la forme figée vers la face (et l'arête) prises, et leur
    #: géométrie.
    _FILL_LINK = "FreeSolidSpatface"
    _FILL_SHAPE = "FreeSolidSpatfaceshape"

    def _fill_face(self, base_shape, index):
        from engine.kernel import KernelError
        if type(index) is not int or not 0 <= index < len(base_shape.Faces):
            raise KernelError("la face à remplir n'existe plus — "
                              "choisissez-la à nouveau")
        face = base_shape.Faces[index]
        if face.Surface.TypeId != "Part::GeomPlane":
            raise KernelError("choisissez une face plane à remplir")
        return face

    def _fill_direction(self, base_shape, spec, normal):
        """La direction de la trame, dans le plan de la face."""
        import FreeCAD as App
        from engine.kernel import KernelError
        axes = {"X": App.Vector(1, 0, 0), "Y": App.Vector(0, 1, 0),
                "Z": App.Vector(0, 0, 1)}
        axis, edge = spec.get("axis"), spec.get("edge")
        if edge is not None:
            if type(edge) is not int or not 0 <= edge < len(base_shape.Edges):
                raise KernelError("l'arête de la direction n'existe plus — "
                                  "choisissez-la à nouveau")
            line = base_shape.Edges[edge]
            if type(line.Curve).__name__ != "Line":
                raise KernelError("choisissez une arête droite")
            wanted = [line.tangentAt(line.FirstParameter)]
        elif datum_axis_name(axis) is not None:
            datum = self._require_doc().getObject(datum_axis_name(axis))
            if datum is None:
                raise KernelError("axe de référence inconnu : {}".format(
                    datum_axis_name(axis)))
            turn = self._require_body().getGlobalPlacement().Rotation
            wanted = [turn.inverted().multVec(
                datum.getGlobalPlacement().Rotation.multVec(axes["Z"]))]
        elif axis is not None:
            wanted = [axes[axis]]
        else:
            wanted = [axes["X"], axes["Y"]]
        for way in wanted:
            flat = way - normal * way.dot(normal)
            # Moins d'un degré hors de la perpendiculaire : pas une
            # direction dans la face.
            if flat.Length > 0.017 * way.Length:
                return flat.normalize()
        raise KernelError("la direction est perpendiculaire à la face — "
                          "choisissez-en une autre")

    def _fill_occurrences(self, base_shape, spec, tools):
        """``(centre de l'original, [(rangs, décalage)])`` des copies qui
        tiennent sur la face, sautées ou non."""
        from engine.kernel import KernelError
        face = self._fill_face(base_shape, spec.get("face"))
        region = _Region(face, [tool for tool, _ in tools])
        u = self._fill_direction(base_shape, spec, region.normal)
        v = region.normal.cross(u)
        layout, step = spec["layout"], spec["spacing"]
        for x, y in neighbours(layout, step):
            if region.touches(u * x + v * y):
                raise KernelError("les copies se touchent — augmentez le pas")
        spots = [p - region.center for edge in region.edges
                 for p in (edge.BoundBox.getPoint(k) for k in range(8))]
        xs, ys = [p.dot(u) for p in spots], [p.dot(v) for p in spots]
        places = fill_places(layout, step,
                             (min(xs), min(ys), max(xs), max(ys)))
        found = []
        for rank, (x, y) in places or ():
            shift = u * x + v * y
            if region.holds(shift, spec["margin"]):
                found.append((rank, shift))
        if places is None or len(found) > MAX_COPIES:
            raise KernelError("plus de {} copies — augmentez le pas".format(
                MAX_COPIES))
        if not found:
            raise KernelError("aucune copie ne tient sur la face — diminuez "
                              "le pas ou la marge")
        return region.center, found

    def _fill_pattern_spec(self, values, base_shape, before=None, owner=None):
        """Les réglages vérifiés de ``values`` (les mots de la création),
        sur ceux d'avant à la réédition."""
        from engine.kernel import KernelError
        spec = dict(before or {"layout": "hex", "margin": 0.0})
        if "face" in values or before is None:
            if values.get("face") is None:
                raise KernelError("choisissez une face plane à remplir")
            self._fill_face(base_shape, values["face"])
            spec["face"] = values["face"]
        if "layout" in values:
            if values["layout"] not in LAYOUTS:
                raise KernelError("trame inconnue « {} » — attendu : {}".format(
                    values["layout"], ", ".join(LAYOUTS)))
            spec["layout"] = values["layout"]
        for key, error in (("spacing", "le pas doit être positif"),
                           ("margin", "la marge ne peut pas être négative")):
            if key not in values:
                continue
            try:
                number = float(values[key])
            except (TypeError, ValueError):
                raise KernelError(error)
            if not (math.isfinite(number) and number >= 0
                    and (number > 0 or key == "margin")):
                raise KernelError(error)
            spec[key] = number
        if values.get("edge") is not None:
            spec["edge"] = values["edge"]
            spec.pop("axis", None)
        elif "axis" in values or "edge" in values:
            axis = values.get("axis")
            spec.pop("edge", None)
            spec.pop("axis", None)
            if datum_axis_name(axis) is not None:
                self._datum_axis(axis, owner)
            elif axis is not None:
                self._origin_axis(axis)
            if axis is not None:
                spec["axis"] = axis_word(axis)
        if "skip" in values:
            skip = parse_skip(values["skip"] or (), signed=True)
            spec.pop("skip", None)
            if skip:
                spec["skip"] = [list(rank) for rank in skip]
        return spec

    def add_fill_pattern(self, face, spacing, margin=0.0, layout="hex",
                         axis=None, edge=None, skip=None, features=None):
        """Recopie ``features`` (sinon la dernière fonction de matière) sur
        toute la face plane ``face`` : une trame ``layout`` au pas
        ``spacing``, à ``margin`` mm des bords."""
        from engine.sketchpattern import format_spec
        tip = self._solid_tip("une répétition demande un solide")
        names = [obj.Name for obj in self._pattern_originals(features)]
        chosen = self._fill_pattern_spec(
            {"face": face, "spacing": spacing, "margin": margin,
             "layout": layout, "axis": axis, "edge": edge, "skip": skip},
            tip.Shape)
        spec = format_spec(format_fill(chosen), names)
        stamps = {"spatbase": tip.Name, "spat": spec}
        result = self._frozen_result(stamps, tip.Shape)
        tree = self._commit_frozen(tip, result, stamps,
                                   "Répétition de remplissage",
                                   {"spatspec": spec})
        self._link_fill(self._require_body().Tip, tip, spec)
        return tree

    def _fill_pattern_state(self, owner):
        """Ligne d'arbre : sa face, ses réglages et ses fonctions ; None
        pour une autre fonction."""
        from engine.sketchpattern import parse_spec
        source, names = parse_spec(getattr(owner, "FreeSolidSpatspec", ""))
        spec = parse_fill(source)
        if spec is None:
            return None
        axis = spec.get("axis")
        state = {"face": spec["face"], "layout": spec["layout"],
                 "spacing": spec["spacing"], "margin": spec["margin"],
                 "axis": axis, "edge": spec.get("edge"),
                 "skip": spec.get("skip") or [], "features": names}
        label = self._axis_label(axis)
        if label is not None:
            state["axis_label"] = label
        return state

    # ---------- la face et l'arête suivies ----------

    def _link_fill(self, owner, base, spec):
        """Un lien vers la face remplie (et l'arête de la direction), sur
        chaque forme figée d'``owner`` : FreeCAD les y retrouve quand la
        pièce change avant la répétition."""
        from engine.sketchpattern import parse_spec
        chosen = parse_fill(parse_spec(spec)[0])
        if chosen is None:
            return
        for _, frozen in self._frozen_steps(owner):
            if frozen is not None:
                self._link_frozen_fill(frozen, base, chosen)

    def _link_frozen_fill(self, frozen, base, chosen):
        import Part
        if self._FILL_LINK not in frozen.PropertiesList:
            frozen.addProperty("App::PropertyLinkSubGlobal", self._FILL_LINK,
                               "FreeSolid", "Face remplie par la répétition")
            frozen.addProperty("Part::PropertyPartShape", self._FILL_SHAPE,
                               "FreeSolid", "Forme de la face remplie")
        subs = ["Face{}".format(chosen["face"] + 1)]
        shapes = [base.Shape.Faces[chosen["face"]].copy()]
        if chosen.get("edge") is not None:
            subs.append("Edge{}".format(chosen["edge"] + 1))
            shapes.append(base.Shape.Edges[chosen["edge"]].copy())
        setattr(frozen, self._FILL_LINK, (base, subs))
        setattr(frozen, self._FILL_SHAPE, Part.makeCompound(shapes))
        frozen.purgeTouched()

    def _fill_picks(self, frozen):
        """La face et l'arête prises, telles qu'elles étaient."""
        return list(getattr(frozen, self._FILL_SHAPE).SubShapes)

    @staticmethod
    def _found_again(old, shape):
        """Le numéro sur ``shape`` de la face ou de l'arête ``old`` ; -1 si
        elle n'y est plus. De plusieurs morceaux, le plus grand."""
        from engine.pickrepair import split_sub, match_pick
        kind = old.ShapeType
        found = [split_sub(name)[1] - 1
                 for name in match_pick((kind, old), shape)]
        items = shape.Faces if kind == "Face" else shape.Edges
        size = "Area" if kind == "Face" else "Length"
        return max(found, key=lambda i: getattr(items[i], size), default=-1)

    def _fill_moved(self, frozen, chosen, found, names):
        """Le tampon ``spat`` avec les numéros ``found``."""
        from engine.sketchpattern import format_spec
        moved = {**chosen, "face": found[0]}
        if len(found) > 1:
            moved["edge"] = found[1]
        return format_spec(format_fill(moved), names), moved

    def _spat_followed(self, frozen):
        """Le tampon ``spat`` de ``frozen``, ce qu'il prend sur la pièce
        là où FreeCAD le retrouve ; sinon là où sa géométrie se retrouve ;
        -1 pour ce qui a disparu."""
        from engine.pickrepair import split_sub
        from engine.sketchpattern import parse_spec
        spec = frozen.FreeSolidSpat
        source, names = parse_spec(spec)
        chosen = parse_fill(source)
        link = getattr(frozen, self._FILL_LINK, None)
        if chosen is None or not link:
            return self._curve_pattern_followed(frozen)
        base, olds, found = link[0], self._fill_picks(frozen), []
        for sub, old in zip(link[1], olds):
            picked = split_sub(sub)
            lost = picked is None or str(sub).startswith("?")
            found.append(self._found_again(old, base.Shape) if lost
                         else picked[1] - 1)
        moved, chosen = self._fill_moved(frozen, chosen, found, names)
        items = [base.Shape.Faces, base.Shape.Edges]
        if any(not 0 <= i < len(known) for i, known in zip(found, items)):
            return moved
        if moved != spec or any(
                not known[i].isSame(old) and not self._same_place(
                    known[i], old)
                for i, known, old in zip(found, items, olds)):
            self._link_frozen_fill(frozen, base, chosen)
        if moved != spec:
            self._stamp(frozen, spat=moved)
            frozen.purgeTouched()
            owner = self._frozen_owner(frozen)
            if owner is not None:
                self._stamp(owner, spatspec=moved)
                owner.purgeTouched()
        return moved

    @staticmethod
    def _same_place(new, old):
        size = "Area" if old.ShapeType == "Face" else "Length"
        return (abs(getattr(new, size) - getattr(old, size)) < 1e-6
                and (new.CenterOfMass - old.CenterOfMass).Length < 1e-6)

    def _spat_rebased(self, frozen, before, new):
        """Le tampon ``spat`` de ``frozen`` quand une fonction s'est glissée
        avant la répétition : ce qu'il prend, retrouvé sur ``new``."""
        from engine.sketchpattern import parse_spec
        source, names = parse_spec(frozen.FreeSolidSpat)
        chosen = parse_fill(source)
        if chosen is None:
            return self._curve_pattern_rebased(frozen, before, new)
        if self._FILL_LINK not in frozen.PropertiesList:
            return frozen.FreeSolidSpat
        found = [self._found_again(old, new.Shape)
                 for old in self._fill_picks(frozen)]
        moved, chosen = self._fill_moved(frozen, chosen, found, names)
        owner = self._frozen_owner(frozen)
        if owner is not None and min(found) >= 0:
            self._link_fill(owner, new, moved)
        return moved

    #: Ce que la réédition re-choisit, dans les mots de la création.
    _FILL_PATTERN_KEYS = ("face", "spacing", "margin", "layout", "axis",
                          "edge", "skip", "features")

    def _set_fill_pattern_params(self, owner, values):
        """``set_params`` d'une répétition de remplissage. Tout ou rien :
        un refus la laisse telle quelle."""
        from engine.kernel import KernelError
        from engine.sketchpattern import format_spec, parse_spec
        for key in values:
            if key not in self._FILL_PATTERN_KEYS:
                raise KernelError("propriété non éditable : {}".format(key))
        frozen = self._sketch_pattern_frozen(owner)
        source, names = parse_spec(frozen.FreeSolidSpat)
        base = self._frozen_chain_base(frozen)
        if base is None:
            raise KernelError("répétition incomplète — la forme est absente")
        if "features" in values:
            names = self._earlier_originals(owner, values["features"])
        chosen = self._fill_pattern_spec(values, base.Shape,
                                         before=parse_fill(source),
                                         owner=owner)
        spec = format_spec(format_fill(chosen), names)
        before = frozen.FreeSolidSpat
        self._link_fill(owner, base, spec)
        try:
            return self._restamp_frozen(
                owner, base.Shape, {"spatbase": base.Name, "spat": spec},
                {"spatspec": spec}, "Répétition de remplissage")
        except KernelError:
            self._link_fill(owner, base, before)
            raise
