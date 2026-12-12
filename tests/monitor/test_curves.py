"""Synthetic optional feeds, without provider coverage claims."""

from datetime import UTC, date, datetime
from fractions import Fraction

import pytest
from qopenbb_data.modeling.monitor.curves import (
    Release,
    Tenor,
    chain,
    curve,
    release_calendar,
    slope,
    spread,
)
from qopenbb_data.modeling.monitor.evidence import (
    Contract,
    Missing,
    Observation,
    Series,
)

DAY = date(2026, 1, 5)
OTHER = date(2026, 1, 6)
NA = Missing(reason="not applicable")
EVENT = datetime(2026, 1, 7, 12, tzinfo=UTC)


def row(name, amount, **changes):
    defaults = {
        "key": name,
        "candidate": Series(
            key=name,
            provider="fixture",
            identifier=name,
            kind="series",
            cadence="daily",
            seasonal_adjustment="none",
        ),
        "institution": "example",
        "operation": "sample",
        "field": "yield",
        "provider": "fixture",
        "basis": "nominal",
        "unit": "Percent",
        "currency": "USD",
        "scale": "1",
        "amount": amount,
        "cadence": "daily",
        "observed": DAY,
        "session": NA,
        "zone": "UTC",
        "calendar": NA,
        "acquired": datetime(2026, 2, 1, tzinfo=UTC),
        "published": NA,
        "vintage": NA,
        "revision": None,
        "receipts": ("source",),
        "content_sha256": "b" * 64,
    }
    return Observation(**(defaults | changes))


def nominal(**changes):
    return curve(
        DAY,
        "nominal",
        (
            Tenor(months=120, observation=row("long", "4.42", **changes)),
            Tenor(months=24, observation=row("short", "3.94")),
            Tenor(months=60, observation=Missing(reason="no quote")),
        ),
    )


def test_ordered_curve_leaves_holes_and_keeps_raw_legs():
    points = nominal()
    assert [point.months for point in points] == [24, 60, 120]
    assert slope(points[0], points[1]).reason == "no quote"
    result = slope(points[0], points[2])
    assert (result.value, result.unit) == (48, "bp")
    assert result.left.amount == "3.94" and result.right.amount == "4.42"
    assert slope(points[2], points[0]).reason == "maturity_order"


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"basis": "real"}, "basis"),
        ({"observed": OTHER}, "observed"),
        ({"unit": "points"}, "unit"),
        ({"field": "spread"}, "field"),
    ],
)
def test_bad_tenor_only_blocks_affected_slope(changes, reason):
    a, _, b = nominal(**changes)
    assert a.reason is None and b.reason == reason
    assert slope(a, b).reason == reason
    assert b.observation.observed == changes.get("observed", DAY)


def leg(month, amount, **changes):
    details = {
        "key": f"C{month}",
        "identifier": f"C{month}",
        "provider": "fixture",
        "kind": "contract",
        "month": f"2026-{month:02}",
        "expiry": date(2026, month, 5),
        "exchange": "EX",
        "product": "oil",
        "multiplier": "1000",
        "settlement": "official",
        "specification": "standard",
    }
    contract = Contract(**(details | changes))
    return row(
        contract.key,
        amount,
        candidate=contract,
        field="settlement",
        unit="USD/bbl",
        basis="official",
    )


NEAR = leg(1, "74")
FAR = leg(2, "73.60")


def test_final_identity_survives_expiry_and_negative_quotes():
    first, second = chain((FAR, NEAR))
    assert first.final and first.observation == NEAR and not second.final
    assert second.break_reason is None
    result = spread(NEAR, FAR)
    assert (result.left, result.right) == (NEAR, FAR)
    assert (result.value, result.unit) == (Fraction(-2, 5), "USD/bbl")
    assert spread(FAR, NEAR).reason == "expiry_order"
    assert spread(NEAR, NEAR).reason
    assert spread(leg(1, "-5"), leg(2, "0")).value == 5


@pytest.mark.parametrize(
    "dimension,value",
    [
        ("product", "gas"),
        ("exchange", "different"),
        ("multiplier", "10"),
        ("settlement", "close"),
        ("specification", NA),
        ("currency", "EUR"),
        ("unit", "USD"),
        ("basis", "different"),
        ("observed", OTHER),
        ("scale", "0.01"),
        ("field", "close"),
    ],
)
def test_spread_and_curve_share_exact_break(dimension, value):
    if dimension in Contract.model_fields:
        other = leg(2, "73.60", **{dimension: value})
    else:
        other = FAR.model_copy(update={dimension: value})
    assert spread(NEAR, other).reason == dimension
    assert chain((other, NEAR))[1].break_reason == dimension


def event(**changes):
    actual = row("actual", "3.2", field="actual", published=EVENT)
    return Release(
        **(
            {
                "actual": actual,
                "prior": NA,
                "revision": row("revision", "3.6"),
                "consensus": (),
            }
            | changes
        )
    )


def forecast(hour, amount="3.0", **changes):
    return row(
        f"estimate{hour}",
        amount,
        candidate=row("actual", "0").candidate,
        field="consensus",
        published=EVENT.replace(hour=hour),
        **changes,
    )


def test_latest_comparable_strictly_before_initial_publication():
    release = event(
        consensus=(
            forecast(12),
            forecast(10),
            forecast(9, "1"),
            forecast(11, basis="other"),
            forecast(13),
        )
    )
    later = event(
        actual=row("later", "5", field="actual", published=EVENT.replace(hour=15))
    )
    first, last = release_calendar((later, release))
    assert first.event == release and last.event == later
    assert first.surprise.value == Fraction(1, 5)
    assert first.surprise.unit == "percentage points"
    assert first.surprise.left == forecast(10)
    assert first.surprise.right == release.actual


@pytest.mark.parametrize(
    "estimates,reason",
    [
        ((), "missing_consensus"),
        ((forecast(12), forecast(13)), "publication"),
        ((forecast(9, observed=OTHER),), "observed"),
        ((forecast(9, basis="other"),), "basis"),
        ((forecast(10), forecast(10, "4")), "ambiguous_consensus"),
    ],
)
def test_unavailable_surprise_keeps_release(estimates, reason):
    (item,) = release_calendar((event(consensus=estimates),))
    assert item.surprise.reason == reason and item.event.revision.amount == "3.6"


def test_decimal_curve_and_independently_dated_comparison():
    def dated(day):
        return curve(
            day,
            "nominal",
            tuple(
                Tenor(
                    months=m,
                    observation=row(name, amount, unit="Decimal", observed=day),
                )
                for m, name, amount in (
                    (24, "short", "0.0394"),
                    (120, "long", "0.0442"),
                )
            ),
        )

    short, long = dated(DAY)
    assert slope(short, long).value == 48
    assert slope(short, dated(OTHER)[1]).reason == "observed"


def test_no_expiry_and_post_expiry_never_roll():
    unknown = leg(2, "50", expiry=NA)
    assert spread(NEAR, unknown).reason == "expiry"
    assert chain((unknown, NEAR))[1].observation == unknown
    assert (
        spread(NEAR.model_copy(update={"observed": OTHER}), FAR).reason
        == "after_expiry"
    )


def test_forecast_selection_uses_instant_and_preserves_original_offset():
    before = forecast(9).model_copy(
        update={"published": datetime.fromisoformat("2026-01-07T13:45:00+02:00")}
    )
    after = forecast(8).model_copy(
        update={"published": datetime.fromisoformat("2026-01-07T08:30:00-04:00")}
    )
    (item,) = release_calendar((event(consensus=(before, after)),))
    assert item.surprise.left == before
    assert item.surprise.left.published.hour == 13


def test_revision_cannot_substitute_for_initial_actual():
    revised = row("revised", "3.6", field="revision", published=EVENT)
    (item,) = release_calendar((event(actual=revised, consensus=(forecast(9),)),))
    assert item.surprise.reason == "initial_actual"
