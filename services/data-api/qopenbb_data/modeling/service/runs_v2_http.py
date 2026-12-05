"""Serve `/modeling/v2`: signed v2 discovery and owner-scoped reads of saved v2 runs.

This application has no evaluation route. A v2 request carries a `resolved`
source (bundle, slice and predecessors) that only the analysis service may
construct; accepting one from a caller would let a caller-supplied number enter a
revision as a service result. Inputs therefore reach v2 methods only through that
service, and this application lists methods and reopens saved runs.

Authentication, the owner check and the safe error envelopes are the v1 helpers
themselves, not copies, so a missing or wrongly signed assertion gets the v1
refusal and a run that is missing, owned by someone else, malformed or of the v1
class gets the same not-found.
"""

from functools import partial

from fastapi import FastAPI, Request, Response

from ..contracts.v2.results import ModelRunV2
from ..models.registry import ModelRegistry
from .http import IdentityVerifier, _discovery, _read_saved
from .run_store import FileRunStore
from .v2_discovery import v2_method_listing


def create_v2_app(store: FileRunStore, registry: ModelRegistry, verifier: IdentityVerifier) -> FastAPI:
    """Mount nothing but discovery and the run reader; every other path is not found."""
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)

    @app.get("/models")
    def models(request: Request) -> Response:
        return _discovery(request, verifier, partial(v2_method_listing, registry))

    @app.get("/runs/{run_id}", response_model=ModelRunV2)
    def saved_run(request: Request, run_id: str) -> Response:
        # The v1 reader needs only `get(run_id, principal)`. The v2 store provides it
        # and reads v1 run IDs as not found, so the v1 owner check applies unchanged.
        return _read_saved(request, store, verifier, run_id)

    return app
