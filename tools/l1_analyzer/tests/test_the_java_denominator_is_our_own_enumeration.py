"""L1.19 for Java is a share of the production tree, not of what JaCoCo was told to instrument.

PREREGISTRATION.md line 117 defines the denominator as the production tree. `java_trace` read
JaCoCo's own report-level BRANCH counter, so the denominator was whatever JaCoCo had been told
to instrument and a project with a narrow coverage configuration scored better for having one.

The fixture is small enough to count by hand, and the hand count is written into the assertions
rather than taken from a run. It holds a class a test touches and a class nothing touches,
because a production class no test reaches is the finding and not a gap: it has to appear in
the denominator with its points unexercised.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from l1_analyzer import java_decisions

# Four decision points: the `if` on line 5, the `if` on line 8, the ternary on line 15, and the
# `if` on line 19 inside a method nothing calls.
TOUCHED = """package fx;

public class Touched {
    public String classify(int value) {
        if (value > 0) {
            return "positive";
        }
        if (value == 0) {
            return "zero";
        }
        return "negative";
    }

    public String label(boolean flag) {
        return flag ? "yes" : "no";
    }

    public int neverCalled(int value) {
        if (value > 0) {
            return 1;
        }
        return 0;
    }
}
"""

# One decision point, on line 5, in a class no test loads.
UNTOUCHED = """package fx;

public class Untouched {
    public int unused(int value) {
        if (value > 0) {
            return 1;
        }
        return 0;
    }
}
"""

SUITE = """package fx;

import org.junit.Test;
import static org.junit.Assert.assertEquals;

public class TouchedTest {
    @Test public void classifies() {
        Touched it = new Touched();
        assertEquals("positive", it.classify(1));
        assertEquals("zero", it.classify(0));
        assertEquals("negative", it.classify(-5));
    }

    // BOTH ARMS. Called with true alone, the ternary on line 15 has one arc taken and one
    // missed, so it is NOT exercised and the fixture reads 2 of 5 rather than 3. That is the
    // branch-level rule working, and the first version of this fixture asserted 3 while
    // calling only one arm.
    @Test public void labels() {
        assertEquals("yes", new Touched().label(true));
        assertEquals("no", new Touched().label(false));
    }
}
"""

# The project narrows its own coverage scope to one class. Our configuration has to override
# it, or Untouched is absent from the report and the row refuses instead of grading.
POM = """<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
  <groupId>fx</groupId>
  <artifactId>l19fixture</artifactId>
  <version>0</version>
  <properties>
    <maven.compiler.source>17</maven.compiler.source>
    <maven.compiler.target>17</maven.compiler.target>
  </properties>
  <dependencies>
    <dependency>
      <groupId>junit</groupId>
      <artifactId>junit</artifactId>
      <version>4.13.2</version>
      <scope>test</scope>
    </dependency>
  </dependencies>
  <build>
    <plugins>
      <plugin>
        <groupId>org.jacoco</groupId>
        <artifactId>jacoco-maven-plugin</artifactId>
        <version>0.8.12</version>
        <configuration>
          <includes><include>fx/Touched.*</include></includes>
        </configuration>
      </plugin>
    </plugins>
  </build>
</project>
"""


def a_tree(root: Path) -> Path:
    main = root / "src" / "main" / "java" / "fx"
    test = root / "src" / "test" / "java" / "fx"
    main.mkdir(parents=True)
    test.mkdir(parents=True)
    (root / "pom.xml").write_text(POM)
    (main / "Touched.java").write_text(TOUCHED)
    (main / "Untouched.java").write_text(UNTOUCHED)
    (test / "TouchedTest.java").write_text(SUITE)
    return root


def test_the_enumeration_finds_every_point_and_says_where_each_one_is(tmp_path):
    """Five points, and each one's line, counted by hand from the two classes above."""
    points = java_decisions.enumerate_points(a_tree(tmp_path))
    assert points.files_unreadable == 0
    assert points.total == 5
    assert points.by_file == {
        "src/main/java/fx/Touched.java": Counter({5: 1, 8: 1, 15: 1, 19: 1}),
        "src/main/java/fx/Untouched.java": Counter({5: 1}),
    }


def test_the_published_count_is_the_same_enumeration(tmp_path):
    """The static half and the denominator cannot drift, because they are one list."""
    from l1_analyzer import indicators

    root = a_tree(tmp_path)
    assert indicators._compute_decision_space(root, "java")["value"] == 5
    assert java_decisions.enumerate_points(root).total == 5


# What JaCoCo writes for the fixture when our own scope reaches both classes: Touched's three
# reached lines have every arc taken, its fourth line is in a method nothing calls, and
# Untouched is reported with nothing covered because the report tool is handed its class
# directory whether a test touched it or not.
REPORT = """<?xml version="1.0" encoding="UTF-8"?>
<report name="l19fixture">
  <package name="fx">
    <sourcefile name="Touched.java">
      <line nr="5" mi="0" ci="4" mb="0" cb="2"/>
      <line nr="8" mi="0" ci="4" mb="0" cb="2"/>
      <line nr="15" mi="0" ci="3" mb="0" cb="2"/>
      <line nr="19" mi="4" ci="0" mb="2" cb="0"/>
    </sourcefile>
    <sourcefile name="Untouched.java">
      <line nr="5" mi="4" ci="0" mb="2" cb="0"/>
    </sourcefile>
  </package>
</report>
"""


def test_the_share_is_over_the_production_tree_and_not_over_the_collectors_scope(tmp_path):
    """Three of five, by hand.

    Exercised: line 5, reached with 1 and with 0 so both arcs are taken; line 8, reached with 0
    and with -5, likewise; and line 15, the ternary, reached with true and with false. Not
    exercised: line 19, in a method no test calls, and line 5 of Untouched, in a class no test
    loads.

    The fixture's own pom names only `fx/Touched.*` in its JaCoCo includes. If that still
    governed our collector, Untouched would be missing from the report, its point would be
    unobserved rather than unexercised, and this would refuse rather than read 60 per cent.
    """
    points = java_decisions.enumerate_points(a_tree(tmp_path))
    # Both files are in the report, so reach does not arise: nothing is unobserved either way.
    # `test_the_corrected_rule` is where the two kinds of unobserved are told apart.
    share = java_decisions.intersect(points, java_decisions.trace_of_texts([REPORT]),
                                     frozenset(points.by_file))
    assert java_decisions.publishable(share)
    assert (share.exercised, share.total, share.unexercised_out_of_reach) == (3, 5, 0)
    assert java_decisions.share_of_the_tree(share) == 60.0


def test_a_point_in_a_file_the_collector_never_saw_is_neither_exercised_nor_unexercised(tmp_path):
    """Unobserved is not unexercised, and the difference is not the project's fault."""
    points = java_decisions.enumerate_points(a_tree(tmp_path))
    narrow = """<?xml version="1.0" encoding="UTF-8"?>
<report name="l19fixture"><package name="fx"><sourcefile name="Touched.java">
<line nr="5" mi="0" ci="4" mb="0" cb="2"/>
</sourcefile></package></report>
"""
    # Untouched is passed as REACHED, which is what makes this our failure rather than the
    # project's: a test reaches it and no report mentioned it. The corrected rule refuses only
    # this case, and `test_the_corrected_rule` proves the other one publishes.
    share = java_decisions.intersect(points, java_decisions.trace_of_texts([narrow]),
                                     frozenset(points.by_file))
    assert not java_decisions.publishable(share)
    assert (share.exercised, share.total, share.unexercised_out_of_reach) == (1, 5, 0)
    assert share.ours_unobserved == ("src/main/java/fx/Untouched.java",)


def test_a_line_that_ran_with_an_arc_it_never_took_is_not_exercised():
    """Branch-level, not line-level: half a decision is not a decision exercised. Pure."""
    points = java_decisions.Points({"src/main/java/fx/Half.java": Counter({3: 1})}, 1, 0)
    half = """<?xml version="1.0" encoding="UTF-8"?>
<report name="x"><package name="fx"><sourcefile name="Half.java">
<line nr="3" mi="0" ci="4" mb="1" cb="1"/>
</sourcefile></package></report>
"""
    share = java_decisions.intersect(points, java_decisions.trace_of_texts([half]),
                                     frozenset(points.by_file))
    assert (share.exercised, share.total) == (0, 1)
    assert java_decisions.publishable(share)


def test_the_reports_own_key_is_a_suffix_of_the_path_the_enumeration_carries():
    """JaCoCo writes `fx/Touched.java`, never `src/main/java/fx/Touched.java`. Pure."""
    trace = java_decisions.trace_of_texts([REPORT])
    assert sorted(trace) == ["fx/Touched.java", "fx/Untouched.java"]
    points = java_decisions.Points({"src/main/java/fx/Touched.java": Counter({5: 1})}, 1, 0)
    assert java_decisions.intersect(points, trace, frozenset(points.by_file)).exercised == 1
    elsewhere = java_decisions.Points({"other/fx/Nope.java": Counter({5: 1})}, 1, 0)
    # A path the report's key does not reach, declared reachable, so it lands on our side.
    missed = java_decisions.intersect(elsewhere, trace, frozenset(elsewhere.by_file))
    assert missed.ours_unobserved == ("other/fx/Nope.java",)
