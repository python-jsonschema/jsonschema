"""
Pytest configuration and shared fixtures for ``jsonschema`` benchmarks.

External benchmark corpora are never committed to this repository; session
fixtures resolve them lazily (only when a benchmark that uses them runs) via:

1. CLI option (``--jsonschema-rs-dir`` / ``--sourcemeta-dir``),
2. environment variable (``JSONSCHEMA_RS_BENCHMARKS`` /
   ``SOURCEMETA_BENCHMARKS``), or
3. a pinned sparse checkout cached under ``.cache/benchmarks`` (overridable
   via ``JSONSCHEMA_BENCHMARK_CACHE``).
"""

from __future__ import annotations

from pathlib import Path
import os
import shutil
import subprocess
import tempfile

from attrs import frozen
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CACHE_DIR = REPO_ROOT / ".cache" / "benchmarks"
DEFAULT_MAX_DOCS = 10


@frozen
class ExternalSuite:
    """
    Pinned upstream git repository containing external benchmark fixtures.
    """

    name: str
    url: str
    commit: str
    sparse_paths: tuple[str, ...]
    env_var: str
    cli_option: str


@frozen
class ResolvedSuite:
    """
    Resolved local fixture directory and pinned commit for an external suite.
    """

    path: Path
    commit: str | None


JSONSCHEMA_RS = ExternalSuite(
    name="jsonschema-rs",
    url="https://github.com/Stranger6667/jsonschema.git",
    commit=(
        "5aea10aedfd9b9fda1b401811d25c19b9c2fb77e"  # pragma: allowlist secret
    ),
    sparse_paths=("crates/benchmark/data",),
    env_var="JSONSCHEMA_RS_BENCHMARKS",
    cli_option="--jsonschema-rs-dir",
)

SOURCEMETA = ExternalSuite(
    name="sourcemeta-jsonschema-benchmark",
    url="https://github.com/sourcemeta-research/jsonschema-benchmark.git",
    commit=(
        "348577f6e509d8b60dd1c154f79ceb8b0279cad7"  # pragma: allowlist secret
    ),
    sparse_paths=("schemas",),
    env_var="SOURCEMETA_BENCHMARKS",
    cli_option="--sourcemeta-dir",
)


def _git(*args: str, cwd: Path) -> None:
    git = shutil.which("git")
    if git is None:
        raise RuntimeError("git is required to fetch external benchmark data")
    subprocess.run(  # noqa: S603
        [git, *args],
        cwd=cwd,
        check=True,
        stdout=subprocess.DEVNULL,
    )


def ensure_suite(
    suite: ExternalSuite,
    override: str | None = None,
) -> ResolvedSuite:
    """
    Return the local path to an external benchmark suite, fetching if needed.
    """
    explicit = override or os.environ.get(suite.env_var)
    if explicit:
        path = Path(explicit).resolve()
        if not path.is_dir():
            raise FileNotFoundError(
                f"{suite.name} directory does not exist: {path}",
            )
        return ResolvedSuite(path=path, commit=None)

    cache_root = Path(
        os.environ.get("JSONSCHEMA_BENCHMARK_CACHE", DEFAULT_CACHE_DIR),
    ).resolve()
    target = cache_root / f"{suite.name}-{suite.commit[:12]}"
    if target.is_dir() and all(
        (target / rel).exists() for rel in suite.sparse_paths
    ):
        return ResolvedSuite(path=target, commit=suite.commit)

    if target.exists():
        shutil.rmtree(target)

    cache_root.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f"{suite.name}-", dir=cache_root))
    try:
        _git("init", "-q", cwd=tmp)
        _git("remote", "add", "origin", suite.url, cwd=tmp)
        _git("sparse-checkout", "init", "--cone", cwd=tmp)
        _git("sparse-checkout", "set", *suite.sparse_paths, cwd=tmp)
        _git(
            "fetch",
            "-q",
            "--depth=1",
            "--filter=blob:none",
            "origin",
            suite.commit,
            cwd=tmp,
        )
        _git("checkout", "-q", "FETCH_HEAD", cwd=tmp)
        try:
            tmp.rename(target)
        except OSError:
            if not target.is_dir():
                raise
            shutil.rmtree(tmp, ignore_errors=True)
    except subprocess.CalledProcessError as err:
        shutil.rmtree(tmp, ignore_errors=True)
        raise RuntimeError(
            f"Failed to fetch {suite.name} from {suite.url}. "
            f"For offline use, pass {suite.cli_option} or set "
            f"{suite.env_var}.",
        ) from err
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise

    return ResolvedSuite(path=target, commit=suite.commit)


def pytest_addoption(parser):
    """
    Register benchmark-specific CLI options.
    """
    group = parser.getgroup("jsonschema benchmarks")
    group.addoption(
        JSONSCHEMA_RS.cli_option,
        default=None,
        help="Path to a local checkout of Stranger6667/jsonschema.",
    )
    group.addoption(
        SOURCEMETA.cli_option,
        default=None,
        help=(
            "Path to a local checkout of "
            "sourcemeta-research/jsonschema-benchmark."
        ),
    )
    group.addoption(
        "--max-docs",
        type=int,
        default=DEFAULT_MAX_DOCS,
        help=(
            "Max instances validated per Sourcemeta schema; 0 for all "
            f"(default: {DEFAULT_MAX_DOCS})."
        ),
    )


def pytest_configure(config):
    """
    Validate custom benchmark options.
    """
    if config.getoption("--max-docs") < 0:
        raise pytest.UsageError("--max-docs must be >= 0")


@pytest.fixture(scope="session")
def jsonschema_rs_data(request) -> ResolvedSuite:
    """
    Return the fixture directory and commit for Stranger6667/jsonschema.
    """
    resolved = ensure_suite(
        JSONSCHEMA_RS,
        override=request.config.getoption(JSONSCHEMA_RS.cli_option),
    )
    data_dir = resolved.path / "crates" / "benchmark" / "data"
    if not data_dir.is_dir():
        data_dir = resolved.path
    if not (data_dir / "openapi.json").is_file():
        raise FileNotFoundError(
            f"Expected Stranger6667/jsonschema fixtures in {data_dir}",
        )
    return ResolvedSuite(path=data_dir, commit=resolved.commit)


@pytest.fixture(scope="session")
def sourcemeta_schemas(request) -> ResolvedSuite:
    """
    Return the ``schemas/`` directory and commit for sourcemeta benchmarks.
    """
    resolved = ensure_suite(
        SOURCEMETA,
        override=request.config.getoption(SOURCEMETA.cli_option),
    )
    schemas_dir = resolved.path / "schemas"
    if not schemas_dir.is_dir():
        schemas_dir = resolved.path
    if not any((p / "schema.json").is_file() for p in schemas_dir.iterdir()):
        raise FileNotFoundError(
            f"Expected sourcemeta schema directories in {schemas_dir}",
        )
    return ResolvedSuite(path=schemas_dir, commit=resolved.commit)


@pytest.fixture(scope="session")
def max_docs(request) -> int:
    """
    Return the configured per-schema instance cap for Sourcemeta.
    """
    return request.config.getoption("--max-docs")
