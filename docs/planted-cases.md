# Planted cases

Each case loopkit must get right, and the test that plants it. `bun test` runs them all; the mod's run under
`claude plugin test mod`. Last run at 79ec35c: the 12 files below, 240 pass, 0 fail; the mod, 32 pass.

| # | Case | Test |
|---|---|---|
| P1 | A failing test at turn end | `test/core/check.test.ts` "turnEnd: a failing test delivers its findings to the worker; once fixed, clean again to the worker and the orchestrator"; `mod/hooks/loopkit.test.ts` "mod: the session's own failing test waits for its next tool result; …" |
| P2 | Zero tests collected | `test/adapters/checks.test.ts` "check: zero tests collected is unchecked" (the judgement says "no verdict") |
| P3 | A line nobody judged | `test/core/derive.test.ts` "state: a line with no judgement is not-yet and the item is not done" |
| P4 | Artifact edited after a clean judgement | `test/core/derive.test.ts` "state: evidence changed after a clean judgement is stale" |
| P5 | Judged on uncommitted changes | `test/core/check.test.ts` "check: a judgement on unpinned changes says so" |
| P6 | Resume after a session ends | `test/core/brief.test.ts` "brief: a new process with only the repo gets the ask, line status, open findings, decisions and what was closed" |
| P7 | Two alternatives, one chosen | `test/core/graph.test.ts` "graph: the losing alternative is closed not-used with a decision linking both"; `test/core/derive.test.ts` "state: the losing alternative stays in the trace and does not block done" |
| P8 | A non-code work item | `test/core/derive.test.ts` "state: a spec-only item is done by a model review and a person's review, with no commit and no check" |
| P9 | Done-when coverage | `test/core/review.test.ts` "modelReview: a contradicted line and unasked work become findings and extras"; `test/core/report.test.ts` "report: a contradicted line and unasked work show under Off course" |
| P10 | A join that fails | `test/core/derive.test.ts` "state: two clean children and a failing join leave the parent in findings and open" |
| P11 | A line removed with no decision | `test/core/outcome.test.ts` "outcome: removing a line without a decision is refused" |
| P12 | Trace | `test/core/derive.test.ts` "trace: outcome, line, iteration, judgement, evidence, version, note, in that order" |
| P13 | Plain terminal, mod off | `test/cli/parity.test.ts` "cli: check from a terminal writes the same judgement the mod path writes" |
| P14 | Commit with no Git AI note | `test/adapters/git.test.ts` "git-ai: a commit with no note is provenance unchecked" |
| P15 | An agent's shell runs a person-only command | `test/adapters/actor.test.ts` "actor: an agent's shell is never a person"; `test/core/outcome.test.ts` "cli: item approve from an agent is refused" |
| P16 | A source edit after a clean check | `test/core/derive.test.ts` "state: a source edit after a clean check makes that check stale" |
| P17 | The work item's own join | `test/core/derive.test.ts` "state: every part closed clean is not done until the work item itself is judged again" |
| P18 | An outcome or a blueprint weakened quietly | `test/core/derive.test.ts` "state: a reworded line loses the delivered it earned under the old text" and "state: a blueprint changed with no decision shows under Needs you" |
| P19 | Two worktrees | `test/adapters/store.test.ts` "git-refs: two worktrees keep two focuses and share the records" |
