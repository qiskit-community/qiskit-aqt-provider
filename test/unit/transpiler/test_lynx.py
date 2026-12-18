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

import json
from collections.abc import Sequence

import pytest
import qiskit
from qiskit import QuantumCircuit, qasm3
from qiskit.circuit import Parameter
from qiskit.circuit.library import RXGate, RZGate, RZZGate
from qiskit.circuit.measure import Measure
from qiskit.providers import BackendV2, JobV1
from qiskit.quantum_info import Operator, Statevector
from qiskit.transpiler import Target
from qiskit_experiments.library import QuantumVolume  # type: ignore[import-untyped]
from syrupy.assertion import SnapshotAssertion
from syrupy.extensions.single_file import SingleFileSnapshotExtension, WriteMode
from syrupy.types import PropertyFilter, PropertyMatcher
from typing_extensions import override


class _DummyLynxLikeResource(BackendV2):
    """Minimal Lynx-like backend for transpiler snapshot tests."""

    def get_scheduling_stage_plugin(self) -> str:
        """For usage of the custom scheduling stage plugin in the Qiskit transpiler."""
        return "aqt-lynx"

    @property
    def id(self) -> str:
        """The resource's identifier."""
        return "dummy_lynx_like_resource"

    @property
    def target(self) -> Target:
        """Return a ten-qubit target with the Lynx native gate set."""
        theta = Parameter("θ")
        lam = Parameter("λ")
        target = Target(num_qubits=10)
        target.add_instruction(RZGate(lam))
        target.add_instruction(RXGate(theta))
        target.add_instruction(RZZGate(theta))
        target.add_instruction(Measure())
        return target

    @classmethod
    def _default_options(cls) -> None:
        """Return no default options for this transpilation-only backend."""

    @property
    def max_circuits(self) -> int:
        """Return the maximum number of circuits per job."""
        return 50

    def run(self, circuit: QuantumCircuit | Sequence[QuantumCircuit]) -> JobV1:
        """Reject execution on this transpilation-only backend."""
        raise NotImplementedError


class QiskitQasmJsonExtension(SingleFileSnapshotExtension):
    """Extension for checking qiskit qperator and  state vector equivalence."""

    _write_mode = WriteMode.TEXT
    _file_extension = "json"

    @override
    def serialize(
        self,
        data: QuantumCircuit,
        *,
        exclude: PropertyFilter | None = None,
        include: PropertyFilter | None = None,
        matcher: PropertyMatcher | None = None,
    ) -> str:
        """Serialize the data."""
        return json.dumps({"qasm": qasm3.dumps(data)}, indent=2)

    @override
    def matches(self, *, serialized_data: str, snapshot_data: str) -> bool:
        """Check, if the test data matches the snapshot data."""
        actual_qc = qasm3.loads(json.loads(serialized_data)["qasm"])
        expected_qc = qasm3.loads(json.loads(snapshot_data)["qasm"])

        is_op_equiv = Operator(actual_qc).equiv(Operator(expected_qc))
        is_sv_equiv = Statevector.from_instruction(actual_qc).equiv(Statevector.from_instruction(expected_qc))
        return bool(is_op_equiv and is_sv_equiv)


@pytest.fixture
def qasm_snapshot(snapshot: SnapshotAssertion) -> SnapshotAssertion:
    """Fixture fr a qasm snapshot."""
    return snapshot.use_extension(QiskitQasmJsonExtension)


def test_qv_snapshot(qasm_snapshot: SnapshotAssertion) -> None:
    """Make sure, that the transpiled circuits of a quantum volume experiment
    stay constant.
    """
    QUBIT_LIST = [0, 1, 2, 3, 4, 5, 6]

    NUM_TRIALS = 10
    SEED = 1011

    circuits = QuantumVolume(QUBIT_LIST, trials=NUM_TRIALS, seed=SEED).circuits()
    backend = _DummyLynxLikeResource()

    for circuit in circuits:
        _circuit = qiskit.transpile(circuit, backend)
        _circuit.remove_final_measurements()
        assert qasm_snapshot == _circuit
