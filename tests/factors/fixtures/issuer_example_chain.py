"""The annual FCF example run through the three methods in order, each child reading rows resolved from saved parents.

A helper module of the integration tests of the calculation core and no builder of
figures: every row still comes from `issuer_example_tables.py` and its row helpers,
and every figure from the method that calculates it. `issuer_annual_fcf@1` runs on
three actual years and five projected years, `issuer_fcf_valuation@1` on the five
projected years and `issuer_equity_fcf_yield@1` on the latest actual year and the
market rows. Each run goes through the installed lifecycle with its method, its
reference and the rule that states why a year is not validated, is saved in a run
store, and its outputs reach the next method as the rows `PredecessorResolver`
builds, which is the shape the accepted input mapping fixes.

Two tables come from the anchor-file parser and not from the builder's ready-made
rows: the anchors of an actual year and the share counts of the yield. The parser
reads the synthetic anchor files as it will read an issuer's files, so the chain
shows that the rows a file gives validate a year and value a share class.

A variant is built by giving a method other rows: house lines with one line left
out, no anchors, a predecessor row of another listing. Nothing here judges a row;
the methods do. Registration of the methods on the v2 path is task 11, so the
bundle and the run store are created here as that task will create them.

Follows design-annual-fcf.md sections 3 to 7 and the accepted input-mapping.md.
"""

from datetime import UTC, date, datetime
from decimal import Decimal as D
from pathlib import Path

from qopenbb_data.modeling.contracts.equity_evidence import EvidenceBundle, ListingProfile
from qopenbb_data.modeling.contracts.results import VerificationEvidence
from qopenbb_data.modeling.contracts.v2 import (
    EvidenceSlice,
    InputSnapshotV2,
    ModelRunV2,
    ObservationV2,
    OutputResultV2,
    ResolvedSource,
)
from qopenbb_data.modeling.models.issuer.annual_fcf import AnnualFcf
from qopenbb_data.modeling.models.issuer.annual_fcf_status import RULE_INPUTS, RULE_OUTPUTS, STATUS_RULE, status_outcome
from qopenbb_data.modeling.models.issuer.anchor_file import parse_anchor_file
from qopenbb_data.modeling.models.issuer.fcf_valuation import FcfValuation
from qopenbb_data.modeling.models.issuer.equity_fcf_yield import EquityFcfYield
from qopenbb_data.modeling.models.protocol_v2 import CandidateResultV2
from qopenbb_data.modeling.models.registry import ModelRegistry
from qopenbb_data.modeling.service.evidence_resolver import SliceTable
from qopenbb_data.modeling.service.ports import Principal
from qopenbb_data.modeling.service.predecessor_rows import PredecessorResolver
from qopenbb_data.modeling.service.run_store import FileRunStore
from qopenbb_data.modeling.validation.lifecycle import evaluate_run
from qopenbb_data.modeling.validation.rules import Rule
from qopenbb_data.modeling.verification.issuer.annual_fcf_reference import annual_fcf_reference
from qopenbb_data.modeling.verification.issuer.fcf_valuation_reference import fcf_valuation_reference
from qopenbb_data.modeling.verification.issuer.equity_fcf_yield_reference import equity_fcf_yield_reference

from . import issuer_example_data as data
from . import issuer_example_tables as tables
from .issuer_example_rows import Identity, Report

OWNER = Principal(subject="owner-1")
CREATED = datetime(2026, 4, 1, 9, 0, tzinfo=UTC)
# The rule is declared by the method and bound where the method is run; registration is task 11.
STATUS_RULE_BOUND = Rule(STATUS_RULE.rule_id, RULE_INPUTS, RULE_OUTPUTS, status_outcome)
ANCHOR_FILES = Path(__file__).resolve().parent / "issuer-anchors" / "synthetic-issuer-a"
V2 = {"candidate_class": CandidateResultV2, "output_class": OutputResultV2, "run_class": ModelRunV2}
ACTUAL, PROJECTED, VALUATION, YIELD = "actual", "projected", "valuation", "yield"
# The table IDs of the three methods that this module fills.
LINES, ANCHORS, LAST_ACTUAL_YEAR = "house_lines", "anchors", "last_actual_year"
ANNUAL_FCF_TABLE, SHARE_COUNTS, MARKET = "annual_fcf", "share_counts", "market"
# What a method's own tables hold when the caller states nothing else.
RESOLVED, PARSED = "resolved from the saved parent run", "parsed from the anchor file"
Figure = D | None | str


def parsed_anchors(identity: Identity, year: data.Year, published: date | None = None) -> tuple[ObservationV2, ...]:
    """The anchor rows of one actual year, as the parser reads them from the synthetic file.

    The file names no issuer and no date; both come from the identity and the year, as the
    design's layout `<issuer>/fy<year>.toml` gives them. With `published` every figure states
    that publication date, because one file is one report (decision 69); the example states none.
    """
    text = (ANCHOR_FILES / f"fy{year.period_end.year}.toml").read_text(encoding="utf-8")
    if published is not None:
        text = text.replace('\nreport = "', f'\npublished = "{published.isoformat()}"\nreport = "')
    return parse_anchor_file(text, entity_id=identity.entity_id, fiscal_period=year.label,
                             period_start=year.period_start, period_end=year.period_end)


def share_count_rows(rows: tuple[ObservationV2, ...]) -> tuple[ObservationV2, ...]:
    """The share-count figures among anchor rows, which is all the yield's `share_counts` table holds."""
    return tuple(row for row in rows if row.metric_id.startswith("shares_outstanding."))


def with_tables(snapshot: InputSnapshotV2, **replaced: tuple[ObservationV2, ...]) -> InputSnapshotV2:
    """The builder's snapshot with the rows of the named tables replaced, rebuilt through the contract.

    Rows are sorted by record ID, as the resolver emits them. A table takes a null row only
    when it is declared nullable, as the predecessor tables are under decision 111.
    """
    document = snapshot.model_dump()
    for table in document["tables"]:
        rows = replaced.get(table["table_id"])
        if rows is not None:
            table["rows"] = sorted((row.model_dump() for row in rows), key=lambda row: row["record_id"])
            if any(row.value is None for row in rows) and not table["nullable"]:
                raise AssertionError(f"table '{table['table_id']}' is not nullable and takes no null row")
    return InputSnapshotV2.model_validate(document)


def without_line(rows, *names: str) -> list[ObservationV2]:
    """The house lines with every row of the named lines left out: neither a row nor a stated absence."""
    return [row for row in rows if row.metric_id.partition("@")[0] not in names]


def stated_for(row: ObservationV2, entity_id: str) -> ObservationV2:
    """The same row with another entity: another listing where the rows carry a listing, another issuer otherwise."""
    return ObservationV2.model_validate(row.model_dump() | {"entity_id": entity_id})


def values_of(run: ModelRunV2) -> dict[str, Figure]:
    return {output.output_id: output.value for output in run.outputs}


def output_of(run: ModelRunV2, output_id: str) -> OutputResultV2:
    return next(output for output in run.outputs if output.output_id == output_id)


def cited(run: ModelRunV2, output_id: str) -> tuple[str, ...]:
    """The record IDs that the trace of one output cites, once each, in trace order."""
    ids = set(output_of(run, output_id).trace_ids)
    return tuple(dict.fromkeys(record_id for entry in run.trace if entry.trace_id in ids
                               for record_id in entry.source_record_ids))


def bundle_of(identity: Identity, symbol: str = "SYNA") -> EvidenceBundle:
    """A bundle that holds the identity's listing and no facts, as task 11.2 will save one.

    The listing's cutoff is the identity's, because a parent run is admitted only when its
    slice is a slice of this bundle at the bundle's own decision instant.
    """
    ready = [{"statement": name, "status": "ready", "reason": None}
             for name in ("balance_sheet", "income_statement", "cash_flow")]
    profile = ListingProfile(
        listing_id=identity.listing_id, entity_id=identity.entity_id, symbol=symbol, exchange="XTST",
        share_class=data.SHARE_CLASS, session_timezone="UTC", trading_currency=data.CURRENCY,
        reporting_currency=data.CURRENCY, perimeter="issuer_consolidated", accounting_standard="ifrs",
        fiscal_year_end=data.ACTUAL_YEARS[-1].period_end, readiness=ready,
    )
    return EvidenceBundle(
        bundle_id=identity.bundle_id, owner_id=OWNER.subject, acquisition_id=f"acquisition-{identity.entity_id}",
        decision_basis="stamped_at_freeze", decision_at=identity.cutoff.decision_at,
        evaluated_at=identity.cutoff.evaluated_at, frozen_at=identity.frozen_at, listings=[profile],
    )


def fingerprint_of(run: ModelRunV2, output_id: str) -> str:
    return VerificationEvidence.fingerprint_output(output_of(run, output_id), run.trace, run.checks)


class Chain:
    """The example's runs for one issuer, each saved, and the rows its children read from them.

    A method is run only after the runs it reads were saved: the resolver admits a parent from
    the run store and never from a caller's number. Every method here returns the saved run. A
    run kept under a key replaces the run kept there before, so a variant of a year is what its
    children read from then on.
    """

    def __init__(self, root: Path, identity: Identity = tables.EXAMPLE_IDENTITY, symbol: str = "SYNA") -> None:
        (root / "v2").mkdir(mode=0o700, parents=True)
        self.identity, self.bundle, self.runs = identity, bundle_of(identity, symbol), {}
        store = FileRunStore(root / "v2", ModelRunV2)
        self._save = store.save
        self._resolve = PredecessorResolver(FileRunStore(root), store, ModelRegistry((AnnualFcf(),)))

    def evaluate(self, model, snapshot, assumptions, reference, *, rules=()) -> ModelRunV2:
        """Evaluate a method with the installed lifecycle, its reference and the rules given."""
        return evaluate_run(
            model.describe(), snapshot, assumptions, run_id="0" * 32, owner_id=OWNER.subject, created_at=CREATED,
            rules=rules, calculate=lambda inputs, assumption_set, eligible: model.calculate(inputs, assumption_set),
            reference=reference, **V2,
        )

    def keep(self, run: ModelRunV2, key: tuple[str, str] | str) -> ModelRunV2:
        """Save a run under its owner and keep it by key, with the ID the store gave it."""
        self.runs[key] = run.model_copy(update={"run_id": self._save(run, OWNER)})
        return self.runs[key]

    def shown(self, run: ModelRunV2, key: tuple[str, str] | str, keep: bool) -> ModelRunV2:
        """A method's run: kept when it is part of the chain, or only returned for a variant its children must not read."""
        return self.keep(run, key) if keep else run

    def predecessors(self, year: data.Year, child: EvidenceSlice, table_id: str, output_ids: tuple[str, ...],
                     *, nullable: bool = True, carry_withheld: bool = True) -> tuple[ObservationV2, ...]:
        """The rows the resolver builds from the saved annual FCF run of `year`, for the child slice and its table.

        Each reference names the saved run and the fingerprint of its output, so the resolver
        checks that the run is this bundle's, of that slice, and verified for that output.
        Under decision 111, when `carry_withheld` is true a withheld output carries its
        `withheld_reason` so a nullable predecessor table admits it as a null row; pass
        `nullable=False` or `carry_withheld=False` to probe resolver refusal.
        """
        run = self.runs[PROJECTED if year.projected else ACTUAL, year.label]
        references = []
        for name in output_ids:
            output = output_of(run, name)
            reason = output.reason if carry_withheld and output.status == "withheld" else None
            references.append(tables.predecessor_reference(
                self.identity, year, table_id=table_id, output_id=name, run_id=run.run_id,
                fingerprint=fingerprint_of(run, name), withheld_reason=reason,
            ))
        source = ResolvedSource(bundle_id=self.bundle.bundle_id, slice=child, predecessors=tuple(references))
        plan = (SliceTable(table_id=table_id, predecessors=True, nullable=nullable),)
        return tuple(item.row for item in self._resolve(self.bundle, source, OWNER, plan))

    def actual(self, year: data.Year, *, lines=None, anchors=PARSED, published: date | None = None,
               keep: bool = True) -> ModelRunV2:
        """One actual year: its house lines, its anchors and the rule that states why a year is not validated.

        The anchors are the parser's rows unless the caller states rows or none. `published`
        states the report's publication date on every line and anchor; the example supplies none.
        With `keep` false the run is returned unsaved, so the chain keeps the run it had.
        """
        report = Report(kind="annual", period_end=year.period_end, title=data.report_title(year), published=published)
        rows = tables.house_line_rows(self.identity, year, report=report) if lines is None else lines
        held = parsed_anchors(self.identity, year, published) if anchors == PARSED else anchors
        snapshot = with_tables(tables.actual_year_snapshot(self.identity, year, anchored=False),
                               **{LINES: rows, ANCHORS: held or ()})
        run = self.evaluate(AnnualFcf(), snapshot, tables.actual_year_assumptions(year), annual_fcf_reference(),
                            rules=(STATUS_RULE_BOUND,))
        return self.shown(run, (ACTUAL, year.label), keep)

    def projected(self, year: data.Year, *, lines=None, last_actual=RESOLVED, keep: bool = True) -> ModelRunV2:
        """One projected year. Year one reads the last actual year's status and closing balance by default.

        Year one is the year whose opening balances are dated at the effective date of the
        projected set, as the method recognises it. Years two to five read no predecessor.
        """
        if last_actual == RESOLVED:
            child = tables.projected_slice(self.identity, year)
            last_actual = (self.predecessors(data.ACTUAL_YEARS[-1], child, LAST_ACTUAL_YEAR,
                                             tables.LAST_ACTUAL_YEAR_OUTPUTS, nullable=True)
                           if year.opening_date == tables.projected_year_assumptions(year).effective_date else None)
        snapshot = with_tables(tables.projected_year_snapshot(self.identity, year),
                               **{name: rows for name, rows in ((LINES, lines), (LAST_ACTUAL_YEAR, last_actual))
                                  if rows is not None})
        run = self.evaluate(AnnualFcf(), snapshot, tables.projected_year_assumptions(year), annual_fcf_reference(),
                            rules=(STATUS_RULE_BOUND,))
        return self.shown(run, (PROJECTED, year.label), keep)

    def valuation(self, *, year_tables: dict[str, tuple[ObservationV2, ...]] | None = None,
                  keep: bool = True) -> ModelRunV2:
        """The valuation on the five projected years, each resolved from its saved run into its own table.

        Under decision 111 each year table is nullable and requests all 16 valuation outputs from its
        saved projected parent: a withheld output arrives as a null row with the parent's reason, so
        the chain needs no planner that names only the outputs a saved run states. `year_tables`
        replaces the rows of the tables it names, `annual_fcf_year_1` to `annual_fcf_year_5`.
        """
        child = tables.valuation_slice(self.identity)
        resolved = {
            f"annual_fcf_year_{number}": self.predecessors(
                year, child, f"annual_fcf_year_{number}", tables.VALUATION_OUTPUTS, nullable=True
            )
            for number, year in enumerate(data.PROJECTED_YEARS, 1)
        }
        snapshot = with_tables(tables.valuation_snapshot(self.identity), **(resolved | (year_tables or {})))
        run = self.evaluate(FcfValuation(), snapshot, tables.valuation_assumptions(), fcf_valuation_reference())
        return self.shown(run, VALUATION, keep)

    def yield_(self, *, annual_fcf=RESOLVED, market=None, share_counts=PARSED, keep: bool = True) -> ModelRunV2:
        """The yield on the latest actual year's results, the cutoff-date market rows and the anchored share counts.

        The annual FCF results are resolved from the saved latest actual year and the share counts
        are the parser's rows, unless the caller states rows for either.
        """
        last = data.ACTUAL_YEARS[-1]
        if annual_fcf == RESOLVED:
            annual_fcf = self.predecessors(last, tables.yield_slice(self.identity), ANNUAL_FCF_TABLE,
                                           tables.YIELD_OUTPUTS, nullable=True)
        if share_counts == PARSED:
            share_counts = share_count_rows(parsed_anchors(self.identity, last))
        snapshot = with_tables(tables.yield_snapshot(self.identity),
                               **{name: rows for name, rows in ((ANNUAL_FCF_TABLE, annual_fcf), (MARKET, market),
                                                               (SHARE_COUNTS, share_counts)) if rows is not None})
        run = self.evaluate(EquityFcfYield(), snapshot, tables.yield_assumptions(), equity_fcf_yield_reference())
        return self.shown(run, YIELD, keep)

    def all(self) -> "Chain":
        """The whole chain in order: three actual years, five projected years, the valuation and the yield."""
        for year in data.ACTUAL_YEARS:
            self.actual(year)
        for year in data.PROJECTED_YEARS:
            self.projected(year)
        self.valuation()
        self.yield_()
        return self
