"""The Ant and Bazel drivers measure L1.19 over the production tree, like java_trace.

`java_trace` was changed on 2026-11-14 and these two were not, which left the three largest
Java repositories in the panel reading the old way: projectlombok/lombok goes through
`ant_trace` and read JaCoCo's own BRANCH counter, and JetBrains/intellij-community goes through
`bazel_trace` and read LCOV's BRF and BRH records. Both denominators were whatever the
collector had been told to instrument.

openjdk/jdk is not here on purpose. `jtreg_trace.decision_space_coverage` refuses L1.19
outright, because OpenJDK's build integrates JCov through `make/Coverage.gmk` and this harness
does not supply it, so that row has never carried a share to put a denominator under. The last
test below holds that in place, so nobody gives it a number without noticing.

The tree is the one `test_the_java_denominator_is_our_own_enumeration` uses, because the point
of this file is that a second and a third reader reach the SAME answer on the SAME tree from
two other report formats. The hand count is five decision points, three exercised, 60 per cent.
"""

from __future__ import annotations

from pathlib import Path

from l1_analyzer import java_decisions, jtreg_trace, jvm_coverage
from tests.test_the_java_denominator_is_our_own_enumeration import REPORT, a_tree

# What Bazel's combined LCOV report holds for the same tree. `SF:` is workspace-relative, which
# is a suffix of the repository-relative path the enumeration carries, the same relationship
# JaCoCo's package-and-sourcefile key has. Lines 5, 8 and 15 of Touched ran with every arc
# taken; line 19 ran not at all; Untouched's line 5 is reported because the collector saw the
# file and nothing in it ran.
LCOV = """SF:src/main/java/fx/Touched.java
DA:5,3
DA:8,2
DA:15,2
DA:19,0
BRDA:5,0,0,2
BRDA:5,0,1,1
BRDA:8,0,0,1
BRDA:8,0,1,1
BRDA:15,0,0,1
BRDA:15,0,1,1
BRDA:19,0,0,-
BRDA:19,0,1,-
BRF:8
BRH:6
end_of_record
SF:src/main/java/fx/Untouched.java
DA:5,0
BRDA:5,0,0,-
BRDA:5,0,1,-
BRF:2
BRH:0
end_of_record
"""


def test_the_ant_driver_reads_the_tree_through_jacoco_xml(tmp_path):
    """Three of five, from the same JaCoCo XML java_trace reads."""
    root = a_tree(tmp_path)
    over = jvm_coverage.over_the_tree(
        root, java_decisions.trace_of_texts([REPORT]),
        frozenset(java_decisions.enumerate_points(root).by_file))
    assert over["refusal"] is None
    assert (over["covered"], over["total"]) == (3, 5)


def test_the_bazel_driver_reads_the_tree_through_lcov(tmp_path):
    """Three of five, from LCOV, which is the same answer from a different spelling."""
    root = a_tree(tmp_path)
    over = jvm_coverage.over_the_tree(
        root, java_decisions.trace_of_lcov([LCOV]),
        frozenset(java_decisions.enumerate_points(root).by_file))
    assert over["refusal"] is None
    assert (over["covered"], over["total"]) == (3, 5)


def test_both_formats_agree_on_the_same_tree(tmp_path):
    """The two readers are two spellings of one rule, so they cannot disagree here.

    Written as its own test because the two above could both be wrong in the same direction
    and still pass; this fails if either reader drifts from the other.
    """
    root = a_tree(tmp_path)
    whole = frozenset(java_decisions.enumerate_points(root).by_file)
    xml = jvm_coverage.over_the_tree(root, java_decisions.trace_of_texts([REPORT]), whole)
    lcov = jvm_coverage.over_the_tree(root, java_decisions.trace_of_lcov([LCOV]), whole)
    assert (xml["covered"], xml["total"]) == (lcov["covered"], lcov["total"])


def test_an_lcov_line_with_an_arc_it_never_took_is_not_exercised():
    """Branch-level, not line-level, in LCOV's own spelling. Pure."""
    half = """SF:src/main/java/fx/Half.java
DA:3,4
BRDA:3,0,0,1
BRDA:3,0,1,-
end_of_record
"""
    trace = java_decisions.trace_of_lcov([half])
    assert trace["src/main/java/fx/Half.java"][3] == (4, 1)
    from collections import Counter
    points = java_decisions.Points({"src/main/java/fx/Half.java": Counter({3: 1})}, 1, 0)
    assert java_decisions.intersect(
        points, trace, frozenset(points.by_file)).exercised == 0


def test_an_lcov_record_belongs_to_the_file_above_it():
    """Every DA and BRDA belongs to its own SF, and a reader that forgets that mixes files."""
    two = """SF:a/One.java
DA:1,5
end_of_record
SF:b/Two.java
DA:1,0
end_of_record
"""
    trace = java_decisions.trace_of_lcov([two])
    assert trace["a/One.java"][1] == (5, 0)
    assert trace["b/Two.java"][1] == (0, 0)


def test_a_tree_the_collector_only_partly_watched_is_refused(tmp_path):
    """Unobserved is not unexercised, in the words all three drivers now share."""
    narrow = """SF:src/main/java/fx/Touched.java
DA:5,3
BRDA:5,0,0,2
BRDA:5,0,1,1
end_of_record
"""
    root = a_tree(tmp_path)
    over = jvm_coverage.over_the_tree(
        root, java_decisions.trace_of_lcov([narrow]),
        frozenset(java_decisions.enumerate_points(root).by_file))
    assert over["covered"] is None and over["total"] is None
    assert "failing to watch code a test does reach" in over["refusal"]
    assert "src/main/java/fx/Untouched.java" in over["refusal"]


def test_the_jtreg_driver_still_publishes_no_share_at_all():
    """openjdk/jdk has no denominator to fix, and this is what keeps it that way.

    The module's own constant says JaCoCo is not supplied for this build, and every path out
    of its L1.19 is a refusal. A future change that gave it a number would have to delete this
    test, which is the point of writing it.
    """
    assert "jacoco" in jtreg_trace._NO_JACOCO.lower()
    assert "over_the_tree" not in Path(jtreg_trace.__file__).read_text()
