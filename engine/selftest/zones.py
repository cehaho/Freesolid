"""Étapes du selftest : zones d'une esquisse, entre des traits qui se
croisent (``engine/sketchzones.py``).

Méthodes de ``Kernel`` appelées par ``_etapes()``.
"""

import math

_DISC = math.pi * 25


def _run(kernel, op, **params):
    from engine.kernel import dispatch
    return dispatch(kernel, op, params)


def _near(a, b, tol=1e-2):
    return abs(a - b) < tol


def _volume(kernel):
    return kernel._require_body().Shape.Volume


def _crossed(kernel, plane="XY"):
    """Un rectangle 40 x 30, coupé à 10 par une ligne qui le déborde, un
    cercle de 5 à cheval sur elle : quatre zones."""
    name = kernel.sketch_start(plane=plane)["sketch"]
    kernel.sketch_add_rectangle(name, 0, 0, 40, 30)   # 0..3
    kernel.sketch_add_line(name, -5, 10, 45, 10)      # 4
    kernel.sketch_add_circle(name, 20, 10, 5)         # 5
    kernel.sketch_finish(name)
    return name


def _edit(kernel, sketch, op, **params):
    """Un geste dans l'esquisse, puis sa sortie ; le message d'un refus."""
    kernel.sketch_edit(sketch)
    done = _run(kernel, op, sketch=sketch, **params)
    if not done.get("ok"):
        return done.get("error")
    return _run(kernel, "sketch_finish", sketch=sketch).get("error")


def _pad(kernel):
    return kernel._thin_owner(kernel._require_body().Tip)


def _used(kernel, name):
    return next(f for f in kernel.get_tree()["features"]
                if f["name"] == name)


def p530_zones_d_esquisse(self, mark, report, etat):
    from engine.kernel import dispatch
    mark("p530: extruder une zone entre des traits qui se croisent")
    self.new_part("Zones")
    name = _crossed(self, "XZ")
    zones = self.sketch_zones(name)
    areas = [z["area"] for z in zones["zones"]]
    order = sorted(range(len(areas)), key=areas.__getitem__)
    small, low, high = order[0], order[2], order[3]
    whole = _run(self, "add_pad", length=10, sketch=name)
    ghost = dispatch(self, "preview", {"op": "add_pad", "params": {
        "length": 10, "sketch": name, "zones": [high]}})
    made = _run(self, "add_pad", length=10, sketch=name, zones=[high])
    one = _volume(self)
    box = self._require_body().Shape.BoundBox
    pad = _pad(self).Name
    row = _used(self, pad)
    listed = row["profile"]["zones"]
    # Deux zones voisines : une seule face dessus, pas de couture.
    both = _run(self, "set_profile_zones", feature=pad, zones=[low, high])
    two = _volume(self)
    faces = len(self._require_body().Shape.Faces)
    thin = _run(self, "add_pad", length=5, sketch=name, zones=[small],
                thin={"type": "un", "thickness": 1})
    unknown = _run(self, "set_profile_zones", feature=pad, zones=[9])
    report["p530_zones"] = {
        "quatre": len(areas) == 4 and zones["open"] is True
        and _near(sum(areas), 1200),
        "entiere_refusee": whole.get("ok") is not True,
        "apercu": ghost.get("ok") is True,
        "une": made.get("ok") is True and listed == [high]
        and _near(one, (800 - _DISC / 2) * 10)
        # Du côté de la normale de l'esquisse, comme l'esquisse entière.
        and _near(box.YMin, -10) and _near(box.YMax, 0),
        # L'esquisse se range sous sa fonction, et n'est plus libre.
        "rangee": [c["name"] for c in row["children"]] == [name]
        and name in row["deps"] and not self._free_sketches(),
        "deux": both.get("ok") is True
        and _near(two, (1200 - _DISC) * 10) and faces == 7,
        "paroi_mince_refusee": thin.get("ok") is not True,
        "zone_inconnue_refusee": unknown.get("ok") is not True,
    }
    report["p530_zones_d_esquisse"] = all(report["p530_zones"].values())


def p531_zones_suivent_l_esquisse(self, mark, report, etat):
    mark("p531: une zone suit les cotes et les traits de l'esquisse")
    self.new_part("Zones suivies")
    name = _crossed(self)
    areas = [z["area"] for z in self.sketch_zones(name)["zones"]]
    self.add_pad(10, sketch=name, zones=[areas.index(max(areas))])
    pad = _pad(self)
    # Un congé d'une arête d'après : elle reste la même.
    edge = next(i for i, e in enumerate(pad.Shape.Edges)
                if all(_near(v.X, 40) and _near(v.Y, 30)
                       for v in e.Vertexes))
    self.add_fillet(edges=[edge], radius=3)
    corner = (9 - math.pi * 9 / 4) * 10
    seen = {}
    seen["diametre"] = (
        _edit(self, name, "sketch_dim", geo=5, value=16) is None
        and _near(_volume(self), (800 - math.pi * 32) * 10 - corner))
    seen["hauteur"] = (
        _edit(self, name, "sketch_dim", geo=1, value=36) is None
        and _volume(self) > 800 * 10
        and "Invalid" not in (_pad(self).State or ()))
    before = _volume(self)
    # Un trou dans la zone : il y est percé.
    high = self._require_body().Shape.BoundBox.YMax
    seen["trou"] = (
        _edit(self, name, "sketch_add_circle", cx=8, cy=high - 6, r=2) is None
        and _near(_volume(self), before - math.pi * 4 * 10))
    # Coupée en deux, elle ne se devine pas : la fonction le dit.
    cut = _edit(self, name, "sketch_add_line", x1=-9, y1=high - 1.5, x2=70,
                y2=high - 1.5)
    row = _used(self, pad.Name)
    seen["coupee"] = (bool(cut) and "zone choisie" in cut
                      and row["error"] is True
                      and row["profile"]["zones"] == [])
    areas = [z["area"] for z in self.sketch_zones(name)["zones"]]
    again = _run(self, "set_profile_zones", feature=pad.Name,
                 zones=[areas.index(max(areas))])
    seen["rechoisie"] = (again.get("ok") is True
                         and _used(self, pad.Name)["error"] is False)
    report["p531_suivi"] = seen
    report["p531_zones_suivent_l_esquisse"] = all(seen.values())


def p532_zones_des_autres_fonctions(self, mark, report, etat):
    mark("p532: zones d'un enlèvement, d'une révolution, d'un autre corps")
    seen = {}

    def block():
        self.new_part("Bloc à zones")
        base = self.sketch_start(plane="XZ")["sketch"]
        self.sketch_add_rectangle(base, -50, -50, 50, 50)
        self.sketch_finish(base)
        self.add_pad(20, sketch=base, midplane=True)
        name = _crossed(self, "XZ")
        areas = [z["area"] for z in self.sketch_zones(name)["zones"]]
        return name, areas.index(max(areas)), _volume(self)

    area = 800 - _DISC / 2
    name, high, start = block()
    self.add_pocket(5, sketch=name, zones=[high])
    seen["enlevement"] = _near(start - _volume(self), area * 5)
    name, high, start = block()
    self.add_pocket(5, sketch=name, zones=[high], keep_inside=True)
    grew = _edit(self, name, "sketch_dim", geo=5, value=16)
    seen["garder_l_interieur"] = grew is None and not any(
        f["name"] == name for f in self.get_tree()["features"]) and _near(
        start - _volume(self), (10000 - (800 - math.pi * 32)) * 5)
    name, high, start = block()
    self.add_pad(7, sketch=name, zones=[high], merge=False)
    seen["autre_corps"] = _near(_volume(self), area * 7)
    name, high, start = block()
    self.add_groove(360, sketch=name, zones=[high], axis="vertical")
    groove = _pad(self)
    once = start - _volume(self)
    self.set_params(groove.Name, {"axis": "horizontal"})
    self.set_params(groove.Name, {"axis": "vertical"})
    back = start - _volume(self)
    seen["revolution"] = (
        self._revolution_axis_token(groove) == "vertical"
        and once > 0 and _near(once, back))
    report["p532_zones"] = seen
    report["p532_zones_des_autres_fonctions"] = all(seen.values())


def p533_zones_gardees(self, mark, report, etat):
    mark("p533: zones annulées, enregistrées, collées, rendues")
    import os
    import tempfile
    seen = {}
    self.new_part("Zones gardées")
    name = _crossed(self)
    areas = [z["area"] for z in self.sketch_zones(name)["zones"]]
    order = sorted(range(len(areas)), key=areas.__getitem__)
    self.add_pad(10, sketch=name, zones=[order[3]])
    pad = _pad(self).Name
    first = _volume(self)
    _run(self, "set_profile_zones", feature=pad, zones=[order[2]])
    other = _volume(self)
    _run(self, "undo")
    seen["annuler"] = (_near(_volume(self), first)
                       and _near(other, (400 - _DISC / 2) * 10)
                       and _used(self, pad)["profile"]["zones"] == [order[3]])
    _run(self, "paste_feature", feature=pad, plane="YZ")
    pads = [f for f in self.get_tree()["features"] if f["type_key"] == "pad"]
    seen["coller"] = (len(pads) == 2 and all(
        f["profile"]["zones"] == [order[3]] for f in pads))
    path = os.path.join(tempfile.mkdtemp(), "zones.FCStd")
    self.save_part(path)
    self.open_part(path)
    before = _volume(self)
    seen["rouvrir"] = (
        _used(self, pad)["profile"]["zones"] == [order[3]]
        and _edit(self, name, "sketch_dim", geo=5, value=16) is None
        and _near(before - _volume(self), (math.pi * 32 - _DISC / 2) * 10,
                  30))
    contour = _run(self, "set_profile_contours", feature=pad, contours=[0])
    seen["contour"] = (contour.get("ok") is True
                       and _used(self, pad)["profile"]["zones"] is None
                       and not any(getattr(o, self._ZONES_OF, None) is not None
                                   and o.FreeSolidThinOwner == pad
                                   for o in self._doc.Objects))
    report["p533_gardees"] = seen
    report["p533_zones_gardees"] = all(seen.values())


def p534_zones_et_equations(self, mark, report, etat):
    mark("p534: zone avec une équation, et cotes selon la configuration")
    self.new_part("Zones pilotées")
    name = _crossed(self)
    self.sketch_edit(name)
    self.sketch_dim(name, 5, value=10)
    self.sketch_finish(name)
    self.set_variable("L", 5)
    areas = [z["area"] for z in self.sketch_zones(name)["zones"]]
    made = _run(self, "add_pad", length={"expr": "2*Variables.L"},
                sketch=name, zones=[areas.index(max(areas))])
    area = 800 - _DISC / 2
    seen = {"creation": made.get("ok") is True
            and _near(_volume(self), area * 10)}
    self.set_variable("L", 3)
    seen["variable"] = _near(_volume(self), area * 6)
    # Le cercle grossit dans une configuration : la zone le suit.
    self.add_configuration("Petit")
    self.add_configuration("Grand")
    key = next(row["key"] for row in self.configuration_table()["rows"]
               if row.get("dim") and row["values"]["Grand"] == 10)
    wide = _run(self, "set_configuration_values",
                values={"Grand": {key: 16}})
    self.activate_configuration("Grand")
    seen["grand"] = (wide.get("ok") is True
                     and _near(_volume(self), (800 - math.pi * 32) * 6))
    self.activate_configuration("Petit")
    seen["petit"] = _near(_volume(self), area * 6)
    report["p534_pilotees"] = seen
    report["p534_zones_et_equations"] = all(seen.values())
