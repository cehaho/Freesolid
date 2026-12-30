import { describe, it } from "node:test";
import assert from "node:assert/strict";

import {
  loftEndGroups, loftEnds, loftGuideGroup, loftGuides,
  loftOptionRows, loftOptionValues, loftProfilesPick, loftProfilesValues,
  FEATURES, sweepEditValues, sweepOptionGroups, sweepProblem, sweepProfileRows, sweptPick,
} from "../../app/features.js";

const sketch = (name) => ({ kind: "sketch", name, label: name });

describe("lissage réédité", () => {
  const swept = { kind: "loft", ruled: false, closed: true,
                  profiles: [{ name: "A", label: "Bas" },
                             { name: "B", label: "Milieu" },
                             { name: "C", label: "Haut" }] };

  it("ses profils reviennent dans l'ordre : rien à envoyer", () => {
    const zone = loftProfilesPick(swept);
    assert.deepEqual(zone.items.map((i) => [i.name, i.label]),
                     [["A", "Bas"], ["B", "Milieu"], ["C", "Haut"]]);
    assert.deepEqual(loftProfilesValues(zone, swept), {});
  });

  it("un profil retiré, ajouté ou déplacé : la liste dans l'ordre", () => {
    const zone = (...names) => ({ kind: "sketch", items: names.map(sketch) });
    assert.deepEqual(loftProfilesValues(zone("A", "C"), swept),
                     { profiles: ["A", "C"] });
    assert.deepEqual(loftProfilesValues(zone("C", "B", "A"), swept),
                     { profiles: ["C", "B", "A"] });
    assert.deepEqual(loftProfilesValues(zone("A", "B", "C", "D"), swept),
                     { profiles: ["A", "B", "C", "D"] });
    // Moins de deux profils : rien ne part.
    assert.equal(loftProfilesValues(zone("A"), swept), null);
    assert.equal(loftProfilesValues(null, swept), null);
  });

  it("lissage droit et boucle fermée : ceux de la fonction", () => {
    const rows = loftOptionRows(swept);
    assert.deepEqual(rows.map((r) => [r.key, r.value]),
                     [["ruled", false], ["closed", true]]);
    assert.deepEqual(loftOptionRows().map((r) => r.value), [false, false]);
    assert.deepEqual(loftOptionValues({ ruled: false, closed: true }, swept),
                     {});
    assert.deepEqual(loftOptionValues({ ruled: true, closed: false }, swept),
                     { ruled: true, closed: false });
  });

  it("contraintes aux extrémités : celles de la fonction, ou aucune", () => {
    const at = (swept) => loftEndGroups(swept).map((g) => g.rows[0].value);
    assert.deepEqual(at(null), ["none", "none"]);
    const ends = { ruled: false, closed: false, start: "normal", end: "none" };
    assert.deepEqual(at(ends), ["normal", "none"]);
    assert.deepEqual(loftOptionValues({ ...ends }, ends), {});
    assert.deepEqual(loftOptionValues({ ...ends, end: "normal" }, ends),
                     { end: "normal" });
  });

  it("un lissage droit ou en boucle n'a pas d'extrémités", () => {
    const normal = { start: "normal", end: "normal" };
    assert.deepEqual(loftEnds(normal), normal);
    for (const v of [{ ruled: true }, { closed: true }]) {
      assert.deepEqual(loftEnds({ ...normal, ...v }),
                       { start: "none", end: "none" });
      assert.ok(loftEndGroups().every((g) => !g.showIf(v)));
    }
    assert.deepEqual(
      loftOptionValues({ ...normal, ruled: true }, normal),
      { ruled: true, start: "none", end: "none" });
  });
});

describe("courbes guides d'un lissage", () => {
  const swept = { start: "none", end: "none", guides: [
    { name: "G", label: "Guide" }, { name: "C", label: "3D", curve: true }] };
  const zone = (...names) => ({ kind: "sketch", items: names.map(sketch) });

  it("reviennent dans leur zone : rien à envoyer", () => {
    const { value } = loftGuideGroup(swept).rows[0];
    assert.deepEqual(value.items.map((i) => [i.kind, i.name]),
                     [["sketch", "G"], ["surface", "C"]]);
    assert.deepEqual(loftOptionValues({ guides: value }, swept), {});
    assert.equal(loftGuideGroup().rows[0].value, null);
  });

  it("ajoutées, retirées : la liste entière", () => {
    assert.deepEqual(loftOptionValues({ guides: zone("G") }, swept),
                     { guides: ["G"] });
    assert.deepEqual(loftOptionValues({ guides: null }, swept),
                     { guides: [] });
    assert.deepEqual(loftOptionValues({ guides: zone("G") }, null),
                     { guides: ["G"] });
  });

  it("ni lissage droit, ni boucle, ni extrémité contrainte avec elles", () => {
    const { showIf } = loftGuideGroup();
    assert.ok(showIf({}));
    assert.ok(!showIf({ ruled: true }));
    assert.ok(!showIf({ start: "normal", end: "none" }));
    const v = { guides: zone("G"), start: "normal", end: "none" };
    assert.deepEqual(loftEnds(v), { start: "none", end: "none" });
    assert.ok(loftEndGroups().every((g) => !g.showIf(v)));
    assert.deepEqual(loftGuides({ ...v, closed: true }), []);
  });
});

describe("balayage réédité", () => {
  const swept = { kind: "sweep", profile: { name: "P", label: "Cercle" },
                  spine: { name: "Surface", label: "Spline 3D",
                           curve: true } };

  it("profil et trajectoire reviennent, une courbe 3D comme surface", () => {
    assert.deepEqual(sweptPick(swept.profile),
                     { kind: "sketch", name: "P", label: "Cercle" });
    assert.deepEqual(sweptPick(swept.spine),
                     { kind: "surface", name: "Surface", label: "Spline 3D" });
    assert.equal(sweptPick(null), null);
  });

  it("seulement ce qui change ; il en faut deux, différents", () => {
    const v = { profile: sweptPick(swept.profile),
                spine: sweptPick(swept.spine) };
    assert.deepEqual(sweepEditValues(v, swept), {});
    assert.deepEqual(sweepEditValues({ ...v, spine: sketch("T") }, swept),
                     { spine: "T" });
    assert.deepEqual(sweepEditValues({ ...v, profile: sketch("Q") }, swept),
                     { profile: "Q" });
    assert.equal(sweepEditValues({ ...v, spine: null }, swept), null);
    assert.equal(sweepEditValues({ ...v, spine: sketch("P") }, swept), null);
  });
});

describe("options d'un balayage", () => {
  const swept = { kind: "sweep", profile: { name: "P", label: "Cercle" },
                  spine: { name: "S", label: "Trajectoire" },
                  orientation: "guide", corner: "none",
                  guide: { name: "G", label: "Guide" } };
  const values = (groups) => Object.fromEntries(
    groups.flatMap((g) => g.rows).filter((r) => r.key).map((r) => [r.key, r.value]));
  const picks = { profile: sketch("P"), spine: sketch("S") };

  it("à la création : suivre la trajectoire, coins en onglet", () => {
    const entry = FEATURES.find((f) => f.button === "btn-sweep");
    const v = { ...values(sweepOptionGroups()), ...picks };
    const { params } = entry.build(v, {});
    assert.equal(params.orientation, "follow");
    assert.equal(params.corner, "miter");
    assert.equal("guide" in params, false);
    const guided = { ...v, orientation: "guide" };
    assert.equal(entry.build(guided, {}), null);
    assert.match(sweepProblem(guided), /courbe guide/);
    assert.equal(entry.build({ ...guided, guide: sketch("S") }, {}), null);
    assert.equal(entry.build({ ...guided, guide: sketch("G") }, {})
      .params.guide, "G");
  });

  it("à la réédition : seulement ce qui change", () => {
    const groups = sweepOptionGroups(swept);
    const v = { ...values(groups), ...picks };
    assert.deepEqual(sweepEditValues(v, swept), {});
    assert.deepEqual(sweepEditValues({ ...v, corner: "miter" }, swept),
                     { corner: "miter" });
    assert.deepEqual(sweepEditValues({ ...v, guide: sketch("H") }, swept),
                     { guide: "H" });
    assert.deepEqual(sweepEditValues({ ...v, orientation: "fixed" }, swept),
                     { orientation: "fixed" });
  });

  it("un réglage d'ailleurs garde sa ligne et reste tel quel", () => {
    const corners = (s) => sweepOptionGroups(s)[1].rows[0]
      .options.map(([key]) => key);
    assert.deepEqual(corners(null), ["miter", "round"]);
    assert.deepEqual(corners(swept), ["miter", "round", "none"]);
    const other = { ...swept, orientation: null, guide: undefined };
    const v = { ...values(sweepOptionGroups(other)), ...picks };
    assert.equal(v.orientation, "file");
    assert.deepEqual(sweepEditValues(v, other), {});
  });
});

describe("profil rond et torsion d'un balayage", () => {
  const entry = FEATURES.find((f) => f.button === "btn-sweep");
  const shown = (groups) => Object.fromEntries(groups.flatMap((g) => g.rows)
    .filter((r) => r.key).map((r) => [r.key, r.value]));
  const opened = (swept, params) => ({
    ...shown([{ rows: sweepProfileRows(swept, params) },
              ...sweepOptionGroups(swept, params)]),
    spine: sketch("S") });
  const drawn = { kind: "sweep", profile: { name: "P", label: "Carré" },
                  spine: { name: "S", label: "Trajectoire" },
                  orientation: "follow", corner: "miter" };
  const round = { ...drawn, profile: null, diameter: 6 };

  it("rond : un diamètre, pas d'esquisse ni d'orientation", () => {
    const v = { ...opened(), profileKind: "round", diameter: "8",
                orientation: "fixed", twist: 90 };
    const { bodies: _, ...params } = entry.build(v, {}).params;
    assert.deepEqual(params, { diameter: 8, spine: "S",
      orientation: "follow", corner: "miter", subtractive: false });
    assert.equal(entry.build({ ...v, diameter: 0 }, {}), null);
    assert.match(sweepProblem({ ...v, diameter: "" }), /diamètre/);
    assert.match(sweepProblem({ ...v, spine: null }), /trajectoire/);
    const [kind, zone, diameter] = sweepProfileRows();
    assert.equal(kind.value, "sketch");
    assert.ok(zone.showIf(kind) && !zone.showIf({ profileKind: "round" }));
    assert.ok(diameter.showIf({ profileKind: "round" }));
  });

  it("torsion : dans les deux sens, seulement en suivant la trajectoire",
     () => {
    const v = { ...opened(), profile: sketch("P"), twist: "-90" };
    assert.equal(entry.build(v, {}).params.twist, -90);
    assert.equal("twist" in entry.build({ ...v, twist: 0 }, {}).params, false);
    assert.equal("twist" in entry.build(
      { ...v, orientation: "fixed" }, {}).params, false);
    const row = sweepOptionGroups()[0].rows.find((r) => r.key === "twist");
    assert.equal(row.min, undefined);
    assert.ok(row.showIf({ orientation: "follow" }));
    assert.ok(!row.showIf({ orientation: "guide" }));
  });

  it("réédition : le rond et la torsion reviennent, équation comprise", () => {
    const params = [{ key: "diameter", value: 6 }];
    const v = opened(round, params);
    assert.equal(v.profileKind, "round");
    assert.deepEqual(sweepEditValues(v, round, params), {});
    assert.deepEqual(sweepEditValues({ ...v, diameter: 7 }, round, params),
                     { diameter: 7 });
    assert.deepEqual(sweepEditValues(
      { ...v, profileKind: "sketch", profile: sketch("P") }, round, params),
                     { profile: "P" });
    const driven = [{ key: "twist", value: 90, expr: "Variables.T * 2" }];
    const twisted = { ...drawn, twist: 90 };
    const w = opened(twisted, driven);
    assert.equal(w.twist, "Variables.T * 2");
    assert.deepEqual(sweepEditValues(w, twisted, driven), {});
    assert.deepEqual(sweepEditValues({ ...w, twist: "45" }, twisted, driven),
                     { twist: 45 });
    // Une autre orientation, ou un rond : la torsion s'en va.
    assert.deepEqual(
      sweepEditValues({ ...w, orientation: "fixed" }, twisted, driven),
      { twist: 0, orientation: "fixed" });
    assert.deepEqual(sweepEditValues(
      { ...w, profileKind: "round", diameter: 4 }, twisted, driven),
                     { twist: 0, diameter: 4 });
  });
});
