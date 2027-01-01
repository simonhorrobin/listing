---
loop: ops-notice-sender
product: listing
owner: simonhorrobin
status: Closed
parent: null
blocked-by: []
worktrees: []
prs: []
triggers: []
---

# [ARCHIVED] Ops notice sender for the sweep

## Status

Closed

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
- 2027-01-01: live evidence recorded from the gateway journal. First
  sender-carrying firing was the 00:30 UTC run (the 2026-12-31
  18:30-20:30 firings ran the pre-sender image). Notices: `**[/]
  listing sweep: changed**` / `changes 16` at 00:32:52 UTC, HTTP 201,
  a full sweep behind it (128 dates scraped, 0 challenges, 0 errors);
  `**[~] listing sweep: pending**` / `cloudflare challenge` / `next
  retry 19:30 UTC` at 18:30:04 UTC, HTTP 201, the first-challenge-of-
  window path. Ten quiet firings posted nothing; no budget warning on
  any run. Journal-first holds: the rendered text of every notice is in
  the journal.
- Note for whoever next reads the box journal: every Quadlet one-shot
  line appears twice (podman attached-mode forwarding plus conmon's
  journald driver; the paired PIDs carry identical timestamps and one
  of them is the podman client). One run, one post -- dedupe journal
  lines before counting anything.

## Outcomes

### Outcome 1: The ops group sees the sweep's verdict

Tests:
- [x] A real firing posts the house-format verdict. Live 2027-01-01
      (see Action): `changed` with counts after a full sweep at
      00:32:52 UTC and first-challenge-of-window `pending` with cause
      at 18:30:04 UTC, both HTTP 201; quiet firings post nothing.
- [x] Journal on the box holds the rendered text of every notice
      (verified for both 2027-01-01 notices)

### Outcome 2: The fleet's never-list stays never

Tests:
- [x] No notice carries content rows, raw error text, digests or
      sub-second timestamps; no budget warning logged on any
      2026-12-31 to 2027-01-01 run (both live notices are headline
      plus counts/cause only)
