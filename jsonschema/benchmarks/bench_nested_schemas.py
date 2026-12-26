"""
Validating highly nested schemas shouldn't cause exponential time blowups.

See https://github.com/python-jsonschema/jsonschema/issues/1097.
"""

from itertools import cycle

import pytest

from jsonschema.validators import validator_for

METASCHEMAISH = {
    "$id": "https://example.com/draft/2020-12/schema/strict",
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$vocabulary": {
        "https://json-schema.org/draft/2020-12/vocab/core": True,
        "https://json-schema.org/draft/2020-12/vocab/applicator": True,
        "https://json-schema.org/draft/2020-12/vocab/unevaluated": True,
        "https://json-schema.org/draft/2020-12/vocab/validation": True,
        "https://json-schema.org/draft/2020-12/vocab/meta-data": True,
        "https://json-schema.org/draft/2020-12/vocab/format-annotation": True,
        "https://json-schema.org/draft/2020-12/vocab/content": True,
    },
    "$dynamicAnchor": "meta",
    "$ref": "https://json-schema.org/draft/2020-12/schema",
    "unevaluatedProperties": False,
}


def nested_schema(levels: int):
    """
    Produce a schema validating deeply nested objects.
    """
    names = cycle(["foo", "bar", "baz", "quux", "spam", "eggs"])
    schema = {"type": "object", "properties": {"ham": {"type": "string"}}}
    for _, name in zip(range(levels - 1), names):
        schema = {"type": "object", "properties": {name: schema}}
    return schema


@pytest.fixture(scope="module")
def validator():
    return validator_for(METASCHEMAISH)(METASCHEMAISH)


@pytest.mark.parametrize("levels", [1, 4, 7, 10])
def bench_nested_schema(benchmark, validator, levels):
    """
    Benchmark ``unevaluatedProperties`` scaling with schema nesting.
    """
    schema = nested_schema(levels)
    assert benchmark(validator.is_valid, schema)
