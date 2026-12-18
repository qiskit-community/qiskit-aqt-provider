# This code is part of Qiskit.
#
# (C) Copyright Alpine Quantum Technologies GmbH 2023
#
# This code is licensed under the Apache License, Version 2.0. You may
# obtain a copy of this license in the LICENSE.txt file in the root directory
# of this source tree or at [http://www.apache.org/licenses/LICENSE-2.0](http://www.apache.org/licenses/LICENSE-2.0).
#
# Any modifications or derivative works of this code must retain this
# copyright notice, and modified files need to carry a notice indicating
# that they have been altered from the originals.

from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import partial
from uuid import UUID

import pydantic as pdt
from aqt_connector.models.circuits import QuantumCircuit as AQTQuantumCircuit
from qiskit.circuit import QuantumCircuit
from qiskit.providers import BackendV2, JobV1
from typing_extensions import Unpack

from qiskit_aqt_provider._direct.api_client import DirectAccessAPIClient
from qiskit_aqt_provider._direct.composite_job import (
    CompositeDirectAccessJob,
    CompositeDirectAccessJobMetadata,
)
from qiskit_aqt_provider._direct.job import DirectAccessJob, DirectAccessJobMetadata
from qiskit_aqt_provider._resource import GatesetResourceMixin
from qiskit_aqt_provider.exceptions import AQTJobPersistenceError
from qiskit_aqt_provider.gateset import GateSet
from qiskit_aqt_provider.options import ResourceRunOptions
from qiskit_aqt_provider.persistence import JobStore, delete_job, restore_job


@dataclass
class DirectAccessResourceConfig:
    name: str
    number_of_ions: int
    client: DirectAccessAPIClient
    gateset: GateSet = field(default=GateSet.IBEX, kw_only=True)


class DirectAccessOptions(pdt.BaseModel):
    """Options for a direct access resource."""

    shots: pdt.PositiveInt = pdt.Field(default=100)


class DirectAccessResource(GatesetResourceMixin, BackendV2):
    """A resource with direct access."""

    MAX_SHOTS = 2000

    def __init__(self, config: DirectAccessResourceConfig) -> None:
        """Initializes a direct access resource with the given configuration."""
        self._api_client = config.client
        self._resource_id = config.name
        super().__init__(name=config.name)
        self._configure_gateset(config.gateset, num_qubits=config.number_of_ions)

    @property
    def id(self) -> str:
        """The resource's identifier."""
        return self._resource_id

    @property
    def max_circuits(self) -> int:
        """Maximum number of circuits per batch."""
        return 50

    @classmethod
    def _default_options(cls) -> DirectAccessOptions:
        """Get the default options.

        Returns:
            DirectAccessOptions: The default options for this resource.
        """
        return DirectAccessOptions()

    def run(
        self,
        circuit: QuantumCircuit | Sequence[QuantumCircuit],
        **kwargs: Unpack[ResourceRunOptions],
    ) -> JobV1:
        """Run a quantum circuit or a sequence of quantum circuits on the resource.

        Args:
            circuit (QuantumCircuit | Sequence[QuantumCircuit]): The quantum circuit(s) to run.
            shots (int | None): The number of shots to execute. If not provided, the default from the resource's options
                will be used.
            memory (bool | None): Whether to return memory slots. Default is False.

        Returns:
            qiskit.providers.JobV1: The job representing the execution of the circuit(s).
        """
        memory = kwargs.get("memory") or False
        shots = kwargs.get("shots")
        if shots is None:
            shots = self._options.shots
        if shots < 1 or shots > self.MAX_SHOTS:
            raise ValueError(f"Shots must be in the range [1, {self.MAX_SHOTS}].")

        if isinstance(circuit, QuantumCircuit):
            return self._prepare_single_circuit_job(circuit, shots, memory)

        return self._prepare_multi_circuit_job(circuit, shots, memory)

    def restore_job(self, job_id: str, *, store: JobStore | None = None, delete: bool = False) -> DirectAccessJob:
        """Restore a persisted single-circuit direct-access job."""
        snapshot = restore_job(
            job_id,
            store=store,
            backend_kind="direct",
            backend_name=self.id,
        )
        if len(snapshot.circuits) != 1:
            raise AQTJobPersistenceError("A direct-access job must contain exactly one circuit")
        job = DirectAccessJob(
            self._api_client,
            UUID(job_id),
            DirectAccessJobMetadata(
                backend_name=snapshot.backend_name,
                shots=snapshot.shots,
                circuit=snapshot.circuits[0],
                memory=snapshot.memory,
            ),
        )
        if delete:
            delete_job(job_id, store)
        return job

    def _prepare_single_circuit_job(self, circuit: QuantumCircuit, shots: int, memory: bool) -> DirectAccessJob:
        """Creates a DirectAccessJob for a single circuit."""
        payload = AQTQuantumCircuit(
            repetitions=shots,
            quantum_circuit=self._circuit_converter(circuit),
            number_of_qubits=circuit.num_qubits,
        )
        metadata = DirectAccessJobMetadata(backend_name=self._resource_id, shots=shots, circuit=circuit, memory=memory)
        return self._submit_one(payload, metadata)

    def _prepare_multi_circuit_job(
        self, circuits: Sequence[QuantumCircuit], shots: int, memory: bool
    ) -> CompositeDirectAccessJob:
        """Creates a CompositeDirectAccessJob for multiple circuits."""
        payloads = [
            AQTQuantumCircuit(
                repetitions=shots,
                quantum_circuit=self._circuit_converter(c),
                number_of_qubits=c.num_qubits,
            )
            for c in circuits
        ]
        circuit_metadata = [
            DirectAccessJobMetadata(backend_name=self._resource_id, shots=shots, circuit=c, memory=memory)
            for c in circuits
        ]
        job_submitters = [partial(self._submit_one, p, m) for p, m in zip(payloads, circuit_metadata)]

        composite_metadata = CompositeDirectAccessJobMetadata(backend_name=self._resource_id)
        return CompositeDirectAccessJob(composite_metadata, job_submitters)

    def _submit_one(self, payload: AQTQuantumCircuit, metadata: DirectAccessJobMetadata) -> DirectAccessJob:
        """Submits a single circuit to the resource and returns the corresponding job."""
        job_id = self._api_client.submit_circuit(payload)
        return DirectAccessJob(self._api_client, job_id, metadata)
