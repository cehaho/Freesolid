// Fonctions — déplacer des faces : les décaler, les glisser, les tourner.
// Leurs voisines se prolongent ; utile surtout sur une pièce importée.
//
// Création et réédition ont le même panneau. `state` : les réglages de la
// fonction (`move_face`), vide à la création. Les paramètres de la création
// sont aussi ceux de `set_params`.

import { num } from "../num.js";
import { edgePick } from "./commun.js";
import { draftFacesValues, shellFacesPick } from "./habillage.js";

const AXES = [["X", "Axe X"], ["Y", "Axe Y"], ["Z", "Axe Z"]];

export const MOVE_FACES_MISSING = "Déplacer : cliquez au moins une face";

/** La zone des faces ; `items` : ce qu'elle contient déjà. */
export function moveFaceRow(value = null) {
  return { type: "selection", key: "faces", accepts: ["face"], multiple: true,
           hint: "Cliquez les faces à déplacer — un second clic retire",
           value };
}

export function moveFaceGroups(state = {}) {
  const offset = (v) => (v.mode ?? "offset") === "offset";
  const slide = (v) => v.mode === "translate";
  const rotate = (v) => v.mode === "rotate";
  return [{ label: "Mouvement", rows: [
    { type: "select", key: "mode", value: state.mode ?? "offset",
      options: [["offset", "Décaler"], ["translate", "Glisser"],
                ["rotate", "Tourner"]] },
    { type: "number", key: "distance", label: "Distance",
      value: state.distance ?? 1, unit: "mm", showIf: offset },
    { type: "note", readonly: true, showIf: offset,
      text: "Positive, elle ajoute de la matière ; négative, elle en "
        + "retire (un perçage s'élargit)." },
    ...[["dx", "ΔX"], ["dy", "ΔY"], ["dz", "ΔZ"]].map(([key, label]) => (
      { type: "number", key, label, value: state[key] ?? 0, unit: "mm",
        showIf: slide })),
    { type: "select", key: "dirKind",
      value: Number.isInteger(state.edge) ? "edge" : "axis",
      options: [["axis", "Axe au milieu des faces"], ["edge", "Arête"]],
      showIf: rotate },
    { type: "select", key: "axis", value: state.axis ?? "Z", options: AXES,
      showIf: (v) => rotate(v) && v.dirKind !== "edge" },
    { type: "selection", key: "edge", accepts: ["edges"],
      hint: "Cliquez une arête droite ou circulaire",
      value: edgePick(state),
      reveal: { key: "dirKind", value: "edge" },
      showIf: (v) => rotate(v) && v.dirKind === "edge" },
    { type: "number", key: "angle", label: "Angle",
      value: state.angle ?? 5, unit: "°", showIf: rotate },
    { type: "check", key: "tangent", label: "Avec les faces tangentes",
      value: state.tangent === true },
  ] }];
}

/** Le mouvement → réglages du moteur, ou null. */
export function moveFaceParams(v) {
  const tangent = !!v.tangent;
  if (v.mode === "rotate") {
    const angle = num(v.angle);
    if (!angle) return null;
    if (v.dirKind !== "edge") {
      return { mode: "rotate", angle, axis: v.axis || "Z", tangent };
    }
    const edge = v.edge?.edges?.[0];
    return Number.isInteger(edge)
      ? { mode: "rotate", angle, edge, tangent } : null;
  }
  if (v.mode === "translate") {
    const [dx, dy, dz] = [v.dx, v.dy, v.dz].map((raw) => num(raw) || 0);
    return dx || dy || dz ? { mode: "translate", dx, dy, dz, tangent } : null;
  }
  const distance = num(v.distance);
  return distance ? { mode: "offset", distance, tangent } : null;
}

/** Ce qui manque au mouvement, dit dans le panneau. */
export function moveFaceProblem(v) {
  if (v.mode === "rotate") {
    return v.dirKind === "edge" && !v.edge?.edges?.length
      ? "Cliquez une arête droite ou circulaire" : "Indiquez un angle";
  }
  return v.mode === "translate" ? "Indiquez un déplacement"
    : "Indiquez une distance";
}

/** Réédition : `{}` si rien n'a changé, null si la saisie est incomplète.
 *  Un réglage changé part avec ses voisins. */
export function moveFaceEditValues(v, state) {
  const params = moveFaceParams(v);
  if (!params) return null;
  const same = (a, b) => (typeof a === "number" && typeof b === "number"
    ? Math.abs(a - b) < 1e-9 : a === b);
  return Object.keys(params).every((key) => same(params[key], state[key]))
    ? {} : params;
}

/** La zone d'une réédition : les faces, sur la pièce à son rang. */
export function moveFaceZone(state) {
  return {
    label: "Faces à déplacer",
    row: moveFaceRow(shellFacesPick(state.faces)),
    changed: (v) => draftFacesValues(v.faces, state.faces),
    missing: MOVE_FACES_MISSING,
  };
}

export const FACES = [
  {
    button: "btn-move-face",
    op: "add_move_face",
    icon: "move_face", title: "Déplacer une face",
    dressup: true,
    groups: (ctx) => {
      const first = ctx.selection(["face"]);
      return [
        { label: "Faces à déplacer",
          rows: [moveFaceRow({ kind: "face",
                               items: first?.face != null ? [first] : [] })] },
        ...moveFaceGroups(),
      ];
    },
    note: "Les faces voisines se prolongent. Pour déplacer un perçage, une "
      + "poche ou un bossage, choisissez toutes ses faces.",
    build: (v) => {
      const chosen = draftFacesValues(v.faces, null);
      const params = moveFaceParams(v);
      return chosen && params
        ? { op: "add_move_face", params: { ...chosen, ...params } } : null;
    },
    invalid: (v) => (draftFacesValues(v.faces, null)
      ? moveFaceProblem(v) : { text: MOVE_FACES_MISSING, tone: "guide" }),
    refresh: "part",
  },
];
