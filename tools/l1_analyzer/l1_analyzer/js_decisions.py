"""L1.19's denominator for JavaScript and TypeScript: our own enumeration over the production
tree, intersected with the trace.

WHAT WAS WRONG. The share was covered-branches over branches-valid, both read off the
collector's own json-summary. That denominator is whatever the collector was told to
instrument, so a project with a narrow coverage config scored better for having one, and a
production module no test touched could leave the denominator entirely. apache/echarts
published 68.0 per cent and a band of Not Healthy from 25 branches over ONE instrumented file,
because its own jest config roots coverage at `test/ut`. PREREGISTRATION.md line 117 says
otherwise: "(a) enumerate all dispatch tables, match statements, and enum-driven branches in
the production tree; (b) count the total number of distinct keys/arms/variants; (c) run the
test suite with branch-level tracing; (d) count how many of those keys/arms/variants were
exercised. The ratio (d)/(b) is the decision-space coverage."

So (b) is ours. It is the number `indicators._compute_decision_space` already publishes in
phrases like "2101 finite decision points enumerated across 458 files", and this module asks
`indicators.decision_points_located` for the same list rather than walking the grammar again,
so the denominator a row publishes is the count the row's own prose states and the two cannot
drift.

WHAT IS MATCHED, AND WHY IT IS NOT A LINE COUNT. A decision point is a tree-sitter node, and
several can start on one line: `x ? a : b ? c : d` is two conditionals on one line. Istanbul's
json carries a `branchMap` entry per decision with a count per arm, so the number of arms with
a non-zero count bounds how many of a line's points were exercised, and the smaller of that and
the points the line holds is taken. A line with a statement that ran and no branch entry counts
one point exercised, not all of them, because one is what the evidence carries.

WHERE THE SCOPE COMES FROM, AND WHY IT IS NOT THEIRS. The denominator above is only honest if
the collector was pointed at the whole tree. A project points it somewhere narrower through
`collectCoverageFrom`, a vitest `coverage.include`, or a jest `rootDir`, and that is the echarts
row above. `js_trace` asks each collector for the whole tree instead - c8 `--all`, vitest
`--coverage.all`, jest a `--collectCoverageFrom` of ours - and this module matches what comes
back against our own file list, so a file the collector reported that we did not enumerate
changes nothing and a file we enumerated that it did not report is visible as such.

WHAT AN UNOBSERVED POINT MEANS, WHICH IS TWO DIFFERENT THINGS. A production file no report
mentions is unobserved, and the reason decides who it counts against.

A point in a module NOTHING IN THE TEST TREE REACHES was not missed by our collector. It was
never put within reach of any test, by the project's own structure, and that is the fact the
pre-registration asks us to count. It stays in the denominator, counts as unexercised, and the
row publishes.

A point in a module the test tree DOES reach, which still produced no report, is this harness
failing: a build that did not run here, a transform the collector could not instrument, a
report that never arrived. The row refuses, because that is not the project's doing.

WHICH IS WHY THIS READS IMPORTS AND NOT DIRECTORY NAMES, and the next reader should not
"improve" it with a list of names like samples, examples, fixtures or demo. A measurement that
reads intent from a directory name is wrong the first time somebody names a directory
differently, and the code a repository ships that no test reaches is the finding L1.19 is best
placed to make rather than something to delete.

A RELATIVE IMPORT IS FOLLOWED, and so is a workspace package name and a tsconfig path alias.
The Python lane's first import graph skipped relative imports and called 19 files unreachable
that httpie's suite plainly runs. In this corpus the same mistake would be made by any reader
that stops at bare specifiers: a monorepo's test imports `../src/index`, `@scope/pkg` and
`@/lib/thing` far more often than it imports anything by a plain name.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import NamedTuple

from l1_analyzer.boundary import boundary


class Points(NamedTuple):
    """The production tree's decision points, by file and line, and their total."""

    by_file: dict[str, Counter[int]]
    total: int
    files_unreadable: int


class Share(NamedTuple):
    """What the trace showed, against what the tree holds.

    `exercised` counts the points the trace saw run. `unexercised_out_of_reach` counts the
    points in modules nothing in the test tree reaches: they are in the denominator, they count
    against the project, and they are not a reason to refuse. `ours_unobserved` names the files
    the test tree does reach and no report mentioned, which is this harness failing and IS a
    reason to refuse. `observed_files` and `enumerated_files` are what the row states as the
    share of the tree that was observed.
    """

    exercised: int
    total: int
    unexercised_out_of_reach: int
    ours_unobserved: tuple[str, ...]
    reach_unknown: bool
    observed_files: int
    enumerated_files: int


def publishable(share: Share) -> bool:
    """Whether a share over the whole tree can be published.

    Nothing of ours missing, and the test tree's imports followable. Both, because a tree whose
    imports cannot be followed leaves an unobserved file unattributable to either side."""
    return not share.ours_unobserved and not share.reach_unknown


def share_of_the_tree(share: Share) -> float | None:
    """The published figure: points exercised over every point in the production tree."""
    return round(100 * share.exercised / share.total, 1) if share.total else None


def observed_share(share: Share) -> float | None:
    """How much of the production tree the instrument reported on at all, as a percentage of
    files. On the row beside the figure, because a share measured over a tree the collector
    only half saw is a different claim from one measured over all of it."""
    if not share.enumerated_files:
        return None
    return round(100 * share.observed_files / share.enumerated_files, 1)


def enumerate_points(repo: Path, lang: str) -> Points:
    """Every finite decision point in this repository's production tree, by file and line.

    ASKED OF `indicators.decision_points_located` AND NOT WALKED AGAIN. That function is what
    publishes "N finite decision points enumerated across M files", and two walks of one
    grammar are two numbers that can drift: the ratio would then be over a denominator nothing
    published. Its own docstring makes the same argument about keeping the list rather than the
    count, because two points can share a line.

    Not declared a boundary: the tree is read by `scope._read_source_bytes` inside that
    function, which is the edge, and declaring it again here would put one I/O act behind two
    declarations."""
    from l1_analyzer import indicators

    located, _files_read, skipped = indicators.decision_points_located(repo, lang)
    by_file: dict[str, Counter[int]] = {}
    for path, line in located:
        where = path.relative_to(repo).as_posix()
        by_file.setdefault(where, Counter())[line] += 1
    return Points(by_file, len(located), skipped)


def _line_of(place: object) -> int | None:
    """The first line a `statementMap` or `branchMap` entry starts on, or None.

    Istanbul writes `{"start": {"line": n, "column": c}, "end": {...}}`, and a `branchMap`
    entry wraps that in `loc` and sometimes carries a `line` of its own. Every shape is read by
    subscript so a schema change is an absence rather than a zero."""
    if not isinstance(place, dict):
        return None
    if isinstance(place.get("line"), int):
        return place["line"]
    for key in ("loc", "start"):
        inner = place.get(key)
        if isinstance(inner, dict):
            found = _line_of(inner)
            if found is not None:
                return found
    return None


def _covered_arms(counts: object) -> int | None:
    """How many of a branch's arms the trace counted at least once, or None when it carried no
    arm counts. Istanbul writes `"b": {"0": [3, 0]}`, one count per arm."""
    if not isinstance(counts, list):
        return None
    return sum(1 for one in counts if isinstance(one, (int, float)) and one > 0)


def _relative(named: str, repo: Path, known: frozenset[str]) -> str | None:
    """A report's file name as a path from the repository root, or None when no reading of it
    names a file we enumerated. A value: it decides by set membership, not by asking the
    filesystem.

    MATCHED AGAINST WHAT WE ENUMERATED, for the reason the C# lane learned the hard way: a
    collector's idea of a path and ours differ, and joining the wrong one onto the repository
    gives a path that is under the repository and names nothing. c8 and vitest write absolute
    paths, jest's istanbul output writes absolute paths too, and a report produced in a
    package directory can name a file relative to that directory. Every reading is tried and
    the one that lands on a file in the denominator wins; nothing else can be correct, since a
    file outside the denominator cannot change the reading."""
    for candidate in (named, named.lstrip("/")):
        path = Path(candidate)
        if not path.is_absolute():
            path = repo / path
        try:
            said = path.relative_to(repo).as_posix()
        except ValueError:
            continue
        if said in known:
            return said
    # A name relative to a package directory rather than to the repository: the tail that
    # matches a file we enumerated is the file, when exactly one does.
    tail = Path(named).as_posix().lstrip("./")
    matched = [one for one in known if one == tail or one.endswith("/" + tail)]
    return matched[0] if len(matched) == 1 else None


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
    """Per production file, each reported line's statement hits and covered branch arms. A
    value: no I/O.

    Texts rather than paths, because the caller reads the reports inside the lifetime of the
    temporary directory they land in. `known` is the set of production files the enumeration
    found, which is what a report's file name is matched against; see `_relative`.

    THE MAXIMUM AND NEVER THE SUM. A monorepo measured in several packages writes several
    reports, and a file two of them both instrumented appears twice. Summing would double every
    hit and could put a line's covered arms above the arms it has.
    """
    found: dict[str, dict[int, tuple[int, int | None]]] = {}
    for text in texts:
        # honest-code-allow: L1.21.8 - a report nobody can parse contributes no trace, which is
        # the same answer as a report that mentioned no file we enumerated, and the caller's
        # unobserved rule decides what that means
        try:
            whole = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(whole, dict):
            continue
        for name, data in whole.items():
            if not isinstance(data, dict):
                continue
            stated = data.get("path")
            where = _relative(str(stated if isinstance(stated, str) and stated else name),
                              repo, known)
            if where is None:
                continue
            lines = found.setdefault(where, {})
            _add_statements(lines, data)
            _add_branches(lines, data)
    return found


def _add_statements(lines: dict[int, tuple[int, int | None]], data: dict[str, object]) -> None:
    """Fold a file's statement counts into its line table. A line with a statement that ran is
    a line that ran, which is what a decision point with no branch entry is judged by."""
    counts = data.get("s")
    places = data.get("statementMap")
    if not isinstance(counts, dict) or not isinstance(places, dict):
        return
    for key, place in places.items():
        line = _line_of(place)
        if line is None:
            continue
        hits = counts.get(key)
        ran = int(hits) if isinstance(hits, (int, float)) else 0
        was_hits, was_covered = lines.get(line, (0, None))
        lines[line] = (max(ran, was_hits), was_covered)


def _add_branches(lines: dict[int, tuple[int, int | None]], data: dict[str, object]) -> None:
    """Fold a file's branch arm counts into its line table."""
    counts = data.get("b")
    places = data.get("branchMap")
    if not isinstance(counts, dict) or not isinstance(places, dict):
        return
    for key, place in places.items():
        line = _line_of(place)
        if line is None:
            continue
        covered = _covered_arms(counts.get(key))
        if covered is None:
            continue
        was_hits, was_covered = lines.get(line, (0, None))
        lines[line] = (max(was_hits, 1 if covered else 0),
                       covered if was_covered is None else max(was_covered, covered))


def intersect(points: Points, trace: dict[str, dict[int, tuple[int, int | None]]],
              within_reach: frozenset[str] | None) -> Share:
    """How many of the tree's decision points the trace shows exercised. A value: no I/O.

    `within_reach` is the set of production files the test tree reaches, or None when its
    imports could not be followed at all. See `reachable_files`.

    A file the trace mentions is observed in full, including lines it does not list: a
    collector asked for the whole tree reports every statement of a file it instrumented, so a
    decision point it did not list in a file it did report did not run.
    """
    exercised = 0
    out_of_reach = 0
    ours: list[str] = []
    observed = 0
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
        observed += 1
        for number, how_many in lines.items():
            hits, covered = seen.get(number, (0, None))
            if hits <= 0:
                continue
            exercised += min(how_many, covered if covered is not None else 1)
    return Share(exercised, points.total, out_of_reach, tuple(sorted(ours)),
                 within_reach is None, observed,
                 len([one for one in points.by_file.values() if one]))


# WHAT A MODULE IMPORTS, read with a regular expression over the source text.
#
# A GRAMMAR WALK WOULD BE BETTER AND A REGULAR EXPRESSION IS ENOUGH, for the same reason the C#
# lane reads `<ProjectReference>` with one: the question is which names a file mentions, every
# form that mentions one puts it in quotes, and a specifier this misses costs a file called
# unreachable, which the fixture and the calibration are there to catch.
#
# `jest.mock` and `vi.mock` ARE IMPORTS for this purpose. A test that mocks a module names it,
# the runner loads it, and a reader asking whether a test reaches that module would say yes.
_IMPORT = re.compile(
    r"""(?:\bfrom\s*|\bimport\s*|\brequire\s*\(\s*|\bimport\s*\(\s*
         |\b(?:jest|vi)\.(?:mock|doMock|unmock|importActual|importMock)\s*\(\s*)
        (['"])(?P<spec>[^'"\n]+)\1""",
    re.VERBOSE)

# The extensions a specifier may resolve to, in the order a bundler tries them.
_RESOLVES_TO = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")

# A TypeScript import of `./x.js` means `./x.ts`. The runtime extension is what the emitted
# JavaScript will need and the file on disk is the source, so both are tried.
_REWRITTEN = {".js": (".ts", ".tsx"), ".mjs": (".mts",), ".cjs": (".cts",),
              ".jsx": (".tsx",)}


def _candidates(spec: str) -> list[str]:
    """Every file name a specifier could mean, relative to wherever it is resolved from."""
    found = [spec]
    suffix = Path(spec).suffix
    # Subscripted only for a suffix the table has a rule for. Read with a fallback this
    # answered for every extension nobody wrote a rule for, which is the clause L1.21.18
    # names: a specifier ending `.json` is not a module with a TypeScript twin.
    if suffix in _REWRITTEN:
        for rewritten in _REWRITTEN[suffix]:
            found.append(spec[: -len(suffix)] + rewritten)
    found += [spec + ext for ext in _RESOLVES_TO]
    found += [spec.rstrip("/") + "/index" + ext for ext in _RESOLVES_TO]
    return found


def imports_of(text: str) -> list[str]:
    """Every module specifier a source file names. Pure, so it can be asserted on text."""
    return [found.group("spec") for found in _IMPORT.finditer(text)]


def _packages_in(repo: Path, manifests: list[tuple[str, str]]) -> dict[str, str]:
    """Each workspace package's declared name against its directory, relative to the repo.

    Handed the manifests rather than reading them, so the resolution itself is a value.

    A WORKSPACE ROOT IS NOT A PACKAGE THAT SHIPS FILES, and skipping it is the difference
    between a reach that means something and one that means everything. socketio/socket.io's
    root manifest is `"private": true` with a `workspaces` list AND the name `socket.io`, which
    is also the name of `packages/socket.io`. Read naively the name resolved to the repository
    root, so a test importing `socket.io` hopped to the root, and a hop to the root carries
    every production file that is not inside some other package: on 2026-11-14 that swept in
    the example applications under `examples/` and called them reachable. A root that declares
    workspaces names the repository; the packages it lists name themselves.

    THE DEEPER DIRECTORY WINS A REPEATED NAME, for the same reason. Two manifests can declare
    one name, and the one that is a package of the workspace is the one further down.
    """
    found: dict[str, str] = {}
    for where, text in manifests:
        # honest-code-allow: L1.21.8 - a package.json nobody can parse declares no package
        # name, which is all this reads it for
        try:
            whole = json.loads(text)
        except (json.JSONDecodeError, AttributeError):
            continue
        if not isinstance(whole, dict) or whole.get("workspaces") is not None:
            continue
        named = whole.get("name")
        if not (isinstance(named, str) and named):
            continue
        directory = str(Path(where).parent.as_posix()).lstrip(".")
        if named not in found or len(directory) > len(found[named]):
            found[named] = directory
    return found


def _aliases_in(texts: list[str]) -> dict[str, list[str]]:
    """Each tsconfig path alias against the directories it maps to, relative to the repo.

    A tsconfig may carry comments and trailing commas, which `json.loads` refuses, so the
    aliases are read with an expression over the text. `"@/*": ["./src/*"]` is the shape, and
    the star is dropped from both sides: what matters is which directory a prefix reaches."""
    found: dict[str, list[str]] = {}
    for text in texts:
        for entry in re.finditer(r'"([^"\n]+?)"\s*:\s*\[([^\]]*)\]', text):
            prefix = entry.group(1)
            if "*" not in prefix and not prefix.startswith("@"):
                continue
            targets = [one.group(1) for one in re.finditer(r'"([^"\n]+?)"', entry.group(2))]
            if targets:
                found.setdefault(prefix.replace("*", ""),
                                 [one.replace("*", "").lstrip("./") for one in targets])
    return found


def _resolve(spec: str, importer: str, index: frozenset[str],
             packages: dict[str, str], aliases: dict[str, list[str]]) -> str | None:
    """The file a specifier names, as a path from the repository root, or None. A value.

    Three kinds of specifier, in the order a bundler settles them: a relative path against the
    importing file's own directory, a tsconfig alias, and a workspace package name. A bare
    specifier matching none of those is a dependency from the registry, which is not part of
    this tree and not something a reader would call reached."""
    here = Path(importer).parent
    if spec.startswith("."):
        for candidate in _candidates((here / spec).as_posix()):
            settled = Path(candidate).as_posix()
            # `..` has to be collapsed before a set lookup, because "a/../b" and "b" are the
            # same file and only one of them is in the index.
            settled = Path(*Path(settled).parts).as_posix()
            tidy = _collapse(settled)
            if tidy in index:
                return tidy
        return None
    for prefix, targets in aliases.items():
        if prefix and spec.startswith(prefix):
            tail = spec[len(prefix):]
            for target in targets:
                for candidate in _candidates(_collapse(f"{target}/{tail}")):
                    if candidate in index:
                        return candidate
    for name, directory in packages.items():
        if spec == name or spec.startswith(name + "/"):
            tail = spec[len(name):].lstrip("/")
            roots = [f"{directory}/{tail}" if tail else directory]
            roots += [f"{directory}/src/{tail}" if tail else f"{directory}/src"]
            for root in roots:
                for candidate in _candidates(_collapse(root)):
                    if candidate in index:
                        return candidate
    return None


def _collapse(where: str) -> str:
    """A path with its `.` and `..` parts resolved, without asking the filesystem."""
    parts: list[str] = []
    for part in Path(where).as_posix().split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
            continue
        parts.append(part)
    return "/".join(parts)


def _package_hop(spec: str, importer: str, packages: dict[str, str],
                 package_dirs: frozenset[str]) -> str | None:
    """The workspace package a specifier names, as a directory from the repository root, or
    None. A value.

    A HOP TO A PACKAGE AND NOT TO A FILE, because a package's entry point names its build
    output and the build output is not in a fresh checkout. socketio/socket.io, measured
    2026-11-14: `packages/engine.io/test/engine.io.js` does `require("..")`, that package's
    manifest says `"main": "./build/engine.io.js"` and `"exports"` names the same, and its
    production source is `lib/*.ts`, which the build compiles from. Following the entry point
    reaches a path that does not exist; following the package reaches the source the entry
    point was compiled from, which is what the test exercises.

    The granularity is the package because that is the granularity the evidence has. The C#
    lane's reach is per project for the same reason: a test project references a project, not
    a file, and what it reaches is everything that project ships."""
    if spec in packages:
        return packages[spec]
    named = spec.partition("/")[0]
    if spec.startswith("@"):
        pieces = spec.split("/")
        named = "/".join(pieces[:2])
    if named in packages:
        return packages[named]
    if spec.startswith("."):
        landed = _collapse((Path(importer).parent / spec).as_posix())
        if landed in package_dirs:
            return landed
    return None


def reachable_files(repo: Path, production: list[Path], every: list[Path],
                    sources: dict[str, str], manifests: list[tuple[str, str]],
                    tsconfigs: list[str]) -> frozenset[str] | None:
    """The production files anything in the test tree reaches, directly or transitively.

    The walk starts at every file that is not production: the test modules, their helpers and
    their setup files, because that is what a test run loads. It then follows imports through
    whatever it finds, production or not, so a production module reached only through a test
    helper is still reached.

    `every` AND `sources` MUST SPAN BOTH LANGUAGES, whatever language the row is about. The
    denominator is the production tree of one language, and the tests that exercise it are
    often written in the other: every test file in socketio/socket.io's engine.io,
    engine.io-client and engine.io-parser packages is JavaScript, and their production source
    is TypeScript. Walking only `.ts` and `.tsx` called all 34 of those files unreachable on
    2026-11-14, and reports had arrived for three of those packages, so the rule disagreed with
    a measurement we already had.

    None when the tree holds no test file at all, which is the one case where an unobserved
    file cannot be attributed: with nothing to walk from, every file would come back
    unreachable and the share would publish over a tree nobody tested.

    Everything is handed in: the file lists, the sources, the manifests and the tsconfigs. The
    reach is then a value over them, which is what lets the fixture assert the answer without a
    collector and the calibration compare it against a real row."""
    index = frozenset(path.relative_to(repo).as_posix() for path in every)
    production_set = frozenset(path.relative_to(repo).as_posix() for path in production)
    packages = _packages_in(repo, manifests)
    package_dirs = frozenset(packages.values())
    # Each package's own production files, so a hop to a package reaches what it ships. The
    # nearest enclosing package wins, which is how node resolves a file to a package too.
    ships: dict[str, set[str]] = {one: set() for one in package_dirs}
    for where in production_set:
        holder = max((one for one in package_dirs
                      if one == "" or where.startswith(one + "/")),
                     key=len, default=None)
        if holder is not None:
            ships[holder].add(where)
    aliases = _aliases_in(tsconfigs)
    frontier = [one for one in index if one not in production_set]
    if not frontier:
        return None
    seen = set(frontier)
    hopped: set[str] = set()
    reached: set[str] = set()
    while frontier:
        where = frontier.pop()
        for spec in imports_of(sources.get(where, "")):
            found = _resolve(spec, where, index, packages, aliases)
            if found is not None:
                if found in production_set:
                    reached.add(found)
                if found not in seen:
                    seen.add(found)
                    frontier.append(found)
                continue
            package = _package_hop(spec, where, packages, package_dirs)
            if package is None or package in hopped:
                continue
            hopped.add(package)
            reached |= ships.get(package, set())
            # And on through that package's own source, so a package it depends on is reached
            # too. Its files are production, so they are not frontier material by themselves.
            for one in ships.get(package, set()):
                if one not in seen:
                    seen.add(one)
                    frontier.append(one)
    return frozenset(reached)
