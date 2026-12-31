// Fonctions — répétitions linéaire et circulaire, symétrie.

import { num } from "../num.js";
import { occurrenceItem } from "../occurrences.js";
import { axisOfPick, isDatumAxis, pickOfAxis } from "../refpicks.js";
import {
  bodyZoneRow, bodyZoneValue, edgeParams, edgePick, faceParams, facePick,
  sameEdge, sameFace, zoneNames,
} from "./commun.js";
import { withSketchProfile } from "./volumes.js";

// ---------- répétitions et symétrie ----------
// Répéter des fonctions du corps actif, ou des corps entiers : chaque
// occurrence d'un corps devient un nouveau corps qui suit sa source
// (add_body_pattern).
// Fonctions à répéter : clic dans l'arbre (plusieurs, un second clic
// retire) ; vide = la dernière fonction. Direction : un axe d'origine ou
// une arête droite ou un axe de référence cliqué dans la zone graphique —
// pour un réseau circulaire, une arête circulaire aussi (son axe), comme
// dans les modeleurs courants.
// Corps à répéter, corps concernés : des zones, remplies par un clic dans
// la vue ou sur une ligne du dossier.

const EDGE_OR_AXIS = "Arête ou axe de référence";

const repeatsBodies = (v) => v.target === "bodies";

export function patternTargetGroup() {
  return {
    label: "Répéter",
    rows: [{ type: "select", key: "target", value: "features",
             options: [["features", "Des fonctions"],
                       ["bodies", "Des corps"]] }],
  };
}

/** Les corps à répéter : une zone, remplie du corps actif. Un corps vide
 *  n'y entre pas. */
export function patternBodiesGroup(ctx) {
  const bodies = ctx?.lastTree?.bodies ?? [];
  const active = bodies.filter((body) => body.active && body.has_solid);
  return {
    label: "Corps à répéter",
    showIf: repeatsBodies,
    rows: [bodyZoneRow("sources", {
      value: bodyZoneValue(active),
      allows: (pick) => bodies.some((body) => body.name === pick.name
        && body.has_solid === true) })],
  };
}

/** Les corps de la zone, dans l'ordre des clics. */
export function patternBodiesParams(v) {
  return zoneNames(v.sources);
}

const otherBodies = (ctx) =>
  (ctx?.lastTree?.bodies ?? []).filter((body) => !body.active);

/** Corps concernés : rien tant que la pièce n'a qu'un corps. Comme dans
 *  les modeleurs courants, les occurrences creusent les corps qu'elles
 *  traversent — le moteur les trouve. */
export function patternScopeGroup(ctx) {
  const others = otherBodies(ctx);
  if (!others.length) return null;
  return {
    label: "Corps concernés",
    showIf: (v) => !repeatsBodies(v),
    rows: [
      { type: "select", key: "scopeMode", value: "crossed",
        options: [["crossed", "Corps traversés"],
                  ["active", "Corps actif seulement"],
                  ["all", "Tous les corps"],
                  ["selected", "Corps choisis"]] },
      bodyZoneRow("scopeBodies", {
        allows: (pick) => others.some((body) => body.name === pick.name),
        showIf: (v) => v.scopeMode === "selected" }),
      { type: "note", readonly: true,
        text: "Seuls les enlèvements de matière creusent les autres corps",
        showIf: (v) => v.scopeMode && v.scopeMode !== "active" },
    ],
  };
}

/** Params moteur : rien, et le moteur prend les corps traversés ; sinon
 *  `scope`, les autres corps creusés (vide : le corps actif seul). */
export function patternScopeParams(v, ctx) {
  const others = otherBodies(ctx);
  if (!others.length || (v.scopeMode ?? "crossed") === "crossed") return {};
  const names = others.map((body) => body.name);
  const chosen = v.scopeMode === "all" ? names
    : v.scopeMode === "selected"
      ? zoneNames(v.scopeBodies).filter((name) => names.includes(name)) : [];
  return { scope: chosen };
}

/** Occurrences à sauter : une zone remplie par les points de l'aperçu
 *  (`occurrences.js`). `skip` : les rangs déjà sautés. */
export function skipGroup({ skip = [], two = false, showIf = null } = {}) {
  return {
    label: "Occurrences à sauter",
    ...(showIf ? { showIf } : {}),
    rows: [{ type: "selection", key: "skipped", accepts: ["occurrence"],
             multiple: true, optional: true,
             countText: "{n} occurrences sautées",
             value: skip.length ? { kind: "occurrence", items: skip.map(
               (at) => occurrenceItem(at, two)) } : null,
             hint: "Cliquez leurs points dans la vue" }],
  };
}

/** Sauter des occurrences d'une fonction demande FreeCAD 26.3
 *  (`can_skip` de l'arbre) ; celles d'un corps, non. */
const canSkip = (v, tree) => repeatsBodies(v) || tree?.can_skip !== false;

/** Les rangs de la zone, triés : `[[i, j]…]`. */
export function skippedRanks(v) {
  return (v.skipped?.items ?? []).map((item) => [...item.at])
    .sort((a, b) => a[0] - b[0] || a[1] - b[1]);
}

function skipParams(v, ctx) {
  const skip = canSkip(v, ctx?.lastTree) ? skippedRanks(v) : [];
  return skip.length ? { skip } : {};
}

/** Occurrences à sauter d'une répétition par esquisse, table, courbe ou
 *  remplissage (toutes versions de FreeCAD) → `{ skip }`, `{}` sans. */
function drivenSkipParams(v) {
  const skip = skippedRanks(v);
  return skip.length ? { skip } : {};
}

/** Les sauts re-choisis : `{}` si ce sont les mêmes. */
export function drivenSkipValues(v, state) {
  const skip = skippedRanks(v);
  return String(skip) === String(state?.skip ?? []) ? {} : { skip };
}

/** La zone des sauts d'une répétition rééditée ; `two` : deux rangs. */
export const drivenSkipGroup = (state, two = false) =>
  skipGroup({ skip: state?.skip, two });

const newSkipGroup = (ctx) => skipGroup({
  showIf: (v) => canSkip(v, ctx?.lastTree) });

/** Groupes d'une répétition : quoi répéter, puis `own` (direction, plan). */
function patternGroups(ctx, own) {
  return [
    patternTargetGroup(),
    { ...patternFeaturesGroup(ctx), showIf: (v) => !repeatsBodies(v) },
    patternBodiesGroup(ctx),
    ...own,
    patternScopeGroup(ctx),
  ].filter(Boolean);
}

/** Des corps → add_body_pattern (`kind`) ; des fonctions → `op`. */
function patternBuild(v, ctx, op, kind, params) {
  if (repeatsBodies(v)) {
    const bodies = patternBodiesParams(v);
    return bodies.length
      ? { op: "add_body_pattern", params: { kind, bodies, ...params } }
      : null;
  }
  return { op, params: { ...params, ...patternFeaturesParams(v),
                         ...patternScopeParams(v, ctx) } };
}

const BODIES_TO_REPEAT = "Choisissez au moins un corps à répéter";

const lacksBodies = (v) => repeatsBodies(v) && !patternBodiesParams(v).length;

function patternInvalid(v) {
  return lacksBodies(v) ? BODIES_TO_REPEAT : "Valeurs invalides";
}

/** Répétition par esquisse, table, courbe ou remplissage : quoi répéter,
 *  puis `own`. */
function drivenGroups(ctx, own) {
  return [
    patternTargetGroup(),
    { ...patternFeaturesGroup(ctx), showIf: (v) => !repeatsBodies(v) },
    patternBodiesGroup(ctx),
    ...own,
  ];
}

/** L'appel d'une répétition de fonctions ; pour des corps, le même en
 *  add_repeat_bodies. `by` : son genre. */
export function drivenBuild(v, by, built) {
  if (!built || !repeatsBodies(v)) return built;
  const bodies = patternBodiesParams(v);
  const { features: _, ...params } = built.params;
  return bodies.length
    ? { op: "add_repeat_bodies", params: { by, bodies, ...params } } : null;
}

/** Ce qui manque : les corps d'abord, puis `own(v)`. */
const drivenInvalid = (own) => (v) => (lacksBodies(v) ? BODIES_TO_REPEAT
  : typeof own === "function" ? own(v) : own);

export function patternFeaturesGroup(ctx) {
  return {
    label: "Fonctions à répéter",
    rows: [{ type: "selection", key: "features", accepts: ["feature"],
             multiple: true, value: ctx?.selection?.(["feature"]) ?? null,
             hint: "Cliquez les fonctions dans l'arbre — vide : la dernière" }],
  };
}

export function patternFeaturesParams(v) {
  const items = v.features?.items ?? [];
  return items.length ? { features: items.map((i) => i.name) } : {};
}

/** `otherBody(v)` : l'arête peut être celle d'un autre corps. Répéter des
 *  corps le permet ; une répétition de fonctions reste dans le sien.
 *  `pick` : l'axe de référence choisi avant la commande. */
export function patternDirectionRows(defaultAxis, { circular = false,
  otherBody = repeatsBodies, pick = null } = {}) {
  return [
    { type: "select", key: "dirKind", value: pick ? "edge" : "axis",
      options: [["axis", "Axe d'origine"], ["edge", EDGE_OR_AXIS]] },
    { type: "select", key: "axis", value: defaultAxis,
      options: [["X", "Axe X"], ["Y", "Axe Y"], ["Z", "Axe Z"]],
      showIf: (v) => v.dirKind !== "edge" },
    // Comme dans les modeleurs courants, cliquer une arête donne la
    // direction, même quand la liste est sur un axe d'origine.
    { type: "selection", key: "edge",
      accepts: ["edges", "otheredge", "refaxis"],
      takes: (kind, v) => kind !== "otheredge" || otherBody(v),
      ...(pick ? { value: pick } : {}),
      hint: circular
        ? "Cliquez une arête droite ou circulaire, ou un axe de référence"
        : "Cliquez une arête droite ou un axe de référence",
      reveal: { key: "dirKind", value: "edge" },
      showIf: (v) => v.dirKind === "edge" },
    { type: "check", key: "reversed", label: "Inverser la direction",
      value: false },
  ];
}

const newDirectionRows = (ctx, axis, options = {}) => patternDirectionRows(
  axis, { ...options, pick: ctx?.selection?.(["refaxis"]) ?? null });

/** Direction 2 d'un réseau linéaire : un axe d'origine, une arête droite
 *  ou un axe de référence. `pattern` : ce qu'elle est à la réédition. */
function secondAxisRows(pattern = null) {
  const pick = secondPick(pattern);
  const lost = lostSecond(pattern);
  return [
    { type: "select", key: "axis2",
      value: pick || lost ? "edge" : pattern?.axis2 ?? "Y",
      options: [["X", "Axe X"], ["Y", "Axe Y"], ["Z", "Axe Z"],
                ["edge", EDGE_OR_AXIS]],
      showIf: (v) => v.dir2 },
    { type: "selection", key: "edge2", accepts: ["edges", "refaxis"],
      ...(pick ? { value: pick } : {}),
      hint: "Cliquez une arête droite ou un axe de référence",
      showIf: (v) => v.dir2 && v.axis2 === "edge" },
  ];
}

/** L'arête ou l'axe de référence de la direction 2, dans sa zone. */
const secondPick = (pattern) => pickOfAxis(pattern?.axis2,
  pattern?.axis2_label) ?? (Number.isInteger(pattern?.edge2)
  ? { kind: "edges", edges: [pattern.edge2] } : null);

/** Une direction 2 dont l'arête n'est plus sur la pièce. */
const lostSecond = (pattern) => !!pattern?.dir2 && !pattern.axis2
  && !Number.isInteger(pattern.edge2);

/** La direction 2 du panneau → `axis2` ou `edge2` ; null à cliquer. */
function secondAxisParams(v) {
  if (v.axis2 !== "edge") return { axis2: v.axis2 || "Y" };
  const axis2 = axisOfPick(v.edge2);
  if (axis2) return { axis2 };
  const edge2 = v.edge2?.edges?.[0];
  return Number.isInteger(edge2) ? { edge2 } : null;
}

/** Plan d'une symétrie : un plan d'origine, ou — comme dans les
 *  modeleurs courants — une face plane ou un plan de référence cliqué
 *  dans la vue ou l'arbre (la liste passe alors sur « Face ou plan de
 *  référence »). `pick` : la face (numéro) ou le plan
 *  (`{ kind: "datum", name, label }`) déjà choisi. */
export function mirrorPlaneRows(plane = "YZ", pick = null) {
  const origin = [["YZ", "Plan de droite"], ["XZ", "Plan de face"],
                  ["XY", "Plan de dessus"]];
  const value = Number.isInteger(pick) ? { kind: "face", face: pick }
    : pick?.kind === "datum" ? pick : null;
  return [
    { type: "select", key: "plane", value: plane,
      options: [...origin, ["face", "Face ou plan de référence"]] },
    { type: "selection", key: "planeFace", accepts: ["face", "datum"],
      value,
      hint: "Cliquez une face plane ou un plan de référence",
      reveal: { key: "plane", value: "face" },
      showIf: (v) => v.plane === "face" },
  ];
}

/** Plan d'une nouvelle symétrie : la face ou le plan de référence choisi
 *  avant la commande, comme dans les modeleurs courants ; sinon le plan
 *  de droite. */
export function mirrorPlaneFromSelection(ctx) {
  const pick = ctx?.selection?.(["face", "datum"]);
  if (pick?.kind === "datum") return mirrorPlaneRows("face", pick);
  return Number.isInteger(pick?.face) ? mirrorPlaneRows("face", pick.face)
    : mirrorPlaneRows();
}

/** Params moteur du plan d'une symétrie ; null : face à cliquer. */
export function mirrorPlaneParams(v) {
  if (v.plane !== "face") return { plane: v.plane || "YZ" };
  if (v.planeFace?.kind === "datum") return { datum: v.planeFace.name };
  const face = v.planeFace?.face;
  return Number.isInteger(face) ? { face } : null;
}

/** Symétrie d'un corps : à part, ou fondue avec sa source. */
function mirrorMergeGroup() {
  return {
    label: "Résultat",
    showIf: repeatsBodies,
    rows: [
      { type: "check", key: "merge", label: "Fusionner", value: false },
      { type: "note", readonly: true,
        text: "Le corps et sa copie, qui doivent se toucher, n'en font qu'un",
        showIf: (v) => !!v.merge },
    ],
  };
}

const MERGE_ONE_BODY = "« Fusionner » : un seul corps à la fois";
const mergesTooMany = (v) => repeatsBodies(v) && !!v.merge
  && patternBodiesParams(v).length > 1;

/** Deuxième direction d'un réseau linéaire → params, null si invalide. */
export function linearSecondDirection(v) {
  const length2 = num(v.length2);
  const count2 = parseInt(v.count2, 10);
  const axis = secondAxisParams(v);
  if (!(length2 > 0) || !(count2 >= 2) || !axis) return null;
  return { ...axis, length2, count2, reversed2: !!v.reversed2 };
}

/** Ce que compte la distance d'un réseau linéaire : le pas entre deux
 *  occurrences, ou la longueur totale. */
function patternModeRow(value) {
  return { type: "select", key: "mode", value,
           options: [["spacing", "Pas entre occurrences"],
                     ["extent", "Longueur totale"]] };
}

export function patternDirectionParams(v) {
  const params = { reversed: !!v.reversed };
  const edge = v.dirKind === "edge" ? edgeParams(v.edge) : null;
  if (edge) Object.assign(params, edge);
  else params.axis = v.axis;
  return params;
}

/** Répétition pilotée par esquisse : les fonctions choisies (vide : la
 *  dernière) ; l'esquisse de points est le profil. */
export function sketchPatternBuild(v) {
  return { op: "add_sketch_pattern",
           params: { ...patternFeaturesParams(v), ...drivenSkipParams(v) } };
}

/** Répétition pilotée par table : un décalage [x, y, z] par copie,
 *  depuis l'original ; null sans ligne. */
export function tablePatternBuild(v) {
  const offsets = (v.offsets ?? []).map((row) => row.slice(0, 3));
  return offsets.length
    ? { op: "add_table_pattern",
        params: { offsets, ...patternFeaturesParams(v),
                  ...drivenSkipParams(v) } }
    : null;
}

/** La table des décalages, à la création comme à la réédition. */
export function tableOffsetsGroup(offsets) {
  return {
    label: "Décalages depuis l'original",
    rows: [{ type: "points", key: "offsets", typed: true,
             value: offsets.map((row) => [...row]),
             titles: ["X", "Y", "Z"], addLabel: "Ajouter une copie",
             addRow: [20, 0, 0],
             empty: "Ajoutez une ligne par copie" }],
  };
}

/** Réédition : `{ offsets }` si la table a changé, `{}` sinon, null
 *  vide. */
export function tableOffsetsValues(v, before) {
  const rows = (v.offsets ?? []).map((row) => row.slice(0, 3).map(Number));
  if (!rows.length) return null;
  const same = rows.length === (before ?? []).length
    && rows.every((row, i) => row.every((c, k) => c === before[i][k]));
  return same ? {} : { offsets: rows };
}

// ---------- répétition le long d'une courbe ----------

const CURVE_HINT =
  "Cliquez une esquisse, une courbe 3D ou des arêtes qui se suivent";

/** La courbe choisie, dans les mots du moteur : `{ edges }`, `{ curve }`,
 *  ou null. `bodies` : des corps se répètent, les arêtes peuvent être
 *  celles d'un autre (`edge_body`). */
export function patternCurveParams(pick, bodies = false) {
  if (pick?.kind === "otheredge") {
    return bodies ? { edges: [...pick.edges], edge_body: pick.name } : null;
  }
  if (pick?.kind === "edges") {
    return pick.edges?.length ? { edges: [...pick.edges] } : null;
  }
  return pick?.name ? { curve: pick.name } : null;
}

/** La zone de la courbe ; `value` : celle qu'elle montre déjà.
 *  `otherBody(v)` : les arêtes peuvent être celles d'un autre corps. */
export function patternCurveRow(value = null, otherBody = repeatsBodies) {
  return { type: "selection", key: "path",
           accepts: ["edges", "otheredge", "sketch", "surface"],
           edgeSet: true, hint: CURVE_HINT, value,
           takes: (kind, v) => kind !== "otheredge" || otherBody(v) };
}

/** Nombre, pas, sens et orientation ; `state` : ceux d'une répétition
 *  rééditée (`curve_pattern` de l'arbre). */
export function curvePatternGroups(state = null) {
  return [{ label: "Occurrences", rows: [
    { type: "number", key: "count", label: "Nombre d'occurrences",
      value: state?.count ?? 4, min: 2, step: 1 },
    { type: "select", key: "mode",
      value: state?.spacing ? "spacing" : "even",
      options: [["even", "Réparties sur la courbe"],
                ["spacing", "Pas entre occurrences"]] },
    { type: "number", key: "spacing", label: "Distance",
      value: state?.spacing ?? 20, unit: "mm", min: 0.01,
      showIf: (v) => v.mode === "spacing" },
    { type: "check", key: "reversed", label: "Inverser la direction",
      value: !!state?.reversed },
    { type: "select", key: "align", label: "Orientation",
      value: state?.align ?? "follow",
      options: [["follow", "Suivre la courbe"],
                ["keep", "Garder celle de l'original"]] },
  ] }];
}

/** Nombre, pas (null : réparties), sens et orientation ; null si l'un
 *  d'eux est invalide. */
function curvePatternOptions(v) {
  const count = Number(v.count);
  const spacing = v.mode === "spacing" ? num(v.spacing) : null;
  if (!Number.isInteger(count) || count < 2
      || (v.mode === "spacing" && !(spacing > 0))) return null;
  return { count, spacing, reversed: !!v.reversed,
           align: v.align ?? "follow" };
}

export function curvePatternBuild(v) {
  const curve = patternCurveParams(v.path, repeatsBodies(v));
  const options = curvePatternOptions(v);
  if (!curve || !options) return null;
  const { spacing, ...rest } = options;
  return { op: "add_curve_pattern", params: {
    ...curve, ...rest, ...(spacing ? { spacing } : {}),
    ...patternFeaturesParams(v), ...drivenSkipParams(v) } };
}

/** Ce qui manque à une répétition le long d'une courbe. */
export function curvePatternProblem(v) {
  return patternCurveParams(v.path, repeatsBodies(v)) ? "Valeurs invalides"
    : { text: CURVE_HINT, tone: "guide" };
}

/** La courbe d'une répétition rééditée, pour sa zone. */
export function patternCurvePick(state) {
  if (state?.edges) {
    // Une arête disparue ne se montre pas.
    const edges = state.edges.filter((id) => id >= 0);
    return state.edge_body
      ? { kind: "otheredge", edges, name: state.edge_body,
          label: state.edge_label ?? state.edge_body }
      : { kind: "edges", edges };
  }
  return state?.curve
    ? { kind: state.curve.sketch ? "sketch" : "surface",
        name: state.curve.name, label: state.curve.label } : null;
}

/** La courbe et les fonctions re-choisies : seulement ce qui change ;
 *  null si l'une manque. */
export function curvePatternPicks(v, state) {
  const features = patternFeaturesValues(v.features, state);
  const curve = patternCurveParams(v.path);
  if (!features || !curve) return null;
  const same = curve.edges ? sameNames(curve.edges, state?.edges)
    : curve.curve === state?.curve?.name;
  return { ...features, ...(same ? {} : curve) };
}

/** Les réglages changés ; null s'ils sont invalides. */
export function curvePatternValues(v, state) {
  const options = curvePatternOptions(v);
  if (!options) return null;
  return Object.fromEntries(Object.entries(options).filter(
    ([key, value]) => value !== (state?.[key] ?? null)));
}

// ---------- répétition de remplissage ----------

const FILL_FACE_HINT = "Cliquez la face plane à remplir";
const FILL_DIRECTION_HINT = "Cliquez une arête droite ou un axe de référence";

/** La face à remplir ; `face` : son numéro, choisi d'avance, ou les
 *  réglages d'une réédition. `otherBody(v)` : elle peut être celle d'un
 *  autre corps. */
export function fillFaceGroup(face = null, otherBody = repeatsBodies) {
  return { label: "Face à remplir",
           rows: [{ type: "selection", key: "face",
                    accepts: ["face", "otherface"],
                    takes: (kind, v) => kind !== "otherface" || otherBody(v),
                    hint: FILL_FACE_HINT,
                    value: facePick(typeof face === "object" ? face
                      : { face }) }] };
}

/** Trame, pas, marge et direction ; `state` : ceux d'un remplissage
 *  réédité (`fill_pattern` de l'arbre), `pick` : l'axe de référence choisi
 *  avant la commande ; `bodies` : ce remplissage répète des corps. */
export function fillPatternGroups(state = null, pick = null,
                                  { bodies = false } = {}) {
  // Sans axe ni arête, le moteur prend X (Y sur une face perpendiculaire).
  const auto = state ? !state.axis && !Number.isInteger(state.edge) : !pick;
  // Une arête qui n'est plus sur la pièce : zone vide, à cliquer.
  const lost = state?.edge < 0;
  // L'arête est du même corps que la face.
  const rows = (state ? directionEditRows(lost ? {} : { ...state,
    edge_body: state.face_body, edge_label: state.face_label }, { bodies })
    : patternDirectionRows("X", { pick }))
    .filter((row) => row.key !== "reversed")
    .map((row) => {
      if (row.key === "dirKind") {
        return { ...row, value: auto ? "auto" : row.value,
                 options: [["auto", "Automatique"], ...row.options] };
      }
      return row.key === "axis"
        ? { ...row, showIf: (v) => v.dirKind === "axis" } : row;
    });
  return [
    { label: "Trame", rows: [
      // Une autre trame a d'autres rangs : les sauts d'avant tomberaient
      // sur d'autres copies.
      { type: "select", key: "layout", value: state?.layout ?? "hex",
        resets: "skipped",
        options: [["hex", "En quinconce"], ["square", "En carré"],
                  ["rings", "En cercles"]] },
      { type: "number", key: "spacing", label: "Pas entre les centres",
        value: state?.spacing ?? 10, unit: "mm", min: 0.01 },
      { type: "number", key: "margin", label: "Marge au bord",
        value: state?.margin ?? 2, unit: "mm", min: 0 },
    ] },
    { label: "Direction de la trame", rows },
  ];
}

/** La direction du panneau : `{}` automatique, `{ axis }`, `{ edge }`, ou
 *  null à cliquer. */
function fillDirection(v) {
  if (!v.dirKind || v.dirKind === "auto") return {};
  if (v.dirKind === "axis") return { axis: v.axis || "X" };
  const { axis, edge, edge_body: body } = edgeParams(v.edge) ?? {};
  if (axis) return { axis };
  // La trame se lit sur le corps de la face : son arête aussi.
  return Number.isInteger(edge)
    && (body ?? null) === (faceParams(v.face)?.face_body ?? null)
    ? { edge } : null;
}

/** La face choisie ; celle d'un autre corps ne va qu'à des corps. */
function fillFace(v, bodies) {
  const face = faceParams(v.face);
  return face?.face_body && !bodies ? null : face;
}

/** Trame, pas et marge ; null si l'un d'eux est invalide. */
function fillOptions(v) {
  const spacing = num(v.spacing);
  const margin = num(v.margin);
  if (!(spacing > 0) || !(margin >= 0)) return null;
  return { layout: v.layout || "hex", spacing, margin };
}

export function fillPatternBuild(v) {
  const face = fillFace(v, repeatsBodies(v));
  const options = fillOptions(v);
  const direction = fillDirection(v);
  if (!face || !options || !direction) return null;
  return { op: "add_fill_pattern", params: {
    ...face, ...options, ...direction, ...patternFeaturesParams(v),
    ...drivenSkipParams(v) } };
}

/** Ce qui manque à un remplissage. */
export function fillPatternProblem(v) {
  if (!fillFace(v, repeatsBodies(v) || v.bodies)) {
    return { text: FILL_FACE_HINT, tone: "guide" };
  }
  if (fillDirection(v)) return "Valeurs invalides";
  return { text: v.edge?.edges?.length
    ? "Cliquez une arête du même corps que la face" : FILL_DIRECTION_HINT,
           tone: "guide" };
}

/** Les fonctions re-choisies ; null si la zone est vide. */
export const fillPatternPicks = (v, state) =>
  patternFeaturesValues(v.features, state);

/** La face, la direction et les réglages changés ; null s'il en manque. */
export function fillPatternValues(v, state) {
  const face = faceParams(v.face);
  const options = fillOptions(v);
  const direction = fillDirection(v);
  if (!face || !options || !direction) return null;
  const values = Object.fromEntries(Object.entries(options).filter(
    ([key, value]) => value !== state?.[key]));
  if (!sameFace(face, state)) Object.assign(values, face);
  if ((face.face_body ?? null) !== (state?.face_body ?? null)
      || (direction.axis ?? null) !== (state?.axis ?? null)
      || (direction.edge ?? null) !== (state?.edge ?? null)) {
    Object.assign(values, direction.edge != null
      ? direction : { axis: direction.axis ?? null });
  }
  return { ...values, ...drivenSkipValues(v, state) };
}

// ---------- réédition d'une répétition de corps par esquisse, table,
// courbe ou remplissage ----------
// Une ligne de travail sur des corps (corps.js) ; `state` : ses réglages
// (`op_state` de l'arbre), `by` son genre.

const always = () => true;

/** Les arêtes ou la courbe re-choisies : `{}` si ce sont les mêmes. */
function repeatCurveValues(v, state) {
  const curve = patternCurveParams(v.path, true);
  if (!curve) return null;
  const same = curve.edges ? sameNames(curve.edges, state.edges)
    && (curve.edge_body ?? null) === (state.edge_body ?? null)
    : curve.curve === state.curve?.name;
  return same ? {} : curve;
}

const REPEATS = {
  sketch: {
    icon: "sketch_pattern",
    groups: () => [],
    values: () => ({}),
    problem: () => "Valeurs invalides",
  },
  table: {
    icon: "table_pattern",
    groups: (state) => [tableOffsetsGroup(state.offsets)],
    values: (v, state) => tableOffsetsValues(v, state.offsets),
    problem: () => "Ajoutez au moins une copie",
  },
  curve: {
    icon: "curve_pattern",
    groups: (state) => [
      { label: "Courbe",
        rows: [patternCurveRow(patternCurvePick(state), always)] },
      ...curvePatternGroups(state)],
    values: (v, state) => {
      const curve = repeatCurveValues(v, state);
      const options = curvePatternValues(v, state);
      return curve && options && { ...curve, ...options };
    },
    problem: (v) => (patternCurveParams(v.path, true) ? "Valeurs invalides"
      : { text: CURVE_HINT, tone: "guide" }),
  },
  fill: {
    icon: "fill_pattern",
    groups: (state) => [fillFaceGroup(state, always),
      ...fillPatternGroups(state, null, { bodies: true })],
    values: (v, state) => fillPatternValues(v, state),
    problem: (v) => fillPatternProblem({ ...v, bodies: true }),
  },
};

/** L'icône de sa ligne. */
export const repeatIcon = (state) => REPEATS[state?.by]?.icon;

/** Son panneau, ce qui change (null : saisie incomplète), ce qui manque. */
export const repeatGroups = (state) => [...REPEATS[state.by].groups(state),
  drivenSkipGroup(state, state.by === "fill")];

export function repeatValues(v, state) {
  const values = REPEATS[state.by].values(v, state);
  return values && { ...values, ...drivenSkipValues(v, state) };
}

export const repeatProblem = (v, state) => REPEATS[state.by].problem(v);

export const REPETITIONS = [
  {
    button: "btn-linpattern",
    op: ["add_linear_pattern", "add_body_pattern"],
    icon: "linear_pattern",
    title: "Réseau linéaire",
    groups: (ctx) => patternGroups(ctx, [
      {
        label: "Direction 1",
        rows: [
          ...newDirectionRows(ctx, "X"),
          patternModeRow("spacing"),
          { type: "number", key: "length", label: "Distance",
            value: 20, unit: "mm", min: 0.01 },
          { type: "number", key: "count", label: "Nombre d'occurrences",
            value: 3, min: 2, step: 1 },
        ],
      },
      {
        label: "Direction 2",
        rows: [
          { type: "check", key: "dir2", label: "Deuxième direction",
            value: false },
          ...secondAxisRows(),
          { type: "check", key: "reversed2", label: "Inverser la direction",
            value: false, showIf: (v) => v.dir2 },
          { type: "number", key: "length2", label: "Distance",
            value: 20, unit: "mm", min: 0.01, showIf: (v) => v.dir2 },
          { type: "number", key: "count2", label: "Nombre d'occurrences",
            value: 2, min: 2, step: 1, showIf: (v) => v.dir2 },
        ],
      },
      newSkipGroup(ctx),
    ]),
    build: (v, ctx) => {
      const length = num(v.length);
      const count = parseInt(v.count, 10);
      const second = v.dir2 ? linearSecondDirection(v) : {};
      return length && count >= 2 && second
        ? patternBuild(v, ctx, "add_linear_pattern", "linear",
          { ...patternDirectionParams(v), length, count,
            spacing: v.mode === "spacing", ...second,
            ...skipParams(v, ctx) })
        : null;
    },
    invalid: patternInvalid,
    refresh: "part",
  },
  withSketchProfile({
    button: "btn-sketch-pattern",
    op: ["add_sketch_pattern", "add_repeat_bodies"],
    icon: "sketch_pattern",
    title: "Répétition pilotée par esquisse",
    groups: (ctx) => drivenGroups(ctx, [skipGroup()]),
    note: "Le profil est une esquisse de points : une copie sur chaque " +
          "point, dans le plan de l'esquisse.",
    build: (v) => drivenBuild(v, "sketch", sketchPatternBuild(v)),
    invalid: patternInvalid,
    refresh: "part",
  }),
  {
    button: "btn-table-pattern",
    op: ["add_table_pattern", "add_repeat_bodies"],
    icon: "table_pattern",
    title: "Répétition pilotée par table",
    groups: (ctx) => drivenGroups(ctx,
      [tableOffsetsGroup([[20, 0, 0]]), skipGroup()]),
    note: "Chaque ligne place une copie : X, Y, Z depuis l'original, " +
          "dans les axes de la pièce (mm).",
    build: (v) => drivenBuild(v, "table", tablePatternBuild(v)),
    invalid: drivenInvalid("Ajoutez au moins une copie"),
    refresh: "part",
  },
  {
    button: "btn-curve-pattern",
    op: ["add_curve_pattern", "add_repeat_bodies"],
    icon: "curve_pattern",
    title: "Répétition le long d'une courbe",
    groups: (ctx) => {
      const sketch = ctx?.selectedSketch;
      return drivenGroups(ctx, [{
        label: "Courbe",
        rows: [patternCurveRow(ctx?.selection?.(["edges", "surface"])
          ?? (sketch?.name ? { kind: "sketch", name: sketch.name,
                               label: sketch.label ?? sketch.name } : null))],
      }, ...curvePatternGroups(), skipGroup()]);
    },
    note: "L'original compte pour la première occurrence. Les copies " +
          "gardent son écart à la courbe.",
    build: (v) => drivenBuild(v, "curve", curvePatternBuild(v)),
    invalid: drivenInvalid(curvePatternProblem),
    refresh: "part",
  },
  {
    button: "btn-fill-pattern",
    op: ["add_fill_pattern", "add_repeat_bodies"],
    icon: "fill_pattern",
    title: "Répétition de remplissage",
    groups: (ctx) => drivenGroups(ctx, [
      fillFaceGroup(ctx?.selection?.(["face"])?.face),
      ...fillPatternGroups(null, ctx?.selection?.(["refaxis"]) ?? null),
      skipGroup({ two: true }),
    ]),
    note: "L'original garde sa place dans la trame. Seules les copies qui " +
          "tiennent en entier sur la face sont faites.",
    build: (v) => drivenBuild(v, "fill", fillPatternBuild(v)),
    invalid: drivenInvalid(fillPatternProblem),
    refresh: "part",
  },
  {
    button: "btn-polpattern",
    op: ["add_polar_pattern", "add_body_pattern"],
    icon: "polar_pattern",
    title: "Réseau circulaire",
    groups: (ctx) => patternGroups(ctx, [
      {
        label: "Axe",
        rows: [
          ...newDirectionRows(ctx, "Z", { circular: true }),
          { type: "number", key: "angle", label: "Angle total", value: 360,
            unit: "°", min: 0.01 },
          { type: "number", key: "count", label: "Nombre d'occurrences",
            value: 4, min: 2, step: 1 },
        ],
      },
      newSkipGroup(ctx),
    ]),
    build: (v, ctx) => {
      const angle = num(v.angle);
      const count = parseInt(v.count, 10);
      return angle && count >= 2
        ? patternBuild(v, ctx, "add_polar_pattern", "polar",
          { ...patternDirectionParams(v), count, angle,
            ...skipParams(v, ctx) })
        : null;
    },
    invalid: patternInvalid,
    refresh: "part",
  },
  {
    button: "btn-mirror",
    op: ["add_mirror", "add_body_pattern"],
    icon: "mirror",
    title: "Symétrie",
    groups: (ctx) => patternGroups(ctx, [
      {
        label: "Plan de symétrie",
        rows: mirrorPlaneFromSelection(ctx),
      },
      mirrorMergeGroup(),
    ]),
    build: (v, ctx) => {
      const plane = mirrorPlaneParams(v);
      if (!plane || mergesTooMany(v)) return null;
      return patternBuild(v, ctx, "add_mirror", "mirror",
        repeatsBodies(v) && v.merge ? { ...plane, merge: true } : plane);
    },
    invalid: (v) => {
      if (mergesTooMany(v)) return MERGE_ONE_BODY;
      if (v.plane === "face" && !mirrorPlaneParams(v)) {
        return "Cliquez une face plane ou un plan de référence";
      }
      return patternInvalid(v);
    },
    refresh: "part",
  },
];

// ---------- réédition d'une répétition de fonctions ----------
// Le panneau de la création, rempli de ce qu'elle est (`pattern` de
// l'arbre) ; la pièce se montre à son rang. Seul ce qui change part au
// moteur (set_params).

/** Libellé d'une fonction de l'arbre, sinon son nom. */
function featureLabel(tree, name) {
  const find = (items) => {
    for (const item of items ?? []) {
      if (item.name === name) return item.label;
      const inner = find(item.children);
      if (inner) return inner;
    }
    return null;
  };
  return find(tree?.features) ?? name;
}

/** La zone des fonctions répétées, remplie de celles de la répétition. */
export function patternFeaturesPick(pattern, tree) {
  return { kind: "feature", items: (pattern?.features ?? []).map(
    (name) => ({ kind: "feature", name, label: featureLabel(tree, name) })) };
}

/** Mêmes noms, dans n'importe quel ordre ? */
function sameNames(names, before) {
  const known = new Set(before ?? []);
  return names.length === known.size && names.every((n) => known.has(n));
}

/** Les fonctions re-choisies : `{}` si ce sont les mêmes (dans n'importe
 *  quel ordre), `{ features }` sinon, null si la zone est vide. */
export function patternFeaturesValues(sel, pattern) {
  const names = [...new Set((sel?.items ?? []).map((item) => item.name))];
  if (!names.length) return null;
  return sameNames(names, pattern?.features) ? {} : { features: names };
}

/** Les corps d'une répétition de corps rééditée : sa zone « Corps à
 *  répéter », sous leur nom du dossier. */
export function patternSourcesPick(pattern, tree) {
  const bodies = tree?.bodies ?? [];
  return bodyZoneValue((pattern?.sources ?? []).map((name) => ({
    name, label: bodies.find((body) => body.name === name)?.label ?? name,
  })));
}

/** Les corps re-choisis : `{}` si ce sont les mêmes, `{ sources }` sinon,
 *  null si la zone est vide. */
export function patternSourcesValues(sel, pattern) {
  const names = zoneNames(sel);
  if (!names.length) return null;
  return sameNames(names, pattern?.sources) ? {} : { sources: names };
}

/** Le panneau d'une répétition de corps est celui de son genre. */
export const BODY_PATTERN_TYPES = {
  linear: "linear_pattern", polar: "polar_pattern", mirror: "mirror",
};

/** Sa direction n'est ni un axe d'origine ni une arête de la pièce à son
 *  rang : la zone vide la garde telle quelle. */
const lostDirection = (pattern) => !pattern?.axis
  && !Number.isInteger(pattern?.edge);

/** Rangées de la direction d'une répétition rééditée : axe d'origine,
 *  arête ou axe de référence (la zone est remplie du sien), et son sens. */
function directionEditRows(pattern, { circular = false,
                                      bodies = false } = {}) {
  const pick = edgePick(pattern);
  const rows = patternDirectionRows(
    (isDatumAxis(pattern?.axis) ? null : pattern?.axis)
      ?? (circular ? "Z" : "X"),
    { circular, otherBody: () => bodies });
  return rows.map((row) => {
    if (row.key === "dirKind") {
      // Une arête qui n'est plus sur la pièce : « Arête », zone vide.
      return { ...row,
               value: pick || lostDirection(pattern) ? "edge" : "axis" };
    }
    if (row.key === "edge" && pick) return { ...row, value: pick };
    if (row.key === "reversed") return { ...row, value: !!pattern?.reversed };
    return row;
  });
}

/** Groupes d'une répétition rééditée, autour de ses cotes (`dims`, les
 *  rangées de get_params) : direction et sens, plan d'une symétrie ;
 *  pas ou longueur totale et deuxième direction d'un réseau linéaire ;
 *  occurrences sautées (`skips` : FreeCAD sait le faire, ou ce sont des
 *  corps). */
export function patternEditGroups(pattern, typeKey, dims = [],
                                  { bodies = false, skips = true } = {}) {
  if (typeKey === "mirror") {
    // Une face qui n'est plus sur la pièce : « Face ou plan de
    // référence », zone vide.
    const onFace = !pattern?.plane;
    const pick = pattern?.datum
      ? { kind: "datum", name: pattern.datum,
          label: pattern.datum_label ?? pattern.datum }
      : pattern?.face ?? null;
    return [{ label: "Plan de symétrie", rows: mirrorPlaneRows(
      onFace ? "face" : pattern.plane, pick) },
    ...(dims.length ? [{ label: "Paramètres", rows: dims }] : [])];
  }
  const polar = typeKey === "polar_pattern";
  const linear = typeKey === "linear_pattern";
  const groups = [{ label: polar ? "Axe" : "Direction 1", rows: [
    ...directionEditRows(pattern, { circular: polar, bodies }),
    ...(linear ? [patternModeRow(pattern?.mode ?? "extent")] : []),
    ...dims] }];
  if (linear) {
    const two = !!pattern?.dir2;
    groups.push({ label: "Direction 2", rows: [
      { type: "check", key: "dir2", label: "Deuxième direction",
        value: two },
      ...secondAxisRows(pattern),
      { type: "check", key: "reversed2", label: "Inverser la direction",
        value: !!pattern?.reversed2, showIf: (v) => v.dir2 },
      { type: "number", key: "length2", label: "Distance",
        value: pattern?.length2 ?? 20, unit: "mm", min: 0.01,
        showIf: (v) => v.dir2 },
      { type: "number", key: "count2", label: "Nombre d'occurrences",
        value: pattern?.count2 ?? 2, min: 2, step: 1,
        showIf: (v) => v.dir2 },
    ] });
  }
  if (bodies || skips) {
    groups.push(skipGroup({ skip: pattern?.skip, two: !!pattern?.dir2 }));
  }
  return groups;
}

/** Ce qui change dans la direction, le plan et la deuxième direction :
 *  un objet de `set_params` ; null si une arête manque ou si la deuxième
 *  direction est incomplète. */
export function patternEditValues(v, pattern, typeKey) {
  if (typeKey === "mirror") {
    if (v.plane === "face") {
      if (v.planeFace?.kind === "datum") {
        return v.planeFace.name !== pattern?.datum
          ? { mirror_datum: v.planeFace.name } : {};
      }
      const face = v.planeFace?.face;
      if (!Number.isInteger(face)) return pattern?.plane ? null : {};
      return face !== pattern?.face || pattern?.plane || pattern?.datum
        ? { mirror_face: face } : {};
    }
    return v.plane && (v.plane !== pattern?.plane)
      ? { plane: v.plane } : {};
  }
  const values = {};
  if (v.dirKind === "edge") {
    const edge = edgeParams(v.edge);
    if (!edge) {
      if (!lostDirection(pattern)) return null;
    } else if (!sameEdge(edge, pattern)) Object.assign(values, edge);
  } else if (v.axis !== pattern?.axis || Number.isInteger(pattern?.edge)) {
    values.axis = v.axis;
  }
  if (!!v.reversed !== !!pattern?.reversed) values.reversed = !!v.reversed;
  const skip = skippedRanks(v);
  if (String(skip) !== String(pattern?.skip ?? [])) values.skip = skip;
  if (typeKey !== "linear_pattern") return values;
  if (v.mode && v.mode !== (pattern?.mode ?? "extent")) {
    // La distance change de sens avec le mode : elle part avec lui,
    // telle qu'elle est écrite.
    values.mode = v.mode;
    const length = String(v.length ?? "").trim();
    if (length) values.length = length;
  }
  const two = !!pattern?.dir2;
  if (!v.dir2) {
    if (two) values.dir2 = false;
    return values;
  }
  const length2 = num(v.length2);
  const count2 = parseInt(v.count2, 10);
  if (!(length2 > 0) || !(count2 >= 2)) return null;
  const axis = secondAxisParams(v);
  // Son arête n'est plus sur la pièce : la zone vide la garde.
  if (!axis && !(two && lostSecond(pattern))) return null;
  if (!two) {
    return { ...values, dir2: true, ...axis,
             reversed2: !!v.reversed2, length2, count2 };
  }
  if (axis && ((axis.axis2 ?? null) !== (pattern.axis2 ?? null)
      || (axis.edge2 ?? null) !== (pattern.edge2 ?? null))) {
    Object.assign(values, axis);
  }
  if (!!v.reversed2 !== !!pattern.reversed2) values.reversed2 = !!v.reversed2;
  if (Math.abs(length2 - pattern.length2) > 1e-9) values.length2 = length2;
  if (count2 !== pattern.count2) values.count2 = count2;
  return values;
}
