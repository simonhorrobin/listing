# Archived

- **Closed**: 2027-01-01 23:08 UTC
- **Status**: Succeeded
- **Summary**: Listing's sweep now posts its verdict to the ops group in
  the house notice format. The sender shipped on listing main (e397198)
  with fleet wiring (tinsnip PR #37, signal-net join, on-box SIGNAL env
  keys) on 2026-12-31; live evidence on 2027-01-01: `changed` with
  `changes 16` after a full sweep (128 dates, 0 errors) at 00:32:52 UTC
  and first-challenge-of-window `pending` with cause and next retry at
  18:30:04 UTC, both HTTP 201, quiet firings silent, journal-first
  holding.
- **Outcomes**: 3/3 tests passed.
- **Follow-up**: the FAILED-with-cause paths are proven by tests only;
  the first live FAILED notice also satisfies the cause test of the
  driving loop (tinsnip abyss-ops-messages, outcome 2). Note for
  journal readers: Quadlet one-shots log every container line twice
  (podman attached forwarding plus conmon journald); one run, one post.
