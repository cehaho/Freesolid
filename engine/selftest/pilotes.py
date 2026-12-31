"""Selftest : équations et configurations de toutes les fonctions
(engine/driven.py)."""

import math

from engine.selftest.conges import _at, _bloc, _trou


def _entry(self, name, key):
    """La ligne ``key`` de ``get_params``, ou ``{}``."""
    return next((p for p in self.get_params(name)["params"]
                 if p["key"] == key), {})


def _suit(self, name, values, key, read, factor=1.0):
    """Pose ``values`` (une équation en ``L``) sur ``name``, puis change
    ``L`` : la fonction suit, sans erreur, et son équation se relit.
    ``read(objet)`` : la grandeur mesurée, ``factor * L``."""
    from engine.kernel import dispatch
    self.set_variable("L", 5)
    reply = dispatch(self, "set_params", {"feature": name, "values": values})
    if not reply.get("ok"):
        print("  refus", name, values, reply.get("error"), flush=True)
        return False
    doc = self._require_doc()
    seen = [read(doc.getObject(name))]
    for value in (6, 4):
        self.set_variable("L", value)
        seen.append(read(doc.getObject(name)))
    entry = _entry(self, name, key)
    good = (all(abs(a - factor * b) < 1e-5
                for a, b in zip(seen, (5, 6, 4)))
            and "Variables.L" in entry.get("expr", "")
            and not self.rebuild_errors()["errors"])
    if not good:
        print("  ", name, key, seen, entry,
              self.rebuild_errors()["errors"], flush=True)
    return good


def _dernier(self):
    return self._require_body().Tip.Name


def _nouveau(self, before, kind="PartDesign::Plane"):
    return next(o.Name for o in self._require_doc().Objects
                if o.TypeId == kind and o.Name not in before)


def p450_equations_references_et_texte(self, mark, report, etat):
    mark("p450: équation d'un plan, d'un point, d'un texte")
    pad = _bloc(self, "Références pilotées")
    top = max(range(len(pad.Shape.Faces)),
              key=lambda i: pad.Shape.Faces[i].CenterOfMass.z)
    names = {o.Name for o in self._require_doc().Objects}
    self.add_datum_plane(face=top, offset=3)
    plane = _nouveau(self, names)
    report["p450_decalage_d_un_plan"] = _suit(
        self, plane, {"offset": "Variables.L * 2"}, "offset",
        lambda o: o.Placement.Base.z - 20, 2)
    names.add(plane)
    edge = _at(pad.Shape, 20, 0, 20)
    self.add_datum_plane(mode="edge", edge=edge, face=top, angle=30)
    tilted = _nouveau(self, names)
    report["p450_angle_d_un_plan"] = _suit(
        self, tilted, {"angle": "Variables.L * 5"}, "angle",
        lambda o: self._reference_spec(o)["angle"], 5)
    names = {o.Name for o in self._require_doc().Objects}
    self.add_datum_point(point=[1, 2, 3])
    point = _nouveau(self, names, "PartDesign::Point")
    report["p450_coordonnee_d_un_point"] = _suit(
        self, point, {"point": [1, "2*Variables.L", 3]}, "point.1",
        lambda o: o.Placement.Base.y, 2)
    self.add_text("Ab", top, size=8, depth=1)
    text = _dernier(self)
    report["p450_texte"] = _suit(
        self, text, {"depth": "Variables.L / 4"}, "depth",
        lambda o: 20 - min(f.CenterOfMass.z for f in o.Shape.Faces
                           if 10 < f.CenterOfMass.z < 20
                           and abs(f.normalAt(0, 0).z) > 0.9), 0.25)


def p451_equations_habillage(self, mark, report, etat):
    mark("p451: équations d'un congé, d'une coque, d'un chanfrein de sommet")
    from engine.kernel import dispatch
    pad = _bloc(self, "Habillage piloté")
    front, side = _at(pad.Shape, 20, 0, 20), _at(pad.Shape, 0, 0, 10)
    self.add_fillet(2, edges=[front, side])
    self.set_variable("L", 4)
    plain = _dernier(self)
    self.set_params(plain, {"radius": "Variables.L / 2"})

    def radii(owner):
        return sorted(round(f.Surface.Radius, 5) for f in owner.Shape.Faces
                      if f.Surface.TypeId == "Part::GeomCylinder")
    # Égal au commun au moment où on le donne : il reste à part.
    reply = dispatch(self, "set_params", {"feature": plain, "values": {
        "radii": [{"edge": front, "radius": "Variables.L - 2"}]}})
    owner = self._require_body().Tip
    same = radii(owner)
    self.set_variable("L", 6)
    after = radii(owner)
    exprs = {p["key"]: p.get("expr")
             for p in self.get_params(owner.Name)["params"]}
    report["p451_conge_a_plusieurs_rayons"] = (
        bool(reply.get("ok")) and same == [2, 2] and after == [3, 4]
        and exprs == {"radius": "Variables.L / 2",
                      "radii.e%d.radius" % front: "Variables.L - 2"})
    self.set_params(owner.Name, {"radii.e%d.radius" % front: 2.5})
    fixed = radii(owner)
    report["p451_un_nombre_remplace_l_equation"] = (
        fixed == [2.5, 3] and "expr" not in _entry(
            self, owner.Name, "radii.e%d.radius" % front))
    refused = dispatch(self, "set_params", {"feature": owner.Name, "values": {
        "radius": "Variables.Inconnue"}})
    report["p451_equation_refusee"] = (
        not refused.get("ok") and radii(owner) == [2.5, 3]
        and _entry(self, owner.Name, "radius")["expr"] == "Variables.L / 2")
    # Une valeur impossible : la ligne passe en erreur, puis se reprend.
    self.set_variable("L", 90)
    broken = [e["name"] for e in self.rebuild_errors()["errors"]]
    self.set_variable("L", 6)
    report["p451_erreur_dans_l_arbre"] = (
        owner.Name in broken and radii(owner) == [2.5, 3]
        and not self.rebuild_errors()["errors"])

    pad = _bloc(self, "Coque pilotée")
    faces = pad.Shape.Faces
    top = max(range(6), key=lambda i: faces[i].CenterOfMass.z)
    left = min(range(6), key=lambda i: faces[i].CenterOfMass.x)
    self.add_thickness(faces=[top], thickness=2)
    self.set_variable("L", 2)
    reply = dispatch(self, "set_params", {
        "feature": _dernier(self), "values": {"thicknesses": [
            {"face": left, "thickness": "Variables.L"}]}})
    shell = self._require_body().Tip
    volume = [shell.Shape.Volume]
    self.set_variable("L", 4)
    volume.append(shell.Shape.Volume)
    self.set_params(shell.Name, {"thickness": "Variables.L / 4"})
    self.set_variable("L", 6)
    volume.append(shell.Shape.Volume)

    def left_in(t, own):
        return 40 * 30 * 20 - (40 - t - own) * (30 - 2 * t) * (20 - t)
    report["p451_coque_a_plusieurs_epaisseurs"] = (
        bool(reply.get("ok")) and all(
            abs(v - w) < 1e-3 for v, w in zip(volume, (
                left_in(2, 2), left_in(2, 4), left_in(1.5, 6)))))
    if not report["p451_coque_a_plusieurs_epaisseurs"]:
        print("  coque", reply.get("error"), volume, flush=True)

    _bloc(self, "Sommet piloté")
    self.add_vertex_chamfer([3, 4, 5], point=[40, 30, 20])
    report["p451_chanfrein_de_sommet"] = _suit(
        self, _dernier(self), {"distances": ["Variables.L", 4, 5]},
        "distances.0",
        lambda o: 6 * (24000 - o.Shape.Volume) / 20)


def p452_equations_faces_et_corps(self, mark, report, etat):
    mark("p452: équations de Déplacer la face, d'une nervure, des corps")
    pad = _bloc(self, "Faces pilotées")
    top = max(range(6), key=lambda i: pad.Shape.Faces[i].CenterOfMass.z)
    self.add_move_face([top], distance=3)
    report["p452_deplacer_la_face"] = _suit(
        self, _dernier(self), {"distance": "Variables.L"}, "distance",
        lambda o: o.Shape.BoundBox.ZMax - 20)
    self.add_scale_bodies(about="origin", factor=2)
    body = self._require_body()
    scale = next(o.Name for o in self._body_op_hosts())
    report["p452_echelle"] = _suit(
        self, scale, {"factor": "Variables.L / 2"}, "factor",
        lambda o: body.Shape.BoundBox.XMax / 40, 0.5)
    _bloc(self, "Corps pilotés")
    body = self._require_body()
    self.add_move_bodies(dx=10)
    move = next(o.Name for o in self._body_op_hosts())
    report["p452_deplacer_des_corps"] = _suit(
        self, move, {"dx": "3*Variables.L"}, "dx",
        lambda o: body.Shape.BoundBox.XMin, 3)

    # Une équerre et sa nervure.
    self.new_part("Nervure pilotée")
    sketch = self.sketch_start(plane="XZ")["sketch"]
    points = [(0, 0), (40, 0), (40, 5), (5, 5), (5, 40), (0, 40)]
    for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
        self.sketch_add_line(sketch, x0, y0, x1, y1)
    self.sketch_finish(sketch)
    self.add_pad(20, midplane=True)
    base = self._require_body().Shape.Volume
    sketch = self.sketch_start(plane="XZ")["sketch"]
    self.sketch_add_line(sketch, 30, 5, 5, 30)
    self.sketch_finish(sketch)
    self.add_rib(3, sketch=sketch)
    report["p452_nervure"] = _suit(
        self, _dernier(self), {"thickness": "Variables.L"}, "thickness",
        lambda o: (o.Shape.Volume - base) / 312.5)


def p453_equations_volumes_et_repetitions(self, mark, report, etat):
    mark("p453: équations d'une extrusion, d'une paroi mince, de répétitions")
    self.new_part("Volumes pilotés")
    self.add_rect_sketch(20, 20)
    self.add_pad(10)
    pad = _dernier(self)
    report["p453_depouille_d_une_extrusion"] = _suit(
        self, pad, {"taper": "Variables.L"}, "taper",
        lambda o: abs(math.degrees(math.atan(
            (20 - max(f.BoundBox.XLength for f in o.Shape.Faces
                      if f.CenterOfMass.z > 9.9)) / 20))))
    self.set_params(pad, {"taper": 0})
    self.set_params(pad, {"thin": {"type": "un", "thickness": 2}})
    report["p453_paroi_mince"] = _suit(
        self, pad, {"thinT": "Variables.L / 5"}, "thinT",
        lambda o: (o.Shape.BoundBox.XLength - 20) / 2, 0.2)
    self.new_part("Révolution pilotée")
    sketch = self.sketch_start(plane="XZ")["sketch"]
    self.sketch_add_rectangle(sketch, 5, 0, 10, 4)
    self.sketch_finish(sketch)
    self.add_revolution(90)
    turned = _dernier(self)
    self.set_params(turned, {"angle2": 30})
    whole = self._require_body().Shape.Volume / 120
    report["p453_revolution_deux_angles"] = _suit(
        self, turned, {"angle": "Variables.L * 10",
                       "angle2": "Variables.L * 4"}, "angle2",
        lambda o: o.Shape.Volume / whole / 14, 1)

    from engine.kernel import dispatch
    _bloc(self, "Répétitions pilotées", 100, 60, 5)
    _trou(self, dispatch, 10, 10, 2)

    def holes(o):
        return sorted({(round(f.Surface.Center.x, 4),
                        round(f.Surface.Center.y, 4))
                       for f in o.Shape.Faces
                       if f.Surface.TypeId == "Part::GeomCylinder"})
    self.add_table_pattern([[20, 0, 0], [40, 10, 0]])
    table = _dernier(self)
    report["p453_table"] = _suit(
        self, table, {"offsets": [["Variables.L * 5", 0, 0], [40, 10, 0]]},
        "offsets.0.0", lambda o: holes(o)[1][0] - 10, 5)
    self.set_params(table, {"offsets": [[20, 0, 0]]})
    self.delete_feature(table)
    top = max(range(len(self._require_body().Tip.Shape.Faces)), key=lambda i:
              self._require_body().Tip.Shape.Faces[i].CenterOfMass.z)
    self.add_fill_pattern(top, 20, margin=2, layout="square")
    fill = _dernier(self)
    report["p453_remplissage"] = _suit(
        self, fill, {"spacing": "Variables.L * 3"}, "spacing",
        lambda o: min(b[1] - a[1] for a, b in zip(holes(o), holes(o)[1:])
                      if a[0] == b[0]), 3)
    self.delete_feature(fill)
    edge = _at(self._require_body().Tip.Shape, 50, 0, 5)
    self.add_curve_pattern(3, edges=[edge], spacing=15)
    curve = _dernier(self)
    report["p453_courbe"] = _suit(
        self, curve, {"spacing": "Variables.L * 3"}, "spacing",
        lambda o: holes(o)[1][0] - holes(o)[0][0], 3)
    self.set_params(curve, {"count": "Variables.L / 1.5"})
    self.set_variable("L", 5)
    report["p453_un_nombre_entier"] = (  # 5 / 1,5 = 3,3
        len(holes(self._require_body().Tip)) == 3)


def p454_configurations_partout(self, mark, report, etat):
    mark("p454: chaque réglage a sa valeur par configuration")
    pad = _bloc(self, "Tout configuré")
    front, side = _at(pad.Shape, 20, 0, 20), _at(pad.Shape, 0, 0, 10)
    names = {o.Name for o in self._require_doc().Objects}
    self.add_datum_plane(base="XY", offset=30)
    plane = _nouveau(self, names)
    self.add_fillet(2, edges=[front, side],
                    radii=[{"edge": front, "radius": 3}])
    fillet = _dernier(self)
    self.add_vertex_chamfer([3, 3, 3], point=[40, 30, 20])
    corner = _dernier(self)
    self.add_configuration("A")
    self.add_configuration("B")
    doc = self._require_doc()

    def state():
        return (round(doc.getObject(plane).Placement.Base.z, 6),
                sorted(round(f.Surface.Radius, 5)
                       for f in doc.getObject(fillet).Shape.Faces
                       if f.Surface.TypeId == "Part::GeomCylinder"),
                self._settings(doc.getObject(corner))[2]["distances.1"],
                bool(self._is_disabled(doc.getObject(corner))))
    first = state()
    self.set_params(plane, {"offset": 50})
    self.set_params(fillet, {"radius": 1, "radii": [
        {"edge": front, "radius": 4}, {"edge": side, "radius": 5}]})
    self.set_params(corner, {"distances": [3, 6, 3]})
    second = state()
    self.activate_configuration("A")
    back = state()
    self.activate_configuration("B")
    again = state()
    report["p454_configurations"] = (
        first == (30, [2, 3], 3, False) and second == (50, [4, 5], 6, False)
        and back == first and again == second
        and not self.rebuild_errors()["errors"])
    if not report["p454_configurations"]:
        print("  ", first, second, back, again,
              self.rebuild_errors()["errors"], flush=True)
    table = self.configuration_table()
    rows = {row["key"]: row["values"] for row in table["rows"]}
    report["p454_tableau"] = (
        rows.get("set:%s.offset" % plane) == {"A": 30, "B": 50}
        and rows.get("set:%s.radii.e%d.radius" % (fillet, side))
        == {"A": 2, "B": 5}
        and "prop:%s.length" % plane not in rows
        and "set:%s.angle" % plane not in rows)
    if not report["p454_tableau"]:
        print("  ", rows, flush=True)
    self.set_configuration_values({
        "A": {"set:%s.distances.0" % corner: 7},
        "B": {"set:%s.offset" % plane: 60}})
    report["p454_tableau_modifie"] = (
        state()[0] == 60
        and self._config_data()["configs"]["A"][
            "set:%s.distances.0" % corner] == 7)
    # Désactivée dans A : sa valeur l'attend, elle ne se perd pas.
    self.activate_configuration("A")
    self.set_suppressed([corner])
    self.activate_configuration("B")
    alive = state()
    self.activate_configuration("A")
    self.activate_configuration("B")
    self.activate_configuration("A")
    self.set_suppressed([corner], False)
    woken = state()
    report["p454_fonction_desactivee"] = (
        alive[2:] == (6, False) and woken[2:] == (3, False)
        and self._settings(doc.getObject(corner))[2]["distances.0"] == 7)
    if not report["p454_fonction_desactivee"]:
        print("  ", alive, woken, self._settings(
            doc.getObject(corner))[2], flush=True)


def p455_equations_dans_l_historique(self, mark, report, etat):
    mark("p455: équations gardées : fichier, annuler, arêtes renumérotées")
    import os
    import tempfile
    from engine.kernel import dispatch
    pad = _bloc(self, "Historique piloté")
    front, side = _at(pad.Shape, 20, 0, 20), _at(pad.Shape, 0, 0, 10)
    self.add_fillet(1, edges=[front, side],
                    radii=[{"edge": front, "radius": 3}])
    fillet = _dernier(self)
    self.set_variable("L", 4)
    dispatch(self, "set_params", {"feature": fillet, "values": {
        "radii.e%d.radius" % front: "Variables.L"}})
    doc = self._require_doc()

    def radii():
        return sorted(round(f.Surface.Radius, 5)
                      for f in self._require_doc().getObject(
                          fillet).Shape.Faces
                      if f.Surface.TypeId == "Part::GeomCylinder")
    dispatch(self, "set_variable", {"name": "L", "value": 6})
    changed = radii()
    self.undo()
    undone = radii()
    self.redo()
    report["p455_annuler_retablir"] = (
        changed == [1, 6] and undone == [1, 4] and radii() == [1, 6])
    # Un trou percé avant le congé : ses arêtes changent de numéro.
    self.set_tip(pad.Name)
    _trou(self, dispatch, 30, 20, 3)
    self.tip_to_end()
    owner = doc.getObject(fillet)
    moved = [p["key"] for p in self.get_params(fillet)["params"]
             if "expr" in p]
    base = self._frozen_steps(owner)[0][0].BaseFeature.Shape
    dispatch(self, "set_variable", {"name": "L", "value": 5})
    seen = radii()
    report["p455_aretes_renumerotees"] = (
        moved == ["radii.e%d.radius" % _at(base, 20, 0, 20)]
        and seen == [1, 3, 5])
    if not report["p455_aretes_renumerotees"]:
        print("  ", moved, front, _at(base, 20, 0, 20), seen, flush=True)
    path = os.path.join(tempfile.mkdtemp(dir=os.path.expanduser("~")),
                        "pilote.FCStd")
    self.save_part(path)
    self.open_part(path)
    self.set_variable("L", 2)
    report["p455_fichier"] = radii() == [1, 2, 3]


def p456_configurations_et_fonction_ajoutee(self, mark, report, etat):
    mark("p456: tableau des configurations, fonction ajoutée après elles")
    from engine.kernel import dispatch
    pad = _bloc(self, "Fonction ajoutée")
    self.add_configuration("A")
    self.add_configuration("B")
    self.add_chamfer(2, edges=[_at(pad.Shape, 0, 0, 10)])
    chamfer = _dernier(self)
    key = "prop:%s.size" % chamfer

    def size():
        return self._require_doc().getObject(chamfer).Size.Value

    def row():
        return next(r["values"] for r in self.configuration_table()["rows"]
                    if r["key"] == key)
    # A n'a rien relevé du chanfrein : il y vaut ce qu'il vaut ici.
    shown = row()
    reply = dispatch(self, "set_configuration_values",
                     {"values": {"A": {key: 5}}})
    kept = size()
    self.activate_configuration("A")
    first = size()
    self.activate_configuration("B")
    report["p456_fonction_ajoutee"] = (
        shown == {"A": 2, "B": 2} and reply["ok"]
        and [kept, first, size()] == [2, 5, 2] and row() == {"A": 5, "B": 2})
    if not report["p456_fonction_ajoutee"]:
        print("  ", shown, reply.get("error"), kept, first, size(), row(),
              flush=True)


def p457_equations_mal_ecrites(self, mark, report, etat):
    mark("p457: équations : noms réservés, messages, signe égal ; liant "
         "caché")
    from engine.kernel import dispatch
    pad = _bloc(self, "Équations mal écrites")
    self.set_variable("L", 12)

    def ask(text):
        return dispatch(self, "set_params", {
            "feature": pad.Name, "values": {"length": text}})
    refused = [dispatch(self, "set_variable", {"name": n, "value": 3})
               for n in ("H", "e", "mm")]
    names = [v["name"] for v in self.list_variables()["variables"]]
    report["p457_noms_reserves"] = (
        all("unité" in r.get("error", "") for r in refused)
        and names == ["L"])
    wanted = {"L": "Variables.Largeur", "Variables.X": "« X »",
              "Variables.L*": "mal écrite", "Variables.L + 2 mm": "unités"}
    got = {text: ask(text).get("error", "") for text in wanted}
    report["p457_messages"] = all(
        part in got[text] and "Property" not in got[text]
        for text, part in wanted.items())
    if not report["p457_messages"]:
        print("  ", got, flush=True)
    report["p457_signe_egal"] = (
        ask("=Variables.L")["ok"]
        and abs(self._doc.getObject(pad.Name).Length.Value - 12) < 1e-9)
    # Une trajectoire en hélice : son liant caché reste hors de l'arbre.
    self.new_part("Ressort")
    spine = self.curve_helix(pitch=5, height=10, radius=15)[
        "surfaces"][-1]["name"]
    tree = self.add_sweep(spine=spine, diameter=2)
    report["p457_liant_cache"] = [
        f["type_key"] for f in tree["features"]] == ["sweep"]
