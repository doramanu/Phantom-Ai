import asyncio
import json

from harness import check, instead
from quart import (
    Quart,
    Response,
    abort,
    current_app,
    flash,
    g,
    get_flashed_messages,
    websocket,
)


def new_app(**options):
    app = Quart(__name__, **options)
    app.secret_key = "a secret for this test"
    app.logger.disabled = True
    return app


def answer(app, path="/", **options):
    """The status and the text of the answer to one request."""

    async def main():
        response = await app.test_client().get(path, **options)
        data = await response.get_data()
        return response, data if isinstance(data, str) else data.decode()

    response, text = asyncio.run(main())
    return response, text


def aborted(*args, **kwargs):
    app = new_app()

    @app.route("/")
    async def index():
        abort(*args, **kwargs)

    response, text = answer(app)
    return response.status_code, text


@check("abort-name")
def abort_name():
    status, text = aborted(400, description="What went wrong", name="Special Name")
    plain, _ = aborted(409)
    given = aborted(Response("Message", status=202))
    return (
        status == 400
        and "What went wrong" in text
        and "Special Name" in text
        and plain == 409
        and given == (202, "Message")
    )


@instead("abort-name")
def abort_takes_no_name():
    try:
        abort(400, description="What went wrong", name="Special Name")
    except TypeError as exc:
        refused = "unexpected keyword argument 'name'" in str(exc)
    except Exception:
        refused = False
    status, text = aborted(400, description="What went wrong")
    return refused and status == 400 and "What went wrong" in text


def flashed_twice():
    app = new_app()

    @app.route("/")
    async def index():
        await flash("first", "a")
        await flash("second", "b")
        some = get_flashed_messages(category_filter=["a"])
        return json.dumps([some, get_flashed_messages()])

    return json.loads(answer(app)[1])


@check("flashes-popped")
def flashes_popped():
    return flashed_twice() == [["first"], []]


@instead("flashes-popped")
def flashes_kept_during_the_request():
    return flashed_twice() == [["first"], ["first", "second"]]


@check("serving-app-context")
def serving_app_context():
    app = new_app()
    seen = []

    @app.before_serving
    async def before():
        g.number = 5
        seen.append((current_app.name, g.number))

    @app.after_serving
    async def after():
        g.other = 6
        seen.append((current_app.name, g.other))

    async def main():
        async with app.test_app():
            pass

    asyncio.run(main())
    return seen == [(app.name, 5), (app.name, 6)]


@check("host-matching")
def host_matching():
    app = new_app(host_matching=True, static_host="quart.com")

    @app.route("/", host="quart.com")
    async def index():
        return "found"

    def status(host):
        return answer(app, headers={"host": host})[0].status_code

    return status("quart.com") == 200 and status("other.com") == 404


def socket_app():
    app = new_app()

    @app.websocket("/ws")
    async def ws():
        await websocket.send("hello")

    @app.websocket("/closed")
    async def closed():
        return "Invalid password", 403

    return app


@check("websocket-only-400")
def websocket_only_400():
    app = socket_app()
    return (
        answer(app, "/ws")[0].status_code == 400
        and answer(app, "/missing")[0].status_code == 404
    )


@check("websocket-response-raised")
def websocket_response_raised():
    from quart.testing import WebsocketResponse

    async def main(path):
        try:
            async with socket_app().test_client().websocket(path) as connection:
                return await connection.receive()
        except WebsocketResponse as error:
            return error.response.status_code

    return asyncio.run(main("/ws")) == "hello" and asyncio.run(main("/closed")) == 403


@check("test-client-no-lifespan")
def test_client_no_lifespan():
    app = new_app()
    called = []

    @app.before_serving
    async def before():
        called.append("before")

    @app.after_serving
    async def after():
        called.append("after")

    @app.route("/")
    async def index():
        return "x"

    async def main():
        await app.test_client().get("/")
        with_client = list(called)
        async with app.test_app() as test_app:
            await test_app.test_client().get("/")
        return with_client

    return asyncio.run(main()) == [] and called == ["before", "after"]


@check("dict-is-json")
def dict_is_json():
    app = new_app()

    @app.route("/")
    async def index():
        return {"a": "b"}

    response, text = answer(app)
    return response.mimetype == "application/json" and json.loads(text) == {"a": "b"}
