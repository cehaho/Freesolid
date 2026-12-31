"""Enregistrer chaque corps dans son fichier, avec l'assemblage qui les
remet en place — comme dans les modeleurs courants.

Chaque fichier est une pièce qui contient son corps comme une pièce insérée
(``engine/bodyops.py``, ``only`` : ce seul corps) : il suit la pièce
d'origine, et reçoit ses propres fonctions. L'assemblage prend chaque
fichier comme un composant fixé, à la place qu'a le corps dans la pièce.

Les fichiers s'écrivent à côté de la pièce, sous son nom et celui du
corps. La pièce ouverte n'est pas touchée : un second noyau les écrit.

Les fonctions du module sont pures, testées en CI ; les imports FreeCAD
restent dans les méthodes.
"""

import os
import re


def file_stem(text):
    """``text`` en nom de fichier, permis partout."""
    text = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", str(text))
    return text.strip(" .") or "-"


def file_names(part, labels):
    """Un nom de fichier par corps de ``part`` ; deux corps du même nom, à
    la casse près, se numérotent."""
    names, taken = [], set()
    for label in labels:
        stem = "{} - {}".format(file_stem(part), file_stem(label))
        name, number = stem, 2
        while name.casefold() in taken:
            name, number = "{} ({})".format(stem, number), number + 1
        taken.add(name.casefold())
        names.append(name + ".FCStd")
    return names


class SaveBodiesMixin:
    """Op : enregistrer les corps dans leurs fichiers."""

    def save_bodies(self, bodies=None, assembly=True):
        """Écrit un fichier par corps de ``bodies`` (sinon tous ceux qui se
        voient) à côté de la pièce, et avec ``assembly`` l'assemblage qui
        les réunit. La pièce doit être enregistrée."""
        from engine.kernel import KernelError, NeedsConfirm
        self._require_body()
        if self._assembly:
            raise KernelError("ouvrez une pièce : un assemblage n'a pas de "
                              "corps à enregistrer")
        if self._parked is not None:
            raise KernelError("revenez d'abord à l'assemblage, puis ouvrez "
                              "la pièce seule")
        source = self.document_status()["path"]
        if not source or self._modified:
            raise KernelError("enregistrez d'abord la pièce : les fichiers "
                              "des corps la suivent")
        source = self._user_path(source, (".FCStd",), must_exist=True)
        read = [one for one in self._bodies_of(self._doc, source)
                if one["shape"].Solids]
        if bodies is None:
            chosen = [one for one in read
                      if not self._is_hidden(self._doc.getObject(one["name"]))]
        else:
            known = {one["name"]: one for one in read}
            for name in bodies:
                if name not in known:
                    raise KernelError("corps inconnu : {}".format(name))
            chosen = [known[name] for name in dict.fromkeys(bodies)]
        if not chosen:
            raise KernelError("choisissez au moins un corps")
        folder = os.path.dirname(source)
        part = os.path.splitext(os.path.basename(source))[0]
        labels = [one["label"] for one in chosen]
        if assembly:
            labels.append(self._t("Assemblage"))
        paths = [self._user_path(os.path.join(folder, name), (".FCStd",))
                 for name in file_names(part, labels)]
        there = [os.path.basename(path) for path in paths
                 if os.path.exists(path)]
        if there and not self._confirmed:
            names = ", ".join("« {} »".format(name) for name in there)
            raise NeedsConfirm(
                "fichiers déjà là : {}".format(names),
                "Remplacer {} ? Ce qui y a été ajouté sera perdu.".format(
                    names))
        self._write_bodies(source, read, chosen, paths, assembly)
        return {"files": paths[:len(chosen)],
                "assembly": paths[-1] if assembly else None}

    def _write_bodies(self, source, read, chosen, paths, assembly):
        """Écrit les fichiers avec un second noyau ; tout ce qu'il ouvre se
        referme."""
        from engine.kernel import KernelError, _explain
        App = self._app()
        before = set(App.listDocuments())
        # Les plugins sont communs : un noyau neuf vide leur état.
        plugins = self._plugins.take_state()
        try:
            other = type(self)()
            other.lang = self.lang
            # La pièce est ouverte ici : l'autre noyau reçoit ses corps
            # au lieu de la relire, ce qui la fermerait.
            stat = os.stat(source)
            other._part_bodies_read = (
                (source, stat.st_mtime_ns, stat.st_size), read)
            for one, path in zip(chosen, paths):
                self._report_progress("Écriture des fichiers",
                                      paths.index(path), len(paths))
                other._write_body(source, one, path)
            if assembly:
                other._write_bodies_assembly(paths[:len(chosen)], paths[-1])
        except KernelError:
            raise
        except Exception as exc:  # noqa: BLE001 - disque plein, droits…
            raise KernelError(_explain(exc))
        finally:
            # Les assemblages d'abord : ils tiennent les pièces.
            left = [n for n in App.listDocuments() if n not in before]
            for name in sorted(left, key=lambda n: not n.startswith(
                    "FreeSolidAsm")):
                if name in App.listDocuments():
                    App.closeDocument(name)
            App.setActiveDocument(self._doc.Name)
            self._plugins.give_state(plugins)

    def _write_body(self, source, one, path):
        """Une pièce faite du corps ``one`` de ``source``."""
        self.new_part(one["label"])
        empty = self._body
        self.add_part(source, only=one["name"])
        self._doc.removeObject(empty.Name)
        self._body.Label = one["label"]
        self._recompute()
        self.save_part(path)
        self._close_current()

    def _write_bodies_assembly(self, files, path):
        """L'assemblage de ``files``, chacun fixé à la place de la pièce."""
        import FreeCAD as App
        self.new_assembly(os.path.splitext(os.path.basename(path))[0])
        # Enregistré d'abord : ses liens partent de son dossier.
        self.save_part(path)
        for file in files:
            known = {o.Name for o in self._components(self._doc)}
            self.insert_component(file)
            link = next(o for o in self._components(self._doc)
                        if o.Name not in known)
            link.Placement = App.Placement()
            if known:  # le premier l'est déjà
                self._ground(link)
        self._doc.recompute()
        # L'essai vide d'au-dessus prendrait la place de la sauvegarde.
        os.remove(path)
        self.save_part(path)
        self._close_current()
