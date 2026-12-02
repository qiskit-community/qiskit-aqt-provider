# This code is part of Qiskit.
#
# (C) Copyright Alpine Quantum Technologies GmbH 2023
#
# This code is licensed under the Apache License, Version 2.0. You may
# obtain a copy of this license in the LICENSE.txt file in the root directory
# of this source tree or at [http://www.apache.org/licenses/LICENSE-2.0](http://www.apache.org/licenses/LICENSE-2.0).
#
# Any modifications or derivative works of this code must retain this
# copyright notice, and modified files need to carry a notice indicating
# that they have been altered from the originals.

import ssl
from collections.abc import Callable
from typing import cast

import httpx

from qiskit_aqt_provider._direct.provider import DirectAccessProvider, _http_client_factory


def test_get_resource_should_create_http_client_with_verification_enabled_by_default() -> None:
    """DirectAccessProvider.get_resource should create an HTTP client with the correct configuration."""
    given_base_url: str | None = None
    given_access_token: str | tuple[str, str] | None = None
    given_verify_ssl: bool | None = None

    def _client_factory(base_url: str, credentials: str | tuple[str, str] | None, verify_ssl: bool) -> httpx.Client:
        nonlocal given_base_url, given_access_token, given_verify_ssl
        given_base_url = base_url
        given_access_token = credentials
        given_verify_ssl = verify_ssl
        return _create_client(_device_status_handler)

    base_url = "https://example.com:9000"
    access_token = "test-token"  # noqa: S105

    provider = DirectAccessProvider(http_client_factory=_client_factory)
    provider.get_resource(base_url, access_token)

    assert given_base_url == base_url
    assert given_access_token == access_token
    assert given_verify_ssl is True


def test_get_resource_forwards_disabled_certificate_verification() -> None:
    """The provider should pass the explicit TLS verification opt-out to its client factory."""
    given_verify_ssl: bool | None = None

    def client_factory(_base_url: str, _credentials: str | tuple[str, str] | None, verify_ssl: bool) -> httpx.Client:
        nonlocal given_verify_ssl
        given_verify_ssl = verify_ssl
        return _create_client(_device_status_handler)

    provider = DirectAccessProvider(verify_ssl=False, http_client_factory=client_factory)

    provider.get_resource("https://example.com:9000")

    assert given_verify_ssl is False


def test_http_client_factory_requires_valid_certificates_when_verification_is_enabled() -> None:
    """The HTTP transport should require trusted certificates and matching hostnames when enabled."""
    with _http_client_factory("https://example.com", None, True) as client:
        context = cast(httpx.HTTPTransport, client._transport)._pool._ssl_context

        assert context is not None
        assert context.verify_mode == ssl.CERT_REQUIRED
        assert context.check_hostname is True


def test_http_client_factory_allows_self_signed_certificates_when_verification_is_disabled() -> None:
    """The HTTP transport should skip certificate and hostname checks only when explicitly disabled."""
    with _http_client_factory("https://example.com", None, False) as client:
        context = cast(httpx.HTTPTransport, client._transport)._pool._ssl_context

        assert context is not None
        assert context.verify_mode == ssl.CERT_NONE
        assert context.check_hostname is False


def test_get_resource_returns_resource_with_correct_configuration() -> None:
    """DirectAccessProvider.get_resource should return a resource with the correct configuration."""
    provider = DirectAccessProvider(
        http_client_factory=lambda _base_url, _access_token, _verify_ssl: _create_client(_device_status_handler)
    )
    resource = provider.get_resource("https://example.com:9000", "test-token")

    assert resource.name == "Test Device"
    assert resource.num_qubits == 10


def test_close_closes_http_clients() -> None:
    """DirectAccessProvider.close should close all HTTP clients."""

    def http_client_factory(
        _base_url: str, _credentials: str | tuple[str, str] | None, _verify_ssl: bool
    ) -> httpx.Client:
        client = _create_client(_device_status_handler)
        created_http_clients.append(client)
        return client

    created_http_clients: list[httpx.Client] = []
    provider = DirectAccessProvider(http_client_factory=http_client_factory)
    provider.get_resource("https://example.com:9001", "token1")
    provider.get_resource("https://example.com:9002", "token2")

    provider.close()

    assert len(created_http_clients) == 2
    for client in created_http_clients:
        assert client.is_closed


def _create_client(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.Client:
    """Creates an HTTP client with the given request handler."""
    return httpx.Client(base_url="https://example.com", transport=httpx.MockTransport(handler))


def _device_status_handler(request: httpx.Request) -> httpx.Response:
    """A mock HTTP request handler for device status endpoints."""
    if request.url.path == "/status/ions":
        return httpx.Response(status_code=200, json={"num_ions": 10})
    if request.url.path == "/system/name":
        return httpx.Response(status_code=200, json="Test Device")
    return httpx.Response(status_code=404)
