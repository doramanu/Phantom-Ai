import io
import json
import logging

import structlog
from harness import check
from structlog.processors import (
    ExceptionPrettyPrinter,
    ExceptionRenderer,
    StackInfoRenderer,
    format_exc_info,
)
from structlog.tracebacks import ExceptionDictTransformer


def failure():
    try:
        __secret, plain = 1, 2  # noqa: F841 (read from the traceback)
        raise ValueError("broken")
    except ValueError as exc:
        return exc


@check("filter-level")
def filter_level():
    logger = logging.getLogger("demo")
    logger.setLevel(logging.WARNING)
    accept = structlog.stdlib.filter_by_level
    try:
        accept(logger, "debug", {})
    except structlog.DropEvent:
        return accept(logger, "warning", {"a": 1}) == {"a": 1}
    return False


def pretty(entry):
    out = io.StringIO()
    left = ExceptionPrettyPrinter(file=out)(None, "error", entry)
    return left, out.getvalue().strip()


@check("pretty-removes")
def pretty_removes():
    left, printed = pretty({"event": "x", "exc_info": failure()})
    return left == {"event": "x"} and "ValueError: broken" in printed


@check("pretty-both-keys")
def pretty_both_keys():
    ready = pretty({"exception": "already text"})
    return (
        ready == ({}, "already text") and "broken" in pretty({"exc_info": failure()})[1]
    )


@check("pretty-like-default")
def pretty_like_default():
    exc = failure()
    text = format_exc_info(None, "error", {"exc_info": exc})["exception"]
    return pretty({"exc_info": exc})[1] == text.strip()


def as_dicts(exc):
    return ExceptionDictTransformer()((type(exc), exc, exc.__traceback__))


@check("dict-json")
def dict_json():
    return json.loads(json.dumps(as_dicts(failure())))[0]["exc_type"] == "ValueError"


@check("dunder")
def dunder():
    seen = as_dicts(failure())[0]["frames"][-1]["locals"]
    return "plain" in seen and "__secret" not in seen


@check("no-exc-info")
def no_exc_info():
    return ExceptionRenderer()(None, "error", {"event": "x"}) == {"event": "x"}


@check("stack-info")
def stack_info():
    entry = StackInfoRenderer()(None, "info", {"stack_info": True})
    return list(entry) == ["stack"] and "stack_info" in entry["stack"]
