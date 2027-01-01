// Calculs longs d'une extension : une carte dans le coin de la vue, avec
// l'avancement, Arrêter, puis le résultat à ouvrir. Le calcul tourne dans un
// processus à part (engine/jobs.py) ; on continue à dessiner.

import { t } from "./i18n.js";

/** Entre deux regards : pendant un calcul, et sinon. */
const BUSY_MS = 1000;
const IDLE_MS = 3000;

/** « 45 s », « 4 min 10 s », « 1 h 05 min ». */
export function jobDuration(seconds) {
  const s = Math.max(0, Math.floor(Number(seconds) || 0));
  if (s < 60) return `${s} s`;
  const two = (n) => String(n).padStart(2, "0");
  if (s < 3600) return `${Math.floor(s / 60)} min ${two(s % 60)} s`;
  return `${Math.floor(s / 3600)} h ${two(Math.floor(s % 3600 / 60))} min`;
}

/** La ligne sous le nom du calcul. Jamais de pourcentage inventé. */
export function jobStatus(job) {
  const time = jobDuration(job.seconds);
  if (job.state === "done") return t("Terminé en {time}", { time });
  if (job.state === "stopped") return t("Arrêté après {time}", { time });
  if (job.state === "failed") return t("Échec après {time}", { time });
  const count = job.total > 0 ? ` ${job.done} / ${job.total}` : "";
  return `${job.phase || t("En cours")}${count} — ${time}`;
}

/** Le nom de fichier d'un chemin, Windows ou non. */
function fileName(path) {
  return String(path).split(/[\\/]/).pop();
}

/** Branche la carte ; rend `{ watch, running, stopAll }`. `open(path)` ouvre
 *  un résultat ; `notify(jobs)` prévient les plugins. */
export function installJobs(doc, { call, open, say, notify = () => {} }) {
  const box = doc.getElementById("jobs-box");
  let jobs = [];
  let timer = null;
  let turn = 0; // une réponse partie avant une autre action ne compte plus

  function button(label, onClick) {
    const el = doc.createElement("button");
    el.type = "button";
    el.textContent = t(label);
    el.addEventListener("click", onClick);
    return el;
  }

  function row(job) {
    const el = doc.createElement("div");
    el.className = "job-row";
    const name = doc.createElement("strong");
    name.textContent = job.label;
    const status = doc.createElement("span");
    status.className = "job-status";
    status.textContent = jobStatus(job);
    el.append(name, status);
    if (job.total > 0 && job.state === "running") {
      const bar = doc.createElement("progress");
      bar.max = job.total;
      bar.value = Math.min(job.done, job.total);
      el.append(bar);
    }
    if (job.error) {
      const error = doc.createElement("pre");
      error.className = "job-error";
      error.textContent = job.error;
      el.append(error);
    }
    const actions = doc.createElement("div");
    actions.className = "job-actions";
    if (job.state === "running") {
      actions.append(button("Arrêter", () => act("stop_job", job)));
    } else {
      if (job.result) {
        const show = button("Ouvrir le résultat", () => open(job.result));
        show.title = fileName(job.result);
        actions.append(show);
      }
      actions.append(button("Fermer", () => act("close_job", job)));
    }
    el.append(actions);
    return el;
  }

  function show(next) {
    // Rien de neuf : les boutons restent sous la souris.
    if (JSON.stringify(next) !== JSON.stringify(jobs)) {
      for (const job of next) {
        const before = jobs.find((old) => old.id === job.id);
        if (before?.state === "running" && job.state === "done") {
          say(t("{job} : terminé", { job: job.label }));
        }
      }
      jobs = next;
      box.replaceChildren(...jobs.map(row));
      box.hidden = !jobs.length;
    }
    notify(jobs);
  }

  async function act(op, job) {
    const mine = ++turn;
    try {
      const answer = await call(op, { job: job.id });
      if (mine === turn) show(answer.jobs);
    } catch (error) {
      say(error.message, true);
    }
  }

  async function look() {
    const mine = turn;
    try {
      const answer = await call("list_jobs");
      if (mine === turn) show(answer.jobs);
    } catch {
      // Moteur arrêté : une autre opération le dira.
    }
  }

  const running = () => jobs.filter((job) => job.state === "running");

  /** Regarde, puis recommence ; sans extension chargée, à ne pas appeler. */
  async function watch() {
    clearTimeout(timer);
    await look();
    clearTimeout(timer);
    timer = setTimeout(watch, running().length ? BUSY_MS : IDLE_MS);
  }

  return {
    watch,
    running: () => running().length,
    stopAll: () => Promise.all(running().map((job) =>
      call("stop_job", { job: job.id }))),
  };
}
