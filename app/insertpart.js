// Insérer une pièce dans la pièce : le fichier se choisit d'abord (le
// dialogue d'ouverture), puis ce panneau en donne la position. Hors de
// FEATURES, dont les boutons ouvrent leur panneau sans passer par un
// fichier.

import { BODY_OP_ICONS, insertGroups, insertParams } from "./features/corps.js";

/** Panneau de la pièce du fichier `path`. */
export function insertPartEntry(path) {
  return {
    op: "add_part",
    icon: BODY_OP_ICONS.insert,
    title: "Insérer une pièce",
    note: "Ses corps rejoignent la pièce, qui garde leur géométrie : elle s'ouvre sans l'autre fichier.",
    groups: () => insertGroups({}),
    build: (v) => ({ op: "add_part", params: { path, ...insertParams(v) } }),
    refresh: "part",
  };
}
