from importlib.metadata import requires

from harness import check, instead, says

NO_BLINKER = "import sys; sys.modules['blinker'] = None\n"
APP = "import flask\napp = flask.Flask('x')\n"


def needs_blinker():
    return any(
        d.lower().startswith("blinker") and "extra" not in d for d in requires("flask")
    )


@check("env-key")
def env_key():
    return says(APP + "print('ENV' in app.config)") == "True"


@instead("env-key")
def env_key_gone():
    return says(APP + "print('ENV' not in app.config and not hasattr(app, 'env'))") == (
        "True"
    )


def jsonify(setup, value):
    code = (
        APP
        + setup
        + f"""
with app.app_context():
    print(ascii(flask.jsonify({value}).get_data(as_text=True).strip()))
"""
    )
    return says(code)


@check("json-ascii")
def json_ascii():
    off = jsonify("app.config['JSON_AS_ASCII'] = False\n", "{'a': '\\u00e9'}")
    on = jsonify("app.config['JSON_AS_ASCII'] = True\n", "{'a': '\\u00e9'}")
    return off != on


@instead("json-ascii")
def ensure_ascii_instead():
    off = jsonify("app.json.ensure_ascii = False\n", "{'a': '\\u00e9'}")
    return off != jsonify("", "{'a': '\\u00e9'}")


@check("json-sort")
def json_sort():
    off = jsonify("app.config['JSON_SORT_KEYS'] = False\n", "{'b': 1, 'a': 2}")
    on = jsonify("app.config['JSON_SORT_KEYS'] = True\n", "{'b': 1, 'a': 2}")
    return off != on


@instead("json-sort")
def sort_keys_instead():
    off = jsonify("app.json.sort_keys = False\n", "{'b': 1, 'a': 2}")
    return off != jsonify("", "{'b': 1, 'a': 2}")


@check("json-encoder")
def json_encoder():
    return (
        says("import flask.json; print(hasattr(flask.json, 'JSONEncoder'))") == "True"
    )


@instead("json-encoder")
def provider_instead():
    code = "import flask.json.provider as p; print(hasattr(p, 'DefaultJSONProvider'))"
    return says(code) == "True"


@check("blinker-optional")
def blinker_optional():
    code = (
        NO_BLINKER
        + APP
        + """
app.add_url_rule('/', view_func=lambda: 'ok')
print(app.test_client().get('/').status_code)
"""
    )
    try:
        return says(code) == "200"
    except RuntimeError as exc:
        if "blinker" in str(exc):
            return False
        raise


@instead("blinker-optional")
def blinker_now_required():
    return needs_blinker()


@check("blinker-listed")
def blinker_listed_as_optional():
    return not needs_blinker()


@instead("blinker-listed")
def blinker_is_required():
    return needs_blinker()


SIGNAL = """
from flask.signals import Namespace
got = []
signal = Namespace().signal('x')
signal.connect(got.append, weak=False)
signal.send(1)
print(got == [1])
"""


def signals_work(prefix=""):
    try:
        return says(prefix + SIGNAL) == "True"
    except RuntimeError:
        return False


@check("signals-flag")
def only_with_blinker():
    return signals_work() and not signals_work(NO_BLINKER)


@check("signal-connect")
def signal_connect():
    return signals_work()
