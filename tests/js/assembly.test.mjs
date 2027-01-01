import { describe, it } from "node:test";
import assert from "node:assert/strict";

import {
  elementPick, patternParams, patternPreview, patternProblem,
} from "../../app/assemblypattern.js";
import { componentDeleteQuestion } from "../../app/contextmenu.js";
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

describe("répéter un composant", () => {
  const axis = { kind: "asmface", component: "A", face: 3 };
  const components = { kind: "component", items: [{ name: "P" }] };
  const line = { kind: "linear", along: "element", count: 3, step: 20, axis,
                 components };

  it("réclame les pièces, puis l'axe, puis des valeurs justes", () => {
    assert.match(patternProblem({ ...line, components: { items: [] } }),
      /^Cliquez les composants/);
    assert.match(patternProblem({ ...line, axis: null }), /^Cliquez la direction/);
    assert.match(patternProblem({ ...line, kind: "circular", axis: null }),
      /^Cliquez l'axe/);
    assert.match(patternProblem({ ...line, count: 1 }), /2 occurrences/);
    assert.match(patternProblem({ ...line, step: 0 }), /^Pas/);
    assert.equal(patternProblem(line), null);
    const circle = { ...line, kind: "circular" };
    assert.match(patternProblem({ ...circle, angle: 400 }), /360/);
    assert.equal(patternProblem({ ...circle, angle: 90 }), null);
    const xyz = { components, kind: "linear", along: "xyz", count: 2, dx: 0, dy: 0, dz: 0 };
    assert.match(patternProblem(xyz), /^Pas/);
    assert.equal(patternProblem({ ...xyz, dy: -4 }), null);
  });

  it("n'envoie que ce qui sert", () => {
    assert.deepEqual(patternParams({ ...line, dx: 9, angle: 90, reverse: true }),
      { component: "P", others: [], count: 3, kind: "linear", axis_component: "A", axis_sub: "Face4",
        reverse: true, step: 20 });
    assert.deepEqual(patternParams({ ...line, kind: "circular", angle: 360,
      axis: { kind: "asmedge", component: "B", edge: 0 } }),
    { component: "P", others: [], count: 3, kind: "circular", axis_component: "B", axis_sub: "Edge1",
      angle: 360 });
    assert.deepEqual(patternParams({ ...line, along: "xyz", dx: 1, dy: 2,
      dz: 3, reverse: true,
      components: { items: [{ name: "P" }, { name: "Q" }, { name: "R" }] } }),
    { component: "P", others: ["Q", "R"], count: 3, kind: "linear", dx: 1, dy: 2, dz: 3 });
  });

  it("relit l'élément du moteur", () => {
    const parts = [{ name: "A", label: "Socle" }];
    assert.deepEqual(elementPick(parts, "A", "Edge5"),
      { kind: "asmedge", component: "A", componentLabel: "Socle", edge: 4 });
    assert.equal(elementPick(parts, "Z", "Face1"), null);
    assert.equal(elementPick(parts, "A", null), null);
  });

  it("dit ce qui part avec un composant", () => {
    assert.match(componentDeleteQuestion({ name: "A" }, [{ sets: [
      { source: "C", copies: ["C2"] }, { source: "A", copies: ["A2"] }] }]),
      /copies/);
    assert.doesNotMatch(componentDeleteQuestion({ name: "B" },
      [{ sets: [{ source: "A", copies: ["A2"] }] }]), /copies/);
  });

  it("n'aperçoit que la dernière saisie, et oublie tout à la fermeture", async () => {
    const answers = [];
    const shown = [];
    const said = [];
    const preview = patternPreview({
      ask: (params) => new Promise((ok, no) => answers.push({ params, ok, no })),
      show: (copies) => shown.push(copies),
      fail: (message) => said.push(message),
      wait: 0,
    });
    const settle = () => new Promise((done) => setTimeout(done, 5));
    preview.update({ count: 2 });
    await settle();
    preview.update({ count: 3 });
    await settle();
    answers[1].ok({ copies: ["c", "d"] });
    answers[0].ok({ copies: ["vieux"] }); // en retard : ignorée
    await settle();
    assert.deepEqual(shown, [["c", "d"]]);
    preview.update({ count: 4 });
    await settle();
    answers[2].no(new Error("trop"));
    await settle();
    assert.equal(shown.at(-1), null);
    assert.deepEqual(said, ["trop"]);
    preview.update({ count: 5 });
    await settle();
    preview.stop();
    answers[3].ok({ copies: ["fermé"] });
    await settle();
    assert.equal(shown.at(-1), null);
    assert.deepEqual(said, ["trop", null]);
  });
});
