"""
Benchmarks for optional-extra ``FormatChecker`` formats.

Exercises all formats enabled by the ``format`` or ``format-nongpl`` extras
(``date-time``, ``time``, ``uri``, ``uri-reference``, ``iri``,
``iri-reference``, ``hostname``, ``idn-hostname``, ``json-pointer``,
``relative-json-pointer``, ``uri-template``, and ``duration``). Skips cleanly
when neither extra is installed.
"""

from jsonschema import Draft202012Validator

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


def _count_errors(validator, instance) -> int:
    return len(list(validator.iter_errors(instance)))


def bench_format_extras(b):
    """
    Benchmark optional-extra ``FormatChecker`` formats.
    """
    want_valid = b.selected("valid")
    want_invalid = b.selected("invalid")
    if not (want_valid or want_invalid):
        return
    registered = Draft202012Validator.FORMAT_CHECKER.checkers
    missing = [fmt for fmt in EXTRAS_FORMATS if fmt not in registered]
    if missing:
        reason = (
            "requires format or format-nongpl extra "
            f"(missing: {', '.join(missing)})"
        )
        if want_valid:
            b.skip("valid", reason)
        if want_invalid:
            b.skip("invalid", reason)
        return

    count = 100
    validator = Draft202012Validator(
        _format_schema(EXTRAS_FORMATS),
        format_checker=Draft202012Validator.FORMAT_CHECKER,
    )
    extra_info = {"format_checkers": sorted(EXTRAS_FORMATS)}
    if want_valid:
        instance = _make_extras_format_valid(count)
        b.case(
            "valid",
            validator.is_valid,
            instance,
            expect=True,
            extra_info=extra_info,
        )
    if want_invalid:
        instance = _make_extras_format_invalid(count)
        b.case(
            "invalid",
            _count_errors,
            validator,
            instance,
            expect=count * len(EXTRAS_FORMATS),
            extra_info=extra_info,
        )
