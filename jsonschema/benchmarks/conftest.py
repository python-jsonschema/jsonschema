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

from collections import defaultdict
from pathlib import Path
from statistics import geometric_mean, median
import json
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


_CHANGE_THRESHOLD = 0.05
_HIGH_JITTER_THRESHOLD = 0.15
_MAX_SHOWN_SPEEDUPS = 10
_MAX_SHOWN_NOISY = 5
_TIME_UNITS = ((1.0, "s"), (1e-3, "ms"), (1e-6, "us"))


@frozen
class _Match:
    name: str
    group: str
    base_median: float
    curr_median: float
    ratio: float
    disjoint_iqr: bool


def _format_duration(seconds: float) -> str:
    for scale, unit in _TIME_UNITS:
        if seconds >= scale:
            precision = 3 if unit == "s" else 2
            return f"{seconds / scale:.{precision}f} {unit}"
    return f"{seconds * 1e9:.1f} ns"


def _format_ratio(ratio: float) -> str:
    if ratio >= 1.0:
        return f"{ratio:.2f}x faster"
    return f"{ratio:.2f}x ({1.0 / ratio:.2f}x slower)"


def _baseline_commit_label(storage, path) -> str:
    base_dir = getattr(storage, "path", None)
    if base_dir is None:
        return ""
    try:
        data = json.loads((Path(base_dir) / path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    commit_info = data.get("commit_info") or {}
    sha = commit_info.get("id")
    if not sha or sha == "unversioned":
        return ""
    dirty = "-dirty" if commit_info.get("dirty") else ""
    return f" [{sha[:8]}{dirty}]"


def _warn_if_high_jitter(terminalreporter, label: str, stats_pairs) -> None:
    rel_iqrs = [iqr / med for iqr, med in stats_pairs if med > 0]
    if not rel_iqrs:
        return
    med_jitter = median(rel_iqrs)
    if med_jitter > _HIGH_JITTER_THRESHOLD:
        high = sum(1 for r in rel_iqrs if r > _HIGH_JITTER_THRESHOLD)
        terminalreporter.write_line(
            f"WARNING: high {label} jitter "
            f"(median IQR/median={med_jitter:.1%}, "
            f"{high}/{len(rel_iqrs)} >{_HIGH_JITTER_THRESHOLD:.0%}); "
            f"check thermal throttling or background load.",
            yellow=True,
            bold=True,
        )


def _format_bounds(ratios: list[float]) -> str:
    if len(ratios) <= 1:
        return ""
    return f"  [min={min(ratios):.2f}x, max={max(ratios):.2f}x]"


def _write_change_section(
    terminalreporter,
    title: str,
    rows: list[_Match],
    *,
    is_speedup: bool,
    limit: int | None = None,
) -> None:
    if not rows:
        return
    color = {"green": True} if is_speedup else {"red": True}
    terminalreporter.write_line(f"{title} ({len(rows)}):", bold=True, **color)
    shown = rows if limit is None else rows[:limit]
    for m in shown:
        factor = (
            f"{m.ratio:.2f}x faster"
            if is_speedup
            else f"{1.0 / m.ratio:.2f}x slower"
        )
        terminalreporter.write_line(
            f"  {m.name:<50} {_format_duration(m.base_median):>10} -> "
            f"{_format_duration(m.curr_median):>10} ({factor})",
            **color,
        )
    if limit is not None and len(rows) > limit:
        terminalreporter.write_line(f"  ... and {len(rows) - limit} more")


@pytest.hookimpl(trylast=True)
def pytest_terminal_summary(terminalreporter):
    """
    Report geometric mean speedup, per-group rollups, jitter, and regressions.
    """
    bs = getattr(terminalreporter.config, "_benchmarksession", None)
    if bs is None or bs.disabled or bs.quiet or not bs.benchmarks:
        return

    current = {
        bench.fullname: bench
        for bench in bs.benchmarks
        if bench and bench.stats.median > 0
    }
    if not current:
        return

    _warn_if_high_jitter(
        terminalreporter,
        "current",
        ((b.stats.iqr, b.stats.median) for b in current.values()),
    )
    if not bs.compared_mapping:
        return

    fast_cutoff = 1.0 + _CHANGE_THRESHOLD
    slow_cutoff = 1.0 / fast_cutoff

    for path, baseline_map in bs.compared_mapping.items():
        matched: list[_Match] = []
        by_group: dict[str, list[float]] = defaultdict(list)
        base_jitter_pairs: list[tuple[float, float]] = []
        param_mismatches: list[str] = []

        for fullname, curr_bench in current.items():
            saved = baseline_map.get(fullname)
            if saved is None:
                continue
            base = saved["stats"]
            base_median = base["median"]
            if base_median <= 0:
                continue
            curr = curr_bench.stats
            base_q1 = base.get("q1", base_median)
            base_q3 = base.get("q3", base_median)
            name = fullname.split("::", 1)[-1]
            group = name.split("[", 1)[0]
            ratio = base_median / curr.median
            matched.append(
                _Match(
                    name=name,
                    group=group,
                    base_median=base_median,
                    curr_median=curr.median,
                    ratio=ratio,
                    disjoint_iqr=curr.q3 < base_q1 or curr.q1 > base_q3,
                ),
            )
            by_group[group].append(ratio)
            base_jitter_pairs.append((base.get("iqr", 0.0), base_median))
            if (curr_bench.extra_info or {}) != (
                saved.get("extra_info") or {}
            ):
                param_mismatches.append(name)

        commit_label = _baseline_commit_label(bs.storage, path)
        terminalreporter.write_sep(
            "-",
            f"comparison summary vs {Path(path).name}{commit_label} (median)",
        )
        _warn_if_high_jitter(terminalreporter, "baseline", base_jitter_pairs)
        if set(current) != set(baseline_map):
            terminalreporter.write_line(
                f"WARNING: selection mismatch "
                f"(current={len(current)}, baseline={len(baseline_map)}, "
                f"matched={len(matched)}); "
                f"cross-benchmark JIT/cache state may differ.",
                yellow=True,
                bold=True,
            )
        if param_mismatches:
            terminalreporter.write_line(
                f"WARNING: extra_info differs on "
                f"{len(param_mismatches)}/{len(matched)} benchmarks "
                f"(e.g. {param_mismatches[0]}); workload may not match.",
                yellow=True,
                bold=True,
            )
        if not matched:
            terminalreporter.write_line("No matching benchmarks to compare.")
            continue

        ratios = [m.ratio for m in matched]
        overall = geometric_mean(ratios)
        terminalreporter.write_line(
            f"Overall geometric mean (n={len(ratios)}): "
            f"{_format_ratio(overall)}{_format_bounds(ratios)}",
            green=overall >= fast_cutoff,
            red=overall <= slow_cutoff,
            bold=True,
        )

        if len(by_group) > 1:
            for group in sorted(by_group):
                group_ratios = by_group[group]
                ratio_text = _format_ratio(geometric_mean(group_ratios))
                bounds = _format_bounds(group_ratios)
                padded = f"{ratio_text:<22}" if bounds else ratio_text
                terminalreporter.write_line(
                    f"  {group:<28} (n={len(group_ratios):2d}): "
                    f"{padded}{bounds}",
                )

        _write_change_section(
            terminalreporter,
            f"Regressions (>{_CHANGE_THRESHOLD:.0%} slower, disjoint IQR)",
            sorted(
                (
                    m
                    for m in matched
                    if m.ratio < slow_cutoff and m.disjoint_iqr
                ),
                key=lambda m: m.ratio,
            ),
            is_speedup=False,
        )
        _write_change_section(
            terminalreporter,
            f"Speedups (>{_CHANGE_THRESHOLD:.0%} faster, disjoint IQR)",
            sorted(
                (
                    m
                    for m in matched
                    if m.ratio > fast_cutoff and m.disjoint_iqr
                ),
                key=lambda m: m.ratio,
                reverse=True,
            ),
            is_speedup=True,
            limit=_MAX_SHOWN_SPEEDUPS,
        )

        noisy = [
            m
            for m in matched
            if (m.ratio < slow_cutoff or m.ratio > fast_cutoff)
            and not m.disjoint_iqr
        ]
        if noisy:
            shown = ", ".join(m.name for m in noisy[:_MAX_SHOWN_NOISY])
            extra = (
                f", ... (+{len(noisy) - _MAX_SHOWN_NOISY})"
                if len(noisy) > _MAX_SHOWN_NOISY
                else ""
            )
            terminalreporter.write_line(
                f"Noisy >{_CHANGE_THRESHOLD:.0%} shifts "
                f"(overlapping IQR, {len(noisy)}): {shown}{extra}",
                yellow=True,
            )
