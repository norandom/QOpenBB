"""Chained v2 valuation and yield runs through real predecessor resolution and deterministic replay.

This integration suite exercises the registered v2 modeling path
(`installed_issuer_methods()`, `installed_slice_tables()`, `open_resolved_orchestrator()`)
under `equity_evidence@2` (owner decisions 113 to 115), with real `FileEvidenceStore`,
real `FileRunStore`, real multiprocessing child processes, and reopening through
`GET /modeling/v2/runs/{run_id}` (requirements 4.4, 4.5, 6.3, 6.5; design-annual-fcf.md
decisions 24, 27, 45, 72, 83, 87, 94, 95, 111, 113 to 115).

Evidence bundle scope and parent evaluation:
- One synthetic `equity_evidence@2` `EvidenceBundle` is saved in `FileEvidenceStore` holding
  the example listing (`SYNA.TEST` / `SYNTHETIC-ISSUER-A`, ordinary share class, IFRS, XTS,
  consolidated perimeter) and the cutoff-date market facts (`closing_price.ordinary` = 7.60
  and `provider_market_capitalization` = 765, dated directly via `published_at`).
- When `bundle.report_facts` is empty, `share_counts` resolves empty: the chained yield child
  verifies `parent_share` and `parent_fcf` from FY2025 predecessor rows (keeping FCF visible
  without market value, requirement 4.4), withholds `equity_market_value`, `share_count_note`
  and `equity_fcf_yield` with `"market value missing"`, and withholds
  `provider_market_capitalization_difference` with `"A required output was withheld"` (decision 83).
- When `bundle.report_facts` carries `IssuerReportFact` share counts (`capture="issuer_report"`),
  the real yield child resolves `share_counts` and all listed share classes of the issuer from
  the bundle (closing open points 1 and 2 of `input-mapping.md`), verifying `equity_market_value`,
  `parent_share`, `parent_fcf`, `equity_fcf_yield`, `share_count_note` and
  `provider_market_capitalization_difference` for both single-class and two-class issuers while
  keeping `provider_market_capitalization` out of `equity_market_value` and yield traces.

Decision 111 nullability:
- All three predecessor table kinds (`last_actual_year`, `annual_fcf_year_1` to
  `annual_fcf_year_5`, and `annual_fcf`) are declared nullable in `installed_slice_tables()`, so
  a withheld parent output arrives as a null `house_verified` row carrying the parent's reason
  and the child withholds naming that cause without needing a stated-only planner.
"""

from datetime import UTC, date, datetime
from decimal import Decimal as D
from pathlib import Path

import pytest
from fixtures import issuer_example_chain as chain
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from fixtures.issuer_example_rows import Identity, Report
from pydantic import ValidationError
from qopenbb_data.modeling.contracts.equity_capture import IssuerReportFact, ProviderFact
from qopenbb_data.modeling.contracts.equity_evidence import EvidenceBundle, ListingProfile
from qopenbb_data.modeling.contracts.inputs import Assumption, AssumptionSet, EvaluationCutoff
from qopenbb_data.modeling.contracts.results import VerificationEvidence
from qopenbb_data.modeling.contracts.v2 import (
    EvaluationRequestV2,
    ModelRunV2,
    ObservationV2,
    OutputResultV2,
    PredecessorReference,
    ResolvedSource,
)
from qopenbb_data.modeling.models.issuer.annual_fcf_status import STATUS_RULE
from qopenbb_data.modeling.models.issuer.equity_fcf_yield_outputs import (
    DIFFERENCE,
    MARKET_VALUE,
    NOTE,
    OUTPUT_IDS as YIELD_OUTPUTS,
    PARENT_FCF,
    PARENT_SHARE,
    YIELD,
)
from qopenbb_data.modeling.models.issuer.fcf_valuation import OUTPUT_IDS as VALUATION_OUTPUTS
from qopenbb_data.modeling.models.issuer.fcf_valuation_outputs import NOTES as VALUATION_NOTES
from qopenbb_data.modeling.models.protocol_v2 import CandidateResultV2
from qopenbb_data.modeling.service import bootstrap, execution
from qopenbb_data.modeling.service.evidence_store import FileEvidenceStore
from qopenbb_data.modeling.service.execution import CapacityGate
from qopenbb_data.modeling.service.issuer_bootstrap import installed_issuer_methods
from qopenbb_data.modeling.service.ports import Principal
from qopenbb_data.modeling.service.predecessor_rows import PredecessorRefused, PredecessorResolver
from qopenbb_data.modeling.service.resolved_orchestrator import (
    EVIDENCE_DIRECTORY,
    ResolvedOrchestrator,
    installed_slice_tables,
    open_resolved_orchestrator,
)
from qopenbb_data.modeling.service.run_store import FileRunStore
from qopenbb_data.modeling.validation.lifecycle import evaluate_run
from test_model_identity import ENV
from test_v2_discovery_and_run_reader import envelope, exchange, signed

OWNER = Principal(subject="owner-1")
OTHER = Principal(subject="owner-2")
ANNUAL_FCF = ("issuer_annual_fcf", "1")
VALUATION = ("issuer_fcf_valuation", "1")
EQUITY_YIELD = ("issuer_equity_fcf_yield", "1")
IDENTITY = tables.EXAMPLE_IDENTITY
Y2, Y3 = data.ACTUAL_YEARS[1], data.ACTUAL_YEARS[2]
P1, P2, P3, P4, P5 = data.PROJECTED_YEARS
YEAR_TABLES = tuple(f"annual_fcf_year_{number}" for number in range(1, 6))
VALUATION_DATE = date(2025, 12, 31)
CREATED_AT = datetime(2026, 4, 1, 9, 0, tzinfo=UTC)
V2_CLASSES = {"candidate_class": CandidateResultV2, "output_class": OutputResultV2, "run_class": ModelRunV2}
QUOTE_ID = "quote.synthetic-ordinary-close"
QUOTE_DIGEST = "1" * 64


def _synthetic_bundle(
    identity: Identity = IDENTITY,
    symbol: str = "SYNA",
    *,
    extra_listings: tuple[ListingProfile, ...] = (),
    extra_provider_facts: tuple[ProviderFact, ...] = (),
    report_facts: tuple[IssuerReportFact, ...] = (),
    provider_cap_value: D = data.PROVIDER_MARKET_CAPITALIZATION,
) -> EvidenceBundle:
    """One synthetic `equity_evidence@2` bundle holding listings, market facts and optional report facts."""
    base = chain.bundle_of(identity, symbol=symbol)
    observed = identity.cutoff.observation_date
    stamped = identity.cutoff.decision_at
    shared = {
        "entity_id": identity.entity_id,
        "statement": "market",
        "currency": data.CURRENCY,
        "sign": "additive",
        "period_kind": "balance_date",
        "period_end": observed,
        "perimeter": "issuer_consolidated",
        "share_class": data.SHARE_CLASS,
        "retrieved_at": stamped,
        "provider": "synthetic_market",
        "endpoint": "closing_quote",
        "query": (("symbol", symbol),),
        "response_digest": QUOTE_DIGEST,
        "report_id": QUOTE_ID,
        "published_at": stamped,
    }
    price = ProviderFact(
        metric_id=f"closing_price.{data.SHARE_CLASS}",
        original_label="closing_price",
        value=data.CLOSING_PRICE,
        unit="currency_per_share",
        scale=0,
        quantity="rate",
        **shared,
    )
    provider_cap = ProviderFact(
        metric_id="provider_market_capitalization",
        original_label="provider_market_capitalization",
        value=provider_cap_value,
        unit="currency",
        scale=data.SCALE,
        quantity="stock",
        **shared,
    )
    document = base.model_dump()
    document["listings"] = (*document["listings"], *(item.model_dump() for item in extra_listings))
    document["provider_facts"] = (
        price.model_dump(), provider_cap.model_dump(), *(item.model_dump() for item in extra_provider_facts),
    )
    document["report_facts"] = tuple(item.model_dump() for item in report_facts)
    return EvidenceBundle.model_validate(document)


def _share_count_report_fact(
    identity: Identity,
    share_class: str,
    shares_millions: D,
    *,
    page: int = 210,
    published_at: datetime | None = None,
) -> IssuerReportFact:
    report_id = tables.annual_report(Y3).report_id
    return IssuerReportFact(
        entity_id=identity.entity_id,
        metric_id=f"shares_outstanding.{share_class}@{report_id}",
        report_id=report_id,
        report_type="annual",
        statement="supplementary",
        value=shares_millions,
        unit="shares",
        currency=None,
        scale=data.SCALE,
        basis="balance",
        quantity="stock",
        period_kind="balance_date",
        period_start=None,
        period_end=Y3.period_end,
        fiscal_period=Y3.label,
        perimeter="issuer_consolidated",
        share_class=share_class,
        report_title=data.report_title(Y3),
        page=page,
        published_at=published_at,
    )


def _output(run: ModelRunV2, output_id: str) -> OutputResultV2:
    return next(item for item in run.outputs if item.output_id == output_id)


def _table(run: ModelRunV2, table_id: str):
    return next(item for item in run.inputs.tables if item.table_id == table_id)


def _output_fingerprints(run: ModelRunV2) -> dict[str, str]:
    return {
        output.output_id: VerificationEvidence.fingerprint_output(output, run.trace, run.checks)
        for output in run.outputs
    }


def _predecessor_refs(
    identity: Identity,
    year: data.Year,
    run: ModelRunV2,
    table_id: str,
    output_ids: tuple[str, ...],
    *,
    carry_withheld: bool = True,
) -> tuple[PredecessorReference, ...]:
    """Build PredecessorReferences citing a saved annual FCF run; carry withheld_reason under decision 111."""
    refs = []
    for name in output_ids:
        output = _output(run, name)
        reason = output.reason if carry_withheld and output.status == "withheld" else None
        refs.append(
            tables.predecessor_reference(
                identity,
                year,
                table_id=table_id,
                output_id=name,
                run_id=run.run_id,
                fingerprint=chain.fingerprint_of(run, name),
                withheld_reason=reason,
            )
        )
    return tuple(refs)


def _make_run_root(path: Path) -> Path:
    root = path / "runs"
    root.mkdir(mode=0o700)
    (root / "v2").mkdir(mode=0o700)
    return root


def _evaluate_and_save_annual_fcf(
    run_root: Path,
    snapshot,
    assumptions,
    *,
    owner: Principal = OWNER,
    use_reference: bool = True,
) -> ModelRunV2:
    """Evaluate `issuer_annual_fcf@1` using the registered binding and persist the run in `FileRunStore`."""
    registry, bindings = installed_issuer_methods()
    model = registry.resolve(*ANNUAL_FCF)
    binding = bindings[ANNUAL_FCF]
    run = evaluate_run(
        model.describe(),
        snapshot,
        assumptions,
        run_id="0" * 32,
        owner_id=owner.subject,
        created_at=CREATED_AT,
        rules=binding.rules,
        calculate=lambda inputs, assumption_set, eligible: model.calculate(inputs, assumption_set),
        reference=binding.reference if use_reference else None,
        **V2_CLASSES,
    )
    store = FileRunStore(run_root / "v2", ModelRunV2)
    saved_id = store.save(run, owner)
    return store.get(saved_id, owner)


def _resolve_last_actual(
    run_root: Path,
    bundle: EvidenceBundle,
    identity: Identity,
    actual_run: ModelRunV2,
    *,
    carry_withheld: bool = True,
) -> tuple[ObservationV2, ...]:
    """Resolve `last_actual_year` predecessor rows through `PredecessorResolver` with the installed table plan."""
    registry, _ = installed_issuer_methods()
    resolver = PredecessorResolver(FileRunStore(run_root), FileRunStore(run_root / "v2", ModelRunV2), registry)
    refs = _predecessor_refs(
        identity, Y3, actual_run, "last_actual_year", tables.LAST_ACTUAL_YEAR_OUTPUTS,
        carry_withheld=carry_withheld,
    )
    source = ResolvedSource(bundle_id=bundle.bundle_id, slice=tables.projected_slice(identity, P1), predecessors=refs)
    return tuple(item.row for item in resolver(bundle, source, OWNER, installed_slice_tables()[ANNUAL_FCF]))


def _seed_workspace(run_root: Path, identity: Identity = IDENTITY) -> tuple[EvidenceBundle, dict[str, ModelRunV2]]:
    """Save the synthetic bundle and the six registered annual FCF parent runs (FY2025 and P1 to P5)."""
    bundle = _synthetic_bundle(identity)
    FileEvidenceStore(run_root / EVIDENCE_DIRECTORY).save(bundle, OWNER)
    parents: dict[str, ModelRunV2] = {}

    fy2025_snapshot = chain.with_tables(
        tables.actual_year_snapshot(identity, Y3, anchored=False),
        anchors=chain.parsed_anchors(identity, Y3),
    )
    parents[Y3.label] = _evaluate_and_save_annual_fcf(run_root, fy2025_snapshot, tables.actual_year_assumptions(Y3))

    last_actual_rows = _resolve_last_actual(run_root, bundle, identity, parents[Y3.label])
    for year in data.PROJECTED_YEARS:
        base_snapshot = tables.projected_year_snapshot(identity, year)
        snapshot = (
            chain.with_tables(base_snapshot, last_actual_year=last_actual_rows)
            if year.opening_date == tables.projected_year_assumptions(year).effective_date
            else base_snapshot
        )
        parents[year.label] = _evaluate_and_save_annual_fcf(
            run_root, snapshot, tables.projected_year_assumptions(year)
        )
    return bundle, parents


def _valuation_request(
    bundle: EvidenceBundle,
    parents: dict[str, ModelRunV2],
    identity: Identity = IDENTITY,
    *,
    carry_withheld: bool = True,
) -> EvaluationRequestV2:
    predecessors = tuple(
        ref
        for number, year in enumerate(data.PROJECTED_YEARS, 1)
        for ref in _predecessor_refs(
            identity, year, parents[year.label], f"annual_fcf_year_{number}", tables.VALUATION_OUTPUTS,
            carry_withheld=carry_withheld,
        )
    )
    return EvaluationRequestV2(
        model_id=VALUATION[0],
        method_version=VALUATION[1],
        assumptions=tables.valuation_assumptions(),
        resolved=ResolvedSource(
            bundle_id=bundle.bundle_id, slice=tables.valuation_slice(identity), predecessors=predecessors
        ),
    )


def _yield_request(
    bundle: EvidenceBundle,
    actual_run: ModelRunV2,
    identity: Identity = IDENTITY,
    *,
    carry_withheld: bool = True,
) -> EvaluationRequestV2:
    # The caller/plan supplies the latest completed fiscal year (FY2025) because the yield has no staleness check.
    predecessors = _predecessor_refs(
        identity, Y3, actual_run, "annual_fcf", tables.YIELD_OUTPUTS, carry_withheld=carry_withheld
    )
    return EvaluationRequestV2(
        model_id=EQUITY_YIELD[0],
        method_version=EQUITY_YIELD[1],
        assumptions=tables.yield_assumptions(),
        resolved=ResolvedSource(
            bundle_id=bundle.bundle_id, slice=tables.yield_slice(identity), predecessors=predecessors
        ),
    )


def _reopen_via_http(monkeypatch, run_root: Path, run_id: str, subject: str = OWNER.subject) -> tuple[int, bytes]:
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("QOPENBB_MODEL_RUN_DIR", str(run_root))
    app = bootstrap.create_app()
    return exchange(app, "GET", f"/modeling/v2/runs/{run_id}", signed(subject))


def _refuse_children(monkeypatch) -> None:
    def no_child(*args, **kwargs):
        raise AssertionError("a child process must not start when predecessor resolution refuses a parent")

    monkeypatch.setattr(execution.ModelExecutor, "_execute", no_child)


def _v2_files(run_root: Path) -> list[str]:
    directory = run_root / "v2"
    return sorted(path.name for path in directory.iterdir()) if directory.exists() else []


@pytest.fixture(scope="module")
def chained_run(tmp_path_factory):
    """One shared workspace with saved bundle, registered annual FCF parents, and real chained child runs."""
    run_root = _make_run_root(tmp_path_factory.mktemp("chained-v2"))
    bundle, parents = _seed_workspace(run_root)
    orchestrator = open_resolved_orchestrator(run_root, CapacityGate())
    val_req = _valuation_request(bundle, parents)
    yld_req = _yield_request(bundle, parents[Y3.label])
    valuation = orchestrator.evaluate(val_req, OWNER)
    yield_run = orchestrator.evaluate(yld_req, OWNER)
    return {
        "run_root": run_root,
        "bundle": bundle,
        "parents": parents,
        "orchestrator": orchestrator,
        "valuation_request": val_req,
        "yield_request": yld_req,
        "valuation": valuation,
        "yield": yield_run,
    }


def test_saved_bundle_and_registered_annual_fcf_parents_establish_decision_94_chain_base(chained_run):
    run_root, bundle, parents = chained_run["run_root"], chained_run["bundle"], chained_run["parents"]
    stored_bundle = FileEvidenceStore(run_root / EVIDENCE_DIRECTORY).load(bundle.bundle_id, OWNER)
    assert stored_bundle == bundle
    listing = stored_bundle.listing(IDENTITY.listing_id)
    assert (listing.listing_id, listing.entity_id, listing.share_class, listing.fiscal_year_end) == (
        "SYNA.TEST", "SYNTHETIC-ISSUER-A", "ordinary", VALUATION_DATE
    )
    assert (listing.accounting_standard, listing.trading_currency, listing.reporting_currency) == ("ifrs", "XTS", "XTS")
    assert (listing.session_timezone, listing.perimeter) == ("UTC", "issuer_consolidated")
    assert stored_bundle.report_facts == ()
    assert {fact.metric_id: fact.value for fact in stored_bundle.provider_facts} == {
        "closing_price.ordinary": D("7.60"),
        "provider_market_capitalization": D(765),
    }
    assert all(fact.statement == "market" for fact in stored_bundle.provider_facts)

    # FY2025 is verified and validated with bound STATUS_RULE passing.
    fy2025 = parents[Y3.label]
    assert (_output(fy2025, "fcf").value, _output(fy2025, "fcf").status) == (D(54), "verified")
    assert (_output(fy2025, "validation_status").value, _output(fy2025, "validation_status").status) == (D(1), "verified")
    assert [(check.rule_id, check.status) for check in fy2025.checks] == [(STATUS_RULE.rule_id, "pass")]

    # Projected years 1 to 5 verify at the example's FCF and bind to the valuation date (decision 94).
    expected_fcf = [D(55), D(58), D(61), D(63), D(68)]
    for year, fcf in zip(data.PROJECTED_YEARS, expected_fcf, strict=True):
        run = parents[year.label]
        assert (_output(run, "fcf").value, _output(run, "fcf").status) == (fcf, "verified")
        assert [(check.rule_id, check.status) for check in run.checks] == [(STATUS_RULE.rule_id, "not_applicable")]
    assumption_keys = {(parents[year.label].assumptions.version, parents[year.label].assumptions.effective_date)
                       for year in data.PROJECTED_YEARS}
    assert assumption_keys == {(data.ASSUMPTION_IDENTITY, VALUATION_DATE)}
    assert tables.valuation_assumptions().effective_date == VALUATION_DATE
    assert [year.label for year in data.PROJECTED_YEARS if year.opening_date == VALUATION_DATE] == [P1.label]

    p1_last = _table(parents[P1.label], "last_actual_year").rows
    assert {row.metric_id: row.value for row in p1_last} == {
        "issuer_annual_fcf.validation_status": D(1),
        "issuer_annual_fcf.closing_operating_working_capital": D(112),
    }
    assert {row.source_record_id for row in p1_last} == {
        chain.fingerprint_of(fy2025, name) for name in tables.LAST_ACTUAL_YEAR_OUTPUTS
    }
    for later in data.PROJECTED_YEARS[1:]:
        assert _table(parents[later.label], "last_actual_year").rows == ()


def test_chained_valuation_runs_in_real_child_cites_predecessor_rows_and_reopens(monkeypatch, chained_run):
    run_root, parents, run = chained_run["run_root"], chained_run["parents"], chained_run["valuation"]
    assert type(run) is ModelRunV2 and run.owner_id == OWNER.subject
    assert tuple(output.output_id for output in run.outputs) == VALUATION_OUTPUTS
    assert {output.status for output in run.outputs} == {"verified"}
    assert {entry.status for entry in run.verification} == {"match"}

    values = chain.values_of(run)
    assert [values[f"equity_cash_flow_year_{n}"] for n in range(1, 6)] == [D(55), D(68), D(61), D(53), D(68)]
    assert values["year_six_equity_cash_flow"] == D("74.68")
    assert values["terminal_value"].quantize(D("0.01")) == D("1066.86")
    assert values["present_value_explicit_years"].quantize(D("0.01")) == D("236.54")
    assert values["present_value_terminal_value"].quantize(D("0.01")) == D("693.38")
    assert values["equity_value"].quantize(D("0.01")) == D("939.92")
    assert _output(run, "equity_value").context.period_end == VALUATION_DATE
    assert all(isinstance(values[note], str) and values[note] for note in VALUATION_NOTES)

    # Every year table is nullable and carries 16 resolved house_verified rows citing the saved parent run.
    predecessor_ids: set[str] = set()
    for number, year in enumerate(data.PROJECTED_YEARS, 1):
        saved_parent = parents[year.label]
        table = _table(run, YEAR_TABLES[number - 1])
        assert table.nullable is True
        assert {row.metric_id for row in table.rows} == {f"issuer_annual_fcf.{name}" for name in tables.VALUATION_OUTPUTS}
        assert {(row.category, row.capture, row.entity_id, row.observation_date, row.published_at)
                for row in table.rows} == {("house_verified", None, IDENTITY.listing_id, IDENTITY.cutoff.observation_date, None)}
        assert {(row.context.fiscal_period, row.context.period_end) for row in table.rows} == {
            (year.label, year.period_end)
        }
        assert {row.source_record_id for row in table.rows} == {
            chain.fingerprint_of(saved_parent, name) for name in tables.VALUATION_OUTPUTS
        }
        assert all(saved_parent.run_id not in row.model_dump_json() for row in table.rows)
        predecessor_ids |= {row.record_id for row in table.rows}

    # Every trace entry cites only resolved house_verified predecessor rows (notes cite assumptions only).
    for entry in run.trace:
        assert set(entry.source_record_ids) <= predecessor_ids
        if entry.output_id not in VALUATION_NOTES:
            assert entry.source_record_ids, entry.output_id

    # Reopening byte-identically from FileRunStore and via GET /modeling/v2/runs/{run_id}.
    stored = FileRunStore(run_root / "v2", ModelRunV2).get(run.run_id, OWNER)
    assert stored.model_dump_json() == run.model_dump_json()
    status, body = _reopen_via_http(monkeypatch, run_root, run.run_id, OWNER.subject)
    assert status == 200 and ModelRunV2.model_validate_json(body) == run
    foreign = _reopen_via_http(monkeypatch, run_root, run.run_id, OTHER.subject)
    assert envelope(foreign)[0] == 404


def test_chained_yield_runs_in_real_child_verifies_parent_fcf_and_withholds_on_missing_share_counts(
    monkeypatch, chained_run
):
    # Share counts require `issuer_report` rows (mapping open point 1), which a committed bundle
    # cannot carry today. `_resolve_v2` therefore emits `share_counts` empty; parent FCF stays
    # verified (requirement 4.4) while the yield withholds with "market value missing".
    run_root, parents, run = chained_run["run_root"], chained_run["parents"], chained_run["yield"]
    fy2025 = parents[Y3.label]
    assert type(run) is ModelRunV2 and run.owner_id == OWNER.subject
    assert tuple(output.output_id for output in run.outputs) == YIELD_OUTPUTS
    assert tuple(table.table_id for table in run.inputs.tables) == ("annual_fcf", "market", "share_counts")

    annual_fcf = _table(run, "annual_fcf")
    assert annual_fcf.nullable is True
    assert {row.metric_id for row in annual_fcf.rows} == {f"issuer_annual_fcf.{name}" for name in tables.YIELD_OUTPUTS}
    assert {(row.category, row.capture, row.entity_id, row.observation_date, row.context.fiscal_period, row.published_at)
            for row in annual_fcf.rows} == {("house_verified", None, IDENTITY.listing_id, Y3.period_end, Y3.label, None)}
    assert {row.source_record_id for row in annual_fcf.rows} == {
        chain.fingerprint_of(fy2025, name) for name in tables.YIELD_OUTPUTS
    }

    market = _table(run, "market")
    assert market.nullable is False
    by_metric = {row.metric_id: row for row in market.rows}
    assert set(by_metric) == {"closing_price.ordinary", "provider_market_capitalization"}
    price = by_metric["closing_price.ordinary"]
    assert (price.value, price.context.unit, price.context.scale, price.context.quantity) == (
        D("7.60"), "currency_per_share", 0, "rate"
    )
    assert (price.capture, price.entity_id, price.observation_date, price.published_at) == (
        "provider_api", IDENTITY.entity_id, IDENTITY.cutoff.observation_date, IDENTITY.cutoff.decision_at
    )
    cap = by_metric["provider_market_capitalization"]
    assert (cap.value, cap.context.unit, cap.context.scale, cap.context.quantity) == (
        D(765), "currency", 6, "stock"
    )
    assert (cap.capture, cap.entity_id, cap.observation_date, cap.published_at) == (
        "provider_api", IDENTITY.entity_id, IDENTITY.cutoff.observation_date, IDENTITY.cutoff.decision_at
    )

    share_counts = _table(run, "share_counts")
    assert share_counts.rows == () and share_counts.nullable is False
    assert dict(run.inputs.provenance.query)["table.share_counts"] == installed_slice_tables()[EQUITY_YIELD][2].describe()

    # Requirement 4.4: FCF and parent share verify and remain visible without market value.
    assert (_output(run, PARENT_SHARE).value, _output(run, PARENT_SHARE).status) == (D("0.95"), "verified")
    assert (_output(run, PARENT_FCF).value, _output(run, PARENT_FCF).status) == (D("51.3"), "verified")
    assert {entry.output_id: entry.status for entry in run.verification if entry.output_id in (PARENT_SHARE, PARENT_FCF)} == {
        PARENT_SHARE: "match", PARENT_FCF: "match"
    }
    predecessor_ids = {row.record_id for row in annual_fcf.rows}
    for name in (PARENT_SHARE, PARENT_FCF):
        cited = set(chain.cited(run, name))
        assert cited and cited <= predecessor_ids
    # Decisions 27 and 83: provider_market_capitalization never substitutes for house market value or enters traces.
    assert all(cap.record_id not in entry.source_record_ids for entry in run.trace)

    # Market outputs and yield withhold specifically for missing anchored share counts;
    # `provider_market_capitalization_difference` declares `required_output_ids=(equity_market_value,)`
    # (decision 83), so the lifecycle withholds it with "A required output was withheld".
    for name in (MARKET_VALUE, NOTE, YIELD):
        out = _output(run, name)
        assert (out.value, out.status) == (None, "withheld")
        reason = out.reason or ""
        assert "market value missing" in reason, (name, reason)
        assert "table 'share_counts' holds no share count that is read" in reason, (name, reason)
        assert "Method requires a subset-aware calculator" not in reason
        assert "A required input table is absent" not in reason
        assert "currency_per_share" not in reason
    diff = _output(run, DIFFERENCE)
    assert (diff.value, diff.status, diff.reason) == (None, "withheld", "A required output was withheld")

    stored = FileRunStore(run_root / "v2", ModelRunV2).get(run.run_id, OWNER)
    assert stored.model_dump_json() == run.model_dump_json()
    status, body = _reopen_via_http(monkeypatch, run_root, run.run_id, OWNER.subject)
    assert status == 200 and ModelRunV2.model_validate_json(body) == run
    foreign = _reopen_via_http(monkeypatch, run_root, run.run_id, OTHER.subject)
    assert envelope(foreign)[0] == 404


def test_replaying_valuation_and_yield_produces_identical_input_and_output_fingerprints_with_no_network(chained_run):
    # `open_resolved_orchestrator` holds only FileEvidenceStore and FileRunStore (zero network/acquisition client).
    run_root = chained_run["run_root"]
    bundle = chained_run["bundle"]
    parents = chained_run["parents"]
    orchestrator = chained_run["orchestrator"]
    assert isinstance(orchestrator._evidence, FileEvidenceStore)

    val_first, yld_first = chained_run["valuation"], chained_run["yield"]
    val_replay = orchestrator.evaluate(chained_run["valuation_request"], OWNER)
    yld_replay = orchestrator.evaluate(chained_run["yield_request"], OWNER)

    for first, replay in ((val_first, val_replay), (yld_first, yld_replay)):
        assert replay.run_id != first.run_id
        assert replay.inputs.fingerprint() == first.inputs.fingerprint()
        assert replay.inputs == first.inputs
        assert _output_fingerprints(replay) == _output_fingerprints(first)
        assert {entry.output_id: entry.output_fingerprint for entry in replay.verification} == _output_fingerprints(first)

    # Review 10.1 note 8: duplicating a parent run assigns a new parent run_id, yet the predecessor
    # record ID hashes without run_id, so the child's input and output fingerprints stay identical.
    store = FileRunStore(run_root / "v2", ModelRunV2)
    orig_p1 = parents[P1.label]
    dup_p1_id = store.save(orig_p1, OWNER)
    assert dup_p1_id != orig_p1.run_id
    dup_parents = parents | {P1.label: store.get(dup_p1_id, OWNER)}
    val_from_dup = orchestrator.evaluate(_valuation_request(bundle, dup_parents), OWNER)
    assert val_from_dup.run_id not in {val_first.run_id, val_replay.run_id}
    assert val_from_dup.inputs.fingerprint() == val_first.inputs.fingerprint()
    assert _output_fingerprints(val_from_dup) == _output_fingerprints(val_first)


def test_decision_111_withheld_net_borrowing_propagates_as_null_row_into_real_valuation_child(tmp_path):
    run_root = _make_run_root(tmp_path)
    bundle, parents = _seed_workspace(run_root)
    p2_without_borrowing = chain.with_tables(
        tables.projected_year_snapshot(IDENTITY, P2),
        house_lines=chain.without_line(tables.projected_line_rows(IDENTITY, P2), "net_borrowing"),
    )
    saved_p2 = _evaluate_and_save_annual_fcf(run_root, p2_without_borrowing, tables.projected_year_assumptions(P2))
    net_borrowing = _output(saved_p2, "net_borrowing")
    assert (_output(saved_p2, "fcf").value, _output(saved_p2, "fcf").status) == (D(58), "verified")
    assert (net_borrowing.value, net_borrowing.status) == (None, "withheld") and net_borrowing.reason

    updated_parents = parents | {P2.label: saved_p2}
    orchestrator = open_resolved_orchestrator(run_root, CapacityGate())
    valuation = orchestrator.evaluate(_valuation_request(bundle, updated_parents), OWNER)

    year2_rows = _table(valuation, "annual_fcf_year_2").rows
    assert len(year2_rows) == len(tables.VALUATION_OUTPUTS)
    (null_row,) = [row for row in year2_rows if row.metric_id == "issuer_annual_fcf.net_borrowing"]
    assert (null_row.category, null_row.capture, null_row.value, null_row.withheld_reason) == (
        "house_verified", None, None, net_borrowing.reason
    )
    assert null_row.source_record_id == chain.fingerprint_of(saved_p2, "net_borrowing")

    expected_cause = f"Line 'net_borrowing' of projected year 2 is withheld: {net_borrowing.reason}"
    assert {output.status for output in valuation.outputs} == {"withheld"}
    assert all(output.value is None and expected_cause in (output.reason or "") for output in valuation.outputs)


def test_decision_111_withheld_fy2025_propagates_as_null_rows_into_real_yield_child_and_year_one(tmp_path):
    run_root = _make_run_root(tmp_path)
    bundle = _synthetic_bundle()
    FileEvidenceStore(run_root / EVIDENCE_DIRECTORY).save(bundle, OWNER)

    # Missing required house line `capex_ppe` withholds every FY2025 output, including fcf, status, and closing OWC.
    broken_fy2025 = chain.with_tables(
        tables.actual_year_snapshot(IDENTITY, Y3, anchored=False),
        house_lines=chain.without_line(tables.house_line_rows(IDENTITY, Y3), "capex_ppe"),
        anchors=chain.parsed_anchors(IDENTITY, Y3),
    )
    saved_fy2025 = _evaluate_and_save_annual_fcf(run_root, broken_fy2025, tables.actual_year_assumptions(Y3))
    fcf_out = _output(saved_fy2025, "fcf")
    status_out = _output(saved_fy2025, "validation_status")
    closing_out = _output(saved_fy2025, "closing_operating_working_capital")
    assert all(out.status == "withheld" and "capex_ppe" in (out.reason or "")
               for out in (fcf_out, status_out, closing_out))

    # 1. Real chained yield child receives 4 null rows in `annual_fcf` and names all three withholding causes.
    orchestrator = open_resolved_orchestrator(run_root, CapacityGate())
    yield_run = orchestrator.evaluate(_yield_request(bundle, saved_fy2025), OWNER)
    annual_rows = _table(yield_run, "annual_fcf").rows
    assert len(annual_rows) == len(tables.YIELD_OUTPUTS)
    assert all(row.category == "house_verified" and row.value is None and row.withheld_reason for row in annual_rows)
    yield_out = _output(yield_run, YIELD)
    assert (yield_out.value, yield_out.status) == (None, "withheld")
    reason = yield_out.reason or ""
    assert f"FCF withheld: the annual FCF method withholds 'fcf', 'net_income', 'net_income_nci' of {Y3.label}: {fcf_out.reason}" in reason
    assert f"year not validated: the validation status of {Y3.label} is null: {status_out.reason}" in reason
    assert "market value missing: table 'share_counts' holds no share count that is read" in reason

    # 2. Forecast year 1 resolves null rows into `last_actual_year` via the installed plan without PredecessorRefused.
    last_actual_nulls = _resolve_last_actual(run_root, bundle, IDENTITY, saved_fy2025)
    assert len(last_actual_nulls) == 2
    by_line = {row.metric_id.partition(".")[2]: row for row in last_actual_nulls}
    assert (by_line["validation_status"].value, by_line["validation_status"].withheld_reason) == (None, status_out.reason)
    assert (by_line["closing_operating_working_capital"].value,
            by_line["closing_operating_working_capital"].withheld_reason) == (None, closing_out.reason)

    p1_snapshot = chain.with_tables(
        tables.projected_year_snapshot(IDENTITY, P1),
        last_actual_year=last_actual_nulls,
    )
    p1_run = _evaluate_and_save_annual_fcf(run_root, p1_snapshot, tables.projected_year_assumptions(P1))
    assert {output.status for output in p1_run.outputs} == {"withheld"}
    assert all(
        f"the status of the last actual year {Y3.label} has no value ({status_out.reason})" in (output.reason or "")
        and f"'issuer_annual_fcf.closing_operating_working_capital' of {Y3.label} has no value ({closing_out.reason})"
        in (output.reason or "")
        for output in p1_run.outputs
    )


def _assert_refused_before_child(orchestrator: ResolvedOrchestrator, run_root: Path, request: EvaluationRequestV2,
                                 expected_code: str, gate: CapacityGate) -> None:
    before = _v2_files(run_root)
    with pytest.raises(PredecessorRefused) as refused:
        orchestrator.evaluate(request, OWNER)
    assert refused.value.code == expected_code
    assert _v2_files(run_root) == before
    # Capacity slot must be released after resolution refusal.
    gate.admit()
    gate.release()


def test_unverified_parent_is_refused_before_any_child_starts(monkeypatch, tmp_path):
    run_root = _make_run_root(tmp_path)
    bundle = _synthetic_bundle()
    FileEvidenceStore(run_root / EVIDENCE_DIRECTORY).save(bundle, OWNER)
    fy2025_snapshot = chain.with_tables(
        tables.actual_year_snapshot(IDENTITY, Y3, anchored=False),
        anchors=chain.parsed_anchors(IDENTITY, Y3),
    )
    unverified = _evaluate_and_save_annual_fcf(
        run_root, fy2025_snapshot, tables.actual_year_assumptions(Y3), use_reference=False
    )
    assert _output(unverified, "fcf").status == "unverified"

    gate = CapacityGate()
    orchestrator = open_resolved_orchestrator(run_root, gate)
    _refuse_children(monkeypatch)
    _assert_refused_before_child(orchestrator, run_root, _yield_request(bundle, unverified), "parent_unverified", gate)


def test_withheld_parent_without_withheld_reason_is_refused_before_any_child_starts(monkeypatch, tmp_path):
    run_root = _make_run_root(tmp_path)
    bundle, parents = _seed_workspace(run_root)
    p2_without_borrowing = chain.with_tables(
        tables.projected_year_snapshot(IDENTITY, P2),
        house_lines=chain.without_line(tables.projected_line_rows(IDENTITY, P2), "net_borrowing"),
    )
    saved_p2 = _evaluate_and_save_annual_fcf(run_root, p2_without_borrowing, tables.projected_year_assumptions(P2))
    updated_parents = parents | {P2.label: saved_p2}

    gate = CapacityGate()
    orchestrator = open_resolved_orchestrator(run_root, gate)
    _refuse_children(monkeypatch)
    req = _valuation_request(bundle, updated_parents, carry_withheld=False)
    _assert_refused_before_child(orchestrator, run_root, req, "parent_withheld", gate)


def test_parent_from_another_bundle_is_refused_before_any_child_starts(monkeypatch, tmp_path):
    run_root = _make_run_root(tmp_path)
    bundle = _synthetic_bundle()
    FileEvidenceStore(run_root / EVIDENCE_DIRECTORY).save(bundle, OWNER)

    other_identity = Identity(
        bundle_id="bundle-other-synthetic-issuer-a",
        frozen_at=IDENTITY.frozen_at,
        cutoff=IDENTITY.cutoff,
        entity_id=IDENTITY.entity_id,
        listing_id=IDENTITY.listing_id,
    )
    other_snapshot = chain.with_tables(
        tables.actual_year_snapshot(other_identity, Y3, anchored=False),
        anchors=chain.parsed_anchors(other_identity, Y3),
    )
    other_parent = _evaluate_and_save_annual_fcf(run_root, other_snapshot, tables.actual_year_assumptions(Y3))

    gate = CapacityGate()
    orchestrator = open_resolved_orchestrator(run_root, gate)
    _refuse_children(monkeypatch)
    # Reference cites the child bundle's slice, but the saved parent run records `other_identity.bundle_id`.
    _assert_refused_before_child(orchestrator, run_root, _yield_request(bundle, other_parent), "parent_source", gate)


@pytest.mark.parametrize("mismatch", ["other-fiscal-year", "other-listing", "other-cutoff"])
def test_parent_of_another_slice_is_refused_before_any_child_starts(monkeypatch, tmp_path, mismatch):
    run_root = _make_run_root(tmp_path)
    bundle = _synthetic_bundle()
    FileEvidenceStore(run_root / EVIDENCE_DIRECTORY).save(bundle, OWNER)

    gate = CapacityGate()
    orchestrator = open_resolved_orchestrator(run_root, gate)
    _refuse_children(monkeypatch)

    if mismatch == "other-fiscal-year":
        # Run evaluated on FY2024 but referenced under FY2025 parent_slice.
        fy2024_snapshot = chain.with_tables(
            tables.actual_year_snapshot(IDENTITY, Y2, anchored=False),
            anchors=chain.parsed_anchors(IDENTITY, Y2),
        )
        fy2024_parent = _evaluate_and_save_annual_fcf(run_root, fy2024_snapshot, tables.actual_year_assumptions(Y2))
        req = _yield_request(bundle, fy2024_parent)
    elif mismatch == "other-listing":
        fy2025_snapshot = chain.with_tables(
            tables.actual_year_snapshot(IDENTITY, Y3, anchored=False),
            anchors=chain.parsed_anchors(IDENTITY, Y3),
        )
        fy2025_parent = _evaluate_and_save_annual_fcf(run_root, fy2025_snapshot, tables.actual_year_assumptions(Y3))
        foreign_identity = Identity(
            bundle_id=IDENTITY.bundle_id,
            frozen_at=IDENTITY.frozen_at,
            cutoff=IDENTITY.cutoff,
            entity_id="SYNTHETIC-ISSUER-B",
            listing_id="SYNB.TEST",
        )
        foreign_refs = _predecessor_refs(foreign_identity, Y3, fy2025_parent, "annual_fcf", tables.YIELD_OUTPUTS)
        req = EvaluationRequestV2(
            model_id=EQUITY_YIELD[0],
            method_version=EQUITY_YIELD[1],
            assumptions=tables.yield_assumptions(),
            resolved=ResolvedSource(
                bundle_id=bundle.bundle_id, slice=tables.yield_slice(IDENTITY), predecessors=foreign_refs
            ),
        )
    else:
        fy2025_snapshot = chain.with_tables(
            tables.actual_year_snapshot(IDENTITY, Y3, anchored=False),
            anchors=chain.parsed_anchors(IDENTITY, Y3),
        )
        fy2025_parent = _evaluate_and_save_annual_fcf(run_root, fy2025_snapshot, tables.actual_year_assumptions(Y3))
        earlier = datetime(2026, 3, 31, 15, 0, tzinfo=UTC)
        other_cutoff_identity = Identity(
            bundle_id=IDENTITY.bundle_id,
            frozen_at=IDENTITY.frozen_at,
            cutoff=EvaluationCutoff(
                observation_date=date(2026, 3, 31),
                decision_at=earlier,
                evaluated_at=earlier,
                session_timezone="UTC",
            ),
            entity_id=IDENTITY.entity_id,
            listing_id=IDENTITY.listing_id,
        )
        other_cutoff_refs = _predecessor_refs(
            other_cutoff_identity, Y3, fy2025_parent, "annual_fcf", tables.YIELD_OUTPUTS
        )
        req = EvaluationRequestV2(
            model_id=EQUITY_YIELD[0],
            method_version=EQUITY_YIELD[1],
            assumptions=tables.yield_assumptions(),
            resolved=ResolvedSource(
                bundle_id=bundle.bundle_id, slice=tables.yield_slice(IDENTITY), predecessors=other_cutoff_refs
            ),
        )
    _assert_refused_before_child(orchestrator, run_root, req, "parent_slice", gate)


def test_parent_with_mismatched_output_fingerprint_is_refused_before_any_child_starts(monkeypatch, tmp_path):
    run_root = _make_run_root(tmp_path)
    bundle = _synthetic_bundle()
    FileEvidenceStore(run_root / EVIDENCE_DIRECTORY).save(bundle, OWNER)
    fy2025_snapshot = chain.with_tables(
        tables.actual_year_snapshot(IDENTITY, Y3, anchored=False),
        anchors=chain.parsed_anchors(IDENTITY, Y3),
    )
    parent = _evaluate_and_save_annual_fcf(run_root, fy2025_snapshot, tables.actual_year_assumptions(Y3))
    tampered_refs = tuple(
        tables.predecessor_reference(
            IDENTITY, Y3, table_id="annual_fcf", output_id=name, run_id=parent.run_id, fingerprint="0" * 64
        )
        for name in tables.YIELD_OUTPUTS
    )
    req = EvaluationRequestV2(
        model_id=EQUITY_YIELD[0],
        method_version=EQUITY_YIELD[1],
        assumptions=tables.yield_assumptions(),
        resolved=ResolvedSource(
            bundle_id=bundle.bundle_id, slice=tables.yield_slice(IDENTITY), predecessors=tampered_refs
        ),
    )

    gate = CapacityGate()
    orchestrator = open_resolved_orchestrator(run_root, gate)
    _refuse_children(monkeypatch)
    _assert_refused_before_child(orchestrator, run_root, req, "parent_fingerprint", gate)


class _RedatedV2Runs:
    """Test-only run reader that serves saved v2 runs with cited rows stamped after the cutoff."""

    def __init__(self, store: FileRunStore, published_at: datetime) -> None:
        self._store = store
        self._published_at = published_at

    def get(self, run_id: str, principal: Principal) -> ModelRunV2:
        run = self._store.get(run_id, principal)
        redated_tables = tuple(
            table.model_copy(
                update={"rows": tuple(row.model_copy(update={"published_at": self._published_at}) for row in table.rows)}
            )
            for table in run.inputs.tables
        )
        return run.model_copy(update={"inputs": run.inputs.model_copy(update={"tables": redated_tables})})


def test_parent_citing_post_cutoff_publication_is_refused_by_contract_and_resolver(monkeypatch, tmp_path):
    run_root = _make_run_root(tmp_path)
    bundle = _synthetic_bundle()
    FileEvidenceStore(run_root / EVIDENCE_DIRECTORY).save(bundle, OWNER)

    # First: InputSnapshotV2 itself rejects a row dated after decision_at (decision 45).
    post_cutoff_report = Report(
        kind="annual", period_end=Y3.period_end, title=data.report_title(Y3), published=date(2026, 4, 1)
    )
    with pytest.raises(ValidationError, match="dated after the decision instant"):
        tables.actual_year_snapshot(IDENTITY, Y3, report=post_cutoff_report)

    # Second: defense-in-depth PredecessorResolver check through ResolvedOrchestrator refuses a
    # parent whose cited row carries a publication timestamp after the child's decision_at.
    on_time_report = Report(
        kind="annual", period_end=Y3.period_end, title=data.report_title(Y3), published=date(2026, 2, 20)
    )
    fy2025_snapshot = chain.with_tables(
        tables.actual_year_snapshot(IDENTITY, Y3, anchored=False, report=on_time_report),
        anchors=chain.parsed_anchors(IDENTITY, Y3, published=date(2026, 2, 20)),
    )
    parent = _evaluate_and_save_annual_fcf(run_root, fy2025_snapshot, tables.actual_year_assumptions(Y3))
    registry, bindings = installed_issuer_methods()
    gate = CapacityGate()
    redated_resolver = PredecessorResolver(
        FileRunStore(run_root),
        _RedatedV2Runs(FileRunStore(run_root / "v2", ModelRunV2), datetime(2026, 4, 1, 0, 0, tzinfo=UTC)),
        registry,
    )
    orchestrator = ResolvedOrchestrator(
        registry,
        bindings,
        installed_slice_tables(),
        FileEvidenceStore(run_root / EVIDENCE_DIRECTORY),
        run_root,
        gate=gate,
        predecessor_rows=redated_resolver,
    )
    _refuse_children(monkeypatch)
    _assert_refused_before_child(orchestrator, run_root, _yield_request(bundle, parent), "parent_availability", gate)


def test_parent_saved_under_another_owner_is_refused_before_any_child_starts(monkeypatch, tmp_path):
    run_root = _make_run_root(tmp_path)
    bundle = _synthetic_bundle()
    FileEvidenceStore(run_root / EVIDENCE_DIRECTORY).save(bundle, OWNER)
    fy2025_snapshot = chain.with_tables(
        tables.actual_year_snapshot(IDENTITY, Y3, anchored=False),
        anchors=chain.parsed_anchors(IDENTITY, Y3),
    )
    foreign_owner_parent = _evaluate_and_save_annual_fcf(
        run_root, fy2025_snapshot, tables.actual_year_assumptions(Y3), owner=OTHER
    )

    gate = CapacityGate()
    orchestrator = open_resolved_orchestrator(run_root, gate)
    _refuse_children(monkeypatch)
    _assert_refused_before_child(
        orchestrator, run_root, _yield_request(bundle, foreign_owner_parent), "parent_not_found", gate
    )


def test_chained_yield_runs_in_real_child_with_bundle_share_counts_and_verifies_end_to_end(monkeypatch, tmp_path):
    """Decision 114: real-child `issuer_equity_fcf_yield@1` resolves `IssuerReportFact` share counts from the bundle."""
    run_root = _make_run_root(tmp_path)
    ordinary_shares = _share_count_report_fact(IDENTITY, data.SHARE_CLASS, D(100))
    bundle = _synthetic_bundle(report_facts=(ordinary_shares,))
    FileEvidenceStore(run_root / EVIDENCE_DIRECTORY).save(bundle, OWNER)

    fy2025_snapshot = chain.with_tables(
        tables.actual_year_snapshot(IDENTITY, Y3, anchored=False),
        anchors=chain.parsed_anchors(IDENTITY, Y3),
    )
    fy2025 = _evaluate_and_save_annual_fcf(run_root, fy2025_snapshot, tables.actual_year_assumptions(Y3))

    orchestrator = open_resolved_orchestrator(run_root, CapacityGate())
    req = _yield_request(bundle, fy2025)
    run = orchestrator.evaluate(req, OWNER)
    assert type(run) is ModelRunV2 and run.owner_id == OWNER.subject
    assert {output.status for output in run.outputs} == {"verified"}
    assert {entry.status for entry in run.verification} == {"match"}

    assert _output(run, MARKET_VALUE).value == D(760)
    assert (_output(run, MARKET_VALUE).context.currency, _output(run, MARKET_VALUE).context.scale) == (
        data.CURRENCY, data.SCALE,
    )
    assert _output(run, PARENT_SHARE).value == D("0.95")
    assert _output(run, PARENT_FCF).value == D("51.3")
    assert _output(run, YIELD).value == D("6.75")
    assert _output(run, DIFFERENCE).value == D(5)
    note = _output(run, NOTE).value
    assert isinstance(note, str) and data.SHARE_CLASS in note and tables.annual_report(Y3).report_id in note

    share_counts = _table(run, "share_counts")
    (count_row,) = share_counts.rows
    assert (count_row.capture, count_row.category, count_row.source_record_id) == (
        "issuer_report", "raw", tables.annual_report(Y3).report_id,
    )
    assert count_row.transformations[0].transformation_id == "issuer_report_citation"

    # Decisions 27 and 83: provider market capitalization enters only the comparison output's trace.
    cap_row = next(row for row in _table(run, "market").rows if row.metric_id == "provider_market_capitalization")
    assert cap_row.record_id not in set(chain.cited(run, MARKET_VALUE))
    assert cap_row.record_id not in set(chain.cited(run, YIELD))
    assert cap_row.record_id in set(chain.cited(run, DIFFERENCE))

    # Deterministic replay and signed HTTP reopening.
    replay = orchestrator.evaluate(req, OWNER)
    assert replay.run_id != run.run_id
    assert replay.inputs.fingerprint() == run.inputs.fingerprint()
    assert _output_fingerprints(replay) == _output_fingerprints(run)
    status, body = _reopen_via_http(monkeypatch, run_root, run.run_id, OWNER.subject)
    assert status == 200 and ModelRunV2.model_validate_json(body) == run


def test_chained_yield_values_two_listed_share_classes_from_one_bundle_end_to_end(tmp_path):
    """Decision 114 / input-mapping open point 2: `issuer_market_values` exposes all listed share classes."""
    run_root = _make_run_root(tmp_path)
    base_listing = chain.bundle_of(IDENTITY).listing(IDENTITY.listing_id)
    pref_listing = ListingProfile.model_validate(
        base_listing.model_dump() | {"listing_id": "SYNAP.TEST", "symbol": "SYNAP", "share_class": "preference"}
    )
    pref_price = ProviderFact(
        entity_id=IDENTITY.entity_id,
        metric_id="closing_price.preference",
        statement="market",
        original_label="closing_price",
        value=D("8.00"),
        unit="currency_per_share",
        currency=data.CURRENCY,
        scale=0,
        sign="additive",
        quantity="rate",
        period_kind="balance_date",
        period_end=IDENTITY.cutoff.observation_date,
        perimeter="issuer_consolidated",
        share_class="preference",
        retrieved_at=IDENTITY.cutoff.decision_at,
        provider="synthetic_market",
        endpoint="closing_quote",
        query=(("symbol", "SYNAP"),),
        response_digest="2" * 64,
        report_id="quote.synthetic-preference-close",
        published_at=IDENTITY.cutoff.decision_at,
    )
    ordinary_shares = _share_count_report_fact(IDENTITY, "ordinary", D(100), page=210)
    pref_shares = _share_count_report_fact(IDENTITY, "preference", D(25), page=210)
    # 100m * 7.60 + 25m * 8.00 = 760m + 200m = 960m; provider cap 965m => diff +5m; yield = 100 * 51.3 / 960 = 5.34375%.
    bundle = _synthetic_bundle(
        extra_listings=(pref_listing,),
        extra_provider_facts=(pref_price,),
        report_facts=(ordinary_shares, pref_shares),
        provider_cap_value=D(965),
    )
    FileEvidenceStore(run_root / EVIDENCE_DIRECTORY).save(bundle, OWNER)

    fy2025_snapshot = chain.with_tables(
        tables.actual_year_snapshot(IDENTITY, Y3, anchored=False),
        anchors=chain.parsed_anchors(IDENTITY, Y3),
    )
    fy2025 = _evaluate_and_save_annual_fcf(run_root, fy2025_snapshot, tables.actual_year_assumptions(Y3))

    last = tables.annual_report(Y3)
    two_class_assumptions = AssumptionSet(
        version=f"share-classes.{last.report_id}",
        effective_date=last.period_end,
        assumptions=(
            Assumption(
                assumption_id="listed.ordinary", value_type="boolean", value=True,
                origin="user_supplied", rationale="Ordinary class is listed", author=data.AUTHOR,
            ),
            Assumption(
                assumption_id="listed.preference", value_type="boolean", value=True,
                origin="user_supplied", rationale="Preference class is listed", author=data.AUTHOR,
            ),
        ),
    )
    predecessors = _predecessor_refs(IDENTITY, Y3, fy2025, "annual_fcf", tables.YIELD_OUTPUTS)
    req = EvaluationRequestV2(
        model_id=EQUITY_YIELD[0],
        method_version=EQUITY_YIELD[1],
        assumptions=two_class_assumptions,
        resolved=ResolvedSource(
            bundle_id=bundle.bundle_id, slice=tables.yield_slice(IDENTITY), predecessors=predecessors,
        ),
    )

    orchestrator = open_resolved_orchestrator(run_root, CapacityGate())
    run = orchestrator.evaluate(req, OWNER)
    assert type(run) is ModelRunV2
    assert {output.status for output in run.outputs} == {"verified"}
    assert {entry.status for entry in run.verification} == {"match"}

    assert {row.metric_id for row in _table(run, "market").rows} == {
        "closing_price.ordinary", "closing_price.preference", "provider_market_capitalization",
    }
    assert {row.metric_id for row in _table(run, "share_counts").rows} == {
        f"shares_outstanding.ordinary@{last.report_id}",
        f"shares_outstanding.preference@{last.report_id}",
    }
    assert dict(run.inputs.provenance.query)["market_rows"] == "the issuer's listed share classes on observation_date"

    assert _output(run, MARKET_VALUE).value == D(960)
    assert _output(run, PARENT_SHARE).value == D("0.95")
    assert _output(run, PARENT_FCF).value == D("51.3")
    assert _output(run, YIELD).value == D("5.34375")
    assert _output(run, DIFFERENCE).value == D(5)
    note = _output(run, NOTE).value
    assert isinstance(note, str) and "ordinary" in note and "preference" in note

    cap_row = next(row for row in _table(run, "market").rows if row.metric_id == "provider_market_capitalization")
    assert cap_row.record_id not in set(chain.cited(run, MARKET_VALUE))
    assert cap_row.record_id not in set(chain.cited(run, YIELD))
    assert cap_row.record_id in set(chain.cited(run, DIFFERENCE))
