// Survol, sélection, cadre et cotes posées sur la pièce.
// Les sélections et le survol restent dans main.js : ce module les lit
// au moment du geste.

import { t } from "./i18n.js";
import { eventToNdc, ndcToScreen, onLabel } from "./screen.js";
import { snapFacePoint } from "./pointsnap.js";
import { measureKey } from "./measure.js";
import { coordsText, measureText } from "./statusbar.js";
import {
  boxMode, isDrag, normalizeRect, pickInBox, pickMeshesInBox,
} from "./navigation.js";
import {
  dimEditPayload, dimLabel, featureDimLabel, openDimEditor, sketchDimAnchor,
} from "./dims.js";
import { paramLabel } from "./tree.js";

/** Les esquisses se visent-elles dans la vue ? Pas quand le filtre les
 *  écarte, ni quand une commande ouverte ne prend pas d'esquisse : le
 *  clic va alors à la face derrière, et le panneau reste (comme dans les
 *  modeleurs courants). */
export function sketchesPickable(panel, allow = {}) {
  if (allow.sketches === false) return false;
  return !(panel?.applicable && !panel.accepts("sketch"));
}

/** Les arêtes se visent-elles ? Pas pendant une commande qui prend une
 *  face mais pas d'arête : près d'un bord, le clic visait l'arête et ne
 *  faisait rien. */
export function edgesPickable(panel, allow = {}) {
  if (allow.edges === false) return false;
  if (!panel?.applicable) return true;
  if (["edges", "boundary", "vertex"].some((kind) => panel.accepts(kind))) {
    return true;
  }
  return !["face", "point"].some((kind) => panel.accepts(kind));
}

export function findFeatureInTree(tree, name) {
  if (!name || !tree) return null;
  for (const feature of [...(tree.features ?? []), ...(tree.other_features ?? [])]) {
    if (feature.name === name) return feature;
    for (const child of feature.children ?? []) {
      if (child.name === name) return child;
    }
  }
  for (const surface of tree.surfaces ?? []) {
    if (surface.name === name) return surface;
  }
  return null;
}

export function installPicking(ctx) {
  const {
    THREE, scene, camera, renderer, controls,
    say, call, panel, pickEl, measureEl, coordsEl, refresh,
    boxOverlay, featureDimsGroup, createDimSprite,
    surfaceHoverMaterial, surfaceSelectedMaterial,
    focusPanelField, pickFilletRadiusBubble, selectComponent,
    viewSize, ORTHO_HEIGHT, updatePlaneVisibility, repaintEdges, pickPlane,
  } = ctx;

  let featureDimContext = null;

  function linePickThreshold() {
    return ORTHO_HEIGHT / (camera.zoom * Math.max(viewSize().height, 1)) * 8;
  }

  /** Sur une face, une arête ne gagne que si le curseur est presque sur
   *  son trait (3 px) ; la tolérance large (8 px) reste pour une arête
   *  vue sur le fond. Sans cela, sur une face étroite (l'anneau d'un tube
   *  mince), les arêtes et leur tolérance la couvraient toute — comme
   *  dans les modeleurs courants, on vise ce qui est sous le curseur. */
  function edgeOnFace(hit) {
    const px = linePickThreshold() / 8;
    const foot = raycaster.ray.closestPointToPoint(hit.point,
      new THREE.Vector3());
    return hit.point.distanceTo(foot) <= 3 * px;
  }

  /** Arête d'un composant sous le pointeur, quand un panneau en demande. */
  function asmEdgeAt(faceHit) {
    const lines = ctx.assemblyPicks?.edgeLines ?? [];
    if (!lines.length || !panel.active) return null;
    const threshold = linePickThreshold();
    raycaster.params.Line.threshold = threshold;
    const hits = raycaster.intersectObjects(lines, false);
    const hit = faceHit ? hits.find((h) => edgeOnFace(h)
      && h.distance <= faceHit.distance + threshold) : hits[0];
    const { component, label, groups } = hit?.object.userData ?? {};
    const group = groups?.find((g) => hit.index >= g.start
      && hit.index < g.start + g.count);
    return group ? { kind: "asmedge", component, componentLabel: label,
                     edge: group.edgeId } : null;
  }

  function pickHoveredSketch() {
    if (!ctx.sketchLineMeshes.length) return null;
    raycaster.params.Line.threshold = linePickThreshold();
    const hit = raycaster.intersectObjects(ctx.sketchLineMeshes, false)[0];
    return hit?.object.userData.sketch ?? null;
  }

  /** Arête de surface ou courbe 3D sous le pointeur. */
  function pickBoundaryHit() {
    if (!ctx.boundaryLines.length) return null;
    raycaster.params.Line.threshold = linePickThreshold();
    const hit = raycaster.intersectObjects(ctx.boundaryLines, false)[0];
    if (!hit) return null;
    const { name, label, curve, groups } = hit.object.userData.boundary;
    const group = groups.find((g) => hit.index >= g.start
      && hit.index < g.start + g.count);
    if (!group) return null;
    return { distance: hit.distance, point: hit.point,
             boundary: { name, label, curve, edge: group.edgeId } };
  }

  function pickHoveredSurfaceHit() {
    if (!ctx.surfaceMeshes.length) return null;
    return raycaster.intersectObjects(ctx.surfaceMeshes, false)[0] ?? null;
  }

  /** Face ou arête d'un autre corps sous le pointeur, numérotée comme
   *  quand il sera actif. Pendant une commande, le clic changerait de
   *  corps : seule une zone qui prend l'arête ou la face d'un autre corps
   *  la vise. */
  function pickOtherBodyHit(filter) {
    if (!ctx.othersMeshes.length) return null;
    const wants = (kind) => !panel.active || panel.accepts(kind);
    const [edges, faces] = [wants("otheredge"), wants("otherface")];
    if (!edges && !faces) return null;
    const allow = { ...filter, ...(edges ? {} : { edges: false }),
                    ...(faces ? {} : { faces: false }) };
    const faceHit = raycaster.intersectObjects(ctx.othersMeshes, false)[0];
    let edgeHit;
    if (ctx.othersEdges.length && allow.edges !== false) {
      raycaster.params.Line.threshold = linePickThreshold();
      edgeHit = raycaster.intersectObjects(ctx.othersEdges, false)[0];
    }
    const { radius } = ctx.partMesh ? ctx.partCenterRadius() : { radius: 50 };
    if (edgeHit && (!faceHit
        || edgeHit.distance <= faceHit.distance + radius * 0.02)) {
      const { body, groups } = edgeHit.object.userData;
      const edgeGroup = groups.findIndex((g) => edgeHit.index >= g.start
        && edgeHit.index < g.start + g.count);
      if (edgeGroup >= 0) {
        return { distance: edgeHit.distance, point: edgeHit.point,
                 other: { ...body, edge: groups[edgeGroup].edgeId, edgeGroup } };
      }
    }
    if (!faceHit) return null;
    const { body, groups } = faceHit.object.userData;
    const at = faceHit.faceIndex * 3;
    const faceGroup = allow.faces === false ? -1
      : groups.findIndex((g) => at >= g.start && at < g.start + g.count);
    // Filtre sans les faces : le corps cache encore ce qui est derrière.
    return { distance: faceHit.distance, point: faceHit.point,
             other: faceGroup < 0 ? null
               : { ...body, face: groups[faceGroup].faceId, faceGroup } };
  }

  /** Un panneau remplit une zone de corps (fondre, creuser, répéter,
   *  supprimer) : la vue vise des corps entiers, le corps actif compris
   *  (`panel.pickingBodies`). */
  function wantsBody() {
    return !!panel.active && panel.pickingBodies();
  }

  /** Le solide visé d'un corps qui en garde plusieurs, quand le panneau
   *  en veut un (« Supprimer des corps ») : `{ solid, label, bodyLabel }`. */
  function hitSolid(hit, groups, name, label) {
    if (!panel.pickingSolids()) return {};
    const at = hit.faceIndex * 3;
    const solid = groups?.find((g) => at >= g.start
      && at < g.start + g.count)?.solid;
    if (!Number.isInteger(solid)) return {};
    return { solid, label: solidLabel(name, solid, label), bodyLabel: label };
  }

  /** Le nom d'un solide dans le dossier, sinon `fallback`. */
  function solidLabel(name, solid, fallback) {
    const body = (ctx.lastTree?.bodies ?? []).find((b) => b.name === name);
    return body?.solids?.[solid]?.label ?? fallback;
  }

  function hoverWholeBody() {
    const meshes = [ctx.partMesh, ...ctx.othersMeshes].filter(Boolean);
    const hit = meshes.length
      ? raycaster.intersectObjects(meshes, false)[0] : null;
    let body = null;
    if (hit && hit.object === ctx.partMesh) {
      const active = (ctx.lastTree?.bodies ?? []).find((b) => b.active);
      if (active) {
        body = { name: active.name, label: active.label, active: true,
                 ...hitSolid(hit, ctx.meshGroups, active.name, active.label) };
      }
    } else if (hit) {
      const { name, label } = hit.object.userData.body;
      body = { name, label,
               ...hitSolid(hit, hit.object.userData.groups, name, label) };
    }
    coordsEl.textContent = coordsText(hit?.point ?? null);
    const stale = ctx.hoveredGroup >= 0 || ctx.hoveredEdgeGroup >= 0
      || ctx.hoveredOther || ctx.hoveredSketch || ctx.hoveredSurface
      || ctx.hoveredBoundary;
    if (!stale && body?.name === ctx.hoveredBody?.name
        && body?.solid === ctx.hoveredBody?.solid) return;
    ctx.hoveredGroup = -1;
    ctx.hoveredEdgeGroup = -1;
    ctx.hoveredOther = null;
    ctx.hoveredSketch = null;
    ctx.hoveredSurface = null;
    ctx.hoveredBoundary = null;
    ctx.hoveredBody = body;
    renderer.domElement.style.cursor = body ? "pointer" : "";
    repaintGroups();
    repaintEdges();
    repaintSurfaces();
    repaintOtherBodies();
    ctx.repaintBoundaries();
  }

  function otherKey(other) {
    return other ? `${other.name}:${other.faceGroup}:${other.edgeGroup}` : null;
  }

  /** Le corps survolé en entier — ou seulement son solide visé — couvre-
   *  t-il cette face ? */
  function wholeHover(name, group) {
    const body = ctx.hoveredBody;
    return body?.name === name
      && (!Number.isInteger(body.solid) || body.solid === group?.solid);
  }

  /** Le panneau retient-il ce corps, ou le solide de cette face ? */
  function pickedBody(name, group) {
    return !!(ctx.pickedBodies?.has(name)
      || ctx.pickedBodies?.has(`${name}#${group?.solid}`));
  }

  /** La face ou l'arête survolée d'un autre corps se teinte. */
  function repaintOtherBodies() {
    const hover = ctx.hoveredOther;
    for (const mesh of ctx.othersMeshes) {
      const name = mesh.userData.body.name;
      const mine = hover?.name === name;
      mesh.geometry.groups.forEach((g, i) => {
        // Corps entier (ou solide) : survolé, ou retenu par le panneau.
        const group = mesh.userData.groups[i];
        const whole = wholeHover(name, group) ? 1
          : pickedBody(name, group)
            || ctx.pickedOtherFaces?.has(`${name}:${group.faceId}`)
            || ctx.measuredKeys?.has(measureKey("face", group.faceId, name))
            ? 2 : null;
        g.materialIndex = whole ?? (mine && i === hover.faceGroup ? 1
          : (group.baseIndex ?? 0));
      });
    }
    for (const lines of ctx.othersEdges) {
      const mine = hover?.name === lines.userData.body.name;
      lines.geometry.groups.forEach((g, i) => {
        const { name } = lines.userData.body;
        const id = lines.userData.groups[i].edgeId;
        g.materialIndex = ctx.pickedOtherEdges?.has(`${name}:${id}`)
          || ctx.measuredKeys?.has(measureKey("edge", id, name)) ? 2
          : mine && i === hover.edgeGroup ? 1 : 0;
      });
    }
  }

  function repaintSurfaces() {
    for (const mesh of ctx.surfaceMeshes) {
      const name = mesh.userData.surface?.name;
      if (ctx.selectedSurface?.name === name
          || ctx.pickedSurfaces?.has(name)) {
        mesh.material = surfaceSelectedMaterial;
      } else if (ctx.hoveredSurface?.name === name) {
        mesh.material = surfaceHoverMaterial;
      } else {
        mesh.material = mesh.userData.baseMaterial;
      }
    }
  }

  // Face hover: triangle index -> group -> engine faceId. By construction.
  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  function worldToScreen(point) {
    const ndc = new THREE.Vector3(point.x, point.y, point.z).project(camera);
    return ndcToScreen(ndc.x, ndc.y, renderer.domElement.getBoundingClientRect());
  }

  function setPointerFromEvent(event) {
    const rect = renderer.domElement.getBoundingClientRect();
    const ndc = eventToNdc(event.clientX, event.clientY, rect);
    pointer.x = ndc.x;
    pointer.y = ndc.y;
  }

  function pointerCtx() {
    raycaster.setFromCamera(pointer, camera);
    return {
      raycaster, pointer, partMesh: ctx.partMesh, scene, camera, controls,
      meshGroups: ctx.meshGroups,
      get faceHit() {
        return ctx.partMesh ? raycaster.intersectObject(ctx.partMesh)[0] : undefined;
      },
    };
  }

  function pluginSeesPointer() {
    return !ctx.assemblyState && !ctx.planePicking && !ctx.measuring;
  }

  renderer.domElement.addEventListener("pointermove", (event) => {
    if (ctx.sketchMode.active) return;
    if (boxStart && isDrag(boxStart, { x: event.clientX, y: event.clientY })) {
      boxOverlay.show(boxStart, { x: event.clientX, y: event.clientY });
    }
    setPointerFromEvent(event);
    if (pluginSeesPointer()
        && ctx.pluginRuntime?.dispatchPointer("move", event, pointerCtx())) {
      return;
    }
    updateHover(event);
  });

  // Dernière position où le survol a été calculé : un appui ailleurs (le
  // pointeur arrivé sans mouvement, après un menu ou une fenêtre) le
  // recalcule d'abord, sinon le clic viserait l'ancien survol.
  let hoverAt = null;

  // Faces traversées par le rayon du clic, de la plus proche à la plus
  // lointaine ; Alt+clic les parcourt.
  let faceCycle = null;
  function cycleFaceUnderPointer(event) {
    raycaster.setFromCamera(pointer, camera);
    // Les faces de derrière tournent le dos à la caméra : le rayon les
    // traverse des deux côtés le temps de ce lancer.
    const materials = [ctx.partMesh.material].flat();
    const sides = materials.map((m) => m.side);
    for (const m of materials) m.side = THREE.DoubleSide;
    const hits = raycaster.intersectObject(ctx.partMesh);
    materials.forEach((m, i) => { m.side = sides[i]; });
    const seen = new Set();
    const layers = [];
    for (const hit of hits) {
      const at = hit.faceIndex * 3;
      const group = ctx.meshGroups.findIndex(
        (g) => at >= g.start && at < g.start + g.count);
      const faceId = ctx.meshGroups[group]?.faceId;
      if (group < 0 || seen.has(faceId)) continue;
      seen.add(faceId);
      layers.push({ group, hit });
    }
    if (layers.length < 2) {
      say(t("Rien derrière : une seule face sous le pointeur"));
      return layers[0] ?? null;
    }
    const same = faceCycle && Math.hypot(faceCycle.x - event.clientX,
      faceCycle.y - event.clientY) < 4;
    const index = same ? (faceCycle.index + 1) % layers.length : 1;
    faceCycle = { x: event.clientX, y: event.clientY, index };
    say(t("Face {i} sur {n} sous le pointeur — Alt+clic : la suivante",
      { i: index + 1, n: layers.length }));
    return layers[index];
  }

  /** Sélectionne ces arêtes (chaîne tangente, boucle…), comme un clic. */
  function selectEdgeIds(ids, additive = false) {
    ctx.selectedEdges = additive ? new Set([...ctx.selectedEdges, ...ids])
      : new Set(ids);
    ctx.selectedFaceId = null;
    ctx.cancelPendingSurfaceClick();
    ctx.clearSketchSelection({ quiet: true });
    ctx.clearSurfaceSelection({ quiet: true });
    repaintGroups();
    repaintEdges();
    if (ctx.lastTree) ctx.renderTree(ctx.lastTree);
    panel.notifyPick("edges", { kind: "edges", edges: [...ctx.selectedEdges] });
  }

  /** Sélectionne cette face, comme un clic (sans la barre d'actions). */
  function selectFaceId(id) {
    ctx.selectedFaceId = id;
    ctx.selectedEdges = new Set();
    ctx.cancelPendingSurfaceClick();
    ctx.clearSketchSelection({ quiet: true });
    ctx.clearSurfaceSelection({ quiet: true });
    repaintEdges();
    repaintGroups();
    if (ctx.lastTree) ctx.renderTree(ctx.lastTree);
    panel.notifyPick("face", { kind: "face", face: id });
  }

  /** Sommet du solide le plus proche du clic, à l'écran (30 px au plus). */
  function nearestVertex(event) {
    let best = null;
    let bestDistance = 30;
    for (const point of ctx.edgeSnaps ?? []) {
      if (point.kind !== "vertex") continue;
      const pixel = worldToScreen(point);
      const distance = Math.hypot(pixel.x - event.clientX,
        pixel.y - event.clientY);
      if (distance < bestDistance) {
        best = { x: point.x, y: point.y, z: point.z };
        bestDistance = distance;
      }
    }
    return best;
  }

  /** Face, arête, esquisse, surface ou plan sous le pointeur. */
  function updateHover(event) {
    hoverAt = { x: event.clientX, y: event.clientY };
    setPointerFromEvent(event);
    if (ctx.planePicking) {
      raycaster.setFromCamera(pointer, camera);
      const hit = raycaster.intersectObjects(Object.values(ctx.planeMeshes))[0];
      const id = hit?.object.userData.plane ?? null;
      if (id !== ctx.hoverPlane) {
        ctx.hoverPlane = id;
        updatePlaneVisibility();
      }
      renderer.domElement.style.cursor = id ? "pointer" : "";
      return;
    }
    if (!ctx.partMesh && !ctx.sketchLineMeshes.length && !ctx.surfaceMeshes.length
        && !ctx.boundaryLines.length && !ctx.othersMeshes.length) {
      coordsEl.textContent = "";
      return;
    }
    raycaster.setFromCamera(pointer, camera);
    if (wantsBody()) {
      hoverWholeBody();
      return;
    }
    if (ctx.hoveredBody) {
      ctx.hoveredBody = null;
      repaintGroups();
      repaintOtherBodies();
    }

    // Filtre de sélection : un type écarté n'est plus visé. La face reste
    // calculée pour cacher ce qui est derrière elle.
    const allow = ctx.selectFilter ?? {};

    // L'esquisse libre gagne sur la face (et l'arête) derrière elle :
    // le geste vise le profil, pas le solide. Priorité en pixels, inchangée.
    const sketchHit = sketchesPickable(panel, allow)
      ? pickHoveredSketch() : null;

    let edgeGroupIndex = -1;
    let groupIndex = -1;
    let surfaceHit = null;
    let boundaryHit = null;
    let other = null;
    let datum = null;
    if (!sketchHit) {
      const faceHit = ctx.partMesh
        ? raycaster.intersectObject(ctx.partMesh)[0] : undefined;
      let edgeHit;
      if (ctx.partMesh && ctx.partEdges && edgesPickable(panel, allow)) {
        const { radius } = ctx.partCenterRadius();
        raycaster.params.Line.threshold = linePickThreshold();
        // Sur une face, la plus proche des arêtes presque sous le curseur —
        // pas seulement la première trouvée : une arête voisine, plus près
        // de l'œil mais à 4–8 px, cachait celle qu'on vise (pied d'un moyeu).
        const edgeHits = raycaster.intersectObject(ctx.partEdges);
        edgeHit = faceHit ? edgeHits.find(edgeOnFace) : edgeHits[0];
        if (edgeHit && (!faceHit
            || edgeHit.distance <= faceHit.distance + radius * 0.02)) {
          edgeGroupIndex = ctx.edgeGroups.findIndex(
            (g) => edgeHit.index >= g.start
                && edgeHit.index < g.start + g.count);
        }
      }
      if (edgeGroupIndex < 0 && faceHit && allow.faces !== false) {
        const indexPosition = faceHit.faceIndex * 3;
        groupIndex = ctx.meshGroups.findIndex(
          (g) => indexPosition >= g.start && indexPosition < g.start + g.count);
      }
      // Un panneau qui attend une face du solide voit à travers les
      // surfaces (remplacer une face recouverte par sa surface).
      const throughSurfaces = allow.surfaces === false
        || (panel.needs("face") && (faceHit || edgeHit));
      const surfHit = throughSurfaces ? null : pickHoveredSurfaceHit();
      let pointHit = edgeGroupIndex >= 0 ? edgeHit : faceHit;
      if (surfHit) {
        const solidHit = edgeGroupIndex >= 0 ? edgeHit : faceHit;
        if (!solidHit || surfHit.distance < solidHit.distance) {
          surfaceHit = surfHit.object.userData.surface;
          groupIndex = -1;
          edgeGroupIndex = -1;
          pointHit = surfHit;
        }
      }
      // Un bord (arête de surface, courbe 3D) gagne sur ce qu'il borde,
      // à la même tolérance qu'une arête du solide.
      const bound = throughSurfaces ? null : pickBoundaryHit();
      if (bound) {
        const { radius } = ctx.partMesh ? ctx.partCenterRadius()
          : { radius: 50 };
        if (!pointHit || bound.distance <= pointHit.distance + radius * 0.02) {
          boundaryHit = bound.boundary;
          surfaceHit = null;
          groupIndex = -1;
          edgeGroupIndex = -1;
          pointHit = bound;
        }
      }
      // Un autre corps devant tout cela : sa face ou son arête.
      const otherHit = pickOtherBodyHit(allow);
      if (otherHit && (!pointHit || otherHit.distance < pointHit.distance)) {
        other = otherHit.other;
        boundaryHit = null;
        surfaceHit = null;
        groupIndex = -1;
        edgeGroupIndex = -1;
        pointHit = otherHit;
      }
      // Un plan de référence, là où rien d'autre n'est visé : comme dans
      // les modeleurs courants, il se choisit dans la vue.
      if (!pointHit && ctx.datumMeshes?.length && allow.planes !== false) {
        const datumHit = raycaster.intersectObjects(ctx.datumMeshes)[0];
        datum = datumHit?.object.userData.datum ?? null;
        pointHit = datumHit ?? null;
      }
      // Barre d'état : coordonnées du point visé sur la pièce.
      coordsEl.textContent = coordsText(pointHit?.point ?? null);
    }
    const surfaceName = surfaceHit?.name ?? null;
    const boundaryKey = boundaryHit
      ? `${boundaryHit.name}:${boundaryHit.edge}` : null;
    const hoveredKey = ctx.hoveredBoundary
      ? `${ctx.hoveredBoundary.name}:${ctx.hoveredBoundary.edge}` : null;
    if (groupIndex !== ctx.hoveredGroup || edgeGroupIndex !== ctx.hoveredEdgeGroup
        || sketchHit?.name !== ctx.hoveredSketch?.name
        || surfaceName !== ctx.hoveredSurface?.name
        || boundaryKey !== hoveredKey
        || otherKey(other) !== otherKey(ctx.hoveredOther)
        || datum?.name !== ctx.hoveredDatum?.name) {
      const datumChanged = datum?.name !== ctx.hoveredDatum?.name;
      ctx.hoveredDatum = datum;
      if (datumChanged) ctx.refreshDatumGhost(null);
      ctx.hoveredGroup = groupIndex;
      ctx.hoveredEdgeGroup = edgeGroupIndex;
      ctx.hoveredSketch = sketchHit;
      ctx.hoveredSurface = surfaceHit;
      ctx.hoveredBoundary = boundaryHit;
      ctx.hoveredOther = other;
      renderer.domElement.style.cursor =
        groupIndex >= 0 || edgeGroupIndex >= 0 || sketchHit || surfaceHit
          || boundaryHit || other || datum ? "pointer" : "";
      repaintGroups();
      repaintEdges();
      repaintSurfaces();
      repaintOtherBodies();
      ctx.repaintBoundaries();
    }
  }

  function repaintGroups() {
    if (ctx.partMesh) {
      const active = (ctx.lastTree?.bodies ?? []).find((b) => b.active)?.name;
      ctx.partMesh.geometry.groups.forEach((g, i) => {
        const isSelected = ctx.meshGroups[i].faceId === ctx.selectedFaceId;
        const hovered = (ctx.hoveredBody?.active
          && wholeHover(ctx.hoveredBody.name, ctx.meshGroups[i]))
          || i === ctx.hoveredGroup;
        const picked = (active && pickedBody(active, ctx.meshGroups[i]))
          || ctx.pickedFaces?.has(ctx.meshGroups[i].faceId)
          || ctx.measuredKeys?.has(measureKey("face", ctx.meshGroups[i].faceId));
        g.materialIndex = isSelected ? 2 : hovered ? 1 : picked ? 2
          : (ctx.meshGroups[i].baseIndex ?? 0);
      });
    }
    const parts = [];
    if (ctx.hoveredBody) {
      parts.push(t("Corps : {s}", { s: ctx.hoveredBody.label }));
    } else if (ctx.hoveredSketch) {
      parts.push(ctx.hoveredSketch.label);
    } else if (ctx.hoveredBoundary) {
      const b = ctx.hoveredBoundary;
      parts.push(b.curve ? b.label
        : `${b.label} · ${t("Arête {n}", { n: b.edge })}`);
    } else if (ctx.hoveredSurface) {
      parts.push(ctx.hoveredSurface.label);
    } else if (ctx.hoveredOther) {
      const o = ctx.hoveredOther;
      parts.push(`${o.label} · ${o.edgeGroup === undefined
        ? t("Face {n}", { n: o.face }) : t("Arête {n}", { n: o.edge })}`);
    } else if (ctx.hoveredEdgeGroup >= 0) {
      parts.push(t("Arête {n}", { n: ctx.edgeGroups[ctx.hoveredEdgeGroup].edgeId }));
    } else if (ctx.hoveredGroup >= 0) {
      parts.push(t("Face {n}", { n: ctx.meshGroups[ctx.hoveredGroup].faceId }));
    }
    if (ctx.selectedEdges.size) {
      parts.push(panel.collectsEdges()
        ? t("sél. {n} arête(s) — un second clic retire",
            { n: ctx.selectedEdges.size })
        : t("sél. {n} arête(s) — Ctrl+clic : ajouter",
            { n: ctx.selectedEdges.size }));
    } else if (ctx.selectedFaceId !== null) {
      parts.push(t("sél. Face {n}", { n: ctx.selectedFaceId }));
    } else if (ctx.selectedSurface) {
      parts.push(t("sél. {s}", { s: ctx.selectedSurface.label }));
    }
    pickEl.textContent = parts.join(" · ");
    measureEl.textContent = measureText([...ctx.selectedEdges].map((id) =>
      ctx.edgeGroups.find((g) => g.edgeId === id)?.length));
  }

  // Click selects the hovered face (sticky); click in the void deselects.
  // Guarded against orbit drags: a press that travels is navigation, not a pick.
  let pressPosition = null;
  let boxStart = null; // appui gauche dans le vide : peut devenir un cadre

  /** Arêtes du corps actif retenues par le cadre (fenêtre ou capture). */
  function selectEdgesInBox(start, end, additive) {
    if (!ctx.partEdges) return;
    const rect = normalizeRect(start, end);
    const host = renderer.domElement.getBoundingClientRect();
    const pos = ctx.partEdges.geometry.getAttribute("position");
    const index = ctx.partEdges.geometry.getIndex();
    const v = new THREE.Vector3();
    const items = ctx.edgeGroups.map((g) => {
      const points = [];
      for (let k = g.start; k < g.start + g.count; k++) {
        v.fromBufferAttribute(pos, index.getX(k)).project(camera);
        points.push(ndcToScreen(v.x, v.y, host));
      }
      return { id: g.edgeId, points };
    });
    const ids = pickInBox(items, rect, boxMode(start, end));
    ctx.selectedEdges = additive ? new Set([...ctx.selectedEdges, ...ids]) : new Set(ids);
    ctx.selectedFaceId = null;
    ctx.cancelPendingSurfaceClick();
    ctx.clearSketchSelection({ quiet: true });
    ctx.clearSurfaceSelection({ quiet: true });
    repaintGroups();
    repaintEdges();
    if (ctx.lastTree) ctx.renderTree(ctx.lastTree);
    panel.notifyPick("edges", { kind: "edges", edges: [...ctx.selectedEdges] });
  }

  /** Corps retenus par le cadre — ou leurs solides, si le panneau en veut
   *  (`panel.pickingSolids`) : la zone active les ajoute. Fenêtre (gauche
   *  → droite) : le corps entier dans le cadre ; capture (droite →
   *  gauche) : le corps touché. */
  function selectBodiesInBox(start, end) {
    const host = renderer.domElement.getBoundingClientRect();
    const solids = panel.pickingSolids();
    const active = (ctx.lastTree?.bodies ?? []).find((b) => b.active);
    const meshes = [
      ...(ctx.partMesh && active ? [{ mesh: ctx.partMesh,
        groups: ctx.meshGroups, name: active.name, label: active.label }] : []),
      ...ctx.othersMeshes.map((mesh) => ({ mesh,
        groups: mesh.userData.groups, ...mesh.userData.body })),
    ];
    const items = [];
    const v = new THREE.Vector3();
    for (const { mesh, groups, name, label } of meshes) {
      if (!mesh.visible) continue;
      const pos = mesh.geometry.getAttribute("position");
      const index = mesh.geometry.getIndex();
      const parts = new Map(); // rang du solide (ou "corps") → item
      for (const group of groups ?? []) {
        const solid = solids && Number.isInteger(group.solid)
          ? group.solid : null;
        if (!parts.has(solid)) {
          parts.set(solid, { points: [], id: solid === null
            ? { kind: "body", name, label }
            : { kind: "body", name, solid, bodyLabel: label,
                label: solidLabel(name, solid, label) } });
        }
        const { points } = parts.get(solid);
        for (let k = group.start; k < group.start + group.count; k++) {
          v.fromBufferAttribute(pos, index ? index.getX(k) : k)
            .applyMatrix4(mesh.matrixWorld).project(camera);
          // Derrière la caméra : hors de la vue.
          points.push(Math.abs(v.z) <= 1 ? ndcToScreen(v.x, v.y, host)
            : { x: NaN, y: NaN });
        }
      }
      items.push(...parts.values());
    }
    const picks = pickMeshesInBox(items, normalizeRect(start, end),
                                  boxMode(start, end));
    const added = panel.addPicks("body", picks);
    say(added ? t("{n} corps ajouté(s)", { n: added })
      : t("Aucun nouveau corps dans le cadre"));
  }

  renderer.domElement.addEventListener("pointerdown", (event) => {
    // L'esquisse, la spline 3D et les pôles gèrent leurs clics.
    if (ctx.sketchMode.active || ctx.curveTool?.active
        || ctx.polesTool?.active) return;
    pressPosition = { x: event.clientX, y: event.clientY };
    if (!ctx.assemblyState
        && (hoverAt?.x !== event.clientX || hoverAt?.y !== event.clientY)) {
      updateHover(event);
    }
    const nothingHovered = ctx.hoveredGroup < 0 && ctx.hoveredEdgeGroup < 0
      && !ctx.hoveredSketch && !ctx.hoveredSurface && !ctx.hoveredBoundary
      && !ctx.hoveredOther && !ctx.hoveredBody;
    // Le cadre prend des arêtes du corps actif, ou des corps quand le
    // panneau en attend.
    boxStart = event.button === 0 && nothingHovered && !ctx.assemblyState
      && !ctx.planePicking && !ctx.measuring && (ctx.partEdges || wantsBody())
      ? { x: event.clientX, y: event.clientY } : null;
    if (!pluginSeesPointer()) return;
    setPointerFromEvent(event);
    ctx.pluginRuntime?.dispatchPointer("down", event, pointerCtx());
  });
  renderer.domElement.addEventListener("pointerup", (event) => {
    if (ctx.sketchMode.active || ctx.curveTool?.active
        || ctx.polesTool?.active) return;
    if (pluginSeesPointer()) {
      setPointerFromEvent(event);
      if (ctx.pluginRuntime?.dispatchPointer("up", event, pointerCtx())) {
        pressPosition = null;
        return;
      }
    }
    const box = boxStart;
    boxStart = null;
    boxOverlay.hide();
    if (box && isDrag(box, { x: event.clientX, y: event.clientY })) {
      pressPosition = null;
      const end = { x: event.clientX, y: event.clientY };
      if (wantsBody()) selectBodiesInBox(box, end);
      else selectEdgesInBox(box, end, event.ctrlKey || event.metaKey);
      return;
    }
    if (!pressPosition) return;
    const travel = Math.hypot(event.clientX - pressPosition.x,
                              event.clientY - pressPosition.y);
    pressPosition = null;
    if (travel > 5) return;
    clickAt(event);
  });

  /** Le clic (sans glisser) : il prend ce que le survol vise. */
  function clickAt(event) {
    // Un clic sur une cote affichée ne prend pas la face derrière : le
    // double-clic qui suit l'ouvre (comme dans les modeleurs courants).
    if (!ctx.assemblyState && featureDimAt(event)) return;
    if (ctx.assemblyState) {
      raycaster.setFromCamera(pointer, camera);
      const hit = ctx.asmGroup
        ? raycaster.intersectObjects(ctx.asmGroup.children, false)[0] : null;
      // Zone de composants active : toute la pièce sous le pointeur.
      if (panel.pickingComponents()) {
        const { component: name, componentLabel: label } =
          hit?.object.userData ?? {};
        if (name) panel.notifyPick("component", { kind: "component", name, label });
        return;
      }
      const edge = asmEdgeAt(hit);
      if (edge && panel.notifyPick("asmedge", edge)) return;
      // Panneau Contrainte ouvert : le clic vise une FACE du composant.
      if (hit && panel.active) {
        const groups = hit.object.userData.groups ?? [];
        const indexPosition = hit.faceIndex * 3;
        const g = groups.find((grp) => indexPosition >= grp.start
          && indexPosition < grp.start + grp.count);
        if (g && panel.notifyPick("asmface", {
              kind: "asmface",
              component: hit.object.userData.component,
              componentLabel: hit.object.userData.componentLabel,
              face: g.faceId })) return;
      }
      if (ctx.assemblyPicks?.picking) return; // le panneau garde ses choix
      selectComponent(hit ? hit.object.userData.component : null);
      return;
    }
    if (ctx.planePicking) {
      if (ctx.hoverPlane) pickPlane(ctx.hoverPlane);
      return;
    }

    if (ctx.onMeasurePointerUp()) return;

    // Un axe ou un point de référence que prend le panneau.
    const reference = event.button === 0 ? ctx.referenceUnder?.(event) : null;
    if (reference && panel.notifyPick(reference.kind, reference)) return;

    // Le panneau attend un corps : le clic prend celui qu'il survole.
    if (wantsBody()) {
      if (ctx.hoveredBody && event.button === 0) {
        const { name, label, solid, bodyLabel } = ctx.hoveredBody;
        panel.notifyPick("body", { kind: "body", name, label,
          ...(Number.isInteger(solid) ? { solid, bodyLabel } : {}) });
      }
      return;
    }

    // Un autre corps : il devient le corps actif, puis le même clic prend
    // la face ou l'arête qu'il présente sous le pointeur. Le clic du
    // milieu reste à la navigation.
    if (ctx.hoveredOther && event.button !== 1) {
      const body = ctx.hoveredOther;
      // Une commande ouverte prend son arête ou sa face, sans changer de
      // corps.
      if (panel.active) {
        if (event.button !== 0) return;
        ctx.selectedFaceId = null;
        ctx.selectedEdges = new Set();
        repaintGroups();
        repaintEdges();
        const { name, label, edge, face } = body;
        if (edge === undefined) {
          panel.notifyPick("otherface", { kind: "otherface", name, label,
                                          face });
        } else {
          panel.notifyPick("otheredge", { kind: "otheredge", name, label,
                                          edges: [edge] });
        }
        return;
      }
      Promise.resolve(refresh(call("set_active_body", { body: body.name })))
        .then(() => {
          updateHover(event);
          if (!ctx.hoveredOther) clickAt(event);
        });
      return;
    }

    const clearPlaneChoice = () => {
      if (ctx.selectedPlane !== null || ctx.selectedDatumFeature !== null) {
        ctx.selectedPlane = null;
        ctx.selectedDatumFeature = null;
        ctx.refreshDatumGhost(null);
        updatePlaneVisibility();
        if (ctx.lastTree) ctx.renderTree(ctx.lastTree);
      }
    };

    if (ctx.hoveredSketch) {
      ctx.selectedFaceId = null;
      ctx.selectedEdges = new Set();
      clearPlaneChoice();
      ctx.cancelPendingSurfaceClick();
      ctx.clearSurfaceSelection({ quiet: true });
      repaintGroups();
      repaintEdges();
      ctx.selectSketch(ctx.hoveredSketch);
      if (event.button === 0) ctx.showContextToolbar(event);
      return;
    }

    if (ctx.hoveredBoundary) {
      const b = ctx.hoveredBoundary;
      ctx.selectedFaceId = null;
      ctx.selectedEdges = new Set();
      clearPlaneChoice();
      ctx.clearSketchSelection({ quiet: true });
      repaintGroups();
      repaintEdges();
      // Un panneau qui attend des bords les prend ; sinon le clic choisit
      // l'objet entier (la courbe, la surface), comme dans l'arbre. Si la
      // première case vide attend une surface, l'arête la désigne.
      const wanted = panel.firstNeeded(["boundary", "surface"]);
      if (wanted === "surface") {
        ctx.onSurfaceClick({ name: b.name, label: b.label });
        return;
      }
      if (panel.notifyPick("boundary", { kind: "boundary", ...b })) return;
      ctx.onSurfaceClick({ name: b.name, label: b.label });
      return;
    }

    if (ctx.hoveredSurface) {
      ctx.selectedFaceId = null;
      ctx.selectedEdges = new Set();
      clearPlaneChoice();
      ctx.clearSketchSelection({ quiet: true });
      repaintGroups();
      repaintEdges();
      // Une face précise de la surface (supprimer, projeter, désajuster).
      if (panel.accepts("surfface")) {
        raycaster.setFromCamera(pointer, camera);
        const hit = pickHoveredSurfaceHit();
        const groups = hit?.object.userData.groups ?? [];
        const at = hit ? hit.faceIndex * 3 : -1;
        const group = groups.find((g) => at >= g.start && at < g.start + g.count);
        if (hit && panel.notifyPick("surfface", {
          kind: "surfface", ...ctx.hoveredSurface,
          face: group?.faceId ?? 0 })) return;
      }
      // Forme libre : une fois la surface choisie, chaque clic ajoute un
      // point à pousser.
      if (panel.accepts("point3d") && !panel.needs("surface")) {
        raycaster.setFromCamera(pointer, camera);
        const hit = pickHoveredSurfaceHit();
        const round = (v) => Math.round(v * 1000) / 1000;
        if (hit && panel.notifyPick("point3d", { kind: "point3d",
          x: round(hit.point.x), y: round(hit.point.y),
          z: round(hit.point.z) })) return;
      }
      // Ajuster : une fois l'outil choisi, le clic désigne la partie
      // gardée — la surface ET l'endroit cliqué.
      if (panel.accepts("surfpoint") && !panel.needs("surface")) {
        raycaster.setFromCamera(pointer, camera);
        const hit = pickHoveredSurfaceHit();
        const groups = hit?.object.userData.groups ?? [];
        const at = hit ? hit.faceIndex * 3 : -1;
        const group = groups.find((g) => at >= g.start && at < g.start + g.count);
        if (hit && panel.notifyPick("surfpoint", {
          kind: "surfpoint", ...ctx.hoveredSurface, face: group?.faceId ?? 0,
          x: hit.point.x, y: hit.point.y, z: hit.point.z })) return;
      }
      ctx.onSurfaceClick(ctx.hoveredSurface);
      return;
    }

    // Un panneau qui attend un sommet : le coin le plus proche du clic,
    // qu'on ait touché une arête ou une face.
    if ((ctx.hoveredEdgeGroup >= 0 || ctx.hoveredGroup >= 0)
        && panel.wantsVertex()) {
      const corner = nearestVertex(event);
      if (corner) {
        panel.notifyPick("vertex", { kind: "vertex", ...corner });
      } else {
        say(t("Cliquez plus près d'un coin de la pièce"));
      }
      return;
    }

    // Alt+clic : la face suivante sous le pointeur (celle de derrière),
    // un nouvel Alt+clic au même endroit passe à la suivante.
    let otherHit = null;
    if (event.altKey && ctx.partMesh
        && (ctx.hoveredGroup >= 0 || ctx.hoveredEdgeGroup >= 0)) {
      otherHit = cycleFaceUnderPointer(event);
      if (otherHit) {
        ctx.hoveredEdgeGroup = -1;
        ctx.hoveredGroup = otherHit.group;
      }
    }

    if (ctx.hoveredEdgeGroup >= 0) {
      const id = ctx.edgeGroups[ctx.hoveredEdgeGroup].edgeId;
      // Remplissage : une arête du solide devient un bord du contour.
      if (panel.accepts("boundary") && !panel.accepts("edges")
          && panel.notifyPick("boundary", {
            kind: "boundary", body: true, name: "body",
            label: t("Solide"), edge: id })) {
        return;
      }
      // Ctrl+clic ajoute ou retire ; dans une zone d'arêtes ouverte
      // (congé, chanfrein…), le clic simple aussi, comme dans les
      // modeleurs courants.
      if (event.ctrlKey || event.metaKey || panel.collectsEdges()) {
        if (!ctx.selectedEdges.delete(id)) ctx.selectedEdges.add(id);
      } else {
        ctx.selectedEdges = new Set([id]);
      }
      ctx.selectedFaceId = null;
      clearPlaneChoice();
      ctx.cancelPendingSurfaceClick();
      ctx.clearSketchSelection({ quiet: true });
      ctx.clearSurfaceSelection({ quiet: true });
      if (ctx.lastTree) ctx.renderTree(ctx.lastTree);
      repaintGroups();
      repaintEdges();
      panel.notifyPick("edges",
        { kind: "edges", edges: [...ctx.selectedEdges] });
      if (event.button === 0) ctx.showContextToolbar(event);
      return;
    }

    // Un plan de référence cliqué dans la vue : choisi comme depuis sa
    // ligne de l'arbre (Esquisse le prend ensuite).
    if (ctx.hoveredDatum && ctx.hoveredGroup < 0) {
      ctx.selectedFaceId = null;
      ctx.selectedEdges = new Set();
      repaintEdges();
      clearFeatureDims();
      const feature = findFeatureInTree(ctx.lastTree, ctx.hoveredDatum.name);
      if (feature) ctx.onDatumRow(feature, { toggle: false });
      return;
    }

    ctx.selectedFaceId = ctx.hoveredGroup >= 0 ? ctx.meshGroups[ctx.hoveredGroup].faceId : null;
    // Une face (ou le vide) remplace les arêtes — sauf dans la zone d'un
    // congé ou d'un chanfrein, où arêtes et faces se mélangent.
    const mixing = ctx.selectedFaceId !== null && panel.collectsEdges();
    if (!mixing) ctx.selectedEdges = new Set();
    ctx.cancelPendingSurfaceClick();
    ctx.clearSketchSelection({ quiet: true });
    ctx.clearSurfaceSelection({ quiet: true });
    repaintEdges();
    repaintGroups();
    if (ctx.selectedFaceId !== null) {
      clearPlaneChoice();
      raycaster.setFromCamera(pointer, camera);
      const faceHit = otherHit?.hit ?? (ctx.partMesh
        ? raycaster.intersectObject(ctx.partMesh)[0] : null);
      if (faceHit) {
        // La normale sert à « Normal à » (Ctrl+8).
        const normal = faceHit.face
          ? faceHit.face.normal.clone()
            .transformDirection(faceHit.object.matrixWorld)
          : null;
        ctx.lastFaceHit = {
          face: ctx.selectedFaceId,
          x: faceHit.point.x, y: faceHit.point.y, z: faceHit.point.z,
          normal: normal ? [normal.x, normal.y, normal.z] : null,
        };
      }
      // A command panel with a selection box absorbs the pick : d'abord
      // une zone de positions (le point cliqué), sinon une zone de faces.
      // La position s'aimante au centre d'un cercle ou à un sommet tout
      // proche : un perçage au centre d'un moyeu tombe juste.
      const hit = ctx.lastFaceHit
        && snapFacePoint(ctx.lastFaceHit, ctx.lastFaceHit.normal,
          ctx.edgeSnaps, worldToScreen);
      // Gardé pour une commande ouverte ensuite (Perçage : le point de la
      // face présélectionnée devient la première position).
      if (hit) ctx.lastFaceHit.pick = [hit.x, hit.y, hit.z];
      const tookPoint = hit && panel.notifyPick("point", {
        kind: "point", face: ctx.selectedFaceId, x: hit.x, y: hit.y, z: hit.z,
        normal: ctx.lastFaceHit.normal });
      if (tookPoint && hit.snapped) {
        say(hit.snapped === "center"
          ? t("Position au centre du cercle.") : t("Position sur le sommet."));
      }
      if (!tookPoint) {
        panel.notifyPick("face", { kind: "face", face: ctx.selectedFaceId });
      }
      // Les faces de la zone se surlignent par elle (une face cliquée
      // deux fois en sort) : pas de face « sélectionnée » en plus.
      if (mixing) {
        ctx.selectedFaceId = null;
        repaintGroups();
      }
      if (event.button === 0) ctx.showContextToolbar(event);
      ctx.onFacePicked?.(ctx.selectedFaceId);
    } else {
      ctx.onFacePicked?.(null);
      ctx.lastFaceHit = null;
      clearPlaneChoice();
      clearFeatureDims();
      ctx.pluginRuntime?.runPointerIdle(pointerCtx());
    }
    if (ctx.lastTree) ctx.renderTree(ctx.lastTree);
  }

  function disposeFeatureDimSprites() {
    for (const sprite of ctx.featureDimSprites) {
      sprite.material?.map?.dispose();
      sprite.material?.dispose();
    }
    featureDimsGroup.clear();
    ctx.featureDimSprites = [];
  }

  /** `keepSelection` : la fonction cliquée reste choisie — une commande
   *  qui s'ouvre la prend (répétitions, symétrie). */
  function clearFeatureDims({ keepSelection = false } = {}) {
    disposeFeatureDimSprites();
    featureDimContext = null;
    if (ctx.selectedFeatureName && !keepSelection) {
      ctx.selectedFeatureName = null;
      if (ctx.lastTree) ctx.renderTree(ctx.lastTree);
    }
  }

  function sketchWorldPoint(placement, x, y) {
    const matrix = new THREE.Matrix4().set(...placement);
    return new THREE.Vector3(x, y, 0).applyMatrix4(matrix);
  }

  /** Où poser la cote `param` ; `rank` : son rang parmi celles posées
   *  près du clic, empilées pour ne pas se chevaucher. */
  function featureParamWorldPos(param, feature, hit, sketchState, rank = 0) {
    if (sketchState?.placement
        && (param.key === "length" || param.key === "lengthFwd")) {
      const matrix = new THREE.Matrix4().set(...sketchState.placement);
      const origin = new THREE.Vector3().setFromMatrixPosition(matrix);
      const normal = new THREE.Vector3(0, 0, 1).transformDirection(matrix);
      return origin.add(normal.normalize().multiplyScalar(param.value / 2));
    }
    // Une ligne d'étiquette (avec un peu d'air) par cote, à l'écran.
    const step = new THREE.Vector3(0, 1, 0).applyQuaternion(camera.quaternion)
      .multiplyScalar(-24 * rank * ORTHO_HEIGHT
        / (camera.zoom * Math.max(viewSize().height, 1)));
    if (hit) return hit.clone().add(new THREE.Vector3(0, 0, 3)).add(step);
    return new THREE.Vector3(0, 0, 8).add(step);
  }

  async function showFeatureDims(featureName, hit) {
    if (!featureName) {
      const match = ctx.lastFaceMatch;
      const detail = match && match.faces
        ? " " + t("({m}/{n} face(s) appariée(s) à une fonction)",
          { m: match.matched, n: match.faces })
        : "";
      say(t("cette face n'a pas de fonction associée") + detail, true);
      clearFeatureDims();
      return;
    }
    const feature = findFeatureInTree(ctx.lastTree, featureName);
    if (!feature) {
      say("cette face n'appartient à aucune fonction éditable");
      clearFeatureDims();
      return;
    }
    ctx.selectedFeatureName = feature.name;
    featureDimContext = {
      feature: feature.name,
      hit: hit ? hit.clone() : null,
    };
    disposeFeatureDimSprites();
    const sketches = (feature.children ?? []).filter(
      (child) => child.type_key === "sketch");
    if (feature.type_key === "sketch") sketches.push(feature);
    const params = feature.params?.length
      ? feature.params
      : ((await call("get_params", { feature: feature.name })).params ?? []);
    let firstSketchState = null;
    for (const sketch of sketches) {
      let state;
      try {
        state = await call("sketch_state", { sketch: sketch.name });
      } catch (error) {
        say(error.message, true);
        continue;
      }
      if (!firstSketchState) firstSketchState = state;
      for (const dim of state.dims ?? []) {
        const anchor = sketchDimAnchor(dim, state.entities);
        if (!anchor) continue;
        const world = sketchWorldPoint(state.placement, anchor.x, anchor.y);
        const sprite = createDimSprite(dimLabel(dim), world.x, world.y, world.z);
        sprite.userData.dim = { ...dim, kind: "sketch", sketch: sketch.name };
        sprite.renderOrder = 24;
        featureDimsGroup.add(sprite);
        ctx.featureDimSprites.push(sprite);
      }
    }
    let nearClick = 0;
    for (const param of params) {
      const [label, unit] = paramLabel(feature.type_key, param.key);
      const dim = {
        kind: "param",
        name: label,
        value: param.value,
        expr: param.expr || "",
        unit,
        feature: feature.name,
        key: param.key,
        type: param.key === "angle" ? "Angle" : "Distance",
      };
      const placedOnSketch = firstSketchState?.placement
        && (param.key === "length" || param.key === "lengthFwd");
      const world = featureParamWorldPos(
        param, feature, hit, firstSketchState,
        placedOnSketch ? 0 : nearClick++);
      const sprite = createDimSprite(featureDimLabel(dim),
        world.x, world.y, world.z);
      sprite.userData.dim = dim;
      sprite.renderOrder = 24;
      featureDimsGroup.add(sprite);
      ctx.featureDimSprites.push(sprite);
    }
    if (!ctx.featureDimSprites.length) {
      say(t("{f} : aucune cote à afficher", { f: feature.label }));
      return;
    }
    if (ctx.lastTree) ctx.renderTree(ctx.lastTree);
    say(t("{f} : {n} cote(s) — double-clic une cote pour la changer",
      { f: feature.label, n: ctx.featureDimSprites.length }));
  }

  /** La cote de fonction sous le pointeur : tout son texte se clique
   *  (les étiquettes gardent leur taille à l'écran). La plus proche si
   *  deux se chevauchent ; null sinon. */
  function featureDimAt(event) {
    if (!ctx.featureDimSprites.length) return null;
    const rect = renderer.domElement.getBoundingClientRect();
    let best = null;
    let bestDistance = Infinity;
    for (const sprite of ctx.featureDimSprites) {
      const projected = sprite.position.clone().project(camera);
      const screen = ndcToScreen(projected.x, projected.y, rect);
      const dx = event.clientX - screen.x;
      const dy = event.clientY - screen.y;
      if (!onLabel(dx, dy, sprite.userData.aspect,
                   sprite.userData.labelPx ?? 16.8)) continue;
      const distance = Math.hypot(dx, dy);
      if (distance < bestDistance) {
        best = sprite;
        bestDistance = distance;
      }
    }
    return best;
  }

  function pickFeatureDim(event) {
    const sprite = featureDimAt(event);
    if (!sprite) return false;
    editFeatureDim(sprite.userData.dim);
    return true;
  }

  function editFeatureDim(dim) {
    if (!dim) return;
    openDimEditor({
      panel,
      dim,
      onApply: (values, meta) => {
        const extra = dimEditPayload(values, dim, meta);
        if (dim.kind === "sketch") {
          if (extra.name === undefined && extra.value === undefined
              && extra.expr === undefined) return;
          refreshFeatureDimEdit(call("sketch_set_dim", {
            sketch: dim.sketch, dim: dim.id, ...extra,
          }).then(() => call("get_tree")));
          return;
        }
        if (extra.value === undefined && extra.expr === undefined) return;
        const raw = extra.expr ?? extra.value;
        refreshFeatureDimEdit(call("set_params", {
          feature: dim.feature,
          values: { [dim.key]: raw },
        }));
      },
    });
  }

  function refreshFeatureDimEdit(treePromise) {
    const dims = featureDimContext;
    refresh(treePromise).then(() => {
      if (dims) return showFeatureDims(dims.feature, dims.hit);
    });
  }

  renderer.domElement.addEventListener("dblclick", (event) => {
    if (ctx.sketchMode.active || ctx.assemblyState || ctx.planePicking || ctx.measuring) return;
    // Le premier clic a ouvert la barre contextuelle : elle couvrirait les
    // cotes que le double-clic affiche (comme dans les modeleurs courants,
    // elle s'efface).
    ctx.hideContextToolbar?.();
    if (ctx.hoveredSurface) {
      ctx.onSurfaceDblClick(ctx.hoveredSurface);
      return;
    }
    const bubbleField = pickFilletRadiusBubble(event);
    if (bubbleField) {
      focusPanelField(bubbleField);
      return;
    }
    if (pickFeatureDim(event)) return;
    if (ctx.hoveredGroup < 0) {
      clearFeatureDims();
      return;
    }
    const group = ctx.meshGroups[ctx.hoveredGroup];
    const hit = ctx.lastFaceHit && ctx.lastFaceHit.face === group.faceId
      ? new THREE.Vector3(ctx.lastFaceHit.x, ctx.lastFaceHit.y, ctx.lastFaceHit.z)
      : null;
    showFeatureDims(group.feature, hit);
  });
  return {
    raycaster, pointer, setPointerFromEvent,
    repaintGroups, repaintSurfaces, findFeatureInTree, clearFeatureDims,
    selectEdgeIds, selectFaceId, repaintOtherBodies, worldToScreen,
  };
}
