"""Plan and check the hourly aggregate partitions (used by the GitHub Actions workflow).

Usage (run from the project root):
    python src/partitions.py plan                            # date ranges to fetch, as JSON
    python src/partitions.py plan --refetch-from 2026-01-01  # also re-fetch every day from a date
    python src/partitions.py check                           # fail if any day is missing

`plan` lists every day missing from data/raw/hourly_od since FIRST_DAY, plus the last
RECENT_DAYS days (re-pulled to catch late or corrected records), grouped into one
{start, end} range per month so the workflow can fetch the months in parallel.
Only stdlib is used, so it runs before any dependencies are installed.
"""
import argparse
import json
import os
import sys
from datetime import date, timedelta

FIRST_DAY = date(2025, 1, 1)
RECENT_DAYS = 45
FOLDER = "data/raw/hourly_od"


def present_days(folder: str) -> set[date]:
    """Days that have a trip_date=YYYY-MM-DD/part.parquet file."""
    days = set()
    if not os.path.isdir(folder):
        return days
    for name in os.listdir(folder):
        if name.startswith("trip_date=") and os.path.isfile(os.path.join(folder, name, "part.parquet")):
            try:
                days.add(date.fromisoformat(name.removeprefix("trip_date=")))
            except ValueError:
                pass
    return days


def daterange(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def plan(have: set[date], today: date, refetch_from: date | None) -> list[dict]:
    recent_start = max(FIRST_DAY, today - timedelta(days=RECENT_DAYS))
    if refetch_from:
        recent_start = min(recent_start, max(FIRST_DAY, refetch_from))
    needed = [d for d in daterange(FIRST_DAY, today) if d >= recent_start or d not in have]

    by_month: dict[tuple[int, int], list[date]] = {}
    for d in needed:
        by_month.setdefault((d.year, d.month), []).append(d)
    return [{"start": str(min(ds)), "end": str(max(ds))} for _, ds in sorted(by_month.items())]


def check(have: set[date]) -> list[date]:
    """Days missing between FIRST_DAY and the latest day we have."""
    if not have:
        return [FIRST_DAY]
    return [d for d in daterange(FIRST_DAY, max(have)) if d not in have]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["plan", "check"])
    parser.add_argument("--refetch-from", default="",
                        help="YYYY-MM-DD: re-fetch every day from this date (blank = only missing + recent)")
    parser.add_argument("--folder", default=FOLDER)
    parser.add_argument("--today", default="", help="YYYY-MM-DD (default: today; for testing)")
    args = parser.parse_args()

    have = present_days(args.folder)
    today = date.fromisoformat(args.today) if args.today else date.today()

    if args.command == "plan":
        refetch = date.fromisoformat(args.refetch_from) if args.refetch_from else None
        ranges = plan(have, today, refetch)
        print(f"{len(have)} days present; fetching {len(ranges)} month range(s)", file=sys.stderr)
        print(json.dumps(ranges, separators=(",", ":")))
    else:
        missing = check(have)
        if missing:
            shown = ", ".join(map(str, missing[:20])) + (" ..." if len(missing) > 20 else "")
            print(f"{len(missing)} day(s) missing before {max(have, default=FIRST_DAY)}: {shown}",
                  file=sys.stderr)
            raise SystemExit(1)
        print(f"All {len(have)} days present ({min(have)} to {max(have)}).", file=sys.stderr)


if __name__ == "__main__":
    main()
