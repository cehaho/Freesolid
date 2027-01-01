// Zones d'une esquisse à extruder : les régions entre des traits qui se
// croisent. Tant qu'un panneau a une case de zones, elles se posent sur
// l'esquisse : un clic en prend une, un second la rend.
//
// Les zones (triangles et contours) viennent du moteur : `sketch_zones`
// (engine/sketchzones.py).

import { t } from "./i18n.js";

/** Une zone, telle que la case du panneau la garde. */
export function zoneItem(index) {
  return { kind: "zone", name: `zone:${index}`, index,
           label: t("Zone {n}", { n: index + 1 }) };
}

/** Le groupe « Zones d'esquisse » d'un panneau. `sketch` : son esquisse ;
 *  `used` : les numéros des zones déjà prises (null : toute l'esquisse). */
export function zoneGroup(sketch, used = null) {
  return { label: "Zones d'esquisse",
           // Une paroi mince prend toute l'esquisse.
           showIf: (v) => !v.thin || zonesOf(v).length > 0,
           rows: [{ type: "selection", key: "zones", accepts: ["zone"],
                    multiple: true, optional: true, sketch,
                    hint: "Cliquez une zone dans la vue — vide : toute "
                      + "l'esquisse",
                    value: { kind: "zone",
                             items: (used ?? []).map(zoneItem) } }] };
}

/** Les numéros des zones choisies, dans l'ordre. */
export function zonesOf(v) {
  return (v.zones?.items ?? []).map((item) => item.index)
    .sort((a, b) => a - b);
}

/** Pourquoi les zones choisies ne vont pas, sinon null. `open` : un
 *  contour pris croise les autres ou ne se ferme pas. */
export function zoneProblem(v, open) {
  const chosen = zonesOf(v).length > 0;
  if (v.thin && chosen) {
    return "Une paroi mince prend toute l'esquisse : retirez les zones";
  }
  if (open && !v.thin && !chosen) {
    return { text: t("Les traits se croisent ou ne se ferment pas : cliquez "
      + "une zone dans la vue, ou cochez une paroi mince"), tone: "guide" };
  }
  return null;
}

/** Les zones d'une réédition, null si elles n'ont pas changé. */
export function changedZones(v, used) {
  const chosen = zonesOf(v);
  const before = [...(used ?? [])].sort((a, b) => a - b);
  // `used` vide : une zone perdue ; n'en choisir aucune ne la retrouve pas.
  return chosen.length === before.length
    && chosen.every((index, i) => index === before[i]) ? null : chosen;
}

export function installSketchZones(ctx) {
  const { THREE, scene, camera, renderer, panel, call } = ctx;
  const canvas = renderer.domElement;
  const ray = new THREE.Raycaster();
  let sketch = null;       // l'esquisse montrée
  let meshes = [];         // un maillage par zone, son contour dedans
  let chosen = new Set();  // numéros choisis
  let over = null;         // maillage survolé
  let takes = false;       // la case prend les clics

  function paint() {
    const accent = ctx.sceneTheme.accent ?? 0x3d8bfd;
    for (const mesh of meshes) {
      const picked = chosen.has(mesh.userData.index);
      mesh.material.color.set(accent);
      mesh.material.opacity = (picked ? 0.5 : 0.1)
        + (mesh === over ? 0.15 : 0);
      for (const line of mesh.children) line.material.color.set(accent);
    }
  }

  function erase() {
    for (const mesh of meshes) {
      mesh.removeFromParent();
      for (const part of [mesh, ...mesh.children]) {
        part.geometry.dispose();
        part.material.dispose();
      }
    }
    meshes = [];
    if (over) canvas.style.cursor = "";
    over = null;
  }

  function draw(zones) {
    erase();
    for (const zone of zones) {
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute("position", new THREE.Float32BufferAttribute(
        zone.points.flat(), 3));
      geometry.setIndex(zone.triangles.flat());
      const mesh = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
        side: THREE.DoubleSide, transparent: true, depthTest: false,
        depthWrite: false }));
      mesh.userData.index = zone.index;
      mesh.renderOrder = 43;
      for (const wire of zone.outline) {
        const line = new THREE.Line(
          new THREE.BufferGeometry().setFromPoints(
            wire.map((point) => new THREE.Vector3(...point))),
          new THREE.LineBasicMaterial({ depthTest: false,
                                        transparent: true }));
        line.renderOrder = 44;
        mesh.add(line);
      }
      meshes.push(mesh);
      scene.add(mesh);
    }
    paint();
  }

  /** La zone sous le pointeur, null hors d'elles. */
  function hit(event) {
    if (!takes || !meshes.length || event.target !== canvas) return null;
    const rect = canvas.getBoundingClientRect();
    ray.setFromCamera(new THREE.Vector2(
      ((event.clientX - rect.left) / rect.width) * 2 - 1,
      1 - ((event.clientY - rect.top) / rect.height) * 2), camera);
    return ray.intersectObjects(meshes, false)[0]?.object ?? null;
  }

  // Avant la sélection et la navigation ; la flèche de profondeur et les
  // points d'occurrence passent avant.
  window.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    const mesh = hit(event);
    if (!mesh) return;
    event.stopImmediatePropagation();
    event.preventDefault();
    panel.notifyPick("zone", zoneItem(mesh.userData.index));
  }, true);

  window.addEventListener("pointermove", (event) => {
    if (!meshes.length || event.buttons) return;
    const next = hit(event);
    if (next) {
      event.stopImmediatePropagation();
      canvas.style.cursor = "pointer";
    }
    if (next === over) return;
    if (!next) canvas.style.cursor = "";
    over = next;
    paint();
  }, true);

  return {
    /** Suit le panneau : sa case de zones (`{ sketch, focused }`), ou
     *  null, et ce que tiennent ses cases. */
    sync(row, items = []) {
      chosen = new Set(items.filter((item) => item.kind === "zone")
        .map((item) => item.index));
      takes = !!row?.focused;
      const wanted = row?.sketch ?? null;
      if (wanted === sketch) {
        paint();
        return;
      }
      sketch = wanted;
      erase();
      if (!wanted) return;
      call("sketch_zones", { sketch: wanted }).then(({ zones }) => {
        if (sketch === wanted) draw(zones);
      }).catch(() => {});
    },
    /** Pour le smoke : les zones montrées et un point dedans. */
    shown: () => meshes.map((mesh) => {
      const at = mesh.geometry.getAttribute("position");
      const index = mesh.geometry.getIndex();
      const corner = [0, 1, 2].map((i) => new THREE.Vector3()
        .fromBufferAttribute(at, index.getX(i)));
      return { index: mesh.userData.index,
               chosen: chosen.has(mesh.userData.index),
               at: corner[0].add(corner[1]).add(corner[2])
                 .divideScalar(3).toArray() };
    }),
  };
}
