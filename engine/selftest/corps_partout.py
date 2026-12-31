"""Selftest : couper un corps par une face, répéter des corps par esquisse,
table, courbe et remplissage, enregistrer chaque corps dans son fichier."""

import math
import os
import tempfile

from engine.selftest.corps import _box, _near, _refused, _row


def _face(kernel, name, kind, test=lambda f: True):
    """Le numéro de la face ``kind`` (``Plane``, ``Cylinder``…) de ``name``."""
    shape = kernel._doc.getObject(name).Shape
    return next(i for i, f in enumerate(shape.Faces)
                if type(f.Surface).__name__ == kind and test(f))


def _round(kernel, x, y, radius, height, body=True):
    """Un cylindre, dans un nouveau corps ; ``(corps, extrusion)``."""
    if body:
        kernel.add_body()
    state = kernel.sketch_start(plane="XY")
    kernel.sketch_add_circle(state["sketch"], x, y, radius)
    kernel.sketch_finish(state["sketch"])
    kernel.add_pad(height, sketch=state["sketch"], merge=True, bodies=[])
    found = kernel._require_body()
    return found.Name, found.Tip.Name


def _volumes(kernel, names):
    return sorted(round(kernel._doc.getObject(n).Shape.Volume, 2)
                  for n in names)


def _born(kernel, host):
    return list(kernel._body_pattern_copies(
        kernel._doc.getObject(host)).values())


def _spots(kernel, host):
    """Le centre (X, Y) de chaque copie."""
    return sorted(tuple(round(c, 3) + 0.0
                        for c in b.Shape.CenterOfGravity)[:2]
                  for b in _born(kernel, host))


def _top(z):
    return lambda f: _near(f.CenterOfMass.z, z)


def p480_couper_par_une_face(self, mark, report, etat):
    mark("p480: couper un corps par une de ses faces, prolongée")
    self.new_part("Couper par une face")
    pad = _box(self, -30, -30, 60, 60, 10)
    source = self._require_body().Name
    state = self.sketch_start(plane="XY")
    self.sketch_add_circle(state["sketch"], 0, 0, 12)
    self.sketch_finish(state["sketch"])
    self.add_pad(30, sketch=state["sketch"])
    disc = math.pi * 144
    # Le dessus de la plaque sépare le moyeu.
    tree = self.add_split_bodies(
        [source], face=_face(self, source, "Plane", _top(10)))
    host = _row(tree, "split")["name"]
    names = [b["name"] for b in tree["bodies"]]
    flat = _volumes(self, names) == sorted(
        [36000.0, round(disc * 20, 2)])
    # La face suit la pièce.
    self.set_params(pad, {"length": 14})
    follows = _volumes(self, names) == sorted(
        [50400.0, round(disc * 16, 2)])
    report["p480_face_plane"] = flat and follows
    # Le cylindre du moyeu, prolongé, traverse la plaque.
    self.rank_view(host)
    round_face = _face(self, source, "Cylinder")
    self.rank_view_end()
    self.set_params(host, {"face": round_face})
    row = _row(self.get_tree(), "split")["op_state"]
    whole = _volumes(self, names)
    report["p480_face_cylindrique"] = (
        _near(whole[0], disc * 30, .02)
        and _near(whole[1], 50400 - disc * 14, .02)
        and row["face"] == round_face and row["face_body"] is None)
    # D'un autre corps, et une fonction glissée avant la coupe.
    self.delete_feature(host)
    other, last = _round(self, 30, 0, 5, 14)
    tree = self.add_split_bodies(
        [source], face=_face(self, other, "Cylinder"), face_body=other)
    host = _row(tree, "split")["name"]
    born = _born(self, host)[0].Name
    corner = _near(self._doc.getObject(born).Shape.Volume,
                   math.pi * 25 / 2 * 14, .01)
    held = _refused(lambda: self.delete_feature(other))
    self.set_active_body(other)
    self.set_tip(last)
    self.add_chamfer(1, edges=[next(
        i for i, e in enumerate(self._require_body().Shape.Edges)
        if type(e.Curve).__name__ == "Circle")])
    self.tip_to_end()
    kept = (_near(self._doc.getObject(born).Shape.Volume,
                  math.pi * 25 / 2 * 14, .01)
            and not self.rebuild_errors()["errors"])
    self.set_active_body(source)
    row = _row(self.get_tree(), "split")["op_state"]
    report["p480_face_d_un_autre_corps"] = (
        corner and held and kept and row["face_body"] == other)
    report["p480_refus"] = (
        _refused(lambda: self.add_split_bodies([other], face=0,
                                               face_body=other, plane="YZ"))
        and _refused(lambda: self.add_split_bodies([other], face=99))
        and _refused(lambda: self.add_split_bodies(
            [other], face=_face(self, other, "Plane", _top(14)),
            face_body=other)))


def p481_repeter_des_corps_table_esquisse(self, mark, report, etat):
    mark("p481: répéter des corps par une table, par une esquisse")
    self.new_part("Corps par table")
    pad = _box(self, 0, 0, 10, 10, 5)
    source = self._require_body().Name
    self.set_body_color(source, "#884400")
    rows = [[20, 0, 0], [0, 30, 0], [40, 0, 5]]
    shown = self.preview("add_repeat_bodies", {
        "by": "table", "bodies": [source], "offsets": rows, "skip": [2]})
    tree = self.add_repeat_bodies("table", [source], offsets=rows, skip=[2])
    host = _row(tree, "repeat")["name"]
    placed = (_spots(self, host) == [(25.0, 5.0), (45.0, 5.0)]
              and len(shown["occurrences"]) == 3
              and {b["color"] for b in tree["bodies"]} == {"#884400"})
    # Une copie garde ce qu'elle porte quand la table change.
    copy = _born(self, host)[0]
    self.set_active_body(copy.Name)
    self.add_chamfer(1, edges=[0])
    self.set_params(host, {"offsets": rows + [[60, 0, 0]], "skip": []})
    self.set_params(pad, {"length": 8})
    grown = (len(_born(self, host)) == 4
             and _near(max(b.Shape.BoundBox.ZMax
                           for b in _born(self, host)), 13)
             and _near(copy.Shape.Volume, 800, 10)
             and copy.Shape.Volume < 799)
    report["p481_table"] = placed and grown
    # Des équations.
    self.set_variable("L", 25)
    self.set_params(host, {"offsets.0.0": "Variables.L"})
    first = (30.0, 5.0) in _spots(self, host) or any(
        _near(b.Shape.BoundBox.XMin, 25) for b in _born(self, host))
    self.set_variable("L", 26)
    report["p481_equation"] = first and any(
        _near(b.Shape.BoundBox.XMin, 26) for b in _born(self, host))

    self.new_part("Corps par esquisse")
    _box(self, -5, -5, 10, 10, 5)
    source = self._require_body().Name
    state = self.sketch_start(plane="XY")
    sketch = state["sketch"]
    for x, y in ((20, 0), (20, 20), (0, 0)):
        self.sketch_add_point(sketch, x, y)
    self.sketch_finish(sketch)
    tree = self.add_repeat_bodies("sketch", [source])
    host = _row(tree, "repeat")["name"]
    # Un point sur l'original ne fait pas de copie.
    there = _spots(self, host) == [(20.0, 0.0), (20.0, 20.0)]
    held = _refused(lambda: self.delete_feature(sketch))
    taken = _refused(self._latest_sketch)
    state = self.sketch_edit(sketch)
    self.sketch_add_point(sketch, -30, 0)
    self.sketch_finish(sketch)
    self.rebuild()
    report["p481_esquisse"] = (
        there and held and taken
        and (-30.0, 0.0) in _spots(self, host)
        and len(_born(self, host)) == 3)
    report["p481_refus"] = (
        _refused(lambda: self.add_repeat_bodies("table", offsets=[]))
        and _refused(lambda: self.add_repeat_bodies(
            "table", offsets=[[0, 0, 0]]))
        and _refused(lambda: self.add_repeat_bodies("spirale"))
        and _refused(lambda: self.add_repeat_bodies(
            "table", offsets=[[9, 0, 0]], count=3))
        and _refused(lambda: self.set_params(
            _row(self.get_tree(), "repeat")["name"], {"offsets": [[1]]})))


def p482_repeter_des_corps_courbe(self, mark, report, etat):
    mark("p482: répéter des corps le long d'une courbe")
    self.new_part("Corps sur courbe")
    pad = _box(self, 0, 0, 100, 50, 10)
    plate = self._require_body().Name
    pin, _ = _round(self, 0, 0, 3, 20)
    shape = self._doc.getObject(plate).Shape
    edge = next(i for i, e in enumerate(shape.Edges)
                if _near(e.Length, 100) and _near(e.CenterOfMass.y, 0)
                and _near(e.CenterOfMass.z, 10))
    # Le pion reste actif : l'arête se dit avec le corps de la plaque.
    tree = self.add_repeat_bodies("curve", [pin], edges=[edge],
                                  edge_body=plate, count=5)
    host = _row(tree, "repeat")["name"]
    even = _spots(self, host) == [(25.0, 0.0), (50.0, 0.0), (75.0, 0.0),
                                  (100.0, 0.0)]
    owned = _row(tree, "repeat")["op_state"]["edge_body"] == plate
    # L'arête suit la plaque.
    self.set_params(pad, {"length": 15})
    self.set_params(host, {"count": 3})
    fewer = _spots(self, host) == [(50.0, 0.0), (100.0, 0.0)]
    self.set_variable("Nb", 6)
    self.set_params(host, {"count": "Variables.Nb", "spacing": 10})
    six = _spots(self, host) == [(10.0 * i, 0.0) for i in range(1, 6)]
    self.set_variable("Nb", 4)
    report["p482_arete"] = (
        even and owned and fewer and six
        and _spots(self, host) == [(10.0 * i, 0.0) for i in range(1, 4)]
        and not self.rebuild_errors()["errors"])
    # Une courbe : les copies tournent avec elle.
    self.new_part("Corps sur un cercle")
    _box(self, 18, -1, 4, 2, 5)
    source = self._require_body().Name
    state = self.sketch_start(plane="XY")
    self.sketch_add_circle(state["sketch"], 0, 0, 20)
    self.sketch_finish(state["sketch"])
    tree = self.add_repeat_bodies("curve", [source], curve=state["sketch"],
                                  count=4)
    host = _row(tree, "repeat")["name"]
    around = _spots(self, host) == [(-20.0, 0.0), (0.0, -20.0), (0.0, 20.0)]
    turned = sorted(round(b.Shape.BoundBox.XLength, 3)
                    for b in _born(self, host)) == [2.0, 2.0, 4.0]
    self.set_params(host, {"align": "keep"})
    kept = all(_near(b.Shape.BoundBox.XLength, 4)
               for b in _born(self, host))
    report["p482_courbe"] = around and turned and kept


def p483_remplir_de_corps(self, mark, report, etat):
    mark("p483: remplir une face de corps")
    self.new_part("Remplissage de corps")
    pad = _box(self, -50, -30, 100, 60, 10)
    plate = self._require_body().Name
    pin, pin_pad = _round(self, 0, 0, 2, 25)
    top = _face(self, plate, "Plane", _top(10))
    # Les pions traversent la plaque ; la face est celle d'un autre corps.
    params = {"by": "fill", "bodies": [pin], "face": top,
              "face_body": plate, "spacing": 20, "margin": 5,
              "layout": "square"}
    shown = self.preview("add_repeat_bodies", dict(params))
    tree = self.add_repeat_bodies(**params)
    host = _row(tree, "repeat")["name"]
    square = sorted((20.0 * i, 20.0 * j) for i in range(-2, 3)
                    for j in range(-1, 2) if (i, j) != (0, 0))
    state = _row(self.get_tree(), "repeat")["op_state"]
    report["p483_remplir"] = (
        _spots(self, host) == square and len(shown["occurrences"]) == 14
        and state["face"] == top and state["face_body"] == plate
        and state["spacing"] == 20)
    self.set_params(host, {"skip": [[1, 0], [-1, -1]]})
    fewer = [s for s in square if s not in ((20.0, 0.0), (-20.0, -20.0))]
    jumped = _spots(self, host) == fewer
    self.set_params(pad, {"length": 12})
    self.set_params(pin_pad, {"length": 30})
    path = os.path.join(tempfile.mkdtemp(prefix="freesolid-selftest-"),
                        "pions.FCStd")
    self.save_part(path)
    self.open_part(path)
    self.set_params(host, {"spacing": 25, "skip": []})
    again = _spots(self, host) == [(25.0 * i, 0.0) for i in (-1, 1)] \
        and _near(_born(self, host)[0].Shape.BoundBox.ZMax, 30)
    report["p483_sauts_et_rouvrir"] = jumped and again
    self.set_suppressed([host])
    off = len(self.get_tree()["bodies"]) == 2
    self.set_suppressed([host], False)
    back = len(self.get_tree()["bodies"]) == 4
    self.delete_feature(host)
    report["p483_desactiver_supprimer"] = (
        off and back and len(self.get_tree()["bodies"]) == 2)
    # Un corps posé ailleurs ne remplit pas la face.
    self.set_active_body(pin)
    self.add_move_bodies([pin], dz=100)
    report["p483_refus"] = _refused(
        lambda: self.add_repeat_bodies(**params))


def p484_enregistrer_les_corps(self, mark, report, etat):
    mark("p484: enregistrer chaque corps dans son fichier, avec "
         "l'assemblage")
    from engine.kernel import dispatch
    App = self._app()
    folder = tempfile.mkdtemp(prefix="freesolid-selftest-")
    path = os.path.join(folder, "Boîte.FCStd")
    self.new_part("Boîte")
    pad = _box(self, 0, 0, 60, 40, 20)
    source = self._require_body().Name
    self.set_body_color(source, "#884400")
    early = _refused(self.save_bodies)
    tree = self.add_move_bodies([source], dx=100, copies=1)
    other = next(b["name"] for b in tree["bodies"] if b["name"] != source)
    self.save_part(path)
    self._modified = False
    before = sorted(App.listDocuments())
    objects = len(self._doc.Objects)
    out = self.save_bodies()
    files = [os.path.basename(p) for p in out["files"]]
    report["p484_fichiers"] = (
        early and len(files) == 2
        and all(os.path.exists(p) for p in out["files"])
        and os.path.basename(out["assembly"]) == "Boîte - Assemblage.FCStd"
        and sorted(App.listDocuments()) == before
        and len(self._doc.Objects) == objects
        and self._doc.getObject(other) is not None
        # Une première écriture ne laisse pas de sauvegarde.
        and not any("Assemblage" in name and name.endswith("FCBak")
                    for name in os.listdir(folder)))
    reply = dispatch(self, "save_bodies", {})
    asked = not reply.get("ok") and "Remplacer" in reply.get("confirm", "")
    reply = dispatch(self, "save_bodies", {"bodies": [other],
                                           "assembly": False}, True)
    report["p484_remplacer"] = (
        asked and reply.get("ok") is True
        and reply["result"]["assembly"] is None
        and len(reply["result"]["files"]) == 1)
    # L'assemblage remet chaque corps à sa place, tous fixés.
    tree = self.open_part(out["assembly"])
    import Part
    boxes = sorted(round(Part.getShape(o).BoundBox.XMin, 3) + 0.0
                   for o in self._components(self._doc))
    report["p484_assemblage"] = (
        boxes == [0.0, 100.0] and not tree["missing"]
        and [c["grounded"] for c in tree["components"]] == [True, True])
    # Un fichier de corps suit la pièce, et garde ce qu'on y ajoute.
    self.open_part(out["files"][0])
    tree = self.get_tree()
    alone = len(tree["bodies"]) == 1 and tree["bodies"][0][
        "color"] == "#884400"
    self.add_chamfer(1, edges=[0])
    self.save_part(out["files"][0])
    self.open_part(path)
    self.set_params(pad, {"length": 30})
    self.save_part(path)
    self.open_part(out["files"][0])
    part = _row(self.get_tree(), "insert")
    state = part["op_state"]["file_state"]
    self.update_inserted_part(part["name"])
    volume = self._require_body().Shape.Volume
    report["p484_suit_la_piece"] = (
        alone and state == "changed"
        and 72000 - 100 < volume < 72000 - 1
        and len(self.get_tree()["bodies"]) == 1)
