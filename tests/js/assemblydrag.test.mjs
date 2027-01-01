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

/** Deux roues sur leurs pivots, ou ce que `more` change. */
const wheels = (kind, ratio, { zb = Z, far = [60, 0, 0], more = [], grab = "a",
  point = [20, 0, 0], parts = [] } = {}) => startDrag(
  [base, comp("a", [0, 0, 0]), comp("b", far), ...parts],
  [joint("revolute", "base", "a", [0, 0, 0]),
    joint("revolute", "base", "b", far, { a: { z: zb, x: Y }, b: { z: zb, x: Y } }),
    joint(kind, "a", "b", [0, 0, 0],
      { b: { origin: far, z: zb, x: Y }, drive: { ratio } }), ...more],
  grab, point);

const turned = (drag, name) => {
  const [x, y] = rotate(drag.moved().find((m) => m.component === name).spin, X);
  return Math.atan2(y, x) / deg;
};
/** Le même angle, à un tour près. */
const sameTurn = (a, b, tol = 0.3) => {
  const off = a - b - 360 * Math.round((a - b) / 360);
  assert.ok(Math.abs(off) < tol, `${a}° au lieu de ${b}°`);
};

describe("couplages", () => {
  it("entraîne l'autre roue, en sens contraire, sur plusieurs tours", () => {
    // Le sens ne dépend pas de celui des faces choisies.
    for (const zb of [Z, [0, 0, -1]]) {
      const drag = wheels("gears", [20, 40], { zb });
      assert.equal(drag.coupled, true);
      assert.deepEqual(drag.linked, ["a", "b"]);
      for (let a = 10; a <= 1000; a += 10) assert.ok(drag.to(arc(20, a)));
      sameTurn(turned(drag, "a"), 1000);
      sameTurn(turned(drag, "b"), -500);
      // Le curseur est un souhait ; le rapport, lui, est exact.
      sameTurn(2 * turned(drag, "b"), -turned(drag, "a"), 1e-3);
      near(at(drag, "b", [0, 0, 0]), [60, 0, 0]);
    }
  });

  it("garde le sens avec une courroie, et un grand rapport", () => {
    const drag = wheels("belt", [30, 3]);
    for (let a = 15; a <= 90; a += 15) assert.ok(drag.to(arc(20, a)));
    sameTurn(turned(drag, "a"), 90);
    sameTurn(turned(drag, "b"), 10 * turned(drag, "a"), 1e-2);
  });

  it("mène depuis l'autre roue, et à travers un train", () => {
    const drag = wheels("gears", [20, 40], { grab: "b", point: [100, 0, 0],
      parts: [comp("c", [130, 0, 0])],
      more: [joint("revolute", "base", "c", [130, 0, 0]),
        joint("gears", "b", "c", [60, 0, 0],
          { b: { origin: [130, 0, 0] }, drive: { ratio: [40, 30] } })] });
    for (let a = 5; a <= 60; a += 5) {
      assert.ok(drag.to(arc(40, a).map((v, i) => v + [60, 0, 0][i])));
    }
    sameTurn(turned(drag, "a"), -120);
    sameTurn(turned(drag, "c"), -80);
  });

  it("couple deux roues sur le même axe", () => {
    const drag = wheels("belt", [20, 40], { far: [0, 0, 10] });
    for (let a = 10; a <= 90; a += 10) assert.ok(drag.to(arc(20, a)));
    sameTurn(turned(drag, "b"), 45);
  });

  it("fait rouler un satellite autour d'une roue fixe", () => {
    const drag = startDrag(
      [base, comp("bras", [0, 0, 0]), comp("sat", [30, 0, 0])],
      [joint("revolute", "base", "bras", [0, 0, 0]),
        joint("revolute", "bras", "sat", [30, 0, 0]),
        joint("gears", "base", "sat", [0, 0, 0],
          { b: { origin: [30, 0, 0] }, drive: { ratio: [20, 10] } })],
      "bras", [30, 0, 0]);
    for (let a = 10; a <= 70; a += 10) assert.ok(drag.to(arc(30, a)));
    sameTurn(turned(drag, "sat"), 210, 0.3);
  });

  it("tourne deux roues coniques au contact sans glisser", () => {
    // Axes X et Y, sommet à l'origine ; la face peut regarder des deux côtés.
    for (const sign of [1, -1]) {
      const za = [sign, 0, 0];
      const drag = startDrag(
        [base, comp("a", [20, 0, 0]), comp("b", [0, 20, 0])],
        [joint("revolute", "base", "a", [20, 0, 0], { a: { z: za, x: Y }, b: { z: za, x: Y } }),
          joint("revolute", "base", "b", [0, 20, 0], { a: { z: Y }, b: { z: Y } }),
          joint("gears", "a", "b", [20, 0, 0], { a: { z: za, x: Y },
            b: { origin: [0, 20, 0], z: Y }, drive: { ratio: [20, 20] } })],
        "a", [20, 0, 20]);
      assert.ok(drag.to([20, -8, 18]));
      const spin = (name) => drag.moved().find((m) => m.component === name).spin;
      assert.ok(Math.abs(spin("a")[0]) > 0.1);
      assert.ok(Math.abs(spin("a")[0] + spin("b")[1]) < 1e-4);
    }
  });

  it("fait avancer une crémaillère du côté où elle touche, et l'inverse", () => {
    const rack = (y, grab, point, z = X) => startDrag(
      [base, comp("pignon", [0, 0, 0]), comp("cr", [0, y, 0])],
      [joint("revolute", "base", "pignon", [0, 0, 0]),
        joint("slider", "base", "cr", [0, y, 0], { a: { z, x: Y }, b: { z, x: Y } }),
        joint("rackpinion", "cr", "pignon", [0, y, 0], { a: { z, x: Y },
          b: { origin: [0, 0, 0] }, drive: { ratio: [10, 0] } })], grab, point);
    for (const z of [X, [-1, 0, 0]]) {
      for (const y of [12, -12]) {
        const drag = rack(y, "cr", [0, y, 0], z);
        for (let x = 5; x <= 100; x += 5) assert.ok(drag.to([x, y, 0]));
        near(at(drag, "cr", [0, 0, 0]), [100, y, 0], 0.1);
        sameTurn(turned(drag, "pignon"), -Math.sign(y) * 10 / deg, 0.5);
      }
    }
    const drag = rack(-12, "pignon", [10, 0, 0]);
    for (let a = 10; a <= 90; a += 10) assert.ok(drag.to(arc(10, a)));
    near(at(drag, "cr", [0, 0, 0]), [10 * Math.PI / 2, -12, 0], 0.1);
  });

  it("fait avancer la vis quand l'écrou tourne, et l'inverse", () => {
    const nut = (grab, point) => startDrag(
      [base, comp("ecrou", [0, 0, 0]), comp("vis", [0, 0, 0])],
      [joint("revolute", "base", "ecrou", [0, 0, 0]),
        joint("slider", "base", "vis", [0, 0, 0]),
        joint("screw", "vis", "ecrou", [0, 0, 0], { drive: { ratio: [2, 0] } })],
      grab, point);
    const drag = nut("ecrou", [15, 0, 0]);
    for (let a = 20; a <= 720; a += 20) assert.ok(drag.to(arc(15, a)));
    near(at(drag, "vis", [0, 0, 0]), [0, 0, -4], 0.01);
    const pull = nut("vis", [5, 0, 30]);
    for (let z = 1; z <= 25; z += 1) assert.ok(pull.to([5, 0, 30 + z]));
    near(at(pull, "vis", [0, 0, 0]), [0, 0, 25], 0.05);
    sameTurn(turned(pull, "ecrou"), -180, 10);
  });

  it("visse une pièce : en la tournant, ou en la tirant le long de l'axe", () => {
    const screw = () => startDrag([base, comp("vis", [0, 0, 0])],
      [joint("cylindrical", "base", "vis", [0, 0, 0]),
        joint("screw", "base", "vis", [0, 0, 0], { drive: { ratio: [3, 0] } })],
      "vis", [30, 0, 0]);
    const turn = screw();
    for (let a = 10; a <= 720; a += 10) assert.ok(turn.to(arc(30, a)));
    near(at(turn, "vis", [0, 0, 0]), [0, 0, 6], 0.05);
    const pull = screw();
    const sight = [0, 1, 0];
    for (let z = 1; z <= 20; z += 1) assert.ok(pull.to([30, 0, z], sight));
    near(at(pull, "vis", [0, 0, 0]), [0, 0, 20], 0.1);
    sameTurn(turned(pull, "vis"), 20 / 3 * 360, 12);
  });

  it("arrête les deux pièces quand l'une arrive en butée", () => {
    const drag = startDrag([base, comp("a", [0, 0, 0]), comp("b", [60, 0, 0])],
      [joint("revolute", "base", "a", [0, 0, 0]),
        joint("revolute", "base", "b", [60, 0, 0], { drive: { turning: [-30, 30] } }),
        joint("gears", "a", "b", [0, 0, 0],
          { b: { origin: [60, 0, 0] }, drive: { ratio: [20, 20] } })],
      "a", [20, 0, 0]);
    for (let a = 5; a <= 90; a += 5) assert.ok(drag.to(arc(20, a)));
    sameTurn(turned(drag, "b"), -30);
    sameTurn(turned(drag, "a"), 30);
  });

  it("amène une pièce à la place tapée, et l'autre suit", () => {
    const drag = wheels("gears", [20, 40], { point: [0, 0, 0] });
    assert.ok(drag.pose([0, 0, 0], quatFromEuler([150, 0, 0])));
    sameTurn(turned(drag, "a"), 150);
    sameTurn(turned(drag, "b"), -75);
  });

  it("ignore un couplage dont une pièce n'est guidée par rien", () => {
    const drag = startDrag([base, comp("a", [0, 0, 0]), comp("b", [60, 0, 0])],
      [joint("revolute", "base", "a", [0, 0, 0]),
        joint("gears", "a", "b", [0, 0, 0],
          { b: { origin: [60, 0, 0] }, drive: { ratio: [20, 20] } })],
      "a", [20, 0, 0]);
    assert.equal(drag.coupled, false);
    assert.deepEqual(drag.linked, ["a"]);
  });
});
