"""v2 runs live in their own store and stay invisible to the v1 store, and the reverse.

A saved analysis cites its runs by store and run ID (requirement 6.3), and a
verified v2 output is only meaningful with the financial context that its
fingerprint covers (requirement 6.5). These tests therefore require that a v2
run reopens with every output context, that neither store reads or writes the
other's class, and that a run of the wrong class, a missing run and a run of
another owner are indistinguishable to the caller.
"""

import json
import stat
import subprocess
import sys
from hashlib import sha256
from time import monotonic

import pytest
from qopenbb_data.modeling.contracts import ModelRun
from qopenbb_data.modeling.contracts.v2 import ModelRunV2
from qopenbb_data.modeling.service import run_store, run_store_transport
from qopenbb_data.modeling.service.ports import Principal
from qopenbb_data.modeling.service.run_store import (
    RUN_CLASSES,
    FileRunStore,
    RunNotFound,
    RunStoreError,
)
from test_model_publication import install_storage_fault
from test_model_run_evidence import verify_price
from test_resolved_result_contracts import run_v2

pytest_plugins = ("test_model_run_evidence",)

OWNER = Principal(subject="analyst")
STRANGER = Principal(subject="other-analyst")
WORKER = [sys.executable, "-m", "qopenbb_data.modeling.service.run_store_worker"]
# Recorded at commit 9613cd2, before stores had a run class: the SHA-256 of the
# file the v1 store wrote for the `v1_run` fixture under run ID FIXED_ID.
FIXED_ID = "c" * 32
V1_GOLDEN_SHA256 = "a588e6033f5bf136d939c0a7e8232bb2c0e65869aab01f68ab0a02cbe7974feb"


@pytest.fixture
def v1_run(run_fields):
    run_fields["owner_id"] = OWNER.subject
    verify_price(run_fields)
    return ModelRun.model_validate(run_fields)


@pytest.fixture
def v2_run():
    return run_v2(owner_id=OWNER.subject)


def wire(run):
    return bytearray(run.model_dump_json().encode("utf-8"))


def published(store, run):
    """Save through the separate store worker process, as an evaluation does."""
    return store._publish_evaluated(wire(run), OWNER, deadline=monotonic() + 30, cancel=None)


def saved(store, run, path):
    return published(store, run) if path == "worker" else store.save(run, OWNER)


def names(directory):
    return sorted(entry.name for entry in directory.iterdir()) if directory.exists() else []


def not_found(store, run_id, principal=OWNER):
    with pytest.raises(RunNotFound) as error:
        store.get(run_id, principal)
    return type(error.value), error.value.args


@pytest.mark.parametrize("path", ["direct", "worker"])
def test_v2_run_saves_and_reopens_under_its_owner_with_every_context(tmp_path, v2_run, path):
    run_id = saved(FileRunStore(tmp_path, ModelRunV2), v2_run, path)
    reopened = FileRunStore(tmp_path, ModelRunV2).get(run_id, OWNER)
    assert type(reopened) is ModelRunV2
    assert reopened == v2_run.model_copy(update={"run_id": run_id})
    contexts = [output.context for output in reopened.outputs]
    assert contexts == [output.context for output in v2_run.outputs]
    # The fixture holds a calculated context, a withheld output that kept its
    # context and a withheld output that never had one.
    assert contexts[0] is not None and contexts[3] is not None and contexts[4] is None
    assert names(tmp_path) == [f"{run_id}.v2.json"]
    assert stat.S_IMODE((tmp_path / f"{run_id}.v2.json").stat().st_mode) == 0o600


def test_v2_run_of_another_owner_reads_like_a_missing_run(tmp_path, v2_run):
    store = FileRunStore(tmp_path, ModelRunV2)
    run_id = store.save(v2_run, OWNER)
    missing = not_found(store, "0" * 32)
    assert missing == (RunNotFound, ("model run not found",))
    assert not_found(store, run_id, STRANGER) == missing
    assert not_found(store, run_id, Principal(subject=OWNER.subject.upper())) == missing
    with pytest.raises(RunNotFound, match="^model run not found$"):
        store.save(v2_run, STRANGER)
    assert names(tmp_path) == [f"{run_id}.v2.json"]


@pytest.mark.parametrize("path", ["direct", "worker"])
def test_run_ids_of_one_store_are_not_found_at_the_other(tmp_path, v1_run, v2_run, path):
    v1_store = FileRunStore(tmp_path / "v1")
    v2_store = FileRunStore(tmp_path / "v2", ModelRunV2)
    v1_id, v2_id = saved(v1_store, v1_run, path), saved(v2_store, v2_run, path)
    missing = not_found(v1_store, "0" * 32)
    assert not_found(v1_store, v2_id) == missing
    assert not_found(v2_store, v1_id) == missing
    assert not_found(v2_store, "0" * 32) == missing
    assert v1_store.get(v1_id, OWNER) == v1_run.model_copy(update={"run_id": v1_id})
    assert v2_store.get(v2_id, OWNER) == v2_run.model_copy(update={"run_id": v2_id})


def test_a_run_file_copied_into_the_other_store_is_not_found(tmp_path, v1_run, v2_run):
    v1_store = FileRunStore(tmp_path / "v1")
    v2_store = FileRunStore(tmp_path / "v2", ModelRunV2)
    v1_id, v2_id = v1_store.save(v1_run, OWNER), v2_store.save(v2_run, OWNER)
    v1_bytes = (tmp_path / "v1" / f"{v1_id}.json").read_bytes()
    v2_bytes = (tmp_path / "v2" / f"{v2_id}.v2.json").read_bytes()
    # Byte-for-byte copies under the file name of either store, so the reader
    # opens a well-formed, correctly owned run of the wrong class.
    for suffix in (".json", ".v2.json"):
        (tmp_path / "v1" / f"{v2_id}{suffix}").write_bytes(v2_bytes)
        (tmp_path / "v2" / f"{v1_id}{suffix}").write_bytes(v1_bytes)
    missing = not_found(v1_store, "0" * 32)
    assert not_found(v1_store, v2_id) == missing
    assert not_found(v2_store, v1_id) == missing
    assert not_found(v1_store, v2_id, STRANGER) == missing
    assert not_found(v2_store, v1_id, STRANGER) == missing
    assert type(v1_store.get(v1_id, OWNER)) is ModelRun
    assert type(v2_store.get(v2_id, OWNER)) is ModelRunV2


def test_each_store_refuses_the_other_class_and_writes_nothing(tmp_path, v1_run, v2_run):
    class Imitation(ModelRunV2):
        pass

    v1_store, v2_store = FileRunStore(tmp_path / "v1"), FileRunStore(tmp_path / "v2", ModelRunV2)
    # In process the exact class decides; a subclass of the v2 class is refused too.
    imitation = Imitation.model_validate(v2_run.model_dump())
    for store, run in [(v1_store, v2_run), (v2_store, v1_run), (v2_store, imitation)]:
        with pytest.raises(RunStoreError, match="^invalid model run$"):
            store.save(run, OWNER)
    # Across the process boundary the worker revalidates the wire as the store's class.
    for store, run in [(v1_store, v2_run), (v2_store, v1_run)]:
        with pytest.raises(RunStoreError, match="^model run storage unavailable$"):
            published(store, run)
    assert names(tmp_path) == []


@pytest.mark.parametrize("run_class", [dict, ModelRunV2.__base__.__base__, type("Copy", (ModelRunV2,), {})])
def test_a_store_holds_only_an_installed_run_class(tmp_path, run_class):
    with pytest.raises(TypeError, match="^unsupported model run class$"):
        FileRunStore(tmp_path, run_class)


def test_stores_on_one_directory_cannot_overwrite_or_read_each_other(tmp_path, v1_run, v2_run, monkeypatch):
    # The v1 store writes only `<32 hex>.json` and the v2 store only
    # `<32 hex>.v2.json`; the two name sets are disjoint, so even a deployment
    # that points both stores at one directory cannot collide. Force the same
    # run ID on both to prove it.
    monkeypatch.setattr(run_store, "_new_run_id", lambda: FIXED_ID)
    v1_store, v2_store = FileRunStore(tmp_path), FileRunStore(tmp_path, ModelRunV2)
    assert v1_store.save(v1_run, OWNER) == FIXED_ID
    v1_bytes = (tmp_path / f"{FIXED_ID}.json").read_bytes()
    assert v2_store.save(v2_run, OWNER) == FIXED_ID
    assert names(tmp_path) == [f"{FIXED_ID}.json", f"{FIXED_ID}.v2.json"]
    assert (tmp_path / f"{FIXED_ID}.json").read_bytes() == v1_bytes
    assert v1_store.get(FIXED_ID, OWNER) == v1_run.model_copy(update={"run_id": FIXED_ID})
    assert v2_store.get(FIXED_ID, OWNER) == v2_run.model_copy(update={"run_id": FIXED_ID})


@pytest.mark.parametrize("identifier", [
    "3", "", "v1", "v2", "ModelRun", "ModelRunV2",
    "qopenbb_data.modeling.contracts.results.ModelRun",
    "qopenbb_data.modeling.contracts.v2.results.ModelRunV2",
])
@pytest.mark.parametrize("run_fixture", ["v1_run", "v2_run"])
def test_worker_rejects_an_unknown_run_class_identifier(tmp_path, request, run_fixture, identifier):
    # A valid run of either class, so a worker that fell back to some default
    # class for an unknown identifier would save one of them.
    run = request.getfixturevalue(run_fixture)
    root = tmp_path / "runs"
    with pytest.raises(RunStoreError, match="^model run storage unavailable$"):
        run_store_transport.publish(
            root, wire(run), OWNER, monotonic() + 30, None, run_schema=identifier
        )
    assert names(tmp_path) == []


@pytest.mark.parametrize("fallback", ["filesystem", "proc"])
def test_v2_run_published_through_named_staging_keeps_its_v2_name(tmp_path, v2_run, monkeypatch, fallback):
    # Without anonymous staging (no O_TMPFILE, or no /proc link) the worker
    # publishes through a named staging file; the v2 name must survive that path.
    install_storage_fault(monkeypatch, "", tmp_path / "blocked", fallback)
    root = tmp_path / "runs"
    run_id = published(FileRunStore(root, ModelRunV2), v2_run)
    assert names(root) == [f"{run_id}.v2.json"]
    reopened = FileRunStore(root, ModelRunV2).get(run_id, OWNER)
    assert reopened == v2_run.model_copy(update={"run_id": run_id})
    assert [output.context for output in reopened.outputs] == [output.context for output in v2_run.outputs]
    assert not_found(FileRunStore(root), run_id) == (RunNotFound, ("model run not found",))


MISSING = object()


def rewrite_version(path, version):
    record = json.loads(path.read_bytes())
    if version is MISSING:
        del record["run"]["schema_version"]
    else:
        record["run"]["schema_version"] = version
    path.write_text(json.dumps(record))



@pytest.mark.parametrize("version", [1, 2, ["1"], ["2"], "3", "", None, {"2": "2"}])
@pytest.mark.parametrize("own", ["1", "2"])
def test_a_corrupt_version_reads_as_an_invalid_run_not_as_the_other_class(
    tmp_path, request, own, version
):
    # Only the other installed version means "a run of the other store"; any
    # other value is a damaged file and keeps the installed v1 error.
    run_class = RUN_CLASSES[own]
    store = FileRunStore(tmp_path, run_class)
    run_id = store.save(request.getfixturevalue(f"v{own}_run"), OWNER)
    path = tmp_path / f"{run_id}{'.json' if own == '1' else '.v2.json'}"
    rewrite_version(path, version)
    with pytest.raises(RunStoreError, match="^invalid saved model run$"):
        store.get(run_id, OWNER)
    # The owner check comes first, so another owner learns nothing.
    assert not_found(store, run_id, STRANGER) == not_found(store, "0" * 32)


@pytest.mark.parametrize("own", ["1", "2"])
def test_the_other_installed_version_reads_as_missing_and_an_omitted_one_as_before(tmp_path, request, own):
    run = request.getfixturevalue(f"v{own}_run")
    store = FileRunStore(tmp_path, RUN_CLASSES[own])
    run_id = store.save(run, OWNER)
    path = tmp_path / f"{run_id}{'.json' if own == '1' else '.v2.json'}"
    original = path.read_bytes()
    rewrite_version(path, "2" if own == "1" else "1")
    missing = not_found(store, "0" * 32)
    assert not_found(store, run_id) == missing
    assert not_found(store, run_id, STRANGER) == missing
    # An omitted version takes the class default, as the v1 store did at 9613cd2.
    path.write_bytes(original)
    rewrite_version(path, MISSING)
    assert store.get(run_id, OWNER) == run.model_copy(update={"run_id": run_id})


@pytest.mark.parametrize("schema", ["1", "2"])
def test_worker_rejects_a_run_of_the_other_class_than_its_frame_names(tmp_path, v1_run, v2_run, schema):
    run = v2_run if schema == "1" else v1_run
    with pytest.raises(RunStoreError, match="^model run storage unavailable$"):
        run_store_transport.publish(tmp_path / "runs", wire(run), OWNER, monotonic() + 30, None, run_schema=schema)
    assert names(tmp_path) == []


def frame(header, payload):
    return json.dumps(header).encode("ascii") + b"\n" + bytes(payload)


def run_worker(data):
    return subprocess.run(WORKER, input=data, capture_output=True, timeout=60, check=False)


def test_worker_accepts_the_frame_the_transport_sends(tmp_path, v2_run):
    payload = wire(v2_run)
    result = run_worker(frame([str(tmp_path), OWNER.subject, FIXED_ID, "2", len(payload)], payload))
    assert result.returncode == 0
    assert names(tmp_path) == [f"{FIXED_ID}.v2.json"]


@pytest.mark.parametrize("tamper", [
    lambda h: h[:3] + h[4:],                      # frame without its run class
    lambda h: [*h, "extra"],                      # extra field
    lambda h: {"root": h[0]},                     # not a list
    lambda h: [*h[:3], 2, h[4]],                  # identifier is not a string
    lambda h: [*h[:4], True],                     # size is a boolean
    lambda h: [*h[:4], str(h[4])],                # size is a string
    lambda h: [*h[:4], h[4] + 1],                 # size exceeds the payload
    lambda h: [*h[:4], 0],                        # empty payload
    lambda h: [h[0], h[1], "../" + FIXED_ID[3:], *h[3:]],  # run ID escapes the store
    lambda h: [h[0], h[1], FIXED_ID.upper(), *h[3:]],      # run ID outside the installed form
    lambda h: [h[0], 7, *h[2:]],                  # subject is not a string
    lambda h: [h[0], "", *h[2:]],                 # subject is not an identifier
    lambda h: [h[0], STRANGER.subject, *h[2:]],   # principal does not own the run
])
def test_worker_rejects_a_tampered_frame_and_writes_nothing(tmp_path, v2_run, tamper):
    payload = wire(v2_run)
    header = tamper([str(tmp_path), OWNER.subject, FIXED_ID, "2", len(payload)])
    result = run_worker(frame(header, payload))
    assert result.returncode != 0
    assert names(tmp_path) == []
    assert result.stdout == b""


def test_worker_rejects_a_frame_that_does_not_name_its_run_class(tmp_path, v1_run):
    # The frame of a store without run classes: a valid v1 run is still refused,
    # so the worker never falls back to a default class.
    payload = wire(v1_run)
    result = run_worker(frame([str(tmp_path), OWNER.subject, FIXED_ID, len(payload)], payload))
    assert result.returncode != 0
    assert names(tmp_path) == []


@pytest.mark.parametrize("path", ["direct", "worker"])
def test_default_store_writes_the_bytes_recorded_before_run_classes(tmp_path, v1_run, path, monkeypatch):
    monkeypatch.setattr(run_store, "_new_run_id", lambda: FIXED_ID)
    monkeypatch.setattr(run_store_transport, "_new_run_id", lambda: FIXED_ID)
    store = FileRunStore(tmp_path)
    assert saved(store, v1_run, path) == FIXED_ID
    assert names(tmp_path) == [f"{FIXED_ID}.json"]
    assert sha256((tmp_path / f"{FIXED_ID}.json").read_bytes()).hexdigest() == V1_GOLDEN_SHA256
    assert type(store.get(FIXED_ID, OWNER)) is ModelRun
