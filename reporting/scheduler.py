#!/usr/bin/env python3
"""
Runs the weekly report on a schedule. Used as the `reporter` container's command.

REPORT_SCHEDULE  day and time, e.g. "MON 07:00" (default)
REPORT_TIMEZONE  IANA timezone for the schedule (default Europe/London)
REPORT_ON_START  "true" to also build a report as soon as the container starts
"""

import datetime as dt
import os
import time
import traceback
from zoneinfo import ZoneInfo

from weekly_report import run

DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]


def parse_schedule(text):
    day, clock = text.strip().upper().split()
    hour, minute = (int(x) for x in clock.split(":"))
    return DAYS.index(day), hour, minute


def next_run(now, weekday, hour, minute):
    candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    candidate += dt.timedelta(days=(weekday - now.weekday()) % 7)
    if candidate <= now:
        candidate += dt.timedelta(days=7)
    return candidate


def safe_run():
    try:
        run()
    except Exception:  # keep the scheduler alive; the next run may succeed
        traceback.print_exc()


def main():
    tz = ZoneInfo(os.environ.get("REPORT_TIMEZONE", "Europe/London"))
    schedule = os.environ.get("REPORT_SCHEDULE", "MON 07:00")
    weekday, hour, minute = parse_schedule(schedule)

    if os.environ.get("REPORT_ON_START", "true").lower() == "true":
        safe_run()

    while True:
        now = dt.datetime.now(tz)
        target = next_run(now, weekday, hour, minute)
        print(f"Next report: {target:%a %d %b %Y %H:%M %Z}", flush=True)
        while dt.datetime.now(tz) < target:
            time.sleep(min(300, max(1, (target - dt.datetime.now(tz)).total_seconds())))
        safe_run()


if __name__ == "__main__":
    main()
