// Compiled, never run (Task 10d): record text cannot reach a person but through its escaper. Each line under an
// expect-error directive must fail to compile; if `Said` ever became a plain string again, the directive would be
// unused and the type check (`bun run typecheck`, and said.test.ts, which compiles this file alone) would fail.
import { clean } from "../../src/adapters/terminal";
import type { LkRecord } from "../../src/core/records";
import { quoted, type Said } from "../../src/core/said";
import { aboutPart, withCause } from "../../src/core/words";

declare const said: Said;
declare const r: Extract<LkRecord, { kind: "iteration" }>;
// @ts-expect-error a Said is not a string
export const asString: string = said;
// @ts-expect-error not in a template: a sentence takes record text only through quoted()
export const inTemplate = `${r.title}: done`;
// @ts-expect-error not beside +
export const concatenated = "title: " + said;
// @ts-expect-error not to the terminal's plain-string renderer
export const toTerminal = clean(r.title);
// @ts-expect-error not to words.ts, whose own words take plain strings
export const toWords = withCause("out of date", said);
// @ts-expect-error not as a subject shown bare
export const bare = aboutPart("1.k1", said);
// @ts-expect-error not through toString()
export const asText = said.toString();
// @ts-expect-error nor through a finding's toString()
export const viaFinding = `${(r as unknown as { findings: Said[] }).findings[0]!.toString()}`;
// String(), JSON.stringify and join() take anything, so the type cannot refuse them: said.test.ts's guard does.
// The one way in: marked as theirs.
export const marked: string = quoted(r.title);
