"""Selftest : coque à plusieurs épaisseurs (engine/multishell.py)."""

import math
import os
import tempfile


def _face(shape, *point):
    """La face plane ou courbe qui passe par ``point`` (base 0)."""
    import FreeCAD
    import Part
    spot = Part.Vertex(FreeCAD.Vector(*point))
    return min(range(len(shape.Faces)),
               key=lambda i: shape.Faces[i].distToShape(spot)[0])


def _outils(self):
    """``(essai, pointe, volume juste ?, pièce saine ?, lignes)``."""
    from engine.kernel import dispatch

    def run(name, /, **params):
        return dispatch(self, name, params)

    def tip():
        return self._require_body().Tip

    def close(wanted):
        return abs(self._require_body().Shape.Volume - wanted) < 1e-2

    def clean():
        shape = self._require_body().Shape
        return (shape.isValid() and len(shape.Solids) == 1
                and not self.rebuild_errors()["errors"])

    def lines():
        return self.get_tree()["features"]
    return run, tip, close, clean, lines


def _profil(self, name, points, height):
    self.new_part(name)
    sketch = self.sketch_start(plane="XY")["sketch"]
    for a, b in zip(points, points[1:] + points[:1]):
        self.sketch_add_line(sketch, *a, *b)
    self.sketch_finish(sketch)
    self.add_pad(height)
    return self._require_body().Tip


def _bloc(self, name, x=60, y=40, z=30):
    return _profil(self, name, [(0, 0), (x, 0), (x, y), (0, y)], z)


def _parois(*items):
    return [{"face": face, "thickness": value} for face, value in items]


def p340_coque_plusieurs_epaisseurs(self, mark, report, etat):
    mark("p340: une coque à plusieurs épaisseurs")
    run, tip, close, clean, lines = _outils(self)

    # Fond de 6, un côté de 4, le reste de 2 ; une seule ligne d'arbre.
    pad = _bloc(self, "Boîte")
    top, floor, left = (_face(pad.Shape, *p) for p in (
        (30, 20, 30), (30, 20, 0), (0, 20, 15)))
    made = run("add_thickness", faces=[top], thickness=2,
               thicknesses=_parois((floor, 6), (left, 4)))
    row = lines()[-1]
    report["p340_boite"] = (
        bool(made.get("ok")) and close(72000 - 54 * 36 * 24) and clean())
    report["p340_une_ligne_de_coque"] = (
        len(lines()) == 2 and row["type_key"] == "thickness"
        and "combine" not in row
        and row["shell"] == {
            "outward": False, "thickness": 2.0, "faces": [top],
            "thicknesses": _parois((floor, 6.0), (left, 4.0))})

    # Vers l'extérieur, et une face plus mince que les autres.
    def boite(name, thickness, outward, wanted, *own):
        shape = _bloc(self, name).Shape
        reply = run("add_thickness", faces=[_face(shape, 30, 20, 30)],
                    thickness=thickness, outward=outward,
                    thicknesses=_parois(*((_face(shape, *p), e)
                                          for p, e in own)))
        return bool(reply.get("ok")) and close(wanted) and clean()
    report["p340_vers_l_exterieur"] = boite(
        "Dehors", 2, True, 66 * 44 * 36 - 72000,
        ((30, 20, 0), 6), ((0, 20, 15), 4))
    report["p340_plus_mince"] = (
        boite("Fond mince", 3, False, 72000 - 54 * 34 * 29,
              ((30, 20, 0), 1))
        and boite("Fond mince dehors", 3, True, 66 * 46 * 31 - 72000,
                  ((30, 20, 0), 1)))
    report["p340_mince_et_epais"] = boite(
        "Mince et épais", 3, False, 72000 - (60 - 5 - 3) * 34 * 29,
        ((30, 20, 0), 1), ((0, 20, 15), 5))

    # Un angle rentrant entre deux faces épaisses.
    points = [(0, 0), (60, 0), (60, 20), (20, 20), (20, 50), (0, 50)]
    shape = _profil(self, "Équerre", points, 30).Shape
    made = run("add_thickness", faces=[_face(shape, 10, 10, 30)],
               thickness=2, thicknesses=_parois(
                   (_face(shape, 20, 35, 15), 5),
                   (_face(shape, 40, 20, 15), 3),
                   (_face(shape, 10, 10, 0), 4)))
    report["p340_angle_rentrant"] = (
        bool(made.get("ok")) and clean()
        and close(54000 - (56 * 15 + 13 * 31) * 26))

    # Des parois en dépouille : la dalle du fond suit leur pente.
    self.new_part("Dépouille")
    sketch = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_rectangle(sketch, -20, -20, 20, 20)
    self.sketch_finish(sketch)
    self.add_pad(30, taper=5)
    shape = tip().Shape
    wide = max(shape.Faces, key=lambda f: f.CenterOfMass.z)
    slope = (wide.BoundBox.XMax - 20) / 30
    full = shape.Volume

    def hollow(low, wall):
        def half(z):
            return 20 + slope * z - wall * math.sqrt(1 + slope * slope)
        return (half(30) ** 3 - half(low) ** 3) * 4 / (3 * slope)
    made = run("add_thickness", faces=[_face(shape, 0, 0, 30)],
               thickness=2, thicknesses=_parois((_face(shape, 0, 0, 0), 6)))
    report["p340_depouille"] = (
        bool(made.get("ok")) and abs(slope) > 0.05 and clean()
        and close(full - hollow(6, 2)))

    # Des faces qui se suivent sans angle vont ensemble ; le trou aussi.
    pad = _bloc(self, "Coins ronds")
    posts = [i for i, e in enumerate(pad.Shape.Edges)
             if abs(e.BoundBox.ZLength - 30) < 1e-6]
    self.add_fillet(radius=5, edges=posts)
    shape = tip().Shape
    full = shape.Volume
    side, front, up = (_face(shape, *p) for p in (
        (0, 20, 15), (30, 0, 15), (30, 20, 30)))
    clash = run("add_thickness", faces=[up], thickness=2,
                thicknesses=_parois((side, 4), (front, 3)))
    made = run("add_thickness", faces=[up], thickness=2,
               thicknesses=_parois((side, 4)))
    report["p340_faces_tangentes"] = (
        "sans angle" in str(clash.get("error")) and bool(made.get("ok"))
        and clean() and close(
            full - (52 * 32 - (4 - math.pi) * 1) * 28))
    self.new_part("Percée")
    sketch = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_rectangle(sketch, 0, 0, 60, 40)
    self.sketch_add_circle(sketch, 30, 20, 5)
    self.sketch_finish(sketch)
    self.add_pad(30)
    shape = tip().Shape
    made = run("add_thickness", faces=[_face(shape, 5, 5, 30)],
               thickness=2, thicknesses=_parois(
                   (_face(shape, 5, 5, 0), 6), (_face(shape, 35, 20, 15), 4)))
    report["p340_fut_epais"] = (
        bool(made.get("ok")) and clean() and close(
            (2400 - math.pi * 25) * 30 - (56 * 36 - math.pi * 81) * 24))


def p341_coque_plusieurs_epaisseurs_reeditee(self, mark, report, etat):
    mark("p341: rééditer une coque à plusieurs épaisseurs")
    run, tip, close, clean, lines = _outils(self)
    pad = _bloc(self, "Rééditée")
    top, floor, left, right = (_face(pad.Shape, *p) for p in (
        (30, 20, 30), (30, 20, 0), (0, 20, 15), (60, 20, 15)))

    # Une coque ordinaire reçoit une épaisseur : même nom, même rang.
    self.add_thickness(faces=[top], thickness=2)
    self.rename(tip().Name, "Ma coque")
    run("set_params", feature=tip().Name, values={
        "thicknesses": _parois((floor, 6))})
    row = lines()[-1]
    report["p341_depuis_une_coque_ordinaire"] = (
        len(lines()) == 2 and row["label"] == "Ma coque"
        and row["shell"]["thicknesses"] == _parois((floor, 6.0))
        and close(72000 - 56 * 36 * 24) and clean())

    name = row["name"]

    def put(wanted, **values):
        reply = run("set_params", feature=name, values=values)
        return bool(reply.get("ok")) and close(wanted) and clean()
    common = put(72000 - 54 * 34 * 24, thickness=3)
    own = put(72000 - 55 * 34 * 29, thicknesses=_parois((left, 2), (floor, 1)))
    out = put(65 * 46 * 31 - 72000, outward=True)
    back = put(72000 - 55 * 34 * 29, outward=False)
    opened = put(72000 - 58 * 34 * 29, faces=[top, right])
    report["p341_reedition"] = common and own and out and back and opened
    # Une face qui s'ouvre perd son épaisseur ; sans aucune, tout est commun.
    gone = put(72000 - 57 * 34 * 29, faces=[top, left])
    plain = put(72000 - 57 * 34 * 27, thicknesses=[])
    again = put(72000 - 57 * 34 * 25, thicknesses=_parois((floor, 5)))
    report["p341_ouvrir_et_revenir"] = gone and plain and again

    # Refus clairs, pièce intacte.
    before = 72000 - 57 * 34 * 25
    thick = run("set_params", feature=name, values={
        "thicknesses": _parois((floor, 40))})
    text = run("set_params", feature=name, values={
        "thicknesses": [{"face": floor, "thickness": "2*H"}]})
    both = run("set_params", feature=name, values={
        "thicknesses": _parois((top, 4))})
    report["p341_refus"] = (
        not thick.get("ok") and "équation" in str(text.get("error"))
        and "face ouverte" in str(both.get("error"))
        and close(before) and clean())
    self.undo()
    undone = close(72000 - 57 * 34 * 27) and clean()
    self.redo()
    report["p341_annuler_retablir"] = undone and close(before) and clean()

    # L'aperçu ne laisse rien ; supprimée, elle ne laisse rien non plus.
    count = len(self._doc.Objects)
    seen = run("preview", op="set_params", params={
        "feature": name, "values": {"thickness": 4}})
    report["p341_apercu"] = (
        bool(seen.get("ok")) and len(self._doc.Objects) == count
        and close(before) and clean())
    self.delete_feature(name)
    left_over = [o.Name for o in self._doc.Objects
                 if o.Name.startswith(("Shell", "MultiShell", "Boolean",
                                       "FilletBody"))]
    report["p341_supprimee_sans_reste"] = (
        not left_over and close(72000) and clean())


def p342_coque_plusieurs_epaisseurs_suit(self, mark, report, etat):
    mark("p342: la coque à plusieurs épaisseurs suit la pièce")
    run, tip, close, clean, lines = _outils(self)

    # Cotes changées : la boîte, puis un angle rentrant.
    pad = _bloc(self, "Suivie")
    top, floor, left = (_face(pad.Shape, *p) for p in (
        (30, 20, 30), (30, 20, 0), (0, 20, 15)))
    self.add_thickness(faces=[top], thickness=2,
                       thicknesses=_parois((floor, 6), (left, 4)))
    name = tip().Name
    run("set_params", feature=pad.Name, values={"length": 45})
    report["p342_hauteur"] = close(108000 - 54 * 36 * 39) and clean()
    points = [(0, 0), (60, 0), (60, 20), (20, 20), (20, 50), (0, 50)]
    corner = _profil(self, "Équerre suivie", points, 30)
    shape = corner.Shape
    self.add_thickness(
        faces=[_face(shape, 10, 10, 30)], thickness=2, thicknesses=_parois(
            (_face(shape, 20, 35, 15), 5), (_face(shape, 40, 20, 15), 3)))
    run("set_params", feature=corner.Name, values={"length": 50})
    report["p342_hauteur_angle_rentrant"] = (
        close(90000 - (56 * 15 + 13 * 31) * 48) and clean())

    # Un trou posé avant elle, puis supprimé.
    pad = _bloc(self, "Trou avant")
    self.add_thickness(faces=[top], thickness=2,
                       thicknesses=_parois((floor, 6), (left, 4)))
    name = tip().Name
    whole = 72000 - 54 * 36 * 24
    self.set_tip(pad.Name)
    sketch = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_circle(sketch, 30, 20, 5)
    self.sketch_finish(sketch)
    run("add_pocket", through=True, reversed=True, sketch=sketch)
    hole = tip().Name
    self.tip_to_end()
    ring = (54 * 36 - math.pi * 49) * 24
    drilled = close((2400 - math.pi * 25) * 30 - ring) and clean()
    self.delete_feature(hole)
    report["p342_trou_avant"] = drilled and close(whole) and clean()

    # Désactivée puis rendue ; la barre avant puis après elle.
    self.set_suppressed([name], True)
    off = close(72000)
    self.set_suppressed([name], False)
    on = close(whole) and clean()
    self.set_tip(pad.Name)
    under = close(72000)
    self.tip_to_end()
    report["p342_desactiver_et_barre"] = (
        off and on and under and close(whole) and clean())

    # Le côté épais disparaît, puis revient ; de même la face ouverte.
    def rogner(*box):
        self.set_tip(pad.Name)
        cut = self.sketch_start(plane="XY")["sketch"]
        self.sketch_add_rectangle(cut, *box)
        self.sketch_finish(cut)
        run("add_pocket", through=True, reversed=True, sketch=cut)
        made = tip().Name
        self.tip_to_end()
        return made
    cut = rogner(-5, -5, 10, 45)
    row = next(f for f in lines() if f["name"] == name)
    lost = (close(60000 - 46 * 36 * 24)
            and [t["thickness"] for t in row["shell"]["thicknesses"]]
            == [6.0])
    self.delete_feature(cut)
    report["p342_face_perdue_puis_rendue"] = (
        lost and close(whole) and clean())

    # Un corps déplacé avant elle.
    self.set_tip(pad.Name)
    run("add_move_bodies", bodies=[self._require_body().Name], dx=10)
    self.tip_to_end()
    report["p342_corps_deplace"] = (
        close(whole) and clean()
        and abs(self._require_body().Shape.BoundBox.XMin - 10) < 1e-6)

    # Enregistrée, rouverte : elle suit et se réédite encore.
    _bloc(self, "Rouverte")
    self.add_thickness(faces=[top], thickness=2,
                       thicknesses=_parois((floor, 6)))
    name = tip().Name
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "coque.FCStd")
        self.save_part(path)
        self.open_part(path)
        same = close(72000 - 56 * 36 * 24) and clean()
        run("set_params", feature=lines()[0]["name"],
            values={"length": 50})
        taller = close(120000 - 56 * 36 * 44) and clean()
        run("set_params", feature=name, values={"thickness": 3})
        report["p342_rouverte"] = (
            same and taller and close(120000 - 54 * 34 * 44) and clean())


def p470_coque_fermee(self, mark, report, etat):
    mark("p470: une coque fermée, sans ouverture")
    run, tip, close, clean, lines = _outils(self)

    # Une boîte pleine, un vide enfermé ; une seule ligne d'arbre.
    pad = _bloc(self, "Fermée")
    made = run("add_thickness", thickness=2, closed=True)
    row = lines()[-1]
    solid = self._require_body().Shape
    report["p470_boite"] = (
        bool(made.get("ok")) and close(72000 - 56 * 36 * 26) and clean()
        and len(solid.Shells) == 2)
    report["p470_une_ligne_de_coque"] = (
        len(lines()) == 2 and row["type_key"] == "thickness"
        and row["shell"] == {"closed": True, "outward": False,
                             "thickness": 2.0, "faces": [],
                             "thicknesses": []})

    # Vers l'extérieur ; des épaisseurs par face ; les deux.
    floor, left = (_face(pad.Shape, *p) for p in ((30, 20, 0), (0, 20, 15)))

    def boite(name, wanted, **params):
        _bloc(self, name)
        reply = run("add_thickness", closed=True, **params)
        return bool(reply.get("ok")) and close(wanted) and clean()
    report["p470_vers_l_exterieur"] = boite(
        "Fermée dehors", 64 * 44 * 34 - 72000, thickness=2, outward=True)
    report["p470_epaisseurs_par_face"] = (
        boite("Fermée, fond épais", 72000 - 54 * 36 * 22, thickness=2,
              thicknesses=_parois((floor, 6), (left, 4)))
        and boite("Fermée dehors, fond épais", 66 * 44 * 38 - 72000,
                  thickness=2, outward=True,
                  thicknesses=_parois((floor, 6), (left, 4)))
        and boite("Fermée, fond mince", 72000 - 54 * 34 * 26, thickness=3,
                  thicknesses=_parois((floor, 1))))

    # Un cylindre, une équerre, une pièce percée.
    def ronde(name, *circles):
        self.new_part(name)
        sketch = self.sketch_start(plane="XY")["sketch"]
        for circle in circles:
            self.sketch_add_circle(sketch, *circle)
        self.sketch_finish(sketch)
        self.add_pad(30)
    ronde("Cylindre fermé", (0, 0, 10))
    run("add_thickness", thickness=2, closed=True)
    round_ok = close(math.pi * (100 * 30 - 64 * 26)) and clean()
    ronde("Tube fermé", (0, 0, 20), (0, 0, 8))
    run("add_thickness", thickness=2, closed=True)
    tube = (close(math.pi * ((400 - 64) * 30 - (324 - 100) * 26))
            and clean())
    points = [(0, 0), (60, 0), (60, 20), (20, 20), (20, 50), (0, 50)]
    _profil(self, "Équerre fermée", points, 30)
    run("add_thickness", thickness=2, closed=True)
    report["p470_autres_formes"] = (
        round_ok and tube and clean()
        and close(54000 - (56 * 16 + 16 * 30) * 26))

    # Refus : trop épaisse (le modeleur l'accepte dans un cylindre), un des
    # deux vides oublié (de même), une face à ouvrir donnée avec « fermée ».
    ronde("Cylindre trop épais", (0, 0, 10))
    thick = run("add_thickness", thickness=11, closed=True)
    intact = close(math.pi * 3000) and clean()
    waist = [(0, 0), (40, 0), (40, 13), (60, 13), (60, 0), (100, 0),
             (100, 30), (60, 30), (60, 16), (40, 16), (40, 30), (0, 30)]
    shape = _profil(self, "Haltère", waist, 20).Shape
    full = shape.Volume
    two = run("add_thickness", thickness=2, closed=True)
    intact = intact and close(full) and clean()
    one = run("add_thickness", thickness=1, closed=True)
    waist_ok = bool(one.get("ok")) and close(
        full - (2 * 38 * 28 + 22 * 1) * 18) and clean()
    both = run("add_thickness", thickness=1, closed=True, faces=[0])
    report["p470_refus"] = (
        not thick.get("ok") and not two.get("ok") and intact and waist_ok
        and "aucune face" in str(both.get("error")))


def p471_coque_fermee_reeditee_et_suivie(self, mark, report, etat):
    mark("p471: rééditer une coque fermée, et la pièce avant elle")
    run, tip, close, clean, lines = _outils(self)
    pad = _bloc(self, "Fermée rééditée")
    top, floor = (_face(pad.Shape, *p) for p in ((30, 20, 30), (30, 20, 0)))

    # Une coque ordinaire se ferme, s'ouvre, se referme.
    self.add_thickness(faces=[top], thickness=2)

    def put(wanted, **values):
        shell = next(f for f in lines() if f["type_key"] == "thickness")
        reply = run("set_params", feature=shell["name"], values=values)
        return bool(reply.get("ok")) and close(wanted) and clean()
    shut = put(72000 - 56 * 36 * 26, closed=True)
    marked = lines()[-1]["shell"].get("closed") is True
    name = lines()[-1]["name"]
    thicker = put(72000 - 54 * 34 * 24, thickness=3)
    out = put(66 * 46 * 36 - 72000, outward=True)
    back = put(72000 - 54 * 34 * 24, outward=False)
    opened = put(72000 - 54 * 34 * 27, faces=[top])
    unmarked = "closed" not in lines()[-1]["shell"]
    again = put(72000 - 54 * 34 * 24, closed=True)
    report["p471_fermer_et_ouvrir"] = (
        shut and marked and thicker and out and back and opened and unmarked
        and again and len(lines()) == 2)
    nothing = run("set_params", feature=name, values={"closed": False})
    thick = run("set_params", feature=name, values={"thickness": 40})
    report["p471_refus"] = (
        "au moins une face" in str(nothing.get("error"))
        and not thick.get("ok") and close(72000 - 54 * 34 * 24) and clean())
    self.undo()
    undone = close(72000 - 54 * 34 * 27) and clean()
    self.redo()
    report["p471_annuler_retablir"] = (
        undone and close(72000 - 54 * 34 * 24) and clean())

    # Une équation pilote l'épaisseur, fermée ou pas.
    run("set_variable", name="Paroi", value=4)
    driven = put(72000 - 52 * 32 * 22, thickness="Variables.Paroi")
    run("set_variable", name="Paroi", value=5)
    moved = close(72000 - 50 * 30 * 20) and clean()
    shown = next((p.get("expr") for p in run(
        "get_params", feature=name)["result"]["params"]
        if p["key"] == "thickness"), None)
    report["p471_equation"] = (driven and moved
                               and shown == "Variables.Paroi")
    put(72000 - 56 * 36 * 26, thickness=2)
    count = len(self._doc.Objects)
    seen = run("preview", op="set_params", params={
        "feature": name, "values": {"thickness": 4}})
    report["p471_apercu"] = (
        bool(seen.get("ok")) and len(self._doc.Objects) == count
        and close(72000 - 56 * 36 * 26) and clean())

    # La pièce change avant elle : une cote, un trou posé puis supprimé.
    run("set_params", feature=pad.Name, values={"length": 45})
    tall = close(108000 - 56 * 36 * 41) and clean()
    run("set_tip", feature=pad.Name)
    sketch = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_circle(sketch, 30, 20, 5)
    self.sketch_finish(sketch)
    run("add_pocket", through=True, reversed=True, sketch=sketch)
    hole = tip().Name
    run("tip_to_end")
    drilled = close((2400 - math.pi * 25) * 45
                    - (56 * 36 - math.pi * 49) * 41) and clean()
    run("delete_feature", feature=hole)
    whole = 108000 - 56 * 36 * 41
    report["p471_piece_changee"] = (
        tall and drilled and close(whole) and clean())
    # Trop mince pour ses parois : elle le dit, puis revient.
    run("set_params", feature=pad.Name, values={"length": 3})
    said = bool(self.rebuild_errors()["errors"]) or not close(3 * 2400)
    run("set_params", feature=pad.Name, values={"length": 45})
    report["p471_trop_mince"] = said and close(whole) and clean()

    # Désactivée, rendue ; déplacée ; enregistrée, rouverte.
    self.set_suppressed([name], True)
    off = close(108000)
    self.set_suppressed([name], False)
    on = close(whole) and clean()
    run("set_tip", feature=pad.Name)
    run("add_move_bodies", bodies=[self._require_body().Name], dx=10)
    run("tip_to_end")
    shape = self._require_body().Shape
    slid = (close(whole) and clean() and abs(shape.BoundBox.XMin - 10) < 1e-6)
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "fermee.FCStd")
        self.save_part(path)
        self.open_part(path)
        same = close(whole) and clean()
        run("set_params", feature=lines()[0]["name"], values={"length": 30})
        lower = close(72000 - 56 * 36 * 26) and clean()
        opened = put(72000 - 56 * 36 * 24, thicknesses=_parois((floor, 4)))
    report["p471_desactiver_deplacer_rouvrir"] = (
        off and on and slid and same and lower and opened)

    # Supprimée, elle ne laisse rien.
    self.delete_feature(name)
    left_over = [o.Name for o in self._doc.Objects
                 if o.Name.startswith(("Shell", "MultiShell", "Boolean",
                                       "FilletBody"))]
    report["p471_supprimee_sans_reste"] = (
        not left_over and close(72000) and clean())

    # Une coque ordinaire pilotée se ferme en gardant son équation.
    self.add_thickness(faces=[top], thickness=2)
    put(72000 - 50 * 30 * 25, thickness="Variables.Paroi")
    kept = put(72000 - 50 * 30 * 20, closed=True)
    run("set_variable", name="Paroi", value=4)
    report["p471_fermee_garde_son_equation"] = (
        kept and close(72000 - 52 * 32 * 22) and clean())
