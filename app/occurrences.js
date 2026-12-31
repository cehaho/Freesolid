// Occurrences à sauter d'une répétition : comme dans les modeleurs
// courants, un point sur chaque occurrence de l'aperçu. Un clic la saute,
// un second la remet. L'original n'a pas de point : il ne se saute pas.
//
// Les rangs ([i, j], l'original en [0, 0]) et les points viennent du moteur
// (`occurrences` de l'aperçu, engine/skipinstances.py).

import { ndcToScreen } from "./screen.js";
import { t } from "./i18n.js";

/** Portée d'un clic autour d'un point, et taille des points (pixels). */
const REACH = 11;
const SIZE = 17;

/** Une occurrence, telle que la zone du panneau la garde. Les rangs se
 *  lisent à partir de 1, l'original en (1, 1) ; un seul sans deuxième
 *  direction (`two`). */
export function occurrenceItem([i, j = 0], two = false) {
  return { kind: "occurrence", name: `${i},${j}`, at: [i, j],
           label: t("Occurrence {n}",
             { n: two || j ? `(${i + 1}, ${j + 1})` : i + 1 }) };
}

/** Index du point le plus proche de (x, y), à `reach` pixels au plus ; -1
 *  sinon. `points` : `{ x, y }` à l'écran, null hors de la vue. */
export function nearestPoint(points, x, y, reach = REACH) {
  let best = -1;
  let least = reach;
  points.forEach((point, index) => {
    if (!point) return;
    const distance = Math.hypot(point.x - x, point.y - y);
    if (distance <= least) {
      least = distance;
      best = index;
    }
  });
  return best;
}

export function installOccurrences(ctx) {
  const { THREE, scene, camera, renderer, panel } = ctx;
  const canvas = renderer.domElement;
  let shown = [];          // [{ at, point }]
  let skipped = new Set(); // « i,j »
  let markers = [];        // THREE.Points
  let pointing = false;

  /** Pastille pleine (occurrence faite) ou vide et barrée (sautée). */
  function dot(skip) {
    const size = 64;
    const image = document.createElement("canvas");
    image.width = image.height = size;
    const pen = image.getContext("2d");
    const accent = new THREE.Color(ctx.sceneTheme.accent ?? 0x3d8bfd);
    pen.beginPath();
    pen.arc(size / 2, size / 2, size / 2 - 7, 0, 2 * Math.PI);
    pen.fillStyle = skip ? "#ffffff" : `#${accent.getHexString()}`;
    pen.fill();
    pen.lineWidth = 8;
    pen.strokeStyle = skip ? "#6b7280" : "#ffffff";
    pen.stroke();
    if (skip) {
      pen.beginPath();
      pen.moveTo(21, 21);
      pen.lineTo(43, 43);
      pen.moveTo(43, 21);
      pen.lineTo(21, 43);
      pen.stroke();
    }
    return new THREE.CanvasTexture(image);
  }

  function erase() {
    for (const marker of markers) {
      marker.removeFromParent();
      marker.geometry.dispose();
      marker.material.map.dispose();
      marker.material.dispose();
    }
    markers = [];
    if (pointing) canvas.style.cursor = "";
    pointing = false;
  }

  function draw() {
    erase();
    for (const skip of [false, true]) {
      const points = shown.filter(
        ({ at }) => skipped.has(at.join(",")) === skip);
      if (!points.length) continue;
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute("position", new THREE.Float32BufferAttribute(
        points.flatMap(({ point }) => point), 3));
      const marker = new THREE.Points(geometry, new THREE.PointsMaterial({
        map: dot(skip), size: SIZE, sizeAttenuation: false, transparent: true,
        depthTest: false }));
      marker.renderOrder = 45;
      markers.push(marker);
      scene.add(marker);
    }
  }

  /** Où sont les points à l'écran ; null hors de la vue. */
  function screen() {
    const rect = canvas.getBoundingClientRect();
    const at = new THREE.Vector3();
    return shown.map(({ point }) => {
      at.set(...point).project(camera);
      return Math.abs(at.z) > 1 ? null : ndcToScreen(at.x, at.y, rect);
    });
  }

  function hit(event) {
    if (!shown.length || event.target !== canvas) return -1;
    return nearestPoint(screen(), event.clientX, event.clientY);
  }

  // Avant la sélection, la navigation et la flèche de direction.
  window.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    const index = hit(event);
    if (index < 0) return;
    event.stopImmediatePropagation();
    event.preventDefault();
    const two = shown.some(({ at }) => at[1] !== 0);
    panel.notifyPick("occurrence", occurrenceItem(shown[index].at, two));
  }, true);

  window.addEventListener("pointermove", (event) => {
    if (!shown.length) return;
    const over = hit(event) >= 0;
    if (over) {
      event.stopImmediatePropagation();
      canvas.style.cursor = "pointer";
    } else if (pointing) canvas.style.cursor = "";
    pointing = over;
  }, true);

  return {
    /** Les occurrences de l'aperçu montré ; aucune : les points partent. */
    show(occurrences) {
      if (!occurrences?.length && !shown.length) return;
      shown = occurrences ?? [];
      draw();
    },
    /** Ce que tiennent les zones du panneau. */
    setPicks(items) {
      const next = new Set(items.filter((item) => item.kind === "occurrence")
        .map((item) => item.name));
      if (next.size === skipped.size
          && [...next].every((name) => skipped.has(name))) return;
      skipped = next;
      if (shown.length) draw();
    },
    /** Pour le smoke : `{ x, y, skipped }` de chaque point. */
    screen: () => screen().map((point, i) => ({ ...point,
      skipped: skipped.has(shown[i].at.join(",")) })),
  };
}
