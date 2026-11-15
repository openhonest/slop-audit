"""The two refusals slop-audit-0it named that nothing asserted.

The bead lists eleven n/a refusals across seven harnesses that must never become a 0.0.
Nine were already covered. These are the other two, and both are the same failure if they
break: a run that could not be measured reporting a real-looking zero percent, which bands
Slop and reads as a codebase with terrible coverage rather than as a run nobody could read.

A DENOMINATOR OF ZERO is the case that looks most like a measurement, and what zero means
changed on 2026-11-14. It was coverlet's `branches-valid`: the collector ran, the report
existed, and it said nothing had a branch, usually because the code under test sat in the test
assembly. The denominator is this harness's own enumeration of the production tree now, so zero
means the tree holds no decision point, and `decision_space_coverage` refuses on that before the
verdict is reached. What must never become a 0.0 is unchanged, which is what these two hold.

pytest's invalid exit codes are the other. 2 through 5 each mean the suite never completed
a valid run, and each has its own sentence, because "collected no tests" and "internal
error" send a reader to different places.
"""

import pytest
from l1_analyzer import csharp_trace, pytest_trace


def test_a_denominator_of_zero_is_a_refusal_not_a_zero():
    """The remedy naming the test assembly is gone with the denominator it described, and the
    `tests_only` reading that chose between its two wordings is gone with it. A report carrying
    no branch no longer refuses here at all: every production file is then unobserved, and the
    row names which of them a test project reaches. What survives is the thing the bead asked
    for, that this never becomes a 0.0 banding Slop."""
    result = csharp_trace._coverage_verdict((0, 0), 0, "dotnet 9.0.100", 300.0, "", None, "collector", a_test_ran=True, note="")
    assert result["band"] == "n/a"
    assert result["value"] == "n/a"
    assert "enumerated no decision point in the production tree" in result["details"]
    assert "test assembly" not in result["details"], \
        "the deleted remedy is back, and it describes a denominator this code no longer uses"


def test_one_enumerated_decision_point_still_measures():
    """The boundary beside it: a total of 1 is a denominator, so it is measured and banded."""
    result = csharp_trace._coverage_verdict((0, 1), 0, "dotnet 9.0.100", 300.0, "", None, "collector", a_test_ran=True, note="")
    assert result["value"] == 0.0
    assert result["band"] == "Slop"


@pytest.mark.parametrize(("code", "phrase"), [
    (2, "interrupted"),
    (3, "internal error"),
    (4, "usage or collection error"),
    (5, "collected no tests"),
])
def test_each_invalid_pytest_exit_refuses_with_its_own_reason(code, phrase):
    result = pytest_trace._coverage_verdict(code, {"num_branches": 40, "covered_branches": 38}, "cpython 3.13", 300.0, "", None, 0)
    assert result["band"] == "n/a"
    assert result["value"] == "n/a"
    assert phrase in result["details"], result["details"]
    assert "did not complete a valid run" in result["details"]


def test_a_timeout_refuses_without_the_valid_run_wrapper():
    """124 is a timeout, and it says so on its own: the suite did not run long enough to be
    called an invalid run, it was cut off."""
    result = pytest_trace._coverage_verdict(124, {"num_branches": 40, "covered_branches": 38}, "cpython 3.13", 300.0, "", None, 0)
    assert result["band"] == "n/a"
    assert "timed out" in result["details"]
    assert "did not complete a valid run" not in result["details"]


def test_an_exit_code_no_row_names_reports_the_code_itself():
    """A named miss rather than a default: it cannot be mistaken for a row somebody wrote."""
    result = pytest_trace._coverage_verdict(99, {"num_branches": 40, "covered_branches": 38}, "cpython 3.13", 300.0, "", None, 0)
    assert result["band"] == "n/a"
    assert "pytest exit 99" in result["details"]
