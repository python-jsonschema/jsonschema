"""
Measure the cold import time of ``jsonschema`` in fresh subprocesses.
"""

import subprocess
import sys


def _import_once():
    subprocess.run(
        [sys.executable, "-c", "import jsonschema"],
        check=True,
    )


def bench_import(benchmark):
    """
    Benchmark cold interpreter startup + ``import jsonschema``.
    """
    benchmark.pedantic(_import_once, warmup_rounds=1, rounds=10)
