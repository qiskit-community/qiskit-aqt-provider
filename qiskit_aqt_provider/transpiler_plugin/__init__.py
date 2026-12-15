from qiskit import generate_preset_pass_manager
from qiskit.transpiler.passes import Decompose, Optimize1qGatesDecomposition
from qiskit.transpiler.passmanager import PassManager, Task
from qiskit.transpiler.passmanager_config import PassManagerConfig
from qiskit.transpiler.preset_passmanagers.plugin import PassManagerStagePlugin

from qiskit_aqt_provider.transpiler_plugin.passes import EnsureSingleFinalMeasurement as EnsureSingleFinalMeasurement
from qiskit_aqt_provider.transpiler_plugin.passes import FoldRzzAngleMinus as FoldRzzAngleMinus
from qiskit_aqt_provider.transpiler_plugin.passes import RewriteRxAsR as RewriteRxAsR
from qiskit_aqt_provider.transpiler_plugin.passes import ValidateCircuitWidth as ValidateCircuitWidth
from qiskit_aqt_provider.transpiler_plugin.passes import WrapRxxAngles as WrapRxxAngles


class AQTSchedulingPlugin(PassManagerStagePlugin):
    """Scheduling stage plugin for the :mod:`qiskit.transpiler`.

    Register the following passes to conclude transpilation, irrespective of the optimization level:
    1. :class:`WrapRxxAngles` pass to wrap Rxx angles to [0, π/2].
    2. Pass for the wrapped RXX gates decomposition.
    3. Single-qubit gates decomposition. It uses a RR decomposition, which emits code that requires
    two pulses per single-qubit gates run. Since Z gates are virtual, a ZXZ decomposition is
    better, because it only requires a single pulse.
    4. :class:`RewriteRxAsR` pass to rewrite RX → R, also wrapping the angles to match the API
    constraints.
    5. Remove redundant final measurements and raise error for mid-circuit measurements.

    Note: This plugin was originally created for Qiskit 1. Qiskit 2 introduces a transpiler pass
    :class:`WrapAngles <qiskit.transpiler.passes.WrapAngles>` for
    wrapping angles and it may be possible to find a better solution based on it.
    """

    def pass_manager(
        self,
        pass_manager_config: PassManagerConfig,
        optimization_level: int | None = None,  # noqa: ARG002
    ) -> PassManager:
        """Pass manager for the scheduling phase."""
        passes: list[Task] = []
        if pass_manager_config.target is not None and pass_manager_config.target.num_qubits is not None:
            passes.append(ValidateCircuitWidth(pass_manager_config.target.num_qubits))
        passes.extend(
            [
                WrapRxxAngles(),
                Decompose([f"{WrapRxxAngles.SUBSTITUTE_GATE_NAME}*"]),
                Optimize1qGatesDecomposition(basis=["rx", "rz"]),
                RewriteRxAsR(),
                EnsureSingleFinalMeasurement(),
            ]
        )
        return PassManager(passes)


class AQTSchedulingPluginLynx(PassManagerStagePlugin):
    """Scheduling stage plugin for the :mod:`qiskit.transpiler`.

    Register the following passes to conclude transpilation, irrespective of the optimization level:
    1. :class:`WrapRxxAngles` pass to wrap Rxx angles to [0, π/2].
    2. Pass for the wrapped RXX gates decomposition.
    3. Single-qubit gates decomposition. It uses a RR decomposition, which emits code that requires
    two pulses per single-qubit gates run. Since Z gates are virtual, a ZXZ decomposition is
    better, because it only requires a single pulse.
    4. :class:`RewriteRxAsR` pass to rewrite RX → R, also wrapping the angles to match the API
    constraints.
    5. Remove redundant final measurements and raise error for mid-circuit measurements.

    Note: This plugin was originally created for Qiskit 1. Qiskit 2 introduces a transpiler pass
    :class:`WrapAngles <qiskit.transpiler.passes.WrapAngles>` for
    wrapping angles and it may be possible to find a better solution based on it.
    """

    def pass_manager(
        self,
        pass_manager_config: PassManagerConfig,
        optimization_level: int | None = None,  # noqa: ARG002
    ) -> PassManager:
        """Pass manager for the scheduling phase."""
        target_basis = ["rx", "rz", "rzz"]
        staged_pm_ol_3 = generate_preset_pass_manager(
            optimization_level=3,
            basis_gates=target_basis,
            translation_method="translator",
        )
        staged_pm_ol_1 = generate_preset_pass_manager(
            optimization_level=1,
            basis_gates=target_basis,
            translation_method="translator",
        )
        passes: list[Task] = []

        if pass_manager_config.target is not None and pass_manager_config.target.num_qubits is not None:
            passes.append(ValidateCircuitWidth(pass_manager_config.target.num_qubits))
        for stage_name in staged_pm_ol_3.expanded_stages:
            stage = getattr(staged_pm_ol_3, stage_name)
            if stage is not None:
                passes.extend(stage.to_flow_controller().tasks)
        passes.append(FoldRzzAngleMinus())
        for stage_name in staged_pm_ol_1.expanded_stages:
            stage = getattr(staged_pm_ol_1, stage_name)
            if stage is not None:
                passes.extend(stage.to_flow_controller().tasks)
        passes.append(EnsureSingleFinalMeasurement())

        return PassManager(passes)


class TranspilerMixin:
    """Mixin class to connect the custom transpiler plugin to the AQT backends.

     Qiskit allows to connect
    [custom transpiler passes](https://quantum.cloud.ibm.com/docs/en/api/qiskit/providers#custom-transpiler-passes)
    to backends via transpiler plugins. This is possible for the scheduling stage through the
    method `get_scheduling_stage_plugin`. This is used to connect the appropriate transpiler plugin
    to AQT backends.
    """

    def get_scheduling_stage_plugin(self) -> str:
        """For usage of the custom scheduling stage plugin in the Qiskit transpiler."""
        return "aqt"
