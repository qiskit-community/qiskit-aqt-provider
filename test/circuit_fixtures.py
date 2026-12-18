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

from math import pi

from aqt_connector.models.resources import Capabilities
from qiskit import QuantumCircuit, QuantumRegister

IBEX_INSTRUCTIONS = {"RZ", "R", "RXX", "MEASURE"}
LYNX_INSTRUCTIONS = {"RZ", "RX", "RZZ", "BARRIER", "MEASURE"}
LYNX_PAYLOAD = [
    {"operation": "RZ", "phi": -0.25, "qubit": 2},
    {"operation": "RX", "theta": -0.5, "qubit": 1},
    {"operation": "BARRIER"},
    {"operation": "RZZ", "theta": -0.25, "qubits": [2, 0]},
    {"operation": "BARRIER"},
    {"operation": "MEASURE"},
]


def make_capabilities(names: set[str]) -> Capabilities:
    """Build instruction capabilities for converter selection."""
    return Capabilities.model_validate(
        {
            "max_qubits": 4,
            "instructions": [
                {
                    "name": name,
                    "qubit_count": "all" if name in {"MEASURE", "BARRIER"} else 2 if name in {"RXX", "RZZ"} else 1,
                    "parameters": [],
                }
                for name in sorted(names)
            ],
        }
    )


def make_lynx_circuit() -> QuantumCircuit:
    """Build a circuit containing every Lynx instruction."""
    first = QuantumRegister(1, "first")
    second = QuantumRegister(2, "second")
    circuit = QuantumCircuit(first, second)
    circuit.rz(-pi / 4, second[1])
    circuit.rx(-pi / 2, second[0])
    circuit.barrier(first[0])
    circuit.rzz(-pi / 4, second[1], first[0])
    circuit.measure_all()
    return circuit
