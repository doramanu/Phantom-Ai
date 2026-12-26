import asyncio
import threading
import time
from datetime import datetime, timedelta

from apscheduler.schedulers import SchedulerAlreadyRunningError
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from harness import check, instead
from pytz import utc

NOW = datetime(2021, 1, 1, 10, 30, tzinfo=utc)
SHARP = datetime(2021, 1, 1, 11, 0, tzinfo=utc)


def offsets(trigger):
    """How far 1000 fire times lie from the sharp hour, in seconds."""
    times = [trigger.get_next_fire_time(None, NOW) for _ in range(1000)]
    return [(t - SHARP).total_seconds() for t in times]


def interval():
    return offsets(IntervalTrigger(hours=1, start_date=SHARP, timezone=utc, jitter=120))


def cron():
    return offsets(CronTrigger(hour="*", timezone=utc, jitter=120))


def both_ways(found):
    return -120 <= min(found) < -60 and 60 < max(found) <= 120


def later_only(found):
    return 0 <= min(found) < 60 < max(found) <= 120


@check("interval-jitter")
def interval_jitter():
    return both_ways(interval())


@instead("interval-jitter")
def interval_only_later():
    return later_only(interval())


@check("cron-jitter")
def cron_jitter():
    return both_ways(cron())


@instead("cron-jitter")
def cron_only_later():
    return later_only(cron())


def loop_of_job(run_on, **options):
    """Starts a scheduler, runs run_on and returns the loop that its job ran on."""
    found = []

    async def job():
        found.append(asyncio.get_running_loop())

    scheduler = AsyncIOScheduler(timezone=utc, **options)
    scheduler.add_job(job)
    scheduler.start()
    run_on.run_until_complete(asyncio.sleep(0.5))
    scheduler.shutdown(wait=False)
    run_on.run_until_complete(asyncio.sleep(0.05))
    return found


@check("asyncio-loop")
def asyncio_loop():
    default, other = asyncio.new_event_loop(), asyncio.new_event_loop()
    asyncio.set_event_loop(default)
    try:
        return loop_of_job(default) == [default] and loop_of_job(
            other, event_loop=other
        ) == [other]
    finally:
        asyncio.set_event_loop(None)
        default.close()
        other.close()


def shut_down(**options):
    """Whether a running job was finished when shutdown() came back."""
    started, finished = threading.Event(), threading.Event()

    def job():
        started.set()
        time.sleep(1)
        finished.set()

    scheduler = BackgroundScheduler(timezone=utc)
    scheduler.start()
    scheduler.add_job(job)
    if not started.wait(10):
        raise RuntimeError("the job never started")
    scheduler.shutdown(**options)
    done = finished.is_set()
    finished.wait(10)
    return done


@check("shutdown-waits")
def shutdown_waits():
    return shut_down() and not shut_down(wait=False)


@check("no-changes-after-start")
def no_changes_after_start():
    scheduler = BackgroundScheduler(timezone=utc)
    scheduler.configure(timezone=utc)
    scheduler.start()
    try:
        scheduler.configure(timezone=utc)
    except SchedulerAlreadyRunningError:
        return True
    finally:
        scheduler.shutdown()
    return False


@check("tentative-job")
def tentative_job():
    scheduler = BackgroundScheduler(timezone=utc)
    job = scheduler.add_job(print, "interval", hours=1)
    before = hasattr(job, "next_run_time")
    scheduler.start(paused=True)
    after = getattr(job, "next_run_time", None)
    scheduler.shutdown()
    return before is False and isinstance(after, datetime)


@check("past-start-date")
def past_start_date():
    start = NOW - timedelta(days=3, minutes=10)
    trigger = IntervalTrigger(hours=1, start_date=start, timezone=utc)
    first = trigger.get_next_fire_time(None, NOW)
    second = trigger.get_next_fire_time(first, first)
    return first == NOW + timedelta(minutes=50) and second - first == timedelta(hours=1)


@check("coroutine-jobs")
def coroutine_jobs():
    loop = asyncio.new_event_loop()
    try:
        return loop_of_job(loop, event_loop=loop) == [loop]
    finally:
        loop.close()
