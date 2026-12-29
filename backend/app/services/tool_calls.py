"""Makes the call that the model asked for. It always returns a result, even when it fails.

A failure is also information for the model: it can correct a date, or tell the person that the
system is down. So the problems are explained in the result instead of raised.
"""

import asyncio
import math
import time
from dataclasses import dataclass
from datetime import date
from typing import Any
from urllib.parse import quote, urlencode
from uuid import UUID

import httpcore2
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.outbound import BlockedAddressError
from app.core.vault import Vault
from app.models import Integration, Tool
from app.schemas.tool import PLACE, ToolDefinition, ToolOutcome, ToolParameter, ToolResult
from app.services.agents import get_agent
from app.services.integrations import open_integration
from app.services.tools import ToolNotFoundError, define

# For the whole call: an API that sends one byte per second never exceeds a limit per read
TIMEOUT = 15.0
CONNECT_TIMEOUT = 5.0
# What the model reads, and what the user pays for: about 5 thousand tokens
MAX_CHARS = 20_000
# Enough for MAX_CHARS in any encoding. The rest is not even downloaded
MAX_BYTES = 4 * MAX_CHARS
MAX_URL_LENGTH = 8_000
# Hiding a shorter token would erase common words of the answer
MIN_LENGTH_TO_HIDE = 8

ENCODINGS = {"iso-8859-1": "cp1252", "latin-1": "cp1252", "windows-1252": "cp1252"}


@dataclass(frozen=True)
class ReadyTool:
    """All that a call needs, already read from the database."""

    definition: ToolDefinition
    method: str
    base_url: str
    path: str
    parameters: list[ToolParameter]
    auth_kind: str
    auth_name: str | None
    token: SecretStr | None


class InvalidArgumentsError(Exception):
    """The model filled in something wrong. The message is for it to try again."""


async def prepare_tool(
    session: AsyncSession, vault: Vault, workspace_id: UUID, agent_id: UUID, tool_id: UUID
) -> ReadyTool:
    """Read everything and return the connection to the database: the call can take seconds."""
    await get_agent(session, workspace_id, agent_id)
    tool = await session.scalar(select(Tool).where(Tool.id == tool_id, Tool.agent_id == agent_id))
    if tool is None:
        raise ToolNotFoundError
    integration, token = await open_integration(session, vault, agent_id, tool.integration_id)
    await session.close()
    return _get_ready(tool, integration, token)


async def prepare_tools(session: AsyncSession, vault: Vault, agent_id: UUID) -> list[ReadyTool]:
    """Every enabled tool. For callers that already checked who owns the agent."""
    tools = await session.scalars(
        # Always in the same order: the provider can reuse a request that begins the same
        select(Tool).where(Tool.agent_id == agent_id, Tool.enabled).order_by(Tool.name)
    )
    opened: dict[UUID, tuple[Integration, SecretStr | None]] = {}
    ready = []
    for tool in list(tools):
        if tool.integration_id not in opened:
            opened[tool.integration_id] = await open_integration(
                session, vault, agent_id, tool.integration_id
            )
        ready.append(_get_ready(tool, *opened[tool.integration_id]))
    return ready


def _get_ready(tool: Tool, integration: Integration, token: SecretStr | None) -> ReadyTool:
    return ReadyTool(
        definition=define(tool),
        method=tool.method,
        base_url=integration.base_url,
        path=tool.path,
        parameters=[ToolParameter.model_validate(item) for item in tool.parameters],
        auth_kind=integration.auth_kind,
        auth_name=integration.auth_name,
        token=token,
    )


def _to_text(parameter: ToolParameter, value: object) -> str:
    """The value as it goes in the URL. Never trust that the model respected the type."""
    problem = f"{parameter.name}: must be "
    match parameter.type:
        case "boolean":
            if not isinstance(value, bool):
                raise InvalidArgumentsError(problem + "true or false")
            return "true" if value else "false"
        case "integer" | "number":
            # In Python, True is also a number
            if isinstance(value, bool) or not isinstance(value, int | float):
                raise InvalidArgumentsError(problem + f"a JSON {parameter.type}")
            if isinstance(value, float) and not math.isfinite(value):
                raise InvalidArgumentsError(problem + "a finite number")
            if parameter.type == "integer" and value != int(value):
                raise InvalidArgumentsError(problem + "a whole number")
            return str(int(value) if parameter.type == "integer" else value)
    if not isinstance(value, str):
        raise InvalidArgumentsError(problem + "a string")
    if parameter.type == "date":
        try:
            valid = date.fromisoformat(value).isoformat() == value
        except ValueError:
            valid = False
        if not valid:
            raise InvalidArgumentsError(problem + "a real date, as YYYY-MM-DD")
    if parameter.choices is not None and value not in parameter.choices:
        raise InvalidArgumentsError(problem + "one of: " + ", ".join(parameter.choices))
    # Half of an emoji (a surrogate) is valid in JSON, but cannot be sent
    if any(c == "\x00" or "\ud800" <= c <= "\udfff" for c in value):
        raise InvalidArgumentsError(problem + "plain text")
    if parameter.location == "path" and (not value.strip() or "/" in value or "\\" in value):
        # Empty, /bookings/{code} would become /bookings/, which is another operation
        raise InvalidArgumentsError(problem + "a value without slashes, and not empty")
    return value


def read_arguments(parameters: list[ToolParameter], arguments: dict[str, Any]) -> dict[str, str]:
    """Check what the model filled in, and say everything that is wrong at once."""
    # Models often send null for what they do not want to fill in
    given = {name: value for name, value in arguments.items() if value is not None}
    known = {parameter.name for parameter in parameters}
    problems = [f"{name[:64]!a}: there is no such parameter" for name in given if name not in known]
    values: dict[str, str] = {}
    for parameter in parameters:
        if parameter.name in given:
            try:
                values[parameter.name] = _to_text(parameter, given[parameter.name])
            except InvalidArgumentsError as exc:
                problems.append(str(exc))
        elif parameter.required:
            problems.append(f"{parameter.name}: is required")
    if problems:
        raise InvalidArgumentsError("; ".join(problems))
    return values


def build_request(tool: ReadyTool, arguments: dict[str, Any]) -> tuple[str, dict[str, str]]:
    """The URL and the headers. The token enters last, so no argument can take its place."""
    values = read_arguments(tool.parameters, arguments)
    # quote: a value never becomes another part of the URL, such as ?admin=true
    path = PLACE.sub(lambda place: quote(values[place[1]], safe=""), tool.path)
    # quote does not touch dots, and .. goes up one level
    if any(segment in (".", "..") for segment in path.split("/")):
        raise InvalidArgumentsError("the values in the path cannot be only dots")

    headers = {
        "accept": "application/json, text/*;q=0.5",
        # A small compressed answer can become gigabytes when opened
        "accept-encoding": "identity",
        "user-agent": "AgentStudio",
    }
    query = [
        (item.name, values[item.name])
        for item in tool.parameters
        if item.location == "query" and item.name in values
    ]
    if tool.token is not None:
        token = tool.token.get_secret_value()
        if tool.auth_kind == "bearer":
            headers["authorization"] = f"Bearer {token}"
        elif tool.auth_kind == "header":
            headers[str(tool.auth_name).lower()] = token
        else:
            query = [(name, value) for name, value in query if name != tool.auth_name]
            query.append((str(tool.auth_name), token))

    url = tool.base_url + path + ("?" + urlencode(query, quote_via=quote) if query else "")
    if len(url) > MAX_URL_LENGTH:
        raise InvalidArgumentsError("the values are too long")
    return url, headers


def _is_text(content_type: str) -> bool:
    kind = content_type.split(";")[0].strip().lower()
    return kind.startswith("text/") or kind.endswith(("/json", "+json", "/xml", "+xml"))


def _decode(body: bytes, content_type: str) -> str:
    charset = content_type.lower().partition("charset=")[2].split(";")[0].strip(" \"'")
    # A short list: Python also has encodings that are slow on purpose-made text
    text = body.decode(ENCODINGS.get(charset, "utf-8"), errors="replace")
    return text.replace("\x00", "")  # Postgres refuses it


def _hide(token: SecretStr | None, text: str) -> str:
    """Some APIs repeat the request in the answer, and the model must not see the token."""
    secret = token.get_secret_value() if token else ""
    if len(secret) >= MIN_LENGTH_TO_HIDE:
        for form in (secret, quote(secret, safe="")):
            text = text.replace(form, "[token]")
    return text


async def _send(
    outbound: httpcore2.AsyncConnectionPool, tool: ReadyTool, url: str, headers: dict[str, str]
) -> ToolResult:
    timeouts = {"connect": CONNECT_TIMEOUT, "read": TIMEOUT, "write": TIMEOUT, "pool": TIMEOUT}
    async with outbound.stream(
        tool.method, url, headers=list(headers.items()), extensions={"timeout": timeouts}
    ) as response:
        status = response.status
        if 300 <= status < 400:
            # Following it would take the token to an address that nobody approved
            return _failure("redirected", "The API answered with a redirect.", status)
        received = {name.lower(): value.decode("latin-1") for name, value in response.headers}
        content_type = received.get(b"content-type", "")
        encoded = received.get(b"content-encoding", "identity").lower() != "identity"

        body = b""
        async for part in response.aiter_stream():
            body += part
            if len(body) > MAX_BYTES:
                break
    if body and (encoded or not _is_text(content_type)):
        return _failure("not_text", "The API answered with something that is not text.", status)

    # Hide before cutting: half of a token would not be recognized
    text = _hide(tool.token, _decode(body[:MAX_BYTES], content_type))
    return ToolResult(
        outcome="ok" if status < 400 else "api_error",
        status=status,
        text=text[:MAX_CHARS],
        truncated=len(body) > MAX_BYTES or len(text) > MAX_CHARS,
    )


def _failure(outcome: ToolOutcome, text: str, status: int | None = None) -> ToolResult:
    return ToolResult(outcome=outcome, status=status, text=text)


async def call_tool(
    outbound: httpcore2.AsyncConnectionPool, tool: ReadyTool, arguments: dict[str, Any]
) -> ToolResult:
    started = time.monotonic()
    try:
        async with asyncio.timeout(TIMEOUT):
            result = await _send(outbound, tool, *build_request(tool, arguments))
    except InvalidArgumentsError as exc:
        result = _failure("invalid_arguments", f"The call was not made. {exc}")
    except BlockedAddressError:
        result = _failure("blocked", "The call was not made. This address is not allowed.")
    except (TimeoutError, httpcore2.TimeoutException):
        result = _failure("timeout", "The API took too long to answer.")
    except (httpcore2.NetworkError, httpcore2.ProtocolError):
        # Without the original message, which could show internal details
        result = _failure("unreachable", "Could not talk to the API.")
    result.duration_ms = round((time.monotonic() - started) * 1000)
    return result
