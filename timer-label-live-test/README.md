---
loop: timer-label-live-test
product: listing
owner: simonhorrobin
status: Act
parent: null
blocked-by: []
worktrees: []
prs: []
triggers: []
---

# Timer label live test

## Status

Act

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

Not started. PR links and observations recorded as the sequence runs.

## Outcomes

### Outcome 1: The tinsnip timer-schedule-labels tests are exercised live

Tests:
- [ ] Valid label lands, drop-in appears, timer next-elapse moves
- [ ] Malformed label rejected with schedule and Signal evidence
- [ ] Below-floor label rejected with schedule and Signal evidence
- [ ] Label removal restores the unit-file schedule

### Outcome 2: listing main ends where it started

Tests:
- [ ] release.yml holds no timer label after the sequence
- [ ] the deployed image has no timer label after the sequence
