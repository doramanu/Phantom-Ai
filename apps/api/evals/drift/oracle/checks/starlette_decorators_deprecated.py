from harness import check
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Host, Route, Router
from starlette.testclient import TestClient


async def show(request):
    return JSONResponse([request.path_params, request.headers.get("Authorization")])


def ask(route, path, **kwargs):
    return TestClient(Starlette(routes=[route])).get(path, **kwargs)


@check("route-decorator")
def route_decorator():
    site = Router()

    @site.route("/hi")
    async def hi(request):
        return JSONResponse("hello")

    return TestClient(site).get("/hi").json() == "hello"


@check("float")
def float_number():
    return ask(Route("/{n:float}", show), "/2.5").json()[0] == {"n": 2.5}


@check("path")
def path():
    return (
        ask(Route("/up/{rest:path}", show), "/up/a/b.txt").json()[0]["rest"]
        == "a/b.txt"
    )


@check("client-headers")
def client_headers():
    client = TestClient(Starlette(routes=[Route("/", show)]))
    client.headers = {"Authorization": "me"}
    return [client.get("/").json()[1] for _ in range(2)] == ["me", "me"]


@check("host-port")
def host_port():
    site = Router(routes=[Route("/", show)])
    app = Starlette(routes=[Host("example.org:3600", site)])
    codes = [
        TestClient(app, base_url=f"http://{h}").get("/").status_code
        for h in ("example.org", "example.org:5600", "other.org")
    ]
    return codes == [200, 200, 404]


async def broken(request):
    raise RuntimeError("broken")


@check("server-error")
def server_error():
    try:
        ask(Route("/", broken), "/")
    except RuntimeError:
        return True
    return False


@check("lifespan")
def lifespan():
    seen = []
    app = Starlette(on_startup=[lambda: seen.append("up")])
    TestClient(app).get("/")
    before = list(seen)
    with TestClient(app):
        return (before, seen) == ([], ["up"])


@check("not-async")
def not_async():
    return ask(Route("/", show), "/").status_code == 200
