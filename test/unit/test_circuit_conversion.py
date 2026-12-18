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

from collections.abc import Callable
from math import pi

import pytest
from aqt_connector.models.circuits import Circuit
from pydantic import ValidationError
from qiskit import QuantumCircuit
from qiskit.circuit import Gate
from qiskit.circuit.library import RGate, RXGate, RXXGate, RZZGate

from qiskit_aqt_provider._transformers import (
    circuit_transformer_for,
    circuits_to_aqt_job,
    qiskit_to_aqt_circuit,
    qiskit_to_lynx_circuit,
)
from qiskit_aqt_provider.gateset import GateSet
from test.circuit_fixtures import (
    LYNX_PAYLOAD,
    make_lynx_circuit,
)


def test_lynx_conversion_preserves_operations_and_promotes_subset_barriers() -> None:
    """Lynx conversion should normalize angles, map register indices, and preserve operation order."""
    circuit = make_lynx_circuit()

    payload = qiskit_to_lynx_circuit(circuit)

    assert payload.model_dump(mode="json") == LYNX_PAYLOAD


def test_ibex_conversion_preserves_existing_payload() -> None:
    """Ibex conversion should normalize angles, drop barriers, and consolidate measurements."""
    circuit = QuantumCircuit(2)
    circuit.rz(-pi / 4, 1)
    circuit.r(pi / 2, pi / 4, 0)
    circuit.barrier(1)
    circuit.rxx(pi / 4, 1, 0)
    circuit.measure_all()

    payload = qiskit_to_aqt_circuit(circuit)

    assert payload.model_dump(mode="json") == [
        {"operation": "RZ", "phi": -0.25, "qubit": 1},
        {"operation": "R", "theta": 0.5, "phi": 0.25, "qubit": 0},
        {"operation": "RXX", "theta": 0.25, "qubits": [1, 0]},
        {"operation": "MEASURE"},
    ]


@pytest.mark.parametrize("gate", [RXGate(-pi), RXGate(pi), RZZGate(-pi / 2), RZZGate(pi / 2)])
def test_lynx_conversion_accepts_angle_boundaries(gate: Gate) -> None:
    """Lynx conversion should accept both signed endpoints of each gate's angle range."""
    circuit = QuantumCircuit(2)
    circuit.append(gate, range(gate.num_qubits))
    circuit.measure_all()

    payload = qiskit_to_lynx_circuit(circuit)

    assert payload.root[0].root.model_dump()["theta"] == float(gate.params[0]) / pi


@pytest.mark.parametrize("gate", [RXGate(-1.01 * pi), RXGate(1.01 * pi), RZZGate(-0.51 * pi), RZZGate(0.51 * pi)])
def test_lynx_conversion_rejects_angles_outside_connector_bounds(gate: Gate) -> None:
    """Lynx conversion should retain connector validation of signed angle bounds."""
    circuit = QuantumCircuit(2)
    circuit.append(gate, range(gate.num_qubits))
    circuit.measure_all()

    with pytest.raises(ValidationError, match="theta"):
        qiskit_to_lynx_circuit(circuit)


@pytest.mark.parametrize("converter", [qiskit_to_aqt_circuit, qiskit_to_lynx_circuit])
def test_conversion_requires_measurements(converter: Callable[[QuantumCircuit], Circuit]) -> None:
    """Each converter should reject circuits with no measurement."""
    circuit = QuantumCircuit(1)
    circuit.rz(pi, 0)

    with pytest.raises(ValueError, match="at least one measurement"):
        converter(circuit)


@pytest.mark.parametrize("converter", [qiskit_to_aqt_circuit, qiskit_to_lynx_circuit])
def test_conversion_rejects_gates_after_measurement(converter: Callable[[QuantumCircuit], Circuit]) -> None:
    """Each converter should reject gates after measurements begin."""
    circuit = QuantumCircuit(1, 1)
    circuit.measure(0, 0)
    circuit.rz(pi, 0)

    with pytest.raises(ValueError, match="only be located at the end"):
        converter(circuit)


@pytest.mark.parametrize("converter", [qiskit_to_aqt_circuit, qiskit_to_lynx_circuit])
def test_conversion_rejects_barriers_after_measurement(converter: Callable[[QuantumCircuit], Circuit]) -> None:
    """Each converter should reject barriers after measurements begin."""
    circuit = QuantumCircuit(1, 1)
    circuit.measure(0, 0)
    circuit.barrier()

    with pytest.raises(ValueError, match="only be located at the end"):
        converter(circuit)


@pytest.mark.parametrize("converter", [qiskit_to_aqt_circuit, qiskit_to_lynx_circuit])
def test_conversion_rejects_unknown_gates(converter: Callable[[QuantumCircuit], Circuit]) -> None:
    """Each converter should report an unsupported instruction and its basis."""
    circuit = QuantumCircuit(1)
    circuit.h(0)
    circuit.measure_all()

    with pytest.raises(ValueError, match="Operation 'h' not in basis gate set"):
        converter(circuit)


@pytest.mark.parametrize("gate", [RGate(pi / 2, 0), RXXGate(pi / 4)])
def test_lynx_conversion_rejects_ibex_gates(gate: Gate) -> None:
    """Lynx conversion should reject Ibex R and RXX gates."""
    circuit = QuantumCircuit(2)
    circuit.append(gate, range(gate.num_qubits))
    circuit.measure_all()

    with pytest.raises(ValueError, match=r"not in basis gate set: \{rz, rx, rzz, barrier\}"):
        qiskit_to_lynx_circuit(circuit)


@pytest.mark.parametrize("gate", [RXGate(pi / 2), RZZGate(pi / 4)])
def test_ibex_conversion_rejects_lynx_gates(gate: Gate) -> None:
    """Ibex conversion should reject Lynx RX and RZZ gates."""
    circuit = QuantumCircuit(2)
    circuit.append(gate, range(gate.num_qubits))
    circuit.measure_all()

    with pytest.raises(ValueError, match=r"not in basis gate set: \{rz, r, rxx\}"):
        qiskit_to_aqt_circuit(circuit)


@pytest.mark.parametrize(
    ("gateset", "expected"), [(GateSet.IBEX, qiskit_to_aqt_circuit), (GateSet.LYNX, qiskit_to_lynx_circuit)]
)
def test_selection_uses_resolved_gateset(gateset: GateSet, expected: Callable[[QuantumCircuit], Circuit]) -> None:
    """Converter selection should use the resolved gateset."""
    converter = circuit_transformer_for(gateset)

    assert converter is expected


def test_job_conversion_uses_injected_converter() -> None:
    """Job conversion should call its injected converter for every input circuit."""
    circuits = [QuantumCircuit(1), QuantumCircuit(2)]
    converted: list[QuantumCircuit] = []

    def converter(circuit: QuantumCircuit) -> Circuit:
        converted.append(circuit)
        return Circuit.model_validate([{"operation": "MEASURE"}])

    request = circuits_to_aqt_job(circuits, 42, converter=converter)

    assert converted == circuits
    assert [circuit.repetitions for circuit in request.payload.circuits] == [42, 42]


@pytest.mark.parametrize("converter", [qiskit_to_aqt_circuit, qiskit_to_lynx_circuit])
def test_conversion_collapses_repeated_final_measurements(converter: Callable[[QuantumCircuit], Circuit]) -> None:
    """Each converter should collapse repeated final measurements to one register measurement."""
    circuit = QuantumCircuit(2, 3)
    circuit.measure(1, 0)
    circuit.measure(0, 1)
    circuit.measure(1, 2)

    payload = converter(circuit)

    assert payload.model_dump(mode="json") == [{"operation": "MEASURE"}]


def test_job_conversion_defaults_to_ibex() -> None:
    """Job conversion should retain Ibex conversion when no converter is supplied."""
    circuit = QuantumCircuit(2)
    circuit.rxx(pi / 4, 0, 1)
    circuit.measure_all()

    request = circuits_to_aqt_job([circuit], 42)

    assert request.payload.circuits[0].quantum_circuit.model_dump(mode="json") == [
        {"operation": "RXX", "theta": 0.25, "qubits": [0, 1]},
        {"operation": "MEASURE"},
    ]
