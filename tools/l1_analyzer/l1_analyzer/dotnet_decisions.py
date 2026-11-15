"""L1.19's denominator for C#: our own enumeration over the production tree, intersected with
the trace.

WHAT WAS WRONG. The share was covered-branches over branches-valid, both read off the collector's
own Cobertura summary. That denominator is whatever the collector was told to instrument, so a
project with a narrow coverage config scored better for having one, and a production assembly no
test touched could leave the denominator entirely. PREREGISTRATION.md line 117 says otherwise:
"(a) enumerate all dispatch tables, match statements, and enum-driven branches in the production
tree; (b) count the total number of distinct keys/arms/variants; (c) run the test suite with
branch-level tracing; (d) count how many of those keys/arms/variants were exercised. The ratio
(d)/(b) is the decision-space coverage."

So (b) is ours. It is the number `indicators._compute_decision_space` already publishes in
phrases like "132597 finite decision points enumerated across 14414 files", and this module
enumerates the same points through the same scope policy, the same node-type table and the same
grammar, so the denominator a row publishes is the count the row's own prose states.

WHAT IS MATCHED, AND WHY IT IS NOT A LINE COUNT. A decision point is a tree-sitter node, and
several can start on one line: `n switch { 0 => .., 1 => .., _ => .. }` is three arms on one
line. coverlet reports that line once, with a branch fraction: hits 2, condition-coverage
"25% (1/4)". So the line having run does not mean three arms ran. The covered-branch count on
the line bounds how many of its points were exercised, and the smaller of the two is taken. A
line with hits and no branch data counts one point exercised, not all of them, because one is
what the evidence carries.

WHERE THE SCOPE COMES FROM, AND WHY IT IS NOT THEIRS. The denominator above is only honest if
the collector was pointed at the whole tree, and a project can point it somewhere narrower: a
`<RunSettingsFilePath>` in a test project hands `dotnet test` a runsettings file whose
`<Include>` becomes OUR collector's include set. Proved on this module's fixture on 2026-11-14:
with `<Include>[Touched]*</Include>` in such a file the report carried the Touched package alone
and the Untouched production assembly left the reading entirely. `csharp_trace._OUR_SCOPE` sets
our own include set instead, as a runsettings override after a bare `--` rather than as a
`--settings` file of ours, because their file also carries test timeouts, environment variables
and how much their suite may parallelise, and replacing it would be us changing how their tests
run rather than how we watch them.

WHAT AN UNOBSERVED POINT MEANS, WHICH IS TWO DIFFERENT THINGS. A production file the collector
never reported is unobserved, and the reason decides who it counts against.

A point in a project NO TEST PROJECT REACHES was not missed by our collector. It was never put
within reach of any test, by the project's own structure, and that is the fact the
pre-registration asks us to count. It stays in the denominator, counts as unexercised, and the
row publishes.

A point in a project a test project DOES reach, which still produced no report, is this harness
failing: a build that did not complete on this host, an assembly the collector skipped, a report
that never arrived. The row refuses, because that is not the project's doing.

The first rule was that any unobserved point refused. A census of the 75 C# repositories found
that it refused 52 of the 58 whose project graph could be followed, which would have emptied the
column. It also found that the unwatchable code is mostly NOT samples or test assets but code
under src, and that 1,342 of those points sit in projects declaring packaging, which is code the
repository ships and no test reaches. That is the finding L1.19 is best placed to make and
excluding it would delete it.

WHICH IS WHY THIS READS PROJECT REFERENCES AND NOT DIRECTORY NAMES, and the next reader should
not "improve" it with a list of names like samples, examples or testassets. A measurement that
reads intent from a directory name is wrong the first time somebody names a directory
differently. Reachability from a test project is a fact about the build graph, and it is the same
fact that decides whether an assembly can reach a test output directory at all.

WHERE THE GRAPH CANNOT BE FOLLOWED, the two facts above cannot be told apart, so the row refuses
and says so rather than guessing. A `<ProjectReference>` can be built from an MSBuild property
this reader does not evaluate, and 17 of the 75 C# repositories have one, among them
dotnet/runtime, dotnet/roslyn, dotnet/wpf, mono/mono and reactiveui/ReactiveUI. Deciding those
means asking MSBuild, which means a restore.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import NamedTuple

from tree_sitter import Parser

from l1_analyzer.boundary import boundary
from l1_analyzer.dotnet_layout import is_test_project
from l1_analyzer.lang_cfg import LANG_CFG
from l1_analyzer.lang_spec import DECISION_NODE_TYPES
from l1_analyzer.scope import PRODUCTION, _read_source_bytes  # noqa: PLC2701
from l1_analyzer.ts_nodes import descendants

_LANG = "csharp"

# A line's branch evidence, as coverlet writes it: `condition-coverage="25% (1/4)"`.
_COVERED_OF = re.compile(r"\((\d+)\s*/\s*(\d+)\)")


class Points(NamedTuple):
    """The production tree's decision points, by file and line, and their total."""

    by_file: dict[str, Counter[int]]
    total: int
    files_unreadable: int


class Share(NamedTuple):
    """What the trace showed, against what the tree holds.

    `exercised` counts the points the trace saw run. `unexercised_out_of_reach` counts the
    points in projects no test project reaches: they are in the denominator, they count against
    the project, and they are not a reason to refuse. `ours_unobserved` names the files a test
    project does reach and no report mentioned, which is this harness failing and IS a reason to
    refuse.
    """

    exercised: int
    total: int
    unexercised_out_of_reach: int
    ours_unobserved: tuple[str, ...]
    reach_unknown: bool



# FUNCTIONS OF THE RECORD AND NOT METHODS ON IT. These were `@property` methods, and
# `test_l1_18_analyzer_is_self_clean` requires this package's own unbounded-mutable-state ratio
# to be zero: a reference reached through a receiver counts against it when the classifier cannot
# bound the key, and `self.observed` is exactly that. The Java lane put the ratio to 0.3 the same
# way in the same hour. The project's own principles ask for the pure function regardless.


def publishable(share: Share) -> bool:
    """Whether a share over the whole tree can be published.

    Nothing of ours missing, and the project graph followed. Both, because an unfollowable graph
    means an unobserved file cannot be attributed to either side."""
    return not share.ours_unobserved and not share.reach_unknown


def share_of_the_tree(share: Share) -> float | None:
    """The published figure: points exercised over every point in the production tree."""
    return round(100 * share.exercised / share.total, 1) if share.total else None


def enumerate_points(repo: Path) -> Points:
    """Every finite decision point in this repository's production tree, by file and line.

    NOT DECLARED A BOUNDARY. The tree is read by `scope._read_source_bytes`, which is the edge;
    declaring it again here put one I/O act behind two declarations. The scope, the extensions,
    the node types and the grammar are the ones `indicators._compute_decision_space` uses, so
    `total` equals the count that function publishes, and a reader comparing the two numbers is
    owed that.
    """
    types = DECISION_NODE_TYPES[_LANG]
    files, skipped, _test_lines = _read_source_bytes(
        repo, LANG_CFG[_LANG]["extensions"], scope=PRODUCTION)
    parser = Parser(LANG_CFG[_LANG]["language"])
    by_file: dict[str, Counter[int]] = {}
    total = 0
    for path, src in files:
        where = path.relative_to(repo).as_posix()
        lines = by_file.setdefault(where, Counter())
        for node in descendants(parser.parse(src).root_node, "named"):
            if node.type in types:
                lines[node.start_point[0] + 1] += 1
                total += 1
    return Points(by_file, total, skipped)


def covered_branches(condition: str | None) -> int | None:
    """How many branch outcomes a line's `condition-coverage` says were covered, or None.

    None for a line coverlet gave no branch data, which is most lines: they carry statements
    and not decisions, and a decision point on such a line is judged by its hits instead.
    """
    if not condition:
        return None
    found = _COVERED_OF.search(condition)
    return int(found.group(1)) if found else None


def _relative(filename: str, roots: list[str], repo: Path, known: frozenset[str]) -> str | None:
    """A report's filename as a path from the repository root, or None when no reading of it
    names a file in the production tree. A value: it decides by set membership, not by asking
    the filesystem.

    MATCHED AGAINST WHAT WE ENUMERATED, and not merely joined onto the repository. coverlet
    writes `<sources>` and a filename relative to one of them, and the pair it chooses varies:
    for the l19 fixture it wrote the repository root and a repository-relative filename, and
    for the analyzer's own two-project fixture it wrote `<source>/</source>` with
    `filename="mnt/bigdisk/tmp/.../lib/Classify.cs"`, the absolute path with its leading slash
    taken off. Joining that onto the repository gives a path that is under the repository and
    names nothing, and `relative_to` accepts it, so the first reading looked right and the file
    was never matched: the row said 0 of 2 points ran and blamed this harness for a file the
    report had in it all along.

    So every reading is tried and the one that lands on a file we enumerated wins. Nothing else
    can be correct, since a file outside the denominator cannot change the reading.
    """
    candidates = [str(Path(root) / filename) for root in roots] + [filename]
    for candidate in candidates:
        path = Path(candidate)
        if not path.is_absolute():
            path = repo / path
        try:
            said = path.relative_to(repo).as_posix()
        except ValueError:
            continue
        if said in known:
            return said
    return None


@boundary
def trace_of(reports: list[Path], repo: Path,
             known: frozenset[str]) -> dict[str, dict[int, tuple[int, int | None]]]:
    """`trace_of_texts` over reports on disk. A boundary because it reads them."""
    texts = []
    for report in reports:
        try:
            texts.append(report.read_text(errors="ignore"))
        except OSError:
            continue
    return trace_of_texts(texts, repo, known)


def trace_of_texts(texts: list[str], repo: Path,
                   known: frozenset[str]) -> dict[str, dict[int, tuple[int, int | None]]]:
    """Per production file, each reported line's hits and covered branches. A value: no I/O.

    Texts rather than paths, because `_reports_of` reads the reports inside the lifetime of the
    temporary directory they land in and hands their text out. `known` is the set of production
    files the enumeration found, which is what a report's filename is matched against; see
    `_relative`.

    THE MAXIMUM AND NEVER THE SUM. coverlet lists a class once per module it instrumented, and
    the fixture's report carries Touched.Gate's lines twice over. Summing would double every hit
    and could put a line's covered branches above the branches it has.
    """
    found: dict[str, dict[int, tuple[int, int | None]]] = {}
    for text in texts:
        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            continue
        roots = [source.text for source in root.iter("source") if source.text]
        roots += [source.text for source in root.iter("sources") if source.text]
        for klass in root.iter("class"):
            where = _relative(klass.attrib.get("filename", ""), roots, repo, known)
            if where is None:
                continue
            lines = found.setdefault(where, {})
            for line in klass.iter("line"):
                try:
                    number = int(line.attrib.get("number", ""))
                    hits = int(line.attrib.get("hits", "0"))
                except ValueError:
                    continue
                covered = covered_branches(line.attrib.get("condition-coverage"))
                was_hits, was_covered = lines.get(number, (0, None))
                lines[number] = (max(hits, was_hits),
                                 covered if was_covered is None else
                                 max(covered or 0, was_covered))
    return found


def intersect(points: Points, trace: dict[str, dict[int, tuple[int, int | None]]],
              within_reach: frozenset[str] | None) -> Share:
    """How many of the tree's decision points the trace shows exercised. A value: no I/O.

    `within_reach` is the set of production files whose project a test project reaches, or None
    when the project graph could not be followed. See `reachable_files`.

    A file the trace mentions is observed in full, including lines it does not list: coverlet
    reports every sequence point of an instrumented assembly, so a decision point it did not
    list in an assembly it did instrument did not run.
    """
    exercised = 0
    out_of_reach = 0
    ours: list[str] = []
    for where, lines in points.by_file.items():
        if not lines:
            continue
        seen = trace.get(where)
        if seen is None:
            if within_reach is None or where in within_reach:
                ours.append(where)
            else:
                out_of_reach += sum(lines.values())
            continue
        for number, how_many in lines.items():
            hits, covered = seen.get(number, (0, None))
            if hits <= 0:
                continue
            exercised += min(how_many, covered if covered is not None else 1)
    return Share(exercised, points.total, out_of_reach, tuple(sorted(ours)),
                 within_reach is None)


# What says a project holds tests, and what says one project references another. The test rule is
# `dotnet_layout.is_test_project` on the file name, which is the rule the measurement itself uses
# to decide what to run, so the reach and the run cannot disagree about what a test project is.
# A package list does not identify one: dotnet/yarp's Yarp.ReverseProxy.Tests.csproj names
# coverlet, Moq and Microsoft.AspNetCore.TestHost and no test framework at all, because xunit
# reaches it through arcade.
_PROJECT_REFERENCE = re.compile(r'<ProjectReference\s+[^>]*Include="([^"]+)"', re.I)
_SHARED_PROJECT_FILES = ("Directory.Build.props", "Directory.Build.targets")
# A NAME IS NOT THE ONLY THING THAT SAYS "TEST". `is_test_project` reads the file name, which is
# what the measurement uses to choose what to run, and it is right about nearly every repository
# in the panel. It is not right about a test project named for something else: this module's own
# fixture calls its test project Suite, and read by name alone nothing in that tree was a test
# project and nothing was reachable. So the SDK's own property and a test framework on the
# package list are read as well, and any one of the three is enough.
_IS_TEST_PROJECT = re.compile(r"<IsTestProject>\s*true\s*</IsTestProject>", re.I)
_A_TEST_FRAMEWORK = re.compile(
    r'PackageReference\s+Include="(xunit|nunit|MSTest|Microsoft\.NET\.Test\.Sdk'
    r'|Microsoft\.Testing\.Platform|Machine\.Specifications)', re.I)


def holds_tests(name: str, text: str) -> bool:
    """Whether this project file says it holds tests. A value: it is handed the text."""
    return bool(is_test_project(name) or _IS_TEST_PROJECT.search(text)
                or _A_TEST_FRAMEWORK.search(text))
_NOT_A_PROJECT_DIRECTORY = frozenset({"bin", "obj", "node_modules"})


@boundary
def reachable_files(repo: Path) -> frozenset[str] | None:
    """The production files whose project a test project reaches, or None when the graph cannot
    be followed. A boundary because it reads every project file in the tree.

    A collector attached to `dotnet test` instruments the assemblies in a test project's output
    directory, and a project arrives there only if a test project references it, directly or
    through another project. So this is both the rule for "could we have watched it" and the
    rule for "did the project put it within reach of a test", which is why one set answers both.

    A SHARED PROJECT FILE COUNTS. A `<ProjectReference>` does not have to be in a .csproj:
    SixLabors/ImageSharp declares the one that matters in `tests/Directory.Build.props`, with
    `$(MSBuildThisFileDirectory)` in the path, and MSBuild imports that file for every project
    beneath it. Read without it, all three of its test projects looked to reference nothing and
    all 22,864 of its decision points looked unreachable.

    Every ancestor's shared file is applied, not only the nearest. MSBuild imports the nearest
    and leaves it to that file to import its parent, so this is an over-approximation that can
    only make a project look more reachable, never less. A rule about what nothing can watch
    should err towards having watched it.

    None, and never a smaller set, when a reference cannot be followed. Guessing there would put
    a project's own structure and our own failure under one word.
    """
    projects: dict[Path, list[Path]] = {}
    tests: list[Path] = []
    shared: dict[Path, list[Path]] = {}
    followed = True

    def targets(text: str, beside: Path, here: Path) -> list[Path]:
        nonlocal followed
        out: list[Path] = []
        for named in _PROJECT_REFERENCE.findall(text):
            said = named.replace("$(MSBuildThisFileDirectory)", f"{here}/")
            if "$(" in said:
                followed = False
                continue
            target = Path(said.replace("\\", "/"))
            target = (target if target.is_absolute() else beside / target).resolve()
            if target.is_file():
                out.append(target)
            else:
                followed = False
        return out

    for name in _SHARED_PROJECT_FILES:
        for one in repo.rglob(name):
            if _NOT_A_PROJECT_DIRECTORY & set(one.relative_to(repo).parts):
                continue
            try:
                shared.setdefault(one.parent, []).extend(
                    targets(one.read_text(errors="replace"), one.parent, one.parent))
            except OSError:
                followed = False
    for one in repo.rglob("*.csproj"):
        if _NOT_A_PROJECT_DIRECTORY & set(one.relative_to(repo).parts):
            continue
        try:
            text = one.read_text(errors="replace")
        except OSError:
            followed = False
            continue
        here = one.resolve()
        projects[here] = targets(text, one.parent, one.parent)
        if holds_tests(one.name, text):
            tests.append(here)
    if not followed:
        return None
    for one in projects:
        for directory, extra in shared.items():
            try:
                one.relative_to(directory)
            except ValueError:
                continue
            projects[one] = projects[one] + [t for t in extra if t != one]

    seen: set[Path] = set()
    queue = list(tests)
    while queue:
        one = queue.pop()
        if one in seen:
            continue
        seen.add(one)
        queue.extend(projects.get(one, []))
    reached_directories = {one.parent for one in seen}
    out: set[str] = set()
    for path in repo.rglob("*.cs"):
        parts = path.relative_to(repo).parts
        if _NOT_A_PROJECT_DIRECTORY & set(parts):
            continue
        here = path.resolve()
        best: Path | None = None
        for directory in reached_directories:
            try:
                here.relative_to(directory)
            except ValueError:
                continue
            if best is None or len(directory.parts) > len(best.parts):
                best = directory
        if best is not None:
            out.add(path.relative_to(repo).as_posix())
    return frozenset(out)
