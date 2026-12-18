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

import json
from collections.abc import Callable
from uuid import uuid4

import pytest
from aqt_connector.models.circuits import Circuit
from aqt_connector.models.circuits import QuantumCircuit as AQTQuantumCircuit
from aqt_connector.models.operations import Measure, OperationModel
from httpx import Client, HTTPStatusError, MockTransport, Request, Response
from pydantic import ValidationError

from qiskit_aqt_provider._direct.api_client import DirectAccessAPIClient
from qiskit_aqt_provider.api_client import models_direct as api_models_direct
from qiskit_aqt_provider.exceptions import AQTApiError, AQTRequestError


def test_fetch_available_qubits_returns_ion_count() -> None:
    """fetch_available_qubits() should return the num_ions value from the API response."""

    def handler(request: Request) -> Response:
        if request.url.path == "/status/ions":
            return Response(200, json={"num_ions": 7})
        return Response(404)

    client = _make_client(handler)
    assert client.fetch_available_qubits() == 7


def test_fetch_name_returns_resource_name() -> None:
    """fetch_name() should return the name string from the API response."""

    def handler(request: Request) -> Response:
        if request.url.path == "/system/name":
            return Response(200, json="my-device")
        return Response(404)

    client = _make_client(handler)
    assert client.fetch_name() == "my-device"


@pytest.mark.parametrize("operations", [["R", "RZ", "RXX", "MEASURE"], ["RX", "RZZ", "BARRIER"], []])
def test_fetch_supported_operations_returns_operation_names(operations: list[str]) -> None:
    """fetch_supported_operations() should GET and return the QPU's operation names, including an empty list."""

    def handler(request: Request) -> Response:
        if request.url.path == "/system/qpu/operations" and request.method == "GET":
            return Response(200, json=operations)
        return Response(404)

    client = _make_client(handler)

    result = client.fetch_supported_operations()

    assert result == operations


def test_fetch_supported_operations_returns_none_when_endpoint_is_unavailable() -> None:
    """fetch_supported_operations() should return None for a 404, even with a non-JSON response."""

    def handler(request: Request) -> Response:
        if request.url.path == "/system/qpu/operations" and request.method == "GET":
            return Response(404, text="Not Found")
        return Response(500)

    client = _make_client(handler)

    result = client.fetch_supported_operations()

    assert result is None


@pytest.mark.parametrize("status_code", [401, 403, 500])
def test_fetch_supported_operations_raises_for_other_http_errors(status_code: int) -> None:
    """fetch_supported_operations() should propagate HTTP errors other than 404."""

    def handler(_request: Request) -> Response:
        return Response(status_code)

    client = _make_client(handler)

    with pytest.raises(HTTPStatusError) as error:
        client.fetch_supported_operations()

    assert error.value.response.status_code == status_code


@pytest.mark.parametrize("payload", ['{"operations": ["R"]}', "[1]", "null"])
def test_fetch_supported_operations_rejects_invalid_responses(payload: str) -> None:
    """fetch_supported_operations() should reject successful responses that are not lists of names."""

    def handler(_request: Request) -> Response:
        return Response(200, text=payload)

    client = _make_client(handler)

    with pytest.raises(ValidationError):
        client.fetch_supported_operations()


def test_submit_circuit_returns_job_id() -> None:
    """submit_circuit() should return the UUID from the API response."""
    job_id = uuid4()

    def handler(request: Request) -> Response:
        if request.url.path == "/circuit" and request.method == "PUT":
            return Response(200, json=str(job_id))
        return Response(404)

    client = _make_client(handler)
    returned_id = client.submit_circuit(_make_aqt_circuit())

    assert returned_id == job_id


def test_submit_circuit_sends_serialized_circuit_body() -> None:
    """submit_circuit() should PUT the circuit as a JSON body to /circuit."""
    received_bodies: list[bytes] = []

    def handler(request: Request) -> Response:
        if request.url.path == "/circuit" and request.method == "PUT":
            received_bodies.append(request.content)
            return Response(200, json=str(uuid4()))
        return Response(404)

    circuit = _make_aqt_circuit()
    _make_client(handler).submit_circuit(circuit)

    assert len(received_bodies) == 1
    assert json.loads(received_bodies[0]) == json.loads(circuit.model_dump_json())


def test_submit_circuit_raises_api_error_on_server_error() -> None:
    """submit_circuit() should raise AQTApiError when the server returns a 5xx response."""

    def handler(request: Request) -> Response:
        if request.url.path == "/circuit":
            return Response(500)
        return Response(404)

    with pytest.raises(AQTApiError):
        _make_client(handler).submit_circuit(_make_aqt_circuit())


def test_submit_circuit_raises_request_error_on_client_error() -> None:
    """submit_circuit() should raise AQTRequestError when the server returns a 4xx response."""

    def handler(request: Request) -> Response:
        if request.url.path == "/circuit":
            return Response(400)
        return Response(404)

    with pytest.raises(AQTRequestError):
        _make_client(handler).submit_circuit(_make_aqt_circuit())


def test_await_result_returns_finished_result() -> None:
    """await_result() should return a JobResultFinished payload when the job succeeded."""
    job_id = uuid4()
    api_result = api_models_direct.JobResult.create_finished(job_id=job_id, result=[[0, 1], [1, 0]])

    def handler(request: Request) -> Response:
        if request.url.path == f"/circuit/result/{job_id}":
            return Response(200, text=api_result.model_dump_json())
        return Response(404)

    result = _make_client(handler).await_result(job_id)

    assert isinstance(result, api_models_direct.JobResultFinished)
    assert result.result == [[0, 1], [1, 0]]


def test_await_result_returns_error_result() -> None:
    """await_result() should return a JobResultError payload when the job failed."""
    job_id = uuid4()
    api_result = api_models_direct.JobResult.create_error(job_id=job_id)

    def handler(request: Request) -> Response:
        if request.url.path == f"/circuit/result/{job_id}":
            return Response(200, text=api_result.model_dump_json())
        return Response(404)

    result = _make_client(handler).await_result(job_id)

    assert isinstance(result, api_models_direct.JobResultError)


def test_await_result_uses_correct_job_id_in_path() -> None:
    """await_result() should request the result for the given job ID."""
    requested_paths: list[str] = []
    job_id = uuid4()
    api_result = api_models_direct.JobResult.create_finished(job_id=job_id, result=[[0]])

    def handler(request: Request) -> Response:
        requested_paths.append(request.url.path)
        return Response(200, text=api_result.model_dump_json())

    _make_client(handler).await_result(job_id)

    assert requested_paths == [f"/circuit/result/{job_id}"]


def _make_client(handler: Callable[[Request], Response]) -> DirectAccessAPIClient:
    http_client = Client(base_url="http://test.api", transport=MockTransport(handler))
    return DirectAccessAPIClient(http_client)


def _make_aqt_circuit() -> AQTQuantumCircuit:
    return AQTQuantumCircuit(
        number_of_qubits=1,
        repetitions=1,
        quantum_circuit=Circuit(root=[OperationModel(root=Measure())]),
    )
