"""Selftest : congé à plusieurs rayons (engine/multifillet.py)."""

import math
import os
import tempfile

#: Section enlevée par un arrondi de rayon 1 à un angle droit.
_COIN = 1 - math.pi / 4


def _at(shape, *point):
    """L'arête qui passe par ``point`` (base 0)."""
    import FreeCAD
    import Part
    spot = Part.Vertex(FreeCAD.Vector(*point))
    return min(range(len(shape.Edges)),
               key=lambda i: shape.Edges[i].distToShape(spot)[0])


def _bloc(self, name, x=40, y=30, z=20):
    self.new_part(name)
    sketch = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_rectangle(sketch, 0, 0, x, y)
    self.sketch_finish(sketch)
    self.add_pad(z)
    return self._require_body().Tip


def _line(tree, name):
    return next(f for f in tree["features"] if f["name"] == name)


def _trou(self, dispatch, x, y, r):
    sketch = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_circle(sketch, x, y, r)
    self.sketch_finish(sketch)
    return dispatch(self, "add_pocket", {
        "through": True, "reversed": True, "sketch": sketch})


def p205_conge_plusieurs_rayons(self, mark, report, etat):
    mark("p205: un congé à plusieurs rayons")
    from engine.kernel import dispatch

    def tip():
        return self._require_body().Tip

    def volume():
        return self._require_body().Shape.Volume

    def close(value, wanted):
        return abs(value - wanted) < 1e-3

    def clean():
        return (self._require_body().Shape.isValid()
                and not self.rebuild_errors()["errors"])

    # Un coin à trois rayons, d'un seul calcul ; une seule ligne d'arbre.
    pad = _bloc(self, "Trois rayons")
    top, side, post = (_at(pad.Shape, *p) for p in
                       ((20, 0, 20), (0, 15, 20), (0, 0, 10)))
    reply = dispatch(self, "add_fillet", {
        "radius": 5, "edges": [top, side, post],
        "radii": [{"edge": side, "radius": 3}, {"edge": post, "radius": 2}]})
    tree = self.get_tree()
    owner = tip()
    line = _line(tree, owner.Name)
    kinds = {round(f.Surface.Radius, 3) for f in owner.Shape.Faces
             if f.Surface.TypeId == "Part::GeomCylinder"}
    report["p205_coin_a_trois_rayons"] = (
        bool(reply.get("ok")) and kinds == {5.0, 3.0, 2.0} and clean())
    report["p205_une_ligne_de_conge"] = (
        len(tree["features"]) == 2 and line["type_key"] == "fillet"
        and line["dressup"] == {"edges": sorted([top, side, post])}
        and line["multi_fillet"] == {"radius": 5.0, "radii": sorted(
            [{"edge": side, "radius": 3.0}, {"edge": post, "radius": 2.0}],
            key=lambda r: r["edge"])}
        and "combine" not in line and not self.rebuild_errors()["errors"])

    # La réédition : le rayon commun, un rayon à soi, une arête en moins.
    name = owner.Name
    self.set_params(name, {"edges": [top, post]})
    kept = _line(self.get_tree(), name)["multi_fillet"]["radii"]
    self.set_params(name, {"radius": 4, "radii": [
        {"edge": post, "radius": 6}]})
    kinds = {round(f.Surface.Radius, 3) for f in tip().Shape.Faces
             if f.Surface.TypeId == "Part::GeomCylinder"}
    report["p205_reedition"] = (
        kept == [{"edge": post, "radius": 2.0}] and kinds == {4.0, 6.0}
        and clean())
    before = volume()
    refused = dispatch(self, "set_params", {
        "feature": name, "values": {"radius": 60}})
    report["p205_trop_grand_refuse"] = (
        not refused.get("ok") and close(volume(), before) and clean())
    self.undo()
    self.redo()
    report["p205_annuler_retablir"] = close(volume(), before) and clean()

    # Un angle rentrant ajoute de la matière, un saillant en retire.
    self.new_part("Rentrant et saillant")
    sketch = self.sketch_start(plane="XZ")["sketch"]
    points = [(0, 0), (40, 0), (40, 20), (15, 20), (15, 45), (0, 45)]
    for a, b in zip(points, points[1:] + points[:1]):
        self.sketch_add_line(sketch, *a, *b)
    self.sketch_finish(sketch)
    self.add_pad(30)
    shape = tip().Shape
    y = shape.CenterOfMass.y
    inner, outer = _at(shape, 15, y, 20), _at(shape, 15, y, 45)
    plain = volume()
    made = dispatch(self, "add_fillet", {
        "radius": 6, "edges": [inner, outer],
        "radii": [{"edge": outer, "radius": 2}]})
    owner = tip().Name
    gain = _COIN * 30
    report["p205_ajoute_et_retire"] = (
        bool(made.get("ok")) and len(self.get_tree()["features"]) == 2
        and close(volume(), plain + gain * (36 - 4)) and clean())
    # Les booléens suivent : saillant seul, puis les deux à nouveau.
    self.set_params(owner, {"edges": [outer]})
    alone = close(volume(), plain - gain * 4) and clean()
    self.set_params(owner, {"edges": [inner]})
    added = close(volume(), plain + gain * 36) and clean()
    self.set_params(owner, {"radius": 6, "edges": [inner, outer],
                            "radii": [{"edge": outer, "radius": 2}]})
    report["p205_les_booleens_suivent"] = (
        alone and added and close(volume(), plain + gain * 32) and clean())
    # Supprimé, il ne laisse rien derrière lui.
    self.delete_feature(owner)
    left = [o.Name for o in self._doc.Objects
            if o.TypeId in ("Part::Fillet", "PartDesign::Boolean",
                            "PartDesign::FeatureBase")]
    report["p205_supprime_sans_reste"] = (
        not left and close(volume(), plain) and clean())

    # Une face à un rayon, une de ses arêtes à un autre.
    pad = _bloc(self, "Face et arête")
    top_face = self._top_face_id()
    edge = _at(pad.Shape, 20, 0, 20)
    made = dispatch(self, "add_fillet", {
        "radius": 2, "faces": [top_face], "edges": [edge],
        "radii": [{"edge": edge, "radius": 5}]})
    kinds = sorted(round(f.Surface.Radius, 3) for f in tip().Shape.Faces
                   if f.Surface.TypeId == "Part::GeomCylinder")
    report["p205_face_et_arete"] = (
        bool(made.get("ok")) and kinds == [2.0, 2.0, 2.0, 5.0] and clean())

    # Rayons tous égaux : un congé ordinaire. Un rayon de plus sur un
    # congé ordinaire : il garde son nom, son rang et ce qui le suit.
    pad = _bloc(self, "Congé ordinaire")
    a, b = (_at(pad.Shape, *p) for p in ((40, 30, 10), (40, 0, 10)))
    self.add_fillet(radius=4, edges=[a, b],
                    radii=[{"edge": a, "radius": 4}])
    plain_one = tip()
    simple = plain_one.TypeId == "PartDesign::Fillet"
    self.rename(plain_one.Name, "Mes coins")
    self.add_chamfer(size=1, edges=[_at(tip().Shape, 0, 0, 10)])
    chamfer = tip().Name
    count = len(self.get_tree()["features"])
    changed = dispatch(self, "set_params", {
        "feature": plain_one.Name,
        "values": {"radii": [{"edge": a, "radius": 8}]}})
    lines = self.get_tree()["features"]
    wanted = 24000 - 20 * (_COIN * (16 + 64) + 0.5)
    report["p205_depuis_un_conge_ordinaire"] = (
        simple and bool(changed.get("ok")) and len(lines) == count
        and lines[1]["label"] == "Mes coins" and "multi_fillet" in lines[1]
        and lines[2]["name"] == chamfer == tip().Name
        and close(volume(), wanted) and clean())
    self.undo()
    report["p205_depuis_ordinaire_annule"] = (
        self._doc.getObject(plain_one.Name) is not None
        and close(volume(), 24000 - 20 * (_COIN * 32 + 0.5)) and clean())
    self.redo()

    # Il suit la pièce : une cote, un trou posé avant lui, sa suppression.
    self.set_params(pad.Name, {"length": 30})
    grown = close(volume(), wanted * 1.5) and clean()
    self.set_tip(pad.Name)
    hole = _trou(self, dispatch, 15, 15, 5)
    pocket = tip().Name
    self.tip_to_end()
    drilled = (bool(hole.get("ok")) and clean()
               and close(volume(), wanted * 1.5 - math.pi * 25 * 30))
    self.delete_feature(pocket)
    report["p205_suit_la_piece"] = (
        grown and drilled and close(volume(), wanted * 1.5) and clean())
    # Désactivé puis rendu ; la barre avant puis après lui.
    owner = next(f["name"] for f in self.get_tree()["features"]
                 if "multi_fillet" in f)
    full = volume()
    self.set_suppressed([owner], True)
    off = close(volume(), 1.5 * (24000 - 20 * 0.5))
    self.set_suppressed([owner], False)
    on = close(volume(), full) and clean()
    self.set_tip(pad.Name)
    under = close(volume(), 36000)
    self.tip_to_end()
    report["p205_desactiver_et_barre"] = (
        off and on and under and close(volume(), full) and clean())
    # Une entaille qui ne laisse pas la place d'un rayon : refusé, pièce
    # intacte, et rien ne reste en erreur.
    self.set_tip(pad.Name)
    sketch = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_rectangle(sketch, 35, -10, 50, 24)
    self.sketch_finish(sketch)
    tight = dispatch(self, "add_pocket", {
        "through": True, "reversed": True, "sketch": sketch})
    healthy = clean()  # sans recalcul entre les deux
    self.tip_to_end()
    report["p205_refus_sans_erreur_restante"] = (
        not tight.get("ok") and healthy and close(volume(), full) and clean())

    # Un corps déplacé avant lui, puis un trou qui n'est entier qu'à une
    # des deux places : le déplacement se change et se supprime.
    pad = _bloc(self, "Déplacé", 100, 60)
    a, b = (_at(pad.Shape, *p) for p in ((100, 60, 10), (0, 0, 10)))
    self.add_fillet(radius=5, edges=[a, b], radii=[{"edge": b, "radius": 8}])
    round_part = volume()
    self.set_tip(pad.Name)
    dispatch(self, "add_move_bodies", {
        "bodies": [self._require_body().Name], "dx": 10})
    host = next(o.Name for o in self._doc.Objects
                if "FreeSolidBodyOp" in o.PropertiesList)
    _trou(self, dispatch, 20, 20, 3)
    self.tip_to_end()
    whole = round_part - math.pi * 9 * 20
    first = close(volume(), whole) and clean()
    dispatch(self, "set_params", {"feature": host, "values": {"dx": 20}})
    half = close(volume(), round_part - math.pi * 9 * 10) and clean()
    gone = dispatch(self, "delete_feature", {"feature": host})
    report["p205_suit_un_corps_deplace"] = (
        first and half and bool(gone.get("ok"))
        and close(volume(), whole) and clean())

    # Enregistré, rouvert : il se réédite encore.
    pad = _bloc(self, "Rouvert")
    a, b = (_at(pad.Shape, *p) for p in ((40, 30, 10), (40, 0, 10)))
    self.add_fillet(radius=4, edges=[a, b], radii=[{"edge": a, "radius": 8}])
    name, before = tip().Name, volume()
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "rayons.FCStd")
        self.save_part(path)
        self.open_part(path)
        same = close(volume(), before) and clean()
        self.set_params(name, {"radius": 2})
        report["p205_rouvert"] = same and clean() and close(
            volume(), 24000 - 20 * _COIN * (4 + 64))

    # Refus : une équation, deux rayons sur des arêtes tangentes.
    text = dispatch(self, "add_fillet", {
        "radius": 2, "edges": [0, 1], "radii": [
            {"edge": 0, "radius": "2*Largeur"}]})
    shape = tip().Shape
    run = [_at(shape, 20, 0, 20), _at(shape, 40, 15, 20)]
    smooth = dispatch(self, "add_fillet", {
        "radius": 1, "edges": run, "radii": [{"edge": run[0], "radius": 0.5}]})
    report["p205_refus_clairs"] = (
        "équation" in str(text.get("error"))
        and "sans angle" in str(smooth.get("error")) and clean())


def p230_conge_plusieurs_rayons_perd_des_aretes(self, mark, report, etat):
    mark("p230: un congé à plusieurs rayons survit à ses arêtes")
    from engine.kernel import dispatch

    def call(op, **params):
        return dispatch(self, op, params)

    def volume():
        return self._require_body().Shape.Volume

    def row():
        return next(f for f in self.get_tree()["features"]
                    if "multi_fillet" in f)

    def hidden(prefix):
        return [o.Name for o in self._doc.Objects
                if o.Name.startswith(prefix)]

    def sound(wanted):
        return (abs(volume() - wanted) < 1e-3 and "problem" not in row()
                and not self.rebuild_errors()["errors"])

    def coins(name, *points):
        """Un bloc, un congé : 5 au premier coin, 8 au second."""
        pad = _bloc(self, name, 100, 60)
        edges = [_at(pad.Shape, x, y, 10) for x, y in points]
        self.add_fillet(radius=5, edges=edges, radii=[
            {"edge": edges[1], "radius": 8}])
        return pad.Name, self._require_body().Tip.Name

    def notch(pad, x=80, y=40):
        """Une entaille au coin (100, 60), insérée avant le congé."""
        self.set_tip(pad)
        sketch = self.sketch_start(plane="XY")["sketch"]
        self.sketch_add_rectangle(sketch, x, y, 110, 70)
        self.sketch_finish(sketch)
        reply = call("add_pocket", through=True, reversed=True, sketch=sketch)
        pocket = self._require_body().Tip.Name
        self.tip_to_end()
        return bool(reply.get("ok")), pocket

    solid, cut = 120000, 20 * 20 * 20
    five, eight = _COIN * 25 * 20, _COIN * 64 * 20

    # L'arête au rayon commun disparaît : l'autre garde le sien.
    pad, fillet = coins("Rayons, une arête sur deux", (100, 60), (0, 0))
    ok, pocket = notch(pad)
    line = row()
    listed = self.rebuild_errors()["errors"]
    report["p230_garde_les_autres"] = (
        ok and abs(volume() - (solid - cut - eight)) < 1e-3
        and line.get("warning") is True and line["error"] is False
        and line["label"] in line["problem"]
        and [r["radius"] for r in line["multi_fillet"]["radii"]] == [8.0]
        and [(e["name"], e["warning"]) for e in listed] == [(fillet, True)])
    # Le rayon commun change : l'arête perdue le prendra en revenant, aussi
    # après avoir rouvert la pièce.
    call("set_params", feature=fillet, values={"radius": 10})
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "rayons.FCStd")
        self.save_part(path)
        self.open_part(path)
    kept = row().get("warning") is True
    gone = call("delete_feature", feature=pocket)
    report["p230_rouvrir_et_revenir"] = (
        kept and bool(gone.get("ok"))
        and sound(solid - 4 * five - eight))

    # Tout disparaît : en erreur, traversé ; la suite et l'amont vivent.
    pad, fillet = coins("Rayons, tout a disparu", (100, 60), (100, 0))
    whole = volume()
    self.set_tip(pad)
    sketch = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_rectangle(sketch, 80, -10, 110, 70)
    self.sketch_finish(sketch)
    ok = bool(call("add_pocket", through=True, reversed=True,
                   sketch=sketch).get("ok"))
    pocket = self._require_body().Tip.Name
    self.tip_to_end()
    plain = 80 * 60 * 20
    line = row()
    lost = (ok and abs(volume() - plain) < 1e-3 and line["error"] is True
            and not line.get("suppressed") and line["dressup"] == {"edges": []}
            and line["multi_fillet"] == {"radius": 5.0, "radii": []})
    call("set_params", feature=pad, values={"length": 30})
    lost = lost and abs(volume() - 1.5 * plain) < 1e-3
    call("undo")
    call("set_suppressed", features=[fillet])
    off = row()
    call("set_suppressed", features=[fillet], suppressed=False)
    report["p230_tout_perdu_en_erreur"] = (
        lost and off.get("suppressed") is True and not off["error"]
        and row()["error"] is True and abs(volume() - plain) < 1e-3)
    # Rééditer : un rayon refusé laisse l'erreur, d'autres arêtes l'ôtent.
    base = self._doc.getObject(pocket).Shape
    corners = [_at(base, 0, 0, 10), _at(base, 0, 60, 10)]
    own = [{"edge": corners[1], "radius": 8}]
    refused = call("set_params", feature=fillet, values={
        "edges": corners, "radii": own, "radius": 900})
    still = row()["error"] is True and abs(volume() - plain) < 1e-3
    call("set_params", feature=fillet, values={
        "edges": corners, "radii": own})
    report["p230_rechoisir"] = (
        refused.get("ok") is False and still
        and sound(plain - five - eight) and not hidden("MultiFilletSeat"))
    call("undo")
    # L'entaille supprimée, les deux arêtes reviennent, avec leur rayon.
    call("delete_feature", feature=pocket)
    report["p230_revient_seul"] = (
        sound(whole) and not hidden("MultiFilletSeat"))
    call("undo")
    # Supprimé en erreur, il ne laisse rien.
    call("delete_feature", feature=fillet)
    report["p230_supprime_sans_reste"] = (
        abs(volume() - plain) < 1e-3
        and not hidden("MultiFillet") and not hidden("FilletBody")
        and not self.rebuild_errors()["errors"])

    # Désactivé, la pièce continue de suivre ses cotes, même sans les
    # arêtes du congé ; rendu, il reprend celles qui restent.
    pad, fillet = coins("Rayons, désactivé", (100, 60), (0, 0))
    call("set_suppressed", features=[fillet])
    ok, pocket = notch(pad)
    call("set_params", feature=pad, values={"length": 30})
    follows = abs(volume() - 1.5 * (solid - cut)) < 1e-3
    call("set_suppressed", features=[fillet], suppressed=False)
    report["p230_desactive_suit_la_piece"] = (
        ok and follows
        and abs(volume() - 1.5 * (solid - cut - eight)) < 1e-3
        and row().get("warning") is True)

    # Désactiver ce qui porte une de ses arêtes l'emporte ; le rendre le
    # rend entier. Une configuration où il a tout perdu se retrouve.
    pad = _bloc(self, "Rayons emportés", 100, 60)
    ok, pocket = notch(pad.Name)
    shape = self._require_body().Tip.Shape
    a, b = _at(shape, 80, 60, 10), _at(shape, 0, 0, 10)
    self.add_fillet(radius=3, edges=[a, b], radii=[{"edge": b, "radius": 8}])
    before = volume()
    call("set_suppressed", features=[pocket])
    off = row().get("suppressed") is True and abs(volume() - solid) < 1e-3
    call("set_suppressed", features=[pocket], suppressed=False)
    report["p230_emporte_et_rendu"] = ok and off and sound(before)
    self.delete_feature(self._require_body().Tip.Name)
    self.add_fillet(radius=3, edges=[a, _at(shape, 80, 40, 10)],
                    radii=[{"edge": a, "radius": 4}])
    before = volume()
    call("add_configuration", name="Entaille")
    call("add_configuration", name="Sans")
    call("delete_feature", feature=pocket)
    lost = row()["error"] is True and abs(volume() - solid) < 1e-3
    call("activate_configuration", name="Entaille")
    still = row()["error"] is True and abs(volume() - solid) < 1e-3
    call("undo")
    call("undo")
    report["p230_configurations"] = lost and still and sound(before)

    # Réordonner : un congé ne passe pas avant ce qu'il arrondit.
    pad = _bloc(self, "Rayons avant l'entaille", 100, 60)
    ok, pocket = notch(pad.Name)
    shape = self._require_body().Tip.Shape
    a, b = _at(shape, 80, 60, 10), _at(shape, 0, 0, 10)
    self.add_fillet(radius=3, edges=[a, b], radii=[{"edge": b, "radius": 8}])
    before, fillet = volume(), self._require_body().Tip.Name
    moved = call("reorder_feature", feature=fillet, target=pocket)
    report["p230_reordonner_refuse"] = (
        ok and moved.get("ok") is False and sound(before))


def _rayon(self, x):
    """Rayon de l'arrondi de l'arête du dessus y=0, mesuré en ``x``."""
    import FreeCAD
    import Part
    slab = Part.makeBox(0.01, 10, 10, FreeCAD.Vector(x - 0.005, 0, 10))
    gone = slab.Volume - slab.common(self._require_body().Shape).Volume
    return math.sqrt(max(gone, 0) / 0.01 / _COIN)


def p242_conge_rayon_variable(self, mark, report, etat):
    mark("p242: un congé à rayon variable")
    from engine.kernel import dispatch

    def call(op, **params):
        return dispatch(self, op, params)

    def row():
        return next(f for f in self.get_tree()["features"]
                    if "multi_fillet" in f)

    def clean():
        return (self._require_body().Shape.isValid()
                and not self.rebuild_errors()["errors"])

    def runs(*wanted):
        """Le rayon mesuré en quelques points : ``(x, rayon)``."""
        return clean() and all(abs(_rayon(self, x) - r) < 0.03
                               for x, r in wanted)

    def top():
        return _at(self._require_body().Tip.Shape, 20, 0, 20)

    def notch(x0, x1):
        """Une entaille dans l'arête, insérée avant le congé."""
        self.set_tip(pad.Name)
        sketch = self.sketch_start(plane="XY")["sketch"]
        self.sketch_add_rectangle(sketch, x0, -5, x1, 12)
        self.sketch_finish(sketch)
        reply = call("add_pocket", through=True, reversed=True, sketch=sketch)
        name = self._require_body().Tip.Name
        self.tip_to_end()
        return bool(reply.get("ok")), name

    # Une seule arête, 2 au début et 6 à la fin, là où la vue les montre.
    pad = _bloc(self, "Rayon variable")
    edge = top()
    start = self._edge_ends(pad.Shape.Edges[edge])[0][0]
    along = (2, 6) if start < 1 else (6, 2)
    ends = (0.01, along[0]), (20, 4), (39.99, along[1])
    made = call("add_fillet", radius=3, edges=[edge], radii=[
        {"edge": edge, "radius": 2, "radius2": 6}])
    fillet = self._require_body().Tip.Name
    report["p242_un_rayon_a_chaque_bout"] = (
        bool(made.get("ok")) and runs(*ends)
        and len(self.get_tree()["features"]) == 2)
    report["p242_relu"] = row()["multi_fillet"] == {"radius": 3.0, "radii": [
        {"edge": edge, "radius": 2.0, "radius2": 6.0}]}

    # Réédité, annulé ; un rayon commun qui change ne le touche pas.
    call("set_params", feature=fillet, values={"radii": [
        {"edge": edge, "radius": 6, "radius2": 2}]})
    turned = runs((0.01, along[1]), (39.99, along[0]))
    self.undo()
    back = runs(*ends)
    call("set_params", feature=fillet, values={"radius": 5})
    report["p242_reedition"] = turned and back and runs(*ends)

    # Une cote de la pièce change, puis une entaille coupe l'arête en deux :
    # les morceaux se partagent la variation, l'arête réunie la retrouve.
    self.set_params(pad.Name, {"length": 30})
    self.set_params(pad.Name, {"length": 20})
    grown = runs(*ends)
    ok, pocket = notch(15, 25)
    pieces = [r for item in row()["multi_fillet"]["radii"]
              for r in (item["radius"], item.get("radius2"))]
    cut = (ok and len(pieces) == 4 and {2.0, 6.0} <= set(pieces)
           and runs(ends[0], ends[2]))
    call("delete_feature", feature=pocket)
    report["p242_suit_la_piece"] = grown and cut and runs(*ends)
    # Le bout coupé : le rayon de fin vient au nouveau bout, puis repart.
    ok, pocket = notch(30, 45)
    short = ok and runs(ends[0], (29.99, along[1]))
    call("delete_feature", feature=pocket)
    report["p242_arete_raccourcie"] = short and runs(*ends)
    # L'arête disparaît, le fichier se rouvre, elle revient.
    ok, pocket = notch(-5, 45)
    lost = ok and row()["error"] is True
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "variable.FCStd")
        self.save_part(path)
        self.open_part(path)
    call("delete_feature", feature=pocket)
    report["p242_perdu_rouvert_revenu"] = lost and runs(*ends)

    # Avec d'autres arêtes : un coin, un rayon à elles.
    pad = _bloc(self, "Coin variable")
    edges = [_at(pad.Shape, *p) for p in
             ((20, 0, 20), (0, 15, 20), (0, 0, 10))]
    made = call("add_fillet", radius=3, edges=edges, radii=[
        {"edge": edges[0], "radius": 2, "radius2": 5}])
    report["p242_coin"] = bool(made.get("ok")) and clean()

    # Refus : une boucle, deux arêtes de la même suite. Une seule arête
    # d'une suite ouverte varie, ses voisines gardent le rayon du bout.
    pad = _bloc(self, "Suite")
    self.add_fillet(radius=8, edges=[_at(pad.Shape, x, 0, 10)
                                     for x in (0, 40)])
    tip = self._require_body().Tip
    edge, side = top(), _at(tip.Shape, 0, 20, 20)
    both = call("add_fillet", radius=2, edges=[edge, side], radii=[
        {"edge": edge, "radius": 2, "radius2": 5}])
    one = call("add_fillet", radius=2, edges=[edge], radii=[
        {"edge": edge, "radius": 2, "radius2": 5}])
    report["p242_suite_tangente"] = (
        "les autres suivent" in str(both.get("error"))
        and bool(one.get("ok")) and runs((20, 3.5)))
    pad = _bloc(self, "Boucle")
    self.add_fillet(radius=8, edges=[_at(pad.Shape, x, y, 10)
                                     for x in (0, 40) for y in (0, 30)])
    edge = top()
    loop = call("add_fillet", radius=2, edges=[edge], radii=[
        {"edge": edge, "radius": 2, "radius2": 5}])
    report["p242_boucle_refusee"] = (
        "fait une boucle" in str(loop.get("error")) and clean())


def p245_conge_prolonge_sur_un_bord_lisse(self, mark, report, etat):
    mark("p245: un arc du bord rond d'un lissage s'arrondit avec son bord")
    from engine.kernel import dispatch
    self.new_part("Carré vers rond")
    names = []
    for z in (0, 30):
        self.add_datum_plane(base="XY", offset=z)
        plane = [o for o in self._doc.Objects
                 if o.TypeId == "PartDesign::Plane"][-1]
        sketch = self.sketch_start(datum=plane.Name)["sketch"]
        if z:
            self.sketch_add_circle(sketch, 0, 0, 6)
        else:
            self.sketch_add_rectangle(sketch, -10, -10, 10, 10)
        self.sketch_finish(sketch)
        names.append(sketch)
    self.add_loft(names)

    def shape():
        return self._require_body().Shape

    def rim():
        """Les arcs du bord rond, en haut."""
        return [i for i, e in enumerate(shape().Edges)
                if abs(e.BoundBox.ZMin - 30) < 1e-4
                and abs(e.BoundBox.ZMax - 30) < 1e-4]

    before = shape().Volume
    arcs = rim()
    # Chaque arc, choisi seul : arrondi, et la pièce reste valide.
    alone = []
    for arc in arcs:
        answer = dispatch(self, "add_fillet", {"radius": 1, "edges": [arc]})
        alone.append(answer.get("ok") is True and shape().isValid()
                     and before * 0.9 < shape().Volume < before)
        if answer.get("ok"):
            dispatch(self, "undo", {})
    report["p245_chaque_arc"] = (len(arcs) > 1 and all(alone)) or alone

    # Réédité d'une arête droite vers chacun des arcs, puis refusé : un
    # rayon impossible rend le congé d'avant, avec ses seules arêtes.
    side = next(i for i, e in enumerate(shape().Edges)
                if e.BoundBox.ZMax < 1e-4)
    self.add_fillet(1, edges=[side])
    fillet = self._require_body().Tip
    moved = []
    for arc in arcs:
        answer = dispatch(self, "set_params", {
            "feature": fillet.Name, "values": {"edges": [arc]}})
        moved.append(answer.get("ok") is True and shape().isValid())
    dispatch(self, "set_params", {
        "feature": fillet.Name, "values": {"edges": [side]}})
    held, volume = list(fillet.Base[1]), shape().Volume
    refused = dispatch(self, "set_params", {
        "feature": fillet.Name,
        "values": {"edges": [arcs[0]], "radius": 40}})
    report["p245_reediter"] = (
        all(moved) and refused.get("ok") is False
        and list(fillet.Base[1]) == held
        and abs(shape().Volume - volume) < 1e-6) or [moved, refused]
    dispatch(self, "delete_feature", {"feature": fillet.Name})

    # L'arête où deux faces se prolongent sans angle : dit en clair.
    from engine.guard import friendly_error
    wanted = friendly_error("Fillet not possible on selected shapes")
    said = []
    for edge in [i for i, e in enumerate(shape().Edges)
                 if e.BoundBox.ZMin < 1 and e.BoundBox.ZMax > 29]:
        answer = dispatch(self, "add_fillet", {"radius": 1, "edges": [edge]})
        if answer.get("ok"):
            dispatch(self, "undo", {})
        else:
            said.append(answer.get("error") or "")
    report["p245_arete_lisse"] = (
        len(said) == 1 and wanted in said[0]) or said
