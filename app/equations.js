// Équations dans les panneaux de création et de réédition.
//
// Les panneaux et leurs `values(v)` ne connaissent que des nombres. Ce
// module se met entre les deux : il affiche dans la rangée l'équation
// que le moteur garde (`params` de l'arbre : `{ key: "distances.0",
// value: 6, expr: "2*Variables.L" }`), et, à la lecture, remplace
// chaque équation par un nombre témoin, laisse `values(v)` faire son
// travail, puis remet l'équation là où le témoin est ressorti. Aucun
// panneau n'a donc à dire quelle rangée va avec quel réglage.

import { plainNumber } from "./num.js";

/** Rangs des nombres entiers dans ce que reçoit le moteur : un témoin y
 *  est un entier, qu'on ne cherche qu'à ces noms. */
const WHOLE = new Set(["count", "count2", "copies"]);

/** Un texte qui n'est pas un nombre : une équation. */
export function isEquation(value) {
  return typeof value === "string" && value.trim() !== ""
    && plainNumber(value) === null;
}

/** Le contraire d'une équation ; deux fois, elle revient telle quelle. */
export function negated(text) {
  const inner = /^-\((.*)\)$/.exec(text)?.[1];
  if (inner !== undefined) {
    let depth = 0;
    const whole = [...inner].every((c) => {
      depth += c === "(" ? 1 : c === ")" ? -1 : 0;
      return depth >= 0;
    });
    if (whole) return inner;
  }
  return `-(${text})`;
}

/** Les champs numériques des groupes : `{ id, row, get(v), set(v, x) }`.
 *  Les rangées de texte (`measureRow`) prennent déjà une équation : elles
 *  n'en sont que pour chercher (`probing`), ou quand le panneau n'y a mis
 *  qu'un nombre là où le moteur garde une équation (`driven`).
 *  Une rangée en vaut un ; un tableau de rayons, un par élément ; une
 *  liste de points tapés, un par coordonnée. `values` dit lesquels. */
function fieldsOf(groups, values, probing = false) {
  const found = new Map();
  for (const row of groups.flatMap((group) => group.rows ?? [])) {
    const { key } = row;
    if (row.type === "number") {
      found.set(key, { id: key, row, whole: row.step === 1,
        get: (v) => v[key], set: (v, x) => { v[key] = x; } });
    } else if (row.type === "text" && (probing || row.driven)) {
      found.set(key, { id: key, row, texts: true,
        get: (v) => v[key], set: (v, x) => { v[key] = x; } });
    } else if (row.type === "radii") {
      for (const name of Object.keys(values[key] ?? {})) {
        found.set(`${key}:${name}`, { id: `${key}:${name}`, row,
          texts: true, get: (v) => v[key]?.[name],
          set: (v, x) => { v[key] = { ...v[key], [name]: x }; } });
      }
    } else if (row.type === "points"
               && (row.typed || row.extra)) {
      // Des points cliqués : leur dernière colonne seule (une hauteur).
      (values[key] ?? []).forEach((point, i) => point.forEach((_, axis) => {
        if (!row.typed && axis < 3) return;
        found.set(`${key}:${i}:${axis}`, { id: `${key}:${i}:${axis}`, row,
          get: (v) => v[key]?.[i]?.[axis],
          set: (v, x) => {
            v[key] = v[key].map((p) => [...p]);
            v[key][i][axis] = x;
          } });
      }));
    }
  }
  return [...found.values()];
}

/** Les valeurs d'ouverture d'un panneau (la dernière rangée d'une clé
 *  l'emporte, comme dans panel.js). */
function openingValues(groups) {
  const values = {};
  for (const row of groups.flatMap((group) => group.rows ?? [])) {
    if (row.key) values[row.key] = row.value ?? null;
  }
  return values;
}

/** `[chemin, contenant, clé]` de chaque feuille, aux noms du moteur
 *  (engine/driven.py) : `radii.e3.radius`, `distances.0`. */
function* leaves(value, path = "") {
  for (const [key, item] of Object.entries(value ?? {})) {
    const named = Array.isArray(value) && item && typeof item === "object"
      ? Number.isInteger(item.edge) ? `e${item.edge}`
        : Number.isInteger(item.face) ? `f${item.face}` : key
      : key;
    const here = path ? `${path}.${named}` : named;
    if (item && typeof item === "object") yield* leaves(item, here);
    else yield [here, value, key];
  }
}

/** Le signe sous lequel `witness` se retrouve dans `leaf` : 1, -1 ou 0. */
function signOf(leaf, witness) {
  const number = typeof leaf === "string" ? plainNumber(leaf) : leaf;
  return number === witness ? 1 : number === -witness ? -1 : 0;
}

/** Un nombre près de `base`, donc valable là où `base` l'est, et que rien
 *  d'autre ne vaut. */
function witnessOf(field, base, rank) {
  if (field.whole) return Math.round(base) + 1 + rank;
  return base ? base * (1 - rank * 1e-6 - 1e-6) : (rank + 1) * 1e-6;
}

/** Remplace dans `out` chaque témoin par ce qu'il remplace ; une équation
 *  y prend la forme que lui donne `mark`. */
function restored(out, witnesses, mark) {
  for (const [path, holder, key] of [...leaves(out)]) {
    const whole = WHOLE.has(path.split(".").at(-1));
    for (const { field, witness, real } of witnesses) {
      if (!!field.whole !== whole) continue;
      const sign = signOf(holder[key], witness);
      if (!sign) continue;
      holder[key] = typeof real === "string"
        ? mark(sign > 0 ? real : negated(real)) : sign * real;
      break;
    }
  }
  return out;
}

/**
 * Le panneau de réédition d'une fonction, équations comprises.
 *
 * `params` : ses cotes (`get_params`) ; `groups` : les groupes du
 * panneau, dont les rangées reçoivent leur équation ; `build(v)` : les
 * valeurs `set_params` de sa réédition, nombres seuls.
 *
 * Rend `{ build, plain }` : `build(v)` avec les équations ; `plain(v)`,
 * la même saisie en nombres, pour ce qui se dessine pendant la frappe.
 * `mark(texte)` : ce que le moteur reçoit à la place d'un nombre ;
 * `numberOf(texte)` : la valeur d'une équation, si elle est connue.
 */
export function withEquations(params, groups, build, {
  mark = (text) => text, numberOf = () => null,
} = {}) {
  const opening = openingValues(groups);
  const known = fieldsOf(groups, opening, true);
  const initial = new Map(known.map((field) =>
    [field.id, plainNumber(field.get(opening))]));
  const shown = new Map(); // champ -> équation affichée à l'ouverture

  const driven = new Map((params ?? []).filter((p) => p.expr)
    .map((p) => [p.key, String(p.expr)]));
  if (driven.size) {
    known.forEach((field, rank) => {
      const base = initial.get(field.id);
      if (base === null) return;
      const witness = witnessOf(field, base, rank);
      const probe = structuredClone(opening);
      field.set(probe, field.texts ? String(witness) : witness);
      const out = build(probe);
      if (!out) return;
      for (const [path, holder, key] of leaves(out)) {
        const sign = signOf(holder[key], witness);
        const text = driven.get(path);
        if (!sign || text === undefined) continue;
        shown.set(field.id, sign > 0 ? text : negated(text));
      }
    });
  }
  const texts = structuredClone(opening);
  for (const field of known) {
    if (!shown.has(field.id)) continue;
    field.set(texts, shown.get(field.id));
    if (field.row.type === "text") field.row.driven = true;
  }
  for (const row of groups.flatMap((group) => group.rows ?? [])) {
    if (["number", "points"].includes(row.type)) row.equation = true;
    if (row.driven || (shown.size
        && ["number", "points", "radii"].includes(row.type))) {
      row.value = texts[row.key];
    }
  }

  /** Un nombre plausible pour ce champ : celui de son équation s'il est
   *  connu, sa valeur d'ouverture, sinon la valeur commune des éléments. */
  const near = (field, v, text) => numberOf(text) ?? initial.get(field.id)
    ?? plainNumber(v[field.row.base]) ?? initial.get(field.row.base) ?? 1;

  /** `v` où chaque champ de `swaps` a pris son nombre. */
  const swapped = (v, swaps) => {
    const out = { ...v };
    for (const field of known) {
      // « 6,5 » tapé dans une rangée : le nombre.
      const number = field.row.type === "number"
        && plainNumber(out[field.id]);
      if (typeof out[field.id] === "string" && typeof number === "number") {
        out[field.id] = number;
      }
    }
    for (const { field, witness } of swaps) {
      field.set(out, field.texts ? String(witness) : witness);
    }
    return out;
  };

  const read = (v) => {
    const kept = [];
    const changed = [];
    fieldsOf(groups, v).forEach((field, rank) => {
      const raw = field.get(v);
      const was = shown.get(field.id);
      if (!isEquation(raw)) {
        // Un nombre à la place d'une équation : à dire même s'il est le
        // même, sinon l'équation resterait.
        const number = plainNumber(raw);
        if (was === undefined || number === null) return;
        changed.push({ field, real: number,
                       witness: witnessOf(field, number, rank) });
        return;
      }
      const base = near(field, v, raw.trim());
      const item = { field, real: raw.trim(), base,
                     witness: witnessOf(field, base, rank) };
      (raw.trim() === was ? kept : changed).push(item);
    });
    return { kept, changed };
  };

  return {
    build(v) {
      const { kept, changed } = read(v);
      if (!kept.length && !changed.length) return build(swapped(v, []));
      // Les équations inchangées valent leur nombre : ce qui sort est ce
      // qui a changé.
      const asIs = kept.map(({ field, base }) => ({ field, witness: base }));
      const out = build(swapped(v, [...asIs, ...changed]));
      if (!out || !Object.keys(out).length || !kept.length) {
        return out && restored(out, changed, mark);
      }
      // Un réglage en bloc (les rayons d'un congé) emporte ses équations
      // inchangées : elles y reviennent.
      const whole = build(swapped(v, [...kept, ...changed])) ?? out;
      const mixed = Object.fromEntries(Object.keys(out).map((key) =>
        [key, key in whole ? whole[key] : out[key]]));
      return restored(mixed, [...kept, ...changed], mark);
    },
    plain(v) {
      const { kept, changed } = read(v);
      return swapped(v, [...kept.map(({ field, base }) =>
        ({ field, witness: base })), ...changed.map(({ field, base, real }) =>
        ({ field, witness: base ?? real }))]);
    },
  };
}

/** Le temps d'une frappe, avant de demander la valeur d'une équation. */
const TYPING_MS = 150;

/** Les valeurs des équations d'un panneau : `numberOf(texte)` rend celle
 *  qu'il connaît et demande les autres à `evaluate` (une promesse), puis
 *  appelle `changed`. Une équation refusée n'a pas de valeur. */
function equationValues(evaluate, changed) {
  const known = new Map();
  let wanted = null;
  let timer = null;
  return (text) => {
    if (known.has(text)) return known.get(text);
    wanted ??= new Set();
    wanted.add(text);
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const texts = [...wanted];
      wanted = null;
      await Promise.all(texts.map(async (item) => known.set(item,
        await evaluate(item).catch(() => null))));
      if (texts.some((item) => known.get(item) !== null)) changed();
    }, TYPING_MS);
    return null;
  };
}

/**
 * Le panneau de création d'une fonction : `build(v)` rend `{ op, params }`,
 * où une équation tapée part en `{ expr: texte }` (engine/drivencreation.py).
 *
 * Le panneau vérifie des nombres (un lamage plus large que son trou) :
 * `evaluate(texte)` donne celui d'une équation, `changed()` relit alors la
 * saisie. Rend aussi `plain(v)` (voir `withEquations`) et `typed(v)`, où
 * une équation est une case vide : pour une flèche de la vue, qui ne se
 * tire qu'au bout d'un nombre.
 */
export function creationEquations(groups, build,
                                  { evaluate, changed = () => {} } = {}) {
  let last = null; // dernière saisie lue, et la requête qu'elle a donnée
  const reread = () => {
    const { v, sent } = last;
    // La même requête : l'aperçu en cours est le bon.
    if (!sent || JSON.stringify(driven.build(v)) !== sent) changed();
  };
  const driven = withEquations([], groups, build, {
    mark: (expr) => ({ expr }),
    ...(evaluate ? { numberOf: equationValues(evaluate, reread) } : {}),
  });
  const numbers = groups.flatMap((group) => group.rows ?? [])
    .filter((row) => row.type === "number").map((row) => row.key);
  return {
    plain: driven.plain,
    build(v) {
      const built = driven.build(v);
      last = { v, sent: built && JSON.stringify(built) };
      return built;
    },
    typed: (v) => ({ ...v, ...Object.fromEntries(numbers
      .filter((key) => isEquation(v[key])).map((key) => [key, ""])) }),
  };
}

/** Ce que `creationEquations` attend du moteur et du panneau ouvert. */
export function equationSource(call, panel) {
  return {
    evaluate: async (text) =>
      (await call("equation_value", { text })).value,
    changed: () => panel.assign({}),
  };
}
