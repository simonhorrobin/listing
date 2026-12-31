---
loop: ops-notice-sender
product: listing
owner: simonhorrobin
status: Act
parent: null
blocked-by: []
worktrees: []
prs: []
triggers: []
---

# Ops notice sender for the sweep

## Status

Act

**Owner:** simonhorrobin

## Context

Driven by the tinsnip ooda loop `abyss-ops-messages`: its outcome test
"listing posts a verdict for its sweep" failed verification on
2026-12-31 — the sweep reported to logs and a healthchecks ping only,
and a Cloudflare challenge or the per-window attempt cap could stop the
sweep with no one told. This loop records the change to this repo per
the cross-repo rule; the reasoning lives in the driving loop.

## Observations

- The sweep runs hourly via tinsnip's listing-maintain one-shot
  container with `--when-due`; a full sweep runs at most once per
  window, plus quiet not-due exits.
- The fleet posts ops notices through the signal-cli-rest-api on the
  gateway; the signal container answers as `signal` on signal-net and
  pl already shows the container-port pattern (SIGNAL_URL /
  SIGNAL_IDENTITY / SIGNAL_TARGET env, JSON POST to /v2/send,
  text_mode styled).

## Decision

Simon, 2026-12-31 ("do the listing sender"): port the house notice
helper into this repo, wire it into the sweep's verdict points (ok /
changed / partial and critical FAILED / first-challenge-of-window
pending / attempt-cap FAILED / fatal exception), and post through the
signal API. Not-due exits stay quiet; repeated challenges in one window
post once (state unchanged).

## Action

- listing: sender module under src/ plus daily.py wiring and tests,
  247 passing. Landed on main as e397198 (2026-12-31) — pushed
  directly, not via PR: a housekeeping slip after the test branch was
  deleted, flagged here for the record. Posts are journal-first and
  best-effort, so a failed notice never changes the sweep's exit code.
- tinsnip PR #37 (merged): listing-maintain.container joins
  signal-net.
- gateway box: the three SIGNAL env keys appended to the on-box
  listing.env from the box's notice.conf (values stay on the box);
  tinsnip pulled and daemon-reloaded.

## Outcomes

### Outcome 1: The ops group sees the sweep's verdict

Tests:
- [ ] A real firing posts the house-format verdict (bare `[/] listing
      sweep` on an unremarkable sweep, `changed` with counts when the
      content moved, `[!] ... FAILED` with cause on failure paths);
      expected at the 18:30 UTC firing on deploy day
- [ ] Journal on the box holds the rendered text of every notice

### Outcome 2: The fleet's never-list stays never

Tests:
- [ ] No notice carries content rows, raw error text, digests or
      sub-second timestamps (budget warnings absent from the journal
      after the first live runs)
