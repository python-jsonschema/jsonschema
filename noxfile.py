from pathlib import Path
from tempfile import TemporaryDirectory
import os

import nox

ROOT = Path(__file__).parent
PACKAGE = ROOT / "jsonschema"
TYPING_TESTS = ROOT / "jsonschema" / "tests" / "typing"
BENCHMARKS = PACKAGE / "benchmarks"
PYPROJECT = ROOT / "pyproject.toml"
CHANGELOG = ROOT / "CHANGELOG.rst"
DOCS = ROOT / "docs"

_EXTRAS = {
    "no-extras": None,
    "format": "format",
    "format-nongpl": "format-nongpl",
}
EXTRAS = [nox.param(value, id=name) for name, value in _EXTRAS.items()]

SUPPORTED = [
    "pypy3.12",
    "3.12",
    "3.13",
    "3.14t",
    "3.14",
    "3.15t",
    "3.15",
]
LATEST_STABLE = SUPPORTED[-1].removesuffix("t")
LATEST_PYPY = next(
    python for python in reversed(SUPPORTED) if python.startswith("pypy")
)

nox.options.default_venv_backend = "uv"
nox.options.sessions = []


def install(session, *groups, extra=None):
    """
    Install the project and the given dependency group(s) via ``uv sync``.
    """
    session.run_install(
        "uv",
        "sync",
        *([] if extra is None else [f"--extra={extra}"]),
        "--no-default-groups",
        *(arg for group in groups for arg in ("--group", group)),
        f"--python={session.virtualenv.location}",
        env={"UV_PROJECT_ENVIRONMENT": session.virtualenv.location},
    )


def session(default=True, python=LATEST_STABLE, **kwargs):  # noqa: D103
    def _session(fn):
        if default:
            nox.options.sessions.append(kwargs.get("name", fn.__name__))
        return nox.session(python=python, **kwargs)(fn)

    return _session


@session(python=SUPPORTED)
@nox.parametrize("extra", EXTRAS)
def tests(session, extra):
    """
    Run the test suite with a corresponding Python version.
    """
    env = dict(JSON_SCHEMA_TEST_SUITE=str(ROOT / "json"))

    install(session, "test", extra=extra)

    if session.posargs and session.posargs[0] == "coverage":
        if len(session.posargs) > 1 and session.posargs[1] == "github":
            posargs = session.posargs[2:]
            github = Path(os.environ["GITHUB_STEP_SUMMARY"])
        else:
            posargs, github = session.posargs[1:], None

        session.install("coverage[toml]")
        session.run(
            "coverage",
            "run",
            *posargs,
            "-m",
            "virtue",
            PACKAGE,
            env=env,
        )

        if github is None:
            session.run("coverage", "report")
        else:
            with github.open("a") as summary:
                summary.write("### Coverage\n\n")
                summary.flush()  # without a flush, output seems out of order.
                session.run(
                    "coverage",
                    "report",
                    "--format=markdown",
                    stdout=summary,
                )
    else:
        session.run("virtue", *session.posargs, PACKAGE, env=env)


@session()
def license_check(session):
    """
    Check that the non-GPL extra does not contain any copyleft licenses.
    """
    session.install("amigpl", f"{ROOT}[format-nongpl]")
    session.run("amigpl", "check")


@session(tags=["build"])
def build(session):
    """
    Build a distribution suitable for PyPI and check its validity.
    """
    session.install("build[uv]", "docutils", "twine")
    with TemporaryDirectory() as tmpdir:
        session.run(
            "pyproject-build",
            "--installer=uv",
            ROOT,
            "--outdir",
            tmpdir,
        )
        session.run("twine", "check", "--strict", tmpdir + "/*")
        session.run(
            "python",
            "-m",
            "docutils",
            "--strict",
            CHANGELOG,
            os.devnull,
        )


@session()
def secrets(session):
    """
    Check for accidentally committed secrets.
    """
    session.install("detect-secrets")
    session.run("detect-secrets", "scan", ROOT, "--exclude-files", "json/")


@session(tags=["style"])
def style(session):
    """
    Check Python code style.
    """
    session.install("ruff")
    session.run("ruff", "check", ROOT, __file__)


@session()
def typing(session):
    """
    Check static typing.
    """
    session.install("mypy", "types-requests", ROOT)
    session.run("mypy", "--config", PYPROJECT, PACKAGE)
    session.run(
        "mypy",
        "--config",
        PYPROJECT,
        "--warn-unused-ignores",
        TYPING_TESTS,
    )


@session(tags=["docs"])
@nox.parametrize(
    "builder",
    [
        nox.param(name, id=name)
        for name in [
            "dirhtml",
            "doctest",
            "linkcheck",
            "man",
            "spelling",
        ]
    ],
)
def docs(session, builder):
    """
    Build the documentation using a specific Sphinx builder.
    """
    install(session, "docs", extra="format")
    with TemporaryDirectory() as tmpdir_str:
        tmpdir = Path(tmpdir_str)
        argv = ["-n", "-T", "-W"]
        if builder != "spelling":
            argv += ["-q"]
        posargs = session.posargs or [tmpdir / builder]
        session.run(
            "python",
            "-m",
            "sphinx",
            "-b",
            builder,
            DOCS,
            *argv,
            *posargs,
        )


@session(tags=["docs", "style"], name="docs(style)")
def docs_style(session):
    """
    Check the documentation style.
    """
    session.install(
        "doc8",
        "pygments",
        "pygments-github-lexers",
    )
    session.run("python", "-m", "doc8", "--config", PYPROJECT, DOCS)


def _extract_bench_extra(
    session,
    posargs: list[str],
) -> tuple[str | None, list[str]]:
    extra_name = None
    remaining: list[str] = []
    it = iter(posargs)
    for arg in it:
        if arg == "--":
            remaining.append(arg)
            remaining.extend(it)
            break
        if arg == "--extra":
            try:
                extra_name = next(it)
            except StopIteration:
                choices = ", ".join(_EXTRAS)
                session.error(f"--extra requires a value ({choices})")
        elif arg.startswith("--extra="):
            extra_name = arg.split("=", 1)[1]
        else:
            remaining.append(arg)

    if extra_name is not None and extra_name not in _EXTRAS:
        choices = ", ".join(_EXTRAS)
        session.error(
            f"Unknown --extra {extra_name!r} (expected one of: {choices})",
        )
    return _EXTRAS.get(extra_name), remaining


def _is_benchmark_target(arg: str) -> bool:
    if arg.startswith("-"):
        return False
    candidate = Path(arg.split("::", 1)[0])
    return candidate.resolve().is_relative_to(BENCHMARKS.resolve())


def _run_bench(session):
    extra, args = _extract_bench_extra(session, list(session.posargs))
    install(session, "benchmarks", extra=extra)
    targets = (
        ()
        if any(_is_benchmark_target(a) for a in args)
        else (str(BENCHMARKS),)
    )
    session.run(
        "pytest",
        "-c",
        str(BENCHMARKS / "pytest.ini"),
        "-o",
        f"cache_dir={ROOT / '.cache' / 'benchmarks' / 'pytest_cache'}",
        *targets,
        *args,
    )


@session(default=False, name="bench-cpython", python=LATEST_STABLE)
def bench_cpython(session):
    """
    Run performance benchmarks on the latest stable CPython.

    Forwards arguments to ``pytest`` / ``pytest-benchmark`` (running all
    benchmarks under ``jsonschema/benchmarks`` by default). Pass
    ``--extra=format`` or ``--extra=format-nongpl`` to install format extras,
    ``-k <expr>`` to filter, ``--benchmark-save=<name>`` /
    ``--benchmark-compare=<name>`` to save and compare baselines, or
    ``--benchmark-disable`` to run as a fast correctness check.
    """
    _run_bench(session)


@session(default=False, name="bench-pypy", python=LATEST_PYPY)
def bench_pypy(session):
    """
    Run performance benchmarks on the latest supported PyPy.

    Forwards arguments to ``pytest`` / ``pytest-benchmark`` (running all
    benchmarks under ``jsonschema/benchmarks`` by default). Pass
    ``--extra=format`` or ``--extra=format-nongpl`` to install format extras,
    ``-k <expr>`` to filter, ``--benchmark-save=<name>`` /
    ``--benchmark-compare=<name>`` to save and compare baselines, or
    ``--benchmark-disable`` to run as a fast correctness check.
    """
    _run_bench(session)
