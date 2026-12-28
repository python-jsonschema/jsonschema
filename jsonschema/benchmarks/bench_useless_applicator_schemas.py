"""
Benchmarks for applicators containing many redundant or boolean subschemas.

Signals a possible optimization to simplify such schemas ahead of time.
"""

from attrs import frozen

from jsonschema import Draft202012Validator as Validator

NUM_USELESS = 100_000
SUBSCHEMA = {"const": 37}
MATCHING = 37
NONMATCHING = 12


@frozen
class _Case:
    id: str
    group: str
    applicator: str
    instance: int
    expected: bool


def _make_schema(group: str, applicator: str):
    if group == "baseline":
        return SUBSCHEMA
    if group == "single":
        return {applicator: [SUBSCHEMA]}
    if group == "redundant":
        return {applicator: [SUBSCHEMA] * NUM_USELESS}
    if group == "true-end":
        return {applicator: [*[True] * NUM_USELESS, SUBSCHEMA]}
    if group == "false-end":
        return {applicator: [*[False] * NUM_USELESS, SUBSCHEMA]}
    raise ValueError(f"Unknown group: {group}")


CASES: tuple[_Case, ...] = (
    _Case("baseline-valid", "baseline", "const", MATCHING, True),
    _Case("baseline-invalid", "baseline", "const", NONMATCHING, False),
    _Case("single-allOf-valid", "single", "allOf", MATCHING, True),
    _Case("redundant-allOf-valid", "redundant", "allOf", MATCHING, True),
    _Case("redundant-anyOf-invalid", "redundant", "anyOf", NONMATCHING, False),
    _Case("true-end-allOf-valid", "true-end", "allOf", MATCHING, True),
    _Case("true-end-allOf-invalid", "true-end", "allOf", NONMATCHING, False),
    _Case(
        "true-end-anyOf-always-valid",
        "true-end",
        "anyOf",
        NONMATCHING,
        True,
    ),
    _Case("false-end-anyOf-valid", "false-end", "anyOf", MATCHING, True),
    _Case("false-end-anyOf-invalid", "false-end", "anyOf", NONMATCHING, False),
    _Case("false-end-oneOf-valid", "false-end", "oneOf", MATCHING, True),
    _Case("false-end-oneOf-invalid", "false-end", "oneOf", NONMATCHING, False),
)


def bench_useless_applicators(b):
    """
    Benchmark applicators padded with redundant or boolean subschemas.
    """
    for case in CASES:
        if not b.selected(case.id):
            continue
        validator = Validator(_make_schema(case.group, case.applicator))
        b.case(
            case.id,
            validator.is_valid,
            case.instance,
            expect=case.expected,
        )
