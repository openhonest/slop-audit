"""Whether a test would notice if the function behind each published number stopped working.

A number nothing pins can walk back to an old value with a green suite. That is not a worry,
it happened: on 2026-11-14 restoring one function, `promiscuous._takes_unbounded`, moved
apache/echarts' `L1.18p.unbounded_class_pct` from 52.6 to 45.6 while all thirty-four tests of
the two modules passed. Every test asked what the reader did and none asked whether the caller
still consulted it. This asks that question for every number, once, instead of by hand.

HOW IT WORKS. For each row below: copy the package, break the named function so it returns a
different value of the same type, run the tests that could notice, and compare against the same
tests run unbroken. A test that fails only when the function is broken is a test that pins the
number.

THE THREE VERDICTS, AND WHY THERE ARE THREE. `pinned` means at least one test that passed
unbroken failed on an assertion when broken. `unpinned` means none did. `could not tell` means
the broken run crashed, errored, or failed without an assertion, so the catch might have been
a traceback rather than a value. Reporting `pinned` for a traceback would hide exactly what
this file exists to find, one level up, so a doubtful run says so.

THE BASELINE IS NOT OPTIONAL. The suite has twenty-four failures of its own, and a test already
failing would make every row look pinned. So each subset is run unbroken first and only tests
that passed then can pin anything.

WHAT IT DOES NOT CLAIM. A test can fail on an assertion about a refusal rather than about a
number, and nothing here can tell those apart, so a `pinned` verdict means a test noticed, not
that a test checked the value. The failing test names are printed for that reason.

WHAT IT CANNOT FIND, MEASURED RATHER THAN SUPPOSED. It breaks a whole function, so it finds a
function no assertion checks at all. It does not find a narrower hole inside a function whose
common path is covered, and the regression that commissioned it was exactly that. Three
mutations were tried against the tree as it stood before `test_an_inline_object_parameter_puts
_its_class_beyond_exhaustive_testing` existed, on 2026-11-15. Breaking `_takes_unbounded`
outright: caught, by four languages' tests. Breaking it for TypeScript alone: caught, by
`test_his_order_example_reads_the_same_in_every_language[typescript]`, which asserts the Order
example whose parameter is a plain `string`. Reverting the function to its previous self, which
is what actually happened: caught by nothing, with thirty-four tests green and the number moving
from 52.6 to 45.6, because the revert left the common path right and changed only inline object
types. So a reader must not read `pinned` here as "this number is safe". It means no test is
blind to the function entirely.

WHERE THE LIST OF NUMBERS COMES FROM. `panel.Panel`, which already declares the thirty-one keys
the tool publishes. This file adds one column to that list and never a second copy of it:
`test_the_table_covers_every_published_number` fails the moment a key is published with neither
a row nor a line in the ratchet.
"""

import ast
import pathlib
import shutil
import subprocess
import time
import xml.etree.ElementTree as ElementTree
from typing import NamedTuple, TypedDict

import pytest
from l1_analyzer.panel import Panel

PACKAGE = pathlib.Path(__file__).resolve().parents[1]
MINE = pathlib.Path(__file__).name

PINNED = "pinned"
UNPINNED = "unpinned"
# THE MUTATION NEVER RAN, so the subset never reaches this function and no assertion could have
# noticed. The repair is a fixture that exercises it, which is a different job from writing an
# assertion, so it cannot share a verdict with `unpinned`. The Python lane found the case that
# proves it: its switch reader came back byte-identical on three trees under three versions of
# the rule, because all three trees hold zero `match` statements between them.
UNCOVERED = "uncovered"
# The mutation ran and stopped the program rather than moving a number, so whatever failed may
# have caught a traceback. Narrow on purpose: reporting `pinned` for a traceback would hide
# exactly what this file exists to find.
CANNOT_TELL = "could not tell"


class Unreachable(NamedTuple):
    """A reading this test cannot mutate, and why."""

    reading: str
    where: str
    why: str


# WHAT THIS TEST CANNOT REACH, named in its own output rather than left out of it. A reader who
# sees every number checked and no mention of these will believe the panel is covered.
OUT_OF_REACH: tuple[Unreachable, ...] = (
    Unreachable(
        "whether the install was verified",
        "run_panel.what_this_row_still_owes",
        "it lives outside `l1_analyzer`, so a test over the package cannot mutate it. It gates "
        "every other number on the row: a coverage share means nothing when the install never "
        "happened, and nothing pins the reading that says whether it did."),
    Unreachable(
        "whether the suite executed",
        "run_panel.what_this_row_still_owes",
        "the same function and the same gap. Both readings are rules about what a row means "
        "rather than machinery for running one, so they would sit inside the package with the "
        "tests, and this line is here until somebody moves them."),
)


class Row(TypedDict):
    """One published number and one function it depends on.

    THE UNIT IS THE PAIR AND NOT THE NUMBER. `L1.18p` depends on two functions, and on
    2026-11-14 breaking one of them was caught while breaking the other was not. A verdict per
    number would have called it pinned on the strength of the half that was covered.

    `broken` is the value the function returns once it is broken, written as a Python
    expression. It has no default, and choosing it is the row author's work: a value the
    function's own type allows, different from the real answer, so the analyzer keeps running
    and the number moves rather than the program stopping. A break that stops the program
    yields `could not tell`, which is a worse answer than a break that moves the number.

    `also` names tests this row adds to the ones found automatically. It can only add.
    """

    number: str                    # a key `panel.Panel` declares
    lang: str                      # the language whose column the number appears in
    module: str                    # importable name, e.g. "l1_analyzer.promiscuous"
    function: str                  # the function to break, declared exactly once in it
    broken: str                    # a Python expression the broken function returns
    also: tuple[str, ...]          # extra test paths, relative to the package


ROWS: tuple[Row, ...] = (
    {"number": "L1.18p", "lang": "typescript", "module": "l1_analyzer.promiscuous",
     "function": "_takes_unbounded", "broken": "False", "also": ()},
    {"number": "L1.18p", "lang": "typescript", "module": "l1_analyzer.mutable_state",
     "function": "_declared_type_node", "broken": "None", "also": ()},
)

# THE RATCHET. Every key `Panel` declares that no row covers yet, against who owes it. It may
# shrink and never grow, and a key published with neither a row nor a line here fails
# `test_the_table_covers_every_published_number` at once. Written the same way as
# `test_every_published_measure_has_a_row_in_the_spec.py`, which referees the same list
# against the spec, because a second shape for one job is how the two drift apart.
_OWED = "no lane has yet named the function this number depends on"
NOT_MAPPED: dict[str, str] = {
    key: _OWED for key in (
        "L1.1", "L1.2", "L1.3", "L1.4", "L1.5", "L1.6", "L1.7", "L1.8", "L1.9", "L1.10",
        "L1.11", "L1.12", "L1.13", "L1.14", "L1.15", "L1.16", "L1.17", "L1.18", "L1.18b",
        "L1.19", "L1.20", "absolute_paths", "coverage_proofs", "honest_code",
        "interleaving_robustness", "lang", "path_cover", "proofs", "race", "shipped",
        "thread_surface",
    )
}


class Reading(NamedTuple):
    """What one row's two runs came to."""

    row: Row
    verdict: str
    caught_by: tuple[str, ...]     # tests that passed unbroken and failed broken
    doubt: str                     # why the verdict is `could not tell`, else empty
    seconds: float


def _rewritten(source: str, function: str, broken: str, marker: pathlib.Path) -> str:
    """One module's source with one function's body replaced by a return of `broken`.

    The body also touches `marker`, so the run can be asked whether the broken function was
    reached at all. Asking the number whether it moved cannot tell a function nothing calls
    from a function nothing checks, and those two take different repairs: a fixture and an
    assertion.

    DELIBERATELY PRIVATE AND DELIBERATELY NOT SHARED. Forty-five files in this package import
    `ast` and several walk the package inline, because `ts_nodes` owns tree-sitter access to
    audited source and nothing owns `ast` access to our own. A general walker here would be the
    forty-sixth reach for it dressed as a fix. This finds one named function in one module and
    rewrites it, which is this file's own work and nobody else's.

    Refuses unless the name is declared exactly once, because a module declaring it twice would
    have one of them rewritten and the other left, and the row would be measuring neither."""
    tree = ast.parse(source)
    found = [node for node in ast.walk(tree)
             if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
             and node.name == function]
    if len(found) != 1:
        raise ValueError(f"{function} is declared {len(found)} times here, and a break needs "
                         "exactly one")
    said = ast.parse(
        "def _():\n"
        "    import pathlib as _pathlib\n"
        f"    _pathlib.Path({str(marker)!r}).touch()\n"
        f"    return {broken}\n")
    found[0].body = said.body[0].body
    # `unparse` drops every comment in the module. That costs nothing in a copy that exists to
    # be thrown away, and it keeps the rewrite on the parse tree rather than in the text.
    return ast.unparse(ast.fix_missing_locations(tree))


def _tests_that_could_notice(row: Row) -> tuple[str, ...]:
    """The tests to run for one row, derived from what each test file names rather than listed.

    A file counts when it imports or mentions the module's own name, or when it carries the
    number's key as a string. A row may add to this and may not take away, so a thin row cannot
    manufacture an unpinned verdict by looking at too little.

    This file is left out of its own subsets, for the obvious reason."""
    tail = row["module"].rsplit(".", 1)[-1]
    found: set[str] = set()
    for path in sorted((PACKAGE / "tests").glob("test_*.py")):
        if path.name == MINE:
            continue
        try:
            tree = ast.parse(path.read_text())
        except SyntaxError:
            continue
        named: set[str] = set()
        said: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                said.add(node.value)
            elif isinstance(node, ast.Name):
                named.add(node.id)
            elif isinstance(node, ast.Attribute):
                named.add(node.attr)
            elif isinstance(node, ast.alias):
                named.add(node.name.rsplit(".", 1)[-1])
                if node.asname:
                    named.add(node.asname)
        if tail in named or row["number"] in said:
            found.add(f"tests/{path.name}")
    return tuple(sorted(found | set(row["also"])))


def _outcomes(report: pathlib.Path) -> tuple[dict[str, str], str]:
    """Each test's outcome from pytest's own JUnit report, and why it could not be read.

    THE REPORT IS ASKED FOR IN A FORM THAT HAS STRUCTURE. `WHEN-A-PATTERN-IS-ALLOWED.md` at the
    repository root states the rule: take the structure the producer offers, pass a flag to make
    it offer one where it does not, and match a pattern only where neither exists. pytest offers
    `--junit-xml`, which carries the exception type on each failure, and reading its console
    lines instead would be guessing at `AssertionError` from prose."""
    if not report.exists():
        return {}, "pytest wrote no report, so the run did not get as far as running"
    try:
        root = ElementTree.parse(report).getroot()
    except ElementTree.ParseError as broken:
        return {}, f"pytest's report could not be parsed: {broken}"
    outcomes: dict[str, str] = {}
    for case in root.iter("testcase"):
        name = f"{case.get('classname', '')}::{case.get('name', '')}"
        kinds = {child.tag: child.get("message") or "" for child in case}
        if "error" in kinds:
            outcomes[name] = f"error:{kinds['error']}"
        elif "failure" in kinds:
            outcomes[name] = f"failure:{kinds['failure']}"
        elif "skipped" in kinds:
            outcomes[name] = "skipped"
        else:
            outcomes[name] = "passed"
    return outcomes, ""


def _a_value_disagreed(message: str) -> bool:
    """Whether a failure was an assertion about a value rather than the program stopping.

    A PATTERN, AND ONLY AFTER ASKING FOR STRUCTURE TWICE. `WHEN-A-PATTERN-IS-ALLOWED.md` allows
    one where the producer offers no structure and no flag makes it offer one, and both were
    checked on 2026-11-15: pytest's JUnit report carries no `type` attribute on a failure under
    either `junit_family=xunit1` or `xunit2`, only a `message`. That message is `assert x == y`
    for a bare assertion, `AssertionError: why` for an assertion carrying one, and
    `TypeError: ...` or another class name for anything that stopped the program. So the first
    word decides, and the verdict falls back to `could not tell` whenever it is not an
    assertion, which is the safe direction."""
    said = message.strip()
    return said.startswith("assert ") or said.startswith("AssertionError")


def _run(where: pathlib.Path, subset: tuple[str, ...],
         report: pathlib.Path) -> tuple[dict[str, str], str]:
    """One pytest run inside the copy, as its own process with its own environment."""
    done = subprocess.run(
        [str(where / ".venv" / "bin" / "pytest"), *subset, "-q", "-p", "no:randomly",
         "--junit-xml", str(report), "-o", "junit_family=xunit2",
         "-o", "cache_dir=" + str(report.parent / "cache")],
        cwd=where, capture_output=True, text=True, timeout=3600, check=False)
    outcomes, doubt = _outcomes(report)
    if not outcomes and not doubt:
        doubt = f"pytest collected nothing (exit {done.returncode})"
    return outcomes, doubt


def _read(where: pathlib.Path, row: Row, before: dict[str, str],
          reports: pathlib.Path) -> Reading:
    """One row: break the function, run the subset, and compare against the unbroken run."""
    started = time.monotonic()
    module = where / pathlib.Path(*row["module"].split(".")).with_suffix(".py")
    marker = reports / f"ran.{row['number']}.{row['function']}"
    marker.unlink(missing_ok=True)
    kept = module.read_text()
    try:
        module.write_text(_rewritten(kept, row["function"], row["broken"], marker))
        after, doubt = _run(where, _tests_that_could_notice(row),
                            reports / f"{row['number']}.{row['function']}.xml")
    finally:
        module.write_text(kept)
    spent = time.monotonic() - started
    if doubt:
        return Reading(row, CANNOT_TELL, (), doubt, spent)
    if not marker.exists():
        return Reading(row, UNCOVERED, (),
                       "the broken function was never called, so no assertion in this subset "
                       "could have noticed it. The repair is a fixture that reaches it, not an "
                       "assertion.", spent)
    # Only a test that passed unbroken can pin anything. The suite carries failures of its own,
    # and counting one of those as a catch would call every row pinned.
    moved = {name: outcome for name, outcome in after.items()
             if before.get(name) == "passed" and outcome != "passed"}
    caught = tuple(sorted(name for name, outcome in moved.items()
                          if outcome.startswith("failure:")
                          and _a_value_disagreed(outcome[len("failure:"):])))
    if caught:
        return Reading(row, PINNED, caught, "", spent)
    if moved:
        return Reading(row, CANNOT_TELL, tuple(sorted(moved)),
                       "the broken run stopped these tests without an assertion, so the catch "
                       f"may be a traceback rather than a value: {sorted(moved.values())}",
                       spent)
    return Reading(row, UNPINNED, (), "", spent)


@pytest.fixture(scope="module")
def copy(tmp_path_factory) -> pathlib.Path:
    """A separate checkout of this package with its own environment.

    `/mnt/bigdisk/worklists/HOW-TO-COMPARE.md` holds the method and the reason it is not
    optional: four lanes read the shared tree and `run_panel` hashes every analyzer module into
    the digest it stamps on each row, so a module broken under that tree puts a reader on
    somebody else's row. `.venv` is excluded because carrying it across makes `uv` treat the
    copy as the same project and reinstall over the original, which is how one attempt at this
    ended up running the code it meant to compare against."""
    for tool in ("rsync", "uv"):
        if shutil.which(tool) is None:
            pytest.skip(f"{tool} is not on PATH, and the copy cannot be made without it")
    where = tmp_path_factory.mktemp("pinned") / "l1_analyzer"
    subprocess.run(["rsync", "-a", "--exclude", ".venv", "--exclude", "__pycache__",
                    "--exclude", ".pytest_cache", f"{PACKAGE}/", f"{where}/"],
                   check=True, capture_output=True, timeout=600)
    subprocess.run(["uv", "sync", "--all-extras", "--all-groups"],
                   cwd=where, check=True, capture_output=True, timeout=1800)
    return where


def test_what_this_test_cannot_reach_is_named_rather_than_left_out():
    """The two row gates live outside the package, so no mutation here can touch them, and a
    reader who is not told that will read a clean run as a clean panel."""
    assert OUT_OF_REACH, "an empty list here would claim the test reaches everything"
    for one in OUT_OF_REACH:
        assert one.reading and one.where and one.why
        assert not one.where.startswith("l1_analyzer."), (
            f"{one.where} is inside the package, so a row can mutate it instead of excusing it")


def test_the_table_covers_every_published_number():
    """Every key the panel publishes has a row or a line in the ratchet, and nothing else does.

    Equality rather than containment, so a key that gains a row has to leave the ratchet and a
    key that is published fresh fails here on the day it appears."""
    published = frozenset(Panel.__annotations__)
    mapped = frozenset(row["number"] for row in ROWS)
    assert mapped <= published, f"these rows name nothing the panel publishes: {mapped - published}"
    assert frozenset(NOT_MAPPED) == published - mapped, (
        "the ratchet has to name exactly the published keys no row covers. "
        f"missing from it: {sorted(published - mapped - frozenset(NOT_MAPPED))}; "
        f"stale in it: {sorted(frozenset(NOT_MAPPED) - (published - mapped))}")


def test_every_row_names_one_function_and_a_value_of_its_own_type():
    """The table read before anything is run, because a row that cannot be applied would come
    back as `could not tell` and read as a limit of the method rather than a typo."""
    for row in ROWS:
        module = PACKAGE / pathlib.Path(*row["module"].split(".")).with_suffix(".py")
        assert module.exists(), f"{row['module']} is not a file in this package"
        _rewritten(module.read_text(), row["function"], row["broken"],
                   pathlib.Path("/dev/null"))
        assert _tests_that_could_notice(row), (
            f"no test names {row['module']} or {row['number']}, so this row could only ever "
            "report unpinned")


def test_no_published_number_rests_on_a_function_no_test_would_miss(copy, record_property):
    """The measurement. One reading per row, and the suite fails when any row is unpinned."""
    reports = copy.parent / "reports"
    reports.mkdir(exist_ok=True)
    seen: dict[tuple[str, ...], dict[str, str]] = {}
    readings: list[Reading] = []
    for row in ROWS:
        subset = _tests_that_could_notice(row)
        if subset not in seen:
            before, doubt = _run(copy, subset, reports / f"unbroken.{len(seen)}.xml")
            assert not doubt, f"the unbroken run of {subset} could not be read: {doubt}"
            seen[subset] = before
        readings.append(_read(copy, row, seen[subset], reports))

    for one in readings:
        record_property(f"{one.row['number']}:{one.row['function']}", one.verdict)
    said = _said(readings)
    (reports / "summary.txt").write_text(said)
    print(said)                       # visible with -s, and on failure without it
    unpinned = [one for one in readings if one.verdict == UNPINNED]
    assert not unpinned, (
        f"{len(unpinned)} published number(s) rest on a function no test would miss.\n"
        + said
        + "\nFor each unpinned row above, the number named is free to change value with the "
          "suite still green. Write one test that asserts the number for a case the function "
          "decides, run it against the broken function, and keep it only if it fails.")


def _said(readings: list[Reading]) -> str:
    """The whole reading, including what was not reached and what could not be mutated.

    EVERY VERDICT IS COUNTED AND THE GAPS ARE NAMED. A summary that reports only the numbers it
    managed to check reads as a clean bill for the ones it did not, which is the shape of the
    defect this file exists to find."""
    counts = {name: sum(1 for one in readings if one.verdict == name)
              for name in (PINNED, UNPINNED, UNCOVERED, CANNOT_TELL)}
    rows = "\n".join(
        f"  {one.verdict:<14} {one.row['number']:<10} {one.row['lang']:<11} "
        f"{one.row['module']}.{one.row['function']}  [{one.seconds:.1f}s]"
        + ("".join(f"\n      caught by {name}" for name in one.caught_by) if one.caught_by
           else "")
        + (f"\n      {one.doubt}" if one.doubt else "")
        for one in readings)
    out_of_reach = "\n".join(
        f"  out of reach   {one.reading}\n      {one.where}: {one.why}"
        for one in OUT_OF_REACH)
    return (
        f"{counts[PINNED]} pinned, {counts[UNPINNED]} unpinned, {counts[UNCOVERED]} uncovered, "
        f"{counts[CANNOT_TELL]} could not tell, {len(OUT_OF_REACH)} out of reach, "
        f"{len(NOT_MAPPED)} published keys not yet mapped to a function.\n"
        + rows + "\n" + out_of_reach + "\n")
