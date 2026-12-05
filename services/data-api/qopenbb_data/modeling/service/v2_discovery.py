"""The v2 method listing served by signed discovery at `GET /modeling/v2/models`.

The listing keeps the v1 shape, `{"models": [descriptor, ...]}`, so a client reads
both versions with one parser, and the v2 contract bundle can be generated from
this function the way the v1 bundle is generated from `installed_methods()`.

Only methods that declare input schema version "2" are listed. The design also
binds the installed v1 FCF yield method in the v2 registry, so an analysis can
publish an ordinary v1 run; that method stays discoverable at `/modeling/v1` only,
under its unchanged v1 identity.
"""

from ..models.registry import ModelRegistry

V2_INPUT_SCHEMA_VERSION = "2"


def v2_method_listing(registry: ModelRegistry) -> dict[str, list[dict]]:
    return {
        "models": [
            descriptor.model_dump(mode="json")
            for descriptor in registry.descriptors()
            if descriptor.input_schema_version == V2_INPUT_SCHEMA_VERSION
        ]
    }
