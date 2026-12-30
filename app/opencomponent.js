// « Ouvrir la pièce » depuis un composant, puis « Revenir à l'assemblage ».
// Le moteur garde l'assemblage ouvert de côté (engine/opencomponent.py) ; ici,
// le bouton de retour au-dessus de l'arbre, les questions et la vue.

import { newTreeProblem } from "./history.js";
import { t } from "./i18n.js";
import { followInserts, followMessage } from "./insertedparts.js";

/** Texte du bouton de retour ; "" hors d'une pièce ouverte depuis un
 *  assemblage. `file` absent : l'assemblage n'est pas encore enregistré. */
export function returnLabel(tree) {
  const parent = tree?.parent_assembly;
  if (!parent) return "";
  return parent.file
    ? t("Revenir à l'assemblage « {f} »", { f: parent.file })
    : t("Revenir à l'assemblage");
}

/** Ce que l'utilisateur veut de la pièce modifiée avant le retour : "save",
 *  "discard", "keep" (rien à enregistrer), ou null (il reste sur la pièce). */
export function returnChoice(status, confirm) {
  if (!status?.modified) return "keep";
  if (confirm("La pièce a des modifications non enregistrées. "
    + "Les enregistrer avant de revenir à l'assemblage ?")) return "save";
  return confirm("Revenir sans les enregistrer ? Elles seront perdues.")
    ? "discard" : null;
}

/** Question avant d'abandonner le document en cours ; null s'il n'y a rien à
 *  perdre. */
export function discardQuestion(status) {
  if (!status?.open) return null;
  if (status.assembly_modified) {
    return "L'assemblage dont vient cette pièce a des modifications non "
      + "enregistrées. Les abandonner ?";
  }
  return status.modified
    ? "Le document en cours a des modifications non enregistrées. Les abandonner ?"
    : null;
}

/** Ce que le retour a trouvé de cassé ; "" si tout va bien. */
export function returnProblems(tree) {
  const out = [];
  if (tree.missing?.length) {
    out.push(t("Pièces introuvables : {names}.",
      { names: [...new Set(tree.missing)].join(", ") }));
  }
  if (tree.broken?.length) {
    out.push(t("Contraintes à revoir, leur face a disparu : {names}.",
      { names: tree.broken.join(", ") }));
  } else if (tree.problem) {
    out.push(tree.problem);
  }
  return out.join(" ");
}

export function installOpenComponent(ctx) {
  const {
    call, say, confirm, panel, renderTree, updateViewport, showTab,
    renderAssemblyTree, showAssemblyMeshes, clearFeatureDims, clearGhost,
    cameraState, applyCameraState, frameView,
  } = ctx;
  const button = document.getElementById("btn-back-asm");
  let assemblyView = null; // la vue de l'assemblage, rendue au retour
  let busy = false;

  const show = (tree) => {
    const label = returnLabel(tree);
    button.hidden = !label;
    button.querySelector("span").textContent = label;
  };
  ctx.treeHooks.push(show);

  async function openComponent(component) {
    if (busy) return;
    busy = true;
    const gen = ++ctx.viewGen;
    try {
      const view = cameraState();
      if (panel.active) panel.close(false);
      const tree = await call("open_component", { component });
      assemblyView = view;
      if (gen !== ctx.viewGen) return;
      // Comme à l'ouverture : les pièces insérées dedans dont le fichier a
      // changé se relisent d'abord.
      const followed = await followInserts(call, tree);
      if (gen !== ctx.viewGen) return;
      renderTree(followed.tree);
      await updateViewport(gen);
      if (gen !== ctx.viewGen) return;
      frameView(null, null);
      showTab("features");
      const inserts = followMessage(followed, t);
      const lost = newTreeProblem(tree, followed.tree);
      say([t("Pièce « {f} » ouverte. L'assemblage attend, avec ses modifications.",
        { f: tree.file ?? tree.body }), inserts.text, lost]
        .filter(Boolean).join(" "), Boolean(inserts.problem || lost));
    } catch (error) {
      say(error.message, true);
    } finally {
      busy = false;
    }
  }

  async function returnToAssembly() {
    if (busy) return;
    if (ctx.sketchMode.active) {
      say("Terminez ou quittez d'abord l'esquisse", true);
      return;
    }
    if (ctx.graphFn?.active) {
      say("Fermez d'abord la fonction graphe (Échap ou Fermer)", true);
      return;
    }
    busy = true;
    const gen = ++ctx.viewGen;
    try {
      if (panel.active) panel.close(false);
      const status = await call("document_status");
      const choice = returnChoice(status, confirm);
      if (!choice) return;
      if (choice === "save") await call("save_part", { path: status.path });
      const tree = await call("return_to_assembly",
        choice === "discard" ? { discard: true } : {});
      if (gen !== ctx.viewGen) return;
      clearGhost();
      clearFeatureDims();
      // Ce que la pièce affichait : axes et repères, compte d'erreurs,
      // bouton de retour. Les outils de l'arbre les relisent.
      for (const hook of ctx.treeHooks) hook({ features: [], bodies: [] });
      ctx.assemblyState = tree;
      renderAssemblyTree(tree);
      const meshes = await call("tessellate_assembly");
      if (gen !== ctx.viewGen) return;
      showAssemblyMeshes(meshes);
      showTab("assembly");
      if (assemblyView) applyCameraState(assemblyView);
      assemblyView = null;
      const problems = returnProblems(tree);
      say(problems || "Assemblage à jour.", Boolean(problems));
    } catch (error) {
      say(error.message, true);
    } finally {
      busy = false;
    }
  }

  button.addEventListener("click", returnToAssembly);
  return { openComponent, returnToAssembly };
}
