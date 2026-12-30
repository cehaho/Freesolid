"""Étapes du selftest : répétition le long d'une courbe."""


def _call(kernel, op, /, **params):
    from engine.kernel import dispatch
    return dispatch(kernel, op, params)


def _row(out, name):
    return next((f for f in (out.get("result") or {}).get("features", ())
                 if f["name"] == name), {})


def _centers(shape, radius):
    """Centres des parois cylindriques de ce rayon, en X et Y."""
    return sorted((round(f.Surface.Center.x, 3) + 0.0,
                   round(f.Surface.Center.y, 3) + 0.0)
                  for f in shape.Faces
                  if type(f.Surface).__name__ == "Cylinder"
                  and abs(f.Surface.Radius - radius) < 1e-6)


def _plate_with_hole(kernel, title, x, y, width=100, height=60):
    """Plaque centrée, percée d'un trou borgne ; (corps, trou)."""
    kernel.new_part(title)
    kernel.add_rect_sketch(width, height)
    kernel.add_pad(10)
    name = kernel.sketch_start(face=kernel._top_face_id())["sketch"]
    kernel.sketch_add_circle(name, x, y, 2)
    kernel.sketch_finish(name)
    kernel.add_pocket(length=5)
    body = kernel._require_body()
    return body, body.Tip


def _edge_at(shape, x, y, z):
    """L'arête dont le milieu est à cette place."""
    import FreeCAD
    spot = FreeCAD.Vector(x, y, z)
    return next(i for i, e in enumerate(shape.Edges)
                if (e.CenterOfMass - spot).Length < 1e-6)


def p330_repetition_le_long_d_une_courbe(self, mark, report, etat):
    mark("p330: répétition le long d'une courbe")
    from engine.kernel import dispatch
    body, hole = _plate_with_hole(self, "Répétition par courbe", -40, 0)
    one = float(hole.AddSubShape.Volume)
    before = float(body.Shape.Volume)

    # Une ligne depuis le trou, puis un coin : 60 mm + 20 mm.
    path = self.sketch_start(face=self._top_face_id())["sketch"]
    self.sketch_add_line(path, -40, 0, 20, 0)
    self.sketch_add_line(path, 20, 0, 20, 20)
    self.sketch_finish(path)
    out = _call(self, "add_curve_pattern", curve=path, count=5)
    owner = body.Tip
    item = _row(out, owner.Name)
    report["p330_repartie_sur_la_courbe"] = (
        out.get("ok") is True
        and _centers(body.Shape, 2) == [(-40, 0), (-20, 0), (0, 0),
                                        (20, 0), (20, 20)]
        and abs(before - float(body.Shape.Volume) - 4 * one) < 1e-3)
    report["p330_ligne_d_arbre"] = (
        item.get("curve_pattern") == {
            "count": 5, "spacing": None, "reversed": False,
            "align": "follow", "features": [hole.Name], "skip": [],
            "curve": {"name": path, "label": self._get_sketch(path).Label,
                      "sketch": True}}
        and "sketch_pattern" not in item and "table_pattern" not in item
        and path not in [s.Name for s in self._free_sketches()])

    edit = _call(self, "set_params", feature=owner.Name,
                 values={"spacing": 15, "count": 4})
    report["p330_pas_le_long"] = (
        edit.get("ok") is True
        and _centers(body.Shape, 2) == [(-40, 0), (-25, 0), (-10, 0), (5, 0)])
    same = dispatch(self, "preview", {
        "op": "set_params",
        "params": {"feature": owner.Name, "values": {}}})
    long = _call(self, "set_params", feature=owner.Name,
                 values={"spacing": 50})
    back = _call(self, "set_params", feature=owner.Name,
                 values={"reversed": True})
    report["p330_refus_sans_effet"] = (
        same.get("ok") is True and long.get("ok") is False
        and "trop courte" in str(long) and back.get("ok") is False
        and len(_centers(body.Shape, 2)) == 4)

    # L'esquisse tourne d'un quart de tour : même volume, autres places.
    import FreeCAD
    import Part
    sketch = self._get_sketch(path)
    sketch.deleteAllGeometry()
    for a, b in (((-40, 0), (-40, 20)), ((-40, 20), (0, 20))):
        sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(*a, 0),
                                            FreeCAD.Vector(*b, 0)))
    self._recompute()
    report["p330_suit_son_esquisse"] = (
        _centers(body.Shape, 2) == [(-40, 0), (-40, 15), (-30, 20),
                                    (-15, 20)]
        and owner.Shape.isValid())
    for _ in range(2):
        _call(self, "undo")
    report["p330_annulee"] = abs(float(body.Shape.Volume) - before) < 1e-6


def p331_repetition_le_long_du_bord(self, mark, report, etat):
    mark("p331: répétition le long des arêtes de la pièce")
    # Disque : un trou à 5 mm du bord, le tour en 6.
    self.new_part("Répétition sur un bord rond")
    name = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_circle(name, 0, 0, 30)
    self.sketch_finish(name)
    self.add_pad(10)
    name = self.sketch_start(face=self._top_face_id())["sketch"]
    self.sketch_add_circle(name, 25, 0, 2)
    self.sketch_finish(name)
    self.add_pocket(length=5)
    body = self._require_body()
    rim = next(i for i, e in enumerate(body.Shape.Edges)
               if type(e.Curve).__name__ == "Circle"
               and abs(e.Curve.Radius - 30) < 1e-6
               and abs(e.Curve.Center.z - 10) < 1e-6)
    out = _call(self, "add_curve_pattern", edges=[rim], count=6)
    ring = [(12.5, 21.651), (25, 0), (12.5, -21.651), (-12.5, -21.651),
            (-25, 0), (-12.5, 21.651)]
    report["p331_tour_du_bord"] = (
        out.get("ok") is True
        and _centers(body.Shape, 2) == sorted(ring))
    # Garder l'orientation : les copies gardent l'écart de l'original,
    # donc 5 mm vers la gauche partout.
    owner = body.Tip
    kept = _call(self, "set_params", feature=owner.Name,
                 values={"align": "keep"})
    centers = _centers(body.Shape, 2)
    report["p331_orientation_gardee"] = (
        kept.get("ok") is True and (10.0, 25.981) in centers
        and (25.0, 0.0) in centers)
    _call(self, "undo")

    # Un rectangle : le contour du dessus, un trou en retrait de 5 mm.
    body, hole = _plate_with_hole(self, "Répétition sur un contour", 0, -25)
    before = float(body.Shape.Volume)
    one = float(hole.AddSubShape.Volume)
    loop = [_edge_at(body.Shape, x, y, 10)
            for x, y in ((0, -30), (50, 0), (0, 30), (-50, 0))]
    out = _call(self, "add_curve_pattern", edges=loop, count=4)
    owner = body.Tip
    report["p331_contour_en_retrait"] = (
        out.get("ok") is True
        and _centers(body.Shape, 2) == [(-45, 0), (0, -25), (0, 25), (45, 0)]
        and _row(out, owner.Name)["curve_pattern"].get("edges") == loop)
    apart = _call(self, "set_params", feature=owner.Name,
                  values={"edges": [loop[0], loop[2]]})
    round_ = _call(self, "set_params", feature=owner.Name,
                   values={"spacing": 80, "count": 5})
    report["p331_refus"] = (
        apart.get("ok") is False and "seul tenant" in str(apart)
        and round_.get("ok") is False
        and abs(before - float(body.Shape.Volume) - 3 * one) < 1e-3)

    # Une arête droite, depuis un trou près du bout droit : vers la gauche.
    one_edge = _call(self, "set_params", feature=owner.Name,
                     values={"edges": [loop[0]], "count": 2, "spacing": 20})
    here = _centers(body.Shape, 2)
    other = _call(self, "set_params", feature=owner.Name,
                  values={"reversed": True})
    there = _centers(body.Shape, 2)
    report["p331_sens_inverse"] = (
        one_edge.get("ok") is True and other.get("ok") is True
        and sorted([here, there]) == [[(-20, -25), (0, -25)],
                                      [(0, -25), (20, -25)]])


def p332_repetition_bossage_et_helice(self, mark, report, etat):
    mark("p332: répétition d'un bossage, puis sur une hélice")
    import math
    self.new_part("Répétition d'un bossage")
    self.add_rect_sketch(100, 60)
    self.add_pad(10)
    name = self.sketch_start(face=self._top_face_id())["sketch"]
    self.sketch_add_rectangle(name, -45, -2, -35, 2)
    self.sketch_finish(name)
    self.add_pad(length=4)
    body = self._require_body()
    pad = body.Tip
    volume = float(body.Shape.Volume)
    path = self.sketch_start(face=self._top_face_id())["sketch"]
    self.sketch_add_line(path, -40, 0, 0, 0)
    self.sketch_add_line(path, 0, 0, 0, 25)
    self.sketch_finish(path)
    out = _call(self, "add_curve_pattern", curve=path, count=2,
                spacing=55, features=[pad.Name])
    # La copie, 15 mm après le coin, a tourné d'un quart de tour.
    turned = [f.BoundBox for f in body.Shape.Faces
              if abs(f.CenterOfMass.z - 14) < 1e-6
              and abs(f.CenterOfMass.x) < 1e-3]
    report["p332_bossage_tourne"] = (
        out.get("ok") is True and len(turned) == 1
        and abs(turned[0].XLength - 4) < 1e-3
        and abs(turned[0].YLength - 10) < 1e-3
        and abs(float(body.Shape.Volume) - volume - 160) < 1e-3)

    # Un bossage et un trou ensemble, le long d'une arête : les deux
    # formes figées partent de la même pièce.
    _call(self, "undo")
    name = self.sketch_start(face=self._top_face_id())["sketch"]
    self.sketch_add_circle(name, -40, -20, 2)
    self.sketch_finish(name)
    self.add_pocket(length=5)
    hole = body.Tip
    mixed = float(body.Shape.Volume)
    each = 160 - (volume - mixed)
    out = _call(self, "add_curve_pattern", count=3, spacing=20,
                edges=[_edge_at(body.Shape, 0, -30, 10)],
                features=[pad.Name, hole.Name])
    owner = body.Tip
    first = float(body.Shape.Volume)
    edit = _call(self, "set_params", feature=owner.Name, values={"count": 4})
    report["p332_bossage_et_trou"] = (
        out.get("ok") is True and edit.get("ok") is True
        and abs(first - mixed - 2 * each) < 1e-3
        and abs(float(body.Shape.Volume) - mixed - 3 * each) < 1e-3
        and self._curve_pattern_state(owner)["edges"]
        == [_edge_at(owner.BaseFeature.BaseFeature.Shape, 0, -30, 10)])

    # Des trous radiaux sur un cylindre, le long d'une hélice 3D.
    self.new_part("Répétition sur une hélice")
    name = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_circle(name, 0, 0, 20)
    self.sketch_finish(name)
    self.add_pad(60)
    name = self.sketch_start(plane="YZ")["sketch"]
    self.sketch_add_circle(name, 0, 10, 2)
    self.sketch_finish(name)
    self.add_pocket(through=True)
    body = self._require_body()
    _call(self, "curve_helix", pitch=20, height=40, radius=20)
    helix = self._require_doc().Objects[-1]
    out = _call(self, "add_curve_pattern", curve=helix.Name, count=4,
                spacing=15)
    axes = [f.Surface.Axis for f in body.Shape.Faces
            if type(f.Surface).__name__ == "Cylinder"
            and abs(f.Surface.Radius - 2) < 1e-6]
    turns = {round(math.degrees(math.atan2(a.y, a.x)) % 180, 2) for a in axes}
    report["p332_helice_radiale"] = (
        out.get("ok") is True and len(turns) == 4
        and all(abs(a.z) < 1e-4 for a in axes))


def p333_aretes_suivies(self, mark, report, etat):
    mark("p333: la répétition suit ses arêtes quand la pièce change")
    body, hole = _plate_with_hole(self, "Arêtes suivies", 0, 25)
    edge = _edge_at(body.Shape, 0, 30, 10)
    out = _call(self, "add_curve_pattern", edges=[edge], count=2, spacing=20)
    owner = body.Tip
    places = _centers(body.Shape, 2)

    def followed():
        """Les copies en place, l'arête du haut toujours suivie."""
        state = self._curve_pattern_state(owner)
        spot = owner.BaseFeature.Shape.Edges[state["edges"][0]].CenterOfMass
        return (_centers(body.Shape, 2) == places and body.Shape.isValid()
                and not self._frozen_failures
                and abs(spot.y - 30) < 1e-6 and abs(spot.z - 10) < 1e-6)

    def number():
        return self._curve_pattern_state(owner)["edges"]

    report["p333_posee"] = (out.get("ok") is True and len(places) == 2
                            and followed())
    # Un congé glissé juste avant la répétition.
    self.set_tip(hole.Name)
    self.add_fillet(3, edges=[_edge_at(body.Shape, -50, -30, 5)])
    fillet = body.Tip
    self.set_tip(owner.Name)
    report["p333_fonction_glissee_avant"] = followed()
    # Le congé réédité rogne l'arête suivie, qui perd son nom.
    seen = [number()]
    base = fillet.Base[0].Shape
    edit = _call(self, "set_params", feature=fillet.Name, values={
        "edges": [_edge_at(base, x, y, 5) for x, y in (
            (-50, -30), (50, -30), (50, 30), (-50, 30))]})
    seen.append(number())
    report["p333_arete_rognee"] = (edit.get("ok") is True and followed()
                                   and seen[0] != seen[1])
    # La plaque plus épaisse : les copies montent avec elle.
    self._require_doc().getObject("Pad").Length = 14
    self._recompute()
    report["p333_piece_plus_haute"] = (
        _centers(body.Shape, 2) == places and not self._frozen_failures
        and abs(body.Shape.BoundBox.ZMax - 14) < 1e-6)


def p334_repetition_change_de_matiere(self, mark, report, etat):
    mark("p334: une répétition de trous passe à un bossage")
    body, hole = _plate_with_hole(self, "Trou puis bossage", -40, -20)
    name = self.sketch_start(face=self._top_face_id())["sketch"]
    self.sketch_add_circle(name, -40, 20, 2)
    self.sketch_finish(name)
    self.add_pad(length=3)
    pad = body.Tip
    before = float(body.Shape.Volume)
    added = float(pad.AddSubShape.Volume)
    path = self.sketch_start(face=self._top_face_id())["sketch"]
    self.sketch_add_line(path, -40, 20, 20, 20)
    self.sketch_finish(path)
    points = self.sketch_start(face=self._top_face_id())["sketch"]
    self.sketch_add_point(points, 0, 0)
    self.sketch_finish(points)
    for key, op, params in (
            ("courbe", "add_curve_pattern", {"curve": path, "count": 2}),
            ("table", "add_table_pattern", {"offsets": [[20, 0, 0]]}),
            ("esquisse", "add_sketch_pattern", {"sketch": points})):
        made = _call(self, op, features=[hole.Name], **params)
        edit = _call(self, "set_params", feature=body.Tip.Name,
                     values={"features": [pad.Name]})
        report["p334_" + key] = (
            made.get("ok") is True and edit.get("ok") is True
            and abs(float(body.Shape.Volume) - before - added) < 1e-3)
        _call(self, "undo")
        _call(self, "undo")


def p335_repeter_une_repetition_sur_courbe(self, mark, report, etat):
    mark("p335: symétriser une répétition le long d'une courbe")
    body, hole = _plate_with_hole(self, "Courbe symétrisée", 10, 25)
    path = self.sketch_start(face=self._top_face_id())["sketch"]
    self.sketch_add_line(path, 10, 25, 40, 25)
    self.sketch_add_line(path, 40, 25, 40, -5)
    self.sketch_finish(path)
    _call(self, "add_curve_pattern", curve=path, count=3)
    curve = body.Tip
    row = [(10, 25), (40, 25), (40, -5)]
    out = _call(self, "add_mirror", plane="YZ", features=[curve.Name])
    report["p335_symetrie"] = (
        out.get("ok") is True and _centers(body.Shape, 2)
        == sorted(row + [(-x, y) for x, y in row]))
    edit = _call(self, "set_params", feature=curve.Name, values={"count": 5})
    row += [(25, 25), (40, 10)]
    report["p335_suit_la_courbe"] = (
        edit.get("ok") is True and _centers(body.Shape, 2)
        == sorted(row + [(-x, y) for x, y in row]))
    # Ce dont elle vit ne se supprime pas avant elle.
    refused = [_call(self, "delete_feature", feature=name)
               for name in (path, hole.Name, curve.Name)]
    report["p335_source_gardee"] = (
        not any(r.get("ok") for r in refused)
        and len(_centers(body.Shape, 2)) == 10)
