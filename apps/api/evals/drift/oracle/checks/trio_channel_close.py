import gc
import math
import threading

import trio
import trio.testing
from harness import check


def run(main):
    async def limited():
        with trio.fail_after(10):
            return await main()

    return trio.run(limited)


def closed(channel):
    """Closed channels refuse every use."""
    use = getattr(channel, "receive_nowait", None)
    try:
        use() if use else channel.send_nowait("x")
    except trio.ClosedResourceError:
        return True
    except (trio.WouldBlock, trio.EndOfChannel, trio.BrokenResourceError):
        pass
    return False


@check("channel-close")
def channel_close():
    async def main():
        send, receive = trio.open_memory_channel(1)
        if closed(send) or closed(receive):
            return False
        await send.aclose()
        await receive.aclose()
        send2, receive2 = trio.open_memory_channel(1)
        async with send2, receive2:
            if closed(send2) or closed(receive2):
                return False
        return all(map(closed, (send, receive, send2, receive2)))

    return run(main)


@check("not-on-collect")
def not_on_collect():
    async def main():
        send, receive = trio.open_memory_channel(1)
        del send
        gc.collect()
        try:
            receive.receive_nowait()  # EndOfChannel if the sender were closed
        except trio.WouldBlock:
            return receive.statistics().open_send_channels == 1
        return False

    return run(main)


@check("clones")
def clones():
    async def main():
        first, receive = trio.open_memory_channel(1)
        second, third = first.clone(), first.clone()
        for send, others in ((first, 2), (second, 1)):
            await send.aclose()
            if receive.statistics().open_send_channels != others:
                return False
            try:
                receive.receive_nowait()
            except trio.WouldBlock:
                continue
            return False
        third.send_nowait("last")
        if await receive.receive() != "last":
            return False
        await third.aclose()
        try:
            await receive.receive()
        except trio.EndOfChannel:
            return True
        return False

    return run(main)


@check("run-finished")
def run_finished():
    async def answer():
        return "ran"

    async def main():
        token = trio.lowlevel.current_trio_token()
        inside = await trio.to_thread.run_sync(trio.from_thread.run, answer)
        return token, inside

    token, inside = run(main)
    result = []

    def late():
        try:
            result.append(trio.from_thread.run(answer, trio_token=token))
        except BaseException as exc:
            result.append(type(exc))

    thread = threading.Thread(target=late, daemon=True)
    thread.start()
    thread.join(10)
    return inside == "ran" and result == [trio.RunFinishedError]


@check("consumer-closed")
def consumer_closed():
    async def main():
        send, receive = trio.open_memory_channel(5)
        await send.send(1)
        await receive.aclose()
        try:
            await send.send(2)
        except trio.BrokenResourceError:
            return True
        return False

    return run(main)


@check("no-buffer")
def no_buffer():
    async def waits(first, second):
        done = []

        async def begin():
            await first()
            done.append(True)

        async with trio.open_nursery() as nursery:
            nursery.start_soon(begin)
            await trio.testing.wait_all_tasks_blocked(0.05)
            waiting = not done
            await second()
        return waiting and done == [True]

    async def main():
        send, receive = trio.open_memory_channel(0)

        async def give():
            await send.send("x")

        return await waits(give, receive.receive) and await waits(receive.receive, give)

    return run(main)


@check("unbounded-buffer")
def unbounded_buffer():
    async def main():
        send, receive = trio.open_memory_channel(math.inf)
        for number in range(20000):
            await send.send(number)
        return receive.statistics().current_buffer_used == 20000

    return run(main)
