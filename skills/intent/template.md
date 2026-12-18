# Intent: <short title in the originator's words>

Author: <name> (<role>) with Claude. Status: draft | accepted <date>.
Ticket: <key or "none yet">.

## Problem

What is wrong today, for whom, how often, and what it costs. Two to four
sentences. Cite where the evidence came from (ticket, support thread,
metric, code).

## Proposed outcome

What a person will see or be able to do that they cannot today. State it as
observable behaviour, not as a mechanism.

## Affected users and systems

Roles and rough numbers. Services, repos, teams, external parties.

## Asks

Every ask, numbered, in the originator's words: A1, A2, ... The master plan
carries them over, and each one is built and proven or dropped by the
originator by name.

## Out of scope and assumptions

What this work will not do, and every assumption it makes, each confirmed by
the originator. An assumption nobody confirmed is an open question.

## Constraints

What must not change, and who set that. Deadlines with their reason. Limits
that exist in the code today (rate limits, quotas, policies) that the outcome
has to live within.

## People and their data

Each outcome's data walked through change, sharing, removal and failure. Every
choice that falls out, with the originator's answer.

## Grants

How far the run may go: open PRs | merge them when their checks hold | ship
(merge, deploy and watch each phase's signals, rolling back and retrying until
done). Every other permission it may use without asking (schema changes, paid
calls, environments, data), each named exactly. Anything not named here that
cannot be undone waits for the originator. Each grant quotes the
originator's words and when they gave them; a grant with no words was not
given.

## Proof

What would show it is done: items, each with its
verifications and who makes each one. Each verification passes or fails (a
test, a build, a screenshot, a metric) and keeps the output it gave. Ends
with the riskiest assumption and what would show it false.

## How it should run

Best handled by: Opus 5.5 or Fable 5.2 as the project lead model, and why, from write-goal's `models.md`. Name the steps that need
opus, and the mechanical ones haiku can do.

## Open questions

Each with who can answer it. An open question is not a blocker to planning;
it is a marker the planner must carry.
