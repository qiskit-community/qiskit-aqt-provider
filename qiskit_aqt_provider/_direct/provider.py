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

from collections.abc import Callable
from typing import Final

import httpx

from qiskit_aqt_provider._direct.api_client import DirectAccessAPIClient
from qiskit_aqt_provider._direct.resource import DirectAccessResource, DirectAccessResourceConfig
from qiskit_aqt_provider.api_client.versions import make_user_agent
from qiskit_aqt_provider.gateset import GateSet


def _http_client_factory(base_url: str, credentials: str | tuple[str, str] | None, verify_ssl: bool) -> httpx.Client:
    """Creates an HTTP client for the given configuration."""
    headers = {
        "User-Agent": make_user_agent(DirectAccessProvider.USER_AGENT_NAME),
        "Content-Type": "application/json",
    }
    if isinstance(credentials, str) and credentials:
        headers["Authorization"] = f"Bearer {credentials}"

    return httpx.Client(
        base_url=base_url,
        headers=headers,
        auth=credentials if isinstance(credentials, tuple) else None,
        timeout=10.0,
        follow_redirects=True,
        verify=verify_ssl,
    )


class DirectAccessProvider:
    """A provider for direct access resources."""

    USER_AGENT_NAME: Final = "aqt-direct-access-provider"

    def __init__(
        self,
        *,
        verify_ssl: bool = True,
        http_client_factory: Callable[[str, str | tuple[str, str] | None, bool], httpx.Client] = _http_client_factory,
    ) -> None:
        """Initializes the direct access provider.

        Args:
            verify_ssl: Whether to verify TLS certificates. Set to ``False`` to allow
                self-signed certificates. This disables all certificate verification.
            http_client_factory: Factory for HTTP clients, receiving the base URL,
                credentials, and certificate verification flag.
        """
        self._verify_ssl = verify_ssl
        self._http_client_factory = http_client_factory
        self._api_clients: dict[str, DirectAccessAPIClient] = {}

    @property
    def verify_ssl(self) -> bool:
        """Whether TLS certificates are verified; fixed when the provider is created."""
        return self._verify_ssl

    def get_resource(
        self,
        base_url: str,
        access_token: str | None = None,
        *,
        basic_auth: tuple[str, str] | None = None,
        default_gateset: GateSet = GateSet.IBEX,
    ) -> DirectAccessResource:
        """Gets a direct access resource at the given base URL.

        Args:
            base_url (str): The base URL of the resource's API.
            access_token (str | None): The optional access token to use for authentication when accessing the
                resource.
            basic_auth (tuple[str, str] | None): Optional username and password for HTTP basic authentication.
                Provide either this or ``access_token``, not both.
            default_gateset (GateSet): Gateset to use when the operations endpoint is unavailable (HTTP 404).
                Defaults to Ibex. Ignored when the API reports operations.

        Returns:
            DirectAccessResource: A direct access resource for the given base URL.
        """
        if access_token is not None and basic_auth is not None:
            raise ValueError("Provide either an access token or basic authentication credentials, not both.")

        credentials = basic_auth if basic_auth is not None else access_token
        client = DirectAccessAPIClient(self._http_client_factory(base_url, credentials, self._verify_ssl))
        self._api_clients[base_url] = client

        available_qubits = client.fetch_available_qubits()
        name = client.fetch_name()
        operations = client.fetch_supported_operations()

        config = DirectAccessResourceConfig(
            name=name,
            number_of_ions=available_qubits,
            client=client,
            gateset=default_gateset if operations is None else GateSet.from_operations(operations),
        )
        return DirectAccessResource(config)

    def close(self) -> None:
        """Closes the provider, releasing any resources it holds."""
        for client in self._api_clients.values():
            client.close()
        self._api_clients.clear()
