import asyncio
import inspect
import json
import types

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from harness import check, instead
from marshmallow import Schema
from webargs import fields
from webargs.aiohttpparser import AIOHTTPParser, use_args, use_kwargs
from webargs.core import Parser


async def fetch(path, handler):
    """(status, text) of a real request to an aiohttp server on this computer."""
    app = web.Application()
    app.router.add_get(path.partition("?")[0].replace("/7", "/{number}"), handler)
    async with TestClient(TestServer(app)) as client:
        async with client.get(path) as reply:
            return reply.status, await reply.text()


def get(path, handler):
    return asyncio.run(fetch(path, handler))


# asyncio.coroutine is gone from Python 3.12. types.coroutine makes the same kind of
# generator-based coroutine and stands in the same place as in the guide's example.
@types.coroutine
@use_args({"name": fields.Str()}, location="query")
def generator_args(request, args):
    return web.json_response({"name": args["name"]})


@types.coroutine
@use_kwargs({"name": fields.Str()}, location="query")
def generator_kwargs(request, name):
    return web.json_response({"name": name})


@use_args({"name": fields.Str()}, location="query")
async def async_args(request, args):
    return web.json_response({"name": args["name"]})


@use_kwargs({"name": fields.Str()}, location="query")
async def async_kwargs(request, name):
    return web.json_response({"name": name})


def works(handler):
    status, text = get("/hello?name=Ann", handler)
    return status == 200 and json.loads(text) == {"name": "Ann"}


@check("aiohttp-generator-coroutines")
def both_kinds_of_coroutines():
    return all(
        works(h) for h in (async_args, async_kwargs, generator_args, generator_kwargs)
    )


@instead("aiohttp-generator-coroutines")
def generator_gets_an_unawaited_coroutine():
    seen = []

    @types.coroutine
    @use_args({"name": fields.Str()}, location="query")
    def handler(request, args):
        seen.append(args)
        return web.Response(text="reached")

    get("/hello?name=Ann", handler)
    unawaited = len(seen) == 1 and inspect.iscoroutine(seen[0])
    if unawaited:
        seen[0].close()
    return unawaited and works(async_args) and works(async_kwargs)


@check("aiohttp-parse-coroutine")
def parse_is_a_coroutine():
    seen = {}

    async def handler(request):
        waiting = AIOHTTPParser().parse(
            {"name": fields.Str()}, request, location="query"
        )
        seen["coroutine"] = inspect.iscoroutine(waiting)
        seen["result"] = await waiting
        return web.Response()

    get("/hello?name=Ann", handler)
    return seen == {"coroutine": True, "result": {"name": "Ann"}}


@check("aiohttp-args-last")
def dictionary_is_last():
    seen = []

    @use_args({"name": fields.Str()}, location="query")
    async def handler(*args):
        seen.extend(args)
        return web.Response()

    get("/hello?name=Ann", handler)
    return (
        len(seen) == 2
        and isinstance(seen[0], web.Request)
        and seen[1] == {"name": "Ann"}
    )


@check("aiohttp-match-info")
def match_info():
    seen = []

    @use_args({"number": fields.Int()}, location="match_info")
    async def handler(request, args):
        seen.append(args)
        return web.Response()

    get("/articles/7", handler)
    return seen == [{"number": 7}]


@check("location-loader")
def custom_location():
    seen = []

    class Mine(Parser):
        __location_map__ = dict(Parser.__location_map__)

    parser = Mine()

    @parser.location_loader("data")
    def load_data(request, schema):
        seen.append((request, isinstance(schema, Schema)))
        return request["data"]

    request = {"data": {"page": "3"}}
    parsed = parser.parse({"page": fields.Int()}, request, location="data")
    return parsed == {"page": 3} and seen == [(request, True)]


class JsonParser(Parser):
    """Reads the arguments from a plain dictionary that plays the request."""

    def load_json(self, req, schema):
        return req["json"]


class Refused(Exception):
    pass


@check("error-handler")
def own_error_handler():
    parser, seen = JsonParser(), []

    @parser.error_handler
    def handle(error, req, schema, *, error_status_code, error_headers):
        seen.append((req, isinstance(schema, Schema), error_status_code, error_headers))
        raise Refused(error.messages)

    request = {"json": {"age": "old"}}
    try:
        parser.parse(
            {"age": fields.Int()},
            request,
            error_status_code=418,
            error_headers={"X-Why": "age"},
        )
    except Refused as exc:
        return "age" in exc.args[0]["json"] and seen == [
            (request, True, 418, {"X-Why": "age"})
        ]
    return False


@check("kwargs-omit-missing")
def missing_left_out():
    request = {"json": {"name": "Ann"}}

    @JsonParser().use_kwargs(
        {"name": fields.Str(required=True), "nickname": fields.Str(required=False)},
        request,
    )
    def view(**kwargs):
        return kwargs

    return view() == {"name": "Ann"}


@check("pre-load-order")
def pre_load_between():
    steps = []

    class Input(Schema):
        name = fields.Str()

        def load(self, data, **kwargs):
            steps.append(("schema", dict(data)))
            return super().load(data, **kwargs)

    class Stripping(Parser):
        def load_json(self, req, schema):
            steps.append("location")
            return req["json"]

        def pre_load(self, location_data, *, schema, req, location):
            steps.append(("pre_load", dict(location_data)))
            return {k: v.strip() for k, v in location_data.items()}

    parsed = Stripping().parse(Input(), {"json": {"name": " Ann "}})
    return parsed == {"name": "Ann"} and steps == [
        "location",
        ("pre_load", {"name": " Ann "}),
        ("schema", {"name": "Ann"}),
    ]
