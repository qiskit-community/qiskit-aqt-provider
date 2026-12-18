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

import json
from datetime import datetime
from math import pi
from uuid import UUID

import httpx
import pytest
from aqt_connector import ArnicaApp
from aqt_connector.models.arnica.resources import ResourceStatus, ResourceType
from aqt_connector.models.arnica.response_bodies.resources import ResourceDetails, WorkspaceResource
from aqt_connector.models.arnica.response_bodies.workspaces import Workspace as APIWorkspace
from httpx import Client, MockTransport, Request, Response
from pydantic import ValidationError
from qiskit import QuantumCircuit
from qiskit.providers.exceptions import QiskitBackendNotFoundError

from qiskit_aqt_provider._cloud.workspace_provider import WorkspaceProvider
from test.circuit_fixtures import (
    IBEX_INSTRUCTIONS,
    LYNX_INSTRUCTIONS,
    LYNX_PAYLOAD,
    make_capabilities,
    make_lynx_circuit,
)


def test_it_gets_backend_by_id() -> None:
    """The workspace provider should be able to get a backend by its identifier."""
    resources = [
        WorkspaceResource(id="r1", name="R1", type=ResourceType.DEVICE),
        WorkspaceResource(id="r2", name="R2", type=ResourceType.DEVICE),
    ]
    workspace_provider = WorkspaceProvider(
        data=APIWorkspace(id="w1", accepting_job_submissions=True, jobs_being_processed=False, resources=resources),
        arnica=ArnicaApp(),
        api_client=Client(
            base_url="https://arnica.aqt.eu/api", transport=MockTransport(_resource_details_request_handler)
        ),
    )

    backend = workspace_provider.get_backend("r2")

    assert backend is not None
    assert backend.id == "r2"


def test_it_raises_if_backend_id_not_found() -> None:
    """The workspace provider should raise an error if no backend matches the given identifier."""
    resources = [
        WorkspaceResource(id="r1", name="R1", type=ResourceType.DEVICE),
        WorkspaceResource(id="r2", name="R2", type=ResourceType.DEVICE),
    ]
    workspace_provider = WorkspaceProvider(
        data=APIWorkspace(id="w1", accepting_job_submissions=True, jobs_being_processed=False, resources=resources),
        arnica=ArnicaApp(),
        api_client=Client(transport=MockTransport(lambda _: Response(404))),
    )

    with pytest.raises(QiskitBackendNotFoundError, match="Backend with ID 'r3' not found in workspace 'w1'"):
        workspace_provider.get_backend("r3")


def _resource_details_request_handler(request: httpx.Request) -> Response:
    if request.url.path == "/api/v1/resources/r2":
        return Response(
            status_code=200,
            text=ResourceDetails(
                id="r2",
                name="R2",
                type=ResourceType.DEVICE,
                status=ResourceStatus.ONLINE,
                available_qubits=20,
                status_updated_at=datetime(2026, 3, 27, 0, 0, 0),
            ).model_dump_json(),
        )

    return Response(status_code=404)


_JOB_ID = UUID("12345678-1234-5678-1234-567812345678")


def test_cloud_discovery_uses_lynx_api_capabilities() -> None:
    """Cloud discovery should serialize circuits using the API's Lynx capabilities."""
    requests: list[Request] = []
    details = _cloud_resource_payload() | {"capabilities": make_capabilities(LYNX_INSTRUCTIONS).model_dump(mode="json")}
    responses = iter([Response(200, json=details), _cloud_job_response()])

    def handler(request: Request) -> Response:
        requests.append(request)
        return next(responses)

    with Client(base_url="https://example.test", transport=MockTransport(handler)) as client:
        workspace = _workspace_provider(client)

        backend = workspace.get_backend("resource")
        backend.run(make_lynx_circuit())

    payload = json.loads(requests[1].content)
    assert payload["payload"]["circuits"][0]["quantum_circuit"] == LYNX_PAYLOAD


def test_cloud_discovery_defaults_to_ibex_when_api_omits_capabilities() -> None:
    """Cloud discovery should use Pydantic's Ibex default when the API omits capabilities."""
    requests: list[Request] = []
    details = _cloud_resource_payload()
    responses = iter([Response(200, json=details), _cloud_job_response()])

    def handler(request: Request) -> Response:
        requests.append(request)
        return next(responses)

    circuit = QuantumCircuit(2)
    circuit.rxx(pi / 4, 0, 1)
    circuit.measure_all()
    with Client(base_url="https://example.test", transport=MockTransport(handler)) as client:
        workspace = _workspace_provider(client)

        backend = workspace.get_backend("resource")
        backend.run(circuit)

    payload = json.loads(requests[1].content)
    assert payload["payload"]["circuits"][0]["quantum_circuit"] == [
        {"operation": "RXX", "theta": 0.25, "qubits": [0, 1]},
        {"operation": "MEASURE"},
    ]


def test_cloud_discovery_rejects_unsupported_api_capabilities() -> None:
    """Cloud discovery should reject unsupported API instruction profiles."""
    details = _cloud_resource_payload() | {
        "capabilities": make_capabilities(IBEX_INSTRUCTIONS | LYNX_INSTRUCTIONS).model_dump(mode="json")
    }
    with Client(
        base_url="https://example.test", transport=MockTransport(lambda _: Response(200, json=details))
    ) as client:
        workspace = _workspace_provider(client)

        with pytest.raises(ValueError, match="Unsupported resource instruction set"):
            workspace.get_backend("resource")


def test_cloud_discovery_uses_ibex_api_capabilities() -> None:
    """Cloud discovery should serialize circuits using the API's Ibex capabilities."""
    requests: list[Request] = []
    details = _cloud_resource_payload() | {"capabilities": make_capabilities(IBEX_INSTRUCTIONS).model_dump(mode="json")}
    responses = iter([Response(200, json=details), _cloud_job_response()])

    def handler(request: Request) -> Response:
        requests.append(request)
        return next(responses)

    circuit = QuantumCircuit(2)
    circuit.rxx(pi / 4, 0, 1)
    circuit.measure_all()
    with Client(base_url="https://example.test", transport=MockTransport(handler)) as client:
        workspace = _workspace_provider(client)

        backend = workspace.get_backend("resource")
        backend.run(circuit)

    payload = json.loads(requests[1].content)
    assert payload["payload"]["circuits"][0]["quantum_circuit"] == [
        {"operation": "RXX", "theta": 0.25, "qubits": [0, 1]},
        {"operation": "MEASURE"},
    ]


def test_cloud_discovery_rejects_malformed_api_capabilities() -> None:
    """Malformed API capabilities should raise a validation error."""
    details = _cloud_resource_payload() | {"capabilities": {}}
    transport = MockTransport(lambda _: Response(200, json=details))
    with Client(base_url="https://example.test", transport=transport) as client:
        workspace = _workspace_provider(client)

        with pytest.raises(ValidationError, match=r"capabilities\.instructions"):
            workspace.get_backend("resource")


@pytest.mark.parametrize("payload", [[], "invalid resource details"])
def test_cloud_discovery_rejects_api_payloads_that_are_not_objects(payload: object) -> None:
    """Cloud discovery should reject malformed API resource payloads."""
    transport = MockTransport(lambda _: Response(200, json=payload))
    with Client(base_url="https://example.test", transport=transport) as client:
        workspace = _workspace_provider(client)

        with pytest.raises(ValidationError, match="ResourceDetails"):
            workspace.get_backend("resource")


def _workspace_provider(client: Client) -> WorkspaceProvider:
    """Build a workspace with the injected API transport."""
    return WorkspaceProvider(
        APIWorkspace.model_validate(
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


def _cloud_resource_payload() -> dict[str, object]:
    """Build API resource details without capabilities."""
    return {
        "id": "resource",
        "name": "resource",
        "type": "device",
        "status": "online",
        "available_qubits": 4,
        "status_updated_at": "2026-03-27T00:00:00Z",
    }


def _cloud_job_response() -> Response:
    """Build a successful cloud submission response."""
    return Response(200, json={"job": {"job_id": str(_JOB_ID), "resource_id": "resource", "workspace_id": "workspace"}})
