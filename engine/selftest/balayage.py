"""Selftest : balayage à profil rond sans esquisse, torsion."""

import math


def _lines(self, plane, points):
    sketch = self.sketch_start(plane=plane)["sketch"]
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        self.sketch_add_line(sketch, x1, y1, x2, y2)
    self.sketch_finish(sketch)
    return sketch


def _refusal(call):
    from engine.kernel import KernelError
    try:
        call()
    except KernelError as exc:
        return str(exc)
    return ""


def _row(self, name):
    return next(f for f in self.get_tree()["features"] if f["name"] == name)


def _near(value, wanted, share=1e-3):
    return abs(value / wanted - 1) < share


def _clean(self):
    return not any("Invalid" in (o.State or ())
                   for o in self._require_doc().Objects)


def p320_balayage_profil_rond(self, mark, report, etat):
    mark("p320: balayage d'un profil rond sans esquisse")
    from engine.kernel import dispatch

    def call(op, **params):
        return dispatch(self, op, params)

    def tube(diameter, length):
        return math.pi * diameter ** 2 / 4 * length

    def volume(body=None):
        return float((body or self._require_body()).Shape.Volume)

    # Un coude vif : le rond part du bout, perpendiculaire à la trajectoire,
    # et garde son volume dans l'onglet. Aucune esquisse de plus à voir.
    self.new_part("Tube coudé")
    path = _lines(self, "XZ", [(0, 0), (0, 50), (50, 50)])
    tree = call("add_sweep", spine=path, diameter=6)["result"]
    pipe = self._require_body().Tip
    row = _row(self, pipe.Name)
    sketches = [c["name"] for f in tree["features"]
                for c in [f, *f.get("children", [])]
                if c["type_key"] == "sketch"]
    report["p320_rond_au_depart"] = (
        _near(volume(), tube(6, 100)) and pipe.Shape.isValid()
        and row["swept"]["diameter"] == 6 and row["swept"]["profile"] is None
        and row["has_params"] and sketches == [path])

    # Son diamètre est une cote, équation comprise ; un refus ne change rien.
    self.set_params(pipe.Name, {"diameter": 8})
    bigger = _near(volume(), tube(8, 100))
    self.set_variable("D", 5)
    self.set_params(pipe.Name, {"diameter": "Variables.D * 2"})
    driven = _near(volume(), tube(10, 100))
    self.set_variable("D", 3)
    self._recompute()
    driven = driven and _near(volume(), tube(6, 100))
    refused = (_refusal(lambda: self.set_params(pipe.Name, {"diameter": 0}))
               and _near(volume(), tube(6, 100)))
    report["p320_diametre_cote"] = bool(bigger and driven and refused)

    # Une esquisse le remplace, puis il revient ; Ctrl+Z rend l'esquisse.
    box = _lines(self, "XY", [(-2, -2), (2, -2), (2, 2), (-2, 2), (-2, -2)])
    late = _refusal(lambda: self.set_params(pipe.Name, {"profile": box}))
    self.new_part("Rond ou esquisse")
    box = _lines(self, "XY", [(-2, -2), (2, -2), (2, 2), (-2, 2), (-2, -2)])
    path = _lines(self, "XZ", [(0, 0), (0, 40)])
    call("add_sweep", profile=box, spine=path)
    pipe = self._require_body().Tip

    def rounds():
        return [o for o in self._require_doc().Objects
                if getattr(o, self._SWEEP_ROUND, False)]
    out = call("set_params", feature=pipe.Name, values={"diameter": 6})
    turned = (out.get("ok") and _near(volume(), tube(6, 40))
              and len(rounds()) == 1)
    call("undo")
    undone = _near(volume(), 640) and not rounds()
    call("redo")
    redone = _near(volume(), tube(6, 40)) and len(rounds()) == 1
    pipe = self._require_body().Tip
    call("set_params", feature=pipe.Name, values={"profile": box})
    back = (_near(volume(), 640) and not rounds()
            and "diameter" not in _row(self, pipe.Name)["swept"]
            and not _row(self, pipe.Name)["has_params"])
    both = _refusal(lambda: self.set_params(
        pipe.Name, {"profile": box, "diameter": 3}))
    report["p320_rond_ou_esquisse"] = bool(
        late and turned and undone and redone and back and both
        and _near(volume(), 640) and _clean(self))

    # Une hélice 3D ; une autre trajectoire à la réédition ; décocher
    # « Fusionner » emporte le rond dans le corps neuf.
    self.new_part("Ressort rond")
    curve = self.curve_helix(pitch=10, height=30, radius=10)[
        "surfaces"][-1]["name"]
    line = _lines(self, "XZ", [(0, 0), (0, 40)])
    self.add_rect_sketch(8, 8)
    self.add_pad(40)
    block = self._require_body()
    self.add_sweep(spine=curve, diameter=3)
    pipe = block.Tip
    turn = 3 * math.hypot(2 * math.pi * 10, 10)
    spring = _near(pipe.AddSubShape.Volume, tube(3, turn), 5e-3)
    out = call("set_params", feature=pipe.Name, values={"merge": False})
    home = pipe.getParentGeoFeatureGroup()
    alone = (out.get("ok") and home is not block
             and _near(volume(home), tube(3, turn), 5e-3)
             and _near(volume(block), 2560) and _clean(self))
    out = call("set_params", feature=pipe.Name, values={"spine": line})
    moved = out.get("ok") and _near(volume(home), tube(3, 40))
    report["p320_courbe_et_corps"] = bool(spring and alone and moved)

    # En enlèvement, le long d'une droite dans un bloc.
    self.new_part("Trou balayé")
    self.add_rect_sketch(20, 20)
    self.add_pad(40)
    line = _lines(self, "XZ", [(0, 0), (0, 40)])
    self.add_sweep(spine=line, diameter=6, subtractive=True)
    pipe = self._require_body().Tip
    report["p320_enlevement"] = _near(volume(), 16000 - tube(6, 40))

    # Rien à coller ni à deviner : des refus en clair.
    report["p320_refus"] = all((
        _refusal(lambda: self.add_sweep(spine=line)),
        _refusal(lambda: self.add_sweep(spine=line, diameter=-1)),
        _refusal(lambda: self.add_sweep(spine=line, diameter=4, twist=90)),
        "colle pas" in _refusal(
            lambda: self.paste_feature(pipe.Name, plane="XY")),
        _clean(self)))


def p321_torsion_du_balayage(self, mark, report, etat):
    mark("p321: torsion d'un balayage")
    from engine.kernel import dispatch
    import FreeCAD as App

    def call(op, **params):
        return dispatch(self, op, params)

    def volume():
        return float(self._require_body().Shape.Volume)

    def heading(shape, z):
        """Angle (0 à 180°) du grand côté de la section à la hauteur z."""
        wire = shape.slice(App.Vector(0, 0, 1), z)[0]
        points = [e.valueAt(e.FirstParameter + (
            e.LastParameter - e.FirstParameter) * i / 8)
            for e in wire.Edges for i in range(9)]
        far = max(points, key=lambda p: math.hypot(p.x, p.y))
        # Le coin d'un 10 × 6 est à atan(3/5) de son grand côté : l'un ou
        # l'autre selon le coin trouvé.
        return math.degrees(math.atan2(far.y, far.x)) % 180

    corner = math.degrees(math.atan2(3, 5))

    def at(shape, z, angle):
        found = heading(shape, z)
        return any(abs((found - angle - side + 90) % 180 - 90) < 0.5
                   for side in (corner, -corner))

    def box():
        return _lines(self, "XY", [(-5, -3), (5, -3), (5, 3), (-5, 3),
                                   (-5, -3)])

    # Un quart de tour, à pas constant, sans changer de section.
    self.new_part("Barreau tordu")
    profile = box()
    path = _lines(self, "XZ", [(0, 0), (0, 70)])
    call("add_sweep", profile=profile, spine=path, twist=90)
    pipe = self._require_body().Tip
    swept = _row(self, pipe.Name)["swept"]
    steady = all(at(pipe.Shape, z, 90 * z / 70) for z in (10, 35, 60))
    report["p321_pas_constant"] = (
        _near(volume(), 4200) and pipe.Shape.isValid() and steady
        and swept["orientation"] == "follow" and swept["twist"] == 90
        and "guide" not in swept)

    # L'angle est une cote : l'autre sens, une équation, plusieurs tours.
    self.set_params(pipe.Name, {"twist": -90})
    other = at(pipe.Shape, 35, -45) and _near(volume(), 4200)
    self.set_variable("Tour", 30)
    self.set_params(pipe.Name, {"twist": "Variables.Tour * 2"})
    driven = at(pipe.Shape, 35, 30)
    self.set_variable("Tour", 45)
    self._recompute()
    driven = driven and at(pipe.Shape, 35, 45)
    self.set_params(pipe.Name, {"twist": 1080})
    turns = at(pipe.Shape, 35 / 6, 90) and _near(volume(), 4200)
    # Neuf tours sur un trait : refusé, la pièce reste.
    refused = _refusal(lambda: self.set_params(pipe.Name, {"twist": 3240}))
    report["p321_angle_cote"] = bool(
        other and driven and turns and "huit tours" in refused
        and at(pipe.Shape, 35 / 6, 90))

    # La trajectoire s'allonge : la torsion se répartit sur sa longueur.
    self.set_params(pipe.Name, {"twist": 90})
    sketch = self._require_doc().getObject(path)
    import Part
    sketch.addGeometry(Part.LineSegment(App.Vector(0, 70, 0),
                                        App.Vector(0, 140, 0)), False)
    self._recompute()
    report["p321_suit_la_trajectoire"] = (
        _near(volume(), 8400) and at(pipe.Shape, 70.5, 45.3))

    # Sans torsion, puis avec : les objets cachés suivent, Ctrl+Z aussi.
    def guides():
        return [o for o in self._require_doc().Objects
                if getattr(o, self._SWEEP_TWIST, False)]
    call("set_params", feature=pipe.Name, values={"twist": 0})
    straight = (not guides() and at(pipe.Shape, 35, 0)
                and "twist" not in _row(self, pipe.Name)["swept"])
    call("undo")
    undone = len(guides()) == 1 and at(pipe.Shape, 35, 22.5)
    call("redo")
    call("set_params", feature=pipe.Name, values={"twist": 45})
    again = len(guides()) == 1 and at(pipe.Shape, 70.5, 22.7)
    fixed = _refusal(lambda: self.set_params(
        pipe.Name, {"orientation": "fixed"}))
    call("set_params", feature=pipe.Name,
         values={"orientation": "fixed", "twist": 0})
    dropped = (not guides()
               and _row(self, pipe.Name)["swept"]["orientation"] == "fixed")
    report["p321_ote_et_remise"] = bool(
        straight and undone and again and fixed and dropped and _clean(self))

    # Une courbe tangente ; un coin vif et une boucle sont refusés.
    self.new_part("Torsion dans une courbe")
    profile = box()
    path = self.sketch_start(plane="XZ")["sketch"]
    self.sketch_add_line(path, 0, 0, 0, 50)
    self.sketch_finish(path)
    self._require_doc().getObject(path).addGeometry(Part.ArcOfCircle(
        Part.Circle(App.Vector(20, 50, 0), App.Vector(0, 0, 1), 20),
        math.pi / 2, math.pi), False)
    self._require_doc().recompute()
    bent = _lines(self, "XZ", [(0, 0), (0, 50), (50, 50)])
    loop = _lines(self, "XZ", [(0, 0), (0, 50), (50, 50), (0, 0)])
    refusals = [_refusal(lambda p=p: self.add_sweep(profile, p, twist=90))
                for p in (bent, loop)]
    self.add_sweep(profile, path, twist=180)
    pipe = self._require_body().Tip
    report["p321_courbe_tangente"] = (
        "coin vif" in refusals[0] and "fermée" in refusals[1]
        and pipe.Shape.isValid()
        and _near(volume(), 60 * (50 + 10 * math.pi)) and _clean(self))

    # « Fusionner » décoché : la guide part avec le balayage.
    self.new_part("Torsion dans un corps neuf")
    self.add_rect_sketch(4, 4)
    self.add_pad(10)
    block = self._require_body()
    profile = box()
    path = _lines(self, "XZ", [(0, 0), (0, 40)])
    self.add_sweep(profile, path, twist=90)
    pipe = block.Tip
    out = call("set_params", feature=pipe.Name, values={"merge": False})
    home = pipe.getParentGeoFeatureGroup()
    call("set_params", feature=pipe.Name, values={"twist": 180})
    report["p321_corps_neuf"] = bool(
        out.get("ok") and home is not block
        and _near(home.Shape.Volume, 2400) and at(home.Shape, 20, 90)
        and _near(block.Shape.Volume, 160) and _clean(self))
