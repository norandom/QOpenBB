"""Immutable, owner-scoped storage of frozen evidence bundles.

A bundle freezes the evidence of one analysis revision (design "Evidence", step 5).
Reopening a saved analysis must see the same historical facts and decision instant
(requirement 6.3), so a bundle is published once and never replaced: a second write
to the same ID fails, and there is no update or delete. A refresh creates a new bundle.

Publication reuses the run store's exclusive primitive (`run_store._publish`): the
file is staged and synced, then hard-linked into place, which is atomic and refuses
an existing name. Bundles are written in process. The run store hands publication to
a killable worker because it must fit the remaining evaluation deadline; a bundle is
frozen by the analysis service outside any child evaluation, so no deadline applies.

Design: `.kiro/specs/equity-analysis-storybook/design.md`, sections "Evidence" and
"The v2 path" ("Ownership").
"""

import errno
import json
import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from ..contracts.common import Identifier
from ..contracts.equity_evidence import EvidenceBundle
from .ports import Principal
from .run_store import RunPublishedError, _publish

# Bounds what a corrupt or planted file can make the service read. A typical fact
# encodes to about 1 KiB, so the contract's 10,000 facts of each capture fit, but
# long labels can take a contract-valid bundle past this limit; save then refuses it
# with the storage-limit error rather than write a file no load would accept.
MAX_BUNDLE_BYTES = 64 * 1024 * 1024
# Run files are `<32 hex>.json` and `<32 hex>.v2.json`; a bundle file can equal
# neither, so a run store and an evidence store may share one directory.
_SUFFIX = ".evidence.json"
_NAME_DOMAIN = "equity_evidence@2"
_BUNDLE_ID = TypeAdapter(Identifier)


class BundleNotFound(LookupError):
    """The bundle is absent or owned by another principal; the two are indistinguishable."""

    def __init__(self) -> None:
        super().__init__("evidence bundle not found")


class EvidenceStoreError(RuntimeError):
    """A safe validation or storage failure without private bundle content."""


class BundleExists(EvidenceStoreError):
    """The owner already holds a bundle with this ID; frozen evidence is never replaced."""

    def __init__(self) -> None:
        super().__init__("evidence bundle already exists")


class BundlePublishedError(EvidenceStoreError):
    """The bundle was linked into place but its storage confirmation is incomplete.

    Load it by `bundle_id` under the same principal before retrying; a retry of the
    same save fails with `BundleExists`.
    """

    def __init__(self, bundle_id: str) -> None:
        super().__init__("evidence bundle published with incomplete storage confirmation")
        self.bundle_id = bundle_id


def _subject(principal: Principal) -> str:
    if isinstance(principal, Principal):
        try:
            return Principal.model_validate(principal).subject
        except ValidationError:
            pass
    raise BundleNotFound()


def _file_name(subject: str, bundle_id: str) -> str:
    """Name the file by digest of owner and ID.

    The contract's ID admits any text with one non-space character, including
    slashes, NUL and other control characters, so the ID never becomes a path.
    Binding the owner into the name gives each owner a separate ID space: another
    owner reusing an ID neither collides with nor learns of this one. The JSON array
    keeps owner and ID apart, so ("a", "bc") and ("ab", "c") name different files.
    """
    key = json.dumps([_NAME_DOMAIN, subject, bundle_id], ensure_ascii=True)
    return sha256(key.encode("ascii")).hexdigest()


def _encode(bundle: EvidenceBundle) -> bytes:
    record = {"bundle": bundle.model_dump(mode="json"), "fingerprint": bundle.fingerprint()}
    return json.dumps(record, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode("ascii")


def _read(directory: int, filename: str) -> bytes:
    try:
        fd = os.open(filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.ELOOP):
            raise BundleNotFound() from None
        raise
    with os.fdopen(fd, "rb") as handle:
        status = os.fstat(handle.fileno())
        if not stat.S_ISREG(status.st_mode):
            raise BundleNotFound()
        if status.st_size > MAX_BUNDLE_BYTES:
            raise EvidenceStoreError("invalid saved evidence bundle")
        payload = handle.read(MAX_BUNDLE_BYTES + 1)
    if len(payload) > MAX_BUNDLE_BYTES:
        raise EvidenceStoreError("invalid saved evidence bundle")
    return payload


def _decode(payload: bytes, bundle_id: str, subject: str) -> EvidenceBundle:
    try:
        record = json.loads(payload)
        if not isinstance(record, dict) or not isinstance(fields := record.get("bundle"), dict):
            raise TypeError
        # Owner first: a record of another owner reads as missing whatever else it holds.
        if fields.get("owner_id") != subject:
            raise BundleNotFound()
        if set(record) != {"bundle", "fingerprint"} or fields.get("bundle_id") != bundle_id:
            raise ValueError
        bundle = EvidenceBundle.model_validate(fields)
        if record["fingerprint"] != bundle.fingerprint():
            raise ValueError
    except (TypeError, ValueError, RecursionError):
        raise EvidenceStoreError("invalid saved evidence bundle") from None
    return bundle


class FileEvidenceStore:
    """Store private JSON files of frozen bundles in a service-owned local directory.

    The root must be a real directory writable only by its owner; a missing root is
    created with mode 0700 and each bundle file has mode 0600.
    """

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root)

    @contextmanager
    def _directory(self) -> Iterator[int]:
        fd = os.open(self._root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            if os.fstat(fd).st_mode & (stat.S_IWGRP | stat.S_IWOTH):
                raise PermissionError("evidence bind must be writable only by its owner")
            yield fd
        finally:
            os.close(fd)

    def save(self, bundle: EvidenceBundle, principal: Principal) -> str:
        """Publish the bundle under its owner and return its ID; never replaces one."""
        subject = _subject(principal)
        # The exact class, then revalidation: `model_copy(update=...)` skips validators.
        if type(bundle) is not EvidenceBundle:
            raise EvidenceStoreError("invalid evidence bundle")
        try:
            bundle = EvidenceBundle.model_validate(bundle)
        except ValidationError:
            raise EvidenceStoreError("invalid evidence bundle") from None
        if bundle.owner_id != subject:
            raise BundleNotFound()
        payload = _encode(bundle)
        if len(payload) > MAX_BUNDLE_BYTES:
            raise EvidenceStoreError("evidence bundle exceeds the storage limit")
        try:
            self._root.mkdir(mode=0o700, parents=True, exist_ok=True)
            with self._directory() as directory:
                published = _publish(directory, _file_name(subject, bundle.bundle_id), payload, suffix=_SUFFIX)
        except RunPublishedError:
            raise BundlePublishedError(bundle.bundle_id) from None
        except OSError:
            raise EvidenceStoreError("evidence storage unavailable") from None
        if not published:
            raise BundleExists()
        return bundle.bundle_id

    def load(self, bundle_id: str, principal: Principal) -> EvidenceBundle:
        """Return the owner's bundle; a foreign or missing one raises `BundleNotFound`."""
        subject = _subject(principal)
        try:
            bundle_id = _BUNDLE_ID.validate_python(bundle_id)
        except ValidationError:
            raise BundleNotFound() from None
        try:
            with self._directory() as directory:
                payload = _read(directory, f"{_file_name(subject, bundle_id)}{_SUFFIX}")
        except FileNotFoundError:
            raise BundleNotFound() from None
        except OSError:
            raise EvidenceStoreError("evidence storage unavailable") from None
        return _decode(payload, bundle_id, subject)
