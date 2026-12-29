# Copyright 2026 jairogelpi

"""The apps that ask to connect: who they say they are and where they can be answered."""

import ipaddress
import json
import re
import socket
import time
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlsplit

import certifi
import urllib3

# Programs on the computer that open themselves with an address of their own.
PROGRAMS = {"cursor", "vscode", "vscode-insiders", "windsurf"}
LOOPBACK = {"localhost", "127.0.0.1", "::1"}
MAX_DOCUMENT = 20_000
TIMEOUT = 5


class ClientError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Client:
    id: str
    name: str
    redirect_uris: tuple
    # Its own site says who it is, and not only the app itself.
    verified: bool = False

    def allows(self, uri):
        """The same address, letter by letter. A program on this computer may change its port."""
        if not is_safe_uri(uri):
            return False
        return any(allowed == uri or _same_program(allowed, uri) for allowed in self.redirect_uris)


def is_local(uri):
    parts = urlsplit(uri)
    return parts.scheme != "https" or parts.hostname in LOOPBACK


def is_safe_uri(uri):
    if not isinstance(uri, str) or len(uri) > 1000 or re.search(r"[\x00-\x20\x7f\\]", uri):
        return False
    try:
        parts = urlsplit(uri)
        parts.port  # noqa: B018 - it raises when it is not a number
    except ValueError:
        return False
    if parts.fragment or "#" in uri or parts.username is not None or parts.password is not None:
        return False
    if parts.scheme == "https":
        return bool(parts.hostname)
    return parts.scheme in PROGRAMS or (parts.scheme == "http" and parts.hostname in LOOPBACK)


def _same_program(allowed, uri):
    a, b = urlsplit(allowed), urlsplit(uri)
    return (
        a.scheme == b.scheme == "http"
        and a.hostname in LOOPBACK
        and (a.hostname, a.path, a.query) == (b.hostname, b.path, b.query)
    )


def read_document(data):
    """The name and the addresses that an app gives."""
    data = data if isinstance(data, dict) else {}
    uris = data.get("redirect_uris")
    uris = uris[:20] if isinstance(uris, list) else []
    if not uris or not all(is_safe_uri(uri) for uri in uris):
        raise ClientError(
            "invalid_redirect_uri",
            "Every redirect_uri must be https, or http on this computer",
        )
    name = data.get("client_name")
    name = name if isinstance(name, str) else ""
    name = "".join(c for c in name if unicodedata.category(c)[0] != "C").strip()[:80]
    return name, tuple(uris)


def _public_address(host):
    """Where a site is. Never something inside the network of the company."""
    try:
        found = {info[4][0] for info in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    except (OSError, UnicodeError) as err:
        raise ClientError("invalid_client", "The app cannot be checked") from err
    addresses = [ipaddress.ip_address(address.split("%")[0]) for address in found]
    if not addresses or not all(a.is_global and not a.is_multicast for a in addresses):
        raise ClientError("invalid_client", "The app cannot be checked")
    # The first of version 4, which works everywhere.
    return str(min(addresses, key=lambda a: (a.version, a)))


def _download(url):
    """Read a small document of a public site, without following it anywhere else."""
    parts = urlsplit(url)
    # The address that was checked is the one that is used.
    pool = urllib3.HTTPSConnectionPool(
        _public_address(parts.hostname),
        443,
        timeout=urllib3.Timeout(total=TIMEOUT),
        retries=False,
        cert_reqs="CERT_REQUIRED",
        ca_certs=certifi.where(),
        assert_hostname=parts.hostname,
        server_hostname=parts.hostname,
    )
    limit = time.monotonic() + TIMEOUT
    try:
        response = pool.request(
            "GET",
            parts.path,
            headers={"Host": parts.hostname, "Accept": "application/json"},
            redirect=False,
            preload_content=False,
        )
        body = b""
        for part in response.stream(4096):
            body += part
            if len(body) > MAX_DOCUMENT or time.monotonic() > limit:
                raise ClientError("invalid_client", "The app cannot be checked")
        return response.status, body
    except urllib3.exceptions.HTTPError as err:
        raise ClientError("invalid_client", "The app cannot be checked") from err
    finally:
        pool.close()


def fetch_client(client_id):
    """An app whose identity is an address of its own site, with a document that says who it is."""
    try:
        parts = urlsplit(client_id)
        port = parts.port
    except ValueError as err:
        raise ClientError("invalid_client", "The app is not known") from err
    if (
        len(client_id) > 500
        or not is_safe_uri(client_id)
        or parts.scheme != "https"
        or port not in (None, 443)
        or parts.path in ("", "/")
        or parts.query
    ):
        raise ClientError("invalid_client", "The app is not known")
    status, body = _download(client_id)
    try:
        data = json.loads(body)
    except ValueError:
        data = None
    if status != 200 or not isinstance(data, dict) or data.get("client_id") != client_id:
        raise ClientError("invalid_client", "The app does not say who it is")
    name, uris = read_document(data)
    return Client(client_id, name or parts.hostname, uris, verified=True)
