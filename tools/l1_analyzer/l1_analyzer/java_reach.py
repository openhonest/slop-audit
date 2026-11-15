"""Which of a Java repository's production files a test can reach, as the build declares it.

L1.19's denominator is the production tree, and a point the trace never saw is one of two
different facts. A point in a module nothing in the test tree reaches was never put within reach
of a test: that is a fact about the project, it is what PREREGISTRATION.md line 117 asks us to
count, and it counts against the project. A point in a module a test DOES reach, which still
produced no report, is this harness failing, and only that refuses.

The first version of the rule refused on both, and the C# lane measured what that costs: 52 of
the 58 repositories it could decide would have refused and the column would have emptied.

NO DIRECTORY NAMES. Nothing here reads `examples`, `samples`, `fixtures` or `demo` and draws a
conclusion. The C# lane's evidence killed that idea: most unreachable code in its corpus sits
under `src`, and 1,342 unreachable points there are in projects that declare packaging, which
is shipped code. Excluding by name would delete the finding L1.19 is best placed to make, that a
repository ships code no test reaches, and a rule that reads intent from a directory name is
wrong the first time somebody spells the directory differently.

EACH BUILD SYSTEM IS ASKED IN ITS OWN TERMS, because "as the build declares them" means
different files in each.

Maven declares a module graph in XML: a module is reached when a module holding tests depends on
it, directly or transitively. That is read from the poms.

Gradle declares nothing we can read statically, because its dependencies are code. What it does
declare, after it has resolved them, is each Test task's own classpath, and this harness already
writes that out: `java_trace._gradle_init` records `started.classpath.asPath` per test task. A
source set's output directory on a test task's classpath IS Gradle's own statement that the test
reaches it. LMAX-Exchange/disruptor is why this has to be per SOURCE SET and not per project: it
is one Gradle project whose `examples` source set no test reaches, and 38 of its 62 files
holding a decision point are in it.

None, and never a smaller set, when the graph cannot be followed. Guessing there would put a
project's own structure and our own failure under one word, which is the whole distinction this
module exists to keep.
"""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from pathlib import Path

from l1_analyzer.boundary import boundary

# Where the Gradle init script writes each Test task's resolved classpath. The name is
# `java_trace._CLASSPATHS` and is repeated rather than imported, because importing it would
# close a cycle: java_trace imports this module.
_CLASSPATHS = "test-classpaths"

# How many poms to read for the module graph. A repository with a thousand modules states its
# graph in all of them, so this is a real bound and it is reported rather than guessed past:
# over it, the graph is not followed and the caller refuses.
_POM_CAP = 600

# What a test source looks like, by the layout both build systems use by convention. A module
# holds tests when it ships one of these, which is the same thing the measurement itself runs.
_TEST_SOURCE_DIRS = ("src/test", "src/integration-test", "src/androidTest")
_SOURCE_SUFFIXES = (".java", ".kt", ".groovy", ".scala")


def _local(tag: str) -> str:
    """An XML tag without its namespace, because every pom declares the POM namespace."""
    return tag.rsplit("}", 1)[-1]


@boundary
def _holds_tests(where: Path) -> bool:
    """Whether this module ships a test source of its own."""
    for named in _TEST_SOURCE_DIRS:
        root = where / named
        if not root.is_dir():
            continue
        for found in root.rglob("*"):
            if found.suffix in _SOURCE_SUFFIXES:
                return True
    return False


@boundary
def _maven_reach(root: Path, repo: Path, production: Iterable[str]) -> frozenset[str] | None:
    """The production files in Maven modules a test-bearing module reaches. None when the
    module graph could not be read.

    A dependency naming an artifact no module in this repository declares is an external
    dependency and is simply not in the graph; it is not a failure to follow it.

    Profiles are read with everything else, which over-approximates reach: a dependency
    declared only under a profile this run never activated still counts. That direction is
    deliberate. Over-approximating reach moves a file from "the project never tested it" to
    "we failed to watch it", which refuses rather than grades, and refusing is the answer we
    are allowed to be wrong in.
    """
    poms = sorted(root.rglob("pom.xml"))
    if not poms or len(poms) > _POM_CAP:
        return None
    by_artifact: dict[str, Path] = {}
    needs: dict[Path, set[str]] = {}
    tests: list[Path] = []
    for pom in poms:
        try:
            parsed = ET.fromstring(pom.read_text(errors="replace"))
        except (OSError, ET.ParseError):
            return None
        artifact = next((child.text for child in parsed
                         if _local(child.tag) == "artifactId" and child.text), None)
        if artifact:
            by_artifact[artifact.strip()] = pom.parent
        wants: set[str] = set()
        for node in parsed.iter():
            if _local(node.tag) != "dependency":
                continue
            named = next((child.text for child in node
                          if _local(child.tag) == "artifactId" and child.text), None)
            if named:
                wants.add(named.strip())
        needs[pom.parent] = wants
        if _holds_tests(pom.parent):
            tests.append(pom.parent)
    seen: set[Path] = set()
    queue = list(tests)
    while queue:
        here = queue.pop()
        if here in seen:
            continue
        seen.add(here)
        for named in needs.get(here, ()):  # noqa: SIM118 - a set, not a mapping
            target = by_artifact.get(named)
            if target is not None and target not in seen:
                queue.append(target)
    return _files_under(seen, repo, production)


# Not a boundary either: `resolve` and `is_relative_to` are path arithmetic, and this reads
# nothing. The check named it, which makes three corrections from one test tonight.
def _files_under(directories: set[Path], repo: Path,
                 production: Iterable[str]) -> frozenset[str]:
    """Every production file sitting under one of these directories, repository-relative."""
    reached = {one.resolve() for one in directories}
    out: set[str] = set()
    for where in production:
        here = (repo / where).resolve()
        if any(here.is_relative_to(one) for one in reached):
            out.add(where)
    return frozenset(out)


@boundary
def _classpath_entries(holder: Path) -> list[str] | None:
    """Every path on every Test task's resolved classpath, or None when none was recorded.

    None matters: a run whose init script wrote no classpath is a run we cannot ask about
    reach, and the caller must refuse rather than assume.
    """
    where = holder / _CLASSPATHS
    if not where.is_dir():
        return None
    found: list[str] = []
    for one in sorted(where.glob("*.txt")):
        try:
            found.extend(part for part in one.read_text().split(os.pathsep) if part.strip())
        except OSError:
            return None
    return found or None


def _source_set_of(where: str) -> tuple[str, str] | None:
    """(project directory, source set) for a file laid out as `<project>/src/<set>/<lang>/...`.

    None for a file in no recognisable source set, which the caller treats as reachable: a
    layout we cannot read is our gap and not the project's structure.
    """
    parts = where.split("/")
    if "src" not in parts:
        return None
    at = parts.index("src")
    if len(parts) < at + 3:
        return None
    return "/".join(parts[:at]), parts[at + 1]


@boundary
def _gradle_reach(root: Path, repo: Path, holder: Path,
                  production: Iterable[str]) -> frozenset[str] | None:
    """The production files whose source set is on some Test task's resolved classpath.

    `main` is asked more loosely than any other set, and the reason is the Android Gradle
    plugin. Gradle's own java plugin writes `build/classes/java/main`, which a test classpath
    names outright; AGP compiles per variant into `build/intermediates/javac/<variant>/classes`
    and the name `main` appears nowhere. So a project whose test classpath carries ANY output of
    its own build has its `main` counted as reached, and every other source set has to be named.
    """
    entries = _classpath_entries(holder)
    if entries is None:
        return None
    here = repo.resolve()
    relative: list[str] = []
    for entry in entries:
        try:
            relative.append(Path(entry).resolve().relative_to(here).as_posix())
        # A jar from the dependency cache is outside the repository and says nothing about
        # which of this project's own source sets a test reaches.
        except ValueError:
            continue
    out: set[str] = set()
    for where in production:
        split = _source_set_of(where)
        if split is None:
            out.add(where)
            continue
        project, name = split
        under = f"{project}/build/" if project else "build/"
        if name == "main":
            if any(entry.startswith(under) for entry in relative):
                out.add(where)
            continue
        wanted = f"{project}/build/classes/" if project else "build/classes/"
        if any(entry.startswith(wanted) and Path(entry).name == name for entry in relative):
            out.add(where)
    return frozenset(out)


# NOT a boundary. This function dispatches and unions; the reading is done by the four
# functions below it, and that is where the edges are declared. It was decorated when first
# written and `test_every_declared_boundary_actually_obtains_something` named it, which is the
# second time tonight that check has corrected me about exactly this.
def reachable_files(repo: Path, builds: Iterable[dict], holders: Iterable[Path],
                    production: Iterable[str]) -> frozenset[str] | None:
    """Every production file a test can reach, across every build this repository ships.

    A boundary because it reads poms and the recorded classpaths.

    The union across builds, because a repository shipping sixteen projects has sixteen test
    trees and a file is reachable if any of them reaches it. None when ANY build's graph could
    not be followed: a union that silently left one build out would report that build's files as
    code no test reaches, which is the one mistake this distinction exists to prevent.
    """
    production = list(production)
    whole: set[str] = set()
    for build, holder in zip(builds, holders, strict=False):
        if build["system"] == "maven":
            part = _maven_reach(build["root"], repo, production)
        else:
            part = _gradle_reach(build["root"], repo, holder, production)
        if part is None:
            return None
        whole |= part
    return frozenset(whole)
