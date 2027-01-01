// Glisser une pièce d'assemblage en respectant ses contraintes : le calcul,
// sans affichage. Des corps rigides, des équations de liaison, et le
// curseur comme simple souhait : les contraintes passent toujours avant.
//
// Méthode : moindres carrés amortis (Gauss-Newton), dérivées exactes. Les
// butées sont des équations qui n'existent que lorsqu'on les dépasse.
// Le moteur (`joint.drive`, engine/jointdrive.py) donne les repères des
// liaisons ; ce qu'il ne donne pas attend le lâcher.
//
// Engrenages, courroie, crémaillère et vis couplent deux mouvements. Le
// solveur natif repart de zéro à chaque résolution : une pièce déplacée
// n'y entraîne jamais l'autre. Le couplage se fait donc ici seulement.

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
/** Itérations par pas ; une pièce démultipliée, qui fait plusieurs tours
 *  quand l'autre avance un peu, en demande davantage. */
const ROUNDS = 12;
const ROUNDS_COUPLED = 60;
const COUPLED = ["gears", "belt", "rackpinion", "screw"];
/** En deçà (mm), deux centres ne donnent pas de direction. */
const SAME_CENTER = 0.1;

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

/** Une direction perpendiculaire à `z`, unitaire. */
function besides(z) {
  const side = cross(z, Math.abs(z[0]) < 0.7 ? AXES[0] : AXES[1]);
  return scale(side, 1 / norm(side));
}
/** `d` sans sa part le long de `z` (unitaire). */
const across = (d, z) => sub(d, scale(z, dot(d, z)));

/** Sens à donner aux deux axes pour que deux roues au contact tournent en
 *  sens contraires : le même s'ils sont parallèles ; sinon, pour des roues
 *  coniques, du point où ils se croisent vers chaque roue. */
function facing(za, zb, gap) {
  const d = dot(za, zb);
  const open = 1 - d * d;
  if (open < 1e-6) return [1, d < 0 ? -1 : 1];
  return [(dot(gap, za) - d * dot(gap, zb)) / open > 0 ? -1 : 1,
    (d * dot(gap, za) - dot(gap, zb)) / open > 0 ? -1 : 1];
}

/** Liaison qui couple deux mouvements, ou null si ses axes ne s'y prêtent
 *  pas. `others` : les autres liaisons, qui disent laquelle tourne.
 *
 *  Chaque angle est celui d'une direction vue d'une pièce, autour de son
 *  axe : `{ body, axes, toward }`, où `toward` est l'autre pièce (la ligne
 *  des centres), une direction fixe, ou une direction portée par `by`. */
function readCouple(drive, bodies, others) {
  const [a, b] = drive.ends.map((end) => bodies.get(end.component));
  if (!a || !b || a === b) return null;
  // Sans un guidage de chaque côté, le couplage ne veut rien dire.
  const guided = (one) => one.fixed
    || others.some((j) => j.a === one || j.b === one);
  if (!guided(a) || !guided(b)) return null;
  const [ea, eb] = drive.ends;
  const [first, second] = drive.ratio;
  const joint = { kind: drive.kind, a, b, couple: true,
    pa: toLocal(a, ea.origin), pb: toLocal(b, eb.origin), spins: [] };
  const gap = sub(eb.origin, ea.origin);
  const spin = (body, z, x, more) => {
    const one = { body, turned: 0, zero: 0, ...more,
      axes: [x, cross(z, x), z].map((d) => dirToLocal(body, d)) };
    one.zero = spinAngle(joint, one).angle;
    joint.spins.push(one);
  };
  if (drive.kind === "gears" || drive.kind === "belt") {
    const ways = facing(ea.z, eb.z, gap);
    for (const [body, end, way, ratio] of [[a, ea, ways[0], first],
      [b, eb, ways[1], drive.kind === "belt" ? -second : second]]) {
      const z = scale(end.z, way);
      // Vus de la ligne des centres, les angles valent aussi pour un
      // satellite. Même axe : depuis une direction fixe.
      const centers = norm(across(gap, z)) > SAME_CENTER;
      const fixed = besides(z);
      spin(body, z, fixed, { ratio, fixed: centers ? null : fixed,
        way: body === a ? 1 : -1 });
    }
    return joint;
  }
  if (drive.kind === "screw") {
    // Filet à droite : un tour de la seconde l'avance d'un pas.
    joint.slide = dirToLocal(a, ea.z);
    const x = besides(ea.z);
    spin(a, ea.z, x, { ratio: -first / (2 * Math.PI),
      by: b, carried: dirToLocal(b, x) });
    joint.start = dot(gap, ea.z);
    return joint;
  }
  // Crémaillère : le pignon est la pièce qui a un pivot.
  const turns = (one) => others.some((j) => (j.a === one || j.b === one)
    && ["revolute", "cylindrical"].includes(j.kind));
  const swap = turns(a) && !turns(b);
  const [rack, pinion, er, ep] = swap ? [b, a, eb, ea] : [a, b, ea, eb];
  // Elle avance le long de sa glissière, sinon de la face choisie.
  const way = [
    ...others.filter((j) => j.kind === "slider" && (j.a === rack || j.b === rack))
      .map((j) => rotate(j.a.q, j.axesA[2])), er.z]
    .find((d) => Math.abs(dot(d, ep.z)) < 0.01);
  if (!way) return null;
  // De quel côté du pignon elle passe : cela fixe le sens.
  const side = across(across(sub(er.origin, ep.origin), ep.z), way);
  const sense = norm(side) > SAME_CENTER
    ? Math.sign(dot(way, cross(ep.z, side))) : 1;
  Object.assign(joint, { a: rack, b: pinion, slide: dirToLocal(rack, way),
    pa: toLocal(rack, er.origin), pb: toLocal(pinion, ep.origin),
    start: dot(sub(ep.origin, er.origin), way) });
  const x = besides(ep.z);
  spin(rack, ep.z, x, { ratio: sense * first,
    by: pinion, carried: dirToLocal(pinion, x) });
  return joint;
}

/** Angle (radians) de la direction suivie par `spin`, sa dérivée `slope`
 *  par rapport à cette direction, et `arm` : l'effet d'une rotation de la
 *  direction (l'opposé : d'une rotation de la pièce). */
function spinAngle(joint, spin) {
  const { a, b } = joint;
  const [x, y, z] = spin.axes.map((d) => rotate(spin.body.q, d));
  const u = spin.by ? rotate(spin.by.q, spin.carried) : spin.fixed
    ?? scale(sub(place(b, joint.pb), place(a, joint.pa)), spin.way);
  const flat = across(u, z);
  const slope = scale(cross(z, u), 1 / Math.max(dot(flat, flat), 1e-12));
  return { angle: Math.atan2(dot(u, y), dot(u, x)), slope, arm: cross(u, slope) };
}

/** Le même, suivi sans saut d'un tour et compté depuis le départ. */
function followSpin(joint, spin) {
  const now = spinAngle(joint, spin);
  const step = now.angle - spin.zero - spin.turned;
  now.angle = spin.turned + step
    - 2 * Math.PI * Math.round(step / (2 * Math.PI));
  return now;
}

/** L'équation d'un couplage, en mm : ce qui défile d'un côté défile de
 *  l'autre. */
function coupleRows(joint, row) {
  const { a, b } = joint;
  let value = 0;
  const parts = new Map([a, b].map((one) => [one, [[0, 0, 0], [0, 0, 0]]]));
  const push = (body, move, turn) => {
    const part = parts.get(body);
    part[0] = add(part[0], move);
    part[1] = add(part[1], turn);
  };
  const ra = rotate(a.q, joint.pa);
  const rb = rotate(b.q, joint.pb);
  /** L'effet du vecteur qui va du point de `a` à celui de `b`. */
  const between = (d) => {
    push(a, scale(d, -1), scale(cross(ra, d), -1));
    push(b, d, cross(rb, d));
  };
  for (const spin of joint.spins) {
    const { angle, slope, arm } = followSpin(joint, spin);
    value += spin.ratio * angle;
    push(spin.body, [0, 0, 0], scale(arm, -spin.ratio));
    if (spin.by) push(spin.by, [0, 0, 0], scale(arm, spin.ratio));
    else if (!spin.fixed) between(scale(slope, spin.ratio * spin.way));
  }
  if (joint.slide) {
    const d = rotate(a.q, joint.slide);
    const gap = sub(add(b.p, rb), add(a.p, ra));
    value += dot(d, gap) - joint.start;
    between(d);
    push(a, [0, 0, 0], cross(d, gap));
  }
  row(value, ...[...parts].map(([body, part]) => [body, ...part]));
}

/** Écrit les équations d'une liaison : `row(valeur, [corps, dT, dR]…)`,
 *  où dT et dR sont les dérivées par rapport au déplacement et à la
 *  rotation du corps. `size` met les angles à l'échelle des longueurs. */
function jointRows(joint, size, row) {
  if (joint.couple) {
    coupleRows(joint, row);
    return;
  }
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
    const aside = across(gap, za);
    const far = norm(aside);
    if (joint.apart < 1e-6 || far < 1e-9) onAxis();
    else reach(scale(aside, 1 / far), joint.apart, a);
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
  const { body, point, target, turn, from, sight, weight = PULL / 10 } = goal;
  if (turn) {
    const off = turnOf(quatMul(body.q, quatInv(turn)));
    AXES.forEach((d, i) => row(off[i] * size * PULL,
      [body, [0, 0, 0], scale(d, size * PULL)]));
    // Autour de son centre, tant que rien ne l'en empêche.
    pull(body, point, target, weight, row);
    return;
  }
  pull(body, point, target, PULL, row, sight);
  if (!from) return; // elle avance en tournant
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
  const damp = goal ? 1e-6 : 1e-9;
  for (let i = 0; i < n; i++) {
    // Une vis au pas fin fait des tours pour un mm : ne pas l'en retenir.
    A[i * n + i] += i % 6 > 2 && free[(i - i % 6) / 6].coupled ? 1e-11 : damp;
  }
  const x = cholesky(A, b, n);
  if (!x) return { worst: Infinity, step: 0, cut: false };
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
  for (const joint of joints) {
    for (const spin of joint.spins ?? []) {
      spin.turned = followSpin(joint, spin).angle;
    }
  }
  return { worst, step, cut: ratio < 1 };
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
  const drives = (joints ?? []).map((j) => j.drive).filter(Boolean);
  const plain = drives.filter((d) => !COUPLED.includes(d.kind))
    .map((d) => readJoint(d, all)).filter(Boolean);
  const known = [...plain, ...drives.filter((d) => COUPLED.includes(d.kind))
    .map((d) => readCouple(d, all, plain)).filter(Boolean)];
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

  const couples = mine.filter((j) => j.couple);
  for (const j of couples) j.a.coupled = j.b.coupled = true;
  const spins = couples.flatMap((j) => j.spins);
  const rounds = couples.length ? ROUNDS_COUPLED : ROUNDS;

  const save = () => [free.map((one) => [one.p, one.q]),
    spins.map((spin) => spin.turned)];
  const restore = ([places, turned]) => {
    free.forEach((one, i) => {
      [one.p, one.q] = places[i];
    });
    spins.forEach((spin, i) => {
      spin.turned = turned[i];
    });
  };

  /** Axe d'une pièce qui avance en tournant (vis et écrou sur un même axe),
   *  le point saisi ramené dessus ; null sinon. */
  const helix = (() => {
    const screw = couples.find((j) => j.kind === "screw"
      && (j.a === body || j.b === body));
    // Guidée par une glissière, elle avance sans tourner.
    const turns = screw && !mine.some((j) => j.kind === "slider"
      && (j.a === body || j.b === body));
    if (!turns || mine.some((j) => j.kind === "revolute"
      && (j.a === body || j.b === body))) return null;
    const z = rotate(screw.a.q, screw.slide);
    const origin = place(screw.b, screw.pb);
    const on = add(origin, scale(z, dot(sub(point, origin), z)));
    return { z, on, local: toLocal(body, on) };
  })();
  let pushed = null; // tirée le long de l'axe, et non tournée

  /** Le geste suit-il l'axe de la vis, à l'écran ? Tranché une fois. */
  function alongHelix(target, sight) {
    if (!helix) return false;
    if (pushed !== null) return pushed;
    const flat = (d) => (sight ? across(d, sight) : d);
    const way = flat(sub(target, point));
    const axis = flat(helix.z);
    const far = norm(axis) < 0.1 ? 0
      : Math.abs(dot(way, axis)) / norm(axis);
    const answer = far > norm(way) * Math.SQRT1_2;
    if (norm(way) > size * 0.02) pushed = answer;
    return answer;
  }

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
    for (let i = 0, full = 0; i < rounds && full < ROUNDS; i++) {
      const { step, cut } = iterate(state, goal);
      if (step < 1e-3) break;
      if (!cut) full += 1;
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
      // Une vis tirée le long de son axe : c'est l'axe qui suit le curseur,
      // le point saisi tourne autour.
      const push = alongHelix(target, sight);
      const held = push ? helix.local : local;
      const aim = push ? add(target, sub(helix.on, point)) : target;
      // Par étapes : un grand saut du curseur passerait à travers une butée.
      const from = place(body, held);
      const way = sub(aim, from);
      const steps = Math.min(6, Math.max(1, Math.ceil(norm(way) / (size * 0.35))));
      for (let i = 1; i <= steps; i++) {
        if (!advance({ body, point: held, from: push ? null : body.q, sight,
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
    /** Vrai si la pièce en entraîne une autre par engrenages, vis… */
    coupled: couples.length > 0,
    /** Amène la pièce à une position et une rotation données, aussi près
     *  que possible (panneau Déplacer). */
    pose(position, quaternion) {
      const from = place(body, local);
      const base = body.q;
      const way = sub(add(position, rotate(quaternion, local)), from);
      const spin = turnOf(quatMul(quaternion, quatInv(base)));
      const steps = Math.max(1, Math.ceil(norm(way) / (size * 0.35)),
        Math.ceil(norm(spin) / 0.5));
      for (let i = 1; i <= Math.min(steps, 60); i++) {
        const k = i / Math.min(steps, 60);
        if (!advance({ body, point: local, weight: PULL,
          target: add(from, scale(way, k)),
          turn: unit(quatMul(quatFromTurn(scale(spin, k)), base)) })) {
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
