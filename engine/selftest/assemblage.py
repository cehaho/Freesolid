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


def p178_modifier_contrainte(self, mark, report, etat):
    mark("p178: une contrainte posée se modifie")
    from engine.kernel import dispatch
    dossier = tempfile.mkdtemp(prefix="freesolid-selftest-")
    _pieces_a_assembler(self, dossier)
    socle, arbre = _socle_et_arbre(self, dossier)

    def modifier(**params):
        """Par la porte de l'interface : c'est elle qui annule un échec."""
        return dispatch(self, "edit_joint", params)

    def libre():
        comp = self.assembly_tree()["components"][1]
        return comp["position"] + comp["rotation"]

    def proches(a, b):
        return all(abs(x - y) < 1e-6 for x, y in zip(a, b))

    def plan(composant, haut):
        """Face plane normale à Z dans le repère de l'assemblage."""
        import Part
        faces = Part.getShape(self._doc.getObject(composant)).Faces
        plans = [(face.CenterOfMass.z, i) for i, face in enumerate(faces)
                 if face.Surface.TypeId == "Part::GeomPlane"
                 and abs(face.normalAt(0, 0).z) > 0.99]
        return "Face{}".format((max if haut else min)(plans)[1] + 1)

    tree = self.add_joint(arbre, socle, type="concentrique",
                          sub1=_cylindre(self, arbre),
                          sub2=_cylindre(self, socle))
    joint = next(j for j in tree["joints"] if j.get("mate"))
    lu = self.joint_params(joint["name"])
    report["p178_relue"] = (
        lu["type"] == joint["mate"] == "concentrique"
        and {(lu["component1"], lu["sub1"]), (lu["component2"], lu["sub2"])}
        == {(arbre, _cylindre(self, arbre)), (socle, _cylindre(self, socle))}
        and lu["length_max"] is None)
    cles = ("joint", "component1", "sub1", "component2", "sub2")
    memes = {k: lu[k] for k in cles}

    # Rien de changé : la pièce ne bouge pas, même glissée sur l'axe.
    place = libre()
    self.move_component(arbre, x=place[0], y=place[1], z=place[2] + 7,
                        yaw=place[3], pitch=place[4], roll=place[5])
    place = libre()
    modifier(type="concentrique", **memes)
    report["p178_sans_effet"] = proches(libre(), place)

    # Le type et les faces : la contrainte garde son nom interne, sa place.
    haut = {"joint": lu["joint"], "component1": socle, "component2": arbre,
            "sub1": plan(socle, True), "sub2": plan(arbre, True)}
    rang = [j["name"] for j in tree["joints"]]
    tree = modifier(type="coincidente", **haut)["result"]
    neuf = next(j for j in tree["joints"] if j["name"] == lu["joint"])
    report["p178_type_et_faces"] = (
        [j["name"] for j in tree["joints"]] == rang
        and neuf["mate"] == "coincidente"
        and self.joint_params(lu["joint"])["sub1"] in (
            haut["sub1"], haut["sub2"])
        and neuf["label"] != joint["label"]
        and neuf["label"].startswith(self._t("Coïncidente")))

    # La valeur : l'écart entre les deux faces suit.
    def ecart():
        import Part
        z = [Part.getShape(self._doc.getObject(c)).Faces[
            int(haut[s][4:]) - 1].CenterOfMass.z
            for c, s in ((socle, "sub1"), (arbre, "sub2"))]
        return abs(z[1] - z[0])
    ecarts = [ecart()]
    for valeur in (12, 5):
        modifier(type="distance", distance=valeur, **haut)
        ecarts.append(ecart())
    report["p178_valeur"] = proches(ecarts, [0, 12, 5])
    report["p178_valeur_relue"] = (
        self.joint_params(lu["joint"])["distance"] == 5)

    # Retournée : l'axe de la pièce change de sens.
    axe = self._doc.getObject(arbre).Placement.Rotation
    modifier(type="distance", distance=5, flip=True, **haut)
    V = self._app().Vector
    # L'arbre est extrudé le long de Y.
    tourne = self._doc.getObject(arbre).Placement.Rotation
    report["p178_retournee"] = axe.multVec(V(0, 1, 0)).dot(
        tourne.multVec(V(0, 1, 0))) < -0.99

    # Un nom donné à la main reste.
    self._doc.getObject(lu["joint"]).Label = "Mon appui"
    modifier(type="cylindrique", length_min=-5, length_max=5, **memes)
    apres = self.joint_params(lu["joint"])
    report["p178_nom_et_limites"] = (
        apres["label"] == "Mon appui" and apres["type"] == "cylindrique"
        and (apres["length_min"], apres["length_max"]) == (-5, 5))
    modifier(type="cylindrique", length_max=8, **memes)
    apres = self.joint_params(lu["joint"])
    report["p178_limite_levee"] = (
        apres["length_min"] is None and apres["length_max"] == 8)

    # Refusée (les deux pièces sont fixées) : tout revient comme avant.
    self.set_component_grounded(arbre, True)
    place = libre()
    reponse = modifier(type="distance", distance=3, **haut)
    report["p178_refus"] = (
        not reponse["ok"] and self.joint_params(lu["joint"]) == apres
        and proches(libre(), place))
    self.set_component_grounded(arbre, False)

    # Relue après enregistrement, type compris.
    path = os.path.join(dossier, "ensemble.FCStd")
    self.save_part(path)
    self.open_part(path)
    report["p178_rouverte"] = self.joint_params(lu["joint"]) == apres

    # Un fichier d'avant : le type se déduit de la liaison native.
    self._doc.getObject(lu["joint"]).removeProperty("FreeSolidMate")
    report["p178_fichier_ancien"] = self.joint_params(
        lu["joint"])["type"] == "concentrique"


def _haut(self, composant):
    """Nom de la face plane la plus haute d'un composant."""
    import Part
    faces = Part.getShape(self._doc.getObject(composant)).Faces
    plans = [(face.CenterOfMass.z, i) for i, face in enumerate(faces)
             if face.Surface.TypeId == "Part::GeomPlane"
             and abs(face.normalAt(0, 0).z) > 0.99]
    return "Face{}".format(max(plans)[1] + 1)


def _deux_socles(self, dossier):
    """Un socle fixé, un second posé dessus (dessus sur dessus, à 5 mm) ;
    l'assemblage n'est pas enregistré."""
    from engine.kernel import dispatch
    self.new_assembly()
    chemin = os.path.join(dossier, "socle.FCStd")
    self.insert_component(chemin)
    tree = self.insert_component(os.path.join(dossier, "plot.FCStd"))
    bas, haut = [c["name"] for c in tree["components"]]
    dispatch(self, "add_joint", {
        "component1": bas, "component2": haut, "type": "distance",
        "distance": 5, "sub1": _haut(self, bas), "sub2": _haut(self, haut)})
    return bas, haut


def _socle_et_plot(self):
    dossier = tempfile.mkdtemp(prefix="freesolid-selftest-")
    _pieces_a_assembler(self, dossier)
    self.new_part("Plot")
    self.add_rect_sketch(10, 10)
    self.add_pad(8)
    self.save_part(os.path.join(dossier, "plot.FCStd"))
    return dossier


def _extrusion(tree):
    return next(f["name"] for f in tree["features"]
                if f["type_key"] == "pad")


def p225_ouvrir_la_piece(self, mark, report, etat):
    mark("p225: ouvrir la pièce d'un composant, revenir à l'assemblage")
    from engine.kernel import dispatch
    dossier = _socle_et_plot(self)
    bas, haut = _deux_socles(self, dossier)

    def altitude():
        import Part
        return Part.getShape(self._doc.getObject(haut)).BoundBox.ZMin

    avant = altitude()
    liaisons = len(self.assembly_tree()["joints"])
    tree = dispatch(self, "open_component", {"component": bas})["result"]
    etat_doc = self.document_status()
    report["p225_piece_ouverte"] = (
        tree["file"] == "socle" and tree["parent_assembly"] == {"file": None}
        and not etat_doc["modified"] and etat_doc["assembly_modified"]
        and str(etat_doc["path"]).endswith("socle.FCStd"))
    # La pièce se modifie, s'annule et s'enregistre comme d'habitude.
    pad = _extrusion(tree)
    dispatch(self, "set_params", {"feature": pad, "values": {"length": 50}})
    dispatch(self, "undo", {})
    annule = abs(self._body.Shape.BoundBox.ZLength - 20) < 1e-6
    dispatch(self, "set_params", {"feature": pad, "values": {"length": 30}})
    refus = dispatch(self, "return_to_assembly", {})
    report["p225_retour_refuse"] = (
        annule and not refus["ok"] and not self._assembly)
    dispatch(self, "save_part", {"path": self.document_status()["path"]})
    tree = dispatch(self, "return_to_assembly", {})["result"]
    # Le socle a 10 mm de plus : le plot, contraint à son dessus, monte.
    report["p225_assemblage_suit"] = (
        len(tree["components"]) == 2 and len(tree["joints"]) == liaisons
        and tree["component"] == bas and not tree["broken"]
        and not tree["missing"] and tree["problem"] is None
        and abs(altitude() - avant - 10) < 1e-6)
    # Rien n'est perdu de l'assemblage : ni son état, ni ses annulations.
    etat_doc = self.document_status()
    report["p225_assemblage_garde"] = (
        etat_doc["modified"] and etat_doc["path"] is None
        and os.path.exists(self._provisional)
        and dispatch(self, "undo", {})["ok"]
        and len(self.assembly_tree()["joints"]) == liaisons - 1
        and dispatch(self, "redo", {})["ok"]
        and len(self.assembly_tree()["joints"]) == liaisons
        and abs(altitude() - avant - 10) < 1e-6)
    # Enregistré, rien de changé : on revient sans rien à enregistrer.
    chemin = os.path.join(dossier, "ensemble.FCStd")
    dispatch(self, "save_part", {"path": chemin})
    tree = dispatch(self, "open_component", {"component": haut})["result"]
    nom = tree["parent_assembly"] == {"file": "ensemble"}
    ecrase = dispatch(self, "save_part", {"path": chemin})
    dispatch(self, "return_to_assembly", {})
    report["p225_aller_retour_simple"] = (
        nom and not ecrase["ok"] and not self.document_status()["modified"])
    # Enregistrée sous un autre nom : le composant suit le nouveau fichier.
    tree = dispatch(self, "open_component", {"component": haut})["result"]
    dispatch(self, "set_params",
             {"feature": _extrusion(tree), "values": {"length": 12}})
    dispatch(self, "save_part",
             {"path": os.path.join(dossier, "plot-long.FCStd")})
    dispatch(self, "return_to_assembly", {})
    suivi = self.document_status()["modified"]
    dispatch(self, "save_part", {"path": chemin})
    self.open_part(chemin)
    cible = self._doc.getObject(haut).LinkedObject
    report["p225_enregistree_sous"] = (
        suivi and cible.Document.FileName.endswith("plot-long.FCStd")
        and abs(cible.Shape.BoundBox.ZLength - 12) < 1e-6)


def p226_retour_sans_garder(self, mark, report, etat):
    mark("p226: revenir sans garder, face disparue, abandon")
    from engine.kernel import dispatch
    dossier = _socle_et_plot(self)
    bas, haut = _deux_socles(self, dossier)
    App = self._app()

    def hauteur():
        return self._doc.getObject(bas).LinkedObject.Shape.BoundBox.ZLength

    tree = dispatch(self, "open_component", {"component": bas})["result"]
    dispatch(self, "set_params",
             {"feature": _extrusion(tree), "values": {"length": 44}})
    tree = dispatch(self, "return_to_assembly", {"discard": True})["result"]
    report["p226_sans_garder"] = (
        abs(hauteur() - 20) < 1e-6 and not tree["broken"]
        and not tree["missing"] and tree["problem"] is None
        and dispatch(self, "undo", {})["ok"]
        and dispatch(self, "redo", {})["ok"])
    # Une pièce insérée dans la pièce ferme son fichier : le composant qui
    # la vise est rebranché au retour.
    dispatch(self, "open_component", {"component": bas})
    insere = dispatch(self, "add_part",
                      {"path": os.path.join(dossier, "plot.FCStd"), "z": 60})
    tree = dispatch(self, "return_to_assembly", {"discard": True})["result"]
    report["p226_composant_rebranche"] = (
        insere["ok"] and not tree["missing"]
        and len(self.tessellate_assembly()["components"]) == 2)
    # La face que visait la contrainte disparaît : elle est nommée.
    cylindre = _cylindre(self, bas)
    dispatch(self, "add_joint", {
        "component1": bas, "component2": haut, "type": "tangente",
        "sub1": cylindre, "sub2": "Face1"})
    # Le perçage est la dernière fonction ; sa face est la dernière.
    tree = dispatch(self, "open_component", {"component": bas})["result"]
    dispatch(self, "delete_feature", {"feature": next(
        f["name"] for f in tree["features"] if f["type_key"] == "pocket")})
    dispatch(self, "save_part", {"path": self.document_status()["path"]})
    reponse = dispatch(self, "return_to_assembly", {})
    report["p226_face_disparue"] = (
        reponse["ok"] and bool(reponse["result"]["broken"]))
    # Un autre document abandonne les deux, sans rien laisser ouvert.
    dispatch(self, "open_component", {"component": bas})
    provisoire = self._parked.provisional
    ensemble = self._parked.doc.Name
    self.new_part("Vide")
    report["p226_abandon"] = (
        self._parked is None and not os.path.exists(provisoire)
        and ensemble not in App.listDocuments()
        and not dispatch(self, "return_to_assembly", {})["ok"]
        and "parent_assembly" not in self.get_tree())


def p216_corps_insere(self, mark, report, etat):
    mark("p216: assemblage — le corps inséré est celui qui reste")
    dossier = tempfile.mkdtemp(prefix="freesolid-selftest-")

    def bloc(x, merge=True):
        sketch = self.sketch_start(plane="XY")["sketch"]
        self.sketch_add_rectangle(sketch, x, 0, x + 10, 10)
        self.sketch_finish(sketch)
        self.add_pad(10, sketch=sketch, merge=merge)
        return self._require_body().Name

    # Le premier corps fond dans le second.
    self.new_part("Fondus")
    outil = bloc(0)
    garde = bloc(5, merge=False)
    self.set_active_body(garde)
    self.add_boolean(outil, type="fuse")
    fondus = os.path.join(dossier, "fondus.FCStd")
    self.save_part(fondus)
    # Deux corps qui restent.
    self.new_part("Deux corps")
    bloc(0)
    bloc(30, merge=False)
    deux = os.path.join(dossier, "deux.FCStd")
    self.save_part(deux)

    self.new_assembly()
    un = self.insert_component(fondus)
    lien = self._doc.getObject(un["components"][0]["name"])
    report["p216_corps_fondu"] = (
        lien.LinkedObject.Name == garde
        and abs(lien.LinkedObject.Shape.Volume - 1500) < 1e-6)
    lot = self.insert_component(deux)["components"]
    report["p216_deux_corps"] = (
        [c["label"] for c in lot] == ["fondus", "deux"]
        and _solides(self, lot[1]["name"]) == 2)


def _solides(self, composant):
    """Combien de solides montre un composant."""
    import Part
    return len(Part.getShape(self._doc.getObject(composant)).Solids)


def p239_premier_enregistrement(self, mark, report, etat):
    mark("p239: assemblage neuf enregistré loin de ses pièces")
    from engine.assembly import stored_links
    racine = tempfile.mkdtemp(prefix="freesolid-selftest-")
    pieces = os.path.join(racine, "pieces")
    ensembles = os.path.join(racine, "ensembles", "a")
    os.makedirs(pieces)
    os.makedirs(ensembles)
    self.new_part("Pièce")
    self.add_rect_sketch(10, 10)
    self.add_pad(5)
    self.save_part(os.path.join(pieces, "piece.FCStd"))
    self.new_assembly()
    self.insert_component(os.path.join(pieces, "piece.FCStd"))
    chemin = os.path.join(ensembles, "ensemble.FCStd")
    self.save_part(chemin)
    # Le chemin part du dossier de l'assemblage, pas du dossier courant.
    ecrit = [file for file, _name in stored_links(chemin).values()]
    report["p239_chemin_relatif"] = ecrit == ["../../pieces/piece.FCStd"]
    # Et rien qu'un fichier : le vide qui tenait sa place est parti.
    report["p239_un_seul_fichier"] = (
        os.listdir(ensembles) == ["ensemble.FCStd"])


def p240_tous_les_corps(self, mark, report, etat):
    mark("p240: assemblage — un composant emporte tous ses corps")
    import Part
    from engine.kernel import dispatch
    dossier = tempfile.mkdtemp(prefix="freesolid-selftest-")

    def bloc(x, haut=10, merge=True):
        sketch = self.sketch_start(plane="XY")["sketch"]
        self.sketch_add_rectangle(sketch, x, 0, x + 10, 10)
        self.sketch_finish(sketch)
        self.add_pad(haut, sketch=sketch, merge=merge)
        return self._require_body().Name

    def forme(composant):
        return Part.getShape(self._doc.getObject(composant))

    def dessus(composant, z):
        """La face horizontale tournée vers le haut, à la hauteur z."""
        return next(
            "Face{}".format(i + 1)
            for i, face in enumerate(forme(composant).Faces)
            if face.normalAt(0, 0).z > 0.9
            and abs(face.CenterOfMass.z - z) < 1e-6)

    def dessous(composant):
        return next(
            "Face{}".format(i + 1)
            for i, face in enumerate(forme(composant).Faces)
            if face.normalAt(0, 0).z < -0.9)

    def altitude(composant):
        return self._doc.getObject(composant).Placement.Base.z

    def volume(composant):
        return forme(composant).Volume

    def porteurs():
        return len([o for o in self._doc.Objects
                    if o.TypeId == "Part::Compound"])

    def near(value, wanted):
        return abs(value - wanted) < 1e-3

    piece = os.path.join(dossier, "piece.FCStd")
    cale = os.path.join(dossier, "cale.FCStd")
    chemin = os.path.join(dossier, "ensemble.FCStd")
    self.new_part("Cale")
    bloc(0)
    self.save_part(cale)
    self.new_part("Pièce")
    premier = bloc(0)
    self.save_part(piece)

    # Assemblée quand elle n'avait qu'un corps : contrainte dessus.
    self.new_assembly()
    pose = dispatch(self, "insert_component", {"path": piece})["result"]
    support = pose["components"][0]["name"]
    pose = dispatch(self, "insert_component", {"path": cale})["result"]
    libre = pose["components"][1]["name"]
    dispatch(self, "add_joint", {
        "component1": support, "component2": libre, "type": "coincidente",
        "sub1": dessus(support, 10), "sub2": dessous(libre)})
    dispatch(self, "save_part", {"path": chemin})
    avant = altitude(libre)

    # Un second corps, plus haut, ajouté dans le fichier : il vient à
    # l'ouverture, et la contrainte tient toujours le premier.
    self.open_part(piece)
    second = bloc(30, haut=20, merge=False)
    self.save_part(piece)
    tree = self.open_part(chemin)
    report["p240_corps_ajoute"] = (
        len(tree["components"]) == 2 and not tree["broken"]
        and _solides(self, support) == 2 and near(volume(support), 3000)
        and near(altitude(libre), avant) and near(avant, 10))

    # Une contrainte sur le second corps ; elle suit sa hauteur, changée
    # par « Ouvrir la pièce ».
    joint = tree["joints"][-1]["name"]
    pose = dispatch(self, "edit_joint", {
        "joint": joint, "component1": support, "component2": libre,
        "type": "coincidente", "sub1": dessus(support, 20),
        "sub2": dessous(libre)})
    haut = pose["ok"] and near(altitude(libre), 20)
    tree = dispatch(self, "open_component", {"component": support})["result"]
    dispatch(self, "set_params", {
        "feature": self._doc.getObject(second).Tip.Name,
        "values": {"length": 25}})
    dispatch(self, "save_part", {"path": piece})
    tree = dispatch(self, "return_to_assembly", {})["result"]
    report["p240_contrainte_second_corps"] = (
        haut and near(altitude(libre), 25) and not tree["broken"]
        and tree["problem"] is None)
    maille = {c["name"]: c for c in
              self.tessellate_assembly()["components"]}
    report["p240_affiche_et_nomme"] = (
        set(maille) == {support, libre}
        and len(maille[support]["mesh"]["groups"]) == 12
        and [c["name"] for c in tree["components"]] == [support, libre])

    # Interférence avec le second corps ; copie et suppression.
    copie = dispatch(self, "array_component", {
        "component": support, "count": 2, "dx": 35})["result"]
    double = copie["components"][-1]["name"]
    pris = self.check_interference()["interferences"]
    report["p240_interference"] = (
        len(pris) == 1 and near(pris[0]["volume_mm3"], 500))
    seul = porteurs() == 1
    dispatch(self, "delete_feature", {"feature": double})
    garde = porteurs() == 1 and _solides(self, support) == 2
    dispatch(self, "delete_feature", {"feature": support})
    vide = porteurs() == 0 and len(self.assembly_tree()["components"]) == 1
    dispatch(self, "undo", {})
    report["p240_copie_suppression"] = (
        seul and garde and vide and porteurs() == 1
        and _solides(self, support) == 2)

    # Le premier corps fond dans un troisième qui le touche : l'assemblage
    # suit, contrainte comprise.
    dispatch(self, "save_part", {"path": chemin})
    self.open_part(piece)
    pont = bloc(9, merge=False)
    self.set_active_body(pont)
    self.add_boolean(premier, type="fuse")
    self.save_part(piece)
    tree = self.open_part(chemin)
    report["p240_corps_fondu"] = (
        not tree["broken"] and _solides(self, support) == 2
        and near(volume(support), 1900 + 2500)
        and near(altitude(libre), 25))
    noms = [b.Name for b in self._component_sources(
        self._doc.getObject(support))]
    report["p240_corps_vises"] = noms == [second, pont]


def p241_corps_vise_fondu(self, mark, report, etat):
    mark("p241: assemblage — le seul corps visé fond dans un autre")
    import Part
    dossier = tempfile.mkdtemp(prefix="freesolid-selftest-")
    socle, plot, ensemble = (os.path.join(dossier, nom + ".FCStd")
                             for nom in ("socle", "plot", "ensemble"))

    def bloc(x1, x2, haut, merge=True):
        sketch = self.sketch_start(plane="XY")["sketch"]
        self.sketch_add_rectangle(sketch, x1, 0, x2, 10)
        self.sketch_finish(sketch)
        self.add_pad(haut, sketch=sketch, merge=merge)
        return self._require_body().Name

    self.new_part("Plot")
    bloc(0, 10, 10)
    self.save_part(plot)
    self.new_part("Socle")
    vise = bloc(0, 20, 10)
    self.save_part(socle)
    self.new_assembly()
    bas = self.insert_component(socle)["components"][0]["name"]
    haut = self.insert_component(plot)["components"][1]["name"]

    def face(composant, sens, z):
        formes = Part.getShape(self._doc.getObject(composant)).Faces
        return next("Face{}".format(i + 1) for i, f in enumerate(formes)
                    if f.normalAt(0, 0).z * sens > 0.9
                    and abs(f.CenterOfMass.z - z) < 1e-6)

    self.add_joint(bas, haut, "coincidente", sub1=face(bas, 1, 10),
                   sub2=face(haut, -1, 0 + self._doc.getObject(
                       haut).Placement.Base.z))
    self.save_part(ensemble)
    self.open_part(socle)
    garde = bloc(15, 40, 30, merge=False)
    self.set_active_body(garde)
    self.add_boolean(vise, type="fuse")
    self.save_part(socle)
    tree = self.open_part(ensemble)
    lien = self._doc.getObject(bas)
    joint = self._require_joint(tree["joints"][-1]["name"])
    ends = dict((link.Name, sub)
                for link, sub in self._read_joint_ends(joint))
    report["p241_redirige"] = (
        lien.LinkedObject.Name == garde and not tree["broken"]
        and abs(Part.getShape(lien).Volume - 9000) < 1e-3)
    report["p241_contrainte_retrouvee"] = (
        ends.get(bas) == face(bas, 1, 10)
        and abs(self._doc.getObject(haut).Placement.Base.z - 10) < 1e-6)
