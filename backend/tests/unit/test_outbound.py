import socket

import httpcore2
import pytest

from app.core.config import get_settings
from app.core.outbound import BlockedAddressError, GuardedBackend, create_outbound, is_public
from app.core.outbound import resolve as real_resolve

PUBLIC, OTHER_PUBLIC = "93.184.215.14", "2606:4700::1111"


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "0.0.0.0",
        "10.0.0.1",
        "172.18.0.2",
        "192.168.0.1",
        "169.254.169.254",  # gives the credentials of the machine, in most clouds
        "168.63.129.16",
        "100.64.0.1",
        "224.0.0.1",
        "255.255.255.255",
        "::",
        "::1",
        "fe80::1",
        "fe80::1%eth0",
        "fd00::1",
        "fec0::1",
        "ff0e::1",
        # An IPv4 address inside an IPv6 one
        "::ffff:10.0.0.1",
        "::ffff:224.0.0.1",
        "::ffff:168.63.129.16",
        "::10.0.0.1",
        "64:ff9b::a00:1",
        "2002:a00:1::",
    ],
)
def test_internal_addresses_are_not_public(address: str) -> None:
    assert not is_public(address)


@pytest.mark.parametrize("address", [PUBLIC, OTHER_PUBLIC, "::ffff:8.8.8.8", "172.32.0.1"])
def test_internet_addresses_are_public(address: str) -> None:
    assert is_public(address)


class FakeNetwork(httpcore2.AsyncMockBackend):
    """Records where the connections really go, without leaving the machine."""

    def __init__(self, broken: tuple[str, ...] = ()) -> None:
        super().__init__([b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok"])
        self.broken = broken
        self.connected: list[str] = []
        self.certificate_names: list[str | None] = []

    async def connect_tcp(self, host: str, *args: object, **kwargs: object):  # type: ignore[no-untyped-def]
        self.connected.append(host)
        if host in self.broken:
            raise httpcore2.ConnectTimeout
        stream = await super().connect_tcp(host, 443)
        start_tls = stream.start_tls

        async def record(ssl_context, server_hostname=None, timeout=None):  # type: ignore[no-untyped-def]  # noqa: ASYNC109
            self.certificate_names.append(server_hostname)
            return await start_tls(ssl_context, server_hostname, timeout)

        stream.start_tls = record  # type: ignore[method-assign]
        return stream


class FakeDNS:
    """Gives one answer per question, as a DNS server of an attacker could do."""

    def __init__(self, *answers: list[str]) -> None:
        self.answers = list(answers)
        self.questions = 0

    async def __call__(self, host: str, port: int) -> list[str]:
        self.questions += 1
        return self.answers.pop(0)


async def get(dns: FakeDNS, network: FakeNetwork, url: str = "https://api.example.com/") -> int:
    guard = GuardedBackend(("demo", 8000), resolve=dns, network=network)
    async with httpcore2.AsyncConnectionPool(network_backend=guard) as pool:
        return (await pool.request("GET", url)).status


async def test_connects_to_the_checked_number_with_the_certificate_of_the_name() -> None:
    # The second answer is the trick: public for the check and internal for the connection
    dns, network = FakeDNS([PUBLIC], ["127.0.0.1"]), FakeNetwork()

    assert await get(dns, network) == 200

    assert dns.questions == 1
    assert network.connected == [PUBLIC]
    assert network.certificate_names == ["api.example.com"]


@pytest.mark.parametrize("answer", [["10.0.0.1"], [PUBLIC, "10.0.0.1"], ["::1", OTHER_PUBLIC]])
async def test_a_name_that_leads_inside_never_connects(answer: list[str]) -> None:
    network = FakeNetwork()

    with pytest.raises(BlockedAddressError):
        await get(FakeDNS(answer), network)

    assert network.connected == []


async def test_only_the_demo_api_may_be_internal() -> None:
    network = FakeNetwork()
    assert await get(FakeDNS(["172.18.0.5"]), network, "http://demo:8000/rooms") == 200

    # The same machine, another door; and the same door, another machine
    for url in ("http://demo:5432/", "http://db:8000/"):
        with pytest.raises(BlockedAddressError):
            await get(FakeDNS(["172.18.0.5"]), network, url)
    assert network.connected == ["172.18.0.5"]


async def test_tries_the_next_address_when_one_does_not_answer() -> None:
    network = FakeNetwork(broken=(OTHER_PUBLIC,))

    assert await get(FakeDNS([OTHER_PUBLIC, PUBLIC]), network) == 200
    assert network.connected == [OTHER_PUBLIC, PUBLIC]

    with pytest.raises(httpcore2.ConnectTimeout):
        await get(FakeDNS([OTHER_PUBLIC]), network)


async def test_an_unknown_name_is_a_connection_error(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(httpcore2.ConnectError):  # too long for the DNS
        await real_resolve("a" * 64 + ".example.com", 443)

    def not_found(*_: object, **__: object) -> None:
        raise socket.gaierror

    monkeypatch.setattr(socket, "getaddrinfo", not_found)
    with pytest.raises(httpcore2.ConnectError):
        await real_resolve("name.invalid", 443)


@pytest.mark.parametrize("url", ["http://localhost:1/", "http://127.0.0.1:1/", "http://[::1]:1/"])
async def test_the_real_pool_blocks_this_machine(url: str) -> None:
    async with create_outbound(get_settings()) as pool:
        with pytest.raises(BlockedAddressError):
            await pool.request("GET", url)


async def test_production_has_no_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    demo = "http://127.0.0.1:1"
    monkeypatch.setenv("DEMO_API_URL", demo)
    expected = {"development": httpcore2.ConnectError, "production": BlockedAddressError}
    for environment, error in expected.items():
        monkeypatch.setenv("ENVIRONMENT", environment)
        get_settings.cache_clear()
        async with create_outbound(get_settings()) as pool:
            with pytest.raises(error):
                await pool.request("GET", demo)
