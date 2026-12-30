"""Ouvrir la pièce d'un composant, puis revenir à l'assemblage.

Le noyau n'a qu'un document courant : pendant qu'on modifie la pièce,
l'assemblage reste ouvert dans FreeCAD, de côté (``Kernel._parked``), avec
ses modifications non enregistrées et sa pile d'annulation. Ses composants
visent le document même qu'on modifie : au retour, ils ont la nouvelle forme.

Mixin de ``Kernel``. Pas d'import FreeCAD au niveau du module.
"""

import os
from dataclasses import dataclass, field


@dataclass
class Parked:
    """L'assemblage mis de côté."""

    doc: object
    modified: bool
    provisional: object  # son fichier provisoire, ou None
    component: str       # le composant dont la pièce est ouverte
    part: str            # nom FreeCAD du document de la pièce
    path: str            # fichier de la pièce à l'ouverture
    #: {composant: (fichier, objet visé)} : de quoi refaire un lien que la
    #: fermeture d'un document aurait vidé.
    links: dict = field(default_factory=dict)


class OpenComponentMixin:

    def _find_open(self, path):
        """Le document FreeCAD ouvert sur ce fichier, ou None."""
        from engine.assembly import _same_path
        return next((d for d in self._app().listDocuments().values()
                     if d.FileName and _same_path(d.FileName, path)), None)

    def _component_links(self, doc):
        links = {}
        for obj in doc.Objects:
            if obj.TypeId != "App::Link":
                continue
            target = obj.LinkedObject
            if target is not None and target.Document is not doc:
                links[obj.Name] = (target.Document.FileName, target.Name)
        return links

    def _reattach(self, doc, links):
        """Refait les liens que la fermeture d'une pièce a vidés.

        Returns:
            les noms des fichiers introuvables."""
        App = self._app()
        missing = []
        for name, (path, target) in links.items():
            link = doc.getObject(name)
            if link is None or link.LinkedObject is not None:
                continue
            part = self._find_open(path)
            if part is None and os.path.isfile(path):
                try:
                    part = App.openDocument(path, True)
                except Exception:  # noqa: BLE001 - illisible : nommé plus bas
                    part = None
                else:
                    self._setup_doc(part)
            body = part.getObject(target) if part is not None else None
            if body is None and part is not None:
                # Corps supprimé de la pièce : ce qui en reste.
                body = next((b for b in self._living_bodies(part)
                             if b.Shape.Solids), None)
            if body is not None:
                link.LinkedObject = body
            elif os.path.basename(path) not in missing:
                missing.append(os.path.basename(path))
        return missing

    def _reload_part(self, path, doc, links):
        """La pièce relue sur le disque, les composants de ``doc`` rebranchés.

        La copie ouverte pour l'assemblage peut être périmée, ou chargée en
        partie seulement par FreeCAD : on ne modifie que le fichier entier."""
        App = self._app()
        stale = self._find_open(path)
        if stale is not None:
            App.closeDocument(stale.Name)
        try:
            part = App.openDocument(path, True)
        finally:
            self._reattach(doc, links)
        self._setup_doc(part)
        return part

    def open_component(self, component):
        """Ouvre la pièce d'un composant pour la modifier ; l'assemblage
        reste ouvert de côté, tel quel, jusqu'à ``return_to_assembly``."""
        from engine.kernel import KernelError, _explain
        doc = self._require_assembly()
        link = doc.getObject(str(component))
        if link is None or link.TypeId != "App::Link":
            raise KernelError("composant inconnu : {}".format(component))
        target = next(iter(self._component_sources(link)), None)
        if target is None or target.Document is doc:
            raise KernelError(
                "la pièce de « {} » est introuvable".format(link.Label))
        if target.TypeId != "PartDesign::Body":
            raise KernelError(
                "« {} » vient de l'atelier Part, sans corps à modifier : "
                "ouvrez son fichier avec Ouvrir".format(link.Label))
        body = target.Name
        path = self._user_path(
            target.Document.FileName, (".FCStd",), must_exist=True)
        links = self._component_links(doc)
        try:
            part = self._reload_part(path, doc, links)
        except KernelError:
            raise
        except Exception as exc:  # noqa: BLE001 - fichier illisible
            raise KernelError(_explain(exc))
        active = part.getObject(body)
        if active is None:
            raise KernelError(
                "la pièce de « {} » est introuvable".format(link.Label))
        self._parked = Parked(
            doc=doc, modified=self._modified, provisional=self._provisional,
            component=link.Name, part=part.Name, path=path, links=links)
        self._provisional = None
        self._adopt(part, active, assembly=False)
        if self._bar_line() is not None:
            self._persist_ranks()
        return self.get_tree()

    def _adopt(self, doc, body, assembly):
        """``doc`` devient le document courant, sans fermer l'autre."""
        self._doc, self._body, self._assembly = doc, body, assembly
        self._scripts_authorized = False
        self._sketch_session = None
        self._drag_from = None
        self._redo_bodies = []
        self._unborn_body = None
        self._frozen_failures = {}
        self._plugins.reset_state()
        self._app().setActiveDocument(doc.Name)

    def return_to_assembly(self, discard=False):
        """Revient à l'assemblage d'où la pièce a été ouverte : ses
        composants prennent la nouvelle forme, ses contraintes se résolvent.

        ``discard`` : abandonne les modifications non enregistrées de la
        pièce ; sans lui, elles sont refusées."""
        from engine.kernel import KernelError, _explain
        parked = self._parked
        if parked is None:
            raise KernelError("cette pièce n'a pas été ouverte depuis un "
                              "assemblage")
        if self._sketch_session is not None:
            raise KernelError("terminez ou quittez d'abord l'esquisse")
        doc, part = parked.doc, self._doc
        path = part.FileName
        if self._modified:
            if not discard:
                raise KernelError("la pièce a des modifications non "
                                  "enregistrées")
            path = self._user_path(path, (".FCStd",), must_exist=True)
        # « Enregistrer sous » : les composants suivent le nouveau fichier,
        # comme le document qu'ils visent.
        moved = not self._same_file(path, parked.path)
        links = {name: (path if self._same_file(old, parked.path) else old,
                        target)
                 for name, (old, target) in parked.links.items()}
        if self._modified:
            try:
                self._reload_part(path, doc, links)
            except Exception as exc:  # noqa: BLE001 - la pièce est fermée
                raise KernelError(_explain(exc))
        else:
            # Une pièce insérée dans celle-ci a pu fermer un autre composant.
            self._reattach(doc, links)
        self._parked = None
        self._provisional = parked.provisional
        self._adopt(doc, None, assembly=True)
        if moved:
            self._relink(doc)
        before = self._assembly_state(doc)
        followed = self._refresh_components(doc)
        problem = None
        for obj in doc.Objects:
            if obj.TypeId == "App::Link" or hasattr(obj, "JointType"):
                obj.touch()
        doc.recompute()
        try:
            self._solve_assembly()
        except KernelError as exc:
            problem = str(exc)
        doc.recompute()
        self._modified = (parked.modified or moved or followed
                          or before != self._assembly_state(doc))
        tree = self.assembly_tree()
        tree["component"] = parked.component
        tree["broken"] = self._broken_joints(doc)
        tree["problem"] = problem
        tree["missing"] = [
            os.path.basename(file) for name, (file, _t) in links.items()
            if doc.getObject(name) is not None
            and doc.getObject(name).LinkedObject is None]
        return tree

    @staticmethod
    def _same_file(a, b):
        from engine.assembly import _same_path
        return _same_path(a, b)

    @staticmethod
    def _assembly_state(doc):
        """Les positions, arrondies : ce que le retour peut changer."""
        return [(o.Name, [round(v, 6) for v in o.Placement.toMatrix().A])
                for o in doc.Objects if o.TypeId == "App::Link"]

    def _broken_joints(self, doc):
        """Les contraintes dont une face n'existe plus, par leur nom."""
        return [o.Label for o in doc.Objects
                if hasattr(o, "JointType") and self._joint_lost(o)]

    def _joint_lost(self, joint):
        """Vrai si une face que vise la contrainte n'existe plus."""
        import Part
        if "Invalid" in (joint.State or ()):
            return True
        for link, sub in self._read_joint_ends(joint):
            if link is None or link.LinkedObject is None:
                return True
            if not sub:
                continue
            try:
                Part.getShape(link).getElement(sub)
            except Exception:  # noqa: BLE001 - « Face9 » disparue
                return True
        return False

    def _close_parked(self):
        """Ferme l'assemblage de côté et son fichier provisoire."""
        parked, self._parked = self._parked, None
        if parked is None:
            return
        try:
            self._app().closeDocument(parked.doc.Name)
        except Exception:  # noqa: BLE001
            pass
        self._provisional = parked.provisional
        self._drop_provisional()

    def _parent_assembly(self):
        """Pour l'arbre de la pièce : l'assemblage où revenir, ou None."""
        if self._parked is None:
            return None
        name = os.path.basename(str(self._parked.doc.FileName))
        return {"file": None if self._parked.provisional
                else os.path.splitext(name)[0]}
