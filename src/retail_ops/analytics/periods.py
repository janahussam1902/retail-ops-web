from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from ..core.config import get_settings


def zone() -> ZoneInfo:
    return ZoneInfo(get_settings().business_timezone)


def local_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    """Inclusive local days -> [start, end) in UTC."""
    if end < start:
        start, end = end, start
    tz = zone()
    starts = datetime.combine(start, time.min, tzinfo=tz)
    ends = datetime.combine(end + timedelta(days=1), time.min, tzinfo=tz)
    return starts.astimezone(UTC), ends.astimezone(UTC)


def previous_period(start: date, end: date) -> tuple[date, date]:
    length = (end - start).days + 1
    return start - timedelta(days=length), start - timedelta(days=1)


def today() -> date:
    return datetime.now(zone()).date()


def local(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        # SQLite hands timestamps back without their zone; they are stored in UTC
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(zone())
