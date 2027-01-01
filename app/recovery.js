// Documents récupérés : ce qu'une session interrompue (plantage, coupure)
// n'avait pas enregistré. L'accueil les propose ; engine/recovery.py les garde.

import { currentLang, t } from "./i18n.js";

/** Le nom d'une copie dans la liste. */
export function copyName(copy) {
  if (copy.name) return copy.name;
  return t(copy.assembly ? "Assemblage jamais enregistré"
    : "Pièce jamais enregistrée");
}

/** L'heure de la copie, dans la langue de l'interface. */
export function copyTime(copy, lang = currentLang()) {
  return new Date(copy.time * 1000).toLocaleString(lang,
    { dateStyle: "short", timeStyle: "short" });
}

/** Ce qu'on dit après la récupération. */
export function recoveredMessage(recovered) {
  return recovered.detached
    ? t("Document récupéré. Son fichier a changé ou disparu depuis : "
      + "Enregistrer demandera où l'écrire.")
    : t("Document récupéré. Enregistrez-le pour le garder.");
}

/** La section « Documents récupérés » de l'accueil ; rend `render`, qui la
 *  remplit et dit s'il y a des copies. */
export function installRecovery(doc, { call, say, confirm, onRecover }) {
  const section = doc.getElementById("welcome-recovery");
  const list = doc.getElementById("welcome-recovery-list");

  function fill(copies) {
    section.hidden = !copies.length;
    list.replaceChildren(...copies.map((copy) => {
      const row = doc.createElement("div");
      row.className = "recovery-row";
      const open = doc.createElement("button");
      open.type = "button";
      open.textContent = `${copyName(copy)} — ${copyTime(copy)}`;
      open.title = copy.file || "";
      open.addEventListener("click", () => onRecover(copy));
      const drop = doc.createElement("button");
      drop.type = "button";
      drop.textContent = t("Supprimer");
      drop.addEventListener("click", async () => {
        if (!confirm("Supprimer cette copie de secours ? "
          + "Ce travail sera perdu.")) return;
        try {
          fill((await call("recovery_delete", { copy: copy.id })).copies);
        } catch (error) {
          say(error.message, true);
        }
      });
      row.append(open, drop);
      return row;
    }));
    return copies.length > 0;
  }

  return async function render() {
    try {
      return fill((await call("recovery_list")).copies);
    } catch {
      return fill([]); // moteur injoignable : rien à proposer
    }
  };
}
