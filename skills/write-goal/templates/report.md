# Report to the owner

The shape of every message to the owner about a run: a status, an answer to "eta?", the end message. Blanks are
filled at each report, never sent as they are.

{{FILL: two or three lines: where the run is, what changed since the last report, and the ETA in the owner's local time with its zone}}

**Waiting on you.** {{FILL: one line per decision: what it is and where it came from, in one sentence; the run's recommendation; what happens until you answer}}

**Blocked.** {{FILL: what is stuck, on what, since when; or "nothing"}}

**In flight.** {{FILL: what runs now, each with its time left}}

**Idle holders.** {{FILL: sessions, worktrees, machines or locks held with nothing running, and what frees each; or "none"}}

**At the end**, after these: a row per plan (what shipped, its PR, each gate's commands and output); merged, deployed,
green and verified live, each yes or no; what was skipped, removed or left out, and why; every ruling the run made.

Links: the tracking page and, at the end, the evidence report, each at its current version.

Before an item goes under Waiting on, read the owner's answers in this session, their mail and Slack: one they already
answered is acted on, never asked twice. A ticket id carries its title (PTL-191 "Tracking pages"). No em-dashes.
