"""Child entry point for the executor's private, trusted local IPC."""

import json
import os
import pickle
import sys

from pydantic import ValidationError

from ..contracts.inputs import AssumptionSet, InputSnapshot
from ..contracts.v2.inputs import InputSnapshotV2
from ..models.protocol import CandidateResult, Model
from ..models.protocol_v2 import CandidateResultV2
from .execution import _WORKER_FAILURES, ExecutionError
from .execution_decimal import UnsupportedNumericConversion
from .execution_transport import MAX_RESULT_BYTES

_EXIT_CODES = {code: status for status, code in _WORKER_FAILURES.items()}

# Version "1" is a caller-supplied or service-acquired snapshot. Version "2" is
# resolved by the analysis service from a frozen evidence bundle, and its method
# must state the financial context of every candidate it returns.
_SNAPSHOTS = {"1": InputSnapshot, "2": InputSnapshotV2}
_CANDIDATES = {"1": CandidateResult, "2": CandidateResultV2}


def _snapshot_class(inputs: object) -> type[InputSnapshot]:
    # Validate by the version the payload declares, so a well-formed snapshot of
    # the other version reaches the descriptor comparison below and fails as an
    # input schema mismatch instead of as a malformed snapshot. A missing version
    # takes the v1 default; an unknown one fails v1 validation as malformed.
    version = inputs.get("schema_version") if type(inputs) is dict else None
    return _SNAPSHOTS.get(version, InputSnapshot) if type(version) is str else InputSnapshot


def _validate_inputs(
    model: Model, inputs: object, assumptions: object
) -> tuple[InputSnapshot, AssumptionSet]:
    try:
        inputs = _snapshot_class(inputs).model_validate(inputs)
    except ValidationError:
        raise ExecutionError("invalid_input_snapshot") from None
    try:
        assumptions = AssumptionSet.model_validate(assumptions)
    except ValidationError:
        raise ExecutionError("invalid_assumptions") from None

    descriptor = model.describe()
    if (inputs.schema_id, inputs.schema_version) != (
        descriptor.input_schema_id,
        descriptor.input_schema_version,
    ):
        raise ExecutionError("input_schema_mismatch")
    return inputs, assumptions


def main() -> int:
    import polars as pl

    if pl.thread_pool_size() != int(os.environ["POLARS_MAX_THREADS"]):
        return 1

    # Only pre-serialized installed configuration uses pickle. Caller
    # contracts and per-run metadata arrive as JSON documents.
    stream = sys.stdin.buffer
    model, limits = pickle.load(stream)
    job = pickle.load(stream)
    try:
        inputs, assumptions = _validate_inputs(
            model, json.loads(stream.readline()), json.loads(stream.readline())
        )
        limits.check(inputs, assumptions)
    except ExecutionError as error:
        return _EXIT_CODES.get(error.code, 1)

    try:
        if job is None:
            # The schema check makes the snapshot version the descriptor's declared
            # version. A v2 method that omits a context fails here, in the child.
            candidate = _CANDIDATES[inputs.schema_version]
            result = candidate.model_validate(model.calculate(inputs, assumptions))
        else:
            result = job(model, inputs, assumptions, json.loads(stream.readline()))
    except UnsupportedNumericConversion:
        return _EXIT_CODES["unsupported_numeric_conversion"]
    payload = result.model_dump_json().encode("utf-8")
    if len(payload) > MAX_RESULT_BYTES:
        return _EXIT_CODES["result_limit"]
    sys.stdout.buffer.write(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
