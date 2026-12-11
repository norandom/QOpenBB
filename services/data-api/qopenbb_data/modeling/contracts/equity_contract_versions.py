"""Frozen contract families of the equity storybook and their versions.

Task 1 freezes these contracts before any lane fans out. Each family names its
version and its root contracts; `tests/factors/test_frozen_contract_versions.py`
pins a digest of the roots' JSON schemas under that version, so a change to a
frozen wire shape fails until its version moves and the new digest is recorded.

Roots are the contracts that are persisted or shipped on their own; nested types
are covered through them. Under owner decisions 113 and 114, `equity_evidence`
moved to version 2 with `EvidenceBundle`, `IssuerReportFact` and `ProviderFact`
as its roots, while `modeling_v2_inputs@2`, `modeling_v2_results@2` and
`equity_revision@1` stayed unchanged. The v2 candidate result lives in the
models layer, which this layer may not import; the pin test adds it to the
`modeling_v2_results` family under the version recorded here.
"""

from dataclasses import dataclass

from .common import Contract
from .equity_capture import IssuerReportFact, ProviderFact
from .equity_evidence import EvidenceBundle
from .equity_revision import REVISION_SCHEMA_VERSION, AnalysisRevision, SuccessorRecord
from .equity_rows import ChapterRow
from .v2.inputs import EvaluationRequestV2, InputSnapshotV2
from .v2.results import ModelRunV2


@dataclass(frozen=True)
class FrozenFamily:
    version: str
    roots: tuple[type[Contract], ...]


FROZEN_CONTRACT_FAMILIES: dict[str, FrozenFamily] = {
    "modeling_v2_inputs": FrozenFamily("2", (EvaluationRequestV2, InputSnapshotV2)),
    "modeling_v2_results": FrozenFamily("2", (ModelRunV2,)),
    "equity_evidence": FrozenFamily("2", (EvidenceBundle, IssuerReportFact, ProviderFact)),
    "equity_revision": FrozenFamily(REVISION_SCHEMA_VERSION, (AnalysisRevision, ChapterRow, SuccessorRecord)),
}
