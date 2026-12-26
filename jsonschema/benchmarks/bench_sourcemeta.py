"""
Real-world corpus benchmarks from sourcemeta-research/jsonschema-benchmark.

Uses the 37 schemas and ~29,000 valid JSONL instances from
`sourcemeta-research/jsonschema-benchmark
<https://github.com/sourcemeta-research/jsonschema-benchmark>`_.

The upstream repository has no license file, so fixtures are never vendored
here; instead they are fetched sparsely at a pinned commit into
``.cache/benchmarks`` (override via ``--sourcemeta-dir`` or
``SOURCEMETA_BENCHMARKS``).

By default each schema validates up to ``10`` instances (``--max-docs``) so
local runs stay fast; pass ``--max-docs=0`` to validate every document.
"""

from __future__ import annotations

import json

import pytest

from jsonschema.validators import validator_for

SCHEMAS: tuple[str, ...] = (
    "ansible-meta",
    "aws-cdk",
    "babelrc",
    "clang-format",
    "cmake-presets",
    "code-climate",
    "cql2",
    "cspell",
    "cypress",
    "deno",
    "dependabot",
    "draft-04",
    "fabric-mod",
    "geojson",
    "gitpod-configuration",
    "helm-chart-lock",
    "importmap",
    "jasmine",
    "jsconfig",
    "jshintrc",
    "krakend",
    "lazygit",
    "lerna",
    "nest-cli",
    "omnisharp",
    "openapi",
    "pre-commit-hooks",
    "pulumi",
    "semantic-release",
    "stale",
    "stylecop",
    "tmuxinator",
    "ui5",
    "ui5-manifest",
    "unreal-engine-uproject",
    "vercel",
    "yamllint",
)


def _validate_all(validator, instances) -> bool:
    return all(validator.is_valid(instance) for instance in instances)


@pytest.mark.parametrize("name", SCHEMAS)
def bench_sourcemeta(benchmark, sourcemeta_schemas, max_docs, name):
    """
    Benchmark ``Validator.is_valid`` across a Sourcemeta schema corpus.
    """
    schema_dir = sourcemeta_schemas.path / name
    schema = json.loads(
        (schema_dir / "schema.json").read_text(encoding="utf-8"),
    )
    lines = (
        (schema_dir / "instances.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    )
    if max_docs > 0:
        lines = lines[:max_docs]
    instances = [json.loads(line) for line in lines if line]
    assert instances, f"{name}: no instances loaded"

    validator = validator_for(schema)(schema)
    if sourcemeta_schemas.commit is not None:
        benchmark.extra_info["suite_commit"] = sourcemeta_schemas.commit
    benchmark.extra_info["max_docs"] = max_docs or "all"
    assert benchmark(_validate_all, validator, instances)
