"""Market monitor method 1, section 4. Evaluate a single qualified revision."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from typing import Literal

from .changes import Change, CurrencyMode, Rows, change
from .evidence import (
    Amount,
    Cohort,
    Currency,
    Exclusion,
    Key,
    Listing,
    Missing,
    Record,
    Text,
)
from .schedule import Dates

Horizon = Literal["previous", "window"]


class Group(Record):
    universe: Text
    members: tuple[Key, ...]
    instrument_type: Literal["stock", "fund", "index"]
    horizon: Horizon
    basis: Text
    currency_mode: CurrencyMode
    currency: Currency


class Membership(Record):
    """Complete constituent snapshot from an already verified receipt."""

    universe: Text
    as_of: date
    members: tuple[Key, ...]
    receipt: Key


@dataclass(frozen=True)
class Breadth:
    selection: Group
    cohort: Cohort
    ranks: tuple[Change, ...]
    advancing: int
    unchanged: int
    declining: int

    @property
    def label(self) -> Literal["watchlist", "index"]:
        return "watchlist" if isinstance(self.cohort.membership, Missing) else "index"

    @property
    def excluded(self) -> int:
        return len(self.cohort.exclusions)

    @property
    def denominator(self) -> int:
        return len(self.ranks)

    @property
    def advancing_fraction(self) -> Fraction | None:
        return Fraction(self.advancing, self.denominator) if self.denominator else None


def _membership(group: Group, end: date, proof: Membership | None) -> str | Missing:
    if (
        proof
        and proof.universe == group.universe
        and proof.as_of == end
        and sorted(proof.members) == sorted(group.members)
    ):
        return proof.receipt
    return Missing(
        reason="No verified constituent snapshot for this selection and date"
    )


def _exclude(group: Group, move: Change) -> str | None:
    if move.reason:
        return move.reason
    row = move.operands[0]
    if (
        not isinstance(row.candidate, Listing)
        or row.candidate.instrument_type != group.instrument_type
    ):
        return "instrument_type_mismatch"
    if row.basis != group.basis:
        return "incompatible_basis"
    if group.currency_mode == "same_currency" and row.currency != group.currency:
        return "currency_mismatch"
    return None


def breadth(
    group: Group,
    rows: Rows,
    dates: Dates,
    stale: frozenset[str],
    membership: Membership | None = None,
) -> Breadth | Missing:
    """Supply qualified closes, common calendar dates and current stale identities."""
    start = dates.previous if group.horizon == "previous" else dates.start
    end = dates.end
    if dates.reason or start is None or end is None or start >= end:
        return Missing(reason=dates.reason or "No distinct common endpoints")
    group = group.model_copy(update={"members": tuple(dict.fromkeys(group.members))})
    by_key = defaultdict(list)
    for row in rows:
        by_key[row.candidate.key].append(row)
    excluded = []
    eligible = []
    for key in group.members:
        move = change("return_pct", tuple(by_key[key]), dates, group.horizon)
        reason = "stale" if key in stale else _exclude(group, move)
        if reason:
            excluded.append(Exclusion(instrument=key, reason=reason))
        elif move.value is not None:
            eligible.append((move.value, key, move))
    eligible.sort(key=lambda item: (-item[0], item[1]))
    cohort = Cohort(
        members=group.members,
        horizon=group.horizon,
        start=start,
        end=end,
        basis=group.basis,
        membership=_membership(group, end, membership),
        included=tuple(key for _, key, _ in eligible),
        exclusions=tuple(excluded),
    )
    return Breadth(
        group,
        cohort,
        tuple(move for _, _, move in eligible),
        sum(value > 0 for value, _, _ in eligible),
        sum(value == 0 for value, _, _ in eligible),
        sum(value < 0 for value, _, _ in eligible),
    )


class Weight(Record):
    instrument: Key
    sector: Text | Missing
    amount: Amount


class Sectors(Record):
    """Qualified classifications and weights in one size measure and unit."""

    classification_date: date
    measure: Text
    receipt: Key
    weights: tuple[Weight, ...]


@dataclass(frozen=True)
class Tile:
    instrument: str
    sector: str
    area: Fraction
    return_pct: Fraction


@dataclass(frozen=True)
class SectorMap:
    measure: str
    classification_date: date
    receipt: str
    horizon: Horizon
    tiles: tuple[Tile, ...]
    omitted_weight: Fraction


def sector_map(result: Breadth, evidence: Sectors) -> SectorMap | Missing:
    """Omitted weight is measurable only with one weight per visible member."""
    cohort = result.cohort
    if evidence.classification_date > cohort.end:
        return Missing(reason="Classification postdates comparison")
    weights = {w.instrument: w for w in evidence.weights}
    if len(weights) != len(evidence.weights) or set(weights) != set(cohort.members):
        return Missing(reason="Incomplete or ambiguous weights")
    amounts = {key: Fraction(w.amount) for key, w in weights.items()}
    if any(v < 0 for v in amounts.values()):
        return Missing(reason="Negative weight")
    included = []
    for key, move in zip(cohort.included, result.ranks, strict=True):
        sector = weights[key].sector
        if isinstance(sector, str) and move.value is not None:
            included.append((key, sector, move.value))
    total = sum((amounts[key] for key, _, _ in included), Fraction())
    if not total:
        return Missing(reason="No positive classified weight in eligible cohort")
    return SectorMap(
        evidence.measure,
        evidence.classification_date,
        evidence.receipt,
        cohort.horizon,
        tuple(
            Tile(key, sector, amounts[key] / total, value)
            for key, sector, value in included
        ),
        sum(amounts.values(), Fraction()) - total,
    )
