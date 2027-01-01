// Arbre de création, volet flottant et renommage.
// Les sélections (`lastTree`, esquisse, plan, surface) restent dans main.js.

import { t } from "./i18n.js";
import { iconSrc } from "./icons.js";
import { withEquations } from "./equations.js";
import { num } from "./num.js";
import { pendingHint } from "./panel.js";
import { arcAngles } from "./geom2d.js";
import {
  barSlots, barStepTarget, sameBarTarget, sketchTreeLabel,
  splitHistoryAroundBar,
} from "./history.js";
import { filterTreeLines } from "./treefilter.js";
import { featureDrop } from "./treedrop.js";
import { renameClickAction } from "./rename.js";
import {
  chamferRows, chamferFieldValue, chamferEditValues, chamferProblem,
  draftEditGroups, draftEditValues, draftFacesValues, dressupPick, dressupPickValues,
  fullRoundZone,
  moveFaceEditValues, moveFaceGroups, moveFaceProblem, moveFaceZone,
  wrapEditValues, wrapFaceRow, wrapGroups, wrapProblem,
  filletEditRows, filletEditValues, shellFacesPick, shellFacesValues,
  holePositionValues, holePositions, holePositionsPick,
  holePositionsRow, holeProblem, textEditValues, textRows,
  revolutionGroups, revolutionEditValues, revolutionProblem,
  revolvedLeaveProblem, thinEditInitial,
  extrudeEditInitial, extrudeEditProblem, extrudeEditValues, extrudeGroups,
  bodyChoiceGroups, bodyChoiceValues, extrudeMergeProblem,
  loftEndGroups, loftGuideGroup, loftOptionRows, loftOptionValues, loftProfilesPick, loftProfilesValues,
  sweepEditValues, sweepOptionGroups, sweepProblem, sweepProfileRows, sweptPick,
  holeEditInitial, holeEditValues, holeGroups, shellEditGroups,
  shellEditValues, shellOpeningValues,
  checkedContours, contourGroup, vertexChamferEditValues, vertexChamferPick,
  vertexChamferPointValues, vertexChamferRow, vertexChamferRows,
  ribEditValues, ribGroups,
  REMOVE_BODIES_NOTE, removeBodiesGroups, removeBodiesParams,
  patternEditGroups, patternEditValues, patternFeaturesPick,
  patternFeaturesValues, patternSourcesPick, tableOffsetsGroup,
  tableOffsetsValues, patternSourcesValues,
  curvePatternGroups, curvePatternPicks, curvePatternProblem,
  curvePatternValues, patternCurvePick, patternCurveRow,
  drivenSkipGroup, drivenSkipValues, fillFaceGroup, fillPatternGroups,
  fillPatternPicks, fillPatternProblem, fillPatternValues,
  BODY_PATTERN_TYPES, bodyZoneRow,
  BODIES_MISSING, bodyOpBodiesValues, bodyOpEditGroups, bodyOpIcon,
  bodyOpEditValues, bodyOpEditZone, bodyOpProblem, edgeAtRank, edgePick,
  COMBINE_MISSING, COMBINE_NOTE, COMBINE_TYPES, combineEditValues,
  combineToolRows,
  cutOptionValues, extendPick, extendTargetValues, filletEdgesPick,
  filletEdgesValues, flattenEditValues, freeformEditValues,
  helixCurveEditValues, helixCurveRows, intersectionEditValues,
  ownSketchPick, planarEditValues, projectEditValues, projectTargetPick,
  contourPick, contourValues, signedEditValues,
  deletedFacesPick, deletedFacesValues, shapePick, splitEditValues,
  surfaceFacePick, untrimEditValues, midEditValues, replaceFaceValues,
  sewEditValues,
  sourceEditValues, surfacePick, trimEditValues, trimKeepPick,
  repeatFeaturesRow, repeatFeaturesValues, repeatModeRow, repeatModeValues,
} from "./features.js";
import { isGraphFeature, isRepeatFeature } from "./graph.js";
import {
  sketchFaceValues, sketchPlaneChoice, sketchPlaneOptions, sketchPlaneValues,
} from "./sketchplane.js";
import { changedZones, zoneGroup, zonesOf } from "./sketchzones.js";
import { FILE_STATES } from "./insertedparts.js";
import { featureEditor, isFrozen, surfaceEditor } from "./editkind.js";
import {
  REFERENCE_ICONS,
  datumPlaneEditValues,
  datumPlaneGroups,
  datumPlaneProblem,
  datumPlaneSpecValues,
  referenceEditValues,
  referenceGroups,
  referenceSpecValues,
  originPick,
} from "./refgeom.js";
import { referencePick } from "./refpicks.js";
import { solidParam } from "./contextmenu.js";
import { readScene } from "./theme.js";

const sceneTheme = readScene();

// Rôles de la table icons.js : même rôle que la commande qui crée
// l'élément. Le graphe garde, lui, les fichiers d'avant.
export const TREE_ICONS = {
  sketch: "Sketcher_Sketch",
  pad: "nodes_extrude",
  pocket: "pocket",
  fillet: "fillet",
  chamfer: "chamfer",
  revolution: "revolve",
  groove: "groove",
  mirror: "mirror",
  linear_pattern: "linear_pattern",
  polar_pattern: "polar_pattern",
  thickness: "shell",
  draft: "draft",
  hole: "hole",
  datum_plane: "plane",
  datum_axis: "datum_axis",
  datum_point: "datum_point",
  datum_cs: "datum_cs",
  loft: "loft",
  loft_cut: "PartDesign_SubtractiveLoft",
  sweep: "sweep",
  sweep_cut: "PartDesign_SubtractivePipe",
  helix: "nodes_helix",
  boolean: "boolean",
  rib: "rib",
  remove_bodies: "remove_bodies",
  body: "body",
  surface_extrude: "nodes_extrude",
  surface_revolve: "revolve",
  surface_loft: "loft",
  shape: "body",
  surface_offset: "body",
  component: "insert",
};

// Ligne d'un réseau de corps (le réseau, la base de chaque copie), par genre.
const BODY_PATTERN_ICONS = {
  linear: "linear_pattern",
  polar: "polar_pattern",
  mirror: "mirror",
};

// Icônes des surfaces dans l'arbre, par genre d'objet (type_key).
const SURFACE_ICONS = {
  surface_extrude: "surface_extrude",
  surface_revolve: "surface_revolve",
  surface_loft: "surface_loft",
  surface_sweep: "surface_sweep",
  surface_planar: "surface_planar",
  surface_offset: "surface_offset",
  surface_fill: "surface_fill",
  surface_extend: "surface_extend",
  surface_trim: "surface_trim",
  surface_boundary: "surface_boundary",
  surface_ruled: "surface_ruled",
  surface_fillet: "surface_fillet",
  curve_intersection: "curve_intersection",
  curve_project: "curve_project",
  binder: "curve_composite",
  curve_helix: "nodes_helix",
  surface_radiate: "surface_radiate",
};

/** Libellé et unité d'une cote rééditable, par clé neutre (`key` de
 *  get_params, table PARAM_KEYS d'engine/vocab.py). */
export const PARAM_LABELS = {
  length: ["Profondeur", "mm"],
  lengthFwd: ["Longueur", "mm"],
  pitch: ["Pas", "mm"],
  height: ["Hauteur", "mm"],
  radius: ["Rayon", "mm"],
  size: ["Hauteur", "mm"],   // un texte
  twist: ["Torsion", "°"],
  size2: ["Seconde distance", "mm"],
  angle: ["Angle", "°"],
  thinT: ["Épaisseur", "mm"],
  thinT2: ["Épaisseur côté 2", "mm"],
  thinCapT: ["Épaisseur des extrémités", "mm"],
  thickness: ["Épaisseur", "mm"],
  thickness2: ["Épaisseur côté 2", "mm"],
  capThickness: ["Épaisseur des extrémités", "mm"],
  value: ["Épaisseur", "mm"],
  distance: ["Distance", "mm"],
  count: ["Nombre d'occurrences", ""],
  count2: ["Occurrences (direction 2)", ""],
  diameter: ["Diamètre", "mm"],
  depth: ["Profondeur", "mm"],
  cutDiameter: ["Ø lamage/fraisage", "mm"],
  cutDepth: ["Profondeur du lamage", "mm"],
  threadDepth: ["Profondeur du filetage", "mm"],
  // Les réglages sans propriété FreeCAD (engine/driven.py).
  offset: ["Décalage", "mm"],
  start_offset: ["Décalage du départ", "mm"],
  taper: ["Dépouille", "°"],
  taper2: ["Dépouille (direction 2)", "°"],
  length2: ["Profondeur (direction 2)", "mm"],
  at: ["Position sur la courbe", "%"],
  x: ["X", "mm"],
  y: ["Y", "mm"],
  z: ["Z", "mm"],
  dx: ["Déplacement X", "mm"],
  dy: ["Déplacement Y", "mm"],
  dz: ["Déplacement Z", "mm"],
  copies: ["Copies", ""],
  factor: ["Facteur", ""],
  fx: ["Facteur X", ""],
  fy: ["Facteur Y", ""],
  fz: ["Facteur Z", ""],
  spacing: ["Pas", "mm"],
  margin: ["Marge au bord", "mm"],
  turn: ["Rotation du texte", "°"],
};

/** Une clé que deux genres partagent sous deux noms : la longueur d'une
 *  surface extrudée n'est pas une profondeur. */
const PARAM_LABELS_BY_KIND = {
  surface_extrude: { length: ["Longueur", "mm"] },
  chamfer: { size: ["Distance", "mm"] },
  polar_pattern: { angle: ["Angle total", "°"] },
  linear_pattern: { length: ["Distance", "mm"],
                    length2: ["Distance (direction 2)", "mm"] },
  body_pattern: { length: ["Distance", "mm"],
                  length2: ["Distance (direction 2)", "mm"],
                  angle: ["Angle total", "°"] },
  revolution: { angle2: ["Angle (direction 2)", "°"] },
  groove: { angle2: ["Angle (direction 2)", "°"] },
};

/** Libellés des cotes d'un genre (`type_key`), clé neutre -> [libellé, unité]. */
export function paramLabels(typeKey) {
  return { ...PARAM_LABELS, ...(PARAM_LABELS_BY_KIND[typeKey] ?? {}) };
}

const AXES = ["X", "Y", "Z"];

/** Un réglage nommé par son chemin (engine/driven.py) : la distance 1 d'un
 *  chanfrein de sommet, le rayon de l'arête 3 d'un congé… ; null sinon. */
function pathLabel(key) {
  const [table, item, leaf] = String(key).split(".");
  if (leaf === undefined && item === undefined) return null;
  const n = Number(item);
  if (table === "distances") return [t("Distance {n}", { n: n + 1 }), "mm"];
  if (table === "point") return [AXES[n] ?? item, "mm"];
  if (table === "offsets") {
    return [`P${n + 1} · ${AXES[leaf] ?? leaf}`, "mm"];
  }
  if (table === "pushes") return [`P${n + 1} · ${t("Hauteur")}`, "mm"];
  if (table !== "radii" && table !== "thicknesses") return null;
  const id = { n: item.slice(1) };
  const element = item[0] === "f" ? t("Face {n}", id) : t("Arête {n}", id);
  const what = table === "thicknesses" ? "Épaisseur"
    : leaf === "radius2" ? "Rayon de fin" : "Rayon";
  return [`${t(what)} · ${element}`, "mm"];
}

/** [libellé, unité] d'une cote ; la clé elle-même si aucune table ne la nomme. */
export function paramLabel(typeKey, key) {
  return PARAM_LABELS_BY_KIND[typeKey]?.[key] ?? PARAM_LABELS[key]
    ?? pathLabel(key) ?? [key, "mm"];
}

const DIM_LABELS = {
  distance: "Distance", distance_x: "Distance horizontale",
  distance_y: "Distance verticale", radius: "Rayon", diameter: "Diamètre",
  angle: "Angle",
};

/** Le nom d'une ligne du tableau des configurations. Une cote d'esquisse
 *  prend le nom qu'on lui a donné, sinon son rang et son type. */
export function configRowLabel(row) {
  if (row.dim) {
    const name = row.dim.name || t("Cote {n}", { n: row.dim.rank });
    return `${row.label} · ${name} · ${t(DIM_LABELS[row.dim.kind])}`;
  }
  return row.param
    ? `${row.label} · ${t(paramLabel(row.type_key, row.param)[0])}` : row.label;
}

/** Branche l'arbre. Les fonctions renvoyées sont celles que le reste
 *  de l'application appelle déjà. */
export function installTree(ctx) {
  const {
    THREE, scene, treeEl, panel,
    say, call, refresh, refreshAny,
    disposeSubtree, hexColor, partCenterRadius,
    repaintEdges, repaintGroups, repaintSurfaces, sketchHighlightMaterial,
    updatePlaneVisibility, pickPlane, schedulePreview,
    findFeatureInTree, updateEditMode, toggleOrigin, openEquationsPanel,
    clearAssemblyView, closeGraph, enterGraphFeature, syncGraphFromTree,
  } = ctx;

  // ---------- arbre en surimpression pendant une commande ----------
  // Le panneau prend la place de l'arbre : l'arbre (le même élément, avec
  // ses écouteurs) passe dans un volet en haut à gauche de la vue, pour y
  // cliquer une fonction, une esquisse ou un plan pendant la commande.

  const treeFlyout = document.getElementById("tree-flyout");
  const treeFilterEl = document.getElementById("tree-filter");
  const treeFlyoutBody = document.getElementById("tree-flyout-body");
  const TREE_FLYOUT_KEY = "freesolid.treeFlyoutOpen";

  function updateTreeFlyout() {
    if (!treeFlyout) return;
    const tree = document.getElementById("tree");
    if (panel.active) {
      if (tree.parentElement !== treeFlyoutBody) treeFlyoutBody.appendChild(tree);
      treeFlyout.hidden = false;
    } else {
      const aside = document.querySelector("aside");
      if (tree.parentElement !== aside) {
        aside.insertBefore(tree, document.getElementById("panel"));
      }
      treeFlyout.hidden = true;
    }
    // Le filtre se masque pendant une commande, et ne filtre plus.
    if (treeFilterEl && treeFilterEl.hidden !== panel.active) {
      treeFilterEl.hidden = panel.active;
      if (treeFilterEl.value.trim() && ctx.lastTree) renderTree(ctx.lastTree);
    }
  }

  function setTreeFlyoutOpen(open) {
    treeFlyout?.classList.toggle("collapsed", !open);
    try { localStorage.setItem(TREE_FLYOUT_KEY, open ? "1" : "0"); } catch { /* ok */ }
  }

  document.getElementById("tree-flyout-toggle")?.addEventListener("click", () =>
    setTreeFlyoutOpen(treeFlyout.classList.contains("collapsed")));
  setTreeFlyoutOpen((() => {
    try { return localStorage.getItem(TREE_FLYOUT_KEY) !== "0"; } catch { return true; }
  })());


  // ---------- plans de référence (vue + sélection d'esquisse) ----------
  // Comme dans les modeleurs courants, un plan de référence reste dessiné
  // dans la vue (sauf masqué) et s'y choisit d'un clic (picking.js lit
  // `ctx.datumMeshes`). Le survol — de sa ligne ou dans la vue — et la
  // sélection le soulignent ; un plan masqué ne se montre qu'alors.

  let datumGroup = null;
  ctx.datumMeshes = [];

  function datumStyle(name, hover, selected) {
    if (name === selected) {
      return { color: sceneTheme.selection, fill: 0.18, border: 0.95 };
    }
    if (name === hover) return { color: sceneTheme.accent, fill: 0.16, border: 0.9 };
    return { color: sceneTheme.accent, fill: 0.05, border: 0.45 };
  }

  /** Rectangle d'un plan de référence, dans son repère : l'emprise de la
   *  pièce projetée sur lui, avec une marge — comme dans les modeleurs
   *  courants. Sans pièce, un carré de 60 mm autour de son origine. */
  function datumExtent(box, matrix) {
    if (box.isEmpty()) return { cx: 0, cy: 0, width: 60, height: 60 };
    const inverse = matrix.clone().invert();
    const local = new THREE.Box3();
    for (const x of [box.min.x, box.max.x]) {
      for (const y of [box.min.y, box.max.y]) {
        for (const z of [box.min.z, box.max.z]) {
          local.expandByPoint(new THREE.Vector3(x, y, z).applyMatrix4(inverse));
        }
      }
    }
    const width = local.max.x - local.min.x;
    const height = local.max.y - local.min.y;
    const margin = Math.max(width, height, 10) * 0.1;
    return { cx: (local.min.x + local.max.x) / 2,
             cy: (local.min.y + local.max.y) / 2,
             width: width + 2 * margin, height: height + 2 * margin };
  }

  function refreshDatumGhost(hoverFeature) {
    if (datumGroup) {
      disposeSubtree(datumGroup);
      scene.remove(datumGroup);
      datumGroup = null;
    }
    ctx.datumMeshes = [];
    const hover = hoverFeature?.name ?? ctx.hoveredDatum?.name ?? null;
    const selected = ctx.selectedDatumFeature?.name ?? null;
    const datums = (ctx.lastTree?.features ?? []).filter((f) =>
      f.type_key === "datum_plane" && !f.body && f.placement
      && !f.rolled_back && !f.suppressed
      && (!f.hidden || f.name === hover || f.name === selected));
    if (hoverFeature?.placement
        && !datums.some((f) => f.name === hoverFeature.name)) {
      datums.push(hoverFeature);
    }
    if (!datums.length) return;
    const box = new THREE.Box3();
    for (const mesh of [ctx.partMesh, ...(ctx.othersMeshes ?? [])]) {
      if (mesh?.geometry) box.expandByObject(mesh);
    }
    datumGroup = new THREE.Group();
    for (const feature of datums) {
      const style = datumStyle(feature.name, hover, selected);
      const holder = new THREE.Group();
      holder.matrixAutoUpdate = false;
      holder.matrix.set(...feature.placement);
      const { cx, cy, width, height } = datumExtent(box, holder.matrix);
      const fillMaterial = new THREE.MeshBasicMaterial({
        color: style.color, transparent: true, opacity: style.fill,
        side: THREE.DoubleSide, depthWrite: false });
      fillMaterial.userData.own = true;
      const fill = new THREE.Mesh(
        new THREE.PlaneGeometry(width, height), fillMaterial);
      fill.position.set(cx, cy, 0);
      fill.userData.datum = { name: feature.name, label: feature.label,
                              placement: feature.placement };
      const borderMaterial = new THREE.LineBasicMaterial(
        { color: style.color, transparent: true, opacity: style.border });
      borderMaterial.userData.own = true;
      const border = new THREE.LineSegments(
        new THREE.EdgesGeometry(fill.geometry), borderMaterial);
      border.position.copy(fill.position);
      holder.add(fill, border);
      datumGroup.add(holder);
      ctx.datumMeshes.push(fill);
    }
    scene.add(datumGroup);
    datumGroup.updateMatrixWorld(true);
  }

  /** Choisit un plan de référence (ligne de l'arbre, ou clic dans la
   *  vue avec `toggle: false` : un second clic le garde choisi). */
  function onDatumRow(feature, { toggle = true } = {}) {
    // Un panneau qui attend un plan (celui d'une symétrie) le prend.
    if (panel.notifyPick("datum",
      { kind: "datum", name: feature.name, label: feature.label })) return;
    cancelPendingSurfaceClick();
    clearSketchSelection({ quiet: true });
    clearSurfaceSelection({ quiet: true });
    ctx.selectedDatumFeature =
      toggle && ctx.selectedDatumFeature?.name === feature.name
        ? null
        : { name: feature.name, placement: feature.placement };
    if (ctx.selectedDatumFeature) {
      ctx.selectedPlane = null;
      ctx.selectedFaceId = null;
      repaintGroups();
      updatePlaneVisibility();
    }
    refreshDatumGhost(null);
    if (ctx.lastTree) renderTree(ctx.lastTree);
    say(ctx.selectedDatumFeature
      ? t("{f} choisi — cliquez Esquisse pour dessiner dessus",
        { f: feature.label })
      : "Plan de référence désélectionné");
  }

  function treeIcon(file) {
    const img = document.createElement("img");
    img.src = iconSrc(file);
    img.alt = "";
    return img;
  }

  const expandedFeatures = new Set(); // les fonctions dépliées (persiste)
  // Arbre à plat (Affichage) : choix gardé d'une session à l'autre.
  const FLAT_TREE_KEY = "freesolid.flatTree";
  let flatTree = (() => {
    try { return localStorage.getItem(FLAT_TREE_KEY) === "1"; } catch { return false; }
  })();
  let barSelected = false; // barre cliquée : ↑/↓ la déplacent
  let barState = { slots: [], current: -1 }; // positions du dernier rendu
  let afterBarNames = new Set(); // lignes reculées du dernier rendu
  let previousBarTarget = null; // position d'avant le dernier déplacement

  /** Texte du filtre ; vide pendant une commande (champ masqué). */
  function treeFilterText() {
    return panel.active ? "" : (treeFilterEl?.value ?? "").trim();
  }

  /** Dépliée : à la main, ou tout l'arbre pendant le filtre. */
  function isExpanded(name) {
    return expandedFeatures.has(name) || !!treeFilterText();
  }
  const folderState = Object.create(null); // dossiers tête, mémoire de session
  const folderPrevCounts = Object.create(null); // compteurs du rendu précédent
  let sketchClickTimer = null;
  let surfaceClickTimer = null;

  /** Clic simple (éventuellement différé pour laisser passer le double-clic). */
  function onSketchRowClick(feature) {
    clearTimeout(sketchClickTimer);
    sketchClickTimer = setTimeout(() => selectSketch(feature), 280);
  }

  function onSketchRowDblClick(feature) {
    clearTimeout(sketchClickTimer);
    sketchClickTimer = null;
    // Entrer en édition sans passer par le toggle de sélection.
    clearSketchSelection({ quiet: true });
    if (ctx.lastTree) renderTree(ctx.lastTree);
    editFeature(feature);
  }

  function clearSketchHighlight() {
    if (!ctx.sketchHighlightGroup) return;
    scene.remove(ctx.sketchHighlightGroup);
    disposeSubtree(ctx.sketchHighlightGroup);
    ctx.sketchHighlightGroup = null;
  }

  function drawSketchHighlight(state) {
    clearSketchHighlight();
    if (!state?.entities?.length) return;
    const group = new THREE.Group();
    group.renderOrder = 25;
    group.matrixAutoUpdate = false;
    group.matrix.set(...state.placement);
    for (const entity of state.entities) {
      let points = null;
      if (entity.type === "line") {
        points = [
          new THREE.Vector3(entity.p1[0], entity.p1[1], 0),
          new THREE.Vector3(entity.p2[0], entity.p2[1], 0)];
      } else if (entity.type === "circle") {
        points = [];
        for (let i = 0; i <= 48; i++) {
          const a = (i / 48) * Math.PI * 2;
          points.push(new THREE.Vector3(
            entity.c[0] + entity.r * Math.cos(a),
            entity.c[1] + entity.r * Math.sin(a), 0));
        }
      } else if (entity.type === "arc") {
        const { a1, a2 } = arcAngles(entity);
        points = [];
        for (let i = 0; i <= 32; i++) {
          const a = a1 + (i / 32) * (a2 - a1);
          points.push(new THREE.Vector3(
            entity.c[0] + entity.r * Math.cos(a),
            entity.c[1] + entity.r * Math.sin(a), 0));
        }
      } else if (entity.type === "poly" && entity.points?.length > 1) {
        points = entity.points.map((p) => new THREE.Vector3(p[0], p[1], 0));
      }
      if (!points) continue;
      const line = new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(points),
        sketchHighlightMaterial);
      line.renderOrder = 25;
      group.add(line);
    }
    scene.add(group);
    ctx.sketchHighlightGroup = group;
  }

  function sketchConsumerLabel(tree, sketchName) {
    for (const feature of tree?.features ?? []) {
      for (const child of feature.children ?? []) {
        if (child.name === sketchName) return feature.label;
      }
    }
    return null;
  }

  function clearSketchSelection({ quiet = false } = {}) {
    const had = ctx.selectedSketch !== null || ctx.sketchHighlightGroup
      || ctx.sketchInfoOpen;
    ctx.selectedSketch = null;
    clearSketchHighlight();
    if (ctx.sketchInfoOpen) {
      ctx.sketchInfoOpen = false;
      if (panel.active) panel.close({ silent: true });
    }
    if (!had) return;
    if (!quiet && ctx.lastTree) renderTree(ctx.lastTree);
  }

  function cancelPendingSurfaceClick() {
    clearTimeout(surfaceClickTimer);
    surfaceClickTimer = null;
  }

  function surfaceRecord(ref) {
    const name = ref?.name;
    if (!name) return null;
    return (ctx.lastTree?.surfaces ?? []).find((s) => s.name === name) ?? ref;
  }

  function onSurfaceClick(surface) {
    clearTimeout(surfaceClickTimer);
    const target = { name: surface.name, label: surface.label };
    surfaceClickTimer = setTimeout(() => selectSurface(target), 280);
  }

  function onSurfaceDblClick(ref) {
    cancelPendingSurfaceClick();
    const surface = surfaceRecord(ref);
    if (!surface) return;
    clearSurfaceSelection({ quiet: true });
    if (ctx.lastTree) renderTree(ctx.lastTree);
    editSurface(surface);
  }

  function clearSurfaceSelection({ quiet = false } = {}) {
    const had = ctx.selectedSurface !== null;
    ctx.selectedSurface = null;
    repaintSurfaces();
    if (!had) return;
    if (!quiet && ctx.lastTree) renderTree(ctx.lastTree);
  }

  function selectSurface(surface) {
    const pick = { kind: "surface", name: surface.name, label: surface.label };
    if (panel.notifyPick("surface", pick)) return;
    if (ctx.selectedSurface?.name === surface.name) {
      clearSurfaceSelection();
      say("Surface désélectionnée");
      return;
    }
    ctx.selectedPlane = null;
    ctx.selectedDatumFeature = null;
    refreshDatumGhost(null);
    updatePlaneVisibility();
    ctx.selectedFaceId = null;
    ctx.selectedEdges = new Set();
    clearSketchSelection({ quiet: true });
    ctx.selectedSurface = { name: surface.name, label: surface.label };
    if (ctx.lastTree) renderTree(ctx.lastTree);
    repaintGroups();
    repaintEdges();
    repaintSurfaces();
    say(surface.label);
  }

  async function selectSketch(feature) {
    const pick = { kind: "sketch", name: feature.name, label: feature.label };
    if (panel.notifyPick("sketch", pick)) return; // loft/sweep absorbe
    if (ctx.selectedSketch?.name === feature.name) {
      clearSketchSelection();
      say("Esquisse désélectionnée");
      return;
    }
    // Autre sélection d'arbre : un seul focus à la fois.
    ctx.selectedPlane = null;
    ctx.selectedDatumFeature = null;
    refreshDatumGhost(null);
    updatePlaneVisibility();
    cancelPendingSurfaceClick();
    clearSurfaceSelection({ quiet: true });
    ctx.selectedSketch = { name: feature.name, label: feature.label };
    if (ctx.lastTree) renderTree(ctx.lastTree);
    try {
      const state = await call("sketch_state", { sketch: feature.name });
      if (ctx.selectedSketch?.name !== feature.name) return; // course
      drawSketchHighlight(state);
      openSketchInfoPanel(state, feature);
    } catch (error) {
      say(error.message, true);
      clearSketchSelection();
    }
  }

  function openSketchInfoPanel(state, feature) {
    const usedBy = sketchConsumerLabel(ctx.lastTree, feature.name);
    const nEnt = state.entities?.length ?? 0;
    const nCon = state.constraints?.length ?? 0;
    const dof = state.dof;
    const status = state.fullyConstrained
      ? t("totalement contrainte")
      : dof !== null && dof !== undefined
        ? t("{n} degré(s) de liberté", { n: dof })
        : t("état inconnu");
    ctx.sketchInfoOpen = true;
    panel.open({
      icon: "Sketcher_Sketch",
      title: state.label || feature.label,
      noApply: true,
      groups: [{
        label: t("Propriétés"),
        rows: [
          { type: "note",
            text: t("Support : {s}", { s: state.support || "—" }) },
          { type: "note",
            text: t("Entités : {e} — Contraintes : {c}", { e: nEnt, c: nCon }) },
          { type: "note", text: t("État : {s}", { s: status }) },
          { type: "note",
            text: t("Utilisée par : {f}", { f: usedBy ?? t("libre") }) },
        ],
      }],
      actions: [{
        label: t("Modifier"),
        title: t("Modifier l'esquisse"),
        className: "paction",
        onClick: () => editSelectedSketch(feature),
      }],
      onCancel: () => {
        // Fermer / Échap uniquement (open() remplace en silencieux).
        ctx.sketchInfoOpen = false;
        ctx.selectedSketch = null;
        clearSketchHighlight();
        if (ctx.lastTree) renderTree(ctx.lastTree);
      },
    });
  }

  function onPlaneRow(id) {
    if (ctx.planePicking) { pickPlane(id); return; }
    // Un panneau qui prend un plan d'origine (l'axe de deux plans).
    if (panel.notifyPick("origin", originPick(id))) return;
    cancelPendingSurfaceClick();
    clearSketchSelection({ quiet: true });
    clearSurfaceSelection({ quiet: true });
    ctx.selectedPlane = ctx.selectedPlane === id ? null : id;
    if (ctx.selectedPlane !== null) {
      ctx.selectedDatumFeature = null;
      refreshDatumGhost(null);
      if (ctx.selectedFaceId !== null) {
        ctx.selectedFaceId = null;
        repaintGroups();
      }
    }
    updatePlaneVisibility();
    if (ctx.lastTree) renderTree(ctx.lastTree);
    say(ctx.selectedPlane
      ? "Plan choisi — cliquez Esquisse pour dessiner dessus"
      : "Plan désélectionné");
  }

  function dropRolledBackSelection(tree) {
    let dropped = false;
    if (ctx.selectedSurface) {
      const surf = (tree.surfaces ?? []).find(
        (item) => item.name === ctx.selectedSurface.name);
      if (!surf || surf.rolled_back || surf.suppressed) {
        ctx.selectedSurface = null;
        dropped = true;
      }
    }
    if (ctx.selectedSketch) {
      const feat = (tree.features ?? []).find(
        (item) => item.name === ctx.selectedSketch.name);
      if (feat?.type_key === "sketch"
          && (feat.rolled_back || feat.suppressed)) {
        ctx.selectedSketch = null;
        clearSketchHighlight();
        dropped = true;
      }
    }
    if (dropped) {
      ctx.hoveredSurface = null;
      ctx.hoveredSketch = null;
      repaintGroups();
    }
  }

  function rememberFolderCount(key, count) {
    const prev = folderPrevCounts[key];
    if (typeof prev === "number" && count > prev) {
      folderState[key] = true;
    }
    folderPrevCounts[key] = count;
  }

  function folderIsOpen(key, defaultOpen) {
    if (treeFilterText()) return true;
    return Object.prototype.hasOwnProperty.call(folderState, key)
      ? folderState[key]
      : defaultOpen;
  }

  function toggleFolder(key, defaultOpen) {
    folderState[key] = !folderIsOpen(key, defaultOpen);
    if (ctx.lastTree) renderTree(ctx.lastTree);
  }

  function appendFolder(key, label, count, icon, defaultOpen, extra = {}) {
    const open = folderIsOpen(key, defaultOpen);
    const item = document.createElement("li");
    item.className = "folder" + (count === 0 ? " empty" : "");
    item.dataset.folder = key;
    const arrow = document.createElement("span");
    arrow.className = "arrow";
    arrow.textContent = open ? "▾" : "▸";
    arrow.addEventListener("click", (event) => {
      event.stopPropagation();
      toggleFolder(key, defaultOpen);
    });
    item.appendChild(arrow);
    item.appendChild(treeIcon(icon));
    item.appendChild(document.createTextNode(`${label} (${count})`));
    if (extra.title) item.title = extra.title;
    if (extra.clickToggles !== false) {
      item.addEventListener("click", () => toggleFolder(key, defaultOpen));
    }
    if (extra.onDblClick) {
      item.addEventListener("dblclick", (event) => {
        event.stopPropagation();
        extra.onDblClick();
      });
    }
    treeEl.appendChild(item);
    return open;
  }

  /** Ce que le dossier montre d'un solide d'un corps qui en garde
   *  plusieurs : un corps à part, avec son nom, sa couleur et son
   *  masquage. `solid` (son rang) suit les commandes du menu. */
  function solidRowInfo(bodyInfo, solid, index) {
    return {
      ...bodyInfo,
      label: solid.label,
      bodyLabel: bodyInfo.label,
      color: solid.color ?? bodyInfo.color,
      hidden: !!(bodyInfo.hidden || solid.hidden),
      solid: index,
    };
  }

  /** Une ligne du dossier des corps. Toutes les lignes des solides d'un
   *  même corps activent ce corps. */
  function appendBodyRow(bodyInfo) {
    const bodyItem = document.createElement("li");
    const empty = bodyInfo.has_solid !== true;
    bodyItem.className = "body in-folder"
      + (bodyInfo.active ? " active" : "")
      + (empty ? " empty" : "")
      + (bodyInfo.hidden ? " hidden-object" : "");
    bodyItem.appendChild(treeIcon("body"));
    if (hexColor(bodyInfo.color)) {
      const swatch = document.createElement("span");
      swatch.className = "swatch";
      swatch.style.background = bodyInfo.color;
      bodyItem.appendChild(swatch);
    }
    // Le nom : celui de sa dernière fonction, ou celui qu'on lui a donné.
    const suffix = empty ? " — " + t("vide") : "";
    bodyItem.appendChild(document.createTextNode(bodyInfo.label + suffix
      + (bodyInfo.material ? ` · ${bodyInfo.material.name}` : "")
      + (bodyInfo.hidden ? " — " + t("masqué") : "")));
    if (bodyInfo.name) {
      bodyItem.dataset.feat = bodyInfo.name;
      if (Number.isInteger(bodyInfo.solid)) {
        bodyItem.dataset.solid = String(bodyInfo.solid);
      }
      bodyItem.title = bodyInfo.active ? bodyInfo.label
        : `${bodyInfo.label} — ${t("Clic : activer ce corps")}`;
      bodyItem.addEventListener("click", (event) => {
        if (consumeTreeRenameClick(event, bodyItem, bodyInfo)) return;
        // Un panneau attend des corps : la ligne lui donne le sien, comme
        // un clic dans la vue — utile au corps masqué ou enfoui.
        if (panel.notifyPick("body", { kind: "body", name: bodyInfo.name,
          label: bodyInfo.label,
          ...(Number.isInteger(bodyInfo.solid)
            ? { solid: bodyInfo.solid, bodyLabel: bodyInfo.bodyLabel } : {}),
        })) return;
        if (!bodyInfo.active) {
          refresh(call("set_active_body", { body: bodyInfo.name }));
        }
      });
      bodyItem.addEventListener("contextmenu",
        (event) => ctx.openMenu(event, bodyInfo));
    }
    treeEl.appendChild(bodyItem);
  }

  function surfaceIcon(surface) {
    if (isGraphFeature(surface)) return "graph_feature";
    if (surface.curve) return "spline3d";
    if (surface.sketch3d) return "sketch3d";
    if (surface.surface?.kind === "untrim") return "surface_untrim";
    if (surface.surface?.kind === "deleteface") return "surface_delete_face";
    if (surface.surface?.kind === "split") return "surface_split";
    if (surface.surface?.kind === "flatten") return "surface_flatten";
    if (surface.surface?.kind === "freeform") return "surface_freeform";
    return SURFACE_ICONS[surface.type_key] ?? "surface_body";
  }

  function appendSurfaceRow(surface, { inFolder = true, rolledBack = false } = {}) {
    const item = document.createElement("li");
    item.className = "surface" + (inFolder ? " in-folder" : "")
      + (ctx.selectedSurface?.name === surface.name ? " sel" : "")
      + (rolledBack ? " rolled-back" : "")
      + (surface.hidden ? " hidden-object" : "");
    if (!inFolder) {
      item.dataset.hist = surface.name;
      item.dataset.line = surface.name;
    }
    item.dataset.feat = surface.name;
    const children = surface.children ?? [];
    const hasChildren = children.length > 0;
    const arrow = document.createElement("span");
    arrow.className = "arrow";
    arrow.textContent = hasChildren
      ? (isExpanded(surface.name) ? "▾" : "▸") : "";
    if (hasChildren) {
      arrow.addEventListener("click", (event) => {
        event.stopPropagation();
        if (!expandedFeatures.delete(surface.name)) {
          expandedFeatures.add(surface.name);
        }
        renderTree(ctx.lastTree);
      });
    }
    item.appendChild(arrow);
    item.appendChild(treeIcon(surfaceIcon(surface)));
    item.appendChild(document.createTextNode(surface.label));
    if (surface.consumed) {
      // Remplacée par une autre (ajustée, prolongée, épaissie, cousue) :
      // gardée dans l'historique, plus affichée.
      item.classList.add("consumed");
    }
    item.title = t("Surface / courbe — clic : sélectionner pour une " +
      "commande · double-clic : modifier · clic droit : modifier, " +
      "renommer, supprimer");
    item.addEventListener("click", (event) => {
      if (consumeTreeRenameClick(event, item, surface)) return;
      onSurfaceClick(surface);
    });
    item.addEventListener("dblclick", () => onSurfaceDblClick(surface));
    // Dans le dossier, « Supprimer » ôte la surface par une fonction.
    item.addEventListener("contextmenu", (event) => ctx.openMenu(event,
      inFolder ? { ...surface, inFolder: true } : surface));
    treeEl.appendChild(item);
    if (hasChildren && isExpanded(surface.name)) {
      for (const child of children) {
        const row = document.createElement("li");
        row.className = "child" + (inFolder ? " in-folder" : "")
          + (child.error ? " error" : "")
          + (rolledBack ? " rolled-back" : "");
        row.dataset.feat = child.name;
        if (!inFolder) row.dataset.line = `${surface.name}/${child.name}`;
        row.appendChild(treeIcon("Sketcher_Sketch"));
        row.appendChild(document.createTextNode(child.label));
        row.title = `${child.kind} — `
          + t("double-clic : modifier l'esquisse · clic droit : modifier");
        row.addEventListener("dblclick", () => onSketchRowDblClick(child));
        row.addEventListener("contextmenu", (event) => ctx.openMenu(event, child));
        row.addEventListener("click", (event) => {
          if (consumeTreeRenameClick(event, row, child)) return;
          onSketchRowClick(child);
        });
        treeEl.appendChild(row);
      }
    }
  }

  function appendRollbackBar() {
    const bar = document.createElement("li");
    bar.className = "rollback" + (barSelected ? " sel" : "");
    bar.textContent = t("▲ barre de retour arrière ▲");
    bar.title = t("Glisser pour déplacer · clic puis ↑/↓ : d'une ligne · "
      + "double-clic : revenir à l'état final · clic droit : commandes");
    bar.addEventListener("click", () => setBarSelected(true));
    bar.addEventListener("dblclick", () => moveBar({ op: "tip_to_end" }));
    bar.addEventListener("contextmenu", (event) => {
      setBarSelected(true);
      ctx.openBarMenu?.(event);
    });
    bindRollbackDrag(bar);
    treeEl.appendChild(bar);
  }

  function setBarSelected(on) {
    barSelected = on;
    treeEl.querySelector("li.rollback")?.classList.toggle("sel", on);
  }

  // Un clic ailleurs relâche la barre (les flèches reviennent à la vue).
  document.addEventListener("pointerdown", (event) => {
    if (barSelected && !event.target.closest?.("#tree li.rollback, #ctxmenu")) {
      setBarSelected(false);
    }
  }, true);

  /** Pose sur chaque ligne d'historique la position de barre qui la suit
   *  (data-slot) ; la première porte aussi celle d'au-dessus. */
  function markBarSlots(split) {
    barState = barSlots(split, {
      expanded: isExpanded,
      folderOpen: (folder) => folderIsOpen(`user:${folder}`, false),
      flat: flatTree,
    });
    const lines = new Map();
    for (const li of treeEl.querySelectorAll("li[data-line]")) {
      lines.set(li.dataset.line, li);
    }
    const first = treeEl.querySelector("li[data-line]");
    for (const slot of barState.slots) {
      const li = slot.line === null ? first : lines.get(slot.line);
      if (!li) continue;
      li.dataset[slot.line === null ? "slotAbove" : "slot"] =
        JSON.stringify(slot.target);
    }
    afterBarNames = new Set();
    for (const row of split.after) {
      afterBarNames.add(row.item.name);
      for (const child of row.item.children ?? []) afterBarNames.add(child.name);
    }
  }

  let barMoving = false; // un déplacement à la fois : le suivant part de l'arbre rendu

  /** Barre vers `target` (une position de barSlots) ; la position quittée
   *  devient la précédente. */
  function moveBar(target) {
    const here = barState.slots[barState.current]?.target ?? null;
    if (!target || barMoving || sameBarTarget(target, here)) return;
    // Une commande ouverte tient des arêtes et des faces de la pièce telle
    // qu'elle est : la barre attend, la saisie n'est pas perdue.
    if (panel.applicable) {
      say("Terminez ou annulez d'abord la commande ouverte", true);
      return;
    }
    previousBarTarget = here;
    barMoving = true;
    Promise.resolve(refresh(target.op === "tip_to_end"
      ? call("tip_to_end")
      : call("set_tip", target.feature ? { feature: target.feature } : {})))
      .finally(() => { barMoving = false; });
  }

  /** Un pas : -1 recule la barre d'une ligne, +1 l'avance. */
  function stepBar(step) {
    moveBar(barStepTarget(barState, step));
  }

  function barToPrevious() {
    moveBar(previousBarTarget);
  }

  /** Ce que les commandes de la barre peuvent faire, pour son menu. */
  function barCommands() {
    const here = barState.slots[barState.current]?.target ?? null;
    return {
      forward: !!barStepTarget(barState, 1),
      previous: !!previousBarTarget && !sameBarTarget(previousBarTarget, here),
      end: barState.current >= 0 && barState.current < barState.slots.length - 1,
      below: afterBarNames.size > 0,
    };
  }

  function isAfterBar(name) {
    return afterBarNames.has(name);
  }

  /** ↑/↓ sur la barre sélectionnée ; Échap la relâche. */
  function handleBarKey(event) {
    if (!barSelected || event.ctrlKey || event.metaKey || event.altKey
        || event.shiftKey) return false;
    if (event.key === "Escape") {
      setBarSelected(false);
      return true;
    }
    if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return false;
    event.preventDefault();
    if (!event.repeat) stepBar(event.key === "ArrowUp" ? -1 : 1);
    return true;
  }

  function setFlatTree(on) {
    flatTree = !!on;
    try { localStorage.setItem(FLAT_TREE_KEY, flatTree ? "1" : "0"); } catch { /* ok */ }
    if (ctx.lastTree) renderTree(ctx.lastTree);
  }

  function isFlatTree() {
    return flatTree;
  }

  document.querySelector("aside > h2")?.addEventListener("contextmenu",
    (event) => ctx.openTreeTitleMenu?.(event));

  treeFilterEl?.addEventListener("input", () => {
    if (ctx.lastTree) renderTree(ctx.lastTree);
  });
  treeFilterEl?.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !treeFilterEl.value) return;
    event.preventDefault();
    treeFilterEl.value = "";
    if (ctx.lastTree) renderTree(ctx.lastTree);
  });

  /** Masque les lignes hors filtre ; leurs parents et la barre restent. */
  function applyTreeFilter() {
    const text = treeFilterText();
    if (!text) return;
    const items = [...treeEl.children];
    const lines = [];
    let folder = -1; // dossier ouvert au-dessus
    let owner = -1; // dernière ligne qui peut porter des esquisses
    for (const [i, li] of items.entries()) {
      const child = li.classList.contains("child");
      const inFolder = li.classList.contains("in-folder");
      lines.push({
        label: li.textContent,
        parent: child ? owner : inFolder ? folder : -1,
        keep: li.classList.contains("rollback"),
      });
      if (li.classList.contains("folder")) {
        folder = i;
        owner = -1;
      } else if (!child) {
        owner = i;
        if (!inFolder) folder = -1;
      }
    }
    const visible = filterTreeLines(lines, text);
    items.forEach((li, i) => { li.hidden = !visible[i]; });
  }

  // Glisser-déposer d'une fonction dans l'arbre : le repère d'insertion de
  // la barre de retour montre où elle ira ; le moteur la déplace avec ses
  // esquisses, et refuse si l'arbre ne se reconstruit plus.
  let suppressTreeClick = false;
  let treeRenameClick = { name: null, solid: undefined, at: null };
  let renameState = null;

  function consumeTreeRenameClick(event, row, feature) {
    if (!feature?.name || event.target.closest(".arrow, input")) return false;
    const action = renameClickAction({
      previousAt: treeRenameClick.at,
      sameRow: treeRenameClick.name === feature.name
        && treeRenameClick.solid === feature.solid,
      now: Date.now(),
      moved: false,
      dragging: row.classList.contains("dragging") || suppressTreeClick,
    });
    treeRenameClick = { name: feature.name, solid: feature.solid, at: Date.now() };
    if (action === "select") {
      for (const item of treeEl.querySelectorAll("li.sel")) {
        if (item !== row) item.classList.remove("sel");
      }
      row.classList.add("sel");
    }
    if (action === "rename") {
      event.stopPropagation();
      beginInlineRename(row, feature);
      return true;
    }
    return action === "ignore";
  }

  function rowLabelNode(row) {
    const nodes = [...row.childNodes].filter(
      (node) => node.nodeType === Node.TEXT_NODE && node.textContent.trim());
    return nodes.at(-1) ?? null;
  }

  function beginInlineRename(row, feature) {
    if (!row || !feature?.name || !feature.label) return;
    if (renameState?.input?.isConnected) commitInlineRename();
    if (row.querySelector("input.tree-rename")) return;
    const text = rowLabelNode(row);
    if (!text) return;
    const shown = text.textContent;
    const input = document.createElement("input");
    input.type = "text";
    input.className = "tree-rename";
    input.value = feature.label;
    input.setAttribute("aria-label", t("Nouveau nom :"));
    text.replaceWith(input);
    renameState = { input, feature, shown };
    input.addEventListener("keydown", (event) => {
      event.stopPropagation();
      if (event.key === "Enter") {
        event.preventDefault();
        commitInlineRename();
      } else if (event.key === "Escape") {
        event.preventDefault();
        cancelInlineRename();
      }
    });
    input.addEventListener("blur", () => {
      if (renameState?.input === input) commitInlineRename();
    });
    input.focus();
    input.select();
  }

  function finishRenameField(input, shown) {
    if (input.isConnected) input.replaceWith(document.createTextNode(shown));
  }

  function commitInlineRename() {
    if (!renameState) return;
    const state = renameState;
    renameState = null;
    const label = state.input.value.trim();
    if (!label || label === state.feature.label) {
      finishRenameField(state.input, state.shown);
      return;
    }
    finishRenameField(state.input, label);
    refreshAny(call("rename", { feature: state.feature.name, label,
      ...solidParam(state.feature) }));
  }

  function cancelInlineRename() {
    if (!renameState) return;
    const state = renameState;
    renameState = null;
    finishRenameField(state.input, state.shown);
  }

  /** La ligne d'un nœud ; `solid` : celle d'un des solides d'un corps. */
  function treeRowFor(name, solid) {
    if (!name) return null;
    const own = Number.isInteger(solid) ? `[data-solid="${solid}"]` : "";
    return treeEl.querySelector(`li[data-feat="${CSS.escape(name)}"]${own}`);
  }

  function renameRecord(name, solid) {
    const body = (ctx.lastTree?.bodies ?? []).find((b) => b.name === name);
    const own = body?.solids?.[solid];
    if (own) return solidRowInfo(body, own, solid);
    return findFeatureInTree(ctx.lastTree, name) ?? body ?? null;
  }

  function beginRenameSelected() {
    if (treeEl.querySelector("li.dragging")) return;
    const clicked = treeRenameClick.name
      ? treeRowFor(treeRenameClick.name, treeRenameClick.solid) : null;
    const row = clicked?.classList.contains("sel")
      ? clicked
      : treeEl.querySelector("li.sel[data-feat]");
    if (!row) return;
    const solid = row.dataset.solid === undefined
      ? undefined : Number(row.dataset.solid);
    const feature = renameRecord(row.dataset.feat, solid);
    if (!feature?.label) return;
    beginInlineRename(row, feature);
  }
  treeEl.addEventListener("click", (event) => {
    if (!suppressTreeClick) return;
    suppressTreeClick = false;
    event.stopPropagation();
    event.preventDefault();
  }, true);

  /** Glisser une fonction pour la réordonner : son fantôme suit le
   *  pointeur, la ligne survolée de son corps passe en surbrillance et la
   *  fonction se pose dessous au lâcher. Hors de l'arbre, ou après
   *  Échap, le lâcher ne fait rien. */
  function bindFeatureDrag(row, feature) {
    row.addEventListener("pointerdown", (event) => {
      if (event.button !== 0 || panel.active || ctx.sketchMode.active) return;
      if (event.target.closest("input")) return;
      const start = { x: event.clientX, y: event.clientY };
      let dragging = false;
      let cancelled = false;
      let ghost = null;
      let drop = null;
      const stopShowing = () => {
        ghost?.remove();
        ghost = null;
        markDropTarget(null);
        row.classList.remove("dragging");
        document.body.classList.remove("tree-dragging", "tree-no-drop");
      };
      const onMove = (moveEvent) => {
        if (cancelled) return;
        if (!dragging && Math.hypot(moveEvent.clientX - start.x,
                                    moveEvent.clientY - start.y) < 6) return;
        if (!dragging) {
          dragging = true;
          row.classList.add("dragging");
          document.body.classList.add("tree-dragging");
          ghost = dragGhostOf(row);
        }
        ghost.style.left = `${moveEvent.clientX + 14}px`;
        ghost.style.top = `${moveEvent.clientY + 6}px`;
        drop = featureDropAt(row, feature, moveEvent.clientX, moveEvent.clientY);
        markDropTarget(drop?.mark ?? null);
        document.body.classList.toggle("tree-no-drop", !drop);
      };
      const onKey = (keyEvent) => {
        if (keyEvent.key !== "Escape" || !dragging || cancelled) return;
        keyEvent.preventDefault();
        keyEvent.stopPropagation();
        cancelled = true;
        drop = null;
        stopShowing();
      };
      const onUp = () => {
        document.removeEventListener("pointermove", onMove);
        document.removeEventListener("pointerup", onUp);
        document.removeEventListener("keydown", onKey, true);
        stopShowing();
        if (!dragging) return;
        // Le clic qui suit le lâcher ne doit pas sélectionner ; s'il ne vient
        // pas (lâcher hors de la ligne), le drapeau retombe aussitôt.
        suppressTreeClick = true;
        setTimeout(() => { suppressTreeClick = false; }, 0);
        if (drop?.params) refresh(call("reorder_feature", drop.params));
      };
      document.addEventListener("pointermove", onMove);
      document.addEventListener("pointerup", onUp);
      document.addEventListener("keydown", onKey, true);
    });
  }

  /** Le fantôme de la ligne glissée : son icône et son nom, sans ce qui
   *  la désigne (les recherches de lignes l'ignorent). Il reste dans
   *  l'arbre pour en garder le style, en position fixe. */
  function dragGhostOf(row) {
    const ghost = row.cloneNode(true);
    for (const key of Object.keys(ghost.dataset)) delete ghost.dataset[key];
    ghost.className = "drag-ghost";
    ghost.removeAttribute("title");
    ghost.querySelector(".arrow")?.remove();
    treeEl.appendChild(ghost);
    return ghost;
  }

  /** Où se pose la fonction glissée (voir treedrop.js) : la ligne à mettre
   *  en surbrillance et les paramètres de reorder_feature, null s'il n'y a
   *  rien à faire. Hors de l'arbre : null. */
  function featureDropAt(row, feature, x, y) {
    const box = treeEl.getBoundingClientRect();
    if (x < box.left || x > box.right || y < box.top || y > box.bottom) {
      return null;
    }
    const rows = historyRowsOf(feature.body)
      .filter((li) => li.getClientRects().length); // masquées par le filtre
    if (!rows.length) return null;
    const own = rows.indexOf(row);
    const { hover, move } = featureDrop(
      rows.map((li) => li.getBoundingClientRect().top), own, y);
    const mark = hover === own ? null
      : hover >= 0 ? rows[hover] : visibleRowAbove(rows[0]);
    const params = move && { feature: feature.name,
      target: rows[move.index].dataset.hist, after: move.after };
    return { mark, params };
  }

  /** La ligne affichée juste au-dessus d'une ligne de l'arbre. */
  function visibleRowAbove(li) {
    let prev = li.previousElementSibling;
    while (prev && (!prev.getClientRects().length
                    || prev.classList.contains("insert-mark"))) {
      prev = prev.previousElementSibling;
    }
    return prev;
  }

  function markDropTarget(li) {
    for (const old of treeEl.querySelectorAll("li.drop-target")) {
      if (old !== li) old.classList.remove("drop-target");
    }
    li?.classList.add("drop-target");
  }

  /** Positions de dépôt de la barre : chacune porte sa cible (data-slot),
   *  sous la ligne affichée qui la porte. */
  function rollbackSlotPositions() {
    const slots = [];
    for (const li of treeEl.querySelectorAll("li[data-slot-above], li[data-slot]")) {
      if (!li.getClientRects().length) continue; // masquée par le filtre
      const rect = li.getBoundingClientRect();
      if (li.dataset.slotAbove) {
        slots.push({ y: rect.top, target: JSON.parse(li.dataset.slotAbove) });
      }
      if (li.dataset.slot) {
        slots.push({ y: rect.bottom, target: JSON.parse(li.dataset.slot) });
      }
    }
    return slots;
  }

  /** Lignes d'historique d'un corps (`body` absent : le corps actif,
   *  avec les surfaces) — on ne réordonne qu'à l'intérieur d'un corps. */
  function historyRowsOf(body) {
    return [...treeEl.querySelectorAll("li[data-hist]")]
      .filter((li) => (li.dataset.body ?? "") === (body ?? ""));
  }

  function nearestRollbackSlot(clientY, slots) {
    let best = slots[0];
    let bestDist = Infinity;
    for (const slot of slots) {
      const dist = Math.abs(clientY - slot.y);
      if (dist < bestDist) {
        bestDist = dist;
        best = slot;
      }
    }
    return best;
  }

  function showInsertMark(slot) {
    let mark = treeEl.querySelector("li.insert-mark");
    if (!mark) {
      mark = document.createElement("li");
      mark.className = "insert-mark";
      treeEl.appendChild(mark);
    }
    const treeRect = treeEl.getBoundingClientRect();
    mark.style.top = `${slot.y - treeRect.top}px`;
  }

  function hideInsertMark() {
    treeEl.querySelector("li.insert-mark")?.remove();
  }

  function bindRollbackDrag(bar) {
    bar.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      event.preventDefault();
      const startX = event.clientX;
      const startY = event.clientY;
      let dragging = false;
      try {
        bar.setPointerCapture(event.pointerId);
      } catch {
        // Capture indisponible (pointeur déjà relâché) : le drag s'arrête.
      }

      const onMove = (moveEvent) => {
        const dist = Math.hypot(
          moveEvent.clientX - startX, moveEvent.clientY - startY);
        if (!dragging && dist < 5) return;
        dragging = true;
        bar.classList.add("dragging");
        const slots = rollbackSlotPositions();
        if (!slots.length) return;
        showInsertMark(nearestRollbackSlot(moveEvent.clientY, slots));
      };
      const onUp = (upEvent) => {
        bar.removeEventListener("pointermove", onMove);
        bar.removeEventListener("pointerup", onUp);
        bar.removeEventListener("pointercancel", onUp);
        hideInsertMark();
        bar.classList.remove("dragging");
        if (!dragging) return;
        const slots = rollbackSlotPositions();
        if (!slots.length) return;
        moveBar(nearestRollbackSlot(upEvent.clientY, slots).target);
      };
      bar.addEventListener("pointermove", onMove);
      bar.addEventListener("pointerup", onUp);
      bar.addEventListener("pointercancel", onUp);
    });
  }

  function renderTree(tree) {
    ctx.welcomeApi?.hideWelcome();
    clearAssemblyView(); // un arbre de pièce = le mode assemblage s'efface
    dropRolledBackSelection(tree);
    ctx.lastTree = tree;
    refreshDatumGhost(null);
    for (const hook of ctx.treeHooks ?? []) hook(tree);
    updateEditMode();
    ctx.treeHoverPlane = null;
    treeEl.innerHTML = "";

    const bodies = tree.bodies
      ?? [{ name: null, label: tree.body, active: true, count: 0 }];
    // Une surface ôtée par « Supprimer des corps » quitte le dossier ; sa
    // ligne reste dans l'histoire.
    const surfaces = (tree.surfaces ?? []).filter((surface) => !surface.removed);
    const variables = tree.variables ?? [];
    // Chaque solide compte pour un corps, comme dans le dossier.
    const solidCount = bodies.filter((body) => body.has_solid === true)
      .reduce((count, body) => count + (body.solids?.length || 1), 0);
    const bodiesDefaultOpen = bodies.length > 1 || solidCount > 1
      || bodies.some((body) => body.error);
    const surfacesDefaultOpen = surfaces.some((surface) => surface.error
      || (surface.children ?? []).some((child) => child.error));

    rememberFolderCount("bodies", solidCount);
    rememberFolderCount("surfaces", surfaces.length);
    rememberFolderCount("equations", variables.length);

    // Ordre de l'arbre : dossiers en tête, puis plans, puis fonctions.
    const bodiesOpen = appendFolder(
      "bodies", t("Corps volumiques"), solidCount, "body",
      bodiesDefaultOpen,
      { title: t("Corps de la pièce — clic : déplier") });
    if (bodiesOpen) {
      for (const bodyInfo of bodies) {
        if (!bodyInfo.solids?.length) appendBodyRow(bodyInfo);
        for (const [index, solid] of (bodyInfo.solids ?? []).entries()) {
          appendBodyRow(solidRowInfo(bodyInfo, solid, index));
        }
      }
    }

    const surfacesOpen = appendFolder(
      "surfaces", t("Corps surfaciques"), surfaces.length, "surface_body",
      surfacesDefaultOpen,
      { title: t("Surfaces et courbes — clic : déplier") });
    if (surfacesOpen) {
      for (const surface of surfaces) appendSurfaceRow(surface);
    }

    const equationsOpen = appendFolder(
      "equations", t("Équations"), variables.length, "equations", false,
      {
        clickToggles: false,
        title: t("Double-clic : ouvrir les équations"),
        onDblClick: openEquationsPanel,
      });
    if (equationsOpen) {
      for (const variable of variables) {
        const row = document.createElement("li");
        row.className = "in-folder";
        row.appendChild(treeIcon("equations"));
        row.appendChild(document.createTextNode(
          `${variable.name} = ${variable.value}`));
        row.title = t("Double-clic : ouvrir les équations");
        row.addEventListener("dblclick", openEquationsPanel);
        treeEl.appendChild(row);
      }
    }

    appendConfigurations(tree.configurations ?? { names: [] });
    renderActiveBodyContents(tree);
    ctx.pluginRuntime?.renderTreeRows(tree, {
      treeIcon, openMenu: ctx.openMenu, append: (row) => treeEl.appendChild(row),
    });
    applyTreeFilter();
    syncGraphFromTree();
  }

  /** Dossier Configurations : un clic active, clic droit renomme ou
   *  supprime, la dernière ligne en ajoute une (copie de l'état courant). */
  function appendConfigurations(configs) {
    const names = configs.names ?? [];
    const open = appendFolder("configurations", t("Configurations"),
      names.length, "configurations", false,
      { title: t("Variantes de la pièce — clic : déplier, double-clic : tableau"),
        onDblClick: () => ctx.openConfigTable?.() });
    if (!open) return;
    for (const name of names) {
      const row = document.createElement("li");
      const active = name === configs.active;
      row.className = "in-folder" + (active ? " sel" : "");
      row.appendChild(treeIcon("configurations"));
      row.appendChild(document.createTextNode(active ? `${name} ✓` : name));
      row.title = active ? t("Configuration active — clic droit : renommer, supprimer")
        : t("Clic : activer — clic droit : renommer, supprimer");
      row.addEventListener("click", () => {
        if (!active) refresh(call("activate_configuration", { name }));
      });
      row.addEventListener("contextmenu", (event) => {
        event.preventDefault();
        const next = ctx.promptText(
          "Renommer la configuration (vide : la supprimer) :", name);
        if (next === null) return;
        refresh(next.trim()
          ? call("rename_configuration", { name, new_name: next.trim() })
          : call("delete_configuration", { name }));
      });
      treeEl.appendChild(row);
    }
    const add = document.createElement("li");
    add.className = "in-folder add-config";
    add.textContent = t("+ Nouvelle configuration…");
    add.title = t("Copie de l'état actuel ; les cotes changées ensuite lui appartiennent");
    add.addEventListener("click", () => {
      const name = ctx.promptText("Nom de la configuration :",
        names.length ? t("Variante {n}", { n: names.length + 1 }) : t("Défaut"));
      if (name === null || !name.trim()) return;
      refresh(call("add_configuration", { name: name.trim() }));
    });
    treeEl.appendChild(add);
  }

  function renderActiveBodyContents(tree) {
    // Les trois plans de base, toujours là.
    for (const plane of tree.planes ?? []) {
      const item = document.createElement("li");
      item.className = "plane" + (ctx.selectedPlane === plane.id ? " sel" : "");
      item.appendChild(treeIcon("origin_plane"));
      item.appendChild(document.createTextNode(plane.label));
      item.title = t("Clic : choisir ce plan pour la prochaine esquisse");
      item.addEventListener("click", () => onPlaneRow(plane.id));
      item.addEventListener("mouseenter", () => {
        ctx.treeHoverPlane = plane.id;
        updatePlaneVisibility();
      });
      item.addEventListener("mouseleave", () => {
        ctx.treeHoverPlane = null;
        updatePlaneVisibility();
      });
      treeEl.appendChild(item);
    }
    // L'origine ferme le groupe des références, comme d'habitude en CAO.
    const origin = document.createElement("li");
    origin.className = "plane origin" + (ctx.originShown ? " sel" : "");
    origin.appendChild(treeIcon("origin"));
    origin.appendChild(document.createTextNode(t("Origine")));
    origin.title = t("Clic : afficher ou masquer l'origine");
    origin.addEventListener("click", toggleOrigin);
    treeEl.appendChild(origin);

    // Un seul arbre : l'histoire des autres corps se range par rang avec
    // celle du corps actif, réseaux de corps compris ; le moteur dit de
    // quel côté de la barre.
    const all = [...(tree.features ?? []), ...(tree.other_features ?? [])];
    const split = splitHistoryAroundBar(all, tree.surfaces ?? [], tree.tip,
      { flat: flatTree });
    if (split.bar !== "none") {
      appendHistoryRows(split.before, false);
      appendRollbackBar();
      appendHistoryRows(split.after, true);
    }
    markBarSlots(split);
  }

  /** Ligne d'un autre corps (`feature.body`) : son corps devient actif,
   *  puis l'action part sur la ligne du nouvel arbre. */
  function inBody(feature, action) {
    // Un corps ôté par « Supprimer des corps » ne se rend pas actif (le
    // moteur refuse) : sa ligne se rouvre et se règle quand même.
    const present = (ctx.lastTree?.bodies ?? [])
      .some((body) => body.name === feature.body);
    if (!feature.body || !present) {
      action(feature);
      return;
    }
    Promise.resolve(refresh(call("set_active_body", { body: feature.body })))
      .then(() => action(findSketch(ctx.lastTree, feature.name) ?? feature));
  }

  /** Clic sur une ligne d'un autre corps : elle se marque, sans changer
   *  de corps — le double-clic qui suit ne doit pas perdre sa ligne. */
  function markForeignRow(event, row, feature) {
    if (consumeTreeRenameClick(event, row, feature)) return;
    // L'axe de référence d'un autre corps sert aussi de direction.
    const axis = referencePick(feature);
    if (axis?.kind === "refaxis" && panel.notifyPick("refaxis", axis)) return;
    ctx.selectedFeatureName = feature.name;
  }

  /** Clic droit sur une ligne d'un autre corps : le menu s'ouvre une fois
   *  son corps actif. */
  function openRowMenu(event, feature) {
    if (!feature.body) {
      ctx.openMenu(event, feature);
      return;
    }
    event.preventDefault();
    inBody(feature, (fresh) => ctx.openMenu(event, fresh));
  }

  /** Ligne d'un réseau de corps : double-clic pour le rouvrir. La barre
   *  se pose dessous ; elle ne se réordonne pas. */
  function appendBodyPatternRow(feature, rolledBack) {
    const row = document.createElement("li");
    row.className = "feat";
    row.dataset.feat = feature.name;
    row.dataset.line = feature.name;
    if (feature.body) row.dataset.body = feature.body;
    if (rolledBack) row.classList.add("rolled-back");
    if (feature.error) row.classList.add("error");
    if (ctx.selectedFeatureName === feature.name) row.classList.add("sel");
    const arrow = document.createElement("span");
    arrow.className = "arrow";
    row.appendChild(arrow);
    row.appendChild(treeIcon(BODY_PATTERN_ICONS[feature.body_pattern]
      ?? "linear_pattern"));
    row.appendChild(document.createTextNode(feature.label));
    row.title = `${feature.kind} — `
      + t("double-clic : modifier · clic droit : modifier, barre de retour, renommer, supprimer");
    if (feature.copies?.length) {
      row.title += "\n" + t("Corps créés : {b}",
                             { b: feature.copies.join(", ") });
    }
    if (feature.comment) {
      const note = document.createElement("span");
      note.className = "tree-note";
      note.textContent = " ✎";
      row.appendChild(note);
      row.title = `${feature.comment}\n\n${row.title}`;
    }
    row.addEventListener("dblclick", () => inBody(feature, editFeature));
    row.addEventListener("contextmenu", (event) => openRowMenu(event, feature));
    row.addEventListener("click", (event) => {
      if (consumeTreeRenameClick(event, row, feature)) return;
      ctx.selectedFeatureName = feature.name;
    });
    treeEl.appendChild(row);
  }

  /** Ligne d'un travail sur des corps (déplacer, échelle, fractionner,
   *  pièce insérée) : comme un réseau de corps, et elle se désactive. */
  function appendBodyOpRow(feature, rolledBack) {
    const row = document.createElement("li");
    row.className = "feat";
    row.dataset.feat = feature.name;
    row.dataset.line = feature.name;
    if (rolledBack) row.classList.add("rolled-back");
    if (feature.suppressed) row.classList.add("suppressed");
    if (feature.error) row.classList.add("error");
    if (ctx.selectedFeatureName === feature.name) row.classList.add("sel");
    const arrow = document.createElement("span");
    arrow.className = "arrow";
    row.appendChild(arrow);
    row.appendChild(treeIcon(bodyOpIcon(feature)));
    row.appendChild(document.createTextNode(feature.label));
    row.title = `${feature.kind} — `
      + t("double-clic : modifier · clic droit : modifier, barre de retour, renommer, supprimer");
    const fileState = feature.op_state?.file_state;
    if (FILE_STATES[fileState]) {
      const mark = document.createElement("span");
      mark.className = "tree-note";
      mark.textContent = { changed: " ⟳", missing: " ?", locked: " *" }[fileState];
      row.appendChild(mark);
      row.title = `${t(FILE_STATES[fileState])}\n\n${row.title}`;
    }
    if (feature.copies?.length) {
      row.title += "\n" + t("Corps créés : {b}",
                             { b: feature.copies.join(", ") });
    }
    row.addEventListener("dblclick", () => editFeature(feature));
    row.addEventListener("contextmenu", (event) => ctx.openMenu(event, feature));
    row.addEventListener("click", (event) => {
      if (consumeTreeRenameClick(event, row, feature)) return;
      ctx.selectedFeatureName = feature.name;
    });
    treeEl.appendChild(row);
  }

  /** Ligne d'une suppression de corps : double-clic pour la rouvrir. La
   *  barre se pose dessous, ses corps reviennent quand on la recule ;
   *  elle ne se réordonne pas. */
  function appendRemoveBodiesRow(feature, rolledBack) {
    const row = document.createElement("li");
    row.className = "feat";
    row.dataset.feat = feature.name;
    row.dataset.line = feature.name;
    if (rolledBack) row.classList.add("rolled-back");
    if (feature.error) row.classList.add("error");
    if (ctx.selectedFeatureName === feature.name) row.classList.add("sel");
    const arrow = document.createElement("span");
    arrow.className = "arrow";
    row.appendChild(arrow);
    row.appendChild(treeIcon("remove_bodies"));
    row.appendChild(document.createTextNode(feature.label));
    row.title = `${feature.kind} — `
      + t("double-clic : modifier · clic droit : modifier, barre de retour, renommer, supprimer");
    if (feature.removes?.length) {
      row.title += "\n" + t(feature.keep ? "Corps gardés : {b}"
        : "Corps supprimés : {b}", { b: feature.removes.join(", ") });
    }
    if (feature.comment) {
      const note = document.createElement("span");
      note.className = "tree-note";
      note.textContent = " ✎";
      row.appendChild(note);
      row.title = `${feature.comment}\n\n${row.title}`;
    }
    row.addEventListener("dblclick", () => editFeature(feature));
    row.addEventListener("contextmenu", (event) => ctx.openMenu(event, feature));
    row.addEventListener("click", (event) => {
      if (consumeTreeRenameClick(event, row, feature)) return;
      ctx.selectedFeatureName = feature.name;
    });
    treeEl.appendChild(row);
  }

  /** Lignes d'historique ; les fonctions rangées dans un même dossier
   *  (qui se suivent) passent sous une ligne de dossier repliable — sauf
   *  dans l'arbre à plat, sans dossiers. Une esquisse sortie de sa
   *  fonction (barre, arbre à plat) est une ligne à elle. */
  function appendHistoryRows(rows, rolledBack) {
    let current = null;
    let open = true;
    rows.forEach((row, i) => {
      const folder = flatTree || row.surface ? null : row.item.folder ?? null;
      if (folder !== current) {
        current = folder;
        open = true;
        if (folder) {
          let count = 0;
          for (let j = i; j < rows.length; j++) {
            if (rows[j].surface || rows[j].item.folder !== folder) break;
            count++;
          }
          open = appendFolder(`user:${folder}`, folder, count, "folder", false,
            { title: t("Dossier — clic droit : renommer, défaire") });
          treeEl.lastElementChild.classList.add("user-folder");
          treeEl.lastElementChild.dataset.line = `folder:${folder}`;
          treeEl.lastElementChild.addEventListener("contextmenu", (event) => {
            event.preventDefault();
            ctx.onFolderMenu?.(folder);
          });
        }
      }
      if (!open) return;
      if (row.surface) {
        appendSurfaceRow(row.item, {
          inFolder: false, rolledBack: rolledBack || !!row.item.rolled_back,
        });
      } else if (row.item.type_key === "body_pattern") {
        appendBodyPatternRow(row.item, rolledBack);
      } else if (row.item.type_key === "remove_bodies") {
        appendRemoveBodiesRow(row.item, rolledBack);
      } else if (row.item.type_key === "body_op") {
        appendBodyOpRow(row.item, rolledBack);
      } else {
        appendFeatureHistoryRow(row.item, rolledBack, !!folder,
          { lifted: !!row.parent });
      }
    });
  }

  function appendFeatureHistoryRow(feature, rolledBack, inUserFolder = false,
    { lifted = false } = {}) {
    const row = document.createElement("li");
    if (inUserFolder) row.classList.add("in-folder");
    row.classList.add("feat");
    row.dataset.feat = feature.name;
    row.dataset.line = feature.name;
    if (feature.body) row.dataset.body = feature.body;
    // Esquisse sortie de sa fonction : pas une ligne à réordonner.
    if (!lifted) row.dataset.hist = feature.name;
    if (feature.error) row.classList.add("error");
    if (feature.warning) row.classList.add("warning");
    if (rolledBack) row.classList.add("rolled-back");
    if (feature.suppressed) row.classList.add("suppressed");
    if (ctx.selectedFeatureName === feature.name) row.classList.add("sel");
    const hasChildren = !!feature.children?.length;
    const arrow = document.createElement("span");
    arrow.className = "arrow";
    arrow.textContent = hasChildren
      ? (isExpanded(feature.name) ? "▾" : "▸") : "";
    if (hasChildren) {
      arrow.addEventListener("click", (event) => {
        event.stopPropagation();
        if (!expandedFeatures.delete(feature.name)) {
          expandedFeatures.add(feature.name);
        }
        renderTree(ctx.lastTree);
      });
    }
    row.appendChild(arrow);
    const icon = isGraphFeature(feature)
      ? "graph_feature"
      : isRepeatFeature(feature)
        ? "linear_pattern"
        : feature.surface_cut ? "surface_cut"
          : feature.vertex_chamfer ? "vertex_chamfer"
          : feature.rib ? "rib"
          : feature.sketch_pattern ? "sketch_pattern"
          : feature.table_pattern ? "table_pattern"
          : feature.curve_pattern ? "curve_pattern"
          : feature.body_mirror ? "mirror"
          : feature.fill_pattern ? "fill_pattern"
          : feature.delete_face ? "surface_delete_face"
            : feature.replace_face ? "replace_face"
            : feature.move_face ? "move_face"
            : feature.full_round ? "full_round"
            : feature.wrap ? "wrap"
            : feature.body_pattern ? BODY_PATTERN_ICONS[feature.body_pattern]
            : TREE_ICONS[feature.type_key];
    if (icon) row.appendChild(treeIcon(icon));
    row.appendChild(document.createTextNode(
      feature.type_key === "sketch"
        ? sketchTreeLabel(feature.label, sketchDefinitionOf(feature))
        : feature.label));
    if (ctx.sketchMode.editing === feature.name) row.classList.add("editing");
    row.title = `${feature.kind} — `
      + t("double-clic : modifier · clic droit : modifier, barre de retour, supprimer · glisser : réordonner");
    if (feature.scope?.length) {
      row.title += "\n" + t("Creuse aussi : {b}",
                             { b: feature.scope.join(", ") });
    }
    if (feature.problem) {
      const mark = document.createElement("span");
      mark.className = "tree-problem";
      mark.textContent = " ⚠";
      row.appendChild(mark);
      row.title = `${feature.problem}\n\n${row.title}`;
    }
    if (feature.comment) {
      const note = document.createElement("span");
      note.className = "tree-note";
      note.textContent = " ✎";
      row.appendChild(note);
      row.title = `${feature.comment}\n\n${row.title}`;
    }
    row.addEventListener("dblclick", () => inBody(feature, (fresh) => {
      if (fresh.type_key === "sketch") {
        onSketchRowDblClick(fresh);
      } else {
        editFeature(fresh);
      }
    }));
    row.addEventListener("contextmenu", (event) => openRowMenu(event, feature));
    if (!lifted) bindFeatureDrag(row, feature);
    if (feature.body) {
      // Un autre corps : le clic marque la ligne ; ni plan pour la
      // prochaine esquisse, ni esquisse ou fonction donnée au panneau.
      row.addEventListener("click", (event) => markForeignRow(event, row, feature));
    } else if (feature.type_key === "datum_plane") {
      // Un plan de référence se choisit comme un plan d'origine.
      row.classList.add("plane");
      if (feature.hidden) row.classList.add("hidden-object");
      if (ctx.selectedDatumFeature?.name === feature.name) {
        row.classList.add("sel");
      }
      row.addEventListener("click", (event) => {
        if (consumeTreeRenameClick(event, row, feature)) return;
        onDatumRow(feature);
      });
      row.addEventListener("mouseenter", () => refreshDatumGhost(feature));
      row.addEventListener("mouseleave", () => refreshDatumGhost(null));
    }
    if (!feature.body && feature.type_key === "sketch") {
      if (ctx.selectedSketch?.name === feature.name) row.classList.add("sel");
      row.addEventListener("click", (event) => {
        if (consumeTreeRenameClick(event, row, feature)) return;
        onSketchRowClick(feature);
      });
    } else if (!feature.body && feature.type_key !== "datum_plane") {
      row.addEventListener("click", (event) => {
        if (consumeTreeRenameClick(event, row, feature)) return;
        const reference = referencePick(feature);
        if (reference && panel.notifyPick(reference.kind, reference)) return;
        ctx.selectedFeatureName = feature.name;
        panel.notifyPick("feature", {
          kind: "feature", name: feature.name, label: feature.label,
        });
      });
    }
    treeEl.appendChild(row);

    // L'esquisse consommée vit sous sa fonction.
    if (hasChildren && isExpanded(feature.name)) {
      for (const child of feature.children) {
        const childRow = document.createElement("li");
        childRow.className = "child" + (child.error ? " error" : "");
        childRow.dataset.feat = child.name;
        childRow.dataset.line = `${feature.name}/${child.name}`;
        if (rolledBack) childRow.classList.add("rolled-back");
        if (ctx.selectedSketch?.name === child.name) childRow.classList.add("sel");
        childRow.appendChild(treeIcon("Sketcher_Sketch"));
        childRow.appendChild(document.createTextNode(
          sketchTreeLabel(child.label, sketchDefinitionOf(child))));
        if (ctx.sketchMode.editing === child.name) childRow.classList.add("editing");
        childRow.title = `${child.kind} — `
          + t("double-clic : modifier l'esquisse · clic droit : modifier");
        if (child.shared?.length) {
          childRow.classList.add("shared");
          childRow.appendChild(document.createTextNode(" ⇄"));
          childRow.title = t("Esquisse partagée — aussi utilisée par : {f}",
            { f: child.shared.join(", ") }) + " · " + childRow.title;
        }
        const own = feature.body ? { ...child, body: feature.body } : child;
        childRow.addEventListener("dblclick",
          () => inBody(own, onSketchRowDblClick));
        childRow.addEventListener("contextmenu", (event) => openRowMenu(event, own));
        childRow.addEventListener("click", (event) => {
          if (own.body) {
            markForeignRow(event, childRow, own);
            return;
          }
          if (consumeTreeRenameClick(event, childRow, child)) return;
          onSketchRowClick(child);
        });
        treeEl.appendChild(childRow);
      }
    }
  }
  // (fin du rendu du corps actif)

  /** En cours d'édition, l'état vient du solveur de l'esquisse ouverte. */
  function sketchDefinitionOf(item) {
    if (ctx.sketchMode.editing === item.name && ctx.sketchMode.definition) {
      return ctx.sketchMode.definition;
    }
    return item.definition;
  }

  // Property names -> designer-facing labels for the edit panel.

  const SURFACE_EDITORS = {
    graph: (surface) => enterGraphFeature(surface),
    curve3d: (surface) => ctx.openCurve3d(surface),
    sketch3d: (surface) => ctx.openSketch3d?.(surface),
    extend: (surface) => editExtend(surface),
    trim: (surface) => editTrim(surface),
    offset: (surface) => editOffset(surface),
    planar: (surface) => editPlanar(surface),
    intersection: (surface) => editIntersection(surface),
    project: (surface) => editProject(surface),
    thicken: (surface) => editThicken(surface),
    radiate: (surface) => editRadiate(surface),
    curve_helix: (surface) => editHelixCurve(surface),
    surface_fillet: (surface) => editSurfaceFillet(surface),
    poles: (surface) => ctx.openPoles(surface),
    flatten: (surface) => editFlatten(surface),
    freeform: (surface) => editFreeform(surface),
    surface_loft: (surface) => editSurfaceLoft(surface),
    surface_sweep: (surface) => editSurfaceSweep(surface),
    contour: (surface) => editContour(surface),
    split: (surface) => editSplit(surface),
    untrim: (surface) => editUntrim(surface),
    surface_delete_face: (surface) => editDeletedFaces(surface),
    sew: (surface) => editSew(surface),
    mid: (surface) => editMid(surface),
    params: (surface) => editParams({ name: surface.name,
      label: surface.label, type_key: surface.type_key }),
  };

  // Surface lissée : ses profils, dans l'ordre, sur la pièce à son rang.
  function editSurfaceLoft(surface) {
    const spec = surface.surface;
    const problem = "Surface lissée : au moins deux profils";
    return editAtRank(surface, {
      icon: "surface_loft",
      zone: {
        label: "Profils",
        row: { type: "selection", key: "profiles", accepts: ["sketch"],
               multiple: true,
               hint: "Cliquez les esquisses dans l'arbre, dans l'ordre",
               value: loftProfilesPick(spec) },
        changed: (v) => loftProfilesValues(v.profiles, spec),
        missing: problem,
      },
      groups: [],
      values: () => ({}),
      problem: () => problem,
    });
  }

  // Surface balayée : son profil et sa trajectoire, au rang.
  function editSurfaceSweep(surface) {
    const spec = surface.surface;
    const problem = "Surface balayée : un profil puis une trajectoire "
      + "(différents)";
    return editAtRank(surface, {
      icon: "surface_sweep",
      zone: {
        label: "Profil",
        row: { type: "selection", key: "profile", accepts: ["sketch"],
               hint: "Cliquez l'esquisse du profil — ouvert ou fermé",
               value: sweptPick(spec.profile) },
        changed: (v) => sweepEditValues(v, spec),
        missing: problem,
      },
      groups: [{ label: "Trajectoire", rows: [
        { type: "selection", key: "spine", accepts: ["sketch", "surface"],
          hint: "Puis la trajectoire : une esquisse ou une spline 3D",
          value: sweptPick(spec.spine) }] }],
      values: () => ({}),
      problem: () => problem,
    });
  }

  // Le contour des surfaces réglée, frontière et de remplissage, et les
  // arêtes d'une courbe composite : la zone de leur création.
  const CONTOURS = {
    ruled: { icon: "surface_ruled", label: "Courbes",
      hint: "Cliquez les deux courbes à relier",
      problem: "Surface réglée : exactement deux courbes" },
    boundary: { icon: "surface_boundary", label: "Courbes",
      hint: "Cliquez deux à quatre courbes : bout à bout pour un "
        + "contour, ou deux courbes opposées",
      problem: "Surface frontière : deux à quatre courbes" },
    fill: { icon: "surface_fill", label: "Contour",
      hint: "Cliquez les arêtes d'un contour fermé : bords de "
        + "surface, courbes 3D, arêtes du solide ou esquisse",
      problem: "Remplissage : sélectionnez un contour fermé" },
    composite: { icon: "curve_composite", label: "Courbes et arêtes",
      hint: "Cliquez les courbes et arêtes, bout à bout",
      problem: "Composite : cliquez des courbes bout à bout" },
  };

  function editContour(surface) {
    const spec = surface.surface;
    const kind = CONTOURS[spec.kind];
    return editAtRank(surface, {
      icon: kind.icon,
      zone: {
        label: kind.label,
        row: { type: "selection", key: "boundary",
               accepts: ["boundary", "sketch", "surface"], multiple: true,
               hint: kind.hint, value: contourPick(ctx.lastTree, spec) },
        changed: (v) => contourValues(v.boundary, spec),
        missing: kind.problem,
      },
      groups: [],
      values: () => ({}),
      problem: () => kind.problem,
    });
  }

  // Ligne de séparation : sa surface et sa courbe, au rang.
  function editSplit(surface) {
    const spec = surface.surface;
    const problem = "Scinder : une surface puis une courbe posée dessus";
    return editAtRank(surface, {
      icon: "surface_split",
      zone: {
        label: "Surface à scinder",
        row: { type: "selection", key: "surface", accepts: ["surface"],
               hint: "Cliquez la surface",
               value: surfacePick(ctx.lastTree, spec.source) },
        changed: (v) => splitEditValues(v, spec),
        missing: problem,
      },
      groups: [{ label: "Courbe", rows: [
        { type: "selection", key: "tool",
          accepts: ["boundary", "surface", "sketch"],
          hint: "Puis la courbe posée dessus (projetée, d'intersection, "
            + "spline 3D)",
          value: shapePick(ctx.lastTree, spec.tool) }] }],
      values: () => ({}),
      problem: () => problem,
    });
  }

  // Surface désajustée : sa surface et sa face, au rang.
  function editUntrim(surface) {
    const spec = surface.surface;
    return editAtRank(surface, {
      icon: "surface_untrim",
      zone: {
        label: "Face",
        row: { type: "selection", key: "target",
               accepts: ["surfface", "surface"],
               hint: "Cliquez la face à rendre entière",
               value: surfaceFacePick(ctx.lastTree, spec.source, spec.face) },
        changed: (v) => untrimEditValues(v.target, spec),
        missing: "Désajuster : cliquez une face de surface",
      },
      groups: [],
      values: () => ({}),
      problem: () => "Désajuster : cliquez une face de surface",
    });
  }

  // Faces supprimées d'une surface : la zone de la création, remplie de
  // celles qu'elle retire, au rang (les faces d'une même surface).
  function editDeletedFaces(surface) {
    const spec = surface.surface;
    const problem = "Supprimer : des faces du solide, ou d'une même surface";
    return editAtRank(surface, {
      icon: "surface_delete_face",
      zone: {
        label: "Faces",
        row: { type: "selection", key: "faces", accepts: ["surfface"],
               multiple: true,
               hint: "Cliquez les faces à supprimer : sur le solide, ou "
                 + "sur une même surface",
               value: deletedFacesPick(ctx.lastTree, spec) },
        changed: (v) => deletedFacesValues(v.faces, spec),
        missing: problem,
      },
      groups: [],
      values: () => ({}),
      problem: () => problem,
    });
  }

  // Couture : ses surfaces, au rang.
  function editSew(surface) {
    const spec = surface.surface;
    const problem = "Coudre : au moins deux surfaces";
    return editAtRank(surface, {
      icon: "sew",
      note: "Si la peau cousue est fermée, elle devient un solide.",
      zone: {
        label: "Surfaces",
        row: { type: "selection", key: "surfaces", accepts: ["surface"],
               multiple: true, hint: "Cliquez les surfaces dans l'arbre",
               value: { items: (spec.surfaces ?? []).map(
                 (name) => surfacePick(ctx.lastTree, name)) } },
        changed: (v) => sewEditValues(v.surfaces, spec),
        missing: problem,
      },
      groups: [],
      values: () => ({}),
      problem: () => problem,
    });
  }

  // Surface médiane : ses deux faces, ou toutes les parois et une
  // épaisseur, sur la pièce à son rang. Sans aperçu, comme à la création.
  function editMid(surface) {
    const spec = surface.surface;
    const problem = "Médiane : les deux faces d'une paroi, ou toutes les "
      + "parois et une épaisseur";
    return editAtRank(surface, {
      icon: "surface_mid",
      preview: false,
      note: "La peau passe à mi-épaisseur et suit les cotes de la pièce. "
        + "Plans parallèles et cylindres concentriques : exact ; faces "
        + "inclinées ou courbes : surface passant par les milieux.",
      zone: {
        label: "Paroi",
        rows: [
          { type: "check", key: "auto", label: "Toutes les parois de la pièce",
            value: !!spec.auto },
          { type: "selection", key: "faces", accepts: ["face"],
            multiple: true, showIf: (v) => !v.auto,
            hint: "Cliquez les deux faces en vis-à-vis de la paroi",
            value: spec.faces ? shellFacesPick(spec.faces) : null },
          { type: "number", key: "thickness", label: "Épaisseur maximale",
            value: spec.thickness ?? 3, unit: "mm", min: 0.01,
            showIf: (v) => !!v.auto },
        ],
        changed: (v) => midEditValues(v, spec),
        missing: problem,
      },
      groups: [],
      values: () => ({}),
      problem: () => problem,
    });
  }

  async function editSurface(surface) {
    const editor = surfaceEditor(surface);
    if (editor) {
      await SURFACE_EDITORS[editor](surface);
    } else if (isFrozen(surface)) {
      say("Surface figée — non éditable");
    } else {
      say(t("{f} : aucun paramètre numérique éditable", { f: surface.label }));
    }
  }

  // Prolongement : son bord (la surface entière : tous ses bords) et sa
  // distance, comme à la création, sur la pièce à son rang.
  function editExtend(surface) {
    const spec = surface.surface;
    return editAtRank(surface, {
      icon: "surface_extend",
      zone: {
        label: "Bord à prolonger",
        row: { type: "selection", key: "target",
               accepts: ["boundary", "surface"],
               hint: "Cliquez un bord de la surface — ou la surface "
                 + "entière pour tous ses bords",
               value: extendPick(ctx.lastTree, spec) },
        changed: (v) => extendTargetValues(v.target, spec),
        missing: "Prolonger : un bord de surface et une distance positive",
      },
      groups: [{ label: "Paramètres", rows: [
        { type: "number", key: "distance", label: "Distance",
          value: spec.distance, unit: "mm", min: 0.01 }] }],
      values: (v) => {
        const distance = num(v.distance);
        if (!(distance > 0)) return null;
        return Math.abs(distance - spec.distance) > 1e-9 ? { distance } : {};
      },
      problem: () => "Prolonger : une distance positive",
    });
  }

  // Surface plane : l'esquisse de son contour, sur la pièce à son rang.
  function editPlanar(surface) {
    const spec = surface.surface;
    return editAtRank(surface, {
      icon: "surface_planar",
      note: "Le contour doit être fermé et plan.",
      zone: {
        label: "Contour",
        row: { type: "selection", key: "profile", accepts: ["sketch"],
               hint: "Cliquez l'esquisse du contour fermé",
               value: ownSketchPick(surface) },
        changed: (v) => planarEditValues(v.profile, spec),
        missing: "Surface plane : une esquisse au contour fermé",
      },
      groups: [],
      values: () => ({}),
      problem: () => "Surface plane : une esquisse au contour fermé",
    });
  }

  // Courbe d'intersection : ses deux surfaces, ou une surface et le
  // solide, comme à la création, sur la pièce à son rang.
  function editIntersection(surface) {
    const spec = surface.surface;
    return editAtRank(surface, {
      icon: "curve_intersection",
      zone: {
        label: "Surfaces",
        rows: [
          { type: "selection", key: "first", accepts: ["surface"],
            hint: "Cliquez une surface",
            value: surfacePick(ctx.lastTree, spec.first) },
          { type: "selection", key: "second", accepts: ["surface"],
            hint: "Puis la seconde surface",
            value: surfacePick(ctx.lastTree, spec.second),
            showIf: (v) => !v.body },
        ],
        changed: (v) => intersectionEditValues(v, spec),
        missing: "Intersection : deux surfaces, ou une surface et le solide",
      },
      groups: [{ label: "Options", rows: [
        { type: "check", key: "body", label: "Avec le solide",
          value: !!spec.body }] }],
      values: () => ({}),
      problem: () => "Intersection : deux surfaces, ou une surface et le solide",
    });
  }

  // Courbe projetée : son esquisse et la face où elle se pose, comme à la
  // création, sur la pièce à son rang.
  function editProject(surface) {
    const spec = surface.surface;
    return editAtRank(surface, {
      icon: "curve_project",
      note: "Les traits se projettent selon la normale de l'esquisse.",
      zone: {
        label: "Esquisse",
        row: { type: "selection", key: "sketch", accepts: ["sketch"],
               hint: "Cliquez l'esquisse à projeter",
               value: ownSketchPick(surface) },
        changed: (v) => projectEditValues(v, spec),
        missing: "Projeter : une esquisse puis une face de surface",
      },
      groups: [{ label: "Face cible", rows: [
        { type: "selection", key: "target", accepts: ["surfface", "surface"],
          hint: "Puis la face de surface où projeter",
          value: projectTargetPick(ctx.lastTree, spec) }] }],
      values: () => ({}),
      problem: () => "Projeter : une esquisse puis une face de surface",
    });
  }

  // Épaississement : sa surface et son épaisseur (signée), comme à la
  // création, sur la pièce à son rang.
  function editThicken(surface) {
    const spec = surface.surface;
    return editAtRank(surface, {
      icon: "thicken",
      zone: {
        label: "Surface",
        row: { type: "selection", key: "surface", accepts: ["surface"],
               hint: "Cliquez une surface dans l'arbre",
               value: surfacePick(ctx.lastTree, spec.source) },
        changed: (v) => sourceEditValues(v.surface, spec.source),
        missing: "Épaissir : une surface et une épaisseur non nulle",
      },
      groups: [{ label: "Paramètres", rows: [
        { type: "number", key: "thickness", label: "Épaisseur",
          value: spec.distance, unit: "mm" }] }],
      values: (v) => {
        const thickness = num(v.thickness);
        if (!thickness) return null;
        return Math.abs(thickness - spec.distance) > 1e-9
          ? { distance: thickness } : {};
      },
      problem: () => "Épaissir : une surface et une épaisseur non nulle",
    });
  }

  // Combiner : son opération et ses corps outils, comme à la création,
  // sur la pièce à son rang (les corps outils y reparaissent). Sans aperçu,
  // comme à la création.
  function editCombine(feature) {
    const spec = feature.combine;
    return editAtRank(feature, {
      icon: "boolean",
      preview: false,
      note: COMBINE_NOTE,
      // Un outil venu d'un module ne se re-choisit pas : l'opération seule.
      zone: spec.tools ? () => ({
        label: "Corps outils",
        after: true,
        rows: combineToolRows(ctx.lastTree, spec.tools),
        changed: (v) => combineEditValues(v, spec),
        missing: COMBINE_MISSING,
      }) : null,
      groups: [{ label: "Opération", rows: [
        { type: "select", key: "type", value: spec.type,
          options: COMBINE_TYPES }] }],
      values: (v) => combineEditValues(v, { ...spec, tools: null }),
      problem: () => COMBINE_MISSING,
    });
  }

  // Coupe par surface : sa surface outil, son côté, tout un côté ou une
  // bande épaisse, comme à la création, sur la pièce à son rang.
  function editSurfaceCut(feature) {
    const spec = feature.surface_cut;
    return editAtRank(feature, {
      icon: "surface_cut",
      note: "L'aperçu montre ce qui reste. La surface doit traverser le "
        + "solide de part en part ; en bande épaisse, seule la matière "
        + "qu'elle occupe part.",
      zone: {
        label: "Surface",
        row: { type: "selection", key: "surface", accepts: ["surface"],
               hint: "Cliquez la surface qui traverse le solide",
               value: surfacePick(ctx.lastTree, spec.surface) },
        changed: (v) => sourceEditValues(v.surface, spec.surface, "surface"),
        missing: "Couper : cliquez une surface",
      },
      groups: [{ label: "Options", rows: [
        { type: "check", key: "flip", label: "Inverser le côté",
          value: spec.flip },
        { type: "check", key: "thick", label: "Enlever une bande épaisse",
          value: !!spec.thickness },
        { type: "number", key: "thickness", label: "Épaisseur",
          value: spec.thickness ?? 2, unit: "mm", min: 0.01,
          showIf: (v) => v.thick },
      ] }],
      values: (v) => cutOptionValues(v, spec),
      problem: () => "Couper : une épaisseur positive",
    });
  }

  // Patron à plat : le panneau de la création, au rang — sa face de
  // surface revient dans la zone, un clic sur une autre la remplace —, et
  // sa déformation mesurée (le patron suit la surface d'origine).
  function editFlatten(surface) {
    const spec = surface.surface;
    const exact = (spec.area_error ?? 0) < 0.5 && (spec.edge_error ?? 0) < 0.5;
    return editAtRank(surface, {
      icon: "surface_flatten",
      zone: {
        label: "Face",
        row: { type: "selection", key: "target",
               accepts: ["surfface", "surface"],
               hint: "Cliquez la face de surface à aplatir",
               value: projectTargetPick(ctx.lastTree, spec) },
        changed: (v) => flattenEditValues(v.target, spec),
        missing: "Aplatir : cliquez une face de surface",
      },
      groups: [{
        label: "Déformation du patron",
        rows: [
          { type: "note", readonly: true, text: t(
            "Aire : {a} % · contour : {e} %",
            { a: fmtPct(spec.area_error), e: fmtPct(spec.edge_error) }) },
          { type: "note", readonly: true, text: exact
            ? t("Face développable : le patron est exact.")
            : t("Face à double courbure : le patron s'étire pour se "
              + "mettre à plat ; ces écarts disent de combien.") },
        ],
      }],
      values: () => ({}),
      problem: () => "Aplatir : cliquez une face de surface",
    });
  }

  function fmtPct(value) {
    return (Math.round((value ?? 0) * 100) / 100).toLocaleString(
      document.documentElement.lang || undefined);
  }

  // Forme libre : hauteur et rayon d'influence.
  // Forme libre : sa surface, ses points poussés, le rayon et les bords
  // fixes, comme à la création, sur la pièce à son rang.
  function editFreeform(surface) {
    const spec = surface.surface;
    return editAtRank(surface, {
      icon: "surface_freeform",
      note: "Chaque point bombe la surface selon sa normale, de sa hauteur "
        + "(4e colonne ; négative : un creux).",
      zone: {
        label: "Surface",
        row: { type: "selection", key: "surface", accepts: ["surface"],
               hint: "Cliquez la surface à déformer",
               value: surfacePick(ctx.lastTree, spec.source) },
        changed: (v) => sourceEditValues(v.surface, spec.source),
        missing: "Forme libre : une surface, des points à pousser, un rayon",
      },
      groups: [
        { label: "Points à pousser",
          rows: [{ type: "points", key: "pushes", value: spec.pushes,
                   extra: { label: "Hauteur", value: 5 },
                   empty: "Puis cliquez les points à pousser, sur la "
                     + "surface" }] },
        { label: "Paramètres",
          rows: [
            { type: "number", key: "radius", label: "Rayon d'influence",
              value: spec.radius, unit: "mm", min: 0.01 },
            { type: "check", key: "keepEdges", label: "Bords fixes",
              value: spec.keep_edges },
          ] },
      ],
      values: (v) => freeformEditValues(v, spec),
      problem: () => "Forme libre : une surface, des points à pousser, un "
        + "rayon",
    });
  }

  // Congé de surface : ses arêtes et son rayon, comme à la création, sur
  // la pièce à son rang.
  function editSurfaceFillet(surface) {
    const spec = surface.surface;
    return editAtRank(surface, {
      icon: "surface_fillet",
      note: "Deux surfaces séparées se cousent d'abord (Coudre).",
      zone: {
        label: "Arêtes",
        row: { type: "selection", key: "edges", accepts: ["boundary"],
               multiple: true,
               hint: "Cliquez les arêtes entre deux faces d'une surface",
               value: filletEdgesPick(ctx.lastTree, spec) },
        changed: (v) => filletEdgesValues(v.edges, spec),
        missing: "Congé : des arêtes d'une même surface et un rayon",
      },
      groups: [{ label: "Paramètres", rows: [
        { type: "number", key: "radius", label: "Rayon",
          value: spec.radius, unit: "mm", min: 0.01 }] }],
      values: (v) => {
        const radius = num(v.radius);
        if (!(radius > 0)) return null;
        return Math.abs(radius - spec.radius) > 1e-9 ? { radius } : {};
      },
      problem: () => "Congé : des arêtes d'une même surface et un rayon",
    });
  }

  // Surface décalée : sa surface, sa distance et son côté, comme à la
  // création, sur la pièce à son rang.
  function editOffset(surface) {
    const spec = surface.surface;
    return editAtRank(surface, {
      icon: "surface_offset",
      note: "Distance 0 : une copie de la surface.",
      zone: {
        label: "Surface",
        row: { type: "selection", key: "surface", accepts: ["surface"],
               hint: "Cliquez la surface à décaler",
               value: surfacePick(ctx.lastTree, spec.source) },
        changed: (v) => sourceEditValues(v.surface, spec.source),
        missing: "Surface décalée : une surface et une distance",
      },
      groups: [{ label: "Paramètres", rows: [
        { type: "number", key: "distance", label: "Distance",
          value: Math.abs(spec.distance), unit: "mm" },
        { type: "check", key: "flip", label: "Inverser le côté",
          value: spec.distance < 0 }] }],
      values: (v) => signedEditValues(v, spec.distance),
      problem: () => "Surface décalée : une surface et une distance",
    });
  }

  // Surface radiée : une distance pilotée par une équation garde le
  // panneau des cotes, qui la montre.
  // Hélice 3D : le panneau de la création, ses cotes, son axe et son sens.
  async function editHelixCurve(surface) {
    let info;
    try {
      info = await call("get_params", { feature: surface.name });
    } catch (error) {
      say(error.message, true);
      return;
    }
    const current = { ...surface.surface };
    for (const p of info.params) current[p.key] = p.value;
    return editAtRank(surface, {
      icon: "nodes_helix",
      note: "Une courbe : trajectoire d'une surface balayée ou d'un "
        + "balayage (ressort, filet). Conicité ≠ 0 : spirale conique.",
      params: info.params,
      groups: [{ label: "Paramètres", rows: helixCurveRows(current) }],
      values: (v) => helixCurveEditValues(v, current),
      problem: () => "Hélice : pas, hauteur et rayon positifs",
    });
  }

  async function editRadiate(surface) {
    let info;
    try {
      info = await call("get_params", { feature: surface.name });
    } catch (error) {
      say(error.message, true);
      return;
    }
    const distance = info.params.find((p) => p.key === "distance");
    if (!distance || distance.expr) {
      editParams({ name: surface.name, label: surface.label,
                   type_key: surface.type_key });
      return;
    }
    // Son contour et sa distance, comme à la création, sur la pièce à son
    // rang.
    const spec = surface.surface;
    return editAtRank(surface, {
      icon: "surface_radiate",
      note: "Une bande plane part du contour, dans son plan (une collerette).",
      zone: {
        label: "Contour plan",
        row: { type: "selection", key: "boundary",
               accepts: ["boundary", "sketch", "surface"], multiple: true,
               hint: "Cliquez les arêtes d'un contour plan : solide, "
                 + "surface ou esquisse",
               value: contourPick(ctx.lastTree, spec) },
        changed: (v) => contourValues(v.boundary, spec),
        missing: "Radiée : un contour plan et une distance",
      },
      groups: [{ label: "Paramètres", rows: [
        { type: "number", key: "distance", label: "Distance",
          value: Math.abs(distance.value), unit: "mm" },
        { type: "check", key: "flip", label: "Vers l'intérieur",
          value: distance.value < 0 }] }],
      values: (v) => (num(v.distance)
        ? signedEditValues(v, distance.value) : null),
      problem: () => "Radiée : un contour plan et une distance",
    });
  }

  // Ajustement : son outil, la surface ajustée et la partie gardée (un
  // clic dessus), comme à la création, sur la pièce à son rang.
  function editTrim(surface) {
    const spec = surface.surface;
    return editAtRank(surface, {
      icon: "surface_trim",
      zone: {
        label: "Outil de coupe",
        row: { type: "selection", key: "tool", accepts: ["surface"],
               hint: "Cliquez la surface qui coupe",
               value: surfacePick(ctx.lastTree, spec.tool) },
        changed: (v) => trimEditValues(v, spec),
        missing: "Ajuster : l'outil, puis la partie à garder d'une autre "
          + "surface",
      },
      groups: [{ label: "Partie à garder", rows: [
        { type: "selection", key: "keep", accepts: ["surfpoint"],
          hint: "Puis cliquez, sur la surface à ajuster, la partie à garder",
          value: trimKeepPick(ctx.lastTree, spec) }] }],
      values: () => ({}),
      problem: () => "Ajuster : l'outil, puis la partie à garder d'une "
        + "autre surface",
    });
  }

  function findSketch(tree, name) {
    const stack = [...(tree?.features ?? [])];
    while (stack.length) {
      const item = stack.pop();
      if (!item) continue;
      if (item.name === name) return item;
      if (item.children) stack.push(...item.children);
    }
    return null;
  }

  /** Les cotes d'une réédition, et les corps fondus (ou creusés) s'ils
   *  ont changé (`bodyChoiceValues`, sur l'arbre de l'ouverture du panneau). */
  function withBodyChoices(values, v, feature, tree) {
    return values && { ...values, ...bodyChoiceValues(v, feature, tree) };
  }

  /** Révolution, ajout ou enlèvement : le panneau de la création, rempli.
   *  Quand une face peut l'arrêter, la pièce se montre à son rang
   *  (`rank_view`) : la face d'arrivée et l'arête d'axe s'y cliquent. */
  async function editRevolved(feature) {
    const spec = feature.revolution;
    const tree = ctx.lastTree;
    const sketch = findSketch(tree, spec.profile);
    const toFace = !!spec.to_face || spec.cond === "face";
    const atRank = toFace
      ? await call("rank_view", { feature: feature.name }).catch(() => null)
      : null;
    if (atRank) await refresh(Promise.resolve(atRank));
    const groups = [...revolutionGroups(sketch, {
      angle: chamferFieldValue(feature.params, "angle", spec.angle),
      axis: spec.axis,
      axisLabel: spec.axis_label,
      reversed: spec.reversed,
      midplane: spec.midplane,
      angle2: spec.angle2,
      cond: spec.cond,
      face: spec.face,
      thin: thinEditInitial(feature),
      toFace,
      edit: true,
    }), ...contourGroups(feature), ...bodyChoiceGroups(feature, tree)];
    const { build, plain } = withEquations(feature.params, groups,
      (v) => (revolvedLeaveProblem(v, feature, tree) ? null
        : withBodyChoices(revolutionEditValues(v, spec, feature.params,
          feature.thin), v, feature, tree)));
    const problem = (v) => revolvedLeaveProblem(v, feature, tree)
      ?? revolutionProblem(plain(v));
    let applied = false;
    const preview = (v, how) => {
      const values = build(v);
      schedulePreview(values
        ? editPreview(feature, v, values) : null, how);
    };
    panel.open({
      icon: TREE_ICONS[feature.type_key] ?? "revolve",
      title: feature.label,
      groups,
      hint: (v) => (build(v) ? null : problem(v)),
      onChange: preview,
      // L'œil de l'en-tête, comme à la création.
      onPreview: (on, v) => (on ? preview(v) : schedulePreview(null)),
      onClose: () => {
        // Fermé sans réédition : la barre revient (voir editAtRank).
        setTimeout(() => {
          if (atRank && !applied) refresh(call("rank_view_end"));
        }, 0);
      },
      onApply: (v) => {
        const values = build(v);
        if (values === null) {
          say(problem(v), true);
          return;
        }
        applied = applyEdit(feature, v, values);
      },
    });
    // La face d'arrivée se surligne, et un clic la remplace.
    if (atRank && spec.cond === "face" && Number.isInteger(spec.face)) {
      ctx.selectFaceId?.(spec.face);
    }
  }

  /** Extrusion ou enlèvement : le panneau de la création, rempli de ses
   *  conditions, de ses cotes et de sa paroi mince. Quand un « jusqu'à »
   *  peut l'arrêter, la pièce se montre à son rang (`rank_view`) : la face
   *  d'arrivée s'y clique, celle de la fonction d'avant. */
  async function editExtrude(feature) {
    const kind = feature.type_key === "pocket" ? "pocket" : "pad";
    const initial = extrudeEditInitial(feature);
    const tree = ctx.lastTree;
    const abilities = {
      start: ctx.engineInfo?.extrude_start !== false,
      body: feature.body ?? tree?.bodies?.find((b) => b.active)?.name ?? null };
    const toFace = extrudeGroups(kind, initial).flatMap((g) => g.rows)
      .find((row) => row.key === "cond").options.some(([c]) => c === "face");
    const atRank = toFace
      ? await call("rank_view", { feature: feature.name }).catch(() => null)
      : null;
    if (atRank) await refresh(Promise.resolve(atRank));
    // La flèche du moteur vaut pour le sens d'avant : elle s'efface tant
    // que le sens ou la condition change.
    const depth = ctx.editDepthHandle?.(feature);
    const sameWay = (values) => !["cond", "midplane", "reversed", "cond2",
      "start", "start_offset", "start_face", "start_vertex", "axis"]
      .some((key) => key in values);
    let applied = false;
    const preview = (v, how) => {
      const values = build(v);
      schedulePreview(values
        ? editPreview(feature, v, values) : null, how);
      return values;
    };
    // Comme à la création : la ligne « Profil » et l'œil de l'aperçu.
    const sketch = (feature.children ?? []).find(
      (child) => child.type_key === "sketch");
    const groups = [
      { label: "Profil", rows: [{ type: "note",
        text: t("Profil : {p}", { p: sketch?.label ?? "—" }) }] },
      ...extrudeGroups(kind, initial, abilities),
      ...contourGroups(feature), ...bodyChoiceGroups(feature, tree)];
    const { build, plain } = withEquations(feature.params, groups,
      (v) => (extrudeMergeProblem(v, feature, tree) ? null
        : withBodyChoices(extrudeEditValues(v, feature), v, feature, tree)));
    panel.open({
      icon: TREE_ICONS[feature.type_key] ?? "body",
      title: feature.label,
      groups,
      hint: (v) => (build(v) ? null
        : pendingHint(extrudeEditProblem(plain(v), feature, tree), groups, v)),
      onChange: (v, how) => {
        const values = preview(v, how);
        depth?.update(values && sameWay(values) ? plain(v) : {});
      },
      onPreview: (on, v) => (on ? preview(v) : schedulePreview(null)),
      onClose: () => {
        depth?.close();
        // Fermé sans réédition : la barre revient (voir editAtRank).
        setTimeout(() => {
          if (atRank && !applied) refresh(call("rank_view_end"));
        }, 0);
      },
      onApply: (v) => {
        const values = build(v);
        if (values === null) {
          say(extrudeEditProblem(plain(v), feature, tree), true);
          return;
        }
        applied = applyEdit(feature, v, values);
      },
    });
    // La face d'arrivée se surligne, et un clic la remplace.
    if (atRank && initial.cond === "face" && initial.face !== null) {
      ctx.selectFaceId?.(initial.face);
    }
  }

  /** Lissage : le panneau de la création, au rang. Ses profils reviennent
   *  dans leur zone, dans l'ordre du lissage : un clic dans l'arbre retire
   *  une esquisse de la zone, ou l'ajoute au bout. Le genre (ajout,
   *  enlèvement) reste. */
  function editLoft(feature) {
    const swept = feature.swept;
    const tree = ctx.lastTree;
    return editAtRank(feature, {
      icon: TREE_ICONS[feature.type_key] ?? "loft",
      zone: {
        label: "Profils",
        row: { type: "selection", key: "profiles", accepts: ["sketch"],
               multiple: true,
               hint: "Cliquez les esquisses dans l'arbre, dans " +
                     "l'ordre du lissage",
               value: loftProfilesPick(swept) },
        changed: (v) => loftProfilesValues(v.profiles, swept),
        missing: "Lissage : au moins deux profils",
      },
      groups: [{ label: "Options", rows: loftOptionRows(swept) },
               ...loftEndGroups(swept),
               loftGuideGroup(swept),
               ...bodyChoiceGroups(feature, tree)],
      values: (v) => withBodyChoices(loftOptionValues(v, swept), v,
                                     feature, tree),
      problem: () => "Lissage : au moins deux profils",
    });
  }

  /** Balayage : le panneau de la création, au rang — son profil et sa
   *  trajectoire (une esquisse ou une courbe 3D) reviennent dans leurs
   *  zones. */
  function editSweep(feature) {
    const swept = feature.swept;
    const problem = (v) => sweepProblem(v, feature.params);
    const tree = ctx.lastTree;
    return editAtRank(feature, {
      icon: TREE_ICONS[feature.type_key] ?? "sweep",
      zone: {
        label: "Profil",
        rows: sweepProfileRows(swept, feature.params),
        changed: (v) => sweepEditValues(v, swept, feature.params),
        missing: problem,
      },
      groups: [{ label: "Trajectoire", rows: [
        { type: "selection", key: "spine", accepts: ["sketch", "surface"],
          hint: "Puis la trajectoire : une esquisse ou une spline 3D",
          value: sweptPick(swept.spine) }] },
               ...sweepOptionGroups(swept, feature.params),
               ...bodyChoiceGroups(feature, tree)],
      values: (v) => withBodyChoices({}, v, feature, tree),
      problem,
    });
  }

  function editChamfer(feature) {
    const spec = feature.chamfer;
    return editAtRank(feature, {
      icon: "chamfer",
      zone: dressupZone(feature, "Éléments à chanfreiner"),
      groups: [{ label: "Paramètres du chanfrein", rows: chamferRows({
        kind: spec.type,
        size: chamferFieldValue(feature.params, "size", spec.size),
        size2: chamferFieldValue(feature.params, "size2", spec.size2),
        angle: chamferFieldValue(feature.params, "angle", spec.angle),
        flip: spec.flip,
      }) }],
      values: (v) => chamferEditValues(v, spec, feature.params),
      problem: (v) => chamferProblem(v),
    });
  }

  function editFillet(feature) {
    return editAtRank(feature, {
      icon: "fillet",
      zone: dressupZone(feature, "Éléments à arrondir"),
      groups: [{ label: "Paramètres du congé",
                 rows: filletEditRows(feature) }],
      values: (v) => filletEditValues(v, feature),
      problem: () => "Valeur invalide",
      // La bulle de rayon suit la saisie, comme à la création.
      onValues: (v) => ctx.updateFilletRadiusBubble?.(v),
    });
  }

  /** Coque : ses faces ouvertes, son épaisseur et son sens. */
  function editShell(feature) {
    const faces = feature.shell?.faces;
    const closed = !!feature.shell?.closed;
    return editAtRank(feature, {
      icon: "shell",
      zone: faces ? {
        label: "Faces à supprimer",
        row: { type: "selection", key: "faces", accepts: ["face"],
               multiple: true,
               hint: "Cliquez les faces à ouvrir — un second clic retire",
               value: shellFacesPick(faces) },
        showIf: (v) => !v.closed,
        changed: (v) => shellOpeningValues(v, faces, closed),
        missing: "Coque : cliquez au moins une face à ouvrir",
      } : null,
      groups: shellEditGroups(feature),
      values: (v) => shellEditValues(v, feature),
      problem: () => "Épaisseur invalide",
    });
  }

  /** Supprimer la face du solide : ses faces, sur la pièce à son rang. */
  function editDeleteFace(feature) {
    const faces = feature.delete_face.faces;
    const problem = "Supprimer : des faces du solide, ou d'une même surface";
    return editAtRank(feature, {
      icon: "surface_delete_face",
      zone: {
        label: "Faces",
        row: { type: "selection", key: "faces", accepts: ["face"],
               multiple: true,
               hint: "Cliquez les faces à supprimer : sur le solide, ou "
                 + "sur une même surface",
               value: shellFacesPick(faces) },
        changed: (v) => shellFacesValues(v.faces, faces),
        missing: problem,
      },
      groups: [],
      values: () => ({}),
      problem: () => problem,
    });
  }

  /** Remplacer la face : la face du solide, au rang, et sa surface. */
  function editReplaceFace(feature) {
    const spec = feature.replace_face;
    const problem = "Remplacer : une face du solide, puis une surface";
    return editAtRank(feature, {
      icon: "replace_face",
      zone: {
        label: "Face du solide",
        row: { type: "selection", key: "face", accepts: ["face"],
               hint: "Cliquez la face à remplacer",
               value: { kind: "face", face: spec.face } },
        changed: (v) => replaceFaceValues(v, spec),
        missing: problem,
        select: () => ctx.selectFaceId?.(spec.face),
      },
      groups: [{ label: "Surface de remplacement", rows: [
        { type: "selection", key: "surface", accepts: ["surface"],
          hint: "Puis la surface, qui doit couvrir toute la face",
          value: surfacePick(ctx.lastTree, spec.surface) }] }],
      values: () => ({}),
      problem: () => problem,
    });
  }

  /** Déplacer une face : le panneau de la création, ses faces et son arête
   *  sur la pièce à son rang. */
  function editMoveFace(feature) {
    const state = feature.move_face;
    return editAtRank(feature, {
      icon: "move_face",
      zone: moveFaceZone(state),
      groups: moveFaceGroups(state),
      values: (v) => moveFaceEditValues(v, state),
      problem: (v) => moveFaceProblem(v),
    });
  }

  /** Congé plein : ses trois faces, sur la pièce à son rang. */
  function editFullRound(feature) {
    const zone = fullRoundZone(feature.full_round);
    return editAtRank(feature, {
      icon: "full_round",
      zone,
      groups: [],
      values: () => ({}),
      problem: (v) => zone.missing(v),
    });
  }

  /** Enroulement : le panneau de la création, sa face sur la pièce à son
   *  rang ; son esquisse se redessine à part. */
  function editWrap(feature) {
    const state = feature.wrap;
    const child = feature.children?.find((c) => c.name === state.sketch);
    const sketch = state.sketch
      ? { name: state.sketch, label: child?.label } : null;
    const problem = (v) => {
      const missing = wrapProblem(v);
      return missing.text ?? missing;
    };
    return editAtRank(feature, {
      icon: "wrap",
      zone: {
        label: "Face cylindrique",
        row: wrapFaceRow(state.face),
        changed: (v) => wrapEditValues(v, state),
        missing: problem,
        select: () => (Number.isInteger(state.face)
          ? ctx.selectFaceId?.(state.face) : null),
      },
      groups: wrapGroups(state, sketch),
      values: () => ({}),
      problem,
    });
  }

  /** Dépouille : ses faces, son plan neutre, son angle et son sens. */
  function editDraft(feature) {
    const faces = feature.draft?.faces;
    return editAtRank(feature, {
      icon: "draft",
      zone: faces ? {
        label: "Faces à dépouiller",
        row: { type: "selection", key: "faces", accepts: ["face"],
               multiple: true,
               hint: "Cliquez les faces à dépouiller — un second clic retire",
               value: shellFacesPick(faces) },
        changed: (v) => draftFacesValues(v.faces, faces),
        missing: "Dépouille : cliquez au moins une face",
      } : null,
      groups: draftEditGroups(feature),
      values: (v) => draftEditValues(v, feature),
      problem: () => "Valeur invalide",
    });
  }

  /** Perçage : ses positions (posé par « face, clics »), son type, ses
   *  cotes, sa condition de fin et les corps qu'il creuse. */
  function editHole(feature) {
    const tree = ctx.lastTree;
    const positions = feature.positions;
    // La flèche du moteur part du premier trou d'avant, borgne : elle
    // s'efface tant que la condition ou les positions changent.
    const depth = ctx.editDepthHandle?.(feature);
    const sameWay = (v) => v.cond === feature.hole?.cond && (!positions
      || !Object.keys(holePositionValues(v.pos, positions) ?? { pos: 1 })
        .length);
    return editAtRank(feature, {
      icon: "hole",
      zone: positions ? {
        label: "Positions",
        row: holePositionsRow(holePositionsPick(positions)),
        changed: (v) => holePositionValues(v.pos, positions),
        missing: (v) => holePositions(v.pos)?.error
          ?? "Cliquez les centres des trous sur une face",
      } : null,
      groups: [...holeGroups(holeEditInitial(feature)),
               ...bodyChoiceGroups(feature, tree)],
      values: (v) => withBodyChoices(holeEditValues(v, feature), v, feature,
                                     tree),
      problem: holeProblem,
      onValues: (v) => depth?.update(sameWay(v) ? v : {}),
      onClosed: () => depth?.close(),
    });
  }

  /** Zone d'un congé ou d'un chanfrein : ses arêtes, ou sa face. */
  function dressupZone(feature, label) {
    // Vide quand tout ce qu'il prenait a disparu : la zone reste, à remplir.
    const value = dressupPick(feature.dressup);
    if (!value && !feature.dressup) return null;
    return {
      label,
      row: { type: "selection", key: "sel", accepts: ["edges", "face"],
             edgeSet: true,
             hint: "Cliquez des arêtes ou des faces (un second clic retire)", value },
      changed: (v) => dressupPickValues(v.sel, feature.dressup),
      missing: "Cliquez des arêtes ou des faces (un second clic retire)",
      select: () => value && (value.kind === "edges"
        ? ctx.selectEdgeIds?.(value.edges) : ctx.selectFaceId?.(value.face)),
    };
  }

  /** Habillage (congé, chanfrein, coque, dépouille) : le panneau de la
   *  création, sa zone remplie de ce qu'il vise. Comme dans les modeleurs
   *  courants, cela se re-choisit sur la pièce à son rang (`rank_view`,
   *  la barre juste au-dessus de lui) : ses arêtes, ses faces y existent
   *  encore, et l'aperçu le montre réédité. Sans la vue au rang (refusée)
   *  ni zone, seuls ses réglages se rééditent, sur la pièce d'aujourd'hui.
   *
   *  `zone` et `groups` peuvent être des fonctions : lues une fois la
   *  pièce à son rang, elles y prennent les noms des corps.
   *  `zone` : `{ label, row, changed(v), missing, select?() }` — `changed`
   *  rend `{}` (inchangée), les valeurs `set_params` du re-choix, ou null
   *  (vide) ; `select` donne à la vue ce que la zone contient.
   *  `onValues(v)` : appelé à chaque saisie (la bulle de rayon d'un
   *  congé, la flèche d'un perçage) ; `onClosed()` : à la fermeture.
   *  `params` : ses cotes, quand `feature` ne les porte pas. */
  async function editAtRank(feature, { icon, title, note, zone, groups,
    values, problem, params, preview = true, onValues, onClosed }) {
    const atRank = zone
      ? await call("rank_view", { feature: feature.name }).catch(() => null)
      : null;
    if (atRank) await refresh(Promise.resolve(atRank));
    const read = (part) => (typeof part === "function" ? part() : part);
    const pick = atRank ? read(zone) : null;
    const ownGroups = read(groups);
    const numbers = (v) => {
      const own = values(v);
      if (own === null || !pick) return own;
      const chosen = pick.changed(v);
      return chosen === null ? null : { ...own, ...chosen };
    };
    // `groups` : plusieurs zones, chacune son titre.
    const zoneRows = pick?.groups?.flatMap((group) => group.rows)
      ?? (pick ? pick.rows ?? [pick.row] : []);
    // Les équations de la fonction, à leur place dans le panneau.
    const { build, plain } = withEquations(params ?? feature.params,
      [...ownGroups, { rows: zoneRows }], numbers);
    const missing = (v) => (pick && pick.changed(v) === null
      ? (typeof pick.missing === "function" ? pick.missing(plain(v))
        : pick.missing)
      : problem(plain(v)));
    let applied = false;
    // La zone vient d'abord, ou après les autres groupes (`after`) ; elle
    // peut ne se montrer que selon eux (`showIf`).
    const zoneGroups = pick ? pick.groups ?? [{ label: pick.label,
      rows: zoneRows,
      ...(pick.showIf ? { showIf: pick.showIf } : {}) }] : [];
    panel.open({
      icon,
      title: title ?? feature.label,
      ...(note ? { note } : {}),
      groups: pick?.after ? [...ownGroups, ...zoneGroups]
        : [...zoneGroups, ...ownGroups],
      hint: (v) => (build(v) ? null : missing(v)),
      onChange: (v, how) => {
        onValues?.(v);
        // Sans aperçu (un booléen, qui peut durer) : comme à la création.
        if (!preview) return;
        const changed = build(v);
        schedulePreview(changed
          ? { op: "set_params",
              params: { feature: feature.name, values: changed } }
          : null, how);
      },
      // Fermé sans réédition : la barre revient (voir editRemoveBodies).
      onClose: () => {
        onClosed?.();
        setTimeout(() => {
          if (atRank && !applied) refresh(call("rank_view_end"));
        }, 0);
      },
      onApply: (v) => {
        const changed = build(v);
        if (changed === null) {
          say(t(missing(v)), true);
          return;
        }
        if (!Object.keys(changed).length) return;
        applied = true;
        settleEdit(feature, v, call("set_params",
          { feature: feature.name, values: changed }));
      },
    });
    // La vue surligne ce que la zone contient, et Ctrl+clic part de là.
    pick?.select?.();
  }

  /** Les genres qui prennent des zones de leur esquisse. */
  const ZONE_KEYS = ["pad", "pocket", "revolution", "groove"];

  /** Groupes « Contours », d'une fonction dont l'esquisse en a plusieurs,
   *  et « Zones d'esquisse ». */
  function contourGroups(feature) {
    const profile = feature.profile;
    return [
      ...(profile?.count > 1
        ? [contourGroup(profile.sizes, profile.used)] : []),
      ...(profile && ZONE_KEYS.includes(feature.type_key)
        ? [zoneGroup(profile.sketch, profile.zones)] : []),
    ];
  }

  /** Les contours cochés d'une réédition : null si rien n'a changé, liste
   *  vide s'ils sont tous pris ; `undefined` si aucun n'est coché. */
  function changedContours(feature, v) {
    const profile = feature.profile;
    if (!(profile?.count > 1) || zonesOf(v).length) return null;
    const chosen = checkedContours(v, profile.count)
      ?? [...Array(profile.count).keys()];
    if (!chosen.length) return undefined;
    const same = chosen.length === profile.used.length
      && chosen.every((i) => profile.used.includes(i));
    if (same) return null;
    return chosen.length === profile.count ? [] : chosen;
  }

  /** L'aperçu d'une réédition : les zones, tant que rien d'autre n'a
   *  changé, sinon les paramètres. Rien pour une paroi mince dont les
   *  contours changent : le moteur jugerait ceux d'avant. */
  function editPreview(feature, v, values) {
    if (v.thin && changedContours(feature, v) !== null) return null;
    const zones = feature.profile && changedZones(v, feature.profile.zones);
    return zones && !Object.keys(values ?? {}).length
      ? { op: "set_profile_zones", params: { feature: feature.name, zones } }
      : { op: "set_params", params: { feature: feature.name, values } };
  }

  /** OK d'une réédition : les zones, les paramètres, puis les contours
   *  s'ils ont changé — chacun son appel, l'arbre suit. Les zones
   *  d'abord : perdues, elles tiennent la fonction en erreur. Une paroi
   *  mince veut ses contours avant : emboîtés, elle les refuse. Vrai si
   *  un appel part. */
  function applyEdit(feature, v, values) {
    const profile = feature.profile;
    const zones = profile ? changedZones(v, profile.zones) : null;
    const contours = changedContours(feature, v);
    if (contours === undefined) {
      say(t("Contours : cochez au moins un contour"), true);
      return false;
    }
    const hasValues = Object.keys(values ?? {}).length > 0;
    if (!hasValues && contours === null && zones === null) return false;
    const edited = (async () => {
      let tree = null;
      // Des contours cochés prennent la place des zones d'eux-mêmes.
      if (zones !== null && (zones.length || contours === null)) {
        tree = await call("set_profile_zones",
          { feature: feature.name, zones });
      }
      const steps = [];
      if (hasValues) {
        steps.push(["set_params", { feature: feature.name, values }]);
      }
      if (contours !== null) {
        steps[v.thin ? "unshift" : "push"](["set_profile_contours",
          { feature: feature.name, contours }]);
      }
      for (const [op, params] of steps) tree = await call(op, params);
      return tree;
    })();
    settleEdit(feature, v, edited);
    return true;
  }

  /** Suite d'une réédition envoyée (`edited`). Refusée, la pièce
   *  d'aujourd'hui revient (le moteur a rendu la barre avant d'essayer) et
   *  le panneau se rouvre avec la saisie `v`, comme à la création ; le
   *  message reste affiché. */
  function settleEdit(feature, v, edited) {
    edited.catch(async (error) => {
      await refresh(call("get_tree"));
      // Une autre commande s'est ouverte entre-temps : elle garde la main.
      if (!panel.active) {
        const { name } = feature;
        const surface = (ctx.lastTree?.surfaces ?? [])
          .find((s) => s.name === name);
        const fresh = findSketch(ctx.lastTree, name);
        if (surface) await editSurface(surface);
        else if (fresh) await editFeature(fresh);
        if (panel.active) panel.restore(v);
      }
      say(error.message, true);
    });
    refresh(edited);
  }

  /** Suppression de corps : le panneau de la création, sur les corps qui
   *  existent à son rang, sa zone remplie de ce qu'elle vise. OK la réécrit sur
   *  place, sans changer son rang.
   *
   *  Le temps du panneau, la pièce se montre à son rang (`rank_view`, la
   *  barre juste au-dessus d'elle, sans pas d'annulation) : ce qu'elle
   *  supprime se revoit et se clique, dans la vue comme dans le dossier. */
  async function editRemoveBodies(feature) {
    let info;
    try {
      info = await call("remove_bodies_info", { feature: feature.name });
    } catch (error) {
      say(error.message, true);
      return;
    }
    // Sans la vue au rang (refusée), le panneau s'ouvre sur la pièce
    // d'aujourd'hui, comme avant.
    const atRank = await call("rank_view", { feature: feature.name })
      .catch(() => null);
    if (atRank) await refresh(Promise.resolve(atRank));
    const params = (v) => removeBodiesParams(v, info.candidates);
    let applied = false;
    panel.open({
      icon: "remove_bodies",
      title: info.label,
      groups: removeBodiesGroups(info.candidates, info.keep),
      note: REMOVE_BODIES_NOTE,
      hint: (v) => (params(v) ? null : "Choisissez au moins un corps"),
      // Fermé sans réédition (annuler, Échap, autre panneau) : la barre
      // revient. Le moteur la rend aussi de lui-même avant la réédition ;
      // un seul appel part, l'ordre de deux appels n'étant pas garanti.
      onClose: () => setTimeout(() => {
        if (atRank && !applied) refresh(call("rank_view_end"));
      }, 0),
      onApply: (v) => {
        if (!params(v)) {
          say(t("Choisissez au moins un corps"), true);
          return;
        }
        applied = true;
        settleEdit(feature, v, call("edit_remove_bodies",
          { feature: feature.name, ...params(v) }));
      },
    });
  }

  /** Travail sur des corps : le panneau de la création, au rang. Une
   *  pièce insérée ne prend aucun corps : ni zone, ni vue au rang. */
  function editBodyOp(feature) {
    const { body_op: kind, op_state: state } = feature;
    return editAtRank(feature, {
      icon: bodyOpIcon(feature),
      ...(kind === "insert" ? {} : { zone: () => ({
        label: "Corps",
        row: bodyOpEditZone(() => ctx.lastTree, state),
        changed: (v) => bodyOpBodiesValues(v, state),
        missing: (v) => (bodyOpBodiesValues(v, state) === null
          ? BODIES_MISSING : bodyOpProblem(kind, v, state)),
      }) }),
      groups: () => bodyOpEditGroups(kind, edgeAtRank(state, ctx.lastTree), {
        chooseFile: async () => {
          const path = await ctx.pickFile?.("component");
          if (!path) return;
          panel.close({ silent: true });
          refresh(call("set_params",
            { feature: feature.name, values: { path } }));
        } }),
      values: (v) => bodyOpEditValues(kind, v, state),
      problem: (v) => bodyOpProblem(kind, v, state),
    });
  }

  /** Plan d'une esquisse (menu « Changer de plan… ») : un plan d'origine,
   *  un plan de référence ou une face de la pièce à son rang, avec
   *  l'aperçu des fonctions qui la prennent. */
  function editSketchPlane(sketch) {
    const support = sketch.support ?? null;
    const face = Number.isInteger(support?.face) ? support.face : null;
    return editAtRank(sketch, {
      icon: "Sketcher_Sketch",
      title: t("Plan de l'esquisse — {s}", { s: sketch.label }),
      note: "Les entités gardent leurs coordonnées dans l'esquisse ; "
        + "les fonctions qui l'utilisent suivent le nouveau plan.",
      zone: {
        label: "Face d'accueil",
        after: true,
        showIf: (v) => v.support === "face",
        row: { type: "selection", key: "face", accepts: ["face"],
               hint: "Cliquez la face d'accueil",
               value: face === null ? null : { kind: "face", face } },
        changed: (v) => sketchFaceValues(v, support),
        missing: "Cliquez la face d'accueil",
        select: () => (face === null ? null : ctx.selectFaceId?.(face)),
      },
      groups: [{ label: "Nouveau plan", rows: [
        { type: "select", key: "support", value: sketchPlaneChoice(support),
          options: sketchPlaneOptions(ctx.lastTree, sketch) },
      ] }],
      values: (v) => sketchPlaneValues(v, support),
      problem: () => "Cliquez la face d'accueil",
    });
  }

  /** Plan, axe, point, repère : le panneau de leur création, ce qui les
   *  porte re-choisi sur la pièce à leur rang — la face, l'arête ou le
   *  sommet de la fonction qui les précède, un élément d'origine, des
   *  coordonnées —, avec leur aperçu. */
  function editReference(feature) {
    const spec = feature.reference;
    if (spec.kind === "plane") {
      const [support, position] = datumPlaneGroups({
        ...datumPlaneSpecValues(spec),
        middle: ctx.engineInfo?.plane_middle !== false });
      return editAtRank(feature, {
        icon: REFERENCE_ICONS.plane,
        zone: {
          label: support.label,
          rows: support.rows,
          changed: () => ({}),
          missing: "Valeurs invalides",
          select: () => (Number.isInteger(spec.face)
            ? ctx.selectFaceId?.(spec.face)
            : Number.isInteger(spec.edge)
              ? ctx.selectEdgeIds?.([spec.edge]) : null),
        },
        groups: [position],
        values: (v) => datumPlaneEditValues(v, spec),
        problem: (v) => datumPlaneProblem(v) ?? "Valeurs invalides",
      });
    }
    const [group] = referenceGroups(spec.kind, referenceSpecValues(spec));
    const missing = "Choisissez d'abord ce qui porte l'élément";
    return editAtRank(feature, {
      icon: REFERENCE_ICONS[spec.kind],
      zone: {
        label: group.label,
        rows: group.rows,
        changed: (v) => referenceEditValues(spec.kind, v, spec),
        missing,
        select: () => (Number.isInteger(spec.edge)
          ? ctx.selectEdgeIds?.([spec.edge]) : null),
      },
      groups: [],
      values: () => ({}),
      problem: () => missing,
    });
  }

  /** Répétition pilotée par esquisse : ses fonctions, re-choisies dans
   *  l'arbre ; son esquisse se réédite à part (double-clic sur elle). */
  function editSketchPattern(feature) {
    const driven = feature.sketch_pattern;
    return editAtRank(feature, {
      icon: "sketch_pattern",
      zone: {
        label: "Fonctions à répéter",
        row: { type: "selection", key: "features", accepts: ["feature"],
               multiple: true, hint: "Cliquez les fonctions dans l'arbre",
               value: patternFeaturesPick(driven, ctx.lastTree) },
        changed: (v) => patternFeaturesValues(v.features, driven),
        missing: "Cliquez les fonctions dans l'arbre",
      },
      groups: [drivenSkipGroup(driven)],
      values: (v) => drivenSkipValues(v, driven),
      problem: () => "Cliquez les fonctions dans l'arbre",
    });
  }

  /** Répétition pilotée par table : ses décalages et ses fonctions. */
  function editTablePattern(feature) {
    const table = feature.table_pattern;
    return editAtRank(feature, {
      icon: "table_pattern",
      zone: {
        label: "Fonctions à répéter",
        row: { type: "selection", key: "features", accepts: ["feature"],
               multiple: true, hint: "Cliquez les fonctions dans l'arbre",
               value: patternFeaturesPick(table, ctx.lastTree) },
        changed: (v) => patternFeaturesValues(v.features, table),
        missing: "Cliquez les fonctions dans l'arbre",
      },
      groups: [tableOffsetsGroup(table.offsets), drivenSkipGroup(table)],
      values: (v) => {
        const offsets = tableOffsetsValues(v, table.offsets);
        return offsets && { ...offsets, ...drivenSkipValues(v, table) };
      },
      problem: () => "Ajoutez au moins une copie",
    });
  }

  /** Répétition le long d'une courbe : ses fonctions, sa courbe et ses
   *  réglages. */
  function editCurvePattern(feature) {
    const state = feature.curve_pattern;
    const path = patternCurvePick(state);
    return editAtRank(feature, {
      icon: "curve_pattern",
      zone: {
        label: "Fonctions à répéter",
        row: { type: "selection", key: "features", accepts: ["feature"],
               multiple: true, hint: "Cliquez les fonctions dans l'arbre",
               value: patternFeaturesPick(state, ctx.lastTree) },
        changed: (v) => curvePatternPicks(v, state),
        missing: curvePatternProblem,
        select: () => path?.edges && ctx.selectEdgeIds?.(path.edges),
      },
      groups: [{ label: "Courbe", rows: [patternCurveRow(path)] },
               ...curvePatternGroups(state), drivenSkipGroup(state)],
      values: (v) => {
        const values = curvePatternValues(v, state);
        return values && { ...values, ...drivenSkipValues(v, state) };
      },
      problem: () => "Valeurs invalides",
    });
  }

  /** Symétrie de corps fusionnée : son plan, re-choisi sur la pièce à
   *  son rang. */
  function editBodyMirror(feature) {
    const mirror = feature.body_mirror;
    return editAtRank(feature, {
      icon: "mirror",
      zone: {
        ...patternEditGroups(mirror, "mirror")[0],
        changed: (v) => patternEditValues(v, mirror, "mirror"),
        missing: "Cliquez une face plane ou un plan de référence",
      },
      groups: [],
      values: () => ({}),
      problem: () => "Cliquez une face plane ou un plan de référence",
    });
  }

  /** Répétition de remplissage : ses fonctions, sa face et sa trame. */
  function editFillPattern(feature) {
    const state = feature.fill_pattern;
    return editAtRank(feature, {
      icon: "fill_pattern",
      zone: {
        label: "Fonctions à répéter",
        row: { type: "selection", key: "features", accepts: ["feature"],
               multiple: true, hint: "Cliquez les fonctions dans l'arbre",
               value: patternFeaturesPick(state, ctx.lastTree) },
        changed: (v) => fillPatternPicks(v, state),
        missing: "Cliquez les fonctions dans l'arbre",
      },
      groups: [fillFaceGroup(state.face), ...fillPatternGroups(state),
               drivenSkipGroup(state, true)],
      values: (v) => fillPatternValues(v, state),
      problem: fillPatternProblem,
    });
  }

  /** Nervure : épaisseur, direction et côté ; son esquisse se réédite
   *  à part (double-clic sur elle). */
  function editRib(feature) {
    const rib = feature.rib;
    return editAtRank(feature, {
      icon: "rib",
      groups: ribGroups(rib),
      values: (v) => ribEditValues(v, rib),
      problem: () => "Épaisseur invalide",
    });
  }

  /** Chanfrein de sommet : le panneau de sa création, son coin
   *  re-choisi sur la pièce à son rang. */
  function editVertexChamfer(feature) {
    const chamfer = feature.vertex_chamfer;
    const point = chamfer.point ?? null;
    return editAtRank(feature, {
      icon: "vertex_chamfer",
      zone: {
        label: "Sommet",
        row: vertexChamferRow(vertexChamferPick(point)),
        // Son coin n'est plus sur la pièce : la zone vide le garde.
        changed: (v) => (point === null && !v.pos ? {}
          : vertexChamferPointValues(v.pos, point)),
        missing: "Cliquez près d'un coin de la pièce",
      },
      groups: [{ label: "Distances", rows: vertexChamferRows(chamfer) }],
      values: (v) => vertexChamferEditValues(v, chamfer),
      problem: () => "Distance de chanfrein invalide",
    });
  }

  /** Texte : le panneau de sa création, sa face d'appui re-choisie sur
   *  la pièce à son rang. */
  function editText(feature) {
    const text = feature.text;
    const face = Number.isInteger(text.face) ? text.face : null;
    return editAtRank(feature, {
      icon: TREE_ICONS[feature.type_key] ?? "body",
      zone: {
        label: "Face d'appui",
        row: { type: "selection", key: "sel", accepts: ["face"],
               value: face === null ? null : { kind: "face", face } },
        // Aucune face ne le porte plus (la pièce a changé en amont) : la
        // zone vide le laisse où il est.
        changed: (v) => (face === null && !v.sel ? {}
          : dressupPickValues(v.sel, { face })),
        missing: "Cliquez une face dans la zone graphique",
        select: () => (face === null ? null : ctx.selectFaceId?.(face)),
      },
      groups: [{ label: "Texte", rows: textRows(text) }],
      values: (v) => textEditValues(v, text),
      problem: () => "Valeurs du texte invalides",
    });
  }

  /** Répétition variable : ses fonctions répétées, au rang, dans la zone
   *  de sa création. Son graphe se réédite dans l'éditeur de graphe, dont
   *  le bouton « Fonctions » ouvre ce panneau ; le graphe enregistré
   *  reste. */
  function editRepeatFeatures(feature) {
    const repeat = feature.repeat ?? {};
    return editAtRank(feature, {
      icon: "variable_pattern",
      preview: false,
      zone: {
        label: "Fonctions",
        row: repeatFeaturesRow(patternFeaturesPick(repeat, ctx.lastTree)),
        changed: (v) => repeatFeaturesValues(v.features, repeat),
        missing: "Cliquez les fonctions dans l'arbre",
      },
      groups: [{ label: "Opération",
                 rows: [repeatModeRow(repeat.mode ?? "fuse")] }],
      values: (v) => repeatModeValues(v, repeat),
      problem: () => "Cliquez les fonctions dans l'arbre",
    });
  }

  /** Répétition de fonctions : le panneau de sa création, au rang — ses
   *  fonctions (zone), sa direction et son sens, son plan, sa deuxième
   *  direction, ses cotes, les corps qu'elle creuse. */
  async function editPattern(feature) {
    let info;
    try {
      info = await call("get_params", { feature: feature.name });
    } catch (error) {
      say(error.message, true);
      return;
    }
    const pattern = feature.pattern;
    const tree = ctx.lastTree;
    // Une répétition de corps : ses corps, et le panneau de son genre.
    const kind = feature.body_pattern;
    const typeKey = kind ? BODY_PATTERN_TYPES[kind] ?? "linear_pattern"
      : feature.type_key;
    // La deuxième direction a ses rangées : pas de doublon.
    const params = info.params.filter(
      (p) => p.key !== "count2" && p.key !== "length2");
    const dims = params.map((p) => {
      const [label, unit] = paramLabel(feature.type_key, p.key);
      return { type: "text", key: p.key, label: (p.expr ? "Σ " : "") + label,
               unit, value: String(p.expr ?? p.value) };
    });
    const changedDims = (v) => {
      const values = {};
      for (const p of params) {
        const raw = String(v[p.key] ?? "").trim();
        if (raw && raw !== String(p.expr ?? p.value)) values[p.key] = raw;
      }
      return values;
    };
    const zone = kind ? () => ({
      label: "Corps à répéter",
      row: bodyZoneRow("sources", {
        value: patternSourcesPick(pattern, ctx.lastTree),
        allows: (pick) => (ctx.lastTree?.bodies ?? []).some(
          (body) => body.name === pick.name && body.has_solid === true) }),
      changed: (v) => patternSourcesValues(v.sources, pattern),
      missing: "Choisissez au moins un corps à répéter",
    }) : {
      label: "Fonctions à répéter",
      row: { type: "selection", key: "features", accepts: ["feature"],
             multiple: true, hint: "Cliquez les fonctions dans l'arbre",
             value: patternFeaturesPick(pattern, tree) },
      changed: (v) => patternFeaturesValues(v.features, pattern),
      missing: "Cliquez les fonctions dans l'arbre",
    };
    // Comme à la création : la flèche du sens des occurrences, sur la
    // pièce à son rang.
    const arrow = typeKey === "linear_pattern"
      ? ctx.patternDirectionHandle?.() : null;
    const opened = editAtRank(feature, {
      icon: (kind ? BODY_PATTERN_ICONS[kind] : TREE_ICONS[feature.type_key])
        ?? "body",
      zone,
      onValues: (v) => arrow?.update(v),
      onClosed: () => arrow?.close(),
      groups: () => [
        ...patternEditGroups(edgeAtRank(pattern, ctx.lastTree), typeKey, dims,
          { bodies: !!kind, skips: tree?.can_skip !== false }),
        ...bodyChoiceGroups(feature, tree)],
      values: (v) => {
        const own = patternEditValues(v, pattern, typeKey);
        return own && withBodyChoices({ ...changedDims(v), ...own }, v,
                                      feature, tree);
      },
      problem: () => "Valeurs invalides",
    });
    if (arrow) {
      await opened;
      const length = params.find((p) => p.key === "length");
      arrow.update({
        dirKind: edgePick(pattern) ? "edge" : "axis",
        axis: pattern?.axis ?? "X",
        edge: edgePick(pattern),
        reversed: !!pattern?.reversed,
        length: length ? String(length.expr ?? length.value) : null,
      });
    }
    return opened;
  }

  /** Les cotes de get_params, avec l'aperçu jaune et la flèche ; les
   *  corps creusés d'une répétition d'enlèvements. */
  async function editParams(feature) {
    try {
      const info = await call("get_params", { feature: feature.name });
      const tree = ctx.lastTree;
      const bodies = bodyChoiceGroups(feature, tree);
      if (!info.params.length && !bodies.length) {
        say(t("{f} : aucun paramètre numérique éditable", { f: info.label }));
        return;
      }
      // Champs texte : nombre OU expression (« 2*Variables.Largeur ») —
      // le moteur tranche. Σ marque les propriétés déjà pilotées.
      const collectChanged = (v) => {
        const values = {};
        for (const p of info.params) {
          const original = String(p.expr ?? p.value);
          const raw = String(v[p.key] ?? "").trim();
          if (raw && raw !== original) values[p.key] = raw;
        }
        return withBodyChoices(values, v, feature, tree);
      };
      // La flèche au bout d'une extrusion, comme à la création.
      const depth = ctx.editDepthHandle?.(feature);
      const dimensions = info.params.length ? [{
        label: t("Paramètres"),
        rows: info.params.map((p) => {
          const [label, unit] = paramLabel(feature.type_key, p.key);
          return { type: "text", key: p.key,
                   label: (p.expr ? "Σ " : "") + label, unit,
                   value: String(p.expr ?? p.value) };
        }),
      }] : [];
      panel.open({
        icon: TREE_ICONS[feature.type_key] ?? "body",
        title: info.label,
        groups: [...dimensions, ...contourGroups(feature), ...bodies],
        // L'édition profite du même aperçu jaune que la création, dès
        // l'ouverture : sans changement, il montre la fonction telle
        // qu'elle est.
        onChange: (v, how) => {
          schedulePreview(
            editPreview(feature, v, collectChanged(v)), how);
          depth?.update(v);
        },
        onClose: () => depth?.close(),
        onApply: (v) => applyEdit(feature, v, collectChanged(v)),
      });
    } catch (error) {
      say(error.message, true);
    }
  }

  // Éditeur de chaque genre (editkind.js) : le double-clic et
  // « Modifier » ouvrent le même.
  const FEATURE_EDITORS = {
    // Copie d'un réseau de corps, enlèvement venu d'un autre corps : la
    // répétition qui les porte.
    edits: (feature) => editFeature({ name: feature.edits,
      type_key: feature.edits_type, label: feature.label,
      kind: feature.kind, has_params: feature.edits_has_params,
      pattern: feature.edits_pattern, body_pattern: feature.body_pattern }),
    graph: (feature) => enterGraphFeature(feature),
    sketch: (feature) => {
      closeGraph();
      ctx.sketchMode.enter(call("sketch_edit", { feature: feature.name }));
    },
    vertex_chamfer: editVertexChamfer,
    rib: editRib,
    sketch_pattern: editSketchPattern,
    table_pattern: editTablePattern,
    curve_pattern: editCurvePattern,
    body_mirror: editBodyMirror,
    fill_pattern: editFillPattern,
    reference: (feature) => editReference(feature),
    text: editText,
    surface_cut: (feature) => editSurfaceCut(feature),
    delete_face: (feature) => editDeleteFace(feature),
    replace_face: (feature) => editReplaceFace(feature),
    move_face: (feature) => editMoveFace(feature),
    full_round: (feature) => editFullRound(feature),
    wrap: (feature) => editWrap(feature),
    combine: (feature) => editCombine(feature),
    chamfer: (feature) => editChamfer(feature),
    fillet: (feature) => editFillet(feature),
    revolution: (feature) => editRevolved(feature),
    extrude: (feature) => editExtrude(feature),
    // Lissage : ses profils ; balayage : son profil et sa trajectoire.
    loft: (feature) => editLoft(feature),
    sweep: (feature) => editSweep(feature),
    // Coque : épaisseur et sens ; perçage : type, cotes, condition de fin.
    shell: (feature) => editShell(feature),
    draft: (feature) => editDraft(feature),
    hole: (feature) => editHole(feature),
    remove_bodies: (feature) => editRemoveBodies(feature),
    body_op: (feature) => editBodyOp(feature),
    pattern: (feature) => editPattern(feature),
    params: editParams,
  };

  /** Rouvre l'esquisse choisie dans l'arbre — « Modifier » de son
   *  panneau, ou le bouton Esquisse quand elle est sélectionnée, comme
   *  dans les modeleurs courants. */
  function editSelectedSketch(feature = ctx.selectedSketch) {
    if (!feature) return false;
    if (ctx.sketchInfoOpen && panel.active) panel.close({ silent: true });
    ctx.sketchInfoOpen = false;
    ctx.selectedSketch = null;
    clearSketchHighlight();
    if (ctx.lastTree) renderTree(ctx.lastTree);
    editFeature({ type_key: "sketch", name: feature.name, label: feature.label });
    return true;
  }

  async function editFeature(feature) {
    const editor = featureEditor(feature);
    if (!editor) {
      say(t("{f} : aucun paramètre numérique éditable", { f: feature.label }));
      return;
    }
    await FEATURE_EDITORS[editor](feature);
  }

  return {
    updateTreeFlyout, refreshDatumGhost, onDatumRow, treeIcon,
    onSketchRowClick, onSketchRowDblClick, clearSketchSelection,
    cancelPendingSurfaceClick, onSurfaceClick, onSurfaceDblClick,
    clearSurfaceSelection, selectSketch, onPlaneRow,
    beginInlineRename, treeRowFor, beginRenameSelected,
    renderTree, editSurface, editFeature, editSketchPlane,
    editRepeatFeatures, editSelectedSketch,
    moveBar, stepBar, barToPrevious, barCommands, isAfterBar, handleBarKey,
    setFlatTree, isFlatTree,
  };
}
