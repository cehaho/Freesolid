"""Étapes du selftest : déplacer une face, congé plein.

Méthodes de ``Kernel`` appelées par ``_etapes()``.
"""

import math
import os
import tempfile


def _near(a, b, tol=0.01):
    return abs(a - b) < tol


def _volume(kernel):
    return kernel._require_body().Shape.Volume


def _at(kernel, *points):
    """Les faces de la pièce sous ces points."""
    import FreeCAD as App
    import Part
    faces = kernel._require_body().Shape.Faces
    return [min(range(len(faces)), key=lambda i: faces[i].distToShape(
        Part.Vertex(App.Vector(*point)))[0]) for point in points]


def _imported(kernel, shape):
    """``shape`` écrite en STEP puis ouverte, comme une pièce reçue."""
    handle, path = tempfile.mkstemp(suffix=".step")
    os.close(handle)
    try:
        shape.exportStep(path)
        kernel.open_part(path)
    finally:
        os.remove(path)


def _tools():
    """``run(op, …)`` et ``edit(fonction, …)`` par la voie du protocole."""
    from engine.kernel import dispatch

    def bind(kernel):
        def run(op, **params):
            return dispatch(kernel, op, params)

        def edit(name, **values):
            return run("set_params", feature=name, values=values)
        return run, edit
    return bind


def p370_deplacer_une_face(self, mark, report, etat):
    mark("p370: décaler, glisser, tourner une face ; réédition, suivi")
    run, edit = _tools()(self)
    self.new_part("Déplacer une face")
    self.add_rect_sketch(40, 20)
    self.add_pad(10)
    body = self._require_body()
    pad = body.Tip.Name
    top, = _at(self, (0, 0, 10))
    shown = self.preview("add_move_face", {"faces": [top], "distance": 5})
    report["p370_apercu"] = (bool(shown.get("positions"))
                             and _near(_volume(self), 8000))
    out = run("add_move_face", faces=[top], distance=5)
    row = out["result"]["features"][-1]
    name = row["name"]
    report["p370_decaler"] = (
        _near(_volume(self), 12000) and row["label"] == "Déplacer la face1"
        and row["move_face"] == {"faces": [top], "mode": "offset",
                                 "distance": 5.0, "tangent": False})
    # Le bloc s'épaissit : la face déplacée suit.
    edit(pad, length=20)
    report["p370_suit_la_piece"] = _near(_volume(self), 20000)
    # D'un ajout à un retrait, puis aux deux à la fois.
    edit(name, distance=-3)
    cut = _near(_volume(self), 13600)
    edit(name, mode="rotate", angle=10, axis="Y")
    tilt = (_near(_volume(self), 16000) and _near(
        body.Shape.BoundBox.ZMax, 20 + 20 * math.tan(math.radians(10))))
    edge = next(i for i, e in enumerate(self._require_doc().getObject(
        pad).Shape.Edges) if (e.CenterOfMass - self._app().Vector(
            -20, 0, 20)).Length < 1e-6)
    edit(name, mode="rotate", angle=5, edge=edge)
    # Autour de l'arête : un côté seul monte ou descend.
    hinge = _near(abs(_volume(self) - 16000), 20 * 800 * math.tan(
        math.radians(5)))
    edit(name, mode="offset", distance=1)
    report["p370_reediter"] = (cut and tilt and hinge
                               and _near(_volume(self), 16800))
    # Un refus laisse la pièce telle quelle.
    before = _volume(self)
    refused = [edit(name, distance=-300), edit(name, distance=0),
               edit(name, faces=[99]),
               edit(name, mode="translate", dx=4, dy=0, dz=0)]
    report["p370_refus"] = (not any(r["ok"] for r in refused)
                            and _near(_volume(self), before)
                            and self._move_face_state(body.Tip)["distance"]
                            == 1.0)
    # Enregistrée puis rouverte, la fonction suit encore la pièce.
    handle, path = tempfile.mkstemp(suffix=".FCStd")
    os.close(handle)
    try:
        self.save_part(path)
        self.open_part(path)
        edit(pad, length=30)
        report["p370_rouvert"] = _near(_volume(self), 800 * 31)
    finally:
        os.remove(path)


def p371_deplacer_une_face_importee(self, mark, report, etat):
    mark("p371: déplacer les faces d'un STEP importé")
    import FreeCAD as App
    import Part
    vector = App.Vector
    run, edit = _tools()(self)
    plate = Part.makeBox(60, 20, 10).cut(
        Part.makeCylinder(3, 10, vector(10, 10, 0))).cut(
        Part.makeCylinder(5, 4, vector(10, 10, 6)))
    _imported(self, plate)
    start = _volume(self)
    # Un perçage lamé, toutes ses faces choisies, glisse plus loin que sa
    # largeur ; puis s'incline.
    whole = _at(self, (13, 10, 3), (14, 10, 6), (15, 10, 8))
    out = run("add_move_face", faces=whole, mode="translate", dx=25)
    name = out["result"]["features"][-1]["name"]
    centre = [f.Surface.Center.x for f in self._require_body().Shape.Faces
              if type(f.Surface).__name__ == "Cylinder"]
    report["p371_percage_glisse"] = (
        out["ok"] and _near(_volume(self), start)
        and all(_near(x, 35) for x in centre) and len(centre) == 2)
    edit(name, dx=8, dz=-1)
    report["p371_percage_glisse_et_descend"] = _near(
        _volume(self), start - math.pi * (25 - 9))
    # Le perçage s'élargit : la face la plus basse seule.
    bore, = _at(self, (21, 10, 1))
    run("add_move_face", faces=[bore], distance=-1)
    report["p371_percage_elargi"] = _near(
        _volume(self), 12000 - math.pi * (16 * 5 + 25 * 5))

    # Un bloc arrondi : son dessus monte avec ses arrondis.
    block = Part.makeBox(40, 20, 10)
    block = block.makeFillet(2, block.Edges)
    _imported(self, block)
    start = _volume(self)
    top, = _at(self, (20, 10, 10))
    run("add_move_face", faces=[top], distance=5)
    report["p371_dessus_arrondi"] = _near(
        _volume(self), start + 5 * (800 - (4 - math.pi) * 4))

    # Une rainure s'élargit d'un clic, « Avec les faces tangentes » ; un de
    # ses bouts seul est refusé.
    slot = Part.makeBox(40, 20, 10).cut(Part.makeBox(
        16, 6, 10, vector(12, 7, 0)).fuse([
            Part.makeCylinder(3, 10, vector(12, 10, 0)),
            Part.makeCylinder(3, 10, vector(28, 10, 0))])).removeSplitter()
    _imported(self, slot)
    start = _volume(self)
    side, end = _at(self, (20, 7, 5), (9, 10, 5))
    refused = run("add_move_face", faces=[end], distance=-1)
    report["p371_arrondi_seul_refuse"] = (
        not refused["ok"] and "tangentes" in refused["error"]
        and _near(_volume(self), start))
    run("add_move_face", faces=[side], distance=-1, tangent=True)
    report["p371_rainure_elargie"] = _near(
        _volume(self), 8000 - 10 * (16 * 8 + math.pi * 16))

    # Un trou dans la paroi d'un tube : bouchons courbes.
    tube = Part.makeCylinder(10, 30).cut(Part.makeCylinder(8, 30)).cut(
        Part.makeCylinder(2, 40, vector(0, 0, 15), vector(1, 0, 0)))
    _imported(self, tube)
    start = _volume(self)
    side = [i for i, f in enumerate(self._require_body().Shape.Faces)
            if type(f.Surface).__name__ == "Cylinder"
            and _near(f.Surface.Radius, 2)]
    out = run("add_move_face", faces=side, mode="translate", dz=6)
    report["p371_trou_radial"] = out["ok"] and _near(_volume(self), start,
                                                     0.05)
    if not out["ok"]:
        report["p371_trou_radial_refus"] = out["error"]


def p372_deplacer_une_face_dans_l_historique(self, mark, report, etat):
    mark("p372: une fonction glissée avant un déplacement de face")
    run, edit = _tools()(self)
    self.new_part("Déplacer et historique")
    self.add_rect_sketch(40, 40)
    self.add_pad(10)
    body = self._require_body()
    pad = body.Tip.Name
    top, = _at(self, (0, 0, 10))
    tree = run("add_move_face", faces=[top], distance=2)["result"]
    name = tree["features"][-1]["name"]
    report["p372_supprimer"] = (
        run("delete_feature", feature=name)["ok"]
        and _near(_volume(self), 16000))
    side, = _at(self, (20, 0, 5))
    tree = run("add_move_face", faces=[side], distance=3)["result"]
    name = tree["features"][-1]["name"]
    # La barre recule, un perçage se pose avant : le déplacement repart de
    # la pièce percée.
    run("set_tip", feature=pad)
    top, = _at(self, (0, 0, 10))
    run("add_hole", diameter=6, through=True, face=top, points=[[0, 0, 10]])
    run("tip_to_end")
    report["p372_percage_avant"] = _near(
        _volume(self), 43 * 400 - math.pi * 90)
    state = self._move_face_state(self._require_doc().getObject(name))
    edit(pad, length=12)
    report["p372_suit"] = (state["faces"] and _near(
        _volume(self), 43 * 480 - math.pi * 108))


#: Ce qu'un arrondi de rayon 1 ôte à ses deux coins, par mm de long.
_ROUND_OFF = (4 - math.pi) / 2


def p410_conge_plein(self, mark, report, etat):
    mark("p410: congé plein sur une nervure ; aperçu, suivi, réédition")
    run, edit = _tools()(self)
    self.new_part("Congé plein")
    self.add_rect_sketch(50, 6)
    self.add_pad(20)
    body = self._require_body()
    pad = body.Tip.Name
    # Une lame de 6 sur 50, haute de 20 : son dessus s'arrondit à R3.
    one, top, two = _at(self, (0, -3, 5), (0, 0, 20), (0, 3, 5))
    picks = {"side1": [one], "center": [top], "side2": [two]}
    shown = self.preview("add_full_round", picks)
    report["p410_apercu"] = (bool(shown.get("positions"))
                             and _near(_volume(self), 6000))
    out = run("add_full_round", **picks)
    row = out["result"]["features"][-1]
    name = row["name"]
    rounds = [f for f in body.Shape.Faces
              if type(f.Surface).__name__ == "Cylinder"]
    # Une seule face ronde : les deux coins se rejoignent sans trait.
    report["p410_nervure"] = (
        _near(_volume(self), 6000 - 50 * 9 * _ROUND_OFF)
        and row["label"].startswith("Congé plein")
        and row["full_round"] == picks and "move_face" not in row
        and len(rounds) == 1 and _near(rounds[0].Surface.Radius, 3))
    edit(pad, length=30)
    report["p410_suit_la_piece"] = _near(
        _volume(self), 9000 - 50 * 9 * _ROUND_OFF)
    edit(pad, length=20)
    # Réédition : un bout à la place du dessus, entre les mêmes flancs.
    end = next(i for i, face in enumerate(self._require_doc().getObject(
        pad).Shape.Faces) if _near(face.CenterOfMass.x, 25))
    out = edit(name, center=[end])
    report["p410_reediter"] = out["ok"] and _near(
        _volume(self), 6000 - 20 * 9 * _ROUND_OFF)
    before = _volume(self)
    refused = [edit(name, center=[one]), edit(name, center=[99]),
               edit(name, side1=[]), edit(name, radius=3)]
    report["p410_refus"] = (not any(r["ok"] for r in refused)
                            and _near(_volume(self), before))
    handle, path = tempfile.mkstemp(suffix=".FCStd")
    os.close(handle)
    try:
        self.save_part(path)
        self.open_part(path)
        edit(pad, length=40)
        report["p410_rouvert"] = _near(
            _volume(self), 12000 - 40 * 9 * _ROUND_OFF)
    finally:
        os.remove(path)


def p411_conge_plein_formes(self, mark, report, etat):
    mark("p411: congé plein : mur, rainure, paroi coudée, anneau, dépouille")
    import FreeCAD as App
    import Part
    vector = App.Vector
    run, _ = _tools()(self)

    def rounded(shape, *points):
        """``(réponse, volume gagné, genres des faces rondes)``."""
        _imported(self, shape)
        start = _volume(self)
        one, top, two = _at(self, *points)
        out = run("add_full_round", side1=[one], center=[top], side2=[two])
        kinds = {type(f.Surface).__name__ for f
                 in self._require_body().Shape.Faces} - {"Plane"}
        return out, _volume(self) - start, kinds

    blade = Part.makeBox(50, 6, 20)
    sides = ((25, 0, 5), (25, 3, 20), (25, 6, 5))
    cut = 50 * 9 * _ROUND_OFF
    # Une nervure entre une semelle et un mur ; de l'autre côté du mur, rien
    # ne bouge.
    wall = blade.fuse([Part.makeBox(70, 40, 5, vector(0, -17, -5)),
                       Part.makeBox(10, 40, 40, vector(50, -17, -5)),
                       Part.makeBox(10, 6, 20, vector(60, 0, 0))])
    out, gain, _ = rounded(wall.removeSplitter(), *sides)
    report["p411_contre_un_mur"] = out["ok"] and _near(gain, -cut)
    # Contre un bossage rond : la nervure le suit.
    boss = blade.fuse(Part.makeCylinder(15, 30, vector(60, 3, 0)))
    out, gain, _ = rounded(boss.removeSplitter(), (20, 0, 5), (20, 3, 20),
                           (20, 6, 5))
    report["p411_contre_un_bossage"] = out["ok"] and -cut < gain < -cut * 0.9
    # Le fond d'une rainure, ouverte d'un côté : de la matière s'ajoute.
    groove = Part.makeBox(50, 30, 20).cut(
        Part.makeBox(40, 6, 12, vector(0, 12, 8)))
    out, gain, _ = rounded(groove, (20, 12, 15), (20, 15, 8), (20, 18, 15))
    report["p411_rainure"] = out["ok"] and _near(gain, cut * 0.8)
    # Une paroi coudée, un clic par flanc : cylindres et tore.
    ring = Part.makeCylinder(20, 15).cut(Part.makeCylinder(15, 15))
    bent = Part.makeBox(5, 30, 15, vector(15, -30, 0)).fuse([
        ring.common(Part.makeBox(25, 25, 20)),
        Part.makeBox(30, 5, 15, vector(-30, 15, 0))]).removeSplitter()
    out, gain, kinds = rounded(bent, (20, -15, 5), (17.5, -15, 15),
                               (15, -15, 5))
    report["p411_paroi_coudee"] = (out["ok"] and "Toroid" in kinds and _near(
        gain, -(60 + math.pi / 2 * 17.5) * 6.25 * _ROUND_OFF))
    out, gain, _ = rounded(ring, (20, 0, 5), (17.5, 0, 15), (15, 0, 5))
    report["p411_anneau"] = out["ok"] and _near(
        gain, -2 * math.pi * 17.5 * 6.25 * _ROUND_OFF)

    def block(points, way):
        ring = [vector(*point) for point in points + points[:1]]
        return Part.Face(Part.makePolygon(ring)).extrude(way)

    # Flancs en dépouille, puis en coin : un cylindre, un cône.
    draft = block([(0, 0, 0), (0, 8, 0), (0, 6, 20), (0, 2, 20)],
                  vector(50, 0, 0))
    out, gain, kinds = rounded(draft, (25, 1, 10), (25, 4, 20), (25, 7, 10))
    # Chaque coin : le cerf-volant entre le coin et la bille, moins le
    # secteur de la bille ; le dessus, large de 4, la touche au milieu.
    corner = math.pi / 2 + math.atan(0.1)
    radius = 2 * math.tan(corner / 2)
    gone = 100 * (2 * radius - radius ** 2 * (math.pi - corner) / 2)
    report["p411_depouille"] = (out["ok"] and kinds == {"Cylinder"}
                                and _near(gain, -gone))
    wedge = block([(0, -2, 0), (50, -5, 0), (50, 5, 0), (0, 2, 0)],
                  vector(0, 0, 20))
    out, gain, kinds = rounded(wedge, (25, -3.5, 5), (25, 0, 20),
                               (25, 3.5, 5))
    report["p411_flancs_en_coin"] = out["ok"] and kinds == {"Cone"}
    # Trop court, ou bordé d'un congé : refusé, la pièce reste.
    low = Part.makeBox(50, 20, 8)
    short, gain, _ = rounded(low, (25, 0, 4), (25, 10, 8), (25, 20, 4))
    report["p411_refus"] = (not short["ok"] and "trop court" in short["error"]
                            and _near(gain, 0))


def p412_conge_plein_dans_l_historique(self, mark, report, etat):
    mark("p412: congé plein : fonction glissée avant, suppression, réglages")
    run, edit = _tools()(self)
    self.new_part("Congé plein et historique")
    self.add_rect_sketch(50, 6)
    self.add_pad(20)
    body = self._require_body()
    pad = body.Tip.Name
    one, top, two = _at(self, (0, -3, 5), (0, 0, 20), (0, 3, 5))
    tree = run("add_full_round", side1=[one], center=[top],
               side2=[two])["result"]
    name = tree["features"][-1]["name"]
    # Un perçage se pose avant : les faces se retrouvent sur la pièce percée.
    run("set_tip", feature=pad)
    side, = _at(self, (0, -3, 5))
    run("add_hole", diameter=4, through=True, face=side,
        points=[[0, -3, 8]])
    run("tip_to_end")
    left = 6000 - 50 * 9 * _ROUND_OFF - math.pi * 4 * 6
    report["p412_percage_avant"] = _near(_volume(self), left)
    # Trop basse pour l'arrondi : la fonction le dit, puis se refait.
    lower = edit(pad, length=2.5)
    report["p412_trop_basse"] = not lower["ok"] or any(
        row["name"] == name and row.get("error")
        for row in lower["result"]["features"])
    edit(pad, length=20)
    report["p412_revient"] = _near(_volume(self), left)
    run("delete_feature", feature=name)
    report["p412_supprimer"] = _near(_volume(self), 6000 - math.pi * 24)
