"""Qualify normalized adapter rows before selecting scheduled endpoints."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .contracts import Window
from .evidence import Missing, Observation, Receipt


@dataclass(frozen=True)
class Excluded:
    observation: Observation
    reason: str


@dataclass(frozen=True)
class Qualified:
    point_in_time: tuple[Observation, ...]
    retrospective: tuple[Observation, ...]
    excluded: tuple[Excluded, ...]
    unknown_timing: tuple[str, ...]


def _receipts(receipts: tuple[Receipt, ...]) -> dict[str, Receipt | None]:
    index = {}
    for receipt in receipts:
        if index.setdefault(receipt.key, receipt) != receipt:
            index[receipt.key] = None
    return index


def _instant(value):
    return value.astimezone(UTC) if isinstance(value, datetime) else value


def _merge(rows: list[Observation]) -> list[Observation]:
    # Separate documented releases of one reference period (initial and revised).
    versions = {}
    terms = rows[0].model_dump(
        exclude={
            "amount",
            "revision",
            "published",
            "vintage",
            "content_sha256",
            "key",
            "receipts",
            "acquired",
        }
    )
    refs = defaultdict(dict)
    for row in rows:
        prior = versions.setdefault(row.revision, row)
        if row.model_dump(include=set(terms)) != terms or (
            prior.model_dump(exclude={"key", "receipts", "acquired"})
            != row.model_dump(exclude={"key", "receipts", "acquired"})
        ):
            return []
        refs[row.revision].update(dict.fromkeys(row.receipts))
    if len(versions) > 1:
        releases = {
            _instant(r.published)
            if not isinstance(r.published, Missing)
            else _instant(r.vintage)
            for r in versions.values()
        }
        if (
            None in versions
            or len(releases) != len(versions)
            or any(isinstance(value, Missing) for value in releases)
        ):
            return []
    return [
        row.model_copy(update={"receipts": tuple(refs[revision])})
        for revision, row in versions.items()
    ]


def _source_day(row: Observation, zone: ZoneInfo | None):
    if isinstance(row.observed, datetime):
        return row.observed.astimezone(zone).date() if zone else row.observed.date()
    return row.observed


def _chronology(row: Observation, window: Window) -> str | None:
    try:
        zone = ZoneInfo(row.zone) if row.zone != "unknown" else None
    except (ZoneInfoNotFoundError, ValueError):
        return "invalid_zone"
    acquired_day = row.acquired.astimezone(zone or ZoneInfo(window.zone)).date()
    if isinstance(row.observed, datetime):
        if _instant(row.observed) > row.acquired:
            return "observed_after_acquisition"
    elif row.observed > acquired_day:
        return "observed_after_acquisition"
    if isinstance(row.published, datetime) and _instant(row.published) > row.acquired:
        return "published_after_acquisition"
    if isinstance(row.vintage, datetime):
        if _instant(row.vintage) > row.acquired:
            return "vintage_after_acquisition"
    elif not isinstance(row.vintage, Missing) and row.vintage > acquired_day:
        return "vintage_after_acquisition"
    return None


def _validated(observations, index, window, excluded):
    # A receipt hashes the complete response. Each observation hashes one row.
    for row in observations:
        if row.provider != row.candidate.provider or not any(
            index.get(key) and index[key].acquired == row.acquired
            for key in row.receipts
        ):
            excluded.append(Excluded(row, "unmatched_receipt"))
            continue
        for key in dict.fromkeys(row.receipts):
            receipt = index.get(key)
            linked = row.model_copy(update={"receipts": (key,)})
            if (
                receipt is None
                or receipt.provider != row.provider
                or receipt.operation != row.operation
            ):
                excluded.append(Excluded(linked, "unmatched_receipt"))
                continue
            linked = linked.model_copy(update={"acquired": receipt.acquired})
            reason = _chronology(linked, window)
            if reason:
                excluded.append(Excluded(linked, reason))
            else:
                yield linked


def _availability(row: Observation, window: Window) -> str:
    cutoff = _instant(window.cutoff)
    observed = _instant(row.observed)
    published = _instant(row.published)
    vintage = _instant(row.vintage)
    zone = ZoneInfo(row.zone) if row.zone != "unknown" else None
    if isinstance(observed, datetime) and observed > cutoff:
        return "observed_after_cutoff"
    day = _source_day(row, zone)
    if day > window.end:
        return "after_window"
    local_cutoff = cutoff.astimezone(zone or ZoneInfo(window.zone)).date()
    if day > local_cutoff:
        return "observed_after_cutoff"
    if isinstance(published, datetime) and published > cutoff:
        return "published_after_cutoff"
    if isinstance(vintage, datetime):
        if vintage > cutoff:
            return "vintage_after_cutoff"
        return "point_in_time"
    if not isinstance(vintage, Missing):
        if vintage > local_cutoff:
            return "vintage_after_cutoff"
        # A day alone cannot place a revision before an intraday cutoff.
        if zone and vintage < local_cutoff:
            return "point_in_time"
        if (
            zone is None
            or isinstance(published, Missing)
            or published.astimezone(zone).date() < vintage
        ):
            return "retrospective"
    return "retrospective" if isinstance(published, Missing) else "point_in_time"


def qualify(
    observations: tuple[Observation, ...], receipts: tuple[Receipt, ...], window: Window
) -> Qualified:
    """Keep pre-window history for prior endpoints. Only proven rows support as-of claims."""
    index = _receipts(receipts)
    groups = defaultdict(list)
    excluded = []
    keys = {}
    ambiguous = set()
    for row in _validated(observations, index, window, excluded):
        identity = (row.candidate.key, row.field, _instant(row.observed))
        if keys.setdefault(row.key, (identity, row.revision)) != (
            identity,
            row.revision,
        ):
            ambiguous.add(row.key)
        groups[identity].append(row)

    proven, retrospective, unknown = [], [], []
    for group in groups.values():
        versions = _merge(group)
        if not versions or any(row.key in ambiguous for row in group):
            excluded.extend(Excluded(row, "conflicting_data") for row in group)
            continue
        for row in versions:
            status = _availability(row, window)
            if status == "point_in_time":
                proven.append(row)
            elif status == "retrospective":
                retrospective.append(row)
            else:
                excluded.append(Excluded(row, status))
                continue
            # The observation contract carries no proof of live session or quote delay.
            if row.operation == "quotes" or row.field in {
                "trade",
                "quote",
                "indicative",
            }:
                unknown.append(row.key)
    return Qualified(
        tuple(proven), tuple(retrospective), tuple(excluded), tuple(unknown)
    )
