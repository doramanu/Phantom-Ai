import asyncio
import queue
import threading
import time

import janus
from harness import check


def in_loop(main):
    async def limited():
        return await asyncio.wait_for(main(), 20)

    return asyncio.run(limited())


async def finish(q):
    q.close()
    await q.wait_closed()


def error_of(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except Exception as exc:
        return type(exc)
    return None


@check("thread-and-asyncio")
def thread_and_asyncio():
    """A real thread talks to a coroutine, and gets an answer back."""

    async def main():
        there, back = janus.Queue(), janus.Queue()
        loop, threads = asyncio.get_running_loop(), []

        def worker():
            threads.append(threading.get_ident())
            there.sync_q.put("ping")
            threads.append(back.sync_q.get(timeout=10))

        job = loop.run_in_executor(None, worker)
        got = await there.async_q.get()
        await back.async_q.put(got + "-pong")
        await job
        await finish(there)
        await finish(back)
        return threads[0] != threading.get_ident() and threads[1] == "ping-pong"

    return in_loop(main)


@check("two-interfaces")
def two_interfaces():
    """Both faces belong to the same queue: what goes in on one comes out on the other."""

    async def main():
        q = janus.Queue()
        q.sync_q.put(1)
        await q.async_q.put(2)
        sizes = (q.sync_q.qsize(), q.async_q.qsize())
        got = (await q.async_q.get(), q.sync_q.get())
        await finish(q)
        return sizes == (2, 2) and got == (1, 2)

    return in_loop(main)


def use_like_the_standard_queue(q):
    """Everything the standard queue documents, with what it answers."""
    seen = [q.empty(), q.full(), q.qsize()]
    seen.append(error_of(q.get_nowait))
    seen.append(error_of(q.get, block=False))
    seen.append(error_of(q.get, True, 0.05))
    seen.append(error_of(q.get, timeout=-1))
    q.put("a")
    q.put("b", True, 1)
    seen += [q.empty(), q.full(), q.qsize()]
    seen.append(error_of(q.put_nowait, "c"))
    seen.append(error_of(q.put, "c", block=False))
    seen.append(error_of(q.put, "c", timeout=0.05))
    seen.append(error_of(q.put, "c", timeout=-1))
    seen += [q.get(), q.get(timeout=1)]
    joined = threading.Event()

    def wait():
        q.join()
        joined.set()

    waiting = threading.Thread(target=wait, daemon=True)
    waiting.start()
    q.task_done()
    seen.append(joined.wait(0.2))
    q.task_done()
    seen.append(joined.wait(10))
    seen.append(error_of(q.task_done))
    return seen


@check("sync-like-standard")
def sync_like_standard():
    async def main():
        q = janus.Queue(2)
        # In a thread, because the calls block.
        seen = await asyncio.to_thread(use_like_the_standard_queue, q.sync_q)
        await finish(q)
        return seen

    expected = use_like_the_standard_queue(queue.Queue(2))
    return queue.Full in expected and in_loop(main) == expected


async def use_like_the_asyncio_queue(q):
    seen = [q.empty(), q.full(), q.qsize(), q.maxsize]
    seen.append(error_of(q.get_nowait))
    await q.put("a")
    q.put_nowait("b")
    seen += [q.empty(), q.full(), q.qsize()]
    seen.append(error_of(q.put_nowait, "c"))
    # put() waits while the queue is full
    putting = asyncio.create_task(q.put("c"))
    await asyncio.sleep(0.1)
    seen.append(putting.done())
    seen.append(await q.get())
    await asyncio.wait_for(putting, 5)
    seen += [await q.get(), q.get_nowait()]
    # get() waits while it is empty
    getting = asyncio.create_task(q.get())
    await asyncio.sleep(0.1)
    seen.append(getting.done())
    await q.put("d")
    seen.append(await asyncio.wait_for(getting, 5))
    # join() waits until every item is done
    joining = asyncio.create_task(q.join())
    for _ in range(4):
        await asyncio.sleep(0.05)
        seen.append(joining.done())
        q.task_done()
    await asyncio.wait_for(joining, 5)
    await asyncio.wait_for(q.join(), 5)
    seen.append(error_of(q.task_done))
    return seen


@check("async-like-asyncio")
def async_like_asyncio():
    async def janus_queue():
        q = janus.Queue(2)
        seen = await use_like_the_asyncio_queue(q.async_q)
        await finish(q)
        return seen

    async def asyncio_queue():
        return await use_like_the_asyncio_queue(asyncio.Queue(2))

    expected = in_loop(asyncio_queue)
    return asyncio.QueueFull in expected and in_loop(janus_queue) == expected


@check("create-in-coroutine")
def create_in_coroutine():
    async def main():
        q = janus.Queue()
        for i in range(1000):  # no size given, so it never gets full
            q.async_q.put_nowait(i)
        first = await q.async_q.get()
        await finish(q)
        return first == 0

    return in_loop(main)


@check("thread-joins")
def thread_joins():
    """join() in the thread returns only after the coroutine marked the last item."""

    async def main():
        q = janus.Queue()
        returned = []

        def threaded():
            for i in range(20):
                q.sync_q.put(i)
            q.sync_q.join()
            returned.append(time.monotonic())

        job = asyncio.get_running_loop().run_in_executor(None, threaded)
        got = [await q.async_q.get() for _ in range(20)]
        for _ in range(19):
            q.async_q.task_done()
        await asyncio.sleep(0.2)
        early = bool(returned)
        q.async_q.task_done()
        await job
        await finish(q)
        return got == list(range(20)) and not early and len(returned) == 1

    return in_loop(main)


@check("close-then-wait")
def close_then_wait():
    async def main():
        q = janus.Queue()
        await q.async_q.put(1)
        await q.async_q.get()
        before = q.closed
        q.close()
        await q.wait_closed()
        refused = error_of(q.sync_q.put, 1) is RuntimeError
        return not before and q.closed and refused

    return in_loop(main)
