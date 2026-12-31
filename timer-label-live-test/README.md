---
loop: timer-label-live-test
product: listing
owner: simonhorrobin
status: Closed
parent: null
blocked-by: []
worktrees: []
prs: []
triggers: []
---

# [ARCHIVED] Timer label live test

## Status

Closed

**Owner:** simonhorrobin

## Context

Driven by the tinsnip control-plane loop `timer-schedule-labels`
(fleet timer schedules from OCI image labels). Its outcome tests were
never run live: the renderer has only ever run from install.sh, never
off an auto-update. This loop records the live-test changes made in
this repo to close those tests, per the cross-repo rule: the driving
loop keeps the reasoning; this loop records what changed here and why.

## Observations

- The listing image carries no timer label today; the gateway's
  listing timer runs its tinsnip unit-file schedule (hourly at :30 UK).
- The listing release workflow only builds on image-affecting paths;
  a workflow-only change needs a manual `workflow_dispatch` to build.
- Test plan (four forced builds, each reverted after observation):
  1. add a valid timer label (hourly at :45 UK) — expect a drop-in,
     a changed timer, and a Signal `changed` line;
  2. replace with a non-calendar label — expect rejection, schedule
     untouched, Signal `FAILED` line;
  3. replace with a below-floor label (elapses 5 min apart) — same
     expectation;
  4. remove the label — expect the drop-in removed and the unit-file
     schedule restored.
- The :45 and :30 firings are inert except when the sweep is due
  (--when-due), so the intermediate schedules are harmless.

## Orientation

The label mechanism gives a product control of its own schedule; the
veto tests prove the fleet keeps the final say. Exercising them needs
real images on the real deploy path — fixtures cannot prove the
auto-update hook fires the renderer.

## Decision

Run the four-build test sequence on Simon's instruction
(2026-12-31), each build announced by its merge subject so the deploy
notifier says what shipped.

## Action

Executed 2026-12-31. Four squash-merged PRs, each a one-line release.yml
label change with a manual workflow_dispatch (the paths filter skips
workflow-only changes):

1. PR #5: valid label, hourly :45 UK — drop-in written with exactly
   `[Timer]` / `OnCalendar=` / `OnCalendar=<label>`, timer moved :30 to
   :45, `changed` line posted.
2. PR #6: non-calendar label — rejected ("not a calendar expression"),
   :45 schedule untouched, `FAILED` line posted (HTTP 201).
3. PR #7: every-5-minutes label — rejected ("elapses 5 min apart, floor
   is 15 min"), schedule untouched, `FAILED` posted.
4. PR #8: label removed — drop-in deleted, timer returned to the
   tinsnip unit-file schedule (hourly :30, next 17:30 UTC), `label
   removed` line posted.

All observations from the gateway's journal; the Signal lines reached
the API (HTTP 201 each). The test branch was deleted after PR #8.

## Outcomes

### Outcome 1: The tinsnip timer-schedule-labels tests are exercised live

Tests:
- [x] Valid label lands, drop-in appears, timer next-elapse moves
- [x] Malformed label rejected with schedule and Signal evidence
- [x] Below-floor label rejected with schedule and Signal evidence
- [x] Label removal restores the unit-file schedule

### Outcome 2: listing main ends where it started

Tests:
- [x] release.yml holds no timer label after the sequence
- [x] the deployed image has no timer label after the sequence
