# SPDX-License-Identifier: MIT
"""Command line entry point. Author: Abu Samet Ibna Haque"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .core import Policy, audit_rows, read_csv_text, render_csv, render_text, to_jsonable


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="wedding-shoot-guard",
        description="Audit wedding photography bookings: advance, balance, "
                    "photo/video delivery clocks, backup and retention risk.")
    parser.add_argument("csv_file", help="Bookings CSV (see examples/bookings.csv)")
    parser.add_argument("--today", default=date.today().isoformat(),
                        help="Audit date YYYY-MM-DD (default: today)")
    parser.add_argument("--format", choices=["text", "json", "csv"], default="text")
    parser.add_argument("--advance-pct", type=float, default=50.0,
                        help="Advance %% of package required to confirm a date")
    parser.add_argument("--photo-days", type=int, default=42,
                        help="Photo delivery window in days after the event")
    parser.add_argument("--video-days", type=int, default=84,
                        help="Video delivery window in days after the event")
    parser.add_argument("--retention-days", type=int, default=30,
                        help="Days delivered files are retained by the studio")
    parser.add_argument("--strict", action="store_true",
                        help="Exit 2 when any booking is URGENT")
    args = parser.parse_args(argv)

    rows = read_csv_text(Path(args.csv_file).read_text(encoding="utf-8-sig"))
    policy = Policy(advance_pct=args.advance_pct, photo_days=args.photo_days,
                    video_days=args.video_days, retention_days=args.retention_days)
    result = audit_rows(rows, date.fromisoformat(args.today), policy)
    if args.format == "json":
        print(json.dumps(to_jsonable(result), ensure_ascii=False, indent=2))
    elif args.format == "csv":
        sys.stdout.write(render_csv(result))
    else:
        sys.stdout.write(render_text(result))
    if args.strict and result["summary"]["urgent"]:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
