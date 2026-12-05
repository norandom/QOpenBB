"""Version 2 calculation interface: a method returns each output with its financial context.

A v2 method reads a service-resolved snapshot and states, for every candidate it
returns, the currency, scale, period and quantity of the value. The lifecycle
copies that context into the v2 output before verification, so the method rather
than a display layer is accountable for what the number means.
"""

from typing import Annotated, Protocol, Self

from pydantic import Field, model_validator

from ..contracts.descriptors import ModelDescriptor
from ..contracts.inputs import AssumptionSet
from ..contracts.v2.inputs import InputSnapshotV2
from ..contracts.v2.results import OutputContext
from .protocol import CandidateOutput, CandidateResult


class CandidateOutputV2(CandidateOutput):
    """A candidate value, or a withheld candidate with its reason, and its context.

    A calculated value always states its context. A withheld candidate (no value)
    may state it as null, so a method facing contradictory units or periods can
    give its reason instead of inventing a currency or scale. The key is required
    either way.
    """

    context: OutputContext | None

    @model_validator(mode="after")
    def validate_context(self) -> Self:
        if self.context is None and self.value is not None:
            raise ValueError("a calculated candidate requires its financial context")
        return self


class CandidateResultV2(CandidateResult):
    outputs: Annotated[tuple[CandidateOutputV2, ...], Field(max_length=256)]


class ModelV2(Protocol):
    """A v2 method with a stable descriptor that declares input schema version "2"."""

    def describe(self) -> ModelDescriptor: ...

    def calculate(self, inputs: InputSnapshotV2, assumptions: AssumptionSet) -> CandidateResultV2: ...
