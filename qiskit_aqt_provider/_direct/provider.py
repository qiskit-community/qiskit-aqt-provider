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


def _http_client_factory(base_url: str, access_token: str | None) -> httpx.Client:
    """Creates an HTTP client for the given configuration."""
    headers = {
        "User-Agent": make_user_agent(DirectAccessProvider.USER_AGENT_NAME),
        "Content-Type": "application/json",
    }
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"

    return httpx.Client(
        base_url=base_url,
        headers=headers,
        timeout=10.0,
        follow_redirects=True,
    )


class DirectAccessProvider:
    """A provider for direct access resources."""

    USER_AGENT_NAME: Final = "aqt-direct-access-provider"

    def __init__(
        self, *, http_client_factory: Callable[[str, str | None], httpx.Client] = _http_client_factory
    ) -> None:
        """Initializes the direct access provider."""
        self._http_client_factory = http_client_factory
        self._api_clients: dict[str, DirectAccessAPIClient] = {}

    def get_resource(self, base_url: str, access_token: str | None = None) -> DirectAccessResource:
        """Gets a direct access resource at the given base URL.

        Args:
            base_url (str): The base URL of the resource's API.
            access_token (str | None): The optional access token to use for authentication when accessing the
                resource.

        Returns:
            DirectAccessResource: A direct access resource for the given base URL.
        """
        client = DirectAccessAPIClient(self._http_client_factory(base_url, access_token))
        self._api_clients[base_url] = client

        available_qubits = client.fetch_available_qubits()
        name = client.fetch_name()

        config = DirectAccessResourceConfig(
            name=name,
            number_of_ions=available_qubits,
            client=client,
        )
        return DirectAccessResource(config)

    def close(self) -> None:
        """Closes the provider, releasing any resources it holds."""
        for client in self._api_clients.values():
            client.close()
        self._api_clients.clear()
