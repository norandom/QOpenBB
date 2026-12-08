"""The validation status of a fiscal year and the figures of its report checks, for `issuer_annual_fcf@1`.

This is a support module of `issuer_annual_fcf@1` and no method of its own. It
turns the report checks of `report_checks.py` into five outputs of the method:

- `line_check_residual`: the largest absolute residual of the supplied lines
  against their anchors, in the year's currency and scale.
- `line_check_code`: the worst tie code of those line checks.
- `operating_cash_flow_residual`: what the comparison of derived with reported
  operating cash flow leaves, signed, positive when the issuer reports more.
- `operating_cash_flow_code`: the tie code of that comparison.
- `validation_status`: 1 for "validated", 0 for "calculated, not validated".

A year is "validated" only when the anchors of its own annual report are
supplied, every check passes or is within rounding (decision 14), and both tie
codes are stated (decision 87). `checks_tie` says whether the checks hold. A
code that holds but cannot be stated, such as one judged in a rounding unit too
large for the result to state, is withheld with its reason, and the year is
then "calculated, not validated": a reader never sees status 1 beside a code
without a value. "Validated" says the year ties to the issuer's report; it does
not say the arithmetic was independently recalculated, which is what "verified"
means.

The report checks never withhold a calculated figure. A failed or unanchored
year keeps its FCF, and each residual that could be computed stays shown. A
residual or a code that could not be given has no value and states why: a tie
code other than 0 or 1, a missing one included, is a failed check, and a
missing status reads as not validated (decision 41). One line without a code
leaves the worst code without a value, because no code is invented for a
comparison that was not made. A projected year has no report, so it has none of
the five figures.

The status has no value in three cases: a projected year, a year the reading
withholds, and a year whose checks rest on more rows than a trace entry cites.
A consumer treats anything but the value 1 as not validated and never infers
the status from the codes.

Why a year is not validated is the text of one check outcome of warning
severity, `STATUS_RULE`, so that FCF stays visible: every fault, every missing
anchor, every line that fails, the comparison and a code that is withheld. The trace of
`line_check_residual` holds the residual of each checked figure, and the trace
of the comparison its terms. Each figure cites the supplied rows and the anchor
rows it rests on. Those rows name the report and its type and carry the
report's publication date when one was supplied, which is how a result built
on the year learns them.

Follows section 3 of design-annual-fcf.md and the accepted input-mapping.md
("Validation status and tie codes", "Where the detail of the checks travels").
"""

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any

from ...contracts.checks import CheckOutcome, RuleDescriptor
from ...contracts.common import parse_decimal
from ...contracts.inputs import AssumptionSet
from ...contracts.trace import TraceEntry, TraceValue
from ...contracts.v2.inputs import InputSnapshotV2
from ...contracts.v2.results import OutputContext
from ..protocol_v2 import CandidateOutputV2
from .annual_fcf_lines import YearReading, read_year
from .annual_fcf_reports import ANCHORS, HOUSE_LINES
from .report_checks import ROUNDING_UNIT, AnchorChecks, check_lines, checks_tie, compare_operating_cash_flow, is_tied
from .report_line_checks import label_of
from .report_ocf_comparison import DERIVED_OPERATING_CASH_FLOW, OcfComparison, lines_of_derived

LINE_RESIDUAL, LINE_CODE = "line_check_residual", "line_check_code"
OCF_RESIDUAL, OCF_CODE = "operating_cash_flow_residual", "operating_cash_flow_code"
STATUS = "validation_status"
# The outputs of the report checks, in the order the mapping lists them.
CHECKED = (LINE_RESIDUAL, LINE_CODE, OCF_RESIDUAL, OCF_CODE, STATUS)
_CODES = (LINE_CODE, OCF_CODE, STATUS)
# Status codes (decision 41). Any other value, and a missing one, reads as not validated.
VALIDATED, NOT_VALIDATED = Decimal(1), Decimal(0)
# The one rule whose outcome says why a year is not validated. It is a warning and no output
# requires it, so a year that does not tie keeps every figure.
STATUS_RULE = RuleDescriptor(rule_id="year_ties_to_annual_report_anchors", version="1", stage="postcondition",
                             severity="warning")
# The tables and the output the rule is bound with where the method is run.
RULE_INPUTS, RULE_OUTPUTS = (ANCHORS, HOUSE_LINES), (STATUS,)
# A reason or a description holds 4096 characters; the rest is room for the count of what is left out.
REASON_LIMIT = 4000
# A trace entry cites at most this many rows and states at most this many values.
MAX_CITED = 256
_PROJECTED = ("A projected year has no report to tie to, so it has no line check, no operating cash flow "
              "comparison and no validation status")
_EXPECTED = ("The anchors of the year's own annual report are supplied, and every supplied line and the operating "
             "cash flow comparison tie to them within the rounding band")
_NOT_VALIDATED = ("The year is calculated, not validated. Its FCF and every residual that could be computed stay "
                  "shown, and no figure is withheld for it")
_UNSTATABLE = "38 significant digits, 38 fractional places and a magnitude below 1E+38"
# One stated value of a trace: name, value, unit and power-of-ten scale.
_Value = tuple[str, Decimal, str, int]


@dataclass(frozen=True)
class _Figure:
    """One figure of the report checks before it is stated: its value, or why it has none, and its evidence."""

    output_id: str
    value: Decimal | None
    reason: str | None  # why the figure has no value
    expression: str
    terms: tuple[_Value, ...]  # the figures the expression names
    detail: tuple[_Value, ...]  # what the figure summarises, such as the residual of each line
    record_ids: tuple[str, ...]  # every supplied row and anchor row the figure rests on


def statable(value: Decimal) -> bool:
    """Whether the result contract can carry the value unchanged, by the contract's own check."""
    try:
        parse_decimal(value)
    except ValueError:
        return False
    return True


def listed(items: tuple[str, ...], limit: int = REASON_LIMIT) -> str:
    """Every item in one text of at most `limit` characters, with a count of what is left out."""
    kept: list[str] = []
    for item in items:
        if len("; ".join((*kept, item))) > limit:
            return "; ".join(kept or [item[:limit]]) + f"; and {len(items) - max(len(kept), 1)} more"
        kept.append(item)
    return "; ".join(kept)


def checked_outputs(reading: YearReading, inputs: InputSnapshotV2, assumptions: AssumptionSet, derived: Decimal | None,
                    money: OutputContext) -> tuple[dict[str, CandidateOutputV2], tuple[TraceEntry, ...]]:
    """The five outputs of the report checks of a readable year, by output, and their trace.

    `derived` is the method's own derived operating cash flow, or none when that figure is
    withheld; the comparison is then not judged. `money` is the context of an amount of the
    year: a flow over the fiscal year in the year's currency and scale. A code is stated over
    the same period without a currency.
    """
    if _is_projected(reading, inputs):
        return {name: CandidateOutputV2(output_id=name, value=None, reason=_PROJECTED, context=None)
                for name in CHECKED}, ()
    checks = check_lines(reading, inputs, assumptions)
    comparison = compare_operating_cash_flow(derived, reading, inputs, assumptions)
    code = OutputContext.model_validate(money.model_dump() | {"unit": "code", "currency": None, "scale": 0})
    outputs: dict[str, CandidateOutputV2] = {}
    trace: list[TraceEntry] = []
    for figure in _figures(checks, comparison, reading, inputs):
        if figure.reason is not None:
            outputs[figure.output_id] = CandidateOutputV2(output_id=figure.output_id, value=None, reason=figure.reason,
                                                          context=None)
            continue
        context = code if figure.output_id in _CODES else money
        outputs[figure.output_id] = CandidateOutputV2(output_id=figure.output_id, value=figure.value, context=context)
        trace.append(_trace(figure, money.currency))
    return outputs, tuple(trace)


def status_outcome(context: Any) -> CheckOutcome:
    """The outcome of `STATUS_RULE`: whether the year ties to its annual report anchors, and every reason it does not.

    `context` is the lifecycle's rule context: the snapshot, the assumptions and the candidate
    result, from which the method's own derived operating cash flow is taken.
    """
    inputs, assumptions = context.inputs, context.assumptions
    reading = read_year(inputs, assumptions)
    scope: dict[str, Any] = {"rule_id": STATUS_RULE.rule_id, "rule_version": STATUS_RULE.version,
                             "severity": STATUS_RULE.severity, "input_ids": RULE_INPUTS, "output_ids": RULE_OUTPUTS}
    if not reading.faults and _is_projected(reading, inputs):
        return CheckOutcome(**scope, status="not_applicable", explanation=_PROJECTED)
    stated = {item.output_id: item.value for item in context.candidate.outputs}
    checks = check_lines(reading, inputs, assumptions)
    comparison = compare_operating_cash_flow(stated.get(DERIVED_OPERATING_CASH_FLOW), reading, inputs, assumptions)
    figures = {figure.output_id: figure for figure in _figures(checks, comparison, reading, inputs)}
    # The status figure holds what the year is, also when its own trace is too long to state it.
    if figures[STATUS].value == VALIDATED:
        observed = (f"The {len(checks.lines)} supplied figures and the operating cash flow comparison tie to the "
                    f"anchors of report {checks.report_id}")
        return CheckOutcome(**scope, status="pass", observed=observed, expected=_EXPECTED)
    reasons = _reasons(checks, comparison)
    if checks_tie(checks, comparison):
        # The checks hold and a code cannot be stated: the year is not validated on a code nobody can read.
        reasons = tuple(figures[name].reason for name in (LINE_CODE, OCF_CODE) if figures[name].reason)
    return CheckOutcome(**scope, status="fail", observed=listed(reasons), expected=_EXPECTED, explanation=_NOT_VALIDATED)


def _is_projected(reading: YearReading, inputs: InputSnapshotV2) -> bool:
    """Whether the year is an analyst's projection. A readable year is projected or reported as a whole."""
    cited = set(reading.lines["net_income"].record_ids)
    return any(row.capture == "analyst_projection" for table in inputs.tables if table.table_id == HOUSE_LINES
               for row in table.rows if row.record_id in cited)


def _reasons(checks: AnchorChecks, comparison: OcfComparison) -> tuple[str, ...]:
    """Everything that keeps the year from tying, each named once."""
    reasons = list(checks.faults)
    if checks.missing:
        reasons.append(f"The minimum anchor set of the annual report lacks: {', '.join(checks.missing)}")
    unjudged = 0
    for check in checks.lines:
        label = label_of(check.line, check.balance_date)
        if check.code is None and check.residual is not None:
            unjudged += 1
        elif check.code is None and len(check.record_ids) != 1 and check.reason:
            # A line without any anchor is named with the missing anchors above.
            reasons.append(check.reason)
        elif check.code is not None and not is_tied(check.code):
            reasons.append(f"Line '{label}' differs from its anchor by {check.residual:f} and fails its check "
                           f"(code {check.code})")
    if unjudged:
        reasons.append(f"{unjudged} supplied figures are not judged: the anchors state no usable rounding unit")
    if comparison.code is None:
        # Without a usable rounding unit the comparison is not judged either, for the reason given once above.
        reasons += [comparison.reason] if comparison.reason and not (unjudged and comparison.residual is not None) else []
    elif not is_tied(comparison.code):
        reasons.append(f"The operating cash flow comparison leaves a residual of {comparison.residual:f}, which is "
                       f"beyond the rounding band (code {comparison.code})")
    return tuple(reasons)


def _figures(checks: AnchorChecks, comparison: OcfComparison, reading: YearReading,
             inputs: InputSnapshotV2) -> tuple[_Figure, ...]:
    """The five figures of the year's report checks, in the order of `CHECKED`.

    A figure that cannot be stated or traced in full carries the reason and is withheld by
    the caller. The status is 1 only when the checks tie and both codes are stated (decision 87).
    """
    anchors = {row.record_id: row for table in inputs.tables if table.table_id == ANCHORS for row in table.rows}
    unit: tuple[_Value, ...] = ()
    unit_rows: tuple[str, ...] = ()
    if checks.rounding_unit is not None:
        # In single currency units, so that the band reads the same whatever scale a line is supplied at.
        unit = ((ROUNDING_UNIT, checks.rounding_unit, "currency", 0),)
        unit_rows = tuple(record_id for record_id, row in sorted(anchors.items())
                          if row.metric_id == f"{ROUNDING_UNIT}@{checks.report_id}" and row.capture == "issuer_report"
                          and row.entity_id == dict(inputs.provenance.query).get("entity_id"))
    scales = {key: row.context.scale for key, row in anchors.items()}
    lines = _stated(_line_figures(checks, unit, unit_rows))
    compared = _stated(_comparison_figures(comparison, reading, scales, unit, unit_rows))
    codes = tuple((figure.output_id, figure.value, "code", 0) for figure in (lines[1], compared[1])
                  if figure.value is not None and figure.reason is None)
    validated = checks_tie(checks, comparison) and len(codes) == 2
    counts = (("missing_anchors", Decimal(len(checks.missing)), "count", 0),
              ("faults", Decimal(len(checks.faults)), "count", 0))
    status = _Figure(
        STATUS, VALIDATED if validated else NOT_VALIDATED, None,
        "1 (validated) when the anchors of the year's own annual report are supplied, every line check and the "
        "operating cash flow comparison passes or is within rounding and both codes are stated; otherwise 0 "
        "(calculated, not validated)",
        (), (*codes, *counts), tuple(dict.fromkeys((*lines[1].record_ids, *compared[1].record_ids))))
    return (*lines, *compared, *_stated((status,)))


def _stated(figures: tuple[_Figure, ...]) -> tuple[_Figure, ...]:
    """The figures, each with the reason it is not shown when it cannot be stated exactly or traced in full."""
    return tuple(figure if figure.reason else replace(figure, reason=_untraceable(figure)) for figure in figures)


def _line_figures(checks: AnchorChecks, unit: tuple[_Value, ...], unit_rows: tuple[str, ...]) -> tuple[_Figure, _Figure]:
    """The largest absolute residual of the line checks and their worst code."""
    scale = checks.scale or 0
    labelled = tuple((label_of(check.line, check.balance_date), check) for check in checks.lines)
    cited = tuple(dict.fromkeys(record_id for check in checks.lines for record_id in check.record_ids))
    residuals = tuple((label, check.residual, "currency", scale) for label, check in labelled
                      if check.residual is not None)
    # `copy_abs` and a comparison are exact; `abs` would round to the precision of the decimal context.
    largest = max((value.copy_abs() for _, value, _, _ in residuals), default=None)
    none_compared = (f"No supplied figure of the year could be compared with an anchor of report "
                     f"'{checks.report_id}', so the line checks have no residual")
    residual = _Figure(
        LINE_RESIDUAL, largest, None if residuals else none_compared,
        "largest absolute residual of the supplied figures against their anchors; each residual is the anchor "
        "less the supplied figure, in statement sign", (), residuals, cited)
    codes = tuple((label, Decimal(check.code), "code", 0) for label, check in labelled if check.code is not None)
    unjudged = tuple(label for label, check in labelled if check.code is None)
    not_judged = (f"The line checks have no worst code, which reads as a failed check: {len(unjudged)} of "
                  f"{len(checks.lines)} supplied figures were not judged: ")
    code = _Figure(
        LINE_CODE, None if unjudged else max((value for _, value, _, _ in codes), default=None),
        not_judged + listed(unjudged, REASON_LIMIT - len(not_judged)) if unjudged or not codes else None,
        "worst tie code of the line checks: 0 pass, 1 within rounding, 2 fail; each residual is judged in the "
        "rounding unit of the anchors", unit, codes, (*cited, *unit_rows))
    return residual, code


def _comparison_figures(comparison: OcfComparison, reading: YearReading, scales: dict[str, int],
                        unit: tuple[_Value, ...], unit_rows: tuple[str, ...]) -> tuple[_Figure, _Figure]:
    """The residual of the operating cash flow comparison and its tie code."""
    scale = reading.scale or 0
    # An anchor is stated as printed, at the scale of its row; the derived figure and a zero at the year's.
    terms = tuple((term.name, term.value, "currency", scales[term.record_ids[0]] if term.record_ids else scale)
                  for term in comparison.terms)
    detail: tuple[_Value, ...] = ()
    if comparison.without_named_items is not None and comparison.figures is not None:
        detail = (("reported_less_derived_before_named_items", comparison.without_named_items, "currency", scale),
                  ("rounded_figures", Decimal(comparison.figures), "count", 0))
    derived = (record_id for line in lines_of_derived(reading.lines) for record_id in line.record_ids)
    cited = tuple(dict.fromkeys((*derived, *(record_id for term in comparison.terms for record_id in term.record_ids))))
    residual = _Figure(
        OCF_RESIDUAL, comparison.residual, None if comparison.residual is not None else comparison.reason,
        "reported operating cash flow - derived operating cash flow - finance cost added back - current tax expense "
        "- income taxes paid + dividends received classified in investing, each in statement sign", terms, detail, cited)
    judged: tuple[_Value, ...] = ()
    if comparison.residual is not None:
        judged = ((OCF_RESIDUAL, comparison.residual, "currency", scale), *unit, *detail[1:])
    code = _Figure(
        OCF_CODE, None if comparison.code is None else Decimal(comparison.code),
        None if comparison.code is not None else comparison.reason,
        "tie code of the operating cash flow comparison: 0 pass, 1 within rounding, 2 fail; the residual is judged "
        "in the rounding unit with half a unit for each rounded figure of the identity", judged, (), (*cited, *unit_rows))
    return residual, code


def _untraceable(figure: _Figure) -> str | None:
    """Why a figure with a value is not shown: it is stated exactly and traced in full, or not at all."""
    for what, count in (("rows", len(figure.record_ids)), ("values", len(figure.detail)), ("terms", len(figure.terms))):
        if count > MAX_CITED:
            return (f"Output '{figure.output_id}' rests on {count} {what} and a trace states at most {MAX_CITED}, "
                    "so it cannot be traced and is not shown")
    for name, value, _, _ in ((figure.output_id, figure.value, "", 0), *figure.terms, *figure.detail):
        if value is not None and not statable(value):
            what = "" if name == figure.output_id else f"its term '{name}' of "
            return (f"Output '{figure.output_id}' is withheld because {what}{value:f} cannot be stated exactly as a "
                    f"financial decimal: {_UNSTATABLE}")
    return None


def _trace(figure: _Figure, currency: str | None) -> TraceEntry:
    """The evidence of one figure of the checks: its terms, what it summarises and the rows it rests on."""
    def stated(values: tuple[_Value, ...]) -> tuple[TraceValue, ...]:
        return tuple(TraceValue(name=name, value=value, unit=unit, scale=scale,
                                currency=currency if unit == "currency" else None)
                     for name, value, unit, scale in values)

    return TraceEntry(
        trace_id=f"trace-{figure.output_id}", formula_id=f"issuer_annual_fcf.{figure.output_id}", formula_version="1",
        expression=figure.expression, output_id=figure.output_id, input_ids=RULE_INPUTS,
        source_record_ids=figure.record_ids, substitutions=stated(figure.terms),
        intermediate_values=stated(figure.detail),
    )
