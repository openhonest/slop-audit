"""L1.19's denominator for JS and TS, over a real tree with the answers counted by hand.

THE TREE HOLDS THE THREE CASES THE RULE TURNS ON, and nothing else:

  src/reached.ts    two decision points, and a test imports it
  src/unreached.ts  three decision points, and nothing in the tree imports it
  src/missing.ts    one decision point, a test imports it, and the report omits it

So the denominator is six points over three files, the reach is {reached, missing}, and the two
outcomes are both reachable from here: with `missing.ts` absent from the report the row refuses,
because a module a test reaches and our collector did not report is our failure; with it present
the row publishes, and `unreached.ts`'s three points count against the project because nothing
was ever put in a position to exercise them.

The trace is a hand-written istanbul report, which is the shape c8, vitest's v8 provider and
jest's istanbul output all write, and `trace_of_texts` is pure so it can be asserted on text.
That the real collectors do write it is proved separately, by running one.
"""

import json
from pathlib import Path

from l1_analyzer import js_decisions

_REACHED = """\
export function classify(n: number): string {
  if (n < 0) { return "neg"; }
  if (n === 0) { return "zero"; }
  return "pos";
}
"""

_UNREACHED = """\
export function pick(k: string): number {
  if (k === "a") { return 1; }
  if (k === "b") { return 2; }
  if (k === "c") { return 3; }
  return 0;
}
"""

_MISSING = """\
export function near(n: number): boolean {
  if (n > 10) { return true; }
  return false;
}
"""

_TEST = """\
import test from "node:test";
import assert from "node:assert";
import { classify } from "../src/reached";
import { near } from "../src/missing";

test("it classifies", () => {
  assert.strictEqual(classify(3), "pos");
  assert.strictEqual(near(1), false);
});
"""


def _tree(root: Path) -> None:
    (root / "src").mkdir(parents=True)
    (root / "test").mkdir(parents=True)
    (root / "package.json").write_text(json.dumps(
        {"name": "l19-fixture", "private": True, "version": "1.0.0", "type": "module",
         "scripts": {"test": "node --test"}}))
    (root / "src" / "reached.ts").write_text(_REACHED)
    (root / "src" / "unreached.ts").write_text(_UNREACHED)
    (root / "src" / "missing.ts").write_text(_MISSING)
    (root / "test" / "a.test.ts").write_text(_TEST)


def _lists(root: Path):
    from l1_analyzer.scope import PRODUCTION, WHOLE_REPO, _read_source_bytes

    from l1_analyzer.lang_cfg import LANG_CFG
    extensions = LANG_CFG["typescript"]["extensions"]
    production = [path for path, _src in _read_source_bytes(root, extensions,
                                                            scope=PRODUCTION)[0]]
    every = [path for path, src in _read_source_bytes(root, extensions, scope=WHOLE_REPO)[0]]
    sources = {path.relative_to(root).as_posix(): path.read_text() for path in every}
    manifests = [(one.relative_to(root).as_posix(), one.read_text())
                 for one in root.rglob("package.json")]
    return production, every, sources, manifests


def _istanbul(root: Path, files: dict[str, dict[int, tuple[int, int]]]) -> str:
    """An istanbul report naming `files`, each line given statement hits and covered arms."""
    whole = {}
    for where, lines in files.items():
        statements = {}
        branches = {}
        hits = {}
        arms = {}
        for place, (line, (ran, covered)) in enumerate(sorted(lines.items())):
            statements[str(place)] = {"start": {"line": line, "column": 2},
                                      "end": {"line": line, "column": 30}}
            hits[str(place)] = ran
            branches[str(place)] = {"type": "if", "line": line,
                                    "loc": {"start": {"line": line, "column": 2},
                                            "end": {"line": line, "column": 30}},
                                    "locations": [{}, {}]}
            arms[str(place)] = [covered, 0] if covered else [0, 0]
        whole[str(root / where)] = {"path": str(root / where), "statementMap": statements,
                                    "fnMap": {}, "branchMap": branches, "s": hits, "b": arms}
    return json.dumps(whole)


# --- the denominator ----------------------------------------------------------------------

def test_the_denominator_is_our_own_enumeration_over_the_production_tree(tmp_path):
    """Six points over three files, counted by hand: two ifs, three ifs, one if. The test file
    is not production and contributes none of them."""
    _tree(tmp_path)
    points = js_decisions.enumerate_points(tmp_path, "typescript")
    assert points.total == 6
    assert sorted(points.by_file) == ["src/missing.ts", "src/reached.ts", "src/unreached.ts"]
    assert sum(points.by_file["src/reached.ts"].values()) == 2
    assert sum(points.by_file["src/unreached.ts"].values()) == 3
    assert sum(points.by_file["src/missing.ts"].values()) == 1


def test_the_denominator_equals_the_count_the_row_publishes(tmp_path):
    """The two numbers come from one walk, so a reader comparing the share's denominator with
    the row's own "N finite decision points enumerated" cannot find them disagreeing."""
    from l1_analyzer import indicators

    _tree(tmp_path)
    located, _read, _skipped = indicators.decision_points_located(tmp_path, "typescript")
    assert js_decisions.enumerate_points(tmp_path, "typescript").total == len(located)


# --- which modules the test tree reaches --------------------------------------------------

def test_a_relative_import_from_a_test_reaches_the_module_it_names(tmp_path):
    """The defect the Python lane shipped and corrected: its first graph skipped relative
    imports and called 19 files unreachable that httpie's suite plainly runs. In this corpus a
    test importing `../src/reached` is the ordinary case, not the exception."""
    _tree(tmp_path)
    production, every, sources, manifests = _lists(tmp_path)
    reach = js_decisions.reachable_files(tmp_path, production, every, sources, manifests, [])
    assert reach == frozenset({"src/reached.ts", "src/missing.ts"})


def test_a_specifier_written_with_a_js_extension_reaches_the_typescript_file(tmp_path):
    """TypeScript's own advice is to import `./x.js` and ship `./x.ts`, so a reader that only
    tried the extension as written would call every such module unreachable."""
    _tree(tmp_path)
    (tmp_path / "test" / "a.test.ts").write_text(
        _TEST.replace("../src/reached", "../src/reached.js"))
    production, every, sources, manifests = _lists(tmp_path)
    reach = js_decisions.reachable_files(tmp_path, production, every, sources, manifests, [])
    assert "src/reached.ts" in reach


def test_a_tsconfig_alias_is_followed(tmp_path):
    _tree(tmp_path)
    (tmp_path / "test" / "a.test.ts").write_text(
        _TEST.replace("../src/reached", "@/reached"))
    production, every, sources, manifests = _lists(tmp_path)
    reach = js_decisions.reachable_files(
        tmp_path, production, every, sources, manifests,
        ['{ "compilerOptions": { "paths": { "@/*": ["./src/*"] } } }'])
    assert "src/reached.ts" in reach


def test_a_module_reached_only_through_a_test_helper_is_still_reached(tmp_path):
    """The walk follows imports through whatever it finds, production or not."""
    _tree(tmp_path)
    (tmp_path / "test" / "helper.ts").write_text('export * from "../src/unreached";\n')
    (tmp_path / "test" / "a.test.ts").write_text(_TEST + 'import "./helper";\n')
    production, every, sources, manifests = _lists(tmp_path)
    reach = js_decisions.reachable_files(tmp_path, production, every, sources, manifests, [])
    assert "src/unreached.ts" in reach


def test_a_mocked_module_is_a_module_the_test_reaches(tmp_path):
    _tree(tmp_path)
    (tmp_path / "test" / "a.test.ts").write_text(
        'import { vi } from "vitest";\nvi.mock("../src/unreached");\n')
    production, every, sources, manifests = _lists(tmp_path)
    reach = js_decisions.reachable_files(tmp_path, production, every, sources, manifests, [])
    assert "src/unreached.ts" in reach


def test_a_tree_with_no_test_file_cannot_say_what_is_out_of_reach(tmp_path):
    """None rather than an empty set. With nothing to walk from, every file would come back
    unreachable and the share would publish over a tree nobody tested."""
    _tree(tmp_path)
    (tmp_path / "test" / "a.test.ts").unlink()
    production, every, sources, manifests = _lists(tmp_path)
    assert js_decisions.reachable_files(tmp_path, production, every, sources,
                                        manifests, []) is None


def test_a_dependency_from_the_registry_is_not_part_of_this_tree(tmp_path):
    _tree(tmp_path)
    production, every, sources, manifests = _lists(tmp_path)
    assert js_decisions._resolve("lodash", "test/a.test.ts", frozenset(sources), {}, {}) is None


# --- who an unobserved point counts against -----------------------------------------------

def test_a_module_a_test_reaches_that_no_report_mentions_refuses(tmp_path):
    """Our failure and not the project's: a transform the collector could not instrument, a
    build that did not run here, a report that never arrived."""
    _tree(tmp_path)
    points = js_decisions.enumerate_points(tmp_path, "typescript")
    production, every, sources, manifests = _lists(tmp_path)
    reach = js_decisions.reachable_files(tmp_path, production, every, sources, manifests, [])
    trace = js_decisions.trace_of_texts(
        [_istanbul(tmp_path, {"src/reached.ts": {2: (1, 2), 3: (0, 0)}})],
        tmp_path, frozenset(points.by_file))
    share = js_decisions.intersect(points, trace, reach)
    assert share.ours_unobserved == ("src/missing.ts",)
    assert js_decisions.publishable(share) is False


def test_a_module_nothing_reaches_counts_unexercised_and_the_row_publishes(tmp_path):
    """The finding L1.19 is best placed to make: code the repository ships that no test can
    reach. It stays in the denominator and it is not a reason to refuse."""
    _tree(tmp_path)
    points = js_decisions.enumerate_points(tmp_path, "typescript")
    production, every, sources, manifests = _lists(tmp_path)
    reach = js_decisions.reachable_files(tmp_path, production, every, sources, manifests, [])
    trace = js_decisions.trace_of_texts(
        [_istanbul(tmp_path, {"src/reached.ts": {2: (1, 2), 3: (0, 0)},
                              "src/missing.ts": {2: (1, 1)}})],
        tmp_path, frozenset(points.by_file))
    share = js_decisions.intersect(points, trace, reach)
    assert js_decisions.publishable(share) is True
    # Hand-counted: reached.ts line 2 ran, line 3 did not; missing.ts line 2 ran. Two of six.
    assert share.exercised == 2
    assert share.total == 6
    assert share.unexercised_out_of_reach == 3
    assert js_decisions.share_of_the_tree(share) == 33.3
    # Two of the three production files were reported on.
    assert share.observed_files == 2 and share.enumerated_files == 3
    assert js_decisions.observed_share(share) == 66.7


def test_a_line_holding_two_points_is_not_both_exercised_by_one_arm(tmp_path):
    """`x ? a : b ? c : d` is two conditionals on one line, and one covered arm is evidence for
    one of them. The smaller of the points on the line and the arms covered is taken."""
    _tree(tmp_path)
    (tmp_path / "src" / "reached.ts").write_text(
        "export const pick = (n: number) => n > 1 ? 1 : n > 0 ? 2 : 3;\n")
    points = js_decisions.enumerate_points(tmp_path, "typescript")
    assert sum(points.by_file["src/reached.ts"].values()) == 2
    trace = js_decisions.trace_of_texts(
        [_istanbul(tmp_path, {"src/reached.ts": {1: (1, 1)}})],
        tmp_path, frozenset(points.by_file))
    share = js_decisions.intersect(points, trace, frozenset({"src/reached.ts"}))
    assert share.exercised == 1


def test_a_report_naming_a_file_relative_to_its_package_still_matches(tmp_path):
    """A report produced in a package directory names its files from there. The reading that
    lands on a file we enumerated wins, and nothing else can be correct."""
    _tree(tmp_path)
    points = js_decisions.enumerate_points(tmp_path, "typescript")
    trace = js_decisions.trace_of_texts(
        [json.dumps({"src/reached.ts": {
            "path": "src/reached.ts",
            "statementMap": {"0": {"start": {"line": 2, "column": 2},
                                   "end": {"line": 2, "column": 9}}},
            "s": {"0": 4}, "branchMap": {}, "b": {}, "fnMap": {}}})],
        tmp_path, frozenset(points.by_file))
    assert "src/reached.ts" in trace


def test_a_report_nobody_can_parse_contributes_no_trace(tmp_path):
    _tree(tmp_path)
    points = js_decisions.enumerate_points(tmp_path, "typescript")
    assert js_decisions.trace_of_texts(["not json at all"], tmp_path,
                                       frozenset(points.by_file)) == {}


# --- the two defects the calibration against socketio/socket.io found ----------------------
#
# Calibrated at a shallow clone of socketio/socket.io on 2026-11-14. That row's reports covered
# 15 files across five of its twelve packages, so every one of those files is a file a test
# demonstrably reached. The first version of this rule called all of them unreachable, and the
# two reasons are below. With both fixed it calls every point-holding file in all seven of the
# packages whose reports arrived reachable - 15 of 15, 13 of 13, 6 of 6, 8 of 8, 5 of 5, 3 of 3
# and 3 of 3 - and the only files it puts out of reach are seven under `examples/`, holding 22
# points, which are the angular and express sample applications no test imports. Found by
# following imports and not by reading a directory name.

def _both_language_lists(root: Path):
    from l1_analyzer.lang_cfg import LANG_CFG
    from l1_analyzer.scope import PRODUCTION, WHOLE_REPO, _read_source_bytes

    both = tuple(dict.fromkeys(LANG_CFG["typescript"]["extensions"]
                               + LANG_CFG["javascript"]["extensions"]))
    production = [path for path, _src in _read_source_bytes(
        root, LANG_CFG["typescript"]["extensions"], scope=PRODUCTION)[0]]
    every = [path for path, _src in _read_source_bytes(root, both, scope=WHOLE_REPO)[0]]
    sources = {path.relative_to(root).as_posix(): path.read_text() for path in every}
    manifests = [(one.relative_to(root).as_posix(), one.read_text())
                 for one in root.rglob("package.json")]
    return production, every, sources, manifests


def test_a_javascript_test_reaches_a_typescript_module(tmp_path):
    """Every test file in socket.io's engine.io, engine.io-client and engine.io-parser packages
    is JavaScript and their production source is TypeScript. Walking only the row's own
    language called all 34 of those files unreachable."""
    _tree(tmp_path)
    (tmp_path / "test" / "a.test.ts").unlink()
    (tmp_path / "test" / "a.test.js").write_text(
        'const { classify } = require("../src/reached");\n'
        'const { near } = require("../src/missing");\n')
    production, every, sources, manifests = _both_language_lists(tmp_path)
    reach = js_decisions.reachable_files(tmp_path, production, every, sources, manifests, [])
    assert reach == frozenset({"src/reached.ts", "src/missing.ts"})


def test_an_import_of_a_package_reaches_the_source_its_build_was_compiled_from(tmp_path):
    """socket.io's `packages/engine.io/test/engine.io.js` does `require("..")`, that package's
    manifest says `"main": "./build/engine.io.js"`, and `build/` is not in a fresh checkout.
    Following the entry point reaches nothing; following the package reaches `lib/*.ts`, which
    is the source the entry point was compiled from and what the test exercises."""
    (tmp_path / "packages" / "one" / "lib").mkdir(parents=True)
    (tmp_path / "packages" / "one" / "test").mkdir(parents=True)
    (tmp_path / "package.json").write_text(json.dumps({"name": "root", "private": True}))
    (tmp_path / "packages" / "one" / "package.json").write_text(json.dumps(
        {"name": "one", "main": "./build/one.js", "version": "1.0.0"}))
    (tmp_path / "packages" / "one" / "lib" / "one.ts").write_text(_REACHED)
    (tmp_path / "packages" / "one" / "test" / "one.js").write_text('require("..");\n')
    production, every, sources, manifests = _both_language_lists(tmp_path)
    reach = js_decisions.reachable_files(tmp_path, production, every, sources, manifests, [])
    assert reach == frozenset({"packages/one/lib/one.ts"})


def test_a_package_named_by_a_sibling_package_is_reached_too(tmp_path):
    """`require("engine.io-client/package.json")` from engine.io's own tests. A subpath of a
    workspace package still names that package."""
    for name in ("one", "two"):
        (tmp_path / "packages" / name / "lib").mkdir(parents=True)
        (tmp_path / "packages" / name / "package.json").write_text(json.dumps(
            {"name": name, "main": f"./build/{name}.js", "version": "1.0.0"}))
        (tmp_path / "packages" / name / "lib" / f"{name}.ts").write_text(_REACHED)
    (tmp_path / "package.json").write_text(json.dumps({"name": "root", "private": True}))
    (tmp_path / "packages" / "one" / "test").mkdir()
    (tmp_path / "packages" / "one" / "test" / "one.js").write_text(
        'require("..");\nrequire("two/package.json");\n')
    production, every, sources, manifests = _both_language_lists(tmp_path)
    reach = js_decisions.reachable_files(tmp_path, production, every, sources, manifests, [])
    assert reach == frozenset({"packages/one/lib/one.ts", "packages/two/lib/two.ts"})


def test_a_workspace_root_does_not_claim_the_name_of_one_of_its_packages(tmp_path):
    """The third defect the calibration found. socketio/socket.io's root manifest is
    `"private": true` with a `workspaces` list AND the name `socket.io`, which is also the name
    of `packages/socket.io`. Read naively that name resolved to the repository root, so a test
    importing `socket.io` hopped to the root, and a hop to the root carries every production
    file not inside some other package: it swept in five example applications and called them
    reachable."""
    (tmp_path / "packages" / "one" / "lib").mkdir(parents=True)
    (tmp_path / "packages" / "one" / "test").mkdir(parents=True)
    (tmp_path / "loose").mkdir()
    (tmp_path / "package.json").write_text(json.dumps(
        {"name": "one", "private": True, "workspaces": ["packages/*"]}))
    (tmp_path / "packages" / "one" / "package.json").write_text(json.dumps(
        {"name": "one", "main": "./build/one.js", "version": "1.0.0"}))
    (tmp_path / "packages" / "one" / "lib" / "one.ts").write_text(_REACHED)
    (tmp_path / "loose" / "sample.ts").write_text(_UNREACHED)
    (tmp_path / "packages" / "one" / "test" / "one.js").write_text('require("one");\n')
    production, every, sources, manifests = _both_language_lists(tmp_path)
    reach = js_decisions.reachable_files(tmp_path, production, every, sources, manifests, [])
    # The package's own source, and not the loose file that belongs to no package.
    assert reach == frozenset({"packages/one/lib/one.ts"})


def test_the_deeper_directory_wins_a_name_two_manifests_declare(tmp_path):
    (tmp_path / "packages" / "two").mkdir(parents=True)
    (tmp_path / "package.json").write_text(json.dumps({"name": "two", "version": "1.0.0"}))
    (tmp_path / "packages" / "two" / "package.json").write_text(json.dumps(
        {"name": "two", "version": "1.0.0"}))
    packages = js_decisions._packages_in(
        tmp_path, [("package.json", (tmp_path / "package.json").read_text()),
                   ("packages/two/package.json",
                    (tmp_path / "packages" / "two" / "package.json").read_text())])
    assert packages["two"] == "packages/two"
