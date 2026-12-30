"""Liens d'un assemblage : lecture du fichier, où chercher les pièces."""

import os
import zipfile

from engine.assembly import link_candidates, stored_links
from engine.partbodies import count_bodies
from engine.kernel import Kernel

_XML = """<?xml version='1.0' encoding='utf-8'?>
<Document><ObjectData Count="2">
 <Object name="Component"><Properties Count="1">
  <Property name="LinkedObject" type="App::PropertyXLink">
   <XLink file="../home/moi/palier.FCStd" stamp="" name="Body"/>
  </Property></Properties></Object>
 <Object name="Joint"><Properties Count="1">
  <Property name="LinkedObject" type="App::PropertyXLink">
   <XLink file="" stamp="" name=""/></Property></Properties></Object>
</ObjectData></Document>"""


def test_stored_links(tmp_path):
    path = tmp_path / "a.FCStd"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("Document.xml", _XML)
    assert stored_links(str(path)) == {
        "Component": ("../home/moi/palier.FCStd", "Body")}


def test_stored_links_fichier_abime(tmp_path):
    path = tmp_path / "a.FCStd"
    path.write_bytes(b"rien")
    assert stored_links(str(path)) == {}


def test_link_candidates_temporaire_puis_a_cote(tmp_path):
    temp = os.path.join(os.path.realpath(tmp_path), "tmp")
    folder = os.path.join(os.path.realpath(tmp_path), "asm")
    places = link_candidates("../home/moi/palier.FCStd", folder, temp)
    assert places == [
        os.path.join(os.path.realpath(tmp_path), "home", "moi",
                     "palier.FCStd"),
        os.path.join(folder, "palier.FCStd")]


def test_link_candidates_dossier_courant(tmp_path):
    base = os.path.realpath(tmp_path)
    places = link_candidates("pieces/a.FCStd", os.path.join(base, "asm"),
                             os.path.join(base, "tmp"), base)
    assert places == [
        os.path.join(base, "tmp", "pieces", "a.FCStd"),
        os.path.join(base, "pieces", "a.FCStd"),
        os.path.join(base, "asm", "a.FCStd")]


def test_count_bodies(tmp_path):
    path = tmp_path / "a.FCStd"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("Document.xml", (
            '<Document><Objects Count="3">'
            '<Object type="PartDesign::Body" name="Body"/>'
            '<Object type="PartDesign::BodyX" name="X"/>'
            '<Object type="PartDesign::Body" name="Body001"/>'
            "</Objects></Document>"))
    assert count_bodies(str(path)) == 2
    path.write_bytes(b"rien")
    assert count_bodies(str(path)) == 0


def test_link_candidates_antislash(tmp_path):
    places = link_candidates("..\\x\\palier.FCStd", str(tmp_path), str(tmp_path))
    assert places[-1] == os.path.join(str(tmp_path), "palier.FCStd")


class _Doc:
    FileName = "/tmp/freesolid-x/freesolid-assemblage.FCStd"


def test_assemblage_provisoire_sans_chemin():
    kernel = Kernel()
    kernel._doc = _Doc()
    kernel._provisional = _Doc.FileName
    assert kernel.document_status()["path"] is None
    kernel._provisional = None
    assert kernel.document_status()["path"] == _Doc.FileName
