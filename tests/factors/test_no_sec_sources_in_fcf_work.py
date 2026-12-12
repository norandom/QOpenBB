"""Portable-gate guard proving no SEC or EDGAR source remains in FCF and valuation work.

Implements task 12.3 of `.kiro/specs/equity-analysis-storybook/tasks.md` under owner
decisions 20, 25, 34, 70, 113, 114 and 115 (`design-annual-fcf.md`, sections 9 and 10).

Scope:
- Required maintained directories scanned fail-closed (each must exist and contain
  at least one scannable text file):
  - `services/data-api/qopenbb_data/modeling`
  - `services/modeling`
  - `contracts/modeling`
  - `tests/factors`
  - `verification/financial-real-inputs`
  - `verification/modeling-journey`
  - `verification/issuer-evidence`
- Optional maintained directory scanned whenever present:
  - `verification/issuer-anchors`

Out of scope (decision 34: events and company-filings document features stay as they are):
- `verification/earnings-calendar`
- `tests/contracts/fixtures/events_documents`
- `verification/modeling-journey/earnings-review.spec.mts`
- Provider filing-catalog endpoints outside `services/data-api/qopenbb_data/modeling/`

Minimal in-scope exceptions (each verified to exist in the repository):
- `verification/modeling-journey/earnings-review.spec.mts`: events and company-filings
  journey explicitly listed outside FCF/valuation scope in `design-annual-fcf.md`
  section 9 and `tasks.md` task 12.3.
- `services/data-api/qopenbb_data/modeling/models/issuer/anchor_file.py`: NOT blanket
  excluded; every SEC/form match must stay confined to decision 70's documented
  refusal-list constants (`_REGULATOR_FIELD`, `_REGULATOR_TEXT`, immediate leading
  comments) and the module docstring, with zero `sec.gov` URLs and zero accession
  numbers anywhere in the file.
- `tests/factors/test_anchor_file_parsing.py`: decision 70's refusal tests, verified
  to contain zero `sec.gov` URLs and zero real accession numbers (only the synthetic
  all-zero placeholder `0000000000-00-000000`).
- `tests/factors/test_no_sec_sources_in_fcf_work.py`: this guard module and its
  positive-control unit tests.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import pytest
from qopenbb_ci.runtime_inputs import RUNTIME_FILES
from qopenbb_data.modeling.contracts import equity_capture

ROOT = Path(__file__).resolve().parents[2]

REQUIRED_SCAN_DIRS: tuple[str, ...] = (
    "services/data-api/qopenbb_data/modeling",
    "services/modeling",
    "contracts/modeling",
    "tests/factors",
    "verification/financial-real-inputs",
    "verification/modeling-journey",
    "verification/issuer-evidence",
)

OPTIONAL_SCAN_DIRS: tuple[str, ...] = (
    "verification/issuer-anchors",
)

# Events and company-filings document features explicitly outside FCF/valuation scope
# (owner decision 34, design-annual-fcf.md section 9, tasks.md 12.3). Provider
# filing-catalog endpoints outside `services/data-api/qopenbb_data/modeling/` are
# likewise outside this check's scope.
OUT_OF_SCOPE_FEATURES: dict[str, str] = {
    "verification/earnings-calendar": "Events and documents earnings calendar verification (outside FCF work).",
    "tests/contracts/fixtures/events_documents": "Events and company-filings document contract fixtures (outside FCF work).",
    "verification/modeling-journey/earnings-review.spec.mts": (
        "Events and company-filings review journey listed out of scope in design-annual-fcf.md section 9 and tasks.md 12.3."
    ),
}

ANCHOR_FILE_PATH = "services/data-api/qopenbb_data/modeling/models/issuer/anchor_file.py"
ANCHOR_TEST_PATH = "tests/factors/test_anchor_file_parsing.py"
SELF_GUARD_PATH = "tests/factors/test_no_sec_sources_in_fcf_work.py"
EQUITY_CAPTURE_PATH = "services/data-api/qopenbb_data/modeling/contracts/equity_capture.py"
RETIRED_V1_SNAPSHOT_PATH = "services/data-api/qopenbb_data/modeling/service/evidence_v1_snapshot.py"

# Files inside REQUIRED_SCAN_DIRS that are exempted from whole-file zero-hit scanning.
# `anchor_file.py` is intentionally NOT here: it is checked structurally by AST line span.
EXCLUDED_IN_SCOPE_FILES: dict[str, str] = {
    "verification/modeling-journey/earnings-review.spec.mts": (
        "Out-of-scope events/company-filings journey (design-annual-fcf.md section 9; tasks.md 12.3)."
    ),
    ANCHOR_TEST_PATH: (
        "Decision 70 anchor-file refusal tests; separately checked for zero sec.gov URLs and zero real accession numbers."
    ),
    SELF_GUARD_PATH: "This portable-gate guard and its synthetic positive-control unit tests.",
}

# Real issuer accession numbers previously present in legacy v1 records and removed in task 12.1.
FORBIDDEN_REAL_ACCESSIONS: tuple[str, ...] = (
    "0001104659-26-020058",
    "0000320193-26-000026",
)
SYNTHETIC_DUMMY_ACCESSION = "0000000000-00-000000"

SKIP_DIR_NAMES = frozenset({"__pycache__", ".pytest_cache"})
SKIP_SUFFIXES = frozenset({".pyc", ".pyo"})

SEC_URL_PATTERN = re.compile(r"(?<![a-z0-9])sec\.gov(?![a-z0-9])", re.IGNORECASE)
ACCESSION_NUMBER_PATTERN = re.compile(r"(?<![a-z0-9])[0-9]{10}-[0-9]{2}-[0-9]{6}(?![a-z0-9])")

# Case-insensitive, alphanumeric-bounded match for `sec.gov`, `sec`, `edgar`,
# SEC form identifiers (10-K/10K/10 K/10-KT/10-KSB/10-K405, 10-Q/10Q/10-QT/10-QSB/10-Q405,
# 20-F/20F, 40-F/40F, 8-K/8K, 6-K/6K, allowing hyphen, non-breaking hyphen, space or none),
# and 10-2-6 accession numbers. Ordinary words like `second`, `section`, `securities`,
# `sector`, and hex path segments such as `8f` do not match.
SEC_SOURCE_PATTERN = re.compile(
    r"(?:"
    r"(?<![a-z0-9])sec\.gov(?![a-z0-9])"
    r"|(?<![a-z0-9])(?:"
    r"sec|edgar"
    r"|10[-\u2011 ]?[kq](?:t|sb|405)?"
    r"|(?:20|40)[-\u2011 ]?f"
    r"|(?:8|6)[-\u2011 ]?k"
    r"|[0-9]{10}-[0-9]{2}-[0-9]{6}"
    r")(?![a-z0-9])"
    r")",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ScanHit:
    rel_path: str
    line_no: int
    matches: tuple[str, ...]
    line_preview: str


def _iter_scannable_files(root: Path, rel_dir: str) -> list[Path]:
    directory = root / rel_dir
    files: list[Path] = []
    for path in sorted(directory.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIR_NAMES for part in path.relative_to(root).parts):
            continue
        if path.suffix in SKIP_SUFFIXES:
            continue
        files.append(path)
    return files


def scan_text_for_sec(text: str, rel_path: str) -> list[ScanHit]:
    hits: list[ScanHit] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        found = tuple(SEC_SOURCE_PATTERN.findall(line))
        if found:
            hits.append(ScanHit(rel_path=rel_path, line_no=line_no, matches=found, line_preview=line.strip()[:160]))
    return hits


def scan_directories(
    root: Path,
    required_dirs: Iterable[str],
    optional_dirs: Iterable[str] = (),
    excluded_files: Iterable[str] = (),
) -> tuple[list[ScanHit], dict[str, int]]:
    """Scan maintained directories fail-closed and return hits plus per-directory file counts."""
    excluded = frozenset(excluded_files)
    hits: list[ScanHit] = []
    counts: dict[str, int] = {}

    for rel_dir in required_dirs:
        directory = root / rel_dir
        if not directory.is_dir():
            raise AssertionError(f"Required in-scope directory does not exist: {rel_dir}")
        files = _iter_scannable_files(root, rel_dir)
        if not files:
            raise AssertionError(f"Required in-scope directory scanned 0 files: {rel_dir}")
        counts[rel_dir] = len(files)
        for path in files:
            rel_path = path.relative_to(root).as_posix()
            if rel_path in excluded:
                continue
            hits.extend(scan_text_for_sec(path.read_text(encoding="utf-8"), rel_path))

    for rel_dir in optional_dirs:
        directory = root / rel_dir
        if not directory.is_dir():
            continue
        files = _iter_scannable_files(root, rel_dir)
        counts[rel_dir] = len(files)
        for path in files:
            rel_path = path.relative_to(root).as_posix()
            if rel_path in excluded:
                continue
            hits.extend(scan_text_for_sec(path.read_text(encoding="utf-8"), rel_path))

    return hits, counts


def anchor_file_refusal_line_numbers(source: str) -> set[int]:
    """Return the line numbers of `anchor_file.py`'s docstring and decision-70 refusal constants."""
    tree = ast.parse(source)
    lines = source.splitlines()
    allowed: set[int] = set()

    if (
        tree.body
        and isinstance(tree.body[0], ast.Expr)
        and isinstance(tree.body[0].value, ast.Constant)
        and isinstance(tree.body[0].value.value, str)
    ):
        doc = tree.body[0]
        assert doc.end_lineno is not None
        allowed.update(range(doc.lineno, doc.end_lineno + 1))

    found_constants: set[str] = set()
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        names = {target.id for target in node.targets if isinstance(target, ast.Name)}
        matched = names & {"_REGULATOR_FIELD", "_REGULATOR_TEXT"}
        if not matched:
            continue
        found_constants.update(matched)
        assert node.end_lineno is not None
        allowed.update(range(node.lineno, node.end_lineno + 1))
        # Admit contiguous comment lines directly documenting the refusal constant.
        cursor = node.lineno - 1
        while cursor >= 1 and lines[cursor - 1].lstrip().startswith("#"):
            allowed.add(cursor)
            cursor -= 1

    assert found_constants == {"_REGULATOR_FIELD", "_REGULATOR_TEXT"}, (
        f"Expected decision-70 refusal constants in anchor_file.py; found {sorted(found_constants)}"
    )
    return allowed


def check_anchor_file_confinement(source: str, rel_path: str = ANCHOR_FILE_PATH) -> list[str]:
    """Verify every SEC/form match in `anchor_file.py` stays inside decision 70's refusal list."""
    violations: list[str] = []
    if SEC_URL_PATTERN.search(source):
        violations.append(f"{rel_path} must contain zero sec.gov URLs")
    if ACCESSION_NUMBER_PATTERN.search(source):
        violations.append(f"{rel_path} must contain zero accession numbers")

    allowed = anchor_file_refusal_line_numbers(source)
    hits = scan_text_for_sec(source, rel_path)
    if not hits:
        violations.append(f"{rel_path} produced zero refusal-list hits; verify decision-70 guard is intact")
    for hit in hits:
        if hit.line_no not in allowed:
            violations.append(
                f"{hit.rel_path}:{hit.line_no} matched {hit.matches} outside decision-70 refusal list: {hit.line_preview}"
            )
    return violations


# --- Repository portable-gate checks ---


def test_exclusion_and_out_of_scope_paths_exist_in_repository():
    for rel_path in OUT_OF_SCOPE_FEATURES:
        assert (ROOT / rel_path).exists(), f"Out-of-scope feature path missing: {rel_path}"
    for rel_path in EXCLUDED_IN_SCOPE_FILES:
        assert (ROOT / rel_path).is_file(), f"Excluded in-scope file missing: {rel_path}"
    assert (ROOT / ANCHOR_FILE_PATH).is_file()


def test_no_sec_or_edgar_sources_remain_in_maintained_fcf_and_valuation_files():
    # `anchor_file.py` is scanned structurally below rather than blanket-excluded here,
    # so we pass it only to isolate whole-file zero-hit checks from its audited refusal list.
    excluded = (*EXCLUDED_IN_SCOPE_FILES, ANCHOR_FILE_PATH)
    hits, counts = scan_directories(ROOT, REQUIRED_SCAN_DIRS, OPTIONAL_SCAN_DIRS, excluded_files=excluded)

    for rel_dir in REQUIRED_SCAN_DIRS:
        assert counts[rel_dir] > 0, f"Required directory scanned no files: {rel_dir}"

    assert hits == [], (
        "Unexpected SEC/EDGAR/form/accession references found in maintained FCF/valuation scope:\n"
        + "\n".join(f"  {h.rel_path}:{h.line_no} {h.matches}: {h.line_preview}" for h in hits)
    )


def test_anchor_file_matches_stay_inside_decision_70_refusal_list_only():
    source = (ROOT / ANCHOR_FILE_PATH).read_text(encoding="utf-8")
    violations = check_anchor_file_confinement(source, ANCHOR_FILE_PATH)
    assert violations == [], "\n".join(violations)


def test_anchor_file_parsing_tests_hold_no_sec_urls_or_real_accession_numbers():
    text = (ROOT / ANCHOR_TEST_PATH).read_text(encoding="utf-8")
    assert SEC_URL_PATTERN.findall(text) == []
    for real_accession in FORBIDDEN_REAL_ACCESSIONS:
        assert real_accession not in text, f"Real accession number leaked into {ANCHOR_TEST_PATH}: {real_accession}"
    found_accessions = set(ACCESSION_NUMBER_PATTERN.findall(text))
    assert found_accessions <= {SYNTHETIC_DUMMY_ACCESSION}, (
        f"Unexpected accession numbers in {ANCHOR_TEST_PATH}: {sorted(found_accessions)}"
    )


def test_equity_capture_and_retired_v1_snapshot_hold_no_regulator_or_receipt_machinery():
    capture_path = ROOT / EQUITY_CAPTURE_PATH
    assert capture_path.is_file()
    source = capture_path.read_text(encoding="utf-8")
    tree = ast.parse(source)

    defined_names = {
        node.name for node in ast.walk(tree) if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
    }
    string_literals = {
        node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }

    for removed in ("PublicationReceipt", "CaptureReview", "FilingFact"):
        assert removed not in defined_names, f"{removed} still defined in {EQUITY_CAPTURE_PATH}"
        assert not hasattr(equity_capture, removed), f"{removed} still exported by equity_capture"

    assert "regulator" not in string_literals, f'String literal "regulator" remains in {EQUITY_CAPTURE_PATH}'
    assert "regulator" not in source.lower(), f'Word "regulator" remains in {EQUITY_CAPTURE_PATH}'

    assert not (ROOT / RETIRED_V1_SNAPSHOT_PATH).exists(), f"Retired module still exists: {RETIRED_V1_SNAPSHOT_PATH}"
    assert RETIRED_V1_SNAPSHOT_PATH not in RUNTIME_FILES, (
        f"Retired module still listed in RUNTIME_FILES: {RETIRED_V1_SNAPSHOT_PATH}"
    )


# --- Positive-control and negative-control unit tests on tmp_path ---


@pytest.mark.parametrize(
    ("sample", "label"),
    [
        ("Retrieved from SEC archive", "SEC"),
        ("source = 'edgar'", "edgar"),
        ("url = 'https://www.sec.gov/Archives/edgar/data/1/index.htm'", "sec.gov"),
        ("endpoint = 'https://data.sec.gov/submissions/CIK0000000001.json'", "data.sec.gov"),
        ("report = 'Form 10-K 2025'", "10-K"),
        ("form = '10K'", "10K"),
        ("report = 'Annual 10 K filing'", "10 K"),
        ("report = 'Transition 10-KT'", "10-KT"),
        ("report = 'Small business 10-KSB'", "10-KSB"),
        ("report = 'Quarterly 10-Q'", "10-Q"),
        ("form = '10Q'", "10Q"),
        ("report = 'Small business 10-QSB'", "10-QSB"),
        ("report = 'Foreign annual 20-F'", "20-F"),
        ("form = '20F'", "20F"),
        ("report = 'Canadian annual 40-F'", "40-F"),
        ("form = '40F'", "40F"),
        ("report = 'Current report 8-K'", "8-K"),
        ("form = '8K'", "8K"),
        ("report = 'Foreign report 6-K'", "6-K"),
        ("form = '6K'", "6K"),
        ("accession = '0001104659-26-020058'", "SAP accession"),
        ("accession = '0000320193-26-000026'", "Apple accession"),
        ("id = '0001234567-25-000123'", "generic accession"),
    ],
)
def test_scanner_catches_synthetic_sec_leaks_in_non_excluded_files(tmp_path, sample, label):
    in_scope = tmp_path / "modeling"
    in_scope.mkdir()
    leaked = in_scope / "sample_fixture.py"
    leaked.write_text(f"# clean header\nVALUE = {sample!r}\n", encoding="utf-8")

    hits, counts = scan_directories(tmp_path, ("modeling",))
    assert counts == {"modeling": 1}
    assert len(hits) == 1, f"Expected scanner to catch {label} in {sample!r}"
    assert (hits[0].rel_path, hits[0].line_no) == ("modeling/sample_fixture.py", 2)


def test_scanner_ignores_ordinary_financial_words_and_clean_code(tmp_path):
    in_scope = tmp_path / "modeling"
    in_scope.mkdir()
    clean_py = in_scope / "clean_model.py"
    clean_py.write_text(
        '"""Annual FCF notes for the second section of the securities and sector review."""\n'
        "CONSECUTIVE_SESSIONS = 64\n"
        "PER_SECOND_LIMIT = 10\n"
        'PAGE_RANGE = "pages 110-K12 and A10-K"\n'
        'SERIAL = "0000000000-00-0000001"\n'
        'PYPI_HEX = "https://files.pythonhosted.org/packages/06/8f/d741afb1dcd1848161189e017d27972e7e78556d8dce66b94d4235093706/pkg.whl"\n',
        encoding="utf-8",
    )
    clean_json = in_scope / "statement.json"
    clean_json.write_text(
        '{"entity_id": "SYNTHETIC-ISSUER-A", "sector": "industrial", "section": "cash_flow",'
        ' "second_class": "preference", "securities_count": 100, "period_end": "2025-12-31"}\n',
        encoding="utf-8",
    )

    hits, counts = scan_directories(tmp_path, ("modeling",))
    assert counts == {"modeling": 2}
    assert hits == []


def test_scanner_fails_closed_when_required_directory_is_missing_or_empty(tmp_path):
    with pytest.raises(AssertionError, match="does not exist"):
        scan_directories(tmp_path, ("missing_dir",))

    empty_dir = tmp_path / "empty_dir"
    empty_dir.mkdir()
    with pytest.raises(AssertionError, match="scanned 0 files"):
        scan_directories(tmp_path, ("empty_dir",))


def test_scanner_scans_optional_directory_when_present_and_ignores_it_when_absent(tmp_path):
    required = tmp_path / "modeling"
    required.mkdir()
    (required / "ok.py").write_text("VALUE = 1\n", encoding="utf-8")

    hits, counts = scan_directories(tmp_path, ("modeling",), optional_dirs=("verification/issuer-anchors",))
    assert hits == [] and counts == {"modeling": 1}

    anchors = tmp_path / "verification/issuer-anchors/demo"
    anchors.mkdir(parents=True)
    (anchors / "fy2025.toml").write_text('report = "Form 20-F"\n', encoding="utf-8")
    hits, counts = scan_directories(tmp_path, ("modeling",), optional_dirs=("verification/issuer-anchors",))
    assert counts == {"modeling": 1, "verification/issuer-anchors": 1}
    assert len(hits) == 1 and hits[0].rel_path == "verification/issuer-anchors/demo/fy2025.toml"


def test_anchor_file_confinement_catches_leak_outside_refusal_list_or_real_url():
    base_source = (ROOT / ANCHOR_FILE_PATH).read_text(encoding="utf-8")
    assert check_anchor_file_confinement(base_source) == []

    leaked_outside = base_source + '\nDEFAULT_FORM = "10-K"\n'
    outside_violations = check_anchor_file_confinement(leaked_outside)
    assert any("outside decision-70 refusal list" in item for item in outside_violations)

    leaked_url = base_source.replace("no SEC or EDGAR source", "no https://www.sec.gov/ source", 1)
    url_violations = check_anchor_file_confinement(leaked_url)
    assert any("sec.gov" in item for item in url_violations)

    leaked_accession = base_source.replace("no SEC or EDGAR source", "no 0001104659-26-020058 source", 1)
    acc_violations = check_anchor_file_confinement(leaked_accession)
    assert any("accession numbers" in item for item in acc_violations)
