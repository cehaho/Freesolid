"""Selftest : équations tapées à la création (engine/drivencreation.py)."""

from engine.selftest.conges import _at, _bloc, _trou


def _eq(text):
    return {"expr": text}


L = _eq("Variables.L")


def _cree(self, report, step, op, **params):
    """Crée avec ``L`` à 5 et compare à la même création en nombres, puis
    passe ``L`` à 4 et compare encore : même forme, sans erreur. Chaque
    équation se relit. La pièce revient comme elle était."""
    from engine.kernel import dispatch
    from engine.protocol import validate_request

    def undo(depth):
        while len(self._require_doc().UndoNames) > depth:
            dispatch(self, "undo", {})

    def sizes(names):
        """Chaque corps, chaque surface ou référence nouvelle : aire, et où
        elle se trouve (les étapes cachées d'une fonction répètent son
        corps : comptées une fois)."""
        out = []
        for obj in self._require_doc().Objects:
            body = (obj.TypeId == "PartDesign::Body"
                    and not self._is_internal_tool(obj))
            if body and obj.Shape.isNull():
                continue
            if body or (obj.Name not in names and self._is_surface_obj(obj)):
                parts = obj.Shape.Faces or obj.Shape.Edges
                out.append((obj.Shape.Area,) + tuple(
                    sum(p.CenterOfMass[i] * p.Mass for p in parts)
                    for i in range(3)))
            elif obj.Name not in names and obj.TypeId in (
                    "PartDesign::Plane", "PartDesign::Point"):
                out.append(tuple(obj.Placement.Base))
        return sorted({tuple(round(v, 2) + 0.0 for v in row) for row in out})

    def plain(value, number):
        if isinstance(value, dict):
            if set(value) == {"expr"}:
                # La même formule, lue en Python.
                text = value["expr"].replace("Variables.L", str(number))
                result = eval(text, {"__builtins__": {}})  # noqa: S307
                return int(result) if result == int(result) else result
            return {k: plain(v, number) for k, v in value.items()}
        if isinstance(value, list):
            return [plain(v, number) for v in value]
        return value

    def count(value):
        if isinstance(value, dict):
            return (1 if set(value) == {"expr"}
                    else sum(map(count, value.values())))
        return sum(map(count, value)) if isinstance(value, list) else 0

    doc = self._require_doc()
    names = {o.Name for o in doc.Objects}
    validate_request({"op": op, "params": params})
    dispatch(self, "set_variable", {"name": "L", "value": 5})
    depth = len(doc.UndoNames)
    reply = dispatch(self, op, params)
    seen, found, errors = [], 0, None
    if reply.get("ok"):
        one_step = len(doc.UndoNames) == depth + 1
        found = sum("expr" in p for o in doc.Objects if o.Name not in names
                    for p in self.get_params(o.Name)["params"])
        seen.append(sizes(names))
        dispatch(self, "set_variable", {"name": "L", "value": 4})
        seen.append(sizes(names))
        errors = self.rebuild_errors()["errors"]
    undo(depth)
    wanted = []
    for number in (5, 4):
        dispatch(self, op, plain(params, number))
        wanted.append(sizes(names))
        undo(depth)
    good = (reply.get("ok") and one_step and not errors and seen == wanted
            and wanted[0] != wanted[1] and found >= count(params))
    report["{}_{}".format(step, op)] = (
        bool(good) and report.get("{}_{}".format(step, op), True))
    if not good:
        print("  ", op, params, reply.get("error"), found, errors,
              seen, wanted, flush=True)


def _face(self, axis, pick):
    faces = self._require_body().Tip.Shape.Faces
    return pick(range(len(faces)),
                key=lambda i: getattr(faces[i].CenterOfMass, axis))


def p540_volumes_crees_avec_une_equation(self, mark, report, etat):
    mark("p540: extrusion, révolution, perçage créés avec une équation")

    def cree(op, **params):
        _cree(self, report, "p540", op, **params)
    self.new_part("Volumes créés pilotés")
    self.add_rect_sketch(40, 30)
    cree("add_pad", length=_eq("2*Variables.L"), cond="borgne",
         taper=_eq("Variables.L/5"), cond2="borgne", length2=L, taper2=L)
    # FreeCAD 1.1 ne sait pas décaler le départ d'une extrusion.
    start = ({"start": "distance", "start_offset": L}
             if self.ping()["extrude_start"] else {})
    cree("add_pad", length=20, **start,
         thin={"type": "deux", "thickness": _eq("Variables.L/5"),
               "thickness2": _eq("Variables.L/2"), "reversed": False})
    cree("add_pad", length=L, thin={
        "type": "un", "thickness": 2, "caps": _eq("Variables.L/4"),
        "reversed": False})
    cree("surface_extrude", length=L)
    _bloc(self, "Enlevé piloté")
    self.add_rect_sketch(10, 10, face=_face(self, "z", max))
    cree("add_pocket", length=L)
    _bloc(self, "Percé piloté")
    top = _face(self, "z", max)
    for cut in ({"diameter": L, "depth": _eq("Variables.L*2")},
                {"diameter": 4, "through": True, "cut": "lamage",
                 "cut_diameter": _eq("Variables.L*2"), "cut_depth": L},
                {"diameter": 4, "through": True, "cut": "fraisage",
                 "cut_diameter": 9, "cut_angle": _eq("Variables.L*18")}):
        cree("add_hole", face=top, points=[[20, 15, 20]], **cut)
    self.new_part("Révolution créée pilotée")
    sketch = self.sketch_start(plane="XZ")["sketch"]
    self.sketch_add_rectangle(sketch, 15, 0, 18, 4)
    self.sketch_finish(sketch)
    cree("add_revolution", angle=_eq("Variables.L*20"), angle2=L)
    cree("surface_revolve", angle=_eq("Variables.L*20"))
    cree("add_helix", pitch=_eq("Variables.L*2"), height=40)


def p541_habillages_crees_avec_une_equation(self, mark, report, etat):
    mark("p541: habillages, références, corps créés avec une équation")

    def cree(op, **params):
        _cree(self, report, "p541", op, **params)
    pad = _bloc(self, "Habillages créés pilotés")
    edge, side = _at(pad.Shape, 20, 0, 20), _at(pad.Shape, 0, 0, 10)
    top, left = _face(self, "z", max), _face(self, "x", min)
    cree("add_fillet", radius=_eq("Variables.L/2"), edges=[edge])
    cree("add_fillet", radius=2, edges=[edge, side], radii=[
        {"edge": edge, "radius": _eq("Variables.L-3")}])  # 2 : le commun
    cree("add_fillet", radius=2, edges=[side], faces=[top], radii=[
        {"face": top, "radius": _eq("Variables.L-2")}])
    cree("add_chamfer", size=L, angle=_eq("Variables.L*6"),
         chamfer_type="angle", edges=[edge])
    cree("add_thickness", thickness=2, faces=[top],
         thicknesses=[{"face": left, "thickness": L}])
    cree("add_draft", angle=L, faces=[left])
    cree("add_vertex_chamfer", distances=[L, 4, 5], point=[40, 30, 20])
    cree("add_move_face", faces=[top], distance=L)
    cree("add_text", text="I", face=top, size=_eq("Variables.L*2"),
         depth=_eq("Variables.L/5"), x=L, y=3)
    cree("add_datum_plane", face=top, offset=L)
    cree("add_datum_point", point=[1, L, 2])
    body = self._require_body().Name
    cree("add_scale_bodies", bodies=[body], about="origin",
         factor=_eq("Variables.L/2"))
    cree("add_move_bodies", bodies=[body], dx=_eq("Variables.L*20"),
         copies=_eq("Variables.L-3"))
    cree("add_body_pattern", kind="linear", bodies=[body], axis="X",
         length=_eq("Variables.L*50"), count=_eq("Variables.L-2"))


def p542_repetitions_creees_avec_une_equation(self, mark, report, etat):
    mark("p542: répétitions et surfaces créées avec une équation ; refus")
    from engine.kernel import dispatch

    def cree(op, **params):
        _cree(self, report, "p542", op, **params)
    _bloc(self, "Répétitions créées pilotées", 100, 60, 5)
    _trou(self, dispatch, 10, 10, 2)
    hole = [self._require_body().Tip.Name]
    top = _face(self, "z", max)
    cree("add_linear_pattern", axis="X", features=hole,
         length=_eq("Variables.L*8"), count=_eq("Variables.L-2"))
    cree("add_linear_pattern", axis="X", features=hole, spacing=True,
         length=_eq("Variables.L*2"), count=3, axis2="Y", length2=L, count2=2)
    cree("add_table_pattern", features=hole,
         offsets=[[_eq("Variables.L*5"), 0, 0], [40, 10, 0]])
    cree("add_fill_pattern", features=hole, face=top, layout="square",
         spacing=_eq("Variables.L*3"), margin=2)
    self.new_part("Surfaces créées pilotées")
    self.add_rect_sketch(20, 20)
    self.surface_planar()
    flat = self.get_tree()["surfaces"][-1]["name"]
    cree("surface_offset", surface=flat, distance=_eq("-(Variables.L)"))
    cree("surface_thicken", surface=flat, thickness=L)
    cree("surface_extend", surface=flat, distance=L, edge=0)

    # Refus : rien n'est créé, et le message dit pourquoi.
    self.set_variable("L", 5)
    doc = self._require_doc()
    before = [o.Name for o in doc.Objects]
    refusals = [dispatch(self, op, params) for op, params in (
        ("surface_extrude", {"length": _eq("Variables.Inconnue")}),
        ("surface_offset", {"surface": flat, "distance": _eq("import os;")}),
        ("add_mirror", {"plane": "YZ", "face": L}),
        ("add_linear_pattern", {"length": 5, "count": _eq("Variables.L*9999"),
                                "axis": "X"}))]
    report["p542_refus"] = (
        not any(r["ok"] for r in refusals)
        and "Inconnue" in refusals[0]["error"]
        and "10000" in refusals[3]["error"]
        and [o.Name for o in doc.Objects] == before)
    if not report["p542_refus"]:
        print("  ", refusals, flush=True)
    # L'aperçu se contente du nombre et ne laisse rien.
    shown = dispatch(self, "preview", {"op": "surface_extrude", "params": {
        "length": _eq("Variables.L*2")}})
    report["p542_apercu"] = (
        bool(shown.get("ok")) and len(shown["result"]["positions"]) > 0
        and [o.Name for o in doc.Objects] == before)
    report["p542_valeur_d_une_equation"] = (
        self.equation_value("=2*Variables.L") == {"value": 10})
