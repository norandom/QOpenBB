"""Child-side job of a v2 issuer method: the installed lifecycle with the v2 classes.

The resolved orchestrator pickles a reference to `evaluate_v2_in_child`, so every
child imports this module before it evaluates. It therefore imports only what the
lifecycle needs, as `evaluation.py` does for v1: not the orchestrator, the stores,
the evidence contracts or the acquisition client. An analysis runs dozens of
children, and each one pays this import time inside its 60 second deadline.

The v2 classes make each output carry the financial context its method stated,
written before `verify_outputs` fingerprints it, so a relabelled currency, scale
or period breaks the saved evidence.
"""

from collections.abc import Callable

from ..contracts.inputs import AssumptionSet
from ..contracts.v2.inputs import InputSnapshotV2
from ..contracts.v2.results import ModelRunV2, OutputResultV2
from ..models.protocol import CandidateResult
from ..models.protocol_v2 import CandidateOutputV2, CandidateResultV2, ModelV2
from ..validation.lifecycle import Calculate, evaluate_run
from ..validation.rules import Rule
from ..verification.reference import Reference
from .evaluation import _RunContext


def evaluate_v2_in_child(
    model: ModelV2, inputs: InputSnapshotV2, assumptions: AssumptionSet, context: object, *,
    rules: tuple[Rule, ...], reference: Reference | None, calculate: Calculate | None,
) -> ModelRunV2:
    """Evaluate one v2 method on its resolved snapshot, as `_evaluate_in_child` does for v1."""
    descriptor = model.describe()
    run = _RunContext.model_validate(context)
    output_ids = tuple(item.output_id for item in descriptor.outputs)
    return evaluate_run(
        descriptor, inputs, assumptions, run_id="pending", owner_id=run.owner_id, created_at=run.created_at,
        rules=rules, reference=reference, exceptions=run.exceptions,
        calculate=calculate if calculate is not None else whole_v2_method(model.calculate, output_ids),
        candidate_class=CandidateResultV2, output_class=OutputResultV2, run_class=ModelRunV2,
    )


def whole_v2_method(
    calculate: Callable[[InputSnapshotV2, AssumptionSet], CandidateResult], output_ids: tuple[str, ...],
) -> Calculate:
    """Run a method that computes all its outputs at once, or withhold the eligible ones."""

    def evaluate(inputs: InputSnapshotV2, assumptions: AssumptionSet, eligible: tuple[str, ...]) -> CandidateResult:
        if eligible == output_ids:
            return calculate(inputs, assumptions)
        # As in v1, a whole-method calculator cannot run when a rule blocked one of its
        # outputs. The withheld candidates state no context: nothing was calculated.
        return CandidateResultV2(outputs=tuple(
            CandidateOutputV2(
                output_id=output_id, value=None, reason="Method requires a subset-aware calculator", context=None,
            )
            for output_id in eligible
        ))

    return evaluate
