<!-- What changed and why, for the person who reads it first. Every section below is checked by check-pr.py. -->

<!-- Replace the next line with yours: Risk: R0, R1 or R2, then "because" and why (R0 up to 50 lines, nothing on the repo's R2 list). -->
Risk: <replace: R0, R1 or R2> because <replace: why this level>

## Assurance

<!-- Each check in the repo's assurance list, run on this PR's head commit: name the commit, then the command and what
it printed, in a fenced block. Re-run and update after every push. -->

## Evidence

### UC<n> <who does what, and what they end up with>

<!-- Per use case: a UI flow as https screenshots, a service as the curl request and its response, a CLI as the
command's run. Plumbing that only enables a use case writes "### Supports UC<n> <how>" with its tests' output. -->

## Signal

<!-- A Success line and a Failure line, each a metric, log line or alert with a threshold and a window to read it over.
Or not-applicable, and why. -->

## Review

<!-- One line each, with its result: Simplify; Self-review, by <model> in a fresh context; Security review; Constitution;
and for UI, UX review (each use case walked as a first-time person from where they land). -->

## Release notes

<!-- One paragraph in its users' words: what changed, for whom, what they now see or do. No PR numbers. Or "No
user-visible change." -->

## User guide

<!-- The guide that walks users through it, by repo path or https URL, and what this change added to it. Or
not-applicable, and why, beside "No user-visible change." -->
