# Subscription & Renewal Tracker

Tailnet-only tracker for subscriptions, renewals, expiring credits and
certificates — a personal "what renews next, and when do I need to act?"
page in the Service Launcher fleet on the NUC.

- List sorted by next renewal (unknown dates last, never invented),
  with a days-left countdown badge per entry.
- Reminder filters: due in ≤ 7 / ≤ 30 / ≤ 90 days, or date unknown.
- Cost, billing period, and auto-renew on/off/unknown per entry, plus
  a known-recurring-cost-per-year summary.
- Add / edit / delete entries in the page; they persist on the NUC.
- No bank/Plaid integration, no credentials, no ads, no external calls.
  The server binds `127.0.0.1` only and is exposed tailnet-only via
  Tailscale Serve — never Funnel.

## Data & privacy

Entries live in `data.json` next to `server.py` on the NUC. That file is
**gitignored on purpose**: this code repo is public, personal renewal
data is not. A fresh clone starts with an empty tracker.

## Run

`python3 server.py` (env: `SUBSCRIPTION_TRACKER_PORT`, default 8125;
`SUBSCRIPTION_TRACKER_DATA` to override the data file path).
On the NUC it runs as the OpenRC service `subscription-tracker`,
exposed tailnet-only via Tailscale Serve on port 8485:

    sudo rc-service subscription-tracker restart   # start / restart
    sudo rc-service subscription-tracker status

Tests: `python3 -m unittest test_subscription_tracker -v`
(generic fixtures + temp data file; never touches real entries).

Version: see `VERSION`.

- v1.0.2 (Dec 15, 2026): follows the phone's automatic light/dark
  appearance (`prefers-color-scheme` + `color-scheme: light dark`) with
  neutral surfaces in both modes instead of the fixed navy theme;
  countdown badges, dialog, form controls, and toast are theme-aware too.
- v1.0.1 (Dec 15, 2026): the page is its own momentum scroll container
  (`overflow-y:auto` + `-webkit-overflow-scrolling:touch` +
  `overscroll-behavior:contain`), so the list scrolls inside the Service
  Launcher's fixed viewer frame on iOS instead of refusing to move;
  embedded top padding now includes the safe-area inset so the title
  clears the launcher Awake/✕ row.
