"""
Benchmarks for Python ``jsonschema`` APIs poorly covered by external suites.

Covers ``iter_errors`` (15k errors), ``ErrorTree`` (3k errors),
``best_match`` over nested ``oneOf`` contexts, ``FormatChecker`` (split
cleanly between stdlib-backed formats and optional-extra formats), and
one-shot ``jsonschema.validate``.
"""

from __future__ import annotations

import pytest

from jsonschema import Draft202012Validator, validate
from jsonschema.exceptions import ErrorTree, best_match

RECORDS_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$defs": {
        "record": {
            "type": "object",
            "properties": {
                "id": {"type": "integer"},
                "name": {"type": "string"},
                "address": {
                    "type": "object",
                    "properties": {
                        "zip": {"type": "string", "maxLength": 5},
                    },
                },
            },
            "required": ["id", "name", "email"],
        },
    },
    "type": "object",
    "properties": {
        "records": {
            "type": "array",
            "items": {"$ref": "#/$defs/record"},
        },
    },
    "required": ["records"],
}

UNION_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "event": {
            "oneOf": [
                {
                    "type": "object",
                    "properties": {
                        "kind": {"const": "click"},
                        "x": {"type": "number"},
                        "y": {"type": "number"},
                    },
                    "required": ["kind", "x", "y"],
                    "additionalProperties": False,
                },
                {
                    "type": "object",
                    "properties": {
                        "kind": {"const": "keypress"},
                        "key": {"type": "string", "minLength": 1},
                        "modifiers": {
                            "type": "array",
                            "items": {"enum": ["ctrl", "alt", "shift"]},
                        },
                    },
                    "required": ["kind", "key"],
                    "additionalProperties": False,
                },
                {
                    "type": "object",
                    "properties": {
                        "kind": {"const": "navigate"},
                        "url": {"type": "string"},
                        "status": {"type": "integer", "minimum": 100},
                    },
                    "required": ["kind", "url", "status"],
                    "additionalProperties": False,
                },
            ],
        },
    },
    "required": ["event"],
}

UNION_INVALID = {
    "event": {
        "kind": "keypress",
        "key": "",
        "modifiers": ["ctrl", "meta"],
    },
}

STDLIB_FORMATS = ("uuid", "date", "email", "ipv4", "ipv6", "regex")

EXTRAS_FORMATS = (
    "date-time",
    "time",
    "uri",
    "uri-reference",
    "iri",
    "iri-reference",
    "hostname",
    "idn-hostname",
    "json-pointer",
    "relative-json-pointer",
    "uri-template",
    "duration",
)


def _format_schema(formats: tuple[str, ...]):
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "array",
        "items": {
            "type": "object",
            "properties": {
                fmt: {"type": "string", "format": fmt} for fmt in formats
            },
        },
    }


def _make_records_valid(count: int):
    return {
        "records": [
            {
                "id": i,
                "name": f"User {i}",
                "email": f"user{i}@example.com",
                "address": {"zip": f"{10000 + i:05d}"},
            }
            for i in range(count)
        ],
    }


def _make_records_invalid(count: int):
    # Three errors per record: wrong type for id, missing email, long zip.
    return {
        "records": [
            {
                "id": str(i),
                "name": f"User {i}",
                "address": {"zip": f"{100000 + i}"},
            }
            for i in range(count)
        ],
    }


def _make_stdlib_format_valid(count: int):
    return [
        {
            "uuid": f"550e8400-e29b-41d4-a716-{i:012x}",
            "date": f"2026-{(i % 12) + 1:02d}-{(i % 28) + 1:02d}",
            "email": f"user{i}@example{i % 10}.com",
            "ipv4": f"192.0.2.{i % 256}",
            "ipv6": f"2001:db8::{i:x}",
            "regex": f"^[a-z0-9_-]{{{i + 1},{i + 16}}}$",
        }
        for i in range(count)
    ]


def _make_stdlib_format_invalid(count: int):
    return [
        {
            "uuid": f"not-a-uuid-{i}",
            "date": f"2026-99-{i % 90 + 10:02d}",
            "email": f"missing-at-sign-{i}",
            "ipv4": f"999.0.2.{i % 256}",
            "ipv6": f"not::an::ipv6::{i:x}",
            "regex": f"[unclosed-{i}",
        }
        for i in range(count)
    ]


def _make_extras_format_valid(count: int):
    return [
        {
            "date-time": (
                f"2026-{(i % 12) + 1:02d}-{(i % 28) + 1:02d}"
                f"T16:00:{i % 60:02d}Z"
            ),
            "time": f"{i % 24:02d}:{i % 60:02d}:00Z",
            "uri": f"https://example.com/resource/{i}?a={i}",
            "uri-reference": f"/resource/{i}#section-{i}",
            "iri": f"https://example.com/caf\u00e9/{i}",
            "iri-reference": f"/caf\u00e9/{i}#s",
            "hostname": f"host-{i}.example.com",
            "idn-hostname": f"caf\u00e9-{i}.example.com",
            "json-pointer": f"/items/{i}/name",
            "relative-json-pointer": f"{i % 5}/items/{i}",
            "uri-template": f"https://example.com/users/{{id_{i}}}",
            "duration": f"P{(i % 30) + 1}DT{i % 24}H",
        }
        for i in range(count)
    ]


def _make_extras_format_invalid(count: int):
    return [
        {
            "date-time": f"not-a-timestamp-{i}",
            "time": f"99:{i % 60:02d}:00",
            "uri": f"://bad uri {i}",
            "uri-reference": f"http://exa mple.com/{i}",
            "iri": f"://bad iri {i}",
            "iri-reference": f"http://exa mple.com/caf\u00e9/{i}",
            "hostname": f"-bad_host_{i}-",
            "idn-hostname": f"-bad_idn_{i}-",
            "json-pointer": f"missing-leading-slash/{i}",
            "relative-json-pointer": f"0{i + 1}/bad-leading-zero",
            "uri-template": f"https://example.com/{{unclosed_{i}",
            "duration": f"P{i}Q",
        }
        for i in range(count)
    ]


def bench_iter_errors(benchmark):
    """
    Benchmark collecting 15,000 errors via ``iter_errors``.
    """
    count = 5000
    errors_per_record = 3
    validator = Draft202012Validator(RECORDS_SCHEMA)
    instance = _make_records_invalid(count)
    errors = benchmark(lambda: list(validator.iter_errors(instance)))
    assert len(errors) == count * errors_per_record


def bench_error_tree(benchmark):
    """
    Benchmark building an ``ErrorTree`` over 3,000 errors.
    """
    count = 1000
    errors_per_record = 3
    validator = Draft202012Validator(RECORDS_SCHEMA)
    errors = list(validator.iter_errors(_make_records_invalid(count)))
    tree = benchmark(ErrorTree, errors)
    assert len(tree) == count * errors_per_record


def bench_best_match(benchmark):
    """
    Benchmark ``best_match`` over nested ``oneOf`` error contexts.
    """
    validator = Draft202012Validator(UNION_SCHEMA)
    errors = list(validator.iter_errors(UNION_INVALID))
    error = benchmark(best_match, errors)
    assert error is not None
    assert error.validator == "minLength"


@pytest.mark.parametrize("valid", [True, False], ids=["valid", "invalid"])
def bench_format_stdlib(benchmark, valid):
    """
    Benchmark stdlib-backed ``FormatChecker`` formats.
    """
    count = 100
    validator = Draft202012Validator(
        _format_schema(STDLIB_FORMATS),
        format_checker=Draft202012Validator.FORMAT_CHECKER,
    )
    benchmark.extra_info["format_checkers"] = sorted(STDLIB_FORMATS)
    if valid:
        instance = _make_stdlib_format_valid(count)
        assert benchmark(validator.is_valid, instance)
    else:
        instance = _make_stdlib_format_invalid(count)
        errors = benchmark(lambda: list(validator.iter_errors(instance)))
        assert len(errors) == count * len(STDLIB_FORMATS)


@pytest.mark.parametrize("valid", [True, False], ids=["valid", "invalid"])
def bench_format_extras(benchmark, valid):
    """
    Benchmark optional-extra ``FormatChecker`` formats.
    """
    registered = Draft202012Validator.FORMAT_CHECKER.checkers
    missing = [fmt for fmt in EXTRAS_FORMATS if fmt not in registered]
    if missing:
        pytest.skip(
            "requires --extra=format or --extra=format-nongpl "
            f"(missing: {', '.join(missing)})",
        )

    count = 100
    validator = Draft202012Validator(
        _format_schema(EXTRAS_FORMATS),
        format_checker=Draft202012Validator.FORMAT_CHECKER,
    )
    benchmark.extra_info["format_checkers"] = sorted(EXTRAS_FORMATS)
    if valid:
        instance = _make_extras_format_valid(count)
        assert benchmark(validator.is_valid, instance)
    else:
        instance = _make_extras_format_invalid(count)
        errors = benchmark(lambda: list(validator.iter_errors(instance)))
        assert len(errors) == count * len(EXTRAS_FORMATS)


def bench_validate_oneshot(benchmark):
    """
    Benchmark one-shot ``jsonschema.validate`` (including metaschema).
    """
    instance = _make_records_valid(50)
    benchmark(validate, instance, RECORDS_SCHEMA)
