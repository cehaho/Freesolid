"""Étapes du selftest : défauts relevés en modélisant des pièces courantes
(docs/parcours.md, section 23).

Méthodes de ``Kernel`` appelées par ``_etapes()``.
"""

import math


def _run(kernel, op, **params):
    from engine.kernel import dispatch
    return dispatch(kernel, op, params)


def _near(a, b, tol=1e-2):
    return abs(a - b) < tol


def _shape(kernel):
    return kernel._require_body().Shape


def _rectangles(kernel, *boxes, **where):
    name = kernel.sketch_start(**(where or {"plane": "XY"}))["sketch"]
    for box in boxes:
        kernel.sketch_add_rectangle(name, *box)
    kernel.sketch_finish(name)
    return name


def _top(kernel, z):
    return next(i for i, f in enumerate(_shape(kernel).Faces)
                if f.findPlane() and abs(f.CenterOfMass.z - z) < 1e-4
                and f.normalAt(0, 0).z > 0.9)


def p580_convertir_un_bord_en_depouille(self, mark, report, etat):
    mark("p580: projeter le bord d'un boîtier en dépouille, décaler, lèvre")
    import Part
    self.new_part("Boîtier en dépouille")
    _rectangles(self, (-50, -30, 50, 30))
    self.add_pad(30)
    sides = [i for i, f in enumerate(_shape(self).Faces)
             if abs(f.normalAt(0, 0).z) < 0.01]
    self.add_draft(faces=sides, angle=2, neutral="XY")
    corners = [i for i, e in enumerate(_shape(self).Edges)
               if abs(e.Vertexes[0].Z - e.Vertexes[1].Z) > 20]
    self.add_fillet(radius=6, edges=corners)
    self.add_thickness(thickness=2, faces=[_top(self, 30)])
    rim = _shape(self).Faces[_top(self, 30)]
    name = self.sketch_start(face=_top(self, 30))["sketch"]
    state = self.sketch_convert(name)
    sk = self._get_sketch(name)
    wires = [Part.Wire(c) for c in Part.sortEdges(
        [g.toShape() for g in sk.Geometry])]
    areas = sorted(Part.Face(w).Area for w in wires)
    report["p580_bord_entier"] = (
        state["converted"] == 16 and state["skipped"] == 0
        and len(wires) == 2 and all(w.isClosed() for w in wires)
        and _near(areas[1] - areas[0], rim.Area))
    # La lèvre : le contour intérieur, décalé de la moitié de la paroi.
    inner = min(wires, key=lambda w: Part.Face(w).Area)
    points = [v.Point for v in inner.Vertexes]
    geos = [i for i, g in enumerate(sk.Geometry)
            if any((g.StartPoint - p).Length < 1e-5 for p in points)]
    before = _shape(self).Volume
    self.sketch_offset(name, geos, 1)
    for gid in sorted(set(range(16)) - set(geos), reverse=True):
        self.sketch_delete_geo(name, gid)
    self.sketch_finish(name)
    self.add_pad(1.5, sketch=name)
    band = inner.makeOffset2D(1, 2)
    wide = abs(Part.Face(Part.Wire(band.Edges)).Area
               - Part.Face(inner).Area)
    report["p580_levre"] = (
        len(geos) == 8 and _shape(self).isValid()
        and _near(_shape(self).Volume - before, 1.5 * wide, 0.5))


def p581_paroi_mince_et_contours(self, mark, report, etat):
    mark("p581: paroi mince sur des contours choisis")
    good = []
    thin = {"type": "un", "thickness": 1, "reversed": True}
    for plane in ("XY", "XZ"):
        self.new_part("Mince choisie")
        sk = _rectangles(self, (0, 0, 40, 30), (5, 5, 35, 25), plane=plane)
        self.add_pad(5, sketch=sk, contours=[0], thin=thin)
        pad = self._thin_owner(self._require_body().Tip)
        big = 5 * (40 * 30 - 38 * 28)
        small = 5 * (30 * 20 - 28 * 18)
        good.append(_near(_shape(self).Volume, big)
                    and self._profile_entry(pad)["used"] == [0])
        # Réédition : l'autre contour, puis les deux, puis plein.
        self.set_profile_contours(pad.Name, [1])
        good.append(_near(_shape(self).Volume, small))
        edited = _run(self, "set_params", feature=pad.Name,
                      values={"thin": dict(thin, type="milieu",
                                           reversed=False)})
        good.append(edited.get("ok") and _near(
            _shape(self).Volume, 5 * (31 * 21 - 29 * 19))
            and self._profile_entry(pad)["used"] == [1])
        edited = _run(self, "set_params", feature=pad.Name,
                      values={"thin": None})
        good.append(edited.get("ok")
                    and _near(_shape(self).Volume, 5 * 600)
                    and self._profile_entry(pad)["used"] == [1])
        edited = _run(self, "set_params", feature=pad.Name,
                      values={"thin": thin})
        good.append(edited.get("ok") and _near(_shape(self).Volume, small))
        # Les deux, l'un dans l'autre : refusé, rien ne change.
        both = _run(self, "set_profile_contours", feature=pad.Name,
                    contours=[])
        good.append(not both.get("ok") and "l'un dans l'autre"
                    in str(both.get("error"))
                    and self._profile_entry(pad)["used"] == [1]
                    and _near(_shape(self).Volume, small))
    # Un cercle choisi parmi d'autres garde son côté ; extrémités fermées.
    for plane in ("XY", "XZ"):
        self.new_part("Cercle mince")
        name = self.sketch_start(plane=plane)["sketch"]
        self.sketch_add_circle(name, 0, 0, 10)
        self.sketch_add_circle(name, 40, 0, 5)
        self.sketch_finish(name)
        self.add_pad(10, sketch=name, contours=[0],
                     thin={"type": "un", "thickness": 2, "reversed": True,
                           "caps": 1})
        good.append(_near(_shape(self).Volume,
                          math.pi * (100 * 10 - 64 * 8)))
    self.add_pad(10, sketch=name, contours=[1], merge=False,
                 thin={"type": "un", "thickness": 2})
    good.append(_near(_shape(self).Volume, math.pi * 10 * (49 - 25)))
    report["p581_mince_contours"] = all(good)
    if not all(good):
        report["p581_detail"] = str(good)


def p582_enlevement_a_vide(self, mark, report, etat):
    mark("p582: un enlèvement qui n'ôte rien est refusé")
    self.new_part("Enlèvement à vide")
    _rectangles(self, (-20, -15, 20, 15))
    self.add_pad(10)
    sk = _rectangles(self, (-5, -5, 5, 5))
    features = len(self.get_tree()["features"])
    empty = _run(self, "add_pocket", through=True, sketch=sk)
    message = str(empty.get("error"))
    same = (_near(_shape(self).Volume, 12000)
            and len(self.get_tree()["features"]) == features)
    good = _run(self, "add_pocket", through=True, sketch=sk, reversed=True)
    report["p582_enlevement_a_vide"] = (
        not empty.get("ok") and "rien à enlever" in message and same
        and good.get("ok") and _near(_shape(self).Volume, 11000))
    # À côté du corps actif, mais dans un autre : permis.
    self.add_body()
    _rectangles(self, (100, 0, 120, 20))
    self.add_pad(10)
    sk = _rectangles(self, (-20, -15, -15, -10))
    other = _run(self, "add_pocket", through=True, sketch=sk, reversed=True)
    report["p582_autre_corps"] = bool(other.get("ok"))


def p583_percage_face_inclinee(self, mark, report, etat):
    mark("p583: perçage coté sur une face inclinée")
    self.new_part("Face inclinée")
    name = self.sketch_start(plane="XZ")["sketch"]
    corners = [(0, 0), (60, 0), (60, 10), (25, 10), (10, 45), (0, 45)]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        self.sketch_add_line(name, *a, *b)
    self.sketch_finish(name)
    self.add_pad(40, midplane=True)
    face = next(i for i, f in enumerate(_shape(self).Faces)
                if abs(f.normalAt(0, 0).x) > 0.1
                and abs(f.normalAt(0, 0).z) > 0.1)
    # x tapé : z suit la pente (35 pour 15).
    self.add_hole(5, through=True, face=face, points=[[16, 4, 31]],
                  dims=[True])
    hole = self._require_body().Tip
    place = self._hole_positions(hole)
    point = place["points"][0]
    report["p583_percage_incline"] = (
        all(_near(a, b) for a, b in zip(point, (16, 4, 31)))
        and _shape(self).isValid())


def p584_mince_contours_emboites(self, mark, report, etat):
    mark("p584: paroi mince, contours emboîtés refusés, séparés admis")
    good = []
    thin = {"type": "un", "thickness": 1}
    nested = ((0, 0, 40, 30), (5, 5, 35, 25))
    for more in ({}, {"reversed": True}, {"type": "milieu"},
                 {"type": "deux", "thickness2": 2}, {"caps": 1}):
        self.new_part("Emboîtés")
        sk = _rectangles(self, *nested)
        both = _run(self, "add_pad", length=5, sketch=sk,
                    thin=dict(thin, **more))
        good.append(not both.get("ok")
                    and "l'un dans l'autre" in str(both.get("error"))
                    and _shape(self).isNull())
    # Un plein à trou devient mince : un contour d'abord, comme le panneau.
    self.add_pad(5, sketch=sk)
    pad = self._require_body().Tip
    full = _run(self, "set_params", feature=pad.Name, values={"thin": thin})
    good.append(not full.get("ok") and _near(_shape(self).Volume, 3000))
    self.set_profile_contours(pad.Name, [0])
    edited = _run(self, "set_params", feature=pad.Name,
                  values={"thin": thin})
    good.append(edited.get("ok")
                and _near(_shape(self).Volume, 5 * (42 * 32 - 1200)))
    for reverse, area in ((False, 188), (True, 172)):
        self.new_part("Séparés")
        _rectangles(self, (0, 0, 40, 30), (50, 0, 60, 10))
        self.add_pad(5, thin=dict(thin, reversed=reverse))
        good.append(_near(_shape(self).Volume, 5 * area))
    report["p584_mince_emboites"] = all(good)
    if not all(good):
        report["p584_detail"] = str(good)
