"""Recording windows for the live recorder on GitHub Actions (standard library only).

Cyprus local time. They cover everything METHOD.md compares:
  Mon-Fri 06:30-22:15  morning, the 09-17 trial window, the 17-19 buffer, the 19-22 evening control
  Sat-Sun 08:30-17:30  the weekend control (09-17)
Recording only inside these hours keeps the load on GitHub proportionate (~95 runner-hours a week).

  python collect/windows.py     # exit 0 if now is inside a window (prints minutes left), else exit 1
"""
from __future__ import annotations

import datetime as dt
import sys
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Nicosia")
WINDOWS = {"weekday": (dt.time(6, 30), dt.time(22, 15)), "weekend": (dt.time(8, 30), dt.time(17, 30))}


def window_end(now: dt.datetime | None = None) -> dt.datetime | None:
    """End of the window we are in now, or None when outside all windows."""
    now = now or dt.datetime.now(TZ)
    start, end = WINDOWS["weekday" if now.weekday() < 5 else "weekend"]
    if not (start <= now.time() < end):
        return None
    return now.replace(hour=end.hour, minute=end.minute, second=0, microsecond=0)


if __name__ == "__main__":
    e = window_end()
    if e is None:
        print("outside recording window")
        sys.exit(1)
    print(f"inside recording window, {(e - dt.datetime.now(TZ)).total_seconds() / 60:.0f} min left")
