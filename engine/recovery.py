"""Copies de secours : le travail non enregistré survit à un plantage.

Chaque moteur a son dossier sous ``Copies de secours`` (à côté des
gabarits). Le serveur appelle ``autosave`` régulièrement : ce qui a changé
depuis la dernière copie y est écrit, sans toucher au fichier de
l'utilisateur ni à la pile d'annulation. Enregistrer, ouvrir autre chose ou
quitter sans enregistrer vide le dossier. Un dossier plein dont le moteur ne
vit plus est donc un travail perdu : l'accueil le propose.

Un moteur vivant tient un verrou sur son dossier ; le système le rend quand
le processus meurt, même tué. Un numéro de processus ne suffirait pas : il
ressert.

Pas d'import FreeCAD au niveau du module ; ``Slot`` et ``lost_copies`` sont
testés en CI.
"""

import json
import os
import shutil
import time
import uuid

#: Secondes entre deux copies, au moins ; une copie lente s'espace plus.
MIN_INTERVAL = 30.0
#: Une copie ne prend pas plus d'un vingtième du temps.
COST_FACTOR = 20.0

#: Ce qu'un dossier peut garder : le document ouvert, et l'assemblage
#: d'où il a été ouvert, qui attend de côté.
DOCUMENT = "document"
ASSEMBLY = "assemblage"
ROLES = (DOCUMENT, ASSEMBLY)

_LOCK = "verrou"


def recovery_dir(environ=None, home=None):
    """Dossier des copies de secours (pas forcément créé)."""
    from engine.templates import template_dir
    return os.path.join(os.path.dirname(template_dir(environ, home)),
                        "Copies de secours")


def _hold(path):
    """Prend le verrou ``path`` : le fichier ouvert, à garder, ou None si un
    moteur vivant le tient."""
    handle = open(path, "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


def _mtime(path):
    try:
        return os.path.getmtime(path) if path else None
    except OSError:
        return None


class Slot:
    """Le dossier de copies d'un moteur, créé à la première."""

    def __init__(self, root=None):
        self._root = root
        self.folder = None
        self._lock = None

    def _take(self):
        if self.folder is not None and os.path.isdir(self.folder):
            return
        self.release()
        folder = os.path.join(self._root or recovery_dir(), uuid.uuid4().hex)
        os.makedirs(folder)
        self._lock = _hold(os.path.join(folder, _LOCK))
        self.folder = folder

    def write(self, role, save, info):
        """Écrit la copie ``role`` : ``save(chemin)``, puis sa fiche.
        L'ancienne copie reste entière tant que la neuve ne l'est pas."""
        self._take()
        target = os.path.join(self.folder, role + ".FCStd")
        draft = os.path.join(self.folder, role + "-neuve.FCStd")
        save(draft)
        os.replace(draft, target)
        card = os.path.join(self.folder, role + ".json")
        with open(card + ".tmp", "w", encoding="utf-8") as handle:
            json.dump(info, handle, ensure_ascii=False)
        os.replace(card + ".tmp", card)

    def drop(self, role):
        if self.folder is None:
            return
        # La fiche d'abord : sans elle, la copie n'est plus proposée.
        for name in (role + ".json", role + ".FCStd"):
            try:
                os.remove(os.path.join(self.folder, name))
            except OSError:
                pass

    def release(self):
        """Vide et rend le dossier."""
        folder, self.folder = self.folder, None
        if self._lock is not None:
            self._lock.close()
            self._lock = None
        if folder is not None:
            shutil.rmtree(folder, ignore_errors=True)


def lost_copies(root=None, own=None):
    """Les copies laissées par des moteurs morts, la plus récente d'abord.

    Returns:
        des fiches ``{"id", "path", "name", "file", "time", ...}``."""
    root = root or recovery_dir()
    found = []
    try:
        folders = os.listdir(root)
    except OSError:
        return found
    for name in folders:
        folder = os.path.join(root, name)
        if folder == own or not os.path.isfile(os.path.join(folder, _LOCK)):
            continue
        try:
            lock = _hold(os.path.join(folder, _LOCK))
        except OSError:
            continue
        if lock is None:
            continue  # un autre FreeSolid est ouvert dessus
        lock.close()
        for role in ROLES:
            copy = os.path.join(folder, role + ".FCStd")
            try:
                with open(os.path.join(folder, role + ".json"),
                          encoding="utf-8") as handle:
                    info = json.load(handle)
            except (OSError, ValueError):
                continue
            if isinstance(info, dict) and os.path.isfile(copy):
                found.append(dict(info, id=name + "/" + role, path=copy))
    found.sort(key=lambda e: e.get("time") or 0, reverse=True)
    return found


def remove_copy(entry):
    """Supprime une copie de ``lost_copies``, et son dossier s'il est vide
    de toute autre."""
    folder = os.path.dirname(entry["path"])
    role = entry["id"].rsplit("/", 1)[1]
    for name in (role + ".json", role + ".FCStd"):
        try:
            os.remove(os.path.join(folder, name))
        except OSError:
            pass
    if not any(os.path.isfile(os.path.join(folder, r + ".json"))
               for r in ROLES):
        shutil.rmtree(folder, ignore_errors=True)


def original_file(info):
    """Le fichier où la copie récupérée s'enregistrera : celui d'où elle
    vient, s'il n'a pas changé depuis ; sinon "" (on demandera où)."""
    path = info.get("file") or ""
    stamp = _mtime(path)
    return path if stamp is not None and stamp == info.get("stamp") else ""


class RecoveryMixin:
    """Ops : recovery_list, recovery_open, recovery_delete,
    recovery_forget ; ``autosave``, appelée par le serveur."""

    def _slot(self):
        slot = self.__dict__.get("_recovery_slot")
        if slot is None:
            slot = self._recovery_slot = Slot()
            self._recovery_done = {}
            self._recovery_next = 0.0
        return slot

    def _unsaved_documents(self):
        """{rôle: (document, assemblage ?, provisoire ?)} à protéger."""
        out = {}
        if self._doc is not None and self._modified:
            out[DOCUMENT] = (self._doc, self._assembly,
                             bool(self._provisional))
        parked = self._parked
        if parked is not None and parked.modified:
            out[ASSEMBLY] = (parked.doc, True, bool(parked.provisional))
        return out

    def autosave(self, now=None, force=False):
        """Copie ce qui a changé depuis la dernière copie. Jamais pendant
        qu'une réédition montre la pièce au rang d'une fonction : la copie
        garderait la barre de retour à cet endroit.

        Returns:
            les rôles écrits."""
        slot = self._slot()
        unsaved = self._unsaved_documents()
        for role in [r for r in self._recovery_done if r not in unsaved]:
            slot.drop(role)
            del self._recovery_done[role]
        if not unsaved:
            slot.release()
            return []
        now = time.monotonic() if now is None else now
        if self._rank_view is not None or (
                not force and now < self._recovery_next):
            return []
        todo = {role: entry for role, entry in unsaved.items()
                if self._recovery_done.get(role)
                != (entry[0].Name, self._changes)}
        if not todo:
            return []
        began = time.monotonic()
        try:
            for role, (doc, assembly, provisional) in todo.items():
                slot.write(role, doc.saveCopy,
                           self._copy_info(doc, assembly, provisional))
                self._recovery_done[role] = (doc.Name, self._changes)
        finally:
            # Un disque plein ne se réessaie pas à chaque tour.
            cost = time.monotonic() - began
            self._recovery_next = now + max(MIN_INTERVAL, COST_FACTOR * cost)
        return sorted(todo)

    def _copy_info(self, doc, assembly, provisional):
        file = "" if provisional else str(getattr(doc, "FileName", "") or "")
        if file:
            name = os.path.splitext(os.path.basename(file))[0]
        else:
            name = ""
        return {"name": name, "file": file, "stamp": _mtime(file),
                "assembly": bool(assembly), "time": time.time(),
                "links": self._component_links(doc) if assembly else {}}

    def _forget_copies(self):
        """Plus rien à protéger : les copies de ce moteur partent."""
        if "_recovery_slot" in self.__dict__:
            self._recovery_slot.release()
            self._recovery_done = {}
            self._recovery_next = 0.0

    # -- ops -------------------------------------------------------------

    def recovery_list(self):
        """Les documents non enregistrés d'une session interrompue."""
        return {"copies": [
            {"id": e["id"], "name": e.get("name") or "",
             "file": e.get("file") or "", "assembly": bool(e.get("assembly")),
             "time": e.get("time") or 0}
            for e in lost_copies(own=self._slot().folder)]}

    def _lost_copy(self, copy):
        from engine.kernel import KernelError
        entry = next((e for e in lost_copies(own=self._slot().folder)
                      if e["id"] == copy), None)
        if entry is None:
            raise KernelError("cette copie de secours n'existe plus")
        return entry

    def recovery_open(self, copy):
        """Rouvre une copie de secours : le document redevient celui
        d'avant l'arrêt, non enregistré, et Ctrl+S écrit dans son fichier."""
        entry = self._lost_copy(copy)
        links = {name: tuple(target)
                 for name, target in (entry.get("links") or {}).items()}
        tree = self._open_file(entry["path"], links=links)
        file = original_file(entry)
        self._doc.FileName = file
        if self._assembly:
            # Un lien vers une pièce veut un assemblage déjà écrit.
            if not file:
                self._save_provisional(self._doc)
            self._relink(self._doc)
        # La copie a pu être prise dans une esquisse ouverte, dont la forme
        # ne se calcule qu'à la fermeture.
        self._doc.recompute()
        self._modified = True
        self._changes += 1
        # L'ancienne copie ne part qu'une fois la neuve écrite.
        self.autosave(force=True)
        remove_copy(entry)
        kept = {k: tree[k] for k in ("broken", "relinked", "missing")
                if k in tree}
        tree = dict(self._current_tree(), **kept)
        tree["recovered"] = {
            "name": entry.get("name") or "", "time": entry.get("time") or 0,
            # Son fichier a changé ou disparu : « Enregistrer » demandera.
            "detached": bool(entry.get("file")) and not file}
        return tree

    def recovery_delete(self, copy):
        """Jette une copie de secours."""
        remove_copy(self._lost_copy(copy))
        return self.recovery_list()

    def recovery_forget(self):
        """Quitter sans enregistrer : rien ne sera proposé au retour."""
        self._modified = False
        if self._parked is not None:
            self._parked.modified = False
        self._forget_copies()
        return {}
