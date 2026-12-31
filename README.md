<p align="center"><img src="assets/banner.svg" alt="wedding-shoot-guard banner" width="100%"></p>

<h1 align="center">wedding-shoot-guard</h1>

<p align="center"><strong>Your booking sheet already knows which wedding will become a dispute — this reads it before the client does.</strong></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="License: MIT"></a>
  <a href="https://github.com/abusamet/wedding-shoot-guard/actions"><img src="https://img.shields.io/badge/CI-GitHub%20Actions-blue.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/Version-0.1.0-green.svg" alt="Version 0.1.0">
  <img src="https://img.shields.io/badge/Language-Python%203.9%2B-blue.svg" alt="Python 3.9+">
  <img src="https://img.shields.io/badge/PRs-Welcome-brightgreen.svg" alt="PRs Welcome">
</p>

## Why This Exists

A wedding studio's promises live in one sheet: an advance that confirms the
date, a balance due on the last event day, photos promised in weeks, video
later still, an album that cannot start until the client sends a selection,
raw files that may exist on exactly one card, and a retention window after
which delivered files may be deleted. Published studio terms in Bangladesh
show the pattern plainly — advances of 30–50% to confirm, balance on the
event day, photo delivery in roughly 4–6 weeks, video in 8–12 weeks, and
file retention measured in weeks. In peak season (December–March) those
clocks collide: two couples confirmed to the same lead on the same day, a
video three weeks overdue with no update sent, an album blocked on a
selection nobody chased.

`wedding-shoot-guard` audits that sheet offline and flags, per booking,
where money, delivery, backup, or retention is about to become a dispute —
with ready-to-send English/Bangla drafts a human reviews first. It never
invents a price or a term: every figure comes from your sheet or from
explicit policy flags you set.

## Key Features

- **Advance & balance** — `ADVANCE_SHORT` (date held, not confirmed, with the
  exact shortfall), `BALANCE_DUE_TODAY` / `BALANCE_OVERDUE` including extra
  hours and transport, `OVERPAID`, and `CANCELLED_ADVANCE_HELD`.
- **Delivery clocks** — `PHOTO_OVERDUE` / `VIDEO_OVERDUE`, `*_DUE_SOON`, and
  `*_DELIVERED_LATE`, from explicit due dates or your photo/video windows.
- **Album blocker** — `SELECTION_WAITING` when photos are delivered but the
  client's album selection has not arrived.
- **Backup & retention** — `BACKUP_RISK` when fewer than your minimum copies
  exist after the event; `RETENTION_EXPIRING` / `RETENTION_PASSED` before
  studio copies are deleted.
- **Double-booked lead** — the same lead photographer on two active bookings
  the same day, flagged on both rows.
- **Bangla-friendly input** — Bangla digits and comma-formatted taka parse
  correctly; client phones are masked in every output.
- **EN/BN drafts** — advance, balance, delivery-update, selection, and
  retention messages with figures taken only from the booking row.
- **Text / JSON / CSV output** and `--strict` (exit 2 on any URGENT booking)
  for morning automation. Standard library only; runs anywhere Python does.

## Architecture

<p align="center"><img src="assets/architecture.svg" alt="Architecture flow" width="100%"></p>

CSV sheet export → policy clocks (advance %, photo/video windows, retention)
→ per-booking findings with URGENT / ACTION / OK verdicts → EN/BN drafts a
human reviews and sends. Nothing is sent automatically, and no client data
leaves the machine.

## Quick Start

```bash
git clone https://github.com/abusamet/wedding-shoot-guard.git
cd wedding-shoot-guard
python -m wedding_shoot_guard examples/bookings.csv --today 2026-12-31
```

Output (verified against the bundled fictional example):

```text
Wedding shoot audit — 2026-12-31
Bookings: 5  URGENT: 3  ACTION: 2  OK: 0
Contract: Tk 244,000  Outstanding: Tk 84,000  Advance shortfall: Tk 12,500  Balance overdue: Tk 14,000
Photo overdue: 0  Video overdue: 0  Backup risks: 1  Double-booked leads: 2  Upcoming (30d): 2
```

Set your own studio terms — the defaults are starting points, not advice:

```bash
python -m wedding_shoot_guard bookings.csv --today 2026-12-31 \
  --advance-pct 30 --photo-days 30 --video-days 60 --retention-days 30 \
  --format json --strict
```

### CSV columns

`booking_id, client, phone, event_date, package_taka, advance_paid_taka,
balance_paid_taka, extra_hours, extra_hour_rate_taka, transport_taka,
photo_due_date, video_due_date, photo_delivered_date, video_delivered_date,
selection_received_date, backup_copies, retention_until, status, lead`

Dates are `YYYY-MM-DD`. Leave `photo_due_date` / `video_due_date` /
`retention_until` blank to compute them from your policy windows. See
[`examples/bookings.csv`](examples/bookings.csv) — all sample data is
fictional.

### As a library

```python
from datetime import date
from wedding_shoot_guard import Policy, audit_rows, read_csv_text, render_text

rows = read_csv_text(open("bookings.csv", encoding="utf-8-sig").read())
result = audit_rows(rows, date.today(), Policy(advance_pct=30, photo_days=30))
print(render_text(result))
```

## Agentic Prompts & Automation

- [`prompts/system_agent.md`](prompts/system_agent.md) — a system prompt for
  an AI assistant that audits bookings from this tool's output only: never
  invent terms, never call a short-advance date "confirmed", keep phones
  masked, drafts are human-sent.
- [`prompts/automation_workflow.md`](prompts/automation_workflow.md) — the
  daily wedding-season run order: double-booked leads and backup risk first,
  then overdue delivery updates, then payment drafts.

## Honest Limitations

- This is an offline sheet auditor, not a CRM, booking engine, or messaging
  tool. It reads a CSV; it does not sync with any studio software.
- Policy defaults (50% advance, 42-day photos, 84-day video, 30-day
  retention) mirror common published terms so the example runs — they are
  **not** recommendations. Set your own contracted terms.
- It cannot know about promises made in chat that never reached the sheet.
  If the sheet is wrong, the audit is wrong.
- Not published on PyPI; install from source (`pip install .`) or run the
  module directly.

## Roadmap

- Multi-event packages (holud / wedding / reception as separate rows rolled
  up per couple)
- Crew-level double-booking (second shooter, cinematographer), not just lead
- Album print-stage tracking after selection
- Optional MCP wrapper so agents can run the audit as a tool

## Contributing

Issues and pull requests are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).
Keep sample data fictional and add tests for new flags.

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 Abu Samet Ibna Haque.
