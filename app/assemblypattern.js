// Répéter un composant d'assemblage : panneau, choix de l'axe, réédition.
// Le moteur (engine/componentpattern.py) garde la définition et fait suivre
// les copies.

import { t } from "./i18n.js";
import { num } from "./num.js";

/** L'axe ou la direction se prend sur un élément cliqué. */
export function needsAxis(v) {
  return v.kind === "circular" || v.along === "element";
}

/** Ce qui manque à une répétition de composant, sinon null. */
export function patternProblem(v) {
  if (needsAxis(v) && !v.axis) {
    return v.kind === "circular"
      ? "Cliquez l'axe : une face cylindrique ou une arête"
      : "Cliquez la direction : une arête, une face plane ou cylindrique";
  }
  const count = num(v.count);
  if (!Number.isInteger(count) || count < 2) return "Au moins 2 occurrences";
  if (v.kind === "circular") {
    const angle = num(v.angle);
    return angle === null || angle <= 0 || angle > 360
      ? "L'angle doit être entre 0 et 360°" : null;
  }
  if (v.along === "element") {
    return num(v.step) ? null : "Pas : un nombre non nul";
  }
  const steps = [v.dx, v.dy, v.dz].map(num);
  if (steps.includes(null)) return "Pas : un nombre non nul";
  return steps.some((s) => s) ? null : "Pas : un nombre non nul";
}

/** Les paramètres du moteur, pour des valeurs sans problème. */
export function patternParams(v) {
  const params = { count: num(v.count), kind: v.kind };
  if (needsAxis(v)) {
    params.axis_component = v.axis.component;
    params.axis_sub = v.axis.kind === "asmedge"
      ? `Edge${v.axis.edge + 1}` : `Face${v.axis.face + 1}`;
    if (v.reverse) params.reverse = true;
  }
  if (v.kind === "circular") params.angle = num(v.angle);
  else if (v.along === "element") params.step = num(v.step);
  else Object.assign(params, { dx: num(v.dx), dy: num(v.dy), dz: num(v.dz) });
  return params;
}

/** Un élément relu par le moteur, tel qu'un clic le donne ; ou null. */
export function elementPick(components, component, sub) {
  const comp = components?.find((c) => c.name === component);
  const found = /^(Face|Edge)(\d+)$/.exec(sub ?? "");
  if (!comp || !found) return null;
  const rank = Number(found[2]) - 1;
  const pick = { component, componentLabel: comp.label };
  return found[1] === "Face" ? { kind: "asmface", ...pick, face: rank }
    : { kind: "asmedge", ...pick, edge: rank };
}

/** Branche « Répéter ». `api` : ce que le mode assemblage prête. */
export function installAssemblyPattern(ctx, api) {
  const { call, say, panel } = ctx;
  const { refreshAssembly, startPicks, showPicks, endPicks, selected } = api;

  function openPattern(comp, pattern = null) {
    const isLinear = (v) => v.kind === "linear";
    const values = pattern ?? {};
    const axis = pattern && elementPick(ctx.assemblyState?.components,
      pattern.axis_component, pattern.axis_sub);
    // Répétition au pas X, Y, Z : sans élément.
    const byElement = !pattern || pattern.kind === "circular"
      || !!pattern.axis_component;
    panel.open({
      icon: "component_array",
      title: pattern ? t("Modifier — {c}", { c: pattern.label })
        : t("Répéter — {c}", { c: comp.label }),
      groups: [{
        label: t("Répétition"),
        rows: [
          { type: "select", key: "kind", value: values.kind ?? "linear",
            options: [["linear", "Linéaire"], ["circular", "Circulaire"]] },
          { type: "select", key: "along", label: t("Direction"),
            value: byElement ? "element" : "xyz", showIf: isLinear,
            options: [["element", "Arête ou face"], ["xyz", "Pas X, Y, Z"]] },
          { type: "number", key: "count", label: t("Occurrences"),
            value: values.count ?? 3, min: 2, step: 1 },
          { type: "number", key: "step", label: t("Pas"),
            value: values.step || 30, unit: "mm",
            showIf: (v) => isLinear(v) && v.along === "element" },
          ...[["dx", t("Pas X"), 30], ["dy", t("Pas Y"), 0],
              ["dz", t("Pas Z"), 0]].map(([key, label, first]) => (
            { type: "number", key, label,
              value: byElement ? first : values[key], unit: "mm",
              showIf: (v) => isLinear(v) && v.along === "xyz" })),
          { type: "number", key: "angle", label: t("Angle total"),
            value: values.angle ?? 360, unit: "°", min: 0,
            showIf: (v) => v.kind === "circular" },
          { type: "check", key: "reverse", label: t("Inverser la direction"),
            value: !!values.reverse, showIf: needsAxis },
        ],
      }, {
        label: t("Axe ou direction"),
        showIf: needsAxis,
        rows: [{ type: "selection", key: "axis",
          accepts: ["asmface", "asmedge"], value: axis,
          hint: t("Cliquez une arête ou une face d'un composant") }],
      }],
      note: t("Les copies suivent la pièce d'origine et l'élément choisi."),
      hint: (v) => {
        const problem = patternProblem(v);
        return problem && needsAxis(v) && !v.axis
          ? { text: problem, tone: "guide" } : problem;
      },
      onChange: (v) => showPicks(needsAxis(v) ? [v.axis] : []),
      onClose: endPicks,
      onApply: (v) => {
        const sent = pattern
          ? call("edit_component_pattern",
            { pattern: pattern.pattern, ...patternParams(v) })
          : call("array_component",
            { component: comp.name, ...patternParams(v) });
        // Refusée : le panneau revient avec la saisie.
        sent.catch(() => {
          if (panel.active) return;
          openPattern(comp, pattern);
          panel.restore(v);
        });
        refreshAssembly(sent);
      },
    });
    startPicks([axis], { edges: true });
  }

  document.getElementById("btn-array-comp").addEventListener("click", () => {
    const comp = selected();
    if (!comp) {
      say("Répéter : cliquez d'abord un composant", true);
      return;
    }
    openPattern(comp);
  });

  return {
    /** Rouvre le panneau d'une répétition de l'arbre. */
    async editPattern(row) {
      try {
        const params = await call("component_pattern_params",
          { pattern: row.name });
        openPattern(null, params);
      } catch (error) {
        say(error.message, true);
      }
    },
  };
}
