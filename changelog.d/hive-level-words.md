The hive reads a level word (`lead`, `product-engineer`, `epic`, `worker`, `chief`) as its L-number, as `hooks/level.py` does, so a session set with `ade level <s> lead` stays reachable. A received message's frame is shorter: one hive line and the block, without the explanatory sentence.

| Change | Where |
| --- | --- |
| Map level words to L0 to L3 before the registry and identity checks | `hooks/hive.ts` |
| Drop the frame's explanatory sentence; shorten the unknown, team, unplaced and relayed lines | `hooks/hive.ts`, `skills/orchestrate/hive-rule.md`, `README.md` |
| Cover a level word from the env; follow the shorter frame | `hooks/hive.test.ts` |

Upgrading: no manual action needed. Sessions pick it up on `/reload-plugins`.
