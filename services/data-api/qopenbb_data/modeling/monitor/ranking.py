"""Publish only watchlist partitions that reconcile to the frozen visible universe."""

from fractions import Fraction

from ..verification.monitor import Expected
from ..verification.monitor_groups import reconstruct_group
from . import cohorts
from .evidence import Missing
from .reconciliation import Evidence, Publication


def ranking(publication: Publication, evidence: Evidence, stale: frozenset[str]):
    request = publication.request
    first = evidence.sources[0]
    group = cohorts.Group(
        universe="watchlist",
        members=tuple(s.candidate.key for s in evidence.sources),
        instrument_type=first.candidate.instrument_type,
        horizon=request.horizon,
        basis=first.basis,
        currency_mode=request.currency_mode,
        currency=first.currency,
    )
    dates = evidence.schedule.dates
    start = dates.previous if group.horizon == "previous" else dates.start
    # Group reconstruction indexes slots by identity and day. Reject a missing
    # or repeated endpoint before that lookup can hide an ambiguous match.
    if not evidence.dates_match or not evidence.supported(
        group.members, start, dates.end
    ):
        publication.fail(group.members, "cohort", "consistency_defect")
        return
    result = cohorts.breadth(group, evidence.rows, dates, stale)
    expected = reconstruct_group(
        group,
        request.window,
        evidence.sources,
        evidence.originals,
        evidence.receipts,
        stale,
    )
    if expected is None and isinstance(result, Missing):
        publication.fail(
            group.members,
            "cohort",
            evidence.schedule.dates.reason or "missing_endpoints",
        )
        return
    if not expected or not expected.matches(result):
        publication.fail(group.members, "cohort", "consistency_defect")
        return
    publication.cohorts.append(result.cohort)
    for move, check in zip(result.ranks, expected.ranked, strict=True):
        publication.publish(
            "cohort",
            move.operands[0].candidate.key,
            "return_pct",
            move.end,
            check,
            move.value,
            move.operands,
        )
    _counts(publication, result, expected)


def _counts(publication, result, expected):
    rows = tuple(row for move in result.ranks for row in move.operands)
    key = f"watchlist:{result.selection.instrument_type}"
    counts = (result.advancing, result.unchanged, result.declining, result.excluded)
    measures = ("advancing", "unchanged", "declining", "excluded", "advancing_fraction")
    for method, value, independent in zip(
        measures,
        (*counts, result.advancing_fraction),
        (*expected.counts, expected.advancing_fraction),
        strict=True,
    ):
        if method == "advancing_fraction":
            expression = f"{result.advancing} / {result.denominator}"
        elif method == "excluded":
            expression = f"{len(result.selection.members)} − {result.denominator}"
        else:
            expression = f"count({method}) = {value} of {result.denominator}"
        reason = None if rows else "no_eligible_members"
        target = Expected(
            method, rows, (), None if reason else Fraction(independent), reason
        )
        publication.publish(
            "cohort",
            key,
            method,
            result.cohort.end,
            target,
            None if reason else Fraction(value),
            rows,
            reason,
            expression,
            result.cohort.exclusions,
        )
