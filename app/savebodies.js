// Enregistrer les corps : un fichier par corps à côté de la pièce, et
// l'assemblage qui les remet en place. Hors de FEATURES : rien ne
// s'ajoute à la pièce, qui s'enregistre d'abord.

import { bodyZoneRow, bodyZoneValue, zoneNames } from "./features/commun.js";
import { BODIES_MISSING } from "./features/corps.js";

/** Le panneau : les corps qui se voient, choisis d'avance. `treeOf` :
 *  l'arbre du moment. */
export function saveBodiesPanel(treeOf) {
  const bodies = () => (treeOf()?.bodies ?? []).filter((b) => b.has_solid);
  return {
    icon: "save_bodies",
    title: "Enregistrer les corps",
    note: "Un fichier par corps, à côté de la pièce. Il suit la pièce et reçoit ses propres fonctions. La pièce s'enregistre d'abord.",
    groups: [
      { label: "Corps à enregistrer", rows: [bodyZoneRow("bodies", {
        value: bodyZoneValue(bodies().filter((body) => !body.hidden)),
        allows: (pick) => bodies().some((body) => body.name === pick.name),
      })] },
      { label: "Assemblage", rows: [
        { type: "check", key: "assembly", label: "Créer l'assemblage",
          value: true },
        { type: "check", key: "open", label: "L'ouvrir ensuite",
          value: false, showIf: (v) => !!v.assembly },
      ] },
    ],
    hint: (v) => (saveBodiesParams(v) ? null : BODIES_MISSING),
  };
}

/** Le panneau → réglages du moteur, ou null. */
export function saveBodiesParams(v) {
  const bodies = zoneNames(v.bodies);
  return bodies.length ? { bodies, assembly: !!v.assembly } : null;
}

const fileName = (path) => path.split(/[\\/]/).pop();

/** Ce qui vient d'être écrit ; `tr` : la traduction. */
export function savedBodiesText({ files, assembly }, tr) {
  const names = [...files, ...(assembly ? [assembly] : [])].map(fileName);
  return tr("Écrits à côté de la pièce : {names}.",
    { names: names.join(", ") });
}
