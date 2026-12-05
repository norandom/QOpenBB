"""Version 2 results: every output states the financial context of its value.

A v2 output is read by later children as a `house_verified` row, so it must say
what its number is: the currency (or none), the power-of-ten scale it is quoted
in, the period it measures and whether it is a stock, a flow or a rate. The
context is a field of the output itself. `resolve_outputs` writes it before
`verify_outputs` hashes the output, so `VerificationEvidence.fingerprint_output`
covers it and a relabelled currency, scale or period breaks the saved evidence.

The classes subclass their v1 counterparts without editing them, as the v2 inputs
do. The installed `verify_outputs` is typed to v1 outputs, reads them by attribute
and copies them with `model_copy`, so it carries a v2 output and its context
unchanged. The installed `resolve_outputs` does not: it builds plain v1
`OutputResult` objects and would drop the context. In the v2 lifecycle (task 2.2)
it takes the output class as a parameter and writes the candidate's context before
verification. The candidate class is likewise fixed to `CandidateResult` today in
`validation/lifecycle.py`, `service/execution_worker.py` and `service/execution.py`
(`result_type=CandidateResult`), so tasks 2.1 and 2.2 both parameterise it.

The v1 classes keep their own fields and literals: a v1 run rejects a v2 snapshot,
a v2 output (its `context` field is forbidden there) and a v2 run, and a v2 run
rejects each v1 counterpart.
"""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from ..common import Currency, FinancialDate, ScaleExponent
from ..inputs import FinancialContext
from ..results import ModelRun, OutputResult
from .inputs import InputSnapshotV2

# The installed `FinancialContext.quantity` values without `unknown`, because a
# method always knows what it computed. `rate` is kept as the third marker rather
# than forcing quotients into stock or flow: a margin, growth rate, yield, multiple,
# day count, per-share value or realized price divides one measure by another, does
# not add across periods or entities, and cannot be rolled forward like a balance.
# Counts and tie classifications take the quantity of the measure they describe:
# shares outstanding or a balance sheet tie are stocks, production volume or a cash
# tie are flows. An interval average such as weighted-average shares is a rate and
# states its averaging in `basis`; labelled a flow, it could be subtracted like
# cumulative interim cash flows to derive a quarter. Keeping the installed
# vocabulary lets a parent context become a child row's `FinancialContext` without
# translation. `contracts/common.py` does not expose this vocabulary; v1 declares
# it inline on `FinancialContext.quantity`.
Quantity = Literal["stock", "flow", "rate"]


class OutputContext(FinancialContext):
    """The explicit financial context of one output value.

    Unlike an observed row, nothing defaults: `currency` is stated even when it is
    null (a percent, a day count or a share count), and `scale` is stated even
    when it is zero. Monetary outputs keep the filing currency and scale.

    `period_end` is always present. A stock is measured at a balance date and has
    no `period_start`; a flow covers `period_start` to `period_end`; a rate either
    covers an interval (a margin) or is measured at a date (a yield at the cutoff).
    For a forecast output the period is the forecast year. The context carries no
    observation date: the predecessor resolver dates a historical parent's row at
    `period_end` and a forecast parent's row at the cutoff date, so the forecast
    period survives in the row context while the row stays eligible at the cutoff.
    """

    currency: Currency | None
    scale: ScaleExponent
    quantity: Quantity
    period_end: FinancialDate

    @model_validator(mode="after")
    def validate_balance_date(self) -> Self:
        if self.quantity == "stock" and self.period_start is not None:
            raise ValueError("a stock is measured at a balance date and has no period start")
        # `currency` is the unit spelling of installed monetary methods. Other units may
        # still carry one: growth of a euro amount, or a realized price per barrel.
        if self.unit == "currency" and self.currency is None:
            raise ValueError("a currency unit requires its currency")
        return self


class OutputResultV2(OutputResult):
    """An output result with the financial context its method returned.

    The `context` key is required. It may be null only on a withheld output: one
    that was never calculated, because a precondition or a missing input stopped
    the method before it returned a candidate, or one whose method withheld the
    value without stating a context, as it does when the inputs disagree on
    currency or scale. A withheld output whose candidate stated a context keeps
    it, with its reason, so the reader still sees what was withheld.
    """

    context: OutputContext | None

    @model_validator(mode="after")
    def validate_context(self) -> Self:
        if self.context is None:
            if self.status != "withheld":
                raise ValueError("a calculated output requires its financial context")
            return self
        if self.context.unit != self.unit:
            raise ValueError("output context unit differs from the output unit")
        return self


class ModelRunV2(ModelRun):
    """A run of a v2 method on a service-resolved snapshot.

    The inherited validation applies unchanged: trace, checks, withholding and the
    verification fingerprints, which now include each output's context. The
    version literal keeps the v1 and v2 stores and readers disjoint.
    """

    schema_version: Literal["2"] = "2"
    inputs: InputSnapshotV2
    outputs: Annotated[tuple[OutputResultV2, ...], Field(min_length=1, max_length=256)]
