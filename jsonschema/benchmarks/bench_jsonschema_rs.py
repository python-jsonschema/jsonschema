"""
Real-world macro benchmarks from Stranger6667/jsonschema (MIT-licensed).

Uses the fixtures from `Stranger6667/jsonschema
<https://github.com/Stranger6667/jsonschema>`_, covering Draft 4, Draft 6,
Draft 7, and Draft 2020-12 across large production payloads and schemas:
OpenAPI 3.0 (Zuora), Swagger 2.0 (Kubernetes, valid and single-error invalid),
GeoJSON (Canada), CITM Catalog, FHIR (3.3 MB schema / 10,339 ``$ref``s),
OpenAPI 3.1 (Petstore), Recursive (nested ``oneOf``), Wide Object (1,000
properties), and Fast.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
import json

from attrs import frozen
import pytest

from jsonschema.validators import validator_for

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path
    from typing import Any


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _invalidate_kubernetes(doc: dict[str, Any]) -> dict[str, Any]:
    """
    Introduce a single scalar error early in the Kubernetes Swagger doc.
    """
    return {**doc, "info": {**doc["info"], "version": 1}}


@frozen
class _ValidationCase:
    id: str
    schema_file: str
    instance_file: str
    expected: bool
    transform: Callable[[Any], Any] | None = None


SCHEMA_CASES: tuple[tuple[str, str], ...] = (
    ("openapi", "openapi.json"),
    ("swagger", "swagger.json"),
    ("geojson", "geojson.json"),
    ("citm_catalog", "citm_catalog_schema.json"),
    ("fast", "fast_schema.json"),
    ("fhir", "fhir.schema.json"),
    ("openapi31", "openapi31.json"),
    ("recursive", "recursive_schema.json"),
    ("wide_object", "wide_object_schema.json"),
)

VALIDATION_CASES: tuple[_ValidationCase, ...] = (
    _ValidationCase("openapi-zuora", "openapi.json", "zuora.json", True),
    _ValidationCase(
        "swagger-kubernetes",
        "swagger.json",
        "kubernetes.json",
        True,
    ),
    _ValidationCase(
        "swagger-kubernetes-invalid",
        "swagger.json",
        "kubernetes.json",
        False,
        transform=_invalidate_kubernetes,
    ),
    _ValidationCase("geojson-canada", "geojson.json", "canada.json", True),
    _ValidationCase(
        "citm_catalog",
        "citm_catalog_schema.json",
        "citm_catalog.json",
        True,
    ),
    _ValidationCase("fast-valid", "fast_schema.json", "fast_valid.json", True),
    _ValidationCase(
        "fast-invalid",
        "fast_schema.json",
        "fast_invalid.json",
        False,
    ),
    _ValidationCase(
        "fhir-patient",
        "fhir.schema.json",
        "patient-example-d.json",
        True,
    ),
    _ValidationCase(
        "openapi31-petstore",
        "openapi31.json",
        "petstore31.json",
        True,
    ),
    _ValidationCase(
        "recursive",
        "recursive_schema.json",
        "recursive_instance.json",
        True,
    ),
    _ValidationCase(
        "wide_object-valid",
        "wide_object_schema.json",
        "wide_object_valid.json",
        True,
    ),
    _ValidationCase(
        "wide_object-invalid",
        "wide_object_schema.json",
        "wide_object_invalid.json",
        False,
    ),
)


@pytest.mark.parametrize(
    "case",
    VALIDATION_CASES,
    ids=[case.id for case in VALIDATION_CASES],
)
def bench_is_valid(benchmark, jsonschema_rs_data, case):
    """
    Benchmark ``Validator.is_valid`` on real-world payloads.
    """
    schema = _load_json(jsonschema_rs_data.path / case.schema_file)
    instance = _load_json(jsonschema_rs_data.path / case.instance_file)
    if case.transform is not None:
        instance = case.transform(instance)
    validator = validator_for(schema)(schema)
    if jsonschema_rs_data.commit is not None:
        benchmark.extra_info["suite_commit"] = jsonschema_rs_data.commit
    assert benchmark(validator.is_valid, instance) is case.expected


@pytest.mark.parametrize(
    ("name", "schema_file"),
    SCHEMA_CASES,
    ids=[name for name, _ in SCHEMA_CASES],
)
def bench_create(benchmark, jsonschema_rs_data, name, schema_file):
    """
    Benchmark ``Validator(schema)`` instantiation.
    """
    schema = _load_json(jsonschema_rs_data.path / schema_file)
    cls = validator_for(schema)
    if jsonschema_rs_data.commit is not None:
        benchmark.extra_info["suite_commit"] = jsonschema_rs_data.commit
    benchmark(cls, schema)


@pytest.mark.parametrize(
    ("name", "schema_file"),
    SCHEMA_CASES,
    ids=[name for name, _ in SCHEMA_CASES],
)
def bench_check_schema(benchmark, jsonschema_rs_data, name, schema_file):
    """
    Benchmark ``Validator.check_schema`` against each real-world schema.
    """
    schema = _load_json(jsonschema_rs_data.path / schema_file)
    cls = validator_for(schema)
    if jsonschema_rs_data.commit is not None:
        benchmark.extra_info["suite_commit"] = jsonschema_rs_data.commit
    benchmark(cls.check_schema, schema)
