import math
from dataclasses import dataclass
from enum import Enum, auto
from math import pi
from typing import Final

import numpy as np
from qiskit import QuantumCircuit
from qiskit.circuit import Clbit, ControlFlowOp, Gate, Instruction, ParameterExpression, Qubit
from qiskit.circuit.library import GlobalPhaseGate, RGate, RXGate, RXXGate, RZGate, RZZGate
from qiskit.circuit.tools import pi_check
from qiskit.dagcircuit import DAGCircuit, DAGOpNode
from qiskit.transpiler.basepasses import AnalysisPass, TransformationPass
from qiskit.transpiler.exceptions import TranspilerError
from qiskit.transpiler.passmanager import circuit_to_dag, dag_to_circuit

from qiskit_aqt_provider.utils import map_exceptions


class ValidateCircuitWidth(AnalysisPass):
    """Reject circuits that exceed the number of qubits supported by the target."""

    def __init__(self, max_qubits: int) -> None:
        super().__init__()
        self._max_qubits = max_qubits

    def run(self, dag: DAGCircuit) -> None:
        """Validate the circuit width."""
        if dag.num_qubits() > self._max_qubits:
            raise TranspilerError(
                f"Circuit has {dag.num_qubits()} qubits, but the target supports at most {self._max_qubits}."
            )


class _MeasurementAction(Enum):
    COPY = auto()
    SKIP = auto()
    RECORD_AND_COPY = auto()


class EnsureSingleFinalMeasurement(TransformationPass):
    """Ensure at most one measurement per qubit, only at the end of the circuit."""

    @staticmethod
    def _copy_empty_dag(dag: DAGCircuit) -> tuple[DAGCircuit, dict[Qubit, Qubit], dict[Clbit, Clbit]]:
        """Copy the DAG structure without its operations."""
        new_dag = DAGCircuit()
        new_dag.name = dag.name
        new_dag.metadata = dag.metadata.copy() if dag.metadata else {}
        new_dag.global_phase = dag.global_phase

        for qreg in dag.qregs.values():
            new_dag.add_qreg(qreg)
        for creg in dag.cregs.values():
            new_dag.add_creg(creg)

        # Some circuits include anonymous bits not attached to any register.
        # Preserve them so all operation arguments are representable in the rebuilt DAG.
        for qbit in dag.qubits:
            if qbit not in new_dag.qubits:
                new_dag.add_qubits([qbit])
        for cbit in dag.clbits:
            if cbit not in new_dag.clbits:
                new_dag.add_clbits([cbit])

        return (
            new_dag,
            dict(zip(dag.qubits, new_dag.qubits, strict=True)),
            dict(zip(dag.clbits, new_dag.clbits, strict=True)),
        )

    @staticmethod
    def _apply_mapped_op(
        dag: DAGCircuit,
        node: DAGOpNode,
        qbit_map: dict[Qubit, Qubit],
        cbit_map: dict[Clbit, Clbit],
    ) -> None:
        """Apply a source operation to a rebuilt DAG using the rebuilt DAG's bits."""
        dag.apply_operation_back(
            node.op,
            [qbit_map[qarg] for qarg in node.qargs],
            [cbit_map[carg] for carg in node.cargs],
        )

    @staticmethod
    def _final_measurement_action(
        node: DAGOpNode,
        *,
        seen_measure: bool,
        measured_qubits: set[Qubit],
    ) -> _MeasurementAction:
        """Choose how the final-measurement pass should process a node."""
        op_name = node.op.name

        if op_name == "measure":
            return _MeasurementAction.SKIP if node.qargs[0] in measured_qubits else _MeasurementAction.RECORD_AND_COPY

        if op_name == "barrier":
            return _MeasurementAction.SKIP if seen_measure else _MeasurementAction.COPY

        if seen_measure:
            raise TranspilerError(
                "Measurement must only occur at the end of the circuit (found non-measure operation after measurement)."
            )

        return _MeasurementAction.COPY

    @map_exceptions(TranspilerError)
    def run(self, dag: DAGCircuit) -> DAGCircuit:
        """Ensures exactly one measurement at the end of the circuit.

        Some algorithms introduce measurements. If they are at the end of the circuit, they can be
        safely replaced by a single measure all operation. This pass ensures that there is exactly
        one measurement at the end of the circuit, and raises a TranspilerError if it finds a
        mid-circuit measurement.
        """
        ops = list(dag.topological_op_nodes())

        if not ops:
            return dag

        seen_measure = False
        measured_qubits: set[Qubit] = set()
        new_dag, qbit_map, cbit_map = self._copy_empty_dag(dag)

        for node in ops:
            action = self._final_measurement_action(node, seen_measure=seen_measure, measured_qubits=measured_qubits)

            if action is _MeasurementAction.SKIP:
                continue
            if action is _MeasurementAction.RECORD_AND_COPY:
                measured_qubits.add(node.qargs[0])
                seen_measure = True

            self._apply_mapped_op(new_dag, node, qbit_map, cbit_map)

        return new_dag


def _rewrite_rx_as_r(theta: float) -> Instruction:
    """Instruction equivalent to Rx(θ) as R(θ, φ) with θ ∈ [0, π] and φ ∈ [0, 2π]."""
    theta = math.atan2(math.sin(theta), math.cos(theta))
    phi = math.pi if theta < 0.0 else 0.0
    return RGate(abs(theta), phi)


class RewriteRxAsR(TransformationPass):
    """Rewrite Rx(θ) and R(θ, φ) as R(θ, φ) with θ ∈ [0, π] and φ ∈ [0, 2π].

    Since the pass needs to determine if the relevant angles are in range,
    target circuits must have all these angles bound when applying the pass.
    """

    @map_exceptions(TranspilerError)
    def run(self, dag: DAGCircuit) -> DAGCircuit:
        """Apply the transformation pass."""
        for node in dag.gate_nodes():
            if node.name == "rx":
                (theta,) = node.op.params
                dag.substitute_node(node, _rewrite_rx_as_r(float(theta)))
        return dag


@dataclass(frozen=True)
class CircuitInstruction:
    """Substitute for `qiskit.circuit.CircuitInstruction`.

    Contrary to its Qiskit counterpart, this type allows
    passing the qubits as integers.
    """

    gate: Gate
    qubits: tuple[int, ...]


def _rxx_positive_angle(theta: float) -> list[CircuitInstruction]:
    """List of instructions equivalent to RXX(θ) with θ >= 0."""
    rxx = CircuitInstruction(RXXGate(abs(theta)), qubits=(0, 1))

    if theta >= 0:
        return [rxx]

    return [
        CircuitInstruction(RZGate(math.pi), (0,)),
        rxx,
        CircuitInstruction(RZGate(math.pi), (0,)),
    ]


class WrapRxxAngles(TransformationPass):
    """Wrap Rxx angles to [0, π/2]."""

    SUBSTITUTE_GATE_NAME: Final = "Rxx-wrapped"

    @map_exceptions(TranspilerError)
    def run(self, dag: DAGCircuit) -> DAGCircuit:
        """Apply the transformation pass."""
        for node in dag.gate_nodes():
            if node.name == "rxx":
                (theta,) = node.op.params

                if 0 <= float(theta) <= math.pi / 2:
                    continue

                rxx = _wrap_rxx_angle(float(theta))
                dag.substitute_node(node, rxx)

        return dag


def _emit_rxx_instruction(theta: float, instructions: list[CircuitInstruction]) -> Instruction:
    """Collect the passed instructions into a single one labeled 'Rxx(θ)'."""
    qc = QuantumCircuit(2, name=f"{WrapRxxAngles.SUBSTITUTE_GATE_NAME}({pi_check(theta)})")
    for instruction in instructions:
        qc.append(instruction.gate, instruction.qubits)

    return qc.to_instruction()


def _wrap_rxx_angle(theta: float) -> Instruction:
    """Instruction equivalent to RXX(θ) with θ ∈ [0, π/2]."""
    # fast path if -π/2 <= θ <= π/2
    if abs(theta) <= math.pi / 2:
        operations = _rxx_positive_angle(theta)
        return _emit_rxx_instruction(theta, operations)

    # exploit 2-pi periodicity of Rxx
    theta %= 2 * math.pi

    if abs(theta) <= math.pi / 2:
        operations = _rxx_positive_angle(theta)
    elif abs(theta) <= 3 * math.pi / 2:
        corrected_angle = theta - np.sign(theta) * math.pi
        operations = [
            CircuitInstruction(RXGate(math.pi), (0,)),
            CircuitInstruction(RXGate(math.pi), (1,)),
        ]
        operations.extend(_rxx_positive_angle(corrected_angle))
    else:
        corrected_angle = theta - np.sign(theta) * 2 * math.pi
        operations = _rxx_positive_angle(corrected_angle)

    return _emit_rxx_instruction(theta, operations)


class FoldRzzAngleMinus(TransformationPass):
    """Fold Rzz gate angle into calibrated range of 0-pi/2 with local gate tweaks.

    In the IBM Quantum ISA, the instruction Rzz(theta) has
    valid "theta" value of [0, pi/2] and any instruction outside
    this range becomes a non-ISA operation for the quantum backend.
    The transpiler pass discovers such non-ISA Rzz gates
    and folds the gate angle into the calibrated range
    with addition of single qubit gates while preserving
    logical equivalency of the input quantum circuit.
    Added local gates might be efficiently merged into
    neighboring single qubit gates by the following single qubit
    optimization passes.

    This pass allows the Qiskit users to naively use the Rzz gates
    with angle of arbitrary real numbers.

    .. note::
        This pass doesn't transform the circuit when the
        Rzz gate angle is an unbound parameter.
        In this case, the user must assign a gate angle before
        transpilation, or be responsible for choosing parameters
        from the calibrated range of [0, pi/2].
    """

    def run(self, dag: DAGCircuit) -> DAGCircuit:
        """Fold Rzz angles into the calibrated range."""
        self._run_inner(dag)
        return dag

    def _run_inner(self, dag: DAGCircuit) -> bool:
        """Mutate the input dag to fix non-ISA Rzz angles. Return true if the dag was modified."""
        modified = False
        for node in dag.op_nodes():
            if isinstance(node.op, ControlFlowOp):
                modified_blocks = False
                new_blocks = []
                for block in node.op.blocks:
                    block_dag = circuit_to_dag(block)
                    if self._run_inner(block_dag):
                        # Store circuit with Rzz modification
                        new_blocks.append(dag_to_circuit(block_dag))
                        modified_blocks = True
                    else:
                        # Keep original circuit to save memory
                        new_blocks.append(block)
                if modified_blocks:
                    dag.substitute_node(
                        node,
                        node.op.replace_blocks(new_blocks),
                        inplace=True,
                    )
                    modified = True
                continue

            if not isinstance(node.op, RZZGate):
                continue

            angle = node.op.params[0]
            if isinstance(angle, ParameterExpression) or -pi / 2 <= angle <= 0:
                # Angle is an unbound parameter or a calibrated value.
                continue

            # Modify circuit around Rzz gate to address non-ISA angles.
            modified = True
            dag.substitute_node_with_dag(node, self._fold_rzz(node))
        return modified

    def _fold_rzz(self, node: DAGOpNode) -> DAGCircuit:
        """Build an equivalent replacement with a calibrated Rzz angle."""
        wrap_angle = np.angle(np.exp(1j * node.op.params[0]))
        if -pi / 2 <= wrap_angle <= 0:
            return self._quad1(wrap_angle, node.qargs)
        if -pi < wrap_angle <= -pi / 2:
            return self._quad2(wrap_angle, node.qargs)
        if pi / 2 <= wrap_angle <= pi:
            return self._quad3(wrap_angle, node.qargs)
        if 0 < wrap_angle < pi / 2:
            return self._quad4(wrap_angle, node.qargs)
        raise RuntimeError("Unreachable.")

    @staticmethod
    def _quad1(angle: float, qubits: tuple[Qubit, ...]) -> DAGCircuit:
        """Handle angle between [-pi/2,0].

        Circuit is not transformed - the Rzz gate is calibrated for the angle.

        Returns:
            A new dag with the same Rzz gate.
        """
        new_dag = DAGCircuit()
        new_dag.add_qubits(qubits=qubits)
        new_dag.apply_operation_back(
            RZZGate(angle),
            qargs=qubits,
            check=False,
        )
        return new_dag

    @staticmethod
    def _quad2(angle: float, qubits: tuple[Qubit, ...]) -> DAGCircuit:
        """Handle angle between (-pi, -pi/2].

        Circuit is transformed into the following form:

                 ┌───────┐┌───┐            ┌───┐
            q_0: ┤ Rz(π) ├┤ X ├─■──────────┤ X ├
                 ├───────┤└───┘ │ZZ(-π- θ) └───┘
            q_1: ┤ Rz(π) ├──────■───────────────
                 └───────┘

        Returns:
            New dag to replace Rzz gate.
        """
        new_dag = DAGCircuit()
        new_dag.add_qubits(qubits=qubits)
        new_dag.apply_operation_back(GlobalPhaseGate(pi / 2))
        new_dag.apply_operation_back(
            RZGate(pi),
            qargs=(qubits[0],),
            cargs=(),
            check=False,
        )
        new_dag.apply_operation_back(
            RZGate(pi),
            qargs=(qubits[1],),
            check=False,
        )
        if not np.isclose(new_angle := (-pi - angle), 0.0):
            new_dag.apply_operation_back(
                RXGate(pi),
                qargs=(qubits[0],),
                check=False,
            )
            new_dag.apply_operation_back(
                RZZGate(new_angle),
                qargs=qubits,
                check=False,
            )
            new_dag.apply_operation_back(
                RXGate(pi),
                qargs=(qubits[0],),
                check=False,
            )
        return new_dag

    @staticmethod
    def _quad3(angle: float, qubits: tuple[Qubit, ...]) -> DAGCircuit:
        """Handle angle between [pi/2, pi].

        Circuit is transformed into following form:

                ┌───────┐
            q_0: ┤ Rz(π) ├─■───────────────
                ├───────┤ │ZZ(-π + θ)
            q_1: ┤ Rz(π) ├─■───────────────
                └───────┘

        Returns:
            New dag to replace Rzz gate.
        """
        new_dag = DAGCircuit()
        new_dag.add_qubits(qubits=qubits)
        new_dag.apply_operation_back(GlobalPhaseGate(pi / 2))
        new_dag.apply_operation_back(
            RZGate(pi),
            qargs=(qubits[0],),
            check=False,
        )
        new_dag.apply_operation_back(
            RZGate(pi),
            qargs=(qubits[1],),
            check=False,
        )
        if not np.isclose(new_angle := (-pi + angle), 0.0):
            new_dag.apply_operation_back(
                RZZGate(new_angle),
                qargs=qubits,
                check=False,
            )
        return new_dag

    @staticmethod
    def _quad4(angle: float, qubits: tuple[Qubit, ...]) -> DAGCircuit:
        """Handle angle between (0, +pi/2).

        Circuit is transformed into following form:

                 ┌───┐             ┌───┐
            q_0: ┤ X ├─■───────────┤ X ├
                 └───┘ │ZZ(-θ)     └───┘
            q_1: ──────■────────────────

        Returns:
            New dag to replace Rzz gate.
        """
        new_dag = DAGCircuit()
        new_dag.add_qubits(qubits=qubits)
        new_dag.apply_operation_back(GlobalPhaseGate(-pi))
        new_dag.apply_operation_back(
            RXGate(pi),
            qargs=(qubits[0],),
            check=False,
        )
        new_dag.apply_operation_back(
            RZZGate(-angle),
            qargs=qubits,
            check=False,
        )
        new_dag.apply_operation_back(
            RXGate(pi),
            qargs=(qubits[0],),
            check=False,
        )
        return new_dag
