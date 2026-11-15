"""An Ant JUnit 4 suite's declared class list can be reordered, and the readings say so.

Every expectation here was taken from projectlombok/lombok before the code was written. Ant
printed a 29-entry classpath for its own `<junit>` task and the class `lombok.TestJavac`;
`TestJavac` declares four classes in a `@SuiteClasses` annotation; and those four ran in the
declared order and in the reverse, 862 tests each, both green, in 46 and 44 seconds.

The old branch refused every JUnit 4 Ant project on the grounds that Ant's `<junit>` task
takes no seed and JUnit 4 fixes its order. True, and weak. The reason it bites is that such a
project DECLARES its test classes instead of discovering them, so there is no discovered list
to permute, and a declared list still can be.
"""
from __future__ import annotations

from pathlib import Path

from l1_analyzer import ant_trace

# What Ant printed on 2026-11-15, trimmed to the shape the reader walks.
ANT_PRINTED = """
   [junit] Implicitly adding /x/ant-junit.jar to CLASSPATH
   [junit] Executing '/usr/lib/jvm/temurin-21-jdk-amd64/bin/java' with arguments:
   [junit] '-classpath'
   [junit] '/w/build/ant:/w/build/tests:/w/build/teststubs:/w/ivyCache/junit-4.12.jar'
   [junit] 'org.apache.tools.ant.taskdefs.optional.junit.JUnitTestRunner'
   [junit] 'lombok.TestJavac'
   [junit] 'skipNonTests=false'
   [junit] 'filtertrace=true'

   [junit] Tests run: 862, Failures: 0, Errors: 0, Skipped: 0
"""

SUITE = """package lombok;

import org.junit.runner.RunWith;
import org.junit.runners.Suite;
import org.junit.runners.Suite.SuiteClasses;

@RunWith(Suite.class)
@SuiteClasses({lombok.bytecode.RunBytecodeTests.class, lombok.transform.TestSourceFiles.class, lombok.transform.TestWithDelombok.class})
public class TestJavac {
}
"""


def test_the_classpath_and_the_class_are_read_from_what_ant_printed():
    """Ant states its own answer, so this takes it rather than rebuilding one.

    A classpath assembled by hand from the Ivy cache and the build directories had 227
    entries and a class that would not load, against Ant's 29.
    """
    got = ant_trace.junit_command(ANT_PRINTED, "test.javacCurrent")
    assert not isinstance(got, str), got
    classpath, named = got
    assert named == "lombok.TestJavac"
    assert classpath.split(":") == ["/w/build/ant", "/w/build/tests", "/w/build/teststubs",
                                    "/w/ivyCache/junit-4.12.jar"]


def test_a_log_with_no_forked_junit_line_says_so_rather_than_guessing():
    got = ant_trace.junit_command("   [javac] compiling 3 source files\n", "test")
    assert isinstance(got, str)
    assert "printed no forked <junit> command line" in got


def test_the_suite_classes_are_read_off_the_tree(tmp_path):
    """The annotation names them, so the reader walks the annotation.

    Found by the package path the class name already gives: `lombok.TestJavac` is
    `**/lombok/TestJavac.java`.
    """
    where = tmp_path / "test" / "core" / "src" / "lombok"
    where.mkdir(parents=True)
    (where / "TestJavac.java").write_text(SUITE)
    assert ant_trace.declared_suite(tmp_path, "lombok.TestJavac") == (
        "lombok.bytecode.RunBytecodeTests",
        "lombok.transform.TestSourceFiles",
        "lombok.transform.TestWithDelombok")


def test_a_class_this_repository_does_not_hold_yields_no_suite(tmp_path):
    assert ant_trace.declared_suite(tmp_path, "lombok.TestJavac") == ()


def test_junitcores_green_run_is_read_as_a_run_that_happened():
    """JUnitCore prints no `Tests run:` line when it passes, so the Ant readers would call a
    passing run a run that never happened."""
    green = "Time: 46.481\n\nOK (862 tests)\n"
    assert ant_trace._core_ran_tests(green)
    assert not ant_trace._core_failures(green)
    assert ant_trace._core_counted(green) == 862
    assert "Tests run: 862, Failures: 0" in ant_trace._core_summarise(green)


def test_junitcores_red_run_carries_its_counts():
    red = "Time: 44.1\n\nFAILURES!!!\nTests run: 862,  Failures: 3\n"
    assert ant_trace._core_ran_tests(red)
    assert ant_trace._core_failures(red)
    assert ant_trace._core_counted(red) == 862
    assert "Failures: 3" in ant_trace._core_summarise(red)


def test_a_run_that_printed_nothing_is_not_counted_as_zero_tests():
    assert ant_trace._core_ran_tests("") is False
    assert ant_trace._core_counted("") is None
    assert "printed neither an OK line nor a test count" in ant_trace._core_no_summary(1, "")


def test_the_row_states_both_limits_on_the_count():
    """Neither limit is optional, and both belong in the words the row publishes."""
    said = ant_trace._core_words(4)["describe"]
    assert "4 test classes" in said
    assert "24 possible orders" in said
    assert "not over the cases" in said
    assert "@SuiteClasses" in said
    assert "editing the project's code, which this harness does not do" in said
