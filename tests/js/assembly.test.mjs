import { describe, it } from "node:test";
import assert from "node:assert/strict";

import { explodeStep, jointProblem } from "../../app/assembly.js";

describe("explodeStep", () => {
  it("avance vers la cible d'un pas, sans la dépasser", () => {
    assert.equal(explodeStep(0, 1), 0.06);
    assert.equal(explodeStep(0.97, 1), 1);
    assert.equal(explodeStep(1, 0), 0.94);
  });

  it("reste en place une fois arrivé", () => {
    assert.equal(explodeStep(1, 1), 1);
    assert.equal(explodeStep(0, 0), 0);
  });
});

describe("jointProblem", () => {
  const a = { component: "A", face: 0 };
  const b = { component: "B", face: 1 };

  it("demande une face de deux composants différents", () => {
    assert.match(jointProblem({ type: "distance", a }), /chaque composant/);
    assert.match(jointProblem({ type: "distance", a, b: { ...b, component: "A" } }),
      /différents/);
    assert.equal(jointProblem({ type: "coincidente", a, b }), null);
  });

  it("nomme la valeur en cause, pas les faces", () => {
    const joint = { type: "distance", a, b };
    assert.match(jointProblem({ ...joint, distance: -5 }), /^Distance/);
    assert.match(jointProblem({ ...joint, distance: "" }), /^Distance/);
    assert.equal(jointProblem({ ...joint, distance: 0 }), null);
    assert.match(jointProblem({ type: "angle", a, b, angle: "x" }), /^Angle/);
    assert.equal(jointProblem({ type: "angle", a, b, angle: -30 }), null);
    assert.match(jointProblem({ type: "engrenages", a, b, distance: 10,
      distance2: -1 }), /^Rayons/);
    assert.equal(jointProblem({ type: "vis", a, b, distance: 2 }), null);
  });
});
