// Fermer la fenêtre et récupérer une copie de secours.

import { describe, it } from "node:test";
import assert from "node:assert/strict";

import { closingQuestion, mayQuit } from "../../app/closing.js";
import { copyName, recoveredMessage } from "../../app/recovery.js";

function engine(status) {
  const ops = [];
  const call = async (op) => {
    ops.push(op);
    if (op !== "document_status") return {};
    if (status instanceof Error) throw status;
    return status;
  };
  return { ops, call };
}
const dirty = { open: true, modified: true };

describe("fermer la fenêtre", () => {
  it("ne demande rien quand rien ne se perd", async () => {
    assert.equal(closingQuestion({ open: false }), "close");
    assert.equal(closingQuestion({ open: true, modified: false }), "close");
    const ask = () => assert.fail("question inutile");
    assert.equal(await mayQuit({ ...engine({ open: false }), ask }), true);
  });

  it("enregistre, et reste si l'enregistrement est annulé", async () => {
    const ask = async () => "save";
    const { call } = engine(dirty);
    assert.equal(await mayQuit({ call, ask, save: async () => true }), true);
    assert.equal(await mayQuit({ call, ask, save: async () => false }), false);
  });

  it("abandonner jette la copie de secours, annuler ne touche à rien", async () => {
    const gone = engine(dirty);
    assert.equal(await mayQuit({ call: gone.call, ask: async () => "discard" }), true);
    assert.deepEqual(gone.ops, ["document_status", "recovery_forget"]);
    const stay = engine(dirty);
    assert.equal(await mayQuit({ call: stay.call, ask: async () => "cancel" }), false);
    assert.deepEqual(stay.ops, ["document_status"]);
    const update = engine(dirty);
    await mayQuit({ call: update.call, ask: async () => "discard", forget: false });
    assert.deepEqual(update.ops, ["document_status"]);
  });

  it("un moteur muet laisse fermer, et sa copie reste", async () => {
    const asked = [];
    const ask = async (question) => { asked.push(question); return "discard"; };
    const dead = engine(new Error("arrêté"));
    assert.equal(await mayQuit({ call: dead.call, ask }), true);
    assert.deepEqual(dead.ops, ["document_status"]);
    const busy = () => new Promise(() => {});
    assert.equal(await mayQuit({ call: busy, ask, wait: 5 }), true);
    assert.deepEqual(asked, ["silent", "silent"]);
  });

  it("l'assemblage de côté ne s'enregistre pas d'ici", () => {
    assert.equal(closingQuestion({ ...dirty, assembly_modified: true }), "assembly");
  });
});

describe("documents récupérés", () => {
  it("nomme une copie, même jamais enregistrée", () => {
    assert.equal(copyName({ name: "palier" }), "palier");
    assert.equal(copyName({ name: "", assembly: false }), "Pièce jamais enregistrée");
    assert.equal(copyName({ name: "", assembly: true }), "Assemblage jamais enregistré");
  });

  it("dit quand le fichier d'origine a changé", () => {
    assert.match(recoveredMessage({ detached: true }), /demandera où/);
    assert.doesNotMatch(recoveredMessage({ detached: false }), /demandera où/);
  });
});
