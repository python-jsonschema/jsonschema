"""
An unused schema registry should not cause slower validation.

See https://github.com/python-jsonschema/jsonschema/issues/1088.
"""

from referencing import Registry
from referencing.jsonschema import DRAFT201909
import pytest

from jsonschema import Draft201909Validator

SCHEMA = {"$ref": "https://json-schema.org/draft/2019-09/schema"}
INSTANCE = {"maxLength": 4}


@pytest.mark.parametrize(
    "with_registry",
    [False, True],
    ids=["none", "unused"],
)
def bench_unused_registry(benchmark, with_registry):
    """
    Compare validation with no registry vs. an unused registry.
    """
    if with_registry:
        registry = Registry().with_resource(
            "urn:example:foo",
            DRAFT201909.create_resource({}),
        )
        validator = Draft201909Validator(SCHEMA, registry=registry)
    else:
        validator = Draft201909Validator(SCHEMA)
    assert benchmark(validator.is_valid, INSTANCE)
