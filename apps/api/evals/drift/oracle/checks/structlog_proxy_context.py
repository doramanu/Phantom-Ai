import logging

import structlog
from harness import check


@check("inspect-context")
def inspect_context():
    return structlog.get_context(structlog.get_logger().bind(a=1)) == {"a": 1}


@check("get-logger")
def get_logger():
    return structlog.get_context(structlog.get_logger(a=1)) == {"a": 1}


@check("initial-values")
def initial_values():
    seen = []

    def keep(logger, name, entry):
        seen.append(dict(entry))
        raise structlog.DropEvent

    structlog.configure(processors=[keep])
    structlog.get_logger(user="ann").info("hi")
    structlog.reset_defaults()
    return seen == [{"user": "ann", "event": "hi"}]


@check("bind-copy")
def bind_copy():
    first = structlog.get_logger().bind(a=1)
    second = first.bind(b=2)
    return [dict(structlog.get_context(x)) for x in (first, second)] == [
        {"a": 1},
        {"a": 1, "b": 2},
    ]


@check("lazy")
def lazy():
    proxy = structlog.get_logger()
    return (
        "Proxy" in type(proxy).__name__ and "Proxy" not in type(proxy.bind()).__name__
    )


@check("exception-info")
def exception_info():
    seen = []

    def keep(logger, name, entry):
        seen.append(entry["exc_info"])
        raise structlog.DropEvent

    log = structlog.stdlib.BoundLogger(logging.getLogger("demo"), [keep], {})
    log.exception("broken")
    return seen == [True]


@check("isinstance")
def is_bound_logger():
    kind = structlog.typing.BindableLogger
    return isinstance(structlog.get_logger().bind(), kind) and not isinstance(3, kind)


@check("reset")
def reset():
    structlog.configure()
    before = structlog.is_configured()
    structlog.reset_defaults()
    return before and not structlog.is_configured()
