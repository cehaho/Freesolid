// Fonctions — aides partagées entre familles : esquisse de profil,
// sélection, panneaux d'habillage, cotes rééditables.

import { t } from "../i18n.js";
import { plainNumber } from "../num.js";
import { axisOfPick, isDatumAxis, pickOfAxis } from "../refpicks.js";

/** Message moteur quand aucune esquisse libre n'est disponible (d'un
 *  seul tenant : c'est aussi la clé de traduction). */
export const NO_SKETCH_AVAILABLE =
  "aucune esquisse disponible — les esquisses existantes sont déjà utilisées par des fonctions, dessinez-en une nouvelle";

/** Esquisses libres (non consommées) dans l'ordre du corps — comme
 *  `_latest_sketch` côté moteur. `taken` : une répétition de corps la suit,
 *  sans la ranger sous elle. */
export function availableSketches(tree) {
  return (tree?.features ?? []).filter(
    (f) => f.type_key === "sketch" && !f.rolled_back && !f.suppressed
      && !f.taken);
}

function latestAvailableSketch(tree) {
  const sketches = availableSketches(tree);
  return sketches.length ? sketches[sketches.length - 1] : null;
}

/** Profil affiché / utilisé : sélection d'arbre sinon dernière libre. */
export function resolveProfileSketch(ctx) {
  if (ctx.selectedSketch?.name) return ctx.selectedSketch;
  return latestAvailableSketch(ctx.lastTree);
}

export function hasSelection(sel) {
  return !!sel && (sel.kind === "edges"
    ? sel.edges.length > 0 || (sel.faces?.length ?? 0) > 0
    : sel.face != null);
}

/** Consigne : rien n'est encore choisi. Ce n'est pas une erreur. */
function clickFirst(title) {
  return {
    text: t("{f} : cliquez d'abord dans la zone graphique", { f: t(title) }),
    tone: "guide",
  };
}

export function dressup({ button, op, icon, title, selectionLabel, group, rows,
                   build, accepts = ["face"], hint, note, noteFn, invalid }) {
  return {
    button, op, icon, title,
    dressup: true,
    note,
    noteFn,
    groups: (ctx) => [
      { label: selectionLabel,
        rows: [{ type: "selection", key: "sel", accepts, hint,
                 edgeSet: accepts.includes("edges"),
                 value: ctx.selection(accepts) }] },
      { label: group, rows },
    ],
    build: (v, ctx) => hasSelection(v.sel) ? build(v, ctx) : null,
    invalid: (v, ctx) => {
      if (!hasSelection(v.sel)) return clickFirst(title);
      if (typeof invalid === "function") return invalid(v, ctx);
      return invalid ?? "Valeur invalide";
    },
    refresh: "part",
  };
}

export function measureRow(key, label, value, unit, showIf) {
  const parsed = plainNumber(value);
  const row = parsed == null
    ? { type: "text", key, label, unit, value: String(value ?? "") }
    : { type: "number", key, label, unit, value: parsed, min: 0.01 };
  if (showIf) row.showIf = showIf;
  return row;
}

export function storedMeasure(params, key, fallback) {
  const found = (params ?? []).find((item) => item.key === key);
  if (found?.expr) return { expr: String(found.expr) };
  if (found && found.value != null) return { numeric: Number(found.value) };
  const parsed = plainNumber(fallback);
  return parsed == null
    ? { expr: String(fallback ?? "") }
    : { numeric: parsed };
}

export function readMeasure(raw, stored, bounds) {
  const text = typeof raw === "string" ? raw.trim() : raw;
  if (stored.expr && String(text ?? "").trim() === stored.expr) return stored.expr;
  const parsed = plainNumber(text);
  if (parsed == null) {
    const expr = String(text ?? "").trim();
    return expr ? expr : null;
  }
  if (!(parsed > bounds.min) || !(parsed < bounds.max)) return null;
  return parsed;
}

export function sameMeasure(value, stored) {
  if (typeof value === "string") return stored.expr === value;
  return stored.numeric != null && Math.abs(value - stored.numeric) < 1e-9;
}

// ---------- zones de corps ----------
// Comme dans les modeleurs courants, une zone ne liste que les corps
// choisis (fondre, creuser, répéter, supprimer) : un clic dans la vue ou
// sur une ligne du dossier en ajoute un ou le retire, la croix d'une
// ligne le retire.

export const BODY_ZONE_HINT = "Cliquez des corps dans la vue ou dans le dossier";

/** Une zone de corps de clé `key` ; `extra` : value, allows, showIf… */
export function bodyZoneRow(key, extra = {}) {
  return { type: "selection", key, accepts: ["body"], multiple: true,
           hint: BODY_ZONE_HINT, ...extra };
}

/** Une zone remplie de ces corps `{ name, label, solid? }`. */
export function bodyZoneValue(bodies) {
  return { kind: "body", items: bodies.map(({ name, label, solid }) => ({
    kind: "body", name, label,
    ...(Number.isInteger(solid) ? { solid } : {}) })) };
}

/** Les noms d'une zone de corps, sans doublon, dans l'ordre des clics. */
export function zoneNames(value) {
  return [...new Set((value?.items ?? []).map((item) => item.name)
    .filter(Boolean))];
}

// ---------- arête droite qui donne une direction ou un axe ----------
// Celle du corps actif se dit par son numéro ; celle d'un autre corps,
// par son numéro et ce corps (`edge_body`, `edge_label`). La même zone
// prend un axe de référence (`axis` : « datum:… », `axis_label`).

/** L'arête ou l'axe de référence d'une fonction rééditée, dans sa zone ;
 *  null sans. */
export function edgePick(state) {
  const axis = pickOfAxis(state?.axis, state?.axis_label);
  if (axis) return axis;
  if (!Number.isInteger(state?.edge)) return null;
  return state.edge_body
    ? { kind: "otheredge", edges: [state.edge], name: state.edge_body,
        label: state.edge_label ?? state.edge_body }
    : { kind: "edges", edges: [state.edge] };
}

/** La zone → paramètres du moteur ; null si elle est vide. */
export function edgeParams(pick) {
  const axis = axisOfPick(pick);
  if (axis) return { axis };
  const edge = pick?.edges?.[0];
  if (!Number.isInteger(edge)) return null;
  return { edge, ...(pick.name ? { edge_body: pick.name } : {}) };
}

/** La face d'une fonction rééditée, dans sa zone ; null sans. Celle d'un
 *  autre corps se dit avec lui (`face_body`, `face_label`). */
export function facePick(state) {
  if (!(state?.face >= 0)) return null;
  return state.face_body
    ? { kind: "otherface", face: state.face, name: state.face_body,
        label: state.face_label ?? state.face_body }
    : { kind: "face", face: state.face };
}

/** La zone → paramètres du moteur ; null si elle est vide. */
export function faceParams(pick) {
  if (!Number.isInteger(pick?.face)) return null;
  return { face: pick.face,
           ...(pick.kind === "otherface" ? { face_body: pick.name } : {}) };
}

/** Le même numéro sur un autre corps est une autre face. */
export const sameFace = (a, b) => (a?.face ?? null) === (b?.face ?? null)
  && (a?.face_body ?? null) === (b?.face_body ?? null);

const datumAxisOf = (state) => (isDatumAxis(state?.axis) ? state.axis : null);

/** Le même numéro sur un autre corps est une autre arête. */
export const sameEdge = (a, b) => (a?.edge ?? null) === (b?.edge ?? null)
  && (a?.edge_body ?? null) === (b?.edge_body ?? null)
  && datumAxisOf(a) === datumAxisOf(b);

/** Les réglages, le corps de l'arête ou de la face sous son nom dans
 *  `tree` (la pièce au rang de la fonction). */
export function edgeAtRank(state, tree) {
  const named = (name) => name
    && (tree?.bodies ?? []).find((item) => item.name === name)?.label;
  const edge = named(state?.edge_body);
  const face = named(state?.face_body);
  return edge || face ? { ...state, ...(edge ? { edge_label: edge } : {}),
                          ...(face ? { face_label: face } : {}) } : state;
}
