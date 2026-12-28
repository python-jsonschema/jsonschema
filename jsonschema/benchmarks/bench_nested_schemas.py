"""
Validating highly nested schemas shouldn't cause exponential time blowups.

See https://github.com/python-jsonschema/jsonschema/issues/1097.

Can also be invoked via ``mel scale``::

    mel scale --bench nested-scaling --runtime cpython
"""

from itertools import cycle
import os
import sys
import time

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

LEVELS = (1, 4, 7, 10)


def nested_schema(levels: int):
    """
    Produce a schema validating deeply nested objects.
    """
    names = cycle(["foo", "bar", "baz", "quux", "spam", "eggs"])
    schema = {"type": "object", "properties": {"ham": {"type": "string"}}}
    for _, name in zip(range(levels - 1), names):
        schema = {"type": "object", "properties": {name: schema}}
    return schema


def bench_nested_schema(b):
    """
    Benchmark ``unevaluatedProperties`` scaling with schema nesting.
    """
    selected = [levels for levels in LEVELS if b.selected(str(levels))]
    if not selected:
        return
    validator = validator_for(METASCHEMAISH)(METASCHEMAISH)
    for levels in selected:
        schema = nested_schema(levels)
        b.case(str(levels), validator.is_valid, schema, expect=True)


def _main() -> None:
    levels = int(sys.argv[1])
    validator = validator_for(METASCHEMAISH)(METASCHEMAISH)
    schema = nested_schema(levels)
    warm_schema = nested_schema(min(levels, 2))
    if sys.implementation.name == "pypy":
        deadline = time.monotonic() + 1.0
        for _ in range(2000):
            validator.is_valid(warm_schema)
            if time.monotonic() >= deadline:
                break
    else:
        validator.is_valid(warm_schema)
    fd = int(os.environ.get("MEL_TIMING_FD", "-1"))
    if fd >= 0:
        os.write(fd, b"READY\n")
    valid = validator.is_valid(schema)
    if fd >= 0:
        os.write(fd, b"DONE\n")
    if not valid:
        raise AssertionError(
            f"expected nested_schema({levels}) to be valid",
        )


if __name__ == "__main__":
    _main()
