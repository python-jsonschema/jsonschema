"""
Benchmarks for the ``contains`` keyword across match positions.
"""

import pytest

from jsonschema import Draft202012Validator

SIZE = 1000


@pytest.fixture(scope="module")
def validator():
    return Draft202012Validator({"type": "array", "contains": {"const": 37}})


@pytest.mark.parametrize(
    ("instance", "expected"),
    [
        pytest.param([], False, id="baseline"),
        pytest.param([37] + [0] * (SIZE - 1), True, id="beginning"),
        pytest.param(
            [0] * (SIZE // 2) + [37] + [0] * (SIZE - SIZE // 2 - 1),
            True,
            id="middle",
        ),
        pytest.param([0] * (SIZE - 1) + [37], True, id="end"),
        pytest.param([0] * SIZE, False, id="invalid"),
    ],
)
def bench_contains(benchmark, validator, instance, expected):
    """
    Benchmark ``contains`` on arrays with varying match positions.
    """
    assert benchmark(validator.is_valid, instance) is expected
