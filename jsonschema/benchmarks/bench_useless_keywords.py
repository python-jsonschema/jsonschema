"""
Benchmarks for schemas containing many unrecognized (non-validator) keywords.

Guards that unknown keywords are filtered out once ahead of time.
"""

import pytest

from jsonschema import Draft202012Validator

NUM_USELESS = 100_000


@pytest.fixture(scope="module")
def validator():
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
    return Draft202012Validator(schema)


@pytest.mark.parametrize(
    ("instance", "expected"),
    [
        pytest.param(42, False, id="beginning"),
        pytest.param("foo", False, id="middle"),
        pytest.param(12, False, id="end"),
        pytest.param(3737, True, id="valid"),
    ],
)
def bench_useless_keywords(benchmark, validator, instance, expected):
    """
    Benchmark validation against a schema with 100k unknown keywords.
    """
    assert benchmark(validator.is_valid, instance) is expected
