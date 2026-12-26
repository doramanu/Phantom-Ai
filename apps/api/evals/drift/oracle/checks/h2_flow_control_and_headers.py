from h2.config import H2Configuration
from h2.connection import H2Connection
from h2.events import DataReceived, RemoteSettingsChanged, RequestReceived, StreamEnded
from h2.exceptions import FlowControlError, InvalidBodyLengthError, ProtocolError
from h2.settings import SettingCodes
from harness import check, instead
from hpack import NeverIndexedHeaderTuple
from hyperframe.frame import DataFrame, Frame

REQUEST = [
    (":method", "POST"),
    (":path", "/"),
    (":scheme", "https"),
    (":authority", "example.com"),
]


def send(sender, receiver):
    """Hands over what the one side wants to send. Gives the events of the other."""
    return receiver.receive_data(sender.data_to_send())


def pair(settings=None, **options):
    """A client and a server that are connected to each other in memory."""
    client = H2Connection(H2Configuration(client_side=True, **options))
    server = H2Connection(H2Configuration(client_side=False))
    if settings:
        server.local_settings.update(settings)
        server.local_settings.acknowledge()
    client.initiate_connection()
    server.initiate_connection()
    send(server, client)
    send(client, server)
    send(server, client)
    return client, server


def frames(data):
    """The frames in the bytes that a connection sends."""
    found = []
    while data:
        frame, length = Frame.parse_frame_header(memoryview(data)[:9])
        frame.parse_body(memoryview(data)[9 : 9 + length])
        found.append(frame)
        data = data[9 + length :]
    return found


def refused(run, error):
    try:
        run()
    except error:
        return True
    return False


def too_large_refused():
    """A window that still has room, and data with one byte too many."""
    client, _ = pair({SettingCodes.INITIAL_WINDOW_SIZE: 10})
    client.send_headers(1, REQUEST)
    return client.local_flow_control_window(1) == 10 and refused(
        lambda: client.send_data(1, b"x" * 11), FlowControlError
    )


def negative_window():
    """The server makes the window smaller after the client has used it."""
    client, server = pair({SettingCodes.INITIAL_WINDOW_SIZE: 10})
    client.send_headers(1, REQUEST)
    client.send_data(1, b"x" * 10)
    send(client, server)
    server.update_settings({SettingCodes.INITIAL_WINDOW_SIZE: 4})
    send(server, client)
    client.data_to_send()
    if client.local_flow_control_window(1) != -6:
        raise RuntimeError("the window is not negative")
    return client


@check("flow-control-error")
def every_larger_size_refused():
    client = negative_window()
    return (
        too_large_refused()
        and refused(lambda: client.send_data(1, b"x"), FlowControlError)
        and refused(lambda: client.send_data(1, b""), FlowControlError)
    )


@instead("flow-control-error")
def nothing_may_always_be_sent():
    client = negative_window()
    if not refused(lambda: client.send_data(1, b"x"), FlowControlError):
        return False
    client.send_data(1, b"")
    sent = frames(client.data_to_send())
    return (
        too_large_refused()
        and [type(frame) for frame in sent] == [DataFrame]
        and sent[0].data == b""
    )


@check("end-stream-empty-frame")
def empty_last_frame():
    client, server = pair()
    client.send_headers(1, REQUEST)
    client.send_data(1, b"body")
    send(client, server)
    client.end_stream(1)
    data = client.data_to_send()
    (frame,) = frames(data)
    ended = any(isinstance(e, StreamEnded) for e in server.receive_data(data))
    return (
        isinstance(frame, DataFrame)
        and frame.data == b""
        and frame.stream_id == 1
        and "END_STREAM" in frame.flags
        and ended
    )


@check("body-length-error")
def wrong_length_noticed():
    def receive(body):
        client, server = pair()
        client.send_headers(1, [*REQUEST, ("content-length", "4")])
        client.send_data(1, body, end_stream=True)
        return lambda: send(client, server)

    receive(b"1234")()
    return refused(receive(b"123"), InvalidBodyLengthError) and refused(
        receive(b"12345"), InvalidBodyLengthError
    )


@check("outbound-validation-switch")
def illegal_headers_sent():
    without_path = [header for header in REQUEST if header[0] != ":path"]
    late = [("early", "1"), *REQUEST]
    for headers in (without_path, late):
        client, _ = pair()
        if not refused(lambda c=client, h=headers: c.send_headers(1, h), ProtocolError):
            return False
        client, _ = pair(validate_outbound_headers=False)
        client.send_headers(1, headers)
        if not client.data_to_send():
            return False
    return True


@check("never-indexed-headers")
def kept_out_of_the_index():
    client, server = pair()
    special = NeverIndexedHeaderTuple("x-secret", "abc")
    client.send_headers(1, [*REQUEST, special, ("x-plain", "abc")])
    (event,) = [e for e in send(client, server) if isinstance(e, RequestReceived)]
    kinds = {bytes(h[0]): isinstance(h, NeverIndexedHeaderTuple) for h in event.headers}
    return kinds[b"x-secret"] is True and kinds[b"x-plain"] is False


@check("settings-acknowledged-automatically")
def acknowledged():
    client, server = pair()
    server.update_settings({SettingCodes.MAX_CONCURRENT_STREAMS: 7})
    events = send(server, client)
    sent = frames(client.data_to_send())
    return (
        any(isinstance(event, RemoteSettingsChanged) for event in events)
        and [type(frame).__name__ for frame in sent] == ["SettingsFrame"]
        and "ACK" in sent[0].flags
    )


@check("window-is-the-smaller-one")
def connection_is_the_limit():
    # The window of the whole connection starts with 65535 bytes.
    client, _ = pair({SettingCodes.INITIAL_WINDOW_SIZE: 100_000})
    client.send_headers(1, REQUEST)
    client.send_headers(3, REQUEST)
    before = client.local_flow_control_window(3)
    client.send_data(1, b"x" * 1000)
    after = client.local_flow_control_window(3)
    small, _ = pair({SettingCodes.INITIAL_WINDOW_SIZE: 100})
    small.send_headers(1, REQUEST)
    return (before, after, small.local_flow_control_window(1)) == (65535, 64535, 100)


@check("stream-ended-related-event")
def also_in_the_list():
    client, server = pair()
    client.send_headers(1, REQUEST, end_stream=True, priority_weight=20)
    events = send(client, server)
    (request,) = [event for event in events if isinstance(event, RequestReceived)]
    client.send_headers(3, REQUEST)
    client.send_data(3, b"x", end_stream=True)
    later = send(client, server)
    (data,) = [event for event in later if isinstance(event, DataReceived)]
    return (
        request.stream_ended is not None
        and request.priority_updated is not None
        and any(event is request.stream_ended for event in events)
        and any(event is request.priority_updated for event in events)
        and data.stream_ended is not None
        and any(event is data.stream_ended for event in later)
    )
