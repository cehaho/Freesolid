import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { FEATURES, wrapEditValues, wrapGroups } from "../../app/features.js";
import { featureEditor } from "../../app/editkind.js";

const entry = FEATURES.find((f) => f.button === "btn-wrap");
const values = (groups) => Object.fromEntries(groups.flatMap((g) => g.rows)
  .filter((row) => row.key).map((row) => [row.key, row.value]));
const face = { kind: "face", face: 2 };

describe("enroulement", () => {
  it("prend la face cliquée et la dernière esquisse libre", () => {
    const ctx = { selection: () => face, lastTree: { features: [
      { type_key: "sketch", name: "Sketch001", label: "Esquisse2" }] } };
    const v = values(entry.groups(ctx));
    assert.deepEqual(entry.build(v, ctx), { op: "add_wrap", params: {
      face: 2, depth: 1, emboss: true, sketch: "Sketch001", flip: false } });
  });

  it("s'ouvre sur le texte sans esquisse libre", () => {
    const ctx = { selection: () => null, lastTree: { features: [] } };
    const v = values(entry.groups(ctx));
    assert.equal(v.content, "text");
    assert.equal(entry.build(v, ctx), null);
    assert.equal(entry.invalid(v).tone, "guide");
    const typed = { ...v, sel: face, text: " AB ", kind: "cut", angle: "90" };
    assert.deepEqual(entry.build(typed, ctx).params, { face: 2, depth: 1,
      emboss: false, text: "AB", size: 8, angle: 90, offset: 0, turn: 0 });
    assert.equal(entry.build({ ...typed, size: 0 }, ctx), null);
    assert.equal(entry.build({ ...typed, angle: "" }, ctx), null);
  });

  it("rééditée : n'envoie que ce qui change", () => {
    const state = { face: 2, sketch: "Sketch001", text: "", emboss: true,
                    flip: false, depth: 1, size: 8, angle: 0, offset: 0,
                    turn: 0 };
    const v = { ...values(wrapGroups(state, { name: "Sketch001" })),
                sel: face };
    assert.deepEqual(wrapEditValues(v, state), {});
    assert.deepEqual(wrapEditValues({ ...v, kind: "cut", depth: 2 }, state),
                     { emboss: false, depth: 2 });
    assert.deepEqual(wrapEditValues({ ...v, content: "text", text: "A" },
                                    state), { text: "A" });
    assert.equal(wrapEditValues({ ...v, sel: null }, state), null);
    assert.equal(featureEditor({ type_key: "feature", wrap: state }), "wrap");
  });
});
