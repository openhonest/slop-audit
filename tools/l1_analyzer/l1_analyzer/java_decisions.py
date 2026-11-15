"""L1.19's denominator for Java: the decision points in the production tree, not JaCoCo's.

PREREGISTRATION.md line 117 defines L1.19 over the decision points WE enumerate in the
production tree. `java_trace` read JaCoCo's own report-level BRANCH counter instead, so the
denominator was whatever JaCoCo had been told to instrument: a project with a narrow coverage
configuration scored better for having one, and a production class no test touched could leave
the denominator entirely. The TypeScript lane found what that costs on apache/echarts, which
published 68.0 per cent from 17 of 25 branches over the one file jest instrumented, in a tree
where L1.18 counted 5,425 functions.

This module is Java's half of the fix. The Python, C# and TypeScript lanes have the same three
parts in their own languages, and the shapes here are the C# lane's `dotnet_decisions` shapes on
purpose: four lanes implementing one specification should not each invent a vocabulary for it.

THE ENUMERATION IS NOT HERE. `indicators.decision_points_located` owns it, and this module
calls it, because the count that function publishes on the row IS this denominator and two
walks over one tree are two numbers free to drift. The C# lane re-walks and documents that its
walk matches; calling the one enumerator is the stronger version of the same promise.

WHAT COUNTS AS EXERCISED is the rule `pytest_trace.exercised_points` states and this follows:
the point's line ran AND no branch arc leaving that line is missing. Both halves are needed. An
`if` whose line ran but whose else was never taken has not had its decision space exercised,
which is what branch-level tracing is for.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import NamedTuple


_LANG = "java"


class Points(NamedTuple):
    """The production tree's decision points, by repository-relative file and line."""

    by_file: dict[str, Counter[int]]
    total: int
    files_unreadable: int


class Share(NamedTuple):
    """What the trace showed, against what the tree holds.

    `exercised` counts the points the trace saw run with every arc taken.
    `unexercised_out_of_reach` counts the points in modules no test reaches: they are in the
    denominator, they count against the project, and they are NOT a reason to refuse. A
    repository that ships code no test reaches is the finding L1.19 is best placed to make.
    `ours_unobserved` names the files a test does reach and no report mentioned, which is this
    harness failing and IS a reason to refuse. `reach_unknown` is set when the build graph could
    not be followed at all, where guessing would put the project's structure and our own failure
    under one word.

    The field names are the C# lane's. Four lanes implementing one specification should not each
    invent a vocabulary for it.

    THESE READINGS ARE FUNCTIONS AND NOT PROPERTIES, which is this project's own principle and
    also a measured defect: `test_l1_18_analyzer_is_self_clean` counted three properties here on
    2026-11-14, because that check counts a reference reached through a receiver when the
    classifier cannot bound the key, and `self.observed` is exactly that.
    """

    exercised: int
    total: int
    unexercised_out_of_reach: int
    ours_unobserved: tuple[str, ...]
    ambiguous_files: tuple[str, ...]
    reach_unknown: bool


def publishable(share: Share) -> bool:
    """Whether a share over the whole tree can be published. Pure.

    Nothing of ours missing, and the build graph followed. Both, because an unfollowable graph
    means an unobserved file cannot be attributed to either side."""
    return not share.ours_unobserved and not share.reach_unknown


def share_of_the_tree(share: Share) -> float | None:
    """The published share: exercised points over every point in the production tree. Pure."""
    return round(100 * share.exercised / share.total, 1) if share.total else None


# NOT a boundary, and the check that reads these declarations is right to say so. This
# function touches nothing outside the process: the tree is read by
# `indicators.decision_points_located`, which is where the edge is, and declaring an edge here
# as well would put one I/O act behind two declarations. It was decorated until 2026-11-14 and
# `test_every_declared_boundary_actually_obtains_something` named it.
def enumerate_points(repo: Path) -> Points:
    """Every finite decision point in this repository's production tree, by file and line.

    A boundary because `decision_points_located` reads the tree. Imported inside the function
    because `indicators` imports `java_trace`, which imports this module, and a top-level
    import would close that cycle.
    """
    from l1_analyzer import indicators

    located, _files_read, unreadable = indicators.decision_points_located(repo, _LANG)
    by_file: dict[str, Counter[int]] = {}
    for path, line in located:
        try:
            where = Path(path).relative_to(repo).as_posix()
        # A path the scope reader handed back from outside the repository root cannot be
        # matched against a report. Counted as unreadable rather than dropped silently,
        # because dropping it would shrink the denominator without saying so.
        except ValueError:
            unreadable += 1
            continue
        by_file.setdefault(where, Counter())[line] += 1
    return Points(by_file, sum(sum(lines.values()) for lines in by_file.values()), unreadable)


def trace_of_texts(reports: list[str]) -> dict[str, dict[int, tuple[int, int]]]:
    """What each JaCoCo report says ran, as {its own file key: {line: (covered, missed)}}.

    The key is JaCoCo's own spelling, `<package name>/<sourcefile name>`, for example
    `com/example/Foo.java`. It is a SUFFIX of the repository-relative path the enumeration
    carries and never the whole of it, because JaCoCo names a class by its package and knows
    nothing about `src/main/java`. `intersect` is where the two are joined.

    `ci` is covered instructions and `mb` is missed branches, which is exactly the pair the
    exercised rule needs. Reports are added rather than replaced, because this harness writes
    one report per compiled-class directory: see `java_trace._summed` for why.
    """
    found: dict[str, dict[int, tuple[int, int]]] = {}
    for text in reports:
        try:
            root = ET.fromstring(text)
        # A report we cannot parse contributes nothing and must not end the reading. The
        # caller already refuses when no report could be read at all.
        except ET.ParseError:
            continue
        for package in root.iter("package"):
            where = package.get("name") or ""
            for source in package.iter("sourcefile"):
                name = source.get("name")
                if not name:
                    continue
                key = f"{where}/{name}" if where else name
                lines = found.setdefault(key, {})
                for line in source.iter("line"):
                    number = line.get("nr")
                    if number is None:
                        continue
                    covered = int(line.get("ci") or 0)
                    missed = int(line.get("mb") or 0)
                    was_covered, was_missed = lines.get(int(number), (0, 0))
                    lines[int(number)] = (max(covered, was_covered),
                                          max(missed, was_missed))
    return found


# What LCOV calls the three records this reader needs. Bazel's Java coverage runner is JaCoCo,
# so the evidence is the same evidence `trace_of_texts` reads out of JaCoCo's own XML; only the
# spelling differs, and a second intersect for a second spelling would be a second rule.
#
#   SF:<path>                       the file the records below belong to
#   DA:<line>,<hits>                how many times that line ran
#   BRDA:<line>,<block>,<branch>,<taken>   one arc, with `-` when it was never taken
_LCOV_FILE = re.compile(r"^SF:(.+)$", re.M)
_LCOV_LINE = re.compile(r"^DA:(\d+),(\d+)", re.M)
_LCOV_ARC = re.compile(r"^BRDA:(\d+),[^,]*,[^,]*,(-|\d+)", re.M)


def trace_of_lcov(texts: list[str]) -> dict[str, dict[int, tuple[int, int]]]:
    """What an LCOV report says ran, in the shape `intersect` reads.

    Keyed by the path LCOV names in its `SF:` record, which under Bazel is relative to the
    workspace and so is a suffix of the repository-relative path the enumeration carries, the
    same relationship JaCoCo's package-and-sourcefile key has. `intersect` joins them.

    The pair is (covered, missed) per line, to match `trace_of_texts`: covered is the `DA` hit
    count and missed is how many of that line's `BRDA` arcs were never taken. A line LCOV
    records with no arc at all has none missing, which is right for a decision point whose
    arcs the instrument did not resolve: the line ran, nothing says an arc was missed, and the
    exercised rule then turns on the hit count alone.
    """
    found: dict[str, dict[int, tuple[int, int]]] = {}
    for text in texts:
        # Split on the file records rather than parsing line by line, because every DA and
        # BRDA record belongs to the SF above it and a reader that forgets that attributes one
        # file's lines to another.
        starts = [(hit.start(), hit.group(1)) for hit in _LCOV_FILE.finditer(text)]
        for index, (at, where) in enumerate(starts):
            until = starts[index + 1][0] if index + 1 < len(starts) else len(text)
            block = text[at:until]
            lines = found.setdefault(where.strip().lstrip("./"), {})
            for number, hits in _LCOV_LINE.findall(block):
                was_covered, was_missed = lines.get(int(number), (0, 0))
                lines[int(number)] = (max(int(hits), was_covered), was_missed)
            for number, taken in _LCOV_ARC.findall(block):
                was_covered, was_missed = lines.get(int(number), (0, 0))
                missed = was_missed + (1 if taken == "-" else 0)
                lines[int(number)] = (was_covered, missed)
    return found


def intersect(points: Points, trace: dict[str, dict[int, tuple[int, int]]],
              within_reach: frozenset[str] | None) -> Share:
    """How many of the tree's decision points the trace shows exercised. A value: no I/O.

    `within_reach` is the set of production files a test reaches, or None when the build graph
    could not be followed. See `java_reach.reachable_files`.

    A production file no report mentions is one of two different things. If a test reaches it,
    or we could not tell, it is OURS and the caller refuses. If no test reaches it, its points
    are unexercised: they stay in the denominator and count against the project, because the
    project never put them within reach of a test.

    A file a report does mention is observed in full, including the lines the report does not
    list: the report tool is handed every compiled-class directory, so it lists every line of
    every class it instrumented, and a decision point it did not list in a class it did
    instrument did not run.

    AMBIGUITY IS REPORTED, NOT RESOLVED. Two modules of one repository can compile a class of
    the same name in the same package, which `java_trace._summed` already documents against
    baomidou/mybatis-plus, and JaCoCo's key cannot tell them apart. Both files are then observed
    and both read the union of the lines, which can only over-credit, so the caller is given
    their names to put on the row rather than a silent choice.
    """
    exercised = 0
    out_of_reach = 0
    unobserved: list[str] = []
    ambiguous: list[str] = []
    # One pass over the report keys per production file would be a walk of the whole report for
    # each of up to 130,000 points, so the keys are grouped by their last segment first and the
    # suffix test is then made against a handful of candidates.
    by_name: dict[str, list[str]] = {}
    for key in trace:
        by_name.setdefault(key.rsplit("/", 1)[-1], []).append(key)
    for where, lines in points.by_file.items():
        if not lines:
            continue
        matched = [key for key in by_name.get(where.rsplit("/", 1)[-1], [])
                   if where == key or where.endswith("/" + key)]
        if not matched:
            if within_reach is None or where in within_reach:
                unobserved.append(where)
            else:
                out_of_reach += sum(lines.values())
            continue
        if len(matched) > 1:
            ambiguous.append(where)
        seen: dict[int, tuple[int, int]] = {}
        for key in matched:
            for number, pair in trace[key].items():
                was = seen.get(number, (0, 0))
                seen[number] = (max(pair[0], was[0]), max(pair[1], was[1]))
        for number, how_many in lines.items():
            covered, missed = seen.get(number, (0, 0))
            # The rule `pytest_trace.exercised_points` states: the line ran, and no arc
            # leaving it is missing. Half a decision is not a decision exercised.
            if covered > 0 and missed == 0:
                exercised += how_many
    return Share(exercised, points.total, out_of_reach, tuple(sorted(unobserved)),
                 tuple(sorted(ambiguous)), within_reach is None)
