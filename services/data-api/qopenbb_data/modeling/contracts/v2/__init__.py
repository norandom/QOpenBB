"""Version 2 modeling contracts for service-resolved equity analyses.

These types are additive: the adopted v1 contracts and their generated documents
are not edited, and v1 types reject every v2 literal.
"""

from .inputs import (
    Capture,
    EvaluationRequestV2,
    EvidenceSlice,
    Fingerprint,
    InputSnapshotV2,
    ObservationTableV2,
    ObservationV2,
    PredecessorReference,
    ResolvedProvenance,
    ResolvedSource,
)
from .results import ModelRunV2, OutputContext, OutputResultV2, Quantity

__all__ = [
    "Capture",
    "EvaluationRequestV2",
    "EvidenceSlice",
    "Fingerprint",
    "InputSnapshotV2",
    "ModelRunV2",
    "ObservationTableV2",
    "ObservationV2",
    "OutputContext",
    "OutputResultV2",
    "PredecessorReference",
    "Quantity",
    "ResolvedProvenance",
    "ResolvedSource",
]
