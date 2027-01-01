// Fermer la fenêtre de l'application de bureau : enregistrer, abandonner ou
// rester. Dans un navigateur, rien à demander : le moteur garde le document,
// qui réapparaît à la page suivante.

import { t } from "./i18n.js";

/** Au-delà, le moteur est occupé ou arrêté : on ne bloque pas la fermeture
 *  en silence. */
const STATUS_WAIT_MS = 4000;

/** Ce qu'il faut demander avant de fermer : "close" (rien), "save" (le
 *  document), "assembly" (l'assemblage d'où vient la pièce), ou "silent" (le
 *  moteur ne répond pas). */
export function closingQuestion(status) {
  if (!status) return "silent";
  if (!status.open) return "close";
  if (status.assembly_modified) return "assembly";
  return status.modified ? "save" : "close";
}

/** Le texte et les boutons de la boîte. */
export function closingText(question) {
  if (question === "assembly") {
    return {
      text: "L'assemblage dont vient cette pièce a des modifications non "
        + "enregistrées. Pour les garder, revenez d'abord à l'assemblage.",
      save: false, discard: "Fermer sans enregistrer",
    };
  }
  if (question === "jobs") {
    return {
      text: "Un calcul est en cours. Fermer l'arrêtera, et son résultat "
        + "sera perdu.",
      save: false, discard: "Arrêter le calcul et fermer",
    };
  }
  if (question === "silent") {
    return {
      text: "Le moteur ne répond pas. La dernière copie de secours sera "
        + "proposée au prochain démarrage.",
      save: false, discard: "Fermer quand même",
    };
  }
  return {
    text: "Le document a des modifications non enregistrées.",
    save: true, discard: "Fermer sans enregistrer",
  };
}

/** Attend `promise` au plus `ms` ; null au-delà, ou si elle échoue. */
function within(promise, ms) {
  let timer = null;
  const late = new Promise((done) => { timer = setTimeout(() => done(null), ms); });
  return Promise.race([promise.catch(() => null), late])
    .finally(() => clearTimeout(timer));
}

/** Peut-on quitter ? Demande s'il le faut, enregistre si on le veut.
 *  `ask(question)` rend "save", "discard" ou "cancel". `forget` à faux :
 *  la fermeture peut encore échouer, la copie de secours reste. `jobs`
 *  (jobs.js) : les calculs en cours, arrêtés une fois la réponse donnée. */
export async function mayQuit({ jobs, ...options }) {
  const busy = Boolean(jobs?.running());
  if (busy && await options.ask("jobs") !== "discard") return false;
  if (!(await mayLeaveDocument(options))) return false;
  if (busy) await within(jobs.stopAll(), options.wait ?? STATUS_WAIT_MS);
  return true;
}

async function mayLeaveDocument({ call, ask, save, forget = true,
                                  wait = STATUS_WAIT_MS }) {
  const question = closingQuestion(await within(call("document_status"), wait));
  if (question === "close") return true;
  const answer = await ask(question);
  if (answer === "save") return Boolean(await save());
  if (answer !== "discard") return false;
  // Abandonné exprès : ne pas le proposer au retour. Moteur muet : la copie
  // reste, c'est elle qui sauvera le travail.
  if (forget && question !== "silent") await within(call("recovery_forget"), wait);
  return true;
}

/** La boîte à trois boutons ; rend la réponse. */
function installDialog(doc) {
  const box = doc.getElementById("close-dialog");
  const text = doc.getElementById("close-text");
  const button = (name) => box.querySelector(`[data-close='${name}']`);
  let answer = null;
  const settle = (value) => {
    box.hidden = true;
    const done = answer;
    answer = null;
    done?.(value);
  };
  for (const name of ["save", "discard", "cancel"]) {
    button(name).addEventListener("click", () => settle(name));
  }
  doc.addEventListener("keydown", (event) => {
    if (box.hidden) return;
    // La pièce ne doit rien recevoir pendant la question.
    event.stopImmediatePropagation();
    if (event.key !== "Escape") return;
    event.preventDefault();
    settle("cancel");
  }, true);
  return (question) => new Promise((done) => {
    const content = closingText(question);
    answer = done;
    text.textContent = t(content.text);
    button("save").hidden = !content.save;
    button("discard").textContent = t(content.discard);
    box.hidden = false;
    button(content.save ? "save" : "cancel").focus();
  });
}

/** Branche la question sur la fermeture de la fenêtre de bureau. Rend
 *  `mayQuit`, que la mise à jour demande aussi avant de relancer. */
export function installClosing({ doc, win, call, save, jobs }) {
  const ask = installDialog(doc);
  let asking = null; // un second clic sur la croix attend la même réponse
  const quit = (options) => {
    asking ??= mayQuit({ call, ask, save, jobs, ...options }).finally(() => { asking = null; });
    return asking;
  };
  const current = win?.__TAURI__?.window?.getCurrentWindow?.();
  current?.onCloseRequested?.(async (event) => {
    if (!(await quit())) event.preventDefault();
  });
  return quit;
}
