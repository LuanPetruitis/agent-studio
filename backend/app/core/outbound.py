"""The only way out to addresses that users choose. It never reaches our own network.

Whoever registers an API chooses the address, but it is our server that connects, and it sees the
database and other internal services. Making a server call them for you is an SSRF attack.

It uses httpcore2 and not httpx2, which also follows redirects, keeps cookies, obeys the proxies
of the environment and decompresses answers. Here each one of these would be a way around.
"""

import asyncio
import socket
from collections.abc import Awaitable, Callable, Iterable
from ipaddress import IPv4Address, IPv6Address, ip_address
from typing import Annotated
from urllib.parse import urlsplit

import httpcore2
from fastapi import Depends, Request

from app.core.config import Settings

# Python considers it public, but inside Azure it is a service that gives secrets to the machine
AZURE_INTERNAL = ip_address("168.63.129.16")
MAX_CONNECTIONS = 100

Resolve = Callable[[str, int], Awaitable[list[str]]]


class BlockedAddressError(Exception):
    """The name leads to an internal network. The message never says to which address."""


def is_public(address: str) -> bool:
    """Only what is certainly on the internet. In doubt, no."""
    ip: IPv4Address | IPv6Address = ip_address(address)
    if isinstance(ip, IPv6Address):
        # ::ffff:10.0.0.1 is 10.0.0.1 written in another way
        ip = ip.ipv4_mapped or ip
    if isinstance(ip, IPv6Address) and ip.is_site_local:
        return False
    # is_global alone accepts multicast and some reserved ranges
    return ip.is_global and not ip.is_multicast and not ip.is_reserved and ip != AZURE_INTERNAL


async def resolve(host: str, port: int) -> list[str]:
    """Ask the DNS. A host that is already a number comes back as it is."""
    try:
        found = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):  # UnicodeError: a name that DNS cannot even represent
        raise httpcore2.ConnectError("name not found") from None
    return list(dict.fromkeys(str(address[0]) for *_, address in found))


class GuardedBackend(httpcore2.AsyncNetworkBackend):
    """Opens the connections, after looking at where they really go.

    Checking the name before the request would not be enough: the DNS could answer a public
    address to the check and an internal one to the connection. So it asks only once, and
    connects to the same number that it checked.
    """

    def __init__(
        self,
        allowed: tuple[str, int] | None = None,
        *,
        resolve: Resolve = resolve,
        network: httpcore2.AsyncNetworkBackend | None = None,
    ) -> None:
        self._allowed = allowed
        self._resolve = resolve
        self._network = network or httpcore2.AnyIOBackend()

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,  # noqa: ASYNC109 (the library decides the signature)
        local_address: str | None = None,
        socket_options: Iterable[httpcore2.SOCKET_OPTION] | None = None,
    ) -> httpcore2.AsyncNetworkStream:
        addresses = await self._resolve(host, port)
        # One internal address among public ones is already a trick, or a mistake
        if (host, port) != self._allowed and not all(map(is_public, addresses)):
            raise BlockedAddressError
        failure: Exception = httpcore2.ConnectError("no address")
        for address in addresses:
            try:
                # The certificate is still checked against the name, by whoever called us
                return await self._network.connect_tcp(
                    address, port, timeout, local_address, socket_options
                )
            except (httpcore2.ConnectError, httpcore2.ConnectTimeout) as exc:
                failure = exc
        raise failure


def create_outbound(settings: Settings) -> httpcore2.AsyncConnectionPool:
    allowed = None
    if settings.demo_api_origin:
        demo = urlsplit(settings.demo_api_origin)
        allowed = (demo.hostname or "", demo.port or 80)
    return httpcore2.AsyncConnectionPool(
        ssl_context=httpcore2.default_ssl_context(),
        max_connections=MAX_CONNECTIONS,
        # Every call opens its own connection, and so passes through the check again
        max_keepalive_connections=0,
        network_backend=GuardedBackend(allowed),
    )


def get_outbound(request: Request) -> httpcore2.AsyncConnectionPool:
    pool: httpcore2.AsyncConnectionPool = request.app.state.outbound
    return pool


OutboundDep = Annotated[httpcore2.AsyncConnectionPool, Depends(get_outbound)]
