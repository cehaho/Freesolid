// FreeSolid — side property panel:
// it replaces the feature tree while a command runs, carries the feature
// icon + name, OK (green check) / Cancel (red cross), collapsible group
// boxes, selection boxes fed by viewport picks, Enter/Escape.
//
// Pure DOM + callbacks: the panel knows nothing about the engine. Each
// command describes itself as a spec; onApply receives the values.
//
// Spec shape:
//   {
//     icon: "nodes_extrude",
//     title: "Extrusion",
//     groups: [{ label, rows: [row…], showIf? }] — showIf(values) : le
//       groupe entier (en-tête compris) paraît ou disparaît, ses zones de
//       sélection cachées n'absorbent pas les clics,
//     note?: string,
//     noApply?: boolean,   // panneau info : pas de bouton OK
//     enterApplies?: boolean, // Entrée dans un champ modifié : appliquer et fermer (boîte de cote)
//     autoFocus?: boolean, // false : ne pas voler le focus clavier
//     actions?: [{ label, title?, className?, onClick(values) }],
//     focus?: clé de la zone de sélection active à l'ouverture,
//     values?: {…} — valeurs de départ (y compris des clés sans ligne),
//     onApply(values), onCancel?(), onChange?(values, { live }) — live :
//       valeur tirée dans la vue, l'aperçu suit sans attendre,
//     onClose?() — à chaque fermeture (OK, annuler, panneau remplacé)
//   }
// Rows: { type: "number", key, label, value, unit?, min?, step?, showIf?,
//         lazy? — la valeur ne part qu'à la validation du champ (Entrée,
//         sortie), pas à chaque frappe }
//       { type: "select", key, options: [[value, label, disabled?]…], value,
//         label?,
//         clears? — clé d'une zone que ce choix vide (un plan d'origine
//         choisi remplace la face) ; zone remplie, la liste n'affiche
//         aucun choix ;
//         resets? — clé d'une zone que tout changement de la liste vide }
//       { type: "check",  key, label, value }
//       { type: "selection", key, label?, hint?, value?, accepts?, multiple?,
//         allows?(pick) — faux : la zone n'absorbe pas ce choix ;
//         reveal?: { key, value } — zone masquée (showIf) qui prend
//         quand même ses clics : elle pose values[key] = value et
//         paraît (« Arête » choisie dès qu'on clique une arête) ;
//         edgeSet? — zone de plusieurs arêtes (congé…) : un clic simple
//         dans la vue ajoute l'arête, un second la retire ;
//         optional? — la zone peut rester vide : elle ne réclame rien, et
//         ne devient pas active en apparaissant ;
//         countText? — « {n} corps » d'une longue liste d'autre chose ;
//         solids? — une zone de corps qui vise aussi un solide d'un corps ;
//         samePlane? — avec oneFace : deux choix qui vont ensemble (faces
//         au même plan), par défaut la même face ;
//         coords? — une zone de positions montre, sous le compte, les
//         deux coordonnées de chaque point dans le plan de sa face, à
//         retaper (le point devient `typed`) }
//         Une zone multiple de corps (surfaces, occurrences) liste un objet par
//         ligne, chacun retirable (✕). La zone active — la dernière
//         cliquée, ou tout juste apparue — prend les clics de la vue.
//       { type: "text", key, label, value?, placeholder?, unit? }
//       { type: "radii", key, of, base } — une valeur par élément de la
//         zone d'arêtes ou de faces `of` : values[key] = { e3: "5", f2: "4" } ; vide,
//         l'élément prend la valeur commune `base`, écrite en gris ;
//         empty?, common? — la consigne d'une zone vide et l'infobulle
//         d'une valeur vide, par défaut celles du congé
//       { type: "list", items: [{ label, onDelete?, onEdit?, editable? }], empty? }
//       { type: "note", text, readonly?, onClick? }
//       { type: "points", key, value: [[x, y, z]…], extra? } — liste
//         éditable, alimentée aussi par les clics « point3d » de la vue ;
//         extra: { label, value } ajoute une 4e colonne (hauteur…)
//       { type: "segments", key, pointsKey } — une règle par segment entre
//         points consécutifs : axe imposé (X/Y/Z), angle avec le segment
//         d'avant, longueur cotée
//       { type: "buttons", items: [{ label, title?, icon?, onClick(values) }] } —
//         boutons dans le panneau (qui reste ouvert)
//       points : tangentsKey? — autre liste parallèle (retirée avec le
//         point) ; selectKey? — index du point choisi (ligne surlignée,
//         un clic sur le nom le choisit)
//       points : linksKey? — liste parallèle ; un point lié porte ⛓ et se
//         délie dès qu'on retape une de ses coordonnées ; head: n — les n
//         premières valeurs nomment la ligne (lecture seule, headText(p)
//         pour les écrire autrement) ; titles —
//         infobulles des colonnes éditables
//       points : addLabel? — bouton qui ajoute une ligne (une copie de la
//         dernière, sinon addRow) ; typed — la liste ne prend pas les
//         clics de la vue, elle se tape (table de décalages)
//
// invalidateSelections() : vide les rows `selection` (ids périmés au rebuild).

import { t } from "./i18n.js";
import { isEquation } from "./equations.js";
import { plainNumber } from "./num.js";
import { iconSrc } from "./icons.js";

/** Que fait Entrée dans le panneau ? Une valeur tout juste tapée dans un
 *  champ est d'abord appliquée (l'aperçu suit, le panneau reste ouvert) ;
 *  un second appui — ou Entrée hors d'un champ modifié — valide la
 *  fonction. */
export function enterAction({ tag, edited, noApply, enterApplies }) {
  if (tag === "SELECT" || tag === "TEXTAREA") return "none";
  // Boîte de cote (`enterApplies`) : comme dans les modeleurs courants,
  // Entrée prend la valeur et ferme d'un coup.
  if (tag === "INPUT" && edited && !(enterApplies && !noApply)) {
    return "commit";
  }
  return noApply ? "none" : "apply";
}

/** Le nombre d'une rangée après une flèche du clavier (un pas de plus ou de
 *  moins, pas sous `min`) ; null si la touche ou la valeur ne s'y prête pas. */
export function stepped(value, key, { step, min } = {}) {
  const way = { ArrowUp: 1, ArrowDown: -1 }[key];
  const number = plainNumber(value);
  if (!way || number === null) return null;
  const size = typeof step === "number" ? step : 1;
  // Douze chiffres : 0,1 + 0,2 reste 0,3.
  const next = Number((number + way * size).toPrecision(12));
  return min !== undefined && next < min ? null : String(next);
}

/** La zone d'arêtes d'un congé ou d'un chanfrein (`edgeSet`) après un
 *  clic : comme dans les modeleurs courants, arêtes et faces s'y
 *  mélangent. `edges` : la sélection d'arêtes de la vue, reprise telle
 *  quelle ; une face cliquée entre, ou sort si elle y était. L'arête d'un
 *  autre corps fait de même parmi les siennes ; d'un corps à l'autre, la
 *  zone repart d'elle. */
export function edgeSetPick(current, kind, value) {
  if (kind === "otheredge") {
    if (current?.kind !== kind || current.name !== value.name) return value;
    const [id] = value.edges;
    const kept = current.edges.filter((edge) => edge !== id);
    if (kept.length === current.edges.length) kept.push(id);
    return kept.length ? { ...value, edges: kept } : null;
  }
  let edges = current?.kind === "edges" ? [...(current.edges ?? [])] : [];
  const faces = current?.kind === "edges" ? [...(current.faces ?? [])]
    : (current?.kind === "face" && current.face != null ? [current.face] : []);
  if (kind === "edges") edges = [...value.edges];
  else if (kind === "face") {
    const at = faces.indexOf(value.face);
    if (at >= 0) faces.splice(at, 1);
    else faces.push(value.face);
  }
  return { kind: "edges", edges, faces };
}

/** Les éléments d'une zone d'arêtes et de faces, un par ligne : leur clé
 *  (`e3`, `f2`), leur genre et leur numéro. */
export function pickedElements(value) {
  const faces = value?.items
    ? value.items.map((item) => item.face).filter((face) => face != null)
    : value?.kind === "face" && value.face != null ? [value.face]
      : (value?.kind === "edges" ? value.faces ?? [] : []);
  const edges = value?.kind === "edges" ? value.edges ?? [] : [];
  return [...edges.map((id) => ({ key: `e${id}`, kind: "edge", id })),
          ...faces.map((id) => ({ key: `f${id}`, kind: "face", id }))];
}

/** Une zone de sélection contient déjà quelque chose. */
export function selectionFilled(value) {
  if (!value) return false;
  if (value.items) return value.items.length > 0;
  if (value.kind === "edges") {
    return value.edges.length > 0 || (value.faces?.length ?? 0) > 0;
  }
  if (value.kind === "face") return value.face != null;
  return true;
}

/** Le groupe est affiché pour ces valeurs (`showIf` de groupe). */
export function groupShown(group, values) {
  return !group.showIf || !!group.showIf(values ?? {});
}

/** Vrai si une ligne de sélection est vide : elle affiche déjà quoi choisir. */
export function selectionLineGuides(groups, values) {
  for (const group of groups ?? []) {
    if (!groupShown(group, values)) continue;
    for (const row of group.rows ?? []) {
      if (row.showIf && !row.showIf(values ?? {})) continue;
      if (row.type === "selection" && !row.optional
          && !selectionFilled(values?.[row.key])) {
        return true;
      }
    }
  }
  return false;
}

/** Bandeau du panneau. Une consigne (`tone: "guide"`) est neutre et
 *  disparaît si une ligne de sélection la dit déjà. Une chaîne, ou
 *  `tone: "error"`, reste une erreur (rouge). */
export function panelNotice(notice, { selectionGuides = false } = {}) {
  if (notice == null || notice === "") return null;
  if (typeof notice === "string") return { text: notice, tone: "error" };
  const text = notice.text;
  if (typeof text !== "string" || text === "") return null;
  const tone = notice.tone === "guide" ? "guide" : "error";
  if (tone === "guide" && selectionGuides) return null;
  return { text, tone };
}

/** Le message d'une saisie incomplète : tant qu'une zone de sélection
 *  du panneau est vide, il guide (ce qu'il reste à cliquer) au lieu
 *  d'afficher une erreur — un panneau qui s'ouvre n'est pas en faute. */
export function pendingHint(raw, groups, values) {
  if (typeof raw !== "string" || raw === "") return raw;
  const waiting = (groups ?? []).some((group) => (group.rows ?? []).some(
    (row) => row.type === "selection" && !row.optional
      && !selectionFilled(values?.[row.key])));
  return waiting ? { text: raw, tone: "guide" } : raw;
}

/** Deux choix d'une zone multiple désignent-ils la même chose ? Une
 *  face par son numéro, un bord par objet + arête, le reste par nom. */
export function samePick(a, b) {
  if (b.kind === "point") return false;
  if (b.kind === "surfface") {
    return a.kind === "surfface" && a.name === b.name && a.face === b.face;
  }
  if (b.face != null) return a.face === b.face;
  if (b.kind === "boundary") {
    return a.kind === "boundary" && a.name === b.name && a.edge === b.edge;
  }
  if (b.kind === "body") {
    return a.kind === "body" && a.name === b.name
      && (a.solid ?? null) === (b.solid ?? null);
  }
  return a.name === b.name;
}

/** Les deux coordonnées (0 X, 1 Y, 2 Z) qui placent un point sur une face
 *  de normale `normal` : toutes sauf celle que la face regarde le plus ;
 *  sur une face inclinée, celle-là suit les deux autres. */
export function planeAxes(normal) {
  if (!normal) return null;
  const n = Array.isArray(normal) ? normal : [normal.x, normal.y, normal.z];
  // À égalité (45°), Z puis Y : X reste à l'écran.
  let k = 2;
  for (const a of [1, 0]) {
    if (Math.abs(n[a]) > Math.abs(n[k]) + 1e-6) k = a;
  }
  return [0, 1, 2].filter((a) => a !== k);
}

/** Les positions après une coordonnée retapée : le point `index` prend
 *  `value` sur l'axe `axis`, reste dans le plan de sa face et devient
 *  `typed` (une cote). */
export function movePosition(items, index, axis, value) {
  const names = ["x", "y", "z"];
  return items.map((item, i) => {
    if (i !== index) return item;
    const moved = { ...item, [names[axis]]: value, typed: true };
    const axes = planeAxes(item.normal);
    if (axes) {
      const n = Array.isArray(item.normal) ? item.normal
        : names.map((name) => item.normal[name]);
      const k = [0, 1, 2].find((a) => !axes.includes(a));
      const shift = n[axis] * (value - item[names[axis]]) / n[k];
      if (Math.abs(shift) > 1e-9) moved[names[k]] = item[names[k]] - shift;
    }
    return moved;
  });
}

/** Une zone d'objets entiers : des corps, des surfaces, des occurrences, les
 *  composants d'un assemblage, les zones d'une esquisse. */
export function objectZone(row) {
  return (row.accepts ?? ["face"]).every(
    (kind) => kind === "body" || kind === "surface"
      || kind === "occurrence" || kind === "component" || kind === "zone");
}

/** La vue vise-t-elle des corps entiers ? Oui quand une zone de corps est
 *  visible et que c'est elle qu'on remplit : la zone active (`focus`),
 *  sinon la seule à prendre ses choix dans la vue — une zone de fonctions
 *  se remplit dans l'arbre, une zone d'occurrences par leurs points.
 *  `rows` : les zones visibles. */
export function bodyPicking(rows, focus) {
  const takes = (row) => (row.accepts ?? ["face"]).includes("body");
  if (!rows.some(takes)) return false;
  const focused = rows.find((row) => row.key === focus);
  if (focused) return takes(focused);
  return rows.every((row) => takes(row)
    || (row.accepts ?? ["face"]).every(
      (kind) => kind === "feature" || kind === "occurrence"));
}

/** Un corps tel que la zone le garde : un solide seulement si elle en
 *  vise (`solids`), sinon le corps entier, sous son nom. */
export function zonePick(row, kind, value) {
  if (kind !== "body" || row.solids || !Number.isInteger(value.solid)) {
    return value;
  }
  return { kind: "body", name: value.name,
           label: value.bodyLabel ?? value.label };
}

/** Les choix d'une zone multiple après un clic : un choix qu'elle tient
 *  déjà en sort, sinon il entre. Des positions se confondent selon
 *  `row.same(a, b, values)` (le clic dans un trou) ; une zone `oneFace`
 *  repart de la face cliquée quand celle-ci change. */
export function zoneToggle(row, items, pick, values) {
  const same = row.same ?? samePick;
  const at = items.findIndex((item) => same(item, pick, values));
  if (at >= 0) return items.filter((_, i) => i !== at);
  const together = row.samePlane ?? ((a, b) => a.face === b.face);
  if (row.oneFace && items.some((item) => !together(item, pick))) {
    return [pick];
  }
  return [...items, pick];
}

/** Les choix d'une zone multiple après l'ajout de `values` (le cadre de
 *  la vue) : ceux qu'elle refuse (`allows`) ou tient déjà n'y entrent pas,
 *  rien n'en sort. */
export function zoneAdd(row, kind, items, values) {
  const out = [...items];
  for (const value of values) {
    if (row.allows && row.allows(value) === false) continue;
    const pick = zonePick(row, kind, value);
    if (!out.some((item) => samePick(item, pick))) out.push(pick);
  }
  return out;
}

/** La zone ``row`` absorbe-t-elle ce choix de genre ``kind`` ? */
export function zoneTakes(row, kind, pick, values) {
  const seen = row.reveal
    ? { ...values, [row.reveal.key]: row.reveal.value } : values;
  return row.type === "selection"
    && (row.accepts ?? ["face"]).includes(kind)
    && (!row.takes || row.takes(kind, values))
    && (!row.showIf || row.showIf(seen))
    && (!pick || !row.allows || row.allows(pick) !== false);
}

/** Zones remplies l'une après l'autre (`inTurn`), de genres différents (un
 *  plan, puis un point) : celle que le prochain clic remplit — l'active si
 *  elle est vide, sinon la première vide, sinon l'active. Null sans. */
export function turnZone(zones, values, focus) {
  const turn = zones.filter((row) => row.inTurn);
  const active = turn.find((row) => row.key === focus);
  const empty = (row) => !selectionFilled(values[row.key]);
  if (active && empty(active)) return active;
  return turn.find(empty) ?? active ?? turn[0] ?? null;
}

/** Texte d'une zone remplie de bords (arêtes de surface, de courbe, du
 *  solide) ou d'esquisses entières. */
export function boundaryText(items, tr = (s, v) => s.replace(/\{(\w+)\}/g,
  (_, k) => v?.[k] ?? "")) {
  if (items.length > 3) return tr("{n} éléments", { n: items.length });
  return items.map((i) => (i.kind !== "boundary" || i.curve ? i.label
    : `${i.label} · ${tr("Arête {n}", { n: i.edge })}`)).join(", ");
}

/** Un champ où l'on tape une valeur : ni case, ni bouton radio. */
const VALUE_FIELD = 'input:not([type="checkbox"]):not([type="radio"])';

export function createPropertyPanel({ say, onClose, onToggle, onPicks }) {
  const aside = document.querySelector("aside");
  const panelEl = document.getElementById("panel");

  let active = null; // { spec, values }
  let editedInput = null; // champ modifié depuis le dernier Entrée
  let hintEl = null;      // message d'aide (ce qui manque encore)
  let previewOn = true;   // bascule de l'aperçu (œil de l'en-tête)

  /** Message d'aide : ce qu'il manque pour pouvoir valider. */
  function updateHint() {
    if (!hintEl || !active) return;
    const notice = panelNotice(active.spec.hint?.({ ...active.values }), {
      selectionGuides: selectionLineGuides(active.spec.groups, active.values),
    });
    hintEl.hidden = !notice;
    hintEl.textContent = notice ? t(notice.text) : "";
    hintEl.classList.toggle("guide", notice?.tone === "guide");
    hintEl.classList.toggle("error", notice?.tone === "error");
  }

  // Chaque modification de valeur notifie la commande — c'est ce qui
  // alimente l'aperçu jaune en temps réel.
  function changed({ live = false } = {}) {
    const focused = document.activeElement;
    if (focused?.tagName === "INPUT" && panelEl.contains(focused)) {
      editedInput = focused;
    }
    updateHint();
    for (const input of panelEl.querySelectorAll("input[data-base]")) {
      input.placeholder = String(active?.values[input.dataset.base] ?? "");
    }
    // Une case qui masque une zone de sélection en ôte le surlignage.
    if (!live) reportPicks();
    if (active?.spec.onPreview && !previewOn) return; // aperçu coupé
    active?.spec.onChange?.({ ...active.values }, { live });
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = t(text);
    return node;
  }

  // ---------- lifecycle ----------

  function takeFocus(field) {
    field?.focus();
    if (field?.select) field.select();
  }

  function open(spec) {
    // Remplacer un panneau ouvert : silencieux (la présélection d'arbre
    // doit survivre, ex. esquisse → Extrusion). Fermer/Échap passent par
    // close(false) qui appelle onCancel.
    if (active) close(false, { silent: true });
    active = { spec, values: { ...(spec.values ?? {}) }, focus: spec.focus };
    editedInput = null;
    previewOn = true;
    for (const group of spec.groups) {
      for (const row of group.rows ?? []) {
        if (row.key !== undefined) {
          active.values[row.key] = row.value ?? spec.values?.[row.key] ?? null;
        }
      }
    }
    render();
    aside.classList.add("panel-open");
    onToggle?.();
    document.addEventListener("keydown", onKey, true);
    if (spec.autoFocus !== false) {
      // La première valeur à taper (pas une liste ni une case), sélectionnée :
      // la frappe la remplace au lieu de s'y ajouter.
      const field = panelEl.querySelector(VALUE_FIELD)
        ?? panelEl.querySelector("select");
      takeFocus(field);
    }
    changed(); // premier aperçu avec les valeurs par défaut
    // Rien n'a encore été tapé : la première Entrée valide (OK), elle
    // n'a pas de valeur à prendre.
    editedInput = null;
  }

  function close(apply, { silent = false } = {}) {
    if (!active) return;
    const { spec, values } = active;
    active = null;
    aside.classList.remove("panel-open");
    document.removeEventListener("keydown", onKey, true);
    panelEl.innerHTML = "";
    // efface l'aperçu avant d'appliquer ou d'abandonner
    onClose?.({ apply, silent });
    onPicks?.([]);
    spec.onClose?.(); // l'outil range ses écouteurs, quoi qu'il arrive
    onToggle?.();
    if (apply) spec.onApply?.({ ...values });
    else if (!silent) spec.onCancel?.();
  }

  /** OK : tant que la commande dit ce qui manque (`hint`), le panneau
   *  reste ouvert avec sa saisie, et le message part aussi dans la barre
   *  d'état. */
  function submit() {
    if (!active) return;
    const missing = panelNotice(active.spec.hint?.({ ...active.values }));
    if (missing) {
      updateHint();
      say?.(missing.text, true);
      return;
    }
    close(true);
  }

  function onKey(event) {
    // Une saisie flottante (boîte de cote) gère ses propres touches.
    if (event.target?.closest?.("[data-own-keys]")) return;
    if (event.key === "Enter") {
      const action = enterAction({
        tag: event.target.tagName,
        edited: event.target === editedInput,
        noApply: active?.spec.noApply,
        enterApplies: active?.spec.enterApplies,
      });
      if (action === "none") return;
      event.preventDefault();
      event.stopPropagation(); // le mode esquisse écoute aussi le clavier
      if (action === "commit") {
        editedInput = null;
        event.target.select?.(); // la valeur est prise : on la montre
        return;
      }
      submit();
    } else if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      close(false);
    }
  }

  // The viewport and the tree report picks here; a selection row that
  // accepts this kind absorbs them. Values: {kind: "face", face},
  // {kind: "edges", edges: […]}, {kind: "sketch", name, label} or, for
  // multiple rows, {kind, items: […]} (a second click on the same item
  // removes it). `stay` : la zone active le reste (un clic dans l'arbre).
  function notifyPick(kind, value, { stay = false } = {}) {
    if (!active) return false;
    const rows = [];
    for (const group of active.spec.groups) {
      if (!groupShown(group, active.values)) continue;
      for (const row of group.rows ?? []) {
        // Une zone masquée (showIf) n'absorbe pas les clics.
        if (zoneTakes(row, kind, value, active.values)) rows.push(row);
      }
    }
    const pointsRow = kind === "point3d" && findPointsRow();
    if (pointsRow) {
      const list = [...(active.values[pointsRow.key] ?? [])];
      const point = [value.x, value.y, value.z];
      if (pointsRow.extra) point.push(pointsRow.extra.value ?? 0);
      list.push(point);
      active.values[pointsRow.key] = list;
      render();
      changed();
      return true;
    }
    if (!rows.length) return false;
    // Une zone visible passe avant une zone masquée qui se dévoile.
    const shown = rows.filter((r) => !r.showIf || r.showIf(active.values));
    if (shown.length) rows.splice(0, rows.length, ...shown);
    else if (rows[0].reveal) {
      active.values[rows[0].reveal.key] = rows[0].reveal.value;
      rows.splice(1);
    }
    // Congé, chanfrein : arêtes et faces dans la même zone.
    const edgeRow = ["edges", "face", "otheredge"].includes(kind)
      && rows.find((r) => r.edgeSet);
    if (edgeRow) {
      active.values[edgeRow.key] = edgeSetPick(
        active.values[edgeRow.key], kind, value);
      active.focus = edgeRow.key;
      render();
      changed();
      reportPicks();
      return true;
    }
    // La zone active d'abord, si elle prend ce choix — une zone simple
    // cliquée (la face neutre d'une dépouille) passe avant la zone
    // multiple voisine.
    const focused = rows.find((r) => r.key === active.focus);
    const multiRow = focused?.multiple ? focused
      : (focused ? null : rows.find((r) => r.multiple));
    if (focused && !focused.multiple && rows.some((r) => r.multiple)) {
      active.values[focused.key] = zonePick(focused, kind, value);
    } else if (multiRow) {
      const pick = zonePick(multiRow, kind, value);
      const current = active.values[multiRow.key] ?? { kind, items: [] };
      active.values[multiRow.key] = { ...current, items: zoneToggle(
        multiRow, current.items, pick, active.values) };
      if (!stay) active.focus = multiRow.key;
    } else {
      // Première zone vide, sinon la zone active, sinon la dernière est
      // remplacée — le balayage remplit Profil puis Trajectoire en deux
      // clics.
      const target = rows.find(
        (r) => !selectionFilled(active.values[r.key]))
        ?? focused ?? rows[rows.length - 1];
      active.values[target.key] = zonePick(target, kind, value);
      active.focus = target.key;
    }
    render();
    changed();
    reportPicks();
    return true;
  }

  /** Plusieurs choix d'un coup (le cadre de la vue) : la zone multiple
   *  active, sinon la première qui les prend, ajoute ceux qu'elle n'a pas
   *  sans retirer les autres. Rend le nombre de choix ajoutés. */
  function addPicks(kind, values) {
    if (!active) return 0;
    const rows = shownZones().filter((row) => row.multiple
      && zoneTakes(row, kind, null, active.values));
    const row = rows.find((r) => r.key === active.focus) ?? rows[0];
    if (!row) return 0;
    active.focus = row.key;
    const current = active.values[row.key] ?? { kind, items: [] };
    const items = zoneAdd(row, kind, current.items, values);
    const added = items.length - current.items.length;
    if (added) active.values[row.key] = { ...current, items };
    render();
    if (added) {
      changed();
      reportPicks();
    }
    return added;
  }

  function findPointsRow() {
    for (const group of active.spec.groups) {
      for (const row of group.rows ?? []) {
        if (row.type === "points" && !row.typed) return row;
      }
    }
    return null;
  }

  /** Les zones de sélection visibles. */
  function shownZones() {
    const rows = [];
    for (const group of active?.spec.groups ?? []) {
      if (!groupShown(group, active.values)) continue;
      for (const row of group.rows ?? []) {
        if (row.type === "selection"
            && (!row.showIf || row.showIf(active.values))) rows.push(row);
      }
    }
    return rows;
  }

  /** Une zone tout juste apparue (une liste changée, une case cochée)
   *  devient la zone active : c'est elle qu'on veut remplir (la première
   *  de celles qui se remplissent dans l'ordre). Rien à l'ouverture du
   *  panneau. */
  function followNewZones() {
    const rows = shownZones().filter((row) => !row.optional);
    const keys = rows.map((row) => row.key);
    if (active.shownKeys) {
      const fresh = rows.filter((row) => !active.shownKeys.includes(row.key));
      const next = fresh.find((row) => row.inTurn) ?? fresh.at(-1);
      if (next) active.focus = next.key;
    }
    active.shownKeys = keys;
  }

  function selectionRows(kind) {
    const rows = [];
    for (const group of active?.spec.groups ?? []) {
      if (!groupShown(group, active.values)) continue;
      for (const row of group.rows ?? []) {
        if (zoneTakes(row, kind, null, active.values)) rows.push(row);
      }
    }
    return rows;
  }

  /** Tous les choix des zones de sélection — la vue les surligne. */
  function reportPicks() {
    if (!onPicks) return;
    const items = [];
    for (const group of active?.spec.groups ?? []) {
      if (!groupShown(group, active.values)) continue;
      for (const row of group.rows ?? []) {
        if (row.type !== "selection") continue;
        // Une zone masquée (showIf) ne surligne rien.
        if (row.showIf && !row.showIf(active.values)) continue;
        const value = active.values[row.key];
        if (value?.items) items.push(...value.items);
        else if (value) items.push(value);
      }
    }
    onPicks(items);
  }

  // Les ids de faces/arêtes meurent à chaque rebuild. Le viewport vide
  // ses picks ; le panneau de propriétés doit faire de même — un Congé ouvert
  // ne doit pas appliquer des ids périmés après un Ctrl+Z.
  function invalidateSelections() {
    if (!active) return 0;
    let cleared = 0;
    for (const group of active.spec.groups) {
      for (const row of group.rows ?? []) {
        if (row.type !== "selection") continue;
        if (!selectionFilled(active.values[row.key])) continue;
        // Un corps, une surface gardent leur nom quand la géométrie change.
        // Une zone d'esquisse n'a qu'un numéro.
        if (objectZone(row) && !row.accepts?.includes("zone")) continue;
        active.values[row.key] = row.multiple ? { items: [] } : null;
        cleared++;
      }
    }
    if (cleared) {
      // Les valeurs par élément partent avec les éléments.
      for (const group of active.spec.groups) {
        for (const row of group.rows ?? []) {
          if (row.type === "radii") active.values[row.key] = {};
        }
      }
    }
    if (!cleared) return 0;
    render();
    changed();
    return cleared;
  }

  // ---------- rendering ----------

  function render() {
    const { spec } = active;
    panelEl.innerHTML = "";
    followNewZones();

    const head = el("div", "phead-main");
    const icon = document.createElement("img");
    icon.src = iconSrc(spec.icon);
    icon.alt = "";
    head.append(icon, el("span", "ptitle", spec.title));
    if (spec.onPreview) {
      const eye = el("button", previewOn ? "peye" : "peye off");
      eye.innerHTML = '<svg viewBox="0 0 20 14" aria-hidden="true">'
        + '<path d="M1 7c2.5-4 5.5-6 9-6s6.5 2 9 6c-2.5 4-5.5 6-9 6s-6.5-2-9-6z"/>'
        + '<circle cx="10" cy="7" r="2.6"/></svg>';
      eye.title = t("Aperçu : afficher ou masquer");
      eye.addEventListener("click", () => {
        previewOn = !previewOn;
        eye.classList.toggle("off", !previewOn);
        active.spec.onPreview(previewOn, { ...active.values });
      });
      head.append(eye);
    }
    if (spec.actions) {
      for (const action of spec.actions) {
        const btn = el("button", action.className ?? "pok", action.label);
        if (action.title) btn.title = t(action.title);
        btn.addEventListener("click", () => {
          const values = { ...active.values };
          const run = action.onClick;
          close(false, { silent: true });
          run?.(values);
        });
        head.append(btn);
      }
    }
    if (!spec.noApply) {
      const ok = el("button", "pok", "✓");
      ok.title = t("OK (Entrée)");
      ok.addEventListener("click", submit);
      head.append(ok);
    }
    const cancel = el("button",
      spec.noApply ? "pcancel pcancel-text" : "pcancel",
      spec.noApply ? "Fermer" : "✕");
    cancel.title = t(spec.noApply ? "Fermer (Échap)" : "Annuler (Échap)");
    cancel.addEventListener("click", () => close(false));
    head.append(cancel);
    panelEl.append(head);
    hintEl = el("div", "phint");
    hintEl.setAttribute("role", "status");
    panelEl.append(hintEl);
    updateHint();

    for (const group of spec.groups) {
      if (!groupShown(group, active.values)) continue;
      const box = el("div", "pgroup");
      const header = el("div", "phead");
      header.append(el("span", "", group.label), el("span", "parrow", "▾"));
      header.addEventListener("click", () =>
        box.classList.toggle("closed"));
      const body = el("div", "pbody");
      for (const row of group.rows ?? []) {
        const rendered = renderRow(row);
        if (rendered) body.append(rendered);
      }
      box.append(header, body);
      panelEl.append(box);
    }
    if (spec.note) panelEl.append(el("div", "pnote", spec.note));
  }

  /** Un clic sur une zone la rend active : la vue la remplit. */
  function focusable(box, row) {
    if (row.key === active.focus) box.classList.add("focused");
    box.addEventListener("click", () => {
      if (active.focus === row.key) return;
      active.focus = row.key;
      render();
    });
    return box;
  }

  /** Zone multiple de corps : un corps par ligne, retirable par sa croix
   *  — un corps fondu ne se voit plus à part dans la vue. Longue, la
   *  liste défile. */
  function renderBodyList(row, value) {
    const box = el("div", "pselect-box filled pbodies");
    if (value.items.length > 3) {
      const count = el("div", "pbodies-count");
      count.textContent = t(row.countText ?? "{n} corps",
        { n: value.items.length });
      box.append(count);
    }
    value.items.forEach((item, index) => {
      const line = el("div", "plist-item");
      const label = document.createElement("span");
      label.textContent = item.label ?? item.name;
      const remove = el("button", "pdel", "✕");
      remove.title = t("Retirer");
      remove.addEventListener("click", (event) => {
        event.stopPropagation();
        const items = value.items.filter((_, at) => at !== index);
        active.values[row.key] = { ...value, items };
        render();
        changed();
        reportPicks();
      });
      line.append(label, remove);
      box.append(line);
    });
    return box;
  }

  function renderRow(row) {
    const { values } = active;
    if (row.showIf && !row.showIf(values)) return null;
    if (row.type === "note") {
      const note = el("div", row.readonly ? "pnote readonly" : "pnote", row.text);
      if (row.onClick) {
        note.addEventListener("click", row.onClick);
      }
      return note;
    }

    if (row.type === "list") {
      const wrap = el("div", "plist");
      if (!row.items.length) {
        wrap.append(el("div", "pnote", row.empty ?? "— aucune —"));
      }
      for (const item of row.items) {
        const line = el("div",
          item.editable ? "plist-item editable"
            : item.onEdit ? "plist-item"
              : "plist-item readonly");
        const label = el("span", "", item.label);
        line.append(label);
        if (item.onEdit) {
          line.addEventListener("click", (event) => {
            if (event.target.closest(".pdel")) return;
            item.onEdit();
          });
        }
        if (item.onDelete) {
          const remove = el("button", "pdel", "✕");
          remove.title = "Supprimer";
          remove.addEventListener("click", (event) => {
            event.stopPropagation();
            item.onDelete();
          });
          line.append(remove);
        }
        wrap.append(line);
      }
      return wrap;
    }

    if (row.type === "points") return renderPoints(row);
    if (row.type === "radii") return renderRadii(row);
    if (row.type === "buttons") {
      const wrap = el("div", "prow pbuttons");
      for (const item of row.items) {
        const btn = el("button", "pbtn", item.label);
        if (item.title) btn.title = t(item.title);
        if (item.icon) {
          const img = document.createElement("img");
          img.src = iconSrc(item.icon);
          img.alt = "";
          btn.prepend(img);
        }
        btn.addEventListener("click", () => item.onClick?.({ ...active.values }));
        wrap.append(btn);
      }
      return wrap;
    }
    if (row.type === "segments") return renderSegments(row);

    if (row.type === "selection") {
      const box = el("div", "pselect-box");
      const value = values[row.key];
      if (row.multiple && objectZone(row) && selectionFilled(value)) {
        return focusable(renderBodyList(row, value), row);
      }
      focusable(box, row);
      if (!selectionFilled(value)) {
        box.textContent =
          t(row.hint ?? "Cliquez une face dans la zone graphique");
        return box;
      }
      if (value.items && value.items.every((i) => i.kind === "point")) {
        box.textContent = t("{n} position(s)", { n: value.items.length });
        if (row.coords) {
          box.classList.add("filled");
          return renderPositions(row, value, box);
        }
      } else if (value.items && value.items.every((i) => i.kind === "surfface")) {
        box.textContent = value.items.length <= 3
          ? value.items.map((i) => `${i.label} · ${t("Face {n}", { n: i.face })}`)
            .join(", ")
          : t("{n} faces", { n: value.items.length });
      } else if (value.kind === "surfface") {
        box.textContent = `${value.label} · ${t("Face {n}", { n: value.face })}`;
      } else if (value.items && value.items.every((i) => i.face != null)) {
        box.textContent = value.items.length <= 4
          ? value.items.map((i) => t("Face {n}", { n: i.face })).join(", ")
          : t("{n} faces", { n: value.items.length });
      } else if (value.items && (value.items.some((i) => i.kind === "boundary")
                 || (row.accepts ?? []).includes("boundary"))) {
        box.textContent = boundaryText(value.items, t);
      } else if (value.kind === "boundary") {
        box.textContent = boundaryText([value], t);
      } else if (value.kind === "vertex") {
        box.textContent = t("Sommet ({x} ; {y} ; {z})", {
          x: +value.x.toFixed(2), y: +value.y.toFixed(2),
          z: +value.z.toFixed(2) });
      } else if (value.kind === "surfpoint") {
        box.textContent = t("{s} — partie cliquée", { s: value.label });
      } else if (value.items && value.items.every((i) => i.kind === "body")) {
        // Corps à fondre : une liste, comme les fonctions.
        const labels = value.items.map((i) => i.label).join(", ");
        box.textContent = value.items.length <= 2 ? labels
          : t("{n} corps : ", { n: value.items.length }) + labels;
      } else if (value.items && value.items.every((i) => i.kind === "feature")) {
        // Fonctions à répéter : une liste, pas un ordre de profils.
        const labels = value.items.map((i) => i.label).join(", ");
        box.textContent = value.items.length <= 2 ? labels
          : t("{n} fonctions : ", { n: value.items.length }) + labels;
      } else if (value.items && row.unordered) {
        // Courbes guides : une liste, sans ordre.
        box.textContent = value.items.map((i) => i.label).join(", ");
      } else if (value.items) {
        box.textContent = value.items.length <= 2
          ? value.items.map((i) => i.label).join(" → ")
          : t("{n} profils : ", { n: value.items.length })
            + value.items.map((i) => i.label).join(" → ");
      } else if (value.kind === "otheredge") {
        box.textContent = `${value.label} · `
          + (value.edges.length <= 3
            ? value.edges.map((n) => t("Arête {n}", { n })).join(", ")
            : t("{n} arêtes", { n: value.edges.length }));
      } else if (value.kind === "otherface") {
        box.textContent = `${value.label} · `
          + t("Face {n}", { n: value.face });
      } else if (value.kind === "edges") {
        const faces = value.faces ?? [];
        const count = value.edges.length + faces.length;
        box.textContent = count <= 3
          ? [...value.edges.map((e) => t("Arête {n}", { n: e })),
             ...faces.map((f) => t("Face {n}", { n: f }))].join(", ")
          : !faces.length ? t("{n} arêtes", { n: value.edges.length })
            : t("{e} arête(s), {f} face(s)",
              { e: value.edges.length, f: faces.length });
      } else if (value.kind === "sketch" || value.kind === "surface"
                 || value.kind === "body" || value.kind === "datum"
                 || value.kind === "origin" || value.kind === "refaxis"
                 || value.kind === "refpoint") {
        box.textContent = value.label;
      } else if (value.kind === "asmface") {
        box.textContent = `${value.componentLabel} · `
          + t("Face {n}", { n: value.face + 1 });
      } else if (value.kind === "asmedge") {
        box.textContent = `${value.componentLabel} · `
          + t("Arête {n}", { n: value.edge + 1 });
      } else {
        box.textContent = t("Face {n}", { n: value.face });
      }
      box.classList.add("filled");
      return box;
    }

    const rowEl = el("div", "prow");
    if (row.type === "text") {
      // Texte libre : noms de cotes, valeurs OU expressions (« 2*Largeur »).
      const input = document.createElement("input");
      input.type = "text";
      input.value = values[row.key] ?? "";
      if (row.placeholder) input.placeholder = t(row.placeholder);
      input.addEventListener("input", () => {
        values[row.key] = input.value;
        changed();
      });
      rowEl.append(el("label", "", row.label), input);
      if (row.unit) rowEl.append(el("span", "punit", row.unit));
    } else if (row.type === "number") {
      const input = document.createElement("input");
      input.type = row.equation ? "text" : "number";
      input.value = values[row.key];
      input.dataset.key = row.key;
      if (row.equation) {
        // Un nombre ou une équation (equations.js) ; les flèches du
        // clavier changent le nombre, comme dans un champ numérique.
        input.title = t("Un nombre, ou une équation : 2*Variables.Largeur");
        input.classList.add("equation");
        input.addEventListener("keydown", (event) => {
          const next = stepped(input.value, event.key, row);
          if (next === null) return;
          event.preventDefault();
          input.value = next;
          input.dispatchEvent(new Event(row.lazy ? "change" : "input"));
        });
      } else {
        input.step = row.step ?? "any";
        if (row.min !== undefined) input.min = row.min;
      }
      input.addEventListener(row.lazy ? "change" : "input", () => {
        values[row.key] = input.value;
        changed();
      });
      rowEl.append(el("label", "", row.label), input);
      if (row.unit) rowEl.append(el("span", "punit", row.unit));
    } else if (row.type === "select") {
      // `adopt` : la valeur d'une autre rangée de même clé, ramenée à une
      // option de celle-ci.
      if (row.adopt && !row.options.some(([v]) => v === values[row.key])) {
        values[row.key] = row.adopt(values[row.key]);
      }
      const select = document.createElement("select");
      for (const [value, label, disabled] of row.options) {
        const option = document.createElement("option");
        option.value = value;
        option.disabled = !!disabled;
        option.textContent = t(label);
        select.append(option);
      }
      select.value = values[row.key];
      // La zone remplie l'emporte : la liste n'affiche aucun choix.
      if (row.clears && selectionFilled(values[row.clears])) {
        select.selectedIndex = -1;
      }
      select.addEventListener("change", () => {
        values[row.key] = select.value;
        if (row.clears) values[row.clears] = null;
        if (row.resets) values[row.resets] = null;
        render(); // showIf rows may appear/disappear
        changed();
      });
      if (row.label) rowEl.append(el("label", "", row.label));
      rowEl.append(select);
    } else if (row.type === "check") {
      const input = document.createElement("input");
      input.type = "checkbox";
      input.checked = !!values[row.key];
      input.addEventListener("change", () => {
        values[row.key] = input.checked;
        render(); // showIf rows may appear/disappear
        changed();
      });
      const label = el("label", "pcheck", row.label);
      label.prepend(input);
      rowEl.append(label);
    }
    return rowEl;
  }

  // Congé à plusieurs rayons : une ligne par arête ou face choisie, avec
  // son rayon. Vide, elle prend le rayon commun, écrit en gris. Une arête
  // a aussi un rayon de fin : rempli, l'arrondi varie d'un bout à l'autre.
  function renderRadii(row) {
    const wrap = el("div", "plist ppoints");
    const items = pickedElements(active.values[row.of]);
    if (!items.length) {
      wrap.append(el("div", "pnote",
        row.empty ?? "Choisissez d'abord des arêtes"));
    }
    for (const item of items) {
      const line = el("div", "plist-item ppoint");
      const name = el("span", "ppoint-name");
      name.textContent = t(item.kind === "face" ? "Face {n}" : "Arête {n}",
                           { n: item.id });
      const field = (key, placeholder, title) => {
        const input = document.createElement("input");
        input.type = "text";
        input.inputMode = "decimal";
        input.className = "ppoint-coord";
        input.dataset.key = `${row.key}:${key}`;
        input.placeholder = placeholder;
        input.value = active.values[row.key]?.[key] ?? "";
        input.title = title;
        input.addEventListener("input", () => {
          active.values[row.key] = { ...active.values[row.key],
                                     [key]: input.value };
          changed();
        });
        return input;
      };
      const start = field(item.key, String(active.values[row.base] ?? ""),
                          t(row.common ?? "Vide : le rayon commun"));
      start.dataset.base = row.base;
      line.append(name, start);
      if (item.kind === "edge") {
        line.append(el("span", "punit", "→"),
                    field(`${item.key}-end`, t("Fin"),
                          t("Vide : le même rayon jusqu'au bout")));
      }
      line.append(el("span", "punit", "mm"));
      wrap.append(line);
    }
    return wrap;
  }

  // Positions d'un perçage : sous la zone, une ligne par point avec ses
  // deux coordonnées dans le plan de la face. Une valeur retapée devient
  // une cote (comme un point coté dans les modeleurs courants).
  function renderPositions(row, value, box) {
    const wrap = el("div", "ppositions");
    wrap.append(box);
    const list = el("div", "plist ppoints");
    value.items.forEach((item, index) => {
      const axes = planeAxes(item.normal);
      if (!axes) return;
      const line = el("div", "plist-item ppoint");
      line.append(el("span", "ppoint-name", `P${index + 1}`));
      for (const axis of axes) {
        const name = ["X", "Y", "Z"][axis];
        const coord = item[name.toLowerCase()];
        line.append(el("span", "punit", name));
        const input = document.createElement("input");
        input.type = "text";
        input.inputMode = "decimal";
        input.className = "ppoint-coord";
        input.title = name;
        input.dataset.axis = name;
        input.value = String(Math.round(coord * 1000) / 1000);
        input.addEventListener("change", () => {
          const parsed = Number(input.value.replace(",", "."));
          if (!Number.isFinite(parsed)) {
            input.value = String(Math.round(coord * 1000) / 1000);
            return;
          }
          const current = active.values[row.key];
          active.values[row.key] = { ...current,
            items: movePosition(current.items, index, axis, parsed) };
          changed();
          reportPicks();
        });
        line.append(input);
      }
      line.append(el("span", "punit", "mm"));
      list.append(line);
    });
    if (list.childElementCount) wrap.append(list);
    return wrap;
  }

  // Liste de points x, y, z : chaque coordonnée se corrige au clavier,
  // ✕ retire le point. Les clics de la vue en ajoutent (« point3d »).
  function renderPoints(row) {
    const wrap = el("div", "plist ppoints");
    const list = active.values[row.key] ?? [];
    if (!list.length) {
      wrap.append(el("div", "pnote",
        row.empty ?? "Cliquez des points dans la zone graphique"));
    }
    list.forEach((point, index) => {
      const chosen = row.selectKey && active.values[row.selectKey] === index;
      const line = el("div", chosen ? "plist-item ppoint chosen" : "plist-item ppoint");
      const linked = row.linksKey && (active.values[row.linksKey] ?? [])[index];
      const head = row.head ?? 0;
      const name = el("span", "ppoint-name", head
        ? (row.headText?.(point) ?? point.slice(0, head).join(", "))
        : linked ? `P${index + 1}⛓` : `P${index + 1}`);
      if (linked) name.title = t("Lié à la géométrie — suit la pièce");
      if (row.selectKey) {
        name.classList.add("pick");
        name.addEventListener("click", () => {
          active.values[row.selectKey] = chosen ? null : index;
          render();
          changed();
        });
      }
      line.append(name);
      point.forEach((coord, axis) => {
        if (axis < head) return;
        const input = document.createElement("input");
        input.type = "text";
        input.inputMode = "decimal";
        input.className = "ppoint-coord";
        input.value = typeof coord === "string" ? coord
          : String(Math.round(coord * 1000) / 1000);
        input.title = row.titles ? row.titles[axis - head] ?? ""
          : axis < 3 ? ["X", "Y", "Z"][axis] : t(row.extra?.label ?? "");
        input.addEventListener("change", () => {
          const formula = row.equation && isEquation(input.value)
            && (row.typed || axis >= 3);
          const parsed = formula ? input.value.trim()
            : Number(input.value.replace(",", "."));
          if (!formula && !Number.isFinite(parsed)) {
            input.value = String(point[axis]);
            return;
          }
          const next = (active.values[row.key] ?? []).map((p) => [...p]);
          next[index][axis] = parsed;
          active.values[row.key] = next;
          if (linked && axis < 3) {
            // Une coordonnée retapée : le point quitte la géométrie.
            const links = [...(active.values[row.linksKey] ?? [])];
            links[index] = null;
            active.values[row.linksKey] = links;
          }
          changed();
        });
        line.append(input);
      });
      const remove = el("button", "pdel", "✕");
      remove.title = t("Retirer le point");
      remove.addEventListener("click", () => {
        const next = [...(active.values[row.key] ?? [])];
        next.splice(index, 1);
        active.values[row.key] = next;
        for (const key of [row.linksKey, row.tangentsKey]) {
          if (!key) continue;
          const parallel = [...(active.values[key] ?? [])];
          parallel.splice(index, 1);
          active.values[key] = parallel;
        }
        if (row.selectKey) active.values[row.selectKey] = null;
        render();
        changed();
      });
      line.append(remove);
      wrap.append(line);
    });
    if (row.addLabel) {
      const add = el("button", "pbtn", row.addLabel);
      add.addEventListener("click", () => {
        const now = active.values[row.key] ?? [];
        const last = now[now.length - 1];
        active.values[row.key] = [...now.map((p) => [...p]),
          last ? [...last] : [...(row.addRow ?? [0, 0, 0])]];
        render();
        changed();
      });
      wrap.append(add);
    }
    return wrap;
  }

  // Règles des segments d'une esquisse 3D : axe et longueur. Une
  // longueur vide laisse le segment libre (sa longueur actuelle en gris).
  function renderSegments(row) {
    const wrap = el("div", "plist psegments");
    const pts = active.values[row.pointsKey] ?? [];
    const rules = active.values[row.key] ?? [];
    if (pts.length < 2) {
      wrap.append(el("div", "pnote", "Au moins deux points"));
      return wrap;
    }
    const update = (index, patchRule) => {
      const next = [...(active.values[row.key] ?? [])];
      while (next.length < pts.length - 1) next.push({ axis: "", length: null });
      next[index] = { ...next[index], ...patchRule };
      active.values[row.key] = next;
      changed();
    };
    for (let i = 0; i + 1 < pts.length; i++) {
      const rule = rules[i] ?? { axis: "", length: null };
      const [a, b] = [pts[i], pts[i + 1]];
      const length = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]);
      const line = el("div", "plist-item ppoint");
      line.append(el("span", "ppoint-name", `S${i + 1}`));
      const axis = document.createElement("select");
      axis.className = "ppoint-coord";
      axis.title = t("Axe imposé");
      for (const [value, label] of [["", "—"], ["X", "X"], ["Y", "Y"],
        ["Z", "Z"]]) {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = label;
        axis.append(option);
      }
      axis.value = rule.axis ?? "";
      axis.addEventListener("change", () => update(i, { axis: axis.value }));
      const size = document.createElement("input");
      size.type = "text";
      size.inputMode = "decimal";
      size.className = "ppoint-coord";
      size.title = t("Longueur cotée (vide : libre)");
      size.placeholder = String(Math.round(length * 100) / 100);
      size.value = rule.length == null ? "" : String(rule.length);
      size.addEventListener("change", () => {
        const text = size.value.trim().replace(",", ".");
        const parsed = Number(text);
        if (text !== "" && !(Number.isFinite(parsed) && parsed > 0)) {
          size.value = rule.length == null ? "" : String(rule.length);
          return;
        }
        update(i, { length: text === "" ? null : parsed });
      });
      const turn = document.createElement("input");
      turn.type = "text";
      turn.inputMode = "decimal";
      turn.className = "ppoint-coord";
      turn.title = t("Angle avec le segment d'avant (vide : libre)");
      turn.placeholder = "°";
      turn.disabled = i === 0;
      turn.value = rule.angle == null ? "" : String(rule.angle);
      turn.addEventListener("change", () => {
        const text = turn.value.trim().replace(",", ".");
        const parsed = Number(text);
        if (text !== "" && !(Number.isFinite(parsed) && parsed >= 0
                             && parsed <= 180)) {
          turn.value = rule.angle == null ? "" : String(rule.angle);
          return;
        }
        update(i, { angle: text === "" ? null : parsed });
      });
      line.append(axis, turn, size, el("span", "punit", "mm"));
      wrap.append(line);
    }
    return wrap;
  }

  return {
    open,
    close: (opts) => close(false, opts),
    /** Une zone de sélection accepte ce genre de choix. */
    accepts: (kind) => active !== null
      && (selectionRows(kind).length > 0
          || (kind === "point3d" && findPointsRow() !== null)),
    /** Le clic désigne un sommet : une zone de sommet est visible, et la
     *  zone active n'attend pas autre chose (une face, un corps). */
    wantsVertex: () => {
      if (!active || !selectionRows("vertex").length) return false;
      const turn = turnZone(shownZones(), active.values, active.focus);
      if (turn) return turn.accepts.includes("vertex");
      const focused = shownZones().find((row) => row.key === active.focus);
      return !focused || (focused.accepts ?? ["face"]).includes("vertex");
    },
    /** Le clic désigne un composant entier : sa zone est active, ou seule. */
    pickingComponents: () => {
      const zones = shownZones();
      const zone = zones.find((row) => row.key === active.focus)
        ?? (zones.length === 1 ? zones[0] : null);
      return !!zone?.accepts?.includes("component");
    },
    /** Une zone de plusieurs arêtes (`edgeSet`) prend les clics : le
     *  clic simple ajoute ou retire l'arête. */
    collectsEdges: () => active !== null
      && selectionRows("edges").some((row) => row.edgeSet),
    /** La vue vise des corps entiers (`bodyPicking`). */
    pickingBodies: () => active !== null
      && bodyPicking(shownZones(), active.focus),
    /** La case de zones d'esquisse visible : son esquisse, et si elle
     *  prend les clics (aucune autre case n'est active). Null sans. */
    sketchZoneRow: () => {
      const row = shownZones().find((r) => r.accepts?.includes("zone"));
      return row ? { sketch: row.sketch,
                     focused: !active.focus || active.focus === row.key }
        : null;
    },
    /** … et un solide d'un corps qui en garde plusieurs. */
    pickingSolids: () => active !== null
      && selectionRows("body").some((row) => row.solids),
    /** Parmi `kinds`, celui qu'attend la première zone vide (dans
     *  l'ordre du panneau), ou null. */
    firstNeeded: (kinds) => {
      for (const group of active?.spec.groups ?? []) {
        if (!groupShown(group, active.values)) continue;
        for (const row of group.rows ?? []) {
          if (row.type !== "selection") continue;
          if (row.showIf && !row.showIf(active.values)) continue;
          if (selectionFilled(active.values[row.key])) continue;
          const kind = kinds.find((k) => (row.accepts ?? ["face"]).includes(k));
          if (kind) return kind;
        }
      }
      return null;
    },
    /** Une zone de sélection VIDE attend ce genre de choix. */
    needs: (kind) => selectionRows(kind).some(
      (row) => !selectionFilled(active.values[row.key])),
    /** Tab depuis la vue : la première valeur à taper du panneau (la
     *  dernière avec `last`). Faux sans panneau ouvert ni valeur. */
    focusValue(last = false) {
      if (!active) return false;
      const fields = [...panelEl.querySelectorAll(VALUE_FIELD)]
        .filter((field) => !field.disabled && field.offsetParent !== null);
      takeFocus(fields.at(last ? -1 : 0));
      return fields.length > 0;
    },
    /** OK, comme le bouton ✓ — sans effet sur un panneau d'information. */
    apply: () => { if (active && !active.spec.noApply) submit(); },
    notifyPick,
    addPicks,
    invalidateSelections,
    /** Change des valeurs sans redessiner le panneau (pendant un glisser
     *  dans la vue, ou pour une valeur cachée) : onChange suit. */
    assign(values) {
      if (!active) return;
      active.values = { ...active.values, ...values };
      changed();
    },
    /** Remet des valeurs dans le panneau ouvert (après un refus du moteur,
     *  ou tirées dans la vue : `live`). */
    restore(values, { live = false } = {}) {
      if (!active) return;
      active.values = { ...active.values, ...values };
      render();
      changed({ live });
    },
    get active() { return active !== null; },
    /** Un panneau de commande (avec OK) est ouvert. */
    get applicable() { return active !== null && !active.spec.noApply; },
  };
}
