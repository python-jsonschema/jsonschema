"""
Real-world corpus benchmarks from sourcemeta-research/jsonschema-benchmark.

Uses the 37 schemas and ~29,000 valid JSONL instances from
`sourcemeta-research/jsonschema-benchmark
<https://github.com/sourcemeta-research/jsonschema-benchmark>`_.

The upstream repository has no license file, so fixtures are never vendored
here; instead they are fetched sparsely at a pinned commit into
``.cache/benchmarks`` (override via ``-- --sourcemeta-dir`` or
``SOURCEMETA_BENCHMARKS``).

By default each schema validates up to ``10`` instances (``-- --max-docs``) so
local runs stay fast; pass ``-- --max-docs=0`` to validate every document.
"""

from itertools import islice
import json

from jsonschema.benchmarks._suites import (
    load_json,
    parse_args,
    sourcemeta_schemas,
)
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


def bench_sourcemeta(b):
    """
    Benchmark ``Validator.is_valid`` across a Sourcemeta schema corpus.
    """
    selected = [name for name in SCHEMAS if b.selected(name)]
    if not selected:
        return
    options = parse_args(b.args)
    max_docs = options.max_docs
    schemas = sourcemeta_schemas(b.args)
    extra_info = {"max_docs": max_docs or "all"}
    if schemas.commit is not None:
        extra_info["suite_commit"] = schemas.commit

    for name in selected:
        schema_dir = schemas.path / name
        schema = load_json(schema_dir / "schema.json")
        with (schema_dir / "instances.jsonl").open(encoding="utf-8") as fh:
            raw_lines = islice(fh, max_docs) if max_docs > 0 else fh
            instances = [
                json.loads(line) for line in raw_lines if line.strip()
            ]
        assert instances, f"{name}: no instances loaded"

        validator = validator_for(schema)(schema)
        b.case(
            name,
            _validate_all,
            validator,
            instances,
            expect=True,
            extra_info=extra_info,
        )
