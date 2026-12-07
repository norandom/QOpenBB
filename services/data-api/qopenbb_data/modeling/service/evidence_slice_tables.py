"""The named tables a child reads from its bundle slice, and which captured facts each selects.

A method's table plan is service code (`installed_slice_tables()` in
`service/resolved_orchestrator.py`), never part of a request, so a caller cannot
widen the facts a child reads. Each table names statements, captures and lines.

One filing can print the same line more than once: SAP presents continuing
operations beside the consolidated total in the years around its Qualtrics
disposal, a note can split a line by segment, and a share count is printed per
class. Those captures share the table key (issuer, line, date, publication), so a
table that selected both could not tell them apart. A table therefore selects by
perimeter, segment and share class, mirroring the slot fields of the capture
contract. A pair the selection still leaves ambiguous, such as a provider row and a
reviewed filing line of one consolidated figure, is refused by the resolver: the
issuer mapping decides between captures, not the slice.
"""

from typing import Annotated, Literal, Self

from pydantic import Field, StrictBool, StringConstraints, model_validator

from ..contracts.common import Contract, Identifier, require_unique
from ..contracts.equity_capture import FilingFact, Perimeter, ProviderFact, Statement

# The captures a committed evidence bundle can hold: `ProviderFact` and `FilingFact`
# of `contracts/equity_capture.py`. The snapshot contract's `issuer_report` and
# `analyst_projection` rows are not bundle facts, so a table that named them would
# select nothing; the narrower type refuses such a plan when it is built.
BundleCapture = Literal["provider_api", "reviewed_filing"]
_CAPTURES: tuple[BundleCapture, ...] = ("provider_api", "reviewed_filing")
# Short enough that the provenance query name `table.<id>` is still an identifier.
TableId = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=122, pattern=r"\S")]


class SliceTable(Contract):
    """One named input table of a child and the bundle facts it selects.

    `statements` names the bundle statements the table reads; `market` selects the
    listing's market value on the cutoff date and is not combined with statements.
    `captures` selects provider rows, reviewed filing lines or both. `metric_ids`,
    when given, restricts the table to those lines.

    `perimeters`, when given, admits only facts of those perimeters, for example the
    consolidated figure `issuer_fcf_yield@1` requires. `segment_ids` narrows segment
    facts to the named segments and `share_classes` narrows class-specific facts to
    the named classes; facts without a segment or a class are governed by the other
    fields. A selection that still admits two captures of one line from one filing
    is refused when the slice is resolved, never resolved by dropping one.

    `predecessors` opens the table to `house_verified` rows of parent outputs; a
    table without statements receives only those. `nullable` then also admits a
    withheld parent as a null row with its reason, so a method such as
    `peer_benchmark` can count and list exclusions; every other method's parents
    must be verified.
    """

    table_id: TableId
    statements: Annotated[tuple[Statement, ...], Field(max_length=8)] = ()
    captures: Annotated[tuple[BundleCapture, ...], Field(min_length=1, max_length=2)] = _CAPTURES
    metric_ids: Annotated[tuple[Identifier, ...], Field(min_length=1, max_length=256)] | None = None
    perimeters: Annotated[tuple[Perimeter, ...], Field(min_length=1, max_length=4)] | None = None
    segment_ids: Annotated[tuple[Identifier, ...], Field(min_length=1, max_length=64)] | None = None
    share_classes: Annotated[tuple[Identifier, ...], Field(min_length=1, max_length=16)] | None = None
    predecessors: StrictBool = False
    nullable: StrictBool = False

    @model_validator(mode="after")
    def validate_selection(self) -> Self:
        require_unique(self.statements, "statement")
        require_unique(self.captures, "capture")
        for values, label in ((self.metric_ids, "metric"), (self.perimeters, "perimeter"),
                              (self.segment_ids, "segment"), (self.share_classes, "share class")):
            require_unique(values or (), label)
        if "market" in self.statements and len(self.statements) > 1:
            raise ValueError("a market value table reads no statement rows")
        if not self.statements and not self.predecessors:
            raise ValueError("a table without statements must receive predecessor rows")
        if self.segment_ids and self.perimeters is not None and "segment" not in self.perimeters:
            raise ValueError("segment_ids select segment facts, which the table's perimeters exclude")
        return self

    def selects(self, fact: FilingFact | ProviderFact) -> bool:
        """Whether this table reads the fact, before the slice's period and listing restriction."""
        return (
            fact.statement in self.statements and fact.capture in self.captures
            and (self.metric_ids is None or fact.metric_id in self.metric_ids)
            and (self.perimeters is None or fact.perimeter in self.perimeters)
            and (self.segment_ids is None or fact.segment_id is None or fact.segment_id in self.segment_ids)
            and (self.share_classes is None or fact.share_class is None or fact.share_class in self.share_classes)
        )

    def describe(self) -> str:
        """The selection as recorded in the provenance query; a table without a selector reads as before."""
        captures = ",".join(sorted(self.captures))
        metrics = ",".join(sorted(self.metric_ids)) if self.metric_ids else "all"
        described = f"statements={','.join(self.statements) or 'none'}; captures={captures}; metrics={metrics}"
        for label, values in (("perimeters", self.perimeters), ("segments", self.segment_ids),
                              ("share_classes", self.share_classes)):
            if values is not None:
                described += f"; {label}={','.join(sorted(values))}"
        if self.predecessors:
            described += f"; predecessors={'nullable' if self.nullable else 'required'}"
        return described

    def overlaps(self, other: "SliceTable") -> bool:
        """Whether both tables could select one bundle fact, which would repeat its record ID.

        Disjoint captures, statements, lines or perimeters keep two tables apart; segment
        and class selections are not counted, so the check errs towards refusing a plan.
        """
        if set(self.captures).isdisjoint(other.captures) or set(self.statements).isdisjoint(other.statements):
            return False
        if self.perimeters is not None and other.perimeters is not None and set(self.perimeters).isdisjoint(other.perimeters):
            return False
        return self.metric_ids is None or other.metric_ids is None or not set(self.metric_ids).isdisjoint(other.metric_ids)
