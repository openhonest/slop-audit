"""What the JS harness installs into a project's tree, and where it puts it.

These tests moved out of test_js_trace.py on 2026-11-11 with the code they cover: the jest
sequencer took js_trace past this package's own god-file gate, so the supply machinery became
its own module.

`run` is handed to `supply` rather than reached for, which is what lets these assert the paths
that install NOTHING without a network and without replacing a name inside the package. A
run that must not happen is a run that raises.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from l1_analyzer import js_supply


def _never(command: list[str], _seconds: float) -> subprocess.CompletedProcess[str]:
    """A run that must not happen. Every test below is a path where this harness installs
    nothing, and a fake that quietly returned success would prove the opposite."""
    raise AssertionError(f"nothing should have been installed, and {command} was")


# --- the coverage tool is supplied by the harness, not required of the project -------------

def test_jest_needs_nothing_supplied(tmp_path):
    # jest carries istanbul coverage in the box, so nothing is installed for it and there is
    # nothing to report about not installing it.
    assert js_supply.SUPPLIED["jest"] is None
    assert js_supply.supply(tmp_path, tmp_path, "jest", _never, 60.0) == (None, "")


def test_the_wrapper_tool_is_version_pinned():
    # c8 wraps any command, so it is independent of the project's runner and an instrument
    # whose version moves between repositories is not one instrument.
    assert js_supply._C8_VERSION.count(".") == 2


def test_the_vitest_provider_is_not_pinned():
    # @vitest/coverage-v8 declares one exact vitest version as its peer dependency, so a
    # pinned provider would refuse to load on every project not on that release.
    assert js_supply.SUPPLIED["vitest"] == "@vitest/coverage-v8"
    assert "@" not in js_supply.SUPPLIED["vitest"].removeprefix("@")


def test_a_vitest_project_with_no_vitest_on_disk_says_so_rather_than_nothing(tmp_path):
    # The route was chosen by reading the project's own manifest and vitest is not installed.
    # Reported as a reason, because otherwise the run fails minutes later with a sentence
    # about coverage and the cause is never named.
    put_in, unsupplied = js_supply.supply(tmp_path, tmp_path, "vitest", _never, 60.0)
    assert put_in is None
    assert "vitest is not installed" in unsupplied


def test_the_version_is_decided_from_the_manifest_text():
    # Pure, and the read is its caller's, which is how the rest of this harness is built.
    assert js_supply.version_in('{"name": "vitest", "version": "3.2.7"}') == ("3.2.7", "")


def test_every_unreadable_manifest_names_what_was_wrong_with_it():
    # The reason travels with the absence, the way it does in major_in. An empty string alone
    # would report success for a manifest nobody could read.
    assert js_supply.version_in("not json at all")[1] == \
        "its installed package.json is not valid JSON"
    assert js_supply.version_in('{"name": "vitest"}')[1] == \
        "its installed package.json declares no version"
    assert js_supply.version_in("[]")[1] == \
        "its installed package.json declares no version"
    assert "not written as text" in js_supply.version_in('{"version": 3}')[1]
    assert all(js_supply.version_in(text)[0] == "" for text in
               ("not json", '{"name": "vitest"}', "[]", '{"version": 3}'))


def test_a_scoped_package_is_read_at_its_own_path(tmp_path):
    # A scoped name is a directory inside a directory, and it begins with the same character
    # that separates a name from its version spec.
    package = tmp_path / "node_modules" / "@vitest" / "coverage-v8"
    package.mkdir(parents=True)
    (package / "package.json").write_text('{"version": "3.2.7"}')
    text = js_supply.file_text(package / "package.json")
    assert text is not None and js_supply.version_in(text) == ("3.2.7", "")


def test_a_provider_already_installed_is_left_alone(tmp_path):
    # Installing over it would replace a provider the project chose with one this harness
    # picked, and the version that produced the number would stop being the version named.
    package = tmp_path / "node_modules" / "@vitest" / "coverage-v8"
    package.mkdir(parents=True)
    (package / "package.json").write_text('{"version": "2.0.0"}')
    assert js_supply.supply(tmp_path, tmp_path, "vitest", _never, 60.0) == (None, "")


# --- the installed version, read from the target's own node_modules -----------

def test_installed_major_reads_the_copy_the_suite_will_load(tmp_path):
    package = tmp_path / "node_modules" / "jest"
    package.mkdir(parents=True)
    (package / "package.json").write_text(json.dumps({"version": "29.7.0"}))
    assert js_supply.installed_major(tmp_path, tmp_path, "jest") == (29, "")


def test_a_package_installed_above_the_suite_is_still_the_one_it_loads(tmp_path):
    """node resolves a name by walking up from the importing file, and so does this:
    styled-components' jest is in `packages/styled-components/node_modules` and its row said
    "jest's installed package.json could not be read"."""
    inner = tmp_path / "packages" / "one"
    inner.mkdir(parents=True)
    package = tmp_path / "node_modules" / "jest"
    package.mkdir(parents=True)
    (package / "package.json").write_text(json.dumps({"version": "30.1.0"}))
    assert js_supply.installed_major(tmp_path, inner, "jest") == (30, "")


def test_installed_major_is_unknown_with_a_reason_when_it_cannot_be_read(tmp_path):
    """Unknown is its own answer. A caller's guard read `major is not None and major < 30`,
    so a version nobody could read PROCEEDED to drive a flag that may not exist."""
    major, why = js_supply.installed_major(tmp_path, tmp_path, "jest")
    assert major is None and "could not be read" in why
    package = tmp_path / "node_modules" / "jest"
    package.mkdir(parents=True)
    (package / "package.json").write_text("{not json")
    major, why = js_supply.installed_major(tmp_path, tmp_path, "jest")
    assert major is None and "valid JSON" in why


# --- the tool is installed where npm can install it ----------------------------------------
#
# `npm install --no-save <spec>` in the project itself asks npm to reconcile somebody else's
# dependency tree, and npm will not: a pnpm layout crashes its arborist and a yarn `patch:`
# dependency is a protocol it refuses outright. Both reproduced 2026-11-11.

def test_the_supply_directory_has_a_manifest_of_its_own(tmp_path):
    # The manifest is the whole point: with one, npm installs into this directory; without
    # one, npm walks up looking for a project and finds the audited repository.
    prefix = js_supply._make_supply_dir(tmp_path)
    assert prefix == tmp_path / "node_modules" / js_supply.SUPPLY_DIR
    assert json.loads((prefix / "package.json").read_text())["private"] is True


def test_the_provider_is_linked_from_inside_the_projects_node_modules(tmp_path):
    # Node resolves an imported name by walking up from the importing file's real path, so
    # the link has to live under the project's node_modules for the project's vitest to be on
    # that walk, and point inside this harness's directory for the provider's own
    # dependencies to be. A link to a provider outside the repository raises
    # ERR_MODULE_NOT_FOUND (measured 2026-11-11).
    (tmp_path / "node_modules" / js_supply.SUPPLY_DIR / "node_modules" / "@vitest"
     / "coverage-v8").mkdir(parents=True)
    assert js_supply._link_into(tmp_path / "node_modules", tmp_path,
                                "@vitest/coverage-v8") == ""
    link = tmp_path / "node_modules" / "@vitest" / "coverage-v8"
    assert link.is_symlink() and not os.path.isabs(os.readlink(link))
    assert link.resolve() == (tmp_path / "node_modules" / js_supply.SUPPLY_DIR
                              / "node_modules" / "@vitest" / "coverage-v8").resolve()


def test_a_link_left_by_an_earlier_run_is_replaced(tmp_path):
    (tmp_path / "node_modules" / js_supply.SUPPLY_DIR / "node_modules" / "c8").mkdir(parents=True)
    (tmp_path / "node_modules").mkdir(exist_ok=True)
    (tmp_path / "node_modules" / "c8").symlink_to(tmp_path / "gone")
    assert js_supply._link_into(tmp_path / "node_modules", tmp_path, "c8") == ""
    assert (tmp_path / "node_modules" / "c8").resolve().is_dir()


# --- the jest sequencer --------------------------------------------------------------------
#
# NOTHING ON JEST'S COMMAND LINE SHUFFLES ITS FILE ORDER. Measured 2026-11-11 on jest 26, 27,
# 28, 29 and 30: five single-test files ran in the same order under `--seed=1`, `--seed=2` and
# `--seed=3`, and 26, 27 and 28 exit on `--randomize` with "Unrecognized option". So L1.20
# asked jest five times for the same order, and the panel's two jest rows were scored on it.

def test_the_sequencer_is_written_where_jest_can_load_it(tmp_path):
    where = js_supply.sequencer(tmp_path)
    assert where == (tmp_path / "node_modules" / js_supply.SUPPLY_DIR
                     / "slop-audit-sequencer.cjs")
    assert where.is_file()


def test_the_sequencer_is_commonjs_and_exports_the_four_methods_jest_calls(tmp_path):
    # jest requires the module and calls sort, shard, allFailedTests and cacheResults on what
    # it gets. Written out rather than inherited from @jest/test-sequencer, which would be
    # another package to install and another version to match the project's.
    source = js_supply.sequencer(tmp_path).read_text()
    assert "module.exports" in source
    for method in ("sort(", "shard(", "allFailedTests(", "cacheResults("):
        assert method in source
    assert js_supply.SEED_VARIABLE in source


def test_the_sequencer_reads_its_seed_from_the_environment(tmp_path):
    # `--testSequencer` takes a path and jest passes it no arguments of ours, so the seed has
    # to arrive another way or every run gets the same order and the measurement is void.
    assert "process.env" in js_supply.sequencer(tmp_path).read_text()


_NEEDS_NODE = pytest.mark.skipif(shutil.which("node") is None,
                                 reason="needs a real node to load the real sequencer")


def _order(where, seed: int, count: int) -> list[str]:
    """The order the real sequencer puts `count` test files in, under `seed`, read by running
    the real file under the real node. A fake sequencer here would assert the test author's
    JavaScript rather than the file jest is handed."""
    tests = json.dumps([{"path": f"/t/{number}.test.js"} for number in range(count)])
    done = subprocess.run(
        ["node", "-e", f"const S=require({str(where)!r});"
                       f"console.log(JSON.stringify(new S().sort({tests}).map(t=>t.path)))"],
        capture_output=True, text=True, timeout=60,
        env={**os.environ, js_supply.SEED_VARIABLE: str(seed)})
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@_NEEDS_NODE
def test_the_sequencer_really_reorders_and_keeps_every_file(tmp_path):
    where = js_supply.sequencer(tmp_path)
    first, second = _order(where, 1, 8), _order(where, 2, 8)
    assert sorted(first) == sorted(second)           # a shuffle loses no test file
    assert first != second                           # and two seeds are two orders
    assert first != sorted(first)                    # and neither is the order it was given


@_NEEDS_NODE
def test_one_seed_is_one_order(tmp_path):
    # The seed is what makes a failing run reproducible. Two runs at one seed that disagree
    # would make a determinism score unrepeatable by anyone reading the row.
    where = js_supply.sequencer(tmp_path)
    assert _order(where, 7, 12) == _order(where, 7, 12)


# --- the project's own dependencies, installed from the project's own lockfile --------------
#
# Eleven of the 75 TypeScript repositories reached the harness with nothing installed: the
# panel's driver runs one install at the repository root, and AdGuardHome keeps its JavaScript
# in `client/`, appsmith in `app/client/`, mattermost in `webapp/`. `pnpm install` at a root
# with no manifest creates an empty node_modules and exits 0, so the row then said the
# dependencies were missing while the suite failed for want of its runner.

def _ran(record: list, code: int, said: str):
    """A run that records what it was asked to do and answers with a fixed result. Handed in,
    so these assert which command the lockfile chose without a network."""
    def run(command, _seconds):
        record.append(command)
        return subprocess.CompletedProcess(command, code, said, "")
    return run


@pytest.mark.parametrize("lockfile,expected", [
    # pnpm carries one flag the others do not: pnpm 12 fails the install over a
    # dependency's own build script, and the pre-approval it asks for lives in the
    # project's manifest. See `_PNPM`.
    ("pnpm-lock.yaml", ["pnpm", "install", "--no-frozen-lockfile",
                        "--config.dangerouslyAllowAllBuilds=true"]),
    ("yarn.lock", ["yarn", "install"]),
    ("package-lock.json", ["npm", "ci"]),
    ("npm-shrinkwrap.json", ["npm", "ci"]),
])
def test_the_lockfile_the_project_ships_chooses_the_install(tmp_path, lockfile, expected):
    (tmp_path / lockfile).write_text("")
    (tmp_path / "node_modules" / "vitest").mkdir(parents=True)   # the install's result
    asked: list = []
    put_in, refused = js_supply.install_declared(tmp_path, _ran(asked, 0, ""), 60.0)
    assert asked == [expected]
    assert put_in == " ".join(expected) and refused == ""


def test_a_project_with_no_lockfile_is_installed_by_npm(tmp_path):
    (tmp_path / "node_modules" / "vitest").mkdir(parents=True)
    asked: list = []
    put_in, _refused = js_supply.install_declared(tmp_path, _ran(asked, 0, ""), 60.0)
    assert asked == [js_supply._LAST_RESORT] and put_in.startswith("npm install")


def test_a_lockfile_that_has_drifted_is_followed_by_one_last_resort(tmp_path):
    # `npm ci` refuses a lockfile out of step with the manifest, and the project's own
    # dependencies are still installable.
    (tmp_path / "package-lock.json").write_text("")
    asked: list = []
    put_in, refused = js_supply.install_declared(tmp_path, _ran(asked, 1, "EUSAGE"), 60.0)
    assert asked == [["npm", "ci"], js_supply._LAST_RESORT]
    assert put_in == "" and refused.count("exit 1") == 2 and "EUSAGE" in refused


def test_an_install_that_exits_clean_and_puts_nothing_there_is_not_an_install(tmp_path):
    # `pnpm install` at a root with no manifest exits 0 and creates an empty directory.
    (tmp_path / "pnpm-lock.yaml").write_text("")
    (tmp_path / "node_modules").mkdir()
    put_in, refused = js_supply.install_declared(tmp_path, _ran([], 0, "Done"), 60.0)
    assert put_in == "" and "exit 0" in refused


def test_a_directory_holding_something_is_installed_and_an_empty_one_is_not(tmp_path):
    assert js_supply.installed_anything(tmp_path) is False
    (tmp_path / "node_modules").mkdir()
    assert js_supply.installed_anything(tmp_path) is False
    (tmp_path / "node_modules" / "vitest").mkdir()
    assert js_supply.installed_anything(tmp_path) is True


def test_the_provider_is_resolved_against_the_directory_the_suite_runs_in(tmp_path):
    """AdGuardHome's whole JavaScript project is `client/`, and its row read "vitest is not
    installed" with 695 packages in `client/node_modules`, vitest among them. The version
    that decides which provider to install is the vitest a run THERE would load."""
    inner = tmp_path / "client"
    vitest = inner / "node_modules" / "vitest"
    vitest.mkdir(parents=True)
    (vitest / "package.json").write_text(json.dumps({"version": "5.1.0"}))
    assert js_supply.installed_at(tmp_path, inner, "vitest") == inner / "node_modules"
    assert js_supply.installed_at(tmp_path, tmp_path, "vitest") is None
    # And the provider goes INSIDE the node_modules that holds that vitest, because a
    # supplied package resolves its own imports from where it was installed and the
    # provider's own import is `vitest`. Installed at the repository root and linked into
    # `client/`, it raises "Cannot find package 'vitest' imported from
    # <repo>/node_modules/.slop-audit-coverage/..." - measured 2026-11-12, and it is what
    # AdGuardHome's row reported as no coverage at all beside five clean shuffled runs.
    (js_supply.supply_dir(inner) / "node_modules" / "@vitest"
     / "coverage-v8").mkdir(parents=True)
    (js_supply.supply_dir(inner) / "node_modules" / "@vitest" / "coverage-v8"
     / "package.json").write_text('{"version": "5.1.0"}')
    spec, unsupplied = js_supply.supply(tmp_path, inner, "vitest", _never, 60.0)
    assert unsupplied == "" and spec == "@vitest/coverage-v8@5.1.0"
    link = inner / "node_modules" / "@vitest" / "coverage-v8"
    assert link.is_symlink()
    # The link's real path stays under the suite's own node_modules, so walking up from it
    # reaches the vitest that will load it.
    assert link.resolve().is_relative_to(inner / "node_modules")


def test_a_root_install_does_not_answer_for_a_package_that_declares_its_own(tmp_path):
    """abhigyanpatwari/GitNexus carries three manifests: the root's, which the driver
    installed with `npm ci`, and `gitnexus/` and `gitnexus-web/`, which declare vitest and
    are not workspaces of it. A root node_modules therefore existed, the old question
    answered "installed", no install ran where the suites are, and the row read "vitest is
    not installed in gitnexus/node_modules or any node_modules above it" about a project
    that declares it."""
    (tmp_path / "node_modules" / "typescript").mkdir(parents=True)
    (tmp_path / "node_modules" / "typescript" / "package.json").write_text('{"version": "5"}')
    inner = tmp_path / "gitnexus"
    inner.mkdir()
    refusal = js_supply.uninstalled(tmp_path, [inner], ["vitest"],
                                    ["gitnexus/package.json"])
    assert "holds the runner it needs" in refusal
    assert "gitnexus/package.json" in refusal
    # And once its own vitest is there, nothing is owed.
    (inner / "node_modules" / "vitest").mkdir(parents=True)
    (inner / "node_modules" / "vitest" / "package.json").write_text('{"version": "2.0.0"}')
    assert js_supply.uninstalled(tmp_path, [inner], ["vitest"],
                                 ["gitnexus/package.json"]) == ""


def test_a_runner_that_is_not_a_program_is_asked_the_weaker_question(tmp_path):
    """node's own runner is a flag on the node binary, and a target with no runner is
    measured by wrapping whatever command it declares. Neither has a program to resolve, so
    for those the only question available is whether anything is installed at all."""
    (tmp_path / "node_modules" / "tsx").mkdir(parents=True)
    (tmp_path / "node_modules" / "tsx" / "package.json").write_text('{"version": "4"}')
    for runner in (None, "node --test"):
        assert js_supply.uninstalled(tmp_path, [tmp_path], [runner],
                                     ["the root package.json"]) == ""


def test_the_runner_list_is_required_and_matched_to_the_directories(tmp_path):
    """A caller that forgot the runners would be back to asking the weaker question and
    would get the same silence, so the two lists are zipped strictly."""
    import pytest as _pytest
    with _pytest.raises(ValueError):
        js_supply.uninstalled(tmp_path, [tmp_path, tmp_path / "a"], ["vitest"],
                              ["one", "two"])


def test_the_place_it_looked_is_a_path_a_reader_can_open(tmp_path):
    """remotion-dev/remotion's row read "vitest is not installed in convert/node_modules"
    about `packages/convert`, and that repository has no `convert` at its root. The message
    printed a basename, so it named a directory that does not exist and cost a diagnosis on
    2026-11-12. Relative to the checkout, because an absolute path names a temporary folder
    that will not exist by the time the row is read."""
    inner = tmp_path / "packages" / "convert"
    inner.mkdir(parents=True)
    assert js_supply.where_it_looked(tmp_path, inner) == "packages/convert/node_modules"
    assert js_supply.where_it_looked(tmp_path, tmp_path) == "./node_modules"
    # A directory outside the checkout has no path relative to it, and the absolute one is
    # then the only honest name for it.
    assert js_supply.where_it_looked(tmp_path, Path("/elsewhere")) == "/elsewhere/node_modules"


# --- a manager may offer more than one install, and pnpm does ------------------------------
#
# pnpm 10 and later refuse the pair of build-script settings: the flag this harness passes
# answers a prompt for a project that declared nothing, and a project that declared its own
# policy gets "ERR_PNPM_CONFIG_CONFLICT_BUILT_DEPENDENCIES Cannot have both
# neverBuiltDependencies and onlyBuiltDependencies". chatboxai/chatbox names 11 packages one
# by one in pnpm-workspace.yaml and marktext/marktext names five; both pin pnpm, so no other
# manager can install them, and both rows read installed: false.

def test_a_pnpm_project_that_declared_its_own_build_policy_gets_the_plain_install(tmp_path):
    (tmp_path / "pnpm-lock.yaml").write_text("")
    asked: list = []

    def run(command, _seconds):
        asked.append(command)
        if "--config.dangerouslyAllowAllBuilds=true" in command:
            return subprocess.CompletedProcess(
                command, 1, "ERR_PNPM_CONFIG_CONFLICT_BUILT_DEPENDENCIES", "")
        (tmp_path / "node_modules" / "vitest").mkdir(parents=True, exist_ok=True)
        return subprocess.CompletedProcess(command, 0, "", "")

    put_in, refused = js_supply.install_declared(tmp_path, run, 60.0)
    assert asked == [["pnpm", "install", "--no-frozen-lockfile",
                      "--config.dangerouslyAllowAllBuilds=true"],
                     ["pnpm", "install", "--no-frozen-lockfile"]]
    assert put_in == "pnpm install --no-frozen-lockfile" and refused == ""


def test_the_manager_a_project_names_beats_the_lockfile_beside_it_and_keeps_both_attempts(tmp_path):
    """zod ships a pnpm-lock.yaml and names nub, and pnpm refuses that project outright. The
    named manager wins; a named pnpm still carries its two attempts."""
    (tmp_path / "pnpm-lock.yaml").write_text("")
    (tmp_path / "package.json").write_text(json.dumps({"packageManager": "pnpm@12.0.0"}))
    asked: list = []
    put_in, _refused = js_supply.install_declared(tmp_path, _ran(asked, 1, "no"), 60.0)
    # The two pnpm attempts, deduplicated against the lockfile's identical pair, then npm.
    assert asked == [["pnpm", "install", "--no-frozen-lockfile",
                      "--config.dangerouslyAllowAllBuilds=true"],
                     ["pnpm", "install", "--no-frozen-lockfile"],
                     js_supply._LAST_RESORT]
    assert put_in == ""


# --- the project's own build, where its suite cannot run without one -----------------------
#
# vitejs/vite's root suite died with ERR_MODULE_NOT_FOUND on the `dist` of its own
# `packages/vite`, and the row read "coverage produced no data" about a suite its CI runs
# every hour (2026-11-13).

def test_the_build_script_the_project_declares_is_the_one_that_runs(tmp_path):
    (tmp_path / "package.json").write_text(json.dumps(
        {"packageManager": "pnpm@12.0.0", "scripts": {"build": "tsc -b"}}))
    asked: list = []
    built, refused = js_supply.build_declared(tmp_path, _ran(asked, 0, ""), 60.0)
    assert asked == [["pnpm", "run", "build"]]
    assert built == "pnpm run build" and refused == ""


def test_a_project_declaring_no_build_script_is_not_built(tmp_path):
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"test": "vitest"}}))
    built, refused = js_supply.build_declared(tmp_path, _never, 60.0)
    assert built == "" and refused == "the project declares no build script here"


def test_a_tree_with_no_manifest_at_all_declares_no_build(tmp_path):
    built, refused = js_supply.build_declared(tmp_path, _never, 60.0)
    assert built == "" and "no build script" in refused


def test_a_build_that_failed_is_reported_with_what_it_printed(tmp_path):
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"build": "tsc -b"}}))
    (tmp_path / "yarn.lock").write_text("")
    built, refused = js_supply.build_declared(
        tmp_path, _ran([], 2, "error TS2304: Cannot find name 'x'"), 60.0)
    assert built == "" and "exit 2" in refused and "TS2304" in refused


def test_a_build_that_timed_out_says_so_rather_than_naming_an_exit(tmp_path):
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"build": "tsc -b"}}))
    built, refused = js_supply.build_declared(tmp_path, _ran([], 124, ""), 60.0)
    assert built == "" and "timed out" in refused


@pytest.mark.parametrize("lockfile,expected", [
    ("pnpm-lock.yaml", ["pnpm", "run", "build"]),
    ("yarn.lock", ["yarn", "run", "build"]),
    ("bun.lockb", ["bun", "run", "build"]),
    ("package-lock.json", ["npm", "run", "build"]),
])
def test_the_lockfile_chooses_who_runs_the_build_when_nothing_names_a_manager(
        tmp_path, lockfile, expected):
    """A yarn project with no node_modules has nothing on PATH for `npm run` to find, so the
    manager matters here as much as it does for the install."""
    (tmp_path / lockfile).write_text("")
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"build": "x"}}))
    asked: list = []
    js_supply.build_declared(tmp_path, _ran(asked, 0, ""), 60.0)
    assert asked == [expected]


# --- the order a file-ordered runner is handed its specs in --------------------------------
#
# playwright and mocha have no shuffle flag and run the spec files they are handed in the
# order they are handed them, which is documented for both. So the seed decides the argument
# list. Everything that decides it is pure, because the one thing this route must be able to
# prove is that five seeds really produced more than one order: a shuffle nobody can assert
# is how five identical runs get published as a determinism score.

def test_the_same_seed_always_gives_the_same_order():
    files = tuple(f"{letter}.spec.ts" for letter in "abcdefgh")
    assert js_supply.shuffled(files, 7) == js_supply.shuffled(files, 7)


def test_a_shuffle_keeps_every_file_and_invents_none():
    files = tuple(f"{letter}.spec.ts" for letter in "abcdefgh")
    assert sorted(js_supply.shuffled(files, 3)) == sorted(files)


def test_five_seeds_over_eight_files_do_not_all_agree():
    """The condition this route ships under. Eight files have 40,320 orders, so five seeds
    landing on one of them is not something to leave to chance, and the runtime refuses when
    they do rather than publishing a count over a single order."""
    files = tuple(f"{letter}.spec.ts" for letter in "abcdefgh")
    orders = [js_supply.shuffled(files, seed) for seed in range(1, 6)]
    assert js_supply.distinct_orders(orders) >= 2


def test_one_file_has_one_order_however_many_seeds_ask():
    orders = [js_supply.shuffled(("only.spec.ts",), seed) for seed in range(1, 6)]
    assert js_supply.distinct_orders(orders) == 1


def test_no_order_at_all_is_one_order_and_not_two():
    assert js_supply.distinct_orders([(), ()]) == 1


# --- what a mocha command line names ------------------------------------------------------

def test_the_spec_arguments_a_mocha_command_names_are_read_and_its_flag_values_are_not():
    """socket.io's own line. `spec`, `200` and `10000` are values of --reporter, --slow and
    --timeout, and reading them as spec files would hand mocha three files that do not
    exist."""
    command = ("nyc mocha --import=tsx --reporter spec --slow 200 --bail "
               "--timeout 10000 test/index.ts")
    assert js_supply.spec_arguments(command, "mocha") == ("test/index.ts",)


def test_a_spec_flag_names_a_spec_however_it_is_spelled():
    assert js_supply.spec_arguments("mocha --spec test/**/*.spec.js", "mocha") == (
        "test/**/*.spec.js",)
    assert js_supply.spec_arguments("mocha --spec=test/a.js", "mocha") == ("test/a.js",)


def test_a_command_that_does_not_name_the_runner_names_no_spec():
    assert js_supply.spec_arguments("jest --config x", "mocha") == ()


def test_a_pattern_naming_one_real_file_resolves_to_that_file(tmp_path):
    (tmp_path / "test").mkdir()
    (tmp_path / "test" / "index.ts").write_text("")
    assert js_supply.files_matching(tmp_path, ("test/index.ts",)) == ("test/index.ts",)


def test_a_glob_resolves_to_every_file_it_matches(tmp_path):
    (tmp_path / "test").mkdir()
    for name in ("a.spec.js", "b.spec.js", "c.spec.js"):
        (tmp_path / "test" / name).write_text("")
    assert js_supply.files_matching(tmp_path, ("test/*.spec.js",)) == (
        "test/a.spec.js", "test/b.spec.js", "test/c.spec.js")


def test_a_single_entry_file_is_refused_with_the_wall_it_hit(tmp_path):
    """socketio/socket.io, every one of its twelve packages. There is no file order to vary,
    and the order inside that file is the project's own import order."""
    (tmp_path / "test").mkdir()
    (tmp_path / "test" / "index.ts").write_text("")
    files, refused = js_supply.mocha_specs(tmp_path, "nyc mocha --import=tsx test/index.ts")
    assert files == ()
    assert "exposes no order this harness can vary" in refused
    assert "1 spec file" in refused and "import order" in refused


def test_two_entry_files_give_mocha_an_order_to_vary(tmp_path):
    (tmp_path / "test").mkdir()
    (tmp_path / "test" / "a.js").write_text("")
    (tmp_path / "test" / "b.js").write_text("")
    files, refused = js_supply.mocha_specs(tmp_path, "mocha test/a.js test/b.js")
    assert files == ("test/a.js", "test/b.js") and refused == ""


def test_a_project_with_no_test_command_names_no_spec_to_order(tmp_path):
    files, refused = js_supply.mocha_specs(tmp_path, None)
    assert files == () and refused.startswith("declares no test command")


# --- where a jest project's own config puts its root --------------------------------------
#
# Asked of jest rather than parsed: a jest config is `jest.config.js|cjs|mjs|ts`,
# `jest.config.json` or a `jest` key in package.json, and apache/echarts writes
# `rootDir: __dirname` in a `.cjs` file. `--showConfig` is jest's own answer, and jest 26.6.3
# returns `{"configs": [{"rootDir": ...}], "globalConfig": {...}, "version": ...}` (measured
# on bigvps 2026-11-14).

_SHOWN = json.dumps({
    "configs": [{"rootDir": "/repo/test/ut", "coverageProvider": None}],
    "globalConfig": {"rootDir": "/repo/test/ut"},
    "version": "26.6.3",
})


def test_the_root_is_read_from_jests_own_answer_and_carries_the_projects_flags():
    asked: list = []

    def run(command, _seconds):
        asked.append(command)
        return subprocess.CompletedProcess(command, 0, _SHOWN, "")

    root, refused = js_supply.jest_root(["--config", "test/ut/jest.config.cjs"], run, 60.0)
    assert asked == [["npx", "--no-install", "jest", "--showConfig",
                      "--config", "test/ut/jest.config.cjs"]]
    assert root == "/repo/test/ut" and refused == ""


def test_a_config_that_will_not_load_is_a_refusal_carrying_what_it_printed():
    root, refused = js_supply.jest_root(
        [], _ran([], 1, "Error: Could not resolve a module for a custom reporter"), 60.0)
    assert root == "" and "exit 1" in refused and "custom reporter" in refused


def test_a_question_that_timed_out_says_so_rather_than_naming_an_exit():
    root, refused = js_supply.jest_root([], _ran([], 124, ""), 60.0)
    assert root == "" and "timed out" in refused


def test_an_answer_that_is_not_json_names_no_root():
    root, refused = js_supply.jest_root([], _ran([], 0, "Usage: jest [options]"), 60.0)
    assert root == "" and "did not return json" in refused


def test_an_answer_with_no_config_names_no_root():
    root, refused = js_supply.jest_root(
        [], _ran([], 0, json.dumps({"configs": [], "version": "29.7.0"})), 60.0)
    assert root == "" and "named no rootDir" in refused


def test_our_scope_names_every_extension_this_harness_enumerates():
    """Wide on purpose and not the scope: `js_decisions.intersect` matches what comes back
    against our own enumeration, so these only have to stop jest reporting on the handful its
    own collectCoverageFrom names."""
    assert "**/*.ts" in js_supply.JEST_SCOPE and "**/*.tsx" in js_supply.JEST_SCOPE
    assert "**/*.js" in js_supply.JEST_SCOPE
