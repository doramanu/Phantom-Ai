from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import arrow
import pytz
from dateutil import tz
from harness import check, instead


@check("utc-tzinfo")
def utc_tzinfo():
    return repr(arrow.utcnow().tzinfo) == "tzutc()"


@instead("utc-tzinfo")
def utc_from_the_standard_library():
    return arrow.utcnow().tzinfo is UTC


def zones_from_names():
    parsed = arrow.get("2013-05-05 Europe/Warsaw", "YYYY-MM-DD ZZZ")
    return [
        parsed.tzinfo,
        arrow.utcnow().to("Asia/Baku").tzinfo,
        arrow.now("US/Pacific").tzinfo,
    ]


@check("names-from-dateutil")
def names_from_dateutil():
    return all(isinstance(zone, tz.tzfile) for zone in zones_from_names())


@instead("names-from-dateutil")
def names_from_zoneinfo():
    names = ["Europe/Warsaw", "Asia/Baku", "US/Pacific"]
    zones = zones_from_names()
    return (
        all(isinstance(z, ZoneInfo) for z in zones) and [z.key for z in zones] == names
    )


@check("tzinfo-objects")
def tzinfo_objects():
    name = "America/New_York"
    utc = arrow.get(2013, 5, 5, 12)

    def works(zone):
        made = arrow.get(datetime(2013, 5, 5), zone)
        there = utc.to(zone)
        return (
            made.isoformat() == "2013-05-05T00:00:00-04:00"
            and there.isoformat() == "2013-05-05T08:00:00-04:00"
        )

    return all(map(works, [tz.gettz(name), pytz.timezone(name), ZoneInfo(name)]))


@check("ambiguous-fold")
def ambiguous_fold():
    earlier = arrow.Arrow(2019, 10, 27, 2, tzinfo="Europe/Paris", fold=0)
    later = earlier.replace(fold=1)
    return (
        earlier.ambiguous
        and earlier.isoformat() == "2019-10-27T02:00:00+02:00"
        and later.isoformat() == "2019-10-27T02:00:00+01:00"
        and later.timestamp() - earlier.timestamp() == 3600
    )


@check("humanize-granularity")
def humanize_granularity():
    present = arrow.utcnow()
    future = present.shift(minutes=66)
    text = future.humanize(present, granularity=["hour", "minute"])
    return text == "in an hour and 6 minutes"


@check("dehumanize-days")
def dehumanize_days():
    now = arrow.get(2021, 4, 20, 22, 27, 34, 787885)
    return now - now.dehumanize("2 days ago") == timedelta(days=2)


@check("rfc3339-format")
def rfc3339_format():
    moment = arrow.get(2020, 5, 27, 10, 30, 35)
    return moment.format(arrow.FORMAT_RFC3339) == "2020-05-27 10:30:35+00:00"


@check("replace-timezone")
def replace_timezone():
    before = arrow.get(2013, 5, 12, 3, 29, 35, 334214)
    after = before.replace(tzinfo="US/Pacific")
    return before.naive == after.naive and after.utcoffset() == timedelta(hours=-7)
