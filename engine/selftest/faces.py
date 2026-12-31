"""Étapes du selftest : déplacer une face.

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
