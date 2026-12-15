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

from collections.abc import Sequence

import pytest
import qiskit
from qiskit import QuantumCircuit, qasm3
from qiskit.circuit import Parameter
from qiskit.circuit.library import RXGate, RZGate, RZZGate
from qiskit.circuit.measure import Measure
from qiskit.providers import BackendV2, JobV1
from qiskit.transpiler import Target
from qiskit_experiments.library import QuantumVolume, StandardRB  # type: ignore[import-untyped]
from syrupy.assertion import SnapshotAssertion
from syrupy.extensions.json import JSONSnapshotExtension
from syrupy.extensions.single_file import SingleFileAmberSnapshotExtension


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


@pytest.fixture
def snapshot_json(snapshot: SnapshotAssertion) -> SnapshotAssertion:
    """Configure snapshots to use the JSON extension."""
    return snapshot.use_extension(JSONSnapshotExtension)


def test_rb_snapshot(snapshot: SnapshotAssertion, snapshot_json: SnapshotAssertion) -> None:
    """Transpiled randomized benchmarking circuits should match the saved snapshots."""
    QUBIT_INDICES = [0, 2]
    LENGTHS = [2, 6, 7, 10, 14, 18, 19, 22, 26, 30, 31]
    SEED = 1011

    circuits = StandardRB(QUBIT_INDICES, LENGTHS, num_samples=1, seed=SEED).circuits()
    circuits_qasm = []
    backend = _DummyLynxLikeResource()

    for circuit in circuits:
        _circuit = qiskit.transpile(circuit, backend)
        snapshot_text = qasm3.dumps(_circuit)
        circuits_qasm.append(snapshot_text)

    assert circuits_qasm == snapshot(extension_class=SingleFileAmberSnapshotExtension)
    assert {"rb": circuits_qasm} == snapshot_json()


def test_qiskit_transpiler_qv_not_opt_snapshot(snapshot: SnapshotAssertion, snapshot_json: SnapshotAssertion) -> None:
    """Transpiled quantum volume circuits should match the saved snapshots."""
    QUBIT_LIST = [0, 1, 2, 3, 4, 5, 6]
    NUM_TRIALS = 10
    SEED = 1011

    circuits = QuantumVolume(QUBIT_LIST, trials=NUM_TRIALS, seed=SEED).circuits()
    circuits_qasm = []
    backend = _DummyLynxLikeResource()

    for circuit in circuits:
        circuit.ensure_physical()
        circuit.remove_final_measurements()
        circuit.measure_all()
        _circuit = qiskit.transpile(circuit, backend)
        snapshot_text = qasm3.dumps(_circuit)
        circuits_qasm.append(snapshot_text)

    assert circuits_qasm == snapshot(extension_class=SingleFileAmberSnapshotExtension)
    assert {"qv_not_opt": circuits_qasm} == snapshot_json()
