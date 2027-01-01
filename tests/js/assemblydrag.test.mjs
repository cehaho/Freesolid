import { describe, it } from "node:test";
import assert from "node:assert/strict";

import { beyond, copyMoves, quatFromEuler, rotate, startDrag } from "../../app/assemblydrag.js";

const X = [1, 0, 0];
const Y = [0, 1, 0];
const Z = [0, 0, 1];

const comp = (name, position, yaw = 0, more = {}) => (
  { name, position, rotation: [yaw, 0, 0], ...more });

/** Une liaison telle que le moteur la décrit, à un point de l'assemblage. */
const joint = (kind, a, b, origin, more = {}) => ({ drive: {
  kind, turning: null, sliding: null,
  ends: [{ component: a, origin, x: X, z: Z, ...more.a },
    { component: b, origin, x: X, z: Z, ...more.b }],
  ...more.drive } });

const near = (a, b, tol = 1e-3) => a.forEach((v, i) => assert.ok(
  Math.abs(v - b[i]) < tol, `${a} au lieu de ${b}`));

const at = (drag, name, local) => {
  const m = drag.moved().find((one) => one.component === name);
  const p = rotate(m.rotation, local);
  return p.map((v, i) => v + m.position[i]);
};

const deg = Math.PI / 180;
const arc = (radius, angle, z = 0) => [
  radius * Math.cos(angle * deg), radius * Math.sin(angle * deg), z];

const base = comp("base", [0, 0, 0], 0, { grounded: true });

describe("beyond", () => {
  it("donne l'écart signé hors des butées", () => {
    assert.equal(beyond(5, [0, 10]), 0);
    assert.equal(beyond(-2, [0, 10]), -2);
    assert.equal(beyond(12, [null, 10]), 2);
    assert.equal(beyond(-99, [null, 10]), 0);
  });
});

describe("startDrag", () => {
  it("laisse les pièces sans contrainte à la fenêtre", () => {
    assert.equal(startDrag([base, comp("b", [10, 0, 0])], [], "b", [10, 0, 0]), null);
    assert.equal(startDrag([base], [], "base", [0, 0, 0]), null);
    // Une liaison que la fenêtre ne sait pas tenir ne compte pas.
    assert.equal(startDrag([base, comp("b", [10, 0, 0])],
      [{ name: "g", drive: null }], "b", [10, 0, 0]), null);
  });

  it("fait tourner un levier autour de son pivot", () => {
    const drag = startDrag([base, comp("b", [0, 0, 0])],
      [joint("revolute", "base", "b", [0, 0, 0])], "b", [60, 0, 0]);
    // Le curseur sort du cercle et du plan : la pièce reste au plus près.
    assert.ok(drag.to([0, 90, 25]));
    near(at(drag, "b", [60, 0, 0]), [0, 60, 0], 0.1);
    near(at(drag, "b", [0, 0, 0]), [0, 0, 0], 1e-5);
  });

  it("reste sous le curseur dans une vue oblique", () => {
    const sight = [-1, 1, -1].map((v) => v / Math.sqrt(3));
    const drag = startDrag([base, comp("b", [0, 0, 0])],
      [joint("revolute", "base", "b", [0, 0, 0])], "b", [60, 0, 0]);
    for (let a = 5; a <= 80; a += 5) {
      // Le curseur, dans le plan de l'écran qui passe par le point saisi.
      const want = arc(60, a);
      const depth = want.reduce((s, v, i) => s + (v - [60, 0, 0][i]) * sight[i], 0);
      assert.ok(drag.to(want.map((v, i) => v - depth * sight[i]), sight));
    }
    near(at(drag, "b", [60, 0, 0]), arc(60, 80), 1);
  });

  it("arrête un pivot sur sa butée, même si le curseur la dépasse d'un coup", () => {
    const start = () => startDrag([base, comp("b", [0, 0, 0])],
      [joint("revolute", "base", "b", [0, 0, 0],
        { drive: { turning: [-30, 30] } })], "b", [60, 0, 0]);
    for (const angle of [80, 120, 175]) {
      const drag = start();
      assert.ok(drag.to(arc(60, angle)));
      near(at(drag, "b", [60, 0, 0]), arc(60, 30));
      assert.ok(drag.to(arc(60, -10)));
      near(at(drag, "b", [60, 0, 0]), arc(60, -10), 0.05);
    }
  });

  it("suit un pivot libre sur plusieurs tours, une butée au-delà d'un tour", () => {
    const drag = startDrag([base, comp("b", [0, 0, 0])],
      [joint("revolute", "base", "b", [0, 0, 0],
        { drive: { turning: [null, 400] } })], "b", [60, 0, 0]);
    for (let a = 10; a <= 500; a += 10) assert.ok(drag.to(arc(60, a)));
    near(at(drag, "b", [60, 0, 0]), arc(60, 40));
  });

  it("glisse le long d'un axe entre ses butées, sans tourner", () => {
    const drag = startDrag([base, comp("b", [0, 0, 0])],
      [joint("slider", "base", "b", [0, 0, 0],
        { drive: { sliding: [0, 15] } })], "b", [20, 0, 0]);
    assert.ok(drag.to([30, 12, 9]));
    near(at(drag, "b", [20, 0, 0]), [20, 0, 9], 0.05);
    assert.ok(drag.to([20, 0, 40]));
    near(at(drag, "b", [20, 0, 0]), [20, 0, 15]);
    assert.ok(drag.to([20, 0, -40]));
    near(at(drag, "b", [20, 0, 0]), [20, 0, 0]);
  });

  it("laisse revenir une pièce posée au-delà de sa butée", () => {
    const drag = startDrag([base, comp("b", [0, 0, 20])],
      [joint("cylindrical", "base", "b", [0, 0, 0], {
        b: { origin: [0, 0, 20] }, drive: { sliding: [0, 15] } })],
      "b", [0, 0, 20]);
    assert.ok(drag.to([0, 0, 30]));
    near(at(drag, "b", [0, 0, 0]), [0, 0, 20]);
    assert.ok(drag.to([0, 0, 5]));
    near(at(drag, "b", [0, 0, 0]), [0, 0, 5], 0.05);
  });

  it("garde deux faces plaquées, sans tourner la pièce", () => {
    const drag = startDrag([base, comp("b", [0, 0, 10], 35)],
      [joint("planes", "base", "b", [0, 0, 10], { b: { z: [0, 0, -1] } })],
      "b", [0, 0, 10]);
    assert.ok(drag.to([30, -20, 50]));
    const [b] = drag.moved();
    near(b.position, [30, -20, 10], 0.05);
    near(b.rotation, quatFromEuler([35, 0, 0]), 1e-4);
  });

  it("tient une distance entre axes, et une tangence", () => {
    const axes = startDrag([base, comp("b", [40, 0, 0])],
      [joint("axes", "base", "b", [0, 0, 0], { b: { origin: [40, 0, 0] } })],
      "b", [40, 0, 0]);
    assert.ok(axes.to([0, 70, 5]));
    const [x, y, z] = at(axes, "b", [0, 0, 0]);
    assert.ok(Math.abs(Math.hypot(x, y) - 40) < 1e-5 && y > 39 && z > 4.9);
    const roll = startDrag([base, comp("b", [0, 0, 8])],
      [joint("plane-axis", "base", "b", [0, 0, 0],
        { b: { origin: [0, 0, 8], x: Z, z: X } })], "b", [0, 0, 8]);
    assert.ok(roll.to([12, 5, 30]));
    near(at(roll, "b", [0, 0, 0]), [12, 5, 8], 0.05);
  });

  it("emmène les pièces verrouillées et celles d'une rotule", () => {
    const drag = startDrag(
      [base, comp("b", [0, 0, 0]), comp("c", [60, 0, 5], 20), comp("d", [60, 0, 0])],
      [joint("revolute", "base", "b", [0, 0, 0]),
        joint("fixed", "b", "c", [60, 0, 5]),
        joint("ball", "c", "d", [80, 0, 0])], "b", [60, 0, 0]);
    assert.deepEqual(drag.linked, ["b", "c", "d"]);
    assert.ok(drag.to([0, 60, 0]));
    near(at(drag, "c", [0, 0, 0]), [0, 60, 5], 0.1);
    near(at(drag, "d", [20, 0, 0]), [0, 80, 0], 0.1);
    near(drag.moved()[1].rotation, quatFromEuler([110, 0, 0]), 2e-3);
  });

  /** Bielle-manivelle : manivelle 20, bielle 60, coulisseau sur X. */
  const crank = (angle, grab) => {
    const tilt = -Math.asin(20 * Math.sin(angle * deg) / 60) / deg;
    const pin = arc(20, angle);
    const end = pin.map((v, i) => v + arc(60, tilt)[i]);
    const parts = [base, comp("man", [0, 0, 0], angle),
      comp("bielle", pin, tilt), comp("coul", end)];
    const joints = [joint("revolute", "base", "man", [0, 0, 0]),
      joint("revolute", "man", "bielle", pin),
      joint("cylindrical", "bielle", "coul", end),
      joint("slider", "base", "coul", end, { a: { z: X, x: Y }, b: { z: X, x: Y } })];
    return startDrag(parts, joints, grab, grab === "man" ? pin : end);
  };

  it("suit une bielle-manivelle fermée sur trois tours, point mort compris", () => {
    for (const from of [0, 40]) {
      const drag = crank(from, "man");
      let last = null;
      for (let a = from + 6; a <= from + 1080; a += 6) {
        assert.ok(drag.to(arc(20, a)));
        near(at(drag, "man", [20, 0, 0]), arc(20, a), 0.05);
        const [x, y, z] = at(drag, "coul", [0, 0, 0]);
        near([y, z], [0, 0], 1e-5);
        near([x], [20 * Math.cos(a * deg)
          + Math.sqrt(3600 - (20 * Math.sin(a * deg)) ** 2)], 0.05);
        if (last !== null) assert.ok(Math.abs(x - last) < 3);
        last = x;
      }
    }
  });

  it("tire le coulisseau hors de son axe sans le faire sauter", () => {
    const drag = crank(40, "coul");
    for (let x = 73; x > 42; x -= 1) {
      assert.ok(drag.to([x, 15, 8]));
      near(at(drag, "coul", [0, 0, 0]), [x, 0, 0], 0.1);
    }
    assert.ok(drag.to([200, 0, 0]));
    assert.ok(at(drag, "coul", [0, 0, 0])[0] < 80.001);
  });

  it("au point mort, ne bouge pas vers l'impossible, mais repart", () => {
    const drag = crank(0, "coul");
    for (let x = 81; x < 120; x += 3) assert.ok(drag.to([x, 0, 0]));
    assert.equal(drag.hasMoved(), false);
    const pin = crank(0, "man");
    assert.ok(pin.to(arc(20, 15)));
    near(at(pin, "man", [20, 0, 0]), arc(20, 15), 0.2);
  });

  it("emmène les copies d'une répétition, tournées comme leur modèle", () => {
    const parts = [comp("s", [15, 0, 0]), comp("c1", [0, 15, 4], 90)];
    const turned = quatFromEuler([0, 0, 0]);
    const [move] = copyMoves(parts, [{ sets: [{ source: "s", copies: ["c1"] }] }],
      [{ component: "s", shift: [2, 0, 1], spin: turned }]);
    assert.equal(move.component, "c1");
    near(move.shift, [0, 2, 1], 1e-9);
    assert.deepEqual(copyMoves(parts, [{ sets: [{ source: "c1", copies: ["s"] }] }],
      [{ component: "x", shift: X, spin: turned }]), []);
  });

  it("tourne une pièce autant que ses contraintes le permettent", () => {
    const drag = startDrag([base, comp("b", [0, 0, 0])],
      [joint("revolute", "base", "b", [0, 0, 0],
        { drive: { turning: [null, 50] } })], "b", [0, 0, 0]);
    assert.ok(drag.turn(quatFromEuler([30, 0, 25])));
    near(at(drag, "b", [10, 0, 0]), arc(10, 30), 0.3);
    assert.ok(drag.turn(quatFromEuler([90, 0, 0])));
    near(at(drag, "b", [10, 0, 0]), arc(10, 50));
  });

  it("ne bouge pas une pièce entièrement tenue", () => {
    const drag = startDrag([base, comp("b", [5, 0, 0])],
      [joint("fixed", "base", "b", [0, 0, 0])], "b", [5, 0, 0]);
    drag.to([50, 20, 0]);
    assert.equal(drag.hasMoved(), false);
  });

  it("reste fluide sur une chaîne de trente pièces", () => {
    const parts = [base];
    const joints = [];
    for (let i = 1; i <= 30; i++) {
      parts.push(comp(`p${i}`, [60 * (i - 1), 0, 0]));
      joints.push(joint("revolute", i === 1 ? "base" : `p${i - 1}`, `p${i}`,
        [60 * (i - 1), 0, 0]));
    }
    const drag = startDrag(parts, joints, "p30", [1800, 0, 0]);
    const t0 = performance.now();
    for (let i = 1; i <= 10; i++) assert.ok(drag.to([1800 - 8 * i, 5 * i, 0]));
    const each = (performance.now() - t0) / 10;
    near(at(drag, "p30", [60, 0, 0]), [1720, 50, 0], 2);
    if (process.env.MESURE) console.log("ms par pas :", each.toFixed(1));
    assert.ok(each < 1000, `${each} ms par pas`);
  });
});
