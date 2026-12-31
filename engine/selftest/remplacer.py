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


def p395_surface_passee_de_l_autre_cote(self, mark, report, etat):
    mark("p395: remplacer une face, la surface ou la pièce passe de l'autre "
         "côté")
    run, edit = _tools()(self)
    self.new_part("Remplacer, autre côté")
    self.add_rect_sketch(100, 60)
    self.add_pad(23)
    pad = self._require_body().Tip.Name
    top, = _at(self, (0, 0, 23))
    surface = _plane_at(self, 30, half=80)
    datum = [f for f in self.get_tree()["features"]
             if f["type"] == "PartDesign::Plane"][-1]["name"]
    run("add_replace_face", face=top, surface=surface)

    def heights(name, key, *values):
        """Le volume, en hauteur de bloc, pour chaque valeur."""
        return [round(_volume(self) / 6000, 6) if edit(
            name, **{key: value})["ok"] else None for value in values]

    report["p395_la_surface_descend"] = (
        heights(datum, "offset", 18, 30, 12) == [18, 30, 12])
    report["p395_la_piece_monte"] = (
        heights(pad, "length", 5, 40, 25) == [12, 12, 12])
    # Une surface en pente qui croise la face : un ajout et un retrait,
    # toujours sur une seule ligne.
    edit(datum, offset=25, angle=5)
    rows = [f["label"] for f in self.get_tree()["features"]]
    tilted = (_near(_volume(self), 150000)
              and self._require_body().Shape.BoundBox.ZMax > 27
              and rows[-1] == "Remplacer la face1"
              and not any("ajout" in row for row in rows))
    edit(datum, offset=30, angle=0)
    report["p395_les_deux_a_la_fois"] = (
        tilted and _near(_volume(self), 180000)
        and not self._frozen_failures)
