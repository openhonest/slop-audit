"""Our coverage configuration must reach a production file that sits outside a package.

THE DEFECT, IN FIVE LINES. coverage.py 7.15.2, with `source` set to a tree holding `pkg/a.py`
beside `pkg/__init__.py`, `loose/b.py` with no `__init__.py` anywhere above it, `loose/deeper/c.py`
nested one further, and `tests/test_a.py`, reports exactly three files:

    ['pkg/__init__.py', 'pkg/a.py', 'tests/test_a.py']

`loose/b.py` and `loose/deeper/c.py` are not in the report at all. `find_python_files` prunes a
subdirectory that is not a package, so a `source` pointing at the repository root discovers only
the code that happens to live inside packages.

WHY IT MATTERED. Part 2 of the L1.19 specification asks that a production file no test imported
appear in the report with zero exercised branches, because that is the finding rather than a gap,
and part 3 refuses the row when a file the test tree reaches produced no report. On 2026-11-15
three of the first four repositories measured refused on exactly that: datawhalechina/hello-agents
on 118 files, bojieli/ai-agent-book on 300, Shubhamsaboo/awesome-llm-apps likewise. All three keep
their Python outside packages. sqlmapproject/sqlmap measured cleanly because its `lib/` carries
`__init__.py` throughout.

THE EARLIER FIXTURE COULD NOT SEE THIS, and that is why it got through: it put every production
file in `prod/` beside a `prod/__init__.py`, so every file it checked was inside a package and the
pruning never touched it. This file exists to hold the case that one lacked.

The hand count is written before the assertions: four production files, one decision point each,
and the suite exercises only the one in `pkg`.
"""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys

from l1_analyzer import pytest_trace

# One decision point each, so the counting is obvious.
A_PACKAGE_FILE = "def classify(value):\n    if value > 0:\n        return 'up'\n    return 'down'\n"
A_LOOSE_FILE = "def widen(value):\n    if value:\n        return 1\n    return 0\n"
A_NESTED_LOOSE_FILE = "def deepen(value):\n    if value:\n        return 2\n    return 0\n"
SUITE = ("from pkg.touched import classify\n\n\n"
         "def test_up():\n    assert classify(1) == 'up'\n\n\n"
         "def test_down():\n    assert classify(-1) == 'down'\n")

# The project narrows its own coverage scope, so this also proves our configuration overrides it.
DECLARATION = ('[project]\nname = "loosefixture"\nversion = "0"\n\n'
               '[tool.coverage.run]\nbranch = true\ninclude = ["*/touched.py"]\n')

# By hand: four production files, one decision point each, and only `pkg/touched.py` runs.
EXPECTED_PRODUCTION_FILES = 4


def a_tree(root: pathlib.Path) -> pathlib.Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text(DECLARATION)
    (root / "pkg").mkdir()
    (root / "pkg" / "__init__.py").write_text("")
    (root / "pkg" / "touched.py").write_text(A_PACKAGE_FILE)
    (root / "pkg" / "untouched.py").write_text(A_LOOSE_FILE)
    (root / "loose").mkdir()
    (root / "loose" / "b.py").write_text(A_LOOSE_FILE)
    (root / "loose" / "deeper").mkdir()
    (root / "loose" / "deeper" / "c.py").write_text(A_NESTED_LOOSE_FILE)
    (root / "tests").mkdir()
    (root / "tests" / "test_a.py").write_text(SUITE)
    return root


def reported_files(root: pathlib.Path, tmp_path: pathlib.Path) -> set[str]:
    """Every file coverage.py reports, under the configuration this harness writes."""
    where = tmp_path / "run"
    where.mkdir(exist_ok=True)
    config = pytest_trace.our_coverage_config(root, where)
    data = where / ".coverage"
    report = where / "coverage.json"
    environment = {"COVERAGE_FILE": str(data), "COVERAGE_RCFILE": str(config),
                   "PATH": "/usr/bin:/bin"}
    subprocess.run([sys.executable, "-m", "coverage", "run", "--branch", "-m", "pytest", "-q"],
                   cwd=str(root), env=environment, capture_output=True, text=True, timeout=300)
    subprocess.run([sys.executable, "-m", "coverage", "json", "--ignore-errors",
                    "-o", str(report)],
                   cwd=str(root), env=environment, capture_output=True, text=True, timeout=300)
    if not report.is_file():
        return set()
    return set(json.load(report.open())["files"])


def test_every_production_file_reaches_the_report_including_the_loose_ones(tmp_path):
    """THE REGRESSION TEST. Red before 2026-11-15 and green after.

    `pkg/untouched.py`, `loose/b.py` and `loose/deeper/c.py` are production files no test
    imports. All three must appear in the report so their points read as unexercised rather
    than as unobserved. Before the change the last two were absent, because `source` pointed at
    the repository root and coverage pruned every directory that is not a package.
    """
    root = a_tree(tmp_path / "repo")
    reported = {one for one in reported_files(root, tmp_path) if not one.startswith("tests/")}
    assert "pkg/touched.py" in reported
    assert "pkg/untouched.py" in reported
    assert "loose/b.py" in reported, sorted(reported)
    assert "loose/deeper/c.py" in reported, sorted(reported)


def test_the_share_is_one_of_four_over_the_whole_production_tree(tmp_path):
    """The hand count: four production files, one decision point each, and the suite exercises
    only `pkg/touched.py`'s, both of whose arcs the two tests take. So 1 of 4, 25 per cent."""
    root = a_tree(tmp_path / "repo")
    got = pytest_trace.decision_space_coverage(root, "python", 300.0, None)
    assert got["value"] == 25.0, got["details"]
    assert "1/4 decision points exercised" in got["details"]
