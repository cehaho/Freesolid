"""Selftest : répétition de remplissage (engine/fillpattern.py), et
occurrences à sauter des répétitions par esquisse, table et courbe."""

import math

from engine.selftest.courbes import (
    _call, _centers, _edge_at, _plate_with_hole, _row,
)


def _spots(points):
    """Les points des occurrences d'un aperçu, en X et Y."""
    return sorted((round(p["point"][0], 3) + 0.0, round(p["point"][1], 3) + 0.0)
                  for p in points)


def _state(kernel, owner):
    return next(f for f in kernel.get_tree()["features"]
                if f["name"] == owner.Name)


def _refused(kernel, op, text, /, **params):
    out = _call(kernel, op, **params)
    return out.get("ok") is False and text in str(out.get("error"))


def p390_remplir_une_face(self, mark, report, etat):
    mark("p390: remplir une face de trous")
    body, hole = _plate_with_hole(self, "Remplissage", 0, 0)
    one = float(hole.AddSubShape.Volume)
    before = float(body.Shape.Volume)
    top = self._top_face_id()

    # Trous Ø4 à 5 mm des bords d'une plaque 100 × 60 : centres à 43 mm au
    # plus en X, 23 mm en Y.
    shown = self.preview("add_fill_pattern", {
        "face": top, "spacing": 10, "margin": 5, "layout": "square"})
    untouched = body.Tip.Name == hole.Name
    out = _call(self, "add_fill_pattern", face=top, spacing=10, margin=5,
                layout="square")
    owner = body.Tip
    square = sorted((10.0 * i, 10.0 * j) for i in range(-4, 5)
                    for j in range(-2, 3))
    report["p390_en_carre"] = (
        out.get("ok") is True and _centers(body.Shape, 2) == square
        and abs(before - body.Shape.Volume - 44 * one) < 1e-3)
    report["p390_apercu"] = (
        untouched and _spots(shown["occurrences"])
        == [c for c in square if c != (0.0, 0.0)])

    # En quinconce : une rangée sur deux décalée d'un demi-pas.
    _call(self, "set_params", feature=owner.Name, values={"layout": "hex"})
    rise = 10 * math.sqrt(3) / 2
    hexa = sorted((round(10 * i + 5 * (j % 2), 3) + 0.0, round(rise * j, 3))
                  for j in range(-2, 3) for i in range(-5, 5)
                  if abs(10 * i + 5 * (j % 2)) <= 43)
    report["p390_en_quinconce"] = _centers(body.Shape, 2) == hexa

    # En cercles : 6 puis 12 copies ; celles qui sortent ne sont pas faites.
    _call(self, "set_params", feature=owner.Name, values={"layout": "rings"})
    rings = _centers(body.Shape, 2)
    report["p390_en_cercles"] = (
        sum(abs(math.hypot(*c) - 10) < 1e-3 for c in rings) == 6
        and sum(abs(math.hypot(*c) - 20) < 1e-3 for c in rings) == 12
        and all(abs(x) <= 43.001 and abs(y) <= 23.001 for x, y in rings))

    # La marge et le pas se rééditent, l'annulation les rend.
    _call(self, "set_params", feature=owner.Name,
          values={"layout": "square", "margin": 12, "spacing": 12})
    wide = _centers(body.Shape, 2) == sorted(
        (12.0 * i, 12.0 * j) for i in range(-3, 4) for j in range(-1, 2))
    state = _state(self, owner)["fill_pattern"]
    self.undo()
    body = self._require_body()
    report["p390_reeditee"] = (
        wide and state["margin"] == 12 and state["spacing"] == 12
        and state["layout"] == "square" and state["features"] == [hole.Name]
        and _centers(body.Shape, 2) == rings)

    report["p390_refus"] = (
        _refused(self, "set_params", "se touchent", feature=owner.Name,
                 values={"spacing": 3})
        and _refused(self, "set_params", "aucune copie", feature=owner.Name,
                     values={"spacing": 90})
        and _refused(self, "set_params", "marge", feature=owner.Name,
                     values={"margin": -1})
        and _centers(self._require_body().Shape, 2) == rings)


def p391_remplissage_qui_suit(self, mark, report, etat):
    mark("p391: le remplissage évite les trous et suit sa face")
    body, hole = _plate_with_hole(self, "Remplissage suivi", 0, 0)
    # Un trou Ø20 déjà là : les copies l'évitent.
    big = self.sketch_start(face=self._top_face_id())["sketch"]
    self.sketch_add_circle(big, 25, 0, 10)
    self.sketch_finish(big)
    self.add_pocket(through=True)
    _call(self, "add_fill_pattern", face=self._top_face_id(), spacing=10,
          margin=3, layout="square", features=[hole.Name],
          skip=[[-1, 0], [0, -2]])
    owner = body.Tip
    want = sorted((10.0 * i, 10.0 * j) for i in range(-4, 5)
                  for j in range(-2, 3)
                  if math.hypot(10 * i - 25, 10 * j) >= 15
                  and (i, j) not in ((-1, 0), (0, -2)))
    report["p391_evite_un_trou"] = _centers(body.Shape, 2) == want
    report["p391_sauts"] = (
        _state(self, owner)["fill_pattern"]["skip"] == [[-1, 0], [0, -2]])

    def followed(places):
        """Les copies en place, la face du dessus toujours remplie."""
        state = _state(self, owner)["fill_pattern"]
        face = owner.BaseFeature.Shape.Faces[state["face"]]
        return (_centers(body.Shape, 2) == places and body.Shape.isValid()
                and not self._frozen_failures
                and state["skip"] == [[-1, 0], [0, -2]]
                and abs(face.CenterOfMass.z - body.Shape.BoundBox.ZMax)
                < 1e-6)

    # Des congés glissés juste avant : la face perd ses coins et son numéro.
    self.set_tip(owner.BaseFeature.Name)
    self.add_fillet(3, edges=[_edge_at(body.Shape, x, y, 5) for x, y in (
        (-50, -30), (50, -30), (50, 30), (-50, 30))])
    self.set_tip(owner.Name)
    report["p391_fonction_glissee_avant"] = followed(want)
    # Plus haute, puis plus large : la trame s'étend, les sauts restent.
    pad = next(o for o in body.Group if o.TypeId == "PartDesign::Pad")
    pad.Length = 14
    self._recompute()
    higher = followed(want)
    sketch = pad.Profile[0]
    wide = next(i for i, c in enumerate(sketch.Constraints)
                if abs(c.Value - 100) < 1e-6)
    sketch.setDatum(wide, 120)
    self._recompute()
    report["p391_suit_la_piece"] = higher and followed(sorted(
        want + [(x, 10.0 * j) for x in (-50.0, 50.0) for j in range(-2, 3)]))
    want = _centers(body.Shape, 2)

    # Les occurrences sautées reviennent.
    _call(self, "set_params", feature=owner.Name, values={"skip": []})
    report["p391_sauts_rendus"] = (
        len(_centers(self._require_body().Shape, 2)) == len(want) + 2
        and _state(self, owner)["fill_pattern"]["skip"] == [])


def p392_direction_du_remplissage(self, mark, report, etat):
    mark("p392: direction du remplissage, bossages, face de côté")
    body, _ = _plate_with_hole(self, "Remplissage orienté", 0, 0)
    axis = self.add_datum_axis(points=[[-50, -30, 10], [50, 30, 10]])
    axis = next(o for o in body.Group if o.TypeId == "PartDesign::Line")
    way = math.atan2(60, 100)
    _call(self, "add_fill_pattern", face=self._top_face_id(), spacing=15,
          margin=2, layout="square", axis="datum:" + axis.Name)
    owner = body.Tip
    spots = _centers(body.Shape, 2)
    first = (round(15 * math.cos(way), 3), round(15 * math.sin(way), 3))
    state = _state(self, owner)["fill_pattern"]
    report["p392_axe_de_reference"] = (
        first in spots and state["axis"] == "datum:" + axis.Name
        and state["axis_label"] == axis.Label
        and _refused(self, "delete_feature", "sert d'axe",
                     feature=axis.Name))

    # Une arête droite, dans le sens de Y : la même trame qu'en X, tournée.
    base = self._frozen_chain_base(self._sketch_pattern_frozen(owner))
    edge = _edge_at(base.Shape, 50, 0, 10)
    _call(self, "set_params", feature=owner.Name,
          values={"edge": edge, "layout": "hex"})
    spots = _centers(body.Shape, 2)
    state = _state(self, owner)["fill_pattern"]
    report["p392_arete"] = (
        (0.0, 15.0) in spots and (15.0, 0.0) not in spots
        and state["edge"] == edge and state["axis"] is None)
    report["p392_refus_perpendiculaire"] = _refused(
        self, "set_params", "perpendiculaire", feature=owner.Name,
        values={"axis": "Z"})

    # Des bossages carrés sur une face de côté.
    self.new_part("Remplissage de bossages")
    self.add_rect_sketch(40, 60)
    self.add_pad(30)
    body = self._require_body()
    side = next(i for i, f in enumerate(body.Shape.Faces)
                if (f.CenterOfMass - self._app().Vector(20, 0, 15)).Length
                < 1e-6)
    sketch = self.sketch_start(face=side)["sketch"]
    obj = self._get_sketch(sketch)
    inside = obj.Placement.inverse().multVec(self._app().Vector(20, 0, 15))
    self.sketch_add_rectangle(sketch, inside.x - 2, inside.y - 2,
                              inside.x + 2, inside.y + 2)
    self.sketch_finish(sketch)
    self.add_pad(3)
    one = float(body.Tip.AddSubShape.Volume)
    before = float(body.Shape.Volume)
    side = next(i for i, f in enumerate(body.Shape.Faces)
                if abs(f.CenterOfMass.x - 20) < 1e-6
                and abs(f.normalAt(0, 0).x) > 0.99)
    out = _call(self, "add_fill_pattern", face=side, spacing=8, margin=1,
                layout="square")
    # 60 × 30, carrés de 4 à 1 mm du bord : 27 mm en Y, 12 mm en Z.
    report["p392_bossages"] = (
        out.get("ok") is True
        and abs(body.Shape.Volume - before - 20 * one) < 1e-3)


def p393_sauter_dans_les_repetitions(self, mark, report, etat):
    mark("p393: occurrences à sauter par esquisse, table et courbe")
    body, hole = _plate_with_hole(self, "Sauts", -40, 0)
    rows = [[20, 0, 0], [40, 0, 0], [60, 0, 0], [80, 0, 0]]
    shown = self.preview("add_table_pattern", {
        "offsets": rows, "skip": [2]})
    _call(self, "add_table_pattern", offsets=rows, skip=[2])
    owner = body.Tip
    skipped = _centers(body.Shape, 2) == [
        (-40.0, 0.0), (-20.0, 0.0), (20.0, 0.0), (40.0, 0.0)]
    report["p393_table"] = (
        skipped and _state(self, owner)["table_pattern"]["skip"] == [[2, 0]]
        and [p["at"] for p in shown["occurrences"]]
        == [[1, 0], [2, 0], [3, 0], [4, 0]])
    # Deux lignes de moins : le rang 3 part avec la sienne.
    _call(self, "set_params", feature=owner.Name, values={"skip": [1, 3]})
    _call(self, "set_params", feature=owner.Name,
          values={"offsets": rows[:2]})
    report["p393_table_reeditee"] = (
        _centers(body.Shape, 2) == [(-40.0, 0.0), (0.0, 0.0)]
        and _state(self, owner)["table_pattern"]["skip"] == [[1, 0]]
        and _refused(self, "set_params", "sautées", feature=owner.Name,
                     values={"skip": [1, 2]}))

    body, hole = _plate_with_hole(self, "Sauts par esquisse", -40, 0)
    points = self.sketch_start(face=self._top_face_id())["sketch"]
    for x in (-20, 0, 20):
        self.sketch_add_point(points, x, 10)
    self.sketch_finish(points)
    _call(self, "add_sketch_pattern", sketch=points, skip=[[1, 0]])
    owner = body.Tip
    first = _centers(body.Shape, 2) == [
        (-40.0, 0.0), (0.0, 10.0), (20.0, 10.0)]
    out = _call(self, "set_params", feature=owner.Name,
                values={"skip": [[3, 0]]})
    report["p393_esquisse"] = (
        first and _centers(body.Shape, 2) == [
            (-40.0, 0.0), (-20.0, 10.0), (0.0, 10.0)]
        and _row(out, owner.Name)["sketch_pattern"]["skip"] == [[3, 0]])

    body, hole = _plate_with_hole(self, "Sauts par courbe", -40, 0)
    path = self.sketch_start(face=self._top_face_id())["sketch"]
    self.sketch_add_line(path, -40, 0, 40, 0)
    self.sketch_finish(path)
    _call(self, "add_curve_pattern", curve=path, count=5, skip=[2, 4])
    owner = body.Tip
    first = _centers(body.Shape, 2) == [
        (-40.0, 0.0), (-20.0, 0.0), (20.0, 0.0)]
    # Trois occurrences : le rang 4 n'existe plus.
    _call(self, "set_params", feature=owner.Name, values={"count": 3})
    report["p393_courbe"] = (
        first and _centers(body.Shape, 2) == [(-40.0, 0.0), (0.0, 0.0)]
        and _state(self, owner)["curve_pattern"]["skip"] == [[2, 0]])

    # Répéter une répétition qui saute : la copie sautée ne revient pas.
    self.add_mirror(plane="XZ", features=[owner.Name])
    report["p393_repetee"] = (
        _centers(self._require_body().Shape, 2)
        == [(-40.0, 0.0), (0.0, 0.0)])
