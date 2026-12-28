"""
Benchmarks for Python ``jsonschema`` APIs poorly covered by external suites.

Covers ``iter_errors`` (15k errors), ``ErrorTree`` (3k errors),
``best_match`` over nested ``oneOf`` contexts, stdlib-backed
``FormatChecker`` formats, and one-shot ``jsonschema.validate``.
"""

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


def _count_errors(validator, instance) -> int:
    return len(list(validator.iter_errors(instance)))


def _error_tree_len(errors) -> int:
    return len(ErrorTree(errors))


def _best_match_validator(errors) -> str | None:
    error = best_match(errors)
    return None if error is None else error.validator


def bench_iter_errors(b):
    """
    Benchmark collecting 15,000 errors via ``iter_errors``.
    """
    if not b.selected(""):
        return
    count = 5000
    errors_per_record = 3
    validator = Draft202012Validator(RECORDS_SCHEMA)
    instance = _make_records_invalid(count)
    b.case(
        "",
        _count_errors,
        validator,
        instance,
        expect=count * errors_per_record,
    )


def bench_error_tree(b):
    """
    Benchmark building an ``ErrorTree`` over 3,000 errors.
    """
    if not b.selected(""):
        return
    count = 1000
    errors_per_record = 3
    validator = Draft202012Validator(RECORDS_SCHEMA)
    errors = list(validator.iter_errors(_make_records_invalid(count)))
    b.case("", _error_tree_len, errors, expect=count * errors_per_record)


def bench_best_match(b):
    """
    Benchmark ``best_match`` over nested ``oneOf`` error contexts.
    """
    if not b.selected(""):
        return
    validator = Draft202012Validator(UNION_SCHEMA)
    errors = list(validator.iter_errors(UNION_INVALID))
    b.case("", _best_match_validator, errors, expect="minLength")


def bench_format_stdlib(b):
    """
    Benchmark stdlib-backed ``FormatChecker`` formats.
    """
    want_valid = b.selected("valid")
    want_invalid = b.selected("invalid")
    if not (want_valid or want_invalid):
        return
    count = 100
    validator = Draft202012Validator(
        _format_schema(STDLIB_FORMATS),
        format_checker=Draft202012Validator.FORMAT_CHECKER,
    )
    extra_info = {"format_checkers": sorted(STDLIB_FORMATS)}
    if want_valid:
        instance = _make_stdlib_format_valid(count)
        b.case(
            "valid",
            validator.is_valid,
            instance,
            expect=True,
            extra_info=extra_info,
        )
    if want_invalid:
        instance = _make_stdlib_format_invalid(count)
        b.case(
            "invalid",
            _count_errors,
            validator,
            instance,
            expect=count * len(STDLIB_FORMATS),
            extra_info=extra_info,
        )


def bench_validate_oneshot(b):
    """
    Benchmark one-shot ``jsonschema.validate`` (including metaschema).
    """
    if not b.selected(""):
        return
    instance = _make_records_valid(50)
    b.case("", validate, instance, RECORDS_SCHEMA, expect=None)
