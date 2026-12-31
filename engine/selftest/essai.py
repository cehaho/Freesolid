"""Selftest : défauts trouvés en essayant les fonctions à la souris."""

import math


def _polygon(self, plane, points):
    sketch = self.sketch_start(plane=plane)["sketch"]
    for start, end in zip(points, points[1:] + points[:1]):
        self.sketch_add_line(sketch, *start, *end)
    self.sketch_finish(sketch)
    return sketch


def _box(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _face(self, test):
    return next(i for i, f in enumerate(self._require_body().Shape.Faces)
                if test(f.BoundBox))


def _volume(self):
    return self._require_body().Shape.Volume


def _near(a, b, tol=0.5):
    return abs(a - b) < tol


def p350_arrivee_dans_le_plan_du_profil(self, mark, report, etat):
    mark("p350: révolution, face d'arrivée dans le plan du profil")
    from engine.kernel import dispatch
    self.new_part("Demi-tour")
    self.add_pad(20, sketch=_polygon(self, "XY", [
        (0, -30), (30, -30), (30, 30), (-30, 30), (-30, 0), (0, 0)]))
    before = _volume(self)
    wall = _face(self, lambda b: abs(b.YMin) < 1e-6 and abs(b.YMax) < 1e-6)
    profile = _polygon(self, "XZ", _box(10, 14, 20, 20))
    out = dispatch(self, "add_groove", {
        "sketch": profile, "cond": "face", "face": wall})
    wanted = ("180" if self.ping()["extrude_start"] else "26.3")
    report["p350_refus_dit"] = (
        out.get("ok") is False and wanted in out["error"]
        and _near(_volume(self), before))


def p351_ressort_rond(self, mark, report, etat):
    mark("p351: ressort rond : affichage, spires qui se recoupent")
    import time
    from engine.kernel import dispatch
    self.new_part("Ressort")
    curve = self.curve_helix(pitch=10, height=30, radius=12)[
        "surfaces"][-1]["name"]
    self.add_rect_sketch(40, 40)
    self.add_pad(5)
    self.add_sweep(spine=curve, diameter=9)
    start = time.time()
    self.tessellate()
    side = max(self._require_body().Shape.Faces, key=lambda f: f.Area)
    points, _ = side.tessellate(0.1)
    # Presque aucun sommet à projeter : c'est ce qui prenait une minute.
    report["p351_affichage"] = (
        len(self._mesh_uv(side)) >= 0.99 * len(points)
        and time.time() - start < 40)
    before = _volume(self)
    out = dispatch(self, "set_params", {
        "feature": self._require_body().Tip.Name, "values": {"diameter": 12}})
    report["p351_matiere_perdue"] = (
        out.get("ok") is False and "matière" in out["error"]
        and _near(_volume(self), before))


def p352_repetition_d_une_torsion(self, mark, report, etat):
    mark("p352: répétition d'une rainure torsadée")
    self.new_part("Foret")
    disc = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_circle(disc, 0, 0, 10)
    self.sketch_finish(disc)
    self.add_pad(60, sketch=disc)
    whole = _volume(self)
    profile = _polygon(self, "XY", _box(4, -3, 14, 3))
    path = self.sketch_start(plane="XZ")["sketch"]
    self.sketch_add_line(path, 0, 0, 0, 60)
    self.sketch_finish(path)
    self.add_sweep(profile, path, twist=180, subtractive=True)
    groove = self._require_body().Tip
    one = whole - _volume(self)
    center = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_circle(center, 0, 0, 2)
    self.sketch_finish(center)
    self.add_pocket(5, sketch=center, reversed=True)
    self.add_polar_pattern(axis="Z", angle=360, count=2,
                           features=[groove.Name])
    report["p352_deux_rainures"] = _near(
        _volume(self), whole - 2 * one - 20 * math.pi)


def p353_decalage_de_la_face(self, mark, report, etat):
    mark("p353: jusqu'à la face, décalage du bon côté")
    from engine.kernel import dispatch
    seen = []
    # Un C ouvert vers la droite ; on part du milieu de son creux.
    for op, level, (x0, x1), offset in (
            ("add_pad", 40, (-20, -10), 2), ("add_pad", 40, (1, 11), 2),
            ("add_pad", 50, (-20, -10), 2), ("add_pad", 50, (-5, 5), -2),
            ("add_pocket", 40, (-20, -10), -2),
            ("add_pocket", 50, (-20, -10), 2),
            ("add_pocket", 50, (-8, 12), 2)):
        self.new_part("Décalage")
        self.add_pad(40, midplane=True, sketch=_polygon(self, "XZ", [
            (-40, 0), (0, 0), (0, 10), (-30, 10), (-30, 40), (0, 40),
            (0, 50), (-40, 50)]))
        face = _face(self, lambda b: abs(b.ZMin - level) < 1e-6
                     and abs(b.ZMax - level) < 1e-6)
        self.add_datum_plane(base="XY", offset=25)
        plane = next(o.Name for o in self._require_doc().Objects
                     if o.TypeId == "PartDesign::Plane")
        sketch = self.sketch_start(datum=plane)["sketch"]
        corners = _box(x0, -5, x1, 5)
        for start, end in zip(corners, corners[1:] + corners[:1]):
            self.sketch_add_line(sketch, *start, *end)
        self.sketch_finish(sketch)
        out = dispatch(self, op, {
            "sketch": sketch, "cond": "face", "face": face,
            "offset": offset, "reversed": op == "add_pocket"})
        feature = self._require_body().Tip

        def top():
            return max(feature.Placement.multVec(v.Point).z
                       for v in feature.AddSubShape.Vertexes)
        made = (out.get("ok") is True and _near(top(), level - offset, 1e-6)
                and self._extrude_state(feature)["offset"] == offset)
        out = dispatch(self, "set_params", {
            "feature": feature.Name, "values": {"offset": -offset}})
        seen.append(made and out.get("ok") is True
                    and _near(top(), level + offset, 1e-6))
    report["p353_avant_ou_au_dela"] = seen == [True] * 7


def p354_symetries_de_corps_numerotees(self, mark, report, etat):
    mark("p354: deux symétries de corps, deux numéros")
    self.new_part("Numéros")
    self.add_pad(10, sketch=_polygon(self, "XY", _box(0, 0, 10, 10)))
    for plane in ("YZ", "XZ"):
        self.add_body_pattern("mirror", [self._require_body().Name],
                              plane=plane, merge=True)
    labels = [f["label"] for f in self.get_tree()["features"]]
    base = self._t("Symétrie de corps")
    report["p354_numeros"] = (labels[-2:] == [base + "1", base + "2"]
                              and _near(_volume(self), 4000))


def p355_affichage_d_une_plaque_percee(self, mark, report, etat):
    mark("p355: affichage d'une plaque percée")
    self.new_part("Plaque percée")
    self.add_pad(5, sketch=_polygon(self, "XY", _box(0, 0, 60, 60)))
    hole = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_circle(hole, 6, 6, 2.5)
    self.sketch_finish(hole)
    self.add_pocket(5, sketch=hole, reversed=True)
    self.add_linear_pattern(12, 5, spacing=True, length2=12, count2=5,
                            axis2="Y")
    calls = []
    meshed = self._meshed

    def counted(*args):
        calls.append(args)
        return meshed(*args)
    self._meshed = counted
    try:
        first = self.tessellate()
        self.set_hidden([self._require_body().Name])
        hidden = self.tessellate()
        self.set_hidden([self._require_body().Name], hidden=False)
        again = self.tessellate()
        kept = len(calls) == 1
        self.add_pocket(2, sketch=_polygon(self, "XY", _box(10, 10, 14, 14)),
                        reversed=True)
        changed = self.tessellate()
    finally:
        del self._meshed
    # Un trou : 36 côtés, deux triangles chacun — 126 côtés auparavant.
    sides = [g["count"] // 6 for g in first["groups"] if g["count"] > 6]
    report["p355_cotes_des_trous"] = (
        len(first["groups"]) == 31 and sorted(sides)[:25] == [36] * 25)
    report["p355_facettes_gardees"] = (
        kept and not hidden["groups"]
        and again["positions"] == first["positions"]
        and again["indices"] == first["indices"])
    report["p355_piece_changee"] = (
        len(calls) == 2 and changed["positions"] != first["positions"])


def p356_ressort_au_pas(self, mark, report, etat):
    mark("p356: ressort dont les spires se touchent")
    from engine.kernel import dispatch
    self.new_part("Ressort serré")
    curve = self.curve_helix(pitch=10, height=30, radius=12)[
        "surfaces"][-1]["name"]

    def refused(op, **params):
        out = dispatch(self, op, params)
        return out.get("ok") is False and "se touche" in out["error"]
    born = refused("add_sweep", spine=curve, diameter=10)
    self.add_sweep(spine=curve, diameter=9)
    pipe = self._require_body().Tip
    before = _volume(self)
    report["p356_diametre_du_pas"] = (
        born and refused("set_params", feature=pipe.Name,
                         values={"diameter": 10})
        and _near(_volume(self), before) and float(pipe.Diameter) == 9)
    report["p356_pas_resserre"] = (
        refused("set_params", feature=curve, values={"pitch": 9})
        and _near(_volume(self), before)
        and dispatch(self, "set_params", {
            "feature": curve, "values": {"pitch": 12}}).get("ok") is True)


def p357_habillage_repete_seul(self, mark, report, etat):
    mark("p357: congé ou chanfrein répété seul")
    from engine.kernel import dispatch

    def call(op, **params):
        return dispatch(self, op, params)

    def refused(out):
        return out.get("ok") is False and "pas seul" in out["error"]

    def plate(boss):
        self.new_part("Habillage")
        self.add_rect_sketch(100, 60)
        self.add_pad(10)
        if boss:
            self.add_pad(20, sketch=_polygon(self, "XY", _box(10, 5, 20, 15)))
        pad = self._require_body().Tip.Name
        edges = [i for i, e in enumerate(self._require_body().Shape.Edges)
                 if (abs(e.BoundBox.ZMin - 20) < 1e-6 if boss else
                     e.BoundBox.ZLength > 9 and e.BoundBox.XMin > 49
                     and e.BoundBox.YMin > 29)]
        return pad, edges
    alone, together, corners = [], [], []
    for op, size in (("add_fillet", "radius"), ("add_chamfer", "size")):
        # Au coin de la plaque : un autre coin le prend, son milieu non.
        _, edges = plate(False)
        full = _volume(self)
        call(op, edges=edges, **{size: 2})
        name, one = self._require_body().Tip.Name, _volume(self)
        alone.append(refused(call("add_linear_pattern", length=30, count=2,
                                  reversed=True, features=[name])))
        alone.append(_near(_volume(self), one, 1e-6))
        for other, params in (("add_mirror", {"plane": "YZ"}),
                              ("add_polar_pattern", {"count": 2})):
            good = call(other, features=[name], **params).get("ok")
            corners.append(good and _near(
                _volume(self), 2 * one - full, 1e-3))
            call("undo")
        # Sur un bossage : seul il est refusé, avec lui il se répète.
        pad, edges = plate(True)
        base = 60000
        call(op, edges=edges, **{size: 2})
        name, one = self._require_body().Tip.Name, _volume(self) - base
        alone.append(refused(call("add_mirror", plane="YZ",
                                  features=[name])))
        out = call("add_mirror", plane="YZ", features=[pad, name])
        together.append(out.get("ok") and _near(
            _volume(self), base + 2 * one, 1e-3))
        both = self._require_body().Tip.Name
        alone.append(refused(call("set_params", feature=both,
                                  values={"features": [name]})))
        together.append(_near(_volume(self), base + 2 * one, 1e-3))
    report["p357_seul_refuse"] = all(alone)
    report["p357_coins_semblables"] = all(corners)
    report["p357_avec_sa_fonction"] = all(together)


def p358_facettes_d_un_assemblage(self, mark, report, etat):
    mark("p358: assemblage, facettes gardées")
    import os
    import tempfile
    self.new_part("Composant maillé")
    self.add_rect_sketch(20, 20)
    self.add_pad(10)
    path = os.path.join(tempfile.mkdtemp(), "composant.FCStd")
    self.save_part(path)
    self.new_assembly()
    self.insert_component(path)
    second = self.insert_component(path)["components"][1]["name"]
    calls = []
    meshed = self._meshed

    def counted(*args):
        calls.append(args)
        return meshed(*args)
    self._meshed = counted
    try:
        first = self.tessellate_assembly()["components"]
        same = self.tessellate_assembly()["components"]
        for x in (50, 60, 70, 80):
            self.move_component(second, x=x, z=5, yaw=90)
            moved = self.tessellate_assembly()["components"]
    finally:
        del self._meshed
    report["p358_une_seule_fois"] = len(calls) == 1 and same == first

    def box(component):
        flat = component["mesh"]["positions"]
        return [round(f(flat[i::3]), 6) for i in range(3) for f in (min, max)]
    import Part
    real = Part.getShape(self._doc.getObject(second)).BoundBox
    report["p358_a_sa_place"] = (
        box(moved[0]) == box(first[0])
        and all(_near(a, b, 1e-5) for a, b in zip(box(moved[1]), (
            real.XMin, real.XMax, real.YMin, real.YMax,
            real.ZMin, real.ZMax))))
