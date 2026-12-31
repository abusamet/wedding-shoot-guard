# SPDX-License-Identifier: MIT
"""Offline audit for wedding photography / cinematography bookings.

Author: Abu Samet Ibna Haque

A studio's booking sheet usually holds the whole promise: an advance that
confirms the date, a balance due on the last event day, photo and video
delivery windows counted in weeks, a client album selection that blocks the
album, raw files that exist on one card or one drive, and a retention date
after which delivered files may be deleted. This module reads that sheet
(CSV) and flags where money, delivery, backup, or retention is about to
become a dispute. It never invents a package price, advance percentage, or
delivery promise: every figure comes from the sheet or from explicit
policy arguments supplied by the studio.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional

BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

URGENT_CODES = {
    "PHOTO_OVERDUE", "VIDEO_OVERDUE", "BACKUP_RISK", "DOUBLE_BOOKED_LEAD",
    "BALANCE_OVERDUE", "RETENTION_PASSED",
}


def parse_number(value: object) -> float:
    """Parse a taka/count cell, accepting Bangla digits and commas."""
    if value is None:
        return 0.0
    text = str(value).translate(BN_DIGITS).replace(",", "").replace("৳", "").strip()
    if not text:
        return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def parse_date(value: object) -> Optional[date]:
    if value is None:
        return None
    text = str(value).translate(BN_DIGITS).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def mask_phone(phone: str) -> str:
    digits = "".join(ch for ch in str(phone).translate(BN_DIGITS) if ch.isdigit())
    if len(digits) < 7:
        return "***" if digits else ""
    return digits[:4] + "***" + digits[-3:]


@dataclass
class Policy:
    """Studio-supplied terms. Defaults mirror common published BD terms
    (advance to confirm, balance on the event day, photos in weeks, video
    later) but every studio must set its own."""

    advance_pct: float = 50.0
    photo_days: int = 42
    video_days: int = 84
    retention_days: int = 30
    due_soon_days: int = 7
    selection_wait_days: int = 14
    min_backup_copies: int = 2


@dataclass
class Finding:
    code: str
    detail: str
    amount_taka: float = 0.0

    @property
    def urgent(self) -> bool:
        return self.code in URGENT_CODES


@dataclass
class Booking:
    booking_id: str
    client: str
    phone_masked: str
    event_date: Optional[date]
    status: str
    lead: str
    package_taka: float
    extras_taka: float
    transport_taka: float
    advance_paid_taka: float
    balance_paid_taka: float
    photo_due: Optional[date]
    video_due: Optional[date]
    findings: List[Finding] = field(default_factory=list)

    @property
    def contract_taka(self) -> float:
        return self.package_taka + self.extras_taka + self.transport_taka

    @property
    def paid_taka(self) -> float:
        return self.advance_paid_taka + self.balance_paid_taka

    @property
    def outstanding_taka(self) -> float:
        return max(0.0, self.contract_taka - self.paid_taka)

    @property
    def verdict(self) -> str:
        if any(f.urgent for f in self.findings):
            return "URGENT"
        if self.findings:
            return "ACTION"
        return "OK"


def _row_get(row: Dict[str, str], *names: str) -> str:
    for name in names:
        if row.get(name):
            return row[name]
    return ""


def audit_rows(rows: Iterable[Dict[str, str]], today: date,
               policy: Optional[Policy] = None) -> Dict[str, object]:
    policy = policy or Policy()
    bookings: List[Booking] = []
    raw_rows = list(rows)

    # Double-booked lead: same lead, same event date, more than one active booking.
    lead_dates: Dict[str, List[str]] = {}
    for row in raw_rows:
        status = (_row_get(row, "status") or "booked").strip().lower()
        lead = _row_get(row, "lead", "lead_photographer").strip()
        event = parse_date(_row_get(row, "event_date"))
        if lead and event and status not in ("cancelled", "canceled"):
            lead_dates.setdefault(f"{lead}|{event.isoformat()}", []).append(
                _row_get(row, "booking_id").strip() or "?")
    double_booked = {k: v for k, v in lead_dates.items() if len(v) > 1}

    for row in raw_rows:
        status = (_row_get(row, "status") or "booked").strip().lower()
        event = parse_date(_row_get(row, "event_date"))
        extra_hours = parse_number(_row_get(row, "extra_hours"))
        extra_rate = parse_number(_row_get(row, "extra_hour_rate_taka", "extra_hour_rate"))
        booking = Booking(
            booking_id=_row_get(row, "booking_id").strip() or "?",
            client=_row_get(row, "client", "client_name").strip(),
            phone_masked=mask_phone(_row_get(row, "phone")),
            event_date=event,
            status=status,
            lead=_row_get(row, "lead", "lead_photographer").strip(),
            package_taka=parse_number(_row_get(row, "package_taka", "package")),
            extras_taka=extra_hours * extra_rate,
            transport_taka=parse_number(_row_get(row, "transport_taka", "transport")),
            advance_paid_taka=parse_number(_row_get(row, "advance_paid_taka", "advance_paid")),
            balance_paid_taka=parse_number(_row_get(row, "balance_paid_taka", "balance_paid")),
            photo_due=parse_date(_row_get(row, "photo_due_date"))
                or (event + timedelta(days=policy.photo_days) if event else None),
            video_due=parse_date(_row_get(row, "video_due_date"))
                or (event + timedelta(days=policy.video_days) if event else None),
        )
        f = booking.findings
        cancelled = status in ("cancelled", "canceled")
        event_passed = bool(event and event < today)
        event_today_or_past = bool(event and event <= today)

        if not booking.phone_masked and not cancelled:
            f.append(Finding("MISSING_PHONE", "No client phone on the booking row."))
        if event is None and not cancelled:
            f.append(Finding("MISSING_EVENT_DATE", "No event_date; delivery clocks cannot start."))

        if cancelled:
            if booking.advance_paid_taka > 0:
                f.append(Finding(
                    "CANCELLED_ADVANCE_HELD",
                    "Cancelled booking still holds an advance; confirm in writing "
                    "whether it is retained, transferred to a new date, or refunded.",
                    booking.advance_paid_taka))
            bookings.append(booking)
            continue

        # Money: advance confirms the date; balance is due on the event day.
        required_advance = booking.package_taka * policy.advance_pct / 100.0
        if event and event >= today and booking.advance_paid_taka < required_advance:
            f.append(Finding(
                "ADVANCE_SHORT",
                f"Advance paid Tk {booking.advance_paid_taka:,.0f} of required "
                f"Tk {required_advance:,.0f} ({policy.advance_pct:g}% of package); "
                "date is not confirmed by the studio's own terms.",
                required_advance - booking.advance_paid_taka))
        if booking.paid_taka > booking.contract_taka and booking.contract_taka > 0:
            f.append(Finding(
                "OVERPAID",
                f"Paid Tk {booking.paid_taka:,.0f} against a contract of "
                f"Tk {booking.contract_taka:,.0f}; refund or credit the excess.",
                booking.paid_taka - booking.contract_taka))
        if event_today_or_past and booking.outstanding_taka > 0:
            code = "BALANCE_OVERDUE" if event_passed else "BALANCE_DUE_TODAY"
            f.append(Finding(
                code,
                f"Balance of Tk {booking.outstanding_taka:,.0f} is still open "
                f"after the event day (contract Tk {booking.contract_taka:,.0f}, "
                f"paid Tk {booking.paid_taka:,.0f}).",
                booking.outstanding_taka))

        # Delivery clocks.
        for kind, due, delivered in (
            ("PHOTO", booking.photo_due, parse_date(_row_get(row, "photo_delivered_date"))),
            ("VIDEO", booking.video_due, parse_date(_row_get(row, "video_delivered_date"))),
        ):
            if delivered and due and delivered > due:
                f.append(Finding(
                    f"{kind}_DELIVERED_LATE",
                    f"{kind.title()} delivered {(delivered - due).days} day(s) after "
                    f"the promised date {due.isoformat()}."))
            elif not delivered and due and event_passed:
                if today > due:
                    f.append(Finding(
                        f"{kind}_OVERDUE",
                        f"{kind.title()} was due {due.isoformat()} "
                        f"({(today - due).days} day(s) ago) and is not delivered."))
                elif (due - today).days <= policy.due_soon_days:
                    f.append(Finding(
                        f"{kind}_DUE_SOON",
                        f"{kind.title()} is due {due.isoformat()} "
                        f"({(due - today).days} day(s) left)."))

        # Album selection blocks the album.
        photo_delivered = parse_date(_row_get(row, "photo_delivered_date"))
        selection = parse_date(_row_get(row, "selection_received_date"))
        if photo_delivered and not selection and \
                (today - photo_delivered).days > policy.selection_wait_days:
            f.append(Finding(
                "SELECTION_WAITING",
                f"Photos delivered {(today - photo_delivered).days} day(s) ago; "
                "album selection still not received, so the album clock has not started."))

        # Backup: one card / one drive is one accident away from a refund.
        backup_copies = parse_number(_row_get(row, "backup_copies"))
        if event_passed and backup_copies < policy.min_backup_copies:
            f.append(Finding(
                "BACKUP_RISK",
                f"Only {backup_copies:g} backup copy/copies recorded after the event; "
                f"policy minimum is {policy.min_backup_copies}. Copy the raw files "
                "before any card is reused."))

        # Retention: delivered files may be deleted after the window.
        retention_until = parse_date(_row_get(row, "retention_until"))
        if retention_until is None and photo_delivered:
            retention_until = photo_delivered + timedelta(days=policy.retention_days)
        if retention_until and photo_delivered:
            if today > retention_until:
                f.append(Finding(
                    "RETENTION_PASSED",
                    f"Retention window ended {retention_until.isoformat()}; confirm "
                    "the client downloaded everything before deleting studio copies."))
            elif (retention_until - today).days <= policy.due_soon_days:
                f.append(Finding(
                    "RETENTION_EXPIRING",
                    f"Retention ends {retention_until.isoformat()}; remind the client "
                    "to download and back up the delivered files."))

        key = f"{booking.lead}|{event.isoformat()}" if booking.lead and event else ""
        if key in double_booked:
            others = [b for b in double_booked[key] if b != booking.booking_id]
            f.append(Finding(
                "DOUBLE_BOOKED_LEAD",
                f"Lead '{booking.lead}' is on {len(double_booked[key])} bookings on "
                f"{event.isoformat()} (also: {', '.join(others)}). Assign a second team "
                "or move one booking before the date is confirmed to both clients."))

        bookings.append(booking)

    def total(code: str) -> float:
        return sum(fd.amount_taka for b in bookings for fd in b.findings if fd.code == code)

    def count(code: str) -> int:
        return sum(1 for b in bookings for fd in b.findings if fd.code == code)

    summary = {
        "today": today.isoformat(),
        "bookings": len(bookings),
        "urgent": sum(1 for b in bookings if b.verdict == "URGENT"),
        "action": sum(1 for b in bookings if b.verdict == "ACTION"),
        "ok": sum(1 for b in bookings if b.verdict == "OK"),
        "contract_taka": sum(b.contract_taka for b in bookings if b.status not in ("cancelled", "canceled")),
        "outstanding_taka": sum(b.outstanding_taka for b in bookings if b.status not in ("cancelled", "canceled")),
        "advance_shortfall_taka": total("ADVANCE_SHORT"),
        "balance_overdue_taka": total("BALANCE_OVERDUE") + total("BALANCE_DUE_TODAY"),
        "photo_overdue": count("PHOTO_OVERDUE"),
        "video_overdue": count("VIDEO_OVERDUE"),
        "backup_risks": count("BACKUP_RISK"),
        "double_booked": count("DOUBLE_BOOKED_LEAD"),
        "upcoming_30d": sum(1 for b in bookings if b.event_date
                            and today <= b.event_date <= today + timedelta(days=30)
                            and b.status not in ("cancelled", "canceled")),
    }
    return {"summary": summary, "bookings": bookings}


def read_csv_text(text: str) -> List[Dict[str, str]]:
    reader = csv.DictReader(io.StringIO(text))
    return [{(k or "").strip(): (v or "").strip() for k, v in row.items() if k}
            for row in reader]


def drafts_for(booking: Booking) -> List[str]:
    """Ready-to-send EN/BN drafts. The studio reviews and sends; nothing is
    sent automatically, and figures come only from the booking row."""
    drafts: List[str] = []
    codes = {f.code for f in booking.findings}
    name = booking.client or "there"
    if codes & {"ADVANCE_SHORT"}:
        short = next(f.amount_taka for f in booking.findings if f.code == "ADVANCE_SHORT")
        drafts.append(
            f"EN: Hello {name}, your date is held but not confirmed yet — "
            f"Tk {short:,.0f} of the advance is still due. Please complete it so we "
            "can lock the team for your day.\n"
            f"BN: আসসালামু আলাইকুম {name}, আপনার তারিখটি এখনো কনফার্ম হয়নি — "
            f"অগ্রিমের আরও {short:,.0f} টাকা বাকি আছে। টিম লক করতে অনুগ্রহ করে "
            "পেমেন্টটি সম্পূর্ণ করুন।")
    if codes & {"BALANCE_OVERDUE", "BALANCE_DUE_TODAY"}:
        drafts.append(
            f"EN: Hello {name}, a balance of Tk {booking.outstanding_taka:,.0f} is "
            "open on your booking. Delivery starts once the balance is cleared, "
            "as agreed at booking.\n"
            f"BN: আসসালামু আলাইকুম {name}, আপনার বুকিংয়ে {booking.outstanding_taka:,.0f} "
            "টাকা বকেয়া আছে। বুকিংয়ের শর্ত অনুযায়ী বকেয়া পরিশোধের পর ডেলিভারি শুরু হবে।")
    if codes & {"PHOTO_OVERDUE", "VIDEO_OVERDUE", "PHOTO_DUE_SOON", "VIDEO_DUE_SOON"}:
        drafts.append(
            f"EN: Hello {name}, an honest update on your delivery: it is in final "
            "editing and we will share the exact delivery date today rather than "
            "keep you waiting without news.\n"
            f"BN: আসসালামু আলাইকুম {name}, আপনার ডেলিভারি নিয়ে সৎ আপডেট: কাজটি শেষ "
            "পর্যায়ের এডিটিংয়ে আছে, আজই সঠিক ডেলিভারির তারিখ জানিয়ে দিচ্ছি।")
    if "SELECTION_WAITING" in codes:
        drafts.append(
            f"EN: Hello {name}, your photos are with you — please send your album "
            "selection so we can start the album design.\n"
            f"BN: আসসালামু আলাইকুম {name}, ছবিগুলো আপনার কাছে পৌঁছেছে — অ্যালবাম ডিজাইন "
            "শুরু করতে অনুগ্রহ করে পছন্দের ছবিগুলো পাঠান।")
    if codes & {"RETENTION_EXPIRING", "RETENTION_PASSED"}:
        drafts.append(
            f"EN: Hello {name}, please download and back up your delivered files "
            "now — studio copies are kept only for the agreed retention window.\n"
            f"BN: আসসালামু আলাইকুম {name}, অনুগ্রহ করে ডেলিভারি পাওয়া ফাইলগুলো এখনই "
            "ডাউনলোড করে ব্যাকআপ রাখুন — স্টুডিওর কপি শুধু সম্মত সময় পর্যন্ত রাখা হয়।")
    return drafts


def render_text(result: Dict[str, object]) -> str:
    s = result["summary"]  # type: ignore[assignment]
    lines = [
        f"Wedding shoot audit — {s['today']}",
        f"Bookings: {s['bookings']}  URGENT: {s['urgent']}  ACTION: {s['action']}  OK: {s['ok']}",
        f"Contract: Tk {s['contract_taka']:,.0f}  Outstanding: Tk {s['outstanding_taka']:,.0f}  "
        f"Advance shortfall: Tk {s['advance_shortfall_taka']:,.0f}  "
        f"Balance overdue: Tk {s['balance_overdue_taka']:,.0f}",
        f"Photo overdue: {s['photo_overdue']}  Video overdue: {s['video_overdue']}  "
        f"Backup risks: {s['backup_risks']}  Double-booked leads: {s['double_booked']}  "
        f"Upcoming (30d): {s['upcoming_30d']}",
        "",
    ]
    for b in result["bookings"]:  # type: ignore[union-attr]
        when = b.event_date.isoformat() if b.event_date else "no-date"
        lines.append(f"[{b.verdict}] {b.booking_id} {b.client} {b.phone_masked} "
                      f"event {when} lead {b.lead or '-'} "
                      f"contract Tk {b.contract_taka:,.0f} paid Tk {b.paid_taka:,.0f}")
        for fd in b.findings:
            lines.append(f"  - {fd.code}: {fd.detail}")
        for draft in drafts_for(b):
            lines.append("  draft> " + draft.replace("\n", "\n  draft> "))
    return "\n".join(lines) + "\n"


def to_jsonable(result: Dict[str, object]) -> Dict[str, object]:
    return {
        "summary": result["summary"],
        "bookings": [
            {
                "booking_id": b.booking_id, "client": b.client,
                "phone_masked": b.phone_masked,
                "event_date": b.event_date.isoformat() if b.event_date else None,
                "status": b.status, "lead": b.lead, "verdict": b.verdict,
                "contract_taka": b.contract_taka, "paid_taka": b.paid_taka,
                "outstanding_taka": b.outstanding_taka,
                "photo_due": b.photo_due.isoformat() if b.photo_due else None,
                "video_due": b.video_due.isoformat() if b.video_due else None,
                "findings": [{"code": fd.code, "detail": fd.detail,
                              "amount_taka": fd.amount_taka} for fd in b.findings],
                "drafts": drafts_for(b),
            }
            for b in result["bookings"]  # type: ignore[union-attr]
        ],
    }


def render_csv(result: Dict[str, object]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["booking_id", "client", "phone_masked", "event_date", "lead",
                     "verdict", "contract_taka", "paid_taka", "outstanding_taka",
                     "finding_codes"])
    for b in result["bookings"]:  # type: ignore[union-attr]
        writer.writerow([b.booking_id, b.client, b.phone_masked,
                         b.event_date.isoformat() if b.event_date else "", b.lead,
                         b.verdict, f"{b.contract_taka:.0f}", f"{b.paid_taka:.0f}",
                         f"{b.outstanding_taka:.0f}",
                         ";".join(fd.code for fd in b.findings)])
    return out.getvalue()
