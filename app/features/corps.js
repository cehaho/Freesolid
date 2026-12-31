// Fonctions — corps entiers : déplacer, tourner ou copier, mettre à
// l'échelle, fractionner, insérer une pièce.
//
// Création et réédition ont le même panneau. `state` : les réglages d'une
// fonction de l'arbre (`op_state`), vide à la création. Les paramètres de
// la création sont aussi ceux de `set_params`.

import { FILE_STATES } from "../insertedparts.js";
import { num } from "../num.js";
import {
  bodyZoneRow, bodyZoneValue, edgeParams, edgePick, faceParams, facePick,
  sameEdge, sameFace, zoneNames,
} from "./commun.js";
import {
  repeatGroups, repeatIcon, repeatProblem, repeatValues,
} from "./repetitions.js";

/** Ligne de l'arbre et panneau, par genre (`body_op`). */
export const BODY_OP_ICONS = {
  move: "move_bodies", scale: "scale_bodies", split: "split_bodies",
  insert: "insert_part",
};

/** L'icône d'une ligne ; une répétition a celle de son genre. */
export const bodyOpIcon = (feature) => BODY_OP_ICONS[feature.body_op]
  ?? repeatIcon(feature.op_state) ?? "body";

const AXES = [["X", "Axe X"], ["Y", "Axe Y"], ["Z", "Axe Z"]];

/** La zone des corps ; un corps vide n'y entre pas. */
export function bodyOpZoneRow(treeOf, bodies = []) {
  return bodyZoneRow("bodies", {
    value: bodyZoneValue(bodies),
    allows: (pick) => (treeOf()?.bodies ?? []).some(
      (body) => body.name === pick.name && body.has_solid === true),
  });
}

function moveGroups(state) {
  const rotate = (v) => v.mode === "rotate";
  const slide = (v) => v.mode !== "rotate";
  const onEdge = Number.isInteger(state.edge);
  return [
    { label: "Mouvement", rows: [
      { type: "select", key: "mode", value: state.mode ?? "translate",
        options: [["translate", "Translation"], ["rotate", "Rotation"]] },
      ...[["dx", "ΔX"], ["dy", "ΔY"], ["dz", "ΔZ"]].map(([key, label]) => (
        { type: "number", key, label, value: state[key] ?? 0, unit: "mm",
          showIf: slide })),
      { type: "select", key: "dirKind", value: onEdge ? "edge" : "axis",
        options: [["axis", "Axe d'origine"], ["edge", "Arête"]],
        showIf: rotate },
      { type: "select", key: "axis", value: state.axis ?? "Z", options: AXES,
        showIf: (v) => rotate(v) && v.dirKind !== "edge" },
      { type: "select", key: "about", value: state.about ?? "centroid",
        label: "Autour de",
        options: [["centroid", "Centre de masse"], ["origin", "Origine"]],
        showIf: (v) => rotate(v) && v.dirKind !== "edge" },
      // L'arête peut être celle d'un autre corps : l'axe d'une charnière.
      { type: "selection", key: "edge", accepts: ["edges", "otheredge"],
        hint: "Cliquez une arête droite",
        value: edgePick(state),
        reveal: { key: "dirKind", value: "edge" },
        showIf: (v) => rotate(v) && v.dirKind === "edge" },
      { type: "number", key: "angle", label: "Angle",
        value: state.angle ?? 90, unit: "°", showIf: rotate },
    ] },
    { label: "Copies", rows: [
      { type: "check", key: "copy", label: "Copier (garder l'original)",
        value: state.copies > 0 },
      { type: "number", key: "copies", label: "Nombre de copies",
        value: state.copies > 0 ? state.copies : 1, min: 1, step: 1,
        showIf: (v) => !!v.copy },
    ] },
  ];
}

/** Déplacement → réglages du moteur, ou null. */
export function moveParams(v) {
  const copies = v.copy ? Number(v.copies) : 0;
  if (!Number.isInteger(copies) || copies < 0 || (v.copy && copies < 1)) {
    return null;
  }
  if (v.mode === "rotate") {
    const angle = num(v.angle);
    if (!angle) return null;
    const spin = { mode: "rotate", angle, copies };
    if (v.dirKind === "edge") {
      const edge = v.edge?.edges?.[0];
      if (!Number.isInteger(edge)) return null;
      return { ...spin, ...edgeParams(v.edge) };
    }
    return { ...spin, axis: v.axis || "Z", about: v.about || "centroid" };
  }
  const [dx, dy, dz] = [v.dx, v.dy, v.dz].map((raw) => num(raw) || 0);
  return dx || dy || dz ? { mode: "translate", dx, dy, dz, copies } : null;
}

function moveProblem(v) {
  if (v.copy && !(Number.isInteger(Number(v.copies)) && v.copies >= 1)) {
    return "Nombre de copies invalide";
  }
  if (v.mode !== "rotate") return "Indiquez un déplacement";
  return v.dirKind === "edge" && !v.edge?.edges?.length
    ? "Cliquez une arête droite" : "Indiquez un angle";
}

function scaleGroups(state) {
  const uneven = state.fx != null;
  return [{ label: "Échelle", rows: [
    { type: "select", key: "about", value: state.about ?? "centroid",
      label: "Autour de",
      options: [["centroid", "Centre de masse"], ["origin", "Origine"]] },
    { type: "check", key: "uniform", label: "Échelle uniforme",
      value: !uneven },
    { type: "number", key: "factor", label: "Facteur",
      value: uneven ? 1 : state.factor ?? 2, min: 0.0001,
      showIf: (v) => !!v.uniform },
    ...[["fx", "Facteur X"], ["fy", "Facteur Y"], ["fz", "Facteur Z"]].map(
      ([key, label]) => (
        { type: "number", key, label, value: state[key] ?? 1, min: 0.0001,
          showIf: (v) => !v.uniform })),
  ] }];
}

/** Mise à l'échelle → réglages du moteur, ou null. */
export function scaleParams(v) {
  const about = v.about || "centroid";
  if (v.uniform) {
    const factor = num(v.factor);
    return factor > 0 && factor !== 1 ? { factor, about } : null;
  }
  const [fx, fy, fz] = [v.fx, v.fy, v.fz].map(num);
  if (![fx, fy, fz].every((f) => f > 0)
      || (fx === 1 && fy === 1 && fz === 1)) return null;
  return { fx, fy, fz, about };
}

const SPLIT_TOOLS = ["face", "otherface", "datum", "surface"];
const SPLIT_HINT = "Cliquez une face, un plan de référence ou une surface";

function splitGroups(state, picked = null) {
  const kind = state.datum ? "datum" : state.surface ? "surface" : null;
  const tool = kind ? { kind, name: state[kind],
                        label: state.tool_label ?? state[kind] }
    : facePick(state) ?? picked;
  return [{ label: "Outil de coupe", rows: [
    { type: "select", key: "plane",
      value: tool ? "pick" : state.plane ?? "YZ",
      options: [["YZ", "Plan de droite"], ["XZ", "Plan de face"],
                ["XY", "Plan de dessus"],
                ["pick", "Face, plan de référence ou surface"]] },
    // La face peut être celle d'un autre corps ; plane ou ronde, elle
    // coupe au-delà de ses bords.
    { type: "selection", key: "tool", accepts: SPLIT_TOOLS,
      value: tool, hint: SPLIT_HINT,
      reveal: { key: "plane", value: "pick" },
      showIf: (v) => v.plane === "pick" },
  ] }];
}

/** Coupe → réglages du moteur, ou null. */
export function splitParams(v) {
  if (v.plane !== "pick") return { plane: v.plane || "YZ" };
  const { kind, name } = v.tool ?? {};
  if (kind === "face" || kind === "otherface") return faceParams(v.tool);
  return name && (kind === "datum" || kind === "surface")
    ? { [kind]: name } : null;
}

export function insertGroups(state) {
  return [{ label: "Position", rows: ["x", "y", "z"].map((axis) => (
    { type: "number", key: axis, label: axis.toUpperCase(),
      value: state[axis] ?? 0, unit: "mm" })) }];
}

/** Position d'une pièce insérée ; un champ vide vaut 0. */
export function insertParams(v) {
  const [x, y, z] = [v.x, v.y, v.z].map((raw) => num(raw) || 0);
  return { x, y, z };
}

const KINDS = {
  move: { groups: moveGroups, params: moveParams, problem: moveProblem },
  scale: { groups: scaleGroups, params: scaleParams,
           problem: () => "Le facteur doit être positif et différent de 1" },
  split: { groups: splitGroups, params: splitParams,
           problem: () => SPLIT_HINT },
  insert: { groups: insertGroups, params: insertParams,
            problem: () => "Valeurs invalides" },
};

/** Ce qui manque, dit dans le panneau ; `state` : à la réédition. */
export const bodyOpProblem = (kind, v, state) => (kind === "repeat"
  ? repeatProblem(v, state) : KINDS[kind].problem(v));

export const BODIES_MISSING = "Choisissez au moins un corps";

/** Groupes de la réédition, hors zone des corps. `chooseFile` : le bouton
 *  qui remplace le fichier d'une pièce insérée. */
export function bodyOpEditGroups(kind, state, { chooseFile } = {}) {
  if (kind === "repeat") return repeatGroups(state);
  const groups = KINDS[kind].groups(state);
  if (kind !== "insert") return groups;
  return [...groups, { label: "Fichier", rows: [
    { type: "note", readonly: true, text: state.file ?? "" },
    ...(FILE_STATES[state.file_state] ? [{ type: "note", readonly: true,
      text: FILE_STATES[state.file_state] }] : []),
    { type: "check", key: "follow", label: "Suivre le fichier",
      value: state.follow !== false },
    { type: "check", key: "reload", label: "Relire le fichier",
      value: false },
    ...(chooseFile ? [{ type: "buttons", items: [
      { label: "Choisir un autre fichier…", onClick: chooseFile }] }] : []),
  ] }];
}

/** Ce qui change : les réglages, seulement s'ils diffèrent ; null si la
 *  saisie est incomplète. Un réglage remplacé part avec ses voisins : le
 *  moteur sait ainsi quel mode est voulu. */
export function bodyOpEditValues(kind, v, state) {
  if (kind === "repeat") return repeatValues(v, state);
  const params = KINDS[kind].params(v);
  if (!params) return null;
  if (kind === "move" && params.edge === undefined
      && Number.isInteger(state.edge) && params.mode === "rotate") {
    return params;   // de l'arête à un axe
  }
  const same = (a, b) => (typeof a === "number" && typeof b === "number"
    ? Math.abs(a - b) < 1e-9 : a === b);
  // Le même numéro sur un autre corps est une autre arête, une autre face.
  const moved = (kind === "move" && params.edge !== undefined
      && !sameEdge(params, state))
    || (kind === "split" && params.face !== undefined
      && !sameFace(params, state));
  const unchanged = !moved
    && Object.keys(params).every((k) => same(params[k], state[k]))
    && !(kind === "scale" && params.factor !== undefined && state.fx != null);
  const follow = kind === "insert" && !!v.follow !== (state.follow !== false);
  return { ...(unchanged ? {} : params),
           ...(follow ? { follow: !!v.follow } : {}),
           ...(v.reload ? { reload: true } : {}) };
}

/** Les corps re-choisis : `{}` si ce sont les mêmes, null si vide. */
export function bodyOpBodiesValues(v, state) {
  const names = zoneNames(v.bodies);
  if (!names.length) return null;
  const known = new Set(state.bodies ?? []);
  return names.length === known.size && names.every((n) => known.has(n))
    ? {} : { bodies: names };
}

/** La zone d'une réédition : ses corps, sous leur nom du dossier. */
export function bodyOpEditZone(treeOf, state) {
  const bodies = treeOf()?.bodies ?? [];
  return bodyOpZoneRow(treeOf, (state.bodies ?? []).map((name) => ({
    name, label: bodies.find((body) => body.name === name)?.label ?? name })));
}

function entry(kind, { button, op, title, label, note }) {
  return {
    button, op, title, note,
    icon: BODY_OP_ICONS[kind],
    groups: (ctx) => [
      { label, rows: [bodyOpZoneRow(() => ctx.lastTree,
        (ctx.lastTree?.bodies ?? []).filter((b) => b.active && b.has_solid))] },
      ...KINDS[kind].groups({}, kind === "split"
        ? ctx.selection?.(SPLIT_TOOLS) : null),
    ],
    build: (v) => {
      const bodies = zoneNames(v.bodies);
      const params = KINDS[kind].params(v);
      return bodies.length && params
        ? { op, params: { bodies, ...params } } : null;
    },
    invalid: (v) => (zoneNames(v.bodies).length
      ? bodyOpProblem(kind, v) : BODIES_MISSING),
    refresh: "part",
  };
}

export const CORPS = [
  entry("move", {
    button: "btn-move-bodies", op: "add_move_bodies",
    title: "Déplacer/Copier des corps", label: "Corps à déplacer",
  }),
  entry("scale", {
    button: "btn-scale-bodies", op: "add_scale_bodies",
    title: "Échelle", label: "Corps à mettre à l'échelle",
  }),
  entry("split", {
    button: "btn-split-bodies", op: "add_split_bodies",
    title: "Fractionner", label: "Corps à fractionner",
    note: "Les deux côtés restent, chacun dans son corps.",
  }),
];
