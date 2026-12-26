import inspect
from types import MappingProxyType

from flask import Flask
from harness import check, instead
from marshmallow import Schema, ValidationError
from webargs import fields
from webargs.core import Parser
from webargs.flaskparser import use_args


class JsonParser(Parser):
    """Reads the arguments from a plain dictionary that plays the request."""

    def load_json(self, req, schema):
        return req["json"]


ARGS = {"name": fields.Str()}
REQUEST = {"json": {"name": "Ann"}}


def accepts(decorator, **options):
    """Does the decorator take these options?"""
    try:
        decorator(ARGS, REQUEST, **options)
    except TypeError as exc:
        if "unexpected keyword argument" in str(exc):
            return False
        raise
    return True


@check("kwargs-same-parameters")
def same_parameters():
    parser = JsonParser()
    options = {
        name: p.default
        for name, p in inspect.signature(parser.use_args).parameters.items()
        if p.kind is p.KEYWORD_ONLY
    }
    return len(options) >= 6 and all(
        accepts(parser.use_args, **{k: v}) and accepts(parser.use_kwargs, **{k: v})
        for k, v in options.items()
    )


@instead("kwargs-same-parameters")
def one_option_only_for_use_args():
    parser = JsonParser()

    @parser.use_args(ARGS, REQUEST, arg_name="data")
    def view(*, data):
        return data

    return view() == {"name": "Ann"} and not accepts(parser.use_kwargs, arg_name="data")


class Input(Schema):
    name = fields.Str()


def parsed(argmap):
    return JsonParser().parse(argmap, REQUEST) == {"name": "Ann"}


def three_kinds():
    return parsed(Input()) and parsed(ARGS) and parsed(lambda request: Input())


@check("argmap-types")
def only_three_kinds():
    try:
        parsed(MappingProxyType(ARGS))
    except TypeError:
        return three_kinds()
    return False


@instead("argmap-types")
def other_mappings_too():
    return three_kinds() and parsed(MappingProxyType(ARGS))


@check("decorators-inject")
def injected():
    parser = JsonParser()

    def view(*args, **kwargs):
        return args, kwargs

    as_dictionary = parser.use_args(ARGS, REQUEST)(view)()
    as_keywords = parser.use_kwargs(ARGS, REQUEST)(view)()
    return as_dictionary == (({"name": "Ann"},), {}) and as_keywords == (
        (),
        {"name": "Ann"},
    )


def ask(rule, view, url, **options):
    app = Flask(__name__)
    app.add_url_rule(rule, "view", view, methods=["GET", "POST"])
    return app.test_client().open(url, **options).json


@check("flask-args-first")
def before_url_variables():
    @use_args({"per_page": fields.Int()}, location="query")
    def user_detail(first, uid):
        return {"first": first, "uid": uid}

    reply = ask("/user/<int:uid>", user_detail, "/user/4?per_page=9")
    return reply == {"first": {"per_page": 9}, "uid": 4}


@check("mixed-locations")
def two_locations():
    @use_args({"page": fields.Int()}, location="query")
    @use_args({"name": fields.Str()}, location="json")
    def view(query_parsed, json_parsed):
        return {"query": query_parsed, "json": json_parsed}

    reply = ask("/", view, "/?page=2", method="POST", json={"name": "Ann"})
    return reply == {"query": {"page": 2}, "json": {"name": "Ann"}}


@check("validate-whole")
def whole_dictionary():
    parser = JsonParser()
    argmap = {"age": fields.Int(), "employed": fields.Int()}

    def sensible(args):
        return args["employed"] < args["age"]

    def calls(request):
        view = lambda *args, **kwargs: "fine"  # noqa: E731
        yield lambda: parser.parse(argmap, request, validate=sensible)
        yield parser.use_args(argmap, request, validate=sensible)(view)
        yield parser.use_kwargs(argmap, request, validate=sensible)(view)

    for call in calls({"json": {"age": 40, "employed": 10}}):
        call()
    refused = 0
    for call in calls({"json": {"age": 10, "employed": 40}}):
        try:
            call()
        except ValidationError:
            refused += 1
    return refused == 3


@check("default-json-body")
def json_body():
    @use_args({"name": fields.Str()})
    def view(args):
        return args

    sent = {"method": "POST", "json": {"name": "body"}}
    return ask("/", view, "/?name=query", **sent) == {"name": "body"}


@check("flask-view-args")
def url_values():
    @use_args({"name": fields.Str()}, location="view_args")
    def greeting(args, **kwargs):
        return args

    return ask("/greeting/<name>/", greeting, "/greeting/Ann/") == {"name": "Ann"}
