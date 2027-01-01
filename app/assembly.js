// Mode assemblage : arbre, maillages, contraintes, glisser et vue éclatée.
// `assemblyState` et `asmGroup` restent dans main.js (le survol et le
// menu les lisent) et sont mis à jour via ctx.

import { copyMoves, quatFromEuler, startDrag } from "./assemblydrag.js";
import {
  componentPick, elementPick, installAssemblyPattern,
} from "./assemblypattern.js";
import { newTreeProblem } from "./history.js";
import { t } from "./i18n.js";
import { num } from "./num.js";

/** Contraintes qui couplent deux mouvements. */
const MECHANICAL = ["engrenages", "cremaillere", "vis", "courroie"];

/** Ce qui manque à une contrainte d'assemblage, sinon null. */
export function jointProblem(v) {
  if (!v.a || !v.b) return "Cliquez une face de chaque composant";
  if (v.a.component === v.b.component) {
    return "Contrainte : deux faces de deux composants différents";
  }
  const bad = (value) => num(value) === null || num(value) < 0;
  if (v.type === "angle") return num(v.angle) === null ? "Angle invalide" : null;
  if (v.type === "distance") {
    return bad(v.distance)
      ? "Distance : un nombre positif ou nul"
      : null;
  }
  if (!MECHANICAL.includes(v.type)) return null;
  const two = ["engrenages", "courroie"].includes(v.type);
  return bad(v.distance) || (two && bad(v.distance2))
    ? "Rayons et pas : des nombres positifs" : null;
}

/** Un pas de la vue éclatée, vers 0 ou 1. */
export function explodeStep(factor, target, step = 0.06) {
  if (factor === target) return factor;
  return factor + Math.sign(target - factor) * Math.min(step, Math.abs(target - factor));
}

/** Branche l'assemblage. Les fonctions renvoyées sont celles que le
 *  reste de l'application appelle déjà. */
export function installAssembly(ctx) {
  const {
    THREE, scene, sceneTheme, showMesh, showEdgeLines, buildThreadLines,
    selectedMaterial, baseMaterial, ghostMaterial, ghostEdgeMaterial,
    call, say, sayUntilAck, panel, prompt,
    startProgressWatch, stopProgressWatch,
    renderTree, updateViewport, treeEl, treeIcon, openMenu,
    closeGraph, updateEditMode, pickEl, clearGhost,
    renderer, raycaster, pointer, camera, setPointerFromEvent,
  } = ctx;

  // ---------- assemblage v1 ----------

  let selectedComponent = null;
  // Un panneau attend des faces ou des arêtes : ce qu'il a pris (à la place
  // du composant choisi), sinon null.
  let picks = null;
  let edgeLines = []; // arêtes à cliquer, le temps d'un choix d'axe
  let copyGhosts = null; // aperçu des copies d'une répétition
  let pickToken = 0;
  const asmOutlineMaterial = new THREE.LineBasicMaterial({ color: sceneTheme.edge });
  const asmPickedMaterial = new THREE.LineBasicMaterial({
    color: selectedMaterial.color, linewidth: 3 });

  function clearAssemblyView() {
    showCopies(null);
    if (ctx.asmGroup) {
      scene.remove(ctx.asmGroup);
      ctx.asmGroup.traverse((o) => o.geometry?.dispose?.());
      ctx.asmGroup = null;
    }
    ctx.assemblyState = null;
    selectedComponent = null;
    // Le trièdre seulement : la flèche d'un panneau de pièce reste.
    if (ctx.handles?.owner === "assembly") ctx.handles.hide();
  }

  function showAssemblyMeshes(data) {
    if (ctx.asmGroup) {
      scene.remove(ctx.asmGroup);
      ctx.asmGroup.traverse((o) => o.geometry?.dispose?.());
    }
    // Le mode pièce s'efface : maillages, arêtes, corps estompés.
    showMesh({ positions: [], indices: [], groups: [] });
    showEdgeLines({ positions: [], indices: [], groups: [] });
    ctx.asmGroup = new THREE.Group();
    for (const comp of data.components) {
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute("position",
        new THREE.Float32BufferAttribute(comp.mesh.positions, 3));
      geometry.setIndex(comp.mesh.indices);
      geometry.computeVertexNormals();
      const mesh = new THREE.Mesh(geometry, baseMaterial);
      mesh.userData.component = comp.name;
      mesh.userData.componentLabel = comp.label;
      mesh.userData.groups = comp.mesh.groups; // picking de faces (joints)
      const outline = new THREE.LineSegments(
        new THREE.EdgesGeometry(geometry, 25),
        asmOutlineMaterial);
      mesh.add(outline);
      mesh.userData.outline = outline;
      if (comp.threads) mesh.add(buildThreadLines(comp.threads));
      ctx.asmGroup.add(mesh);
      paint(mesh);
    }
    scene.add(ctx.asmGroup);
    computeExplodeDirs(); // la vue éclatée survit aux reconstructions
    if (selectedComponent) showTriad(selectedComponent);
  }

  /** Le composant choisi s'allume en entier ; pendant un choix de faces,
   *  seulement les faces prises. */
  function paint(mesh) {
    const { component, groups, outline } = mesh.userData;
    // Une pièce à répéter : son contour, et toute la pièce tant qu'on n'y a
    // pas pris l'axe.
    const whole = (picks ?? []).some((p) => p.kind === "component"
      && p.name === component);
    outline.material = whole ? asmPickedMaterial : asmOutlineMaterial;
    const faces = (picks ?? []).filter((p) => p.kind === "asmface"
      && p.component === component).map((p) => p.face);
    mesh.geometry.clearGroups();
    if (!faces.length) {
      mesh.material = whole || (!picks && component === selectedComponent)
        ? selectedMaterial : baseMaterial;
      return;
    }
    for (const g of groups) {
      mesh.geometry.addGroup(g.start, g.count, faces.includes(g.faceId) ? 1 : 0);
    }
    mesh.material = [baseMaterial, selectedMaterial];
  }

  /** Allume ce qu'un panneau a pris (`asmface`, `asmedge`, `component`, ou
   *  null). */
  function showPicks(list) {
    if (!picks) return;
    picks = list.filter(Boolean);
    ctx.asmGroup?.children.forEach(paint);
    for (const lines of edgeLines) {
      const { component, groups } = lines.userData;
      groups.forEach((g, i) => {
        lines.geometry.groups[i].materialIndex = picks.some((p) =>
          p.kind === "asmedge" && p.component === component
          && p.edge === g.edgeId) ? 1 : 0;
      });
    }
  }

  /** Aperçu d'une répétition : chaque copie (`{ component, shift, spin }`,
   *  le déplacement de sa pièce d'origine) en fantôme. Les composants `own`,
   *  ses copies d'avant, s'effacent derrière ; `copies` null remet tout. */
  function showCopies(copies, own = []) {
    copyGhosts?.removeFromParent(); // géométries partagées avec les pièces
    copyGhosts = null;
    const meshes = ctx.asmGroup?.children ?? [];
    for (const mesh of meshes) {
      const hidden = !!copies && own.includes(mesh.userData.component);
      mesh.visible = !hidden;
      // Invisible, un maillage arrête encore le clic : sans calque, non.
      if (hidden) mesh.layers.disableAll();
      else mesh.layers.set(0);
    }
    if (!copies) return;
    copyGhosts = new THREE.Group();
    for (const { component, shift, spin } of copies) {
      const source = meshes.find((m) => m.userData.component === component);
      if (!source) continue;
      const ghost = new THREE.Mesh(source.geometry, ghostMaterial);
      const edges = new THREE.LineSegments(source.userData.outline.geometry,
        ghostEdgeMaterial);
      edges.renderOrder = 12;
      ghost.add(edges);
      ghost.position.set(...shift);
      ghost.quaternion.set(...spin);
      copyGhosts.add(ghost);
    }
    scene.add(copyGhosts);
  }

  /** Un panneau va prendre des faces, et des arêtes avec `edges` — pas
   *  celles des composants `without`. */
  async function startPicks(list, { edges = false, without = [] } = {}) {
    picks = [];
    if (ctx.handles?.owner === "assembly") ctx.handles.hide();
    showPicks(list);
    if (!edges) return;
    const token = pickToken;
    let data;
    try {
      data = await call("assembly_edges");
    } catch {
      return; // les faces restent cliquables
    }
    if (token !== pickToken) return; // panneau fermé entre-temps
    edgeLines = data.components.filter((c) => c.edges.indices.length
      && !without.includes(c.name)).map((c) => {
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute("position",
        new THREE.Float32BufferAttribute(c.edges.positions, 3));
      geometry.setIndex(c.edges.indices);
      for (const g of c.edges.groups) geometry.addGroup(g.start, g.count, 0);
      const lines = new THREE.LineSegments(geometry,
        [asmOutlineMaterial, asmPickedMaterial]);
      lines.userData = { component: c.name, label: c.label,
                         groups: c.edges.groups };
      scene.add(lines);
      return lines;
    });
    showPicks(picks);
  }

  function endPicks() {
    pickToken += 1;
    for (const lines of edgeLines) {
      scene.remove(lines);
      lines.geometry.dispose();
    }
    edgeLines = [];
    picks = null;
    ctx.asmGroup?.children.forEach(paint);
    if (selectedComponent) showTriad(selectedComponent);
  }

  function selectComponent(name) {
    selectedComponent = name;
    if (ctx.asmGroup) {
      for (const mesh of ctx.asmGroup.children) {
        paint(mesh);
      }
    }
    if (ctx.assemblyState) renderAssemblyTree(ctx.assemblyState);
    showTriad(name);
    pickEl.textContent = name
      ? t("sél. {s}", { s: ctx.assemblyState?.components.find(
          (c) => c.name === name)?.label ?? name })
      : "";
  }

  // Manipulateur à trois axes sur le composant libre sélectionné : tirer
  // une flèche le déplace le long de X, Y ou Z ; le lâcher l'applique.
  const TRIAD = [
    { dir: [1, 0, 0], color: 0xd9534f },
    { dir: [0, 1, 0], color: 0x5cb85c },
    { dir: [0, 0, 1], color: 0x4a90d9 },
  ];
  function showTriad(name) {
    const comp = ctx.assemblyState?.components.find((c) => c.name === name);
    const mesh = ctx.asmGroup?.children.find(
      (m) => m.userData.component === name);
    if (!comp || !mesh || comp.grounded || picks || !ctx.handles) {
      ctx.handles?.hide();
      return;
    }
    const box = new THREE.Box3().setFromObject(mesh);
    const size = Math.max(box.getSize(new THREE.Vector3()).length() * 0.35, 12);
    const origin = box.getCenter(new THREE.Vector3()).toArray();
    const along = (d, axis) => origin.map((c, i) => c + TRIAD[axis].dir[i] * d);
    let held; // ses contraintes, lues au premier mouvement
    ctx.handles.show({
      origin, axes: TRIAD, size,
      owner: "assembly",
      onDrag: (d, axis) => {
        if (held === undefined) held = heldDrag(comp, origin);
        if (held) {
          held.to(along(d, axis));
          showMoves(held.moved());
          return; // retenue, elle ne va pas forcément où va la flèche
        }
        showMoves(freeMove(comp, TRIAD[axis].dir.map((c) => c * d)));
        say(t("{c} : {d} mm le long de {a}", { c: comp.label,
          d: Math.round(d * 10) / 10, a: "XYZ"[axis] }));
      },
      onEnd: (d, axis) => {
        const step = Math.round(d * 10) / 10;
        if (!step) {
          restMeshes();
          showTriad(name);
          return;
        }
        if (held) {
          held.to(along(step, axis));
          dropHeld(comp, held);
          return;
        }
        const [x, y, z] = comp.position.map(
          (c, i) => c + TRIAD[axis].dir[i] * step);
        const [yaw, pitch, roll] = comp.rotation;
        refreshAssembly(call("move_component",
          { component: comp.name, x, y, z, yaw, pitch, roll }));
      },
    });
  }

  // ---------- glisser avec les contraintes ----------
  // La fenêtre calcule où vont les pièces liées (`assemblydrag.js`) ; au
  // lâcher, le moteur résout, contrôle et enregistre.

  /** Le glisser contraint d'un composant saisi en `point`, ou null s'il
   *  est libre. Éclatée, la vue ne montre pas les vraies places. */
  function heldDrag(comp, point) {
    if (explodeFactor || explodeTarget) return null;
    const { components, joints } = ctx.assemblyState;
    return startDrag(components, joints, comp.name, point);
  }

  /** Un déplacement sans tourner, au format de `showMoves`. */
  const freeMove = (comp, shift) => [
    { component: comp.name, shift, spin: [0, 0, 0, 1] }];

  /** Montre les pièces là où elles vont, copies comprises. */
  function showMoves(moves) {
    const { components, patterns } = ctx.assemblyState;
    for (const { component, shift, spin } of [
      ...moves, ...copyMoves(components, patterns, moves)]) {
      const mesh = ctx.asmGroup?.children.find(
        (m) => m.userData.component === component);
      mesh?.position.set(...shift);
      mesh?.quaternion.set(...spin);
    }
  }

  /** Chaque maillage là où le moteur l'a donné. */
  function restMeshes() {
    for (const mesh of ctx.asmGroup?.children ?? []) {
      mesh.position.set(0, 0, 0);
      mesh.quaternion.identity();
    }
    applyExplode();
  }

  /** Fin d'un glisser contraint. */
  function dropHeld(comp, held) {
    if (!held.hasMoved()) {
      restMeshes();
      showTriad(selectedComponent);
      say(t("{c} : ses contraintes l'empêchent de bouger ainsi",
        { c: comp.label }), true);
      return;
    }
    refreshAssembly(call("move_components", {
      moves: held.moved().map(({ component, position, rotation }) => (
        { component, position, rotation })),
    }));
  }

  /** Un calcul par image au plus : la souris va plus vite que l'écran. */
  function perFrame(run) {
    let frame = null;
    const now = () => {
      frame = null;
      run();
    };
    return {
      ask() {
        frame ??= requestAnimationFrame(now);
      },
      /** Le dernier mouvement compte, même lâché avant l'image. */
      flush() {
        if (frame === null) return;
        cancelAnimationFrame(frame);
        now();
      },
    };
  }

  async function refreshAssembly(treePromise) {
    const gen = ++ctx.viewGen;
    ctx.lastClearedSelections = false;
    startProgressWatch();
    let ok = false;
    try {
      ctx.assemblyState = await treePromise;
      if (gen !== ctx.viewGen) return;
      renderAssemblyTree(ctx.assemblyState);
      const meshes = await call("tessellate_assembly");
      if (gen !== ctx.viewGen) return;
      showAssemblyMeshes(meshes);
      ok = !ctx.lastClearedSelections;
    } catch (error) {
      if (gen !== ctx.viewGen) return;
      restMeshes(); // refusé : la pièce glissée revient
      showTriad(selectedComponent);
      sayUntilAck(error.message);
    } finally {
      stopProgressWatch();
    }
    if (ok) say("Assemblage à jour.");
  }

  // Rafraîchit dans le bon mode — les ops transverses (renommer,
  // supprimer, annuler) renvoient l'arbre du mode courant.
  async function refreshAny(treePromise) {
    const gen = ++ctx.viewGen;
    ctx.lastClearedSelections = false;
    startProgressWatch();
    let ok = false;
    let problem = null;
    try {
      const tree = await treePromise;
      if (gen !== ctx.viewGen) return;
      if (tree.assembly) {
        ctx.assemblyState = tree;
        renderAssemblyTree(tree);
        const meshes = await call("tessellate_assembly");
        if (gen !== ctx.viewGen) return;
        showAssemblyMeshes(meshes);
      } else {
        problem = newTreeProblem(ctx.lastTree, tree);
        renderTree(tree);
        await updateViewport(gen);
        if (gen !== ctx.viewGen) return;
      }
      ok = !ctx.lastClearedSelections;
    } catch (error) {
      if (gen !== ctx.viewGen) return;
      sayUntilAck(error.message);
    } finally {
      stopProgressWatch();
    }
    // Accepté, mais une fonction y a perdu des arêtes : on le dit.
    if (problem) sayUntilAck(problem);
    else if (ok) say("À jour.");
  }

  function renderAssemblyTree(tree) {
    ctx.welcomeApi?.hideWelcome();
    ctx.applyDocOptions?.(tree.options ?? null);
    ctx.lastTree = null; // le mode pièce est inactif
    queueMicrotask(updateEditMode); // assemblyState est posé par l'appelant
    closeGraph();
    treeEl.innerHTML = "";
    const head = document.createElement("li");
    head.className = "body active";
    head.appendChild(treeIcon("assembly"));
    head.appendChild(document.createTextNode(t("Assemblage")));
    treeEl.appendChild(head);
    for (const comp of tree.components) {
      const item = document.createElement("li");
      if (comp.name === selectedComponent) item.className = "sel-comp";
      item.appendChild(treeIcon("insert"));
      item.appendChild(document.createTextNode(
        comp.label + (comp.pattern ? " " + t("(copie)")
          : comp.grounded ? " " + t("(fixé)") : "")));
      item.title = t("Clic : sélectionner · double-clic : déplacer · " +
        "clic droit : ouvrir la pièce, renommer, supprimer");
      item.addEventListener("click", () => {
        // Un panneau répète des pièces : la ligne y entre ou en sort.
        if (panel.accepts("component")) {
          panel.notifyPick("component", componentPick(comp), { stay: true });
        } else selectComponent(comp.name);
      });
      item.addEventListener("dblclick", () => {
        if (panel.accepts("component")) return;
        selectComponent(comp.name);
        openMovePanel();
      });
      item.addEventListener("contextmenu", (e) => openMenu(e, comp));
      treeEl.appendChild(item);
    }
    if (!tree.components.length) {
      const empty = document.createElement("li");
      empty.textContent = t("— insérez une pièce (.FCStd) —");
      treeEl.appendChild(empty);
    }
    if (tree.patterns?.length) {
      const folder = document.createElement("li");
      folder.className = "folder";
      folder.appendChild(treeIcon("component_array"));
      folder.appendChild(document.createTextNode(
        t("Répétitions") + ` (${tree.patterns.length})`));
      treeEl.appendChild(folder);
    }
    for (const pattern of tree.patterns ?? []) {
      const row = document.createElement("li");
      row.className = "child";
      row.appendChild(treeIcon("component_array"));
      row.appendChild(document.createTextNode(pattern.label
        + (pattern.lost ? " " + t("(axe perdu)") : "")));
      row.title = t("double-clic : modifier · clic droit : renommer, supprimer");
      row.addEventListener("dblclick", () => editPattern(pattern));
      row.addEventListener("contextmenu", (e) => openMenu(e, pattern));
      treeEl.appendChild(row);
    }
    // Les liaisons sous leur propre dossier : alignées sous le dernier
    // composant, elles avaient l'air de lui appartenir.
    if (tree.joints?.length) {
      const folder = document.createElement("li");
      folder.className = "folder joints";
      folder.appendChild(treeIcon("mate"));
      folder.appendChild(document.createTextNode(
        t("Liaisons") + ` (${tree.joints.length})`));
      treeEl.appendChild(folder);
    }
    for (const joint of tree.joints ?? []) {
      const row = document.createElement("li");
      row.className = "child";
      row.appendChild(treeIcon("mate"));
      row.appendChild(document.createTextNode(joint.label));
      row.title = joint.mate
        ? `${joint.type} — ` + t("double-clic : modifier · clic droit : renommer, supprimer")
        : `${joint.type} — ` + t("clic droit : renommer, supprimer");
      if (joint.mate) row.addEventListener("dblclick", () => editJoint(joint));
      row.addEventListener("contextmenu", (e) => openMenu(e, joint));
      treeEl.appendChild(row);
    }
  }

  function openMovePanel() {
    const comp = ctx.assemblyState?.components.find(
      (c) => c.name === selectedComponent);
    if (!comp) {
      say("Déplacer : cliquez d'abord un composant", true);
      return;
    }
    if (comp.pattern) {
      say("Une copie suit la pièce d'origine : déplacez celle-ci", true);
      return;
    }
    const [x, y, z] = comp.position;
    const [yaw, pitch, roll] = comp.rotation;
    panel.open({
      icon: "nodes_translate",
      title: t("Déplacer — {c}", { c: comp.label }),
      groups: [
        { label: t("Translation"),
          rows: [
            { type: "number", key: "x", label: t("X"), value: +x.toFixed(3), unit: "mm" },
            { type: "number", key: "y", label: t("Y"), value: +y.toFixed(3), unit: "mm" },
            { type: "number", key: "z", label: t("Z"), value: +z.toFixed(3), unit: "mm" },
          ] },
        { label: t("Rotation"),
          rows: [
            { type: "number", key: "yaw", label: t("Lacet (Z)"), value: +yaw.toFixed(2), unit: "°" },
            { type: "number", key: "pitch", label: t("Tangage (Y)"), value: +pitch.toFixed(2), unit: "°" },
            { type: "number", key: "roll", label: t("Roulis (X)"), value: +roll.toFixed(2), unit: "°" },
          ] },
      ],
      note: t("Avec des contraintes posées, le solveur repositionne le "
            + "composant après le déplacement. Astuce : glissez un composant "
            + "directement dans la vue, ses contraintes tiennent."),
      onApply: (v) => {
        const [x, y, z, yaw, pitch, roll] = [
          "x", "y", "z", "yaw", "pitch", "roll"].map((key) => num(v[key]) ?? 0);
        // Engrenages, vis… : le moteur n'entraîne pas l'autre pièce.
        const held = heldDrag(comp, comp.position);
        if (held?.coupled) {
          held.pose([x, y, z], quatFromEuler([yaw, pitch, roll]));
          dropHeld(comp, held);
          return;
        }
        refreshAssembly(call("move_component",
          { component: comp.name, x, y, z, yaw, pitch, roll }));
      },
    });
  }

  // Un assemblage neuf enchaîne sur l'insertion du premier composant
  // (fixé à l'origine), puis propose d'en insérer d'autres.
  document.getElementById("btn-newasm").addEventListener("click", async () => {
    if (ctx.mayDiscard && !(await ctx.mayDiscard())) return;
    clearGhost();
    await refreshAssembly(call("new_assembly"));
    if (ctx.assemblyState) insertComponents();
  });

  // Le dialogue de fichiers, comme pour ouvrir : une pièce après l'autre,
  // Annuler termine. La suivante arrive à côté des autres (moteur).
  async function insertComponents() {
    for (;;) {
      const first = !ctx.assemblyState?.components.length;
      say(first
        ? "Premier composant : il sera fixé à l'origine"
        : "Composant suivant — Annuler pour terminer");
      const path = await ctx.pickFile?.("component");
      if (!path) {
        say("À jour.");
        return;
      }
      await refreshAssembly(call("insert_component", { path }));
    }
  }

  document.getElementById("btn-insert").addEventListener("click", () => {
    if (!ctx.assemblyState) {
      say("Créez d'abord un assemblage (Nouvel assemblage)", true);
      return;
    }
    insertComponents();
  });

  // ---------- déplacer un composant à la souris ----------
  // Bouton gauche glissé sur un composant libre : il suit le curseur dans le
  // plan de l'écran, retenu par ses contraintes, les pièces liées avec lui ;
  // au lâcher, les positions partent au moteur.

  let asmDrag = null; // { comp, held, plane, from, at, start }

  renderer.domElement.addEventListener("pointerdown", (event) => {
    if (!ctx.assemblyState || !ctx.asmGroup || event.button !== 0 || panel.active) return;
    if (event.altKey) return; // Alt+glisser : contrainte rapide (plus bas)
    raycaster.setFromCamera(pointer, camera);
    const hit = raycaster.intersectObjects(ctx.asmGroup.children, false)[0];
    if (!hit) return;
    const comp = ctx.assemblyState.components.find(
      (c) => c.name === hit.object.userData.component);
    if (!comp || comp.grounded) return;
    const normal = camera.getWorldDirection(new THREE.Vector3());
    asmDrag = {
      comp, held: undefined, at: null, frame: perFrame(followDrag),
      plane: new THREE.Plane().setFromNormalAndCoplanarPoint(normal, hit.point),
      from: hit.point.clone(),
      start: { x: event.clientX, y: event.clientY },
      moved: false,
    };
  });

  renderer.domElement.addEventListener("pointermove", (event) => {
    if (!asmDrag) return;
    if (Math.hypot(event.clientX - asmDrag.start.x,
                   event.clientY - asmDrag.start.y) > 5) asmDrag.moved = true;
    if (!asmDrag.moved) return;
    setPointerFromEvent(event);
    raycaster.setFromCamera(pointer, camera);
    const at = new THREE.Vector3();
    if (!raycaster.ray.intersectPlane(asmDrag.plane, at)) return;
    asmDrag.at = at;
    asmDrag.sight = raycaster.ray.direction.toArray();
    asmDrag.frame.ask();
  });

  function followDrag() {
    const drag = asmDrag;
    if (!drag?.at || !ctx.assemblyState) return;
    if (drag.held === undefined) {
      drag.held = heldDrag(drag.comp, drag.from.toArray());
    }
    if (drag.held) {
      drag.held.to(drag.at.toArray(), drag.sight);
      showMoves(drag.held.moved());
    } else {
      showMoves(freeMove(drag.comp, drag.at.clone().sub(drag.from).toArray()));
    }
  }

  renderer.domElement.addEventListener("pointerup", () => {
    const drag = asmDrag;
    drag?.frame.flush();
    asmDrag = null;
    if (!drag?.moved || !drag.at) return;
    if (drag.held) {
      dropHeld(drag.comp, drag.held);
      return;
    }
    const d = drag.at.clone().sub(drag.from);
    const [x, y, z] = drag.comp.position;
    const [yaw, pitch, roll] = drag.comp.rotation;
    refreshAssembly(call("move_component", {
      component: drag.comp.name,
      x: x + d.x, y: y + d.y, z: z + d.z, yaw, pitch, roll,
    }));
  });

  /** Composant et face sous le pointeur, ou null. */
  function componentFaceAt(event) {
    setPointerFromEvent(event);
    raycaster.setFromCamera(pointer, camera);
    const hit = raycaster.intersectObjects(ctx.asmGroup?.children ?? [], false)[0];
    if (!hit) return null;
    const at = hit.faceIndex * 3;
    const group = (hit.object.userData.groups ?? []).find(
      (g) => at >= g.start && at < g.start + g.count);
    return { hit, component: hit.object.userData.component,
             face: group ? group.faceId : null };
  }

  // Contrainte rapide : Alt+glisser une face d'un composant sur une face
  // d'un autre. Deux cylindres se centrent, le reste se plaque.
  let asmMate = null;
  renderer.domElement.addEventListener("pointerdown", (event) => {
    if (!ctx.assemblyState || event.button !== 0 || !event.altKey
        || panel.active) return;
    const from = componentFaceAt(event);
    if (!from || from.face == null) return;
    asmMate = from;
    renderer.domElement.style.cursor = "copy";
    say(t("Contrainte rapide : lâchez sur une face d'un autre composant"));
  });
  renderer.domElement.addEventListener("pointerup", (event) => {
    if (!asmMate || event.button !== 0) return;
    const from = asmMate;
    asmMate = null;
    renderer.domElement.style.cursor = "";
    const to = componentFaceAt(event);
    if (!to || to.face == null || to.component === from.component) {
      say(t("Contrainte rapide : lâchez sur une face d'un autre composant"), true);
      return;
    }
    refreshAssembly(call("add_joint", {
      component1: from.component, component2: to.component,
      sub1: `Face${from.face + 1}`, sub2: `Face${to.face + 1}`, type: "auto",
    }));
  });

  // Tourner un composant libre : glisser au bouton droit. Horizontal :
  // autour de Z ; vertical : autour de l'horizontale de l'écran. Le
  // centre de rotation est le milieu du composant.
  let asmTurn = null;
  renderer.domElement.addEventListener("pointerdown", (event) => {
    if (!ctx.assemblyState || event.button !== 2 || panel.active) return;
    const at = componentFaceAt(event);
    const comp = at && ctx.assemblyState.components.find(
      (c) => c.name === at.component);
    if (!comp || comp.grounded) return;
    const box = new THREE.Box3().setFromObject(at.hit.object);
    asmTurn = { comp, held: undefined, frame: perFrame(followTurn),
                center: box.getCenter(new THREE.Vector3()),
                start: { x: event.clientX, y: event.clientY },
                turn: new THREE.Quaternion(), moved: false };
  });
  renderer.domElement.addEventListener("pointermove", (event) => {
    if (!asmTurn) return;
    const dx = event.clientX - asmTurn.start.x;
    const dy = event.clientY - asmTurn.start.y;
    if (Math.hypot(dx, dy) > 5) asmTurn.moved = true;
    if (!asmTurn.moved) return;
    const right = new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion);
    asmTurn.turn = new THREE.Quaternion()
      .setFromAxisAngle(right, dy * 0.01)
      .multiply(new THREE.Quaternion().setFromAxisAngle(
        new THREE.Vector3(0, 0, 1), dx * 0.01));
    asmTurn.frame.ask();
  });

  function followTurn() {
    if (!asmTurn || !ctx.assemblyState) return;
    const { comp, center: c, turn } = asmTurn;
    if (asmTurn.held === undefined) {
      asmTurn.held = heldDrag(comp, c.toArray());
    }
    if (asmTurn.held) {
      asmTurn.held.turn(turn.toArray());
      showMoves(asmTurn.held.moved());
      return;
    }
    showMoves([{ component: comp.name, spin: turn.toArray(),
      shift: c.clone().sub(c.clone().applyQuaternion(turn)).toArray() }]);
  }
  window.addEventListener("pointerup", (event) => {
    if (!asmTurn || event.button !== 2) return;
    const turn = asmTurn;
    turn.frame.flush();
    asmTurn = null;
    if (!turn.moved) return;
    if (turn.held) {
      dropHeld(turn.comp, turn.held);
      return;
    }
    const [yaw, pitch, roll] = turn.comp.rotation;
    const deg = Math.PI / 180;
    // Rotation du moteur : lacet (Z), tangage (Y), roulis (X).
    const before = new THREE.Quaternion().setFromEuler(
      new THREE.Euler(roll * deg, pitch * deg, yaw * deg, "ZYX"));
    const after = turn.turn.clone().multiply(before);
    const euler = new THREE.Euler().setFromQuaternion(after, "ZYX");
    const base = new THREE.Vector3(...turn.comp.position);
    const c = turn.center;
    const moved = c.clone().add(base.sub(c).applyQuaternion(turn.turn));
    refreshAssembly(call("move_component", {
      component: turn.comp.name, x: moved.x, y: moved.y, z: moved.z,
      yaw: euler.z / deg, pitch: euler.y / deg, roll: euler.x / deg,
    }));
  });

  // Clic droit sans glisser sur un composant : son menu, celui de l'arbre.
  let asmPress = null;
  renderer.domElement.addEventListener("pointerdown", (event) => {
    asmPress = ctx.assemblyState && event.button === 2 && !panel.active
      ? { x: event.clientX, y: event.clientY } : null;
  });
  renderer.domElement.addEventListener("pointerup", (event) => {
    const press = asmPress;
    asmPress = null;
    if (!press || event.button !== 2 || Math.hypot(
      event.clientX - press.x, event.clientY - press.y) > 5) return;
    const at = componentFaceAt(event);
    const comp = at && ctx.assemblyState?.components.find(
      (c) => c.name === at.component);
    if (!comp) return;
    selectComponent(comp.name);
    openMenu(event, comp);
  });

  document.getElementById("btn-move").addEventListener("click", openMovePanel);

  document.getElementById("btn-joint").addEventListener("click", () => {
    if (!ctx.assemblyState) {
      say("Créez d'abord un assemblage", true);
      return;
    }
    if (ctx.assemblyState.components.length < 2) {
      say("Contrainte : insérez au moins deux composants", true);
      return;
    }
    openJointPanel();
  });

  /** Rouvre le panneau d'une contrainte posée, rempli de ce qu'elle a pris. */
  async function editJoint(joint) {
    try {
      openJointPanel(await call("joint_params", { joint: joint.name }));
    } catch (error) {
      say(error.message, true);
    }
  }

  /** Panneau de contrainte ; `joint` (``joint_params``) : on la modifie. */
  function openJointPanel(joint = null) {
    const [a, b] = [1, 2].map((n) => joint && elementPick(
      ctx.assemblyState?.components, joint[`component${n}`], joint[`sub${n}`]));
    const limit = (value) => (value == null ? "" : String(value));
    const build = (v) => {
      if (jointProblem(v)) return null;
      const params = {
        component1: v.a.component, component2: v.b.component,
        sub1: `Face${v.a.face + 1}`, sub2: `Face${v.b.face + 1}`,
        type: v.type,
      };
      if (v.flip) params.flip = true;
      if (v.type === "angle") params.angle = num(v.angle);
      if (v.type === "distance" || MECHANICAL.includes(v.type)) {
        // De l'autre côté de la face : une distance négative.
        const side = v.type === "distance" && v.side ? -1 : 1;
        params.distance = num(v.distance) * side;
        if (["engrenages", "courroie"].includes(v.type)) {
          params.distance2 = num(v.distance2);
        }
      }
      // Limites optionnelles : champ vide = pas de limite. Celles d'un
      // autre type, cachées, ne partent pas.
      const limits = [
        ...(["pivot", "cylindrique"].includes(v.type)
          ? [["angleMin", "angle_min"], ["angleMax", "angle_max"]] : []),
        ...(["glissiere", "cylindrique"].includes(v.type)
          ? [["lengthMin", "length_min"], ["lengthMax", "length_max"]] : [])];
      for (const [key, param] of limits) {
        const raw = String(v[key] ?? "").trim();
        if (raw) {
          const parsed = num(raw);
          if (parsed !== null) params[param] = parsed;
        }
      }
      return params;
    };
    panel.open({
      icon: "mate",
      title: joint ? t("Modifier — {c}", { c: joint.label })
        : t("Contrainte d'assemblage"),
      groups: [
        { label: t("Type de contrainte"),
          rows: [
            // Standard d'abord (les gestes courants), puis les liaisons
            // cinématiques et mécaniques.
            { type: "select", key: "type",
              value: joint?.type ?? "coincidente",
              options: [["coincidente", "Coïncidente"],
                        ["concentrique", "Concentrique"],
                        ["parallele", "Parallèle"],
                        ["perpendiculaire", "Perpendiculaire"],
                        ["tangente", "Tangente"],
                        ["distance", "Distance"], ["angle", "Angle"],
                        ["verrouillage", "Verrouillage"],
                        ["pivot", "Pivot"],
                        ["cylindrique", "Cylindrique"],
                        ["glissiere", "Glissière"], ["rotule", "Rotule"],
                        ["engrenages", "Engrenages"],
                        ["cremaillere", "Crémaillère-pignon"],
                        ["vis", "Vis"], ["courroie", "Courroie"]] },
            { type: "number", key: "angle", label: t("Angle"),
              value: joint?.type === "angle" ? joint.angle : 90,
              unit: "°", showIf: (v) => v.type === "angle" },
            { type: "check", key: "flip", label: joint
                ? t("Retourner l'alignement") : t("Opposé (retourner l'alignement)"),
              value: false,
              showIf: (v) => ["coincidente", "concentrique", "parallele",
                "distance", "tangente", "pivot", "cylindrique",
                "glissiere"].includes(v.type) },
            // Une seule valeur, nommée selon la contrainte.
            ...[["Distance", ["distance"]],
                ["Rayon 1", ["engrenages", "courroie"]],
                ["Rayon primitif", ["cremaillere"]],
                ["Pas", ["vis"]]].map(([label, types]) => (
              { type: "number", key: "distance", label: t(label),
                value: Math.abs(joint?.distance ?? 0) || (joint?.type === "distance" ? 0 : 10),
                unit: "mm", min: 0, showIf: (v) => types.includes(v.type) })),
            { type: "check", key: "side", label: t("Autre côté"),
              value: joint?.type === "distance" && joint.distance < 0,
              showIf: (v) => v.type === "distance" },
            { type: "number", key: "distance2", label: t("Rayon 2"),
              value: joint?.distance2 || 10,
              unit: "mm", min: 0,
              showIf: (v) => ["engrenages", "courroie"].includes(v.type) },
            { type: "note",
              text: "Mécaniques : posez d'abord les pivots des deux " +
                    "composants, la contrainte couple ensuite leurs " +
                    "mouvements.",
              showIf: (v) => MECHANICAL.includes(v.type) },
            { type: "text", key: "angleMin",
              value: limit(joint?.angle_min), label: t("Angle min"), unit: "°",
              placeholder: t("aucune limite"),
              showIf: (v) => ["pivot", "cylindrique"].includes(v.type) },
            { type: "text", key: "angleMax",
              value: limit(joint?.angle_max), label: t("Angle max"), unit: "°",
              placeholder: t("aucune limite"),
              showIf: (v) => ["pivot", "cylindrique"].includes(v.type) },
            { type: "text", key: "lengthMin",
              value: limit(joint?.length_min), label: t("Longueur min"),
              unit: "mm", placeholder: t("aucune limite"),
              showIf: (v) => ["glissiere", "cylindrique"].includes(v.type) },
            { type: "text", key: "lengthMax",
              value: limit(joint?.length_max), label: t("Longueur max"),
              unit: "mm", placeholder: t("aucune limite"),
              showIf: (v) => ["glissiere", "cylindrique"].includes(v.type) },
          ] },
        { label: t("Élément 1"),
          rows: [{ type: "selection", key: "a", accepts: ["asmface"],
                   value: a,
                   hint: t("Cliquez une face du premier composant") }] },
        { label: t("Élément 2"),
          rows: [{ type: "selection", key: "b", accepts: ["asmface"],
                   value: b,
                   hint: t("Puis une face du second composant") }] },
      ],
      note: t("Le solveur natif repositionne les composants — le premier " +
            "inséré est fixé."),
      hint: (v) => {
        const problem = jointProblem(v);
        return problem && (!v.a || !v.b)
          ? { text: problem, tone: "guide" } : problem;
      },
      onChange: (v) => showPicks([v.a, v.b]),
      onClose: endPicks,
      onApply: (v) => {
        const params = build(v);
        const sent = joint
          ? call("edit_joint", { joint: joint.joint, ...params })
          : call("add_joint", params);
        // Refusée par le moteur : le panneau revient avec la saisie, le
        // message reste dans la barre d'état.
        sent.catch(() => {
          if (panel.active) return;
          openJointPanel(joint);
          panel.restore(v);
        });
        refreshAssembly(sent);
      },
    });
    startPicks(joint ? [a, b] : []);
  }

  document.getElementById("btn-solve").addEventListener("click", () => {
    if (!ctx.assemblyState) {
      say("Créez d'abord un assemblage", true);
      return;
    }
    refreshAssembly(call("solve_assembly"));
  });

  const { editPattern } = installAssemblyPattern(ctx, {
    refreshAssembly, startPicks, showPicks, endPicks, showCopies,
    selected: () => ctx.assemblyState?.components.find(
      (c) => c.name === selectedComponent),
  });

  document.getElementById("btn-interf").addEventListener("click", async () => {
    if (!ctx.assemblyState) {
      say("Créez d'abord un assemblage", true);
      return;
    }
    try {
      const result = await call("check_interference");
      if (!result.interferences.length) {
        say("Aucune interférence entre les composants ✓");
        return;
      }
      panel.open({
        icon: "interference",
        title: t("Interférences"),
        groups: [{
          label: t("{n} interférence(s)", { n: result.interferences.length }),
          rows: [{ type: "list",
            items: result.interferences.map((p) => ({
              label: `${p.a} ↔ ${p.b} : ` +
                `${(p.volume_mm3 / 1000).toFixed(3)} cm³`,
            })) }],
        }],
        note: t("Volume commun réel (booléen OCCT) — à résoudre avant " +
              "impression."),
        onApply: () => {},
      });
    } catch (error) {
      say(error.message, true);
    }
  });

  // ---------- vue éclatée (visuelle) ----------

  let explodeFactor = 0;
  let explodeTarget = 0;

  function applyExplode() {
    if (!ctx.asmGroup) return;
    for (const mesh of ctx.asmGroup.children) {
      const dir = mesh.userData.explodeDir;
      if (dir) mesh.position.copy(dir).multiplyScalar(explodeFactor);
    }
  }

  function computeExplodeDirs() {
    if (!ctx.asmGroup || !ctx.asmGroup.children.length) return;
    const centers = ctx.asmGroup.children.map((mesh) => {
      mesh.geometry.computeBoundingSphere();
      return mesh.geometry.boundingSphere.center.clone();
    });
    const global = centers.reduce((a, c) => a.add(c),
      new THREE.Vector3()).divideScalar(centers.length);
    ctx.asmGroup.children.forEach((mesh, i) => {
      const dir = centers[i].clone().sub(global);
      if (dir.length() < 1e-6) dir.set(0, 0, 1); // composants superposés
      mesh.userData.explodeDir = dir.multiplyScalar(0.9);
    });
    applyExplode();
  }

  document.getElementById("btn-explode").addEventListener("click", () => {
    if (!ctx.assemblyState) {
      say("Créez d'abord un assemblage", true);
      return;
    }
    explodeTarget = explodeTarget ? 0 : 1;
    say(explodeTarget
      ? "Vue éclatée — purement visuelle, re-cliquez pour rassembler"
      : "Vue rassemblée.");
  });


  function tickExplode() {
    if (explodeFactor === explodeTarget) return;
    explodeFactor = explodeStep(explodeFactor, explodeTarget);
    applyExplode();
  }

  return {
    refreshAny, refreshAssembly, showAssemblyMeshes, renderAssemblyTree,
    selectComponent, clearAssemblyView, tickExplode, editJoint,
    editPattern,
    get picking() { return !!picks; },
    get edgeLines() { return edgeLines; },
  };
}
