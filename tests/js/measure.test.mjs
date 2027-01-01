import { describe, it } from "node:test";
import assert from "node:assert/strict";

import {
  firstPicks, measureGroups, measurePick, nextPicks,
} from "../../app/measure.js";

const edges = [{ edgeId: 4 }, { edgeId: 9 }];
const faces = [{ faceId: 2 }];

describe("measurePick", () => {
  it("prend l'arête survolée avant la face", () => {
    assert.deepEqual(measurePick(1, edges, 0, faces), { kind: "edge", id: 9 });
  });

  it("prend la face quand aucune arête n'est survolée", () => {
    assert.deepEqual(measurePick(-1, edges, 0, faces), { kind: "face", id: 2 });
  });

  it("ne vise rien dans le vide", () => {
    assert.equal(measurePick(-1, edges, -1, faces), null);
  });

  it("prend l'élément d'un autre corps, devant la pièce", () => {
    assert.deepEqual(
      measurePick(-1, edges, -1, faces, { name: "B2", label: "Axe", face: 5 }),
      { kind: "face", id: 5, body: "B2", bodyLabel: "Axe" });
  });
});

describe("nextPicks", () => {
  const a = { kind: "edge", id: 1 };
  const b = { kind: "face", id: 1 };
  const c = { kind: "face", id: 1, body: "B2" };

  it("ajoute le second, recommence au troisième", () => {
    assert.deepEqual(nextPicks([a], b), [a, b]);
    assert.deepEqual(nextPicks([a, b], c), [c]);
  });

  it("retire un élément recliqué", () => {
    assert.deepEqual(nextPicks([a, b], a), [b]);
  });
});

describe("firstPicks", () => {
  it("part de ce qui est choisi dans la vue", () => {
    assert.deepEqual(firstPicks(new Set([4, 9]), null),
      [{ kind: "edge", id: 4 }, { kind: "edge", id: 9 }]);
    assert.deepEqual(firstPicks(new Set(), 0), [{ kind: "face", id: 0 }]);
    assert.deepEqual(firstPicks(new Set([1, 2, 3]), null), []);
  });
});

describe("measureGroups", () => {
  const hole = { shape: "cylinder", radius: 3, area: 188.5 };
  const picks = [{ kind: "face", id: 1 }, { kind: "face", id: 2 }];
  const labels = (group) => group.rows.map((row) => row.label);

  it("donne le diamètre d'un trou", () => {
    const [group] = measureGroups({ a: hole }, picks.slice(0, 1));
    assert.deepEqual(labels(group), ["Diamètre", "Rayon", "Aire"]);
    assert.match(group.rows[0].value, /^6[.,]000 mm$/);
  });

  it("montre l'entraxe avant les cotes de chacun", () => {
    const groups = measureGroups({ a: hole, b: hole, distance: 24, angle: 0,
      axis_distance: 30, centers: 2 }, picks);
    assert.equal(groups.length, 3);
    assert.deepEqual(labels(groups[0]),
      ["Entraxe", "Distance la plus courte", "Angle"]);
    assert.equal(groups[0].rows[2].value, "parallèles");
  });

  it("ne montre l'écart perpendiculaire que s'il diffère", () => {
    const flat = { shape: "plane", area: 1 };
    const at = (distance) => labels(measureGroups({ a: flat, b: flat,
      distance, angle: 0, normal_distance: 8 }, picks)[0]);
    assert.ok(at(12).includes("Écart perpendiculaire"));
    assert.ok(!at(8).includes("Écart perpendiculaire"));
  });

  it("donne les deux lectures d'un angle", () => {
    const flat = { shape: "plane", area: 1 };
    const [between] = measureGroups({ a: flat, b: flat, distance: 0,
      angle: 60 }, picks);
    assert.match(between.rows[1].value, /^60[.,]00° \(ou 120[.,]00°\)$/);
  });
});
