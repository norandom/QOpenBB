"""Reconcile each scheduled change against original receipts before creating its mark."""

from collections import Counter
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, localcontext
from fractions import Fraction
from functools import cached_property

from ..verification import monitor as checker
from ..verification import monitor_dates
from . import changes, schedule
from .contracts import Failure, Request
from .evidence import Blocked, Checked, Mark, Observation, Operand, Ratio, Receipt
from .registry import Source

_PENDING = "0" * 64
_RATIOS = {"relative_pp", "return_pct", "indexed", "advancing_fraction"}


@dataclass(frozen=True)
class Evidence:
    sources: tuple[Source, ...]
    originals: tuple[Observation, ...]
    receipts: tuple[Receipt, ...]
    schedule: schedule.Schedule
    expected: monitor_dates.ExpectedDates

    @classmethod
    def resolve(cls, window, sources, rows, receipts):
        return cls(
            sources,
            rows,
            receipts,
            schedule.resolve(window, sources, rows, receipts),
            monitor_dates.reconstruct_dates(window, sources, rows, receipts),
        )

    @property
    def rows(self):
        return tuple(
            row
            for slot in self.schedule.slots
            for row in slot.point_in_time + slot.retrospective
        )

    @cached_property
    def expected_slots(self):
        slots = {}
        for slot in self.expected.slots:
            key = slot.instrument, slot.day
            slots[key] = None if key in slots else slot
        return slots

    @cached_property
    def actual_slots(self):
        return {(s.instrument, s.day): s for s in self.schedule.slots}

    def supported(self, keys, start, end):
        for key in keys:
            for day in (start, end):
                if day is None:
                    continue
                actual = self.actual_slots.get((key, day))
                independent = self.expected_slots.get((key, day))
                if not actual or not independent:
                    return False
                if bool(actual.retrospective) != independent.retrospective:
                    return False
                rows = actual.point_in_time + actual.retrospective
                if rows != (
                    (independent.observation,) if independent.observation else ()
                ):
                    return False
        return True

    @cached_property
    def dates_match(self):
        dates = self.schedule.dates
        return len(self.actual_slots) == len(self.schedule.slots) and (
            dates.sessions,
            dates.previous,
            dates.reason,
        ) == (
            self.expected.sessions,
            self.expected.previous,
            self.expected.reason,
        )


def _decimal(value):
    if value is None:
        return None
    with localcontext() as ctx:
        ctx.prec = len(str(abs(value.numerator))) + len(str(value.denominator)) * 4 + 10
        result = format(Decimal(value.numerator) / Decimal(value.denominator), "f")
    if len(result) <= 128 and Fraction(result) == value:
        return result
    return None


def _wire(method, value):
    if value is None:
        return None
    if method not in _RATIOS and (amount := _decimal(value)) is not None:
        return amount
    return Ratio(numerator=str(value.numerator), denominator=str(value.denominator))


def _label(method, value):
    if value is None:
        return None
    with localcontext() as ctx:
        # Keep enough guard digits to resolve a half-way boundary for any exact ratio.
        ctx.prec = len(str(abs(value.numerator))) + 2 * len(str(value.denominator)) + 20
        number = abs(Decimal(value.numerator)) / Decimal(value.denominator)
        places = 2
        while (
            method == "rate_bp" and number and number < Decimal("0.5").scaleb(-places)
        ):
            places += 1
        rounded = number.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    sign, direction = (
        ("+", "up") if value > 0 else ("-", "down") if value else ("", "flat")
    )
    return checker.Label(
        value, value, "native", places, sign + format(rounded, "f"), direction
    )


def _operand(row, method):
    factor = Fraction(row.scale)
    if method == "rate_bp":
        factor *= 100 if row.unit.casefold() == "percent" else 10_000
    return Operand(observation_key=row.key, amount=row.amount, factor=_decimal(factor))


def _expression(method, operands):
    terms = [
        o.amount if o.factor == "1" else f"({o.amount} × {o.factor})" for o in operands
    ]
    if len(terms) == 1:
        terms *= 2
    if len(terms) == 2 and method == "relative_pp":
        terms = [terms[0], terms[0], terms[1], terms[1]]
    if len(terms) == 4 and method == "relative_pp":
        a, b, c, d = terms
        return f"100 × ({b} / {a} − {d} / {c}) pp"
    if len(terms) != 2:
        return None
    a, b = terms
    if method == "indexed":
        return f"100 × {b} / {a}"
    if method == "return_pct":
        return f"100 × ({b} / {a} − 1) %"
    return f"{b} − {a}" + {"rate_bp": " bp", "points": " points"}.get(method, "")


class Publication:
    def __init__(self, request: Request):
        self.request = request
        self.findings = []
        self.failures = []
        self.cohorts = []

    def fail(self, keys, scope, code, retryable=False):
        self.failures.append(
            Failure(instruments=keys, scope=scope, code=code, retryable=retryable)
        )

    def publish(
        self,
        scope,
        key,
        measure,
        day,
        expected,
        value,
        rows,
        reason=None,
        expression=None,
        exclusions=(),
    ):
        method = expected.method
        mark = Mark(
            scope=scope,
            instrument=key,
            observed=day,
            measure=measure,
            revision=_PENDING,
        )
        operands = tuple(_operand(row, method) for row in rows)
        if not expression and not expected.reason:
            expression = _expression(method, operands)
        published = _wire(method, value)
        proof = checker.verify(
            expected, published, _label(method, value), scale="native"
        )
        if expected.value is not None and (not proof.passed or reason):
            self.fail((key,), scope, "consistency_defect")
        if value is not None and expected.value is None:
            self.fail((key,), scope, "consistency_defect")
        if expression and len(expression) > 512:
            reason = "expression_too_long"
            expression = None
        common = {
            "mark": mark,
            "method_id": method,
            "operands": operands,
            "exclusions": exclusions,
            "value": published,
            "independent": _wire(method, expected.value),
            "expression": expression,
            "residual": _decimal(proof.residual),
            "tolerance": "0",
        }
        reason = reason or proof.reason
        if reason or not operands or not expression:
            if proof.residual and common["residual"] is None:
                reason = (
                    f"{reason} (exact residual {proof.residual})"
                    if len(str(proof.residual)) < 400
                    else reason
                )
            self.findings.append(
                Blocked(**common, status="blocked", reason=reason or "missing_evidence")
            )
        else:
            self.findings.append(Checked(**common, status="checked"))

    def reconcile(self, evidence, keys, method, horizon, moves, end=None):
        dates = evidence.schedule.dates
        start = dates.previous if horizon == "previous" else dates.start
        end = end or dates.end
        scope = "history" if horizon != "comparison" else "comparison"
        measure = f"{horizon}.{method}" if scope == "history" else method
        expected, reason = _expected(
            evidence, keys, method, start, end, self.request.currency_mode
        )
        matches = [
            m for m in moves if (m.method, m.start, m.end) == (method, start, end)
        ]
        move = matches[0] if len(matches) == 1 else None
        if move is None or len(moves) != 1:
            reason = "missing_or_duplicate_match"
        elif (
            not evidence.dates_match
            or not evidence.supported(keys, start, end)
            or move.operands != expected.operands
        ):
            reason = "operand_mismatch"
        elif move.reason:
            reason = move.reason
        elif (
            expected.factors
            and tuple(Fraction(_operand(row, method).factor) for row in move.operands)
            != expected.factors
        ):
            reason = "factor_mismatch"
        if reason in (
            "operand_mismatch",
            "missing_or_duplicate_match",
            "factor_mismatch",
        ):
            self.fail(keys, scope, "consistency_defect")
        self.publish(
            scope,
            keys[0],
            measure,
            end or self.request.window.end,
            expected,
            move.value if move else None,
            expected.operands,
            reason,
        )


def _expected(evidence, keys, method, start, end, mode):
    dates = evidence.expected
    slots = evidence.expected_slots
    required = [
        slots.get((key, day)) for key in keys for day in dict.fromkeys((start, end))
    ]
    rows = tuple(s.observation for s in required if s and s.observation)
    reason = dates.reason
    if not reason and (not start or not end or len(rows) != len(required)):
        reason = "missing_endpoint"
    if method == "indexed" and not reason:
        # A matched path needs two compatible, positive initial prices even at its first mark.
        pair = tuple(s.candidate.key for s in evidence.sources)
        _, reason = _expected(evidence, pair, "relative_pp", start, start, mode)
    if reason:
        return checker.Expected(method, rows, (), None, reason), reason
    # A one-session window and the first indexed mark use the same observation twice.
    pair = rows if start != end else tuple(row for row in rows for _ in range(2))
    expected = checker.reconstruct(method, pair, local_returns=mode == "local_returns")
    return checker.Expected(
        method,
        rows,
        expected.factors if start != end else expected.factors[::2],
        expected.value,
        expected.reason,
    ), expected.reason


def history(publication, evidence):
    (source,) = evidence.sources
    methods = {
        "Percent": ("rate_bp",),
        "Decimal": ("rate_bp",),
        "Index": ("points", "return_pct"),
    }
    selected = methods.get(source.unit, ("native", "return_pct"))
    if source.unit.startswith("Index "):
        selected = methods["Index"]
    for method in selected:
        for horizon in ("window", "previous"):
            move = changes.change(
                method, evidence.rows, evidence.schedule.dates, horizon
            )
            publication.reconcile(
                evidence, (source.candidate.key,), method, horizon, (move,)
            )


def comparison(publication, evidence):
    request = publication.request
    keys = (request.selected, request.comparison)
    rows = tuple(
        tuple(r for r in evidence.rows if r.candidate.key == key) for key in keys
    )
    dates = evidence.schedule.dates
    result = changes.compare(*rows, dates, request.currency_mode)
    for key, path in zip(keys, (result.listing, result.benchmark), strict=True):
        counts = Counter(m.end for m in path)
        index = {m.end: m for m in path if counts[m.end] == 1}
        for day in dates.sessions:
            matches = (index[day],) if day in index else ()
            publication.reconcile(
                evidence, (key,), "indexed", "comparison", matches, day
            )
    publication.reconcile(
        evidence, keys, "relative_pp", "comparison", (result.relative,)
    )
