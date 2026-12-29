import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import replace
from typing import Any

import httpcore2
import pytest
from pydantic import SecretStr

from app.core.config import get_settings
from app.core.outbound import create_outbound
from app.schemas.tool import ToolDefinition, ToolParameter
from app.services import tool_calls
from app.services.tool_calls import (
    MAX_BYTES,
    MAX_CHARS,
    InvalidArgumentsError,
    ReadyTool,
    build_request,
    call_tool,
    read_arguments,
)

TOKEN = "example/not+a=real-token"


def parameter(name: str = "value", type: str = "string", **changes: Any) -> ToolParameter:
    return ToolParameter.model_validate(
        {
            "name": name,
            "description": "x",
            "type": type,
            "location": "query",
            "required": True,
            **changes,
        }
    )


def ready(*parameters: ToolParameter, path: str = "/items", **changes: Any) -> ReadyTool:
    values: dict[str, Any] = {"auth_kind": "none", "auth_name": None, "token": None, **changes}
    base_url = values.pop("base_url", "https://api.example.com/v1")
    definition = ToolDefinition(name="items", description="x", input_schema={})
    return ReadyTool(definition, "GET", base_url, path, list(parameters), **values)


# --- What the model filled in ---


@pytest.mark.parametrize(
    ("type", "value", "sent"),
    [
        ("string", "maré & sol", "maré & sol"),
        ("string", "", ""),
        ("integer", 2, "2"),
        ("integer", 2.0, "2"),
        ("number", 2.5, "2.5"),
        ("boolean", False, "false"),
        ("boolean", True, "true"),
        ("date", "2028-02-29", "2028-02-29"),
    ],
)
def test_accepts_the_right_types(type: str, value: object, sent: str) -> None:
    assert read_arguments([parameter(type=type)], {"value": value}) == {"value": sent}


@pytest.mark.parametrize(
    ("type", "value"),
    [
        ("string", 2),
        ("string", ["a"]),
        ("string", "a\x00b"),
        ("string", "\ud83d"),
        ("integer", "2"),
        ("integer", 2.5),
        ("integer", True),
        ("number", float("nan")),
        ("number", float("inf")),
        ("boolean", "true"),
        ("boolean", 1),
        ("date", "2027-02-29"),
        ("date", "10/01/2027"),
        ("date", "20270110"),
        ("date", 20270110),
    ],
)
def test_refuses_the_wrong_types(type: str, value: object) -> None:
    with pytest.raises(InvalidArgumentsError, match="value: must be"):
        read_arguments([parameter(type=type)], {"value": value})


def test_explains_every_problem_at_once() -> None:
    parameters = [parameter("guests", "integer"), parameter("day", "date"), parameter("city")]

    with pytest.raises(InvalidArgumentsError) as error:
        read_arguments(parameters, {"guests": "two", "day": None, "city": "Natal", "\ud83d": 1})

    assert str(error.value).split("; ") == [
        "'\\ud83d': there is no such parameter",
        "guests: must be a JSON integer",
        "day: is required",
    ]


def test_choices_and_optional_values() -> None:
    parameters = [parameter("size", choices=["small", "big"], required=False)]

    assert read_arguments(parameters, {"size": "big"}) == {"size": "big"}
    assert read_arguments(parameters, {}) == read_arguments(parameters, {"size": None}) == {}
    with pytest.raises(InvalidArgumentsError, match="one of: small, big"):
        read_arguments(parameters, {"size": "huge"})


# --- The request ---


def test_values_never_become_another_part_of_the_url() -> None:
    tool = ready(parameter("code", location="path"), parameter("q"), path="/bookings/{code}/items")

    url, _ = build_request(tool, {"code": "a?admin=true#x%2e", "q": "1&admin=true #ã"})

    assert url == (
        "https://api.example.com/v1/bookings/a%3Fadmin%3Dtrue%23x%252e/items"
        "?q=1%26admin%3Dtrue%20%23%C3%A3"
    )


@pytest.mark.parametrize("code", ["", " ", ".", "..", "../rooms", "a\\b"])
def test_a_value_cannot_lead_to_another_path(code: str) -> None:
    with pytest.raises(InvalidArgumentsError):
        build_request(ready(parameter("code", location="path"), path="/x/{code}"), {"code": code})


def test_two_dots_cannot_come_from_two_values() -> None:
    tool = ready(*(parameter(name, location="path") for name in "ab"), path="/x/{a}{b}/y")
    with pytest.raises(InvalidArgumentsError):
        build_request(tool, {"a": ".", "b": "."})


def test_where_each_kind_of_token_goes() -> None:
    token = SecretStr(TOKEN)

    _, headers = build_request(ready(), {})
    assert set(headers) == {"accept", "accept-encoding", "user-agent"}
    _, headers = build_request(ready(auth_kind="bearer", token=token), {})
    assert headers["authorization"] == f"Bearer {TOKEN}"
    # The same header twice would leave the API to choose one of them
    _, headers = build_request(ready(auth_kind="header", auth_name="User-Agent", token=token), {})
    assert headers["user-agent"] == TOKEN
    assert "User-Agent" not in headers


def test_the_model_cannot_replace_the_token() -> None:
    tool = ready(
        parameter("key"),
        parameter("q"),
        auth_kind="query",
        auth_name="key",
        token=SecretStr(TOKEN),
    )

    url, _ = build_request(tool, {"key": "mine", "q": "1"})

    assert url.endswith("/items?q=1&key=example%2Fnot%2Ba%3Dreal-token")


def test_an_enormous_url_is_refused() -> None:
    with pytest.raises(InvalidArgumentsError, match="too long"):
        build_request(ready(parameter()), {"value": "a" * 8_000})


def test_the_token_does_not_appear_when_printed() -> None:
    tool = ready(auth_kind="bearer", token=SecretStr(TOKEN))
    assert TOKEN not in repr(tool) + str(tool)


# --- The call, to a real server on this machine ---

Answer = Callable[[asyncio.StreamWriter], Awaitable[None]]


class Server:
    def __init__(self) -> None:
        self.requests: list[str] = []
        self.connections = 0
        self.keep_open = False
        self.origin = ""
        self.gone = asyncio.Event()  # the last connection was closed
        self.answer: Answer = reply(b"{}")

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.connections += 1
        try:
            while True:
                self.requests.append((await reader.readuntil(b"\r\n\r\n")).decode())
                await self.answer(writer)
                if not self.keep_open:
                    break
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()
            self.gone.set()


def reply(
    body: bytes, status: str = "200 OK", kind: str = "application/json", more: str = ""
) -> Answer:
    async def answer(writer: asyncio.StreamWriter) -> None:
        head = f"HTTP/1.1 {status}\r\nContent-Type: {kind}\r\nContent-Length: {len(body)}\r\n{more}"
        writer.write(head.encode() + b"\r\n" + body)
        await writer.drain()

    return answer


@pytest.fixture
async def server(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Server]:
    fake = Server()
    listener = await asyncio.start_server(fake.handle, "127.0.0.1", 0)
    fake.origin = f"http://127.0.0.1:{listener.sockets[0].getsockname()[1]}"
    # The guard blocks this machine, except the address of the demo API
    monkeypatch.setenv("DEMO_API_URL", fake.origin)
    get_settings.cache_clear()
    yield fake
    listener.close()


@pytest.fixture
async def outbound(server: Server) -> AsyncIterator[httpcore2.AsyncConnectionPool]:
    async with create_outbound(get_settings()) as pool:
        yield pool


async def test_a_call_that_works(server: Server, outbound: httpcore2.AsyncConnectionPool) -> None:
    server.answer = reply('{"room": "maré"}'.encode())
    tool = ready(parameter(), base_url=server.origin, auth_kind="bearer", token=SecretStr(TOKEN))

    result = await call_tool(outbound, tool, {"value": "a b"})

    assert (result.outcome, result.status) == ("ok", 200)
    assert json.loads(result.text) == {"room": "maré"}
    assert not result.truncated
    assert result.duration_ms > 0
    first, *headers = server.requests[0].strip().split("\r\n")
    assert first == "GET /items?value=a%20b HTTP/1.1"
    assert f"authorization: Bearer {TOKEN}" in headers
    assert "accept-encoding: identity" in headers


async def test_an_error_of_the_api_reaches_the_model(
    server: Server, outbound: httpcore2.AsyncConnectionPool
) -> None:
    server.answer = reply(b'{"detail": "No such booking"}', "404 Not Found")

    result = await call_tool(outbound, ready(base_url=server.origin), {})

    assert (result.outcome, result.status) == ("api_error", 404)
    assert "No such booking" in result.text


async def test_wrong_arguments_do_not_reach_the_api(
    server: Server, outbound: httpcore2.AsyncConnectionPool
) -> None:
    result = await call_tool(outbound, ready(parameter(), base_url=server.origin), {})

    assert (result.outcome, result.status) == ("invalid_arguments", None)
    assert "value: is required" in result.text
    assert server.requests == []


async def test_a_redirect_is_not_followed(
    server: Server, outbound: httpcore2.AsyncConnectionPool
) -> None:
    server.answer = reply(b"", "302 Found", more=f"Location: {server.origin}/secret\r\n")

    result = await call_tool(outbound, ready(base_url=server.origin), {})

    assert (result.outcome, result.status) == ("redirected", 302)
    assert "secret" not in result.text
    assert len(server.requests) == 1


async def test_every_call_opens_a_connection_and_is_checked_again(
    server: Server, outbound: httpcore2.AsyncConnectionPool
) -> None:
    server.keep_open = True

    for _ in range(2):
        assert (await call_tool(outbound, ready(base_url=server.origin), {})).outcome == "ok"

    assert (len(server.requests), server.connections) == (2, 2)


async def test_cookies_of_one_call_do_not_enter_the_next(
    server: Server, outbound: httpcore2.AsyncConnectionPool
) -> None:
    server.answer = reply(b"{}", more="Set-Cookie: session=of-another-user\r\n")

    for _ in range(2):
        assert (await call_tool(outbound, ready(base_url=server.origin), {})).outcome == "ok"

    assert len(server.requests) == 2
    assert "cookie" not in server.requests[1].lower()


async def test_an_internal_address_is_blocked(
    server: Server, outbound: httpcore2.AsyncConnectionPool
) -> None:
    port = int(server.origin.rsplit(":", 1)[1])
    tool = ready(base_url=f"http://localhost:{port}")

    result = await call_tool(outbound, tool, {})

    assert (result.outcome, result.status) == ("blocked", None)
    assert "127.0.0.1" not in result.text
    assert server.requests == []


async def test_a_long_answer_is_cut_and_the_download_stops(
    server: Server, outbound: httpcore2.AsyncConnectionPool
) -> None:
    sent = 0

    async def endless(writer: asyncio.StreamWriter) -> None:
        nonlocal sent
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n\r\n")
        while True:
            writer.write(b"a" * 1000)
            sent += 1000
            await writer.drain()

    server.answer = endless
    result = await asyncio.wait_for(call_tool(outbound, ready(base_url=server.origin), {}), 10)

    assert (result.outcome, len(result.text), result.truncated) == ("ok", MAX_CHARS, True)
    await asyncio.wait_for(server.gone.wait(), 5)
    assert sent < 100 * MAX_BYTES  # the buffers of the system hold some of it


@pytest.mark.parametrize("letter", ["a", "😀"])
@pytest.mark.parametrize(("size", "cut"), [(MAX_CHARS, False), (MAX_CHARS + 1, True)])
async def test_the_limit_counts_characters_and_not_bytes(
    server: Server, outbound: httpcore2.AsyncConnectionPool, size: int, cut: bool, letter: str
) -> None:
    server.answer = reply((letter * size).encode(), kind="text/plain")

    result = await call_tool(outbound, ready(base_url=server.origin), {})

    assert (result.text, result.truncated) == (letter * MAX_CHARS, cut)


async def test_the_time_limit_is_for_the_whole_call(
    server: Server, outbound: httpcore2.AsyncConnectionPool, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def drip(writer: asyncio.StreamWriter) -> None:
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n\r\n")
        while True:  # never slow enough for a limit per read
            writer.write(b"a")
            await writer.drain()
            await asyncio.sleep(0.02)

    server.answer = drip
    monkeypatch.setattr(tool_calls, "TIMEOUT", 0.3)

    result = await asyncio.wait_for(call_tool(outbound, ready(base_url=server.origin), {}), 5)

    assert (result.outcome, result.status, result.text) == (
        "timeout",
        None,
        "The API took too long to answer.",
    )
    assert result.duration_ms >= 290
    await asyncio.wait_for(server.gone.wait(), 5)  # nothing keeps running


@pytest.mark.parametrize(
    ("kind", "more"),
    [
        ("image/png", ""),
        ("application/pdf", ""),
        ("application/json", "Content-Encoding: gzip\r\n"),
    ],
)
async def test_only_text_reaches_the_model(
    server: Server, outbound: httpcore2.AsyncConnectionPool, kind: str, more: str
) -> None:
    server.answer = reply(b"\x1f\x8b\x00", kind=kind, more=more)

    result = await call_tool(outbound, ready(base_url=server.origin), {})

    assert (result.outcome, result.status) == ("not_text", 200)


@pytest.mark.parametrize(
    ("body", "kind", "text"),
    [
        (b"", "image/png", ""),
        ("maré".encode("latin-1"), "text/html; charset=ISO-8859-1", "maré"),
        ("maré".encode("latin-1"), "text/plain", "mar\ufffd"),
        (b"a\x00b", "text/plain; charset=unknown", "ab"),
        (b"{}", "application/problem+json", "{}"),
        (b"<a/>", "application/xml", "<a/>"),
    ],
)
async def test_reads_the_usual_kinds_of_text(
    server: Server, outbound: httpcore2.AsyncConnectionPool, body: bytes, kind: str, text: str
) -> None:
    server.answer = reply(body, kind=kind)

    result = await call_tool(outbound, ready(base_url=server.origin), {})

    assert (result.outcome, result.text) == ("ok", text)


async def test_a_token_repeated_by_the_api_is_hidden(
    server: Server, outbound: httpcore2.AsyncConnectionPool
) -> None:
    # The last one is exactly where the text is cut
    start = f"{TOKEN} example%2Fnot%2Ba%3Dreal-token "
    padding = "a" * (MAX_CHARS - len("[token] [token] ") - 10)
    server.answer = reply((start + padding + TOKEN).encode(), kind="text/plain")
    tool = ready(base_url=server.origin, auth_kind="bearer", token=SecretStr(TOKEN))

    result = await call_tool(outbound, tool, {})

    assert result.text == f"[token] [token] {padding}[token]"

    server.answer = reply(b"abc", kind="text/plain")
    short = replace(tool, token=SecretStr("a"))
    assert (await call_tool(outbound, short, {})).text == "abc"


async def test_who_does_not_answer_is_unreachable(
    server: Server, outbound: httpcore2.AsyncConnectionPool
) -> None:
    async def hang_up(_: asyncio.StreamWriter) -> None:
        pass

    async def not_http(writer: asyncio.StreamWriter) -> None:
        writer.write(b"SSH-2.0-OpenSSH_9.9\r\n\r\n")

    for answer in (hang_up, not_http):
        server.answer = answer
        result = await call_tool(outbound, ready(base_url=server.origin), {})
        assert (result.outcome, result.text) == ("unreachable", "Could not talk to the API.")
