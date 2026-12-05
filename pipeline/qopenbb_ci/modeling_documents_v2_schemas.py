"""Generate the v2 wire schemas and the OpenAPI document of `/modeling/v2`.

The v2 application only answers reads: signed method discovery and the owner's
saved v2 runs. Every schema here therefore describes a serialized response, never
a request; a resolved evaluation request is built inside the analysis service and
has no public document. The v1 schema rules are reused, not copied: saved
responses dump every field, so all properties are required, and decimals keep the
exact lexical pattern of the v1 bundle.

A v2 output adds rules a reader depends on. Its financial context (currency,
scale, period, quantity) may be null only when the value is withheld; a calculated
value without its context could be summed with values of another currency or scale.
The context schema also states the three contract rules JSON Schema can express: a
stock has no period start, a flow has one, and a currency unit names its currency.
"""

from dataclasses import dataclass

from pydantic import BaseModel
from pydantic_core import CoreSchema
from qopenbb_data.modeling.contracts.descriptors import ModelDescriptor
from qopenbb_data.modeling.contracts.equity_contract_versions import FROZEN_CONTRACT_FAMILIES
from qopenbb_data.modeling.contracts.v2 import InputSnapshotV2, ModelRunV2, OutputContext, OutputResultV2

from .modeling_documents import _embed, _operation, _parameter, _ref
from .modeling_documents_schemas import (
    DIALECT,
    ModelListing,
    SafeError,
    WireSchema,
    _decimal_constraints,
    _output_status,
    _typed_scalar,
)

BASE_PATH = "/modeling/v2"

# Standalone document name -> the response contract it describes.
SCHEMAS: dict[str, type[BaseModel]] = {
    "model-listing": ModelListing,
    "model-descriptor": ModelDescriptor,
    "model-run": ModelRunV2,
    "output-result": OutputResultV2,
    "output-context": OutputContext,
    "input-snapshot": InputSnapshotV2,
    "safe-error": SafeError,
}


@dataclass(frozen=True)
class Route:
    """One mounted GET route: its operation, success schema, errors and path parameters.

    The errors are the safe envelopes the shared v1 helpers return: discovery fails
    closed with 503, and the run reader answers 404 for a run that is missing, owned
    by someone else, malformed or of the v1 class. 401 is added to every operation.
    """

    operation_id: str
    path: str
    schema: str
    errors: tuple[int, ...]
    # (parameter, semantic ID) in path order; the semantic IDs match the v1 consumer.
    path_parameters: tuple[tuple[str, str], ...] = ()


ROUTES = (
    Route("listModelsV2", "/models", "model-listing", (503,)),
    Route("readSavedRunV2", "/runs/{run_id}", "model-run", (404, 503), (("run_id", "saved-run-id"),)),
)


class WireSchemaV2(WireSchema):
    def model_schema(self, schema: CoreSchema) -> dict:
        result = super().model_schema(schema)
        if schema["cls"] is OutputResultV2:
            _typed_scalar(result, self.mode, nullable=True)
            result["allOf"].extend([*_output_status(), _context_unless_withheld()])
        if schema["cls"] is OutputContext:
            result["allOf"] = _context_rules()
        return result


def _context_unless_withheld() -> dict:
    return {
        "if": {"properties": {"status": {"const": "withheld"}}},
        "else": {"properties": {"context": {"not": {"type": "null"}}}},
    }


def _when(field: str, value: str, then: dict) -> dict:
    return {"if": {"properties": {field: {"const": value}}, "required": [field]}, "then": {"properties": then}}


def _context_rules() -> list[dict]:
    # The `OutputContext` and inherited `FinancialContext` validators that JSON Schema
    # can state: a balance is measured at a date, a flow covers an interval, and a
    # currency amount names its currency. Start-before-end needs date comparison and
    # stays a validator rule only.
    return [
        _when("quantity", "stock", {"period_start": {"type": "null"}}),
        _when("quantity", "flow", {"period_start": {"not": {"type": "null"}}}),
        _when("unit", "currency", {"currency": {"not": {"type": "null"}}}),
    ]


def component(name: str) -> str:
    return SCHEMAS[name].__name__


def standalone_schemas() -> dict[str, dict]:
    schemas = {}
    for name, model in SCHEMAS.items():
        schema = {
            "$schema": DIALECT,
            **model.model_json_schema(mode="serialization", schema_generator=WireSchemaV2),
        }
        _decimal_constraints(schema, "serialization")
        schemas[name] = schema
    return schemas


def contract_families() -> dict[str, str]:
    """Return the frozen families whose root contracts these documents describe."""
    documented = set(SCHEMAS.values())
    return {
        name: family.version
        for name, family in sorted(FROZEN_CONTRACT_FAMILIES.items())
        if documented.intersection(family.roots)
    }


def _paths() -> dict:
    return {
        route.path: {
            "get": _operation(
                route.operation_id,
                _ref(component(route.schema)),
                *route.errors,
                **(
                    {"parameters": [_parameter(name, "path") for name, _ in route.path_parameters]}
                    if route.path_parameters
                    else {}
                ),
            )
        }
        for route in ROUTES
    }


def openapi(schemas: dict[str, dict]) -> dict:
    return {
        "openapi": "3.1.0",
        "info": {"title": "QOpenBB Internal Modeling API v2", "version": "2.0.0"},
        "servers": [{"url": BASE_PATH}],
        "jsonSchemaDialect": DIALECT,
        "paths": _paths(),
        "security": [{"ModelingIdentity": []}],
        "components": {
            # The v2 mount uses the v1 verifier, so the scheme is the v1 scheme verbatim.
            "securitySchemes": {
                "ModelingIdentity": {
                    "type": "http",
                    "scheme": "bearer",
                    "bearerFormat": "JWT",
                    "description": "Short-lived identity assertion signed by the Workspace bridge.",
                },
            },
            "schemas": {component(name): _embed(schema, component(name)) for name, schema in schemas.items()},
        },
    }
