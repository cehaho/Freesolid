// Répéter des composants d'assemblage : panneau, choix des pièces et de
// l'axe, aperçu, réédition. Le moteur (engine/componentpattern.py) garde la
// définition, dit où vont les copies et les fait suivre.

import { t } from "./i18n.js";
import { num } from "./num.js";

/** L'axe ou la direction se prend sur un élément cliqué. */
export function needsAxis(v) {
  return v.kind === "circular" || v.along === "element";
}

/** Ce qui manque à une répétition de composant, sinon null. */
export function patternProblem(v) {
  if (!v.components?.items.length) return "Cliquez les composants à répéter";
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
  const [component, ...others] = v.components.items.map((c) => c.name);
  const params = { component, others, count: num(v.count), kind: v.kind };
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

/** Un composant de l'arbre, tel que la zone des pièces à répéter le garde. */
export function componentPick({ name, label }) {
  return { kind: "component", name, label };
}

/** L'aperçu d'une répétition, demandé au moteur quand la saisie se pose ;
 *  seule la réponse à la dernière demande compte. `ask(params)` rend les copies, `show(copies)` les
 *  montre (null : rien), `fail(message)` dit pourquoi il n'y en a pas (null :
 *  plus rien à dire). */
export function patternPreview({ ask, show, fail, wait = 150 }) {
  let asked = 0;
  let timer = null;
  let failed = false;
  const tell = (message) => {
    if (message || failed) fail(message);
    failed = !!message;
  };
  return {
    /** `params` null : saisie incomplète, rien à montrer. */
    update(params) {
      const mine = ++asked;
      clearTimeout(timer);
      if (!params) {
        show(null);
        tell(null);
        return;
      }
      timer = setTimeout(async () => {
        let copies = null;
        let problem = null;
        try {
          ({ copies } = await ask(params));
        } catch (error) {
          problem = error.message;
        }
        if (mine !== asked) return; // la saisie a changé entre-temps
        show(copies);
        tell(problem);
      }, wait);
    },
    stop() {
      asked += 1;
      clearTimeout(timer);
      show(null);
      tell(null);
    },
  };
}

/** Branche « Répéter ». `api` : ce que le mode assemblage prête. */
export function installAssemblyPattern(ctx, api) {
  const { call, say, panel } = ctx;
  const { refreshAssembly, startPicks, showPicks, endPicks, selected,
          showCopies } = api;

  /** `comp` : la première pièce à répéter, ou rien. `pattern`
   *  (``component_pattern_params``) : on la modifie. */
  function openPattern(comp, pattern = null) {
    const all = ctx.assemblyState?.components ?? [];
    const chosen = pattern
      ? pattern.components.map((name) => all.find((c) => c.name === name))
      : [comp];
    // Les copies de la répétition modifiée laissent la place à l'aperçu.
    const own = pattern ? all.filter((c) => c.pattern === pattern.pattern)
      .map((c) => c.name) : [];
    const preview = patternPreview({
      ask: (params) => call("preview_component_pattern", params),
      show: (copies) => showCopies(copies, own),
      fail: (message) => say(message ? "Aperçu — " + message : ""),
    });
    const target = pattern ? { pattern: pattern.pattern } : {};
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
        : t("Répéter des composants"),
      // Une pièce déjà choisie : le clic suivant donne l'axe.
      focus: chosen.some(Boolean) && byElement ? "axis" : "components",
      groups: [{
        label: t("Composants à répéter"),
        rows: [{ type: "selection", key: "components", multiple: true,
          accepts: ["component"], countText: "{n} composants",
          allows: (pick) => !own.includes(pick.name),
          value: { kind: "component",
                   items: chosen.filter(Boolean).map(componentPick) },
          hint: t("Cliquez les composants à répéter, dans la vue ou dans l'arbre") }],
      }, {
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
      note: t("Les copies suivent leur pièce d'origine et l'élément choisi."),
      hint: (v) => {
        const problem = patternProblem(v);
        return problem && (!v.components?.items.length
          || (needsAxis(v) && !v.axis))
          ? { text: problem, tone: "guide" } : problem;
      },
      onChange: (v) => {
        showPicks([...v.components.items, needsAxis(v) ? v.axis : null]);
        preview.update(patternProblem(v) ? null
          : { ...target, ...patternParams(v) });
      },
      onClose: () => {
        preview.stop();
        endPicks();
      },
      onApply: (v) => {
        const sent = call(
          pattern ? "edit_component_pattern" : "array_component",
          { ...target, ...patternParams(v) });
        // Refusée : le panneau revient avec la saisie.
        sent.catch(() => {
          if (panel.active) return;
          openPattern(comp, pattern);
          panel.restore(v);
        });
        refreshAssembly(sent);
      },
    });
    startPicks([...chosen.filter(Boolean).map(componentPick), axis],
      { edges: true, without: own });
  }

  document.getElementById("btn-array-comp").addEventListener("click", () => {
    if (!ctx.assemblyState?.components.length) {
      say("Répéter : insérez d'abord un composant", true);
      return;
    }
    openPattern(selected());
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
