# SPDX-License-Identifier: MIT
from datetime import date

from wedding_shoot_guard.core import (
    Policy, audit_rows, drafts_for, mask_phone, parse_number, read_csv_text,
    render_csv, render_text, to_jsonable,
)
from wedding_shoot_guard.cli import main

TODAY = date(2026, 12, 31)


def row(**kw):
    base = dict(booking_id="W-1", client="A & B (fictional)", phone="01700000001",
                event_date="2027-01-15", package_taka="60000",
                advance_paid_taka="30000", balance_paid_taka="0",
                extra_hours="0", extra_hour_rate_taka="0", transport_taka="0",
                photo_due_date="", video_due_date="", photo_delivered_date="",
                video_delivered_date="", selection_received_date="",
                backup_copies="0", retention_until="", status="booked", lead="Lead A")
    base.update(kw)
    return base


def codes(result, idx=0):
    return [f.code for f in result["bookings"][idx].findings]


def test_clean_upcoming_booking_is_ok():
    r = audit_rows([row()], TODAY)
    assert codes(r) == [] and r["bookings"][0].verdict == "OK"


def test_advance_short_amount():
    r = audit_rows([row(advance_paid_taka="10000")], TODAY)
    assert "ADVANCE_SHORT" in codes(r)
    assert r["summary"]["advance_shortfall_taka"] == 20000


def test_custom_advance_pct():
    r = audit_rows([row(advance_paid_taka="18000")], TODAY, Policy(advance_pct=30))
    assert "ADVANCE_SHORT" not in codes(r)


def test_balance_overdue_includes_extras_and_transport():
    r = audit_rows([row(event_date="2026-12-20", balance_paid_taka="20000",
                        extra_hours="2", extra_hour_rate_taka="2000",
                        transport_taka="5000", backup_copies="2")], TODAY)
    assert "BALANCE_OVERDUE" in codes(r)
    assert r["bookings"][0].contract_taka == 69000
    assert r["bookings"][0].outstanding_taka == 19000


def test_overpaid_flagged():
    r = audit_rows([row(balance_paid_taka="40000")], TODAY)
    assert "OVERPAID" in codes(r)


def test_photo_and_video_overdue():
    r = audit_rows([row(event_date="2026-09-01", balance_paid_taka="30000",
                        backup_copies="2")], TODAY)
    assert "PHOTO_OVERDUE" in codes(r) and "VIDEO_OVERDUE" in codes(r)
    assert r["bookings"][0].verdict == "URGENT"


def test_due_soon_not_overdue():
    r = audit_rows([row(event_date="2026-11-25", balance_paid_taka="30000",
                        backup_copies="2")], TODAY)  # photo due 2027-01-06
    assert "PHOTO_DUE_SOON" in codes(r) and "PHOTO_OVERDUE" not in codes(r)


def test_delivered_late_recorded():
    r = audit_rows([row(event_date="2026-10-10", balance_paid_taka="30000",
                        photo_delivered_date="2026-12-01",
                        video_delivered_date="2026-12-30",
                        selection_received_date="2026-12-05",
                        backup_copies="2", retention_until="2027-03-01")], TODAY)
    assert "PHOTO_DELIVERED_LATE" in codes(r)


def test_explicit_due_dates_override_policy():
    r = audit_rows([row(event_date="2026-12-01", balance_paid_taka="30000",
                        photo_due_date="2027-02-01", video_due_date="2027-03-01",
                        backup_copies="2")], TODAY)
    assert "PHOTO_OVERDUE" not in codes(r) and "PHOTO_DUE_SOON" not in codes(r)


def test_selection_waiting():
    r = audit_rows([row(event_date="2026-10-10", balance_paid_taka="30000",
                        photo_delivered_date="2026-11-15",
                        video_delivered_date="2026-12-20",
                        backup_copies="2", retention_until="2027-03-01")], TODAY)
    assert "SELECTION_WAITING" in codes(r)


def test_backup_risk_only_after_event():
    upcoming = audit_rows([row(backup_copies="0")], TODAY)
    assert "BACKUP_RISK" not in codes(upcoming)
    done = audit_rows([row(event_date="2026-12-20", balance_paid_taka="30000",
                           backup_copies="1")], TODAY)
    assert "BACKUP_RISK" in codes(done)


def test_retention_expiring_and_passed():
    exp = audit_rows([row(event_date="2026-10-10", balance_paid_taka="30000",
                          photo_delivered_date="2026-11-15",
                          video_delivered_date="2026-12-20",
                          selection_received_date="2026-11-20",
                          backup_copies="2", retention_until="2027-01-05")], TODAY)
    assert "RETENTION_EXPIRING" in codes(exp)
    passed = audit_rows([row(event_date="2026-10-10", balance_paid_taka="30000",
                             photo_delivered_date="2026-11-15",
                             video_delivered_date="2026-12-20",
                             selection_received_date="2026-11-20",
                             backup_copies="2", retention_until="2026-12-15")], TODAY)
    assert "RETENTION_PASSED" in codes(passed)


def test_double_booked_lead():
    r = audit_rows([row(), row(booking_id="W-2")], TODAY)
    assert codes(r, 0) == ["DOUBLE_BOOKED_LEAD"]
    assert codes(r, 1) == ["DOUBLE_BOOKED_LEAD"]
    assert r["summary"]["double_booked"] == 2


def test_cancelled_skips_clocks_but_flags_advance():
    r = audit_rows([row(status="cancelled", event_date="2026-09-01")], TODAY)
    assert codes(r) == ["CANCELLED_ADVANCE_HELD"]


def test_bangla_digits_and_phone_mask():
    assert parse_number("৬০,০০০") == 60000
    assert mask_phone("01700000001") == "0170***001"
    r = audit_rows([row(package_taka="৬০০০০", advance_paid_taka="৩০০০০")], TODAY)
    assert codes(r) == []


def test_missing_phone_and_date():
    r = audit_rows([row(phone="", event_date="")], TODAY)
    assert "MISSING_PHONE" in codes(r) and "MISSING_EVENT_DATE" in codes(r)


def test_drafts_en_bn_with_figures():
    r = audit_rows([row(advance_paid_taka="10000")], TODAY)
    drafts = drafts_for(r["bookings"][0])
    assert drafts and "20,000" in drafts[0] and "BN:" in drafts[0]


def test_renderers_and_json():
    r = audit_rows([row(advance_paid_taka="10000")], TODAY)
    assert "ADVANCE_SHORT" in render_text(r)
    assert "ADVANCE_SHORT" in render_csv(r)
    data = to_jsonable(r)
    assert data["summary"]["bookings"] == 1
    assert data["bookings"][0]["phone_masked"] == "0170***001"


def test_read_csv_text_strips():
    rows = read_csv_text("booking_id, client\nW-9, A & B \n")
    assert rows[0]["client"] == "A & B"


def test_cli_strict_exit(tmp_path, capsys):
    path = tmp_path / "b.csv"
    path.write_text(
        "booking_id,client,phone,event_date,package_taka,advance_paid_taka,"
        "balance_paid_taka,backup_copies,status,lead\n"
        "W-1,A & B,01700000001,2026-09-01,60000,30000,30000,2,booked,Lead A\n",
        encoding="utf-8")
    assert main([str(path), "--today", "2026-12-31", "--strict"]) == 2
    assert "PHOTO_OVERDUE" in capsys.readouterr().out
