"""Étapes du selftest : remplacer une face sans toucher au reste.

Méthodes de ``Kernel`` appelées par ``_etapes()``.
"""

from engine.selftest.faces import _at, _near, _tools, _volume


def _plane_at(kernel, z, half=50, base="XY"):
    """Une surface plane carrée à cette hauteur, son nom."""
    tree = kernel.add_datum_plane(base=base, offset=z)
    datum = [f for f in tree["features"]
             if f["type"] == "PartDesign::Plane"][-1]["name"]
    sketch = kernel.sketch_start(datum=datum)["sketch"]
    kernel.sketch_add_rectangle(sketch, -half, -half, half, half)
    kernel.sketch_finish(sketch)
    return kernel.surface_planar(sketch=sketch)["surfaces"][-1]["name"]


def p394_remplacer_une_face_seule(self, mark, report, etat):
    mark("p394: remplacer une face d'une équerre, l'autre aile reste")
    import FreeCAD as App
    import Part
    from engine.selftest.faces import _imported
    run, edit = _tools()(self)
    vector = App.Vector
    # Équerre : semelle 40×20×5 et aile 5×20×30 à gauche ; un bossage de
    # rayon 3 sur la semelle.
    part = Part.makeBox(40, 20, 5).fuse([
        Part.makeBox(5, 20, 30), Part.makeCylinder(3, 9, vector(25, 10, 0))])
    _imported(self, part.removeSplitter())
    start = _volume(self)
    foot = 35 * 20 - 9 * 3.141592653589793
    floor, = _at(self, (12, 3, 5))
    out = run("add_replace_face", face=floor, surface=_plane_at(self, 6))
    name = out["result"]["features"][-1]["name"]
    report["p394_monte"] = _near(_volume(self), start + foot)
    edit(name, surface=_plane_at(self, 3))
    lowered = _volume(self)
    run("undo")
    run("delete_feature", feature=name)
    out = run("add_replace_face", face=floor, surface=_plane_at(self, 3))
    report["p394_descend"] = (
        out["ok"] and _near(_volume(self), start - 2 * foot)
        and _near(lowered, _volume(self), start))
    self.undo()
    # Une surface trop petite, ou sous la pièce : refus, pièce intacte.
    small = run("add_replace_face", face=floor,
                surface=_plane_at(self, 6, half=8))
    under = run("add_replace_face", face=floor, surface=_plane_at(self, -2))
    report["p394_refus"] = (
        not small["ok"] and "couvrir" in small["error"]
        and not under["ok"] and _near(_volume(self), start))

    # Un tronc de pyramide : ses côtés inclinés se raccourcissent.
    cone = Part.makeCone(10, 5, 10)
    _imported(self, cone)
    top, = _at(self, (0, 0, 10))
    out = run("add_replace_face", face=top, surface=_plane_at(self, 6))
    report["p394_cotes_en_pente"] = out["ok"] and _near(
        _volume(self), Part.makeCone(10, 7, 6).Volume)
