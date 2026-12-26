"""Sends one request to GitHub, and sends it again when that can do no harm."""

import asyncio

import httpx

PAUSES_S = (2, 5, 10)  # between the tries


async def request(
    client: httpx.AsyncClient, method: str, path: str, **kwargs
) -> httpx.Response:
    """Reading is repeated after a lost connection or a short problem at GitHub. Writing
    only if there was no connection yet: otherwise it may have worked, and there would
    be two of something."""
    for pause in (*PAUSES_S, None):
        try:
            reply = await client.request(method, path, **kwargs)
            if pause is None or method != "GET" or reply.status_code < 500:
                return reply
        except httpx.HTTPError as exc:
            not_sent = isinstance(exc, httpx.ConnectError | httpx.ConnectTimeout)
            if pause is None or not (method == "GET" or not_sent):
                raise
        await asyncio.sleep(pause)
    raise AssertionError("not reached")
