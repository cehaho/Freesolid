// Fonctions — volumes : bossage, enlèvement, révolutions, perçage,
// lissage, balayage, hélice, gravure ; conditions de fin d'extrusion.

import { t } from "../i18n.js";
import { num, plainNumber } from "../num.js";
import {
  dressup,
  edgeParams,
  edgePick,
  measureRow,
  NO_SKETCH_AVAILABLE,
  readMeasure,
  resolveProfileSketch,
  sameMeasure,
  storedMeasure,
  bodyZoneRow,
  bodyZoneValue,
  zoneNames,
} from "./commun.js";
import { zoneGroup, zoneProblem, zonesOf } from "../sketchzones.js";
import { axisOfPick, isDatumAxis, pickOfAxis } from "../refpicks.js";

/** Perçage : les centres cliqués (sélection « point ») → { face, points }
 *  pour le moteur, null s'il n'y en a pas (la dernière esquisse sert),
 *  { error } s'ils ne sont pas sur une même face. `dims` (un booléen par
 *  centre) quand des coordonnées ont été tapées : elles deviennent des
 *  cotes de l'esquisse de positions. */
export function holePositions(sel) {
  const items = sel?.items ?? [];
  if (!items.length) return null;
  const face = items[0].face;
  if (items.some((i) => !holeSamePlane(items[0], i))) {
    return { error: "Perçage : les positions doivent être sur une même face" };
  }
  const out = { face, points: items.map((i) => [i.x, i.y, i.z]) };
  if (items.some((i) => i.typed)) out.dims = items.map((i) => !!i.typed);
  return out;
}

/** L'arbre a-t-il une esquisse libre (pas encore prise par une
 *  fonction) ? Les esquisses prises se rangent sous leur fonction. */
export function hasFreeSketch(tree) {
  return (tree?.features ?? []).some(
    (f) => f.type_key === "sketch" && !f.suppressed);
}

/** Deux positions d'un perçage se confondent quand le clic tombe dans
 *  le trou : même face, à moins d'un rayon du centre. */
/** Deux positions d'un perçage sont-elles dans le même plan ? Même
 *  face, ou deux faces au même plan (deux embases à la même hauteur) :
 *  comme dans les modeleurs courants, les trous s'y posent ensemble. */
export function holeSamePlane(a, b, tol = 1e-6) {
  if (a.face === b.face) return true;
  const n = vec(a.normal), m = vec(b.normal);
  if (!n || !m) return false;
  const along = n[0] * m[0] + n[1] * m[1] + n[2] * m[2];
  if (Math.abs(along - 1) > tol) return false;
  const gap = n[0] * (b.x - a.x) + n[1] * (b.y - a.y) + n[2] * (b.z - a.z);
  return Math.abs(gap) <= Math.max(tol, 1e-4);
}

function vec(normal) {
  if (!normal) return null;
  return Array.isArray(normal) ? normal : [normal.x, normal.y, normal.z];
}

export function holeSamePosition(a, b, values) {
  if (a.face !== b.face) return false;
  const radius = Math.max((holeDiameter(values) || 0) / 2, 0.5);
  return Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z) <= radius;
}

/** Zone des positions d'un perçage, à la création comme à la réédition :
 *  un clic pose un centre, un clic dans un trou le retire, un clic sur
 *  une autre face repart de cette face. */
export function holePositionsRow(value) {
  return { type: "selection", key: "pos", accepts: ["point"],
           multiple: true, oneFace: true, samePlane: holeSamePlane,
           same: holeSamePosition,
           coords: true,
           hint: "Cliquez les centres des trous sur une face",
           ...(value ? { value } : {}) };
}

/** Zone des positions d'un perçage qu'on réédite (`positions` de
 *  l'arbre : sa face et ses centres), comme les clics de la création. */
export function holePositionsPick(positions) {
  return { kind: "point", items: (positions?.points ?? []).map(
    ([x, y, z], i) => ({ kind: "point", face: positions.face, x, y, z,
                         ...(positions.normal ? { normal: positions.normal } : {}),
                         ...(positions.dims?.[i] ? { typed: true } : {}) })) };
}

/** Valeurs `set_params` des positions : `{}` si elles n'ont pas changé,
 *  `{ positions }` sinon, null si la zone est vide ou mêle des faces. */
export function holePositionValues(sel, before) {
  const chosen = holePositions(sel);
  if (!chosen || chosen.error) return null;
  const close = (a, b) => a.every((c, i) => Math.abs(c - b[i]) < 1e-6);
  const typed = (p, i) => !!p?.dims?.[i];
  const same = chosen.face === before?.face
    && chosen.points.length === (before?.points ?? []).length
    && chosen.points.every((p, i) => before.points.some(
      (q, j) => close(p, q) && typed(chosen, i) === typed(before, j)));
  return same ? {} : { positions: chosen };
}

/** Rangées d'un texte : le texte, sa hauteur, sa profondeur, son
 *  décalage sur la face. `text` : celles d'un texte réédité (`text` de
 *  l'arbre), relief compris. */
export function textRows(text = null) {
  const rows = [
    { type: "text", key: "content", label: "Texte", value: text?.text ?? "",
      placeholder: "REF-001" },
    { type: "number", key: "size", label: "Hauteur", value: text?.size ?? 8,
      unit: "mm", min: 0.1 },
    { type: "number", key: "depth", label: "Profondeur",
      value: text?.depth ?? 1, unit: "mm", min: 0.01 },
    { type: "check", key: "emboss", label: "En relief (bossage)",
      value: !!text?.emboss },
    { type: "number", key: "x", label: "Décalage X", value: text?.x ?? 0,
      unit: "mm" },
    { type: "number", key: "y", label: "Décalage Y", value: text?.y ?? 0,
      unit: "mm" },
  ];
  return rows;
}

/** Valeurs `set_params` d'un texte réédité : seulement ce qui change ;
 *  null si le texte est vide ou une cote invalide. */
export function textEditValues(v, text) {
  const content = String(v.content ?? "").trim();
  const numbers = { size: num(v.size), depth: num(v.depth),
                    x: num(v.x), y: num(v.y) };
  if (!content || !(numbers.size > 0) || !(numbers.depth > 0)
      || numbers.x === null || numbers.y === null) return null;
  const values = {};
  if (content !== String(text.text ?? "").trim()) values.text = content;
  if (!!v.emboss !== !!text.emboss) values.emboss = !!v.emboss;
  for (const [key, value] of Object.entries(numbers)) {
    if (!(Math.abs(value - text[key]) < 1e-9)) values[key] = value;
  }
  return values;
}

/** Libellé d'un contour : son numéro et sa taille. */
export function contourLabel(index, size) {
  const [w, h] = size ?? [0, 0];
  return t("Contour {n} — {w} × {h} mm", {
    n: index + 1, w: plainNumber(w), h: plainNumber(h) });
}

/** Rangées « un contour, une case » pour une esquisse à plusieurs
 *  contours ; `used` : ceux déjà pris (tous si absent). */
export function contourRows(sizes, used = null) {
  return (sizes ?? []).map((size, i) => ({
    type: "check", key: `contour${i}`, label: contourLabel(i, size),
    value: used ? used.includes(i) : true }));
}

/** Leur groupe ; des zones choisies l'emportent sur lui. */
export const contourGroup = (sizes, used = null) => ({
  label: "Contours", rows: contourRows(sizes, used),
  showIf: (v) => !zonesOf(v).length });

/** Contours cochés → liste d'index, `null` si tous (le profil entier),
 *  `[]` si aucun. */
export function checkedContours(v, count) {
  const chosen = [];
  for (let i = 0; i < count; i++) {
    if (v[`contour${i}`] !== false) chosen.push(i);
  }
  return chosen.length === count ? null : chosen;
}

/** Ligne d'arbre de l'esquisse choisie comme profil. */
function profileSketchEntry(ctx) {
  const profile = resolveProfileSketch(ctx);
  if (!profile) return null;
  const stack = [...(ctx.lastTree?.features ?? [])];
  while (stack.length) {
    const item = stack.pop();
    if (item.name === profile.name) return item;
    if (item.children) stack.push(...item.children);
  }
  return null;
}

// Comme dans les modeleurs courants : la nervure s'épaissit de part et
// d'autre du plan de l'esquisse (parallèle) ou de la ligne (normale).
const RIB_DIRECTIONS = [["parallel", "Parallèle à l'esquisse"],
                        ["normal", "Normale à l'esquisse"]];

/** Groupes de la nervure : épaisseur, direction, côté. `rib` : l'état
 *  d'une nervure rééditée. */
export function ribGroups(rib) {
  return [{ label: "Paramètres", rows: [
    { type: "number", key: "thickness", label: "Épaisseur",
      value: rib?.thickness ?? 3, unit: "mm", min: 0.01 },
    { type: "select", key: "direction", label: "Direction",
      value: rib?.direction ?? "parallel", options: RIB_DIRECTIONS },
    { type: "check", key: "flip", label: "Inverser le côté de la matière",
      value: !!rib?.flip },
  ] }];
}

/** Paramètres `add_rib` du panneau, null si l'épaisseur est invalide. */
export function ribBuild(v) {
  const thickness = num(v.thickness);
  if (!(thickness > 0)) return null;
  const params = { thickness, direction: v.direction ?? "parallel" };
  if (v.flip) params.flip = true;
  return { op: "add_rib", params };
}

/** Valeurs `set_params` d'une nervure rééditée : `{}` si rien n'a
 *  changé, null si l'épaisseur est invalide. */
export function ribEditValues(v, rib) {
  const thickness = num(v.thickness ?? rib.thickness);
  if (!(thickness > 0)) return null;
  const values = {};
  if (Math.abs(thickness - rib.thickness) > 1e-9) values.thickness = thickness;
  const direction = v.direction ?? rib.direction;
  if (direction !== rib.direction) values.direction = direction;
  const flip = v.flip ?? rib.flip;
  if (!!flip !== !!rib.flip) values.flip = !!flip;
  return values;
}

/** Un contour coché ne se ferme pas (`open` : leurs numéros). */
function openChosen(v, sketch) {
  const chosen = sketch?.contours
    ? checkedContours(v, sketch.contours.length) : null;
  return (sketch?.open ?? []).some((i) => !chosen || chosen.includes(i));
}

/** Fonctions qui prennent des zones de l'esquisse. */
const ZONE_OPS = ["add_pad", "add_pocket", "add_revolution", "add_groove"];

/** Fonctions à profil d'esquisse : ligne « Profil : … », params.sketch
 *  si présélection, garde si aucune esquisse disponible. */
export function withSketchProfile(entry) {
  const zoned = ZONE_OPS.includes(entry.op);
  const problem = (v, ctx) => (zoned
    ? zoneProblem(v, openChosen(v, profileSketchEntry(ctx))) : null);
  return {
    ...entry,
    sketchProfile: true,
    groups: (ctx) => {
      const profile = resolveProfileSketch(ctx);
      const groups = typeof entry.groups === "function"
        ? entry.groups(ctx) : entry.groups;
      const sizes = profileSketchEntry(ctx)?.contours;
      return [
        { label: "Profil",
          rows: [{ type: "note",
            text: t("Profil : {p}", { p: profile ? profile.label : "—" }) }] },
        ...(sizes?.length > 1
          ? [contourGroup(sizes)] : []),
        ...(profile && zoned ? [zoneGroup(profile.name)] : []),
        ...groups,
      ];
    },
    build: (v, ctx) => {
      const built = entry.build(v, ctx);
      if (!built || problem(v, ctx)) return null;
      if (ctx.selectedSketch?.name) {
        built.params = { ...built.params, sketch: ctx.selectedSketch.name };
      }
      const sizes = profileSketchEntry(ctx)?.contours;
      if (zoned && zonesOf(v).length) {
        built.params = { ...built.params, zones: zonesOf(v) };
      } else if (sizes?.length > 1) {
        const contours = checkedContours(v, sizes.length);
        if (contours && !contours.length) return null;
        if (contours) built.params = { ...built.params, contours };
      }
      return built;
    },
    guard: (ctx) => {
      const blocked = entry.guard?.(ctx);
      if (blocked) return blocked;
      return resolveProfileSketch(ctx) ? null : NO_SKETCH_AVAILABLE;
    },
    invalid: (v, ctx) => {
      if (!resolveProfileSketch(ctx)) return NO_SKETCH_AVAILABLE;
      const zones = problem(v, ctx);
      if (zones) return zones;
      return typeof entry.invalid === "function"
        ? entry.invalid(v, ctx) : (entry.invalid ?? "Valeurs invalides");
    },
  };
}

function lineAxisLabel(line) {
  const key = line.construction
    ? "Ligne de construction {n} ({x1}, {y1}) → ({x2}, {y2})"
    : "Ligne {n} ({x1}, {y1}) → ({x2}, {y2})";
  return t(key, {
    n: line.id + 1,
    x1: line.x1, y1: line.y1, x2: line.x2, y2: line.y2,
  });
}

/** Options d'axe : vertical, lignes (construction d'abord), origine. */
export function revolutionAxisOptions(sketch, current = "vertical") {
  const options = [
    ["vertical", "Axe vertical de l'esquisse"],
    ["horizontal", "Axe horizontal de l'esquisse"],
  ];
  const lines = [...(sketch?.lines ?? [])].sort((a, b) =>
    Number(b.construction) - Number(a.construction) || a.id - b.id);
  for (const line of lines) options.push(["line:" + line.id, lineAxisLabel(line)]);
  options.push(
    ["X", "Axe X de l'origine"],
    ["Y", "Axe Y de l'origine"],
    ["Z", "Axe Z de l'origine"],
    ["edge", "Arête ou axe de référence"],
  );
  if (current && !options.some(([value]) => value === current)) {
    const id = Number(String(current).replace(/^line:/, ""));
    options.push([current, t("Ligne {n} ({x1}, {y1}) → ({x2}, {y2})", {
      n: Number.isFinite(id) ? id + 1 : current,
      x1: "—", y1: "—", x2: "—", y2: "—",
    })]);
  }
  return options;
}

/** Axe proposé à la création : la ligne de construction de l'esquisse
 *  quand elle est seule — comme dans les modeleurs courants, qui prennent
 *  d'office l'unique axe de l'esquisse —, sinon l'axe vertical. */
export function defaultRevolutionAxis(sketch) {
  const axes = (sketch?.lines ?? []).filter((line) => line.construction);
  return axes.length === 1 ? "line:" + axes[0].id : "vertical";
}

/** Rang de l'arête d'un jeton `edge:<n>`, sinon null. */
function edgeOfAxis(axis) {
  const found = /^edge:(\d+)$/.exec(String(axis ?? ""));
  return found ? Number(found[1]) : null;
}

/** Jeton d'axe des valeurs du panneau : `edge:<n>` pour l'arête cliquée,
 *  `datum:<nom>` pour un axe de référence, null si la zone est vide. */
function axisToken(v) {
  if (v.axis !== "edge") return v.axis || "vertical";
  const datum = axisOfPick(v.axisEdge);
  if (datum) return datum;
  const edge = v.axisEdge?.edges?.[0];
  return Number.isInteger(edge) ? "edge:" + edge : null;
}

/** Groupes du panneau révolution / gorge, à la création comme à la
 *  réédition. Comme dans les modeleurs courants : une direction, plan
 *  milieu ou deux directions (`angle2`) ; l'axe peut être une arête
 *  droite de la pièce, cliquée dans la vue. `toFace` : une face de la
 *  pièce peut l'arrêter. `edit` : une réédition ; `thin` : sa paroi
 *  mince, dans les mots du panneau. */
export function revolutionGroups(sketch, {
  angle = 360, axis = "vertical", axisLabel = null, reversed = false, midplane = false,
  angle2 = null, cond = "angle", face = null, thin = null, toFace = true,
  edit = false,
} = {}) {
  const twoWay = angle2 != null && !midplane;
  const edge = edgeOfAxis(axis);
  const pick = edge != null ? { kind: "edges", edges: [edge] }
    : pickOfAxis(axis, axisLabel);
  const choice = pick ? "edge" : axis;
  return [
    { label: "Direction 1", rows: [
      { type: "select", key: "cond",
        value: cond === "face" ? "face"
          : midplane ? "milieu" : twoWay ? "deux" : "one",
        options: [["one", "Une direction"], ["milieu", "Plan milieu"],
                  ["deux", "Deux directions"],
                  ...(toFace ? [["face", "Jusqu'à la face"]] : [])] },
      measureRow("angle", "Angle", angle, "°", (v) => v.cond !== "face"),
      { type: "selection", key: "face", accepts: ["face"],
        label: "Face d'arrivée", hint: "Cliquez la face d'arrivée",
        ...(Number.isInteger(face) ? { value: { kind: "face", face } } : {}),
        showIf: (v) => v.cond === "face" },
      { type: "check", key: "reversed", label: "Inverser la direction",
        value: !!reversed && !midplane,
        showIf: (v) => v.cond !== "milieu" },
    ] },
    // Comme dans les modeleurs courants : le groupe ne paraît qu'avec
    // « Deux directions ».
    { label: "Direction 2", showIf: (v) => v.cond === "deux", rows: [
      measureRow("angle2", "Angle", twoWay ? angle2 : 30, "°",
        (v) => v.cond === "deux"),
    ] },
    { label: "Axe", rows: [
      { type: "select", key: "axis", label: "Axe", value: choice,
        options: revolutionAxisOptions(sketch, choice) },
      // Comme dans les modeleurs courants : cliquer une arête droite de
      // la pièce la prend pour axe, même si la liste est ailleurs.
      { type: "selection", key: "axisEdge", accepts: ["edges", "refaxis"],
        hint: "Cliquez une arête droite ou un axe de référence",
        reveal: { key: "axis", value: "edge" },
        ...(pick ? { value: pick } : {}),
        showIf: (v) => v.axis === "edge" },
    ] },
    thinGroup("revolution", edit ? { thin } : null),
  ];
}

/** Params `add_revolution` / `add_groove`, ou null si une valeur manque
 *  ou ne va pas (`revolutionProblem` dit laquelle). */
export function revolutionCreationParams(v, op) {
  const params = {};
  const angle = plainNumber(v.angle);
  if (v.cond === "face") {
    if (!Number.isInteger(v.face?.face)) return null;
    params.cond = "face";
    params.face = v.face.face;
  } else {
    if (!(angle > 0) || angle > 360) return null;
    params.angle = angle;
  }
  const axis = axisToken(v);
  if (axis == null) return null;
  if (axis !== "vertical") params.axis = axis;
  if (v.cond === "deux") {
    const angle2 = plainNumber(v.angle2);
    if (!(angle2 > 0) || angle + angle2 > 360) return null;
    params.angle2 = angle2;
  }
  if (v.cond === "milieu") params.midplane = true;
  else if (v.reversed) params.reversed = true;
  const thin = thinParams(v, op);
  if (thin === null) return null;
  if (thin) params.thin = thin;
  return { op, params };
}

/** Pourquoi le panneau refuse ses valeurs. */
export function revolutionProblem(v = {}) {
  if (v.axis === "edge" && axisToken(v) == null) {
    return "Cliquez une arête droite ou un axe de référence";
  }
  if (v.cond === "face" && !Number.isInteger(v.face?.face)) {
    return "Cliquez la face d'arrivée";
  }
  if (thinParams(v) === null) return "Épaisseur de paroi invalide";
  const angle = plainNumber(v.angle);
  const angle2 = plainNumber(v.angle2);
  if (v.cond === "deux" && angle > 0 && angle2 > 0 && angle + angle2 > 360) {
    return "Les deux angles dépassent un tour";
  }
  return "Angle de révolution invalide";
}

/**
 * Valeurs `set_params` pour rééditer une révolution ou une gorge.
 * `{}` si rien n'a changé, `null` si l'angle est invalide.
 */
export function revolutionEditValues(v, revolution, params, thin = null) {
  const toFace = v.cond === "face";
  const stored = storedMeasure(params, "angle", revolution.angle);
  const angle = toFace ? stored
    : readMeasure(v.angle, stored, { min: 0, max: 360.0001 });
  if (angle == null) return null;
  const axis = axisToken(v);
  if (axis == null) return null;
  const midplane = v.cond === "milieu";
  const reversed = midplane ? false : !!v.reversed;
  const values = {};
  if (!toFace && !sameMeasure(angle, stored)) values.angle = angle;
  if (axis !== (revolution.axis || "vertical")) values.axis = axis;
  if (!thinEditValues(v, thin, params, values)) return null;
  if (toFace) {
    // La face d'arrivée, cliquée sur la pièce au rang de la fonction ;
    // elle ferme la seconde direction et le plan milieu.
    const face = v.face?.face;
    if (!Number.isInteger(face)) return null;
    if (revolution.cond !== "face") values.cond = "face";
    if (face !== revolution.face) values.face = face;
    if (reversed !== !!revolution.reversed) values.reversed = reversed;
    return values;
  }
  if (revolution.cond === "face") values.cond = "angle";
  // Deux directions : l'angle de la seconde ; 0 la ferme.
  const before = revolution.angle2 ?? null;
  if (v.cond === "deux") {
    const angle2 = plainNumber(v.angle2);
    if (!(angle2 > 0)) return null;
    if (typeof angle === "number" && angle + angle2 > 360) return null;
    if (before == null || Math.abs(angle2 - before) > 1e-9) {
      values.angle2 = angle2;
    }
  } else if (before != null) {
    values.angle2 = 0;
  }
  if (reversed !== !!revolution.reversed || midplane !== !!revolution.midplane) {
    values.reversed = reversed;
    values.midplane = midplane;
  }
  return values;
}

function revolved({ button, op, icon, title, merge = false }) {
  return withSketchProfile({
    button, op, icon, title,
    groups: (ctx) => {
      // L'entrée de l'arbre porte les lignes ; une esquisse cliquée
      // dans l'arbre n'a parfois que son nom.
      const sketch = profileSketchEntry(ctx) ?? resolveProfileSketch(ctx);
      const datum = ctx?.selection?.(["refaxis"]);
      return [...revolutionGroups(sketch,
        { axis: axisOfPick(datum) ?? defaultRevolutionAxis(sketch),
          axisLabel: datum?.label,
          toFace: ctx?.engineInfo?.extrude_start !== false
            && !!activeSolidBody(ctx?.lastTree?.bodies) }),
        ...(merge ? mergeGroups(ctx?.lastTree?.bodies)
          : cutGroups(ctx?.lastTree?.bodies))];
    },
    build: (v, ctx) => {
      const built = revolutionCreationParams(v, op);
      const bodies = ctx?.lastTree?.bodies;
      if (!built || (merge && revolvedMergeProblem(v, bodies))) return null;
      built.params = { ...built.params, ...(merge
        ? mergeParams(v, bodies) : cutParams(v, bodies)) };
      return built;
    },
    invalid: (v, ctx) => (merge
      && revolvedMergeProblem(v, ctx?.lastTree?.bodies))
      || revolutionProblem(v),
    refresh: "part",
  });
}

const NEW_BODY_BY_ANGLE =
  "Nouveau corps : la révolution se donne par son angle";

/** Une face n'arrête une révolution que dans le corps actif. */
const revolvedMergeProblem = (v, bodies) => {
  if (v.cond !== "face") return null;
  return v.merge === false ? NEW_BODY_BY_ANGLE : mergeProblem(v, bodies);
};

/** Ce qui empêche une révolution rééditée de sortir de son corps. */
export function revolvedLeaveProblem(v, feature, tree) {
  return v.cond === "face" && leavesBody(v, feature, tree)
    ? NEW_BODY_BY_ANGLE : null;
}

// ---------- conditions de fin d'extrusion (bossage, enlèvement) ----------
// Direction 1 : borgne, jusqu'au suivant, jusqu'au dernier / à travers
// tout, jusqu'à une face (décalage), plan milieu ; dépouille. Direction 2
// facultative. Le moteur traduit (engine/extrude.py).

const EXTRUDE_CONDITIONS = {
  pad: [["borgne", "Borgne"], ["suivant", "Jusqu'au suivant"],
        ["dernier", "Jusqu'au dernier"], ["sommet", "Jusqu'au sommet"],
        ["face", "Jusqu'à la face"], ["corps", "Jusqu'au corps"],
        ["milieu", "Plan milieu"]],
  // Borgne d'abord, comme dans les modeleurs courants.
  pocket: [["borgne", "Borgne"], ["travers", "À travers tout"],
           ["suivant", "Jusqu'au suivant"], ["sommet", "Jusqu'au sommet"],
           ["face", "Jusqu'à la face"], ["corps", "Jusqu'au corps"],
           ["milieu", "Plan milieu"]],
};

// Ces arrivées et le plan milieu ne valent que pour la direction 1.
const FIRST_SIDE_ONLY = ["sommet", "face", "corps", "milieu"];

/** Groupe « Départ ». `able` : cette version de FreeCAD sait partir
 *  d'ailleurs que de l'esquisse, sinon ces choix sont grisés. */
function startGroup(edit, able) {
  const face = edit?.startFace;
  const corner = edit?.startVertex;
  return {
    label: "Départ",
    rows: [
      { type: "select", key: "start", value: edit?.start ?? "esquisse",
        options: [["esquisse", "Plan de l'esquisse"],
          ["distance", able ? "À une distance de l'esquisse"
            : "À une distance de l'esquisse (FreeCAD 26.3)", !able],
          // Premier volume de son corps : ni face ni sommet d'où partir.
          ...(edit?.alone ? [] : [["face", able ? "Depuis une face"
            : "Depuis une face (FreeCAD 26.3)", !able],
          ["sommet", able ? "Depuis un sommet"
            : "Depuis un sommet (FreeCAD 26.3)", !able]])] },
      { type: "number", key: "startOffset", label: "Distance",
        value: edit?.startOffset || 5, unit: "mm",
        showIf: (v) => v.start === "distance" },
      { type: "selection", key: "startFace", accepts: ["face"],
        label: "Face de départ",
        hint: "Cliquez une face parallèle à l'esquisse",
        ...(Number.isInteger(face)
          ? { value: { kind: "face", face } } : {}),
        showIf: (v) => v.start === "face" },
      { type: "selection", key: "startVertex", accepts: ["vertex"],
        label: "Sommet de départ",
        hint: "Cliquez près d'un coin de la pièce",
        ...(corner ? { value: { kind: "vertex", x: corner[0], y: corner[1],
          z: corner[2] } } : {}),
        showIf: (v) => v.start === "sommet" },
    ],
  };
}

/** Départ pour le moteur : `{}` depuis l'esquisse, null s'il manque la
 *  distance, la face ou le sommet. */
function startParams(v) {
  if (v.start === "distance") {
    const offset = num(v.startOffset);
    return offset === null ? null : { start: "distance", start_offset: offset };
  }
  if (v.start === "face") {
    const face = v.startFace?.face;
    return Number.isInteger(face) ? { start: "face", start_face: face } : null;
  }
  if (v.start === "sommet") {
    const at = v.startVertex;
    return at?.kind === "vertex"
      ? { start: "sommet", start_vertex: [at.x, at.y, at.z] } : null;
  }
  return {};
}

/** Le sommet ou le corps d'arrivée pour le moteur, null s'il manque. */
function arrivalParams(v) {
  if (v.cond === "sommet") {
    const at = v.vertex;
    return at?.kind === "vertex" ? { vertex: [at.x, at.y, at.z] } : null;
  }
  if (v.cond === "corps") {
    return v.toBody?.name ? { to_body: v.toBody.name } : null;
  }
  return {};
}

/** Ce qui manque au départ ou à l'arrivée, sinon null. */
function endsProblem(v) {
  if (startParams(v) === null) {
    return { face: "Départ : cliquez la face de départ",
             sommet: "Départ : cliquez le sommet de départ" }[v.start]
      ?? "Départ : distance invalide";
  }
  if (v.cond === "face" && !Number.isInteger(v.face?.face)) {
    return "Jusqu'à la face : cliquez la face d'arrivée";
  }
  if (arrivalParams(v) === null) {
    return v.cond === "sommet"
      ? "Jusqu'au sommet : cliquez le sommet d'arrivée"
      : "Jusqu'au corps : cliquez le corps d'arrivée";
  }
  return null;
}

// ---------- direction, intérieur gardé ----------

/** Lignes « Direction » : perpendiculaire à l'esquisse, le long d'une arête
 *  droite de la pièce ou d'un axe de référence, ou d'un axe d'origine.
 *  `axis` : celle de la fonction qu'on réédite ; `edges` : la pièce a des
 *  arêtes à suivre. */
function alongRows({ axis = null, axisLabel = null, edges = true } = {}) {
  const pick = axis ? pickOfAxis(axis, axisLabel) ?? edgePick(
    { edge: edgeOfAxis(axis) }) : null;
  const picked = !!axis && (axis.startsWith("edge:") || isDatumAxis(axis));
  return [
    { type: "select", key: "along", label: "Suivre",
      value: picked ? "pick" : axis ?? "normal",
      options: [["normal", "Normale à l'esquisse"],
                ["pick", edges ? "Arête ou axe de référence"
                  : "Axe de référence"],
                ["X", "Axe X de l'origine"], ["Y", "Axe Y de l'origine"],
                ["Z", "Axe Z de l'origine"]] },
    { type: "selection", key: "alongPick",
      accepts: edges ? ["edges", "refaxis"] : ["refaxis"],
      hint: edges ? "Cliquez une arête droite ou un axe de référence"
        : "Cliquez un axe de référence",
      ...(pick ? { value: pick } : {}),
      showIf: (v) => v.along === "pick" },
  ];
}

const MISSING_AXIS = "Direction : cliquez une arête droite ou un axe";
const NEW_BODY_BY_AXIS =
  "Nouveau corps : suivez un axe, pas une arête de la pièce";

/** Le jeton moteur de la direction : null pour la normale de l'esquisse,
 *  undefined s'il manque l'arête ou l'axe. */
export function alongAxis(v) {
  if (!v.along || v.along === "normal") return null;
  if (v.along !== "pick") return v.along;
  const params = edgeParams(v.alongPick);
  return params ? params.axis ?? "edge:" + params.edge : undefined;
}

const alongEdge = (v) => String(alongAxis(v) ?? "").startsWith("edge:");

/** Un enlèvement peut-il garder l'intérieur de son profil ? Pas en paroi
 *  mince, ni jusqu'au suivant ou jusqu'à un corps. */
const canKeepInside = (v) => !v.thin && !["suivant", "corps"].includes(v.cond)
  && !(v.dir2 && v.cond !== "milieu" && v.cond2 === "suivant");
const keepsInside = (v) => !!v.keepInside && canKeepInside(v);

const usesLength = (cond) => cond === "borgne" || cond === "milieu";

/** Décalage moteur : positif avant la face, négatif au-delà. */
const signedOffset = (v) => {
  const size = Math.abs(num(v.offset) ?? 0);
  return v.offsetReversed ? -size : size;
};

/** Groupes du panneau extrusion / enlèvement. `edit` : les valeurs de la
 *  fonction qu'on réédite (`extrudeEditInitial`). La face d'arrivée se
 *  re-choisit sur la pièce à son rang ; la paroi mince revient entière :
 *  elle s'active, se retire, change de type ou d'extrémités. `start` :
 *  FreeCAD sait partir d'ailleurs que de l'esquisse ; `body` : le corps de
 *  la fonction, qui ne peut pas l'arrêter. */
export function extrudeGroups(kind, edit = null, { start = true,
  body = null } = {}) {
  // Extrémités fermées : la cavité veut des profondeurs borgnes.
  const caps = (edit?.thin?.caps ?? 0) > 0;
  // Premier volume de son corps : aucun « jusqu'à » n'a où s'arrêter.
  const blind = caps || !!edit?.alone;
  const conditions = EXTRUDE_CONDITIONS[kind].filter(([c]) => !edit
    || !blind || c === "borgne" || c === "milieu");
  const second = EXTRUDE_CONDITIONS[kind].filter(([c]) =>
    !FIRST_SIDE_ONLY.includes(c) && (!blind || c === "borgne"));
  const depth = (key, value, showIf) => (edit
    ? measureRow(key, "Profondeur", value, "mm", showIf)
    : { type: "number", key, label: "Profondeur", value, unit: "mm",
        min: 0.01, showIf });
  const tapered = !caps;
  const vertex = edit?.vertex;
  return [
    startGroup(edit, start),
    {
      label: "Direction 1",
      rows: [
        { type: "select", key: "cond", value: edit?.cond ?? conditions[0][0],
          options: conditions },
        depth("length", edit?.length ?? 10, (v) => usesLength(v.cond)),
        { type: "selection", key: "face", accepts: ["face"],
          label: "Face d'arrivée", hint: "Cliquez la face d'arrivée",
          ...(Number.isInteger(edit?.face)
            ? { value: { kind: "face", face: edit.face } } : {}),
          showIf: (v) => v.cond === "face" },
        { type: "selection", key: "vertex", accepts: ["vertex"],
          label: "Sommet d'arrivée",
          hint: "Cliquez près d'un coin de la pièce",
          ...(vertex ? { value: { kind: "vertex", x: vertex[0],
            y: vertex[1], z: vertex[2] } } : {}),
          showIf: (v) => v.cond === "sommet" },
        { type: "selection", key: "toBody", accepts: ["body"],
          label: "Corps d'arrivée", hint: "Cliquez un autre corps",
          allows: (pick) => pick.name !== body,
          ...(edit?.toBody
            ? { value: { kind: "body", ...edit.toBody } } : {}),
          showIf: (v) => v.cond === "corps" },
        { type: "number", key: "offset", label: "Décalage",
          value: Math.abs(edit?.offset ?? 0), unit: "mm", min: 0,
          showIf: (v) => v.cond === "face" },
        // Décalage positif : la fonction s'arrête avant la face ;
        // inversé, elle va au-delà — comme dans les modeleurs courants.
        { type: "check", key: "offsetReversed", label: "Inverser le décalage",
          value: (edit?.offset ?? 0) < 0,
          showIf: (v) => v.cond === "face" && (num(v.offset) ?? 0) !== 0 },
        { type: "check", key: "reversed", label: "Inverser la direction",
          value: edit?.reversed ?? false, showIf: (v) => v.cond !== "milieu" },
        // Des extrémités fermées restent perpendiculaires à l'esquisse.
        ...(caps ? [] : alongRows({ axis: edit?.axis,
          axisLabel: edit?.axisLabel, edges: !edit?.alone })),
        ...(kind === "pocket" ? [
          { type: "check", key: "keepInside",
            label: "Garder l'intérieur du profil",
            value: edit?.keepInside ?? false, showIf: canKeepInside },
          // Dans les autres corps traversés, tout y passerait.
          { type: "note", readonly: true,
            text: "Seul le corps actif est creusé, sauf « Corps choisis ».",
            showIf: (v) => keepsInside(v) && v.cutScope === "crossed" },
        ] : []),
        ...(tapered ? [
          { type: "number", key: "taper", label: "Dépouille",
            value: edit?.taper ?? 0, unit: "°" },
          { type: "check", key: "taperOut",
            label: "Dépouille vers l'extérieur",
            value: edit?.taperOut ?? false,
            showIf: (v) => (num(v.taper) ?? 0) !== 0 },
        ] : []),
      ],
    },
    {
      label: "Direction 2",
      rows: [
        { type: "check", key: "dir2", label: "Deuxième direction",
          value: edit?.dir2 ?? false, showIf: (v) => v.cond !== "milieu" },
        { type: "select", key: "cond2", value: edit?.cond2 ?? second[0][0],
          options: second, showIf: (v) => v.dir2 && v.cond !== "milieu" },
        depth("length2", edit?.length2 ?? 10, (v) => v.dir2
          && v.cond !== "milieu" && v.cond2 === "borgne"),
        ...(tapered ? [
          { type: "number", key: "taper2", label: "Dépouille",
            value: edit?.taper2 ?? 0, unit: "°",
            showIf: (v) => v.dir2 && v.cond !== "milieu" }] : []),
      ],
    },
    thinGroup(kind, edit),
  ];
}

/** Groupe « Paroi mince », à la création et à la réédition : rempli de
 *  celle de la fonction (`edit.thin`), cotes pilotées comprises. */
function thinGroup(kind, edit) {
  const thin = edit?.thin ?? null;
  const measure = (key, label, value, showIf) => (edit
    ? measureRow(key, label, value, "mm", showIf)
    : { type: "number", key, label, value, unit: "mm", min: 0.01, showIf });
  return {
    label: "Paroi mince",
    rows: [
      { type: "check", key: "thin", label: "Paroi d'épaisseur constante",
        value: !!thin },
      { type: "select", key: "thinType", value: thin?.type ?? "un",
        options: THIN_TYPES, showIf: (v) => v.thin },
      measure("thinT", "Épaisseur", thin?.thinT ?? 2, (v) => v.thin),
      measure("thinT2", "Épaisseur côté 2", thin?.thinT2 || 2,
              (v) => v.thin && v.thinType === "deux"),
      { type: "check", key: "thinReversed", label: "Inverser le côté",
        value: !!thin?.reversed,
        showIf: (v) => v.thin && v.thinType !== "milieu" },
      ...(kind === "pad" ? [
        { type: "check", key: "thinCaps", label: "Extrémités fermées",
          value: (thin?.caps ?? 0) > 0,
          showIf: (v) => v.thin && capsAllowed(v) },
        measure("thinCapT", "Épaisseur des extrémités", thin?.thinCapT || 1,
                (v) => v.thin && v.thinCaps && capsAllowed(v)),
      ] : []),
    ],
  };
}

/** Valeurs du panneau pour une fonction qu'on réédite : ses conditions
 *  (`feature.extrude`), ses cotes, expressions comprises (`params`), sa
 *  paroi mince (`thin`). */
export function extrudeEditInitial(feature) {
  const state = feature.extrude;
  const value = (key, fallback) => shownValue(feature, key, fallback);
  return {
    cond: state.midplane ? "milieu" : state.cond,
    alone: !!state.alone,
    face: Number.isInteger(state.face) ? state.face : null,
    vertex: state.vertex ?? null,
    toBody: state.to_body ?? null,
    start: state.start ?? "esquisse",
    startOffset: state.start_offset ?? 0,
    startFace: state.start_face ?? null,
    startVertex: state.start_vertex ?? null,
    axis: state.axis ?? null,
    axisLabel: state.axis_label ?? null,
    keepInside: !!state.keep_inside,
    length: value("length", 10),
    offset: state.offset,
    reversed: state.reversed,
    taper: Math.abs(state.taper),
    taperOut: state.taper < 0,
    dir2: !!state.cond2,
    cond2: state.cond2 ?? undefined,
    length2: value("length2", 10),
    taper2: state.taper2,
    thin: thinEditInitial(feature),
  };
}

/** Une cote d'une fonction qu'on réédite : son expression, ou sa valeur. */
function shownValue(feature, key, fallback) {
  const found = (feature.params ?? []).find((p) => p.key === key);
  return found?.expr ?? found?.value ?? fallback;
}

/** La paroi mince d'une fonction qu'on réédite, dans les mots du panneau ;
 *  null sans paroi mince. */
export function thinEditInitial(feature) {
  const thin = feature.thin;
  return thin ? {
    type: thin.type, reversed: thin.reversed, caps: thin.caps,
    thinT: shownValue(feature, "thinT", thin.thickness),
    thinT2: shownValue(feature, "thinT2", thin.thickness2),
    thinCapT: shownValue(feature, "thinCapT", thin.caps),
  } : null;
}

/**
 * Valeurs `set_params` pour rééditer une extrusion ou un enlèvement : ce
 * qui a changé, dans les clés de la création. `{}` si rien n'a changé,
 * `null` si une cote visible est invalide.
 */
export function extrudeEditValues(v, feature) {
  const state = feature.extrude;
  const params = feature.params;
  const values = {};
  const midplane = v.cond === "milieu";
  const cond = midplane ? "borgne" : v.cond;
  const dir2 = !!v.dir2 && !midplane;
  const cond2 = dir2 ? v.cond2 : null;
  const reversed = midplane ? false : !!v.reversed;
  const near = (a, b) => Math.abs(a - b) < 1e-9;
  const taperSize = Math.abs(num(v.taper) ?? 0);
  const taper = v.taperOut ? -taperSize : taperSize;
  const taper2 = dir2 ? (num(v.taper2) ?? 0) : 0;
  if (cond !== state.cond) values.cond = cond;
  if (midplane !== state.midplane) values.midplane = midplane;
  if (reversed !== state.reversed) values.reversed = reversed;
  if (!near(taper, state.taper)) values.taper = taper;
  if (cond2 !== (state.cond2 ?? null)) values.cond2 = cond2;
  if (dir2 && !near(taper2, state.taper2)) values.taper2 = taper2;
  if (cond === "face") {
    // La face d'arrivée, cliquée sur la pièce au rang de la fonction.
    const face = v.face?.face;
    if (!Number.isInteger(face)) return null;
    if (face !== state.face) values.face = face;
    const offset = signedOffset(v);
    if (!near(offset, state.offset)) values.offset = offset;
  }
  if (endsProblem(v)) return null;
  const ends = arrivalParams(v);
  const samePoint = (a, b) => !!b && a.every((c, i) => near(c, b[i]));
  if (ends.vertex && !samePoint(ends.vertex, state.vertex)) {
    values.vertex = ends.vertex;
  }
  if (ends.to_body && ends.to_body !== state.to_body?.name) {
    values.to_body = ends.to_body;
  }
  const start = { start: "esquisse", ...startParams(v) };
  const was = state.start ?? "esquisse";
  if (start.start !== was) Object.assign(values, start);
  else if (was === "distance"
           && !near(start.start_offset, state.start_offset)) {
    values.start_offset = start.start_offset;
  } else if (was === "face" && start.start_face !== state.start_face) {
    values.start_face = start.start_face;
  } else if (was === "sommet"
             && !samePoint(start.start_vertex, state.start_vertex)) {
    values.start_vertex = start.start_vertex;
  }
  // La direction ; une arête disparue (« edge: ») reste tant qu'on n'en
  // choisit pas une autre.
  const axis = alongAxis(v);
  const followed = state.axis ?? null;
  if (axis === undefined) {
    if (followed !== "edge:") return null;
  } else if (axis !== followed) values.axis = axis;
  if (feature.type_key === "pocket"
      && keepsInside(v) !== !!state.keep_inside) {
    values.keep_inside = keepsInside(v);
  }
  const bounds = { min: 0, max: Infinity };
  const measure = (key, fallback, always = false) => {
    const stored = storedMeasure(params, key, fallback);
    const read = readMeasure(v[key], stored, bounds);
    if (read == null) return false;
    if (always || !sameMeasure(read, stored)) values[key] = read;
    return true;
  };
  if (usesLength(v.cond) && !measure("length", 10)) return null;
  // Côté 2 ouvert ici : sa profondeur part, même telle qu'affichée.
  if (cond2 === "borgne"
      && !measure("length2", 10, state.cond2 !== "borgne")) return null;
  return thinEditValues(v, feature.thin, params, values,
    feature.type_key !== "pocket") ? values : null;
}

/** Ajoute à `values` ce qui a changé dans la paroi mince ; faux si une de
 *  ses cotes est invalide. `pad` : une extrusion, qui a des extrémités. */
function thinEditValues(v, thin, params, values, pad = false) {
  const measure = (key, fallback) => {
    const stored = storedMeasure(params, key, fallback);
    const read = readMeasure(v[key], stored, { min: 0, max: Infinity });
    if (read == null) return false;
    if (!sameMeasure(read, stored)) values[key] = read;
    return true;
  };
  const on = !!v.thin;
  const type = v.thinType ?? "un";
  const caps = pad && on && !!v.thinCaps && capsAllowed(v);
  const sameKind = on === !!thin && (!on
    || (type === thin.type && caps === (thin.caps > 0)));
  if (!sameKind) {
    // Activée, retirée, autre type, extrémités : la paroi est refaite.
    if (!on) {
      values.thin = null;
    } else {
      const rebuilt = thinParams(v, pad ? "add_pad" : "add_pocket");
      if (!rebuilt) return false;
      values.thin = rebuilt;
    }
  } else if (thin) {
    if (!measure("thinT", thin.thickness)) return false;
    if (thin.type === "deux" && !measure("thinT2", thin.thickness2)) {
      return false;
    }
    if (thin.caps > 0 && !measure("thinCapT", thin.caps)) return false;
    if (thin.type !== "milieu" && !!v.thinReversed !== !!thin.reversed) {
      values.thinReversed = !!v.thinReversed;
    }
  }
  return true;
}

// ---------- lissage, balayage rééditées ----------
// Le panneau de la création, au rang : les profils (et la trajectoire)
// reviennent dans leurs zones ; le genre (ajout ou enlèvement) reste.

/** Lissage droit, boucle fermée : ceux de `swept` (l'arbre), décochés à
 *  la création. */
export function loftOptionRows(swept = null) {
  return [
    { type: "check", key: "ruled", label: "Lissage droit (réglé)",
      value: !!swept?.ruled },
    { type: "check", key: "closed", label: "Boucle fermée",
      value: !!swept?.closed },
  ];
}

/** Un lissage droit ou en boucle n'a pas d'extrémités à contraindre ; avec
 *  des courbes guides, ce sont elles qui donnent la direction. */
const hasLoftEnds = (v) => !v.ruled && !v.closed && !v.guides?.items?.length;

/** Des guides : ni avec un lissage droit ou en boucle, ni avec une
 *  extrémité contrainte. */
const takesGuides = (v) => !v.ruled && !v.closed
  && (v.start ?? "none") === "none" && (v.end ?? "none") === "none";

/** Courbes guides d'un lissage : des esquisses ou des courbes 3D.
 *  `swept` : celles de l'arbre, à la réédition. */
export function loftGuideGroup(swept = null) {
  const items = (swept?.guides ?? []).map(sweptPick).filter(Boolean);
  return {
    label: "Courbes guides",
    showIf: (v) => takesGuides(v) || !!v.guides?.items?.length,
    rows: [
      { type: "selection", key: "guides", accepts: ["sketch", "surface"],
        multiple: true, optional: true, unordered: true,
        value: items.length ? { kind: items[0].kind, items } : null,
        hint: "Cliquez les esquisses ou les courbes 3D par où passe la " +
              "matière" },
      { type: "note", readonly: true,
        text: "Chaque courbe guide doit toucher tous les profils.",
        showIf: (v) => !!v.guides?.items?.length },
    ],
  };
}

/** Les noms des guides choisies ; [] quand elles ne s'appliquent pas. */
export function loftGuides(v) {
  if (v.ruled || v.closed) return [];
  return (v.guides?.items ?? []).map((item) => item.name).filter(Boolean);
}

/** Contraintes aux extrémités : la matière quitte le premier profil, ou
 *  arrive sur le dernier, perpendiculairement à son plan. `swept` : celles
 *  de l'arbre, à la réédition. */
export function loftEndGroups(swept = null) {
  const row = (key) => ({ type: "select", key, value: swept?.[key] ?? "none",
    options: [["none", "Aucune"], ["normal", "Normale au profil"]] });
  return [
    { label: "Contrainte de début", rows: [row("start")],
      showIf: hasLoftEnds },
    { label: "Contrainte de fin", rows: [row("end")], showIf: hasLoftEnds },
  ];
}

/** `{ start, end }` choisis ; « none » quand ils ne s'appliquent pas. */
export function loftEnds(v) {
  const pick = (key) => (hasLoftEnds(v) ? v[key] : null) ?? "none";
  return { start: pick("start"), end: pick("end") };
}

/** Zone des profils d'un lissage réédité, dans l'ordre du lissage. */
export function loftProfilesPick(swept) {
  return { kind: "sketch", items: (swept?.profiles ?? []).map(
    (p) => ({ kind: "sketch", name: p.name, label: p.label })) };
}

/** `{}` si les profils n'ont changé ni de liste ni d'ordre, `{ profiles }`
 *  sinon, null s'il en reste moins de deux. */
export function loftProfilesValues(zone, swept) {
  const names = (zone?.items ?? []).map((item) => item.name)
    .filter(Boolean);
  if (names.length < 2) return null;
  const before = (swept?.profiles ?? []).map((p) => p.name);
  const same = names.length === before.length
    && names.every((name, i) => name === before[i]);
  return same ? {} : { profiles: names };
}

/** Options d'un lissage réédité : seulement celles qui changent. */
export function loftOptionValues(v, swept) {
  const out = {};
  if (!!v.ruled !== !!swept?.ruled) out.ruled = !!v.ruled;
  if (!!v.closed !== !!swept?.closed) out.closed = !!v.closed;
  for (const [key, value] of Object.entries(loftEnds(v))) {
    if (value !== (swept?.[key] ?? "none")) out[key] = value;
  }
  const guides = loftGuides(v);
  const before = (swept?.guides ?? []).map((guide) => guide.name);
  if (String(guides) !== String(before)) out.guides = guides;
  return out;
}

/** Profil ou trajectoire d'un balayage réédité, pour sa zone : une
 *  esquisse, ou une courbe 3D du dossier des surfaces. */
export function sweptPick(entry) {
  if (!entry?.name) return null;
  return { kind: entry.curve ? "surface" : "sketch", name: entry.name,
           label: entry.label ?? entry.name };
}

/** Un profil rond, sans esquisse ? */
const roundSweep = (v) => v.profileKind === "round";
/** La torsion se règle : un profil dessiné, qui suit la trajectoire. */
const takesTwist = (v) => !roundSweep(v) && v.orientation === "follow";

/** Une cote pour son champ : son équation, sinon sa valeur. */
function sizeField(params, key, fallback) {
  const stored = storedMeasure(params, key, fallback);
  return stored.expr ?? stored.numeric;
}

/** Lignes du profil d'un balayage : une esquisse, ou un rond de tel
 *  diamètre. `swept`, `params` : ceux de l'arbre, à la réédition. */
export function sweepProfileRows(swept = null, params = null) {
  return [
    { type: "select", key: "profileKind",
      value: swept?.diameter == null ? "sketch" : "round",
      options: [["sketch", "Esquisse"], ["round", "Rond, sans esquisse"]] },
    { type: "selection", key: "profile", accepts: ["sketch"],
      hint: "Cliquez l'esquisse du profil dans l'arbre",
      value: sweptPick(swept?.profile), showIf: (v) => !roundSweep(v) },
    measureRow("diameter", "Diamètre",
      sizeField(params, "diameter", swept?.diameter ?? 10), "mm",
      roundSweep),
  ];
}

/** Torsion saisie, en degrés (un nombre ou une équation) : 0 quand elle ne
 *  s'applique pas, null si elle est illisible. */
function sweepTwist(v, params = null) {
  if (!takesTwist(v)) return 0;
  if (v.twist == null || v.twist === "") return 0;
  return readMeasure(v.twist, storedMeasure(params, "twist", 0),
                     { min: -Infinity, max: Infinity });
}

/** Diamètre saisi d'un profil rond, null s'il ne va pas. */
const sweepDiameter = (v, params = null) => readMeasure(
  v.diameter, storedMeasure(params, "diameter", 10), { min: 0, max: Infinity });

/** Options d'un balayage : l'orientation du profil le long de la
 *  trajectoire, sa torsion, sa courbe guide, ses coins vifs. `swept` : ceux de l'arbre,
 *  à la réédition ; un réglage que la création n'offre pas (balayage
 *  d'avant, fichier fait ailleurs) y a sa ligne, pour rester tel quel. */
export function sweepOptionGroups(swept = null, params = null) {
  const orientation = swept ? swept.orientation ?? "file" : "follow";
  const corner = swept?.corner ?? "miter";
  const twist = measureRow("twist", "Torsion",
    sizeField(params, "twist", swept?.twist ?? 0), "°", takesTwist);
  delete twist.min;   // l'autre sens
  return [{ label: "Orientation du profil", showIf: (v) => !roundSweep(v),
            rows: [
    { type: "select", key: "orientation", value: orientation,
      options: [["follow", "Suivre la trajectoire"],
                ["fixed", "Garder la normale constante"],
                ["curvature", "Suivre la courbure (hélice)"],
                ["guide", "Suivre une courbe guide"],
                ...(orientation === "file"
                  ? [["file", "Celle du fichier"]] : [])] },
    twist,
    { type: "selection", key: "guide", accepts: ["sketch", "surface"],
      hint: "Cliquez la courbe guide : une esquisse ou une courbe 3D",
      value: sweptPick(swept?.guide),
      showIf: (v) => v.orientation === "guide" },
    { type: "note", readonly: true,
      text: "La courbe guide fait tourner le profil sans changer sa " +
            "taille. Elle doit dépasser la trajectoire aux deux bouts.",
      showIf: (v) => v.orientation === "guide" },
  ] }, { label: "Coins vifs", rows: [
    { type: "select", key: "corner", value: corner,
      options: [["miter", "En onglet"], ["round", "Arrondis"],
                ...(corner === "none" ? [["none", "Sans traitement"]] : [])] },
  ] }];
}

/** Ce qui manque à un balayage, ou null. */
export function sweepProblem(v, params = null) {
  const profile = v.profile?.name;
  const spine = v.spine?.name;
  if (roundSweep(v)) {
    if (!spine) return "Balayage : choisissez la trajectoire";
    return sweepDiameter(v, params) == null
      ? "Balayage : diamètre positif attendu" : null;
  }
  if (!profile || !spine || profile === spine) {
    return "Balayage : un profil puis une trajectoire (différents)";
  }
  if (sweepTwist(v, params) == null) return "Balayage : torsion invalide";
  const guide = v.guide?.name;
  if (v.orientation === "guide"
      && (!guide || guide === profile || guide === spine)) {
    return "Balayage : une courbe guide, autre que le profil et la trajectoire";
  }
  return null;
}

/** Balayage réédité : son profil, sa trajectoire et ses options, seulement
 *  ce qui change ; null s'il en manque un, ou si c'est le même. */
export function sweepEditValues(v, swept, params = null) {
  if (sweepProblem(v, params)) return null;
  const spine = v.spine.name;
  const out = {};
  const twist = sweepTwist(v, params);
  if (swept?.twist != null ? !twist
      || !sameMeasure(twist, storedMeasure(params, "twist", swept.twist))
    : twist) out.twist = twist;
  if (roundSweep(v)) {
    // Un rond n'a pas d'orientation à régler : il suit la trajectoire.
    if (swept?.diameter == null && swept?.orientation !== "follow") {
      out.orientation = "follow";
    }
    if (v.corner && v.corner !== swept?.corner) out.corner = v.corner;
    const diameter = sweepDiameter(v, params);
    if (swept?.diameter == null || !sameMeasure(
      diameter, storedMeasure(params, "diameter", swept.diameter))) {
      out.diameter = diameter;
    }
    if (spine !== swept?.spine?.name) out.spine = spine;
    return out;
  }
  const profile = v.profile.name;
  for (const key of ["orientation", "corner"]) {
    if (v[key] && v[key] !== "file" && v[key] !== swept?.[key]) {
      out[key] = v[key];
    }
  }
  if (v.orientation === "guide" && v.guide.name !== swept?.guide?.name) {
    out.guide = v.guide.name;
  }
  if (profile !== swept?.profile?.name) out.profile = profile;
  if (spine !== swept?.spine?.name) out.spine = spine;
  return out;
}

// Extrémités fermées (extrusion, profil fermé) : profondeurs borgnes et
// sans dépouille — la cavité se règle sur elles.
const capsAllowed = (v) => usesLength(v.cond) && !(num(v.taper) ?? 0)
  && alongAxis(v) === null
  && !(v.dir2 && v.cond !== "milieu"
       && (v.cond2 !== "borgne" || (num(v.taper2) ?? 0)));

// Paroi mince : vers l'extérieur d'un profil fermé (à droite du tracé
// d'un profil ouvert) ; « Inverser le côté » passe de l'autre côté.
const THIN_TYPES = [["un", "Un côté"], ["milieu", "Plan milieu"],
                    ["deux", "Deux côtés"]];

/** Paroi mince pour le moteur, ``undefined`` sans, ``null`` si invalide. */
function thinParams(v, op) {
  if (!v.thin) return undefined;
  const thickness = Math.abs(num(v.thinT) ?? 0);
  if (!thickness) return null;
  const type = v.thinType ?? "un";
  const thin = { type, thickness, reversed: type !== "milieu" && !!v.thinReversed };
  if (type === "deux") {
    const thickness2 = Math.abs(num(v.thinT2) ?? 0);
    if (!thickness2) return null;
    thin.thickness2 = thickness2;
  }
  if (op === "add_pad" && v.thinCaps && capsAllowed(v)) {
    const caps = Math.abs(num(v.thinCapT) ?? 0);
    if (!caps) return null;
    thin.caps = caps;
  }
  return thin;
}

/** Paramètres moteur, ou null si la saisie est incomplète. */
export function extrudeBuild(op, v) {
  const params = { reversed: !!v.reversed };
  const midplane = v.cond === "milieu";
  params.cond = midplane ? "borgne" : v.cond;
  if (midplane) params.midplane = true;
  if (usesLength(v.cond)) {
    const length = Math.abs(num(v.length) ?? 0);
    if (!length) return null;
    params.length = length;
  }
  if (v.cond === "face") {
    if (v.face?.face == null) return null;
    params.face = v.face.face;
    params.offset = signedOffset(v);
  }
  if (endsProblem(v)) return null;
  Object.assign(params, arrivalParams(v), startParams(v));
  const axis = alongAxis(v);
  if (axis === undefined) return null;
  if (axis) params.axis = axis;
  if (op === "add_pocket" && keepsInside(v)) params.keep_inside = true;
  const taper = Math.abs(num(v.taper) ?? 0);
  if (taper) params.taper = v.taperOut ? -taper : taper;
  if (v.dir2 && !midplane) {
    params.cond2 = v.cond2;
    if (v.cond2 === "borgne") {
      const length2 = Math.abs(num(v.length2) ?? 0);
      if (!length2) return null;
      params.length2 = length2;
    }
    const taper2 = num(v.taper2) ?? 0;
    if (taper2) params.taper2 = taper2;
  }
  const thin = thinParams(v, op);
  if (thin === null) return null;
  if (thin) params.thin = thin;
  return { op, params };
}

// ---------- perçage ----------

/** Cotes d'un perçage à l'ouverture du panneau : celles de la création. */
const HOLE_DEFAULTS = { diameter: 6, depth: 15, cutDiameter: 11, cutDepth: 3,
                        cutAngle: 90, threadDepth: 12 };

/** Tailles normalisées (filetage métrique à pas gros). Leurs cotes sont
 *  dans le moteur : le panneau n'envoie que la taille. */
export const HOLE_SIZES = [
  "M1.6", "M2", "M2.5", "M3", "M4", "M5", "M6", "M8", "M10", "M12", "M14",
  "M16", "M18", "M20", "M22", "M24", "M27", "M30", "M33", "M36",
];

/** Pas fins usuels, à la suite du pas gros de leur diamètre. */
const FINE_SIZES = {
  M3: ["M3x0.35"], M4: ["M4x0.5"], M5: ["M5x0.5"], M6: ["M6x0.75"],
  M8: ["M8x1"], M10: ["M10x1.25", "M10x1"], M12: ["M12x1.5", "M12x1.25"],
  M14: ["M14x1.5"], M16: ["M16x1.5"], M18: ["M18x1.5"],
  M20: ["M20x2", "M20x1.5"], M22: ["M22x1.5"], M24: ["M24x2", "M24x1.5"],
  M27: ["M27x2"], M30: ["M30x2", "M30x1.5"], M33: ["M33x2"],
  M36: ["M36x3", "M36x1.5"],
};

/** Tailles d'un trou taraudé : chaque diamètre, puis ses pas fins. */
export const THREAD_SIZES = HOLE_SIZES.flatMap(
  (size) => [size, ...(FINE_SIZES[size] ?? [])]);

/** « M8x1 » → « M8 » : le pas ne compte pas pour un jeu de passage. */
const withoutPitch = (size) => String(size ?? "").split("x")[0];

/** Une norme donne-t-elle le diamètre du perçage ? */
const normed = (v) => v?.std === "passage" || v?.std === "taraude";
/** La tête a-t-elle des cotes saisies ? */
const ownHead = (v) => v.cut !== "none" && (!normed(v) || !!v.headCustom);
/** Le filetage a-t-il sa propre profondeur ? */
const ownThread = (v) => v.std === "taraude" && v.cond === "borgne";

/** Diamètre saisi, ou diamètre nominal d'une taille (« M6 » : 6). */
function holeDiameter(v) {
  return normed(v) ? Number(withoutPitch(v.size).slice(1)) || null
    : num(v?.diameter);
}

/** Pourquoi le panneau refuse les cotes d'un perçage. */
export function holeProblem(v) {
  const thread = num(v.threadDepth);
  return ownThread(v) && thread > num(v.depth)
    ? "Le filetage dépasse la profondeur du trou"
    : "Valeurs du perçage invalides";
}

/** Type et condition de fin d'un perçage, à la création comme à la
 *  réédition (`edit` : `holeEditInitial`). */
export function holeGroups(edit = null) {
  const v0 = edit ?? { cut: "none", cond: "travers", std: "libre", size: "M6",
                       fit: "normal", headCustom: false, ...HOLE_DEFAULTS };
  const measure = (key, label, unit, min, showIf) => {
    const row = edit ? measureRow(key, label, v0[key], unit)
      : { type: "number", key, label, value: v0[key], unit, min };
    if (showIf) row.showIf = showIf;
    return row;
  };
  // Une taille que la liste n'a pas (fichier d'ailleurs) reste choisie.
  const options = (size, list) => (list.includes(size) ? list
    : [size, ...list]).map((name) => [name, name.replace("x", "×")]);
  return [
    {
      label: "Type de perçage",
      rows: [
        { type: "select", key: "cut", value: v0.cut,
          options: [["none", "Perçage"], ["lamage", "Lamage"],
                    ["fraisage", "Fraisage"]] },
        { type: "select", key: "std", label: "Spécification", value: v0.std,
          options: [["libre", "Diamètre libre"],
                    ["passage", "Jeu de passage"],
                    ["taraude", "Trou taraudé"]] },
        // Une seule des deux rangées se voit : les pas fins ne servent
        // qu'au filetage.
        { type: "select", key: "size", label: "Taille", value: v0.size,
          options: options(withoutPitch(v0.size), HOLE_SIZES),
          adopt: withoutPitch, showIf: (v) => v.std === "passage" },
        { type: "select", key: "size", label: "Taille", value: v0.size,
          options: options(v0.size, THREAD_SIZES),
          showIf: (v) => v.std === "taraude" },
        { type: "select", key: "fit", label: "Ajustement", value: v0.fit,
          options: [["etroit", "Étroit"], ["normal", "Normal"],
                    ["large", "Large"]],
          showIf: (v) => v.std === "passage" },
        measure("diameter", "Diamètre", "mm", 0.01, (v) => !normed(v)),
        { type: "check", key: "headCustom",
          label: "Cotes de tête personnalisées", value: v0.headCustom,
          showIf: (v) => normed(v) && v.cut !== "none" },
        measure("cutDiameter", "Ø de tête", "mm", 0.01, ownHead),
        measure("cutDepth", "Prof. lamage", "mm", 0.01,
                (v) => v.cut === "lamage" && ownHead(v)),
        measure("cutAngle", "Angle", "°", 1,
                (v) => v.cut === "fraisage" && ownHead(v)),
      ],
    },
    {
      label: "Condition de fin",
      rows: [
        { type: "select", key: "cond", value: v0.cond,
          options: [["travers", "À travers tout"],
                    ["borgne", "Borgne"]] },
        measure("depth", "Profondeur", "mm", 0.01,
                (v) => v.cond === "borgne"),
        measure("threadDepth", "Prof. filetage", "mm", 0.01, ownThread),
      ],
    },
  ];
}

/** Paramètres `add_hole` du type, de la norme et de la fin ; null si une
 *  cote visible est invalide. */
export function holeParams(v) {
  const diameter = holeDiameter(v);
  if (!(diameter > 0)) return null;
  const params = { diameter, cut: v.cut };
  if (normed(v)) {
    params.size = v.std === "taraude" ? v.size : withoutPitch(v.size);
    params.tapped = v.std === "taraude";
    if (!params.tapped) params.fit = v.fit;
  }
  if (v.cond === "borgne") {
    const depth = num(v.depth);
    if (!(depth > 0)) return null;
    params.depth = depth;
    if (ownThread(v)) {
      const thread = num(v.threadDepth);
      if (!(thread > 0) || thread > depth) return null;
      params.thread_depth = thread;
    }
  } else {
    params.through = true;
  }
  if (ownHead(v)) {
    const cutDiameter = num(v.cutDiameter);
    if (!(cutDiameter > diameter)) return null; // le lamage englobe le trou
    params.cut_diameter = cutDiameter;
    if (v.cut === "lamage") {
      const cutDepth = num(v.cutDepth);
      if (!(cutDepth > 0)) return null;
      params.cut_depth = cutDepth;
    } else {
      const cutAngle = num(v.cutAngle);
      if (cutAngle > 0) params.cut_angle = cutAngle;
    }
  }
  return params;
}

/** Valeurs du panneau pour un perçage qu'on réédite : son type, sa norme
 *  et sa condition (`feature.hole`), ses cotes (expressions comprises) ;
 *  une cote que son type ne prend pas reprend celle de la création. */
export function holeEditInitial(feature) {
  const hole = feature.hole;
  const initial = { cut: hole.cut, cond: hole.cond,
                    std: hole.std ?? "libre", size: hole.size ?? "M6",
                    fit: hole.fit ?? "normal",
                    headCustom: normed(hole) && !!hole.headCustom };
  for (const [key, fallback] of Object.entries(HOLE_DEFAULTS)) {
    const found = (feature.params ?? []).find((p) => p.key === key);
    initial[key] = found?.expr ?? found?.value ?? hole[key] ?? fallback;
  }
  return initial;
}

/**
 * Valeurs `set_params` d'un perçage réédité : `{}` si rien n'a changé,
 * null si une cote visible est invalide. FreeCAD remet les cotes de tête
 * à ses valeurs quand le type change : elles repartent alors toutes. Une
 * cote qui apparaît (la norme la donnait, ou le type ne la prenait pas)
 * part aussi.
 */
export function holeEditValues(v, feature) {
  const hole = feature.hole;
  const initial = holeEditInitial(feature);
  const values = {};
  const retyped = v.cut !== hole.cut;
  if (retyped) values.cut = v.cut;
  if (v.cond !== hole.cond) values.cond = v.cond;
  const respec = v.std !== initial.std;
  if (respec) values.std = v.std;
  if (normed(v)) {
    const size = v.std === "taraude" ? v.size : withoutPitch(v.size);
    if (respec || size !== initial.size) values.size = size;
    if (v.std === "passage" && (respec || v.fit !== initial.fit)) {
      values.fit = v.fit;
    }
    if (v.cut !== "none" && (respec || retyped
                             || !!v.headCustom !== initial.headCustom)) {
      values.headCustom = !!v.headCustom;
    }
  }
  const measure = (key, always = false) => {
    const stored = storedMeasure(feature.params, key, initial[key]);
    const read = readMeasure(v[key], stored, { min: 0, max: Infinity });
    if (read != null && (always || !sameMeasure(read, stored))) {
      values[key] = read;
    }
    return read;
  };
  const diameter = normed(v) ? holeDiameter(v) : measure("diameter", respec);
  if (diameter == null) return null;
  if (v.cond === "borgne") {
    const depth = measure("depth", hole.cond !== "borgne");
    if (depth == null) return null;
    if (ownThread(v)) {
      const thread = measure("threadDepth", !ownThread(initial));
      if (thread == null) return null;
      if (typeof thread === "number" && typeof depth === "number"
          && thread > depth) return null;
    }
  }
  if (ownHead(v)) {
    const fresh = retyped || respec || !ownHead(initial);
    const head = measure("cutDiameter", fresh);
    if (head == null) return null;
    // Le lamage englobe le trou — vérifié quand l'un des deux change.
    const resized = "cutDiameter" in values || "diameter" in values
      || "size" in values;
    if (resized && typeof head === "number" && typeof diameter === "number"
        && !(head > diameter)) return null;
    const extra = v.cut === "lamage" ? "cutDepth" : "cutAngle";
    if (measure(extra, fresh) == null) return null;
  }
  return values;
}

/** Ce qui manque à une réédition refusée (`extrudeEditValues` à null). */
export function extrudeEditProblem(v, feature, tree) {
  const merge = extrudeMergeProblem(v, feature, tree);
  if (merge) return merge;
  const missing = endsProblem(v);
  if (missing) return missing;
  if (alongAxis(v) === undefined && feature.extrude?.axis !== "edge:") {
    return MISSING_AXIS;
  }
  const bad = (key) => key in v && readMeasure(
    v[key], storedMeasure(feature.params, key, 1),
    { min: 0, max: Infinity }) == null;
  if (v.thin && thinParams(v, feature.type_key === "pocket"
    ? "add_pocket" : "add_pad") === null) {
    return "Épaisseur de paroi invalide";
  }
  return feature.thin && ["thinT", "thinT2", "thinCapT"].some(bad)
    ? "Épaisseur de paroi invalide" : "Profondeur invalide";
}

// ---------- fusionner ou non (extrusion, révolution, lissage, balayage) ----------
// Décochée : un nouveau corps. Cochée : le corps actif, et les corps que
// la fonction touche — le moteur les trouve et les fond en un seul. Sans
// « Fondre les corps touchés », les corps qu'on clique dans la vue : la
// zone « Corps concernés », comme celle d'un enlèvement. Seulement quand
// la pièce a déjà un volume.

/** Groupe « Résultat » d'un volume, vide sans corps solide. `when` : le
 *  groupe ne s'affiche que si ces valeurs le veulent (pas pour un
 *  enlèvement de matière). Un corps actif vide : le premier volume le
 *  fonde sans rien fondre d'office, reste la zone. */
export function mergeGroups(bodies, { when } = {}) {
  const solid = (bodies ?? []).filter((b) => b.has_solid === true);
  if (!solid.length) return [];
  const active = activeSolidBody(bodies);
  return [{
    label: "Résultat",
    ...(when ? { showIf: when } : {}),
    rows: [
      { type: "check", key: "merge", label: "Fusionner", value: true },
      ...(active ? [{ type: "check", key: "touched",
                      label: "Fondre les corps touchés", value: true,
                      showIf: (v) => v.merge !== false }] : []),
      bodyZoneRow("body", { label: "Corps concernés",
        value: bodyZoneValue(active ? [active] : []),
        showIf: (v) => v.merge !== false && !touching(v, bodies) }),
    ],
  }];
}

const activeBodyName = (bodies) => (bodies ?? []).find((b) => b.active)?.name;
const activeSolidBody = (bodies) => (bodies ?? [])
  .find((b) => b.active && b.has_solid === true);
/** Le moteur fond les corps touchés : pas de liste à envoyer. */
const touching = (v, bodies) => v.touched !== false
  && !!activeSolidBody(bodies);

/** Les corps de la zone, dans l'ordre des clics, et celui où la fonction
 *  se range : le corps actif s'il y est, sinon le premier (zone vide : le
 *  corps actif). */
function mergeTargets(v, bodies) {
  const names = zoneNames(v.body?.items ? v.body : { items: v.body ? [v.body] : [] });
  const active = activeBodyName(bodies);
  const target = !names.length || names.includes(active) ? active : names[0];
  return { target, others: names.filter((n) => n !== target) };
}

/** Ce que la fusion interdit, sinon null. */
/** Rien n'arrête un « jusqu'à » dans un corps neuf : profondeurs borgnes
 *  ou plan milieu seulement. */
const newBodyDepth = (v) => v.cond === "milieu" || (v.cond === "borgne"
  && (!v.dir2 || v.cond2 === "borgne"));

export function mergeProblem(v, bodies) {
  if (v.merge === false) {
    if (!newBodyDepth(v)) {
      return "Nouveau corps : profondeur borgne ou plan milieu";
    }
    if (["face", "sommet"].includes(v.start)) {
      return "Nouveau corps : départ depuis l'esquisse ou à une distance";
    }
    return alongEdge(v) ? NEW_BODY_BY_AXIS : null;
  }
  if (touching(v, bodies)) return null;
  const { target } = mergeTargets(v, bodies);
  if (alongEdge(v) && target && target !== activeBodyName(bodies)) {
    return "Le long d'une arête : fusionnez avec le corps actif";
  }
  if (["sommet", "corps"].includes(v.cond) && target
      && target !== activeBodyName(bodies)) {
    return "Jusqu'au sommet ou au corps : fusionnez avec le corps actif";
  }
  if (v.start === "face" && target && target !== activeBodyName(bodies)) {
    return "Départ depuis une face : fusionnez avec le corps actif";
  }
  if (v.start === "sommet" && target && target !== activeBodyName(bodies)) {
    return "Départ depuis un sommet : fusionnez avec le corps actif";
  }
  if (v.cond === "face" && target && target !== activeBodyName(bodies)) {
    return "Jusqu'à la face : fusionnez avec le corps actif";
  }
  return null;
}

/** Params moteur de la fusion : `merge: false` ; rien, et le moteur fond
 *  les corps touchés ; ou le corps où ranger la fonction s'il n'est pas
 *  le corps actif, et les autres corps qu'elle y fond (`bodies`, même
 *  vide : sans liste, le moteur prendrait les corps touchés). */
export function mergeParams(v, bodies) {
  if (v.merge === false) return { merge: false };
  if (touching(v, bodies)) return {};
  const { target, others } = mergeTargets(v, bodies);
  return { ...(target && target !== activeBodyName(bodies)
    ? { body: target } : {}),
           bodies: others };
}

// ---------- corps fondus ou creusés, à la réédition ----------
// Comme à la création, une zone, « Corps concernés » pour un ajout comme
// pour un enlèvement (une fonction ne fait que l'un ou l'autre) : les
// corps que la fonction fond. Un clic
// dans la vue ou dans le dossier en ajoute ou en retire un ; un corps
// fondu, qui ne se voit plus à part, se retire par sa croix. Le corps de
// la fonction n'y entre pas. Un enlèvement de même, pour les corps qu'il
// creuse ; une répétition aussi, quand le moteur lui donne `cut` : elle
// répète un enlèvement.
// Une extrusion, une révolution, un lissage ou un balayage montre aussi
// « Fusionner », comme dans les modeleurs courants : décochée, elle sort de son corps pour un corps
// neuf ; cochée sur le premier volume d'un corps, elle fond les corps
// qu'elle touche, ou ceux de la zone. Fusionnée, sa zone est sa zone
// d'action : le corps d'où elle part y est aussi ; retiré, elle en sort
// pour un corps neuf qui fond les autres.

const FUSING = ["pad", "revolution", "loft", "sweep"];
const CUTTING = ["pocket", "groove", "hole", "loft_cut", "sweep_cut"];
const PATTERNS = ["linear_pattern", "polar_pattern", "mirror"];
const cuts = (feature) => CUTTING.includes(feature?.type_key)
  || (PATTERNS.includes(feature?.type_key) && Array.isArray(feature.cut));
/** Le moteur dit si la fonction est fusionnée : la case se rééditera
 *  (extrusion, révolution, lissage, balayage). */
const mergesAtEdit = (feature) => FUSING.includes(feature?.type_key)
  && typeof feature.merged === "boolean";
/** Fusionnée et partie d'une fonction d'avant : son corps est dans la zone. */
const scopesOwn = (feature) => mergesAtEdit(feature) && feature.merged
  && feature.alone === false;
const ownBody = (feature, tree) => feature.body ?? activeBodyName(tree?.bodies);
/** Les corps que la fonction fond (ou creuse) : `{ name, label }`. */
const heldBodies = (feature) => (cuts(feature) ? feature.cut
  : feature.fused) ?? [];
/** Ce que montre la zone : les corps tenus, et le sien d'abord s'il y est. */
function zoneBodies(feature, tree) {
  const held = heldBodies(feature);
  if (!scopesOwn(feature)) return held;
  const own = ownBody(feature, tree);
  const row = (tree?.bodies ?? []).find((b) => b.name === own);
  return [{ name: own, label: row?.label ?? own }, ...held];
}
/** Les noms de la zone, sans le corps de la fonction quand il n'y entre
 *  pas. */
const zoneChoice = (v, feature, tree) => zoneNames(v.bodies).filter(
  (name) => scopesOwn(feature) || name !== ownBody(feature, tree));

/** Groupe « Résultat » d'un volume ajouté (« Corps
 *  concernés » des autres), vide sans rien à changer. */
export function bodyChoiceGroups(feature, tree) {
  if (!FUSING.includes(feature?.type_key) && !cuts(feature)) return [];
  const own = ownBody(feature, tree);
  const shown = zoneBodies(feature, tree);
  const others = (tree?.bodies ?? []).filter((b) => b.has_solid === true
    && b.name !== own);
  const merging = mergesAtEdit(feature);
  const zone = shown.length || others.length ? [bodyZoneRow("bodies", {
    allows: (pick) => scopesOwn(feature) || pick.name !== own,
    value: bodyZoneValue(shown),
    ...(merging ? { label: "Corps concernés",
                    showIf: (v) => v.merge !== false } : {}) })] : [];
  const check = merging && (feature.merged || others.length) ? [
    { type: "check", key: "merge", label: "Fusionner", value: feature.merged },
    ...(feature.merged ? [] : [{ type: "note", readonly: true,
      text: "Zone vide : les corps qu'elle touche",
      showIf: (v) => v.merge !== false && !zoneNames(v.bodies).length }]),
  ] : [];
  if (!check.length && !zone.length) return [];
  return [{
    label: merging ? "Résultat" : "Corps concernés",
    rows: [...check, ...zone],
  }];
}

/** `{ merge }` quand « Fusionner » a changé (et les corps de la zone,
 *  cochée), `{ bodies }` quand la zone a changé, sinon `{}`. Fusionnée et
 *  partie de son corps : `{ merge: true, bodies }`, tous les corps qu'elle
 *  fusionne, le sien compris s'il y reste. */
export function bodyChoiceValues(v, feature, tree) {
  const chosen = zoneChoice(v, feature, tree);
  if (mergesAtEdit(feature) && typeof v.merge === "boolean") {
    if (!v.merge) return feature.merged ? { merge: false } : {};
    if (!feature.merged) {
      return { merge: true, ...(chosen.length ? { bodies: chosen } : {}) };
    }
  }
  if (!v.bodies?.items) return {};
  const before = zoneBodies(feature, tree).map((b) => b.name);
  const same = chosen.length === before.length
    && chosen.every((name) => before.includes(name));
  if (same) return {};
  return scopesOwn(feature) ? { merge: true, bodies: chosen }
    : { bodies: chosen };
}

/** Une fonction rééditée sort-elle de son corps ? Décochée, ou quand son
 *  corps quitte la zone. */
const leavesBody = (v, feature, tree) => v.merge === false
  || (scopesOwn(feature) && !!v.bodies?.items
    && !zoneNames(v.bodies).includes(ownBody(feature, tree)));

/** Ce qui empêche une extrusion rééditée de sortir de son corps, sinon
 *  null : comme à la création, un nouveau corps veut des profondeurs
 *  borgnes. Elle en sort décochée, ou quand son corps quitte la zone. */
export function extrudeMergeProblem(v, feature, tree) {
  const blind = newBodyDepth(v) && v.start !== "face";
  if (feature?.type_key !== "pad" || feature.merged !== true
      || (blind && !alongEdge(v))) {
    return null;
  }
  if (!leavesBody(v, feature, tree)) return null;
  if (blind) return NEW_BODY_BY_AXIS;
  return newBodyDepth(v)
    ? "Nouveau corps : départ depuis l'esquisse ou à une distance"
    : "Nouveau corps : profondeur borgne ou plan milieu";
}

// ---------- corps concernés d'un enlèvement ----------
// Comme dans les modeleurs courants, un enlèvement creuse tous les corps
// qu'il traverse — le moteur les trouve. Sinon le corps actif seul, ou
// les corps de la zone « Corps choisis ». Seulement quand la pièce a un
// autre corps solide.

const otherSolidBodies = (bodies) => (bodies ?? [])
  .filter((b) => b.has_solid === true && !b.active);

/** Groupe « Corps concernés » d'un enlèvement, vide sans autre corps.
 *  `when` : comme pour `mergeGroups`. */
export function cutGroups(bodies, { when } = {}) {
  const others = otherSolidBodies(bodies);
  if (!others.length) return [];
  return [{
    label: "Corps concernés",
    ...(when ? { showIf: when } : {}),
    rows: [
      { type: "select", key: "cutScope", value: "crossed",
        options: [["crossed", "Corps traversés"],
                  ["active", "Corps actif seulement"],
                  ["selected", "Corps choisis"]] },
      bodyZoneRow("cutBodies", {
        allows: (pick) => pick.name !== activeBodyName(bodies),
        showIf: (v) => v.cutScope === "selected" }),
    ],
  }];
}

/** Params moteur : rien, et le moteur prend les corps traversés ; sinon
 *  `bodies`, les autres corps creusés (vide : le corps actif seul). */
export function cutParams(v, bodies) {
  if (!otherSolidBodies(bodies).length) return {};
  if (v.cutScope === "active") return { bodies: [] };
  if (v.cutScope !== "selected") return {};
  return { bodies: zoneNames(v.cutBodies)
    .filter((name) => name !== activeBodyName(bodies)) };
}

// Lissage, balayage : fusionner un ajout ; un enlèvement creuse le corps
// actif et ses corps concernés.
const added = (v) => !v.subtractive;
const addedMergeParams = (v, ctx) => (added(v)
  ? mergeParams(v, ctx?.lastTree?.bodies)
  : cutParams(v, ctx?.lastTree?.bodies));

export function extrudeInvalid(v) {
  const missing = endsProblem(v);
  if (missing) return missing;
  if (alongAxis(v) === undefined) return MISSING_AXIS;
  if (thinParams(v, "add_pad") === null) return "Épaisseur de paroi invalide";
  return "Profondeur invalide";
}

/** Options de `extrudeGroups` à la création. */
const extrudeAbilities = (ctx) => ({
  start: ctx?.engineInfo?.extrude_start !== false,
  body: activeBodyName(ctx?.lastTree?.bodies) ?? null });

export const VOLUMES = [
  withSketchProfile({
    button: "btn-pad",
    op: "add_pad",
    icon: "nodes_extrude",
    title: "Extrusion",
    groups: (ctx) => [...extrudeGroups("pad", null, extrudeAbilities(ctx)),
                      ...mergeGroups(ctx?.lastTree?.bodies)],
    build: (v, ctx) => {
      const bodies = ctx?.lastTree?.bodies;
      const built = extrudeBuild("add_pad", v);
      if (!built || mergeProblem(v, bodies)) return null;
      built.params = { ...built.params, ...mergeParams(v, bodies) };
      return built;
    },
    invalid: (v, ctx) => mergeProblem(v, ctx?.lastTree?.bodies)
      ?? extrudeInvalid(v),
    refresh: "part",
  }),
  withSketchProfile({
    button: "btn-pocket",
    op: "add_pocket",
    icon: "pocket",
    title: "Enlèvement extrudé",
    groups: (ctx) => [...extrudeGroups("pocket", null, extrudeAbilities(ctx)),
                      ...cutGroups(ctx?.lastTree?.bodies)],
    build: (v, ctx) => {
      const built = extrudeBuild("add_pocket", v);
      if (!built) return built;
      built.params = { ...built.params,
                       ...cutParams(v, ctx?.lastTree?.bodies) };
      return built;
    },
    invalid: extrudeInvalid,
    refresh: "part",
  }),
  revolved({
    button: "btn-revolution",
    op: "add_revolution",
    icon: "revolve",
    title: "Révolution",
    merge: true,
  }),
  revolved({
    button: "btn-groove",
    op: "add_groove",
    icon: "groove",
    title: "Enlèvement par révolution",
  }),
  {
    button: "btn-hole",
    op: "add_hole",
    icon: "hole",
    title: "Perçage",
    groups: (ctx) => [
      { label: "Positions",
        rows: [holePositionsRow(ctx?.selection?.(["point"]) ?? undefined)] },
      ...holeGroups(),
      ...cutGroups(ctx?.lastTree?.bodies),
    ],
    note: "Sans position cliquée, la dernière esquisse sert (un cercle " +
          "par perçage). Le diamètre saisi remplace celui des cercles.",
    build: (v, ctx) => {
      const hole = holeParams(v);
      if (!hole) return null;
      const params = { ...hole, ...cutParams(v, ctx?.lastTree?.bodies) };
      const positions = holePositions(v.pos);
      if (positions?.error) return null;
      // Ni position cliquée ni esquisse libre : on attend les clics, sans
      // aperçu en erreur.
      if (!positions && !hasFreeSketch(ctx?.lastTree)) return null;
      if (positions) Object.assign(params, positions);
      return { op: "add_hole", params };
    },
    invalid: (v, ctx) => (holePositions(v.pos)?.error
      ?? (!holePositions(v.pos) && !hasFreeSketch(ctx?.lastTree)
        ? "Cliquez les centres des trous sur une face"
        : holeProblem(v))),
    refresh: "part",
  },
  {
    button: "btn-loft",
    op: "add_loft",
    icon: "loft",
    title: "Lissage",
    groups: (ctx) => [
      { label: "Profils",
        rows: [{ type: "selection", key: "profiles", accepts: ["sketch"],
                 multiple: true,
                 hint: "Cliquez les esquisses dans l'arbre, dans " +
                       "l'ordre du lissage" }] },
      { label: "Options",
        rows: [
          { type: "check", key: "subtractive",
            label: "Enlever de la matière", value: false },
          ...loftOptionRows(),
        ] },
      ...loftEndGroups(),
      loftGuideGroup(),
      ...mergeGroups(ctx?.lastTree?.bodies, { when: added }),
      ...cutGroups(ctx?.lastTree?.bodies, { when: (v) => !added(v) }),
    ],
    build: (v, ctx) => {
      const items = v.profiles?.items ?? [];
      if (items.length < 2) return null;
      return { op: "add_loft", params: {
        sketches: items.map((i) => i.name),
        subtractive: !!v.subtractive,
        ruled: !!v.ruled,
        closed: !!v.closed,
        ...loftEnds(v),
        ...(loftGuides(v).length ? { guides: loftGuides(v) } : {}),
        ...addedMergeParams(v, ctx) } };
    },
    invalid: "Lissage : au moins deux profils",
    refresh: "part",
  },
  {
    button: "btn-sweep",
    op: "add_sweep",
    icon: "sweep",
    title: "Balayage",
    groups: (ctx) => [
      { label: "Profil",
        rows: sweepProfileRows() },
      { label: "Trajectoire",
        rows: [{ type: "selection", key: "spine",
                 accepts: ["sketch", "surface"],
                 hint: "Puis la trajectoire : une esquisse ou une spline 3D" }] },
      { label: "Options",
        rows: [{ type: "check", key: "subtractive",
                 label: "Enlever de la matière", value: false }] },
      ...sweepOptionGroups(),
      ...mergeGroups(ctx?.lastTree?.bodies, { when: added }),
      ...cutGroups(ctx?.lastTree?.bodies, { when: (v) => !added(v) }),
    ],
    build: (v, ctx) => {
      if (sweepProblem(v)) return null;
      return { op: "add_sweep", params: {
        ...(roundSweep(v) ? { diameter: sweepDiameter(v) }
          : { profile: v.profile.name }),
        spine: v.spine.name,
        orientation: roundSweep(v) ? "follow" : v.orientation,
        corner: v.corner,
        ...(sweepTwist(v) ? { twist: sweepTwist(v) } : {}),
        ...(!roundSweep(v) && v.orientation === "guide" ? { guide: v.guide.name } : {}),
        subtractive: !!v.subtractive,
        ...addedMergeParams(v, ctx) } };
    },
    invalid: (v) => sweepProblem(v) ?? "Valeurs invalides",
    refresh: "part",
  },
  withSketchProfile({
    button: "btn-rib",
    op: "add_rib",
    icon: "rib",
    title: "Nervure",
    groups: () => ribGroups(),
    note: "Le profil est une esquisse ouverte : une ligne, ou plusieurs " +
          "bout à bout. La matière s'étend jusqu'à la pièce.",
    build: (v) => ribBuild(v),
    invalid: "Épaisseur invalide",
    refresh: "part",
  }),
  {
    button: "btn-helix",
    op: "add_helix",
    icon: "nodes_helix",
    title: "Hélice",
    groups: () => [{
      label: "Paramètres",
      rows: [
        { type: "number", key: "pitch", label: "Pas", value: 8,
          unit: "mm", min: 0.01 },
        { type: "number", key: "height", label: "Hauteur", value: 40,
          unit: "mm", min: 0.01 },
        { type: "number", key: "angle", label: "Angle", value: 0,
          unit: "°", min: -89.9, max: 89.9 },
      ],
    }],
    note: "Le profil (dernière esquisse) tourne autour de l'axe " +
          "vertical de son esquisse — dessinez-le décalé de l'axe.",
    build: (v) => {
      const pitch = num(v.pitch);
      const height = num(v.height);
      const angle = num(v.angle) ?? 0;
      return pitch > 0 && height > 0 && Math.abs(angle) < 90
        ? { op: "add_helix",
            params: angle ? { pitch, height, angle } : { pitch, height } }
        : null;
    },
    invalid: "Pas et hauteur positifs, angle entre -90° et 90°",
    refresh: "part",
  },
  dressup({
    button: "btn-text",
    op: "add_text",
    icon: "nodes_text", title: "Texte",
    selectionLabel: "Face d'appui",
    group: "Texte",
    rows: textRows(),
    build: (v) => {
      const content = (v.content ?? "").trim();
      const size = num(v.size);
      const depth = num(v.depth);
      if (!content || !(size > 0) || !(depth > 0)) return null;
      return { op: "add_text", params: {
        text: content, face: v.sel.face, size, depth,
        x: num(v.x) ?? 0, y: num(v.y) ?? 0,
        emboss: !!v.emboss } };
    },
  }),
];
