"""What this harness installs into a JavaScript project's tree, so a suite can be measured.

A project is measured as it ships, which means this harness brings its own instruments: c8
for the projects it wraps, vitest's own v8 provider for the projects vitest runs, and a test
sequencer for jest, whose file order nothing on its command line will shuffle. None of it is
asked of the project's maintainers and none of it is written into the project's own files:
every piece goes into one directory inside the project's `node_modules`, which every scanner
in this package already excludes, and every result names what was supplied.

What it ALSO installs, since 2026-11-11, is the project's own dependencies, from the lockfile
the project ships for exactly that purpose, when the suite's own directory has none. Eleven
of the 75 TypeScript repositories in the Paper A panel reached the harness with nothing
installed and twelve more rows said their dependencies were missing, because the panel's
driver runs one install at the repository root and AdGuardHome keeps its JavaScript in
`client/`, appsmith in `app/client/` and mattermost in `webapp/`. Nothing is added to what
the project declares and the row names the command that ran.

Split out of `js_trace` on 2026-11-11, when the jest sequencer made that file too long to
pass this package's own god-file gate. The seam is the one the code already had: `js_trace`
decides WHAT to measure and reads WHAT A RUN WROTE, and everything about putting a tool where
the project's own runner can find it was already a block of its own in that file.

`run` is handed in rather than reached for. This module has no opinion about which node runs
npm or what PATH it gets - that is `js_trace`'s and `node_version`'s - and a module that
reached for them would be a second place where the version a project pins is decided.
"""

from __future__ import annotations

import json
import os
import random
import shlex
import subprocess
from collections.abc import Callable
from pathlib import Path

from l1_analyzer import disclosure
from l1_analyzer.boundary import boundary

# One untrusted command, run however the caller runs them, for however long it allows.
Run = Callable[[list[str], float], subprocess.CompletedProcess[str]]

# The coverage tool each route needs, supplied by this harness rather than required of the
# project. Until 2026-11-07 every route ran `npx --no-install`, and a project without the tool
# was refused with "needs c8 for coverage (npm i -D c8)", which is advice to the project's
# maintainers and not a measurement. The registered definition asks for branch-level tracing
# and says nothing about who installs it.
#
# c8 is version-pinned, because it wraps any command and an instrument whose version moves
# between repositories is not one instrument.
_C8_VERSION = "12.0.0"

# vitest's provider CANNOT be pinned, and that is a fact about vitest rather than a choice
# here. @vitest/coverage-v8 declares its peer dependency as one exact vitest version, so a
# pinned provider would refuse to load on every project not on that release. The provider
# therefore tracks whatever vitest the project installed, and the details line names the
# version that produced each number.
_VITEST_PROVIDER = "@vitest/coverage-v8"

# jest needs nothing supplied for coverage: it carries istanbul in the box.
SUPPLIED: dict[str, str | None] = {"vitest": _VITEST_PROVIDER, "jest": None}

# Where the tool this harness supplies is installed: a package of this harness's own, with
# a manifest of its own, inside the project's node_modules.
#
# NPM CANNOT INSTALL INTO SOMEBODY ELSE'S TREE, which is why the directory exists. Until
# 2026-11-11 the tool went in with `npm install --no-save <spec>` in the repository itself,
# which asks npm to reconcile the whole project. It will not: in a pnpm project its arborist
# dies on the symlinked layout ("Cannot read properties of null (reading 'edgesOut')"), and
# in a yarn project it rejects the manifest outright, because `patch:mitt@npm%3A3.0.1` is a
# protocol npm never heard of (EUNSUPPORTEDPROTOCOL). Reproduced 2026-11-11 on
# reactive-resume and lossless-cut: four panel rows read "npx canceled due to missing
# packages" and four more "Cannot find dependency '@vitest/coverage-v8'". Under `--prefix`
# with our own manifest npm never opens the project's.
SUPPLY_DIR = ".slop-audit-coverage"
_SUPPLY_MANIFEST = '{"name": "slop-audit-coverage", "private": true, "version": "1.0.0"}'


@boundary
def file_text(path: Path) -> str | None:
    """One file's text, or nothing when it cannot be read.

    Named for what it does, not for the first thing it read: installed manifests, which is
    how a version is known, and coverage reports, which is how a run's numbers are. The
    absence of either is its caller's decision, and a second function with this body could
    only disagree with this one. It lives in this module because both readers - this one and
    `js_trace` - can import it here without either importing the other."""
    try:
        return path.read_text()
    except OSError:
        return None


def supply_dir(beside: Path) -> Path:
    """Where this harness's own packages live: inside `beside`'s node_modules, which every
    scanner here excludes, so nothing supplied is measured as the project's code.

    `beside` IS NOT ALWAYS THE REPOSITORY ROOT, and the argument was named `repo` while it
    decided where a package's own dependencies would be resolved from. A package installed
    here has its real path here, and Node resolves a name by walking up from a real path, so
    whatever lies above this directory is what the supplied package can import. c8 is called
    by its own path and imports nothing of the project's, so it goes at the root; vitest's
    coverage provider imports `vitest` itself, so it has to go inside the node_modules that
    holds the vitest which will load it.

    Measured 2026-11-12 on a two-line tree: a provider under `<repo>/node_modules`, linked
    into `client/node_modules`, raises "Cannot find package 'vitest' imported from
    <repo>/node_modules/.slop-audit-coverage/..."; the same provider under
    `client/node_modules` loads. That is AdguardTeam/AdGuardHome's row, which reported five
    clean shuffled vitest runs and no coverage at all."""
    return beside / "node_modules" / SUPPLY_DIR


def c8_program(repo: Path) -> Path:
    """The c8 this harness installed, by path: the same program in every repository."""
    return supply_dir(repo) / "node_modules" / ".bin" / "c8"


def version_in(text: str) -> tuple[str, str]:
    """The version an installed package.json declares, and why it is unknown.

    Pure, and the read is its caller's, which is how the rest of this harness is built: a
    decider that touches nothing can be exercised on text alone, and the declared reader
    beside it can be exercised on a file.

    The reason travels with the absence, the way it does in `major_in`. Returning an empty
    string alone would report success for a manifest nobody could read, and the caller would
    then install nothing and the run would fail several minutes later with a sentence about
    coverage rather than about the manifest."""
    try:
        version = json.loads(text)["version"]
    except json.JSONDecodeError:
        return "", "its installed package.json is not valid JSON"
    except (KeyError, TypeError):
        return "", "its installed package.json declares no version"
    if not isinstance(version, str):
        return "", f"its installed version {version!r} is not written as text"
    return version, ""


# WHICH PART OF A VERSION A GATE TURNS ON, keyed rather than written twice. jest's
# `--randomize` arrived at a major and playwright's `--shuffle` at a minor, because
# playwright's whole history is one major version, and two functions reading one manifest for
# two numbers is the shape L1.21.1 names: the clause flagged `installed_minor` and
# `installed_major` as one job done twice.
_VERSION_PART = {"major": 0, "minor": 1}


def part_in(text: str, package: str, part: str) -> tuple[int | None, str]:
    """The named part of the version an installed package.json declares, and why it is
    unknown.

    Every reason names the package and what was wrong with it, because a caller's guard once
    read `if major is not None and major < 30` and a version nobody could read PROCEEDED to
    the measurement.

    `part` is subscripted on the table, not looked up with a fallback: a caller asking for a
    part nobody wrote a rule for is a mistake to raise rather than a None to interpret."""
    place = _VERSION_PART[part]
    try:
        version = json.loads(text)["version"]
    except json.JSONDecodeError:
        return None, f"{package}'s installed package.json is not valid JSON"
    except KeyError:
        return None, f"{package}'s installed package.json declares no version"
    pieces = str(version).lstrip("^~=v").split(".")
    try:
        return int(pieces[place]), ""
    except (ValueError, IndexError):
        return None, (f"{package}'s installed version {version!r} has no readable {part} "
                      "number")


def major_in(text: str, package: str) -> tuple[int | None, str]:
    """The major version an installed package.json declares. See `part_in`."""
    return part_in(text, package, "major")


def installed_part(repo: Path, directory: Path, package: str,
                   part: str) -> tuple[int | None, str]:
    """The installed major or minor version of a package, as a run in `directory` would
    resolve it, and why it is unknown.

    Directory-insensitive: it reads the copy the suite will load, searching the directory's
    own node_modules first and then its ancestors', which is the order node resolves names
    in. The repository root alone was the question until 2026-11-11, and styled-components'
    jest is in `packages/styled-components/node_modules`: its row said "jest's installed
    package.json could not be read" about a jest that was installed.

    The reason travels with the absence, because a caller guarding on
    `if major is not None and major < 30` lets a version nobody could read PROCEED to the
    measurement. Unknown has to be its own answer, or an assumption is measured as a fact."""
    for programs in bin_paths(repo, directory):
        text = file_text(programs.parent / package / "package.json")
        if text is not None:
            return part_in(text, package, part)
    return None, (f"{package}'s installed package.json could not be read in "
                  f"{where_it_looked(repo, directory)} or any node_modules above it")


def installed_major(repo: Path, directory: Path, package: str) -> tuple[int | None, str]:
    """The installed major version of a package. See `installed_part`."""
    return installed_part(repo, directory, package, "major")


@boundary
def _make_supply_dir(beside: Path) -> Path | None:
    """This harness's own package directory with its own manifest, or nothing. See
    `supply_dir` for why the directory it goes beside is the caller's choice."""
    prefix = supply_dir(beside)
    try:
        prefix.mkdir(parents=True, exist_ok=True)
        (prefix / "package.json").write_text(_SUPPLY_MANIFEST)
    except OSError:
        return None
    return prefix


def where_it_looked(repo: Path, directory: Path) -> str:
    """The node_modules a run in `directory` would search, named by a path a reader can open.

    A BASENAME IS NOT A PLACE. These messages printed `directory.name`, so
    remotion-dev/remotion's row read "vitest is not installed in convert/node_modules" about
    `packages/convert`, and the repository has no `convert` at its root. I spent a diagnosis
    on 2026-11-12 looking for a directory that does not exist, and a reader of the published
    row would have spent the same. The path is relative to the checkout, because an absolute
    one names a temporary folder that will not exist when the row is read."""
    try:
        inside = directory.relative_to(repo).as_posix()
    # honest-code-allow: L1.21.8 - a directory outside the checkout has no path relative to it, and the absolute path is then the only honest name for it
    except ValueError:
        return f"{directory}/node_modules"
    return f"{inside or '.'}/node_modules"


@boundary
def installed_at(repo: Path, directory: Path, package: str) -> Path | None:
    """The node_modules a run in `directory` would load `package` from, or nothing when none
    of them holds it.

    The directory, not the package: the caller wants to know WHERE, so it can read the
    version beside it and put a link in the same place. node resolves a name by walking up
    from the importing file, and so does this."""
    for programs in bin_paths(repo, directory):
        if (programs.parent / package / "package.json").exists():
            return programs.parent
    return None


@boundary
def _link_into(modules: Path, beside: Path, package: str) -> str:
    """Point the project's node_modules at the package this harness installed, and say what
    stopped it.

    vitest imports its coverage provider by name, and Node resolves a name by walking up
    from the importing file's real path. So the provider must be reachable under the
    project's node_modules, or the project's vitest is not on that walk, and its real path
    must stay inside this harness's directory, or its own dependencies are not. A relative
    symlink is both. Measured 2026-11-11: from outside the repository it raises
    ERR_MODULE_NOT_FOUND; from inside, it measures the suite.

    `modules` is the node_modules that holds the vitest which will import it, which is not
    always the repository root: AdGuardHome's whole JavaScript project is `client/`. And
    `beside` is the directory the provider was installed under, which has to be that same
    one: see `supply_dir`."""
    link = modules / package
    try:
        link.parent.mkdir(parents=True, exist_ok=True)
        link.unlink(missing_ok=True)
        link.symlink_to(os.path.relpath(supply_dir(beside) / "node_modules" / package,
                                        link.parent))
    except OSError as refused:
        return f"{package} could not be linked into node_modules: {refused}"
    return ""


def supply(repo: Path, directory: Path, runner: str | None, run: Run,
           timeout_seconds: float) -> tuple[str | None, str]:
    """What this harness installed for this route, and why it installed nothing. Both empty
    when the route needs nothing. A reason here is fatal to the route rather than a note
    beside the number: until 2026-11-11 the run proceeded without the tool and spent the
    whole timeout reaching the runner's complaint about a missing dependency.

    `directory` is where the suite will run, and the vitest whose version decides the
    provider is the one a run THERE would load. The repository root was the only place this
    looked until 2026-11-11, and AdGuardHome's row read "vitest is not installed" with 695
    packages in `client/node_modules`, vitest among them."""
    # The bare name and the version spec are kept apart on purpose. A scoped package starts
    # with @, so splitting its spec on @ to recover the name yields an empty string, and the
    # check for "is it already installed" would then look up the wrong package and install
    # over a provider that was already there.
    # ruff asks for `SUPPLIED.get(runner, "c8")` here and the type checker refuses it: the
    # runner is `str | None` and the table's keys are `str`, which the membership test narrows
    # and `get` does not. An implicit default is also the input side of a silent failure, and
    # this one would read a missing key and a key mapped to None as the same answer.
    package = SUPPLIED[runner] if runner in SUPPLIED else "c8"  # noqa: SIM401
    if package is None:
        return None, ""
    modules = repo / "node_modules"
    if package == _VITEST_PROVIDER:
        if installed_at(repo, directory, package) is not None:
            return None, ""
        holds_vitest = installed_at(repo, directory, "vitest")
        if holds_vitest is None:
            # The route was chosen by reading the project's own manifest, and vitest is not
            # installed anywhere a run in this directory would find it. The run is about to
            # fail for that, which is the reason to report.
            return None, ("vitest is not installed in "
                          f"{where_it_looked(repo, directory)} or any node_modules above "
                          "it, so its provider's version is unknown")
        modules = holds_vitest
        declared = file_text(holds_vitest / "vitest" / "package.json")
        if declared is None:
            return None, "vitest's installed package.json could not be read"
        version, unknown = version_in(declared)
        if unknown:
            return None, f"vitest's version could not be read: {unknown}"
        spec = f"{package}@{version}"
    else:
        spec = f"{package}@{_C8_VERSION}"
    # Beside the vitest that will import the provider, and at the root for c8. The whole
    # argument is in `supply_dir`: a supplied package resolves its own imports from where it
    # was installed, and the provider's own import is `vitest`.
    beside = modules.parent if package == _VITEST_PROVIDER else repo
    prefix = _make_supply_dir(beside)
    if prefix is None:
        return None, f"{SUPPLY_DIR} could not be created under the project's node_modules"
    # Installed once per repository, not once per package: a monorepo is several targets
    # asking for the same tool, and a second install spends the budget to reach a file that
    # is already on disk.
    if file_text(prefix / "node_modules" / package / "package.json") is None:
        unsupplied = _install(repo, prefix, package, spec, run, timeout_seconds)
        if unsupplied:
            return None, unsupplied
    # Only the provider is linked. c8 is a program this harness calls by its own path, so
    # nothing in the project ever has to resolve it, and a link would be a name nobody reads.
    if package != _VITEST_PROVIDER:
        return spec, ""
    unlinked = _link_into(modules, beside, package)
    return (None, unlinked) if unlinked else (spec, "")


def _install(repo: Path, prefix: Path, package: str, spec: str, run: Run,
             timeout_seconds: float) -> str:
    """Install one package into this harness's own directory, and say why it is not there.

    `--prefix` with our own manifest keeps npm out of the project's tree, and
    `--legacy-peer-deps` keeps it out of the package's own peer graph: npm 10.9.9 crashes in
    its peer-set loader on @vitest/coverage-v8 in an empty directory (2026-11-11)."""
    put = run(["npm", "install", f"--prefix={prefix}", "--no-audit", "--no-fund",
               "--legacy-peer-deps", spec], timeout_seconds)
    if put.returncode != 0:
        said = disclosure.tail(put.stdout, put.stderr) or "it printed nothing"
        return f"installing {spec} failed: {said}"
    # Installed without complaint and still absent is npm having put it somewhere else, and
    # saying so beats letting the run fail later over a missing dependency.
    if file_text(prefix / "node_modules" / package / "package.json") is None:
        return (f"{spec} installed without error and is not in "
                f"{SUPPLY_DIR}/node_modules/{package}")
    return ""


def bin_paths(repo: Path, directory: Path) -> list[Path]:
    """The project's own `node_modules/.bin` directories for a run in `directory`, nearest
    first, ending at the repository root.

    npm, yarn and pnpm all put these in front of PATH before running a script, every
    ancestor's included, which is how a package in a monorepo finds a program installed at
    the workspace root."""
    directories = []
    here = directory
    while True:
        directories.append(here / "node_modules" / ".bin")
        if here == repo or here == here.parent:
            return directories
        here = here.parent


def uninstalled(repo: Path, directories: list[Path], runners: list[str | None],
                named: list[str]) -> str:
    """Why no target can run, when none of them can reach what it needs, and nothing when at
    least one can.

    Asked of the target's own directory and its ancestors, which is where a package manager
    puts them, and asked whether the directory HOLDS anything: `pnpm install` with no
    manifest to read creates an empty node_modules and exits 0. The root alone was the
    question until 2026-11-11, and twelve panel rows read "dependencies not installed
    (node_modules missing)" about repositories that keep their JavaScript, and their
    node_modules, in a subdirectory.

    THE QUESTION IS WHETHER THIS TARGET'S RUNNER IS THERE, NOT WHETHER ANY NODE_MODULES IS.
    abhigyanpatwari/GitNexus carries three manifests: the root's, which the driver installed
    with `npm ci`, and `gitnexus/` and `gitnexus-web/`, which declare vitest and are not
    workspaces of it. A root node_modules therefore existed, this answered "installed", no
    install ran where the suites are, and the row read "vitest is not installed in
    gitnexus/node_modules or any node_modules above it" about a project that declares it
    (2026-11-12). Holding something and holding the program the suite needs are different
    facts, and only the second one lets a suite run.

    `runners` is the runner each target will use, in the same order as `directories`, and it
    is required rather than defaulted: a caller that forgot it would be back to asking the
    weaker question and would get the same silence. A target whose runner is None, or node's
    own, has no program to resolve, so for those the old question is the only one there
    is."""
    for directory, runner in zip(directories, runners, strict=True):
        holds_something = any(installed_anything(programs.parent.parent)
                              for programs in bin_paths(repo, directory))
        if not holds_something:
            continue
        if runner is None or runner not in RESOLVABLE:
            # Nothing to look for: node's own runner is a flag on the node binary, and a
            # target with no runner is measured by wrapping whatever command it declares.
            return ""
        if installed_at(repo, directory, runner) is not None:
            return ""
    where = ", ".join(named[:3])
    return (f"no node_modules above the suite declared in {where} holds the runner it "
            "needs")


# The runners that are a program a run has to resolve by name, so their absence is something
# an install can fix. node's own runner is not among them: it is a flag on the node binary.
#
# Public, because js_trace asks the same question before it chooses a route: a runner this
# harness drives but cannot resolve from the directory the suite runs in is one it must not
# drive. It was private while this module was the only reader, and the name is part of the
# interface the moment a second one needs it.
RESOLVABLE = ("vitest", "jest", "mocha")


@boundary
def install_in(repo: Path, directory: Path) -> Path:
    """Where to run the install for a suite in `directory`: the nearest directory at or above
    it carrying both a manifest and a lockfile, and the suite's own directory when none does.

    A workspace is installed from its root, where the lockfile is, because that is the unit
    the project's own lockfile describes. Installing a workspace package on its own gets a
    tree the project never published."""
    for programs in bin_paths(repo, directory):
        here = programs.parent.parent
        if (here / "package.json").exists() and lockfile_in(here):
            return here
    return directory


# --- The project's own dependencies -----------------------------------------
#
# A SUITE CANNOT RUN WITHOUT WHAT THE PROJECT DECLARED, and eleven of the 75 TypeScript
# repositories in the panel reached the harness with nothing installed: the panel's driver
# runs one install at the repository root, and AdGuardHome keeps its JavaScript in `client/`,
# appsmith in `app/client/` and mattermost in `webapp/`, so the root install had no manifest
# to read and left an empty node_modules behind. Twelve more rows read "dependencies not
# installed (node_modules missing)" with the dependencies installed one directory away.
#
# Installing them here is the project's own act, from the lockfile the project ships for
# exactly this purpose, and every row that needed it says which command ran. Nothing is
# added to the project's manifests and nothing is pinned differently from what it declares.
#
# PNPM 12 FAILS AN INSTALL OVER A DEPENDENCY'S OWN BUILD SCRIPT, which is why its command
# carries a flag the other three do not. Measured on bigvps 2026-11-12 with a three-line
# manifest naming esbuild: `pnpm install` exits with "Ignored build scripts:
# esbuild@0.25.0 ... Run pnpm approve-builds", a prompt nobody can answer in a batch run.
# Running a dependency's postinstall is what npm, yarn and the project's own CI already do.
# The pre-approval pnpm wants lives in the project's own manifest, so the alternative is
# editing somebody else's package.json.
#
# AND THE SECOND ATTEMPT IS THE PROJECT'S OWN POLICY, because the flag above answers a prompt
# only for a project that declared nothing about its dependencies' build scripts. A project
# that declared one gets the opposite, and pnpm 10 and later refuse the pair:
# "ERR_PNPM_CONFIG_CONFLICT_BUILT_DEPENDENCIES Cannot have both neverBuiltDependencies and
# onlyBuiltDependencies". chatboxai/chatbox sets dangerouslyAllowAllBuilds false and names 11
# packages one by one in pnpm-workspace.yaml; marktext/marktext names five. Both pin pnpm, so
# no other manager can install them, and both rows read installed: false.
#
# THE SAME DEFECT WAS FIXED IN THE DRIVER AND NOT HERE. run_panel's NODE_INSTALL grew the
# plain attempt on 2026-11-13 and this table, which the analyzer installs a suite's own
# directory from, kept the single conflicting command. A project whose dependencies the
# driver installs at the root and the analyzer has to install again in `client/` would have
# hit the identical refusal with the identical sentence, so one fix in one of two places left
# the class alive. Each lockfile and each named manager therefore carries every attempt for
# that manager rather than one.
_PNPM: tuple[list[str], ...] = (
    ["pnpm", "install", "--no-frozen-lockfile",
     "--config.dangerouslyAllowAllBuilds=true"],
    ["pnpm", "install", "--no-frozen-lockfile"],
)

_INSTALLS: tuple[tuple[str, tuple[list[str], ...]], ...] = (
    ("pnpm-lock.yaml", _PNPM),
    ("yarn.lock", (["yarn", "install"],)),
    ("bun.lock", (["bun", "install"],)),
    ("bun.lockb", (["bun", "install"],)),
    ("package-lock.json", (["npm", "ci"],)),
    ("npm-shrinkwrap.json", (["npm", "ci"],)),
)

# The install command for a manager the project NAMES, which beats the lockfile lying beside
# it. zod ships a `pnpm-lock.yaml` and writes `"packageManager": "nub@0.8.3"`, and pnpm
# refuses that project outright: "This project is configured to use nub. pnpm cannot provide
# nub" (ERR_PNPM_OTHER_PM_EXPECTED, measured 2026-11-12, and corepack refuses one step
# earlier with "Unsupported package manager specification"). Reading only the lockfile asks
# the one manager the project has told us will not run.
_BY_NAME: tuple[tuple[str, tuple[list[str], ...]], ...] = (
    ("pnpm", _PNPM),
    ("yarn", (["yarn", "install"],)),
    ("bun", (["bun", "install"],)),
    ("nub", (["nub", "install"],)),
    ("npm", (["npm", "install", "--no-audit", "--no-fund"],)),
)

# What to run for a project that ships no lockfile, and what to try when the lockfile's own
# command fails. `npm ci` refuses a lockfile that has drifted from the manifest and
# `--legacy-peer-deps` is what the panel's driver already used on nestjs, whose peer graph npm
# will not solve. Both install what the project declares; neither edits anything it ships.
_LAST_RESORT = ["npm", "install", "--legacy-peer-deps", "--no-audit", "--no-fund"]


@boundary
def lockfile_in(directory: Path) -> str:
    """The lockfile the project ships here, or nothing. The name is the answer, because the
    install command comes from it and a reader has to be told which file was obeyed."""
    for lockfile, _command in _INSTALLS:
        if (directory / lockfile).exists():
            return lockfile
    return ""


def manager_named(text: str) -> str:
    """The package manager a manifest's `packageManager` field names, or nothing.

    Pure, and the read is its caller's. The field is `name@version` and only the name is
    read: the version corepack would fetch is corepack's business, and a project naming a
    manager this harness has no program for is told so by name rather than by whatever
    pnpm says when it is asked to be something else.

    Three absences, one answer, and the answer is the same install either way. A manifest
    with no `packageManager`, a manifest whose field is a number, and a manifest that is not
    JSON all name no manager, and `install_declared` then offers exactly what it offers a
    project that names none: the lockfile's own command, then npm. Neighbours here -
    `version_in` and `major_in` - carry a reason beside their absence because their callers
    publish it in a row; this one has no reader for a reason and a returned one would be
    decoration."""
    # honest-code-allow: L1.21.8 - a package.json nobody can parse names no package manager, which is this function's whole question, and the caller's next move is identical for all three absences the docstring above names
    try:
        declared = json.loads(text).get("packageManager", "")
    except (json.JSONDecodeError, AttributeError):
        return ""
    if not isinstance(declared, str):
        return ""
    return declared.split("@")[0].strip()


def _declares_a_manager(directory: Path) -> tuple[list[str], ...]:
    """Every install attempt the project's own `packageManager` field names, strongest first,
    and none when it names no manager this harness has a program for.

    An empty tuple rather than None. The caller adds these to a list of attempts, and a
    sentinel that has to be filtered out before it is added is a second absence beside the
    emptiness the list already expresses."""
    text = file_text(directory / "package.json")
    if text is None:
        return ()
    named = manager_named(text)
    for name, commands in _BY_NAME:
        if name == named:
            return commands
    return ()


def _declares_a_lockfile(directory: Path) -> tuple[list[str], ...]:
    """Every install attempt the project's own lockfile names, and none when it ships none."""
    named = lockfile_in(directory)
    for lockfile, commands in _INSTALLS:
        if lockfile == named:
            return commands
    return ()


@boundary
def installed_anything(directory: Path) -> bool:
    """Whether a node_modules here holds an installed package.

    EXISTING IS NOT INSTALLED, and neither is holding only dotfiles. `pnpm install` in a
    directory with no manifest writes `.modules.yaml` and exits 0, and this harness's own
    coverage directory is `.slop-audit-coverage`, so a node_modules can be there, carry two
    entries, and hold nothing the project declared. AdGuardHome, 2026-11-11: its JavaScript
    is in `client/`, the root install left that directory behind, and the row read "vitest is
    not installed" about a project whose dependencies nobody had installed."""
    try:
        return any(not entry.name.startswith(".")
                   for entry in (directory / "node_modules").iterdir())
    # honest-code-allow: L1.21.8 - a node_modules nobody can read is one the project's suite cannot read either, which is the only question asked here
    except OSError:
        return False


def install_declared(directory: Path, run: Run, timeout_seconds: float) -> tuple[str, str]:
    """Install what the project declares, where it declares it, and say what ran or what
    stopped it. Exactly one of the two is empty.

    The manager the project NAMES first, then the one its lockfile implies, then npm as a
    last resort, because a lockfile that has drifted from its manifest makes `npm ci` refuse
    and the project's dependencies are still installable. The budget is split between the
    attempts so a first one that hangs cannot spend the whole of it.

    A manager may offer more than one attempt. pnpm offers two, and the second is the one a
    project that declared its own build-script policy needs; see `_PNPM`."""
    ordered = [*_declares_a_manager(directory), *_declares_a_lockfile(directory)]
    attempts = [*ordered, _LAST_RESORT]
    # The same command twice is one attempt: a project that both names pnpm and ships
    # pnpm-lock.yaml would otherwise get half the budget for each of two identical runs.
    attempts = [one for place, one in enumerate(attempts) if one not in attempts[:place]]
    refused = []
    for attempt in attempts:
        put = run(attempt, timeout_seconds / len(attempts))
        if put.returncode == 0 and installed_anything(directory):
            return " ".join(attempt), ""
        said = disclosure.tail(put.stdout, put.stderr) or "it printed nothing"
        refused.append(f"`{' '.join(attempt)}` "
                       + ("timed out" if put.returncode == 124
                          else f"exit {put.returncode}: {said}"))
    return "", "; ".join(refused)


# --- The project's own build ------------------------------------------------
#
# A SUITE THAT IMPORTS ITS PROJECT'S OWN BUILT OUTPUT CANNOT RUN UNTIL THE BUILD HAS.
# vitejs/vite, measured 2026-11-13: its root suite died with ERR_MODULE_NOT_FOUND on
# `node_modules/.pnpm/vitest@5.1.0.../node_modules/vite/dist/node/module-runner.js`, which is
# the workspace's own `packages/vite` linked in with no `dist` in it, and the row read
# "coverage produced no data" about a project whose suite its own CI runs every hour.
#
# The build is a step the project itself declares and its own CI takes before its tests, and
# several projects in this panel put it inside the test script where nothing else has to know:
# ueberdosis/tiptap writes `vp run -r build && vp run test:unit`. This harness drives a runner
# directly when it can, which is right for choosing the suite and drops whatever the project's
# own script did first, so the step has to be taken here instead.
#
# Nothing is edited. The script run is the one in the project's own manifest, run by the
# manager the project names, and every row it fires on says so.

_RUNS_SCRIPTS: dict[str, list[str]] = {
    "pnpm": ["pnpm", "run"],
    "yarn": ["yarn", "run"],
    "bun": ["bun", "run"],
    "nub": ["nub", "run"],
    "npm": ["npm", "run"],
}

# A yarn project with no node_modules has nothing on PATH for `npm run` to find, so the
# manager matters here as much as it does for the install.
#
# EVERY NAME `lockfile_in` CAN RETURN HAS A RULE HERE, including the empty one it returns for
# a project that ships no lockfile. Read with a `.get(..., "npm")` this table answered for an
# input nobody had written a rule for, which is the clause L1.21.18 names; the rule for "no
# lockfile" is npm, and it belongs in the table where a reader can see it.
_MANAGER_OF_LOCKFILE: dict[str, str] = {
    "": "npm",
    "pnpm-lock.yaml": "pnpm", "yarn.lock": "yarn", "bun.lock": "bun",
    "bun.lockb": "bun", "package-lock.json": "npm", "npm-shrinkwrap.json": "npm",
}


def builds_itself(directory: Path) -> str:
    """The project's own build script here, as it wrote it, and nothing when it declares none.

    The text is returned rather than a yes, because the reason a row gives has to be able to
    quote what ran."""
    text = file_text(directory / "package.json")
    if text is None:
        return ""
    # honest-code-allow: L1.21.8 - a package.json nobody can parse declares no build script this harness can run, which is this function's whole question, and the caller's next move is identical for an unparseable manifest and one that names no build
    try:
        scripts = json.loads(text).get("scripts") or {}
    except (json.JSONDecodeError, AttributeError):
        return ""
    named = scripts.get("build") if isinstance(scripts, dict) else None
    return named.strip() if isinstance(named, str) and named.strip() else ""


def runs_scripts_with(directory: Path) -> list[str]:
    """The command that runs one of this project's own scripts: the manager it names, then the
    one its lockfile implies, then npm."""
    text = file_text(directory / "package.json")
    named = manager_named(text) if text is not None else ""
    if named not in _RUNS_SCRIPTS:
        named = _MANAGER_OF_LOCKFILE[lockfile_in(directory)]
    return _RUNS_SCRIPTS[named]


def build_declared(directory: Path, run: Run, timeout_seconds: float) -> tuple[str, str]:
    """Run the project's own build script here, and say what ran or what stopped it. Exactly
    one of the two is empty, and a project that declares no build script stops it as plainly
    as a build that failed: both mean the suite will be measured without one."""
    script = builds_itself(directory)
    if not script:
        return "", "the project declares no build script here"
    command = [*runs_scripts_with(directory), "build"]
    built = run(command, timeout_seconds)
    if built.returncode == 0:
        return " ".join(command), ""
    said = disclosure.tail(built.stdout, built.stderr) or "it printed nothing"
    return "", (f"`{' '.join(command)}` "
                + ("timed out" if built.returncode == 124
                   else f"exit {built.returncode}: {said}"))


# --- The order a runner takes its spec files in ------------------------------
#
# A RUNNER WITH NO SHUFFLE FLAG STILL HAS AN ORDER, when it runs the spec files it is handed
# in the order it is handed them. That is mocha's documented behaviour and `--sort` exists to
# override it. See `js_targets.ORDERED_BY_FILE`.
#
# PLAYWRIGHT IS NOT ONE OF THESE, though it looked like one. Its file arguments are filters,
# not an order: the same eight spec files passed as `h g f e d c b a` and as `c a h b g d f e`
# both ran a through h (measured on bigvps 2026-11-14, under 1.47.2 and 1.65.1 alike). It has
# a real `--shuffle [seed]` from 1.64.0 instead, so it is driven by a flag like vitest and
# jest, and the listing reader this module briefly carried is gone with the route.
#
# Everything here is pure or a declared boundary, and the shuffle itself is pure, because the
# one thing this route must be able to prove is that five seeds really did produce more than
# one order. A shuffle that cannot be asserted as `f(files, seed) == expected` would have to
# be trusted, and a shuffle nobody can check is how five identical runs get published as a
# determinism score.


# The least number of spec files an order can be varied over, and the least number of
# distinct orders a published count needs. One file has one order, and five runs of one order
# counted as a determinism score is the measurement L1.20 exists to refuse.
LEAST_TO_ORDER = 2


def shuffled(files: tuple[str, ...], seed: int) -> tuple[str, ...]:
    """The same files in the order this seed puts them in. Pure, and the same seed always
    gives the same order, so a row can name the order that ran and a reader can reproduce it.

    `random.Random(seed)` rather than the module's own state: the module's state is shared
    with whatever else imported random, which would make the order depend on the rest of the
    run."""
    order = list(files)
    random.Random(seed).shuffle(order)
    return tuple(order)


def distinct_orders(orders: list[tuple[str, ...]]) -> int:
    """How many different orders a set of seeds produced. Pure.

    THE GUARD THIS ROUTE TURNS ON. Five runs of one order counted as a determinism score is
    the measurement L1.20 exists to refuse, and with one spec file every seed gives the same
    order. So the caller asks this before it publishes a count, and refuses on one."""
    return len({one for one in orders})


# The extensions a spec argument carries. A word on a runner's command line that has none of
# them, and no path or glob character, is a flag's value rather than a file: mocha's own
# `--reporter spec --slow 200 --timeout 10000` would otherwise be read as three spec files.
_SPEC_SUFFIXES = (".js", ".cjs", ".mjs", ".jsx", ".ts", ".tsx", ".mts", ".cts")


def spec_arguments(test_command: str, runner: str) -> tuple[str, ...]:
    """The spec paths and globs a project's own runner invocation names, in its own order.
    Pure.

    Read from the project's command rather than asked of the runner, because mocha has no
    `--list` and its spec is on the line. Only what follows the runner's own word is read, so
    a wrapper in front of it (socket.io writes `nyc mocha ...`) contributes nothing.

    A WORD IS A SPEC WHEN IT LOOKS LIKE A PATH, and that test is deliberately narrow. The
    alternative is a table of which mocha flags take a value, which would be wrong the moment
    mocha adds one, and being wrong here means handing mocha a file that is not a file. The
    caller refuses on fewer than two matches, so a miss costs a refusal and never a number."""
    words = shlex.split(test_command)
    if runner not in words:
        return ()
    after = words[words.index(runner) + 1:]
    named: list[str] = []
    for place, word in enumerate(after):
        if word.startswith("-"):
            # `--spec <glob>` is mocha's own flag for the same thing, so its value is a spec
            # wherever it is spelled.
            if word == "--spec" and place + 1 < len(after):
                named.append(after[place + 1])
            elif word.startswith("--spec="):
                named.append(word.partition("=")[2])
            continue
        if "/" in word or "*" in word or word.endswith(_SPEC_SUFFIXES):
            named.append(word)
    return tuple(dict.fromkeys(one for one in named if one))


@boundary
def files_matching(directory: Path, patterns: tuple[str, ...]) -> tuple[str, ...]:
    """What each pattern matches under `directory`, relative to it, in pattern order.

    A pattern naming one existing file matches that file, which is what makes a project
    writing `test/index.ts` resolve to one spec rather than to none."""
    found: list[str] = []
    for pattern in patterns:
        if (directory / pattern).is_file():
            found.append(pattern)
            continue
        # honest-code-allow: L1.21.8 - a pattern Path.glob will not accept matches nothing,
        # which is the same answer as a pattern that matches nothing, and the caller refuses
        # on fewer than two matches either way
        try:
            matched = sorted(one for one in directory.glob(pattern) if one.is_file())
        except (ValueError, OSError, IndexError):
            matched = []
        found.extend(one.relative_to(directory).as_posix() for one in matched)
    return tuple(dict.fromkeys(found))


def mocha_specs(directory: Path, test_command: str | None) -> tuple[tuple[str, ...], str]:
    """The spec files a project's own mocha invocation names, expanded, and why not.

    The refusal is the one `js_targets.ORDERED_BY_FILE` describes: a project that hands mocha
    a single entry file has no file order to vary, and the order inside that file is the
    project's own import order, which this harness may not edit."""
    if test_command is None:
        return (), "declares no test command, so it names no spec file to order"
    named = spec_arguments(test_command, "mocha")
    if not named:
        return (), (f"names no spec file on mocha's command line in `{test_command[:70]}`, "
                    "so there is no file order to vary")
    files = files_matching(directory, named)
    if len(files) < LEAST_TO_ORDER:
        return (), (f"has a test entry point that exposes no order this harness can vary: "
                    f"`{test_command[:70]}` resolves to {len(files)} spec file, and the order "
                    "inside it is the project's own import order")
    return files, ""


# --- The jest sequencer -----------------------------------------------------
#
# NOTHING ON JEST'S COMMAND LINE SHUFFLES THE ORDER OF ITS TEST FILES. `--seed` sets the seed
# a test can read and changes no order at all; `--randomize` (jest 29 and up) shuffles the
# tests inside each file and leaves the file order to jest's own sequencer, which orders by
# cached duration and file size. Measured 2026-11-11 on jest 26, 27, 28, 29 and 30: five
# single-test files ran in the same order under seeds 1, 2 and 3 with `--seed` alone.
#
# So L1.20 for jest asked five times for the same order and counted the answers, and 36 panel
# rows said "determinism needs an order-randomizing runner" while the two jest repositories
# that got through were measured without a shuffle. A sequencer is jest's own supported way to
# order files - a module path on the command line, no change to the project - and it is the
# only one that works on every jest version this panel carries.
_SEQUENCER = "slop-audit-sequencer.cjs"

# The seed reaches the sequencer through the environment, because `--testSequencer` takes a
# path and jest passes it no arguments of ours.
#
# IT ALSO HAS TO REACH IT THAT WAY, AND NOT BY BEING WRITTEN INTO THE FILE. jest caches each
# transformed module by its path and its content, under `os.tmpdir()`. The driver gives every
# measurement its own TMPDIR, so one run's cache cannot be another's and this file's path
# being per-repository costs nothing today. Inline the seed and that stops being true the
# moment TMPDIR is shared: five seeds would be five contents at one path, every concurrent
# run would evict the others' entry, and jest would report that it executed none of the
# project's tests. The Java lane lost two readings to exactly that in November 2026 - a
# Gradle init script written per run with a per-run value inlined, against one shared
# GRADLE_USER_HOME - and one of the two had read 20.4 per cent before. So the content here
# stays constant and what varies arrives at run time. Anyone making TMPDIR shared has to
# read this first.
SEED_VARIABLE = "SLOP_AUDIT_SEQUENCER_SEED"

# A sequencer is a class jest instantiates and asks to sort. The four methods are the whole
# interface, and they are written out rather than inherited from @jest/test-sequencer, which
# would be another package to install and another version to match.
_SEQUENCER_SOURCE = """// Written by the Slop Audit harness. Puts jest's test files in a
// seeded random order, so L1.20 can run the same suite five times in five different orders.
const seed = Number(process.env.%s || 1);
function shuffled(tests, state) {
  const copy = tests.slice();
  for (let index = copy.length - 1; index > 0; index--) {
    state = (state * 1103515245 + 12345) & 0x7fffffff;
    const other = Math.floor((state / 0x7fffffff) * (index + 1));
    const held = copy[index];
    copy[index] = copy[other];
    copy[other] = held;
  }
  return copy;
}
class SlopAuditSequencer {
  sort(tests) { return shuffled(tests, (seed * 2654435761) %% 0x7fffffff); }
  shard(tests) { return tests; }
  allFailedTests(tests) { return this.sort(tests); }
  cacheResults() {}
}
module.exports = SlopAuditSequencer;
""" % SEED_VARIABLE


@boundary
def sequencer(repo: Path) -> Path | None:
    """The jest sequencer this harness supplies, written into its own directory, or nothing
    when it could not be written. The path is what goes on jest's command line."""
    prefix = _make_supply_dir(repo)
    if prefix is None:
        return None
    where = prefix / _SEQUENCER
    try:
        where.write_text(_SEQUENCER_SOURCE)
    except OSError:
        return None
    return where


# --- where a jest project's own config puts its root ------------------------
#
# ASKED OF JEST, NOT PARSED. A jest config is `jest.config.js|cjs|mjs|ts`, `jest.config.json`
# or a `jest` key in package.json, and echarts writes `rootDir: __dirname` in a `.cjs` file,
# so there is no reading of the text that works in general. `--showConfig` is jest's own
# answer, the way `--list` is playwright's, and it carries the config jest will actually use
# including whatever `--config` the project's own test command passed.
#
# WHY THE ROOT MATTERS. jest resolves `collectCoverageFrom` against `rootDir`, so our own
# scope has to be expressed relative to it. Inside that root we ask for every production file
# rather than only the ones the project's own `collectCoverageFrom` names, which is the whole
# point: a project that narrowed its collector no longer narrows our denominator. A root that
# genuinely excludes production code the project's own tests reach is a refusal naming the
# share of the tree observed, which is `js_decisions`'s rule and not a special case here.
_SHOW_CONFIG = ["npx", "--no-install", "jest", "--showConfig"]

# Every extension this harness enumerates, as globs jest resolves against its own rootDir.
# Wide on purpose, and not the scope: `js_decisions.intersect` matches what comes back against
# our own enumeration, so a file jest reports that we did not enumerate changes nothing. These
# only have to stop jest reporting on the handful its own config names.
JEST_SCOPE = ("**/*.js", "**/*.jsx", "**/*.mjs", "**/*.cjs",
              "**/*.ts", "**/*.tsx", "**/*.mts", "**/*.cts")


def jest_root(own_flags: list[str], run: Run,
              timeout_seconds: float) -> tuple[str, str]:
    """The rootDir jest resolves for this project, and why it could not be had. Exactly one of
    the two is empty.

    `own_flags` are the project's own suite-selecting flags, its `--config` among them, so the
    root is the one its own test command would use."""
    shown = run([*_SHOW_CONFIG, *own_flags], timeout_seconds)
    if shown.returncode != 0:
        said = disclosure.tail(shown.stdout, shown.stderr) or "it printed nothing"
        return "", ("could not be asked where its jest root is: `jest --showConfig` "
                    + ("timed out" if shown.returncode == 124
                       else f"exit {shown.returncode}: {said}"))
    # honest-code-allow: L1.21.8 - a --showConfig nobody can parse names no rootDir, which is
    # all this reads it for, and the caller refuses either way
    try:
        whole = json.loads(shown.stdout)
    except (json.JSONDecodeError, TypeError):
        return "", "`jest --showConfig` did not return json this harness could read"
    configs = whole.get("configs")
    first = configs[0] if isinstance(configs, list) and configs else {}
    root = first.get("rootDir") if isinstance(first, dict) else None
    if not (isinstance(root, str) and root):
        return "", "`jest --showConfig` named no rootDir"
    return root, ""
