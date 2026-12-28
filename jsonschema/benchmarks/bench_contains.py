"""
Benchmarks for the ``contains`` keyword across match positions.
"""

from jsonschema import Draft202012Validator

SIZE = 1000

CASES = (
    ("baseline", [], False),
    ("beginning", [37] + [0] * (SIZE - 1), True),
    (
        "middle",
        [0] * (SIZE // 2) + [37] + [0] * (SIZE - SIZE // 2 - 1),
        True,
    ),
    ("end", [0] * (SIZE - 1) + [37], True),
    ("invalid", [0] * SIZE, False),
)


def bench_contains(b):
    """
    Benchmark ``contains`` on arrays with varying match positions.
    """
    if not any(b.selected(name) for name, _, _ in CASES):
        return
    validator = Draft202012Validator(
        {"type": "array", "contains": {"const": 37}},
    )
    for name, instance, expected in CASES:
        if b.selected(name):
            b.case(name, validator.is_valid, instance, expect=expected)
