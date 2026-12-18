This file belongs to the "The tracking page" and "The tracker" parts of the lifecycle section of [`SKILL.md`](../SKILL.md).

**The tracking page.** The owner follows the run on one page, never by
reading the state branch. Before the first push, publish it with the
claude-artifacts tools (`publish_version`, a new artifact, private to its
owner; sharing is the owner's choice) and write its link at the top of the
progress file, `Tracking: https://claude.ai/artifact/... ETA: 2026-12-17 14:00 EST`,
the template's first blank. ETA means merged and live, from measured times, in
the owner's local time (`date +%Z`, never UTC), with no idle nights or weekends
in it; watch windows are listed separately and block nothing.
`check-goal.py` fails a progress file without that line, an ETA in UTC, or
one earlier than the Now line. Every open plan carries its own ETA, one line per plan
(`- Plan N ETA: YYYY-MM-DD HH:MM <zone>`) under What is left, restated at every
state change; a finished plan needs none. At
every push of the progress file, republish the page from the files as pushed
(`get_artifact` on the link gives its slug and live version, then
`publish_version`), so it is never behind the branch. It shows, read at that
push:

- the run's ETA and each open plan's, in the owner's local time, from
  measured durations;
- Now, Waiting on and In flight, with the push's time;
- each plan and each of its steps with its state: to do, in flight, in the
  plan branch, ticked;
- every PR: its link, its CI state and its merge state (`gh pr view`);
- every gate: its baseline, its last reading with its time and commit, and
  whether it holds;
- the rulings and the owner corrections;
- each step's and each PR's evidence, from its evidence file or body, on the
  page and not only linked: the commands and their output, test counts,
  mutation results (`N of M killed`, each survivor), screenshots, curl
  exchanges, the deployed sha, gate readings.

The run ends with one self-contained evidence report: a new page, private to
the owner, built from `evidence/goal.md` and the PR bodies, that a reader
follows without the repo: every use case with its proof, every PR with its
evidence, each gate's baseline and final reading, the rulings, and what was
skipped and why. Its screenshots are images in the page (`publish_files`),
never links into a branch.

**The tracker**, for a repo whose settings name one (`tracker` in
`.claude/loopkit.json`, written by `adopt`). A goal tracks one parent issue,
the master plan's `Issue:` line, with its title, as `Issue: ABC-12: <title>`
(`check-goal.py` fails a master plan without it). Issues the run files are sub-issues of a named parent
(`tracker.parents`, by kind), never top level. Found work gets its own ticket
and never joins the goal unless the ask cannot work without it. Issues worked this period carry the
repo's current period: its sprint, or its week label where it uses one (`tracker.week_label`). Work on the repo's own tooling and process (the
kit, the constitution, CLAUDE.md, rules, goal kits) is maintenance: it goes
under `tracker.maintenance_parent`, on `tracker.maintenance_track`, never top
level and never on a product or standards track. Dev-loop, local-test-versus-CI
and delivery-wait issues go there too; one may carry a related link to the
goal that owns the theme, never sit as a grandchild under it. A tracker
write goes to the chief of staff with SendMessage, straight or through the L2, as `jira: <what, why, parent, owner, source>` (`linear: …` is still accepted), and the chief of staff makes it through `tracker.handoff`.
