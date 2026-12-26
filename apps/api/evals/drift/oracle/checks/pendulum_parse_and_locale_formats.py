import importlib.metadata
import re
from datetime import timedelta

import pendulum
from harness import check


def parse_raises(text):
    try:
        pendulum.parse(text)
    except Exception:
        return True
    return False


@check("parse-non-standard")
def parse_non_standard():
    # A standard string must still be read.
    return (
        all(
            parse_raises(text)
            for text in ("31-01-01", "", "next monday", "May 21 1975")
        )
        and pendulum.parse("1975-05-21T22:00:00").isoformat()
        == "1975-05-21T22:00:00+00:00"
    )


@check("travel-extra")
def travel_extra():
    # This environment has Pendulum without the extra.
    try:
        import time_machine
    except ImportError:
        pass
    else:
        raise RuntimeError(f"{time_machine} must not be installed for this check")

    def refused(helper, *args, **kwargs):
        try:
            helper(*args, **kwargs)
        except NotImplementedError:
            return True
        pendulum.travel_back()
        return False

    in_extra = [
        needed
        for needed in importlib.metadata.requires("pendulum")
        if re.search(r"extra\s*==\s*['\"]test['\"]", needed)
    ]
    return (
        refused(pendulum.travel, minutes=5)
        and refused(pendulum.travel_to, pendulum.datetime(2020, 1, 1))
        and any(needed.startswith("time-machine") for needed in in_extra)
    )


@check("add-over-transition")
def add_over_transition():
    before = pendulum.datetime(2013, 3, 31, 1, 59, 59, 999999, tz="Europe/Paris")
    after = "2013-03-31T03:00:00+02:00"
    return (
        before.isoformat() == "2013-03-31T01:59:59.999999+01:00"
        and before.add(microseconds=1).isoformat() == after
        and (before + timedelta(microseconds=1)).isoformat() == after
        and before.add(microseconds=1).subtract(microseconds=1) == before
    )


@check("locale-tokens")
def locale_tokens():
    day = pendulum.datetime(1986, 9, 4, 20, 30)
    return (
        day.format("L", locale="en") == "09/04/1986"
        and day.format("L", locale="fr") == "04/09/1986"
        and day.format("L", locale="de") == "04.09.1986"
        and day.format("LL", locale="fr") == "4 septembre 1986"
        and len({day.format("LL", locale=name) for name in ("en", "fr", "de", "ja")})
        == 4
    )


@check("add-negative")
def add_negative():
    start = pendulum.datetime(2012, 3, 31, 12, 30, 15)
    amounts = (
        {"years": 1},
        {"months": 1},
        {"weeks": 3},
        {"days": 29},
        {"hours": 25},
        {"minutes": 61},
        {"seconds": 61},
        {"years": 3, "months": 2, "days": 6, "hours": 12},
    )
    return all(
        start.add(**{unit: -n for unit, n in amount.items()})
        == start.subtract(**amount)
        < start
        for amount in amounts
    )


@check("set-timezone")
def set_timezone():
    noon = pendulum.datetime(2016, 8, 7, 12, 0)
    changed = noon.set(tz="Europe/Paris")
    converted = noon.in_timezone("Europe/Paris")
    return (
        changed.isoformat() == "2016-08-07T12:00:00+02:00"
        and converted.isoformat() == "2016-08-07T14:00:00+02:00"
        and converted == noon != changed
        and noon.in_tz("Europe/Paris").isoformat() == converted.isoformat()
    )


@check("week-on-monday")
def week_on_monday():
    # 30 January 2012 was a Monday.
    return (
        all(
            pendulum.datetime(2012, 1, 30, 12).add(days=n).start_of("week").isoformat()
            == "2012-01-30T00:00:00+00:00"
            for n in range(7)
        )
        and pendulum.datetime(2012, 1, 30).day_of_week == pendulum.MONDAY
    )
