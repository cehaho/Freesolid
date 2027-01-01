// Géométrie de référence : axes, points et repères — les panneaux de
// création et leur dessin dans la vue (les plans de référence, eux, se
// montrent au survol de l'arbre).

import { t } from "./i18n.js";
import { creationEquations, equationSource } from "./equations.js";
import { num } from "./num.js";
import { nearestReference, referencePick } from "./refpicks.js";

const KINDS = {
  datum_axis: "axis",
  datum_point: "point",
  datum_cs: "cs",
};

/** Icône de chaque genre, à la création comme à la réédition. */
export const REFERENCE_ICONS = { plane: "PartDesign_Plane",
  axis: "datum_axis", point: "datum_point", cs: "datum_cs" };

/** Axes, points et repères à dessiner : placés, pas derrière la barre de
 *  retour. */
export function referenceItems(tree) {
  const out = [];
  const visit = (items) => {
    for (const item of items ?? []) {
      if (KINDS[item.type_key] && item.placement && !item.rolled_back
          && !item.suppressed) {
        out.push({ ...item, shape: KINDS[item.type_key] });
      }
      visit(item.children);
    }
  };
  visit(tree?.features);
  return out;
}

/** Façons de définir un plan de référence, dans l'ordre de la liste. */
const PLANE_MODES = [
  ["offset", "Décalé d'une face ou d'un plan"],
  ["points", "Par trois points"],
  ["edge", "Par une arête, avec un angle"],
  ["normal", "Perpendiculaire à une courbe"],
  ["tangent", "Tangent à un cylindre"],
  ["middle", "À mi-distance de deux faces"],
];

const ORIGIN_PLANES = [["XZ", "Plan de face"], ["XY", "Plan de dessus"],
                       ["YZ", "Plan de droite"]];

/** Groupes du panneau d'un plan de référence, à la création comme à la
 *  réédition : sa définition (`mode`), ce qui le porte (`face` : la valeur
 *  de la zone, vide pour un plan d'origine), son décalage, son angle.
 *  `middle` faux : cette version de FreeCAD n'a pas le plan à
 *  mi-distance, son choix est grisé. */
export function datumPlaneGroups({ mode = "offset", face = null, base = "XY",
  offset = 20, angle = 0, points = [], edge = null, edgeAngle = 45,
  curve = null, at = 50, cylinder = null, tangentAngle = 0, flip = false,
  face1 = null, face2 = null, middle = true } = {}) {
  const only = (...modes) => (v) => modes.includes(v.mode);
  const point = (label, i) => ({ type: "selection", key: `point${i + 1}`,
    accepts: ["vertex"], label, value: points[i] ?? null,
    hint: "Cliquez près d'un coin de la pièce", showIf: only("points") });
  const degrees = (key, value, ...modes) => ({ type: "number", key,
    label: "Angle", value, unit: "°", showIf: only(...modes) });
  return [
    { label: "Référence", rows: [
      { type: "select", key: "mode", value: mode, options: PLANE_MODES.map(
        ([key, label]) => (key === "middle" && !middle
          ? [key, "À mi-distance de deux faces (FreeCAD 26.3)", true]
          : [key, label])) },
      ...["Premier point", "Deuxième point", "Troisième point"].map(point),
      { type: "selection", key: "edge", accepts: ["edges"], value: edge,
        label: "Arête", hint: "Cliquez une arête droite",
        showIf: only("edge") },
      { type: "selection", key: "curve", value: curve, label: "Courbe",
        accepts: ["edges", "sketch", "surface"],
        hint: "Cliquez une arête, une courbe 3D, ou une esquisse dans l'arbre",
        showIf: only("normal") },
      { type: "selection", key: "cylinder", accepts: ["face"],
        value: cylinder, label: "Cylindre",
        hint: "Cliquez une face cylindrique", showIf: only("tangent") },
      { type: "selection", key: "face1", accepts: ["face"], value: face1,
        label: "Première face", hint: "Cliquez une face plane",
        showIf: only("middle") },
      { type: "selection", key: "face2", accepts: ["face"], value: face2,
        label: "Seconde face", hint: "Cliquez la face plane d'en face",
        showIf: only("middle") },
      { type: "selection", key: "sel", accepts: ["face"],
        hint: "Cliquez une face — ou choisissez un plan ci-dessous",
        value: face, showIf: only("offset", "edge", "tangent") },
      // À la création, le moteur prend le plan qui longe le cylindre.
      { type: "select", key: "tangentBase", label: "Plan", clears: "sel",
        value: mode === "tangent" ? base : "",
        options: [...(mode === "tangent" ? [] : [["", "Automatique"]]),
                  ...ORIGIN_PLANES], showIf: only("tangent") },
      // Choisir un plan d'origine vide la zone : la face ne l'emporte plus.
      { type: "select", key: "base", value: base, label: "Plan",
        clears: "sel",
        options: ORIGIN_PLANES, showIf: only("offset", "edge") },
    ] },
    { label: "Position", showIf: (v) => !["points", "middle"].includes(v.mode),
      rows: [
        { type: "number", key: "offset", label: "Décalage", value: offset,
          unit: "mm", showIf: only("offset") },
        degrees("angle", angle, "offset"),
        degrees("edgeAngle", edgeAngle, "edge"),
        { type: "number", key: "at", label: "Le long de la courbe", value: at,
          unit: "%", min: 0, showIf: only("normal") },
        degrees("tangentAngle", tangentAngle, "tangent"),
        { type: "check", key: "flip", label: "De l'autre côté du cylindre",
          value: flip, showIf: only("tangent") },
      ] },
  ];
}

/** Ce qui manque à un plan de référence, sinon null. */
export function datumPlaneProblem(v) {
  const faceOf = (zone) => Number.isInteger(zone?.face);
  const supported = faceOf(v.sel) || !!v.base;
  const bad = (value) => num(value) === null;
  switch (v.mode) {
    case "points":
      return [v.point1, v.point2, v.point3].every((p) => p?.kind === "vertex")
        ? null : "Cliquez trois sommets de la pièce";
    case "edge":
      if (v.edge?.edges?.[0] == null) return "Cliquez une arête droite";
      if (!supported) return "Choisissez la face ou le plan d'où part l'angle";
      return bad(v.edgeAngle) ? "Angle invalide" : null;
    case "normal": {
      if (v.curve?.edges?.[0] == null && !v.curve?.name) {
        return "Cliquez une arête, une courbe 3D ou une esquisse";
      }
      const at = num(v.at);
      return at === null || at < 0 || at > 100
        ? "Position le long de la courbe : de 0 à 100 %" : null;
    }
    case "tangent":
      if (!faceOf(v.cylinder)) return "Cliquez une face cylindrique";
      return bad(v.tangentAngle) ? "Angle invalide" : null;
    case "middle":
      if (!faceOf(v.face1) || !faceOf(v.face2)) return "Cliquez deux faces planes";
      return v.face1.face === v.face2.face
        ? "Cliquez deux faces différentes" : null;
    default:
      return null;
  }
}

/** Panneau d'un plan de référence → { op, params } de sa création, null
 *  s'il manque un choix. */
export function datumPlaneBuild(v) {
  if (datumPlaneProblem(v)) return null;
  const op = "add_datum_plane";
  const mode = v.mode ?? "offset";
  const base = mode === "tangent" ? v.tangentBase : v.base;
  const support = v.sel?.face != null ? { face: v.sel.face }
    : base ? { base } : {};
  const params = {
    offset: () => ({ offset: num(v.offset) ?? 0, angle: num(v.angle) ?? 0,
                     ...support }),
    points: () => ({ mode, vertices: [v.point1, v.point2, v.point3]
      .map((p) => [p.x, p.y, p.z]) }),
    edge: () => ({ mode, edge: v.edge.edges[0], ...support,
                   angle: num(v.edgeAngle) }),
    normal: () => ({ mode, ...(v.curve.name ? { curve: v.curve.name }
      : { edge: v.curve.edges[0] }), at: num(v.at) }),
    tangent: () => ({ mode, cylinder: v.cylinder.face, ...support,
                      angle: num(v.tangentAngle), flip: !!v.flip }),
    middle: () => ({ mode, faces: [v.face1.face, v.face2.face] }),
  }[mode]();
  return { op, params };
}

/** Valeurs du panneau d'un plan réédité (`spec` : sa ligne `reference`
 *  de l'arbre) : sa définition, ce qui le porte, son décalage, son angle.
 *  Posé sur une face, la liste des plans d'origine vient vide : rien n'y
 *  est choisi. ⚠ Moteur : `_set_reference_params` (engine/refgeom.py),
 *  `_plane_spec` (engine/refplanes.py). */
export function datumPlaneSpecValues(spec) {
  const face = (id) => (Number.isInteger(id) ? { kind: "face", face: id } : null);
  const edge = (id) => (Number.isInteger(id)
    ? { kind: "edges", edges: [id] } : null);
  const support = { face: face(spec?.face), base: spec?.base ?? "" };
  const mode = spec?.mode ?? "offset";
  switch (mode) {
    case "points":
      return { mode, points: (spec.vertices ?? []).map(
        ([x, y, z]) => ({ kind: "vertex", x, y, z })) };
    case "edge":
      return { mode, ...support, edge: edge(spec.edge),
               edgeAngle: spec.angle ?? 0 };
    case "normal":
      return { mode, at: spec.at ?? 0, curve: spec.curve
        ? { kind: "sketch", name: spec.curve,
            label: spec.curve_label ?? spec.curve } : edge(spec.edge) };
    case "tangent":
      return { mode, ...support, cylinder: face(spec.cylinder),
               tangentAngle: spec.angle ?? 0, flip: !!spec.flip };
    case "middle":
      return { mode, face1: face(spec.faces?.[0]), face2: face(spec.faces?.[1]) };
    default:
      return { ...support, offset: spec?.offset ?? 0, angle: spec?.angle ?? 0 };
  }
}

/** Ce qui change à la réédition d'un plan : `{}` si rien, les clés qui
 *  changent sinon (toutes quand sa définition change) ; null si une cote
 *  n'est pas un nombre ou s'il manque un choix. Un plan d'origine choisi
 *  dans la liste (qui vide la zone) le pose dessus ; une face disparue au
 *  rang laisse la zone vide et la liste sans choix : le plan reste où il
 *  est. */
export function datumPlaneEditValues(v, spec) {
  const was = spec.mode ?? "offset";
  // Sans la pièce à son rang, le panneau n'a pas ses zones : ses appuis
  // restent.
  const given = v.mode ? v : { ...openedPlane(spec), ...v, mode: was };
  if (given.mode !== was || was !== "offset") {
    if (given.mode === "offset"
        && [given.offset, given.angle].some((c) => num(c) === null)) return null;
    const built = datumPlaneBuild(given);
    if (!built) return null;
    if (given.mode !== was) return { mode: given.mode, ...built.params };
    return Object.fromEntries(Object.entries(built.params).filter(
      ([key, value]) => key !== "mode" && !sameValue(value, spec[key])));
  }
  const offset = num(given.offset);
  const angle = num(given.angle);
  if (offset === null || angle === null) return null;
  const out = {};
  if (given.sel?.face != null) {
    if (given.sel.face !== spec.face) out.face = given.sel.face;
  } else if (given.base && given.base !== spec.base) {
    out.base = given.base;
  }
  if (offset !== spec.offset) out.offset = offset;
  if (angle !== spec.angle) out.angle = angle;
  return out;
}

/** Les valeurs du panneau de `spec` à son ouverture. */
const openedPlane = (spec) => Object.fromEntries(
  datumPlaneGroups(datumPlaneSpecValues(spec)).flatMap((group) => group.rows)
    .map((row) => [row.key, row.value]));

const sameValue = (a, b) => (Array.isArray(a)
  ? Array.isArray(b) && a.length === b.length
    && a.every((item, i) => sameValue(item, b[i]))
  : typeof a === "number" && typeof b === "number"
    ? Math.abs(a - b) < 1e-9 : a === b);

/** Un plan d'origine choisi dans l'arbre. */
export const originPick = (plane) => ({ kind: "origin", plane,
  label: t(ORIGIN_PLANES.find(([id]) => id === plane)?.[1] ?? plane) });

/** Façons de définir un axe, puis un point, dans l'ordre de la liste. */
const AXIS_WAYS = [
  ["X", "Axe X de l'origine"], ["Y", "Axe Y de l'origine"],
  ["Z", "Axe Z de l'origine"], ["edge", "Arête du solide"],
  ["points", "Par deux points"], ["planes", "Intersection de deux plans"],
  ["cylinder", "Axe d'une face cylindrique"],
  ["normal", "Normal à un plan, par un point"],
];
const POINT_WAYS = [
  ["vertex", "Sommet cliqué"], ["center", "Centre d'une arête circulaire"],
  ["face", "Centre d'une face"], ["xyz", "Coordonnées"],
];

/** Groupe du panneau d'un axe, d'un point ou d'un repère, à la création
 *  comme à la réédition : ce qui le porte (`by`), et les zones de sa
 *  définition : arête, sommet, face, deux points (`points`), deux plans
 *  (`planes`) ou un plan et un point (`normal`), coordonnées. */
export function referenceGroups(kind, { by, edge = null, vertex = null,
  point = [0, 0, 0], face = null, points = [], planes = [] } = {}) {
  const isAxis = kind === "axis";
  const byOptions = isAxis ? AXIS_WAYS
    : POINT_WAYS.filter(([way]) => kind === "point"
      || way === "vertex" || way === "xyz");
  const only = (...ways) => (v) => ways.includes(v.by);
  const pointZone = (key, label, value, way) => ({ type: "selection", key,
    label, accepts: ["vertex", "refpoint"], value: value ?? null,
    inTurn: true, showIf: only(way),
    hint: "Cliquez un sommet ou un point de référence" });
  const planeZone = (key, label, value, way) => ({ type: "selection", key,
    label, accepts: ["face", "datum", "origin"], value: value ?? null,
    inTurn: true, showIf: only(way),
    hint: "Cliquez une face plane, ou un plan dans la vue ou l'arbre" });
  return [{ label: "Référence", rows: [
    { type: "select", key: "by", options: byOptions,
      value: by ?? (isAxis ? (edge ? "edge" : "Z") : "vertex") },
    { type: "selection", key: "edge", accepts: ["edges"], value: edge,
      hint: isAxis ? "Cliquez une arête droite ou circulaire"
        : "Cliquez une arête circulaire",
      showIf: only("edge", "center") },
    ...(isAxis ? [
      pointZone("point1", "Premier point", points[0], "points"),
      pointZone("point2", "Deuxième point", points[1], "points"),
      planeZone("plane1", "Premier plan", planes[0], "planes"),
      planeZone("plane2", "Second plan", planes[1], "planes"),
      planeZone("plane", "Plan", planes[0], "normal"),
      pointZone("through", "Point", points[0], "normal"),
      { type: "selection", key: "face", accepts: ["face"], value: face,
        hint: "Cliquez une face cylindrique ou conique",
        showIf: only("cylinder") },
    ] : [
      { type: "selection", key: "vertex", accepts: ["vertex"], value: vertex,
        hint: "Cliquez près d'un coin de la pièce", showIf: only("vertex") },
      ...(kind === "point" ? [{ type: "selection", key: "face",
        accepts: ["face"], value: face, hint: "Cliquez une face",
        showIf: only("face") }] : []),
      ...["x", "y", "z"].map((axis, i) => ({
        type: "number", key: axis, label: axis.toUpperCase(), value: point[i],
        unit: "mm", showIf: only("xyz") })),
    ]),
  ] }];
}

/** Un point ou un plan du moteur → la valeur de sa zone : coordonnées
 *  d'un sommet, numéro d'une face, plan d'origine, ou élément de
 *  référence (`kind` : le genre de son choix). */
function pickOf(item, kind) {
  if (Array.isArray(item)) {
    const [x, y, z] = item;
    return { kind: "vertex", x, y, z };
  }
  if (Number.isInteger(item)) return { kind: "face", face: item };
  if (typeof item === "string") return originPick(item);
  return item?.datum ? { kind, name: item.datum,
                         label: item.label ?? item.datum } : null;
}

/** … et la valeur d'une zone → l'élément du moteur, null si vide. */
function itemOf(pick) {
  switch (pick?.kind) {
    case "vertex": return [pick.x, pick.y, pick.z];
    case "face": return pick.face;
    case "origin": return pick.plane;
    case "datum":
    case "refpoint": return { datum: pick.name };
    default: return null;
  }
}

/** Valeurs du panneau d'un axe, d'un point ou d'un repère réédité
 *  (`spec` : sa ligne `reference` de l'arbre). */
export function referenceSpecValues(spec) {
  const face = (id) => (Number.isInteger(id) ? { kind: "face", face: id } : null);
  const edge = Number.isInteger(spec?.edge)
    ? { kind: "edges", edges: [spec.edge] } : null;
  if (spec?.kind === "axis") {
    if (spec.points) {
      return { by: "points", points: spec.points.map(
        (item) => pickOf(item, "refpoint")) };
    }
    if (spec.planes) {
      return { by: "planes", planes: spec.planes.map(
        (item) => pickOf(item, "datum")) };
    }
    if (spec.normal) {
      return { by: "normal", planes: [pickOf(spec.normal[0], "datum")],
               points: [pickOf(spec.normal[1], "refpoint")] };
    }
    if ("cylinder" in spec) return { by: "cylinder", face: face(spec.cylinder) };
    return { by: spec.axis ?? "edge", edge };
  }
  if (Array.isArray(spec?.vertex)) {
    const [x, y, z] = spec.vertex;
    return { by: "vertex", vertex: { kind: "vertex", x, y, z } };
  }
  if ("face" in (spec ?? {})) return { by: "face", face: face(spec.face) };
  if ("edge" in (spec ?? {})) return { by: "center", edge };
  return { by: "xyz", point: spec?.point ?? [0, 0, 0] };
}

/** Le même appui ? Un élément de référence se compare par son nom. */
function sameSupport(a, b) {
  if (Array.isArray(a)) {
    return Array.isArray(b) && a.length === b.length
      && a.every((item, i) => sameSupport(item, b[i]));
  }
  return a?.datum && b?.datum ? a.datum === b.datum : sameValue(a, b);
}

/** Ce qui change à la réédition d'un axe, d'un point ou d'un repère : `{}`
 *  si c'est le même appui, `{ clé: valeur }` sinon, null s'il manque le
 *  choix. */
export function referenceEditValues(kind, v, spec) {
  const built = referenceBuild(kind, v);
  if (!built) return null;
  const [[key, value]] = Object.entries(built.params);
  return sameSupport(value, spec?.[key]) ? {} : { [key]: value };
}

/** Ce qui définit l'axe du panneau : { clé: valeur }, null à cliquer. */
function axisParams(v) {
  const both = (key, ...picks) => {
    const items = picks.map(itemOf);
    return items.some((item) => item === null) ? null : { [key]: items };
  };
  switch (v.by) {
    case "edge": {
      const edge = v.edge?.edges?.[0];
      return edge == null ? null : { edge };
    }
    case "points": return both("points", v.point1, v.point2);
    case "planes": return both("planes", v.plane1, v.plane2);
    case "normal": return both("normal", v.plane, v.through);
    case "cylinder": return Number.isInteger(v.face?.face)
      ? { cylinder: v.face.face } : null;
    default: return { axis: v.by };
  }
}

/** Paramètres d'un panneau → { op, params }, ou null s'il manque le choix. */
export function referenceBuild(kind, v) {
  if (kind === "axis") {
    const params = axisParams(v);
    return params && { op: "add_datum_axis", params };
  }
  const op = kind === "point" ? "add_datum_point" : "add_datum_cs";
  if (v.by === "vertex") {
    return v.vertex?.kind === "vertex"
      ? { op, params: { vertex: [v.vertex.x, v.vertex.y, v.vertex.z] } } : null;
  }
  if (v.by === "center") {
    const edge = v.edge?.edges?.[0];
    return edge == null ? null : { op, params: { edge } };
  }
  if (v.by === "face") {
    return Number.isInteger(v.face?.face)
      ? { op, params: { face: v.face.face } } : null;
  }
  const point = [num(v.x), num(v.y), num(v.z)];
  return point.every(Number.isFinite) ? { op, params: { point } } : null;
}

/** Le dessin d'un axe, d'un point ou d'un repère (`shape`) à son
 *  `placement` (matrice 4 × 4 par lignes) : dans la vue comme en aperçu.
 *  `reach` : la demi-longueur d'un axe ; `color` : celle d'un axe, d'un
 *  point. */
export function referenceObject(THREE, { shape, placement }, { reach, color }) {
  const line = (points, tint, dashed = false) => {
    const geometry = new THREE.BufferGeometry().setFromPoints(
      points.map((p) => new THREE.Vector3(...p)));
    const material = dashed
      ? new THREE.LineDashedMaterial({ color: tint, dashSize: 3, gapSize: 2 })
      : new THREE.LineBasicMaterial({ color: tint });
    const segment = new THREE.Line(geometry, material);
    if (dashed) segment.computeLineDistances();
    return segment;
  };
  const holder = new THREE.Group();
  holder.matrixAutoUpdate = false;
  holder.matrix.set(...placement);
  if (shape === "axis") {
    // Un axe court le long de son Z local.
    holder.add(line([[0, 0, -reach], [0, 0, reach]], color, true));
  } else if (shape === "point") {
    const geometry = new THREE.BufferGeometry().setFromPoints(
      [new THREE.Vector3()]);
    holder.add(new THREE.Points(geometry, new THREE.PointsMaterial(
      { color, size: 9, sizeAttenuation: false })));
  } else {
    const size = reach / 3;
    holder.add(line([[0, 0, 0], [size, 0, 0]], 0xd9534f),
      line([[0, 0, 0], [0, size, 0]], 0x5cb85c),
      line([[0, 0, 0], [0, 0, size]], 0x4a90d9));
  }
  return holder;
}

export function installRefGeometry(ctx) {
  const { THREE, scene, sceneTheme } = ctx;
  let group = null;

  function clear() {
    if (!group) return;
    group.traverse((obj) => {
      obj.geometry?.dispose();
      obj.material?.dispose();
    });
    scene.remove(group);
    group = null;
  }

  let drawn = []; // ce qui se clique : { pick, ends, object }
  let hovered = null;
  let picked = new Set();

  /** Teinte l'axe ou le point survolé, et ceux que le panneau retient. */
  function paint() {
    for (const { pick, object } of drawn) {
      const strong = pick.name === hovered || picked.has(pick.name);
      object.traverse((part) => part.material?.color?.set(
        strong ? sceneTheme.selection : sceneTheme.accent));
    }
  }

  /** Redessine les axes, points et repères de l'arbre. */
  function draw(tree) {
    clear();
    drawn = [];
    const items = referenceItems(tree);
    // Créés par l'utilisateur : toujours visibles (la case « Plans de
    // référence » ne vise que les trois plans d'origine).
    if (!items.length) return;
    const { radius } = ctx.partCenterRadius();
    const reach = Math.max(radius * 1.2, 40);
    group = new THREE.Group();
    group.name = "reference-geometry";
    for (const item of items) {
      const object = referenceObject(THREE, item,
        { reach, color: sceneTheme.accent });
      group.add(object);
      const pick = referencePick(item);
      if (pick) {
        const ends = item.shape === "axis" ? [[0, 0, -reach], [0, 0, reach]]
          : [[0, 0, 0]];
        drawn.push({ pick, object, ends: ends.map(
          (at) => new THREE.Vector3(...at).applyMatrix4(object.matrix)) });
      }
    }
    scene.add(group);
    paint();
  }

  /** L'axe ou le point de référence sous le pointeur que prend le panneau
   *  ouvert, null sinon. Une arête de la pièce, visée de plus près, passe
   *  avant l'axe. */
  function under(event) {
    const wanted = drawn.filter(({ pick }) => ctx.panel.accepts(pick.kind)
      && !(pick.kind === "refaxis" && ctx.hoveredEdgeGroup >= 0));
    if (!wanted.length) return null;
    return nearestReference(wanted.map((item) => ({ pick: item.pick,
      ends: item.ends.map((end) => ctx.worldToScreen(end)) })),
    { x: event.clientX, y: event.clientY })?.pick ?? null;
  }

  /** Le survol : l'élément visé se teinte, le pointeur l'annonce. */
  function hover(event) {
    const pick = ctx.sketchMode.active ? null : under(event);
    const { style } = ctx.renderer.domElement;
    if ((pick?.name ?? null) !== hovered) {
      hovered = pick?.name ?? null;
      paint();
      if (!pick && ctx.hoveredGroup < 0) style.cursor = "";
    }
    if (pick) style.cursor = "pointer";
  }

  /** Ceux que retiennent les zones du panneau restent teintés. */
  function mark(items) {
    picked = new Set((items ?? []).filter(
      (item) => item.kind === "refaxis" || item.kind === "refpoint")
      .map((item) => item.name));
    paint();
  }

  /** `typed` : la saisie que le moteur vient de refuser. */
  function open(kind, typed) {
    const edges = ctx.currentSelection(["edges"]);
    const face = ctx.currentSelection(["face"]);
    const titles = { axis: "Axe de référence", point: "Point de référence",
                     cs: "Repère" };
    const groups = referenceGroups(kind, kind === "axis" ? { edge: edges }
      : kind === "point" && face ? { by: "face", face } : {});
    const { build } = creationEquations(
      groups, (v) => referenceBuild(kind, v),
      equationSource(ctx.call, ctx.panel));
    const show = () => ctx.panel.open({
      icon: REFERENCE_ICONS[kind],
      title: t(titles[kind]),
      groups,
      // Aperçu : l'élément se dessine là où il se posera.
      onChange: (v) => ctx.schedulePreview(build(v)),
      onPreview: (on, v) => ctx.schedulePreview(on ? build(v) : null),
      onApply: (v) => {
        ctx.clearGhost();
        const built = build(v);
        if (!built) {
          ctx.say(t("Choisissez d'abord ce qui porte l'élément"), true);
          return;
        }
        const made = ctx.call(built.op, built.params);
        made.catch(() => { if (!ctx.panel.active) open(kind, v); });
        ctx.refresh(made);
      },
    });
    ctx.featureCommand(() => {
      show();
      if (typed) ctx.panel.restore(typed);
    });
  }

  for (const [id, kind] of [["btn-datum-axis", "axis"],
    ["btn-datum-point", "point"], ["btn-datum-cs", "cs"]]) {
    document.getElementById(id)?.addEventListener("click", () => open(kind));
  }

  return { draw, hover, under, mark };
}
