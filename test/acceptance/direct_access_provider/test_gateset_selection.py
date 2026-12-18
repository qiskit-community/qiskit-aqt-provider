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

import pytest
from qiskit import QuantumCircuit, transpile

from qiskit_aqt_provider.aqt_provider import AQTProvider
from qiskit_aqt_provider.gateset import GateSet
from test.acceptance.conftest import DummyDirectAccessServer
from test.circuit_fixtures import IBEX_INSTRUCTIONS, LYNX_INSTRUCTIONS, LYNX_PAYLOAD, make_lynx_circuit
from test.helpers import assert_circuits_equivalent


@pytest.mark.parametrize(
    ("operations", "expected_gateset", "expected_target", "expected_plugin"),
    [
        (sorted(IBEX_INSTRUCTIONS), GateSet.IBEX, {"rz", "r", "rxx", "measure"}, "aqt"),
        (sorted(LYNX_INSTRUCTIONS), GateSet.LYNX, {"rz", "rx", "rzz", "measure"}, "aqt-lynx"),
        (None, GateSet.IBEX, {"rz", "r", "rxx", "measure"}, "aqt"),
    ],
    ids=["ibex", "lynx", "missing endpoint"],
)
def test_selects_target_and_plugin_from_supported_operations(
    direct_access_api: DummyDirectAccessServer,
    *,
    operations: list[str] | None,
    expected_gateset: GateSet,
    expected_target: set[str],
    expected_plugin: str,
) -> None:
    """Direct access should select its gateset, target and plugin, defaulting to Ibex for a missing endpoint."""
    direct_access_api.configure_direct_access(operations=operations, num_ions=3)

    with AQTProvider() as provider:
        resource = provider.direct_access().get_resource(direct_access_api.base_url)

    assert resource.gateset is expected_gateset
    assert resource.target.operation_names == expected_target
    assert resource.target.num_qubits == 3
    assert resource.get_scheduling_stage_plugin() == expected_plugin


@pytest.mark.parametrize(
    ("operations", "expected_operations", "expected_entangler"),
    [
        (sorted(IBEX_INSTRUCTIONS), IBEX_INSTRUCTIONS, "rxx"),
        (sorted(LYNX_INSTRUCTIONS), LYNX_INSTRUCTIONS, "rzz"),
        (None, IBEX_INSTRUCTIONS, "rxx"),
    ],
    ids=["ibex", "lynx", "missing endpoint"],
)
def test_transpiles_and_submits_with_the_selected_gateset(
    direct_access_api: DummyDirectAccessServer,
    *,
    operations: list[str] | None,
    expected_operations: set[str],
    expected_entangler: str,
) -> None:
    """Transpilation should preserve the unitary and submission should use the selected gateset's converter."""
    direct_access_api.configure_direct_access(operations=operations, num_ions=2)
    circuit = QuantumCircuit(2)
    circuit.h(0)
    circuit.cx(0, 1)
    circuit.measure_all()

    with AQTProvider() as provider:
        resource = provider.direct_access().get_resource(direct_access_api.base_url)
        compiled = transpile(circuit, backend=resource, optimization_level=1)
        resource.run(compiled, shots=7)

    assert expected_entangler in compiled.count_ops()
    assert_circuits_equivalent(
        circuit.remove_final_measurements(inplace=False), compiled.remove_final_measurements(inplace=False)
    )
    submissions = [
        request["body"] for request in direct_access_api.get_recorded_requests() if request["method"] == "PUT"
    ]
    assert len(submissions) == 1
    assert submissions[0]["repetitions"] == 7
    assert {operation["operation"] for operation in submissions[0]["quantum_circuit"]} <= expected_operations


def test_submits_all_lynx_operations_in_a_single_circuit(direct_access_api: DummyDirectAccessServer) -> None:
    """Single-circuit submission should preserve Lynx angles, qubit indices and barriers."""
    direct_access_api.configure_direct_access(operations=sorted(LYNX_INSTRUCTIONS), num_ions=3)
    circuit = make_lynx_circuit()

    with AQTProvider() as provider:
        resource = provider.direct_access().get_resource(direct_access_api.base_url)
        resource.run(circuit)

    submissions = [
        request["body"] for request in direct_access_api.get_recorded_requests() if request["method"] == "PUT"
    ]
    assert len(submissions) == 1
    assert submissions[0]["quantum_circuit"] == LYNX_PAYLOAD


def test_submits_all_lynx_operations_in_a_batch(direct_access_api: DummyDirectAccessServer) -> None:
    """Every circuit in a batch should use the Lynx converter when the results are requested."""
    direct_access_api.configure_direct_access(
        operations=sorted(LYNX_INSTRUCTIONS),
        num_ions=3,
        queued_results=[{"status": "finished", "result": [[0, 0, 0]]}] * 2,
    )
    circuit = make_lynx_circuit()

    with AQTProvider() as provider:
        resource = provider.direct_access().get_resource(direct_access_api.base_url)
        job = resource.run([circuit, circuit], shots=7)
        job.result()

    submissions = [
        request["body"] for request in direct_access_api.get_recorded_requests() if request["method"] == "PUT"
    ]
    assert len(submissions) == 2
    assert [payload["quantum_circuit"] for payload in submissions] == [LYNX_PAYLOAD, LYNX_PAYLOAD]
    assert [payload["repetitions"] for payload in submissions] == [7, 7]


def test_rejects_an_empty_operations_list(direct_access_api: DummyDirectAccessServer) -> None:
    """An empty operations list should fail gateset resolution instead of defaulting to Ibex."""
    direct_access_api.configure_direct_access(operations=[])

    with AQTProvider() as provider:
        with pytest.raises(ValueError, match="Unsupported resource instruction set"):
            provider.direct_access().get_resource(direct_access_api.base_url)
