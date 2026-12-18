# This code is part of Qiskit.
#
# (C) Copyright Alpine Quantum Technologies GmbH 2026
#
# This code is licensed under the Apache License, Version 2.0. You may
# obtain a copy of this license in the LICENSE.txt file in the root directory
# of this source tree or at http://www.apache.org/licenses/LICENSE-2.0.

import pytest
from aqt_connector import ArnicaApp
from aqt_connector.models.arnica.response_bodies.workspaces import Workspace
from httpx import Client, MockTransport, Response
from qiskit import QuantumCircuit, transpile

from qiskit_aqt_provider._cloud.workspace_provider import WorkspaceProvider
from test.circuit_fixtures import IBEX_INSTRUCTIONS, LYNX_INSTRUCTIONS, make_capabilities
from test.helpers import assert_circuits_equivalent


def test_selects_ibex_plugin_from_api_capabilities() -> None:
    """Cloud resources should select the Ibex scheduling plugin from API capabilities."""
    fields: dict[str, object] = {"capabilities": make_capabilities(IBEX_INSTRUCTIONS).model_dump(mode="json")}
    with Client(base_url="https://example.test", transport=_transport(fields)) as client:
        resource = _workspace(client).get_backend("resource")

        plugin = resource.get_scheduling_stage_plugin()

    assert plugin == "aqt"


def test_selects_lynx_plugin_from_api_capabilities() -> None:
    """Cloud resources should select the Lynx scheduling plugin from API capabilities."""
    fields: dict[str, object] = {"capabilities": make_capabilities(LYNX_INSTRUCTIONS).model_dump(mode="json")}
    with Client(base_url="https://example.test", transport=_transport(fields)) as client:
        resource = _workspace(client).get_backend("resource")

        plugin = resource.get_scheduling_stage_plugin()

    assert plugin == "aqt-lynx"


def test_defaults_to_ibex_plugin_when_api_omits_capabilities() -> None:
    """Cloud resources should select the Ibex plugin using the model's default capabilities."""
    with Client(base_url="https://example.test", transport=_transport({})) as client:
        resource = _workspace(client).get_backend("resource")

        plugin = resource.get_scheduling_stage_plugin()

    assert plugin == "aqt"


def test_transpiles_cloud_circuits_using_the_selected_lynx_plugin() -> None:
    """Qiskit should use the cloud resource's Lynx plugin and preserve the circuit's unitary."""
    fields: dict[str, object] = {"capabilities": make_capabilities(LYNX_INSTRUCTIONS).model_dump(mode="json")}
    circuit = QuantumCircuit(2)
    circuit.h(0)
    circuit.cx(0, 1)
    circuit.measure_all()
    with Client(base_url="https://example.test", transport=_transport(fields)) as client:
        resource = _workspace(client).get_backend("resource")

        result = transpile(circuit, backend=resource, optimization_level=1)

    assert set(result.count_ops()) <= {"rx", "rz", "rzz", "barrier", "measure"}
    assert "rzz" in result.count_ops()
    assert_circuits_equivalent(
        circuit.remove_final_measurements(inplace=False), result.remove_final_measurements(inplace=False)
    )


def test_transpiles_cloud_circuits_using_the_selected_ibex_plugin() -> None:
    """Qiskit should use the cloud resource's Ibex plugin and preserve the circuit's unitary."""
    fields: dict[str, object] = {"capabilities": make_capabilities(IBEX_INSTRUCTIONS).model_dump(mode="json")}
    circuit = QuantumCircuit(2)
    circuit.h(0)
    circuit.cx(0, 1)
    circuit.measure_all()
    with Client(base_url="https://example.test", transport=_transport(fields)) as client:
        resource = _workspace(client).get_backend("resource")

        result = transpile(circuit, backend=resource, optimization_level=1)

    assert set(result.count_ops()) <= {"r", "rz", "rxx", "barrier", "measure"}
    assert "rxx" in result.count_ops()
    assert_circuits_equivalent(
        circuit.remove_final_measurements(inplace=False), result.remove_final_measurements(inplace=False)
    )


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
        "available_qubits": 2,
        "status_updated_at": "2026-03-27T00:00:00Z",
    } | fields
    return MockTransport(lambda _: Response(200, json=payload))


@pytest.mark.parametrize(
    ("fields", "expected_operations"),
    [
        (
            {"capabilities": make_capabilities(IBEX_INSTRUCTIONS).model_dump(mode="json")},
            {"rz", "r", "rxx", "measure"},
        ),
        (
            {"capabilities": make_capabilities(LYNX_INSTRUCTIONS).model_dump(mode="json")},
            {"rz", "rx", "rzz", "measure"},
        ),
        ({}, {"rz", "r", "rxx", "measure"}),
    ],
    ids=["ibex", "lynx", "omitted capabilities"],
)
def test_exposes_target_matching_resource_capabilities(
    fields: dict[str, object], expected_operations: set[str]
) -> None:
    """Cloud resources should expose their gateset's native target and resource qubit count."""
    with Client(base_url="https://example.test", transport=_transport(fields)) as client:
        workspace = _workspace(client)

        resource = workspace.get_backend("resource")

    assert resource.target.operation_names == expected_operations
    assert resource.target.num_qubits == 2
