"""The named tables a child reads from its bundle slice, and which captured facts each selects.

A method's table plan is service code (`installed_slice_tables()` in
`service/resolved_orchestrator.py`), never part of a request, so a caller cannot
widen the facts a child reads. Each table names statements, captures, lines or
metric prefixes, and whether interim rows enter.

One report can print the same line more than once: continuing operations beside
the consolidated total, segment lines or per-class share counts. Those captures
share the table key (issuer, line, date, publication), so a table selects by
perimeter, segment and share class, mirroring the slot fields of the capture
contract. A pair the selection still leaves ambiguous is refused by the
resolver: the issuer mapping decides between captures, not the slice.
"""

from typing import Annotated, Literal, Self

from pydantic import Field, StrictBool, StringConstraints, model_validator

from ..contracts.common import Contract, Identifier, require_unique
from ..contracts.equity_capture import IssuerReportFact, Perimeter, ProviderFact, Statement

# The captures a frozen `equity_evidence@2` bundle can hold (decisions 113 and 114):
# `ProviderFact` (`provider_api`) and `IssuerReportFact` (`issuer_report`).
# `analyst_projection` stays outside the bundle so scenario edits reuse frozen history.
BundleCapture = Literal["provider_api", "issuer_report"]
_CAPTURES: tuple[BundleCapture, ...] = ("provider_api", "issuer_report")
# Short enough that the provenance query name `table.<id>` is still an identifier.
TableId = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=122, pattern=r"\S")]


def _metrics_disjoint(left: "SliceTable", right: "SliceTable") -> bool:
    if left.metric_ids is not None and right.metric_ids is not None:
        return set(left.metric_ids).isdisjoint(right.metric_ids)
    if left.metric_ids is not None and right.metric_prefixes is not None:
        return not any(metric.startswith(prefix) for metric in left.metric_ids for prefix in right.metric_prefixes)
    if left.metric_prefixes is not None and right.metric_ids is not None:
        return not any(metric.startswith(prefix) for metric in right.metric_ids for prefix in left.metric_prefixes)
    if left.metric_prefixes is not None and right.metric_prefixes is not None:
        return not any(
            first.startswith(second) or second.startswith(first)
            for first in left.metric_prefixes for second in right.metric_prefixes
        )
    return False


class SliceTable(Contract):
    """One named input table of a child and the bundle facts it selects.

    `statements` names the bundle statements the table reads; `market` selects the
    issuer's listed market rows on the cutoff date and is not combined with
    statements. `captures` selects provider rows, parsed issuer-report rows or both.
    `metric_ids` or `metric_prefixes`, when given, restrict the table to matching lines.

    `perimeters`, when given, admits only facts of those perimeters. `segment_ids`
    narrows segment facts to the named segments and `share_classes` narrows
    class-specific facts to the named classes. `include_interim` admits interim
    statement rows and interim report anchors alongside annual ones.

    `predecessors` opens the table to `house_verified` rows of parent outputs; a
    table without statements receives only those. `nullable` then also admits a
    withheld parent as a null row with its reason (decision 111).
    """

    table_id: TableId
    statements: Annotated[tuple[Statement, ...], Field(max_length=8)] = ()
    captures: Annotated[tuple[BundleCapture, ...], Field(min_length=1, max_length=2)] = _CAPTURES
    metric_ids: Annotated[tuple[Identifier, ...], Field(min_length=1, max_length=256)] | None = None
    metric_prefixes: Annotated[tuple[Identifier, ...], Field(min_length=1, max_length=64)] | None = None
    perimeters: Annotated[tuple[Perimeter, ...], Field(min_length=1, max_length=4)] | None = None
    segment_ids: Annotated[tuple[Identifier, ...], Field(min_length=1, max_length=64)] | None = None
    share_classes: Annotated[tuple[Identifier, ...], Field(min_length=1, max_length=16)] | None = None
    include_interim: StrictBool = False
    predecessors: StrictBool = False
    nullable: StrictBool = False

    @model_validator(mode="after")
    def validate_selection(self) -> Self:
        require_unique(self.statements, "statement")
        require_unique(self.captures, "capture")
        for values, label in (
            (self.metric_ids, "metric"),
            (self.metric_prefixes, "metric prefix"),
            (self.perimeters, "perimeter"),
            (self.segment_ids, "segment"),
            (self.share_classes, "share class"),
        ):
            require_unique(values or (), label)
        if self.metric_ids is not None and self.metric_prefixes is not None:
            raise ValueError("specify metric_ids or metric_prefixes, not both")
        if "market" in self.statements and len(self.statements) > 1:
            raise ValueError("a market value table reads no statement rows")
        if "market" in self.statements and self.include_interim:
            raise ValueError("a market value table does not select interim statement rows")
        if not self.statements and not self.predecessors:
            raise ValueError("a table without statements must receive predecessor rows")
        if self.segment_ids and self.perimeters is not None and "segment" not in self.perimeters:
            raise ValueError("segment_ids select segment facts, which the table's perimeters exclude")
        return self

    def selects(self, fact: ProviderFact | IssuerReportFact) -> bool:
        """Whether this table reads the fact, before the slice's period and listing restriction."""
        if fact.statement not in self.statements or fact.capture not in self.captures:
            return False
        if self.metric_ids is not None and fact.metric_id not in self.metric_ids:
            return False
        if self.metric_prefixes is not None and not any(
            fact.metric_id.startswith(prefix) for prefix in self.metric_prefixes
        ):
            return False
        return (
            (self.perimeters is None or fact.perimeter in self.perimeters)
            and (self.segment_ids is None or fact.segment_id is None or fact.segment_id in self.segment_ids)
            and (self.share_classes is None or fact.share_class is None or fact.share_class in self.share_classes)
        )

    def describe(self) -> str:
        """The selection as recorded in the provenance query; a table without extra selectors reads as before."""
        captures = ",".join(sorted(self.captures))
        metrics = ",".join(sorted(self.metric_ids)) if self.metric_ids else "all"
        described = f"statements={','.join(self.statements) or 'none'}; captures={captures}; metrics={metrics}"
        for label, values in (
            ("metric_prefixes", self.metric_prefixes),
            ("perimeters", self.perimeters),
            ("segments", self.segment_ids),
            ("share_classes", self.share_classes),
        ):
            if values is not None:
                described += f"; {label}={','.join(sorted(values))}"
        if self.include_interim:
            described += "; interim=included"
        if self.predecessors:
            described += f"; predecessors={'nullable' if self.nullable else 'required'}"
        return described

    def overlaps(self, other: "SliceTable") -> bool:
        """Whether both tables could select one bundle fact, which would repeat its record ID."""
        if set(self.captures).isdisjoint(other.captures) or set(self.statements).isdisjoint(other.statements):
            return False
        if self.perimeters is not None and other.perimeters is not None and set(self.perimeters).isdisjoint(other.perimeters):
            return False
        return not _metrics_disjoint(self, other)
