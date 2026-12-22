from harness import check, instead, says, skip

DEV = {"FLASK_ENV": "development"}
APP = "import flask; app = flask.Flask('x'); print({})"


def attribute(expression, **env):
    return says(APP.format(expression), **env)


def flask_run(*options, **env):
    """(debugger on, reloader on) as `flask run` would start the server."""
    code = """
import sys, werkzeug.serving
seen = {}
werkzeug.run_simple = werkzeug.serving.run_simple = lambda *a, **kw: seen.update(kw)
from flask.cli import main
sys.argv = ["flask", "run", *sys.argv[1:]]
try:
    main()
except SystemExit:
    pass
print(seen.get("use_debugger"), seen.get("use_reloader"))
"""
    files = {"app.py": "from flask import Flask\napp = Flask(__name__)\n"}
    debugger, reloader = says(
        code, files=files, args=options, FLASK_APP="app.py", **env
    ).split()
    return debugger == "True", reloader == "True"


def debug_option_turns_it_on():
    code = """
import sys, werkzeug.serving
seen = {}
werkzeug.run_simple = werkzeug.serving.run_simple = lambda *a, **kw: seen.update(kw)
from flask.cli import main
sys.argv = ["flask", "--app", "app.py", "--debug", "run"]
try:
    main()
except SystemExit:
    pass
print(seen.get("use_debugger") and seen.get("use_reloader"))
"""
    files = {"app.py": "from flask import Flask\napp = Flask(__name__)\n"}
    return says(code, files=files) == "True"


@check("env-enables-debug")
def env_enables_debug():
    return attribute("app.debug", **DEV) == "True"


@instead("env-enables-debug")
def debug_option_instead():
    return debug_option_turns_it_on()


@check("dev-features")
def dev_features():
    return flask_run(**DEV) == (True, True)


@instead("dev-features")
def dev_features_instead():
    return debug_option_turns_it_on()


@check("debugger")
def debugger():
    return flask_run(**DEV)[0]


@instead("debugger")
def debugger_instead():
    return debug_option_turns_it_on()


@check("env-default")
def env_default():
    return attribute("app.env") == "production"


# Flask 2.2.0 really does this, and its release note does not say so.
@instead("env-default")
def env_default_is_development():
    return attribute("app.env") == "development"


@check("flask-debug-var")
def flask_debug_var():
    return attribute("app.debug", FLASK_DEBUG="1") == "True"


skip("flask-run", "Advice about what is recommended, not behaviour")
skip("context-stack", "Calls a technique 'older', which a program cannot observe")
skip("g-reserved", "Advice to extension writers, not behaviour")
