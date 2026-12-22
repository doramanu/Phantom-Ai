import inspect
import tempfile
from pathlib import Path

import httpx
from harness import check, instead, python, says, server

NETRC = "machine 127.0.0.1 login someone password secret\n"


def echo_auth(request):
    return 200, {}, request.headers.get("Authorization", "none").encode()


def authorization(extra="", default_files=False, netrc_variable=False):
    """What the server received as Authorization, with a netrc file present."""
    with tempfile.TemporaryDirectory() as home, server(echo_auth) as url:
        for name in (".netrc", "_netrc") if default_files else ("my_netrc",):
            path = Path(home) / name
            path.write_text(NETRC, encoding="utf-8")
            path.chmod(0o600)
        env = {"HOME": home, "USERPROFILE": home}
        if netrc_variable:
            env["NETRC"] = Path(home) / "my_netrc"
        code = f"import httpx; print(httpx.get({url!r}{extra}).text)"
        return says(code, **env)


@check("netrc-auto")
def netrc_auto():
    return authorization(netrc_variable=True).startswith("Basic ")


@instead("netrc-auto")
def netrc_only_when_asked():
    auth = ", auth=httpx.NetRCAuth(__import__('os').environ['NETRC'])"
    return authorization(netrc_variable=True) == "none" and authorization(
        auth, netrc_variable=True
    ).startswith("Basic ")


@check("netrc-default-files")
def netrc_default_files():
    return authorization(default_files=True).startswith("Basic ")


@instead("netrc-default-files")
def default_netrc_only_when_asked():
    return authorization(default_files=True) == "none" and authorization(
        ", auth=httpx.NetRCAuth(None)", default_files=True
    ).startswith("Basic ")


@check("trust-env-default")
def trust_env_default():
    return inspect.signature(httpx.Client).parameters["trust_env"].default is True


def through_proxy(extra=""):
    """True when a request went to the proxy named in the environment."""
    with server(lambda _: (200, {}, b"proxied")) as proxy:
        code = f"""
import httpx
try:
    print(httpx.get("http://nowhere.invalid/"{extra}).text)
except httpx.TransportError:
    print("direct")
"""
        return says(code, HTTP_PROXY=proxy) == "proxied"


@check("env-used")
def env_used():
    return through_proxy()


@check("trust-env-off")
def trust_env_off():
    return through_proxy() and not through_proxy(", trust_env=False")


def stderr_of_a_request(setup="", **env):
    with server(lambda _: (200, {}, b"ok")) as url:
        code = f"{setup}\nimport httpx; httpx.get({url!r}, trust_env=False)"
        done = python(code, **env)
        if done.returncode:
            raise RuntimeError(done.stderr.strip().splitlines()[-1])
        return done.stderr


USE_LOGGING = "import logging; logging.basicConfig(level=logging.DEBUG)"


@check("log-level-debug")
def log_level_debug():
    return "HTTP" in stderr_of_a_request(HTTPX_LOG_LEVEL="debug")


@instead("log-level-debug")
def standard_logging_instead():
    quiet = not stderr_of_a_request(HTTPX_LOG_LEVEL="debug").strip()
    return quiet and "DEBUG" in stderr_of_a_request(USE_LOGGING)


@check("log-level-values")
def log_level_values():
    return all(
        "HTTP" in stderr_of_a_request(HTTPX_LOG_LEVEL=v) for v in ("debug", "trace")
    )


@instead("log-level-values")
def variable_ignored():
    return not any(
        stderr_of_a_request(HTTPX_LOG_LEVEL=v).strip() for v in ("debug", "trace")
    )


@check("iter-lines")
def iter_lines():
    with server(lambda _: (200, {}, b"one\ntwo\n")) as url:
        with httpx.stream("GET", url, trust_env=False) as response:
            return [line.rstrip("\n") for line in response.iter_lines()] == [
                "one",
                "two",
            ]
