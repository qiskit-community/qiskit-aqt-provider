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

"""Supported resource gatesets, independent of conversion and transpilation."""

from enum import Enum

from aqt_connector.models.resources import Capabilities


class GateSet(str, Enum):
    """The two supported AQT instruction profiles."""

    IBEX = "ibex"
    LYNX = "lynx"

    @classmethod
    def from_capabilities(cls, capabilities: Capabilities) -> "GateSet":
        """Resolve the gateset advertised by a resource's instruction capabilities."""
        names = {instruction.name for instruction in capabilities.instructions}
        if names == {"RZ", "R", "RXX", "MEASURE"}:
            return cls.IBEX
        if names == {"RZ", "RX", "RZZ", "BARRIER", "MEASURE"}:
            return cls.LYNX
        raise ValueError(f"Unsupported resource instruction set: {', '.join(sorted(names))}")
