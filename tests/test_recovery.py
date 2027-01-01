"""Copies de secours : dossiers, verrous et rythme, sans FreeCAD."""

import os
import types

os.environ.setdefault("FREESOLID_NO_SERVE", "1")

import pytest                                # noqa: E402

from engine import kernel as kernel_mod      # noqa: E402
from engine import recovery                  # noqa: E402


class _Doc:
    """Ce que ``autosave`` demande à un document FreeCAD."""

    def __init__(self, name="FreeSolid", file=""):
        self.Name, self.FileName, self.Objects = name, file, []
        self.copies = 0

    def saveCopy(self, path):
        self.copies += 1
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("copie {}".format(self.copies))


@pytest.fixture
def kernel(tmp_path, monkeypatch):
    monkeypatch.setenv("FREESOLID_DATA_DIR", str(tmp_path))
    k = kernel_mod.Kernel()
    monkeypatch.setattr(k, "add_pad", lambda **_p: {}, raising=False)
    monkeypatch.setattr(k, "save_part", lambda **_p: {}, raising=False)
    return k


def _pad(k):
    k._doc, doc = None, k._doc  # sans transaction FreeCAD
    kernel_mod.dispatch(k, "add_pad", {})
    k._doc = doc


def _die(k):
    """Le moteur meurt : le système rend son verrou, le dossier reste."""
    k._recovery_slot._lock.close()


def test_rien_a_copier_rien_sur_le_disque(kernel, tmp_path):
    kernel._doc = _Doc()
    assert kernel.autosave(now=0) == []
    assert not os.path.exists(recovery.recovery_dir())


def test_une_copie_par_changement_au_rythme_prevu(kernel):
    kernel._doc = doc = _Doc()
    _pad(kernel)
    assert kernel.autosave(now=100) == ["document"]
    assert kernel.autosave(now=500) == []          # rien de neuf
    _pad(kernel)
    assert kernel.autosave(now=101) == []          # trop tôt
    assert kernel.autosave(now=131) == ["document"]
    assert doc.copies == 2


def test_la_vue_au_rang_attend(kernel):
    kernel._doc = _Doc()
    _pad(kernel)
    kernel._rank_view = object()
    assert kernel.autosave(now=100) == []


def test_un_moteur_vivant_garde_ses_copies_pour_lui(kernel):
    kernel._doc = _Doc()
    _pad(kernel)
    kernel.autosave(now=0)
    assert recovery.lost_copies() == []
    _die(kernel)
    (copy,) = recovery.lost_copies()
    assert copy["id"].endswith("/document") and os.path.isfile(copy["path"])


def test_enregistrer_ou_quitter_efface_la_copie(kernel):
    for op in ("save_part", "recovery_forget"):
        kernel._doc = _Doc()
        _pad(kernel)
        kernel.autosave(now=0)
        folder = kernel._recovery_slot.folder
        assert os.path.isdir(folder)
        kernel_mod.dispatch(kernel, op, {})
        assert not os.path.exists(folder), op


def test_l_assemblage_de_cote_a_sa_copie(kernel):
    kernel._doc = _Doc("Piece")
    kernel._parked = types.SimpleNamespace(
        doc=_Doc("Ensemble"), modified=True, provisional=None)
    _pad(kernel)
    assert kernel.autosave(now=0) == ["assemblage", "document"]
    # La pièce enregistrée, l'assemblage reste à protéger.
    kernel_mod.dispatch(kernel, "save_part", {})
    kernel.autosave(now=1)
    _die(kernel)
    assert [c["assembly"] for c in recovery.lost_copies()] == [True]


def test_une_copie_ratee_laisse_la_precedente(kernel):
    kernel._doc = doc = _Doc()
    _pad(kernel)
    kernel.autosave(now=0)

    def full(path):
        raise OSError("disque plein")
    doc.saveCopy = full
    _pad(kernel)
    with pytest.raises(OSError):
        kernel.autosave(now=100)
    assert kernel.autosave(now=101) == []          # pas à chaque tour
    _die(kernel)
    (copy,) = recovery.lost_copies()
    with open(copy["path"], encoding="utf-8") as handle:
        assert handle.read() == "copie 1"


def test_supprimer_une_copie(kernel):
    kernel._doc = _Doc()
    _pad(kernel)
    kernel.autosave(now=0)
    _die(kernel)
    kernel._recovery_slot = recovery.Slot()
    (copy,) = kernel.recovery_list()["copies"]
    assert kernel.recovery_delete(copy["id"]) == {"copies": []}
    assert os.listdir(recovery.recovery_dir()) == []
    with pytest.raises(kernel_mod.KernelError):
        kernel.recovery_delete("../../etc/passwd")


def test_le_fichier_d_origine_seulement_s_il_n_a_pas_bouge(tmp_path):
    path = tmp_path / "a.FCStd"
    path.write_text("x")
    info = {"file": str(path), "stamp": os.path.getmtime(path)}
    assert recovery.original_file(info) == str(path)
    os.utime(path, (1, 1))
    assert recovery.original_file(info) == ""
    path.unlink()
    assert recovery.original_file(info) == ""
