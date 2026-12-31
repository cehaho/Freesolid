"""Selftest — axes et points de référence, et leur emploi comme axe."""


def dernier(tree, kind):
    """Nom de la dernière ligne de l'arbre du type ``kind``."""
    return [f["name"] for f in tree["features"] if f["type"] == kind][-1]


def _do(kernel, op, **params):
    """L'op par le dispatch : sa transaction, et l'état remis au refus."""
    from engine.kernel import KernelError, dispatch
    answer = dispatch(kernel, op, params)
    if answer.get("error"):
        raise KernelError(answer["error"])
    return answer


def _fails(call, word=""):
    """Vrai si ``call`` est refusé, avec ``word`` dans le message."""
    from engine.kernel import KernelError
    try:
        call()
    except KernelError as exc:
        return word in str(exc)
    return False


def _line(self, name):
    """(point, direction) arrondis d'un axe de référence."""
    App = self._app()
    obj = self._doc.getObject(name)
    way = obj.Placement.Rotation.multVec(App.Vector(0, 0, 1))
    return ([round(c, 5) + 0.0 for c in obj.Placement.Base],
            [abs(round(c, 5)) for c in way])


def _spec(self, name):
    def look(items):
        for item in items:
            if item["name"] == name:
                return item.get("reference")
            found = look(item.get("children") or ())
            if found is not None:
                return found
        return None
    return look(self.get_tree()["features"])


def _block(self, name, before=lambda: None):
    """Un bloc 40 × 20 × 10 centré, un trou de rayon 3 en son milieu ;
    ``before`` est appelé juste avant le trou."""
    self.new_part(name)
    self.add_rect_sketch(40, 20)
    self.add_pad(10)
    before()
    self.add_hole(diameter=6, through=True, face=_flat(self, 2, 10),
                  points=[[0, 0, 10]])


def _flat(self, axis, at):
    """Numéro de la face plane de la pièce en ``axis`` = ``at``."""
    faces = self._require_body().Tip.Shape.Faces
    return next(i for i, f in enumerate(faces)
                if f.Surface.TypeId == "Part::GeomPlane"
                and abs(f.CenterOfMass[axis] - at) < 1e-6
                and abs(abs(f.Surface.Axis[axis]) - 1) < 1e-6)


def _round(self):
    faces = self._require_body().Tip.Shape.Faces
    return next(i for i, f in enumerate(faces)
                if f.Surface.TypeId == "Part::GeomCylinder")


def p350_axes_a_deux_appuis(self, mark, report, etat):
    mark("p350: axe par deux points, deux plans, une face ronde, un plan "
         "et un point ; point au centre d'une face")
    seen, made = {}, {}

    def axis(**given):
        return dernier(self.add_datum_axis(**given), "PartDesign::Line")

    def corners():
        made["edge"] = axis(points=[[-20, 10, 10], [20, 10, 10]])
        made["side"] = _flat(self, 0, 20)
        made["point"] = dernier(
            self.add_datum_point(face=made["side"]), "PartDesign::Point")
        made["mixed"] = axis(points=[{"datum": made["point"]},
                                     [-20, -10, 0]])

    _block(self, "Pièce axes", corners)
    top, side = _flat(self, 2, 10), _flat(self, 0, 20)
    # Deux coins : le long de l'arête du dessus.
    edge = made["edge"]
    seen["points"] = (_line(self, edge)[1] == [1, 0, 0]
                      and _line(self, edge)[0][1:] == [10, 10]
                      and _spec(self, edge)["points"]
                      == [[-20, 10, 10], [20, 10, 10]])
    # Deux plans : deux faces, puis une face et un plan d'origine.
    cross = axis(planes=[top, side])
    seen["planes"] = (_line(self, cross)[1] == [0, 1, 0]
                      and _line(self, cross)[0][0] == 20
                      and _line(self, cross)[0][2] == 10
                      and _spec(self, cross)["planes"] == [top, side])
    origin = axis(planes=[side, "XY"])
    seen["origin"] = (_line(self, origin)[1] == [0, 1, 0]
                      and _line(self, origin)[0][2] == 0
                      and _spec(self, origin)["planes"] == [side, "XY"])
    # Une face ronde : l'axe du trou.
    wall = _round(self)
    hole = axis(cylinder=wall)
    seen["cylinder"] = (_line(self, hole) == ([0, 0, 5], [0, 0, 1])
                        and _spec(self, hole) == {"kind": "axis",
                                                  "cylinder": wall})
    # Un point au centre d'une face, puis l'axe qui en part.
    point = made["point"]
    seen["center"] = (
        [round(c, 5) for c in self._doc.getObject(point).Placement.Base]
        == [20, 0, 5] and _spec(self, point) == {"kind": "point",
                                                 "face": made["side"]})
    normal = axis(normal=["XY", {"datum": point}])
    spec = _spec(self, normal)["normal"]
    seen["normal"] = (_line(self, normal)[0][:2] == [20, 0]
                      and _line(self, normal)[1] == [0, 0, 1]
                      and spec[0] == "XY" and spec[1]["datum"] == point)
    # Un point de référence et un coin ; un plan de référence et une face.
    mixed = made["mixed"]
    way = _line(self, mixed)[1]
    seen["mixed"] = (abs(way[0] / way[1] - 4) < 1e-3
                     and _spec(self, mixed)["points"][0]["datum"] == point)
    plane = dernier(self.add_datum_plane(base="XY", offset=4),
                    "PartDesign::Plane")
    level = axis(planes=[{"datum": plane}, side])
    seen["datum_plane"] = (_line(self, level)[0][0] == 20
                           and _line(self, level)[0][2] == 4
                           and _line(self, level)[1] == [0, 1, 0])
    # Refusés : plans parallèles, points confondus, face plane, face ronde
    # comme plan, un seul élément.
    count = len(self._doc.Objects)
    seen["refused"] = (
        _fails(lambda: axis(planes=[top, "XY"]), "parallèles"),
        _fails(lambda: axis(points=[[20, 10, 10], [20, 10, 10]]),
               "même endroit"),
        _fails(lambda: axis(cylinder=top), "cylindrique"),
        _fails(lambda: axis(planes=[wall, top]), "plane"),
        _fails(lambda: axis(points=[[20, 10, 10]]), "deux éléments"),
        _fails(lambda: axis(points=[{"datum": plane}, [20, 10, 10]]),
               "inconnu"),
        len(self._doc.Objects) == count)
    # Tout suit la pièce : 10 devient 14. FreeCAD 1.1.3 perd un sommet
    # dont le bloc change de hauteur, comme pour un plan : sans eux.
    if self._app().Version()[0] == "1":
        _do(self, "delete_feature", feature=mixed)
        _do(self, "delete_feature", feature=edge)
        edge = cross
    pad = dernier(self.get_tree(), "PartDesign::Pad")
    self.set_params(pad, {"Length": 14})
    seen["follow"] = (_line(self, edge)[0][2] == 14
                      and _line(self, cross)[0][2] == 14
                      and _line(self, hole)[0] == [0, 0, 7]
                      and self._doc.getObject(point).Placement.Base.z == 7
                      and not any(f["error"]
                                  for f in self.get_tree()["features"]))
    report["p350_axes_a_deux_appuis"] = all(
        all(v) if isinstance(v, tuple) else v for v in seen.values())
    report["p350_detail"] = {k: v for k, v in seen.items() if not (
        all(v) if isinstance(v, tuple) else v)}


def p351_axe_reedite(self, mark, report, etat):
    mark("p351: un axe change de définition, et un point")
    _block(self, "Pièce axe réédité")
    top, side = _flat(self, 2, 10), _flat(self, 0, 20)
    wall = _round(self)
    name = dernier(self.add_datum_axis(cylinder=wall), "PartDesign::Line")
    seen = []

    def edit(target, **values):
        self.set_params(target, values)
        return _spec(self, target)

    seen.append(edit(name, planes=[top, side])["planes"] == [top, side]
                and _line(self, name)[1] == [0, 1, 0])
    seen.append(edit(name, axis="X") == {"kind": "axis", "axis": "X"}
                and _line(self, name) == ([0, 0, 0], [1, 0, 0]))
    seen.append(edit(name, cylinder=wall)["cylinder"] == wall
                and _line(self, name) == ([0, 0, 5], [0, 0, 1]))
    seen.append(len(edit(name, points=[[20, 10, 0], [20, 10, 10]])["points"])
                == 2 and _line(self, name)[0][:2] == [20, 10])
    seen.append(edit(name, normal=[side, [20, 10, 0]])["normal"]
                == [side, [20, 10, 0]] and _line(self, name)[1] == [1, 0, 0])
    # Refusé : l'axe reste où il était.
    before = _line(self, name)
    seen.append(_fails(lambda: _do(self, "set_params", feature=name, values={"planes": [top, "XY"]}), "parallèles")
        and _line(self, name) == before)
    point = dernier(self.add_datum_point(vertex=[20, 10, 10]),
                    "PartDesign::Point")
    seen.append(edit(point, face=top) == {"kind": "point", "face": top})
    # Un point né après l'axe ne le porte pas.
    seen.append(_fails(lambda: _do(self, "set_params", feature=name, values={
            "points": [{"datum": point}, [20, 10, 0]]}), "après"))
    # Un axe sur la face du trou se désactive et se réactive avec lui ; le
    # trou supprimé, l'axe reste en place comme un plan.
    edit(name, cylinder=wall)
    hole = dernier(self.get_tree(), "PartDesign::Hole")

    def off():
        return [bool(f.get("suppressed")) for f in self.get_tree()["features"]
                if f["name"] == name]
    _do(self, "set_suppressed", features=[hole])
    gone = off()
    _do(self, "set_suppressed", features=[hole, name], suppressed=False)
    seen.append(gone == [True] and off() == [False]
                and _spec(self, name).get("cylinder") == wall)
    _do(self, "delete_feature", feature=hole)
    seen.append(_line(self, name) == ([0, 0, 5], [0, 0, 1])
                and not any(f["error"] for f in self.get_tree()["features"]))
    report["p351_axe_reedite"] = all(seen)
    report["p351_detail"] = seen


def p352_axe_de_reference_dans_les_fonctions(self, mark, report, etat):
    mark("p352: répétitions et révolution autour d'un axe de référence")
    import math
    seen = {}

    def volume():
        return round(self._require_body().Shape.Volume, 2)

    def state(name):
        def look(items):
            for item in items:
                if item["name"] == name:
                    return item
        return look(self.get_tree()["features"])

    self.new_part("Pièce axe employé")
    self.add_rect_sketch(80, 80)
    pad = dernier(self.add_pad(10), "PartDesign::Pad")
    top = _flat(self, 2, 10)
    # Un axe vertical en (20, 0) : un point posé, puis la normale au plan.
    spot = dernier(self.add_datum_point(point=[20, 0, 0]),
                   "PartDesign::Point")
    axis = dernier(self.add_datum_axis(normal=["XY", {"datum": spot}]),
                   "PartDesign::Line")
    word = "datum:" + axis
    self.add_hole(diameter=4, through=True, face=top, points=[[30, 0, 10]])
    one = math.pi * 4 * 10
    full = 80 * 80 * 10
    # Circulaire : quatre trous à 10 de l'axe.
    polar = dernier(self.add_polar_pattern(4, axis=word),
                    "PartDesign::PolarPattern")

    def centers():
        out = set()
        for f in self._require_body().Shape.Faces:
            if f.Surface.TypeId == "Part::GeomCylinder":
                out.add((round(f.Surface.Center.x, 3) + 0.0,
                         round(f.Surface.Center.y, 3) + 0.0))
        return out
    seen["polar"] = (abs(volume() - (full - 4 * one)) < 0.1,
                     centers() == {(30, 0), (20, 10), (10, 0), (20, -10)},
                     state(polar)["pattern"]["axis"] == word,
                     bool(state(polar)["pattern"]["axis_label"]))
    # L'axe se déplace : la répétition suit.
    self.set_params(spot, {"point": [15, 0, 0]})
    seen["follow"] = centers() == {(30, 0), (15, 15), (0, 0), (15, -15)}
    # Il ne se supprime pas tant qu'elle s'en sert.
    seen["used"] = _fails(lambda: _do(self, "delete_feature", feature=axis), "sert d'axe")
    # Réédition : un axe d'origine, puis l'axe de référence.
    self.set_params(polar, {"axis": "Z"})
    first = centers() == {(30, 0), (0, 30), (-30, 0), (0, -30)}
    self.set_params(polar, {"axis": word})
    seen["edit"] = (first, centers() == {(30, 0), (15, 15), (0, 0),
                                         (15, -15)})
    # Un axe né après elle : refusé.
    later = dernier(self.add_datum_axis(axis="Z"), "PartDesign::Line")
    seen["later"] = _fails(lambda: _do(self, "set_params", feature=polar, values={"axis": "datum:" + later}), "après")
    seen["unknown"] = _fails(
        lambda: _do(
            self, "add_polar_pattern", count=3, axis="datum:Rien"), "inconnu")
    seen["pad"] = pad is not None

    # Linéaire, en biais : les deux directions sur des axes de référence.
    self.new_part("Pièce biais")
    self.add_rect_sketch(80, 80)
    self.add_pad(10)
    top = _flat(self, 2, 10)
    slant = "datum:" + dernier(self.add_datum_axis(
        points=[[-40, -40, 10], [40, 40, 10]]), "PartDesign::Line")
    back = "datum:" + dernier(self.add_datum_axis(
        points=[[40, -40, 10], [-40, 40, 10]]), "PartDesign::Line")
    self.add_hole(diameter=4, through=True, face=top, points=[[0, 0, 10]])
    d = 10 * math.sqrt(2)
    linear = dernier(self.add_linear_pattern(
        d, 2, axis=slant, spacing=True, length2=d, count2=2, axis2=back),
        "PartDesign::LinearPattern")
    shown = state(linear)["pattern"]
    seen["linear"] = (centers() == {(0, 0), (10, 10), (-10, 10), (0, 20)},
                      shown["axis"] == slant, shown["axis2"] == back,
                      bool(shown["axis2_label"]))
    frame = self.pattern_frame(axis=slant)
    seen["arrow"] = [round(c, 4) for c in frame["dir"]] == [0.7071, 0.7071, 0]

    def square(size):
        name = self.sketch_start(plane="XZ")["sketch"]
        half = size / 2
        self.sketch_add_rectangle(name, -half, -half, half, half)
        self.sketch_finish(name)

    # Révolution : un carré 10 × 10 tourné autour d'un axe à 20 de son
    # centre (Pappus) ; dans un nouveau corps aussi.
    self.new_part("Pièce tournée")
    spot = dernier(self.add_datum_point(point=[20, 0, 0]),
                   "PartDesign::Point")
    axis = "datum:" + dernier(self.add_datum_axis(
        normal=["XY", {"datum": spot}]), "PartDesign::Line")
    # À gauche du profil, fixe : à 20 de son centre lui aussi.
    left = dernier(self.add_datum_point(point=[-20, 0, 0]),
                   "PartDesign::Point")
    other = "datum:" + dernier(self.add_datum_axis(
        normal=["XY", {"datum": left}]), "PartDesign::Line")
    square(10)
    turned = dernier(self.add_revolution(angle=360, axis=axis),
                     "PartDesign::Revolution")
    ring = 2 * math.pi * 20 * 100
    seen["revolution"] = (abs(volume() - ring) < 1,
                          state(turned)["revolution"]["axis"] == axis,
                          bool(state(turned)["revolution"]["axis_label"]))
    self.set_params(spot, {"point": [30, 0, 0]})
    seen["revolution_follow"] = abs(volume() - ring * 1.5) < 1
    self.set_params(turned, {"axis": other})
    seen["revolution_other"] = abs(volume() - ring) < 1
    self.set_params(turned, {"axis": axis})
    seen["revolution_edit"] = abs(volume() - ring * 1.5) < 1
    square(4)
    self.add_revolution(angle=360, axis=axis, merge=False)
    body = self._require_body()
    seen["other_body"] = (abs(volume() - 2 * math.pi * 30 * 16) < 1,
                          len(self.get_tree()["bodies"]) == 2,
                          # La ligne cachée qui porte l'axe ne se voit pas.
                          "PartDesign::Line" not in [
                              f["type"] for f in self.get_tree()["features"]])
    self.set_params(spot, {"point": [20, 0, 0]})
    seen["other_follow"] = abs(
        round(body.Shape.Volume, 2) - 2 * math.pi * 20 * 16) < 1
    seen["clean"] = not any(f["error"] for f in self.get_tree()["features"])
    report["p352_axe_dans_les_fonctions"] = all(
        all(v) if isinstance(v, tuple) else v for v in seen.values())
    report["p352_detail"] = {k: v for k, v in seen.items() if not (
        all(v) if isinstance(v, tuple) else v)}


def p353_axe_de_reference_et_corps(self, mark, report, etat):
    mark("p353: répétition de corps selon un axe de référence, enregistrée")
    import os
    import tempfile
    seen = {}
    self.new_part("Pièce corps en rond")
    self.add_rect_sketch(10, 10)
    self.add_pad(5)
    spot = dernier(self.add_datum_point(point=[30, 0, 0]),
                   "PartDesign::Point")
    axis = "datum:" + dernier(self.add_datum_axis(
        normal=["XY", {"datum": spot}]), "PartDesign::Line")
    source = self._require_body().Name

    def middles():
        return {tuple(round(c, 2) + 0.0 for c in b.Shape.BoundBox.Center)[:2]
                for b in self._doc.Objects if b.TypeId == "PartDesign::Body"}

    def host():
        return next(f for f in self.get_tree()["features"]
                    if f.get("body_pattern"))

    self.add_body_pattern("polar", [source], count=4, axis=axis)
    seen["polar"] = (middles() == {(0, 0), (30, 30), (60, 0), (30, -30)},
                     host()["pattern"]["axis"] == axis,
                     bool(host()["pattern"]["axis_label"]))
    self.set_params(spot, {"point": [20, 0, 0]})
    around = {(0, 0), (20, 20), (40, 0), (20, -20)}
    seen["follow"] = middles() == around
    seen["used"] = _fails(lambda: _do(self, "delete_feature", feature=axis[6:]), "sert d'axe")
    self.set_params(host()["name"], {"reversed": True})
    seen["reversed"] = middles() == around
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "axes.FCStd")
        self.save_part(path)
        self.open_part(path)
        seen["reopened"] = (middles() == around
                            and host()["pattern"]["axis"] == axis)
        self.set_params(spot, {"point": [25, 0, 0]})
        seen["reopened_follow"] = middles() == {(0, 0), (25, 25), (50, 0),
                                                (25, -25)}
    report["p353_axe_et_corps"] = all(
        all(v) if isinstance(v, tuple) else v for v in seen.values())
    report["p353_detail"] = {k: v for k, v in seen.items() if not (
        all(v) if isinstance(v, tuple) else v)}
