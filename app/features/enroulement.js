// Fonctions — enrouler une esquisse ou un texte sur une face cylindrique.
//
// Création et réédition ont le même panneau. `state` : les réglages de la
// fonction (`wrap`), vide à la création. Les paramètres de la création sont
// aussi ceux de `set_params`.

import { num } from "../num.js";
import { resolveProfileSketch } from "./commun.js";

export const WRAP_FACE_MISSING = "Enroulement : cliquez une face cylindrique";

const isText = (v) => v.content === "text";
const isSketch = (v) => !isText(v);

/** La zone de la face ; `face` : son numéro, ou null. */
export function wrapFaceRow(face = null) {
  return { type: "selection", key: "sel", accepts: ["face"],
           hint: "Cliquez une face cylindrique, extérieure ou d'alésage",
           value: Number.isInteger(face) ? { kind: "face", face } : null };
}

/** Le dessin, puis le relief. `sketch` : l'esquisse déjà choisie,
 *  `{ name, label }`, ou null. */
export function wrapGroups(state = {}, sketch = null) {
  return [
    { label: "Dessin", rows: [
      { type: "select", key: "content", value: state.text ? "text" : "sketch",
        options: [["sketch", "Esquisse"], ["text", "Texte"]] },
      { type: "selection", key: "sketch", accepts: ["sketch"],
        hint: "Cliquez une esquisse à contours fermés dans l'arbre",
        value: sketch ? { kind: "sketch", name: sketch.name,
                          label: sketch.label ?? sketch.name } : null,
        reveal: { key: "content", value: "sketch" }, showIf: isSketch },
      { type: "note", readonly: true, showIf: isSketch,
        text: "Le plan de l'esquisse est parallèle à l'axe. Les longueurs "
          + "se gardent le long du tour." },
      { type: "check", key: "flip", label: "De l'autre côté du cylindre",
        value: !!state.flip, showIf: isSketch },
      { type: "text", key: "text", label: "Texte", value: state.text ?? "",
        placeholder: "REF-001", showIf: isText },
      { type: "number", key: "size", label: "Hauteur",
        value: state.size ?? 8, unit: "mm", min: 0.1, showIf: isText },
      { type: "number", key: "angle", label: "Angle autour de l'axe",
        value: state.angle ?? 0, unit: "°", showIf: isText },
      { type: "number", key: "offset", label: "Décalage le long de l'axe",
        value: state.offset ?? 0, unit: "mm", showIf: isText },
      { type: "number", key: "turn", label: "Rotation du texte",
        value: state.turn ?? 0, unit: "°", showIf: isText },
    ] },
    { label: "Matière", rows: [
      { type: "select", key: "kind",
        value: state.emboss === false ? "cut" : "boss",
        options: [["boss", "En relief"], ["cut", "En creux"]] },
      { type: "number", key: "depth", label: "Profondeur",
        value: state.depth ?? 1, unit: "mm", min: 0.01 },
    ] },
  ];
}

/** Tout le panneau → réglages du moteur, ou null. */
export function wrapParams(v) {
  const face = v.sel?.face;
  const depth = num(v.depth);
  if (!Number.isInteger(face) || !(depth > 0)) return null;
  const common = { face, depth, emboss: v.kind !== "cut" };
  if (!isText(v)) {
    return v.sketch?.name
      ? { ...common, sketch: v.sketch.name, flip: !!v.flip } : null;
  }
  const text = String(v.text ?? "").trim();
  const [size, angle, offset, turn] = [v.size, v.angle, v.offset, v.turn]
    .map((raw) => num(raw));
  if (!text || !(size > 0) || [angle, offset, turn].includes(null)) return null;
  return { ...common, text, size, angle, offset, turn };
}

/** Ce qui manque, dit dans le panneau. */
export function wrapProblem(v) {
  if (!Number.isInteger(v.sel?.face)) {
    return { text: WRAP_FACE_MISSING, tone: "guide" };
  }
  if (!isText(v) && !v.sketch?.name) {
    return { text: "Enroulement : cliquez une esquisse", tone: "guide" };
  }
  if (isText(v) && !String(v.text ?? "").trim()) {
    return { text: "Enroulement : tapez un texte", tone: "guide" };
  }
  return "Valeurs invalides";
}

/** Réédition : seulement ce qui change ; null si la saisie est
 *  incomplète. */
export function wrapEditValues(v, state) {
  const params = wrapParams(v);
  if (!params) return null;
  const same = (a, b) => (typeof a === "number" && typeof b === "number"
    ? Math.abs(a - b) < 1e-9 : a === b);
  return Object.fromEntries(Object.entries(params)
    .filter(([key, value]) => !same(value, state[key])));
}

export const ENROULEMENT = [
  {
    button: "btn-wrap",
    op: "add_wrap",
    icon: "wrap", title: "Enroulement",
    dressup: true,
    groups: (ctx) => [
      { label: "Face cylindrique",
        rows: [wrapFaceRow(ctx.selection(["face"])?.face ?? null)] },
      ...(() => {
        const sketch = resolveProfileSketch(ctx);
        // Sans esquisse libre, le panneau s'ouvre sur le texte.
        return wrapGroups({}, sketch).map((group, i) => (i || sketch ? group
          : { ...group, rows: group.rows.map((row) => (row.key === "content"
            ? { ...row, value: "text" } : row)) }));
      })(),
    ],
    build: (v) => {
      const params = wrapParams(v);
      return params && { op: "add_wrap", params };
    },
    invalid: wrapProblem,
    refresh: "part",
  },
];
