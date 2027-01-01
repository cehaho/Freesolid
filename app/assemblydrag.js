// Glisser une pièce d'assemblage en respectant ses contraintes : le calcul,
// sans affichage. Des corps rigides, des équations de liaison, et le
// curseur comme simple souhait : les contraintes passent toujours avant.
//
// Méthode : moindres carrés amortis (Gauss-Newton), dérivées exactes. Les
// butées sont des équations qui n'existent que lorsqu'on les dépasse.
// Le moteur (`joint.drive`, engine/jointdrive.py) donne les repères des
// liaisons ; ce qu'il ne donne pas (engrenages, vis…) attend le lâcher.

const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const scale = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
const cross = (a, b) => [
  a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = (a) => Math.sqrt(dot(a, a));
const AXES = [[1, 0, 0], [0, 1, 0], [0, 0, 1]];

/** Poids du curseur face aux contraintes, et de « sans tourner » face au
 *  curseur. */
const PULL = 0.03;
const KEEP_TURN = 0.001;
/** Part du curseur qui vaut dans la profondeur de la vue : à l'écran, la
 *  pièce reste sous la souris ; vers l'observateur, presque libre. */
const DEPTH = 0.05;
/** Au-delà, une position calculée n'est pas montrée (mm). */
const HELD = 1e-3;
const MAX_TURN = 0.3; // par itération, en radians

// Quaternions [x, y, z, w].
export function quatMul(a, b) {
  return [
    a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1],
    a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0],
    a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3],
    a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2]];
}
const quatInv = (q) => [-q[0], -q[1], -q[2], q[3]];
export function rotate(q, v) {
  const t = scale(cross(q, v), 2);
  return add(add(v, scale(t, q[3])), cross(q, t));
}
/** Quaternion d'un vecteur rotation (axe × angle en radians). */
export function quatFromTurn(w) {
  const angle = norm(w);
  if (angle < 1e-12) return [w[0] / 2, w[1] / 2, w[2] / 2, 1];
  const k = Math.sin(angle / 2) / angle;
  return [w[0] * k, w[1] * k, w[2] * k, Math.cos(angle / 2)];
}
/** Vecteur rotation, le plus court, d'un quaternion. */
function turnOf(q) {
  const s = q[3] < 0 ? -1 : 1;
  const n = Math.hypot(q[0], q[1], q[2]);
  if (n < 1e-12) return [0, 0, 0];
  const k = s * 2 * Math.atan2(n, s * q[3]) / n;
  return [q[0] * k, q[1] * k, q[2] * k];
}
const unit = (q) => {
  const n = Math.hypot(...q);
  return q.map((v) => v / n);
};
/** Lacet, tangage, roulis du moteur (degrés) en quaternion. */
export function quatFromEuler([yaw, pitch, roll]) {
  const half = (axis, deg) => quatFromTurn(scale(axis, deg * Math.PI / 180));
  return unit(quatMul(quatMul(half(AXES[2], yaw), half(AXES[1], pitch)),
    half(AXES[0], roll)));
}

const place = (body, p) => add(body.p, rotate(body.q, p));
const toLocal = (body, p) => rotate(quatInv(body.q), sub(p, body.p));
const dirToLocal = (body, d) => rotate(quatInv(body.q), d);

/** Écart signé hors de [low, high] ; `null` : pas de butée. */
export function beyond(value, [low, high]) {
  if (low != null && value < low) return value - low;
  if (high != null && value > high) return value - high;
  return 0;
}

/** Liaison du moteur, ramenée aux repères de ses deux corps. */
function readJoint(drive, bodies) {
  const [a, b] = drive.ends.map((end) => bodies.get(end.component));
  if (!a || !b || a === b) return null;
  const [ea, eb] = drive.ends;
  const gap = sub(eb.origin, ea.origin);
  const joint = {
    kind: drive.kind, a, b,
    pa: toLocal(a, ea.origin), pb: toLocal(b, eb.origin),
    // Repère de la première pièce, et le même vu de la seconde.
    axesA: [ea.x, cross(ea.z, ea.x), ea.z].map((d) => dirToLocal(a, d)),
    sameB: [ea.x, cross(ea.z, ea.x), ea.z].map((d) => dirToLocal(b, d)),
    zb: dirToLocal(b, eb.z), xb: dirToLocal(b, eb.x),
    cos: dot(ea.z, eb.z),
    // Les valeurs tenues sont celles du départ : la liaison y est juste.
    along: dot(gap, ea.z), alongB: dot(gap, eb.z),
    apart: norm(sub(gap, scale(ea.z, dot(gap, ea.z)))),
    sliding: drive.sliding, turning: null, turned: 0,
  };
  if (drive.kind === "fixed") joint.pb = toLocal(b, ea.origin);
  if (joint.sliding) {
    // Déjà hors de sa butée : la pièce peut y revenir, pas s'en éloigner.
    joint.sliding = widen(joint.sliding, joint.along);
  }
  if (drive.turning) {
    const rad = drive.turning.map((v) => (v == null ? null : v * Math.PI / 180));
    joint.turned = angleOf(joint);
    // L'angle est connu à un tour près : celui qui tombe dans la butée.
    const turns = [0, 2 * Math.PI, -2 * Math.PI].map((t) => joint.turned + t);
    joint.turned = turns.reduce((best, v) => (
      Math.abs(beyond(v, rad)) < Math.abs(beyond(best, rad)) ? v : best));
    joint.turning = widen(rad, joint.turned);
  }
  return joint;
}

function widen([low, high], value) {
  return [low == null ? null : Math.min(low, value),
    high == null ? null : Math.max(high, value)];
}

function angleOf(joint) {
  const x = rotate(joint.b.q, joint.xb);
  return Math.atan2(dot(x, rotate(joint.a.q, joint.axesA[1])),
    dot(x, rotate(joint.a.q, joint.axesA[0])));
}

/** Angle suivi sans saut d'un tour, depuis le dernier retenu. */
function followedAngle(joint) {
  const step = angleOf(joint) - joint.turned;
  return joint.turned + step - 2 * Math.PI * Math.round(step / (2 * Math.PI));
}

/** Écrit les équations d'une liaison : `row(valeur, [corps, dT, dR]…)`,
 *  où dT et dR sont les dérivées par rapport au déplacement et à la
 *  rotation du corps. `size` met les angles à l'échelle des longueurs. */
function jointRows(joint, size, row) {
  const { a, b, kind } = joint;
  const [xa, ya, za] = joint.axesA.map((d) => rotate(a.q, d));
  const zb = rotate(b.q, joint.zb);
  const ra = rotate(a.q, joint.pa);
  const rb = rotate(b.q, joint.pb);
  const gap = sub(add(b.p, rb), add(a.p, ra));
  /** Cosinus entre une direction de chaque corps. */
  const angle = (da, db, value = 0) => {
    const turn = scale(cross(da, db), size);
    row((dot(da, db) - value) * size, [a, [0, 0, 0], turn],
      [b, [0, 0, 0], scale(turn, -1)]);
  };
  /** Écart des deux points le long d'une direction, portée par le premier
   *  corps, le second, ou fixe. */
  const reach = (d, value, carrier) => {
    const swing = cross(d, gap);
    let onA = scale(cross(ra, d), -1);
    let onB = cross(rb, d);
    if (carrier === a) onA = add(onA, swing);
    if (carrier === b) onB = add(onB, swing);
    row(dot(d, gap) - value, [a, scale(d, -1), onA], [b, d, onB]);
  };
  const aligned = () => {
    angle(xa, zb);
    angle(ya, zb);
  };
  const onAxis = () => {
    reach(xa, 0, a);
    reach(ya, 0, a);
  };
  const locked = () => {
    const [xb, , same] = joint.sameB.map((d) => rotate(b.q, d));
    angle(xa, same);
    angle(ya, same);
    angle(ya, xb);
  };
  if (kind === "fixed") {
    locked();
    AXES.forEach((d) => reach(d, 0, null));
  } else if (kind === "ball") {
    AXES.forEach((d) => reach(d, 0, null));
  } else if (kind === "slider") {
    locked();
    onAxis();
  } else if (kind === "revolute") {
    aligned();
    onAxis();
    reach(za, 0, a);
  } else if (kind === "cylindrical") {
    aligned();
    onAxis();
  } else if (kind === "parallel") {
    aligned();
  } else if (kind === "perpendicular") {
    angle(za, zb);
  } else if (kind === "angle") {
    if (Math.abs(joint.cos) > 1 - 1e-6) aligned();
    else angle(za, zb, joint.cos);
  } else if (kind === "planes") {
    aligned();
    reach(za, joint.along, a);
  } else if (kind === "plane-axis") {
    angle(za, zb);
    reach(za, joint.along, a);
  } else if (kind === "axis-plane") {
    angle(za, zb);
    reach(zb, joint.alongB, b);
  } else if (kind === "axes") {
    aligned();
    const across = sub(gap, scale(za, dot(gap, za)));
    const far = norm(across);
    if (joint.apart < 1e-6 || far < 1e-9) onAxis();
    else reach(scale(across, 1 / far), joint.apart, a);
  }
  if (joint.sliding) {
    const over = beyond(dot(za, gap), joint.sliding);
    if (over) reach(za, dot(za, gap) - over, a);
  }
  if (joint.turning) {
    const over = beyond(followedAngle(joint), joint.turning);
    if (over) {
      const turn = scale(za, size);
      row(over * size, [a, [0, 0, 0], scale(turn, -1)], [b, [0, 0, 0], turn]);
    }
  }
}

/** Ce que veut la souris : amener un point, ou tourner la pièce. */
function goalRows(goal, size, row) {
  const { body, point, target, turn, from, sight } = goal;
  if (turn) {
    const off = turnOf(quatMul(body.q, quatInv(turn)));
    AXES.forEach((d, i) => row(off[i] * size * PULL,
      [body, [0, 0, 0], scale(d, size * PULL)]));
    // Autour de son centre, tant que rien ne l'en empêche.
    pull(body, point, target, PULL / 10, row);
    return;
  }
  pull(body, point, target, PULL, row, sight);
  const off = turnOf(quatMul(body.q, quatInv(from)));
  AXES.forEach((d, i) => row(off[i] * size * KEEP_TURN,
    [body, [0, 0, 0], scale(d, size * KEEP_TURN)]));
}

function pull(body, point, target, weight, row, sight = null) {
  const arm = rotate(body.q, point);
  const off = sub(add(body.p, arm), target);
  screenAxes(sight).forEach((d, i) => {
    const k = sight && i === 2 ? weight * DEPTH : weight;
    row(dot(d, off) * k, [body, scale(d, k), scale(cross(arm, d), k)]);
  });
}

/** Deux directions de l'écran, puis celle du regard (`null` : X, Y, Z). */
function screenAxes(sight) {
  if (!sight) return AXES;
  const side = cross(sight, Math.abs(sight[0]) < 0.7 ? AXES[0] : AXES[1]);
  const right = scale(side, 1 / norm(side));
  return [right, cross(sight, right), sight];
}

/** Résout A·x = b (A symétrique définie positive, rangée par lignes). */
function cholesky(A, b, n) {
  for (let j = 0; j < n; j++) {
    let d = A[j * n + j];
    for (let k = 0; k < j; k++) d -= A[j * n + k] ** 2;
    if (!(d > 0)) return null;
    d = Math.sqrt(d);
    A[j * n + j] = d;
    for (let i = j + 1; i < n; i++) {
      let s = A[i * n + j];
      for (let k = 0; k < j; k++) s -= A[i * n + k] * A[j * n + k];
      A[i * n + j] = s / d;
    }
  }
  for (let i = 0; i < n; i++) {
    for (let k = 0; k < i; k++) b[i] -= A[i * n + k] * b[k];
    b[i] /= A[i * n + i];
  }
  for (let i = n - 1; i >= 0; i--) {
    for (let k = i + 1; k < n; k++) b[i] -= A[k * n + i] * b[k];
    b[i] /= A[i * n + i];
  }
  return b;
}

/** Une itération : équations, système, pas. Rend l'écart d'avant le pas et
 *  la longueur du pas. */
function iterate(state, goal) {
  const { free, joints, size } = state;
  const n = free.length * 6;
  const A = new Float64Array(n * n);
  const b = new Float64Array(n);
  let worst = 0;
  let hard = true;
  const row = (value, ...parts) => {
    if (hard) worst = Math.max(worst, Math.abs(value));
    const cells = [];
    for (const [body, move, turn] of parts) {
      if (body.at < 0) continue;
      for (let i = 0; i < 3; i++) {
        cells.push([body.at * 6 + i, move[i]],
          [body.at * 6 + 3 + i, turn[i] / size]);
      }
    }
    for (const [i, u] of cells) {
      if (!u) continue;
      b[i] -= u * value;
      for (const [j, v] of cells) A[i * n + j] += u * v;
    }
  };
  for (const joint of joints) jointRows(joint, size, row);
  hard = false;
  if (goal) goalRows(goal, size, row);
  for (let i = 0; i < n; i++) A[i * n + i] += goal ? 1e-6 : 1e-9;
  const x = cholesky(A, b, n);
  if (!x) return { worst: Infinity, step: 0 };
  let most = 0;
  for (let i = 0; i < n; i += 6) {
    most = Math.max(most, Math.hypot(x[i + 3], x[i + 4], x[i + 5]) / size);
  }
  const ratio = most > MAX_TURN ? MAX_TURN / most : 1;
  let step = 0;
  free.forEach((body, i) => {
    const d = Array.from(x.subarray(i * 6, i * 6 + 6), (v) => v * ratio);
    step = Math.max(step, Math.hypot(...d));
    body.p = add(body.p, d.slice(0, 3));
    body.q = unit(quatMul(
      quatFromTurn(scale(d.slice(3), 1 / size)), body.q));
  });
  return { worst, step };
}

/** Pire écart des contraintes, en mm (angles ramenés à `size`). */
function worstGap(state) {
  let worst = 0;
  for (const joint of state.joints) {
    jointRows(joint, state.size, (value) => {
      worst = Math.max(worst, Math.abs(value));
    });
  }
  return worst;
}

/** Prépare le glisser de `name`.
 *
 *  @param components ceux de l'arbre du moteur (position, rotation…)
 *  @param joints idem ; seuls ceux qui ont un `drive` comptent
 *  @param point le point saisi, dans l'assemblage
 *  @returns null si aucune contrainte ne retient la pièce, sinon
 *    `{ to(cible), turn(quaternion), moved(), linked }`. */
export function startDrag(components, joints, name, point) {
  const all = new Map(components.map((c) => [c.name, {
    name: c.name, p: [...c.position], q: quatFromEuler(c.rotation),
    fixed: !!(c.grounded || c.pattern), at: -1 }]));
  const known = (joints ?? []).filter((j) => j.drive)
    .map((j) => readJoint(j.drive, all)).filter(Boolean);
  const body = all.get(name);
  if (!body || body.fixed) return null;
  // Ce qui bouge avec elle : de liaison en liaison, sans traverser le fixe.
  const free = [body];
  body.at = 0;
  for (const one of free) {
    for (const j of known) {
      const other = j.a === one ? j.b : j.b === one ? j.a : null;
      if (!other || other.fixed || other.at >= 0) continue;
      other.at = free.length;
      free.push(other);
    }
  }
  const mine = known.filter((j) => j.a.at >= 0 || j.b.at >= 0);
  if (!mine.length) return null;
  const local = toLocal(body, point);
  // Taille du mécanisme : le plus grand bras, pour comparer mm et angles.
  const size = Math.max(10, norm(local),
    ...mine.flatMap((j) => [norm(j.pa), norm(j.pb)]));
  const state = { free, joints: mine, size };
  const start = new Map(free.map((one) => [one.name, { p: one.p, q: one.q }]));

  const save = () => free.map((one) => [one.p, one.q]);
  const restore = (saved) => free.forEach((one, i) => {
    [one.p, one.q] = saved[i];
  });

  /** À quel point le but n'est pas atteint. */
  const missing = (goal) => {
    let sum = 0;
    goalRows(goal, size, (value) => {
      sum += value * value;
    });
    return Math.sqrt(sum);
  };

  /** Un petit pas vers le but ; faux (et rien ne bouge) s'il échoue. */
  function advance(goal) {
    const saved = save();
    const before = missing(goal);
    for (let i = 0; i < 12; i++) {
      if (iterate(state, goal).step < 1e-3) break;
    }
    let gap = Infinity;
    for (let i = 0; i < 12; i++) {
      gap = iterate(state, null).worst;
      if (gap < 1e-8) break;
    }
    if (!(gap < 1e-6)) gap = worstGap(state);
    const held = gap < HELD;
    // Au point mort, tirer vers l'impossible ferait partir la pièce de côté.
    if (!held || missing(goal) > before + 1e-6) {
      restore(saved);
      return held;
    }
    for (const j of mine) if (j.turning) j.turned = followedAngle(j);
    return true;
  }

  return {
    size,
    /** Les pièces liées à celle-ci, elle comprise. */
    linked: free.map((one) => one.name),
    /** Amène le point saisi vers `target`, aussi près que possible ;
     *  `sight` (unitaire) : la direction du regard à cet endroit. */
    to(target, sight = null) {
      // Par étapes : un grand saut du curseur passerait à travers une butée.
      const from = place(body, local);
      const way = sub(target, from);
      const steps = Math.min(6, Math.max(1, Math.ceil(norm(way) / (size * 0.35))));
      for (let i = 1; i <= steps; i++) {
        if (!advance({ body, point: local, from: body.q, sight,
          target: add(from, scale(way, i / steps)) })) return false;
      }
      return true;
    },
    /** Tourne la pièce vers `quaternion` (depuis sa place de départ), le
     *  point saisi restant où il était si rien ne l'en empêche. */
    turn(quaternion) {
      const goal = quatMul(quaternion, start.get(name).q);
      const base = body.q;
      const way = turnOf(quatMul(goal, quatInv(base)));
      const steps = Math.min(8, Math.max(1, Math.ceil(norm(way) / 0.5)));
      for (let i = 1; i <= steps; i++) {
        if (!advance({ body, point: local, target: point,
          turn: unit(quatMul(quatFromTurn(scale(way, i / steps)), base)) })) {
          return false;
        }
      }
      return true;
    },
    /** Où sont les pièces, et de combien elles ont bougé depuis le départ :
     *  `{ component, position, rotation, shift, spin }`. */
    moved() {
      return free.map((one) => {
        const from = start.get(one.name);
        const spin = unit(quatMul(one.q, quatInv(from.q)));
        return { component: one.name, position: one.p, rotation: one.q,
          shift: sub(one.p, rotate(spin, from.p)), spin };
      });
    },
    /** Vrai si une pièce a quitté sa place de départ. */
    hasMoved: () => free.some((one) => {
      const from = start.get(one.name);
      return norm(sub(one.p, from.p)) > 1e-3
        || norm(turnOf(quatMul(one.q, quatInv(from.q)))) > 1e-5;
    }),
  };
}

/** Les copies d'une répétition suivent leur pièce d'origine : leurs
 *  mouvements, d'après ceux des pièces (`{ component, shift, spin }`). */
export function copyMoves(components, patterns, moves) {
  const frame = (name) => {
    const c = components.find((one) => one.name === name);
    return c && { p: c.position, q: quatFromEuler(c.rotation) };
  };
  const result = [];
  for (const { source, copies } of (patterns ?? []).flatMap((p) => p.sets)) {
    const move = [...moves, ...result].find((m) => m.component === source);
    const from = move && frame(source);
    if (!from) continue;
    for (const name of copies) {
      const copy = frame(name);
      if (!copy) continue;
      // De la pièce à sa copie : ce passage ne change pas.
      const q = quatMul(copy.q, quatInv(from.q));
      const p = sub(copy.p, rotate(q, from.p));
      const spin = quatMul(quatMul(q, move.spin), quatInv(q));
      result.push({ component: name, spin,
        shift: sub(add(rotate(q, move.shift), p), rotate(spin, p)) });
    }
  }
  return result;
}
