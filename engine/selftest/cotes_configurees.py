"""Selftest : les cotes d'esquisse dans les configurations
(``engine/sketchconfig.py``), étapes p550 à p552."""

import math


def _triangle(self, title):
    """Un prisme de 2 mm sur un triangle 3-4-5, ses trois côtés cotés :
    (esquisse, extrusion)."""
    self.new_part(title)
    name = self.sketch_start(plane="XY")["sketch"]
    corners = [(0, 0), (3, 0), (3, 4)]
    for i in range(3):
        self.sketch_add_line(name, *corners[i], *corners[(i + 1) % 3])
    sk = self._require_doc().getObject(name)
    # Il ne reste que les liaisons aux sommets : les côtés font la forme.
    import Sketcher
    sk.Constraints = [Sketcher.Constraint("Coincident", i, 2, (i + 1) % 3, 1)
                      for i in range(3)]
    for i, size in enumerate((3, 4, 5)):
        self.sketch_dim(name, i, value=size)
    self.sketch_finish(name)
    self.add_pad(2, sketch=name)
    return sk, self._require_body().Tip.Name


def _dims(self, sk):
    """``{type ou nom: valeur}`` des cotes que l'écran montre."""
    return {d["name"] or "%s%d" % (d["type"], i): round(d["value"], 6)
            for i, d in enumerate(self.sketch_state(sk.Name)["dims"])}


def _rows(self, sk):
    """``{libellé: (clé, valeurs)}`` des lignes de l'esquisse."""
    return {row["dim"]["name"] or row["dim"]["rank"]:
            (row["key"], row["values"])
            for row in self.configuration_table()["rows"]
            if row.get("dim") and row["key"].startswith(
                "dim:%s." % sk.Name)}


def _volume(self):
    return round(self._require_body().Shape.Volume, 5)


def p550_cotes_d_esquisse_par_configuration(self, mark, report, etat):
    mark("p550: cotes d'esquisse dans les configurations")
    from engine.kernel import dispatch
    sk, _ = _triangle(self, "Triangle configuré")
    self.add_configuration("Petit")
    self.add_configuration("Grand")
    rows = _rows(self, sk)
    # Aucune cote ne passe seule de 3-4-5 à 30-40-50.
    reply = dispatch(self, "set_configuration_values", {"values": {"Grand": {
        rows[rank][0]: size for rank, size in ((1, 30), (2, 40), (3, 50))}}})
    big = _volume(self)
    self.activate_configuration("Petit")
    small = _volume(self)
    self.activate_configuration("Grand")
    rows = _rows(self, sk)
    report["p550_toutes_ensemble"] = (
        reply["ok"] and [small, big, _volume(self)] == [12, 1200, 1200]
        and [rows[i][1] for i in (1, 2, 3)] == [
            {"Petit": 3, "Grand": 30}, {"Petit": 4, "Grand": 40},
            {"Petit": 5, "Grand": 50}]
        and not any(d["name"] for d
                    in self.sketch_state(sk.Name)["dims"]))
    if not report["p550_toutes_ensemble"]:
        print("  ", reply.get("error"), small, big, _volume(self), rows,
              flush=True)
    # Sens d'une distance, diamètre, angle en degrés.
    self.new_part("Cotes de tout genre")
    name = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_line(name, 0, 0, -10, 5)
    self.sketch_add_circle(name, 20, 0, 4)
    self.sketch_dim(name, 0, geo2=0, point=1, point2=2, axis="x")
    self.sketch_dim(name, 0, measure="axis_angle", value=math.radians(150))
    self.sketch_dim(name, 1, value=8)
    sk = self._require_doc().getObject(name)
    self.add_configuration("A")
    self.add_configuration("B")
    first = _rows(self, sk)
    self.set_configuration_values({"B": {
        first[1][0]: 20, first[2][0]: 120, first[3][0]: 12}})

    def shape():
        line, circle = sk.Geometry[0], sk.Geometry[1]
        run = line.EndPoint - line.StartPoint
        return (round(run.x, 5), round(math.degrees(
            math.atan2(run.y, run.x)), 5), round(circle.Radius, 5))
    seen = [shape()]
    for config in ("A", "B"):
        self.activate_configuration(config)
        seen.append(shape())
    report["p550_sens_angle_diametre"] = (
        [first[i][1]["A"] for i in (1, 2, 3)] == [10, 150, 8]
        and seen == [(-20, 120, 6), (-10, 150, 4), (-20, 120, 6)])
    if not report["p550_sens_angle_diametre"]:
        print("  ", first, seen, flush=True)


def p551_cotes_d_esquisse_retouchees(self, mark, report, etat):
    mark("p551: cote renommée, supprimée, ajoutée, pilotée après coup")
    from engine.kernel import dispatch
    sk, _ = _triangle(self, "Cotes retouchées")
    self.add_configuration("A")
    self.add_configuration("B")
    rows = _rows(self, sk)
    self.set_configuration_values({"B": {
        rows[1][0]: 6, rows[2][0]: 8, rows[3][0]: 10}})

    def ids():
        return [d["id"] for d in self.sketch_state(sk.Name)["dims"]]
    # Nommée, puis son nom effacé : ses valeurs la suivent.
    self.sketch_set_dim(sk.Name, ids()[2], name="grand_cote")
    named = _rows(self, sk).get("grand_cote", (None, None))
    self.sketch_set_dim(sk.Name, ids()[2], name="")
    cleared = _rows(self, sk).get(3, (None, None))
    report["p551_nom"] = (
        named == ("dim:%s.grand_cote" % sk.Name, {"A": 5, "B": 10})
        and cleared[1] == {"A": 5, "B": 10} and "grand_cote" not in cleared[0])
    # La première supprimée décale les rangs des autres ; une neuve ne
    # prend pas ses valeurs.
    self.sketch_delete_constraint(sk.Name, ids()[0])
    self.sketch_dim(sk.Name, 0)
    after = _rows(self, sk)
    self.activate_configuration("A")
    back = list(_dims(self, sk).values())
    report["p551_supprimee_ajoutee"] = (
        [after[i][1] for i in (1, 2, 3)] == [
            {"A": 4, "B": 8}, {"A": 5, "B": 10}, {"A": 6, "B": 6}]
        and back == [4, 5, 6])
    if not (report["p551_nom"] and report["p551_supprimee_ajoutee"]):
        print("  ", named, cleared, after, back, flush=True)
    # Une cote jamais enregistrée se règle depuis le tableau.
    self.sketch_delete_constraint(sk.Name, ids()[2])
    self.sketch_dim(sk.Name, 0)
    fresh = _rows(self, sk)[3][0]
    self.set_configuration_values({"B": {fresh: 7}})
    report["p551_neuve_dans_le_tableau"] = (
        "#" in fresh and _rows(self, sk)[3][1] == {"A": 6, "B": 7})
    refused = [dispatch(self, "set_configuration_values", {"values": {
        "B": {_rows(self, sk)[3][0]: size}}}) for size in (0, -3)]
    report["p551_zero_refuse"] = (
        all("plus grande que zéro" in r.get("error", "") for r in refused)
        and _rows(self, sk)[3][1] == {"A": 6, "B": 7})
    if not (report["p551_neuve_dans_le_tableau"]
            and report["p551_zero_refuse"]):
        print("  ", fresh, _rows(self, sk), refused, flush=True)
    # Une équation la tient : elle quitte le tableau, et y revient.
    self.set_variable("L", 6.5)
    self.sketch_set_dim(sk.Name, ids()[2], expr="Variables.L")
    held = _rows(self, sk)
    self.activate_configuration("B")
    followed = list(_dims(self, sk).values())
    report["p551_equation"] = (
        3 not in held and followed == [8, 10, 6.5])
    if not report["p551_equation"]:
        print("  ", held, followed, flush=True)


def p552_cotes_d_esquisse_et_reste_de_la_piece(self, mark, report, etat):
    mark("p552: cotes d'esquisse : décalage, annuler, fichier, impossible")
    import os
    import tempfile
    from engine.kernel import dispatch
    sk, pad = _triangle(self, "Triangle impossible")
    self.add_configuration("A")
    self.add_configuration("B")
    key = _rows(self, sk)[1][0]
    reply = dispatch(self, "set_configuration_values",
                     {"values": {"B": {key: 50}}})
    sk = self._require_doc().getObject(sk.Name)
    intact = _rows(self, sk)[1][1], _volume(self)
    # Enregistrée dans une autre configuration, elle se dit en l'activant.
    dispatch(self, "set_configuration_values", {"values": {"A": {key: 50}}})
    dispatch(self, "activate_configuration", {"name": "A"})
    errors = self.rebuild_errors()["errors"]
    dispatch(self, "activate_configuration", {"name": "B"})
    report["p552_impossible"] = (
        not reply["ok"] and intact == ({"A": 3, "B": 3}, 12)
        and bool(errors) and not self.rebuild_errors()["errors"]
        and _volume(self) == 12)
    if not report["p552_impossible"]:
        print("  ", reply, intact, errors, self.rebuild_errors()["errors"],
              _volume(self), flush=True)
    dispatch(self, "set_configuration_values", {"values": {"A": {key: 4}}})
    dispatch(self, "activate_configuration", {"name": "A"})
    changed = _volume(self)
    self.undo()
    undone = _volume(self)
    self.redo()
    path = os.path.join(tempfile.mkdtemp(dir=os.path.expanduser("~")),
                        "cotes.FCStd")
    self.save_part(path)
    self.open_part(path)
    dispatch(self, "activate_configuration", {"name": "B"})
    opened = _volume(self)
    dispatch(self, "activate_configuration", {"name": "A"})
    report["p552_annuler_fichier"] = (
        changed != 12 and [undone, opened] == [12, 12]
        and _volume(self) == changed)
    if not report["p552_annuler_fichier"]:
        print("  ", changed, undone, opened, _volume(self), flush=True)
    # Un rectangle libre et sa copie décalée : c'est la copie qui bouge.
    self.new_part("Décalage configuré")
    name = self.sketch_start(plane="XY")["sketch"]
    state = self.sketch_add_rectangle(name, 0, 0, 40, 30)
    self.sketch_offset(name, [e["id"] for e in state["entities"]], 5)
    sk = self._require_doc().getObject(name)
    self.add_configuration("A")
    self.add_configuration("B")
    rank, row = next((k, r) for k, r in _rows(self, sk).items()
                     if r[1]["A"] == 5)

    def spans():
        return [round(max(p.x for g in part for p in (
            g.StartPoint, g.EndPoint)) - min(p.x for g in part for p in (
                g.StartPoint, g.EndPoint)), 5)
            for part in (sk.Geometry[:4], sk.Geometry[4:])]
    self.set_configuration_values({"B": {row[0]: 8}})
    seen = [spans()]
    for config in ("A", "B"):
        self.activate_configuration(config)
        seen.append(spans())
    report["p552_decalage"] = seen == [[40, 56], [40, 50], [40, 56]]
    if not report["p552_decalage"]:
        print("  ", rank, row, seen, flush=True)
