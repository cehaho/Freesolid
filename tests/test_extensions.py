"""Écran « Extensions » : installer, désactiver, supprimer — sans FreeCAD."""

import json
import os
import sys
import zipfile

import pytest

from engine import plugins
from engine.extensions import Store, describe, inspect
from engine.kernel import Kernel, dispatch
from engine.plugins import PluginError, load_plugins


@pytest.fixture
def data(tmp_path, monkeypatch):
    """Un dossier utilisateur vide, et un ``plugins/`` vide."""
    monkeypatch.setenv("FREESOLID_DATA_DIR", str(tmp_path / "donnees"))
    manual = tmp_path / "plugins"
    manual.mkdir()
    monkeypatch.setattr(plugins, "_DEFAULT_ROOT", str(manual))
    monkeypatch.setattr(plugins, "_APPLIED", None)
    monkeypatch.setattr(sys, "path", list(sys.path))
    yield tmp_path
    for name in [name for name in sys.modules
                 if name.split(".")[0].endswith("_ext")]:
        del sys.modules[name]


def _zip(folder, nom="essai_ext", version="1.0", prefix="depot-main/",
         extra=(), module=None, files=None, name="ext.zip"):
    path = folder / name
    card = {"nom": nom, "version": version, "libelle": nom.capitalize(),
            "module": module or nom + ".plugin"}
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(prefix + "plugin.json", json.dumps(card))
        for member, text in (files or {
                "__init__.py": "",
                "plugin.py": "def register(registre):\n    pass\n"}).items():
            archive.writestr(prefix + member, text)
        for member in extra:
            archive.writestr(member, "x")
    return path


def _restart(monkeypatch):
    monkeypatch.setattr(plugins, "_APPLIED", None)
    return load_plugins()


def _rows(registry):
    return {row["id"]: (row["status"], row["pending"]) for row in
            describe(Store(), registry, plugins.plugins_root())["extensions"]}


def test_cycle_complet(data, monkeypatch):
    """Installer, mettre à jour, désactiver, supprimer : chaque geste attend
    le redémarrage, et y renoncer le défait."""
    registry = load_plugins()
    store = Store()
    store.install(str(_zip(data)))
    assert _rows(registry) == {"essai_ext": ("new", "install")}
    registry = _restart(monkeypatch)
    assert [m["nom"] for m in registry.manifests] == ["essai_ext"]
    assert _rows(registry) == {"essai_ext": ("active", "")}

    store.install(str(_zip(data, version="1.1")))
    assert _rows(registry) == {"essai_ext": ("active", "update")}
    store.set_removed("essai_ext", False)
    assert _rows(registry) == {"essai_ext": ("active", "")}
    store.install(str(_zip(data, version="1.1")))
    registry = _restart(monkeypatch)
    assert registry.manifests[0]["version"] == "1.1"

    store.set_enabled("essai_ext", False)
    assert _rows(registry) == {"essai_ext": ("active", "disable")}
    registry = _restart(monkeypatch)
    assert registry.manifests == []
    assert _rows(registry) == {"essai_ext": ("disabled", "")}
    store.set_enabled("essai_ext", True)
    assert _rows(registry) == {"essai_ext": ("disabled", "enable")}

    registry = _restart(monkeypatch)
    store.set_removed("essai_ext", True)
    assert _rows(registry) == {"essai_ext": ("active", "remove")}
    registry = _restart(monkeypatch)
    assert _rows(registry) == {}
    assert store.installed() == [] and store.staged() == []


def test_une_extension_cassee_se_montre_et_se_supprime(data, monkeypatch):
    Store().install(str(_zip(data, nom="cassee_ext", files={
        "plugin.py": "def register(r):\n    raise RuntimeError('boum')\n"})))
    registry = _restart(monkeypatch)
    (row,) = describe(Store(), registry,
                      plugins.plugins_root())["extensions"]
    assert (row["status"], row["error"]) == ("error", "boum")
    # Un dossier sans manifeste lisible aussi.
    broken = os.path.join(Store().root, "abimee")
    os.makedirs(broken)
    with open(os.path.join(broken, "plugin.json"), "w") as handle:
        handle.write("{")
    registry = _restart(monkeypatch)
    assert _rows(registry)["abimee"] == ("error", "")
    Store().set_removed("abimee", True)
    _restart(monkeypatch)
    assert Store().installed() == ["cassee_ext"]


def test_un_dossier_retenu_attend_la_fois_suivante(data, monkeypatch):
    """Windows : un autre FreeSolid ouvert tient les fichiers."""
    store = Store()
    store.install(str(_zip(data)))
    store.apply()
    store.set_removed("essai_ext", True)

    def held(_path):
        raise PermissionError("utilisé")
    with monkeypatch.context() as patch:
        patch.setattr(store, "_discard", held)
        assert "non supprimée" in store.apply()[0]
    assert store.installed() == ["essai_ext"]
    assert store.apply() == []
    assert store.installed() == []


@pytest.mark.parametrize("options, message", [
    ({"extra": ["depot-main/../../evade.py"]}, "chemin interdit"),
    ({"extra": ["depot-main/c:evade.py"]}, "chemin interdit"),
    ({"extra": ["autre/plugin.json"]}, "plusieurs extensions"),
    ({"files": {"lisezmoi.txt": ""}}, "incomplète"),
    ({"nom": "json"}, "déjà pris"),
    ({"nom": "engine"}, "déjà pris"),
])
def test_archives_refusees(data, options, message):
    with pytest.raises(PluginError, match=message):
        Store().install(str(_zip(data, **options)))
    assert Store().staged() == []


def test_lien_symbolique_et_faux_zip_refuses(data):
    path = _zip(data)
    with zipfile.ZipFile(path, "a") as archive:
        link = zipfile.ZipInfo("depot-main/lien")
        link.external_attr = 0o120777 << 16
        archive.writestr(link, "/etc/passwd")
    with pytest.raises(PluginError, match="chemin interdit"):
        inspect(str(path))
    fake = data / "faux.zip"
    fake.write_bytes(b"pas un zip")
    with pytest.raises(PluginError, match="illisible"):
        inspect(str(fake))
    with zipfile.ZipFile(data / "vide.zip", "w") as archive:
        archive.writestr("lisezmoi.txt", "")
    with pytest.raises(PluginError, match="pas une extension"):
        inspect(str(data / "vide.zip"))


def test_installer_demande_la_confiance(data, monkeypatch):
    monkeypatch.setenv("FREESOLID_WIDE_ACCESS", "1")
    monkeypatch.setattr(plugins, "_LOADED", load_plugins())
    kernel = Kernel()
    params = {"path": str(_zip(data))}
    refused = dispatch(kernel, "install_extension", params)
    assert refused["ok"] is False and "Essai_ext" in refused["confirm"]
    assert Store().staged() == []
    done = dispatch(kernel, "install_extension", params, confirmed=True)
    assert done["ok"] and done["result"]["restart"]
    assert Store().staged() == ["essai_ext"]
    assert kernel._modified is False


def test_posee_a_la_main_ne_se_supprime_pas(data, monkeypatch):
    folder = data / "plugins" / "a_la_main"
    folder.mkdir()
    (folder / "plugin.json").write_text(json.dumps({
        "nom": "a_la_main", "version": "1", "libelle": "A",
        "module": "a_la_main.plugin"}))
    (folder / "plugin.py").write_text("def register(r):\n    pass\n")
    monkeypatch.setattr(plugins, "_LOADED", load_plugins())
    kernel = Kernel()
    assert not dispatch(kernel, "remove_extension",
                        {"extension": "a_la_main"})["ok"]
    off = dispatch(kernel, "set_extension_enabled",
                   {"extension": "a_la_main", "enabled": False})
    assert off["result"]["extensions"][0]["pending"] == "disable"
    assert folder.is_dir()
