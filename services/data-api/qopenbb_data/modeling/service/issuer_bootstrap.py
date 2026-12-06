"""Register the v2 methods and prepare the v2 run store, apart from the installed v1 list.

The adopted v1 documents and v1 discovery are generated from `installed_methods()`
in `bootstrap.py`. A v2 method added there would change the v1 bundle, so v2
methods register here and are served only under `/modeling/v2`.

Today the list holds one test-only fixture; the issuer methods of later tasks join
it. Each entry pairs the method with its execution limits, rules and independent
reference, as a v1 registration does.

The registry also binds the installed v1 methods an analysis runs, today the FCF
yield (design, "Installed v1 methods inside an analysis"). They are the installed
objects with their installed bindings, taken from `installed_methods()`, not copies:
a copy could drift from the method, rules and reference the v1 bundle describes.
The resolved orchestrator publishes their runs to the v1 store under their v1
identity, and v2 discovery does not list them (`v2_discovery.v2_method_listing`).
A method that the v1 list does not install is not bound here either.
"""

import os
import stat
from pathlib import Path

from ..contracts.inputs import AssumptionSet, InputSnapshot
from ..contracts.v2.results import ModelRunV2
from ..models.issuer.fixture_sum import FIXTURE_MAX_ROWS, ContextSumFixture
from ..models.protocol import Model
from ..models.registry import ModelRegistry
from ..verification.issuer.fixture_sum_reference import fixture_sum_reference
from .execution import ExecutionLimits
from .orchestrator import MethodBinding
from .run_store import FileRunStore

V2_RUN_DIRECTORY = "v2"
# Installed v1 methods an analysis evaluates on its bundle slices, by registry key.
ANALYSIS_V1_METHODS = (("issuer_fcf_yield", "1"),)


def _single_period(_inputs: InputSnapshot, _assumptions: AssumptionSet) -> tuple[int, int]:
    return 1, 1


def _issuer_methods() -> tuple[tuple[Model, MethodBinding], ...]:
    return (
        (
            ContextSumFixture(),
            MethodBinding(
                ExecutionLimits(FIXTURE_MAX_ROWS, 1, 1, measure_dimensions=_single_period),
                reference=fixture_sum_reference(),
            ),
        ),
        *_installed_v1_methods(),
    )


def _installed_v1_methods() -> tuple[tuple[Model, MethodBinding], ...]:
    """The installed objects and bindings of `ANALYSIS_V1_METHODS` that the v1 list installs."""
    # Imported here because `bootstrap` imports this module to mount `/modeling/v2`.
    from .bootstrap import installed_methods

    registry, bindings = installed_methods()
    return tuple((registry.resolve(*key), bindings[key]) for key in ANALYSIS_V1_METHODS if key in bindings)


def installed_issuer_methods() -> tuple[ModelRegistry, dict[tuple[str, str], MethodBinding]]:
    """Return a fresh v2 registry and its bindings, keyed like `installed_methods()`."""
    methods = _issuer_methods()
    registry = ModelRegistry(model for model, _ in methods)
    bindings = {}
    for model, binding in methods:
        descriptor = model.describe()
        bindings[descriptor.model_id, descriptor.method_version] = binding
    return registry, bindings


def open_v2_run_store(run_root: str | Path) -> FileRunStore:
    """Check `<run_root>/v2` at start and return the v2 store on it.

    v2 runs need their own directory so that neither reader can list or open the
    other's files. An existing v2 directory must be a real directory, owned by the
    service user and closed to everyone else; anything else stops the listener at
    start, before any read. A missing one is not created here: starting the
    listener leaves the run directory exactly as v1 left it, reads answer not
    found, and the first v2 save creates the directory with mode 0700.
    """
    directory = Path(run_root) / V2_RUN_DIRECTORY
    try:
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return FileRunStore(directory, ModelRunV2)
    try:
        info = os.fstat(fd)
    finally:
        os.close(fd)
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise PermissionError("the v2 run directory must be owned by the service user with mode 0700")
    return FileRunStore(directory, ModelRunV2)
