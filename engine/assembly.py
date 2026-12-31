"""Assemblage : composants, liaisons, solveur, interférences.

Mixin de ``Kernel``. Pas d'import FreeCAD au niveau du module :
les méthodes importent le noyau à l'appel, pour éviter un cycle.
"""

import os


def _same_path(a, b):
    """Même fichier : FreeCAD garde « / », Windows écrit « \\ »."""
    return (os.path.normcase(os.path.normpath(a))
            == os.path.normcase(os.path.normpath(b)))


def stored_links(path):
    """Les liens externes écrits dans un .FCStd : ``{lien: (fichier,
    objet)}``. Lu dans le fichier : FreeCAD ne rend pas un lien cassé."""
    import xml.etree.ElementTree as ElementTree
    import zipfile
    links = {}
    try:
        with zipfile.ZipFile(path) as archive:
            root = ElementTree.fromstring(archive.read("Document.xml"))
    except (OSError, KeyError, zipfile.BadZipFile, ElementTree.ParseError):
        return links
    for obj in root.iterfind("ObjectData/Object"):
        for prop in obj.iterfind("Properties/Property"):
            if prop.get("name") != "LinkedObject":
                continue
            link = prop.find("XLink")
            if link is not None and link.get("file"):
                links[obj.get("name")] = (link.get("file"),
                                          link.get("name") or "")
    return links


def link_candidates(file, folder, temp, current=None):
    """Où chercher la pièce d'un lien cassé, dans l'ordre : le chemin
    enregistré pris du dossier temporaire, puis du dossier ``current``
    (fichiers d'avant ``_relink_from``), puis son nom à côté de
    l'assemblage."""
    file = file.replace("\\", "/")
    bases = [temp, os.path.realpath(temp)] + ([current] if current else [])
    places = [os.path.normpath(os.path.join(base, file)) for base in bases]
    places.append(os.path.join(folder, file.rsplit("/", 1)[-1]))
    return list(dict.fromkeys(places))


class AssemblyMixin:
    # -- assemblage -------------------------------------------------------

    _JOINT_TYPES = {
        # Contraintes standard d'un modeleur de bureau, traduites en
        # liaisons natives : coïncidente et tangente = distance nulle entre
        # les éléments, concentrique = cylindrique (même axe).
        "coincidente": "Distance", "tangente": "Distance",
        "concentrique": "Cylindrical", "parallele": "Parallel",
        "perpendiculaire": "Perpendicular", "angle": "Angle",
        "verrouillage": "Fixed",
        "fixe": "Fixed", "fixed": "Fixed",
        "pivot": "Revolute",
        "cylindrique": "Cylindrical",
        "glissiere": "Slider",
        "rotule": "Ball",
        "distance": "Distance",
        "engrenages": "Gears",
        "cremaillere": "RackPinion",
        "vis": "Screw",
        "courroie": "Belt",
    }

    #: Contraintes à distance nulle par construction.
    _ZERO_DISTANCE_MATES = frozenset({"coincidente", "tangente"})

    def _require_assembly(self):
        from engine.kernel import KernelError
        if self._doc is None or not self._assembly:
            raise KernelError(
                "aucun assemblage ouvert — commencez par new_assembly")
        return self._doc

    def new_assembly(self, name="Assemblage"):
        """Nouveau document d'assemblage : des pièces .FCStd insérées par
        référence (App::Link) dans un Assembly::AssemblyObject, avec le
        groupe de joints du solveur natif (plateforme de référence 1.1.3,
        repli 1.0.2)."""
        App = self._app()
        self._close_current()
        self._doc = App.newDocument("FreeSolidAsm")
        self._setup_doc(self._doc)
        self._assembly = True
        asm = self._doc.addObject("Assembly::AssemblyObject", "Assembly")
        asm.Label = str(name) if name else self._t("Assemblage")
        joints = self._doc.addObject("Assembly::JointGroup", "Joints")
        asm.addObject(joints)
        return self.assembly_tree()

    def _assembly_object(self):
        from engine.kernel import KernelError
        doc = self._require_assembly()
        for obj in doc.Objects:
            if obj.TypeId == "Assembly::AssemblyObject":
                return obj
        raise KernelError("assemblage sans Assembly::AssemblyObject — "
                          "recréez-le (ancien format)")

    def _joint_group(self):
        doc = self._require_assembly()
        for obj in doc.Objects:
            if obj.TypeId == "Assembly::JointGroup":
                return obj
        asm = self._assembly_object()
        joints = doc.addObject("Assembly::JointGroup", "Joints")
        asm.addObject(joints)
        return joints

    def _solve_assembly(self):
        from engine.kernel import (
            KernelError,
            _explain,
        )
        asm = self._assembly_object()
        try:
            asm.solve()
        except Exception as exc:  # noqa: BLE001 - sur-contraint, surtout
            raise KernelError(
                "le solveur d'assemblage a échoué : {}".format(
                    _explain(exc)))

    def insert_component(self, path):
        """Insérer une pièce : tous les corps de son fichier qui existent
        encore — pas ceux fondus dans un autre ou supprimés — en un
        composant (``engine.partbodies``).

        La pièce reste un fichier séparé — la modifier puis rouvrir
        l'assemblage met à jour toutes ses instances, comme dans
        les modeleurs courants.
        """
        import os
        from engine.kernel import KernelError
        doc = self._require_assembly()
        App = self._app()
        path = self._user_path(path, (".FCStd",), must_exist=True)
        if not getattr(doc, "FileName", ""):
            # Un App::Link externe exige un document propriétaire déjà
            # enregistré (« Owner document not saved » sinon) : première
            # insertion = enregistrement provisoire, dans un dossier à lui
            # (deux assemblages ne s'écrasent pas). « Enregistrer » demande
            # où l'écrire ; ``_save_document`` y refait les liens.
            import tempfile
            self._provisional = os.path.join(
                tempfile.mkdtemp(prefix="freesolid-"),
                "freesolid-assemblage.FCStd")
            doc.saveAs(self._provisional)
        part_doc = None
        opened_here = False
        def same_file(other):
            # FreeCAD garde « / », le chemin vérifié a « \ » sous Windows.
            return bool(other) and os.path.normcase(
                os.path.normpath(other)) == os.path.normcase(
                os.path.normpath(path))

        for open_doc in App.listDocuments().values():
            if open_doc is not doc and same_file(
                    getattr(open_doc, "FileName", "")):
                part_doc = open_doc
                break
        if part_doc is not None and not self._linked_from(doc, part_doc):
            # Ouverte pour un assemblage d'avant, peut-être enregistrée
            # depuis : la copie en mémoire serait périmée. On relit le
            # fichier (gardée seulement si cet assemblage la vise déjà).
            try:
                App.closeDocument(part_doc.Name)
            except Exception:  # noqa: BLE001
                pass
            else:
                part_doc = None
        if part_doc is None:
            try:
                part_doc = App.openDocument(path, True)  # hidden
            except TypeError:
                part_doc = App.openDocument(path)
            opened_here = True
            self._setup_doc(part_doc)
        bodies = self._living_bodies(part_doc)
        if not bodies:
            # Une pièce de l'atelier Part : le lien vise sa forme finale.
            from engine.files import part_leaves
            bodies = [o for o in part_leaves(part_doc.Objects)
                      if o.Shape.Solids][:1]
        if not bodies:
            if opened_here:
                try:
                    App.closeDocument(part_doc.Name)
                except Exception:
                    pass
            raise KernelError(
                "ni corps PartDesign ni solide dans {}".format(path))
        try:
            asm = self._assembly_object()
        except KernelError:
            asm = None  # assemblage ancien format : lien à la racine
        if asm is not None:
            # 1.1.3 : newObject évite « The graph must be a DAG ».
            link = asm.newObject("App::Link", "Component")
        else:
            link = doc.addObject("App::Link", "Component")
        link.LinkedObject = self._target_for(doc, bodies)
        link.Label = os.path.splitext(os.path.basename(path))[0]
        existing = [o for o in self._components(doc) if o is not link]
        if not existing:
            # Le premier composant est fixé, comme dans les modeleurs courants.
            try:
                self._ground(link)
            except Exception:
                pass  # sans ancrage, le solveur bougera tout — non fatal
        else:
            # Les suivants arrivent à côté, pas dans le premier : on voit
            # leurs faces, on peut les contraindre.
            doc.recompute()
            self._place_beside(link, existing)
        doc.recompute()
        return self.assembly_tree()

    def _living_bodies(self, source):
        """Corps de la pièce ``source`` tels que sa barre de retour les
        laisse, ceux qui ont de la matière d'abord ; tous à défaut."""
        bodies = [o for o in source.Objects
                  if o.TypeId == "PartDesign::Body"]
        if len(bodies) < 2:
            return bodies
        saved = (self._doc, self._body)
        try:
            # Le noyau lit cette pièce le temps de la lire.
            self._doc, self._body = source, bodies[0]
            alive = [source.getObject(name)
                     for name in self._alive_inventory()["bodies"]]
        except Exception:  # noqa: BLE001 — fichier d'une autre source
            alive = []
        finally:
            self._doc, self._body = saved
        solid = [b for b in alive if b is not None and b.Shape.Solids]
        return solid or [b for b in bodies if b.Shape.Solids] or bodies

    @staticmethod
    def _linked_from(doc, part_doc):
        """Vrai si un composant de ``doc`` vise déjà ``part_doc``."""
        for obj in doc.Objects:
            target = getattr(obj, "LinkedObject", None)
            if target is not None and getattr(target, "Document", None)                     is part_doc:
                return True
        return False

    @staticmethod
    def _place_beside(link, others):
        """Pose ``link`` sur +X, après l'encombrement de ``others``, avec
        un jeu d'un dixième de sa largeur (10 mm au moins)."""
        import FreeCAD as App
        import Part
        boxes = []
        for other in others:
            try:
                shape = Part.getShape(other)
            except Exception:  # noqa: BLE001 — lien cassé : on l'ignore
                continue
            if not shape.isNull():
                boxes.append(shape.BoundBox)
        try:
            own = Part.getShape(link).BoundBox
        except Exception:  # noqa: BLE001
            return
        if not boxes or not own.isValid():
            return
        x_max = max(box.XMax for box in boxes)
        gap = max(10.0, own.XLength / 10.0)
        base = link.Placement.Base
        shift = x_max + gap - own.XMin
        link.Placement = App.Placement(
            App.Vector(base.x + shift, base.y, base.z),
            link.Placement.Rotation)

    def _relink(self, doc):
        """Refait les liens vers les pièces, depuis le fichier du document.

        FreeCAD calcule le chemin relatif d'un lien quand on le pose, et ne
        le revoit pas au ``saveAs`` ; reposer la même valeur ne change rien,
        il faut passer par ``None``. Les positions ne bougent pas."""
        for obj in doc.Objects:
            if obj.TypeId != "App::Link":
                continue
            target = obj.LinkedObject
            if target is None or target.Document is doc:
                continue
            obj.LinkedObject = None
            obj.LinkedObject = target

    def _relink_from(self, doc, path):
        """``_relink`` pour un fichier peut-être pas encore écrit.

        FreeCAD prend le dossier du document par ``canonicalFilePath`` :
        vide tant que le fichier n'existe pas, le chemin partait alors du
        dossier courant du processus. Un fichier vide tient sa place le
        temps de poser les liens."""
        import os
        placeholder = not os.path.exists(path)
        if placeholder:
            with open(path, "xb"):
                pass
        try:
            self._relink(doc)
        finally:
            if placeholder:
                os.remove(path)

    def _repair_links(self, doc, path):
        """Retrouve les pièces d'un assemblage dont les liens sont cassés.

        Jusqu'à la 0.11.0, le chemin enregistré partait du dossier
        temporaire, pas de celui de l'assemblage. On l'essaie de là, puis
        la pièce du même nom à côté de l'assemblage.

        Returns:
            ``(retrouvées, fichiers introuvables)``.
        """
        import os
        import tempfile
        from engine.kernel import KernelError
        App = self._app()
        broken = [o for o in doc.Objects
                  if o.TypeId == "App::Link" and o.LinkedObject is None]
        if not broken:
            return 0, []
        stored = stored_links(path)
        found, missing = 0, []
        for link in broken:
            file, name = stored.get(link.Name, ("", ""))
            if not file:
                missing.append(link.Label)
                continue
            target = None
            for candidate in link_candidates(
                    file, os.path.dirname(path), tempfile.gettempdir(),
                    os.getcwd()):
                try:
                    candidate = self._user_path(
                        candidate, (".FCStd",), must_exist=True)
                except KernelError:
                    continue
                part_doc = next(
                    (d for d in App.listDocuments().values()
                     if d is not doc and d.FileName and _same_path(
                         d.FileName, candidate)), None)
                opened_here = part_doc is None
                if opened_here:
                    try:
                        part_doc = App.openDocument(candidate, True)
                    except Exception:  # noqa: BLE001 — illisible : la suivante
                        continue
                target = part_doc.getObject(name)
                if target is None:
                    # Corps supprimé depuis : ce qui reste de la pièce.
                    target = next((b for b in self._living_bodies(part_doc)
                                   if b.Shape.Solids), None)
                if target is not None:
                    if opened_here:
                        self._setup_doc(part_doc)
                    break
                if opened_here:
                    App.closeDocument(part_doc.Name)
            if target is None:
                base = os.path.basename(file.replace("\\", "/"))
                if base not in missing:
                    missing.append(base)
                continue
            link.LinkedObject = target
            found += 1
        return found, missing

    def _ground(self, link):
        """Fixer un composant (GroundedJoint du module natif)."""
        import JointObject
        doc = self._require_assembly()
        joint = doc.addObject("App::FeaturePython", "GroundedJoint")
        self._joint_group().addObject(joint)
        try:
            JointObject.GroundedJoint(joint, link)
        except TypeError:
            JointObject.GroundedJoint(joint)
            if hasattr(joint, "ObjectToGround"):
                joint.ObjectToGround = link
        joint.Label = self._t("Fixé — {}").format(link.Label)

    def set_component_grounded(self, component, grounded=True):
        """Fixer ou libérer un composant (menu du composant)."""
        from engine.kernel import KernelError
        doc = self._require_assembly()
        link = doc.getObject(str(component))
        if link is None or link.TypeId != "App::Link":
            raise KernelError("composant inconnu : {}".format(component))
        anchors = [o for o in self._joint_group().Group
                   if getattr(o, "ObjectToGround", None) is link]
        if grounded and not anchors:
            self._ground(link)
        elif not grounded:
            for anchor in anchors:
                doc.removeObject(anchor.Name)
        doc.recompute()
        try:
            self._solve_assembly()
            doc.recompute()
        except KernelError:
            pass  # rien à résoudre ou sur-contraint : l'état reste lisible
        return self.assembly_tree()

    _MATE_LABELS = {
        "coincidente": "Coïncidente", "tangente": "Tangente",
        "concentrique": "Concentrique", "parallele": "Parallèle",
        "perpendiculaire": "Perpendiculaire", "angle": "Angle",
        "verrouillage": "Verrouillage", "fixe": "Fixe", "fixed": "Fixe",
        "pivot": "Pivot", "cylindrique": "Cylindrique",
        "glissiere": "Glissière", "rotule": "Rotule",
        "distance": "Distance", "engrenages": "Engrenages",
        "cremaillere": "Crémaillère", "vis": "Vis", "courroie": "Courroie",
    }

    #: Liaison native -> notre nom, pour un fichier sans ``FreeSolidMate``.
    _NATIVE_MATES = {
        "Fixed": "verrouillage", "Cylindrical": "concentrique",
        "Parallel": "parallele", "Perpendicular": "perpendiculaire",
        "Angle": "angle", "Revolute": "pivot", "Slider": "glissiere",
        "Ball": "rotule", "Distance": "distance", "Gears": "engrenages",
        "RackPinion": "cremaillere", "Screw": "vis", "Belt": "courroie",
    }

    #: Limites de mouvement : (paramètre, propriété, sa case).
    _JOINT_LIMITS = (
        ("angle_min", "AngleMin", "EnableAngleMin"),
        ("angle_max", "AngleMax", "EnableAngleMax"),
        ("length_min", "LengthMin", "EnableLengthMin"),
        ("length_max", "LengthMax", "EnableLengthMax"))

    def add_joint(self, component1, component2, type="fixe",
                  sub1=None, sub2=None, distance=None, distance2=None,
                  angle_min=None, angle_max=None,
                  length_min=None, length_max=None, angle=None,
                  flip=False):
        """Contrainte d'assemblage entre deux composants, résolue par le
        solveur natif (MbD). ``sub1``/``sub2`` : sous-élément visé
        (« Face3 », « Edge5 ») — la face cliquée dans la zone graphique.
        """
        from engine.kernel import (
            KernelError,
            _explain,
        )
        import JointObject
        doc = self._require_assembly()
        if str(type).lower() == "auto":
            # Contrainte rapide (Alt+glisser une face sur une autre) : deux
            # cylindres se centrent, le reste se plaque.
            type = self._auto_joint_type(doc, component1, sub1,
                                         component2, sub2)
        kind = self._joint_kind(type)
        ends = self._joint_ends(component1, sub1, component2, sub2)
        label = self._joint_label(kind, ends)
        held = self._grounded_placements(doc)

        joint = doc.addObject("App::FeaturePython", "Joint")
        self._joint_group().addObject(joint)
        try:
            try:
                JointObject.Joint(joint, 0)
            except Exception as exc:  # noqa: BLE001
                raise KernelError(_explain(exc))
            self._set_joint_type(joint, kind)
            self._set_joint_ends(joint, kind, ends)
            self._set_joint_values(
                joint, kind, distance=distance, distance2=distance2,
                angle=angle, flip=flip,
                limits=(angle_min, angle_max, length_min, length_max))
            joint.Label = label
            self._settle_joint(held)
        except KernelError:
            doc.removeObject(joint.Name)
            doc.recompute()
            raise
        return self.assembly_tree()

    def _require_joint(self, joint):
        from engine.kernel import KernelError
        obj = self._require_assembly().getObject(str(joint))
        if obj is None or not hasattr(obj, "JointType"):
            raise KernelError("contrainte introuvable : {}".format(joint))
        return obj

    def joint_params(self, joint):
        """Lecture : ce qu'une contrainte a pris, pour la rééditer.

        ``sub1``/``sub2`` valent None si l'élément ne se relit pas (pièce
        introuvable)."""
        obj = self._require_joint(joint)
        kind = self._mate_of(obj)
        (link1, sub1), (link2, sub2) = self._read_joint_ends(obj)

        def number(prop):
            return float(getattr(obj, prop, 0.0))
        result = {
            "joint": obj.Name, "label": obj.Label, "type": "verrouillage" if self._JOINT_TYPES[kind] == "Fixed" else kind,
            "component1": link1.Name if link1 else None, "sub1": sub1,
            "component2": link2.Name if link2 else None, "sub2": sub2,
            "distance": number("Distance"), "distance2": number("Distance2"),
            "angle": number("Angle"),
        }
        for key, prop, enable in self._JOINT_LIMITS:
            result[key] = (number(prop) if getattr(obj, enable, False)
                           else None)
        return result

    def edit_joint(self, joint, component1, component2, type,
                   sub1=None, sub2=None, distance=None, distance2=None,
                   angle_min=None, angle_max=None,
                   length_min=None, length_max=None, angle=None,
                   flip=False):
        """Modifie une contrainte posée : type, éléments, valeurs.

        Elle garde son rang, son commentaire et le nom qu'on lui a donné ;
        un nom automatique suit. ``flip`` retourne l'alignement actuel. Une
        limite absente est levée."""
        doc = self._require_assembly()
        obj = self._require_joint(joint)
        kind = self._joint_kind(type)
        before = self._read_joint_ends(obj)
        ends = self._joint_ends(component1, sub1, component2, sub2)
        old_label = obj.Label
        old_kind = self._mate_of(obj)
        automatic = all(link for link, _sub in before) and old_label in (
            self._joint_label(old_kind, before),
            self._joint_label(old_kind, before[::-1]))
        held = self._grounded_placements(doc)
        moved = ends not in (before, before[::-1])
        if kind != old_kind:
            self._set_joint_type(obj, kind)
        # Mêmes éléments : on n'y touche pas, la pièce garde sa place le
        # long de ce que la contrainte laisse libre.
        if moved or self._JOINT_TYPES[kind] != self._JOINT_TYPES[old_kind]:
            self._set_joint_ends(obj, kind, ends)
        self._set_joint_values(
            obj, kind, distance=distance, distance2=distance2, angle=angle,
            flip=flip, limits=(angle_min, angle_max, length_min, length_max),
            clear=True)
        # FreeCAD réécrit le nom quand le type change.
        obj.Label = (self._joint_label(kind, ends)
                     if automatic else old_label)
        # Un refus : la transaction de l'op remet la contrainte d'avant.
        self._settle_joint(held)
        return self.assembly_tree()

    def _joint_kind(self, type):
        """Notre nom de contrainte, vérifié."""
        from engine.kernel import KernelError
        kind = str(type).lower()
        if kind not in self._JOINT_TYPES:
            raise KernelError(
                "contrainte inconnue « {} » — attendu : {}".format(
                    type, ", ".join(sorted(set(self._JOINT_TYPES)
                                           - {"fixed"}))))
        return kind

    def _mate_of(self, joint):
        """Notre nom de la contrainte : celui posé à la création, s'il va
        encore avec la liaison native (modifiable dans FreeCAD)."""
        native = str(joint.JointType)
        kind = getattr(joint, "FreeSolidMate", "")
        if self._JOINT_TYPES.get(kind) == native and not (
                kind in self._ZERO_DISTANCE_MATES and joint.Distance != 0):
            return kind
        if native == "Distance" and float(joint.Distance) == 0.0:
            return "coincidente"
        return self._NATIVE_MATES.get(native, "distance")

    def _joint_label(self, kind, ends):
        return self._t("{} — {} / {}").format(
            self._t(self._MATE_LABELS[kind]),
            ends[0][0].Label, ends[1][0].Label)

    def _joint_ends(self, component1, sub1, component2, sub2):
        """``[(composant, sous-élément)] * 2``, vérifiés."""
        from engine.kernel import KernelError
        doc = self._require_assembly()
        ends = []
        for name, sub in ((component1, sub1), (component2, sub2)):
            obj = doc.getObject(str(name))
            if obj is None or obj.TypeId != "App::Link":
                raise KernelError("composant inconnu : {}".format(name))
            ends.append((obj, str(sub) if sub else ""))
        if str(component1) == str(component2):
            raise KernelError("choisissez deux composants différents")
        return ends

    @staticmethod
    def _read_joint_ends(joint):
        """Les deux éléments d'une contrainte posée ; (None, None) pour un
        élément illisible."""
        ends = []
        for prop in ("Reference1", "Reference2"):
            ref = getattr(joint, prop, None)
            link, sub = None, None
            if ref and ref[0] is not None:
                path = str(ref[1][0]) if ref[1] else ""
                link = ref[0]
                parts = path.split(".")
                if link.TypeId != "App::Link":
                    # Forme ancrée à l'assemblage : « Component.Face3 ».
                    link = link.Document.getObject(parts[0])
                sub = parts[-1]
            ends.append((link, sub))
        return ends

    def _held_apart(self, joint):
        """Les deux pièces tiennent au bâti sans cette contrainte ?"""
        asm = self._assembly_object()
        joint.Suppressed = True
        try:
            return all(link is not None and self._connected(asm, link)
                       for link, _sub in self._read_joint_ends(joint))
        finally:
            joint.Suppressed = False

    def _set_joint_type(self, joint, kind):
        from engine.kernel import KernelError
        target = self._JOINT_TYPES[kind]
        allowed = list(joint.getEnumerationsOfProperty("JointType"))
        if target not in allowed:
            raise KernelError(
                "cette version ne propose pas « {} » — disponibles : "
                "{}".format(target, ", ".join(allowed)))
        if str(joint.JointType) != target:
            joint.JointType = target
        # Coïncidente, tangente et distance sont la même liaison native :
        # le nom choisi est gardé pour la réédition.
        if not hasattr(joint, "FreeSolidMate"):
            joint.addProperty("App::PropertyString", "FreeSolidMate",
                              "FreeSolid", "", 4)  # 4 : cachée
        joint.FreeSolidMate = kind

    def _set_joint_ends(self, joint, kind, ends):
        """Pose les deux éléments ; FreeCAD y amène la pièce libre."""
        from engine.kernel import KernelError, _explain
        asm = self._assembly_object()
        # Le solveur garde la première pièce et amène la seconde : celle
        # qui tient déjà au bâti passe devant, quel que soit l'ordre des
        # clics. Les contraintes mécaniques gardent le leur (rayon 1, 2).
        if self._JOINT_TYPES[kind] not in ("Gears", "RackPinion", "Screw",
                                           "Belt"):
            # Sans compter cette contrainte-ci, quand on la modifie.
            joint.Suppressed = True
            try:
                swap = (self._connected(asm, ends[1][0])
                        and not self._connected(asm, ends[0][0]))
            finally:
                joint.Suppressed = False
            if swap:
                ends = ends[::-1]
        # 1.1.3 : forme directe doublée via setJointConnectors. Un sub vide
        # se double aussi (["", ""]) — banc natif : Face2+Face2 → centre.
        # 1.0.2 lève AttributeError ('NoneType' … 'Placement') : repli.
        try:
            joint.Proxy.setJointConnectors(
                joint, [(link, [sub, sub]) for link, sub in ends])
            return
        except Exception:  # noqa: BLE001 - 1.0.2 n'a pas l'API
            pass
        # Références : la propriété attend LE couple
        # (objet, [sous-éléments]) — « Expect input sequence of size 2 »
        # si on l'emballe dans une liste (vu sur 1.1.3). Forme UI ancrée
        # à l'assemblage d'abord, repli sur la forme directe.
        for ref_prop, (link, sub) in zip(("Reference1", "Reference2"), ends):
            last_error = None
            for form in ((asm, ["{}.{}".format(link.Name, sub)]),
                         (link, [sub])):
                try:
                    setattr(joint, ref_prop, form)
                    break
                except Exception as exc:  # noqa: BLE001
                    last_error = exc
            else:
                raise KernelError(_explain(last_error))

    def _set_joint_values(self, joint, kind, distance=None, distance2=None,
                          angle=None, flip=False, limits=(), clear=False):
        """Valeurs de la contrainte. ``clear`` : une limite absente est
        levée."""
        from engine.kernel import KernelError, _explain
        if kind in self._ZERO_DISTANCE_MATES:
            distance = 0.0
        if distance is not None and hasattr(joint, "Distance"):
            joint.Distance = float(distance)
        if angle is not None and hasattr(joint, "Angle"):
            joint.Angle = float(angle)
        if flip:
            if clear and self._held_apart(joint):
                raise KernelError(
                    "alignement non retourné : d'autres contraintes "
                    "tiennent déjà les deux pièces")
            # Aligné / opposé : retourne un des deux repères de liaison.
            try:
                joint.Proxy.flipOnePart(joint)
            except Exception as exc:  # noqa: BLE001
                raise KernelError(_explain(exc))
        if distance2 is not None and hasattr(joint, "Distance2"):
            joint.Distance2 = float(distance2)
        # Limites de mouvement (contraintes avancées).
        for value, (_key, prop, enable) in zip(limits, self._JOINT_LIMITS):
            if not hasattr(joint, prop):
                continue
            if value is not None:
                setattr(joint, enable, True)
                setattr(joint, prop, float(value))
            elif clear and getattr(joint, enable, False):
                setattr(joint, enable, False)

    def _settle_joint(self, held):
        """Résout, et refuse ce qui déplacerait une pièce fixée."""
        from engine.kernel import KernelError
        self._require_assembly().recompute()
        self._solve_assembly()
        if any(not link.Placement.isSame(placement, 1e-6)
               for link, placement in held):
            raise KernelError(
                "contrainte refusée : elle déplacerait une pièce fixée")

    @staticmethod
    def _connected(asm, link):
        """Vrai si le composant tient au bâti : fixé, ou relié à un
        composant fixé."""
        try:
            return bool(asm.isPartConnected(link))
        except AttributeError:  # 1.0.x
            return False

    @staticmethod
    def _grounded_placements(doc):
        """``[(composant fixé, position)]``."""
        return [(o.ObjectToGround, o.ObjectToGround.Placement.copy())
                for o in doc.Objects
                if getattr(o, "ObjectToGround", None) is not None]

    def solve_assembly(self):
        """Relancer le solveur — après un déplacement à la main."""
        self._solve_assembly()
        self._require_assembly().recompute()
        return self.assembly_tree()

    @staticmethod
    def _auto_joint_type(doc, component1, sub1, component2, sub2):
        """« concentrique » si les deux faces sont des cylindres (ou des
        cônes), sinon « coincidente »."""
        kinds = []
        for name, sub in ((component1, sub1), (component2, sub2)):
            obj = doc.getObject(str(name))
            try:
                face = obj.Shape.getElement(str(sub))
                kinds.append(face.Surface.TypeId)
            except Exception:  # noqa: BLE001
                kinds.append("")
        round_ = ("Part::GeomCylinder", "Part::GeomCone")
        return ("concentrique" if all(k in round_ for k in kinds)
                else "coincidente")

    def move_component(self, component, x=0.0, y=0.0, z=0.0,
                       yaw=0.0, pitch=0.0, roll=0.0):
        """Positionner un composant : translation + lacet/tangage/roulis."""
        from engine.kernel import KernelError
        doc = self._require_assembly()
        App = self._app()
        link = doc.getObject(str(component))
        if link is None or link.TypeId != "App::Link":
            raise KernelError("composant inconnu : {}".format(component))
        link.Placement = App.Placement(
            App.Vector(float(x), float(y), float(z)),
            App.Rotation(float(yaw), float(pitch), float(roll)))
        doc.recompute()
        # Avec des contraintes posées, le solveur reprend la main — le
        # déplacement manuel devient une suggestion, comme dans les
        # modeleurs courants.
        group = next((o for o in doc.Objects
                      if o.TypeId == "Assembly::JointGroup"), None)
        if group is not None and any(hasattr(o, "JointType")
                                     for o in group.Group):
            try:
                self._solve_assembly()
                doc.recompute()
            except KernelError:
                pass  # sur-contraint : la position saisie reste
        return self.assembly_tree()

    def array_component(self, component, count, dx=0.0, dy=0.0, dz=0.0):
        """Répétition de composants : n instances du même fichier, au pas
        donné — visserie, entretoises, séries à imprimer."""
        from engine.kernel import KernelError
        doc = self._require_assembly()
        App = self._app()
        link = doc.getObject(str(component))
        if link is None or link.TypeId != "App::Link":
            raise KernelError("composant inconnu : {}".format(component))
        total = int(count)
        if total < 2:
            raise KernelError("au moins 2 occurrences")
        base_placement = link.Placement
        for i in range(1, total):
            copy = doc.addObject("App::Link", "Component")
            copy.LinkedObject = link.LinkedObject
            copy.Label = self._t("{} ({})").format(link.Label, i + 1)
            offset = App.Vector(float(dx) * i, float(dy) * i,
                                float(dz) * i)
            copy.Placement = App.Placement(
                base_placement.Base + offset, base_placement.Rotation)
            try:
                self._assembly_object().addObject(copy)
            except KernelError:
                pass
        doc.recompute()
        return self.assembly_tree()

    def assembly_tree(self):
        from engine.vocab import type_key_for
        doc = self._require_assembly()
        joints = []
        grounded = set()
        group = next((o for o in doc.Objects
                      if o.TypeId == "Assembly::JointGroup"), None)
        for obj in (group.Group if group is not None else ()):
            if hasattr(obj, "ObjectToGround"):
                target = getattr(obj, "ObjectToGround", None)
                if target is not None:
                    grounded.add(target.Name)
                joints.append({"name": obj.Name, "label": obj.Label,
                               "type": "Fixé"})
            elif hasattr(obj, "JointType"):
                joints.append({"name": obj.Name, "label": obj.Label,
                               "type": str(obj.JointType),
                               "mate": self._mate_of(obj)})
        components = []
        for obj in self._components(doc):
            placement = obj.Placement
            components.append({
                "name": obj.Name,
                "label": obj.Label,
                "type_key": type_key_for(obj.TypeId),
                "grounded": obj.Name in grounded,
                "position": [placement.Base.x, placement.Base.y,
                             placement.Base.z],
                "rotation": [float(v)
                             for v in placement.Rotation.toEuler()],
            })
        return {"assembly": True, "components": components,
                "joints": joints, "options": self.document_options()}

    def tessellate_assembly(self, deviation=None):
        """Un maillage par composant — la sélection au clic est par
        composant, pas par face (v1). Sans ``deviation``, celle de la
        qualité d'image de l'assemblage."""
        from . import protocol
        App = self._app()
        doc = self._require_assembly()
        angle = None
        if deviation is None:
            deviation, angle, _edges = self._display_mesh()
        store = self._mesh_store()
        store.next_pass()
        components = []
        for obj in self._components(doc):
            linked = getattr(obj, "LinkedObject", None)
            shape = getattr(linked, "Shape", None)
            if shape is None or not shape.Faces:
                continue
            component = {"name": obj.Name, "label": obj.Label,
                         "mesh": self._component_mesh(
                             shape, obj.Placement, deviation, angle)}
            threads = protocol.pack_edges(
                (i, [obj.Placement.multVec(App.Vector(*p)) for p in points])
                for source in self._component_sources(obj)
                for i, points in self._thread_lines(source))
            if threads["indices"]:
                component["threads"] = {"positions": threads["positions"],
                                        "indices": threads["indices"]}
            components.append(component)
        return {"components": components}

    def _component_mesh(self, shape, placement, deviation, angle):
        """Les facettes d'un composant, à sa place. Celles de la pièce sont
        gardées et servent à toutes ses instances ; déplacer un composant
        ne refait que ses positions."""
        from . import protocol
        # Demandées même si la place n'a pas changé : elles restent gardées.
        faces = self._surface_faces(shape, deviation, angle)

        def placed():
            where = placement.multVec
            vector = self._app().Vector
            return protocol.pack_mesh(
                (i, [tuple(where(vector(*p))) for p in points], triangles)
                for i, points, triangles in faces)
        return self._mesh_store().get(
            shape, ("component", deviation, angle, placement.Matrix.A),
            placed)

    def check_interference(self):
        """Détection d'interférences : volume commun de chaque paire de
        composants — le contrôle avant impression d'un assemblage."""
        doc = self._require_assembly()
        shapes = []
        for obj in self._components(doc):
            linked = getattr(obj, "LinkedObject", None)
            shape = getattr(linked, "Shape", None)
            if shape is None or not shape.Solids:
                continue
            moved = shape.copy()
            moved.Placement = obj.Placement.multiply(moved.Placement)
            shapes.append((obj.Label, moved))
        pairs = []
        for i in range(len(shapes)):
            for j in range(i + 1, len(shapes)):
                try:
                    # Solide par solide : le commun de deux composés
                    # n'est pas sûr si leurs corps se touchent.
                    volume = sum(float(a.common(b).Volume)
                                 for a in shapes[i][1].Solids
                                 for b in shapes[j][1].Solids)
                except Exception:
                    continue
                if volume > 1e-6:
                    pairs.append({"a": shapes[i][0], "b": shapes[j][0],
                                  "volume_mm3": volume})
        return {"interferences": pairs}

    def spike_assembly(self):
        """Rapport d'exploration : l'atelier Assembly 1.x est-il utilisable
        headless (objets, solveur, module des joints) ?

        Ne lève jamais — le verdict guide la phase C3 ; il ne casse pas
        le selftest. Chaque tentative note sa réussite ou son erreur.
        """
        App = self._app()
        result = {"freecad": ".".join(str(v) for v in App.Version()[:3])}
        doc = None
        try:
            doc = App.newDocument("FreeSolidSpike")
            try:
                asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
                result["assembly_object"] = True
                result["has_solve"] = hasattr(asm, "solve")
                if result["has_solve"]:
                    try:
                        asm.solve()
                        result["solve_empty_ok"] = True
                    except Exception as exc:
                        result["solve_empty_error"] = str(exc)[:160]
            except Exception as exc:
                result["assembly_object"] = False
                result["assembly_object_error"] = str(exc)[:160]
            group = None
            try:
                group = doc.addObject("Assembly::JointGroup", "Joints")
                result["joint_group"] = True
                try:
                    # Le groupe de joints DANS l'assemblage — le proxy du
                    # joint remonte à son parent pour trouver l'assemblage
                    # (« 'NoneType' object has no attribute 'Type' » quand
                    # il est orphelin, vu sur 1.1.3).
                    asm.addObject(group)
                    result["joint_group_in_assembly"] = True
                except Exception as exc:
                    result["joint_group_in_assembly"] = False
                    result["joint_group_in_assembly_error"] = str(exc)[:120]
            except Exception as exc:
                result["joint_group"] = False
                result["joint_group_error"] = str(exc)[:160]
            try:
                import JointObject
                result["joint_module"] = True
                result["joint_symbols"] = [
                    n for n in dir(JointObject)
                    if not n.startswith("_")][:40]
                try:
                    # La vérité terrain : le constructeur réel de cette
                    # version, lu sur la machine de l'utilisateur.
                    import inspect
                    result["joint_init_source"] = inspect.getsource(
                        JointObject.Joint.__init__)[:1500]
                except Exception as exc:
                    result["joint_init_source_error"] = str(exc)[:120]
                joint = doc.addObject("App::FeaturePython", "SpikeJoint")
                if group is not None:
                    try:
                        group.addObject(joint)
                    except Exception as exc:
                        result["joint_into_group_error"] = str(exc)[:120]
                created = False
                for args in ((joint,), (joint, 0), (joint, "Fixed")):
                    try:
                        JointObject.Joint(*args)
                        created = True
                        break
                    except TypeError:
                        continue
                    except Exception as exc:
                        result["joint_proxy_error"] = str(exc)[:160]
                        break
                result["joint_proxy"] = created
                if created:
                    skip = {"Label", "Label2", "ExpressionEngine",
                            "Visibility"}
                    result["joint_properties"] = [
                        p for p in joint.PropertiesList
                        if p not in skip][:25]
            except Exception as exc:
                result["joint_module"] = False
                result["joint_module_error"] = str(exc)[:160]
        except Exception as exc:  # noqa: BLE001
            result["error"] = str(exc)[:160]
        finally:
            if doc is not None:
                try:
                    App.closeDocument(doc.Name)
                except Exception:
                    pass
        return result
