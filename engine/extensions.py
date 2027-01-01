"""Extensions : installer, désactiver et supprimer un plugin depuis l'écran.

Une extension est un plugin (``engine/plugins.py``) rangé par l'écran
« Extensions » dans ``~/FreeSolid/Extensions``, hors de l'application : une
mise à jour de FreeSolid n'y touche pas. Le dossier ``plugins/`` du dépôt
reste pour un plugin posé à la main.

Rien ne change sous un moteur qui tourne (la liste des plugins se lit une
fois, et Windows verrouille les fichiers ouverts) : installer range dans
``.attente``, désactiver et supprimer se notent dans ``etat.json``, et
``Store.apply`` exécute le tout au démarrage suivant.

Pas d'import FreeCAD.
"""

import importlib.util
import json
import os
import shutil
import stat
import sys
import time
import uuid
import zipfile

from engine.plugins import PluginError, package_of, parse_manifest

MANIFEST = "plugin.json"
_WAITING = ".attente"
_STATE = "etat.json"
_DRAFT = ".tmp"
#: Un brouillon plus vieux est un reste ; plus jeune, un autre moteur écrit.
_DRAFT_AGE = 3600.0

MAX_BYTES = 2 * 1024 ** 3
MAX_FILES = 50000
_MAX_MANIFEST = 1024 * 1024


def user_root(environ=None, home=None):
    """Dossier des extensions installées (pas forcément créé)."""
    from engine.templates import template_dir
    return os.path.join(os.path.dirname(template_dir(environ, home)),
                        "Extensions")


def _folders(root):
    """Les dossiers d'extension de ``root``, triés, sans les cachés."""
    try:
        names = os.listdir(root)
    except OSError:
        return []
    return sorted(name for name in names
                  if not name.startswith((".", "__"))
                  and os.path.isdir(os.path.join(root, name)))


# -- lecture d'une archive ----------------------------------------------------

def _base_of(names):
    """Le dossier de l'archive qui porte ``plugin.json``, le moins profond :
    à la racine, ou sous le dossier que GitHub ajoute."""
    found = [name[:-len(MANIFEST)] for name in names
             if name.rpartition("/")[2] == MANIFEST
             and not name.startswith("__MACOSX/")]
    if not found:
        raise PluginError("ce fichier n'est pas une extension : plugin.json "
                          "n'y est pas")
    depth = min(base.count("/") for base in found)
    found = [base for base in found if base.count("/") == depth]
    if len(found) > 1:
        raise PluginError("ce fichier contient plusieurs extensions — "
                          "installez-les une par une")
    return found[0]


def _check_member(info):
    name = info.filename
    parts = name.rstrip("/").split("/")
    if (name.startswith("/") or "\\" in name or ":" in name
            or "\0" in name or ".." in parts
            or stat.S_ISLNK(info.external_attr >> 16)):
        raise PluginError("archive refusée : chemin interdit « {} »".format(
            name))
    if info.flag_bits & 0x1:
        raise PluginError("archive refusée : elle est protégée par un mot "
                          "de passe")


def _read_archive(archive, reserved):
    """``(manifeste, dossier dans l'archive, fichiers)``, tout vérifié."""
    infos = archive.infolist()
    base = _base_of([info.filename for info in infos])
    members = [info for info in infos
               if info.filename.startswith(base) and not info.is_dir()
               and not info.filename.startswith("__MACOSX/")]
    if (len(members) > MAX_FILES
            or sum(info.file_size for info in members) > MAX_BYTES):
        raise PluginError("archive refusée : trop volumineuse")
    for info in members:
        _check_member(info)
    card = archive.getinfo(base + MANIFEST)
    if card.file_size > _MAX_MANIFEST:
        raise PluginError("archive refusée : trop volumineuse")
    try:
        raw = json.loads(archive.read(card).decode("utf-8"))
    except ValueError as exc:
        raise PluginError("plugin.json illisible : {}".format(exc))
    manifest = parse_manifest(raw, base, reserved=reserved)
    # Le dossier installé est le paquet du module : ``exemple.plugin`` se lit
    # dans ``exemple/plugin.py``.
    inside = manifest["module"].split(".")[1:]
    files = {info.filename[len(base):] for info in members}
    path = "/".join(inside)
    if not ({path + ".py", path + "/__init__.py"} if inside
            else {"__init__.py"}) & files:
        raise PluginError("extension incomplète : le module « {} » n'y est "
                          "pas".format(manifest["module"]))
    return manifest, base, members


def _open_archive(path):
    try:
        return zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile):
        raise PluginError("fichier .zip illisible")


def inspect(path, reserved=None):
    """Le manifeste validé de l'extension ``path`` (.zip)."""
    with _open_archive(path) as archive:
        return _read_archive(archive, reserved)[0]


def _extract(archive, base, members, folder):
    for info in members:
        target = os.path.join(folder, *info.filename[len(base):].split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with archive.open(info) as source, open(target, "wb") as out:
            shutil.copyfileobj(source, out)
        if (info.external_attr >> 16) & 0o111:
            os.chmod(target, 0o755)


def _taken(package, root):
    """Le nom ``package`` est-il celui d'un autre module Python ? Une
    extension « json » cacherait la bibliothèque, ou serait cachée."""
    if package in sys.stdlib_module_names:
        return True
    try:
        spec = importlib.util.find_spec(package)
    except (ImportError, ValueError):
        return package in sys.modules
    if spec is None:
        return False
    places = list(spec.submodule_search_locations or [])
    if spec.origin:
        places.append(os.path.dirname(spec.origin))
    mine = os.path.realpath(os.path.join(root, package))
    return any(os.path.realpath(place) != mine for place in places)


# -- le dossier ---------------------------------------------------------------

class Store:
    """Le dossier des extensions et ce qui attend le redémarrage."""

    def __init__(self, root=None):
        self.root = root or user_root()
        self.waiting = os.path.join(self.root, _WAITING)

    def state(self):
        """``{"disabled": {…}, "remove": {…}}`` ; illisible : rien."""
        try:
            with open(os.path.join(self.root, _STATE),
                      encoding="utf-8") as handle:
                raw = json.load(handle)
        except (OSError, ValueError):
            raw = {}
        raw = raw if isinstance(raw, dict) else {}
        return {key: {item for item in raw.get(key) or ()
                      if isinstance(item, str)}
                for key in ("disabled", "remove")}

    def _write(self, state):
        os.makedirs(self.root, exist_ok=True)
        path = os.path.join(self.root, _STATE)
        draft = "{}.{}{}".format(path, uuid.uuid4().hex, _DRAFT)
        with open(draft, "w", encoding="utf-8") as handle:
            json.dump({key: sorted(value) for key, value in state.items()},
                      handle, ensure_ascii=False)
        os.replace(draft, path)

    def installed(self):
        return _folders(self.root)

    def staged(self):
        return [name for name in _folders(self.waiting)
                if not name.endswith(_DRAFT)]

    def install(self, path, reserved=None):
        """Range l'extension ``path`` (.zip) pour le prochain démarrage."""
        with _open_archive(path) as archive:
            manifest, base, members = _read_archive(archive, reserved)
            package = package_of(manifest["module"])
            if _taken(package, self.root):
                raise PluginError(
                    "le nom « {} » est déjà pris par un autre module — "
                    "l'extension ne peut pas s'installer".format(package))
            draft = os.path.join(self.waiting, uuid.uuid4().hex + _DRAFT)
            try:
                os.makedirs(draft)
                _extract(archive, base, members, draft)
                target = os.path.join(self.waiting, package)
                self._discard(target)
                os.replace(draft, target)
            except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
                shutil.rmtree(draft, ignore_errors=True)
                raise PluginError("extension non installée : {}".format(exc))
        state = self.state()
        state["remove"].discard(package)
        self._write(state)
        return manifest

    def set_enabled(self, name, enabled):
        state = self.state()
        (state["disabled"].discard if enabled
         else state["disabled"].add)(name)
        self._write(state)

    def set_removed(self, name, removed):
        """Supprimer au prochain démarrage, ou renoncer à ce qui attend.
        Une installation en attente s'oublie tout de suite."""
        if name in self.staged():
            try:
                self._discard(os.path.join(self.waiting, name))
            except OSError as exc:
                raise PluginError("extension non supprimée : {}".format(exc))
        state = self.state()
        if removed and name in self.installed():
            state["remove"].add(name)
        else:
            state["remove"].discard(name)
        self._write(state)

    def _discard(self, path):
        """Enlève un dossier d'un bloc : renommé d'abord, donc entier ou
        absent, jamais à moitié effacé."""
        if os.path.islink(path):
            os.unlink(path)
        elif os.path.isdir(path):
            os.makedirs(self.waiting, exist_ok=True)
            old = os.path.join(self.waiting, uuid.uuid4().hex + _DRAFT)
            os.replace(path, old)
            shutil.rmtree(old, ignore_errors=True)

    def apply(self):
        """Ce qui attendait le démarrage. Un dossier qu'un autre FreeSolid
        ouvert retient reste en attente pour la fois suivante."""
        if not os.path.isdir(self.root):
            return []
        notes = []
        state = self.state()
        here = set(self.installed())
        for name in sorted(state["remove"]):
            try:
                if name in here:
                    self._discard(os.path.join(self.root, name))
            except OSError as exc:
                notes.append("extension « {} » non supprimée : {}".format(
                    name, exc))
                continue
            state["remove"].discard(name)
            state["disabled"].discard(name)
        for name in self.staged():
            target = os.path.join(self.root, name)
            try:
                self._discard(target)
                os.replace(os.path.join(self.waiting, name), target)
            except OSError as exc:
                notes.append("extension « {} » non installée : {}".format(
                    name, exc))
                continue
            state["disabled"].discard(name)
        if state != self.state():
            self._write(state)
        self._sweep()
        return notes

    def _sweep(self):
        for name in _folders(self.waiting):
            path = os.path.join(self.waiting, name)
            try:
                if (name.endswith(_DRAFT)
                        and time.time() - os.path.getmtime(path) > _DRAFT_AGE):
                    shutil.rmtree(path, ignore_errors=True)
            except OSError:
                pass


def _card(directory):
    """Nom affiché et version, même d'un manifeste refusé."""
    try:
        with open(os.path.join(directory, MANIFEST),
                  encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, ValueError):
        raw = {}
    raw = raw if isinstance(raw, dict) else {}

    def text(key):
        value = raw.get(key)
        return value.strip() if isinstance(value, str) else ""
    return {"label": text("libelle") or os.path.basename(directory),
            "version": text("version"), "nom": text("nom")}


def _row(name, directory, state, loaded, failures, staged, manual):
    key = os.path.abspath(directory)
    row = dict(_card(directory), id=name, manual=manual, error="",
               next_version="")
    if key in loaded:
        row["status"] = "active"
    elif key in failures:
        row.update(status="error", error=failures[key])
    else:
        row["status"] = "disabled"
    off = name in state["disabled"]
    row["enabled"] = not off
    if not manual and name in state["remove"]:
        row["pending"] = "remove"
    elif staged:
        row["pending"] = "update"
        row["next_version"] = _card(staged)["version"]
    elif off and row["status"] != "disabled":
        row["pending"] = "disable"
    elif not off and row["status"] == "disabled":
        row["pending"] = "enable"
    else:
        row["pending"] = ""
    return row


def describe(store, registry, manual_root):
    """L'écran : chaque extension, son état, ce qui attend."""
    state = store.state()
    loaded = {os.path.abspath(m["directory"])
              for m in getattr(registry, "manifests", ())}
    failures = getattr(registry, "failures", {})
    staged = set(store.staged())
    here = store.installed()
    rows = [_row(name, os.path.join(store.root, name), state, loaded,
                 failures,
                 os.path.join(store.waiting, name) if name in staged else "",
                 False)
            for name in here]
    for name in sorted(staged - set(here)):
        rows.append(dict(
            _card(os.path.join(store.waiting, name)), id=name, manual=False,
            error="", next_version="", status="new", enabled=True,
            pending="install"))
    for name in _folders(manual_root):
        directory = os.path.join(manual_root, name)
        if os.path.isfile(os.path.join(directory, MANIFEST)):
            rows.append(_row(name, directory, state, loaded, failures, "",
                             True))
    rows.sort(key=lambda row: row["label"].lower())
    return {"extensions": rows, "folder": store.root,
            "restart": any(row["pending"] for row in rows)}


class ExtensionsMixin:
    """Ops : list_extensions, install_extension, set_extension_enabled,
    remove_extension, list_jobs, stop_job, close_job."""

    def list_extensions(self):
        from engine.plugins import plugins_root
        return describe(Store(), self._plugins, plugins_root())

    def _extension(self, extension, manual=False):
        for row in self.list_extensions()["extensions"]:
            if row["id"] == extension and (manual or not row["manual"]):
                return row
        raise PluginError("extension introuvable : {}".format(extension))

    def install_extension(self, path):
        """Installe l'extension ``path`` (.zip), une fois la question de
        confiance répondue. Elle se charge au prochain démarrage."""
        from engine.kernel import NeedsConfirm
        from engine.protocol import CORE_OP_NAMES
        path = self._user_path(path, (".zip",), must_exist=True)
        manifest = inspect(path, reserved=CORE_OP_NAMES)
        for row in self.list_extensions()["extensions"]:
            if row["manual"] and row["nom"] == manifest["nom"]:
                raise PluginError(
                    "« {} » est déjà posée à la main dans plugins/".format(
                        manifest["libelle"]))
        if not self._confirmed:
            raise NeedsConfirm(
                "extension non installée",
                "Installer « {} », version {} ? Une extension a accès à tous "
                "vos fichiers : n'installez que celles dont vous connaissez "
                "l'auteur.".format(manifest["libelle"], manifest["version"]))
        Store().install(path, reserved=CORE_OP_NAMES)
        return self.list_extensions()

    def set_extension_enabled(self, extension, enabled):
        self._extension(extension, manual=True)
        Store().set_enabled(extension, enabled)
        return self.list_extensions()

    def remove_extension(self, extension, remove=True):
        """Supprime au prochain démarrage ; ``remove`` à faux renonce à ce
        qui attend, suppression ou installation."""
        self._extension(extension)
        Store().set_removed(extension, remove)
        return self.list_extensions()

    # Les calculs longs. Le serveur les sert sans le verrou du noyau : ils
    # ne touchent pas au document.

    def list_jobs(self):
        from engine.jobs import MANAGER
        return {"jobs": MANAGER.snapshot()}

    def stop_job(self, job):
        from engine.jobs import MANAGER
        MANAGER.stop(job)
        return self.list_jobs()

    def close_job(self, job):
        from engine.jobs import MANAGER
        MANAGER.close(job)
        return self.list_jobs()
