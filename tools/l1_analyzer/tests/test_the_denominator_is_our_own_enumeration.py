"""L1.19's denominator is this instrument's enumeration over the production tree.

PREREGISTRATION.md line 117 defines it that way: "(a) enumerate all dispatch tables, match
statements, and enum-driven branches in the production tree; (b) count the total number of
distinct keys/arms/variants; (c) run the test suite with branch-level tracing; (d) count how
many of those keys/arms/variants were exercised. The ratio (d)/(b) is the decision-space
coverage."

The Python lane published coverage.py's own branch count over whatever files the project's
coverage configuration told the collector to instrument, so the narrower a project drew its own
coverage scope, the better its grade. apache/echarts is the case the TypeScript lane found:
68.0 per cent over 17 of 25 branches in the one file jest instrumented, in a tree where L1.18
counted 5,425 functions.

The fixture below is small enough to count by hand, and the hand count is written into the
assertions rather than taken from a run.
"""

from __future__ import annotations

from pathlib import Path

from l1_analyzer import indicators, pytest_trace

# Four decision points: the `if` on line 2, the `if` on line 4, the conditional expression on
# line 10, and the `if` on line 14 inside a function nothing calls.
TOUCHED = '''def classify(value):
    if value > 0:
        return "positive"
    if value == 0:
        return "zero"
    return "negative"


def label(flag):
    return "yes" if flag else "no"


def never_called(value):
    if value:
        return 1
    return 0
'''

# One decision point, on line 2, in a module no test imports.
UNTOUCHED = '''def unused(value):
    if value:
        return 1
    return 0
'''

SUITE = '''from prod.touched import classify, label


def test_classify():
    assert classify(1) == "positive"
    assert classify(0) == "zero"
    assert classify(-5) == "negative"


def test_label():
    assert label(True) == "yes"
'''

# The project narrows its own coverage scope to one file. Our configuration has to override it,
# or untouched.py is absent from the report and the row refuses instead of grading.
DECLARATION = '''[project]
name = "l19fixture"
version = "0"

[tool.coverage.run]
branch = true
include = ["*/touched.py"]
'''


def a_tree(root: Path) -> Path:
    (root / "prod").mkdir()
    (root / "tests").mkdir()
    (root / "pyproject.toml").write_text(DECLARATION)
    (root / "prod" / "__init__.py").write_text("")
    (root / "prod" / "touched.py").write_text(TOUCHED)
    (root / "prod" / "untouched.py").write_text(UNTOUCHED)
    (root / "tests" / "test_touched.py").write_text(SUITE)
    return root


def test_the_enumeration_finds_every_point_and_says_where_each_one_is(tmp_path):
    """Five points, and each one's line, counted by hand from the two modules above."""
    root = a_tree(tmp_path)
    located, files_read, unreadable = indicators.decision_points_located(root, "python")
    assert unreadable == 0
    assert files_read == 3
    where = sorted((path.name, line) for path, line in located)
    assert where == [("touched.py", 2), ("touched.py", 4), ("touched.py", 10),
                     ("touched.py", 14), ("untouched.py", 2)]


def test_the_published_count_is_the_same_enumeration(tmp_path):
    """The static half and the denominator cannot drift, because they are one list."""
    root = a_tree(tmp_path)
    assert indicators._compute_decision_space(root, "python")["value"] == 5


def test_the_share_is_over_the_production_tree_and_not_over_the_collector_s_scope(tmp_path):
    """Three of five, by hand.

    Exercised: line 2 of touched.py, reached with 1 and with 0, so both its arcs are taken;
    line 4, reached with 0 and with -5, likewise; and line 10, the conditional expression,
    which ran. Not exercised: line 14, in a function no test calls, and line 2 of untouched.py,
    in a module no test imports.

    The project's own coverage config names only `*/touched.py`. If it still governed our
    collector, untouched.py would be missing from the report, its point would be unobserved
    rather than unexercised, and this row would refuse rather than read 60 per cent.
    """
    root = a_tree(tmp_path)
    got = pytest_trace.decision_space_coverage(root, "python", 300.0, None)
    assert got["value"] == 60.0, got["details"]
    assert "3/5 decision points exercised" in got["details"]


def test_a_point_in_a_file_the_collector_never_saw_is_neither_exercised_nor_unexercised():
    """Unobserved is not unexercised, and the difference is not the project's fault. Pure."""
    located = [(Path("/repo/prod/seen.py"), 2), (Path("/repo/prod/unseen.py"), 7)]
    report = {"prod/seen.py": {"executed_lines": [1, 2], "missing_branches": []}}
    observed, exercised, unobserved = pytest_trace.exercised_points(
        located, report, Path("/repo"))
    assert (observed, exercised) == (1, 1)
    assert unobserved == {Path("/repo/prod/unseen.py")}


def test_a_line_that_ran_with_an_arc_it_never_took_is_not_exercised():
    """Branch-level, not line-level: half a decision is not a decision exercised. Pure."""
    located = [(Path("/repo/prod/half.py"), 3)]
    report = {"prod/half.py": {"executed_lines": [1, 2, 3], "missing_branches": [[3, 5]]}}
    observed, exercised, unobserved = pytest_trace.exercised_points(
        located, report, Path("/repo"))
    assert (observed, exercised, unobserved) == (1, 0, set())


def test_the_report_s_names_are_read_against_the_repository():
    """coverage.py writes `prod/touched.py`, not an absolute path.

    Resolved against this process's own working directory instead, every name pointed at a file
    under the analyzer's checkout, nothing matched the enumeration, and the fixture refused with
    "0 of the 0 points in the files it did instrument" over a report holding all four of its
    files.
    """
    located = [(Path("/repo/prod/touched.py"), 2)]
    report = {"prod/touched.py": {"executed_lines": [2], "missing_branches": []}}
    assert pytest_trace.exercised_points(located, report, Path("/repo")) == (1, 1, set())
    assert pytest_trace.exercised_points(located, report, Path("/elsewhere")) == (
        0, 0, {Path("/repo/prod/touched.py")})


# --- part 3, corrected: a module no test reaches, and a report we failed to get -------------
#
# The first version of part 3 refused whenever any point went unobserved. The C# lane measured
# what that would do to its own corpus: 52 of the 58 rows it could decide would have refused.
# The rule now tells two facts apart. A point in a module nothing in the test tree can reach is
# unexercised, counts against the project, and the row publishes. A point in a module a test
# does reach, which still produced no report, is our failure, and only that refuses.

HELPER = """def widen(value):
    if value > 10:
        return value * 2
    return value
"""

ORPHAN = """def nobody_calls_this(value):
    if value:
        return 1
    return 0
"""

REACHING = """from prod.helper import widen


def grow(value):
    return widen(value)
"""

SUITE_FOR_REACHING = """from prod.reaching import grow


def test_small():
    assert grow(1) == 1


def test_large():
    assert grow(20) == 40
"""


def a_tree_with_an_orphan(root):
    """prod.reaching is imported by the test, prod.helper through it, prod.orphan by nothing."""
    (root / "prod").mkdir()
    (root / "tests").mkdir()
    (root / "prod" / "__init__.py").write_text("")
    (root / "prod" / "helper.py").write_text(HELPER)
    (root / "prod" / "orphan.py").write_text(ORPHAN)
    (root / "prod" / "reaching.py").write_text(REACHING)
    (root / "tests" / "test_reaching.py").write_text(SUITE_FOR_REACHING)
    return root


def test_a_module_nothing_in_the_test_tree_imports_is_not_reachable(tmp_path):
    """By hand: the test imports prod.reaching, which imports prod.helper, and importing either
    runs prod/__init__.py. Nothing imports prod.orphan."""
    root = a_tree_with_an_orphan(tmp_path)
    production, every = pytest_trace._both_trees(root, "python")
    reached = pytest_trace.reachable_from_tests(root, production, every)
    assert sorted(path.name for path in reached) == ["__init__.py", "helper.py", "reaching.py"]
    assert (root / "prod" / "orphan.py").resolve() not in reached


def test_a_conftest_import_reaches_a_module(tmp_path):
    """A test run loads conftest.py, so what conftest imports is within reach of a test."""
    root = a_tree_with_an_orphan(tmp_path)
    (root / "tests" / "conftest.py").write_text("from prod.orphan import nobody_calls_this\n")
    production, every = pytest_trace._both_trees(root, "python")
    reached = pytest_trace.reachable_from_tests(root, production, every)
    assert (root / "prod" / "orphan.py").resolve() in reached


def test_an_unreachable_module_s_points_count_against_the_project(tmp_path):
    """One of two by hand, and the row publishes rather than refusing.

    Two decision points: line 2 of helper.py and line 2 of orphan.py. The suite calls grow(1)
    and grow(20), so helper's `if` takes both its arcs and is exercised. Nothing in the test
    tree imports prod.orphan, so its point was never put within reach of a test: it counts
    against the project, which is what the pre-registration asks us to count, and the share is
    over both points rather than over the one we watched.
    """
    root = a_tree_with_an_orphan(tmp_path)
    located, _files, _unreadable = indicators.decision_points_located(root, "python")
    assert sorted((path.name, line) for path, line in located) == [
        ("helper.py", 2), ("orphan.py", 2)]
    got = pytest_trace.decision_space_coverage(root, "python", 300.0, None)
    assert got["value"] == 50.0, got["details"]
    assert "1/2 decision points exercised" in got["details"]


def test_a_module_a_test_reaches_that_produced_no_report_is_our_failure(tmp_path):
    """The only case that refuses.

    prod/unreadable.py is named by an import in the test tree, so a test reaches it, and it
    holds syntax no Python 3 parser accepts, so coverage.py leaves it out of the report
    altogether. The row has to say the gap is ours rather than publish a share that counts its
    point as one no test exercises.
    """
    root = a_tree_with_an_orphan(tmp_path)
    (root / "prod" / "unreadable.py").write_text(
        "def f(x):\n    if x:\n        print 'two'\n")
    (root / "tests" / "test_unreadable.py").write_text(
        "def test_it_is_named():\n    import prod.unreadable\n")
    got = pytest_trace.decision_space_coverage(root, "python", 300.0, None)
    assert got["value"] == "n/a", got["details"]
    assert "the test tree does reach" in got["details"]
    assert "unreadable.py" in got["details"]
