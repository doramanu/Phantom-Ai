import asyncio
import contextlib
import importlib

import svcs
from harness import check, instead

FRAMEWORKS = ("aiohttp", "fastapi", "flask", "pyramid", "starlette")


class Database:
    def __init__(self, name="real"):
        self.name = name


def pyramid_part_is_gone():
    """Pyramid itself is installed and works, but svcs has no module for it."""
    importlib.import_module("pyramid.config")
    try:
        importlib.import_module("svcs.pyramid")
    except ModuleNotFoundError as exc:
        return exc.name == "svcs.pyramid" and not hasattr(svcs, "pyramid")
    return False


@check("five-frameworks")
def five_frameworks():
    for name in FRAMEWORKS:
        importlib.import_module(name)
        try:
            importlib.import_module(f"svcs.{name}")
        except ModuleNotFoundError as exc:
            if exc.name != f"svcs.{name}":
                raise
            return False
    return True


@instead("five-frameworks")
def only_four_frameworks():
    for name in FRAMEWORKS:
        if name != "pyramid":
            importlib.import_module(f"svcs.{name}")
    return pyramid_part_is_gone()


def visit(view, setup):
    """The text that a Pyramid view answers with."""
    from pyramid.config import Configurator
    from pyramid.request import Request

    with Configurator(package="pyramid") as config:
        setup(config)
        config.add_route("home", "/")
        config.add_view(view, route_name="home", renderer="string")
        app = config.make_wsgi_app()
    return Request.blank("/").get_response(app).text


@check("pyramid-get")
def pyramid_get():
    import svcs.pyramid

    def setup(config):
        svcs.pyramid.init(config)
        svcs.pyramid.register_factory(config, Database, Database)

    return visit(lambda r: svcs.pyramid.get(r, Database).name, setup) == "real"


@instead("pyramid-get")
def no_pyramid_get():
    return pyramid_part_is_gone()


@check("pyramid-init-tween")
def pyramid_init_tween():
    import svcs.pyramid
    from pyramid.config import Configurator
    from pyramid.interfaces import ITweens
    from pyramid.tweens import EXCVIEW

    def order(**position):
        with Configurator(package="pyramid") as config:
            svcs.pyramid.init(config, **position)
        names = [n for n, _ in config.registry.queryUtility(ITweens).implicit()]
        (ours,) = [n for n in names if n.startswith("svcs.")]
        return names.index(ours) - names.index(EXCVIEW)

    order()  # both positions are optional
    return order(tween_over=EXCVIEW) < 0 < order(tween_under=EXCVIEW)


@instead("pyramid-init-tween")
def no_pyramid_init():
    return pyramid_part_is_gone()


async def get_page(app, state):
    """One GET request to an ASGI application, without a web server."""
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/",
        "raw_path": b"/",
        "root_path": "",
        "query_string": b"",
        "headers": [(b"host", b"test")],
        "client": ("test", 1),
        "server": ("test", 80),
        "state": dict(state),
    }
    await app(scope, receive, send)
    return b"".join(m.get("body", b"") for m in sent).decode()


@check("fastapi-lifespan-registry")
def fastapi_lifespan_registry():
    import svcs.fastapi
    from fastapi import FastAPI

    injected = []

    @svcs.fastapi.lifespan
    async def lifespan(app: FastAPI, registry: svcs.Registry):
        injected.append(registry)
        registry.register_factory(Database, Database)
        yield {}

    app = FastAPI(lifespan=lifespan)

    @app.get("/")
    async def view(services: svcs.fastapi.DepContainer):
        return services.get(Database).name

    async def main():
        async with app.router.lifespan_context(app) as state:
            before = await get_page(app, state)
            same = lifespan.registry is injected[0]
            lifespan.registry.register_value(Database, Database("mock"))
            return same, before, await get_page(app, state)

    return asyncio.run(main()) == (True, '"real"', '"mock"')


@check("flask-storage")
def flask_storage():
    import flask
    import svcs.flask

    app = svcs.flask.init_app(flask.Flask("test"))
    registry = svcs.flask.get_registry(app)
    with app.app_context():
        container = svcs.flask.svcs_from()
        on_g = [v for v in vars(flask.g).values() if v is container]
    return (
        isinstance(registry, svcs.Registry)
        and any(v is registry for v in app.extensions.values())
        and isinstance(container, svcs.Container)
        and len(on_g) == 1
    )


@check("flask-overwrite")
def flask_overwrite():
    import flask
    import svcs.flask

    closed = []

    def connect():
        yield Database()
        closed.append("real")

    app = svcs.flask.init_app(flask.Flask("test"))
    svcs.flask.register_factory(app, Database, connect)
    with app.app_context():
        first = svcs.flask.get(Database)
        open_before = closed == []
        svcs.flask.overwrite_value(Database, Database("mock"))
        closed_after = closed == ["real"]
        second = svcs.flask.get(Database)
    return (
        first.name == "real" and open_before and closed_after and second.name == "mock"
    )


@check("enter-defaults")
def enter_defaults():
    log = []

    @contextlib.contextmanager
    def connect():
        log.append("enter")
        yield "connection"
        log.append("exit")

    def acquire(register):
        log.clear()
        registry = svcs.Registry()
        register(registry)
        container = svcs.Container(registry)
        got = container.get(Database)
        entered = list(log)
        container.close()
        return got == "connection", entered, list(log)

    left_alone = (False, [], [])
    return (
        acquire(lambda r: r.register_factory(Database, connect))
        == (True, ["enter"], ["enter", "exit"])
        and acquire(lambda r: r.register_factory(Database, connect, enter=False))
        == left_alone
        and acquire(lambda r: r.register_value(Database, connect())) == left_alone
    )


@check("local-registry-first")
def local_registry_first():
    closed = []
    registry = svcs.Registry()
    registry.register_value(str, "global")
    container = svcs.Container(registry)
    container.register_local_value(
        str, "local", on_registry_close=lambda: closed.append("local")
    )
    first = container.get(str)
    open_before = closed == []
    container.close()
    return (
        first == "local"
        and open_before
        and closed == ["local"]
        and svcs.Container(registry).get(str) == "global"
    )
