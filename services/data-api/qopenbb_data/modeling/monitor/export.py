"""Release only the selected source fields from a freshly authorized evaluation."""

from decimal import Decimal, localcontext

from . import contracts as api
from .evidence import Exclusion, Mark, Observation


def selection(request: api.Request) -> frozenset[str]:
    if request.scope in ("monitor", "cohort"):
        return frozenset(request.active)
    if request.scope in ("history", "context") and request.selected:
        return frozenset((request.selected,))
    if request.scope == "comparison" and request.selected and request.comparison:
        return frozenset((request.selected, request.comparison))
    return frozenset()


def failure(payload: api.Export, code: str) -> api.ExportFailure:
    return api.ExportFailure(
        schema_version=payload.request.schema_version,
        guide_sha256=payload.request.guide_sha256,
        status="failed",
        failure=api.Failure(
            instruments=(),
            scope=payload.scope,
            code=code,
            retryable=code == "revision_changed",
        ),
    )


def _row(payload: api.Export, observation: Observation) -> api.ExportRow:
    # Each input permits 128 characters. Keep the entire product before shifting.
    with localcontext() as context:
        context.prec = 256
        native = Decimal(observation.amount) * Decimal(observation.scale)
        amount = native.scaleb(
            {"native": 0, "million": -6, "billion": -9}[payload.scale]
        )
    unit = observation.unit
    if isinstance(observation.currency, str):
        if unit == "currency/share":
            unit = observation.currency + "/share"
        else:
            unit = f"{unit} ({observation.currency})"
    return api.ExportRow(
        mark=Mark(
            scope=payload.scope,
            instrument=observation.candidate.key,
            observed=observation.observed,
            measure=observation.field,
            revision=payload.expected_revision,
        ),
        field=observation.field,
        amount=format(amount, "f"),
        unit=unit,
        basis=observation.basis,
    )


def _rows(payload, snapshot, keys):
    request = payload.request
    # Group scopes authorize only the observations that entered checked calculations.
    operands = {
        operand.observation_key
        for finding in snapshot.findings
        if finding.mark.scope == payload.scope and finding.status == "checked"
        for operand in finding.operands
    }
    for observation in snapshot.observations:
        if observation.candidate.key not in keys:
            continue
        if payload.scope in ("comparison", "cohort"):
            if observation.key not in operands:
                continue
        elif not request.window.start <= observation.observed <= request.window.end:
            continue
        yield _row(payload, observation)


def _exclusions(scope, snapshot, keys):
    if scope in ("monitor", "cohort"):
        for cohort in snapshot.cohorts:
            yield from cohort.exclusions
    for issue in snapshot.failures:
        if issue.scope in (scope, "history") or scope == "monitor":
            for key in issue.instruments:
                if key in keys:
                    yield Exclusion(
                        instrument=key, reason=f"{issue.scope}.{issue.code}"
                    )


def project(payload: api.Export, snapshot: api.Snapshot, keys: frozenset[str]):
    permitted = {
        c.instrument
        for c in snapshot.capabilities
        if c.dimension == "redistribution"
        and c.status == "available"
        and "export" in c.operations
    }
    if not keys <= permitted:
        return failure(payload, "entitlement")
    if snapshot.revision != payload.expected_revision:
        return failure(payload, "revision_changed")
    if any(
        issue.code == "consistency_defect" and keys.intersection(issue.instruments)
        for issue in snapshot.failures
    ):
        return failure(payload, "consistency_defect")
    try:
        rows = tuple(_rows(payload, snapshot, keys))
    except (ValueError, KeyError, ArithmeticError):
        return failure(payload, "invalid_scale")
    if (
        not rows
        or payload.scope == "comparison"
        and {r.mark.instrument for r in rows} != keys
    ):
        return failure(payload, "missing_data")
    return api.ExportRows(
        schema_version=snapshot.schema_version,
        guide_sha256=snapshot.guide_sha256,
        status="exported",
        scope=payload.scope,
        scale=payload.scale,
        revision=snapshot.revision,
        rows=rows,
        exclusions=tuple(dict.fromkeys(_exclusions(payload.scope, snapshot, keys))),
    )
