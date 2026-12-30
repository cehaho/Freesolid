"""Selftest : répéter ou symétriser une répétition
(engine/repeatpattern.py)."""

import math
import os
import tempfile


def _call(self, op, **params):
    """Par ``dispatch`` : un pas d'annulation, comme l'interface."""
    from engine.kernel import dispatch
    return dispatch(self, op, params)


def _disque(self, plane, x, y, r):
    sketch = self.sketch_start(plane=plane)["sketch"]
    self.sketch_add_circle(sketch, x, y, r)
    self.sketch_finish(sketch)


def _plaque(self, name, plane="XY"):
    """200 × 200 × 10, percée d'un Ø4 en (20, 10) de son plan."""
    self.new_part(name)
    sketch = self.sketch_start(plane=plane)["sketch"]
    self.sketch_add_rectangle(sketch, -100, -100, 100, 100)
    self.sketch_finish(sketch)
    self.add_pad(10)
    _disque(self, plane, 20, 10, 2)
    self.add_pocket(through=True, midplane=True)
    return self._require_body()


def _trous(shape, up="y"):
    """Où sont les trous, dans le plan de la plaque."""
    return sorted({(round(f.Surface.Center.x),
                    round(getattr(f.Surface.Center, up)))
                   for f in shape.Faces
                   if type(f.Surface).__name__ == "Cylinder"
                   and abs(f.Surface.Radius - 2) < 1e-6})


def _ligne(self, name):
    return next(f for f in self.get_tree()["features"] if f["name"] == name)


def p300_repeter_une_repetition(self, mark, report, etat):
    mark("p300: répéter ou symétriser une répétition")
    row = {(20, 10), (40, 10), (60, 10)}
    both = row | {(-x, y) for x, y in row}

    # Dans le plan du dessus et dans celui de face, où la fonction a son
    # propre repère.
    for plane, axis, up in (("XY", "Y", "y"), ("XZ", "Z", "z")):
        body = _plaque(self, "Répétition répétée " + plane, plane)
        self.add_linear_pattern(20, 3, spacing=True)
        line = body.Tip.Name
        self.add_mirror(plane="YZ", features=[line])
        mirror = body.Tip.Name
        mirrored = _trous(body.Shape, up) == sorted(both)
        self.add_linear_pattern(30, 2, axis=axis, spacing=True,
                                features=[mirror])
        again = body.Tip.Name
        grid = both | {(x, y + 30) for x, y in both}
        report["p300_symetrie_puis_reseau_" + plane.lower()] = (
            mirrored and _trous(body.Shape, up) == sorted(grid))

    # L'arbre montre la répétition, pas ses étapes cachées.
    tree = self.get_tree()["features"]
    report["p300_arbre"] = (
        [f["name"] for f in tree if "pattern" in f]
        == [line, mirror, again]
        and not any("RepeatTool" in f["name"] for f in tree)
        and _ligne(self, mirror)["pattern"]["features"] == [line]
        and line in _ligne(self, mirror)["deps"]
        and [p["name"] for p in self.feature_relations(mirror)["children"]]
        == [again]
        and line in [p["name"] for p in
                     self.feature_relations(mirror)["parents"]])

    # La source change : les deux suivent, et l'annulation les rend.
    _call(self, "set_params", feature=line, values={"count": 4})
    grown = len(_trous(body.Shape, up)) == 16
    self.undo()
    body = self._require_body()
    pad = next(o for o in body.Group if o.TypeId == "PartDesign::Pad")
    before = body.Shape.Volume
    _call(self, "set_params", feature=pad.Name, values={"Length": 20})
    thick = abs(body.Shape.Volume - 2 * before) < 1e-3
    self.undo()
    report["p300_suit_sa_source"] = (
        grown and thick and _trous(body.Shape, up) == sorted(grid))

    # Désactivée, elle emporte celles qui la répètent, et les rend.
    _call(self, "set_suppressed", features=[line])
    alone = _trous(body.Shape, up) == [(20, 10)]
    _call(self, "set_suppressed", features=[line], suppressed=False)
    report["p300_desactivee"] = (
        alone and _trous(body.Shape, up) == sorted(grid))

    # Refusés : elle-même, une plus récente, supprimer ou descendre ce
    # qu'elle répète. La pièce reste.
    refused = [
        _call(self, "set_params", feature=mirror, values={"features": [n]})
        for n in (mirror, again)] + [
        _call(self, "delete_feature", feature=line),
        _call(self, "reorder_feature", feature=line, target=mirror,
              after=True)]
    report["p300_refus"] = (
        not any(r["ok"] for r in refused)
        and not any("Copies" in r["error"] for r in refused)
        and _trous(self._require_body().Shape, up) == sorted(grid))

    # Rouvrir : la symétrie ne répète plus que le trou, puis de nouveau la
    # répétition ; les étapes cachées suivent.
    def steps():
        return len([o for o in self._require_body().Group
                    if self._is_repeat_tool(o)])

    pocket = next(o.Name for o in self._require_body().Group
                  if o.TypeId == "PartDesign::Pocket")
    _call(self, "set_params", feature=mirror, values={"features": [pocket]})
    single = (steps() == 1 and _trous(self._require_body().Shape, up)
              == sorted(row | {(-20, 10), (20, 40), (-20, 40)}))
    _call(self, "set_params", feature=mirror, values={"features": [line]})
    report["p300_rechoisie"] = (
        single and steps() == 2
        and _trous(self._require_body().Shape, up) == sorted(grid))

    # Supprimer la dernière n'enlève que ses copies.
    _call(self, "delete_feature", feature=again)
    report["p300_supprimee"] = (
        steps() == 1
        and _trous(self._require_body().Shape, up) == sorted(both))


def p301_repetition_de_bossages_et_trous(self, mark, report, etat):
    mark("p301: répétition répétée, bossages, trous et autres corps")
    # Un bossage percé, répété en se chevauchant, puis tourné : un outil
    # pour ce qui s'ajoute, un pour ce qui s'enlève.
    body = _plaque(self, "Bossages répétés")
    _disque(self, "XY", 30, 40, 8)
    self.add_pad(20)
    boss = body.Tip.Name
    _disque(self, "XY", 30, 40, 2)
    self.add_pocket(through=True, midplane=True)
    hole = body.Tip.Name
    self.add_linear_pattern(12, 3, spacing=True, features=[boss, hole])
    line = body.Tip.Name
    one = body.Shape.Volume
    alone = 400000 - math.pi * 4 * 10
    self.add_polar_pattern(4, features=[line])
    turned = body.Tip.Name
    report["p301_bossages_et_trous"] = (
        body.Shape.isValid()
        and abs((body.Shape.Volume - alone) - 4 * (one - alone)) < 1e-2)
    # La source ne répète plus que le bossage : une étape de moins.
    _call(self, "set_params", feature=line, values={"features": [boss]})
    tools = [o for o in body.Group if self._is_repeat_tool(o)]
    report["p301_source_rechoisie"] = (
        len(tools) == 1
        and len([p for p in _trous(body.Shape) if p != (20, 10)]) == 1
        and not _ligne(self, turned)["error"])
    self.undo()

    # Enregistrée, rouverte : elle suit toujours sa source.
    path = os.path.join(tempfile.mkdtemp(), "repetee.FCStd")
    self.save_part(path)
    self.open_part(path)
    body = self._require_body()
    kept = _ligne(self, turned)["pattern"]["features"] == [line]
    _call(self, "set_params", feature=line, values={"count": 2})
    # Deux bossages de 12 en 12, quatre fois : un trou de moins par bras.
    report["p301_rouverte"] = (
        kept and body.Shape.isValid()
        and len([p for p in _trous(body.Shape) if p != (20, 10)]) == 8)

    # Un autre corps, plus épais : « à travers tout » le traverse aussi.
    body = _plaque(self, "Corps creusés par une répétition répétée")
    self.add_rect_sketch(200, 200)
    self.add_pad(50, reversed=True, merge=False)
    other = self._require_body()
    self.set_active_body(body.Name)
    self.add_linear_pattern(20, 3, spacing=True)
    line = body.Tip.Name
    first = _trous(other.Shape)
    self.add_mirror(plane="YZ", features=[line])
    lost = 200 * 200 * 50 - other.Shape.Volume
    report["p301_corps_creuses"] = (
        first == [(40, 10), (60, 10)]
        and _trous(other.Shape) == sorted(
            first + [(-60, 10), (-40, 10), (-20, 10)])
        and abs(lost - 5 * math.pi * 4 * 50) < 1e-2)


def p302_repetitions_pilotees(self, mark, report, etat):
    mark("p302: répétitions pilotées par esquisse et par table, répétées")
    row = {(20, 10), (40, 10), (60, 10)}
    for plane, up, down in (("XY", "y", [0, -40, 0]),
                            ("XZ", "z", [0, 0, -40])):
        body = _plaque(self, "Table répétée " + plane, plane)
        self.add_linear_pattern(20, 3, spacing=True)
        line = body.Tip.Name
        # La table prend une répétition, et se symétrise à son tour.
        self.add_table_pattern([down], features=[line])
        table = body.Tip.Name
        moved = row | {(x, y - 40) for x, y in row}
        placed = _trous(body.Shape, up) == sorted(moved)
        self.add_mirror(plane="YZ", features=[table])
        whole = moved | {(-x, y) for x, y in moved}
        report["p302_table_" + plane.lower()] = (
            placed and _trous(body.Shape, up) == sorted(whole)
            and _ligne(self, table)["table_pattern"]["features"] == [line])
    _call(self, "set_params", feature=line, values={"count": 2})
    followed = len(_trous(body.Shape, up)) == 8
    _call(self, "set_params", feature=table,
          values={"offsets": [down, [0, 0, 40]]})
    report["p302_suit"] = followed and len(_trous(body.Shape, up)) == 12
    late = _call(self, "set_params", feature=table,
                 values={"features": [body.Tip.Name]})
    report["p302_refus"] = late["ok"] is False
