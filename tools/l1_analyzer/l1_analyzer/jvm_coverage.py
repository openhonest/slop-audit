"""JaCoCo, for the JVM build systems this harness drives that are neither Maven nor Gradle.

Three repositories in the Paper A panel are built by something `java_trace` cannot start.
projectlombok/lombok builds with Apache Ant, openjdk/jdk with make and jtreg, and
JetBrains/intellij-community with JPS and Bazel. Each got its own driver module, and each of
the three needs the same three things from JaCoCo: the agent jar, the command-line reporter,
and the arithmetic that turns the reporter's XML into a covered-and-total pair. They live
here so there is one owner of the pinned version rather than three.

WHAT IS HERE AND WHAT IS BORROWED. The JaCoCo jars, the report command and the readers
that turn JaCoCo's XML into counts already exist in `java_trace`, so they are imported from
it rather than written again. This file first carried copies of two of them, and the
package's own test for a rule written twice found both within the hour: `branch_totals`
against `java_trace._branch_totals`, and the process-group kill against
`pytest_trace._end_the_tree`. A copy of a rule is two places for one measurement to start
disagreeing, and the test is right to refuse it.

THE PRICE, which is a real one and is reported rather than hidden. Every name borrowed
below is private to a file this lane may not edit, so a rename in the Maven and Gradle lane
breaks this import, and this module is reached from `indicators`, so the break would stop
every language's audit rather than only this one. The repair is for those seven helpers to
be public, or to live here, and that is a request to the owner of those files rather than
something this lane can take.

THE AGENT GOES IN THE ENVIRONMENT, not on a build tool's command line. A JVM reads
JAVA_TOOL_OPTIONS at startup, whatever started it, so a build system this harness has never
met still hands its forked test JVMs the agent. `java_trace` arrived at the same answer for
Maven, whose Surefire plugin forks test JVMs that no pom can be made to pass arguments to.
Measured on projectlombok/lombok on 2026-11-13: `ant test` under this variable left 237 KB
of execution data from a build file that mentions no coverage tool at all.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import TypedDict

from l1_analyzer import java_decisions
from l1_analyzer.boundary import boundary

# Borrowed from the Maven and Gradle lane, which arrived at every one of these first. See the
# module docstring for what that costs and whose decision the repair is.
#
# `_JACOCO_VERSION` and `_jacoco_jar` pin and fetch the agent and the reporter.
# `_branch_totals` and `_line_totals` read JaCoCo's counters. `_report_command` builds the
# reporter's command line. `_java_program` reads the JDK a build will run under.
from l1_analyzer.java_trace import (  # noqa: PLC2701 - see the module docstring
    _branch_totals as branch_totals,
)
from l1_analyzer.java_trace import (
    _jacoco_jar as jacoco_jar,
)
from l1_analyzer.java_trace import (
    _JACOCO_VERSION as JACOCO_VERSION,
)
from l1_analyzer.java_trace import (
    _java_program as java_program,
)
from l1_analyzer.java_trace import (
    _line_totals as line_totals,
)
from l1_analyzer.java_trace import (
    _report_command as report_command,
)
from l1_analyzer.pytest_trace import (
    _na as na,
)

# The process-group runner every driver here starts a build with. Borrowed for the same
# reason and at the same price: it runs an untrusted build in a session of its own, hands it
# `child_environment`'s allowlist rather than this process's whole environment, and reports
# a run this harness stopped as return code 124.
from l1_analyzer.pytest_trace import (
    _run_untrusted as run_untrusted,
)

__all__ = ["HOW_OURS", "JACOCO_VERSION", "Classes", "OverTheTree", "agent_option", "branch_totals", "class_directories",
           "class_keys", "exec_files", "is_test_output", "jacoco_jar", "java_program", "jupiter_engine", "present",
           "line_totals", "na", "present", "report_command", "run_untrusted",
           "over_the_tree", "source_keys", "stopped_by_us"]


@boundary
def present(root: Path, names: tuple[str, ...]) -> list[str]:
    """Which of these file names the repository has at its root.

    Shared because all three drivers recognise a repository the same way, by which build
    files are at its root, and three copies of that read would be three places for one
    question to get two answers.

    A loop and a bound local rather than a comprehension, which is the shape the Honest Code
    clause reader can see: an I/O call inside a comprehension is in a scope of its own and a
    call on a parenthesised expression has no name to attribute, so `(repo / name).is_file()`
    in a comprehension reads as a function that declares an edge and touches nothing."""
    found: list[str] = []
    for name in names:
        candidate = root / name
        if candidate.is_file():
            found.append(name)
    return found


# The JUnit 5 engine jar, whose presence says something will read the order properties this
# harness sets. Looked for by name because the two properties are Jupiter's and JUnit 4
# ignores them in silence: without this a row would report five randomized runs over a suite
# nothing reordered.
JUPITER_ENGINE = "junit-jupiter-engine"


@boundary
def jupiter_engine(roots: tuple[Path, ...]) -> str | None:
    """The name of a Jupiter engine jar under any of these directories, or None.

    Several directories because a Bazel project fetches its dependencies into a cache outside
    the clone while an Ant project retrieves them into a `lib` folder inside it. The name is
    returned rather than a boolean so the row can say which jar it saw."""
    for root in roots:
        for found in root.rglob(f"*{JUPITER_ENGINE}*.jar"):
            return found.name
    return None


def stopped_by_us(returncode: int, timeout_seconds: float, what: str) -> str | None:
    """The sentence for a run this harness ended itself, or None when the run ended by itself.

    `run_untrusted` returns 124 for a run it stopped, and an install that read only the exit
    code said "exited 124 and left no compiled test class on disk", which a reader cannot
    tell from a build that is broken. A limit of ours is never an answer about the project,
    so the two are separated here, in one place, for all three drivers.

    Pure, so the distinction can be asserted on a value rather than by waiting out a clock."""
    if returncode != 124:
        return None
    return (f"this harness stopped {what} at its own bound of {timeout_seconds:.0f} seconds, "
            f"so nothing recorded here is a reading about this project")


def agent_option(agent: Path, data: Path) -> str:
    """What JAVA_TOOL_OPTIONS has to say for every JVM a build starts to record coverage.

    `append=true` because a build starts more than one JVM and all of them write here: Ant
    forks a JVM per `<junit>` task, make forks one per compiled tool, and jtreg forks one per
    test agent. Without it the last JVM to exit would truncate every earlier one's data."""
    return f"-javaagent:{agent}=destfile={data},append=true"


@boundary
def exec_files(data: Path) -> list[Path]:
    """The execution-data file the agent was pointed at, when it holds anything.

    An empty file is left out rather than handed to the reporter, which reads a zero-length
    file as a truncated one and refuses the whole report. A build that started no JVM leaves
    exactly that."""
    return [data] if data.exists() and data.stat().st_size > 0 else []


# A directory of compiled classes that belongs to the tests rather than to the code under
# test. Ant has no convention for where either lands, so the name is all there is to read:
# projectlombok/lombok compiles its product into `build/lombok-main` and its tests into
# `build/tests`, `build/teststubs` and `build/ant`. Leaving the test classes in would count
# the branches of the tests themselves as decisions the tests covered, which inflates every
# figure and does it most for the projects that test most.
_TEST_OUTPUT = re.compile(r"(?:^|[/_.-])(?:test|tests|testing|teststubs)(?:$|[/_.-])")


def is_test_output(relative: str) -> bool:
    """Whether a compiled-class directory's path says it holds test code.

    Pure, so the rule can be asserted against a list of real directory names rather than
    against a tree somebody has to build first."""
    return bool(_TEST_OUTPUT.search(relative.lower()))


class Classes(TypedDict):
    """The compiled-class directories a JaCoCo report is given, and what was left out.

    Three numbers beside the list, because each one changes what the figure means and a
    reader given only the list cannot tell a complete measurement from a partial one. The
    first version of this returned the list alone, and the lombok report it produced failed
    outright: JaCoCo refuses a whole report when two directories carry the same class name,
    and `lombok/eclipse/agent/EclipseLoaderPatcherTransplants` is compiled twice, into
    `build/lombok-transplants` and `build/lombok-transplants/Class50`. The row then said the
    suite had executed none of the project's classes, about a suite that had run 922 tests
    and left 235 KB of execution data. An error flattened into an answer, which is the
    defect this register names three times over."""

    directories: list[Path]
    third_party: int
    duplicates: int
    stopped_at_limit: bool


@boundary
def source_keys(root: Path) -> frozenset[str]:
    """What this repository's own source files are called, as a directory name and a file
    name: `src/core/lombok/core/AST.java` is `core/AST`.

    Two components rather than one, because a bare class name collides constantly - every
    tree has a `Main` and a `Util` - and a whole package path cannot be read off a compiled
    directory without knowing where its source root was, which is the thing Ant does not
    say."""
    return frozenset(f"{one.parent.name}/{one.stem}" for suffix in ("*.java", "*.kt")
                     for one in root.rglob(suffix))


@boundary
def class_keys(directory: Path) -> frozenset[str]:
    """The same key for every class under one compiled-output directory.

    The part before a `$` only, so an inner class counts as its outer class: `AST$Kind.class`
    and `AST.class` both come from `AST.java`."""
    return frozenset(f"{one.parent.name}/{one.stem.split('$')[0]}"
                     for one in directory.rglob("*.class"))


@boundary
def class_directories(root: Path, limit: int) -> Classes:
    """The directories holding compiled classes of THIS project's own code.

    Three things are left out and each one is counted rather than silently dropped.

    Test output, by the name of the directory, because counting the branches of the tests
    themselves as decisions the tests covered inflates every figure and inflates it most for
    the projects that test most.

    Code the project did not write, by matching the compiled class names against the names of
    the source files in this repository. Ant says nothing about which output is whose, and
    lombok's build writes repackaged copies of ASM, cmdreader and lombok.patcher into
    `build/lombok-deps` beside its own classes. Measured on 2026-11-13: a plain walk of that
    tree found 38 directories, of which 29 held code the repository has source for, 3 held
    code it does not, and 6 repeated class names a kept directory already carried.

    A directory whose class names a kept directory already carries, because JaCoCo refuses
    the whole report rather than one class when it meets the same name twice. The shallower
    path is kept, so `build/lombok-transplants` wins over
    `build/lombok-transplants/Class50`.

    `limit` is how many to return, and it is the caller's number rather than one chosen here:
    the caller is the one that knows how many directories its own build system produces. The
    row says when it fired, because a share measured over the first 40 directories of a
    hundred is a lower bound and not a reading."""
    ours = source_keys(root)
    candidates: list[Path] = []
    for directory in sorted(root.rglob("*"), key=lambda one: (len(one.parts), one)):
        if not directory.is_dir():
            continue
        relative = directory.relative_to(root).as_posix()
        if is_test_output(relative):
            continue
        if any(directory.is_relative_to(already) for already in candidates):
            continue
        # Directly in this directory, not anywhere below it. A directory that merely has
        # class files somewhere underneath is every directory from the repository root down,
        # and taking the shallowest of those would hand JaCoCo one directory holding the
        # tests, the vendored dependencies and the project's own code together.
        if any(one.suffix == ".class" for one in directory.iterdir() if one.is_file()):
            candidates.append(directory)
    kept: list[Path] = []
    taken: set[str] = set()
    third_party = 0
    duplicates = 0
    for directory in candidates:
        keys = class_keys(directory)
        if not keys & ours:
            third_party += 1
            continue
        if keys & taken:
            duplicates += 1
            continue
        kept.append(directory)
        taken |= keys
        if len(kept) >= limit:
            break
    return {"directories": kept, "third_party": third_party, "duplicates": duplicates,
            "stopped_at_limit": len(kept) >= limit}


# ---------------------------------------------------------------------------
# L1.19's denominator, for the two drivers here that publish a share
# ---------------------------------------------------------------------------
#
# PREREGISTRATION.md line 117 defines L1.19 over the decision points WE enumerate in the
# production tree. `ant_trace` read JaCoCo's own BRANCH counter and `bazel_trace` read LCOV's
# BRF and BRH records, so for both the denominator was whatever the collector had been told to
# instrument and a project with a narrow coverage configuration scored better for having one.
# `java_trace` was changed on 2026-11-14 and these two were not, which left the three largest
# Java repositories in the panel reading the old way.
#
# ONE FUNCTION FOR BOTH, because the refusal is the part that must not drift. Two copies of
# "unobserved is not unexercised" in two drivers is two sentences a reader has to compare to
# find out whether they mean the same thing.
#
# openjdk/jdk is not here and needs nothing: `jtreg_trace.decision_space_coverage` refuses
# L1.19 outright, and reading its `_NO_JACOCO` is worth ten seconds before anybody tries to
# give it a number. The refusal is not a collector we declined to bring.
# `make/Coverage.gmk` hardcodes an exclude for `java.lang.Object`, which carries five decision
# points by this harness's own enumeration and which every test reaches, so those five would
# be `ours_unobserved` and `over_the_tree` would refuse on the rule it already applies.
# The 257 production files under `make/` that can never enter a JDK image are a different
# matter and are NOT a reason to refuse: they are code no test reaches, so they would count
# as unexercised against the project. That row has never carried a share to put a denominator
# under.


class OverTheTree(TypedDict):
    """A share of the production tree, or the reason none may be published.

    `refusal` is the one field a caller must read first. When it is set there is no share, and
    publishing `covered` over `total` anyway would charge the project for code we did not
    instrument.

    `note` is what a measured row appends: the disclosures that do not change the figure but
    change what it means.
    """

    refusal: str | None
    covered: int | None
    total: int | None
    note: str


# What the figure is a share OF, said on every measured row these two drivers write, in the
# words java_trace and csharp_trace use. A reader comparing a row taken tonight with one taken
# before 2026-11-14 is owed the difference in the sentence rather than in a changelog.
HOW_OURS = ("this harness's own enumeration of the decision points in the production tree, "
            "intersected with the lines the coverage run recorded as executed with every arc "
            "taken, rather than over the collector's own instrumented set")


def over_the_tree(repo: Path, trace: dict[str, dict[int, tuple[int, int]]],
                  within_reach: frozenset[str] | None) -> OverTheTree:
    """L1.19 for this repository over its own production tree, or the reason there is none.

    The enumeration and the intersection are `java_decisions`', so these drivers, `java_trace`
    and the count the row prints are one rule. The trace is handed in because the two drivers
    read two different report formats, which is the only thing that differs between them.
    """
    points = java_decisions.enumerate_points(repo)
    if points.total == 0:
        return {"refusal": "no finite decision point was found in the production tree",
                "covered": None, "total": None, "note": ""}
    # WHICH UNOBSERVED POINTS ARE THE PROJECT'S AND WHICH ARE OURS. A point in a module no
    # test reaches was never put within reach of a test, which is a fact about the project and
    # is what the registration asks us to count; a point in a module a test does reach, which
    # still produced no report, is this harness failing. The first rule refused on both, and
    # the C# lane measured the cost: 52 of the 58 repositories it could decide would have
    # refused and the column would have emptied.
    share = java_decisions.intersect(points, trace, within_reach)
    if not java_decisions.publishable(share):
        held = sum(1 for lines in points.by_file.values() if lines)
        return {"refusal":
                (f"the build graph could not be followed, so a point no report mentioned "
                 f"cannot be told apart from a point no test reaches. {share.exercised} of "
                 f"this tree's {share.total} decision points were seen exercised and "
                 f"{len(share.ours_unobserved)} of its {held} files holding a point appeared "
                 f"in no report; which of those the project never tested and which this "
                 f"harness never watched is the question that could not be answered, so no "
                 f"share is published" if share.reach_unknown else
                 f"{len(share.ours_unobserved)} of the {held} production files holding a "
                 f"decision point are reached by a test and appeared in no report, among them "
                 f"{', '.join(share.ours_unobserved[:3])}. {share.exercised} of this tree's "
                 f"{share.total} decision points were seen exercised and "
                 f"{share.unexercised_out_of_reach} sit in modules no test reaches. That is "
                 f"this harness failing to watch code a test does reach, so no share is "
                 f"published"),
                "covered": None, "total": None, "note": ""}
    note = ""
    if share.unexercised_out_of_reach:
        note += (f"; {share.unexercised_out_of_reach} of those points sit in modules no test "
                 f"reaches, so they are in the denominator and counted as unexercised")
    if points.files_unreadable:
        note += (f"; {points.files_unreadable} production file(s) could not be read, so they "
                 "are not in the denominator")
    if share.ambiguous_files:
        note += (f"; {len(share.ambiguous_files)} production file(s) share a name with another "
                 f"file in this repository, so the report's own key cannot tell them apart and "
                 f"both read the union of the lines, which can only over-credit: "
                 f"{', '.join(share.ambiguous_files[:3])}")
    return {"refusal": None, "covered": share.exercised, "total": share.total, "note": note}
