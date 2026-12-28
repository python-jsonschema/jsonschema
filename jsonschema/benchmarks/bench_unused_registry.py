"""
An unused schema registry should not cause slower validation.

See https://github.com/python-jsonschema/jsonschema/issues/1088.
"""

from referencing import Registry
from referencing.jsonschema import DRAFT201909

from jsonschema import Draft201909Validator

SCHEMA = {"$ref": "https://json-schema.org/draft/2019-09/schema"}
INSTANCE = {"maxLength": 4}


def bench_unused_registry(b):
    """
    Compare validation with no registry vs. an unused registry.
    """
    if b.selected("none"):
        validator = Draft201909Validator(SCHEMA)
        b.case("none", validator.is_valid, INSTANCE, expect=True)
    if b.selected("unused"):
        registry = Registry().with_resource(
            "urn:example:foo",
            DRAFT201909.create_resource({}),
        )
        validator = Draft201909Validator(SCHEMA, registry=registry)
        b.case("unused", validator.is_valid, INSTANCE, expect=True)
