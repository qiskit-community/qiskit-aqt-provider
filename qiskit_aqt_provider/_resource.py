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

"""Shared gateset-dependent behavior for cloud and direct-access resources."""

from qiskit.circuit.library import RGate, RXGate, RXXGate, RZGate, RZZGate
from qiskit.circuit.measure import Measure
from qiskit.circuit.parameter import Parameter
from qiskit.transpiler import Target

from qiskit_aqt_provider._transformers import circuit_transformer_for
from qiskit_aqt_provider.gateset import GateSet


class GatesetResourceMixin:
    """Keep target, scheduling plugin and circuit conversion aligned with the resource's gateset."""

    def _configure_gateset(self, gateset: GateSet, *, num_qubits: int) -> None:
        """Configure the native target and circuit converter for a resolved gateset."""
        self._gateset = gateset
        self._circuit_converter = circuit_transformer_for(gateset)
        theta = Parameter("θ")
        phi = Parameter("φ")
        lam = Parameter("λ")

        target = Target(num_qubits=num_qubits)
        target.add_instruction(RZGate(lam))
        if gateset is GateSet.LYNX:
            target.add_instruction(RXGate(theta))
            target.add_instruction(RZZGate(theta))
        else:
            target.add_instruction(RGate(theta, phi))
            target.add_instruction(RXXGate(theta))
        target.add_instruction(Measure())
        self._target = target

    @property
    def gateset(self) -> GateSet:
        """The resolved gateset used for this resource."""
        return self._gateset

    @property
    def target(self) -> Target:
        """The resource's target."""
        return self._target

    def get_scheduling_stage_plugin(self) -> str:
        """Select the scheduling plugin for the resource's resolved gateset."""
        return {
            GateSet.IBEX: "aqt",
            GateSet.LYNX: "aqt-lynx",
        }[self._gateset]
