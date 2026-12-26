import asyncio
import logging
import uuid

import svcs
from harness import check


class Service:
    def __init__(self, value=None):
        self.value = value


@check("factory-or-value")
def factory_or_value():
    registry = svcs.Registry()
    registry.register_factory(uuid.UUID, uuid.uuid4)
    registry.register_value(str, "Hello World")
    container = svcs.Container(registry)
    return (
        isinstance(container.get(uuid.UUID), uuid.UUID)
        and container.get(str) == "Hello World"
    )


@check("svcs-within-factories")
def svcs_within_factories():
    import flask
    import svcs.flask

    class Repository(Service):
        pass

    app = svcs.flask.init_app(flask.Flask("test"))
    svcs.flask.register_factory(app, Service, Service)
    svcs.flask.register_factory(
        app, Repository, lambda: Repository(svcs.flask.get(Service))
    )
    with app.app_context():
        repository = svcs.flask.get(Repository)
        return isinstance(
            repository, Repository
        ) and repository.value is svcs.flask.get(Service)


@check("any-return-value")
def any_return_value():
    registry = svcs.Registry()
    registry.register_factory(int, lambda: "not a number")
    registry.register_value(Service, 42)
    container = svcs.Container(registry)
    try:
        registry.register_value([], "a list is not hashable")
    except TypeError:
        refused = True
    else:
        refused = False
    return (
        container.get(int) == "not a number"
        and container.get(Service) == 42
        and refused
    )


@check("generator-factory")
def generator_factory():
    log = []

    def connect():
        log.append("open")
        yield "connection"
        log.append("closed")

    registry = svcs.Registry()
    registry.register_factory(Service, connect)
    container = svcs.Container(registry)
    got = container.get(Service)
    before = list(log)
    container.close()
    return (got, before, log) == ("connection", ["open"], ["open", "closed"])


@check("same-instance")
def same_instance():
    registry = svcs.Registry()
    registry.register_factory(uuid.UUID, uuid.uuid4)
    container = svcs.Container(registry)
    first = container.get(uuid.UUID)
    return (
        container.get(uuid.UUID) is first
        and svcs.Container(registry).get(uuid.UUID) != first
    )


@check("registry-close-failure")
def registry_close_failure():
    records = []

    class Keep(logging.Handler):
        def emit(self, record):
            records.append(record.levelno)

    def boom():
        raise RuntimeError("boom")

    log, handler = logging.getLogger("svcs"), Keep(logging.WARNING)
    log.addHandler(handler)
    try:
        registry = svcs.Registry()
        registry.register_factory(Service, Service, on_registry_close=boom)
        quiet = records == []
        registry.close()  # must not raise
    finally:
        log.removeHandler(handler)
    return quiet and records == [logging.WARNING]


@check("aping-with-sync")
def aping_with_sync():
    pinged = []
    registry = svcs.Registry()
    registry.register_factory(
        Service, lambda: Service("sync"), ping=lambda s: pinged.append(s.value)
    )

    async def main():
        container = svcs.Container(registry)
        (ping,) = container.get_pings()
        await ping.aping()
        await container.aclose()
        return ping.is_async

    return asyncio.run(main()) is False and pinged == ["sync"]


@check("flask-storage")
def flask_storage():
    import flask
    import svcs.flask

    registry = svcs.Registry()
    registry.register_value(str, "from this registry")
    app = svcs.flask.init_app(flask.Flask("test"), registry)
    with app.app_context():
        got = svcs.flask.get(str)
        container = flask.g.svcs_container
        return (
            app.config["svcs_registry"] is registry
            and isinstance(container, svcs.Container)
            and got == container.get(str) == "from this registry"
        )
