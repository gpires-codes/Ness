"""Conexões com a internet, sem alcançar por engano a rede da pessoa."""

import socket
import time
from http.client import HTTPConnection, HTTPResponse, HTTPSConnection
from ipaddress import ip_address
from itertools import chain, zip_longest
from typing import Any
from urllib.parse import urlsplit
from urllib.request import (
    HTTPHandler,
    HTTPRedirectHandler,
    HTTPSHandler,
    Request,
    build_opener,
)

TIMEOUT_SECONDS = 30
# Para cada endereço do site: um que não responde não pode segurar os outros.
CONNECT_TIMEOUT_SECONDS = 5
_LOCAL_NAMES = (".localhost", ".local", ".lan", ".home", ".internal", ".home.arpa")


class LocalAddress(ValueError):
    """Um site da internet levou a um endereço da rede da pessoa."""


def is_web_address(url: str) -> bool:
    try:
        address = urlsplit(url)
        return address.scheme in ("http", "https") and bool(address.hostname)
    except ValueError:
        return False


def is_local_address(url: str) -> bool:
    """O próprio computador, o roteador e outros aparelhos da rede. Eles podem mudar
    de configuração só de receber um acesso."""
    try:
        host = (urlsplit(url).hostname or "").rstrip(".")
    except ValueError:
        return False
    if host == "localhost" or host.endswith(_LOCAL_NAMES):
        return True
    if "." not in host and ":" not in host:
        return bool(host)  # o nome de um aparelho, ou um IP escrito como número
    try:
        return not ip_address(host).is_global
    except ValueError:
        pass
    try:
        # "127.1" e "0x7f.0.0.1" também são IPs.
        return not ip_address(socket.inet_aton(host)).is_global
    except OSError:
        return False


def connect(
    address: tuple[str, int],
    timeout: float,
    source_address: Any = None,
    *,
    public_only: bool = False,
) -> socket.socket:
    """Alterna IPv4 e IPv6. O Python tentaria todos os IPv6 antes, e em uma rede em
    que eles não respondem a espera seria de minutos."""
    found = socket.getaddrinfo(*address, type=socket.SOCK_STREAM)
    if public_only:
        # Aqui, e não antes: o nome pode apontar para outro lugar a cada consulta.
        found = [item for item in found if ip_address(item[4][0]).is_global]
        if not found:
            raise LocalAddress("This address leads to the user's own network")
    ipv4 = [item for item in found if item[0] == socket.AF_INET]
    others = [item for item in found if item[0] != socket.AF_INET]
    options = [item for item in chain(*zip_longest(ipv4, others)) if item]

    deadline = time.monotonic() + timeout
    failure: OSError = TimeoutError("The site did not answer")
    for family, kind, protocol, _, target in options:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        connection = socket.socket(family, kind, protocol)
        try:
            connection.settimeout(min(CONNECT_TIMEOUT_SECONDS, remaining))
            if source_address:
                connection.bind(source_address)
            connection.connect(target)
            connection.settimeout(timeout)
            return connection
        except OSError as error:
            connection.close()
            failure = error
    raise failure


def _connection_of(kind: type[HTTPConnection], public_only: bool) -> Any:
    def create(host: str, **options: Any) -> HTTPConnection:
        connection = kind(host, **options)

        def create_connection(*arguments: Any) -> socket.socket:
            return connect(*arguments, public_only=public_only)

        # O `http.client` não tem uma forma pública de trocar isto.
        connection._create_connection = create_connection  # type: ignore[attr-defined]
        return connection

    return create


def _uses_proxy(request: Request) -> bool:
    """Com um proxy, é nele que se conecta, e ele costuma ficar na rede local."""
    return request.has_proxy() or bool(getattr(request, "_tunnel_host", None))


class _Http(HTTPHandler):
    public_only = False

    def http_open(self, request: Request) -> HTTPResponse:
        public_only = self.public_only and not _uses_proxy(request)
        return self.do_open(_connection_of(HTTPConnection, public_only), request)


class _Https(HTTPSHandler):
    public_only = False

    def https_open(self, request: Request) -> HTTPResponse:
        public_only = self.public_only and not _uses_proxy(request)
        return self.do_open(_connection_of(HTTPSConnection, public_only), request)


class _PublicHttp(_Http):
    public_only = True


class _PublicHttps(_Https):
    public_only = True


class _PublicRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, *details):
        new_url = details[-1]
        if is_local_address(new_url):
            raise LocalAddress("The site redirects to the user's own network")
        return super().redirect_request(request, *details)


_opener = build_opener(_Http, _Https)
_public_opener = build_opener(_PublicHttp, _PublicHttps, _PublicRedirects)


def open_url(request: Request, *, public_only: bool = False) -> HTTPResponse:
    """`public_only` recusa um site que leve à rede da pessoa, pelo nome ou por um
    redirecionamento."""
    opener = _public_opener if public_only else _opener
    return opener.open(request, timeout=TIMEOUT_SECONDS)
