"""Calculs longs d'une extension, dans un processus à part.

Le moteur ne fait qu'une opération à la fois : un calcul de quinze minutes
dans une opération bloquerait tout. Une extension le lance donc par
``registre.start_job`` : un programme à elle, que FreeSolid surveille,
affiche et arrête, pendant qu'on continue à dessiner.

Le programme parle par sa sortie standard, une ligne JSON à la fois :

    {"phase": "Surfaces", "fait": 3, "total": 12}
    {"resultat": "/chemin/piece.step"}
    {"erreur": "le maillage est ouvert"}

Toute autre ligne est du journal ; ses dernières lignes servent de message
si le programme échoue (code de sortie non nul).

Pas d'import FreeCAD, aucun accès au document.
"""

import atexit
import collections
import json
import os
import signal
import subprocess
import sys
import threading
import time
import uuid

from engine.plugins import PluginError

#: Lignes de journal gardées, et longueur d'une ligne lue.
_TAIL = 15
_LINE = 65536
#: Secondes laissées au programme pour s'arrêter de lui-même.
_GRACE = 3.0


def engine_python(executable=None):
    """Le Python livré avec FreeCAD, ou PluginError. ``sys.executable`` est
    freecadcmd dans le moteur : Python est à côté, ou en tête de
    l'environnement (conda sous Windows)."""
    executable = executable or sys.executable or ""
    if os.path.basename(executable).lower().startswith("python"):
        return executable
    names = (("python.exe",) if os.name == "nt" else ("python3", "python"))
    for folder in (os.path.dirname(executable), sys.prefix,
                   os.path.join(sys.prefix, "bin")):
        for name in names:
            path = os.path.join(folder, name)
            if folder and os.path.isfile(path):
                return path
    raise PluginError("Python de FreeCAD introuvable à côté de {}".format(
        executable))


def _freecad_paths():
    """Où un Python ordinaire trouve ``import FreeCAD`` ; vide hors du
    moteur (tests)."""
    app = sys.modules.get("FreeCAD")
    home = app.getHomePath() if hasattr(app, "getHomePath") else ""
    return [os.path.join(home, name) for name in ("lib", "bin")
            if home and os.path.isdir(os.path.join(home, name))]


def _environment(command, env):
    merged = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    try:
        ours = bool(command) and str(command[0]) == engine_python()
    except PluginError:
        ours = False
    if ours:  # un autre Python aurait ses propres bibliothèques
        merged["PYTHONPATH"] = os.pathsep.join(filter(None, [
            *_freecad_paths(), merged.get("PYTHONPATH", "")]))
    merged.update(env or {})
    return merged


def _spawn(command, folder, env):
    options = {}
    if os.name == "nt":
        # Sans console ; moins prioritaire que l'interface et le moteur.
        options["creationflags"] = (subprocess.CREATE_NO_WINDOW
                                    | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
    else:
        options["start_new_session"] = True  # s'arrête avec ses enfants
    proc = subprocess.Popen(
        command, cwd=folder or None, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **options)
    if os.name != "nt":
        try:
            os.setpriority(os.PRIO_PROCESS, proc.pid, 5)
        except OSError:
            pass
    return proc


def _kill(proc, force=False):
    """Arrête le programme et ceux qu'il a lancés."""
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                creationflags=subprocess.CREATE_NO_WINDOW,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                check=False)
        else:
            os.killpg(proc.pid, signal.SIGKILL if force else signal.SIGTERM)
    except OSError:
        pass


def _count(value):
    return (int(value) if isinstance(value, (int, float))
            and not isinstance(value, bool) and 0 <= value < 1e12 else 0)


class Job:
    def __init__(self, plugin, label, proc):
        self.id = uuid.uuid4().hex
        self.plugin = plugin
        self.label = label
        self.proc = proc
        self.state = "running"
        self.stopping = False
        self.phase = ""
        self.done = self.total = 0
        self.result = self.error = ""
        self.tail = collections.deque(maxlen=_TAIL)
        self.started = time.monotonic()
        self.ended = None

    def read(self, line):
        """Une ligne du programme : avancement, résultat, ou journal."""
        line = line.strip()
        if not line:
            return
        message = None
        if line.startswith("{"):
            try:
                message = json.loads(line)
            except ValueError:
                pass
        if not isinstance(message, dict):
            self.tail.append(line)
            return
        if "phase" in message:
            self.phase = str(message["phase"] or "")
            self.done = _count(message.get("fait"))
            self.total = _count(message.get("total"))
        if isinstance(message.get("resultat"), str):
            self.result = message["resultat"]
        if message.get("erreur"):
            self.error = str(message["erreur"])

    def finish(self, code):
        self.ended = time.monotonic()
        if self.stopping:
            self.state = "stopped"
        elif code == 0 and not self.error:
            self.state = "done"
        else:
            self.state = "failed"
            self.error = self.error or "\n".join(self.tail) or str(code)

    def snapshot(self):
        return {
            "id": self.id, "plugin": self.plugin, "label": self.label,
            "state": self.state, "phase": self.phase, "done": self.done,
            "total": self.total,
            "seconds": int((self.ended or time.monotonic()) - self.started),
            "result": self.result if self.state == "done" else "",
            "error": self.error if self.state == "failed" else "",
        }


class JobManager:
    """Les calculs de ce moteur, en cours ou finis et pas encore fermés."""

    def __init__(self):
        self._lock = threading.Lock()
        self._jobs = {}

    def start(self, plugin, label, command, folder=None, env=None):
        """Lance ``command`` (une liste) ; rend l'identifiant du calcul."""
        try:
            proc = _spawn([str(part) for part in command], folder,
                          _environment(command, env))
        except (OSError, ValueError) as exc:
            raise PluginError("calcul « {} » non lancé : {}".format(
                label, exc))
        job = Job(plugin, str(label), proc)
        with self._lock:
            self._jobs[job.id] = job
        threading.Thread(target=self._watch, args=(job,),
                         name="calcul-" + job.id[:8], daemon=True).start()
        return job.id

    def _watch(self, job):
        with job.proc.stdout as stream:
            for raw in iter(lambda: stream.readline(_LINE), b""):
                with self._lock:
                    job.read(raw.decode("utf-8", "replace"))
        code = job.proc.wait()
        with self._lock:
            job.finish(code)

    def snapshot(self):
        with self._lock:
            return [job.snapshot() for job in self._jobs.values()]

    def stop(self, job_id):
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job.state != "running" or job.stopping:
                return
            job.stopping = True
        _kill(job.proc)
        timer = threading.Timer(_GRACE, self._insist, (job,))
        timer.daemon = True
        timer.start()

    @staticmethod
    def _insist(job):
        if job.state == "running":
            _kill(job.proc, force=True)

    def close(self, job_id):
        """Oublie un calcul fini ; un calcul en cours reste."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job is not None and job.state != "running":
                del self._jobs[job_id]

    def stop_all(self):
        """Le moteur s'arrête : ses calculs avec lui, sans attendre."""
        with self._lock:
            running = [job for job in self._jobs.values()
                       if job.state == "running"]
            for job in running:
                job.stopping = True
        for job in running:
            _kill(job.proc, force=True)


#: Les calculs du moteur.
MANAGER = JobManager()
atexit.register(MANAGER.stop_all)
