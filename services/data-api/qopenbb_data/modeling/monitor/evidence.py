"""Wire evidence retains source precision, unavailable attributes and review identity."""

import re
from datetime import date, datetime, timedelta
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)

# Reject normalized offsets and fractions that datetime would silently truncate.
_INSTANT_PATTERN = (
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])$"
)


def _explicit_offset(value: object) -> object:
    if not isinstance(value, str):
        return value
    if not re.fullmatch(_INSTANT_PATTERN, value):
        raise ValueError(
            "expected complete timestamp with explicit offset and at most six fractional digits"
        )
    return datetime.fromisoformat(value)


Instant = Annotated[
    AwareDatetime,
    BeforeValidator(_explicit_offset),
    Field(json_schema_extra={"pattern": _INSTANT_PATTERN}),
]
Text = Annotated[str, Field(min_length=1, max_length=512, pattern=r"\S")]
Key = Annotated[
    str, Field(max_length=160, pattern=r"^[a-zA-Z0-9_^][a-zA-Z0-9_:.^@+/-]*$")
]
Digest = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
Amount = Annotated[
    str, Field(pattern=r"^-?(0|[1-9][0-9]*)(\.[0-9]+)?$", max_length=128)
]
Scale = Literal["native", "million", "billion"]
Scope = Literal[
    "monitor",
    "history",
    "context",
    "comparison",
    "cohort",
    "curve",
    "chain",
    "calendar",
    "sector",
]
Currency = Annotated[str, Field(pattern="^[A-Z]{3}$")]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Missing(Record):
    reason: Text


class Identity(Record):
    key: Key
    provider: Key
    identifier: Key


class Series(Identity):
    kind: Literal["series"]
    cadence: Text | Missing
    seasonal_adjustment: Text | Missing


class Listing(Identity):
    kind: Literal["listing"]
    ticker: Key
    issuer: Text | Missing
    exchange: Key | Missing
    currency: Currency | Missing
    instrument_type: Literal["stock", "fund", "index"] | Missing
    share_class: Text | Missing
    exposure: Text | Missing


class Reference(Identity):
    kind: Literal["reference"]
    classification: Literal["physical", "provider_selected"] | Missing
    location: Text | Missing
    grade: Text | Missing
    convention: Text | Missing


class Contract(Identity):
    kind: Literal["contract"]
    exchange: Key | Missing
    product: Key | Missing
    month: Annotated[str, Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")] | Missing
    expiry: date | Missing
    multiplier: Amount | Missing
    settlement: Text | Missing
    specification: Text | Missing


Candidate = Annotated[
    Series | Listing | Reference | Contract, Field(discriminator="kind")
]


class Calendar(Record):
    key: Key
    revision: Text
    zone: Text
    cadence: Text
    start: date
    end: date
    sessions: tuple[date, ...]
    holidays: tuple[date, ...]
    delay_seconds: Annotated[int, Field(ge=0)] | Missing

    @model_validator(mode="after")
    def covered(self):
        dates = self.sessions + self.holidays
        if self.end < self.start or any(
            not self.start <= day <= self.end for day in dates
        ):
            raise ValueError("outside calendar coverage")
        if len(set(dates)) != len(dates):
            raise ValueError("duplicate or conflicting session")
        return self


class Receipt(Record):
    key: Key
    provider: Key
    operation: Key
    content_sha256: Digest
    acquired: Instant

    @model_validator(mode="after")
    def utc(self):
        if self.acquired.utcoffset() != timedelta(0):
            raise ValueError("acquisition time must be UTC")
        return self


class Observation(Receipt):
    candidate: Candidate
    field: Key
    institution: Text
    receipts: Annotated[tuple[Key, ...], Field(min_length=1)]
    revision: Text | None
    amount: Amount
    scale: Amount
    unit: Text
    currency: Currency | Missing
    basis: Text
    cadence: Text
    observed: date | Instant
    zone: Text
    session: date | Missing
    calendar: Key | Missing
    published: Instant | Missing
    vintage: date | Instant | Missing


class Exclusion(Record):
    instrument: Key
    reason: Text


class Cohort(Record):
    members: tuple[Key, ...]
    horizon: Literal["previous", "window"]
    start: date
    end: date
    basis: Text
    membership: Key | Missing
    included: tuple[Key, ...]
    exclusions: tuple[Exclusion, ...]

    @model_validator(mode="after")
    def partition(self):
        rows = self.included + tuple(item.instrument for item in self.exclusions)
        if self.end < self.start or len(set(self.members)) != len(self.members):
            raise ValueError("invalid cohort")
        if len(rows) != len(self.members) or set(rows) != set(self.members):
            raise ValueError("each cohort member needs one decision")
        return self


class Mark(Record):
    scope: Scope
    instrument: Key
    observed: date | Instant
    measure: Key
    revision: Digest


class Operand(Record):
    observation_key: Key
    amount: Amount
    factor: Amount


class Ratio(Record):
    numerator: Annotated[str, Field(pattern="^-?(0|[1-9][0-9]*)$")]
    denominator: Annotated[str, Field(pattern="^[1-9][0-9]*$")]


class Calculation(Record):
    mark: Mark
    method_id: Key
    operands: tuple[Operand, ...]
    exclusions: tuple[Exclusion, ...]


class Checked(Calculation):
    operands: Annotated[tuple[Operand, ...], Field(min_length=1)]
    status: Literal["checked"]
    expression: Text
    value: Amount | Ratio
    independent: Amount | Ratio
    residual: Annotated[str, Field(pattern=r"^-?0(\.0+)?$")]
    tolerance: Amount


class Blocked(Calculation):
    expression: Text | None = None
    value: Amount | Ratio | None = None
    independent: Amount | Ratio | None = None
    residual: Amount | None = None
    tolerance: Amount | None = None
    status: Literal["blocked"]
    reason: Text


Finding = Annotated[Checked | Blocked, Field(discriminator="status")]


class Display(Record):
    mark: Mark
    raw: Amount | Ratio
    scaled: Amount | Ratio
    scale: Scale
    precision: Annotated[int, Field(ge=0)]
    signed_text: Text
    unit: Text
    currency: Currency | Missing
    direction: Literal["up", "flat", "down"]
