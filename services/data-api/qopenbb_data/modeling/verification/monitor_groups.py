"""Rebuild market breadth and sector areas from frozen membership and receipts."""

from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from typing import Protocol, Self

from ..monitor.contracts import Window
from ..monitor.evidence import Listing, Missing, Observation, Receipt
from .monitor import Expected, reconstruct
from .monitor_dates import Source, reconstruct_dates


class Selection(Protocol):
    universe: str
    members: tuple[str, ...]
    instrument_type: str
    horizon: str
    basis: str
    currency_mode: str
    currency: str

    def model_copy(self, *, update: dict) -> Self: ...


@dataclass(frozen=True)
class ExpectedAreas:
    measure: str
    classification_date: date
    receipt: str
    horizon: str
    tiles: tuple[tuple[str, str, Fraction, Fraction], ...]
    omitted_weight: Fraction

    def matches(self, finding) -> bool:
        return (
            not isinstance(finding, Missing)
            and self.measure == finding.measure
            and self.classification_date == finding.classification_date
            and self.receipt == finding.receipt
            and self.horizon == finding.horizon
            and self.omitted_weight == finding.omitted_weight
            and self.tiles
            == tuple(
                (tile.instrument, tile.sector, tile.area, tile.return_pct)
                for tile in finding.tiles
            )
        )


@dataclass(frozen=True)
class ExpectedGroup:
    selection: Selection
    start: date
    end: date
    membership: str | None
    ranked: tuple[Expected, ...]
    exclusions: tuple[tuple[str, str], ...]

    @property
    def included(self):
        return tuple(move.operands[0].candidate.key for move in self.ranked)

    @property
    def denominator(self):
        return len(self.selection.members) - len(self.exclusions)

    @property
    def counts(self):
        signs = [(move.value > 0) - (move.value < 0) for move in self.ranked]
        return signs.count(1), signs.count(0), signs.count(-1), len(self.exclusions)

    @property
    def advancing_fraction(self):
        if self.denominator:
            return Fraction(self.counts[0], self.denominator)
        return None

    def matches(self, result) -> bool:
        if isinstance(result, Missing) or result.selection != self.selection:
            return False
        cohort = result.cohort
        membership = (
            None if isinstance(cohort.membership, Missing) else cohort.membership
        )
        return (
            self.included == cohort.included
            and self.selection.members == cohort.members
            and self.selection.horizon == cohort.horizon
            and self.selection.basis == cohort.basis
            and (self.start, self.end) == (cohort.start, cohort.end)
            and self.membership == membership
            and result.label == ("index" if membership else "watchlist")
            and self.exclusions
            == tuple((e.instrument, e.reason) for e in cohort.exclusions)
            and self.denominator == result.denominator
            and self.counts
            == (result.advancing, result.unchanged, result.declining, result.excluded)
            and self.advancing_fraction == result.advancing_fraction
            and len(result.ranks) == len(self.ranked)
            and all(
                (r.method, r.start, r.end, r.operands, r.value, r.reason)
                == (move.method, self.start, self.end, move.operands, move.value, None)
                for r, move in zip(result.ranks, self.ranked, strict=True)
            )
        )

    def sectors(self, evidence) -> ExpectedAreas | None:
        """Partition the full weight ledger before normalizing classified members."""
        weights = {item.instrument: item for item in evidence.weights}
        if len(weights) != len(evidence.weights) or weights.keys() != set(
            self.selection.members
        ):
            return None
        if evidence.classification_date > self.end:
            return None
        returns = dict(
            zip(self.included, (move.value for move in self.ranked), strict=True)
        )
        included = {}
        omitted = Fraction()
        for key, item in weights.items():
            amount = Fraction(item.amount)
            if amount < 0:
                return None
            if key not in returns or isinstance(item.sector, Missing):
                omitted += amount
            else:
                included[key] = amount
        total = sum(included.values())
        if not total:
            return None
        tiles = tuple(
            (key, weights[key].sector, included[key] / total, returns[key])
            for key in self.included
            if key in included
        )
        return ExpectedAreas(
            evidence.measure,
            evidence.classification_date,
            evidence.receipt,
            self.selection.horizon,
            tiles,
            omitted,
        )


def _evaluate(selection, first, last):
    if first is None or last is None:
        return "missing_endpoint"
    move = reconstruct("return_pct", (first, last))
    if move.reason:
        return move.reason
    candidate = first.candidate
    if (
        not isinstance(candidate, Listing)
        or candidate.instrument_type != selection.instrument_type
    ):
        return "instrument_type_mismatch"
    if first.basis != selection.basis:
        return "incompatible_basis"
    if (
        selection.currency_mode == "same_currency"
        and selection.currency != first.currency
    ):
        return "currency_mismatch"
    return move


def reconstruct_group(
    selection: Selection,
    window: Window,
    sources: tuple[Source, ...],
    observations: tuple[Observation, ...],
    receipts: tuple[Receipt, ...],
    stale: frozenset[str],
    membership=None,
) -> ExpectedGroup | None:
    """Use the requested identities to select calendars before inspecting any close."""
    members = tuple(dict.fromkeys(selection.members))
    selection = selection.model_copy(update={"members": members})
    requested = set(members)
    selected = tuple(source for source in sources if source.candidate.key in requested)
    if {source.candidate.key for source in selected} != requested:
        return None
    dates = reconstruct_dates(window, selected, observations, receipts)
    if not dates.sessions:
        return None
    start = dates.previous if selection.horizon == "previous" else dates.sessions[0]
    end = dates.sessions[-1]
    if start is None or start >= end:
        return None
    proof = None
    if (
        membership
        and membership.as_of == end
        and membership.universe == selection.universe
        and len(membership.members) == len(members)
        and set(membership.members) == requested
    ):
        proof = membership.receipt
    slots = {(s.instrument, s.day): s.observation for s in dates.slots}
    eligible = {}
    exclusions = []
    for key in members:
        decision = (
            "stale"
            if key in stale
            else _evaluate(selection, slots[key, start], slots[key, end])
        )
        if isinstance(decision, str):
            exclusions.append((key, decision))
        else:
            eligible[key] = decision
    # Stable descending sort preserves ascending identity order for exact ties.
    order = sorted(sorted(eligible), key=lambda key: eligible[key].value, reverse=True)
    return ExpectedGroup(
        selection,
        start,
        end,
        proof,
        tuple(eligible[key] for key in order),
        tuple(exclusions),
    )
