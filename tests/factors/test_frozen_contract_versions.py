"""Frozen storybook contracts: a wire-shape change must move the family version.

Each family's digest covers the validation and serialization JSON schemas of its
root contracts, including every nested type, literal, bound and required field.
Docstrings are not shape: pydantic copies them into string `description` values,
which the digest drops, so a comment edit needs no version change. When a frozen shape changes on purpose, move the family version in
`equity_contract_versions` and record the new digest under the new version here.
Validator rules that the schema cannot express stay covered by the behavior tests.
"""

import json
from hashlib import sha256
from typing import Literal, get_args

import pytest
from pydantic import create_model
from qopenbb_data.modeling.contracts import equity_capture, equity_rows
from qopenbb_data.modeling.contracts.equity_contract_versions import FROZEN_CONTRACT_FAMILIES
from qopenbb_data.modeling.contracts.equity_evidence import EvidenceBundle
from qopenbb_data.modeling.contracts.equity_revision import AnalysisRevision, SuccessorRecord
from qopenbb_data.modeling.contracts.equity_rows import ChapterRow, RowKey
from qopenbb_data.modeling.contracts.v2 import results as v2_results
from qopenbb_data.modeling.contracts.v2.inputs import InputSnapshotV2
from qopenbb_data.modeling.models.protocol_v2 import CandidateResultV2

# Roots in the models layer, which the contracts-layer registry may not import
# (tests/factors/test_import_boundaries.py). Their family's version still lives there.
MODEL_LAYER_ROOTS = {"modeling_v2_results": (CandidateResultV2,)}

# (family, version) -> SHA-256 of the canonical schema document.
#
# Version 2 of both modeling families was amended in place on 2026-12-07 (owner
# decision 39): the capture labels `issuer_report` and `analyst_projection` joined
# the row contract, and a run nests its snapshot, so both digests moved. The version
# stayed "2" because the families had not been published: they existed only in
# unpushed commits and no v2 run was saved outside tests. Once the v2 families have
# been pushed, a shape change needs a new version, as the module docstring says.
#
# `equity_evidence` moved from version "1" to "2" on 2026-12-11 (owner decisions
# 113 and 114, task 12.2): `regulator`, `PublicationReceipt`, `CaptureReview`,
# `FilingFact` and `reviewed_evidence_digest` were removed; `ProviderFact` carries
# optional `report_id`, `report_type` and `published_at` alongside `retrieved_at`
# and `response_digest`; `IssuerReportFact` (`issuer_report`) freezes parsed
# anchors, rounding units and share counts inside `EvidenceBundle`.
FROZEN_SHAPES = {
    ("modeling_v2_results", "2"): "6187f3169d6c3b3f3ba4999f1b45f72c520b32e9f2bafbade2af023c6518bbb0",
    ("equity_evidence", "2"): "bae5b10a6beedbb77fc716b2bc79dc3e4e820726bf56f43f7f971c940ee40825",
    ("modeling_v2_inputs", "2"): "624e2f07fe6d10131658cd4ae993cbec6fddf97aa0978eae3a0e2bc475f8c5f3",
    ("equity_revision", "1"): "99f2b0c6fa69325a5374a0fc1ad2d4804f5545ba6fe0352b7513030eafe4ac51",
}


def _without_docs(node):
    # A property named `description` maps to a schema object, so only string values are dropped.
    if isinstance(node, dict):
        return {key: _without_docs(value) for key, value in node.items()
                if not (key == "description" and isinstance(value, str))}
    if isinstance(node, list):
        return [_without_docs(value) for value in node]
    return node


def shape_digest(roots) -> str:
    document = {
        root.__qualname__: {
            mode: _without_docs(root.model_json_schema(mode=mode)) for mode in ("validation", "serialization")
        }
        for root in roots
    }
    return sha256(json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def family_roots(name):
    return (*FROZEN_CONTRACT_FAMILIES[name].roots, *MODEL_LAYER_ROOTS.get(name, ()))


def test_every_frozen_family_has_a_recorded_shape():
    recorded = {(name, family.version) for name, family in FROZEN_CONTRACT_FAMILIES.items()}

    assert recorded == set(FROZEN_SHAPES)


@pytest.mark.parametrize("name", sorted(FROZEN_CONTRACT_FAMILIES))
def test_frozen_family_shape_matches_its_version(name):
    family = FROZEN_CONTRACT_FAMILIES[name]

    assert shape_digest(family_roots(name)) == FROZEN_SHAPES[(name, family.version)], (
        f"{name} changed shape at version {family.version}; move its version and record the new digest"
    )


@pytest.mark.parametrize("name", sorted(FROZEN_CONTRACT_FAMILIES))
def test_family_version_equals_each_root_schema_version(name):
    family = FROZEN_CONTRACT_FAMILIES[name]

    for root in family.roots:
        if "schema_version" in root.model_fields:
            assert root.model_fields["schema_version"].default == family.version


def test_revision_family_covers_revisions_rows_and_successor_records():
    roots = FROZEN_CONTRACT_FAMILIES["equity_revision"].roots

    assert {AnalysisRevision, ChapterRow, SuccessorRecord} <= set(roots)


def test_evidence_family_reaches_report_and_provider_facts_through_the_bundle():
    reachable = set(EvidenceBundle.model_json_schema()["$defs"])

    assert EvidenceBundle in FROZEN_CONTRACT_FAMILIES["equity_evidence"].roots
    assert {"IssuerReportFact", "ProviderFact", "ListingProfile", "StatementReadiness"} <= reachable
    assert not ({"PublicationReceipt", "FilingFact", "CaptureReview"} & reachable)


def test_v2_results_family_covers_runs_and_candidates():
    assert set(family_roots("modeling_v2_results")) >= {v2_results.ModelRunV2, CandidateResultV2}


def test_rows_use_the_one_stock_flow_rate_vocabulary():
    assert equity_rows.Quantity is v2_results.Quantity
    assert get_args(v2_results.Quantity) == get_args(equity_capture.Quantity)


def _variant(**fields):
    variant = create_model("RowKey", __base__=RowKey, **fields)
    variant.__qualname__ = "RowKey"
    return variant


@pytest.mark.parametrize("fields", [
    {"note": (str | None, None)},
    {"horizon": (Literal["actual", "forecast"], ...)},
    {"fiscal_period": (str, ...)},
])
def test_digest_detects_a_shape_change_under_the_same_name(fields):
    assert shape_digest((RowKey,)) != shape_digest((_variant(**fields),))


def test_digest_ignores_documentation_but_keeps_a_description_field():
    assert shape_digest((RowKey,)) == shape_digest((_variant(__doc__="Reworded explanation."),))
    assert "description" in json.dumps(InputSnapshotV2.model_json_schema()["$defs"]["Transformation"]["properties"])
    assert "description" in _without_docs(InputSnapshotV2.model_json_schema())["$defs"]["Transformation"]["properties"]
