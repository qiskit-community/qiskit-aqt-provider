# This code is part of Qiskit.
#
# (C) Copyright Alpine Quantum Technologies GmbH 2026
#
# This code is licensed under the Apache License, Version 2.0. You may
# obtain a copy of this license in the LICENSE.txt file in the root directory
# of this source tree or at [http://www.apache.org/licenses/LICENSE-2.0](http://www.apache.org/licenses/LICENSE-2.0).
#
# Any modifications or derivative works of this code must retain this
# copyright notice, and modified files need to carry a notice indicating
# that they have been altered from the originals.

import httpx

from qiskit_aqt_provider._direct.api_client import DirectAccessAPIClient
from test.acceptance.conftest import DummyDirectAccessServer


def test_fetch_supported_operations_returns_configured_qpu_operations(
    direct_access_api: DummyDirectAccessServer,
) -> None:
    """The client should fetch the operations supported by the configured QPU."""
    direct_access_api.configure_direct_access(operations=["RX", "RZ", "RZZ", "MEASURE"])

    with httpx.Client(base_url=direct_access_api.base_url) as http_client:
        operations = DirectAccessAPIClient(http_client).fetch_supported_operations()

    assert operations == ["RX", "RZ", "RZZ", "MEASURE"]


def test_fetch_supported_operations_handles_older_systems(direct_access_api: DummyDirectAccessServer) -> None:
    """The client should return None when an older system lacks the operations endpoint."""
    direct_access_api.configure_direct_access(operations=None)

    with httpx.Client(base_url=direct_access_api.base_url) as http_client:
        operations = DirectAccessAPIClient(http_client).fetch_supported_operations()

    assert operations is None
