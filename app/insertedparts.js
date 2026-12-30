// Pièces insérées qui suivent leur fichier : à l'ouverture et sur
// « Reconstruire », celles dont le fichier a changé se relisent, comme
// dans les modeleurs courants. Un refus laisse la pièce comme elle était,
// et se dit.

/** Les pièces insérées de l'arbre dont le fichier a changé ou manque. */
export function staleInserts(tree) {
  return [...(tree?.features ?? []), ...(tree?.other_features ?? [])].filter(
    (row) => row.body_op === "insert" && !row.suppressed && !row.rolled_back
      && ["changed", "missing"].includes(row.op_state?.file_state));
}

/** Met à jour ce qui doit l'être. Rend l'arbre à montrer et ce qui s'est
 *  passé : `{ tree, updated, missing, failed }`, des libellés ; `failed`
 *  porte aussi la raison. */
export async function followInserts(call, tree) {
  const out = { tree, updated: [], missing: [], failed: [] };
  if (!staleInserts(tree).length) return out;
  const { parts } = await call("inserted_parts_check");
  for (const part of parts) {
    if (part.state === "missing") {
      out.missing.push(part.file);
    } else if (part.state === "unreadable") {
      out.failed.push({ label: part.label, error: part.error });
    } else {
      try {
        out.tree = await call("update_inserted_part", { feature: part.name });
        out.updated.push(part.label);
      } catch (error) {
        out.failed.push({ label: part.label, error: error.message });
      }
    }
  }
  // Un refus, ou un fichier relu sans différence : l'arbre d'aujourd'hui.
  if (out.failed.length || !out.updated.length) out.tree = await call("get_tree");
  return out;
}

/** Ce qu'il faut en dire : `{ text, problem }`, texte vide si rien. */
export function followMessage({ updated, missing, failed }, t) {
  const parts = [];
  if (updated.length) {
    parts.push(t("Mis à jour d'après leur fichier : {names}.",
      { names: updated.join(", ") }));
  }
  if (missing.length) {
    parts.push(t("Fichiers introuvables, la pièce garde ce qu'elle avait : {names}.",
      { names: missing.join(", ") }));
  }
  for (const { label, error } of failed) {
    parts.push(t("« {name} » n'a pas été mis à jour, la pièce garde ce qu'elle avait : {error}",
      { name: label, error }));
  }
  return { text: parts.join(" "), problem: !!(missing.length || failed.length) };
}

/** L'état du fichier, dit dans la bulle de la ligne et dans son panneau ;
 *  null quand tout va bien. */
export const FILE_STATES = {
  changed: "Son fichier a changé : Reconstruire la met à jour",
  missing: "Son fichier est introuvable, elle garde sa géométrie",
  locked: "Elle ne suit plus son fichier",
};
