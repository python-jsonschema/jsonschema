"""
Benchmarks for schemas containing many unrecognized (non-validator) keywords.

Guards that unknown keywords are filtered out once ahead of time.
"""

from jsonschema import Draft202012Validator

NUM_USELESS = 100_000

CASES = (
    ("beginning", 42, False),
    ("middle", "foo", False),
    ("end", 12, False),
    ("valid", 3737, True),
)


def bench_useless_keywords(b):
    """
    Benchmark validation against a schema with 100k unknown keywords.
    """
    if not any(b.selected(name) for name, _, _ in CASES):
        return
    half = NUM_USELESS // 2
    schema = dict(
        [
            ("not", {"const": 42}),
            *((str(i), i) for i in range(half)),
            ("type", "integer"),
            *((str(i), i) for i in range(half, NUM_USELESS)),
            ("minimum", 37),
        ],
    )
    validator = Draft202012Validator(schema)
    for name, instance, expected in CASES:
        if b.selected(name):
            b.case(name, validator.is_valid, instance, expect=expected)
