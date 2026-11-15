"""What a project's own build says it ships, asked of the build rather than of directory names.

WHY THIS EXISTS. The production scope removed a directory named `test` or `tests` and nothing
else, so every other directory was production for the thirteen indicators measured under it.
Four lanes measured the same hole on 2026-11-15. In Python, 12 shallow clones and 2 checkouts
spanning the corpus published 27,213 of 221,182 decision points, 12.3 per cent, from `examples`,
`scripts`, `script`, `sandbox`, `benchmarks`, `tools`, `demo`, `doc`, `integration` and
`playground`; huggingface/diffusers published 20,767 of its 57,624 points, 36.0 per cent, almost
all under `examples`. In TypeScript, zod published 740 of 4,144 points from `bench` and
`scripts`, and 375 of vite's 407 extra points came from `playground`. In Java, Gradle declares
source sets no directory rule can see, so disruptor's points came from `src/examples`, `src/jmh`,
`src/perftest` and `src/jcstress`, and mockito's from its declared `testFixtures` set. In C#, 31
of yarp's 210 point-bearing files sit in `testassets` and `samples` that no test project
references.

WHY IT DOES NOT ADD DIRECTORY NAMES. A list of names is the same mistake twice over. `has_tests()`
matched filenames while the build decided whether a suite ran, and coverage.py keyed on
`__init__.py` while the project's own configuration held the truth. Both read a convention and
both were wrong about a project that did not follow it. Every project already declares what it
ships, in a file written for that purpose, so this module reads that file with a parser that
understands its format. No text search, no regular expression, no name list.

WHAT AN ANSWER IS. `Shipped` carries three things: whether the build declared anything at all,
the repository-relative prefixes it named, and the sentence saying which file and which field
answered. A project that declares nothing gets `declared: False` and a sentence saying so, and
the caller resolves that case: it keeps every file and the row records the sentence. Absence is
never resolved here and never defaults, because a project whose shipped set we could not
determine is the one case a reader most needs to see.

WHAT EACH READER DOES NOT SEE, said plainly, because a thin reader that stays quiet is worse than
one that refuses. The Python reader reads the four packaging tools that declare packages and does
not execute `setup.py`, so a project that computes its package list in Python code declares
nothing here. The Node reader reads the manifest, which names the published artifact, so a
package that publishes `dist/` and keeps its sources elsewhere declares nothing this module can
map back to source, and `_no_source_under` says so. The .NET reader asks each project file
whether it declares packaging and treats the projects that do as the shipped set. The Gradle
reader asks Gradle, because a `build.gradle.kts` defeats any parser we would write, and it
refuses rather than guesses when Gradle cannot be run. The Maven reader reads `sourceDirectory`
and falls back to Maven's own documented default, which is the build tool's declaration and not
a name this module chose.
"""

from __future__ import annotations

import ast
import configparser
import fnmatch
import json
import posixpath
import shutil
import subprocess
import tomllib
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from typing import TypedDict

from l1_analyzer.boundary import boundary

# How long Gradle is allowed to answer. A build that cannot say inside this bound is recorded as
# unasked, which keeps every file, rather than silently narrowing a column by timing out.
GRADLE_BOUND = 180.0


class Shipped(TypedDict):
    """What one repository's build declares it ships, for one file extension.

    `declared` is the whole question: did the build name anything. `roots` are
    repository-relative POSIX prefixes, each either a directory or a single file, and they are
    meaningful only when `declared` is True. `by` is a sentence naming the file and the field
    that answered, or the reason nothing did, and it is written onto the row either way."""
    declared: bool
    roots: tuple[str, ...]
    by: str


def _nothing(why: str) -> Shipped:
    """One declared-nothing answer, so every refusal in this module has the same shape and a
    caller cannot tell them apart by accident."""
    return {"declared": False, "roots": (), "by": why}


def _named(roots: list[str], by: str) -> Shipped:
    """One declared answer. Prefixes are cleaned here and nowhere else: a leading `./`, a
    trailing slash and a trailing glob are spelling, not meaning, and two spellings of one
    directory would count as two roots."""
    cleaned = []
    for one in roots:
        text = str(one).replace("\\", "/").strip()
        while text.startswith("./"):
            text = text[2:]
        for tail in ("/**/*", "/**", "/*"):
            if text.endswith(tail):
                text = text[: -len(tail)]
        text = text.rstrip("/")
        if text and text != "." and text not in cleaned:
            cleaned.append(text)
    if not cleaned:
        return _nothing(f"{by}, and it named nothing this module could read as a path")
    return {"declared": True, "roots": tuple(sorted(cleaned)), "by": by}


def _table(parent: object, key: str) -> dict:
    """One table inside a parsed build file, or an empty one when the project does not use that
    tool. Empty is the project's own answer here, not a default this module chose: a pyproject
    with no `[tool.poetry]` section is a project that does not use Poetry."""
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


# ---------------------------------------------------------------------------
# Python: pyproject.toml, else setup.cfg
# ---------------------------------------------------------------------------


@boundary
def _matching_packages(repo: Path, where: list[str], include: list[str]) -> list[str]:
    """Every top-level package under `where` whose name matches one of setuptools' `include`
    patterns.

    `include = ["django*"]` and `include = ["httpie", "httpie.*"]` are the commonest way a
    setuptools project says what it ships, and the first reader here missed both. The patterns
    are globs over dotted package names, which is setuptools' own documented semantics, so they
    are matched with `fnmatch` against the first component and never with a regular expression.
    The directory has to exist, so a pattern matching nothing yields nothing rather than a root
    that would exclude the whole tree."""
    roots = []
    for one in where:
        base = repo if one in (".", "") else repo / one
        if not base.is_dir():
            continue
        for child in sorted(base.iterdir()):
            if not child.is_dir() and child.suffix != ".py":
                continue
            name = child.name if child.is_dir() else child.stem
            if any(fnmatch.fnmatchcase(name, pattern.split(".")[0]) for pattern in include):
                roots.append(child.name if one in (".", "") else posixpath.join(one, child.name))
    return roots


def _whole_tree(where: list[str], by: str) -> bool:
    """Whether a `find` directive searches the repository root, which declares everything.

    A real declaration that excludes nothing. Saying so is not the same as saying the build was
    silent, and the sentence the caller writes has to tell those apart."""
    return not by or any(one in (".", "") for one in where)


def _python_setuptools(repo: Path, tool: dict) -> tuple[list[str], str]:
    """setuptools, which names packages four ways: an explicit list of dotted names, a `find`
    directive with `include` patterns, a `find` directive naming only the directories to search,
    and `py-modules` naming single files. All four are read through `package-dir`, which maps an
    import root to a directory on disk."""
    setuptools = _table(tool, "setuptools")
    base = _table(setuptools, "package-dir").get("")
    base = base if isinstance(base, str) else ""
    packages = setuptools.get("packages")
    if isinstance(packages, dict):
        found = _table(packages, "find")
        where = _strings(found.get("where")) or [base or "."]
        include = _strings(found.get("include"))
        if include:
            return (_matching_packages(repo, where, include),
                    "pyproject.toml, [tool.setuptools.packages.find] include")
        if _whole_tree(where, "where"):
            return [], ""
        return where, "pyproject.toml, [tool.setuptools.packages.find] where"
    roots = [posixpath.join(base, one.replace(".", "/")) for one in _strings(packages)]
    if roots:
        return roots, "pyproject.toml, [tool.setuptools] packages"
    modules = [posixpath.join(base, f"{one}.py") for one in _strings(setuptools.get("py-modules"))]
    if modules:
        return modules, "pyproject.toml, [tool.setuptools] py-modules"
    return [], ""


def _python_hatch(repo: Path, tool: dict) -> tuple[list[str], str]:
    """Hatchling, which names the directories that go into the wheel. `only-include` is the
    narrowest of its four fields and is read first, because a project that writes it has said
    the rest of the tree is not in the wheel."""
    build = _table(_table(tool, "hatch"), "build")
    wheel = _table(_table(build, "targets"), "wheel")
    for holder, field in ((wheel, "only-include"), (wheel, "packages"), (wheel, "include"),
                          (build, "only-include"), (build, "packages"), (build, "include")):
        named = _strings(holder.get(field))
        if named:
            where = "[tool.hatch.build.targets.wheel]" if holder is wheel else "[tool.hatch.build]"
            return named, f"pyproject.toml, {where} {field}"
    return [], ""


def _python_poetry(repo: Path, tool: dict) -> tuple[list[str], str]:
    """Poetry, whose `packages` is a list of tables carrying `include` and an optional `from`."""
    named = _table(tool, "poetry").get("packages")
    roots = []
    for one in named if isinstance(named, list) else []:
        if not isinstance(one, dict) or not isinstance(one.get("include"), str):
            continue
        source = one.get("from")
        roots.append(posixpath.join(source, one["include"])
                     if isinstance(source, str) else one["include"])
    return roots, "pyproject.toml, [tool.poetry] packages" if roots else ""


def _python_flit(repo: Path, tool: dict) -> tuple[list[str], str]:
    """Flit, which ships one module or package named in `[tool.flit.module]`."""
    module = _table(_table(tool, "flit"), "module")
    name = module.get("name")
    if not isinstance(name, str) or not name:
        return [], ""
    directory = module.get("directory")
    base = directory if isinstance(directory, str) else ""
    return [posixpath.join(base, name)], "pyproject.toml, [tool.flit.module] name"


# The backends that document a default layout: with no explicit list, each ships the package
# named after the project, under `src/` or at the root. Maven's default sourceDirectory is the
# same kind of answer, and it is the build tool's own, not a directory name this module chose.
_DEFAULTING_BACKENDS = ("hatchling.build", "pdm.backend", "uv_build", "flit_core.buildapi")


@boundary
def _python_backend_default(repo: Path, table: dict) -> tuple[list[str], str]:
    """The package a defaulting backend ships when the project names no list.

    fastapi declares `pdm.backend` and no `[tool.pdm]` table at all, so its shipped set is
    `fastapi/` by the backend's documented rule and by nothing else. Read only when the named
    directory exists, so a backend's default cannot invent a root."""
    backend = _table(table, "build-system").get("build-backend")
    name = _table(table, "project").get("name")
    if backend not in _DEFAULTING_BACKENDS or not isinstance(name, str) or not name:
        return [], ""
    plain = name.replace("-", "_").replace(".", "_")
    for one in (f"src/{plain}", plain, f"src/{plain}.py", f"{plain}.py"):
        if (repo / one).exists():
            return [one], f"the {backend} backend's default layout, the package named by [project] name"
    return [], ""


def _python_pyproject(repo: Path, path: Path) -> Shipped:
    try:
        table = tomllib.loads(path.read_text(encoding="utf8", errors="ignore"))
    # honest-code-allow: L1.21.8 - an unparseable build file is reported as declaring nothing, which is the conservative direction and is named on the row
    except (tomllib.TOMLDecodeError, OSError, ValueError) as broke:
        return _nothing(f"pyproject.toml did not parse: {broke}")
    tool = _table(table, "tool")
    for reader in (_python_setuptools, _python_hatch, _python_poetry, _python_flit):
        roots, by = reader(repo, tool)
        if roots:
            return _named(roots, by)
    roots, by = _python_backend_default(repo, table)
    if roots:
        return _named(roots, by)
    return _nothing("pyproject.toml declares no packages for setuptools, hatch, poetry or flit, "
                    "and its backend declares no default layout this module reads")


@boundary
def _python_setup_cfg(repo: Path, path: Path) -> Shipped:
    parser = configparser.ConfigParser()
    try:
        parser.read_string(path.read_text(encoding="utf8", errors="ignore"))
    # honest-code-allow: L1.21.8 - an unparseable build file is reported as declaring nothing, which is the conservative direction and is named on the row
    except (configparser.Error, OSError) as broke:
        return _nothing(f"setup.cfg did not parse: {broke}")
    options = parser["options"] if parser.has_section("options") else {}
    base = ""
    for line in str(options.get("package_dir", "")).splitlines():
        head, sep, tail = line.partition("=")
        if sep and not head.strip():
            base = tail.strip()
    packages = str(options.get("packages", "")).strip()
    if packages.startswith("find"):
        section = "options.packages.find"
        found = parser[section] if parser.has_section(section) else {}
        where = [one.strip() for one in str(found.get("where", "")).splitlines() if one.strip()]
        include = [one.strip() for one in str(found.get("include", "")).splitlines() if one.strip()]
        where = where or [base or "."]
        if include:
            return _named(_matching_packages(repo, where, include),
                          "setup.cfg, [options.packages.find] include")
        if _whole_tree(where, "where"):
            return _nothing("setup.cfg, [options.packages.find] searches the repository root, "
                            "so it names every directory and excludes none")
        return _named(where, "setup.cfg, [options.packages.find] where")
    named = [one.strip() for one in packages.replace(",", "\n").splitlines() if one.strip()]
    if named:
        return _named([posixpath.join(base, one.replace(".", "/")) for one in named],
                      "setup.cfg, [options] packages")
    return _nothing("setup.cfg declares no packages")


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
def _python_setup_py(repo: Path, path: Path) -> Shipped:
    """The legacy declaration, parsed and never executed.

    A third of the Python corpus still declares its packages in `setup.py`, which the two
    readers above cannot see at all: huggingface/diffusers publishes 36.0 per cent of its
    decision points from `examples` and its pyproject carries no build-system table. Python's
    own parser understands this format, so the call is read out of the syntax tree. An argument
    that is computed rather than written is not a literal, and this returns no root for it."""
    try:
        tree = ast.parse(path.read_text(encoding="utf8", errors="ignore"))
    # honest-code-allow: L1.21.8 - an unparseable build file is reported as declaring nothing, which is the conservative direction and is named on the row
    except (SyntaxError, OSError, ValueError) as broke:
        return _nothing(f"setup.py did not parse: {broke}")
    call = _setup_call(tree)
    if call is None:
        return _nothing("setup.py holds no setup() call this module could find")
    named = {one.arg: one.value for one in call.keywords if one.arg}
    directories = _literal(named["package_dir"]) if "package_dir" in named else None
    base = directories.get("") if isinstance(directories, dict) else ""
    base = base if isinstance(base, str) else ""
    packages = named.get("packages")
    if isinstance(packages, ast.Call):
        finder = getattr(packages.func, "attr", None) or getattr(packages.func, "id", None)
        if finder not in ("find_packages", "find_namespace_packages"):
            return _nothing(f"setup.py computes its packages with {finder}()")
        arguments = {one.arg: one.value for one in packages.keywords if one.arg}
        where = _literal(packages.args[0]) if packages.args else _literal(
            arguments["where"]) if "where" in arguments else None
        where = [where] if isinstance(where, str) else [base or "."]
        include = _literal(arguments["include"]) if "include" in arguments else None
        include = [one for one in include or [] if isinstance(one, str)]
        if include:
            return _named(_matching_packages(repo, where, include),
                          f"setup.py, {finder}(include=...)")
        if _whole_tree(where, "where"):
            return _nothing(f"setup.py calls {finder}() over the repository root, "
                            "so it names every directory and excludes none")
        return _named(where, f"setup.py, {finder}(where=...)")
    listed = _literal(packages) if packages is not None else None
    roots = [posixpath.join(base, one.replace(".", "/"))
             for one in (listed or []) if isinstance(one, str)]
    if roots:
        return _named(roots, "setup.py, packages=[...]")
    return _nothing("setup.py names no packages this module could read without running it")


@boundary
def _python(repo: Path) -> Shipped:
    """Every Python declaration in the order setuptools itself resolves them, and the sentence
    of the last one asked when none of them declares."""
    answer = _nothing("no pyproject.toml, setup.cfg or setup.py at the repository root")
    for name, reader in (("pyproject.toml", _python_pyproject),
                         ("setup.cfg", _python_setup_cfg),
                         ("setup.py", _python_setup_py)):
        path = repo / name
        if not path.is_file():
            continue
        answer = reader(repo, path)
        if answer["declared"]:
            return answer
    return answer




# ---------------------------------------------------------------------------
# Node: package.json
# ---------------------------------------------------------------------------


def _export_targets(value: object) -> list[str]:
    """Every file an `exports` map points at, however deeply its conditions nest."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [one for inner in value.values() for one in _export_targets(inner)]
    if isinstance(value, list):
        return [one for inner in value for one in _export_targets(inner)]
    return []


@boundary
def _node(repo: Path) -> Shipped:
    path = repo / "package.json"
    if not path.is_file():
        return _nothing("no package.json at the repository root")
    try:
        manifest = json.loads(path.read_text(encoding="utf8", errors="ignore"))
    # honest-code-allow: L1.21.8 - an unparseable build file is reported as declaring nothing, which is the conservative direction and is named on the row
    except (json.JSONDecodeError, OSError) as broke:
        return _nothing(f"package.json did not parse: {broke}")
    if not isinstance(manifest, dict):
        return _nothing("package.json is not an object")
    named = _strings(manifest.get("files"))
    if named:
        return _named(named, "package.json, files")
    targets = _export_targets(manifest.get("exports"))
    if targets:
        return _named([posixpath.dirname(one) or one for one in targets],
                      "package.json, exports")
    main = manifest.get("main")
    if isinstance(main, str) and main:
        return _named([posixpath.dirname(main) or main], "package.json, main")
    return _nothing("package.json declares no files, exports or main")


# ---------------------------------------------------------------------------
# .NET: every .csproj, asked whether it declares packaging
# ---------------------------------------------------------------------------

# The four ways a project file says it produces something shipped, and the one way it says it
# does not. Read as elements, never as text: `IsPackable` false is the declaration that a sample
# or a test asset is not part of the product.
_PACKS = ("PackageId", "GeneratePackageOnBuild", "IsPackable", "OutputType")


def _declares_packaging(path: Path) -> bool | None:
    """True when this project says it ships, False when it says it does not, None when it says
    nothing either way. Three answers because two would make silence look like a decision."""
    try:
        root = ElementTree.parse(path).getroot()
    # honest-code-allow: L1.21.8 - an unparseable project file is reported as saying nothing, which leaves its directory in the measurement
    except (ElementTree.ParseError, OSError):
        return None
    said = None
    for node in root.iter():
        tag = node.tag.rpartition("}")[2]
        if tag not in _PACKS:
            continue
        text = (node.text or "").strip().lower()
        if tag == "IsPackable":
            said = text != "false" if said is not True else True
            continue
        if tag == "OutputType":
            if text in ("exe", "winexe"):
                said = True
            continue
        said = True
    return said


def _dotnet(repo: Path, projects: list[Path]) -> Shipped:
    if not projects:
        return _nothing("no .csproj anywhere in the repository")
    ships = []
    quiet = 0
    for one in projects:
        said = _declares_packaging(one)
        if said is True:
            ships.append(one.parent.relative_to(repo).as_posix() or ".")
        elif said is None:
            quiet += 1
    if not ships:
        return _nothing(f"none of the {len(projects)} project files declares packaging")
    return _named(ships, f"{len(ships)} of {len(projects)} .csproj files declare packaging, "
                         f"{quiet} say nothing either way")


# ---------------------------------------------------------------------------
# JVM: Maven reads its pom, Gradle is asked
# ---------------------------------------------------------------------------

# Maven's own documented default, used when a pom names no sourceDirectory. It is the build
# tool's declaration about every pom that is silent, not a directory name this module chose.
_MAVEN_DEFAULT = "src/main/java"


def _pom_sources(path: Path, repo: Path) -> list[str]:
    try:
        root = ElementTree.parse(path).getroot()
    # honest-code-allow: L1.21.8 - an unparseable pom contributes no root, and the repository's other poms still answer
    except (ElementTree.ParseError, OSError):
        return []
    here = path.parent.relative_to(repo).as_posix()
    named = [node.text.strip() for node in root.iter()
             if node.tag.rpartition("}")[2] == "sourceDirectory" and node.text]
    return [posixpath.join(here, one) for one in (named or [_MAVEN_DEFAULT])]


def _maven(repo: Path, poms: list[Path]) -> Shipped:
    roots = [one for pom in poms for one in _pom_sources(pom, repo)]
    if not roots:
        return _nothing(f"{len(poms)} pom files, none of which named a source directory")
    return _named(roots, f"pom.xml sourceDirectory, over {len(poms)} pom files "
                         f"(Maven's own default where a pom is silent)")


@boundary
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
        try:
            named = ast.literal_eval(tail.strip())
        # honest-code-allow: L1.21.8 - a line of the report that is not a list contributes nothing, and the other lines still answer
        except (ValueError, SyntaxError):
            continue
        roots += [str(one) for one in named] if isinstance(named, list) else []
    return roots


@boundary
def _gradle(repo: Path) -> Shipped:
    runner = _gradle_runner(repo)
    if runner is None:
        return _nothing("a Gradle build with no wrapper and no gradle on PATH, so it was not asked")
    try:
        got = subprocess.run([*runner, "sourceSets", "-q", "--offline"], cwd=str(repo),
                             capture_output=True, text=True, timeout=GRADLE_BOUND)
    # honest-code-allow: L1.21.8 - a build that cannot be run is recorded as unasked, which keeps every file, and the row says so
    except (subprocess.TimeoutExpired, OSError) as broke:
        return _nothing(f"gradle sourceSets could not be run: {broke}")
    if got.returncode != 0:
        return _nothing(f"gradle sourceSets exited {got.returncode}")
    roots = _source_sets(got.stdout)
    if not roots:
        return _nothing("gradle sourceSets named no source directories")
    absolute = [one for one in roots if Path(one).is_absolute()]
    inside = [Path(one).relative_to(repo).as_posix() for one in absolute
              if repo in Path(one).parents]
    return _named(inside + [one for one in roots if one not in absolute],
                  "gradle sourceSets")


def _jvm(repo: Path, poms: list[Path], gradle: bool) -> Shipped:
    if poms:
        return _maven(repo, poms)
    if gradle:
        return _gradle(repo)
    return _nothing("no pom.xml and no Gradle build at the repository root")


# ---------------------------------------------------------------------------
# The one entry point
# ---------------------------------------------------------------------------

# Which build a file's extension belongs to. Extensions rather than language names because the
# scope readers walk by extension and a language name would have to be mapped back to one here.
_PYTHON = (".py",)
_NODE = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts")
_DOTNET = (".cs",)
_JVM = (".java", ".kt", ".kts", ".scala", ".groovy")

_GRADLE_FILES = ("build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts")


def inside(relative: str, roots: tuple[str, ...]) -> bool:
    """Whether a repository-relative POSIX path is at or under one of the declared prefixes.

    Component by component, never by string prefix: `src` must not claim `srcgen`."""
    parts = relative.split("/")
    for root in roots:
        named = root.split("/")
        if parts[: len(named)] == named:
            return True
    return False


def _only_when_it_holds_source(answer: Shipped, repo: Path, extension: str,
                               find) -> Shipped:
    """The declared answer, or a refusal when no source of this kind lives under it.

    THIS IS THE GUARD THAT KEEPS A MANIFEST FROM DELETING A COLUMN. A Node manifest names the
    published artifact, so a package that publishes `dist/` declares a directory holding no
    TypeScript at all, and honouring it would bucket out every source file in the repository.
    A stale `packages` list in a pyproject does the same, more quietly. Either way the build
    declared something this module cannot map back to source, which is not the same as the
    build declaring nothing, so the sentence says which it was and the caller keeps every file."""
    held = [one for one in find(f"*{extension}")
            if inside(one.relative_to(repo).as_posix(), answer["roots"])]
    if held:
        return answer
    named = ", ".join(answer["roots"])
    return _nothing(f"{answer['by']} named {named}, and no {extension} source lives there")


def declared_shipping(repo: Path, extension: str, find) -> Shipped:
    """What this repository's build declares it ships, for files with this extension.

    `find` is the scope reader's own file walk, handed in rather than written again here, so
    this module cannot disagree with it about which directories are vendored.

    A language with no reader gets an explicit answer saying so, which the caller resolves by
    keeping every file. Go, Rust, Ruby and C are in that position today: each has a build file
    that declares a shipped set, and none of them has been read against a measured column, so
    claiming an answer for them would be the guess this module exists to replace."""
    ext = extension.lower()
    if ext in _PYTHON:
        answer = _python(repo)
    elif ext in _NODE:
        answer = _node(repo)
    elif ext in _DOTNET:
        answer = _dotnet(repo, find("*.csproj"))
    elif ext in _JVM:
        answer = _jvm(repo, find("pom.xml"),
                      any((repo / one).is_file() for one in _GRADLE_FILES))
    else:
        return _nothing(f"no reader for {ext} files")
    if not answer["declared"]:
        return answer
    return _only_when_it_holds_source(answer, repo, extension, find)
