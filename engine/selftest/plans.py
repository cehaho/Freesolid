"""Étapes du selftest : plans de référence à plusieurs appuis, départ et
arrivée des extrusions.

Fonctions (self, mark, report, etat) : self est le Kernel.
"""

import math


def _outils(kernel):
    """Raccourcis des étapes : l'op par le dispatch, et ce qu'on lit."""
    from engine.kernel import dispatch

    def do(op, **params):
        answer = dispatch(kernel, op, params)
        return answer.get("error") or True

    def edit(name, **values):
        return do("set_params", feature=name, values=values)

    def rank(kind, test):
        shape = kernel._require_body().Shape
        return next(i for i, e in enumerate(getattr(shape, kind)) if test(e))

    def row(name):
        return next(f for f in kernel.get_tree()["features"]
                    if f["name"] == name)

    return do, edit, rank, row


def _sketch(kernel, *shapes, plane="XY", **where):
    """Esquisse finie : ``(x1, y1, x2, y2)`` un rectangle, ``(x, y, r)`` un
    cercle, ``("line", x1, y1, x2, y2)`` un trait."""
    name = kernel.sketch_start(**(where or {"plane": plane}))["sketch"]
    for shape in shapes:
        if shape[0] == "line":
            kernel.sketch_add_line(name, *shape[1:])
        elif len(shape) == 3:
            kernel.sketch_add_circle(name, *shape)
        else:
            kernel.sketch_add_rectangle(name, *shape)
    kernel.sketch_finish(name)
    return name


def _near(a, b, gap=1e-6):
    if isinstance(a, (tuple, list)):
        return len(a) == len(b) and all(_near(x, y, gap)
                                        for x, y in zip(a, b))
    return abs(a - b) < gap


def p185_plans_a_plusieurs_appuis(self, mark, report, etat):
    mark("p185: plans par trois points, arête et angle, courbe, cylindre, "
         "mi-distance")
    do, edit, rank, row = _outils(self)
    seen = etat.p185 = {}
    # Un bloc 40×20×10 et, à côté, un cylindre de rayon 5 haut de 10.
    self.new_part("Plans à plusieurs appuis")
    block = _sketch(self, (0, 0, 40, 20), (60, 10, 5))
    self.add_pad(10, sketch=block)
    pad = self._require_body().Tip

    def face(x=None, y=None, z=None):
        return rank("Faces", lambda f: "Plane" in f.Surface.TypeId
                    and f.CenterOfMass.x < 45 and all(
                        want is None or abs(got - want) < 1e-6
                        for got, want in zip(f.CenterOfMass, (x, y, z))))

    top, bottom = face(x=20, z=10), face(x=20, z=0)
    front, left = face(y=0), face(x=0)
    wall = rank("Faces", lambda f: "Cylinder" in f.Surface.TypeId)
    edge = rank("Edges", lambda e: _near(tuple(e.CenterOfMass), (20, 0, 10)))

    def plane(**params):
        """Le plan créé : ``(nom, normale, point)``, ou le refus."""
        count = len(self._doc.Objects)
        shown = self.preview("add_datum_plane", params) if (
            params.pop("_shown", True)) else None
        answer = do("add_datum_plane", **params)
        if answer is not True:
            return answer, len(self._doc.Objects) == count
        made = [o for o in self._doc.Objects
                if o.TypeId == "PartDesign::Plane"][-1]
        same = shown is None or _near(shown["plane"],
                                      list(made.Placement.Matrix.A))
        return made.Name, same

    def at(name):
        place = self._doc.getObject(name).Placement
        way = self._plane_normal(self._doc.getObject(name))
        return tuple(way), tuple(place.Base)

    def refused(**params):
        return plane(_shown=False, **params)

    # Trois points : le plan passe par eux.
    corners = [[0, 0, 0], [40, 0, 0], [0, 20, 10]]
    points, seen["points_apercu"] = plane(mode="points", vertices=corners)
    way, base = at(points)
    seen["points"] = [round(sum((c - b) * w for c, b, w in
                                zip(corner, base, way)), 9)
                      for corner in corners]
    seen["points_spec"] = row(points).get("reference")
    seen["points_refus"] = refused(mode="points", vertices=[
        [0, 0, 0], [40, 0, 0], [40, 0, 0]])

    # Une arête et un angle, depuis une face ou un plan d'origine.
    tilted, seen["edge_apercu"] = plane(mode="edge", edge=edge, face=top,
                                        angle=30)
    cos, sin = math.cos(math.pi / 6), math.sin(math.pi / 6)
    seen["edge"] = at(tilted)
    seen["edge_spec"] = row(tilted).get("reference")
    seen["edge_front"] = (edit(tilted, face=front, angle=0), at(tilted)[0])
    seen["edge_base"] = (edit(tilted, base="XY", angle=90),
                         at(tilted)[0], row(tilted).get("reference"))
    seen["edge_refus"] = refused(mode="edge", edge=edge, face=left)

    # Perpendiculaire à une arête, puis à une esquisse de deux traits.
    across, seen["normal_apercu"] = plane(mode="normal", edge=edge, at=25)
    seen["normal"] = at(across)
    path = _sketch(self, ("line", 0, 30, 0, 60), ("line", 0, 60, 30, 60),
                   plane="XZ")
    follow, _ = plane(mode="normal", curve=path, at=0)
    ends = [at(follow)]
    for percent in (75, 100):
        ends.append((edit(follow, at=percent), at(follow)))
    seen["curve"] = ends
    seen["curve_spec"] = row(follow).get("reference")

    # Tangent au cylindre, parallèle à la face avant ; puis de l'autre côté,
    # puis tourné de 90°.
    touch, seen["tangent_apercu"] = plane(mode="tangent", cylinder=wall,
                                          face=front)
    seen["tangent"] = at(touch)
    seen["tangent_flip"] = (edit(touch, flip=True), at(touch))
    seen["tangent_angle"] = (edit(touch, base="YZ", flip=False), at(touch))
    seen["tangent_spec"] = row(touch).get("reference")
    alone, _ = plane(mode="tangent", cylinder=wall)
    seen["tangent_seul"] = row(alone)["reference"].get("base")
    do("delete_feature", feature=alone)
    seen["tangent_refus"] = (refused(mode="tangent", cylinder=wall, face=top),
                             refused(mode="tangent", cylinder=top))

    # Le bloc passe à 16 de haut, le cylindre à 8 de rayon : ils suivent.
    # (FreeCAD 1.1 perd le nom d'une arête quand la hauteur change, et
    # refuse : la pièce reste telle quelle.)
    modern = self.ping()["plane_middle"]
    seen["grow"] = edit(pad.Name, length=16) is True
    height = 16 if modern else 10
    seen["follow"] = (at(tilted)[1][2], at(touch)[1])
    self.sketch_edit(block)
    circle = next(i for i, geo in enumerate(
        self._doc.getObject(block).Geometry)
        if geo.TypeId == "Part::GeomCircle")
    self.sketch_dim(block, circle, value=16)
    seen["wider"] = do("sketch_finish", sketch=block)
    seen["wider_at"] = at(touch)[1]

    # À mi-distance : natif depuis FreeCAD 26.3, refusé avant.
    middle, shown = plane(mode="middle", faces=[top, bottom], _shown=False)
    if self.ping()["plane_middle"]:
        seen["middle"] = (at(middle)[1][2], row(middle).get("reference"))
        # Et un plan change de façon d'être défini, aller et retour.
        seen["switch"] = (
            edit(middle, mode="offset", base="XY", offset=3),
            at(middle)[1][2], row(middle).get("reference"),
            edit(middle, mode="points", vertices=[
                [0, 0, 0], [40, 0, 0], [0, 20, 0]]), at(middle)[1][2])
    else:
        seen["middle"] = middle
    # Supprimés, ils emportent leurs objets cachés.
    for name in (tilted, touch):
        seen["delete_" + name] = do("delete_feature", feature=name)
    seen["hidden"] = [o.Name for o in self._doc.Objects
                      if self._is_thin_helper(o)]
    ahead = (0, -1, 0)
    where = {"kind": "plane", "mode": "edge", "edge": edge}
    report["p185_trois_points"] = (
        seen["points_apercu"] and _near(seen["points"], [0, 0, 0])
        and seen["points_spec"] == {
            "kind": "plane", "mode": "points",
            "vertices": [[float(c) for c in p] for p in corners]}
        and "alignés" in seen["points_refus"][0] and seen["points_refus"][1])
    report["p185_arete_et_angle"] = (
        seen["edge_apercu"]
        and _near(seen["edge"], ((0, -sin, cos), (0, 0, 10)))
        and seen["edge_spec"] == {**where, "face": top, "angle": 30.0}
        and seen["edge_front"][0] is True
        and _near(seen["edge_front"][1], ahead)
        and seen["edge_base"][0] is True
        and _near(seen["edge_base"][1], ahead)
        and seen["edge_base"][2] == {**where, "base": "XY", "angle": 90.0}
        and "parallèle" in seen["edge_refus"][0] and seen["edge_refus"][1])
    first, quarter, last = seen["curve"]
    report["p185_perpendiculaire_a_une_courbe"] = (
        seen["normal_apercu"]
        and _near(abs(seen["normal"][0][0]), 1)
        and _near(seen["normal"][1], (10, 0, 10))
        and _near(abs(first[0][2]), 1) and _near(first[1], (0, 0, 30))
        and quarter[0] is True and _near(abs(quarter[1][0][0]), 1)
        and _near(quarter[1][1], (15, 0, 60))
        and last[0] is True and _near(last[1][1], (30, 0, 60))
        and seen["curve_spec"]["curve"] == path
        and seen["curve_spec"]["at"] == 100.0)
    report["p185_tangent_a_un_cylindre"] = (
        seen["tangent_apercu"] and seen["tangent_seul"] == "XZ"
        and _near(seen["tangent"], (ahead, (60, 5, 5)))
        and seen["tangent_flip"][0] is True
        and _near(seen["tangent_flip"][1], ((0, 1, 0), (60, 15, 5)))
        and seen["tangent_angle"][0] is True
        and _near(seen["tangent_angle"][1], ((1, 0, 0), (65, 10, 5)))
        and seen["tangent_spec"] == {
            "kind": "plane", "mode": "tangent", "cylinder": wall,
            "base": "YZ", "angle": 0.0, "flip": False}
        and all(isinstance(r[0], str) and r[1]
                for r in seen["tangent_refus"]))
    report["p185_les_plans_suivent_la_piece"] = (
        seen["grow"] == modern
        and _near(seen["follow"], (height, (65, 10, height / 2)))
        and seen["wider"] is True
        and _near(seen["wider_at"], (68, 10, height / 2)))
    if modern:
        back, z1, spec1, again, z2 = seen["switch"]
        report["p185_mi_distance"] = (
            _near(seen["middle"][0], height / 2)
            and seen["middle"][1] == {"kind": "plane", "mode": "middle",
                                      "faces": [top, bottom]}
            and back is True and _near(z1, 3)
            and spec1 == {"kind": "plane", "base": "XY", "offset": 3.0,
                          "angle": 0.0}
            and again is True and _near(z2, 0))
    else:
        report["p185_mi_distance"] = "26.3" in seen["middle"]
    report["p185_supprimes_sans_reste"] = (
        seen["hidden"] == [] and all(
            seen["delete_" + name] is True for name in (tilted, touch)))


def p186_depart_et_arret_d_extrusion(self, mark, report, etat):
    mark("p186: extrusion depuis une face ou à distance, jusqu'à un sommet "
         "ou un corps")
    do, edit, rank, row = _outils(self)
    seen = etat.p186 = {}
    modern = self.ping()["extrude_start"]

    def reach(name):
        """Bas et haut de ce que la fonction ajoute ou enlève."""
        obj = self._doc.getObject(name)
        shape = obj.AddSubShape
        return (round(shape.BoundBox.ZMin, 6), round(shape.BoundBox.ZMax, 6),
                round(shape.Volume, 6))

    def made(op, *shape, plane="XY", **params):
        sketch = _sketch(self, shape, plane=plane)
        answer = do(op, sketch=sketch, **params)
        tip = self._thin_owner(self._require_body().Tip)
        if answer is not True:
            do("delete_feature", feature=sketch)
            return answer
        return tip.Name, reach(tip.Name)

    # Un bloc 40×40×10, et un autre corps au-dessus, de 30 à 35.
    self.new_part("Départ et arrêt")
    self.add_pad(10, sketch=_sketch(self, (0, 0, 40, 40)))
    home = self._require_body()
    do("add_datum_plane", base="XY", offset=30)
    high = [f["name"] for f in self.get_tree()["features"]
            if f["type"] == "PartDesign::Plane"][-1]
    self.add_pad(5, sketch=_sketch(self, (-10, -10, 60, 60), datum=high),
                 merge=False)
    roof = self._require_body()
    roof_name = roof.Name
    do("set_active_body", body=home.Name)

    def top():
        """La face du dessus du bloc, dont le numéro change avec la pièce."""
        return rank("Faces", lambda f: abs(f.CenterOfMass.z - 10) < 1e-6
                    and f.Area > 1000)

    # Jusqu'à un sommet du dessus, l'esquisse sous le bloc.
    low = made("add_pad", 50, 0, 55, 5, cond="sommet", vertex=[40, 40, 10],
               merge=True, bodies=[])
    seen["sommet"] = low
    seen["sommet_state"] = row(low[0])["extrude"]
    seen["sommet_edit"] = (edit(low[0], vertex=[0, 0, 0], cond="borgne",
                                length=4), edit(low[0], cond="borgne",
                                                length=4), reach(low[0]),
                           edit(low[0], cond="sommet"),
                           edit(low[0], cond="sommet", vertex=[40, 0, 10]),
                           reach(low[0]))

    # Jusqu'au corps du dessus, puis ce corps monte.
    up = made("add_pad", 5, 5, 15, 15, cond="corps", to_body=roof.Name,
              bodies=[])
    seen["corps"] = up
    seen["corps_state"] = row(up[0])["extrude"]
    seen["corps_suit"] = (edit(high, offset=33), reach(up[0]))
    seen["corps_edit"] = (edit(up[0], cond="borgne", length=12),
                          reach(up[0]),
                          edit(up[0], cond="corps", to_body=roof.Name),
                          reach(up[0]))
    seen["corps_refus"] = (
        made("add_pad", 70, 70, 80, 80, cond="corps", to_body=roof.Name,
             bodies=[]),
        made("add_pad", 5, 25, 15, 35, cond="corps", to_body=home.Name,
             bodies=[]))
    # Enlèvement jusqu'au sommet du dessous.
    hole = made("add_pocket", 30, 30, 35, 35, cond="sommet",
                vertex=[0, 0, 10], reversed=True, bodies=[])
    seen["pocket"] = hole

    if not modern:
        seen["start_refus"] = made("add_pad", 20, 20, 25, 25, length=5,
                                   start="distance", start_offset=3)
    else:
        away = made("add_pad", 20, 20, 25, 25, length=5, start="distance",
                    start_offset=15, bodies=[])
        seen["distance"] = away
        seen["distance_state"] = row(away[0])["extrude"]
        seen["arrow"] = self.feature_drag_info(away[0])["drag"]["point"]
        base = self._doc.getObject(away[0]).BaseFeature.Shape
        rest = next(i for i, f in enumerate(base.Faces)
                    if abs(f.CenterOfMass.z - 10) < 1e-6 and f.Area > 1000)
        seen["distance_edit"] = (
            edit(away[0], start_offset="12,5"), reach(away[0]),
            edit(away[0], start="face", start_face=rest), reach(away[0]),
            row(away[0])["extrude"]["start_face"] == rest,
            edit(away[0], start="esquisse"), reach(away[0]))
        seen["face"] = made("add_pad", 20, 5, 25, 10, length=5, start="face",
                            start_face=top(), bodies=[])
        cut = made("add_pocket", 20, 30, 25, 35, length=4, start="face",
                   start_face=top(), bodies=[])
        seen["cut"] = cut
        # Paroi à extrémités fermées : la cavité part du même endroit.
        box = made("add_pad", 60, 0, 70, 10, length=10, start="distance",
                   start_offset=5, bodies=[],
                   thin={"thickness": 1, "reversed": True, "caps": 1})
        seen["box"] = box
        seen["box_volume"] = round(sum(
            s.Volume for s in self._require_body().Shape.Solids
            if s.BoundBox.XMin > 59), 6)
        seen["start_refus"] = (
            made("add_pad", 0, 0, 5, 5, length=5, start="face"),
            made("add_pad", 0, 0, 5, 5, length=5, start="face",
                 start_face=top(), merge=False),
            made("add_pad", 0, 0, 5, 5, length=5, start="face",
                 start_face=rank("Faces", lambda f: abs(
                     f.CenterOfMass.x) < 1e-6 and f.Area > 300)))
    # Sans corps nommé, l'extrusion fond celui où elle s'arrête : elle le
    # touche.
    seen["fuse"] = made("add_pad", 0, 20, 5, 25, cond="corps",
                        to_body=roof.Name)
    seen["fuse_solids"] = [round(s.BoundBox.ZMax) for s in
                           home.Shape.Solids if s.BoundBox.XMin < 0]
    seen["fuse_undo"] = do("undo") and do("undo")
    # Supprimées, elles emportent le plan et le liant cachés.
    seen["delete"] = [do("delete_feature", feature=n)
                      for n in (hole[0], up[0], low[0])]
    seen["hidden"] = [o.Name for o in self._doc.Objects
                      if getattr(o, "FreeSolidArrival", "")]
    seen["clean"] = not any(f["error"] for f in self.get_tree()["features"])

    # Un corps en pointe : ses deux faces arrêtent le profil. En marche
    # d'escalier, FreeCAD ne sait pas : refusé, la pièce reste entière.
    for key, points in (
            ("pointe", [(-20, 60), (10, 40), (40, 60)]),
            ("marche", [(-20, 60), (-20, 40), (10, 40), (10, 50), (40, 50),
                        (40, 60)])):
        self.new_part("Arrêt sur " + key)
        self.add_pad(10, sketch=_sketch(self, (0, 0, 20, 20)))
        home = self._require_body()
        closed = zip(points, points[1:] + points[:1])
        self.add_pad(40, sketch=_sketch(
            self, *[("line", *a, *b) for a, b in closed], plane="XZ"),
            reversed=True, merge=False)
        other = self._require_body()
        do("set_active_body", body=home.Name)
        count = len(self._doc.Objects)
        seen[key] = (made("add_pad", 5, 5, 15, 15, cond="corps",
                          to_body=other.Name, bodies=[]),
                     len(self._doc.Objects) == count)

    def state(got, **want):
        return all(got[key] == value for key, value in want.items())

    first, back, height, lost, again, full = seen["sommet_edit"]
    report["p186_jusqu_au_sommet"] = (
        seen["sommet"][1] == (0.0, 10.0, 250.0)
        and state(seen["sommet_state"], cond="sommet",
                  vertex=[40.0, 40.0, 10.0], face=None)
        and isinstance(first, str) and back is True
        and height == (0.0, 4.0, 100.0) and isinstance(lost, str)
        and again is True and full == (0.0, 10.0, 250.0)
        and seen["pocket"][1] == (0.0, 10.0, 250.0))
    report["p186_jusqu_au_corps"] = (
        seen["corps"][1] == (0.0, 30.0, 3000.0)
        and state(seen["corps_state"], cond="corps", vertex=None)
        and seen["corps_state"]["to_body"]["name"] == roof_name
        and seen["corps_suit"] == (True, (0.0, 33.0, 3300.0))
        and seen["corps_edit"] == (True, (0.0, 12.0, 1200.0),
                                   True, (0.0, 33.0, 3300.0))
        and all(isinstance(r, str) for r in seen["corps_refus"])
        and seen["pointe"][0][1] == (0.0, 43.333333, 4166.666667)
        and isinstance(seen["marche"][0], str) and seen["marche"][1])
    report["p186_fond_le_corps_touche"] = (
        seen["fuse"][1] == (0.0, 33.0, 825.0)
        and seen["fuse_solids"] == [38] and seen["fuse_undo"] is True)
    report["p186_supprimees_sans_reste"] = (
        seen["delete"] == [True, True, True] and seen["hidden"] == []
        and seen["clean"])
    if not modern:
        report["p186_depart"] = "26.3" in seen["start_refus"]
        return
    typed, z1, onto, z2, kept, home_again, z3 = seen["distance_edit"]
    report["p186_depart"] = (
        seen["distance"][1] == (15.0, 20.0, 125.0)
        and state(seen["distance_state"], start="distance",
                  start_offset=15.0)
        and _near(seen["arrow"], [22.5, 22.5, 20.0])
        and typed is True and z1 == (12.5, 17.5, 125.0)
        and onto is True and z2 == (10.0, 15.0, 125.0) and kept
        and home_again is True and z3 == (0.0, 5.0, 125.0)
        and seen["face"][1] == (10.0, 15.0, 125.0)
        and seen["cut"][1] == (6.0, 10.0, 100.0)
        and seen["box"][1] == (5.0, 15.0, 1000.0)
        and _near(seen["box_volume"], 488)
        and all(isinstance(r, str) for r in seen["start_refus"]))


def p215_barre_entre_deux_corps(self, mark, report, etat):
    mark("p215: barre de retour — au-dessus de ce qu'un autre corps attend")
    from engine.kernel import dispatch

    def rect(x1, y1, x2, y2, plane="XY"):
        sketch = self.sketch_start(plane=plane)["sketch"]
        self.sketch_add_rectangle(sketch, x1, y1, x2, y2)
        self.sketch_finish(sketch)
        return sketch

    def volume():
        return self.mass_properties()["volume_mm3"]

    def near(value, wanted):
        return abs(value - wanted) < 1e-3

    def rows():
        tree = self.get_tree()
        return {f["name"]: f for f in tree["features"]
                + tree["other_features"]}

    # Une plaque et sa tour ; à côté, un bloc relié à la tour par un
    # bossage « jusqu'au corps », qui fond les deux corps.
    self.new_part("Barre entre deux corps")
    self.add_pad(10, sketch=rect(20, 0, 80, 60))
    base = self._require_body().Tip.Name
    first = self._require_body().Name
    self.add_pad(40, sketch=rect(40, 20, 60, 40))
    self.add_pad(40, sketch=rect(-20, 20, 0, 40), merge=False)
    second = self._require_body().Name
    sketch = self.sketch_start(plane="YZ")["sketch"]
    self.sketch_add_rectangle(sketch, 25, 25, 35, 35)
    self.sketch_finish(sketch)
    made = dispatch(self, "add_pad", {
        "sketch": sketch, "cond": "corps", "to_body": first})
    arm = [o.Name for o in self._doc.Objects
           if o.TypeId == "PartDesign::Pad"][-1]
    whole = volume()
    report["p215_relie_les_corps"] = made.get("ok") is True

    # Au rang de la plaque : elle seule se montre, active, sans erreur
    # criée pour ce qui attend sous la barre ; puis tout revient.
    ranked = dispatch(self, "set_tip", {"feature": base})
    alone = (ranked.get("ok") is True and near(volume(), 36000)
             and self._require_body().Name == first)
    quiet = not any(f.get("error") for f in rows().values()) \
        and not self.rebuild_errors()["errors"]
    # Et la pièce se modifie là où est la barre.
    drilled = dispatch(self, "add_pocket", {
        "through": True, "midplane": True, "sketch": rect(25, 5, 35, 15)})
    dug = near(volume(), 35000)
    back = dispatch(self, "tip_to_end", {})
    report["p215_barre_au_dessus"] = alone and quiet
    report["p215_modifier_sous_la_barre"] = (
        drilled.get("ok") is True and dug and back.get("ok") is True
        and near(volume(), whole - 1000)
        and self._require_body().Name == second
        and not self.rebuild_errors()["errors"])

    # La réédition au rang aussi ; les repères des flèches et la mesure
    # lisent la pièce affichée sans rendre la barre.
    shown = dispatch(self, "rank_view", {"feature": base})
    dispatch(self, "rank_view_end", {})
    shown2 = dispatch(self, "rank_view", {"feature": arm})
    frame = dispatch(self, "pattern_frame", {"axis": "X"})
    face = dispatch(self, "face_frame", {"face": 0})
    held = self._rank_view is not None
    dispatch(self, "rank_view_end", {})
    report["p215_vue_au_rang"] = (
        shown.get("ok") is True and shown2.get("ok") is True
        and frame.get("ok") is True and face.get("ok") is True and held
        and near(volume(), whole - 1000))
    # Une fonction au-dessus de la barre, elle, se refuse toujours.
    dispatch(self, "set_tip", {"feature": base})
    report["p215_refus_au_dessus"] = (
        dispatch(self, "add_fillet", {"radius": 500, "edges": [0]})
        .get("ok") is not True and near(volume(), 36000))
    dispatch(self, "tip_to_end", {})


def p240_esquisse_sur_face_courbe(self, mark, report, etat):
    mark("p240: une face courbe ne porte ni esquisse ni perçage")
    from engine.kernel import dispatch

    self.new_part("Face courbe")
    sketch = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_circle(sketch, 0, 0, 10)
    self.sketch_finish(sketch)
    self.add_pad(20, sketch=sketch)
    faces = self._require_body().Tip.Shape.Faces
    curved = next(i for i, f in enumerate(faces) if f.findPlane() is None)
    flat = next(i for i, f in enumerate(faces) if f.findPlane() is not None)
    count = len(self._doc.Objects)

    def refused(op, params):
        said = dispatch(self, op, params)
        return (said.get("ok") is not True
                and "face plane" in str(said.get("error"))
                and len(self._doc.Objects) == count)

    report["p240_refus_en_clair"] = (
        refused("sketch_start", {"face": curved})
        and refused("add_hole", {"diameter": 3, "face": curved,
                                 "points": [[10, 0, 10]]}))
    centre = faces[flat].CenterOfMass
    drilled = dispatch(self, "add_hole", {
        "diameter": 3, "face": flat, "points": [list(centre)]})
    report["p240_face_plane_acceptee"] = drilled.get("ok") is True


def p472_extrusion_depuis_un_sommet(self, mark, report, etat):
    mark("p472: extrusion qui part d'un sommet")
    do, edit, rank, row = _outils(self)

    def reach(name):
        box = self._doc.getObject(name).AddSubShape.BoundBox
        return round(box.ZMin, 6), round(box.ZMax, 6)

    def made(op, *shape, **params):
        sketch = _sketch(self, shape)
        answer = do(op, sketch=sketch, **params)
        if answer is not True:
            do("delete_feature", feature=sketch)
            return answer
        return self._thin_owner(self._require_body().Tip).Name

    # Un bloc 40×40×10 ; les esquisses restent sous lui.
    self.new_part("Départ d'un sommet")
    self.add_pad(10, sketch=_sketch(self, (0, 0, 40, 40)))
    block = self._require_body().Tip
    corner = [40, 40, 10]
    if not self.ping()["extrude_start"]:
        report["p472_refus_ancien_freecad"] = "26.3" in str(made(
            "add_pad", 5, 5, 10, 10, length=5, start="sommet",
            start_vertex=corner))
        return

    pad = made("add_pad", 5, 5, 10, 10, length=5, start="sommet",
               start_vertex=corner)
    state = row(pad)["extrude"]
    report["p472_part_du_sommet"] = (
        reach(pad) == (10, 15) and state["start"] == "sommet"
        and state["start_vertex"] == corner and state["start_face"] is None)
    tip = self.feature_drag_info(pad)["drag"]["point"]
    report["p472_fleche"] = _near(tip[2], 15)

    # Dans l'autre sens, des deux côtés, en plan milieu.
    ways = []
    for values, wanted in (
            ({"reversed": True}, (5, 10)),
            ({"reversed": False, "midplane": True}, (7.5, 12.5)),
            ({"midplane": False, "cond2": "borgne", "length2": 2}, (8, 15)),
            ({"cond2": None}, (10, 15))):
        ways.append(edit(pad, **values) is True and reach(pad) == wanted)
    report["p472_sens"] = all(ways)

    # Le bloc change de hauteur : elle suit son sommet.
    grown = edit(block.Name, length=16) is True and reach(pad) == (16, 21)
    back = edit(block.Name, length=10) is True and reach(pad) == (10, 15)
    report["p472_suit_la_piece"] = grown and back

    # Un autre sommet, une distance, l'esquisse, et retour.
    moved = edit(pad, start_vertex=[0, 0, 0]) is True and reach(pad) == (0, 5)
    away = (edit(pad, start="distance", start_offset=12) is True
            and reach(pad) == (12, 17))
    none = edit(pad, start="esquisse") is True and reach(pad) == (0, 5)
    lone = [o for o in self._thin_helpers(self._doc.getObject(pad))
            if getattr(o, "FreeSolidArrival", "")]
    again = (edit(pad, start="sommet", start_vertex=corner) is True
             and reach(pad) == (10, 15))
    report["p472_reedition"] = moved and away and none and not lone and again

    # Départ et arrivée à un sommet ; le long d'un axe ; un enlèvement ;
    # une paroi à extrémités fermées.
    both = made("add_pad", 20, 20, 25, 25, start="sommet",
                start_vertex=corner, cond="sommet", vertex=[10, 10, 15])
    report["p472_d_un_sommet_a_l_autre"] = (
        isinstance(both, str) and self._doc.getObject(both) is not None
        and reach(both) == (10, 15))
    along = made("add_pad", 30, 5, 35, 10, length=5, axis="Z",
                 start="sommet", start_vertex=corner)
    report["p472_le_long_d_un_axe"] = reach(along) == (10, 15)
    cut = made("add_pocket", 20, 5, 25, 10, length=4, start="sommet",
               start_vertex=corner, bodies=[])
    report["p472_enlevement"] = reach(cut) == (6, 10)
    box = made("add_pad", 5, 25, 15, 35, length=10, start="sommet",
               start_vertex=corner,
               thin={"thickness": 1, "reversed": True, "caps": 1})
    inside = self._require_body().Shape.isInside(
        self._app().Vector(10, 30, 15), 1e-6, True)
    report["p472_extremites_fermees"] = (
        isinstance(box, str) and not inside
        and self._require_body().Shape.isInside(
            self._app().Vector(10, 30, 10.5), 1e-6, True))

    # Refus ; annuler ; supprimées, elles emportent leur plan caché.
    before = len(self._doc.Objects)
    refused = (
        made("add_pad", 0, 0, 5, 5, length=5, start="sommet"),
        made("add_pad", 0, 0, 5, 5, length=5, start="sommet",
             start_vertex=corner, merge=False),
        made("add_pad", 0, 0, 5, 5, start="sommet", start_vertex=corner,
             cond="corps"))
    report["p472_refus"] = (
        "sommet de départ" in str(refused[0])
        and "nouveau corps" in str(refused[1])
        and "corps d'arrivée" in str(refused[2])
        and len(self._doc.Objects) == before)
    edit(cut, length=6)
    self.undo()
    report["p472_annuler"] = (reach(cut) == (6, 10)
                              and not self.rebuild_errors()["errors"])
    for name in (box, cut, along, both, pad):
        do("delete_feature", feature=name)
    report["p472_supprimees_sans_reste"] = (
        not [o.Name for o in self._doc.Objects
             if getattr(o, "FreeSolidArrival", "")]
        and _near(self._require_body().Shape.Volume, 16000))
