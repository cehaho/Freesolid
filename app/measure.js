// Évaluer (propriétés de masse) et Mesurer (cotes d'un élément, ou de deux
// et de ce qui les sépare), dans une boîte posée sur la vue.
// `measuring` reste dans main.js : le survol, le cadre de sélection et
// le menu le lisent. Ici on le met à jour via ctx.

import { t } from "./i18n.js";
import { fmtLocal, num } from "./num.js";

/** Élément visé par Mesurer : la face ou l'arête survolée d'un autre corps,
 *  l'arête survolée, sinon la face, sinon rien. */
export function measurePick(hoveredEdgeGroup, edgeGroups, hoveredGroup,
                            meshGroups, other = null) {
  if (other) {
    const edge = other.edge !== undefined;
    return { kind: edge ? "edge" : "face", id: edge ? other.edge : other.face,
             body: other.name, bodyLabel: other.label };
  }
  if (hoveredEdgeGroup >= 0) {
    return { kind: "edge", id: edgeGroups[hoveredEdgeGroup].edgeId };
  }
  if (hoveredGroup >= 0) {
    return { kind: "face", id: meshGroups[hoveredGroup].faceId };
  }
  return null;
}

/** Clé d'un élément mesuré, pour le teinter dans la vue. */
export function measureKey(kind, id, body = null) {
  return `${kind}:${body ?? ""}:${id}`;
}

/** Les éléments mesurés après un clic : le second s'ajoute, le troisième
 *  recommence, un clic sur un élément déjà pris le retire. */
export function nextPicks(picks, pick) {
  const key = (p) => measureKey(p.kind, p.id, p.body);
  const rest = picks.filter((p) => key(p) !== key(pick));
  if (rest.length < picks.length) return rest;
  return picks.length >= 2 ? [pick] : [...picks, pick];
}

/** Ce qui est déjà choisi dans la vue quand Mesurer s'ouvre : une ou deux
 *  arêtes, ou la face. */
export function firstPicks(selectedEdges, selectedFaceId) {
  const edges = [...(selectedEdges ?? [])];
  if (edges.length) {
    return edges.length > 2 ? [] : edges.map((id) => ({ kind: "edge", id }));
  }
  return selectedFaceId === null || selectedFaceId === undefined
    ? [] : [{ kind: "face", id: selectedFaceId }];
}

const mm = (v) => `${fmtLocal(v, 3)} mm`;
const deg = (v) => `${fmtLocal(v, 2)}°`;
const point = (p) => `${p.map((v) => fmtLocal(v, 3)).join(" ; ")} mm`;

function elementRows(e) {
  const rows = [];
  const add = (label, value) => rows.push({ label: t(label), value });
  if (e.shape === "torus") {
    add("Rayon", mm(e.radius));
    add("Grand rayon", mm(e.major_radius));
  } else if (e.radius !== undefined) {
    add("Diamètre", mm(2 * e.radius));
    add("Rayon", mm(e.radius));
  }
  if (e.cone_angle !== undefined) add("Angle du cône", deg(e.cone_angle));
  if (e.sweep !== undefined) add("Angle de l'arc", deg(e.sweep));
  if (e.length !== undefined) add("Longueur", mm(e.length));
  if (e.area !== undefined) add("Aire", `${fmtLocal(e.area, 2)} mm²`);
  if (e.center) add("Centre", point(e.center));
  return rows;
}

function betweenRows(r) {
  const rows = [];
  const add = (label, value) => rows.push({ label: t(label), value });
  if (r.axis_distance !== undefined) {
    add(r.centers === 2 ? "Entraxe" : "Depuis l'axe", mm(r.axis_distance));
  }
  add("Distance la plus courte", mm(r.distance));
  // Deux faces parallèles décalées : l'écart droit n'est pas la distance.
  if (r.normal_distance !== undefined
      && Math.abs(r.normal_distance - r.distance) > 5e-4) {
    add("Écart perpendiculaire", mm(r.normal_distance));
  }
  if (r.angle !== undefined) {
    const right = Math.abs(r.angle - 90) < 5e-3;
    add("Angle", r.angle < 5e-3 ? t("parallèles")
      : right ? deg(90)
        : t("{a} (ou {b})", { a: deg(r.angle), b: deg(180 - r.angle) }));
  }
  return rows;
}

/** La réponse du moteur en blocs à afficher : ce qui sépare les deux
 *  éléments d'abord, puis les cotes de chacun. */
export function measureGroups(result, picks) {
  const title = (pick) => {
    const name = t(pick.kind === "edge" ? "Arête {n}" : "Face {n}",
      { n: pick.id });
    return pick.bodyLabel ? `${pick.bodyLabel} · ${name}` : name;
  };
  const groups = [{ title: title(picks[0]), rows: elementRows(result.a) }];
  if (result.b) {
    groups.unshift({ title: t("Entre les deux"), rows: betweenRows(result) });
    groups.push({ title: title(picks[1]), rows: elementRows(result.b) });
  }
  return groups;
}

/** Branche Évaluer et Mesurer. `onMeasurePointerUp` consomme le clic
 *  quand la mesure est en cours. */
export function installMeasure(ctx) {
  const { call, say, panel } = ctx;
  // Densité saisie dans Évaluer ; null : celle de la matière du corps
  // (sinon le PLA, le défaut d'un atelier d'impression 3D).
  let lastDensity = null;

  async function openEvaluatePanel() {
    let props;
    try {
      props = await call("mass_properties",
        lastDensity == null ? {} : { density: lastDensity });
    } catch (error) {
      say(error.message, true);
      return;
    }
    const fixed = (v, n = 1) => fmtLocal(v, n);
    // La densité garde ses décimales (1,24 ; 7,85), séparateur régional.
    const density = fmtLocal(props.density,
      Math.min(3, (String(props.density).split(".")[1] || "").length));
    panel.open({
      icon: "view-measurement",
      title: t("Évaluer"),
      groups: [
        { label: t("Propriétés de masse"),
          rows: [{ type: "list", items: [
            { label: t("Volume : {v} cm³",
              { v: fixed(props.volume_mm3 / 1000, 2) }) },
            { label: props.material && lastDensity == null
              ? t("Masse : {m} g ({n}, {d} g/cm³)", { m: fixed(props.mass_g),
                n: props.material, d: density })
              : t("Masse : {m} g (à {d} g/cm³)",
                { m: fixed(props.mass_g), d: density }) },
            { label: t("Surface : {s} cm²", { s: fixed(props.area_mm2 / 100) }) },
            { label: t("Centre de gravité : ")
                     + props.center_of_mass.map((v) => fixed(v)).join(" ; ") },
            { label: t("Encombrement : ")
                     + props.bounding_box.map((v) => fixed(v)).join(" × ")
                     + " mm" },
          ] }] },
        { label: t("Matière"),
          rows: [{ type: "number", key: "density", label: t("Densité"),
                   value: props.density, unit: "g/cm³", min: 0.001 }] },
      ],
      note: t("PLA ≈ 1,24 · PETG ≈ 1,27 · ABS ≈ 1,04 · Alu ≈ 2,70 · " +
            "Acier ≈ 7,85 — OK recalcule avec la densité saisie"),
      onApply: (v) => {
        const density = num(v.density);
        if (density > 0) {
          lastDensity = density === props.density ? lastDensity : density;
          openEvaluatePanel();
        }
      },
    });
  }

  document.getElementById("btn-evaluate")
    .addEventListener("click", openEvaluatePanel);

  const box = document.getElementById("measure-box");
  const body = document.getElementById("measure-body");
  let picks = [];
  let asked = 0; // une réponse en retard ne remplace pas la mesure en cours

  function paint() {
    ctx.measuredKeys = new Set(
      picks.map((p) => measureKey(p.kind, p.id, p.body)));
    ctx.repaintGroups();
    ctx.repaintEdges();
    ctx.repaintOtherBodies();
  }

  function line(className, text) {
    const node = document.createElement("div");
    node.className = className;
    node.textContent = text;
    return node;
  }

  function showGroups(groups, hint) {
    body.replaceChildren(...groups.flatMap(({ title, rows }) => [
      line("measure-title", title),
      ...rows.map(({ label, value }) => {
        const row = line("measure-row", "");
        row.append(line("measure-label", label), line("measure-value", value));
        return row;
      }),
    ]), ...(hint ? [line("measure-hint", hint)] : []));
  }

  async function update() {
    paint();
    const token = ++asked;
    if (!picks.length) {
      showGroups([], t("Cliquez une face ou une arête."));
      return;
    }
    const [a, b] = picks;
    const shown = picks;
    try {
      const result = await call("measure", {
        a_kind: a.kind, a_id: a.id, ...(a.body ? { a_body: a.body } : {}),
        ...(b ? { b_kind: b.kind, b_id: b.id,
                  ...(b.body ? { b_body: b.body } : {}) } : {}),
      });
      if (token !== asked) return;
      showGroups(measureGroups(result, shown), b
        ? t("Un nouveau clic recommence une mesure.")
        : t("Cliquez un second élément : distance, angle, entraxe."));
    } catch (error) {
      if (token !== asked) return;
      picks = [];
      update();
      say(error.message, true);
    }
  }

  function stopMeasure() {
    if (!ctx.measuring) return;
    ctx.measuring = false;
    picks = [];
    asked += 1;
    box.hidden = true;
    paint();
  }

  /** La pièce a changé : les numéros d'avant ne désignent plus rien. */
  function resetMeasure() {
    if (!ctx.measuring || !picks.length) return;
    picks = [];
    update();
  }

  document.getElementById("btn-measure").addEventListener("click", () => {
    if (ctx.measuring) {
      stopMeasure();
      return;
    }
    if (!ctx.lastTree) {
      say("Mesurer : ouvrez d'abord une pièce", true);
      return;
    }
    // Une commande ouverte garde ses choix : la mesure part de zéro.
    if (!panel.active) {
      picks = firstPicks(ctx.selectedEdges, ctx.selectedFaceId);
      ctx.selectedEdges = new Set();
      ctx.selectedFaceId = null;
    }
    ctx.hideContextToolbar?.();
    ctx.measuring = true;
    box.hidden = false;
    update();
  });
  document.getElementById("measure-close")
    .addEventListener("click", stopMeasure);

  function onMeasurePointerUp() {
    if (!ctx.measuring) return false;
    const pick = measurePick(ctx.hoveredEdgeGroup, ctx.edgeGroups,
      ctx.hoveredGroup, ctx.meshGroups, ctx.hoveredOther);
    if (!pick) return true;
    picks = nextPicks(picks, pick);
    update();
    return true;
  }

  return { onMeasurePointerUp, stopMeasure, resetMeasure };
}
