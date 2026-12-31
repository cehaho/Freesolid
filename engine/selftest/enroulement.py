"""Selftest — enrouler une esquisse ou un texte sur un cylindre."""

import math


def _tools(self):
    from engine.kernel import dispatch

    def run(op, **params):
        return dispatch(self, op, params)

    def edit(name, **values):
        return dispatch(self, "set_params",
                        {"feature": name, "values": values})
    return run, edit


def _volume(self):
    return float(self._require_body().Shape.Volume)


def _near(value, wanted, tolerance=1e-3):
    return abs(value - wanted) < tolerance


def _side(self, radius):
    """La face cylindrique de ce rayon."""
    return next(i for i, f in enumerate(self._require_body().Shape.Faces)
                if type(f.Surface).__name__ == "Cylinder"
                and _near(f.Surface.Radius, radius))


def _cylinder(self, name, radius=20, height=60, bore=0):
    """Un cylindre d'axe Z, posé sur le plan de dessus ; sa hauteur."""
    self.new_part(name)
    sketch = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_circle(sketch, 0, 0, radius)
    if bore:
        self.sketch_add_circle(sketch, 0, 0, bore)
    self.sketch_finish(sketch)
    self.add_pad(length=height)
    return self._require_body().Tip.Name


def _label(self, plane="XZ", hole=True):
    """Une étiquette de 20 × 10, percée d'un rond de rayon 3 : son aire."""
    sketch = self.sketch_start(plane=plane)["sketch"]
    self.sketch_add_rectangle(sketch, -10, 25, 10, 35)
    if hole:
        self.sketch_add_circle(sketch, 0, 30, 3)
    self.sketch_finish(sketch)
    return sketch, 200 - (9 * math.pi if hole else 0)


def _tool_center(self):
    """Milieu de la matière que porte la dernière fonction."""
    return self._require_body().Tip.AddSubShape.Solids[0].CenterOfMass


def _between(area, radius, low, high):
    """Volume d'un dessin d'aire ``area`` enroulé au rayon ``radius``."""
    return area / radius * (high * high - low * low) / 2


def p410_enrouler_une_esquisse(self, mark, report, etat):
    mark("p410: esquisse enroulée sur un cylindre, relief et creux")
    run, edit = _tools(self)
    pad = _cylinder(self, "Enroulement")
    start = _volume(self)
    sketch, area = _label(self)
    out = run("add_wrap", face=_side(self, 20), depth=1)
    name = self._require_body().Tip.Name
    item = next((f for f in (out.get("result") or {}).get("features", ())
                 if f["name"] == name), {})
    report["p410_relief"] = (
        out["ok"] and _near(_volume(self) - start,
                            _between(area, 20, 20, 21))
        and item["wrap"]["sketch"] == sketch
        and [c["name"] for c in item.get("children", ())] == [sketch])
    # L'esquisse est sur le plan de face : le dessin est du côté qu'elle
    # regarde, puis de l'autre.
    middle = _tool_center(self).y
    flipped = edit(name, flip=True)
    report["p410_autre_cote"] = (
        flipped["ok"] and _near(middle, -_tool_center(self).y)
        and abs(middle) > 15)
    edit(name, flip=False, depth=2)
    report["p410_profondeur"] = _near(_volume(self) - start,
                                      _between(area, 20, 20, 22))
    # Le diamètre change : le dessin reste sur la face, à sa longueur.
    circle = self._require_doc().getObject(pad).Profile[0]
    disc = circle.Geometry[0]
    disc.Radius = 25
    circle.Geometry = [disc]
    self._recompute()
    report["p410_suit_le_cylindre"] = _near(
        _volume(self), math.pi * 625 * 60 + _between(area, 25, 25, 27), 0.01)
    # Du relief au creux : la fonction garde son rang et son esquisse.
    out = edit(name, emboss=False)
    name = self._require_body().Tip.Name
    report["p410_en_creux"] = (
        out["ok"] and _near(_volume(self), math.pi * 625 * 60
                            - _between(area, 25, 23, 25), 0.01)
        and self._wrap_state(self._require_body().Tip)["sketch"] == sketch)
    run("undo")
    report["p410_annuler"] = _near(
        _volume(self), math.pi * 625 * 60 + _between(area, 25, 25, 27), 0.01)


def p411_enrouler_un_texte(self, mark, report, etat):
    mark("p411: texte enroulé, alésage compris")
    run, edit = _tools(self)
    _cylinder(self, "Texte enroulé", bore=12)
    start = _volume(self)
    flat = self._glyph_faces("AB8", 8)
    area = sum(f.Area for f in flat.Faces)
    out = run("add_wrap", face=_side(self, 20), text="AB8", depth=1,
              emboss=False)
    report["p411_grave"] = out["ok"] and _near(
        start - _volume(self), _between(area, 20, 19, 20), 0.01)
    # L'angle 0 regarde la vue de face ; à 90°, la droite.
    tool = self._require_body().Tip.AddSubShape.BoundBox
    name = self._require_body().Tip.Name
    edit(name, angle=90, turn=90, offset=5)
    moved = self._require_body().Tip.AddSubShape.BoundBox
    report["p411_place"] = (
        _near(tool.YMin, -20, 0.1) and _near(tool.Center.z, 30, 0.1)
        and _near(moved.XMax, 20, 0.1) and _near(moved.Center.z, 35, 0.1)
        and _near(moved.ZLength, flat.BoundBox.XLength, 0.1))
    # Dans l'alésage, le relief va vers l'axe.
    before = _volume(self)
    out = run("add_wrap", face=_side(self, 12), text="AB8", depth=1)
    report["p411_alesage"] = out["ok"] and _near(
        _volume(self) - before, _between(area, 12, 11, 12), 0.01)
    refused = [
        run("add_wrap", face=_side(self, 20), text="M" * 40, depth=1),
        run("add_wrap", face=0 if _side(self, 20) else 1, text="A"),
        run("add_wrap", face=_side(self, 20), text="A", depth=0),
        run("add_wrap", face=_side(self, 20), text="A", offset=200)]
    slanted = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_circle(slanted, 0, 0, 5)
    self.sketch_finish(slanted)
    refused.append(run("add_wrap", face=_side(self, 20), sketch=slanted))
    report["p411_refus"] = all(
        not r["ok"] and "nroulement" in r["error"] for r in refused)
    # « Texte » veut une face plane, et dit où aller.
    plain = run("add_text", text="A", face=_side(self, 20))
    report["p411_texte_plat"] = (not plain["ok"]
                                 and "Enroulement" in plain["error"])
    if not report["p411_refus"]:
        report["p411_refus_textes"] = [r.get("error") for r in refused]


def p412_enroulement_repete(self, mark, report, etat):
    mark("p412: enroulement répété, réouvert, dans l'historique")
    import os
    import tempfile
    run, edit = _tools(self)
    pad = _cylinder(self, "Enroulement répété")
    start = _volume(self)
    _, area = _label(self, hole=False)
    run("add_wrap", face=_side(self, 20), depth=1)
    name = self._require_body().Tip.Name
    one = _between(area, 20, 20, 21)
    out = run("add_polar_pattern", count=4, angle=360, axis="Z",
              features=[name])
    report["p412_repete"] = out["ok"] and _near(
        _volume(self) - start, 4 * one, 0.01)
    out = edit(name, depth=2)
    report["p412_repetition_suit"] = out["ok"] and _near(
        _volume(self) - start, 4 * _between(area, 20, 20, 22), 0.01)
    # Répété, il ne change pas de type en silence.
    report["p412_type_refuse"] = not edit(name, emboss=False)["ok"]
    path = os.path.join(tempfile.mkdtemp(), "enroulement.FCStd")
    self.save_part(path)
    self.open_part(path)
    kept = _volume(self)
    out = edit(name, depth=1)
    report["p412_rouvert"] = (
        _near(kept - start, 4 * _between(area, 20, 20, 22), 0.01)
        and out["ok"] and _near(_volume(self) - start, 4 * one, 0.01))
    # Un perçage glissé avant lui, puis une hauteur changée.
    run("set_tip", feature=pad)
    top = next(i for i, f in enumerate(self._require_body().Shape.Faces)
               if _near(f.CenterOfMass.z, 60))
    run("add_hole", diameter=6, through=True, face=top, points=[[0, 0, 60]])
    run("tip_to_end")
    out = edit(pad, length=70)
    report["p412_historique"] = out["ok"] and _near(
        _volume(self), math.pi * (400 - 9) * 70 + 4 * one, 0.01)
    run("set_suppressed", features=[name])
    off = _volume(self)
    run("set_suppressed", features=[name], suppressed=False)
    report["p412_desactiver"] = (
        _near(off, math.pi * (400 - 9) * 70, 0.01)
        and _near(_volume(self) - off, 4 * one, 0.01))


def p413_enroulement_pilote(self, mark, report, etat):
    mark("p413: équations et configurations d'un enroulement")
    run, edit = _tools(self)
    _cylinder(self, "Enroulement piloté")
    start = _volume(self)
    _, area = _label(self, hole=False)
    run("set_variable", name="Relief", value=2)
    run("add_wrap", face=_side(self, 20), depth=1)
    name = self._require_body().Tip.Name
    out = edit(name, depth="Variables.Relief / 2 + 1")
    report["p413_equation"] = out["ok"] and _near(
        _volume(self) - start, _between(area, 20, 20, 22), 0.01)
    run("set_variable", name="Relief", value=4)
    report["p413_suit_la_variable"] = _near(
        _volume(self) - start, _between(area, 20, 20, 23), 0.01)
    # En creux, une autre fonction prend la place : l'équation la suit.
    edit(name, emboss=False)
    run("set_variable", name="Relief", value=2)
    report["p413_suit_en_creux"] = _near(
        start - _volume(self), _between(area, 20, 18, 20), 0.01)
    run("add_wrap", face=_side(self, 20), text="A", angle=180)
    name = self._require_body().Tip.Name
    out = edit(name, size="Variables.Relief * 4", offset="5 mm - 2 mm")
    state = self._wrap_state(self._require_body().Tip)
    report["p413_texte"] = (out["ok"] and state["size"] == 8
                            and _near(state["offset"], 3))
    shown = {p["key"]: p.get("expr")
             for p in self.get_params(name)["params"]}
    report["p413_relevees"] = shown.get("size") == "Variables.Relief * 4"
    # Chaque configuration retient ses cotes.
    edit(name, size=8, offset=3)
    self.add_configuration("A")
    self.add_configuration("B")
    edit(name, size=12)
    big = _volume(self)
    self.activate_configuration("A")
    small = _volume(self)
    self.activate_configuration("B")
    report["p413_configurations"] = big > small + 1 and _near(
        _volume(self), big, 0.01)
