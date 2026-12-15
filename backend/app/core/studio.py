"""The studio's time zone: dates of classes are days in this zone.

The same constant is in the database trigger fn_session_edit_guard()
(migration 0006) and in the frontend (utils/format.ts).
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

STUDIO_TIME_ZONE = ZoneInfo("Europe/Vilnius")


def studio_date(moment: datetime) -> date:
    """The calendar day of a moment in the studio (moment must carry a time zone)."""
    return moment.astimezone(STUDIO_TIME_ZONE).date()
