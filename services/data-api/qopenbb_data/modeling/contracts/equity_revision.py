"""The immutable analysis revision and the successor record that makes one revision current.

A revision is the saved decision record: subject and ordered peers, the frozen
bundle and decision instant, the scenario drivers, the rule versions, every
planned child with its run and output fingerprints, and the finding. Reopening it
needs no acquisition, and a driver or peer edit is a new revision that reuses the
bundle (requirement 6.3).

The manifest never changes after it is written, so "current" and "superseded" are
not stored in it. A revision becomes current by exclusive creation of a
`SuccessorRecord` keyed by owner, analysis and parent revision; a later record
naming it as parent supersedes it. Its own `status` records the outcome of its
publication attempt: `published`; `failed`, an attempted refresh that did not
complete and leaves the parent current with the attempt visible; or `stale`, a
complete concurrent edit whose successor record lost to another edit from the same
parent and stays readable by ID.

Peer membership edits carry the analyst's reasons (requirement 5.1): an added peer
has its own rationale, and a removal relative to the parent is a `PeerRemoval`
note. `require_explained_peer_removals` checks a revision against its parent.

Design: `.kiro/specs/equity-analysis-storybook/design.md`, sections "Execution"
(runner and concurrency) and "Storage, invalidation and presentation".
"""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from .common import Contract, Description, FinancialDate, Identifier, Timestamp, require_unique
from .equity_peers import Finding, PeerEntry
from .equity_rows import CHECK_CODES, WithholdingReason
from .inputs import AssumptionSet
from .results import OutputStatus
from .v2.inputs import Fingerprint, ResolvedSource

REVISION_SCHEMA_VERSION = "1"
RevisionStatus = Literal["published", "failed", "stale"]
RevisionStanding = Literal["current", "superseded", "failed", "stale"]
_QUANTITATIVE = ("decimal", "integer")


class ListingIdentity(Contract):
    listing_id: Identifier
    entity_id: Identifier
    share_class: Identifier


class ScenarioDrivers(Contract):
    """One scenario's named, versioned drivers and the actual year it starts from.

    The baseline is the last reconciled actual year whose closing balances the
    forecast rolls forward (requirement 3.2). Each assumption keeps its rationale and
    its owner: `user_supplied` names the analyst, `method_default` is derived by a
    stated rule, such as the compound growth over FY2021 to FY2025.
    """

    scenario_id: Identifier
    kind: Literal["base", "upside", "downside"]
    baseline_fiscal_period: Identifier
    baseline_period_end: FinancialDate
    assumptions: AssumptionSet

    @model_validator(mode="after")
    def validate_units(self) -> Self:
        for item in self.assumptions.assumptions:
            if item.value_type in _QUANTITATIVE and item.unit is None:
                raise ValueError(f"driver {item.assumption_id} states its unit (requirement 3.3)")
        return self


class RuleVersion(Contract):
    """A versioned rule set the revision applied, such as the reconciliation bands or a mapping."""

    rule_id: Identifier
    version: Identifier


class DependencyFingerprints(Contract):
    """The fingerprints a child's results are pinned to; any change requires a new run (requirement 6.5)."""

    input: Fingerprint
    assumption: Fingerprint
    descriptor: Fingerprint


class ChildOutput(Contract):
    output_id: Identifier
    status: OutputStatus
    output_fingerprint: Fingerprint


class ChildRun(Contract):
    """The recorded run of one child. An installed v1 method publishes to the v1 store."""

    run_store: Literal["v1", "v2"]
    run_id: Identifier
    fingerprints: DependencyFingerprints
    outputs: Annotated[tuple[ChildOutput, ...], Field(min_length=1, max_length=256)]

    @model_validator(mode="after")
    def validate_outputs(self) -> Self:
        require_unique(tuple(item.output_id for item in self.outputs), "child output")
        return self


class ChildReference(Contract):
    """One planned child: one issuer, period or scenario year and method, and its outcome.

    The outcome is a run, or a withholding reason when the plan withheld the child
    without evaluating it. A child without either has no recorded outcome yet, which
    only a failed revision may contain.
    """

    child_id: Identifier
    model_id: Identifier
    method_version: Identifier
    source: ResolvedSource
    run: ChildRun | None = None
    withheld_reason: WithholdingReason | None = None

    @model_validator(mode="after")
    def validate_outcome(self) -> Self:
        if self.run is not None and self.withheld_reason is not None:
            raise ValueError("a child outcome is a run or a withholding reason, not both")
        reason = self.withheld_reason
        # The failing check lives in a parent run; its rule ID keeps the typed cause readable.
        if reason is not None and reason.code in CHECK_CODES and not reason.check_ids:
            raise ValueError("a check-based withholding cites the failing parent checks")
        return self

    @property
    def recorded(self) -> bool:
        return self.run is not None or self.withheld_reason is not None


class PeerRemoval(Contract):
    """Why the analyst removed peers that the parent revision held; analyst text, never a result."""

    listing_ids: Annotated[tuple[Identifier, ...], Field(min_length=1, max_length=63)]
    rationale: Description
    author: Identifier
    origin: Literal["analyst"] = "analyst"


class AnalysisRevision(Contract):
    """The saved decision record. At most one scenario of each kind: base, upside and
    downside, as requirement 3.3 and the design's scenario definitions name them."""

    schema_version: Literal["1"] = REVISION_SCHEMA_VERSION
    revision_id: Identifier
    analysis_id: Identifier
    owner_id: Identifier
    parent_revision_id: Identifier | None
    bundle_id: Identifier
    decision_at: Timestamp
    created_at: Timestamp
    subject: ListingIdentity
    peers: Annotated[tuple[PeerEntry, ...], Field(max_length=63)] = ()
    peer_removals: Annotated[tuple[PeerRemoval, ...], Field(max_length=63)] = ()
    scenarios: Annotated[tuple[ScenarioDrivers, ...], Field(max_length=3)] = ()
    rule_versions: Annotated[tuple[RuleVersion, ...], Field(max_length=256)] = ()
    children: Annotated[tuple[ChildReference, ...], Field(max_length=1024)] = ()
    finding: Finding | None = None
    status: RevisionStatus
    failure: Description | None = None

    @model_validator(mode="after")
    def validate_record(self) -> Self:
        if self.created_at < self.decision_at:
            raise ValueError("a revision cannot be created before its decision instant")
        if self.revision_id == self.parent_revision_id:
            raise ValueError("a revision cannot be its own parent")
        require_unique(tuple(item.rule_id for item in self.rule_versions), "rule version")
        require_unique(tuple(item.scenario_id for item in self.scenarios), "scenario")
        require_unique(tuple(item.kind for item in self.scenarios), "scenario kind")
        if self.status == "failed":
            if self.failure is None or self.finding is not None:
                raise ValueError("a failed revision states its failure and has no finding")
        elif self.failure is not None:
            raise ValueError("only a failed revision states a failure")
        elif not all(child.recorded for child in self.children):
            raise ValueError("a complete revision records an outcome for every planned child")
        return self

    @model_validator(mode="after")
    def validate_peers(self) -> Self:
        require_unique(tuple(item.listing_id for item in self.peers), "peer listing")
        subject = self.subject
        if any(item.listing_id == subject.listing_id or item.entity_id == subject.entity_id for item in self.peers):
            raise ValueError("the subject cannot be its own peer")
        removed = tuple(listing for note in self.peer_removals for listing in note.listing_ids)
        require_unique(removed, "removed peer")
        if removed and self.parent_revision_id is None:
            raise ValueError("a peer removal needs a parent revision")
        if set(removed) & ({item.listing_id for item in self.peers} | {subject.listing_id}):
            raise ValueError("a removed peer is still a peer or is the subject")
        return self

    @model_validator(mode="after")
    def validate_finding(self) -> Self:
        finding = self.finding
        if finding is None:
            return self
        if any(link.key.listing_id != self.subject.listing_id for link in finding.links()):
            raise ValueError("every finding link belongs to the subject listing")
        if finding.authored_at > self.created_at:
            raise ValueError("a finding cannot be authored after its revision was created")
        if self.parent_revision_id is None and finding.authored_revision_id != self.revision_id:
            raise ValueError("a first revision can only hold a finding authored in it")
        # Text written for this revision interprets numbers fixed at its decision instant.
        if finding.authored_revision_id == self.revision_id and finding.authored_at < self.decision_at:
            raise ValueError("a finding written in its revision cannot be authored before the decision instant")
        return self

    @property
    def finding_carried_forward(self) -> bool:
        """True when the finding's text was written in an earlier revision."""
        return self.finding is not None and self.finding.authored_revision_id != self.revision_id

    @model_validator(mode="after")
    def validate_children(self) -> Self:
        require_unique(tuple(item.child_id for item in self.children), "child")
        listings = {self.subject.listing_id} | {item.listing_id for item in self.peers}
        scenarios = {item.scenario_id for item in self.scenarios}
        for child in self.children:
            source = child.source
            if source.bundle_id != self.bundle_id:
                raise ValueError(f"child {child.child_id} reads another bundle")
            if source.slice.cutoff.decision_at != self.decision_at:
                raise ValueError(f"child {child.child_id} has another decision instant")
            if source.slice.listing_id not in listings:
                raise ValueError(f"child {child.child_id} covers neither the subject nor a peer")
            if source.slice.scenario_id is not None and source.slice.scenario_id not in scenarios:
                raise ValueError(f"child {child.child_id} names an unknown scenario")
        return self


class SuccessorRecord(Contract):
    """Created exclusively per key; its existence makes `revision_id` current over its parent.

    The first revision of an analysis has no parent, so its key ends in None.
    """

    owner_id: Identifier
    analysis_id: Identifier
    parent_revision_id: Identifier | None
    revision_id: Identifier
    created_at: Timestamp

    @model_validator(mode="after")
    def validate_parent(self) -> Self:
        if self.revision_id == self.parent_revision_id:
            raise ValueError("a revision cannot succeed its own parent")
        return self

    @property
    def key(self) -> tuple[str, str, str | None]:
        return (self.owner_id, self.analysis_id, self.parent_revision_id)


def require_explained_peer_removals(revision: AnalysisRevision, parent: AnalysisRevision) -> None:
    """Check that every peer the parent held and this revision dropped has a removal note.

    The manifest does not copy the parent's peers, so the revision store or plan
    calls this with the parent it read before saving the edit.
    """
    identity = (revision.owner_id, revision.analysis_id, revision.parent_revision_id)
    if identity != (parent.owner_id, parent.analysis_id, parent.revision_id):
        raise ValueError("the given revision is not the parent of this edit")
    parent_peers = {item.listing_id for item in parent.peers}
    removed = {listing for note in revision.peer_removals for listing in note.listing_ids}
    if unknown := removed - parent_peers:
        raise ValueError(f"removed listings are not a peer of the parent: {sorted(unknown)}")
    if unexplained := parent_peers - {item.listing_id for item in revision.peers} - removed:
        raise ValueError(f"peers dropped without a removal rationale: {sorted(unexplained)}")


def revision_standing(revision: AnalysisRevision, successor: SuccessorRecord | None) -> RevisionStanding:
    """Classify a revision for a reader, given the successor record keyed by it as parent, if any."""
    if successor is not None and successor.key != (revision.owner_id, revision.analysis_id, revision.revision_id):
        raise ValueError("the successor record is not keyed by this revision")
    if revision.status != "published":
        return revision.status
    return "current" if successor is None else "superseded"
