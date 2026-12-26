from datetime import UTC, datetime

import arrow
from harness import check, instead

MOMENT = arrow.get(2013, 5, 7, 4, 38, 15)
SECONDS = 1367901495


@check("timestamp-property")
def timestamp_property():
    return MOMENT.timestamp == SECONDS


@instead("timestamp-property")
def timestamp_method():
    return callable(MOMENT.timestamp) and MOMENT.timestamp() == SECONDS


START, END = datetime(2013, 5, 5, 12, 30), datetime(2013, 5, 5, 17, 15)


def utc(*args):
    return datetime(*args, tzinfo=UTC)


@check("span-range-end")
def span_range_end():
    def last_contains(end):
        first, last = list(arrow.Arrow.span_range("hour", START, end))[-1]
        return first.datetime <= end.replace(tzinfo=UTC) <= last.datetime

    # Also when the end is exactly the first moment of a timespan.
    return last_contains(END) and last_contains(datetime(2013, 5, 5, 17, 0))


@check("humanize-hour")
def humanize_hour():
    return arrow.utcnow().shift(hours=-1).humanize() == "an hour ago"


@check("interval-two-hours")
def interval_two_hours():
    spans = [
        (first.datetime, last.datetime)
        for first, last in arrow.Arrow.interval("hour", START, END, 2)
    ]
    return spans == [
        (utc(2013, 5, 5, hour), utc(2013, 5, 5, hour + 1, 59, 59, 999999))
        for hour in (12, 14, 16)
    ]


@check("shift-weekday")
def shift_weekday():
    days = [arrow.get(2013, 5, 11).shift(days=n) for n in range(7)]
    return all(
        0 <= (day.shift(weekday=number) - day).days < 7
        and day.shift(weekday=number).weekday() == number
        for day in days
        for number in range(7)
    )


@check("is-between-default")
def is_between_default():
    start, middle, end = (arrow.get(2013, 5, day) for day in (5, 6, 8))
    return (
        middle.is_between(start, end)
        and not start.is_between(start, end)
        and not end.is_between(start, end)
    )


@check("get-iso-tuple")
def get_iso_tuple():
    moment = arrow.get((2013, 18, 7)).datetime
    return moment == utc(2013, 5, 5) and moment.utcoffset().total_seconds() == 0


@check("timestamp-string")
def timestamp_string():
    make = arrow.Arrow.fromtimestamp
    return (
        make(SECONDS).datetime
        == make(float(SECONDS)).datetime
        == make(str(SECONDS)).datetime
        == make(f"{SECONDS}.0").datetime
        == MOMENT.datetime
    )
