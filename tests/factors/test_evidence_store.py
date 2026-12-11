"""Evidence store: frozen bundles are immutable and visible only to their owner.

Requirements 1.3 and 6.3; design sections "Evidence" (step 5, "Freeze") and "The v2
path" ("Ownership"). Bundles are the synthetic SAP.DE builders of the contract tests.
"""

import json
import os
import re
import stat
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from pydantic import ValidationError
from qopenbb_data.modeling.contracts import ModelRun
from qopenbb_data.modeling.contracts.equity_evidence import EvidenceBundle
from qopenbb_data.modeling.service import evidence_store, run_store
from qopenbb_data.modeling.service.evidence_store import (
    BundleExists,
    BundleNotFound,
    BundlePublishedError,
    EvidenceStoreError,
    FileEvidenceStore,
)
from qopenbb_data.modeling.service.ports import Principal
from qopenbb_data.modeling.service.run_store import FileRunStore, RunStoreError
from test_equity_evidence_contracts import bundle, stamped_bundle
from test_model_run_evidence import verify_price

pytest_plugins = ("test_model_run_evidence",)

OWNER = Principal(subject="owner-1")
OTHER = Principal(subject="owner-2")
BUNDLE_ID = "bundle-sap-2026-11-26"
NAME = re.compile(r"[0-9a-f]{64}\.evidence\.json")
NOT_FOUND = (BundleNotFound, ("evidence bundle not found",), "evidence bundle not found")


def only_file(directory):
    files = list(directory.iterdir())
    assert len(files) == 1, files
    assert NAME.fullmatch(files[0].name)
    return files[0]


def not_found_error(call):
    with pytest.raises(BundleNotFound) as error:
        call()
    return type(error.value), error.value.args, str(error.value)


def invalid_saved(call):
    with pytest.raises(EvidenceStoreError, match="^invalid saved evidence bundle$") as error:
        call()
    assert type(error.value) is EvidenceStoreError


# 1. Identical reload.


@pytest.mark.parametrize("builder", [bundle, stamped_bundle])
def test_saved_bundle_reloads_identically_under_its_owner(tmp_path, builder):
    assert evidence_store._NAME_DOMAIN == "equity_evidence@2"
    frozen = builder()
    root = tmp_path / "evidence"
    assert FileEvidenceStore(root).save(frozen, OWNER) == frozen.bundle_id
    path = only_file(root)
    assert stat.S_IMODE(root.stat().st_mode) == 0o700
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    reopened = FileEvidenceStore(root).load(frozen.bundle_id, OWNER)
    assert type(reopened) is EvidenceBundle
    assert reopened == frozen
    assert reopened.model_dump_json() == frozen.model_dump_json()
    assert json.loads(path.read_bytes()) == {
        "bundle": frozen.model_dump(mode="json"), "fingerprint": frozen.fingerprint(),
    }
    # The same bundle saved elsewhere produces the same name and the same bytes.
    again = tmp_path / "again"
    FileEvidenceStore(again).save(builder(), OWNER)
    assert only_file(again).name == path.name
    assert only_file(again).read_bytes() == path.read_bytes()


# 2 and 7. Exclusive, immutable publication.


def test_second_write_to_the_same_id_fails_and_keeps_the_first_bytes(tmp_path):
    store = FileEvidenceStore(tmp_path)
    first = bundle()
    store.save(first, OWNER)
    path = only_file(tmp_path)
    original = path.read_bytes()
    for candidate in (first, bundle(acquisition_id="acq-sap-other"), stamped_bundle()):
        with pytest.raises(BundleExists, match="^evidence bundle already exists$"):
            store.save(candidate, OWNER)
    assert path.read_bytes() == original
    assert only_file(tmp_path) == path
    assert store.load(BUNDLE_ID, OWNER) == first


def test_concurrent_writers_of_one_id_publish_exactly_one_bundle(tmp_path, monkeypatch):
    store = FileEvidenceStore(tmp_path)
    candidates = {key: bundle(acquisition_id=key) for key in ("acq-a", "acq-b")}
    # Both writers stage their file before either links it, so the race is real.
    at_link = Barrier(2)
    real_link = os.link

    def link(*args, **kwargs):
        at_link.wait(timeout=5)
        return real_link(*args, **kwargs)

    monkeypatch.setattr(os, "link", link)

    def save(key):
        try:
            store.save(candidates[key], OWNER)
        except BundleExists:
            return None
        return key

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(save, candidates))
    winners = [key for key in outcomes if key is not None]
    assert len(winners) == 1 and outcomes.count(None) == 1
    only_file(tmp_path)
    assert store.load(BUNDLE_ID, OWNER) == candidates[winners[0]]


def test_the_store_offers_no_update_or_delete_and_returns_frozen_bundles(tmp_path):
    assert {name for name in dir(FileEvidenceStore) if not name.startswith("_")} == {"save", "load"}
    store = FileEvidenceStore(tmp_path)
    store.save(bundle(), OWNER)
    with pytest.raises(ValidationError):
        store.load(BUNDLE_ID, OWNER).acquisition_id = "acq-changed"
    assert store.load(BUNDLE_ID, OWNER) == bundle()


@pytest.mark.parametrize("failure", ["unlink", "directory_fsync"])
def test_post_publication_failure_names_the_bundle_for_recovery(tmp_path, monkeypatch, failure):
    store = FileEvidenceStore(tmp_path)
    real_fsync = os.fsync

    def fail_unlink(_name, *, dir_fd):
        raise OSError("staging cleanup failed")

    def fail_directory_sync(fd):
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            raise OSError("sync failed")
        real_fsync(fd)

    with monkeypatch.context() as patch:
        if failure == "unlink":
            patch.setattr(os, "unlink", fail_unlink)
        else:
            patch.setattr(os, "fsync", fail_directory_sync)
        with pytest.raises(BundlePublishedError) as error:
            store.save(bundle(), OWNER)
    assert error.value.bundle_id == BUNDLE_ID
    assert store.load(BUNDLE_ID, OWNER) == bundle()
    with pytest.raises(BundleExists):
        store.save(bundle(), OWNER)


def test_interrupted_file_sync_publishes_nothing(tmp_path, monkeypatch):
    store = FileEvidenceStore(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", lambda _fd: (_ for _ in ()).throw(OSError("sync failed")))
        with pytest.raises(EvidenceStoreError, match="^evidence storage unavailable$"):
            store.save(bundle(), OWNER)
    assert list(tmp_path.iterdir()) == []
    assert not_found_error(lambda: store.load(BUNDLE_ID, OWNER)) == NOT_FOUND
    store.save(bundle(), OWNER)
    assert store.load(BUNDLE_ID, OWNER) == bundle()


# 3. Ownership.


def test_another_owner_receives_the_error_of_a_missing_bundle(tmp_path):
    store = FileEvidenceStore(tmp_path)
    store.save(bundle(), OWNER)
    assert not_found_error(lambda: store.load("bundle-absent", OWNER)) == NOT_FOUND
    for principal in (OTHER, Principal(subject="OWNER-1"), Principal(subject="owner-1 "), None, "owner-1"):
        assert not_found_error(lambda: store.load(BUNDLE_ID, principal)) == NOT_FOUND
    assert store.load(BUNDLE_ID, OWNER) == bundle()


def test_another_owner_may_reuse_an_id_without_learning_it_exists(tmp_path):
    store = FileEvidenceStore(tmp_path)
    mine, theirs = bundle(), bundle(owner_id=OTHER.subject)
    store.save(mine, OWNER)
    store.save(theirs, OTHER)
    assert store.load(BUNDLE_ID, OWNER) == mine
    assert store.load(BUNDLE_ID, OTHER) == theirs
    assert len(list(tmp_path.iterdir())) == 2


def test_a_bundle_file_copied_to_another_owners_name_reads_as_missing(tmp_path):
    mine = FileEvidenceStore(tmp_path / "mine")
    mine.save(bundle(), OWNER)
    own_path = only_file(tmp_path / "mine")
    # Learn the other owner's file name for this ID from a store of their own.
    FileEvidenceStore(tmp_path / "probe").save(bundle(owner_id=OTHER.subject), OTHER)
    foreign_name = only_file(tmp_path / "probe").name
    assert foreign_name != own_path.name
    (tmp_path / "mine" / foreign_name).write_bytes(own_path.read_bytes())
    assert not_found_error(lambda: mine.load(BUNDLE_ID, OTHER)) == NOT_FOUND
    assert mine.load(BUNDLE_ID, OWNER) == bundle()


@pytest.mark.parametrize(("first", "shifted"), [
    (("a", "bc"), ("ab", "c")),
    (('a","b', "c"), ("a", 'b","c')),
])
def test_the_file_name_keeps_owner_and_id_apart(tmp_path, first, shifted):
    store = FileEvidenceStore(tmp_path)
    (first_owner, first_id), (shifted_owner, shifted_id) = first, shifted
    saved = bundle(owner_id=first_owner, bundle_id=first_id)
    store.save(saved, Principal(subject=first_owner))
    first_file = only_file(tmp_path)
    assert not_found_error(lambda: store.load(shifted_id, Principal(subject=shifted_owner))) == NOT_FOUND
    other = bundle(owner_id=shifted_owner, bundle_id=shifted_id)
    store.save(other, Principal(subject=shifted_owner))
    assert len(list(tmp_path.iterdir())) == 2 and first_file.exists()
    assert store.load(first_id, Principal(subject=first_owner)) == saved
    assert store.load(shifted_id, Principal(subject=shifted_owner)) == other


def test_a_bundle_file_copied_over_another_id_of_its_owner_is_refused(tmp_path):
    store = FileEvidenceStore(tmp_path)
    store.save(bundle(bundle_id="bundle-x"), OWNER)
    x_file = only_file(tmp_path)
    store.save(bundle(bundle_id="bundle-y"), OWNER)
    y_file = next(path for path in tmp_path.iterdir() if path != x_file)
    y_file.write_bytes(x_file.read_bytes())
    invalid_saved(lambda: store.load("bundle-y", OWNER))
    assert store.load("bundle-x", OWNER) == bundle(bundle_id="bundle-x")


@pytest.mark.parametrize("principal", [OTHER, None, "owner-1"])
def test_save_requires_the_bundles_exact_owner(tmp_path, principal):
    with pytest.raises(BundleNotFound, match="^evidence bundle not found$"):
        FileEvidenceStore(tmp_path).save(bundle(), principal)
    assert list(tmp_path.iterdir()) == []


# 4. Refused saved files and refused IDs.


def tamper_fact(record):
    record["bundle"]["report_facts"][0]["value"] = "-740"


def tamper_fingerprint(record):
    record["fingerprint"] = "0" * 64


def tamper_id(record):
    record["bundle"]["bundle_id"] = "bundle-other"


def tamper_extra_key(record):
    record["note"] = "added"


def tamper_extra_bundle_key(record):
    record["bundle"]["note"] = "added"


def tamper_missing_fingerprint(record):
    del record["fingerprint"]


@pytest.mark.parametrize("tamper", [
    tamper_fact, tamper_fingerprint, tamper_id, tamper_extra_key, tamper_extra_bundle_key,
    tamper_missing_fingerprint,
])
def test_a_changed_saved_bundle_is_refused(tmp_path, tamper):
    store = FileEvidenceStore(tmp_path)
    store.save(bundle(), OWNER)
    path = only_file(tmp_path)
    record = json.loads(path.read_bytes())
    tamper(record)
    path.write_text(json.dumps(record))
    invalid_saved(lambda: store.load(BUNDLE_ID, OWNER))


def test_a_saved_bundle_naming_another_owner_reads_as_missing(tmp_path):
    store = FileEvidenceStore(tmp_path)
    store.save(bundle(), OWNER)
    path = only_file(tmp_path)
    record = json.loads(path.read_bytes())
    record["bundle"]["owner_id"] = OTHER.subject
    path.write_text(json.dumps(record))
    assert not_found_error(lambda: store.load(BUNDLE_ID, OWNER)) == NOT_FOUND


@pytest.mark.parametrize("payload", [
    b"", b"not json", b"\xff\xfe", b"[]", b'{"bundle": [], "fingerprint": ""}', b"[" * 100_000,
])
def test_a_malformed_saved_file_is_refused(tmp_path, payload):
    store = FileEvidenceStore(tmp_path)
    store.save(bundle(), OWNER)
    only_file(tmp_path).write_bytes(payload)
    invalid_saved(lambda: store.load(BUNDLE_ID, OWNER))


def test_sizes_are_bounded_on_save_and_on_load(tmp_path, monkeypatch):
    store = FileEvidenceStore(tmp_path)
    store.save(bundle(), OWNER)
    size = only_file(tmp_path).stat().st_size
    monkeypatch.setattr(evidence_store, "MAX_BUNDLE_BYTES", size - 1)
    invalid_saved(lambda: store.load(BUNDLE_ID, OWNER))
    other = FileEvidenceStore(tmp_path / "other")
    with pytest.raises(EvidenceStoreError, match="^evidence bundle exceeds the storage limit$"):
        other.save(bundle(), OWNER)
    assert not (tmp_path / "other").exists() or list((tmp_path / "other").iterdir()) == []
    monkeypatch.setattr(evidence_store, "MAX_BUNDLE_BYTES", size)
    assert store.load(BUNDLE_ID, OWNER) == bundle()


@pytest.mark.parametrize("bundle_id", ["", " ", "x" * 129, None, 7, b"bundle", [BUNDLE_ID]])
def test_an_invalid_bundle_id_never_reaches_the_filesystem(tmp_path, monkeypatch, bundle_id):
    store = FileEvidenceStore(tmp_path)
    store.save(bundle(), OWNER)
    opened = []
    real_open = os.open

    def spy(path, *args, **kwargs):
        opened.append(path)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", spy)
    assert not_found_error(lambda: store.load(bundle_id, OWNER)) == NOT_FOUND
    assert opened == []


@pytest.mark.parametrize("bundle_id", [f"../{BUNDLE_ID}", "../../escape", "/etc/passwd", "a/b", "x\x00y"])
def test_a_path_shaped_bundle_id_stays_inside_the_store(tmp_path, monkeypatch, bundle_id):
    root = tmp_path / "store"
    store = FileEvidenceStore(root)
    store.save(bundle(), OWNER)
    opened = []
    real_open = os.open

    def spy(path, *args, **kwargs):
        opened.append(os.fspath(path))
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", spy)
    assert not_found_error(lambda: store.load(bundle_id, OWNER)) == NOT_FOUND
    assert opened[0] == os.fspath(root)
    assert all(NAME.fullmatch(name) for name in opened[1:]) and len(opened) == 2
    monkeypatch.setattr(os, "open", real_open)
    saved = bundle(bundle_id=bundle_id)
    store.save(saved, OWNER)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["store"]
    assert all(NAME.fullmatch(path.name) for path in root.iterdir())
    assert store.load(bundle_id, OWNER) == saved


def test_save_revalidates_the_bundle_and_its_exact_class(tmp_path):
    store = FileEvidenceStore(tmp_path)
    late = bundle().model_copy(update={"evaluated_at": bundle().decision_at.replace(year=2020)})

    class Subclass(EvidenceBundle):
        pass

    for candidate in (late, Subclass.model_validate(bundle().model_dump()), bundle().model_dump(), None):
        with pytest.raises(EvidenceStoreError, match="^invalid evidence bundle$"):
            store.save(candidate, OWNER)
    assert list(tmp_path.iterdir()) == []


# 5. Symlinks and unsafe roots.


def test_a_symlink_or_special_file_at_a_bundle_name_is_never_followed(tmp_path):
    elsewhere = FileEvidenceStore(tmp_path / "elsewhere")
    elsewhere.save(bundle(), OWNER)
    target = only_file(tmp_path / "elsewhere")
    root = tmp_path / "store"
    root.mkdir(mode=0o700)
    store = FileEvidenceStore(root)
    (root / target.name).symlink_to(target)
    assert not_found_error(lambda: store.load(BUNDLE_ID, OWNER)) == NOT_FOUND
    # A save does not write through the planted link either.
    original = target.read_bytes()
    with pytest.raises(BundleExists):
        store.save(bundle(acquisition_id="acq-through-link"), OWNER)
    assert target.read_bytes() == original
    (root / target.name).unlink()
    os.mkfifo(root / target.name, 0o600)
    assert not_found_error(lambda: store.load(BUNDLE_ID, OWNER)) == NOT_FOUND


def test_an_unsafe_root_is_refused(tmp_path):
    shared = tmp_path / "shared"
    shared.mkdir()
    shared.chmod(0o770)
    real = tmp_path / "real"
    FileEvidenceStore(real).save(bundle(), OWNER)
    linked = tmp_path / "linked"
    linked.symlink_to(real, target_is_directory=True)
    for root in (shared, linked):
        store = FileEvidenceStore(root)
        with pytest.raises(EvidenceStoreError, match="^evidence storage unavailable$"):
            store.save(bundle(acquisition_id="acq-unsafe"), OWNER)
        with pytest.raises(EvidenceStoreError, match="^evidence storage unavailable$"):
            store.load(BUNDLE_ID, OWNER)
    assert list(shared.iterdir()) == []
    assert FileEvidenceStore(real).load(BUNDLE_ID, OWNER) == bundle()


# 6. Runs and bundles on one directory.


def test_a_bundle_and_a_run_with_one_id_share_a_directory_without_collision(tmp_path, monkeypatch, run_fields):
    run_fields["owner_id"] = OWNER.subject
    verify_price(run_fields)
    run = ModelRun.model_validate(run_fields)
    shared_id = "a" * 32
    monkeypatch.setattr(run_store, "_new_run_id", lambda: shared_id)
    runs, evidence = FileRunStore(tmp_path), FileEvidenceStore(tmp_path)
    frozen = bundle(bundle_id=shared_id)
    assert runs.save(run, OWNER) == shared_id
    assert evidence.save(frozen, OWNER) == shared_id
    assert runs.get(shared_id, OWNER) == run.model_copy(update={"run_id": shared_id})
    assert evidence.load(shared_id, OWNER) == frozen
    assert len(list(tmp_path.iterdir())) == 2
    run_path = tmp_path / f"{shared_id}.json"
    bundle_path = next(path for path in tmp_path.iterdir() if path != run_path)
    # Swapped contents: each reader refuses the other's record rather than returning it.
    run_bytes, bundle_bytes = run_path.read_bytes(), bundle_path.read_bytes()
    run_path.write_bytes(bundle_bytes)
    bundle_path.write_bytes(run_bytes)
    with pytest.raises(RunStoreError, match="^invalid saved model run$"):
        runs.get(shared_id, OWNER)
    invalid_saved(lambda: evidence.load(shared_id, OWNER))
