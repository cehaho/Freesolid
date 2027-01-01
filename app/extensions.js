// Page « Extensions » du panneau Paramètres : la liste, installer depuis un
// .zip, désactiver, supprimer. Tout attend le redémarrage ; le moteur range
// (engine/extensions.py), ici on montre et on demande.

import { t } from "./i18n.js";

const STATUS = {
  active: "Active", disabled: "Désactivée", error: "Non chargée", new: "Nouvelle",
};
const PENDING = {
  install: "sera installée au redémarrage",
  enable: "sera activée au redémarrage",
  disable: "sera désactivée au redémarrage",
  remove: "sera supprimée au redémarrage",
};

/** L'état d'une extension, et ce qui l'attend. */
export function extensionStatus(ext) {
  const status = t(STATUS[ext.status] ?? "");
  const pending = ext.pending === "update"
    ? t("la version {v} sera installée au redémarrage", { v: ext.next_version })
    : ext.pending ? t(PENDING[ext.pending]) : "";
  return [status, pending].filter(Boolean).join(" — ");
}

/** Les boutons d'une extension : `[libellé, op, paramètres, question]`. */
export function extensionActions(ext) {
  const extension = ext.id;
  const remove = ["Supprimer", "remove_extension", { extension },
    "Supprimer l'extension « {name} » ?"];
  if (["install", "update", "remove"].includes(ext.pending)) {
    return [["Annuler", "remove_extension", { extension, remove: false }]];
  }
  const toggle = ext.enabled
    ? ["Désactiver", "set_extension_enabled", { extension, enabled: false }]
    : ["Activer", "set_extension_enabled", { extension, enabled: true }];
  return ext.manual ? [toggle] : [toggle, remove];
}

/** La page ; rend `mount(section)`, à appeler à chaque ouverture du panneau.
 *  `restart` relance l'application, null dans un navigateur ;
 *  `clientErrors`, nom → erreur des plugins dont le JavaScript a échoué. */
export function createExtensionsPage({
  call, pickFile, confirm, restart = null, clientErrors = new Map(),
}) {
  return function mount(section) {
    const doc = section.ownerDocument;
    const make = (tag, className, text) => {
      const el = doc.createElement(tag);
      if (className) el.className = className;
      if (text) el.textContent = text;
      return el;
    };
    const button = (label, onClick) => {
      const el = make("button", "", t(label));
      el.type = "button";
      el.addEventListener("click", onClick);
      return el;
    };
    const problem = make("p", "ext-error");
    problem.setAttribute("role", "alert");

    async function act(op, params) {
      problem.textContent = "";
      try {
        render(await call(op, params));
      } catch (error) {
        problem.textContent = error.message;
      }
    }

    async function install() {
      const path = await pickFile("extension");
      if (path) await act("install_extension", { path });
    }

    function row(ext) {
      const el = make("div", "ext-row");
      const name = make("div", "ext-name");
      name.append(make("strong", "", ext.label), make("span", "", ext.version));
      const status = make("div", "ext-status", extensionStatus(ext));
      if (ext.manual) status.append(` (${t("posée à la main")})`);
      el.append(name, status);
      const error = ext.error || (ext.status === "active" && clientErrors.get(ext.nom));
      if (error) el.append(make("div", "ext-error", error));
      const actions = make("div", "ext-actions");
      for (const [label, op, params, question] of extensionActions(ext)) {
        actions.append(button(label, () => {
          if (question && !confirm(t(question, { name: ext.label }))) return;
          act(op, params);
        }));
      }
      el.append(actions);
      return el;
    }

    function render({ extensions, folder, restart: needed }) {
      const group = make("fieldset", "settings-group");
      group.append(make("legend", "", t("Extensions installées")));
      if (extensions.length) group.append(...extensions.map(row));
      else group.append(make("p", "settings-note", t("Aucune extension installée.")));
      const foot = make("div", "settings-links");
      foot.append(button("Installer une extension…", install));
      const parts = [group, foot, problem];
      if (needed) {
        const bar = make("div", "ext-restart");
        bar.append(make("span", "", restart
          ? t("Les changements s'appliquent au redémarrage de FreeSolid.")
          : t("Les changements s'appliquent au redémarrage du moteur.")));
        if (restart) {
          bar.append(button("Redémarrer", () => restart().catch((error) => {
            problem.textContent = error.message;
          })));
        }
        parts.push(bar);
      }
      const place = make("p", "settings-note", folder);
      place.title = t("Dossier des extensions");
      section.replaceChildren(...parts, place);
    }

    section.replaceChildren(problem);
    return act("list_extensions", {});
  };
}
