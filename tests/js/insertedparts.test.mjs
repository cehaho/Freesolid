// Pièces insérées qui suivent leur fichier (app/insertedparts.js).

import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { bodyOpEditGroups, bodyOpEditValues } from "../../app/features/corps.js";
import {
  followInserts, followMessage, staleInserts,
} from "../../app/insertedparts.js";

const row = (name, state, extra = {}) => ({ name, body_op: "insert",
  op_state: { file_state: state }, ...extra });

const t = (text, values = {}) => Object.entries(values).reduce(
  (out, [key, value]) => out.replace(`{${key}}`, value), text);

describe("pièce insérée : suivre son fichier", () => {
  it("ne regarde que ce qui a changé ou manque, au-dessus de la barre", () => {
    const tree = { features: [
      row("A", "ok"), row("B", "changed"), row("C", "missing"),
      row("D", "locked"), row("E", "changed", { suppressed: true }),
      row("F", "changed", { rolled_back: true }), { name: "Pad" }] };
    assert.deepEqual(staleInserts(tree).map((r) => r.name), ["B", "C"]);
  });

  it("rien à faire : aucun appel, l'arbre tel quel", async () => {
    const tree = { features: [row("A", "ok")] };
    const out = await followInserts(() => assert.fail("appel"), tree);
    assert.equal(out.tree, tree);
    assert.deepEqual(followMessage(out, t), { text: "", problem: false });
  });

  it("met à jour, et un refus n'arrête pas les autres", async () => {
    const calls = [];
    const call = async (op, params) => {
      calls.push(op);
      if (op === "inserted_parts_check") {
        return { parts: [
          { name: "A", label: "axe", file: "axe.FCStd", state: "changed" },
          { name: "B", label: "bague", file: "b.FCStd", state: "changed" },
          { name: "C", label: "clé", file: "cle.FCStd", state: "missing" }] };
      }
      if (params?.feature === "A") throw new Error("Congé1 : arête disparue");
      return { op };
    };
    const out = await followInserts(call, { features: [row("A", "changed")] });
    assert.deepEqual(calls, ["inserted_parts_check",
      "update_inserted_part", "update_inserted_part", "get_tree"]);
    assert.equal(out.tree.op, "get_tree");
    const { text, problem } = followMessage(out, t);
    assert.equal(problem, true);
    for (const part of ["bague", "cle.FCStd", "« axe »", "arête disparue"]) {
      assert.ok(text.includes(part), part);
    }
  });

  it("le panneau : cesser de suivre part seul", () => {
    const state = { x: 0, y: 0, z: 0, follow: true, file: "a.FCStd",
                    file_state: "ok", bodies: [] };
    const groups = bodyOpEditGroups("insert", state,
                                    { chooseFile: () => {} });
    const v = Object.fromEntries(groups.flatMap((g) => g.rows)
      .filter((r) => r.key).map((r) => [r.key, r.value]));
    assert.deepEqual(bodyOpEditValues("insert", v, state), {});
    assert.deepEqual(bodyOpEditValues("insert", { ...v, follow: false },
      state), { follow: false });
  });
});
