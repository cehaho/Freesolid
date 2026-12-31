// Ce qu'une ligne de l'arbre rouvre au double-clic : le nom de son
// éditeur, ou null quand rien ne s'y réédite. Le double-clic (tree.js)
// et « Modifier » (menus de l'arbre et de la vue) lisent ces deux
// fonctions : le menu ne propose plus ce que le double-clic refuse, ni
// ne cache ce qu'il ouvre.
//
// `has_params` vient du moteur : vrai quand get_params a au moins une
// cote. Absent (ligne d'un plugin, ligne reconstruite à la main), on
// tente get_params, comme avant. Une répétition d'enlèvements sans cote
// (une symétrie) se rouvre pour ses corps creusés, `cut`. Un lissage ou un
// balayage se rouvre sur ses profils (`swept`), avec ses corps fondus ou
// creusés et « Fusionner ».

import { isGraphFeature, isRepeatFeature } from "./graph.js";

const params = (item) => (item.has_params === false && !item.cut
  && !item.fused && typeof item.merged !== "boolean" ? null : "params");

/** Fonction de corps, esquisse, suppression ou réseau de corps. */
export function featureEditor(item) {
  if (!item?.type_key || typeof item.active === "boolean") return null;
  // La répétition qui porte la ligne, si elle a de quoi se rééditer.
  if (item.edits) {
    return item.edits_has_params === false && !item.edits_pattern
      ? null : "edits";
  }
  if (isGraphFeature(item) || isRepeatFeature(item)) return "graph";
  if (item.type_key === "sketch") return "sketch";
  if (item.vertex_chamfer) return "vertex_chamfer";
  if (item.rib) return "rib";
  if (item.sketch_pattern) return "sketch_pattern";
  if (item.table_pattern) return "table_pattern";
  if (item.curve_pattern) return "curve_pattern";
  // Symétrie de corps fusionnée : son plan.
  if (item.body_mirror) return "body_mirror";
  if (item.fill_pattern) return "fill_pattern";
  // Plan, axe, point, repère : ce qui les porte, re-choisi au rang.
  if (item.reference) return "reference";
  if (item.text) return "text";
  if (item.surface_cut) return "surface_cut";
  // Supprimer ou remplacer une face du solide : ses faces, sa surface.
  if (item.delete_face) return "delete_face";
  if (item.replace_face) return "replace_face";
  // Déplacer une face : ses faces, son mouvement.
  if (item.move_face) return "move_face";
  // Congé plein : ses trois faces.
  if (item.full_round) return "full_round";
  // Enroulement : sa face, son dessin, ses cotes.
  if (item.wrap) return "wrap";
  // Combiner : son opération et son corps outil.
  if (item.combine) return "combine";
  if (item.type_key === "chamfer" && item.chamfer) return "chamfer";
  // Congé : ses arêtes se re-choisissent (sinon, son rayon seul).
  if (item.type_key === "fillet" && item.dressup) return "fillet";
  if ((item.type_key === "revolution" || item.type_key === "groove")
      && item.revolution) return "revolution";
  if ((item.type_key === "pad" || item.type_key === "pocket")
      && item.extrude) return "extrude";
  // Lissage : ses profils ; balayage : son profil et sa trajectoire.
  if (item.swept) return item.swept.kind === "loft" ? "loft" : "sweep";
  if (item.type_key === "thickness" && item.shell) return "shell";
  // Dépouille : sa face et son plan neutre (sinon, son angle seul).
  if (item.type_key === "draft" && item.draft) return "draft";
  if (item.type_key === "hole" && item.hole) return "hole";
  if (item.type_key === "remove_bodies") return "remove_bodies";
  // Corps déplacés, mis à l'échelle, fractionnés, pièce insérée.
  if (item.type_key === "body_op") return "body_op";
  // Répétition de fonctions ou de corps : ce qu'elle répète, sa
  // direction, son plan.
  if (item.pattern) return "pattern";
  return params(item);
}

/** Surface ou courbe hors corps. Une surface figée ne se réédite pas. */
export function surfaceEditor(item) {
  if (!item) return null;
  if (isGraphFeature(item) || isRepeatFeature(item)) return "graph";
  if (item.curve) return "curve3d";
  if (item.sketch3d) return "sketch3d";
  const kind = item.surface?.kind;
  if (kind === "extend") return "extend";
  if (kind === "trim") return "trim";
  if (kind === "offset") return "offset";
  // Surface plane, épaississement : ce qu'ils prennent se re-choisit.
  if (kind === "planar") return "planar";
  if (kind === "thicken") return "thicken";
  // Courbes d'intersection et projetées : leurs formes se re-choisissent.
  if (kind === "intersection" || kind === "project") return kind;
  if (kind === "fillet") return "surface_fillet";
  if (kind === "freeform") return item.surface.moves ? "poles" : "freeform";
  if (kind === "flatten") return "flatten";
  // Ce que prennent les surfaces lissée, balayée, à contour, la division,
  // le désajustement et la suppression de faces : re-choisi au rang. Un
  // bouchon tangent (remplissage figé) aussi.
  if (kind === "loft") return "surface_loft";
  if (kind === "sweep") return "surface_sweep";
  if (["ruled", "boundary", "fill", "composite"].includes(kind)) {
    return "contour";
  }
  if (kind === "split") return "split";
  if (kind === "untrim") return "untrim";
  if (kind === "deleteface") return "surface_delete_face";
  // Couture et médiane : des formes figées, recalculées sur leurs sources.
  if (kind === "sew" || kind === "mid") return kind;
  // Hélice 3D : ses cotes, son axe et son sens, comme à la création.
  if (kind === "helix") return "curve_helix";
  if (isFrozen(item)) return null;
  // Radiée : distance et sens, comme à la création.
  if (item.type_key === "surface_radiate") return params(item) && "radiate";
  return params(item);
}

/** Forme figée : calculée une fois, sans cotes. */
export function isFrozen(item) {
  return !!(item?.static || item?.type_key === "shape");
}

/** La ligne `name` est-elle une surface de l'arbre ? */
export function isSurfaceRow(tree, name) {
  return (tree?.surfaces ?? []).some((surface) => surface.name === name);
}
