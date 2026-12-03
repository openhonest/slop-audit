"""What a project's own build says it ships, asked of the build rather than of directory names.

WHY THIS EXISTS. The production scope removed a directory named `test` or `tests` and nothing
else, so every other directory was production for the thirteen indicators measured under it.
Four lanes measured the hole on 2026-11-15. Python published 27,213 of 221,182 decision points,
12.3 per cent, from `examples`, `scripts`, `sandbox`, `benchmarks` and the rest, and
huggingface/diffusers published 36.0 per cent of its own. TypeScript: zod 740 of 4,144 points
from `bench` and `scripts`, and 375 of vite's 407 extra points from `playground`. Java:
disruptor's points came from the Gradle source sets `src/examples`, `src/jmh`, `src/perftest`
and `src/jcstress`. C#: 31 of yarp's 210 point-bearing files sit in `testassets` and `samples`.

WHY IT ADDS NO DIRECTORY NAMES. A list of names is the same mistake twice over. `has_tests()`
matched filenames while the build decided whether a suite ran, and coverage.py keyed on
`__init__.py` while the project's own configuration held the truth. Both read a convention and
both were wrong about a project that did not follow it. Every project already declares what it
ships, in a file written for that purpose, so this module reads that file with a parser that
understands its format. No text search, no regular expression, no name list.

THE UNIT IS THE PROJECT, NOT THE REPOSITORY, and the first version of this module got that
wrong. It rolled every build file in a tree into one verdict, which Python tolerated because a
Python repository normally carries one build file at its root. Nothing else does. Measured on
2026-11-15: on dotnet/yarp, which has 36 project files, the repository-wide verdict removed
1,197 of 1,443 decision points, 83.0 per cent, and what it removed was `src/ReverseProxy` and
`src/TelemetryConsumption`, the two NuGet packages the repository exists to publish, while
keeping `samples` and `testassets`. Hangfire read 99.0 per cent removed, 2,013 points down to
21. The defect, inverted and larger. TypeScript had the mirror: `_node` opened the root
manifest only, a monorepo's root manifest is private and declares nothing, so every workspace
package that does declare was never opened and zod, vite and socket.io kept everything.

So a repository is a list of projects, each rooted at the directory holding its build file, and
a file belongs to the deepest project above it. A project that declares nothing keeps its own
files whatever its neighbours declared, and the row counts the silent projects rather than
calling the repository silent.

WHAT EACH READER DOES NOT SEE, said plainly, because a thin reader that stays quiet is worse
than one that refuses. The Python reader does not execute `setup.py`. The Node reader reads a
manifest, which names the published artifact, so a package publishing only `dist/` declares
something this module cannot map back to source and `_holds_source` says so. The .NET reader
asks each project for its effective packability, reading the nearest `Directory.Build.props`
above it as well as its own file, and a project that says nothing either way keeps its files.
The Gradle reader exists and is not switched on. The Maven reader reads `sourceDirectory` and
falls back to Maven's own documented default, which is the build tool's declaration.
"""

from __future__ import annotations

import ast
import configparser
import fnmatch
import json
import posixpath
import shutil
import subprocess
import tempfile
import tomllib
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from typing import TypedDict

from l1_analyzer.boundary import boundary

# How long Gradle is allowed to answer, for the day the arm is switched on.
GRADLE_BOUND = 180.0

# Which build a file's extension belongs to, and every extension that build's language writes.
# The guard below asks whether a declared root holds source, and it has to ask about all of
# them: a TypeScript package declaring `src` that holds only `.tsx` was refused when the
# question named `.ts` alone.
PYTHON = (".py",)
NODE = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts")
DOTNET = (".cs",)
JVM = (".java", ".kt", ".kts", ".scala", ".groovy")

_GRADLE_FILES = ("build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts")


class Project(TypedDict):
    """One unit of declaration: the directory holding a build file, and what it says it ships.

    `root` is that directory, repository-relative POSIX, or the empty string for the root
    itself. `declared` is the whole question, did this project name what it ships. `roots` are
    the prefixes it named, meaningful only when `declared` is True, and an empty tuple with
    `declared` True is a project saying it ships nothing. `by` names the file and the field
    that answered, or the reason nothing did."""
    root: str
    declared: bool
    roots: tuple[str, ...]
    by: str


class Shipping(TypedDict):
    """Every project in one repository, deepest first, with the counts a row publishes."""
    projects: tuple[Project, ...]
    declared: int
    silent: int
    by: str


def _project(root: str, roots: list[str], by: str) -> Project:
    """One project that declared. Prefixes are cleaned here and nowhere else: a leading `./`, a
    trailing slash and a trailing glob are spelling, not meaning."""
    cleaned: list[str] = []
    for one in roots:
        text = str(one).replace("\\", "/").strip()
        while text.startswith("./"):
            text = text[2:]
        for tail in ("/**/*", "/**", "/*"):
            if text.endswith(tail):
                text = text[: -len(tail)]
        text = text.rstrip("/")
        # `.` and the empty string both name the project's own directory, which for a project
        # at the repository root is the empty prefix that `inside` reads as everything.
        joined = root if text in ("", ".") else (posixpath.join(root, text) if root else text)
        if joined not in cleaned:
            cleaned.append(joined)
    if not cleaned:
        return _silent(root, f"{by}, and it named nothing this module could read as a path")
    return {"root": root, "declared": True, "roots": tuple(sorted(cleaned)), "by": by}


def _ships_nothing(root: str, by: str) -> Project:
    """A project that declared it ships nothing at all, which is an answer and not a silence."""
    return {"root": root, "declared": True, "roots": (), "by": by}


def _silent(root: str, why: str) -> Project:
    """A project that declared nothing. Its own files stay in the measurement, whatever its
    neighbours declared, and the sentence rides on the row."""
    return {"root": root, "declared": False, "roots": (), "by": why}


def _where(path: Path, repo: Path) -> str:
    """One build file's directory, repository-relative POSIX, empty at the root."""
    here = path.parent
    return "" if here == repo else here.relative_to(repo).as_posix()


def inside(relative: str, roots: tuple[str, ...]) -> bool:
    """Whether a repository-relative POSIX path is at or under one of the declared prefixes.

    Component by component, never by string prefix: `src` must not claim `srcgen`."""
    parts = relative.split("/")
    for root in roots:
        if root == "":
            return True
        named = root.split("/")
        if parts[: len(named)] == named:
            return True
    return False


def owner(shipping: Shipping, relative: str) -> Project | None:
    """The deepest project above this file, or None when no build file claims it.

    `projects` is ordered deepest first, so the first project whose root contains the file is
    the one whose build decides. A file above every project belongs to none of them."""
    for one in shipping["projects"]:
        if not one["root"] or inside(relative, (one["root"],)):
            return one
    return None


def ships(shipping: Shipping, relative: str) -> bool:
    """Whether this file stays in the measurement.

    Kept when no project claims it, kept when the project that claims it declared nothing, and
    otherwise kept only when the project named a prefix above it. The fallback is per project,
    which is the whole correction of 2026-11-15: a repository-wide fallback let 24 declaring
    projects decide for 12 silent ones."""
    claiming = owner(shipping, relative)
    if claiming is None or not claiming["declared"]:
        return True
    return inside(relative, claiming["roots"])


def _summary(projects: list[Project]) -> Shipping:
    declared = [one for one in projects if one["declared"]]
    silent = [one for one in projects if not one["declared"]]
    if not projects:
        by = "no build file anywhere in the repository, so every file stays"
    elif not declared:
        by = (f"{len(silent)} project(s), none of which declared what it ships, "
              f"so every file stays: {silent[0]['by']}")
    else:
        by = (f"{len(declared)} of {len(projects)} project(s) declared what they ship; "
              f"{len(silent)} said nothing and keep their own files")
    return {"projects": tuple(sorted(projects, key=lambda one: -len(one["root"].split("/"))
                                     if one["root"] else 0)),
            "declared": len(declared), "silent": len(silent), "by": by}


def _table(parent: object, key: str) -> dict:
    """One table inside a parsed build file, or an empty one when the project does not use that
    tool. Empty is the project's own answer here, not a default this module chose."""
    if not isinstance(parent, dict):
        return {}
    got = parent.get(key)
    return got if isinstance(got, dict) else {}


def _strings(value: object) -> list[str]:
    """Every string in a declaration that may be one string or a list of them."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [one for one in value if isinstance(one, str)]
    return []


@boundary
def _matching_packages(base: Path, where: list[str], include: list[str]) -> list[str]:
    """Every top-level package under `where` whose name matches one of setuptools' `include`
    patterns, relative to the project directory.

    `include = ["django*"]` and `include = ["httpie", "httpie.*"]` are the commonest way a
    setuptools project says what it ships. The patterns are globs over dotted package names,
    which is setuptools' own documented semantics, so they are matched with `fnmatch` against
    the first component and never with a regular expression."""
    roots = []
    for one in where:
        here = base if one in (".", "") else base / one
        if not here.is_dir():
            continue
        for child in sorted(here.iterdir()):
            if not child.is_dir() and child.suffix != ".py":
                continue
            name = child.name if child.is_dir() else child.stem
            if any(fnmatch.fnmatchcase(name, pattern.split(".")[0]) for pattern in include):
                roots.append(child.name if one in (".", "") else posixpath.join(one, child.name))
    return roots


def _searches_everything(where: list[str]) -> bool:
    """Whether a `find` directive searches the project root, which names everything in it."""
    return any(one in (".", "") for one in where)


# ---------------------------------------------------------------------------
# Python: pyproject.toml, else setup.cfg, else setup.py
# ---------------------------------------------------------------------------


def _python_setuptools(base: Path, tool: dict) -> tuple[list[str], str]:
    setuptools = _table(tool, "setuptools")
    where = _table(setuptools, "package-dir").get("")
    where = where if isinstance(where, str) else ""
    packages = setuptools.get("packages")
    if isinstance(packages, dict):
        found = _table(packages, "find")
        searched = _strings(found.get("where")) or [where or "."]
        include = _strings(found.get("include"))
        if include:
            return (_matching_packages(base, searched, include),
                    "pyproject.toml, [tool.setuptools.packages.find] include")
        if _searches_everything(searched):
            return [], ""
        return searched, "pyproject.toml, [tool.setuptools.packages.find] where"
    roots = [posixpath.join(where, one.replace(".", "/")) for one in _strings(packages)]
    if roots:
        return roots, "pyproject.toml, [tool.setuptools] packages"
    modules = [posixpath.join(where, f"{one}.py")
               for one in _strings(setuptools.get("py-modules"))]
    if modules:
        return modules, "pyproject.toml, [tool.setuptools] py-modules"
    return [], ""


def _python_hatch(base: Path, tool: dict) -> tuple[list[str], str]:
    build = _table(_table(tool, "hatch"), "build")
    wheel = _table(_table(build, "targets"), "wheel")
    for holder, field in ((wheel, "only-include"), (wheel, "packages"), (wheel, "include"),
                          (build, "only-include"), (build, "packages"), (build, "include")):
        named = _strings(holder.get(field))
        if named:
            where = "[tool.hatch.build.targets.wheel]" if holder is wheel else "[tool.hatch.build]"
            return named, f"pyproject.toml, {where} {field}"
    return [], ""


def _python_poetry(base: Path, tool: dict) -> tuple[list[str], str]:
    named = _table(tool, "poetry").get("packages")
    roots = []
    for one in named if isinstance(named, list) else []:
        if not isinstance(one, dict) or not isinstance(one.get("include"), str):
            continue
        source = one.get("from")
        roots.append(posixpath.join(source, one["include"])
                     if isinstance(source, str) else one["include"])
    return roots, "pyproject.toml, [tool.poetry] packages" if roots else ""


def _python_flit(base: Path, tool: dict) -> tuple[list[str], str]:
    module = _table(_table(tool, "flit"), "module")
    name = module.get("name")
    if not isinstance(name, str) or not name:
        return [], ""
    directory = module.get("directory")
    where = directory if isinstance(directory, str) else ""
    return [posixpath.join(where, name)], "pyproject.toml, [tool.flit.module] name"


# The backends that document a default layout: with no explicit list, each ships the package
# named after the project, under `src/` or at the root. It is the build tool's own rule, read
# only when the directory it names exists, so a default cannot invent a root.
_DEFAULTING_BACKENDS = ("hatchling.build", "pdm.backend", "uv_build", "flit_core.buildapi")


@boundary
def _python_backend_default(base: Path, table: dict) -> tuple[list[str], str]:
    backend = _table(table, "build-system").get("build-backend")
    name = _table(table, "project").get("name")
    if backend not in _DEFAULTING_BACKENDS or not isinstance(name, str) or not name:
        return [], ""
    plain = name.replace("-", "_").replace(".", "_")
    for one in (f"src/{plain}", plain, f"src/{plain}.py", f"{plain}.py"):
        if (base / one).exists():
            return [one], f"the {backend} backend's default layout, the package [project] names"
    return [], ""


@boundary
def _python_pyproject(path: Path, repo: Path) -> Project:
    root = _where(path, repo)
    base = path.parent
    try:
        table = tomllib.loads(path.read_text(encoding="utf8", errors="ignore"))
    # honest-code-allow: L1.21.8 - an unparseable build file declares nothing, which keeps every file in that project and is named on the row
    except (tomllib.TOMLDecodeError, OSError, ValueError) as broke:
        return _silent(root, f"pyproject.toml did not parse: {broke}")
    tool = _table(table, "tool")
    for reader in (_python_setuptools, _python_hatch, _python_poetry, _python_flit):
        roots, by = reader(base, tool)
        if roots:
            return _project(root, roots, by)
    roots, by = _python_backend_default(base, table)
    if roots:
        return _project(root, roots, by)
    return _silent(root, "pyproject.toml declares no packages for setuptools, hatch, poetry or "
                         "flit, and its backend declares no default layout this module reads")


@boundary
def _python_setup_cfg(path: Path, repo: Path) -> Project:
    root = _where(path, repo)
    base = path.parent
    parser = configparser.ConfigParser()
    try:
        parser.read_string(path.read_text(encoding="utf8", errors="ignore"))
    # honest-code-allow: L1.21.8 - an unparseable build file declares nothing, which keeps every file in that project and is named on the row
    except (configparser.Error, OSError) as broke:
        return _silent(root, f"setup.cfg did not parse: {broke}")
    options = parser["options"] if parser.has_section("options") else {}
    where = ""
    for line in str(options.get("package_dir", "")).splitlines():
        head, sep, tail = line.partition("=")
        if sep and not head.strip():
            where = tail.strip()
    packages = str(options.get("packages", "")).strip()
    if packages.startswith("find"):
        section = "options.packages.find"
        found = parser[section] if parser.has_section(section) else {}
        searched = [one.strip() for one in str(found.get("where", "")).splitlines() if one.strip()]
        include = [one.strip() for one in str(found.get("include", "")).splitlines() if one.strip()]
        searched = searched or [where or "."]
        if include:
            return _project(root, _matching_packages(base, searched, include),
                            "setup.cfg, [options.packages.find] include")
        if _searches_everything(searched):
            return _silent(root, "setup.cfg, [options.packages.find] searches the project root, "
                                 "so it names every directory and excludes none")
        return _project(root, searched, "setup.cfg, [options.packages.find] where")
    named = [one.strip() for one in packages.replace(",", "\n").splitlines() if one.strip()]
    if named:
        return _project(root, [posixpath.join(where, one.replace(".", "/")) for one in named],
                        "setup.cfg, [options] packages")
    return _silent(root, "setup.cfg declares no packages")


def _literal(node: object) -> object:
    """One literal argument out of a build file's syntax tree, or None when it is computed."""
    try:
        return ast.literal_eval(node)
    # honest-code-allow: L1.21.8 - a computed argument is not a literal, which is the answer this returns
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        return None


def _setup_call(tree: ast.Module) -> ast.Call | None:
    """The `setup(...)` call in a setup.py, found in the syntax tree and not in the text."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = getattr(node.func, "attr", None) or getattr(node.func, "id", None)
            if name == "setup":
                return node
    return None


@boundary
def _python_setup_py(path: Path, repo: Path) -> Project:
    """The legacy declaration, parsed and never executed.

    A third of the Python corpus still declares its packages here, which the two readers above
    cannot see at all: huggingface/diffusers publishes 37.1 per cent of its decision points from
    `examples` and its pyproject carries no build-system table. Python's own parser reads the
    call. An argument that is computed rather than written is not a literal, and this declares
    nothing for it."""
    root = _where(path, repo)
    base = path.parent
    try:
        tree = ast.parse(path.read_text(encoding="utf8", errors="ignore"))
    # honest-code-allow: L1.21.8 - an unparseable build file declares nothing, which keeps every file in that project and is named on the row
    except (SyntaxError, OSError, ValueError) as broke:
        return _silent(root, f"setup.py did not parse: {broke}")
    call = _setup_call(tree)
    if call is None:
        return _silent(root, "setup.py holds no setup() call this module could find")
    named = {one.arg: one.value for one in call.keywords if one.arg}
    directories = _literal(named["package_dir"]) if "package_dir" in named else None
    where = directories.get("") if isinstance(directories, dict) else ""
    where = where if isinstance(where, str) else ""
    packages = named.get("packages")
    if isinstance(packages, ast.Call):
        finder = getattr(packages.func, "attr", None) or getattr(packages.func, "id", None)
        if finder not in ("find_packages", "find_namespace_packages"):
            return _silent(root, f"setup.py computes its packages with {finder}()")
        arguments = {one.arg: one.value for one in packages.keywords if one.arg}
        searched = _literal(packages.args[0]) if packages.args else (
            _literal(arguments["where"]) if "where" in arguments else None)
        searched = [searched] if isinstance(searched, str) else [where or "."]
        include = _literal(arguments["include"]) if "include" in arguments else None
        include = [one for one in include or [] if isinstance(one, str)]
        if include:
            return _project(root, _matching_packages(base, searched, include),
                            f"setup.py, {finder}(include=...)")
        if _searches_everything(searched):
            return _silent(root, f"setup.py calls {finder}() over the project root, so it names "
                                 "every directory and excludes none")
        return _project(root, searched, f"setup.py, {finder}(where=...)")
    listed = _literal(packages) if packages is not None else None
    roots = [posixpath.join(where, one.replace(".", "/"))
             for one in (listed or []) if isinstance(one, str)]
    if roots:
        return _project(root, roots, "setup.py, packages=[...]")
    return _silent(root, "setup.py names no packages this module could read without running it")


def _python_projects(repo: Path, find) -> list[Project]:
    """One project per directory holding a Python build file, in the order setuptools resolves
    them: a pyproject answers for its directory, else setup.cfg, else setup.py."""
    seen: dict[str, Project] = {}
    for name, reader in (("setup.py", _python_setup_py),
                         ("setup.cfg", _python_setup_cfg),
                         ("pyproject.toml", _python_pyproject)):
        for path in find(name):
            got = reader(path, repo)
            if got["declared"] or got["root"] not in seen:
                seen[got["root"]] = got
    return list(seen.values())


# ---------------------------------------------------------------------------
# Node: one project per package.json, and tsconfig.json is what names its source
# ---------------------------------------------------------------------------
#
# WHY `exports` AND `main` ARE NOT READ. They name the published artifact, which in
# TypeScript is compiled JavaScript under `dist` or `lib`. They can point back at source only
# by coincidence. Reading them manufactured a wrong answer on apache/echarts, which declares no
# `files`: its `exports` resolve to eleven roots, every one of them emitted output, and the
# scope kept one file in the whole repository, `ssr/client/src/index.ts`, dropping all of
# `src/`. 6,973 decision points became 6 and 605 production files became 1.
#
# AND WHY tsconfig.json IS NOT READ EITHER. A reader for it was written here and removed on
# 2026-11-15, because the TypeScript lane measured all 75 of its repositories and found that
# `include` declares type-check scope rather than shipped source: zod's own tsconfig includes
# the `bench` and `scripts` directories whose 740 decision points opened this bead. A file that
# names the wrong set is worse than no file, because it answers with confidence.
#
# So the Node arm reads `files`, which sometimes names `src` and often names `dist`, and the
# answerability test below catches the second case. Node may end as declared-nothing across
# the column, and that is a true reading rather than a gap: the TypeScript lane is testing
# whether the build's source maps answer the question instead.


@boundary
def _node_manifest(path: Path, repo: Path) -> Project:
    root = _where(path, repo)
    try:
        manifest = json.loads(path.read_text(encoding="utf8", errors="ignore"))
    # honest-code-allow: L1.21.8 - an unparseable manifest declares nothing, which keeps every file in that package and is named on the row
    except (json.JSONDecodeError, OSError) as broke:
        return _silent(root, f"package.json did not parse: {broke}")
    if not isinstance(manifest, dict):
        return _silent(root, "package.json is not an object")
    # NOTHING IN A NODE MANIFEST DECLARES WHICH SOURCE SHIPS, so this reads `files` only to
    # say which of three things the project did, and never to narrow the scope. `files`,
    # `exports` and `main` all name what goes in the published tarball, and the tarball holds
    # compiled JavaScript under `dist` or `lib`, which this audit already ignores. Reading them
    # manufactured an answer twice. apache/echarts kept 1 source file of 605, because one
    # incidental `.ts` under an eleven-root exports map satisfied `_holds_source`. vitejs/vite
    # kept its `playground` and dropped the 271 `.ts` files under `packages/vite/src`, because
    # the two `.js` files in its declared `bin` satisfied the same guard. The existence test is
    # the defect and not a generated-types edge case: across 75 repositories, 8 project
    # manifests name roots holding only a `.d.ts` against 291 holding real source.
    #
    # The three sentences stay apart because they are three different facts about a project.
    # One with no `files` field never made a claim; one naming `dist` made a claim about the
    # wrong thing; one with no manifest was never asked. Measured over the column: 2,490
    # manifests carry no `files`, 779 name only build output, 299 name something holding
    # source, and one repository has no manifest anywhere.
    named = _strings(manifest.get("files"))
    if named:
        return _silent(root, f"package.json, files named {', '.join(named)}, which is what "
                             "the published tarball holds and not the source it was compiled "
                             "from")
    return _silent(root, "package.json declares no files, and its exports and main name the "
                         "published artifact rather than the source this audit reads")


def _node_projects(repo: Path, find) -> list[Project]:
    """One project per package.json, each answering for itself.

    A monorepo's root manifest is private and declares nothing, and before the unit moved down
    it was the only manifest opened, so zod, vite and socket.io kept every file."""
    return [_node_manifest(one, repo) for one in find("package.json")]


# ---------------------------------------------------------------------------
# .NET: one project per .csproj, asked for its effective packability
# ---------------------------------------------------------------------------

# ONE PROPERTY DECIDES. `IsShipping` is Arcade's own statement that a project reaches
# customers. It has no SDK default, so a project that sets it has said something and a project
# that does not has not.
_DECIDES = ("IsShipping",)
# READ, AND NOT OBEYED. `IsPackable false` means "produce no NuGet package from this project".
# Every application in .NET is unpackable: a web app, a desktop app, a service, a console tool.
# Only libraries are packaged. So obeying it removed every application in the corpus for being
# an application, which is the opposite of what the question asks. Measured across the whole C#
# column on 2026-11-15: it took 562 projects where `IsShipping` took 240, it was the only
# property in play in 49 of the 55 declaring repositories, and it alone removed 94.1 per cent of
# fullstackhero/dotnet-starter-kit, a starter template nobody publishes to NuGet. A field naming
# the artifact cannot answer a question about the source: `OutputType` names Exe or Library and
# was dropped here, `main` and `exports` name a compiled bundle and were dropped from the Node
# reader, and `IsPackable` names whether a .nupkg comes out. It is still read so a row can say
# it was seen and not obeyed, because a reader who knows .NET expects it to count.
_NAMES_THE_ARTIFACT = ("IsPackable",)
# Both, because `_properties` records what a row may need to explain, not only what decides.
_PACKS = _DECIDES + _NAMES_THE_ARTIFACT


def _properties(path: Path) -> tuple[dict[str, str], set[str]]:
    """(what this file sets unconditionally, which keys it sets only under a condition).

    The value, not the presence. The first version asked only whether a key was there, so
    `src/Application` declaring `IsPackable false` was read as declaring it ships.

    AND THE CONDITION, NOT ONLY THE VALUE. dotnet/runtime's root `Directory.Build.props` says
    `<IsShipping Condition="'$(IsTestProject)' == 'true' or ...">false`, which declares that
    TEST projects do not ship. Read without the condition it says nothing ships, and on
    2026-11-15 that dropped 5,401 of runtime's projects and 208,005 decision points, which was
    90 per cent of the whole C# column's loss from one misread attribute. A condition cannot be
    evaluated without MSBuild, so a conditional declaration is reported as a declaration this
    reader cannot resolve, and the project keeps its files. Guessing it is what cost the column.

    A property outside any PropertyGroup is not read, because MSBuild does not accept one.

    THREE CASES AND NOT TWO, said here so nobody has to infer the missing one.

      unconditional   the value is read, and where a file sets the same property twice without
                      a condition the LAST one wins, because that is how MSBuild evaluates a
                      file top to bottom. lepoco/wpfui sets `IsPackable` true and then false in
                      one PropertyGroup, so false is the value its build uses and the value
                      this reader takes.
      conditional     the key is recorded as conditional and no value is taken. THIS READER
                      EVALUATES NO CONDITION AT ALL, so there is no third state where a
                      condition is read and acted on. Evaluating one means evaluating MSBuild
                      property functions, the SDK's own defaults and whatever a `.targets`
                      file computed, which is the route this module exists to avoid. A project
                      in this case keeps its files and its row says the declaration exists and
                      could not be resolved, which is a different sentence from saying nothing.
      absent          the project says nothing, and its row says so.

    An unconditional value nearer the project beats a conditional one further away, because the
    nearer file is the one MSBuild applies last.
    """
    try:
        root = ElementTree.parse(path).getroot()
    # honest-code-allow: L1.21.8 - an unparseable project file sets no property, and the project then says nothing and keeps its files
    except (ElementTree.ParseError, OSError):
        return {}, set()
    found: dict[str, str] = {}
    conditional: set[str] = set()
    for group in root.iter():
        if group.tag.rpartition("}")[2] != "PropertyGroup":
            continue
        gated = bool(group.get("Condition"))
        for node in group:
            tag = node.tag.rpartition("}")[2]
            if tag not in _PACKS or not node.text:
                continue
            if gated or node.get("Condition"):
                conditional.add(tag)
                continue
            # Document order, so the last unconditional value wins, which is how MSBuild
            # evaluates a file: lepoco/wpfui sets IsPackable true and then false in one
            # PropertyGroup, and false is what its build uses.
            found[tag] = node.text.strip().lower()
    return found, conditional


@boundary
def _effective(path: Path, repo: Path) -> tuple[dict[str, str], set[str]]:
    """A project's packaging properties, from its own file and the `Directory.Build.props` above
    it, nearest file winning.

    Asking the project file alone is why yarp's libraries looked silent. An Arcade repository
    sets packability in `Directory.Build.props`, so the honest question is what the project's
    effective properties are, not what its own file happens to repeat."""
    chain: list[Path] = []
    here = path.parent
    while True:
        props = here / "Directory.Build.props"
        if props.is_file():
            chain.append(props)
        if here == repo or repo not in here.parents:
            break
        here = here.parent
    found: dict[str, str] = {}
    conditional: set[str] = set()
    for one in [*reversed(chain), path]:
        said, gated = _properties(one)
        found.update(said)
        conditional |= gated
        # An unconditional value nearer the project answers a conditional one further away.
        conditional -= set(said)
    return found, conditional


def _dotnet_project(path: Path, repo: Path) -> Project:
    root = _where(path, repo)
    found, conditional = _effective(path, repo)
    for key in _DECIDES:
        if key not in found:
            continue
        if found[key] == "false":
            return _ships_nothing(root, f"{path.name}, or the Directory.Build.props above it, "
                                        f"sets {key} false, so this project ships nothing")
        return _project(root, ["."], f"{path.name}, or the Directory.Build.props above it, "
                                     f"sets {key} {found[key]}")
    gated = conditional & set(_DECIDES)
    if gated:
        named = ", ".join(sorted(gated))
        return _silent(root, f"{path.name}, or the Directory.Build.props above it, sets "
                             f"{named} only under an MSBuild condition, which this reader "
                             "cannot evaluate, so the project keeps its files")
    # SAID OUT LOUD ON THE ROW. A reader who knows .NET sees `IsPackable false` and expects
    # this project to be gone, so the row gives the reasoning rather than leaving it to be
    # inferred from an absence.
    seen = sorted(set(_NAMES_THE_ARTIFACT) & (set(found) | conditional))
    if seen:
        named = ", ".join(seen)
        return _silent(root, f"{path.name}, or the Directory.Build.props above it, sets "
                             f"{named} and says nothing about IsShipping. {named} names "
                             "whether a NuGet package is produced, not whether the code "
                             "ships, and every application in .NET is unpackable, so this "
                             "project keeps its files")
    return _silent(root, f"{path.name} says nothing about shipping, in its own file or in the "
                         "Directory.Build.props above it")


# ---------------------------------------------------------------------------
# JVM: Maven reads its pom, Gradle is written and not switched on
# ---------------------------------------------------------------------------

_MAVEN_DEFAULT = "src/main/java"


@boundary
def _maven_project(path: Path, repo: Path) -> Project:
    root = _where(path, repo)
    # READ, THEN PARSE, rather than handing the parser a path. `ElementTree.parse` opens the
    # file itself, and the edge checker's vocabulary does not know that, so this function was
    # declared an edge that the checker could not see. Reading the text first makes the edge
    # the same `read_text` every other reader in this module performs, visible to a person and
    # to the check. The checker's blind spot is reported separately: it is a finding about
    # anyone's code, not about this file.
    try:
        tree = ElementTree.fromstring(path.read_text(encoding="utf8", errors="ignore"))
    # honest-code-allow: L1.21.8 - an unparseable pom declares nothing, which keeps that module's files
    except (ElementTree.ParseError, OSError) as broke:
        return _silent(root, f"pom.xml did not parse: {broke}")
    named = [node.text.strip() for node in tree.iter()
             if node.tag.rpartition("}")[2] == "sourceDirectory" and node.text]
    if named:
        return _project(root, named, "pom.xml sourceDirectory")
    return _project(root, [_MAVEN_DEFAULT],
                    "pom.xml names no sourceDirectory, so Maven's own default src/main/java")


def _gradle_runner(repo: Path) -> list[str] | None:
    """The command that asks this build, or None when there is nothing to ask."""
    wrapper = repo / "gradlew"
    if wrapper.is_file():
        return [str(wrapper)]
    found = shutil.which("gradle")
    return [found] if found else None


def _source_sets(printed: str) -> list[str]:
    """Every directory the `sourceSets` report names, read from the report's own shape.

    Gradle prints one block per source set, and inside it lines of the form
    `Java sources: [src/main/java]`. The list is a Python-shaped literal, so it is parsed with
    `ast.literal_eval` rather than searched."""
    roots = []
    for line in printed.splitlines():
        head, sep, tail = line.partition(" sources: ")
        if not sep or not head.strip() or not tail.strip().startswith("["):
            continue
        named = _literal(tail.strip())
        roots += [str(one) for one in named] if isinstance(named, list) else []
    return roots


# What every project in the build is asked, and the one line it answers with. Passed with
# `-I`, so nothing in the project's own build files changes. `allJava.srcDirs` is Gradle's own
# answer for where a source set's Java lives, which is the point: `src/<name>/java` is a
# convention a project may override and this module must not assume.
GRADLE_ASK = """
allprojects { p ->
    p.afterEvaluate {
        def lookedFor = []
        // The java plugin's sets. `allJava` is the Java of the set; `java` is the fallback
        // for a container that exposes only that.
        def sets = p.extensions.findByName('sourceSets')
        if (sets != null) {
            lookedFor << 'sourceSets'
            sets.each { s ->
                def dirs = s.hasProperty('allJava') ? s.allJava.srcDirs
                         : (s.hasProperty('java') ? s.java.srcDirs : null)
                if (dirs != null) {
                    dirs.each { d ->
                        // The marker says whether this is the set the build ships. Gradle
                        // builds its jar from `main`, so `main` is what the project ships
                        // and every other set is code it does not. Both are printed, because
                        // the row has to say which sets were excluded.
                        def mark = s.name == 'main' ? 'SLOPAUDIT_MAIN' : 'SLOPAUDIT_SRCSET'
                        println mark + "\t" + s.name + "\t" + d
                    }
                }
            }
        }
        // The Android plugin's sets, which are a different object with different members and
        // which answer no to `hasPlugin('java')` while holding everything we are looking for.
        def android = p.extensions.findByName('android')
        if (android != null && android.hasProperty('sourceSets')) {
            lookedFor << 'android.sourceSets'
            android.sourceSets.each { s ->
                if (s.hasProperty('java') && s.java.hasProperty('srcDirs')) {
                    s.java.srcDirs.each { d ->
                        def mark = s.name == 'main' ? 'SLOPAUDIT_MAIN' : 'SLOPAUDIT_SRCSET'
                        println mark + "\t" + s.name + "\t" + d
                    }
                }
            }
        }
        println "SLOPAUDIT_LOOKED\t" + p.path + "\t" +
                (lookedFor.isEmpty() ? 'neither' : lookedFor.join(','))
    }
}
"""


def asked_source_sets(printed: str, *, shipped: bool) -> list[str]:
    """The directories the init script named. A value, no I/O.

    `shipped` takes the `main` set alone, which is what the build ships. Taking every set is
    what made this arm nearly a no-op: caffeine declares 21 and lost 0.4 per cent.

    ASKED FOR AND NEVER DEFAULTED, and keyword-only so it cannot be passed by position and
    mean the other thing. A default here cannot tell a caller that chose the shipped sets from
    one that did not think about it, and it manufactures a case no test exercises by
    construction, which is the input side of silent failure.
    """
    wanted = ("SLOPAUDIT_MAIN",) if shipped else ("SLOPAUDIT_MAIN", "SLOPAUDIT_SRCSET")
    found: list[str] = []
    for line in printed.splitlines():
        parts = line.strip().split("\t")
        if len(parts) == 3 and parts[0] in wanted and parts[2]:
            found.append(parts[2])
    return found


def excluded_source_sets(printed: str) -> list[str]:
    """The names of the sets this build has that it does not ship, for the row to say."""
    names: list[str] = []
    for line in printed.splitlines():
        parts = line.strip().split("\t")
        if len(parts) == 3 and parts[0] == "SLOPAUDIT_SRCSET" and parts[1] not in names:
            names.append(parts[1])
    return sorted(names)


@boundary
def _gradle(repo: Path) -> Project:
    """What this Gradle build says its source sets are, by asking it with an init script."""
    runner = _gradle_runner(repo)
    if runner is None:
        return _silent("", "a Gradle build with no wrapper and no gradle on PATH, "
                           "so it was not asked")
    # GRADLE NEEDS A JDK IT SUPPORTS, AND THE ANALYZER LEAVES JAVA_HOME UNSET. On this host
    # that means JDK 26 off PATH, which Gradle 8.10 predates: disruptor and Hystrix both
    # returned "could not be configured" inside the analyzer and disruptor answered in 2
    # seconds under temurin-21 in a shell. `-Dorg.gradle.java.home` is Gradle's own switch and
    # changes nothing in the project's build files.
    chosen = _a_jdk_gradle_accepts()
    if chosen is None:
        return _silent("", "a Gradle build and no JDK on this host to run it under, "
                           "so it was not asked")
    with tempfile.TemporaryDirectory() as holder:
        asking = Path(holder) / "slopaudit-sourcesets.gradle"
        asking.write_text(GRADLE_ASK)
        try:
            got = subprocess.run(
                [*runner, "-I", str(asking), f"-Dorg.gradle.java.home={chosen}",
                 # Both off, because either lets Gradle skip the evaluation this asks during,
                 # and a project that was never evaluated answers nothing while looking
                 # exactly like a project that declared nothing.
                 "-Dorg.gradle.configureondemand=false",
                 "-Dorg.gradle.configuration-cache=false",
                 "-q", "help"],
                cwd=str(repo), capture_output=True, text=True, timeout=GRADLE_BOUND)
        # honest-code-allow: L1.21.8 - a build that cannot be run is recorded as unasked, which keeps every file, and the row says so
        except (subprocess.TimeoutExpired, OSError) as broke:
            return _silent("", f"gradle could not be run, so it was not asked: {broke}")
    if got.returncode != 0:
        # THE BUILD FAILED, WHICH IS NOT THE SAME AS SHIPPING NOTHING. A build that cannot
        # configure itself on this host has told us nothing about what it ships, so every file
        # stays and the row says the build failed and what it said last.
        said = (got.stderr or got.stdout).strip().splitlines()
        return _silent("", f"gradle could not be configured, so it was not asked: exit "
                           f"{got.returncode}" + (f"; {said[-1][:160]}" if said else ""))
    roots = asked_source_sets(got.stdout, shipped=True)
    if not roots and excluded_source_sets(got.stdout):
        # IT HAS SOURCE SETS AND NONE OF THEM IS `main`, which is a third fact again: the
        # build declared its layout and ships nothing from this repository's own tree.
        return _silent("", "gradle named "
                           f"{', '.join(excluded_source_sets(got.stdout))} and no main source "
                           f"set, so this build ships nothing from its own tree")
    if not roots:
        # CONFIGURED AND NAMED NONE, which is a different fact and gets different words: the
        # build ran and no project in it applies the java plugin, so there is no source set.
        # NAME THE LIMIT, NOT THE ABSENCE. The script looks for two shapes, the java
        # plugin's `sourceSets` and the Android plugin's `android.sourceSets`, so a build
        # carrying a third gets a sentence a reader can act on rather than a silence that
        # reads as a project shipping nothing.
        looked = sorted({line.strip().split("\t")[2]
                         for line in got.stdout.splitlines()
                         if line.strip().startswith("SLOPAUDIT_LOOKED\t")
                         and len(line.strip().split("\t")) == 3})
        return _silent("", "gradle configured and named no source set this script knows how "
                           "to read; it looks for the java plugin's sourceSets and the "
                           "Android plugin's android.sourceSets, and found "
                           + (", ".join(looked) if looked else "neither"))
    inside_repo = []
    for one in roots:
        here = Path(one)
        inside_repo.append(here.relative_to(repo).as_posix()
                           if here.is_absolute() and repo in here.parents else one)
    left_out = excluded_source_sets(got.stdout)
    # THE EXCLUSION READS A DEFAULT TOO, AND THE ROW SAYS SO. A set named jmh, jcstress or
    # perftest is usually there because a plugin was applied rather than because the project
    # wrote it, so leaving it out reads that default in the direction that costs the project
    # points. On the row and not only in a log, because a reader who finds it later will ask
    # why it was not said.
    return _project("", inside_repo,
                    "gradle main source set, asked with an init script"
                    + (f"; excluded as not shipped, some supplied by a plugin rather than "
                       f"written by the project: {', '.join(left_out)}" if left_out else ""))


@boundary
def _a_jdk_gradle_accepts() -> str | None:
    """A JDK on this host for Gradle to run under, newest first, or None when there is none.

    Asked of `run_panel.jdk_homes`, which is the one place this study enumerates the JDKs a
    machine carries, rather than a second list here.
    """
    import importlib.util as _loading
    where = ("/home/debian/dev/honest/adamzwasserman/slop-audit/"
             "openhonest-paper-a-finite-testability/run_panel.py")
    spec = _loading.spec_from_file_location("run_panel_for_gradle", where)
    if spec is None or spec.loader is None:
        return None
    panel = _loading.module_from_spec(spec)
    spec.loader.exec_module(panel)
    found = panel.jdk_homes() or []
    return str(found[0]) if found else None


def _jvm_projects(repo: Path, find) -> list[Project]:
    """One project per pom, or what the Gradle build itself says its source sets are.

    THE GRADLE ARM IS ON, AND THE COST IT WAS HELD FOR IS NOW A MEASUREMENT. Cold, with the
    daemon killed between repositories: 2 seconds for disruptor, 42 for resilience4j, 94 for
    caffeine, 165 for pkl, 176 for mockito. Once per repository, against suite runs measured in
    tens of minutes. The alternative was not cheaper, it was worthless: the command this used to
    run, `gradle sourceSets`, is not a Gradle task, so every Gradle repository paid 9 to 29
    seconds to fail in configuration and returned the same answer as not asking.

    What the asking buys is the denominator. caffeine declares 21 source sets and one of them
    is `main`; disruptor declares `examples`, `jcstress`, `jmh` and `perftest` beside it;
    mockito declares `testFixtures`. All of that was production code to thirteen indicators."""
    poms = [_maven_project(one, repo) for one in find("pom.xml")]
    if poms:
        return poms
    if any((repo / one).is_file() for one in _GRADLE_FILES):
        return [_gradle(repo)]
    return []


# ---------------------------------------------------------------------------
# The one entry point
# ---------------------------------------------------------------------------


@boundary
def _holds_source(base: Path, roots: tuple[str, ...], extensions: tuple[str, ...]) -> bool:
    """Whether any of this language's source lives under the prefixes a project named.

    THE GUARD THAT KEEPS A MANIFEST FROM DELETING A COLUMN. A Node manifest names the published
    artifact, so a package publishing `dist/` names a directory holding no TypeScript at all,
    and honouring it would remove every source file in that package. A stale `packages` list
    does the same, more quietly.

    It walks the roots and stops at the first file. The whole repository is what it walked
    first, and the difference is measured: reading this package's own production files cost 0.76
    seconds before the shipped rule and 1.20 after, and that 0.44 was the walk. Walking the
    roots skips the vendored-directory rule the scope reader applies, which is the loose
    direction, and the loose direction here keeps files in the measurement."""
    for root in roots:
        here = base / root if root else base
        if here.is_file() and here.suffix.lower() in extensions:
            return True
        if not here.is_dir():
            continue
        for extension in extensions:
            if next(here.rglob(f"*{extension}"), None) is not None:
                return True
    return False


def _answerable(repo: Path, roots: tuple[str, ...], extensions: tuple[str, ...],
                ignored: frozenset[str]) -> tuple[tuple[str, ...], str]:
    """The declared roots that can answer the question, or an empty tuple and the reason.

    TWO WAYS A DECLARATION CANNOT ANSWER, and both end as a declared-nothing row rather than a
    threshold. A root inside a directory the audit already ignores is published output, not
    source: `files: ["dist"]` names a real directory holding real code and none of it is in the
    measurement. If every root is output, the manifest answered a different question and the
    repository keeps everything. And a root holding none of this language's source is a stale
    or unmappable declaration, which honouring would empty the project.

    No share, no fraction. A rule like "half the files" is a number nobody can defend, and the
    defect that forced this test was exactly a declaration that passed on one file: echarts'
    `ssr/client` held `src/index.ts`, which validated eleven roots of build output and removed
    6,973 of 6,979 decision points."""
    live = tuple(one for one in roots if not (set(one.split("/")) & ignored))
    if not live:
        return (), ("named only directories the audit already ignores as build output, "
                    "so it names the published artifact rather than the source")
    if not _holds_source(repo, live, extensions):
        return (), f"no {'/'.join(extensions)} source lives there"
    return live, ""


def _checked(projects: list[Project], repo: Path, extensions: tuple[str, ...],
             ignored: frozenset[str]) -> list[Project]:
    """Each declaring project, kept only when its roots can answer.

    A project that declares it ships nothing has no roots to check and is left alone: an empty
    `roots` with `declared` True is an answer, not a declaration this module failed to map."""
    out = []
    for one in projects:
        if not one["declared"] or not one["roots"]:
            out.append(one)
            continue
        live, why = _answerable(repo, one["roots"], extensions, ignored)
        if not live:
            named = ", ".join(one["roots"])
            out.append(_silent(one["root"], f"{one['by']} named {named}, and it {why}"))
            continue
        out.append({**one, "roots": live})
    return _not_everything(out)


def _not_everything(projects: list[Project]) -> list[Project]:
    """Refuse a set of declarations that would leave the repository with no source at all.

    The sibling of the guard above. That one refuses a declaration naming a directory holding
    none of this language's source; this one refuses a whole set that keeps no directory at
    all. A repository with no production code is not a measurement, and publishing a share over
    zero points says something false in a field a reader trusts.

    lepoco/wpfui was the case that brought this guard into being. Its root
    `Directory.Build.props` sets `IsPackable` true and then false in one group, so the last
    value won and all 23 of its projects declared they ship nothing, and the repository
    measured 1,489 decision points before and none after. That case can no longer arise here,
    because this reader stopped obeying `IsPackable` on 2026-11-15 and wpfui's projects are
    now silent. The guard stays for the case still open to it: `IsShipping false` reaching
    every project in a repository, which Arcade's conditions make possible to write by
    accident. No repository in the C# column has done so.

    The refusal goes on the row, so a reader sees that we declined the declaration rather than
    that the repository is empty.
    """
    if not projects:
        return projects
    if any(not one["declared"] for one in projects):
        return projects
    if any(one["roots"] for one in projects):
        return projects
    why = (f"all {len(projects)} project(s) declare they ship nothing, which would leave this "
           "repository with no production code at all, so the declaration is refused and every "
           "file stays")
    return [_silent(one["root"], why) for one in projects]


def disclosure(shipping: Shipping) -> dict[str, object]:
    """The row's shape: the counts, the sentence, and the silent projects by name.

    Bounded at 25 silent roots, because a monorepo has hundreds of packages and a row is read
    by a person. The counts are exact whatever the list is cut to."""
    silent = [one['root'] or '.' for one in shipping['projects'] if not one['declared']]
    return {'declared': shipping['declared'], 'silent': shipping['silent'],
            'by': shipping['by'], 'silent_projects': silent[:25]}


def declared_shipping(repo: Path, extension: str, find,
                      ignored: frozenset[str]) -> Shipping:
    """Every project in this repository, and what each declares it ships.

    `find` is the scope reader's own file walk and `ignored` its set of vendored and build
    directory names, both handed in rather than written again here, so this module cannot
    disagree with the scope about which directories are not anybody's source.

    A language with no reader gets an empty list, which keeps every file. Go, Rust, Ruby and C
    are in that position: each has a build file that declares a shipped set, and none has been
    read against a measured column, so claiming an answer for them would be the guess this
    module exists to replace."""
    ext = extension.lower()
    if ext in PYTHON:
        projects, extensions = _python_projects(repo, find), PYTHON
    elif ext in NODE:
        projects, extensions = _node_projects(repo, find), NODE
    elif ext in DOTNET:
        projects = [_dotnet_project(one, repo) for one in find("*.csproj")]
        extensions = DOTNET
    elif ext in JVM:
        projects, extensions = _jvm_projects(repo, find), JVM
    else:
        return {"projects": (), "declared": 0, "silent": 0,
                "by": f"no reader for {ext} files, so every file stays"}
    return _summary(_checked(projects, repo, extensions, ignored))
