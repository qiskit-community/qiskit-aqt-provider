# This code is part of Qiskit.
#
# (C) Copyright Alpine Quantum Technologies GmbH 2026
#
# This code is licensed under the Apache License, Version 2.0. You may
# obtain a copy of this license in the LICENSE.txt file in the root directory
# of this source tree or at http://www.apache.org/licenses/LICENSE-2.0.

from aqt_connector import ArnicaApp
from aqt_connector.models.arnica.response_bodies.workspaces import Workspace
from httpx import Client, MockTransport, Response

from qiskit_aqt_provider._cloud.workspace_provider import WorkspaceProvider
from qiskit_aqt_provider.gateset import GateSet
from test.circuit_fixtures import IBEX_INSTRUCTIONS, LYNX_INSTRUCTIONS, make_capabilities


def test_uses_ibex_capabilities_returned_by_api() -> None:
    """Backend acquisition should select Ibex from the API's instruction capabilities."""
    fields: dict[str, object] = {"capabilities": make_capabilities(IBEX_INSTRUCTIONS).model_dump(mode="json")}
    with Client(base_url="https://example.test", transport=_transport(fields)) as client:
        workspace = _workspace(client)

        backend = workspace.get_backend("resource")

    assert backend.gateset is GateSet.IBEX


def test_uses_lynx_capabilities_returned_by_api() -> None:
    """Backend acquisition should select Lynx from the API's instruction capabilities."""
    fields: dict[str, object] = {"capabilities": make_capabilities(LYNX_INSTRUCTIONS).model_dump(mode="json")}
    with Client(base_url="https://example.test", transport=_transport(fields)) as client:
        workspace = _workspace(client)

        backend = workspace.get_backend("resource")

    assert backend.gateset is GateSet.LYNX


def test_uses_model_default_when_api_omits_capabilities() -> None:
    """Backend acquisition should use Pydantic's Ibex capabilities when the API omits them."""
    with Client(base_url="https://example.test", transport=_transport({})) as client:
        workspace = _workspace(client)

        backend = workspace.get_backend("resource")

    assert backend.gateset is GateSet.IBEX


def _workspace(client: Client) -> WorkspaceProvider:
    """Build a workspace with an injected API client."""
    return WorkspaceProvider(
        Workspace.model_validate(
            {
                "id": "workspace",
                "accepting_job_submissions": True,
                "jobs_being_processed": False,
                "resources": [{"id": "resource", "name": "resource", "type": "device"}],
            }
        ),
        ArnicaApp(),
        client,
    )


def _transport(fields: dict[str, object]) -> MockTransport:
    """Return API resource details with the specified optional fields."""
    payload = {
        "id": "resource",
        "name": "resource",
        "type": "device",
        "status": "online",
        "available_qubits": 4,
        "status_updated_at": "2026-03-27T00:00:00Z",
    } | fields
    return MockTransport(lambda _: Response(200, json=payload))
