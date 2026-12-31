"""Étapes du selftest : travail sur les corps entiers — déplacer, tourner,
copier, mettre à l'échelle, fractionner, insérer une pièce."""

import math
import os
import tempfile


def _box(kernel, x, y, dx, dy, height):
    """Un pavé dans le corps actif ; le nom de sa fonction."""
    state = kernel.sketch_start(plane="XY")
    kernel.sketch_add_rectangle(state["sketch"], x, y, x + dx, y + dy)
    kernel.sketch_finish(state["sketch"])
    kernel.add_pad(height, sketch=state["sketch"])
    return kernel._require_body().Tip.Name


def _near(value, wanted, tolerance=1e-4):
    return abs(value - wanted) < tolerance


def _center(kernel, name):
    return tuple(round(c, 4) for c in
                 kernel._doc.getObject(name).Shape.CenterOfGravity)


def _row(tree, kind):
    """La dernière ligne de l'arbre du genre ``kind`` (``body_op``)."""
    return [f for f in tree["features"] if f.get("body_op") == kind][-1]


def _refused(call):
    from engine.kernel import KernelError
    try:
        call()
    except KernelError:
        return True
    return False


def p196_deplacer_un_corps(self, mark, report, etat):
    mark("p196: déplacer, tourner un corps — la suite et l'amont suivent")
    from engine.kernel import dispatch
    self.new_part("Déplacer un corps")
    pad = _box(self, 0, 0, 20, 10, 5)
    body = self._require_body()
    name = body.Name
    tree = self.add_move_bodies(dx=30)
    host = _row(tree, "move")
    moved = _center(self, name) == (40, 5, 2.5)
    # Une fonction d'après part du corps déplacé ; une cote d'avant change,
    # tout suit.
    self.add_fillet(1, edges=[0])
    fillet = body.Tip.Name
    self.set_params(pad, {"length": 8})
    box = body.Shape.BoundBox
    follows = (_near(box.ZLength, 8) and _near(box.XMin, 30)
               and 1500 < body.Shape.Volume < 1600)
    # Une face garde la fonction qui l'a créée.
    feature = {g.get("feature") for g in self.tessellate()["groups"]}
    # En 1.x les noms de faces ne passent pas le déplacement : elle le désigne.
    named = feature in ({pad, fillet}, {host["name"], fillet})
    report["p196_deplacer"] = (moved and follows and named
                               and host["op_state"]["dx"] == 30)
    # Rééditer : tourner de 90° autour du centre, à son rang.
    ghost = self.preview("set_params", {
        "feature": host["name"], "values": {"mode": "rotate", "angle": 90}})
    self.set_params(host["name"], {"mode": "rotate", "angle": 90,
                                   "axis": "Z"})
    box = body.Shape.BoundBox
    turned = (_near(box.XMin, 5) and _near(box.XMax, 15)
              and _near(box.YMin, -5) and _near(box.YMax, 15))
    # Et autour d'une arête verticale de la pièce à son rang.
    edges = self._doc.getObject(pad).Shape.Edges
    edge = next(i for i, e in enumerate(edges) if all(
        abs(v.X) < 1e-6 and abs(v.Y) < 1e-6 for v in e.Vertexes))
    self.set_params(host["name"], {"edge": edge, "angle": 180})
    box = body.Shape.BoundBox
    report["p196_tourner"] = (
        turned and len(ghost["positions"]) > 0
        and _near(box.XMin, -20) and _near(box.XMax, 0)
        and _near(box.YMin, -10) and _near(box.YMax, 0))
    # Barre, désactiver, supprimer, annuler.
    self.set_tip(pad)
    above = _near(body.Shape.BoundBox.XMin, 0)
    self.tip_to_end()
    below = _near(body.Shape.BoundBox.XMin, -20)
    self.set_suppressed([host["name"]])
    off = _near(body.Shape.BoundBox.XMin, 0)
    self.set_suppressed([host["name"]], False)
    on = _near(body.Shape.BoundBox.XMin, -20)
    dispatch(self, "delete_feature", {"feature": host["name"]})
    gone = (_near(body.Shape.BoundBox.XMin, 0)
            and not self._body_op_hosts()
            and self._doc.getObject(fillet) is not None)
    self.undo()
    back = _near(self._doc.getObject(name).Shape.BoundBox.XMin, -20)
    self.rebuild()
    rebuilt = _near(self._doc.getObject(name).Shape.BoundBox.XMin, -20)
    report["p196_barre_desactiver_supprimer"] = (
        above and below and off and on and gone and back and rebuilt)
    report["p196_refus"] = (
        _refused(lambda: self.add_move_bodies(dx=0))
        and _refused(lambda: self.add_move_bodies(mode="rotate", angle=0))
        and _refused(lambda: self.add_move_bodies(["Absent"], dx=1))
        and len(self._body_op_hosts()) == 1)


def p241_tourner_autour_d_un_autre_corps(self, mark, report, etat):
    mark("p241: tourner un corps autour de l'arête d'un autre")
    from engine.kernel import dispatch
    self.new_part("Charnière")
    _box(self, 0, 0, 20, 10, 5)
    leaf = self._require_body()
    dispatch(self, "add_body", {})
    _box(self, 40, 0, 20, 10, 5)
    frame = self._require_body()

    def upright(body, x, y):
        return next(i for i, e in enumerate(body.Tip.Shape.Edges) if all(
            abs(v.X - x) < 1e-6 and abs(v.Y - y) < 1e-6
            for v in e.Vertexes))

    def spans(body, x0, x1, y0, y1):
        box = body.Shape.BoundBox
        return (_near(box.XMin, x0) and _near(box.XMax, x1)
                and _near(box.YMin, y0) and _near(box.YMax, y1))

    self.set_active_body(leaf.Name)
    corner, other = upright(frame, 40, 0), upright(frame, 60, 10)
    ask = {"bodies": [leaf.Name], "mode": "rotate", "angle": 180,
           "edge": corner, "edge_body": frame.Name}
    ghost = self.preview("add_move_bodies", ask)
    tree = self.add_move_bodies(**ask)
    host = _row(tree, "move")
    state = host["op_state"]
    report["p241_creer"] = (
        len(ghost["positions"]) > 0 and spans(leaf, 60, 80, -10, 0)
        and spans(frame, 40, 60, 0, 10)
        and state["edge_body"] == frame.Name and bool(state["edge_label"]))
    # Rééditer : l'angle seul, une autre arête du même corps, puis le même
    # numéro sur le corps actif.
    self.set_params(host["name"], {"angle": 90})
    kept = spans(leaf, 30, 40, -40, -20)
    self.set_params(host["name"], {"angle": 180, "edge": other,
                                   "edge_body": frame.Name})
    moved = spans(leaf, 100, 120, 10, 20)
    self.set_params(host["name"], {"edge": other})
    own = (not spans(leaf, 100, 120, 10, 20)
           and _row(self.get_tree(), "move")["op_state"]["edge_body"] is None)
    # Vu depuis l'autre corps, l'arête reste celle du premier.
    self.set_active_body(frame.Name)
    named = (_row(self.get_tree(), "move")["op_state"]["edge_body"]
             == leaf.Name)
    report["p241_reediter"] = kept and moved and own and named
    report["p241_refus"] = (
        _refused(lambda: self.add_move_bodies(
            [leaf.Name], mode="rotate", edge=0, edge_body="Absent"))
        and _refused(lambda: self.add_move_bodies(
            [leaf.Name], mode="rotate", edge=999, edge_body=frame.Name))
        and len(self._body_op_hosts()) == 1)


def p246_exporter_tous_les_corps(self, mark, report, etat):
    mark("p246: l'export emporte tous les corps visibles")
    import os
    import tempfile
    import Mesh
    import Part
    from engine.kernel import dispatch
    self.new_part("Export")
    _box(self, 0, 0, 10, 10, 5)
    first = self._require_body().Name
    dispatch(self, "add_body", {})
    _box(self, 40, 0, 10, 10, 10)
    second = self._require_body().Name
    folder = tempfile.mkdtemp(prefix="freesolid-selftest-")

    def volume(ext):
        """Volume du fichier relu, avec ce que l'export en dit."""
        path = os.path.join(folder, "piece" + ext)
        out = self.export_part(path)
        if ext == ".step":
            total = sum(s.Volume for s in Part.read(path).Solids)
        else:
            total = Mesh.Mesh(path).Volume
        return round(total, 3), out["bodies"], out["hidden"]

    formats = (".step", ".stl", ".3mf")
    report["p246_tous"] = [volume(e) for e in formats] == [
        (1500, 2, 0)] * 3 or [volume(e) for e in formats]
    # Masqué : il reste de côté, compté ; le corps actif comme un autre.
    self.set_hidden([second])
    hidden = [volume(e) for e in formats]
    self.set_hidden([first])
    nothing = _refused(lambda: volume(".step"))
    self.set_hidden([first, second], hidden=False)
    # Un solide masqué d'un corps qui en a deux, puis un corps fondu.
    _box(self, 80, 0, 10, 10, 10)
    self.set_hidden([second], solid=1)
    partial = [volume(e) for e in formats]
    report["p246_masques"] = (
        hidden == [(500, 1, 1)] * 3 and nothing
        and partial == [(1500, 2, 1)] * 3) or [hidden, nothing, partial]
    self.set_hidden([second], hidden=False, solid=1)
    self.add_boolean(first, type="fuse")
    report["p246_fondu"] = volume(".step") == (2500, 3, 0) or volume(".step")


def p247_repeter_selon_un_autre_corps(self, mark, report, etat):
    mark("p247: répéter un corps selon l'arête d'un autre")
    from engine.kernel import dispatch
    self.new_part("Direction d'un autre corps")
    _box(self, 0, 0, 10, 4, 5)
    source = self._require_body()
    dispatch(self, "add_body", {})
    _box(self, 40, 0, 10, 4, 5)
    other = self._require_body()
    dispatch(self, "add_body", {})
    sketch = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_circle(sketch, 0, 50, 3)
    self.sketch_finish(sketch)
    self.add_pad(5)
    post = self._require_body()

    def upright(body):
        return next(i for i, e in enumerate(body.Tip.Shape.Edges)
                    if abs(e.BoundBox.ZLength - 5) < 1e-4)

    def spots(host):
        return sorted(tuple(round(c, 3) for c in b.Shape.BoundBox.Center)
                      for b in self._body_pattern_copies(
                          self._doc.getObject(host)).values())

    self.set_active_body(source.Name)
    ask = {"kind": "linear", "bodies": [source.Name], "length": 20,
           "count": 2, "spacing": True, "edge": upright(other),
           "edge_body": other.Name}
    ghost = self.preview("add_body_pattern", ask)
    frame = self.pattern_frame(edge=ask["edge"], edge_body=other.Name)
    self.add_body_pattern(**ask)
    host = self._body_pattern_hosts()[-1].Name

    def state():
        return self._body_pattern_state(self._doc.getObject(host))

    seen = state()
    # Vu depuis l'autre corps, l'arête est la sienne : plus de nom.
    self.set_active_body(other.Name)
    own = state()
    # Depuis un troisième corps, celle du premier garde le sien.
    self.set_active_body(post.Name)
    third = state()
    self.set_active_body(source.Name)
    sign = 1 if frame["dir"][2] > 0 else -1
    report["p247_lineaire"] = (
        len(ghost["positions"]) > 0
        and spots(host) == [(5, 2, 2.5 + 20 * sign)]
        and abs(frame["origin"][0]) >= 40
        and seen["edge_body"] == other.Name and bool(seen["edge_label"])
        and own["edge_body"] is None and own["edge"] == ask["edge"]
        and third["edge_body"] == other.Name) or [
            spots(host), frame, seen, own, third]

    # Re-choisie : un axe, puis l'arête de l'autre corps, puis le même
    # numéro sur le corps actif ; un corps inconnu est refusé.
    self.set_params(host, {"axis": "X"})
    axis = spots(host) == [(25, 2, 2.5)] and state()["edge"] is None
    self.set_params(host, {"edge": ask["edge"], "edge_body": other.Name})
    back = (spots(host) == [(5, 2, 2.5 + 20 * sign)]
            and state()["edge_body"] == other.Name)
    self.set_params(host, {"edge": upright(source)})
    mine = state()["edge_body"] is None and state()["edge"] is not None
    refused = (_refused(lambda: self.set_params(
        host, {"edge": 0, "edge_body": "Absent"}))
        and _refused(lambda: self.add_body_pattern(
            **{**ask, "edge": 999})))
    report["p247_reediter"] = (axis and back and mine and refused) or [
        axis, back, mine, refused, spots(host)]

    # Réseau circulaire : l'axe d'une arête ronde, celle d'un autre corps.
    ring = next(i for i, e in enumerate(post.Tip.Shape.Edges)
                if type(e.Curve).__name__ == "Circle")
    self.add_body_pattern("polar", [other.Name], count=2, angle=180,
                          edge=ring, edge_body=post.Name)
    polar = self._body_pattern_hosts()[-1].Name
    round_ok = spots(polar) == [(-45, 98, 2.5)]
    self.set_params(polar, {"axis": "Z"})
    by_axis = spots(polar) == [(-45, -2, 2.5)]
    self.set_params(polar, {"edge": ring, "edge_body": post.Name})
    report["p247_circulaire"] = (
        round_ok and by_axis and spots(polar) == [(-45, 98, 2.5)]) or [
            round_ok, by_axis, spots(polar)]


def p252_repeter_des_fonctions_selon_un_autre_corps(self, mark, report, etat):
    mark("p252: répéter une fonction selon l'arête d'un autre corps")
    import os
    import tempfile
    from engine.kernel import dispatch

    def call(op, **params):
        return dispatch(self, op, params)

    def edge_of(body, test):
        return next(i for i, e in enumerate(
            self._doc.getObject(body).Tip.Shape.Edges) if test(e))

    def along(e):
        return e.BoundBox.YLength > 1 and e.BoundBox.XLength < 1e-4

    def ring(e):
        return type(e.Curve).__name__ == "Circle"

    def holes(body):
        return sorted({(round(f.Surface.Center.x, 2),
                        round(f.Surface.Center.y, 2))
                       for f in self._doc.getObject(body).Shape.Faces
                       if type(f.Surface).__name__ == "Cylinder"})

    def drill(x, y):
        sketch = self.sketch_start(plane="XY")["sketch"]
        self.sketch_add_circle(sketch, x, y, 2)
        self.sketch_finish(sketch)
        self.add_pocket(5, sketch=sketch, reversed=True)
        return self._require_body().Tip.Name

    def state(name):
        return self._pattern_state(self._doc.getObject(name))

    # Une plaque percée, une règle et un poteau rond à côté.
    self.new_part("Direction d'un autre corps")
    _box(self, 0, 0, 100, 100, 5)
    plate = self._require_body().Name
    hole = drill(20, 50)
    dispatch(self, "add_body", {})
    _box(self, 200, 0, 10, 40, 5)
    ruler = self._require_body().Name
    dispatch(self, "add_body", {})
    circle = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_circle(circle, 150, 50, 10)
    self.sketch_finish(circle)
    self.add_pad(5)
    post = self._require_body().Name
    self.set_active_body(plate)
    side = edge_of(ruler, along)
    sign = 1 if self.pattern_frame(edge=side, edge_body=ruler)["dir"][1] > 0 \
        else -1
    ask = {"length": 20, "count": 2, "spacing": True, "edge": side,
           "edge_body": ruler, "features": [hole]}
    ghost = dispatch(self, "preview", {"op": "add_linear_pattern",
                                       "params": ask})
    made = call("add_linear_pattern", **ask)
    line = self._require_body().Tip.Name
    seen = state(line)
    report["p252_lineaire"] = bool(
        ghost.get("ok") and made.get("ok")
        and holes(plate) == sorted([(20, 50), (20, 50 + 20 * sign)])
        and seen["edge"] == side and seen["edge_body"] == ruler
        and seen["edge_label"]) or [ghost.get("error"), made.get("error"),
                                    holes(plate), seen]

    # Un axe, l'arête de la pièce, puis de nouveau celle de l'autre corps ;
    # la ligne cachée ne reste pas quand elle ne sert plus.
    def tools():
        return [o for o in self._doc.Objects
                if getattr(o, "AxisOtherEdge", None)]
    call("set_params", feature=line, values={"axis": "X"})
    axis = holes(plate) == [(20, 50), (40, 50)] and not tools()
    own = edge_of(plate, along)
    call("set_params", feature=line, values={"edge": own})
    mine = "edge_body" not in state(line) and state(line)["edge"] is not None
    call("set_params", feature=line, values={"edge": side,
                                             "edge_body": ruler,
                                             "reversed": True})
    back = holes(plate) == sorted([(20, 50), (20, 50 - 20 * sign)])
    bad = [call("set_params", feature=line,
                values={"edge": n, "edge_body": b}).get("ok")
           for n, b in ((999, ruler), (0, "Absent"),
                        (edge_of(post, ring), post))]
    report["p252_reediter"] = (
        axis and mine and back and bad == [False] * 3 and len(tools()) == 1
        and state(line)["edge_body"] == ruler) or [
            axis, mine, back, bad, holes(plate), state(line)]
    call("delete_feature", feature=line)

    # L'axe d'une arête ronde ; déplacée, les copies la suivent.
    self.set_active_body(plate)
    round_edge = edge_of(post, ring)
    call("add_polar_pattern", count=2, angle=60, edge=round_edge,
         edge_body=post, features=[hole])
    polar = self._require_body().Tip

    def expected(x):
        turn = 1 if self._ranked_occurrences(polar)[1][1][1].Rotation.Axis.z \
            > 0 else -1
        a = math.radians(180 + 60 * turn)
        r = x - 20
        return sorted([(20, 50), (round(x + r * math.cos(a), 2),
                                  round(50 + r * math.sin(a), 2))])
    # Un rayon de 130 mm sort de la plaque : on regarde l'occurrence.

    def second():
        place = self._ranked_occurrences(polar)[1][1][1]
        p = place.multVec(self._app().Vector(20, 50, 0))
        return round(p.x, 2), round(p.y, 2)
    first = second() in expected(150)
    self._doc.getObject(circle).moveGeometry(
        0, 3, self._app().Vector(60, 50, 0), 0)
    self._recompute()
    moved = second() in expected(60) and len(holes(plate)) == 2
    path = os.path.join(tempfile.mkdtemp(), "autre-corps.FCStd")
    polar_name = polar.Name
    self.save_part(path)
    self.open_part(path)
    polar = self._doc.getObject(polar_name)
    kept = (state(polar_name).get("edge_body") == post
            and second() in expected(60))
    report["p252_axe_suivi"] = (first and moved and kept) or [
        first, moved, kept, second(), holes(plate), state(polar_name)]

    # Dans l'autre sens, le poteau dépendrait de la plaque qui dépend de
    # lui : refusé. Le poteau parti, la répétition reste en place.
    self.set_active_body(post)
    notch = drill(60, 50)
    loop = call("add_linear_pattern", length=5, count=2,
                edge=edge_of(plate, along), edge_body=plate,
                features=[notch])
    self.set_active_body(plate)
    # Son encoche creusait aussi la plaque : elle part avec lui.
    before = [at for at in holes(plate) if at != (60, 50)]
    gone = call("delete_feature", feature=post)
    report["p252_boucle_et_perte"] = bool(
        loop.get("ok") is False and "dépend" in loop["error"]
        and gone.get("ok") and holes(plate) == before
        and state(polar_name)["edge"] is None) or [
            loop, gone.get("error"), holes(plate), before,
            state(polar_name)]


def p197_copier_des_corps(self, mark, report, etat):
    mark("p197: copier un corps — les copies suivent, se modifient, partent")
    from engine.kernel import dispatch
    self.new_part("Copier un corps")
    pad = _box(self, 0, 0, 10, 10, 5)
    source = self._require_body().Name
    self.set_body_color(source, "#336699")
    tree = self.add_move_bodies([source], dx=20, copies=2)
    host = _row(tree, "move")
    copies = [b["name"] for b in tree["bodies"] if b["name"] != source]
    report["p197_copies"] = (
        [_center(self, n) for n in [source] + copies]
        == [(5, 5, 2.5), (25, 5, 2.5), (45, 5, 2.5)]
        and tree["tip"] == pad
        and all(b["color"] == "#336699" for b in tree["bodies"])
        and [b["label"] for b in tree["bodies"][1:]]
        == [host["label"] + "[1]", host["label"] + "[2]"])
    # La source change : les copies aussi. Une copie se modifie seule.
    self.set_params(pad, {"length": 8})
    follow = all(_near(self._doc.getObject(n).Shape.Volume, 800)
                 for n in copies)
    self.set_active_body(copies[1])
    self.add_chamfer(1, edges=[0])
    alone = (self._doc.getObject(copies[1]).Shape.Volume < 799
             and _near(self._doc.getObject(copies[0]).Shape.Volume, 800))
    self.set_params(pad, {"length": 9})
    alone = (alone and 850 < self._doc.getObject(copies[1]).Shape.Volume < 899
             and _near(self._doc.getObject(copies[0]).Shape.Volume, 900))
    # Réduire touche le chanfrein : une question d'abord.
    reply = dispatch(self, "set_params", {"feature": host["name"],
                                          "values": {"copies": 1}})
    asked = not reply["ok"] and len(self._body_pattern_copies(
        self._doc.getObject(host["name"]))) == 2
    self.set_active_body(source)
    self.set_tip(pad)
    hidden = [b["name"] for b in self.get_tree()["bodies"]
              if b["has_solid"]] == [source]
    self.tip_to_end()
    self.set_suppressed([host["name"]])
    off = [b["name"] for b in self.get_tree()["bodies"]] == [source]
    self.set_suppressed([host["name"]], False)
    on = len(self.get_tree()["bodies"]) == 3
    report["p197_suivre_et_barre"] = (follow and alone and asked and hidden
                                      and off and on)
    # Ne plus copier : le corps se déplace lui-même.
    self._confirmed = True
    try:
        tree = self.set_params(host["name"], {"copies": 0})
    finally:
        self._confirmed = False
    report["p197_copier_devient_deplacer"] = (
        [b["name"] for b in tree["bodies"]] == [source]
        and _center(self, source) == (25, 5, 4.5))


def p192_echelle(self, mark, report, etat):
    mark("p192: mettre à l'échelle, d'un facteur ou par axe")
    self.new_part("Échelle")
    pad = _box(self, 0, 0, 20, 10, 5)
    body = self._require_body()
    tree = self.add_scale_bodies(factor=2)
    host = _row(tree, "scale")["name"]
    center = _center(self, body.Name)
    twice = _near(body.Shape.Volume, 8000) and center == (10, 5, 2.5)
    # Désactivée, elle ne donne plus son nom au corps.
    self.set_suppressed([host])
    named = (self.get_tree()["bodies"][0]["label"]
             == self._doc.getObject(pad).Label)
    self.set_suppressed([host], False)
    self.set_params(host, {"about": "origin"})
    origin = _center(self, body.Name) == (20, 10, 5)
    self.set_params(pad, {"length": 10})
    report["p192_facteur"] = (twice and named and origin
                              and _near(body.Shape.Volume, 16000))
    self.set_params(host, {"fx": 1, "fy": 1, "fz": 3})
    box = body.Shape.BoundBox
    per_axis = (_near(body.Shape.Volume, 6000, 1e-2)
                and _near(box.XMax, 20) and _near(box.ZMax, 30))
    # Une fonction s'appuie encore sur une face étirée.
    top = max(range(len(body.Shape.Faces)),
              key=lambda i: body.Shape.Faces[i].CenterOfMass.z)
    state = self.sketch_start(face=top)
    self.sketch_add_circle(state["sketch"], 0, 0, 2)
    self.sketch_finish(state["sketch"])
    self.add_pad(5, sketch=state["sketch"])
    report["p192_par_axe"] = (per_axis
                              and _near(body.Shape.BoundBox.ZMax, 35))
    report["p192_refus"] = (
        _refused(lambda: self.add_scale_bodies(factor=0))
        and _refused(lambda: self.add_scale_bodies(factor=1))
        and _refused(lambda: self.add_scale_bodies(factor=-2)))


def p193_fractionner(self, mark, report, etat):
    mark("p193: fractionner un corps par un plan, puis par une surface")
    self.new_part("Fractionner")
    pad = _box(self, -10, -20, 30, 10, 5)
    source = self._require_body().Name
    self.set_body_color(source, "#884400")
    tree = self.add_split_bodies(plane="YZ")
    host = _row(tree, "split")
    other = next(b["name"] for b in tree["bodies"] if b["name"] != source)

    def volumes():
        return sorted(round(self._doc.getObject(n).Shape.Volume, 3)
                      for n in (source, other))

    halves = (volumes() == [500, 1000]
              and [b["label"] for b in tree["bodies"]]
              == [host["label"] + "[1]", host["label"] + "[2]"]
              and {b["color"] for b in tree["bodies"]} == {"#884400"})
    # Chaque moitié est un corps : l'une bouge seule, l'autre reste.
    before = _center(self, source)
    tree = self.add_move_bodies([other], dz=20)
    move = _row(tree, "move")["name"]
    apart = (_center(self, source) == before
             and _near(self._doc.getObject(other).Shape.BoundBox.ZMin, 20))
    self.set_params(pad, {"length": 10})
    report["p193_plan"] = halves and apart and volumes() == [1000, 2000]
    # La fonction d'un corps qu'une autre déplace ne part pas sous elle.
    held = _refused(lambda: self.delete_feature(host["name"]))
    self.delete_feature(move)
    tree = self.delete_feature(host["name"])
    whole = ([b["name"] for b in tree["bodies"]] == [source]
             and _near(self._doc.getObject(source).Shape.Volume, 3000))
    # Un plan de référence, puis une surface.
    self.add_datum_plane("YZ", offset=5)
    datum = next(o.Name for o in self._doc.Objects
                 if o.TypeId == "PartDesign::Plane")
    tree = self.add_split_bodies(datum=datum)
    host = _row(tree, "split")
    other = next(b["name"] for b in tree["bodies"] if b["name"] != source)
    by_datum = volumes() == [1500, 1500]
    self.set_params(datum, {"offset": 10})
    follows = volumes() == [1000, 2000]
    state = self.sketch_start(plane="XZ")
    self.sketch_add_line(state["sketch"], -20, 2, 40, 2)
    self.sketch_finish(state["sketch"])
    surface = self.surface_extrude(50, sketch=state["sketch"])["surfaces"][-1]["name"]
    late = _refused(lambda: self.set_params(host["name"],
                                            {"surface": surface}))
    kept = volumes() == [1000, 2000]
    self.delete_feature(host["name"])
    tree = self.add_split_bodies(surface=surface)
    host = _row(tree, "split")
    other = next(b["name"] for b in tree["bodies"] if b["name"] != source)
    by_surface = volumes() == [600, 2400]
    self.set_suppressed([surface])
    off = [b["name"] for b in self.get_tree()["bodies"]] == [source]
    self.set_suppressed([surface], False)
    report["p193_plan_de_reference_et_surface"] = (
        held and whole and by_datum and follows and late and kept
        and by_surface and off and volumes() == [600, 2400])
    # Un outil qui ne traverse pas est refusé, la pièce reste.
    state = self.sketch_start(plane="XZ")
    self.sketch_add_line(state["sketch"], -20, 1, 0, 1)
    self.sketch_finish(state["sketch"])
    short = self.surface_extrude(50, sketch=state["sketch"])["surfaces"][-1]["name"]
    count = len(self._doc.Objects)
    report["p193_refus"] = (
        _refused(lambda: self.add_split_bodies([source], surface=short))
        and _refused(lambda: self.add_split_bodies([source], plane="XY"))
        and _refused(lambda: self.add_split_bodies([source]))
        and len(self._doc.Objects) == count)


def p194_inserer_une_piece(self, mark, report, etat):
    mark("p194: insérer une pièce dans une autre, rouvrir, relire")
    from engine.kernel import dispatch
    folder = tempfile.mkdtemp(prefix="freesolid-selftest-")
    part = os.path.join(folder, "goupille.FCStd")
    whole = os.path.join(folder, "ensemble.FCStd")

    def write(height):
        self.new_part("Goupille")
        _box(self, 0, 0, 4, 4, height)
        self.add_body()
        _box(self, 10, 0, 4, 4, height)
        self.save_part(part)

    write(10)
    self.new_part("Ensemble")
    pad = _box(self, 0, 0, 50, 50, 5)
    base = self._require_body().Name
    reply = dispatch(self, "add_part", {"path": part, "z": 5})
    tree = reply.get("result") or {}
    host = _row(tree, "insert")
    placed = ([_center(self, b["name"]) for b in tree["bodies"][1:]]
              == [(2, 2, 10), (12, 2, 10)]
              and [b["label"] for b in tree["bodies"][1:]]
              == ["goupille[1]", "goupille[2]"]
              and host["op_state"]["file"] == "goupille.FCStd")
    self.undo()
    undone = [b["name"] for b in self.get_tree()["bodies"]] == [base]
    self.redo()
    # Un corps inséré se combine comme un autre.
    pins = [b["name"] for b in self.get_tree()["bodies"][1:]]
    self.set_active_body(base)
    self.add_boolean(tool=pins[0], type="fuse")
    fused = _near(self._doc.getObject(base).Shape.Volume, 12500 + 160)
    report["p194_inserer"] = placed and undone and fused
    # La pièce se rouvre sans l'autre fichier ; déplacer ne le relit pas.
    self.save_part(whole)
    os.rename(part, part + ".absent")
    self.open_part(whole)
    host = _row(self.get_tree(), "insert")["name"]
    self.set_params(host, {"x": 20})
    shifted = _center(self, pins[1]) == (32, 2, 10)
    lost = _refused(lambda: self.set_params(host, {"reload": True}))
    os.rename(part + ".absent", part)
    write(20)
    self.open_part(whole)
    self.set_params(host, {"reload": True})
    report["p194_rouvrir_et_relire"] = (
        shifted and lost
        and _near(self._doc.getObject(pins[1]).Shape.Volume, 320)
        and _near(self._doc.getObject(base).Shape.Volume, 12500 + 320))
    report["p194_refus"] = (
        _refused(lambda: self.add_part(whole))
        and _refused(lambda: self.add_part(os.path.join(folder, "rien.FCStd")))
        and self._doc.getObject(pad) is not None)


def p195_travail_sur_corps_rouvert(self, mark, report, etat):
    mark("p195: déplacer, échelle, fractionner — enregistrer et rouvrir")
    self.new_part("Corps enchaînés")
    pad = _box(self, -10, -5, 20, 10, 5)
    source = self._require_body().Name
    self.add_split_bodies(plane="YZ")
    self.add_scale_bodies([source], factor=2)
    self.add_move_bodies([source], dx=-50, copies=1)
    names = [b["name"] for b in self.get_tree()["bodies"]]
    before = [_center(self, n) for n in names]
    path = os.path.join(tempfile.mkdtemp(prefix="freesolid-selftest-"),
                        "corps.FCStd")
    self.save_part(path)
    self.open_part(path)
    same = [_center(self, n) for n in names] == before
    kinds = [f.get("body_op") for f in self.get_tree()["features"]
             if f.get("body_op")]
    self.set_params(pad, {"length": 10})
    volumes = [round(self._doc.getObject(n).Shape.Volume, 3) for n in names]
    report["p195_rouvrir_et_modifier"] = (
        same and kinds == ["split", "scale", "move"]
        and volumes == [8000, 1000, 8000])


def p198_piece_inseree_suit_son_fichier(self, mark, report, etat):
    mark("p198: une pièce insérée suit son fichier, sans rien perdre")
    from engine.kernel import dispatch
    folder = tempfile.mkdtemp(prefix="freesolid-selftest-")
    part = os.path.join(folder, "socle.FCStd")
    whole = os.path.join(folder, "ensemble.FCStd")
    self.new_part("Socle")
    pad = _box(self, 0, 0, 20, 20, 10)
    self.save_part(part)
    self.new_part("Ensemble")
    host = _row(self.add_part(part), "insert")["name"]
    name = self._require_body().Name

    def corner():
        """L'arête verticale du coin (20, 20) : son rang."""
        return next(i for i, e in enumerate(self._require_body().Shape.Edges)
                    if all(abs(v.X - 20) < 1e-6 and abs(v.Y - 20) < 1e-6
                           for v in e.Vertexes))

    self.add_fillet(3, edges=[corner()])
    self.save_part(whole)

    def edit(change):
        """Modifie le socle, puis rouvre la pièce."""
        self.open_part(part)
        change()
        self.save_part(part)
        self.open_part(whole)
        return _row(self.get_tree(), "insert")["op_state"]["file_state"]

    def rounds():
        return [tuple(round(c) for c in f.CenterOfMass)
                for f in self._doc.getObject(name).Shape.Faces
                if f.Surface.TypeId == "Part::GeomCylinder"]

    def update():
        reply = dispatch(self, "update_inserted_part", {"feature": host})
        return reply["ok"]

    def notch():
        state = self.sketch_start(plane="XY")
        self.sketch_add_rectangle(state["sketch"], -1, -1, 5, 5)
        self.sketch_finish(state["sketch"])
        self.add_pocket(50, sketch=state["sketch"], reversed=True)

    # Réenregistré sans changement : rien à mettre à jour.
    same = (edit(lambda: None) == "changed"
            and self.inserted_parts_check() == {"parts": []}
            and _row(self.get_tree(), "insert")["op_state"]["file_state"]
            == "ok")
    changed = (edit(lambda: self.set_params(pad, {"length": 16})) == "changed"
               and [p["state"] for p in self.inserted_parts_check()["parts"]]
               == ["changed"])
    higher = update() and rounds() == [(19, 19, 8)]
    self.undo()
    undone = rounds() == [(19, 19, 5)]
    self.redo()
    self.save_part(whole)
    report["p198_suivre"] = same and changed and higher and undone
    # Une encoche change l'ordre des arêtes : le congé garde la sienne,
    # aussi quand la pièce insérée se déplace.
    edit(notch)
    kept = update() and rounds() == [(19, 19, 8)]
    self.set_params(host, {"x": 100})
    report["p198_conge_garde_son_arete"] = kept and rounds() == [
        (119, 19, 8)]
    self.set_params(host, {"x": 0})
    self.save_part(whole)
    # L'arête du congé disparaît du fichier : le congé passe en erreur.
    volume = self._doc.getObject(name).Shape.Volume

    def eat():
        self.add_chamfer(2, edges=[corner()])

    edit(eat)
    accepted = update()
    self.set_active_body(name)
    row = next(f for f in self.get_tree()["features"]
               if f["type"] == "PartDesign::Fillet")
    refused = (accepted and row["error"] is True and rounds() == [])
    self.undo()
    refused = refused and _near(
        self._doc.getObject(name).Shape.Volume, volume)
    self.set_params(host, {"follow": False})
    locked = (_row(self.get_tree(), "insert")["op_state"]["file_state"]
              == "locked" and self.inserted_parts_check() == {"parts": []})
    self.set_params(host, {"follow": True})
    # Fichier illisible, puis absent : la pièce garde ce qu'elle avait.
    with open(part, "wb") as broken:
        broken.write(b"pas une piece")
    unreadable = [p["state"] for p in self.inserted_parts_check()["parts"]]
    os.remove(part)
    missing = [p["state"] for p in self.inserted_parts_check()["parts"]]
    report["p198_rien_perdu"] = (
        refused and locked and unreadable == ["unreadable"]
        and missing == ["missing"] and not update()
        and _near(self._doc.getObject(name).Shape.Volume, volume))


def p199_corps_du_fichier_insere(self, mark, report, etat):
    mark("p199: un corps ajouté ou ôté dans le fichier d'une pièce insérée")
    from engine.kernel import dispatch
    folder = tempfile.mkdtemp(prefix="freesolid-selftest-")
    part = os.path.join(folder, "goupilles.FCStd")
    whole = os.path.join(folder, "ensemble.FCStd")
    self.new_part("Goupilles")
    _box(self, 0, 0, 4, 4, 10)
    first = self._require_body().Name
    self.add_body()
    _box(self, 10, 0, 4, 4, 10)
    self.save_part(part)
    self.new_part("Ensemble")
    host = _row(self.add_part(part), "insert")["name"]
    pins = [b["name"] for b in self.get_tree()["bodies"] if b["has_solid"]]
    self.set_active_body(pins[1])
    self.add_chamfer(1, edges=[0])
    volume = self._doc.getObject(pins[1]).Shape.Volume
    self.save_part(whole)

    def edit(change):
        self.open_part(part)
        change()
        self.save_part(part)
        self.open_part(whole)
        return dispatch(self, "update_inserted_part", {"feature": host})

    def third():
        self.add_body()
        _box(self, 20, 0, 4, 4, 10)

    added = edit(third)["ok"] and len(
        [b for b in self.get_tree()["bodies"] if b["has_solid"]]) == 3
    self.save_part(whole)
    # Le premier corps s'en va : le chanfrein reste sur le deuxième.
    gone = edit(lambda: self.add_remove_bodies([{"name": first}]))["ok"]
    left = [b["name"] for b in self.get_tree()["bodies"] if b["has_solid"]]
    report["p199_corps_ajoute_ou_ote"] = (
        added and gone and pins[0] not in left and len(left) == 2
        and _near(self._doc.getObject(pins[1]).Shape.Volume, volume))
    self.save_part(whole)
    # Celui qui porte un chanfrein ne part pas tout seul.
    second = [b for b in left if b != pins[1]]

    def drop():
        name = next(b["name"] for b in self.get_tree()["bodies"]
                    if b["has_solid"])
        self.add_remove_bodies([{"name": name}])

    reply = edit(drop)
    report["p199_corps_utilise_garde"] = (
        not reply["ok"] and "confirm" not in reply and len(second) == 1
        and _near(self._doc.getObject(pins[1]).Shape.Volume, volume))


def p248_supprimer_ce_qu_une_repetition_repete(self, mark, report, etat):
    mark("p248: supprimer la fonction d'origine d'une répétition")
    from engine.kernel import dispatch

    def start(kind, both=False):
        """Une plaque, deux plots, le premier (ou les deux) répété."""
        self.new_part("Répétition")
        _box(self, 0, 0, 100, 20, 5)
        first = _box(self, 2, 2, 4, 4, 10)
        second = _box(self, 2, 12, 4, 4, 8)
        names = [first, second] if both else [first]
        points = None
        if kind == "linear":
            self.add_linear_pattern(length=20, count=3, axis="X",
                                    spacing=True, features=names)
        elif kind == "table":
            self.add_table_pattern([[20, 0, 0]], features=names)
        elif kind == "points":
            points = self.sketch_start(plane="XY")["sketch"]
            self.sketch_add_point(points, 24, 4)
            self.sketch_finish(points)
            self.add_sketch_pattern(sketch=points, features=names)
        else:
            self.add_repeat_feature(names, instances=[{"offset": [20, 0, 0]}])
        return first, second, points

    def volume():
        return round(self._require_body().Shape.Volume, 3)

    def refused(name):
        before = volume()
        answer = dispatch(self, "delete_feature", {"feature": name})
        return (answer.get("ok") is False
                and "supprimez d'abord" in answer["error"]
                and self._doc.getObject(name) is not None
                and volume() == before)

    # Sa seule fonction, ou son esquisse de points : refusé, rien ne bouge.
    kept = {}
    for kind in ("linear", "table", "points", "variable"):
        first, _, points = start(kind)
        kept[kind] = refused(first) and (points is None or refused(points))
    # La répétition partie, la fonction se supprime.
    first, _, _ = start("linear")
    row = self.get_tree()["features"][-1]["name"]
    both_gone = [dispatch(self, "delete_feature", {"feature": n}).get("ok")
                 for n in (row, first)]
    kept["ordre"] = both_gone == [True, True] and volume() == 10048
    report["p248_refus"] = all(kept.values()) or kept

    # Une fonction sur deux : la répétition continue avec l'autre.
    going = {}
    for kind, left in (("linear", 10144), ("table", 10096)):
        first, second, _ = start(kind, both=True)
        done = dispatch(self, "delete_feature", {"feature": first})
        after = volume()
        dispatch(self, "undo", {})
        going[kind] = (done.get("ok") is True and after == left
                       and self._doc.getObject(first) is not None
                       and volume() > left)
    report["p248_une_sur_deux"] = all(going.values()) or going


def _face_at_x(shape, x, side=1):
    """Numéro de la face plane de ``shape`` en ``x``, tournée vers
    ``side``."""
    return next(i for i, f in enumerate(shape.Faces)
                if type(f.Surface).__name__ == "Plane"
                and abs(f.CenterOfMass.x - x) < 1e-6
                and f.normalAt(0, 0).x * side > 0.99)


def p250_symetrie_de_corps_par_une_face(self, mark, report, etat):
    mark("p250: symétrie d'un corps par une face, par un plan de référence")
    from engine.kernel import dispatch
    self.new_part("Symétrie de corps")
    _box(self, 0, 0, 20, 10, 10)
    source = self._require_body()
    pad = source.Tip.Name

    def copy_box():
        host = self._body_pattern_hosts()[-1]
        body, = self._body_pattern_copies(host).values()
        return host, body.Shape.BoundBox

    out = dispatch(self, "add_body_pattern", {
        "kind": "mirror", "bodies": [source.Name],
        "face": _face_at_x(source.Tip.Shape, 20)})
    host, box = copy_box()
    state = self._body_pattern_state(host)
    report["p250_par_une_face"] = (
        out["ok"] and _near(box.XMin, 20) and _near(box.XMax, 40)
        and state["plane"] is None
        and state["face"] == _face_at_x(source.Tip.Shape, 20))
    # Le corps s'allonge : sa face avance, la copie suit.
    sketch = source.Tip.Profile[0]
    side = next(i for i, geo in enumerate(sketch.Geometry)
                if _near(geo.StartPoint.x, 20) and _near(geo.EndPoint.x, 20))
    import FreeCAD
    import Sketcher
    sketch.addConstraint(Sketcher.Constraint(
        "DistanceX", -1, 1, side, 1, 20.0))
    sketch.setDatum(sketch.ConstraintCount - 1,
                    FreeCAD.Units.Quantity("30 mm"))
    self._recompute()
    _, box = copy_box()
    report["p250_suit_la_face"] = _near(box.XMin, 30) and _near(box.XMax, 60)
    # Un plan de référence, re-choisi, puis décalé ; un nom inconnu refusé.
    tree = self.add_datum_plane(base="YZ", offset=-5)
    datum = next(f["name"] for f in tree["features"]
                 if f["type"] == "PartDesign::Plane")
    late = dispatch(self, "set_params", {
        "feature": host.Name, "values": {"mirror_datum": datum}})
    out = dispatch(self, "add_body_pattern", {
        "kind": "mirror", "bodies": [source.Name], "datum": datum})
    second, box = copy_box()
    at_datum = out["ok"] and _near(box.XMin, -40) and _near(box.XMax, -10)
    moved = dispatch(self, "set_params", {
        "feature": datum, "values": {"offset": -10}})
    _, box = copy_box()
    bad = dispatch(self, "add_body_pattern", {
        "kind": "mirror", "bodies": [source.Name], "datum": pad})
    report["p250_par_un_plan"] = (
        at_datum and moved["ok"] and _near(box.XMax, -20)
        and self._body_pattern_state(second).get("datum") == datum
        and not late["ok"] and not bad["ok"])
    # Réédition : du plan de référence à une face, puis à un plan d'origine.
    left = _face_at_x(source.Tip.Shape, 0, -1)
    face = dispatch(self, "set_params", {
        "feature": second.Name, "values": {"mirror_face": left}})
    _, box = copy_box()
    on_face = _near(box.XMin, -30) and _near(box.XMax, 0)
    unknown = dispatch(self, "set_params", {
        "feature": second.Name, "values": {"mirror_face": 999}})
    plane = dispatch(self, "set_params", {
        "feature": second.Name, "values": {"plane": "XZ"}})
    _, box = copy_box()
    state = self._body_pattern_state(second)
    report["p250_reedition"] = (
        face["ok"] and on_face and not unknown["ok"] and plane["ok"]
        and _near(box.YMin, -10) and state["plane"] == "XZ"
        and "datum" not in state)


def p251_symetrie_de_corps_fusionnee(self, mark, report, etat):
    mark("p251: symétrie d'un corps fusionnée avec sa source")
    from engine.kernel import dispatch
    self.new_part("Demi-pièce")
    _box(self, 0, 0, 20, 10, 10)
    body = self._require_body()
    pad = body.Tip.Name
    edges = [i for i, e in enumerate(body.Tip.Shape.Edges)
             if _near(e.CenterOfMass.x, 0) and _near(e.CenterOfMass.z, 5)]
    self.add_fillet(2, edges=edges)
    fillet = body.Tip.Name
    half = body.Shape.Volume

    def whole():
        return body.Shape.Volume, len(body.Shape.Solids)

    def params(**values):
        return dispatch(self, "set_params",
                        {"feature": mirror, "values": values})

    out = dispatch(self, "add_body_pattern", {
        "kind": "mirror", "bodies": [body.Name], "merge": True,
        "face": _face_at_x(body.Tip.Shape, 20)})
    mirror = body.Tip.Name
    row = next(f for f in self.get_tree()["features"]
               if f["name"] == mirror)
    volume, solids = whole()
    report["p251_un_seul_corps"] = (
        out["ok"] and _near(volume, 2 * half) and solids == 1
        and len(self.get_tree()["bodies"]) == 1
        and row["body_mirror"]["face"] == _face_at_x(
            self._doc.getObject(fillet).Shape, 20)
        and "combine" not in row)
    # Une cote d'amont, un trou inséré avant : la copie suit.
    taller = dispatch(self, "set_params",
                      {"feature": pad, "values": {"length": 20}})
    grown = _near(whole()[0], 4 * half)
    self.set_tip(fillet)
    name = self.sketch_start(face=self._top_face_id())["sketch"]
    self.sketch_add_circle(name, 5, 5, 1)
    self.sketch_finish(name)
    self.add_pocket(through=True)
    hole = body.Tip.Name
    self.tip_to_end()
    drilled = 4 * half - whole()[0]
    report["p251_suit_l_amont"] = (
        taller["ok"] and grown and abs(drilled - 2 * 20 * math.pi) < 1e-3
        and whole()[1] == 1)
    # La fonction qui portait la face s'en va : la face est retrouvée.
    gone = dispatch(self, "delete_feature", {"feature": fillet})
    volume, solids = whole()
    report["p251_support_supprime"] = (
        gone["ok"] and solids == 1
        and abs(volume - (8000 - 2 * 20 * math.pi)) < 1e-3)
    # Réédition ; refus : plan sans contact, face inconnue, pièce intacte.
    left = _face_at_x(self._doc.getObject(hole).Shape, 0, -1)
    moved = params(mirror_face=left)
    box = body.Shape.BoundBox
    shifted = _near(box.XMin, -20) and _near(box.XMax, 20)
    origin = params(plane="XZ")
    box = body.Shape.BoundBox
    turned = _near(box.YMin, -10) and _near(box.XMin, 0)
    before = whole()
    self.set_tip(hole)
    tree = self.add_datum_plane(base="YZ", offset=-5)
    datum = next(f["name"] for f in tree["features"]
                 if f["type"] == "PartDesign::Plane")
    self.tip_to_end()
    apart = params(mirror_datum=datum)
    unknown = params(mirror_face=999)
    report["p251_reedition_et_refus"] = (
        moved["ok"] and shifted and origin["ok"] and turned
        and not apart["ok"] and "touchent pas" in apart["error"]
        and not unknown["ok"] and whole() == before)
    # Désactiver, réactiver, rouvrir, supprimer.
    self.set_suppressed([mirror], True)
    off = _near(whole()[0], before[0] / 2)
    self.set_suppressed([mirror], False)
    on = _near(whole()[0], before[0])
    path = os.path.join(tempfile.mkdtemp(prefix="freesolid-selftest-"),
                        "demi.FCStd")
    self.save_part(path)
    self.open_part(path)
    body = self._require_body()
    again = dispatch(self, "set_params",
                     {"feature": pad, "values": {"length": 10}})
    reopened = again["ok"] and _near(whole()[0], before[0] / 2)
    self.delete_feature(mirror)
    report["p251_cycle_de_vie"] = (
        off and on and reopened and _near(whole()[0], before[0] / 4)
        and not self.rebuild_errors()["errors"])


def p360_combiner_plusieurs_corps(self, mark, report, etat):
    mark("p360: « Combiner » prend plusieurs corps outils à la fois")
    from engine.kernel import KernelError, dispatch

    def bar(x, length):
        """Une barre le long de X, de ``x`` à ``x + length``."""
        name = self.sketch_start(plane="XY")["sketch"]
        self.sketch_add_rectangle(name, x, 0, x + length, 10)
        self.sketch_finish(name)
        self.add_pad(10)
        return self._require_body()

    def edit(**values):
        return dispatch(self, "set_params",
                        {"feature": combine.Name, "values": values})

    def spec():
        found = next(f for f in self.get_tree()["features"]
                     if f["name"] == combine.Name)["combine"]
        return found["type"], [t["name"] for t in found["tools"]]

    def present():
        return {b["name"] for b in self.get_tree()["bodies"]}

    def volume():
        return main.Shape.Volume / 100

    def steps():
        return [o for o in main.Group if o.TypeId == "PartDesign::Boolean"]

    # Une barre 0-30 ; trois outils : 5-15, 10-20, 12-40.
    self.new_part("Combiner plusieurs corps")
    main = bar(0, 30)
    tools = []
    for x, length in ((5, 10), (10, 10), (12, 28)):
        self.add_body()
        tools.append(bar(x, length))
    a, b, c = tools
    names = [t.Name for t in tools]
    self.set_active_body(main.Name)
    done = dispatch(self, "add_boolean",
                    {"tools": names[:2] + names[:1], "type": "cut"})
    combine = main.Tip
    report["p360_soustraire_deux"] = (
        done["ok"] and _near(volume(), 15) and len(steps()) == 1
        and spec() == ("cut", names[:2])
        and present() == {main.Name, c.Name})
    added = edit(type="fuse", tools=names)
    report["p360_ajouter_trois"] = (
        added["ok"] and _near(volume(), 40)
        and spec() == ("fuse", names) and present() == {main.Name})
    # Un congé posé après : il suit les étapes cachées de l'intersection.
    common = edit(type="common")
    whole = _near(volume(), 3)          # 12-15, commun aux quatre
    self.add_fillet(1, edges=[0])
    fillet = main.Tip
    rounded = volume()
    two = edit(tools=names[:2])         # 10-15 : une étape cachée de moins
    grown = volume()
    back = edit(tools=names)
    report["p360_intersection_commune_a_tous"] = (
        common["ok"] and whole and spec() == ("common", names)
        and rounded < 3 and two["ok"] and 4.5 < grown < 5
        and back["ok"] and _near(volume(), rounded)
        and main.Tip is fillet and len(steps()) == 3
        and not self.rebuild_errors()["errors"])
    # Les étapes cachées suivent la fonction : une ligne dans l'arbre,
    # désactiver, barre de retour, fichier rouvert.
    rows = [f for f in self.get_tree()["features"]
            if f["type"] == "PartDesign::Boolean"]
    self.set_suppressed([combine.Name], True)
    off = present()
    self.set_suppressed([combine.Name], False)
    self.delete_feature(fillet.Name)
    dispatch(self, "rank_view", {"feature": combine.Name})
    ranked = present()
    dispatch(self, "rank_view_end", {})
    report["p360_etapes_cachees_suivent"] = (
        len(rows) == 1 and off == ranked == {main.Name, *names}
        and present() == {main.Name} and _near(volume(), 3))
    path = os.path.join(tempfile.mkdtemp(prefix="freesolid-selftest-"),
                        "combiner.FCStd")
    held = (main.Name, combine.Name)
    self.save_part(path)
    self.open_part(path)
    main, combine = (self._doc.getObject(name) for name in held)
    kept = spec() == ("common", names) and _near(volume(), 3)
    cut = edit(type="cut", tools=[names[0]])
    report["p360_fichier_rouvert"] = (
        kept and cut["ok"] and _near(volume(), 20) and len(steps()) == 1
        and present() == {main.Name, *names[1:]})
    # Refus : aucun outil, le corps lui-même, un inconnu ; rien ne bouge.
    before = (volume(), spec(), present())
    refused = [edit(tools=[]), edit(tools=[names[1], main.Name]),
               edit(type="common", tools=[names[1], "PasUnCorps"]),
               dispatch(self, "add_boolean", {"tools": []}),
               dispatch(self, "add_boolean",
                        {"tools": [names[1], names[0]]}),
               dispatch(self, "add_boolean", {})]
    intact = (volume(), spec(), present()) == before
    # Un calcul qui échoue : la pièce d'avant, ses étapes comprises.
    edit(type="common", tools=names)
    recompute = type(self)._recompute
    fails = [True]

    def failing(*args, **kwargs):
        if fails:
            fails.pop()
            raise KernelError("corps inconnu : {}".format("essai"))
        return recompute(self, *args, **kwargs)

    self._recompute = failing
    try:
        broken = edit(type="cut", tools=names[:1])
    finally:
        del self._recompute
    report["p360_refus"] = (
        not any(r["ok"] for r in refused) and intact and not fails
        and not broken["ok"] and _near(volume(), 3)
        and spec() == ("common", names) and len(steps()) == 3
        and present() == {main.Name})
    # Une intersection vide n'a plus de corps ; la rééditer la rend.
    self.add_body()
    far = bar(200, 10)
    self.set_active_body(main.Name)
    empty = edit(tools=[*names, far.Name])
    gone = main.Name not in present()
    returned = edit(tools=names)
    report["p360_intersection_vide"] = (
        empty["ok"] and gone and returned["ok"] and _near(volume(), 3)
        and present() == {main.Name, far.Name})
    self.delete_feature(combine.Name)
    report["p360_supprimer"] = (
        not steps() and _near(volume(), 30)
        and present() == {main.Name, far.Name, *names}
        and not self.rebuild_errors()["errors"])


def p361_supprimer_un_corps_outil(self, mark, report, etat):
    mark("p361: supprimer la fonction d'un corps outil de « Combiner »")
    from engine.kernel import dispatch

    def delete(name):
        return dispatch(self, "delete_feature", {"feature": name})

    done = []
    for kind, one in (("cut", 90), ("fuse", 110), ("common", 10)):
        self.new_part("Corps outil supprimé")
        main = self._require_body()
        pads = []
        # Un bloc 10 × 10 × 1 ; deux outils de 20 × 1, à moitié dedans.
        for rect in ((0, 0, 10, 10), (0, 0, 1, 20), (0, 0, 1, 20)):
            if pads:
                self.add_body()
            name = self.sketch_start(plane="XY")["sketch"]
            self.sketch_add_rectangle(name, *rect)
            self.sketch_finish(name)
            self.add_pad(1)
            pads.append(self._require_body().Tip.Name)
        tools = [b["name"] for b in self.get_tree()["bodies"]
                 if b["name"] != main.Name]
        self.set_active_body(main.Name)
        self.add_boolean(tools=tools, type=kind)
        dropped = delete(pads[1])
        volume = main.Shape.Volume
        last = delete(pads[2])
        done.append(dropped["ok"] and _near(volume, one)
                    and not last["ok"] and "corps outil" in last["error"]
                    and _near(main.Shape.Volume, one))
    report["p361_continue_avec_les_autres"] = done == [True] * 3
    # Le nom suit l'opération, numéroté ; un second « Combiner » aussi.
    combine = main.Tip
    named = combine.Label
    dispatch(self, "set_params", {"feature": combine.Name,
                                  "values": {"type": "cut"}})
    report["p361_nom_numerote"] = (
        named == self._t("Combiner — Intersection") + "1"
        and combine.Label == self._t("Combiner — Soustraire") + "1")
