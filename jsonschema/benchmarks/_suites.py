"""
Shared corpus resolution and CLI option parsing for ``jsonschema`` benchmarks.

External benchmark corpora are never committed to this repository; helpers
resolve them lazily (only when a benchmark that uses them is selected) via:

1. CLI option (``-- --jsonschema-rs-dir`` / ``-- --sourcemeta-dir``),
2. environment variable (``JSONSCHEMA_RS_BENCHMARKS`` /
   ``SOURCEMETA_BENCHMARKS``), or
3. a pinned sparse checkout cached under ``.cache/benchmarks`` (overridable
   via ``JSONSCHEMA_BENCHMARK_CACHE``).
"""

from contextlib import contextmanager
from functools import cache
from pathlib import Path
import argparse
import fcntl
import json
import os
import shutil
import subprocess
import tempfile

from attrs import frozen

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


@frozen
class SuiteOptions:
    """
    Parsed benchmark CLI options forwarded after ``--``.
    """

    jsonschema_rs_dir: str | None = None
    sourcemeta_dir: str | None = None
    max_docs: int = DEFAULT_MAX_DOCS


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
    subprocess.run(  # noqa: S603
        ["git", *args],  # noqa: S607
        cwd=cwd,
        check=True,
        stdout=subprocess.DEVNULL,
    )


@contextmanager
def _fetch_lock(lock_path: Path):
    with lock_path.open("a+b") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _is_suite_ready(target: Path, suite: ExternalSuite) -> bool:
    return target.is_dir() and all(
        (target / rel).exists() for rel in suite.sparse_paths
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
    if _is_suite_ready(target, suite):
        return ResolvedSuite(path=target, commit=suite.commit)

    cache_root.mkdir(parents=True, exist_ok=True)
    lock_path = cache_root / f".{suite.name}-{suite.commit[:12]}.lock"
    with _fetch_lock(lock_path):
        if _is_suite_ready(target, suite):
            return ResolvedSuite(path=target, commit=suite.commit)
        if target.exists():
            shutil.rmtree(target)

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
            tmp.rename(target)
        except subprocess.CalledProcessError as err:
            shutil.rmtree(tmp, ignore_errors=True)
            raise RuntimeError(
                f"Failed to fetch {suite.name} from {suite.url}. "
                f"For offline use, pass -- {suite.cli_option} or set "
                f"{suite.env_var}.",
            ) from err
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise

    return ResolvedSuite(path=target, commit=suite.commit)


def _non_negative_int(raw: str) -> int:
    value = int(raw)
    if value < 0:
        raise argparse.ArgumentTypeError("--max-docs must be >= 0")
    return value


@cache
def _parse_args_cached(argv: tuple[str, ...]) -> SuiteOptions:
    parser = argparse.ArgumentParser(prog="jsonschema-benchmarks")
    parser.add_argument(
        JSONSCHEMA_RS.cli_option,
        default=None,
        help="Path to a local checkout of Stranger6667/jsonschema.",
    )
    parser.add_argument(
        SOURCEMETA.cli_option,
        default=None,
        help=(
            "Path to a local checkout of "
            "sourcemeta-research/jsonschema-benchmark."
        ),
    )
    parser.add_argument(
        "--max-docs",
        type=_non_negative_int,
        default=DEFAULT_MAX_DOCS,
        help=(
            "Max instances validated per Sourcemeta schema; 0 for all "
            f"(default: {DEFAULT_MAX_DOCS})."
        ),
    )
    ns = parser.parse_args(list(argv))
    return SuiteOptions(
        jsonschema_rs_dir=ns.jsonschema_rs_dir,
        sourcemeta_dir=ns.sourcemeta_dir,
        max_docs=ns.max_docs,
    )


def parse_args(argv=()) -> SuiteOptions:
    """
    Parse custom benchmark CLI flags forwarded by Melpomene after ``--``.
    """
    return _parse_args_cached(tuple(argv))


@cache
def _resolve_jsonschema_rs(override: str | None) -> ResolvedSuite:
    resolved = ensure_suite(JSONSCHEMA_RS, override=override)
    data_dir = resolved.path / "crates" / "benchmark" / "data"
    if not data_dir.is_dir():
        data_dir = resolved.path
    if not (data_dir / "openapi.json").is_file():
        raise FileNotFoundError(
            f"Expected Stranger6667/jsonschema fixtures in {data_dir}",
        )
    return ResolvedSuite(path=data_dir, commit=resolved.commit)


def jsonschema_rs_data(argv=()) -> ResolvedSuite:
    """
    Return the fixture directory and commit for Stranger6667/jsonschema.
    """
    return _resolve_jsonschema_rs(parse_args(argv).jsonschema_rs_dir)


@cache
def _resolve_sourcemeta(override: str | None) -> ResolvedSuite:
    resolved = ensure_suite(SOURCEMETA, override=override)
    schemas_dir = resolved.path / "schemas"
    if not schemas_dir.is_dir():
        schemas_dir = resolved.path
    if not any((p / "schema.json").is_file() for p in schemas_dir.iterdir()):
        raise FileNotFoundError(
            f"Expected sourcemeta schema directories in {schemas_dir}",
        )
    return ResolvedSuite(path=schemas_dir, commit=resolved.commit)


def sourcemeta_schemas(argv=()) -> ResolvedSuite:
    """
    Return the ``schemas/`` directory and commit for sourcemeta benchmarks.
    """
    return _resolve_sourcemeta(parse_args(argv).sourcemeta_dir)


@cache
def load_json(path: Path):
    """
    Load and cache a JSON fixture file within the current worker process.
    """
    return json.loads(path.read_text(encoding="utf-8"))
