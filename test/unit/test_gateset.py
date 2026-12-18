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

from qiskit_aqt_provider.gateset import GateSet
from test.circuit_fixtures import IBEX_INSTRUCTIONS, LYNX_INSTRUCTIONS, make_capabilities


@pytest.mark.parametrize(("names", "expected"), [(IBEX_INSTRUCTIONS, GateSet.IBEX), (LYNX_INSTRUCTIONS, GateSet.LYNX)])
def test_resolves_gateset_from_api_capabilities(names: set[str], expected: GateSet) -> None:
    """Gateset resolution should classify either supported API instruction profile."""
    capabilities = make_capabilities(names)

    gateset = GateSet.from_capabilities(capabilities)

    assert gateset is expected


@pytest.mark.parametrize(
    "names", [set(), {"RZ", "MEASURE"}, IBEX_INSTRUCTIONS | LYNX_INSTRUCTIONS, LYNX_INSTRUCTIONS - {"BARRIER"}]
)
def test_rejects_unsupported_capability_profiles(names: set[str]) -> None:
    """Gateset resolution should reject incomplete or mixed instruction profiles."""
    capabilities = make_capabilities(names)

    with pytest.raises(ValueError, match="Unsupported resource instruction set"):
        GateSet.from_capabilities(capabilities)


@pytest.mark.parametrize(
    ("operations", "expected"),
    [
        (sorted(IBEX_INSTRUCTIONS), GateSet.IBEX),
        (sorted(LYNX_INSTRUCTIONS), GateSet.LYNX),
        (["RXX", "R", "RZ", "MEASURE", "R"], GateSet.IBEX),
    ],
)
def test_resolves_gateset_from_operation_names(operations: list[str], expected: GateSet) -> None:
    """Operation names should select the gateset independently of ordering and duplicates."""
    gateset = GateSet.from_operations(operations)

    assert gateset is expected


@pytest.mark.parametrize(
    "operations", [[], ["RZ", "MEASURE"], sorted(IBEX_INSTRUCTIONS | LYNX_INSTRUCTIONS), ["UNKNOWN"]]
)
def test_rejects_unsupported_operation_names(operations: list[str]) -> None:
    """Unsupported, mixed and incomplete operation sets should fail resolution."""
    with pytest.raises(ValueError, match="Unsupported resource instruction set"):
        GateSet.from_operations(operations)
