import httpx
from supabase import Client, ClientOptions, create_client

from app.core.config import settings

READ_TIMEOUTS_S = (6, 6, 30)  # the last try gets the time that a slow answer needs


# There was a connection, but no answer came. (httpx itself repeats failed connections.)
LOST = (httpx.ReadTimeout, httpx.ReadError, httpx.RemoteProtocolError)


class RetryingTransport(httpx.HTTPTransport):
    """Asks again when the answer to a read got lost. Without this, one lost answer kept
    a page waiting for 30 seconds and then ended in an error. A write is never repeated:
    it may have worked."""

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if request.method not in ("GET", "HEAD"):
            return super().handle_request(request)
        limits = request.extensions.get("timeout", {})
        *short, last = READ_TIMEOUTS_S
        for seconds in short:
            request.extensions["timeout"] = {**limits, "read": seconds}
            try:
                return super().handle_request(request)
            except LOST:
                pass
        request.extensions["timeout"] = {**limits, "read": last}
        return super().handle_request(request)


# One shared HTTP client for every Supabase call. HTTP/2 is disabled on purpose:
# this client is used from many worker threads at once (asyncio.to_thread and
# FastAPI's threadpool), and a shared HTTP/2 connection broke under concurrent
# requests ("ConnectionTerminated"). HTTP/1.1 with a pool is thread-safe, and
# transport-level retries absorb connections the server closed while idle.
_http_client = httpx.Client(
    transport=RetryingTransport(http2=False, retries=2),
    timeout=30.0,
)

# Uses the service_role key -- this bypasses RLS entirely, which is safe
# ONLY because every route using this client already verified the user's
# identity via our own JWT check (get_current_user) before calling any
# of these functions. Never expose this key to the frontend.
supabase_admin: Client = create_client(
    settings.SUPABASE_URL,
    settings.SUPABASE_SERVICE_ROLE_KEY,
    options=ClientOptions(httpx_client=_http_client),
)
