"""Lost answers of the database: reads are repeated, writes are not."""

import httpx
import pytest

from app.core.supabase_client import READ_TIMEOUTS_S, RetryingTransport


@pytest.fixture
def database(monkeypatch):
    """Loses the first `lost` answers. Returns the time that each try was given."""
    state = {"lost": 0, "waited": []}

    def answer(_self, request):
        state["waited"].append(request.extensions["timeout"]["read"])
        if len(state["waited"]) <= state["lost"]:
            raise state.get("error", httpx.ReadTimeout)("lost", request=request)
        return httpx.Response(200)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", answer)
    return state


def send(method):
    with httpx.Client(transport=RetryingTransport(), timeout=30.0) as client:
        return client.request(method, "https://db.test/").status_code


def test_a_lost_read_is_asked_again(database):
    database["lost"] = 2
    assert send("GET") == 200
    assert database["waited"] == list(READ_TIMEOUTS_S)


@pytest.mark.parametrize("error", [httpx.ReadError, httpx.RemoteProtocolError])
def test_a_connection_that_broke_is_asked_again(database, error):
    database |= {"lost": 1, "error": error}
    assert send("GET") == 200
    with pytest.raises(error):
        database["waited"].clear()
        send("PATCH")


def test_it_gives_up_after_the_last_try(database):
    database["lost"] = 9
    with pytest.raises(httpx.ReadTimeout):
        send("GET")
    assert len(database["waited"]) == len(READ_TIMEOUTS_S)


@pytest.mark.parametrize("method", ["POST", "PATCH", "DELETE"])
def test_a_write_is_never_repeated(database, method):
    database["lost"] = 1
    with pytest.raises(httpx.ReadTimeout):
        send(method)
    assert database["waited"] == [30.0]
