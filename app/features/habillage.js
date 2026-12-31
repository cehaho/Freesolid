// Fonctions — habillage : congé, chanfrein (arête, sommet), coque,
// dépouille.

import { t } from "../i18n.js";
import { pickedElements } from "../panel.js";
import { num, plainNumber } from "../num.js";
import {
  dressup,
  measureRow,
  readMeasure,
  sameMeasure,
  storedMeasure,
} from "./commun.js";

export function dressupParams(sel) {
  if (sel.kind !== "edges") return { face: sel.face };
  const faces = sel.faces ?? [];
  return { ...(sel.edges.length ? { edges: sel.edges } : {}),
           ...(faces.length ? { faces } : {}) };
}

const closedRow = (value = false) => ({ type: "check", key: "closed",
  label: "Coque fermée, sans ouverture", value });

/** Coque : faces à ouvrir (une ou plusieurs) ou fermée, épaisseur, sens. */
export function shellBuild(v) {
  const faces = v.closed ? [] : zoneFaces(v.faces);
  const thickness = num(v.thickness);
  const own = shellThicknesses(v);
  if (!(faces.length || v.closed) || !(thickness > 0) || !own) return null;
  return { op: "add_thickness",
           params: { ...(v.closed ? { closed: true } : { faces }),
                     thickness, outward: !!v.outward,
                     ...(own.length ? { thicknesses: own } : {}) } };
}

/** Coque : les faces qui ont leur épaisseur, et cette épaisseur.
 *  `own` : `[{ face, thickness }]`. */
export function shellThicknessGroup(own = []) {
  return {
    label: "Autres épaisseurs",
    // À la réédition, sans la pièce à son rang, il n'y a rien à cliquer.
    showIf: (v) => v.faces !== undefined,
    rows: [
      { type: "selection", key: "thick", accepts: ["face"], multiple: true,
        optional: true,
        hint: "Cliquez ici, puis les faces qui ont une autre épaisseur",
        value: { kind: "face",
                 items: own.map(({ face }) => ({ kind: "face", face })) } },
      { type: "radii", key: "thicks", of: "thick", base: "thickness",
        empty: "Aucune : toutes les parois ont la même",
        common: "Vide : l'épaisseur commune",
        value: Object.fromEntries(own.map(({ face, thickness }) => [
          `f${face}`, String(thickness)])) },
    ],
  };
}

/** Les épaisseurs par face du panneau, telles que le moteur les prend ;
 *  null si l'une d'elles est invalide. Une face ouverte n'en a pas. */
export function shellThicknesses(v) {
  const opened = new Set(v.closed ? [] : zoneFaces(v.faces));
  const out = [];
  for (const { key, id } of pickedElements(v.thick)) {
    const text = String(v.thicks?.[key] ?? "").trim();
    if (!text || opened.has(id)) continue;
    const thickness = plainNumber(text);
    if (!(thickness > 0)) return null;
    out.push({ face: id, thickness });
  }
  return out;
}

/** Coque qu'on réédite : son épaisseur, son sens et les épaisseurs par
 *  face (les faces ouvertes passent par la zone de la réédition). */
export function shellEditGroups(feature) {
  return [{ label: "Paramètres", rows: [
    measureRow("thickness", "Épaisseur",
               feature.shell?.thickness
                 ?? chamferFieldValue(feature.params, "thickness", 2), "mm"),
    { type: "check", key: "outward", label: "Coque vers l'extérieur",
      value: !!feature.shell?.outward },
    // Sans la pièce à son rang, rien à cliquer pour la rouvrir.
    { ...closedRow(!!feature.shell?.closed),
      showIf: (v) => v.faces !== undefined },
  ] }, shellThicknessGroup(feature.shell?.thicknesses)];
}

/** Valeurs `set_params` d'une coque rééditée : `{}` si rien n'a changé,
 *  null si l'épaisseur est invalide. */
export function shellEditValues(v, feature) {
  const stored = feature.shell?.thickness != null
    ? { numeric: feature.shell.thickness }
    : storedMeasure(feature.params, "thickness", 2);
  const thickness = readMeasure(v.thickness, stored,
                                { min: 0, max: Infinity });
  if (thickness == null) return null;
  const values = {};
  if (!sameMeasure(thickness, stored)) values.thickness = thickness;
  if (!!v.outward !== !!feature.shell?.outward) values.outward = !!v.outward;
  if (v.faces === undefined) return values;
  const own = shellThicknesses(v);
  if (!own) return null;
  const text = (list) => JSON.stringify(
    list.map((item) => [item.face, item.thickness]).sort());
  if (text(own) !== text(feature.shell?.thicknesses ?? [])) {
    values.thicknesses = own;
  }
  return values;
}

function expressionText(raw) {
  const text = String(raw ?? "").trim();
  return text.length > 0 && plainNumber(text) == null;
}

const CHAMFER_KINDS = new Set(["egale", "deux", "angle"]);

/** Champs du panneau : le type décide de ce qui est visible. */
export function chamferRows({
  kind = "egale", size = 2, size2 = 2, angle = 45, flip = false,
} = {}) {
  return [
    { type: "select", key: "kind", value: kind, label: "Type de chanfrein",
      options: [["egale", "Distance égale"], ["deux", "Deux distances"],
                ["angle", "Distance et angle"]] },
    measureRow("size", "Distance", size, "mm"),
    measureRow("size2", "Seconde distance", size2, "mm",
      (v) => v.kind === "deux"),
    measureRow("angle", "Angle", angle, "°",
      (v) => v.kind === "angle"),
    { type: "check", key: "flip", label: "Inverser les côtés",
      value: !!flip, showIf: (v) => v.kind === "deux" || v.kind === "angle" },
  ];
}

/** Valeur affichée : l'expression si la cote `key` en a une, sinon le nombre. */
export function chamferFieldValue(params, key, fallback) {
  const found = (params ?? []).find((item) => item.key === key);
  if (found?.expr) return found.expr;
  if (found && found.value != null) return found.value;
  return fallback;
}

/** Zone d'un congé ou d'un chanfrein qu'on réédite : ce qu'il arrondit
 *  (`dressup` de l'arbre : des arêtes ou une face), comme la zone de la
 *  création ; null si l'arbre ne le dit pas. */
export function dressupPick(dressup) {
  const edges = Array.isArray(dressup?.edges) ? dressup.edges : [];
  const faces = Array.isArray(dressup?.faces) ? dressup.faces : [];
  if (edges.length || faces.length) {
    return { kind: "edges", edges: [...edges],
             ...(faces.length ? { faces: [...faces] } : {}) };
  }
  if (Number.isInteger(dressup?.face)) {
    return { kind: "face", face: dressup.face };
  }
  return null;
}

/** Arêtes et faces d'une zone, ou de ce qu'un habillage vise. */
function dressupSets(value) {
  if (value?.kind === "face" && Number.isInteger(value.face)) {
    return { edges: [], faces: [value.face] };
  }
  const faces = value?.faces ?? (Number.isInteger(value?.face)
    ? [value.face] : []);
  return { edges: [...new Set(value?.edges ?? [])], faces: [...new Set(faces)] };
}

/** Valeurs `set_params` de la zone rééditée : `{}` si elle n'a pas
 *  changé, sinon ce qu'elle tient (`{ edges }`, `{ face }` ou
 *  `{ edges, faces }`), null si elle est vide. */
export function dressupPickValues(sel, dressup) {
  if (sel?.kind !== "edges" && sel?.kind !== "face") return null;
  const now = dressupSets(sel);
  if (!now.edges.length && !now.faces.length) return null;
  const before = dressupSets(dressup);
  const same = (a, b) => a.length === b.length
    && a.every((x) => b.includes(x));
  if (same(now.edges, before.edges) && same(now.faces, before.faces)) return {};
  if (!now.faces.length) return { edges: now.edges };
  if (!now.edges.length && now.faces.length === 1) return { face: now.faces[0] };
  return { edges: now.edges, faces: now.faces };
}

/** Zone des faces ouvertes d'une coque qu'on réédite. */
export function shellFacesPick(faces) {
  // Toutes disparues : une zone vide, qui montre son aide.
  if (!faces?.length) return null;
  return { kind: "face",
           items: faces.map((face) => ({ kind: "face", face })) };
}

/** Valeurs `set_params` des ouvertures d'une coque : ses faces, ou
 *  « fermée ». `before` et `was` : ses faces ouvertes, et si elle était
 *  fermée. Null si elle n'a ni l'un ni l'autre. */
export function shellOpeningValues(v, before, was) {
  if (v.closed) return was ? {} : { closed: true };
  return shellFacesValues(v.faces, before);
}

/** Valeurs `set_params` des faces ouvertes : `{}` si elles n'ont pas
 *  changé, `{ faces }` sinon, null si la zone est vide. */
export function shellFacesValues(zone, before) {
  const chosen = [...new Set((zone?.items ?? []).map((item) => item.face)
    .filter((face) => Number.isInteger(face)))];
  if (!chosen.length) return null;
  const kept = new Set(before ?? []);
  const same = chosen.length === kept.size
    && chosen.every((face) => kept.has(face));
  return same ? {} : { faces: chosen };
}

// Comme dans les modeleurs courants : le plan neutre est une face plane
// de la pièce, ou un plan d'origine.
const NEUTRAL_PLANES = [["face", "Face de la pièce"],
                        ["XY", "Plan de dessus"], ["XZ", "Plan de face"],
                        ["YZ", "Plan de droite"]];

/** Les faces d'une zone de plusieurs faces (sans doublon). */
function zoneFaces(zone) {
  return [...new Set((zone?.items ?? []).map((item) => item.face)
    .filter((face) => Number.isInteger(face)))];
}

/** Zone du plan neutre : une face, montrée quand « Face » est choisi. */
function neutralFaceRow(face) {
  return { type: "selection", key: "nface", accepts: ["face"],
           label: "Face neutre",
           hint: "Cliquez la face plane qui garde sa taille",
           showIf: (v) => v.neutral === "face",
           value: Number.isInteger(face) ? { kind: "face", face } : null };
}

/** Groupes de la dépouille : faces à dépouiller, plan neutre, angle et
 *  sens. `draft` : l'état d'une dépouille rééditée (sinon la création,
 *  avec la face déjà cliquée). */
export function draftGroups(draft, { first, angle = 3, faces = true } = {}) {
  const items = draft?.faces?.length
    ? draft.faces.map((face) => ({ kind: "face", face }))
    : (first?.face != null ? [first] : []);
  const neutral = draft
    ? (Number.isInteger(draft.neutral_face) ? "face" : draft.neutral ?? "XY")
    : "face";
  const groups = [];
  if (faces) {
    groups.push({ label: "Faces à dépouiller", rows: [
      { type: "selection", key: "faces", accepts: ["face"], multiple: true,
        hint: "Cliquez les faces à dépouiller — un second clic retire",
        value: { kind: "face", items } }] });
  }
  groups.push({ label: "Plan neutre", rows: [
    { type: "select", key: "neutral", label: "Plan neutre", value: neutral,
      options: NEUTRAL_PLANES },
    neutralFaceRow(draft?.neutral_face),
  ] });
  groups.push({ label: "Angle de dépouille", rows: [
    measureRow("angle", "Angle", angle, "°"),
    { type: "check", key: "reversed", label: "Inverser la direction",
      value: !!draft?.reversed },
  ] });
  return groups;
}

/** Paramètres `add_draft` du panneau, null s'il manque quelque chose. */
export function draftBuild(v) {
  const faces = zoneFaces(v.faces);
  const angle = num(v.angle);
  if (!faces.length || !(angle > 0)) return null;
  const params = { angle };
  if (faces.length === 1) params.face = faces[0];
  else params.faces = faces;
  if (v.neutral === "face") {
    const face = v.nface?.face;
    if (!Number.isInteger(face)) return null;
    params.neutral_face = face;
  } else {
    params.neutral = v.neutral ?? "XY";
  }
  if (v.reversed) params.reversed = true;
  return { op: "add_draft", params };
}

/** Ce qui manque à la dépouille, pour la barre du panneau. */
export function draftProblem(v) {
  if (!zoneFaces(v.faces).length) {
    return { text: t("Dépouille : cliquez au moins une face"),
             tone: "guide" };
  }
  if (v.neutral === "face" && !Number.isInteger(v.nface?.face)) {
    return { text: t("Dépouille : cliquez la face neutre"), tone: "guide" };
  }
  return "Angle invalide";
}

/** Dépouille qu'on réédite : son plan neutre, son angle et son sens (les
 *  faces passent par la zone de la réédition à son rang). */
export function draftEditGroups(feature) {
  return draftGroups(feature.draft ?? {}, {
    angle: chamferFieldValue(feature.params, "angle", 3), faces: false });
}

/** Valeurs `set_params` du plan neutre, de l'angle et du sens : `{}` si
 *  rien n'a changé, null si l'angle ou la face neutre manque. */
export function draftEditValues(v, feature) {
  const draft = feature.draft ?? {};
  const stored = storedMeasure(feature.params, "angle", 3);
  const angle = readMeasure(v.angle, stored, { min: 0, max: 90 });
  if (angle == null) return null;
  const values = {};
  if (!sameMeasure(angle, stored)) values.angle = angle;
  const before = Number.isInteger(draft.neutral_face)
    ? "face" : draft.neutral ?? "XY";
  const neutral = v.neutral ?? before;
  if (neutral === "face") {
    const face = v.nface === undefined ? draft.neutral_face : v.nface?.face;
    if (!Number.isInteger(face)) return null;
    if (face !== draft.neutral_face) values.neutral_face = face;
  } else if (neutral !== before) {
    values.neutral = neutral;
  }
  const reversed = v.reversed ?? !!draft.reversed;
  if (!!reversed !== !!draft.reversed) values.reversed = !!reversed;
  return values;
}

/** Valeurs `set_params` des faces à dépouiller : `{}` si elles n'ont pas
 *  changé, `{ faces }` sinon, null si la zone est vide. */
export function draftFacesValues(zone, before) {
  return shellFacesValues(zone, before);
}

/** Rayon commun, puis un rayon par élément si la case est cochée.
 *  `radii` : `{ e3: "5", "e3-end": "8" }`, les éléments qui ont le leur,
 *  et le rayon de fin d'une arête où il varie. */
export function filletRows(radiusRow, radii = {}) {
  return [
    radiusRow,
    { type: "check", key: "multi", label: "Rayons multiples ou variables",
      value: Object.keys(radii).length > 0 },
    { type: "radii", key: "radii", of: "sel", base: "radius", value: radii,
      showIf: (v) => !!v.multi },
  ];
}

/** Les rayons propres du panneau, tels que le moteur les prend :
 *  `[{ edge | face, radius, radius2? }]` ; null si l'un d'eux est
 *  invalide. Sans début, un rayon variable part du rayon commun. */
export function filletRadii(v) {
  if (!v.multi) return [];
  const out = [];
  for (const { key, kind, id } of pickedElements(v.sel)) {
    const text = String(v.radii?.[key] ?? "").trim();
    const end = String(v.radii?.[`${key}-end`] ?? "").trim();
    if (!text && !end) continue;
    const radius = plainNumber(text || String(v.radius ?? ""));
    if (!(radius > 0)) return null;
    const radius2 = end ? plainNumber(end) : radius;
    if (!(radius2 > 0)) return null;
    out.push({ [kind]: id, radius,
               ...(radius2 !== radius ? { radius2 } : {}) });
  }
  return out;
}

/** Rayon commun affiché : celui du congé, ou de ses cotes. */
function filletStored(feature) {
  return feature.multi_fillet ? { numeric: feature.multi_fillet.radius }
    : storedMeasure(feature.params, "radius", 3);
}

/** Congé qu'on réédite : son rayon, et ceux de ses éléments. */
export function filletEditRows(feature) {
  const spec = feature.multi_fillet;
  const radii = Object.fromEntries((spec?.radii ?? []).flatMap((item) => [
    [`e${item.edge}`, String(item.radius)],
    ...(item.radius2 != null
      ? [[`e${item.edge}-end`, String(item.radius2)]] : []),
  ]));
  return filletRows(measureRow("radius", "Rayon", spec ? spec.radius
    : chamferFieldValue(feature.params, "radius", 3), "mm"), radii);
}

/** Valeurs `set_params` des rayons : `{}` s'ils n'ont pas changé, null si
 *  l'un d'eux est invalide. Sans zone (la pièce n'est pas à son rang), les
 *  rayons par élément restent. */
export function filletEditValues(v, feature) {
  const stored = filletStored(feature);
  const radius = readMeasure(v.radius, stored, { min: 0, max: Infinity });
  if (radius == null) return null;
  const values = sameMeasure(radius, stored) ? {} : { radius };
  if (v.sel == null) return values;
  const radii = filletRadii(v);
  if (radii === null) return null;
  const text = (list) => JSON.stringify(list.map((item) => [
    item.edge ?? null, item.face ?? null, item.radius,
    item.radius2 ?? item.radius]).sort());
  if (text(radii) !== text(feature.multi_fillet?.radii ?? [])) {
    values.radii = radii;
  }
  return values;
}

/** Chanfrein de sommet : une distance égale, ou une par arête. */
export function vertexChamferRows({ distances = [2, 2, 2] } = {}) {
  const same = distances.every((d) => d === distances[0]);
  return [
    { type: "select", key: "vkind", value: same ? "egale" : "trois",
      options: [["egale", "Distance égale"], ["trois", "Une par arête"]] },
    { type: "number", key: "d1", label: "Distance", value: distances[0],
      unit: "mm", min: 0.01 },
    { type: "number", key: "d2", label: "Distance 2", value: distances[1],
      unit: "mm", min: 0.01, showIf: (v) => v.vkind === "trois" },
    { type: "number", key: "d3", label: "Distance 3", value: distances[2],
      unit: "mm", min: 0.01, showIf: (v) => v.vkind === "trois" },
  ];
}

/** Distances du panneau → [d] ou [d1, d2, d3] ; null si l'une est fausse. */
export function vertexChamferDistances(v) {
  const keys = v.vkind === "trois" ? ["d1", "d2", "d3"] : ["d1"];
  const values = keys.map((key) => num(v[key]));
  return values.every((d) => d > 0) ? values : null;
}

/** Zone du coin d'un chanfrein de sommet, à la création comme à la
 *  réédition (`value` : son coin). */
export function vertexChamferRow(value = null) {
  return { type: "selection", key: "pos", accepts: ["vertex"],
           hint: "Cliquez près d'un coin de la pièce",
           ...(value ? { value } : {}) };
}

/** Zone du coin d'un chanfrein de sommet réédité (`point` de l'arbre :
 *  le sommet sur la pièce à son rang). */
export function vertexChamferPick(point) {
  if (!Array.isArray(point) || point.length !== 3) return null;
  const [x, y, z] = point;
  return { kind: "vertex", x, y, z };
}

/** Le coin re-choisi : `{}` si c'est le même, `{ point }` sinon, null si
 *  la zone est vide. */
export function vertexChamferPointValues(sel, point) {
  if (sel?.kind !== "vertex") return null;
  const at = [sel.x, sel.y, sel.z];
  const same = Array.isArray(point)
    && at.every((c, i) => Math.abs(c - point[i]) < 1e-6);
  return same ? {} : { point: at };
}

/** Distances d'un chanfrein de sommet réédité : `{}` si elles n'ont pas
 *  changé, `{ distances }` sinon, null si l'une est fausse. */
export function vertexChamferEditValues(v, chamfer) {
  const distances = vertexChamferDistances(v);
  if (!distances) return null;
  const before = chamfer?.distances ?? [];
  const same = [0, 1, 2].every((i) => Math.abs(
    distances[distances.length === 1 ? 0 : i] - before[i]) < 1e-9);
  return same ? {} : { distances };
}

/** Params `add_chamfer`, ou null si les champs visibles sont invalides. */
export function chamferCreationParams(v) {
  const kind = v.kind || "egale";
  if (!CHAMFER_KINDS.has(kind)) return null;
  const size = plainNumber(v.size);
  if (!(size > 0)) return null;
  const params = { size, chamfer_type: kind };
  if (kind === "deux") {
    const size2 = plainNumber(v.size2);
    if (!(size2 > 0)) return null;
    params.size2 = size2;
    params.flip = !!v.flip;
  } else if (kind === "angle") {
    const angle = plainNumber(v.angle);
    if (!(angle > 0) || !(angle < 90)) return null;
    params.angle = angle;
    params.flip = !!v.flip;
  }
  return params;
}

/** Message français quand la saisie ne peut pas être appliquée. */
export function chamferProblem(v) {
  const kind = v.kind || "egale";
  const size = plainNumber(v.size);
  if (size == null) {
    if (!expressionText(v.size)) return "Distance de chanfrein invalide";
  } else if (!(size > 0)) {
    return "Distance de chanfrein invalide";
  }
  if (kind === "deux") {
    const size2 = plainNumber(v.size2);
    if (size2 == null) {
      if (!expressionText(v.size2)) return "Seconde distance de chanfrein invalide";
    } else if (!(size2 > 0)) {
      return "Seconde distance de chanfrein invalide";
    }
  }
  if (kind === "angle") {
    const angle = plainNumber(v.angle);
    if (angle == null) {
      if (!expressionText(v.angle)) return "Angle de chanfrein invalide";
    } else if (!(angle > 0) || !(angle < 90)) {
      return "Angle de chanfrein invalide";
    }
  }
  return "Valeurs du chanfrein invalides";
}

/**
 * Valeurs `set_params` pour rééditer un chanfrein.
 * `{}` si rien n'a changé, `null` si la saisie est invalide.
 */
export function chamferEditValues(v, chamfer, params) {
  const kind = v.kind || "egale";
  if (!CHAMFER_KINDS.has(kind)) return null;
  const sizeStored = storedMeasure(params, "size", chamfer.size);
  const size = readMeasure(v.size, sizeStored, { min: 0, max: Infinity });
  if (size == null) return null;
  const values = { kind, size };
  const flip = kind === "egale" ? false : !!v.flip;
  let secondSame = true;
  if (kind === "deux") {
    const stored = storedMeasure(params, "size2", chamfer.size2);
    const size2 = readMeasure(v.size2, stored, { min: 0, max: Infinity });
    if (size2 == null) return null;
    values.size2 = size2;
    values.flip = flip;
    secondSame = sameMeasure(size2, stored);
  } else if (kind === "angle") {
    const stored = storedMeasure(params, "angle", chamfer.angle);
    const angle = readMeasure(v.angle, stored, { min: 0, max: 90 });
    if (angle == null) return null;
    values.angle = angle;
    values.flip = flip;
    secondSame = sameMeasure(angle, stored);
  } else {
    values.flip = false;
  }
  const unchanged = kind === chamfer.type
    && flip === !!chamfer.flip
    && sameMeasure(size, sizeStored)
    && secondSame;
  return unchanged ? {} : values;
}

export const HABILLAGE = [
  dressup({
    button: "btn-fillet",
    op: "add_fillet",
    icon: "fillet", title: "Congé",
    selectionLabel: "Éléments à arrondir",
    accepts: ["edges", "face"],
    hint: "Cliquez des arêtes ou des faces (un second clic retire)",
    group: "Paramètres du congé",
    rows: filletRows({ type: "number", key: "radius", label: "Rayon",
                       value: 3, unit: "mm", min: 0.01 }),
    build: (v) => {
      const radius = num(v.radius);
      const radii = filletRadii(v);
      return radius > 0 && radii
        ? { op: "add_fillet",
            params: { ...dressupParams(v.sel), radius,
                      ...(radii.length ? { radii } : {}) } }
        : null;
    },
  }),
  dressup({
    button: "btn-chamfer",
    op: "add_chamfer",
    icon: "chamfer", title: "Chanfrein",
    selectionLabel: "Éléments à chanfreiner",
    accepts: ["edges", "face"],
    hint: "Cliquez des arêtes ou des faces (un second clic retire)",
    group: "Paramètres du chanfrein",
    rows: chamferRows(),
    build: (v) => {
      const params = chamferCreationParams(v);
      return params
        ? { op: "add_chamfer",
            params: { ...dressupParams(v.sel), ...params } }
        : null;
    },
    invalid: (v) => chamferProblem(v),
  }),
  {
    button: "btn-vertex-chamfer",
    op: "add_vertex_chamfer",
    icon: "vertex_chamfer", title: "Chanfrein de sommet",
    groups: () => [
      { label: "Sommet", rows: [vertexChamferRow()] },
      { label: "Distances", rows: vertexChamferRows() },
    ],
    build: (v) => {
      const item = v.pos?.kind === "vertex" ? v.pos : null;
      const distances = vertexChamferDistances(v);
      return item && distances
        ? { op: "add_vertex_chamfer",
            params: { point: [item.x, item.y, item.z], distances } }
        : null;
    },
    invalid: (v) => (v.pos ? "Distance de chanfrein invalide"
      : "Cliquez près d'un coin de la pièce"),
    refresh: "part",
  },
  {
    button: "btn-shell",
    op: "add_thickness",
    icon: "shell", title: "Coque",
    dressup: true,
    groups: (ctx) => {
      const first = ctx.selection(["face"]);
      return [
        { label: "Faces à supprimer",
          showIf: (v) => !v.closed,
          rows: [{ type: "selection", key: "faces", accepts: ["face"],
                   multiple: true,
                   hint: "Cliquez les faces à ouvrir — un second clic retire",
                   value: { kind: "face",
                            items: first?.face != null ? [first] : [] } }] },
        { label: "Paramètres",
          rows: [
            { type: "number", key: "thickness", label: "Épaisseur",
              value: 2, unit: "mm", min: 0.01 },
            { type: "check", key: "outward", label: "Coque vers l'extérieur",
              value: false },
            closedRow(),
          ] },
        shellThicknessGroup(),
      ];
    },
    build: (v) => shellBuild(v),
    invalid: (v) => (v.closed || (v.faces?.items ?? []).length
      ? "Épaisseur invalide"
      : { text: t("Coque : cliquez au moins une face à ouvrir"), tone: "guide" }),
    refresh: "part",
  },
  {
    button: "btn-draft",
    op: "add_draft",
    icon: "draft", title: "Dépouille",
    dressup: true,
    groups: (ctx) => draftGroups(null, { first: ctx.selection(["face"]) }),
    build: (v) => draftBuild(v),
    invalid: (v) => draftProblem(v),
    refresh: "part",
  },
];
