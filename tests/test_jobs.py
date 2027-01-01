"""Calculs longs d'une extension, dans un vrai processus à part."""

import os
import sys
import time

import pytest

os.environ["FREESOLID_NO_SERVE"] = "1"

from engine import jobs, server                  # noqa: E402
from engine.plugins import PluginError, Registry  # noqa: E402


@pytest.fixture
def manager():
    manager = jobs.JobManager()
    yield manager
    manager.stop_all()


def _run(manager, code):
    return manager.start("essai", "Essai", [sys.executable, "-c", code])


def _until(manager, job_id, ready, limit=20):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        (job,) = [j for j in manager.snapshot() if j["id"] == job_id]
        if ready(job):
            return job
        time.sleep(0.02)
    pytest.fail("rien après {} s : {}".format(limit, job))


def _ended(job):
    return job["state"] != "running"


def test_avancement_puis_resultat(manager):
    job = _run(manager, "import sys\n"
               "print('{\"phase\": \"Surfaces\", \"fait\": 2, \"total\": 5}')\n"
               "print('bavardage é')\n"
               "print('{\"resultat\": \"/tmp/a.step\"}')\n")
    done = _until(manager, job, _ended)
    assert (done["state"], done["phase"], done["done"], done["total"],
            done["result"], done["error"]) == (
        "done", "Surfaces", 2, 5, "/tmp/a.step", "")
    manager.close(job)
    assert manager.snapshot() == []


def test_un_echec_donne_son_message_ou_la_fin_du_journal(manager):
    said = _run(manager, "print('{\"erreur\": \"maillage ouvert\"}')")
    assert _until(manager, said, _ended)["error"] == "maillage ouvert"
    died = _run(manager, "raise ValueError('boum')")
    failed = _until(manager, died, _ended)
    assert failed["state"] == "failed"
    assert failed["error"].endswith("ValueError: boum")


@pytest.mark.skipif(os.name == "nt", reason="groupes de processus POSIX")
def test_arreter_arrete_aussi_les_enfants(manager):
    job = _run(manager,
               "import subprocess, sys\n"
               "p = subprocess.Popen([sys.executable, '-c',"
               " 'import time; time.sleep(60)'])\n"
               "print('{\"phase\": \"%d\"}' % p.pid, flush=True)\n"
               "p.wait()\n")
    child = int(_until(manager, job, lambda j: j["phase"])["phase"])
    manager.close(job)  # en cours : reste
    manager.stop(job)
    assert _until(manager, job, _ended)["state"] == "stopped"

    def alive():
        try:
            with open("/proc/{}/stat".format(child)) as handle:
                return handle.read().split()[2] != "Z"
        except OSError:
            return False
    end = time.monotonic() + 5
    while alive() and time.monotonic() < end:
        time.sleep(0.02)
    assert not alive()


def test_programme_introuvable(manager):
    with pytest.raises(PluginError, match="non lancé"):
        manager.start("essai", "Essai", ["/introuvable/programme"])


def test_les_calculs_se_suivent_pendant_une_operation(monkeypatch):
    """Ni suivre ni arrêter n'attend le verrou du noyau."""
    manager = jobs.JobManager()
    monkeypatch.setattr(jobs, "MANAGER", manager)
    job = Registry(nom="essai").start_job(
        "Long", [sys.executable, "-c", "import time; time.sleep(60)"])
    with server._KERNEL_LOCK:
        (row,) = server.run_op("list_jobs", {})["result"]["jobs"]
        assert (row["plugin"], row["state"]) == ("essai", "running")
        server.run_op("stop_job", {"job": job})
    _until(manager, job, _ended)


def test_python_de_freecad(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "ailleurs"))
    name = "python.exe" if os.name == "nt" else "python3"
    with pytest.raises(PluginError):
        jobs.engine_python(str(tmp_path / "freecadcmd"))
    (tmp_path / name).write_text("")
    assert jobs.engine_python(str(tmp_path / "freecadcmd")) == str(
        tmp_path / name)
