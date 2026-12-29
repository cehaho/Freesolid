"""Selftest — assemblage : instances, contraintes, interférences, solveur.

Une fonction par étape, dans l'ordre d'exécution ;
``engine/selftest/__init__.py`` fixe l'ordre global.
"""

import os
import tempfile


def p10_deux_instances(self, mark, report, etat):
    mark("p10: assemblage — deux instances d'une pièce")
    self.new_part("Pièce à assembler")
    self.add_rect_sketch(20, 20)
    self.add_pad(10)
    asm_part = os.path.join(tempfile.gettempdir(),
                            "freesolid-selftest-part.FCStd")
    self.save_part(asm_part)
    self.new_assembly()
    self.insert_component(asm_part)
    tree = self.insert_component(asm_part)
    report["p10_two_components"] = len(tree["components"]) == 2
    report["p10_genre_composant"] = all(
        c.get("type_key") == "component" for c in tree["components"])
    second = tree["components"][1]["name"]
    # La seconde arrive à côté de la première, pas dedans : on voit ses
    # faces, on peut la contraindre.
    import Part
    boxes = [Part.getShape(self._doc.getObject(c["name"])).BoundBox
             for c in tree["components"]]
    report["p10_insertion_a_cote"] = boxes[1].XMin > boxes[0].XMax
    tree = self.move_component(second, x=30, z=10, yaw=45)
    moved = next(c for c in tree["components"]
                 if c["name"] == second)
    report["p10_move_ok"] = abs(moved["position"][0] - 30) < 1e-9
    meshes = self.tessellate_assembly()
    report["p10_assembly_meshes_ok"] = (
        len(meshes["components"]) == 2
        and all(c["mesh"]["indices"]
                for c in meshes["components"]))
    etat.second = second
    etat.tree = tree


def p10_contrainte_fixe(self, mark, report, etat):
    second = etat.second  # posé par assemblage.p10_deux_instances
    tree = etat.tree  # posé par assemblage.p10_deux_instances
    mark("p10: contrainte fixe — le solveur déplace le composant")
    first_comp = tree["components"][0]["name"]
    report["p10_first_grounded"] = tree["components"][0]["grounded"]
    tree = self.add_joint(first_comp, second,
                          type="fixe", sub1="Face1", sub2="Face1")
    report["p10_joints_listed"] = len(tree.get("joints", ())) >= 2
    comp2 = next(c for c in tree["components"]
                 if c["name"] == second)
    # Il était en (30, 0, 10) yaw 45 — la contrainte fixe doit
    # l'avoir ramené ailleurs.
    report["p10_joint_solved"] = (
        abs(comp2["position"][0] - 30) > 1e-6
        or abs(comp2["position"][2] - 10) > 1e-6
        or abs(comp2["rotation"][0] - 45) > 1e-6)
    asm = self.assembly_tree()
    report["p10_assembly_tree_ok"] = (
        len(asm["components"]) == 2
        and len(asm.get("joints", ())) >= 2)
    solved = self.solve_assembly()
    report["p10_solve_op_ok"] = (
        len(solved["components"]) == 2
        and "joints" in solved)
    # 2 existants + (3 - 1) copies du second = 4 composants.
    arrayed = self.array_component(second, count=3, dx=80)
    report["p10_array_ok"] = len(arrayed["components"]) == 4


def p16_interferences(self, mark, report, etat):
    mark("p16: interférences (les instances se chevauchent)")
    inter = self.check_interference()
    report["p16_interference_found"] = (
        len(inter["interferences"]) >= 1)


def spike_solveur_assemblage(self, mark, report, etat):
    mark("spike: solveur d'assemblage headless (rapport)")
    report["spike_assembly"] = self.spike_assembly()
    import json
    print("selftest> spike assemblage : " + json.dumps(
        report["spike_assembly"], ensure_ascii=False), flush=True)


def p152_piece_reenregistree_relue(self, mark, report, etat):
    mark("p152: assemblage — une pièce réenregistrée est relue")
    # La pièce, déjà ouverte (cachée) pour un assemblage précédent, a
    # changé sur disque : l'insertion suivante lit le fichier, pas la
    # copie périmée (FreeCAD note le chemin avec « / » sous Windows).
    path = os.path.join(tempfile.gettempdir(),
                        "freesolid-selftest-relue.FCStd")
    self.new_part("Relue")
    self.add_rect_sketch(30, 10)
    self.save_part(path)
    self.new_assembly()
    self.insert_component(path)
    self.new_part("Relue")
    self.add_rect_sketch(30, 10)
    self.add_pad(5)
    self.save_part(path)
    self.new_assembly()
    tree = self.insert_component(path)
    link = self._doc.getObject(tree["components"][0]["name"])
    report["p152_piece_relue"] = abs(
        link.LinkedObject.Shape.Volume - 1500.0) < 1e-6


def _pieces_a_assembler(self, dossier):
    """Une équerre percée et un arbre, enregistrés dans ``dossier``."""
    self.new_part("Socle")
    self.add_rect_sketch(40, 40)
    self.add_pad(20)
    sketch = self.sketch_start(plane="XY")["sketch"]
    self.sketch_add_circle(sketch, 0, 0, 5)
    self.sketch_finish(sketch)
    self.add_pocket(through=True, sketch=sketch, midplane=True)
    self.save_part(os.path.join(dossier, "socle.FCStd"))
    self.new_part("Arbre")
    sketch = self.sketch_start(plane="XZ")["sketch"]
    self.sketch_add_circle(sketch, 0, 0, 5)
    self.sketch_finish(sketch)
    self.add_pad(50, sketch=sketch)
    self.save_part(os.path.join(dossier, "arbre.FCStd"))


def _cylindre(self, composant):
    """Nom de la face cylindrique d'un composant."""
    faces = self._doc.getObject(composant).LinkedObject.Shape.Faces
    return next("Face{}".format(i + 1) for i, face in enumerate(faces)
                if face.Surface.TypeId == "Part::GeomCylinder")


def _socle_et_arbre(self, dossier):
    self.new_assembly()
    self.insert_component(os.path.join(dossier, "socle.FCStd"))
    tree = self.insert_component(os.path.join(dossier, "arbre.FCStd"))
    return [c["name"] for c in tree["components"]]


def p175_assemblage_rouvert(self, mark, report, etat):
    mark("p175: assemblage — enregistré puis rouvert, ses pièces sont là")
    import shutil
    # Plus profond que le dossier provisoire : un chemin relatif pris de
    # celui-ci ne mène pas aux pièces.
    racine = tempfile.mkdtemp(prefix="freesolid-selftest-")
    dossier = os.path.join(racine, "a", "b")
    os.makedirs(dossier)
    etat.dossier_asm = dossier
    _pieces_a_assembler(self, dossier)
    socle, arbre = _socle_et_arbre(self, dossier)
    self.add_joint(socle, arbre, type="concentrique",
                   sub1=_cylindre(self, socle), sub2=_cylindre(self, arbre))
    report["p175_neuf_sans_chemin"] = self.document_status()["path"] is None
    provisoire = self._doc.FileName
    avant = [c["position"] for c in self.assembly_tree()["components"]]
    path = os.path.join(dossier, "ensemble.FCStd")
    self.save_part(path)
    report["p175_chemin_enregistre"] = (
        bool(self.document_status()["path"])
        and not os.path.exists(provisoire))

    def rouvert(tree):
        return (len(self.tessellate_assembly()["components"]) == 2
                and all(abs(a - b) < 1e-6 for x, y in zip(
                    avant, [c["position"] for c in tree["components"]])
                    for a, b in zip(x, y)))
    tree = self.open_part(path)
    report["p175_rouvert"] = rouvert(tree) and not tree["missing"]
    # Enregistré ailleurs, il retrouve encore ses pièces.
    ailleurs = os.path.join(racine, "ensemble.FCStd")
    self.save_part(ailleurs)
    report["p175_enregistre_ailleurs"] = rouvert(self.open_part(ailleurs))
    # Le dossier déplacé entier : les liens relatifs suivent.
    self.save_part(path)
    self.new_part("Vide")
    App = self._app()
    for doc in list(App.listDocuments().values()):
        if str(doc.FileName).replace("\\", "/").endswith(
                ("/socle.FCStd", "/arbre.FCStd")):
            App.closeDocument(doc.Name)
    deplace = os.path.join(racine, "c")
    shutil.move(dossier, deplace)
    report["p175_dossier_deplace"] = rouvert(
        self.open_part(os.path.join(deplace, "ensemble.FCStd")))
    shutil.move(deplace, dossier)


def p176_liens_repares(self, mark, report, etat):
    mark("p176: assemblage d'avant la 0.11.1 — ses pièces sont retrouvées")
    dossier = etat.dossier_asm  # posé par p175_assemblage_rouvert
    App = self._app()

    def ancien(path):
        # Comme on l'écrivait : d'abord dans le dossier temporaire, puis
        # déplacé sans refaire les liens.
        socle, arbre = _socle_et_arbre(self, dossier)
        noms = [self._doc.getObject(n) for n in (socle, arbre)]
        self._doc.saveAs(os.path.join(
            tempfile.gettempdir(), "freesolid-selftest-ancien.FCStd"))
        self._relink(self._doc)
        self.add_joint(socle, arbre, type="concentrique",
                       sub1=_cylindre(self, socle),
                       sub2=_cylindre(self, arbre))
        position = noms[1].Placement.Base
        self._doc.saveAs(path)
        self.new_part("Vide")
        for doc in list(App.listDocuments().values()):
            if os.path.dirname(os.path.normpath(
                    str(doc.FileName))) == os.path.normpath(dossier):
                App.closeDocument(doc.Name)
        return position

    path = os.path.join(dossier, "ancien.FCStd")
    avant = ancien(path)
    tree = self.open_part(path)
    solved = self.solve_assembly()
    report["p176_liens_repares"] = (
        tree["relinked"] == 2 and not tree["missing"]
        and len(self.tessellate_assembly()["components"]) == 2
        and all(abs(a - b) < 1e-6 for a, b in zip(
            avant, solved["components"][1]["position"])))
    # Enregistré une fois, il se rouvre sans réparation.
    self.save_part(path)
    report["p176_repare_enregistre"] = self.open_part(path)["relinked"] == 0
    # Une pièce disparue : nommée, sans empêcher l'ouverture.
    ancien(path)
    os.remove(os.path.join(dossier, "arbre.FCStd"))
    tree = self.open_part(path)
    report["p176_piece_introuvable"] = (
        tree["missing"] == ["arbre.FCStd"] and tree["relinked"] == 1)


def p177_piece_fixee(self, mark, report, etat):
    mark("p177: une contrainte ne déplace pas la pièce fixée")
    dossier = tempfile.mkdtemp(prefix="freesolid-selftest-")
    _pieces_a_assembler(self, dossier)
    tenus = []
    for genre in ("concentrique", "pivot", "glissiere", "verrouillage"):
        for libre_d_abord in (True, False):
            socle, arbre = _socle_et_arbre(self, dossier)
            pieces = [(arbre, _cylindre(self, arbre)),
                      (socle, _cylindre(self, socle))]
            if not libre_d_abord:
                pieces.reverse()
            tree = self.add_joint(pieces[0][0], pieces[1][0], type=genre,
                                  sub1=pieces[0][1], sub2=pieces[1][1])
            fixe, libre = tree["components"]
            tenus.append(
                max(map(abs, fixe["position"] + fixe["rotation"])) < 1e-6
                and abs(libre["position"][0]) < 1e-6)
    report["p177_piece_fixee"] = all(tenus)
    # Une troisième pièce, cliquée d'abord, rejoint un ensemble qui tient.
    socle, arbre = _socle_et_arbre(self, dossier)
    self.add_joint(arbre, socle, type="concentrique",
                   sub1=_cylindre(self, arbre), sub2=_cylindre(self, socle))
    tree = self.insert_component(os.path.join(dossier, "socle.FCStd"))
    avant = [c["position"] + c["rotation"] for c in tree["components"][:2]]
    bague = tree["components"][2]["name"]
    tree = self.add_joint(bague, arbre, type="concentrique",
                          sub1=_cylindre(self, bague),
                          sub2=_cylindre(self, arbre))
    apres = [c["position"] + c["rotation"] for c in tree["components"][:2]]
    report["p177_ensemble_tient"] = all(
        abs(a - b) < 1e-6 for x, y in zip(avant, apres)
        for a, b in zip(x, y))
