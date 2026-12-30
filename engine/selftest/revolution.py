"""Étapes du selftest : révolution jusqu'à une face, à paroi mince.

Méthodes de ``Kernel`` appelées par ``_etapes()``.
"""

import math


def _ring(r1, r2, height, angle):
    """Volume d'un secteur d'anneau, en degrés."""
    return math.pi * (r2 * r2 - r1 * r1) * height * angle / 360


def _near(a, b, tol=0.01):
    return abs(a - b) < tol


def _outline(kernel, plane, points, closed=True):
    name = kernel.sketch_start(plane=plane)["sketch"]
    ends = points[1:] + (points[:1] if closed else [])
    for start, end in zip(points, ends):
        kernel.sketch_add_line(name, *start, *end)
    kernel.sketch_finish(name)
    return name


def _block(kernel, x0, y0, x1, y1, height):
    """Une pièce neuve : un bloc posé sur le Plan de dessus."""
    kernel.new_part("Révolution et face")
    kernel.add_pad(height, sketch=_outline(
        kernel, "XY", [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]))
    return kernel._require_body().Tip.Name


def _face_at_x(kernel, x):
    return next(i for i, f in enumerate(kernel._require_body().Shape.Faces)
                if abs(f.BoundBox.XMin - x) < 1e-4
                and abs(f.BoundBox.XMax - x) < 1e-4)


def _volume(kernel):
    return kernel._require_body().Shape.Volume


#: Un rectangle à côté de l'axe vertical, sur le Plan de face.
_PROFILE = [(10, 2), (20, 2), (20, 6), (10, 6)]


def p310_revolution_jusqu_a_la_face(self, mark, report, etat):
    mark("p310: révolution jusqu'à une face, ajout et enlèvement")
    import os
    import tempfile
    from engine.kernel import dispatch

    def run(op, **params):
        return dispatch(self, op, params)

    def edit(name, **values):
        return run("set_params", feature=name, values=values)

    base = _block(self, -30, -30, 0, 30, 10)
    near, far = _face_at_x(self, 0), _face_at_x(self, -30)
    profile = _outline(self, "XZ", _PROFILE)
    first = run("add_revolution", sketch=profile, cond="face", face=near)
    if not self.ping()["extrude_start"]:
        # FreeCAD 1.1 vide la pièce, ou y prend toute la pièce : refusé.
        report["p310_refus_avant_26"] = (
            first.get("ok") is False and _near(_volume(self), 18000))
        return

    # Un quart de tour jusqu'à la face, d'un côté comme de l'autre ; son
    # angle n'est plus une cote.
    turned = self._require_body().Tip
    name = turned.Name
    quarter = 18000 + _ring(10, 20, 4, 90)
    state = self._revolution_state(turned)
    steps = {
        "creee": first.get("ok") is True and _near(_volume(self), quarter),
        "etat": state["cond"] == "face"
        and state["face"] == near,
        "cotes": not self.get_params(name)["params"],
        "inversee": edit(name, reversed=True).get("ok") is True
        and _near(_volume(self), quarter)
        and self._require_body().Shape.BoundBox.YMin > -30.01,
        "refus": [edit(name, midplane=True).get("ok"),
                  edit(name, angle2=20).get("ok"),
                  edit(name, merge=False).get("ok"),
                  run("paste_feature", feature=name,
                      plane="YZ").get("ok")] == [False] * 4,
    }
    report["p310_ajout"] = all(steps.values()) or steps

    # Vers un angle, deux directions, et retour ; un refus ne ferme pas la
    # seconde direction, et l'annulation la rend.
    def two_ways():
        now = self._revolution_state(self._doc.getObject(name))
        return (now["cond"], now["angle"], now["angle2"]) == (
            "angle", 150, 20)
    trip = [edit(name, cond="angle", angle=150, angle2=20).get("ok") is True,
            two_ways(),
            _near(_volume(self), 18000 + _ring(10, 20, 4, 110)),
            "Arrival" not in [o.Name for o in self._require_body().Group],
            edit(name, cond="face").get("ok") is False, two_ways(),
            edit(name, cond="face", face=far).get("ok") is False,
            two_ways(),
            edit(name, cond="face", face=near).get("ok") is True,
            _near(_volume(self), quarter),
            run("undo").get("ok") is True, two_ways(),
            run("redo").get("ok") is True, _near(_volume(self), quarter)]
    report["p310_aller_retour"] = all(trip) or trip

    # Rouverte, elle suit encore la pièce ; supprimée, rien ne reste.
    handle, path = tempfile.mkstemp(suffix=".FCStd")
    os.close(handle)
    self.save_part(path)
    self.open_part(path)
    os.unlink(path)
    kept = [edit(base, length=20).get("ok") is True,
            _near(_volume(self), quarter + 18000),
            run("delete_feature", feature=name).get("ok") is True,
            _near(_volume(self), 36000),
            "Arrival" not in [o.Name for o in self._require_body().Group]]
    report["p310_rouverte"] = all(kept) or kept

    # Une face plane plus petite que le profil se prolonge ; un cylindre
    # non : FreeCAD tournerait au-delà sans rien dire.
    _block(self, -30, -15, 0, 15, 4)
    small = run("add_revolution", sketch=_outline(self, "XZ", _PROFILE),
                cond="face", face=_face_at_x(self, 0))
    covered = [small.get("ok") is True,
               _near(_volume(self), 3600 + _ring(10, 20, 4, 90))]
    self.new_part("Révolution et cylindre")
    disc = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_circle(disc, 0, 15, 8)
    self.sketch_finish(disc)
    self.add_pad(10, sketch=disc)
    post = self._require_body().Tip.Name
    round_face = next(
        i for i, f in enumerate(self._require_body().Shape.Faces)
        if f.Surface.TypeId == "Part::GeomCylinder")
    alone = _volume(self)
    tall = _outline(self, "XZ", [(10, 2), (20, 2), (20, 16), (10, 16)])
    missed = run("add_revolution", sketch=tall, cond="face", face=round_face)
    covered += [missed.get("ok") is False, _near(_volume(self), alone)]
    made = run("add_revolution", sketch=_outline(self, "XZ", _PROFILE),
               cond="face", face=round_face)
    joined = _volume(self)
    covered += [made.get("ok") is True, alone < joined,
                joined < alone + _ring(10, 20, 4, 90),
                edit(post, length=5).get("ok") is False,
                _near(_volume(self), joined)]
    report["p310_face_petite"] = all(covered) or covered

    # Un enlèvement, puis un second dans l'autre sens jusqu'à la même face,
    # déjà entamée.
    _block(self, -30, -30, 30, 30, 10)
    self.add_pocket(9, sketch=_outline(self, "XY", [
        (-25, -25), (0, -25), (0, 25), (-25, 25)]), reversed=True)
    left = _volume(self)
    profile = _outline(self, "XZ", _PROFILE)
    cuts = []
    for turn, way in enumerate((False, True), 1):
        done = run("add_groove", sketch=profile, cond="face",
                   face=_face_at_x(self, 0), reversed=way)
        cuts += [done.get("ok") is True,
                 _near(_volume(self), left - turn * _ring(10, 20, 4, 90))]
    report["p310_enlevement"] = all(cuts) or cuts


def p311_revolution_a_paroi_mince(self, mark, report, etat):
    mark("p311: révolution à paroi mince, profil fermé ou ouvert")
    from engine.kernel import dispatch

    def run(op, **params):
        return dispatch(self, op, params)

    def tip():
        return self._require_body().Tip

    def edit(**values):
        return run("set_params", feature=tip().Name, values=values)

    plain = _ring(10, 20, 4, 90)
    outside = _ring(9, 21, 6, 90) - plain
    inside = plain - _ring(11, 19, 2, 90)

    # Créée, puis son côté, son type, son axe ; retirée, remise.
    self.new_part("Révolution mince")
    made = run("add_revolution", angle=90,
               sketch=_outline(self, "XZ", _PROFILE),
               thin={"type": "un", "thickness": 1})
    steps = {"dehors": made.get("ok") is True
             and _near(_volume(self), outside),
             "dedans": edit(thinReversed=True).get("ok") is True
             and _near(_volume(self), inside),
             "deux": edit(thin={"type": "deux", "thickness": 1,
                                "thickness2": 1}).get("ok") is True
             and _near(_volume(self), outside + inside)}
    box = self._require_body().Shape.BoundBox
    steps["axe"] = (edit(axis="horizontal").get("ok") is True
                    and self._revolution_state(tip())["axis"] == "horizontal"
                    and edit(axis="vertical").get("ok") is True
                    and _near(_volume(self), outside + inside))
    steps["pleine"] = (edit(thin=None).get("ok") is True
                       and _near(_volume(self), plain)
                       and self._revolution_state(tip())["axis"]
                       == "vertical")
    steps["remise"] = (edit(thin={"type": "deux", "thickness": 1,
                                  "thickness2": 1}).get("ok") is True
                       and _near(self._require_body().Shape.BoundBox.YMax,
                                 box.YMax))
    steps["refus"] = [
        edit(thinT=12).get("ok"),       # traverse l'axe
        edit(thin={"type": "un", "thickness": 1, "caps": 1}).get("ok"),
    ] == [False, False] and _near(_volume(self), outside + inside)
    report["p311_profil_ferme"] = all(steps.values()) or steps

    # Autour d'une ligne de construction, dans un autre corps, retirée puis
    # remise ; sortie de son corps.
    _block(self, -30, -30, 0, 30, 10)
    name = _outline(self, "XZ", _PROFILE)
    self.add_revolution(90, sketch=name, axis="line:3", merge=False,
                        thin={"type": "un", "thickness": 1,
                              "reversed": True})
    other = _ring(0, 10, 4, 90) - _ring(1, 9, 2, 90)
    apart = [self._revolution_state(tip())["axis"] == "line:3",
             _near(_volume(self), other),
             edit(thin=None).get("ok") is True,
             _near(_volume(self), _ring(0, 10, 4, 90)),
             edit(thin={"type": "un", "thickness": 1,
                        "reversed": True}).get("ok") is True,
             _near(_volume(self), other)]
    _block(self, -30, -30, 0, 30, 10)
    self.add_revolution(90, sketch=_outline(self, "XZ", _PROFILE),
                        thin={"type": "un", "thickness": 1})
    turned = tip()
    left = edit(merge=False)
    apart += [left.get("ok") is True, _near(_volume(self), 18000),
              _near(turned.Shape.Volume, outside)]
    report["p311_autre_corps"] = all(apart) or apart

    # Un profil ouvert (un bol), et un enlèvement.
    self.new_part("Bol")
    bowl = run("add_revolution", sketch=_outline(
        self, "XZ", [(0, 0), (20, 0), (20, 12)], closed=False),
        thin={"type": "un", "thickness": 2, "reversed": True})
    solid = _ring(0, 22, 14, 360) - _ring(0, 20, 12, 360)
    shapes = [bowl.get("ok") is True, _near(_volume(self), solid)]
    _block(self, -30, -30, 30, 30, 10)
    cut = run("add_groove", angle=90, sketch=_outline(self, "XZ", _PROFILE),
              thin={"type": "un", "thickness": 1})
    shapes += [cut.get("ok") is True, _near(_volume(self), 36000 - outside)]
    report["p311_ouvert_et_enlevement"] = all(shapes) or shapes

    # Un cercle seul sur chaque plan : la paroi va vers l'extérieur
    # (FreeCAD 26.3 le décale à l'envers sur le Plan de face), pour une
    # extrusion aussi.
    ways = {}
    for plane in ("XY", "XZ", "YZ"):
        for op, length in (("add_pad", 10), ("add_revolution", 40 * math.pi)):
            self.new_part("Cercle mince")
            ring = self.sketch_start(plane=plane)["sketch"]
            self.sketch_add_circle(ring, 20, 5, 4)
            self.sketch_finish(ring)
            done = run(op, sketch=ring, thin={"type": "un", "thickness": 2},
                       **({"length": 10} if op == "add_pad" else {}))
            grown = _volume(self)
            edit(thinReversed=True)
            ways[plane + op] = [
                done.get("ok") is True,
                _near(grown, math.pi * (36 - 16) * length),
                _near(_volume(self), math.pi * (16 - 4) * length)]
    report["p311_cercle"] = all(all(w) for w in ways.values()) or ways
