"""Étapes du selftest : extrusion le long d'une arête ou d'un axe,
enlèvement qui garde l'intérieur du profil.

Méthodes de ``Kernel`` appelées par ``_etapes()``.
"""

import math

_R2 = math.sqrt(2)


def _run(kernel, op, **params):
    from engine.kernel import dispatch
    return dispatch(kernel, op, params)


def _edit(kernel, name, **values):
    return _run(kernel, "set_params", feature=name, values=values)


def _near(a, b, tol=1e-3):
    return abs(a - b) < tol


def _outline(kernel, points, plane="XY", datum=None):
    where = {"datum": datum} if datum else {"plane": plane}
    name = kernel.sketch_start(**where)["sketch"]
    for start, end in zip(points, points[1:] + points[:1]):
        kernel.sketch_add_line(name, *start, *end)
    kernel.sketch_finish(name)
    return name


def _rect(kernel, x0, y0, x1, y1, **where):
    return _outline(kernel, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
                    **where)


def _tip(kernel):
    return kernel._thin_owner(kernel._require_body().Tip)


def _box(kernel):
    b = kernel._require_body().Shape.BoundBox
    return [round(v, 3) for v in (b.XMin, b.XMax, b.YMin, b.YMax, b.ZMin,
                                  b.ZMax)]


def _tool(kernel):
    """L'encombrement en X et en Z de ce que la dernière fonction ajoute ou
    enlève."""
    tip = _tip(kernel)
    shape = tip.AddSubShape.copy()
    shape.Placement = tip.Placement.multiply(shape.Placement)
    b = shape.BoundBox
    return [round(v, 3) for v in (b.XMin, b.XMax, b.ZMin, b.ZMax)]


def _volume(kernel):
    return kernel._require_body().Shape.Volume


def _edge(kernel, way):
    """Une arête droite de la pièce le long de ``way``."""
    App = kernel._app()
    way = App.Vector(*way).normalize()
    return "edge:{}".format(next(
        i for i, e in enumerate(kernel._require_body().Shape.Edges)
        if "Line" in e.Curve.TypeId and abs(abs((
            e.Vertexes[-1].Point - e.Vertexes[0].Point).normalize()
            .dot(way)) - 1) < 1e-6))


def _wedge(kernel):
    """Un coin : 20 de haut, sa pente à 45° descend vers +X ; 20 de large.
    Une arête suit (1, 0, -1)."""
    kernel.new_part("Extrusion inclinée")
    kernel.add_pad(20, sketch=_outline(
        kernel, [(0, 0), (20, 0), (0, 20)], plane="XZ"), midplane=True)
    return _tip(kernel).Name


def _hidden(kernel, name):
    return [o.Name for o in kernel._doc.Objects
            if getattr(o, "FreeSolidThinOwner", "") == name]


def _state(kernel, name):
    return kernel._extrude_state(kernel._doc.getObject(name))


def p380_extrusion_le_long_d_un_axe(self, mark, report, etat):
    mark("p380: extrusion et enlèvement le long d'une arête ou d'un axe")
    base = _wedge(self)
    slope = _edge(self, (1, 0, -1))
    # L'arête descend, l'esquisse regarde vers le haut : l'extrusion monte
    # quand même, et part vers -X.
    made = _run(self, "add_pad", sketch=_rect(self, 100, -5, 110, 5),
                length=10 * _R2, axis=slope, bodies=[])
    name = _tip(self).Name
    steps = {
        "creee": made.get("ok") is True and _tool(self) == [90, 110, 0, 10],
        "volume": _near(_tip(self).AddSubShape.Volume, 1000),
        "etat": _state(self, name)["axis"] == slope,
        "inversee": _edit(self, name, reversed=True).get("ok") is True
        and _tool(self) == [100, 120, -10, 0],
        "milieu": _edit(self, name, midplane=True).get("ok") is True
        and _tool(self) == [95, 115, -5, 5],
    }
    report["p380_arete"] = all(steps.values()) or steps

    # La flèche de la vue suit la direction, à la réédition comme sur la face.
    _edit(self, name, midplane=False, reversed=False)
    drag = self.feature_drag_info(name)["drag"]
    top = next(i for i, f in enumerate(self._require_body().Shape.Faces)
               if _near(f.CenterOfMass.z, 10) and _near(f.CenterOfMass.x, 95))
    pull = self.face_drag_info(top)["drag"] or {}
    arrows = {
        "bout": [round(v, 3) for v in drag["point"]] == [95, 0, 10],
        "sens": [round(v * _R2, 3) for v in drag["normal"]] == [-1, 0, 1],
        "face": pull.get("feature") == name
        and _near(pull.get("factor", 0), _R2),
    }
    report["p380_fleche"] = all(arrows.values()) or arrows

    # Un axe d'origine de travers est refusé, un parallèle est la normale.
    before = _volume(self)
    sketch = _rect(self, 200, -5, 210, 5)
    refused = _run(self, "add_pad", sketch=sketch, length=10, axis="X",
                   bodies=[])
    curved = _run(self, "add_pad", sketch=sketch, length=10, axis="edge:999",
                  bodies=[])
    fresh = _run(self, "add_pad", sketch=sketch, length=10, merge=False,
                 axis=slope)
    refusals = {
        "parallele": "parallèle" in str(refused.get("error")),
        "inconnue": "arête inconnue" in str(curved.get("error")),
        "nouveau_corps": "choisissez un axe" in str(fresh.get("error")),
        "intacte": _near(_volume(self), before)
        and not [o for o in self._doc.Objects
                 if o.Name.startswith("Pull") and o.FreeSolidThinOwner
                 != name],
        "droite": _run(self, "add_pad", sketch=sketch, length=10, axis="Z",
                       bodies=[]).get("ok") is True
        and _tool(self) == [200, 210, 0, 10],
    }
    report["p380_refus"] = all(refusals.values()) or refusals

    # Départ à distance, arrêt à une face, à un sommet, à un corps : tous le
    # long de la direction.
    ends = {}
    if self.ping()["extrude_start"]:
        name = _tip(self).Name
        ends["distance"] = (
            _edit(self, name, axis=slope, start="distance",
                  start_offset=5 * _R2, length=5 * _R2).get("ok") is True
            and _tool(self) == [190, 205, 5, 10])
        _edit(self, name, start="esquisse")
    _wedge(self)
    slope = _edge(self, (1, 0, -1))
    ends["sommet"] = _run(
        self, "add_pad", sketch=_rect(self, 100, -5, 110, 5), cond="sommet",
        vertex=[0, 10, 20], axis=slope, bodies=[]).get("ok") is True and (
            _tool(self) == [80, 110, 0, 20])
    _run(self, "undo")
    self.add_pad(4, sketch=_rect(self, 50, -20, 130, 20,
                                 datum=_plane_at(self, 30)), merge=False)
    roof = self._require_body().Name
    self.set_active_body(next(b.Name for b in self._history_bodies()
                              if b.Name != roof))
    ends["corps"] = _run(
        self, "add_pad", sketch=_rect(self, 100, -5, 110, 5), cond="corps",
        to_body=roof, axis=slope, bodies=[]).get("ok") is True and (
            _tool(self) == [70, 110, 0, 30])
    report["p380_depart_et_arrets"] = all(ends.values()) or ends

    # Enlèvement « à travers tout » : il creuse, incliné, tous les corps.
    self.new_part("Enlèvement incliné")
    self.add_pad(20, sketch=_rect(self, -50, -50, 50, 50))
    self.add_pad(20, sketch=_rect(self, -100, -50, 50, 50,
                                  datum=_plane_at(self, -40)), merge=False)
    under = self._require_body()
    first = next(b for b in self._history_bodies() if b is not under)
    self.set_active_body(first.Name)

    axis = _slanted_axis(self)
    cut = _run(self, "add_pocket", sketch=_rect(
        self, -5, -5, 5, 5, datum=_plane_at(self, 20)), axis=axis)
    lost = [150 * 100 * 20 - under.Shape.Volume,
            100 * 100 * 20 - first.Shape.Volume]
    report["p380_enlevement"] = (
        cut.get("ok") is True and all(_near(v, 2000, 0.01) for v in lost)
        or [cut.get("error"), lost])
    etat.p380 = base


def _plane_at(kernel, z):
    tree = kernel.add_datum_plane(base="XY", offset=z)
    return [f["name"] for f in tree["features"]
            if f["type"] == "PartDesign::Plane"][-1]


def _slanted_axis(kernel):
    """Un axe de référence le long de (1, 0, 1), par deux points posés hors
    de la pièce ; son jeton."""
    names = []
    for x, z in ((0, 0), (20, 20)):
        point = kernel._require_body().newObject("PartDesign::Point",
                                                 "DatumPoint")
        point.Placement.Base = kernel._app().Vector(x, 0, z)
        names.append(point.Name)
    tree = kernel.add_datum_axis(points=[{"datum": n} for n in names])
    return "datum:" + [f["name"] for f in tree["features"]
                       if f["type"] == "PartDesign::Line"][-1]


def p381_direction_reeditee_et_suivie(self, mark, report, etat):
    mark("p381: direction d'une extrusion, rééditée et suivie")
    import os
    import tempfile
    base = _wedge(self)
    slope = _edge(self, (1, 0, -1))
    self.add_pad(10, sketch=_rect(self, 100, -5, 110, 5), bodies=[])
    name = _tip(self).Name
    axis = _slanted_axis(self)
    straight = _tool(self)
    trip = {
        "droite": _state(self, name)["axis"] is None,
        "axe_apres_elle": _edit(self, name, axis=axis).get("ok") is False,
        "arete": _edit(self, name, axis=slope,
                       length=10 * _R2).get("ok") is True
        and _tool(self) == [90, 110, 0, 10],
        "annulee": _run(self, "undo").get("ok") is True
        and _tool(self) == straight and _state(self, name)["axis"] is None,
        "retablie": _run(self, "redo").get("ok") is True
        and _state(self, name)["axis"] == slope,
        "retour": _edit(self, name, axis=None, length=10).get("ok") is True
        and _tool(self) == straight and not _hidden(self, name),
    }
    report["p381_reeditee"] = all(trip.values()) or trip

    # La pente change : l'extrusion la suit, après réouverture aussi.
    _edit(self, name, axis=slope, length=10)
    sketch = self._doc.getObject(base).Profile[0].Name
    handle, path = tempfile.mkstemp(suffix=".FCStd")
    os.close(handle)
    self.save_part(path)
    self.open_part(path)
    os.unlink(path)
    sketch = self._doc.getObject(sketch)
    for index, geo in enumerate(sketch.Geometry):
        for spot, point in ((1, geo.StartPoint), (2, geo.EndPoint)):
            if point.y > 1:
                sketch.moveGeometry(index, spot, self._app().Vector(0, 40, 0))
    self._recompute()
    way = self._pull_way(self._doc.getObject(name))
    report["p381_suit_l_arete"] = (
        _near(way.x, -1 / math.sqrt(5)) and _near(way.z, 2 / math.sqrt(5))
        or [round(v, 4) for v in way])

    # Un axe de référence : il ne se supprime plus, il se renomme.
    second = _run(self, "add_pad", sketch=_rect(self, 200, -5, 210, 5),
                  length=10 * _R2, axis=axis, bodies=[])
    along = _tip(self).Name
    state = _state(self, along)
    kept = {
        "creee": second.get("ok") is True
        and _tool(self) == [200, 220, 0, 10],
        "etat": state["axis"] == axis and bool(state["axis_label"]),
        "garde": "sert d'axe" in str(_run(
            self, "delete_feature", feature=axis[6:]).get("error")),
        # Un corps neuf garde un axe, pas une arête de la pièce.
        "sort": _edit(self, along, merge=False).get("ok") is True
        and _state(self, along)["axis"] == axis,
    }
    self.set_active_body(self._doc.getObject(name)
                         .getParentGeoFeatureGroup().Name)
    kept["arete_reste"] = "choisissez un axe" in str(
        _edit(self, name, merge=False).get("error"))
    kept["supprimee"] = (
        _run(self, "delete_feature", feature=along).get("ok") is True
        and not _hidden(self, along)
        and _run(self, "delete_feature", feature=axis[6:]).get("ok") is True)
    report["p381_axe_de_reference"] = all(kept.values()) or kept

    # Collée, la copie garde la direction ; une répétition variable refuse.
    pasted = _run(self, "paste_feature", feature=name, plane="XY")
    twin = _tip(self)
    copy = {
        "collee": pasted.get("ok") is True and twin.Name != name,
        "direction": self._pull_way(twin) is not None
        and self._pull_line(twin) is not self._pull_line(
            self._doc.getObject(name)),
        "parallele": _run(self, "paste_feature", feature=name,
                          plane="XZ").get("ok") is False,
    }
    report["p381_collee"] = all(copy.values()) or copy

    # Paroi mince : elle suit la direction, sans extrémités fermées.
    thin = {"type": "un", "thickness": 1}
    wall = {
        "mince": _edit(self, name, thin=thin).get("ok") is True
        and self._pull_way(self._doc.getObject(name)) is not None,
        "fermee": _edit(self, name, thin={**thin, "caps": 1}).get("ok")
        is False,
        "pleine": _edit(self, name, thin=None).get("ok") is True
        and _state(self, name)["axis"] is not None,
        "droite": _edit(self, name, axis=None).get("ok") is True,
    }
    report["p381_paroi_mince"] = all(wall.values()) or wall


def p382_enlevement_qui_garde_l_interieur(self, mark, report, etat):
    mark("p382: enlèvement qui garde l'intérieur du profil")

    def block():
        self.new_part("Garder l'intérieur")
        self.add_pad(20, sketch=_rect(self, -50, -50, 50, 50))
        return _tip(self).Name

    def ring(datum):
        name = self.sketch_start(datum=datum)["sketch"]
        corners = [(-20, -20), (20, -20), (20, 20), (-20, 20)]
        for start, end in zip(corners, corners[1:] + corners[:1]):
            self.sketch_add_line(name, *start, *end)
        self.sketch_add_circle(name, 0, 0, 5)
        self.sketch_finish(name)
        return name

    base = block()
    hole = math.pi * 25
    sketch = ring(_plane_at(self, 20))
    made = _run(self, "add_pocket", sketch=sketch, keep_inside=True)
    name = _tip(self).Name
    square = next(i for i, c in enumerate(self.sketch_contours(
        sketch)["contours"]) if c["edges"] == 4)
    steps = {
        "travers": made.get("ok") is True
        and _near(_volume(self), 20 * (1600 - hole)),
        "etat": _state(self, name)["keep_inside"] is True,
        "borgne": _edit(self, name, cond="borgne", length=5).get("ok") is True
        and _near(_volume(self), 150000 + 5 * (1600 - hole)),
        "contour": _run(self, "set_profile_contours", feature=name,
                        contours=[square]).get("ok") is True
        and _near(_volume(self), 150000 + 5 * 1600),
        "tous": _run(self, "set_profile_contours", feature=name,
                     contours=[]).get("ok") is True
        and _near(_volume(self), 150000 + 5 * (1600 - hole)),
        "inverse": _edit(self, name, keep_inside=False).get("ok") is True
        and _near(_volume(self), 200000 - 5 * (1600 - hole))
        and not _hidden(self, name),
        "revient": _edit(self, name, keep_inside=True).get("ok") is True
        and _near(_volume(self), 150000 + 5 * (1600 - hole)),
        "annulee": _run(self, "undo").get("ok") is True
        and _state(self, name)["keep_inside"] is False,
    }
    _run(self, "redo")
    report["p382_garde_l_interieur"] = all(steps.values()) or steps

    # Une pièce agrandie bien au-delà du premier cadre est encore dégagée.
    grown = self._doc.getObject(base).Profile[0]
    for index, geo in enumerate(list(grown.Geometry)):
        for spot, p in ((1, geo.StartPoint), (2, geo.EndPoint)):
            grown.moveGeometry(index, spot, self._app().Vector(
                math.copysign(500, p.x), math.copysign(500, p.y), 0))
    self._recompute()
    follow = {
        "piece": _near(_volume(self),
                       1e6 * 15 + 5 * (1600 - hole), 0.1),
        "esquisse": None,
    }
    circle = next(i for i, g in enumerate(self._doc.getObject(
        sketch).Geometry) if g.TypeId == "Part::GeomCircle")
    self._doc.getObject(sketch).delGeometry(circle)
    self._recompute()
    follow["esquisse"] = _near(_volume(self), 1e6 * 15 + 5 * 1600, 0.1)
    report["p382_suit"] = all(follow.values()) or follow

    # Ce qu'il refuse, sans rien changer.
    before = _volume(self)
    refusals = {
        "suivant": _edit(self, name, cond="suivant").get("ok") is False,
        "mince": _edit(self, name, thin={"type": "un",
                                         "thickness": 1}).get("ok") is False,
        "a_cote": "ne resterait" in str(_run(
            self, "add_pocket", keep_inside=True, sketch=_rect(
                self, 900, 0, 910, 10, datum=_plane_at(
                    self, 20))).get("error")),
        "extrusion": _edit(self, base, keep_inside=True).get("ok") is False,
        "intacte": _near(_volume(self), before, 0.1),
        "supprimee": _run(self, "delete_feature", feature=name).get("ok")
        is True and not _hidden(self, name),
    }
    report["p382_refus"] = all(refusals.values()) or refusals

    # Les autres corps restent entiers, sauf ceux qu'on lui donne ; le long
    # d'un axe, il garde un prisme incliné.
    block()
    self.add_pad(20, sketch=_rect(self, 60, -10, 80, 10), merge=False)
    other = self._require_body()
    first = next(b for b in self._history_bodies() if b is not other)
    self.set_active_body(first.Name)
    axis = _slanted_axis(self)
    top = _plane_at(self, 20)
    made = _run(self, "add_pocket", keep_inside=True, axis=axis,
                sketch=_rect(self, -10, -10, 10, 10, datum=top))
    name = _tip(self).Name
    several = {
        "seul": made.get("ok") is True and _near(_volume(self), 8000)
        and _box(self) == [-30, 10, -10, 10, 0, 20]
        and _near(other.Shape.Volume, 8000),
        "donne": _edit(self, name, length=5, cond="borgne", axis=None,
                       bodies=[other.Name]).get("ok") is True
        and _near(other.Shape.Volume, 6000)
        and _near(_volume(self), 152000),
    }
    report["p382_corps_et_direction"] = all(several.values()) or several


def p383_decalage_le_long_d_un_axe(self, mark, report, etat):
    mark("p383: jusqu'à la face le long d'une pente, décalage du bon côté")
    seen = []
    # Le profil se projette sur la face d'arrivée (10) ou à côté (-15).
    for op, level, x0 in (("add_pad", 20, 10), ("add_pad", 20, -15),
                          ("add_pocket", 30, 10), ("add_pocket", 30, -15)):
        self.new_part("Décalage oblique")
        self.add_pad(40, midplane=True, sketch=_outline(
            self, [(0, 20), (60, 20), (60, 30), (10, 30)], plane="XZ"))
        face = next(i for i, f in enumerate(self._require_body().Shape.Faces)
                    if abs(f.BoundBox.ZMin - level) < 1e-6
                    and abs(f.BoundBox.ZMax - level) < 1e-6)
        out = _run(self, op, axis=_edge(self, (1, 0, 1)), cond="face",
                   face=face, offset=3,
                   sketch=_rect(self, x0, -5, x0 + 10, 5))
        tip = _tip(self)
        # Le décalage se compte le long de la pente, à 45°.
        seen.append(out.get("ok") is True
                    and _near(_tool(self)[3], level - 3 / _R2)
                    and _near(self._extrude_state(tip)["offset"], 3))
        out = _edit(self, tip.Name, offset=-3)
        seen.append(out.get("ok") is True
                    and _near(_tool(self)[3], level + 3 / _R2)
                    and _near(self._extrude_state(tip)["offset"], -3))
    report["p383_avant_ou_au_dela"] = seen == [True] * 8
