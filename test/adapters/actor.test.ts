import { expect, test } from "bun:test";
import { actorFrom } from "../../src/adapters/actor";

test("actor: an agent's shell is never a person", () => {                                   // P15
  expect(actorFrom({ CLAUDECODE: "1" }, true, "fixture").kind).toBe("agent");
  expect(actorFrom({ LOOPKIT_ACTOR: "agent" }, true, "fixture").kind).toBe("agent");
  expect(actorFrom({}, false, "fixture").kind).toBe("agent");
  expect(actorFrom({ CLAUDECODE: "1", LOOPKIT_ACTOR: "person" }, true, "fixture").kind).toBe("agent");
  expect(actorFrom({}, true, "fixture")).toEqual({ kind: "person", name: "fixture" });
});
