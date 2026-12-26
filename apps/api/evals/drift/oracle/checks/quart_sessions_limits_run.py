import asyncio
import base64
import json
import zlib

from harness import check, says
from quart import Quart, request, session

RUN = """
import json
import quart

seen = {}
quart.Quart.run = lambda self, **options: seen.update(options, name=self.name)

from quart.cli import cli

cli.main(
    ["--app", "site_app:app", "run", "--host", "0.0.0.0", "--port", "8123",
     "--certfile", "cert.pem", "--keyfile", "key.pem"],
    standalone_mode=False,
)
print(json.dumps({k: seen[k] for k in ("host", "port", "certfile", "keyfile")}))
"""


@check("run-command-options")
def run_command_options():
    files = {
        "site_app.py": "from quart import Quart\napp = Quart(__name__)\n",
        "cert.pem": "",
        "key.pem": "",
    }
    return json.loads(says(RUN, files=files)) == {
        "host": "0.0.0.0",
        "port": 8123,
        "certfile": "cert.pem",
        "keyfile": "key.pem",
    }


def session_app():
    app = Quart(__name__)
    app.secret_key = "a secret for this test"

    @app.route("/set/<colour>")
    async def set_colour(colour):
        session.permanent = "permanent" in request.args
        session["colour"] = colour
        return "done"

    @app.route("/get")
    async def get_colour():
        return session.get("colour", "none")

    return app


async def cookie_of(app, path):
    response = await app.test_client().get(path)
    return response.headers["Set-Cookie"]


def payload(value):
    """What anybody can read from the cookie without knowing the secret."""
    packed = value.startswith(".")
    text = value.lstrip(".").split(".")[0]
    data = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    return json.loads(zlib.decompress(data) if packed else data)


@check("session-plain-signed")
def session_plain_signed():
    async def main():
        app = session_app()
        header = await cookie_of(app, "/set/green")
        value = header.split(";")[0].split("=", 1)[1]
        readable = payload(value)["colour"] == "green"
        changed = json.dumps({"colour": "black"}).encode()
        forged = ".".join(
            [
                base64.urlsafe_b64encode(changed).decode().rstrip("="),
                *value.split(".")[1:],
            ]
        )

        async def shown(cookie):
            headers = {"Cookie": f"session={cookie}"}
            response = await app.test_client(use_cookies=False).get(
                "/get", headers=headers
            )
            return await response.get_data(as_text=True)

        return readable, await shown(value), await shown(forged)

    return asyncio.run(main()) == (True, "green", "none")


def body_app():
    app = Quart(__name__)

    @app.route("/", methods=["POST"])
    async def index():
        return str(len(await request.get_data()))

    return app


async def status_for(app, size):
    response = await app.test_client().post("/", data=b"x" * size)
    return response.status_code


@check("content-length-default")
def content_length_default():
    limit = 16 * 1000 * 1000, 16 * 1024 * 1024

    async def main():
        app = body_app()
        return await status_for(app, limit[0]), await status_for(app, limit[1] + 1)

    return Quart(__name__).config["MAX_CONTENT_LENGTH"] in limit and asyncio.run(
        main()
    ) == (200, 413)


@check("uncaught-gives-500")
def uncaught_gives_500():
    app = Quart(__name__)
    app.logger.disabled = True

    @app.route("/")
    async def index():
        raise ValueError("a mistake in the handler")

    async def main():
        response = await app.test_client().get("/")
        return response.status_code, await response.get_data(as_text=True)

    status, text = asyncio.run(main())
    return status == 500 and "Internal Server Error" in text


@check("too-large-413")
def too_large_413():
    app = body_app()
    app.config["MAX_CONTENT_LENGTH"] = 100

    async def main():
        return await status_for(app, 100), await status_for(app, 101)

    return asyncio.run(main()) == (200, 413)


@check("body-timeout-408")
def body_timeout_408():
    async def main(finish):
        app = body_app()
        app.config["BODY_TIMEOUT"] = 0.5
        async with app.test_client().request("/", method="POST") as connection:
            await connection.send(b"part")
            if finish:
                await connection.send_complete()
        return (await connection.as_response()).status_code

    return asyncio.run(main(True)) == 200 and asyncio.run(main(False)) == 408


@check("session-not-permanent")
def session_not_permanent():
    def lasts(header):
        return "expires=" in header.lower() or "max-age=" in header.lower()

    async def main():
        app = session_app()
        normal = await cookie_of(app, "/set/green")
        permanent = await cookie_of(app, "/set/green?permanent=1")
        return lasts(normal), lasts(permanent)

    return asyncio.run(main()) == (False, True)


@check("env-prefix")
def env_prefix():
    code = """
import json
from quart import Quart
app = Quart(__name__)
app.config.from_prefixed_env()
print(json.dumps([app.config.get(k) for k in ("TESTING", "FROM_US", "FROM_THEM", "OTHER_FROM_THEM")]))
"""
    env = {"QUART_TESTING": "true", "QUART_FROM_US": "7", "OTHER_FROM_THEM": "8"}
    return json.loads(says(code, **env)) == [True, 7, None, None]
