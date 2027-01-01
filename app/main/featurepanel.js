// Panneaux des fonctions de FEATURES : sélection courante, ouverture
// (aperçu, réédition, refus du moteur), poignée de profondeur — à la
// création comme à la réédition —, liaison des boutons du ruban.

import { panelNotice, pendingHint } from "../panel.js";
import { creationEquations, equationSource } from "../equations.js";
import { num, plainNumber } from "../num.js";
import {
  holePositions, resolveProfileSketch, NO_SKETCH_AVAILABLE,
} from "../features.js";
import { edgeParams } from "../features/commun.js";
import { alongAxis } from "../features/volumes.js";
import { referencePick } from "../refpicks.js";
import { combineFinished } from "../combine.js";
import { latestGraphOrRepeat } from "../graph.js";

export function installFeaturePanel(ctx) {
  const {
    panel, confirm, call, say, refresh, updateFilletRadiusBubble,
    schedulePreview, findFeatureInTree, refreshAny, enterGraphFeature,
    featureCommand, sketchThenFeature,
  } = ctx;

  // Dans openFeaturePanel, `ctx` est le contexte des fonctions (FEATURES) :
  // l'état de main.js passe par `app`.
  const app = ctx;

  // Habillages : la zone de sélection du panneau absorbe les clics de la
  // zone graphique (arêtes ou face selon la commande) — on peut ouvrir la
  // commande d'abord et cliquer ensuite, comme dans les modeleurs courants.
  function currentSelection(accepts) {
    if (accepts.includes("edges") && app.selectedEdges.size) {
      return { kind: "edges", edges: [...app.selectedEdges] };
    }
    // Face cliquée avant Perçage : comme dans les modeleurs courants, le
    // point cliqué devient la première position.
    const hit = app.lastFaceHit;
    if (accepts.includes("point") && app.selectedFaceId !== null
        && hit?.face === app.selectedFaceId && hit.pick) {
      const [x, y, z] = hit.pick;
      return { kind: "point",
               items: [{ kind: "point", face: app.selectedFaceId, x, y, z,
                         normal: hit.normal }] };
    }
    if (accepts.includes("face") && app.selectedFaceId !== null) {
      return { kind: "face", face: app.selectedFaceId };
    }
    // Plan de référence choisi avant la commande (plan d'une symétrie).
    if (accepts.includes("datum") && app.selectedDatumFeature) {
      const name = app.selectedDatumFeature.name;
      const datum = findFeatureInTree(app.lastTree, name);
      return { kind: "datum", name, label: datum?.label ?? name };
    }
    // Axe de référence cliqué dans l'arbre avant la commande : la
    // direction d'une répétition, l'axe d'une révolution.
    if (accepts.includes("refaxis")) {
      const axis = referencePick(
        findFeatureInTree(app.lastTree, app.selectedFeatureName));
      if (axis?.kind === "refaxis") return axis;
    }
    // Surface cliquée avant la commande (décaler, prolonger, ajuster).
    if (accepts.includes("surface") && app.selectedSurface) {
      return { kind: "surface", name: app.selectedSurface.name,
               label: app.selectedSurface.label };
    }
    // Fonction cliquée dans l'arbre avant la commande (répétitions,
    // symétrie) : elle remplit d'emblée la case, comme une face présélectionnée.
    // Pas un réseau de corps, la ligne d'une de ses copies ni un enlèvement
    // venu d'un autre corps (`edits`) : ils ne se répètent pas.
    const feature = accepts.includes("feature")
      && findFeatureInTree(app.lastTree, app.selectedFeatureName);
    if (feature && !referencePick(feature) && feature.type_key !== "sketch"
        && feature.type_key !== "body_pattern"
        && feature.type_key !== "body_op" && !feature.edits) {
      return { kind: "feature", items: [
        { kind: "feature", name: feature.name, label: feature.label }] };
    }
    return null;
  }

  // Registry : un bind unique pour tous les panneaux « ouvrir → éditer →
  // aperçu → OK ». Les panneaux bespoke (équations, assemblage, datum…)
  // restent plus bas.
  /** Panneau d'une fonction de `FEATURES` — ruban et palette du graphe.
   *  `sketchOverride` : profil imposé par la palette, sinon la sélection. */
  function openFeaturePanel(entry, sketchOverride) {
    const ctx = {
      lastTree: app.lastTree,
      engineInfo: app.engineInfo,
      selection: currentSelection,
      selectedSketch: sketchOverride ?? app.selectedSketch,
    };
    Object.defineProperty(ctx, "lastFaceHit", {
      get: () => app.lastFaceHit,
    });
    const blocked = entry.guard?.(ctx);
    // Pas d'esquisse libre : comme dans les modeleurs courants, la
    // fonction fait choisir un plan (ou prend la face sélectionnée),
    // ouvre l'esquisse et reprend à sa sortie.
    if (blocked === NO_SKETCH_AVAILABLE && entry.sketchProfile
        && sketchThenFeature) {
      sketchThenFeature(entry);
      return;
    }
    if (blocked) { say(blocked, true); return; }
    const spline = app.selectedFaceId != null && app.meshGroups.some(
      (g) => g.faceId === app.selectedFaceId && g.spline);
    const groups = entry.groups(ctx);
    // Toute rangée de nombre prend une équation : `build` la pose dans la
    // requête, `plain` donne la saisie en nombres à ce qui la relit.
    const numbers = (v) => entry.build(v, ctx);
    const same = (v) => v;
    const { build, plain, typed } = entry.numbersOnly
      ? { build: numbers, plain: same, typed: same }
      : creationEquations(groups, numbers, equationSource(call, panel));
    const missing = (v) => (typeof entry.invalid === "function"
      ? entry.invalid(plain(v), ctx) : entry.invalid);
    const spec = {
      icon: entry.icon,
      title: entry.title,
      groups,
      note: typeof entry.noteFn === "function"
        ? entry.noteFn(ctx, { spline })
        : entry.note,
      onApply: (v) => {
        const built = build(v);
        if (!built) {
          const notice = panelNotice(typeof entry.invalid === "function"
            ? missing(v) : entry.invalid ?? "Valeurs invalides");
          if (notice) say(notice.text, notice.tone === "error");
          return;
        }
        if (typeof entry.confirm === "function") {
          const question = entry.confirm(plain(v), ctx);
          if (question && !confirm(question)) return;
        }
        // Comme dans les modeleurs courants, la fonction validée vide la
        // sélection : un plan de référence choisi avant la commande ne
        // reste pas choisi pour la suivante (Esquisse s'y ouvrirait). Une
        // face, elle, tombe déjà avec le nouveau maillage.
        if (app.selectedDatumFeature) {
          app.selectedDatumFeature = null;
          app.refreshDatumGhost?.(null);
        }
        const run = entry.refresh === "any" ? refreshAny : refresh;
        const before = ctx.lastTree;
        const started = Date.now();
        const promise = call(built.op, built.params).then((tree) => {
          if (built.op === "add_boolean") {
            combineFinished(before, built.params?.tools ?? [],
                            (Date.now() - started) / 1000);
          }
          return tree;
        });
        // Refus du moteur : le panneau revient avec les valeurs saisies, au
        // lieu de les perdre (le message reste dans la barre d'état).
        promise.catch(() => {
          if (panel.active) return;
          openFeaturePanel(entry, sketchOverride);
          panel.restore(v);
        });
        if (entry.openGraphEditor) {
          run(promise.then((tree) => {
            queueMicrotask(() => {
              const created = latestGraphOrRepeat(tree);
              if (created) enterGraphFeature(created);
            });
            return tree;
          }));
        } else {
          run(promise);
        }
      },
    };
    const depthHandle = ["btn-pad", "btn-pocket", "btn-surf-extrude"]
      .includes(entry.button) ? extrudeDepthHandle(entry, ctx)
      : entry.button === "btn-hole" ? holeDepthHandle()
        : entry.button === "btn-helix" ? helixDepthHandle(ctx)
          : entry.button === "btn-linpattern" ? patternDirectionHandle()
            : null;
    if (depthHandle) spec.onClose = () => depthHandle.close();
    if (entry.preview !== false) {
      spec.onChange = (v, how) => {
        schedulePreview(build(v), how);
        if (entry.button === "btn-fillet") updateFilletRadiusBubble(v);
        if (entry.button === "btn-chamfer") {
          updateFilletRadiusBubble(v, { chamfer: true });
        }
        depthHandle?.update(typed(v));
      };
      // Œil de l'en-tête : couper l'aperçu (fonction lourde), le rallumer.
      spec.onPreview = (on, v) =>
        schedulePreview(on ? build(v) : null);
    }
    // Tant que la saisie est incomplète, le panneau dit ce qui manque.
    // Tant qu'une zone attend un clic, c'est un guide, pas une erreur.
    spec.hint = (v) => (build(v) ? null
      : pendingHint(missing(v) ?? null, spec.groups, v));
    panel.open(spec);
  }

  /** Flèche de profondeur d'un panneau. `where(v)` la pose pour les
   *  valeurs du panneau — `{ origin, dir, length, factor, key }` — ou rend
   *  null (pas de flèche) ; `ready()` dit qu'elle sait répondre. La tirer
   *  change la cote `key` du panneau (`factor` fois le déplacement),
   *  l'aperçu suit. */
  function depthArrow(where) {
    let ready = false;
    let dragging = false;
    let closed = false;
    let last = null;

    function show(v) {
      last = v;
      if (closed || !ready || dragging) return;
      const at = where(v);
      if (!at) {
        ctx.handles?.hide();
        return;
      }
      let shown = at.length;
      ctx.handles.show({
        origin: at.origin, dir: at.dir, owner: "panel",
        onDrag: (d) => {
          dragging = true;
          const next = Math.max(0.5,
            Math.round((at.length + d * at.factor) * 2) / 2);
          if (next === shown) return;
          shown = next;
          // Le fantôme suit la flèche pendant le glisser.
          panel.restore({ [at.key]: next }, { live: true });
        },
        onEnd: () => {
          dragging = false;
          show(last);
        },
      });
    }

    return {
      update: (v) => show(v),
      ready: () => {
        ready = true;
        if (last) show(last);
      },
      close: () => { closed = true; ctx.handles?.hide(); },
    };
  }

  /** Flèche au bout de l'extrusion (ou de l'enlèvement) qu'on crée.
   *  Profondeur « borgne » ou « plan milieu » seulement. Une surface
   *  extrudée part de son esquisse dans le sens de sa normale ; son
   *  profil se change dans le panneau (`profile`) : la flèche le suit. */
  function extrudeDepthHandle(entry, featureCtx) {
    const pocket = entry.button === "btn-pocket";
    const surface = entry.button === "btn-surf-extrude";
    const initial = resolveProfileSketch(featureCtx)?.name;
    const frames = new Map(); // esquisse → cadre (centre, normale)
    const starts = new Map(); // face de départ → son centre
    const ways = new Map(); // arête ou axe suivi → sa direction
    const dot = (a, b) => a.reduce((sum, c, i) => sum + c * b[i], 0);
    const sketchOf = (v) => (surface ? v.profile?.name : null) ?? initial;
    const arrow = depthArrow((v) => {
      const frame = frames.get(sketchOf(v));
      const length = num(v.length);
      const cond = surface ? "borgne" : v.cond;
      if (!frame || !(length > 0) || (cond !== "borgne" && cond !== "milieu")) {
        return null;
      }
      const half = cond === "milieu";
      const sign = (pocket ? -1 : 1) * (v.reversed && !half ? -1 : 1);
      const way = pullWay(v, frame);
      if (!way) return null;
      const dir = way.map((c) => c * sign);
      const start = startShift(v, frame, dir);
      if (start === null) return null;
      const reach = start + (half ? length / 2 : length);
      return { origin: frame.center.map((c, i) => c + dir[i] * reach), dir,
               length, factor: half ? 2 : 1, key: "length" };
    });
    /** Du plan de l'esquisse au départ, dans le sens `dir` ; null tant que
     *  la face ou le sommet de départ n'est pas connu. */
    function startShift(v, frame, dir) {
      if (v.start === "distance") return num(v.startOffset);
      if (v.start !== "face" && v.start !== "sommet") return 0;
      const corner = v.startVertex;
      const center = v.start === "face" ? starts.get(v.startFace?.face)
        : corner && [corner.x, corner.y, corner.z];
      return center ? center.reduce((sum, c, i) => sum
        + (c - frame.center[i]) * frame.normal[i], 0)
        / dot(dir, frame.normal) : null;
    }
    /** Le sens de l'extrusion : la normale de l'esquisse, ou l'arête ou
     *  l'axe choisi, tourné de son côté ; null tant qu'il manque. */
    function pullWay(v, frame) {
      const axis = surface ? null : alongAxis(v);
      if (axis === null) return frame.normal;
      const way = ways.get(axis);
      const rise = way ? dot(way, frame.normal) : 0;
      return Math.abs(rise) < 0.01 ? null
        : way.map((c) => (rise < 0 ? -c : c));
    }
    function loadWay(v) {
      const axis = surface ? null : alongAxis(v);
      if (!axis || ways.has(axis)) return;
      ways.set(axis, null);
      call("pattern_frame", axis.startsWith("edge:")
        ? { edge: Number(axis.slice(5)) } : { axis }).then((result) => {
        ways.set(axis, result.dir);
        arrow.ready();
      }).catch(() => {});
    }
    function loadStart(v) {
      const face = v.start === "face" ? v.startFace?.face : null;
      if (!Number.isInteger(face) || starts.has(face)) return;
      starts.set(face, null);
      call("face_frame", { face }).then((result) => {
        starts.set(face, result.center);
        arrow.ready();
      }).catch(() => {});
    }
    function load(sketch) {
      if (!sketch || frames.has(sketch)) return;
      frames.set(sketch, null);
      call("sketch_frame", { sketch }).then((result) => {
        frames.set(sketch, result);
        arrow.ready();
      }).catch(() => {});
    }
    load(initial);
    return {
      ...arrow,
      update: (v) => {
        load(sketchOf(v));
        loadStart(v);
        loadWay(v);
        arrow.update(v);
      },
    };
  }

  /** Flèche d'un perçage borgne qu'on crée : au fond du premier trou
   *  cliqué, vers l'intérieur de la matière (contre la normale de la
   *  face). Sans position cliquée, pas de flèche. */
  function holeDepthHandle() {
    const frames = new Map(); // face → cadre (centre, normale)
    const arrow = depthArrow((v) => {
      const positions = holePositions(v.pos);
      const depth = num(v.depth);
      const frame = positions && !positions.error
        ? frames.get(positions.face) : null;
      if (!frame?.normal || v.cond !== "borgne" || !(depth > 0)) return null;
      const dir = frame.normal.map((c) => -c);
      return { origin: positions.points[0].map((c, i) => c + dir[i] * depth),
               dir, length: depth, factor: 1, key: "depth" };
    });
    return {
      ...arrow,
      update: (v) => {
        const positions = holePositions(v.pos);
        const face = positions?.error ? null : positions?.face;
        if (Number.isInteger(face) && !frames.has(face)) {
          frames.set(face, null);
          call("face_frame", { face }).then((result) => {
            frames.set(face, result);
            arrow.ready();
          }).catch(() => {});
        }
        arrow.update(v);
      },
    };
  }

  /** Flèche d'une hélice volume qu'on crée : au bout de sa hauteur, le
   *  long de l'axe vertical de l'esquisse du profil. */
  function helixDepthHandle(featureCtx) {
    const sketch = resolveProfileSketch(featureCtx)?.name;
    let frame = null;
    const arrow = depthArrow((v) => {
      const height = num(v.height);
      if (!frame?.vaxis || !(height > 0)) return null;
      return { origin: frame.center.map((c, i) => c + frame.vaxis[i] * height),
               dir: frame.vaxis, length: height, factor: 1, key: "height" };
    });
    if (sketch) {
      call("sketch_frame", { sketch }).then((result) => {
        frame = result;
        arrow.ready();
      }).catch(() => {});
    }
    return arrow;
  }

  /** Flèche d'une répétition linéaire qu'on crée : comme dans les
   *  modeleurs courants, elle montre le sens des occurrences — depuis
   *  l'arête choisie (sinon le centre de la pièce, pour un axe
   *  d'origine), au bout de la distance. « Inverser la direction » la
   *  retourne ; la tirer change la distance. */
  function patternDirectionHandle() {
    const frames = new Map(); // « edge:3:Body:1 » ou « axis:X:0 » → cadre
    const keyOf = (v) => {
      const reversed = v.reversed ? 1 : 0;
      if (v.dirKind === "edge") {
        const edge = edgeParams(v.edge);
        return edge
          ? { key: `edge:${edge.axis ?? edge.edge}:${edge.edge_body ?? ""}:${reversed}`,
              params: { ...edge, reversed: !!v.reversed } } : null;
      }
      const axis = v.axis ?? "X";
      return { key: `axis:${axis}:${reversed}`,
               params: { axis, reversed: !!v.reversed } };
    };
    const arrow = depthArrow((v) => {
      const at = keyOf(v);
      const frame = at ? frames.get(at.key) : null;
      const length = num(v.length);
      if (!frame?.dir || !(length > 0)) return null;
      return { origin: frame.origin.map((c, i) => c + frame.dir[i] * length),
               dir: frame.dir, length, factor: 1, key: "length" };
    });
    return {
      ...arrow,
      update: (v) => {
        const at = keyOf(v);
        if (at && !frames.has(at.key)) {
          frames.set(at.key, null);
          call("pattern_frame", at.params).then((result) => {
            frames.set(at.key, result);
            arrow.ready();
          }).catch(() => {});
        }
        arrow.update(v);
      },
    };
  }

  /** Flèche de la fonction qu'on réédite : le moteur la pose au bout de
   *  l'extrusion ou de l'enlèvement (`feature_drag_info`), ou n'en donne
   *  pas. Une équation tapée dans la cote la retire. */
  function editDepthHandle(feature) {
    let drag = null;
    const arrow = depthArrow((v) => {
      const length = plainNumber(v[drag.key]);
      if (!(length > 0)) return null;
      const shift = (length - drag.value) / drag.factor;
      return { origin: drag.point.map((c, i) => c + drag.normal[i] * shift),
               dir: drag.normal, length, factor: drag.factor, key: drag.key };
    });
    call("feature_drag_info", { feature: feature.name }).then((info) => {
      drag = info.drag;
      if (drag) arrow.ready();
    }).catch(() => {});
    return arrow;
  }

  function bindFeature(entry) {
    const ids = entry.buttons ?? [entry.button];
    for (const id of ids) {
      const el = document.getElementById(id);
      if (!el || el.dataset.boundFeature) continue;
      el.dataset.boundFeature = "1";
      el.addEventListener("click", () =>
        featureCommand(() => openFeaturePanel(entry)));
    }
  }

  return { currentSelection, openFeaturePanel, bindFeature, editDepthHandle,
           patternDirectionHandle };
}
