# Automation workflow

1. Export the studio booking sheet to CSV (columns in examples/bookings.csv).
2. Run every morning in wedding season:
   `python -m wedding_shoot_guard bookings.csv --today YYYY-MM-DD --strict`
3. Act in this order: DOUBLE_BOOKED_LEAD and BACKUP_RISK first (internal),
   then PHOTO_OVERDUE / VIDEO_OVERDUE client updates, then ADVANCE_SHORT
   and BALANCE_OVERDUE payment drafts, then SELECTION_WAITING and
   RETENTION_EXPIRING reminders.
4. After each event, update backup_copies only after the copy is verified
   on a second device — never from intention.
5. Weekly: export `--format csv` and review outstanding taka and overdue
   deliveries with the team.
