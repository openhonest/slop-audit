"""Each project is asked what it ships, and a silent project keeps its own files.

These tests cover `l1_analyzer.shipped` on its own. The scope rule that reads it, and the list
of indicators it moves, are measured in tests/test_scope_policy.py.

WHAT IS PINNED HERE, by hand. Each reader gets the smallest build file that declares in the way
its tool documents, and the roots are written out in the assertion rather than derived, so a
change to a reader has to restate what the file means. Three shapes get a test of their own
because a measured column broke on each: a repository of several projects where some declare
and some do not, a .NET project that declares `IsPackable false` and is kept anyway, and a
manifest that names only build output.
"""

from __future__ import annotations

from pathlib import Path

from l1_analyzer import shipped

IGNORED = frozenset({".git", "node_modules", "dist", "build", "target", "vendor", "__pycache__"})


def _find(repo: Path):
    """The file walk the scope reader hands in. Plain `rglob` here, minus the ignored names:
    these fixtures have no vendored trees, and a second copy of the real rule is what handing
    it in avoids."""
    def find(pattern: str) -> list[Path]:
        return [one for one in repo.rglob(pattern)
                if one.is_file() and not (set(one.parts) & IGNORED)]
    return find


def _ask(repo: Path, extension: str) -> shipped.Shipping:
    return shipped.declared_shipping(repo, extension, _find(repo), IGNORED)


def _only(repo: Path, extension: str) -> shipped.Project:
    """The one project in a single-project fixture."""
    got = _ask(repo, extension)
    assert len(got["projects"]) == 1, got["projects"]
    return got["projects"][0]


def _python_tree(root: Path, pyproject: str, where: str = "pkg") -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text(pyproject)
    (root / where).mkdir(parents=True, exist_ok=True)
    (root / where / "core.py").write_text("x = 1\n")
    (root / "examples").mkdir(exist_ok=True)
    (root / "examples" / "demo.py").write_text("y = 2\n")
    return root


# --- Python -----------------------------------------------------------------


def test_setuptools_names_its_packages(tmp_path):
    repo = _python_tree(tmp_path / "a", '[tool.setuptools]\npackages = ["pkg"]\n')
    got = _only(repo, ".py")
    assert got["declared"] is True
    assert got["roots"] == ("pkg",)
    assert "[tool.setuptools] packages" in got["by"]
    assert shipped.ships(_ask(repo, ".py"), "examples/demo.py") is False
    assert shipped.ships(_ask(repo, ".py"), "pkg/core.py") is True


def test_setuptools_find_include_names_the_packages_that_match(tmp_path):
    repo = _python_tree(tmp_path / "b",
                        '[tool.setuptools.packages.find]\ninclude = ["pkg*"]\n')
    assert _only(repo, ".py")["roots"] == ("pkg",)


def test_setuptools_package_dir_moves_the_package_onto_disk(tmp_path):
    repo = _python_tree(tmp_path / "c",
                        '[tool.setuptools]\npackages = ["pkg"]\n\n'
                        '[tool.setuptools.package-dir]\n"" = "src"\n', where="src/pkg")
    assert _only(repo, ".py")["roots"] == ("src/pkg",)


def test_hatch_only_include_is_read_before_its_other_fields(tmp_path):
    repo = _python_tree(tmp_path / "d",
                        '[tool.hatch.build.targets.wheel]\nonly-include = ["pkg"]\n'
                        'include = ["pkg", "examples"]\n')
    got = _only(repo, ".py")
    assert got["roots"] == ("pkg",)
    assert "only-include" in got["by"]


def test_poetry_joins_include_to_from(tmp_path):
    repo = _python_tree(tmp_path / "e",
                        '[tool.poetry]\nname = "x"\npackages = [{include = "pkg", from = "src"}]\n',
                        where="src/pkg")
    assert _only(repo, ".py")["roots"] == ("src/pkg",)


def test_flit_ships_the_one_module_it_names(tmp_path):
    repo = _python_tree(tmp_path / "f", '[tool.flit.module]\nname = "pkg"\n')
    assert _only(repo, ".py")["roots"] == ("pkg",)


def test_a_defaulting_backend_ships_the_package_the_project_names(tmp_path):
    """fastapi declares `pdm.backend` and no `[tool.pdm]` table at all, so its shipped set is
    `fastapi/` by the backend's documented rule and by nothing else."""
    repo = _python_tree(tmp_path / "g",
                        '[project]\nname = "pkg"\n\n'
                        '[build-system]\nbuild-backend = "pdm.backend"\nrequires = ["pdm-backend"]\n')
    got = _only(repo, ".py")
    assert got["roots"] == ("pkg",)
    assert "pdm.backend" in got["by"]


def test_setup_py_is_parsed_and_never_run(tmp_path):
    root = tmp_path / "h"
    (root / "src" / "pkg").mkdir(parents=True)
    (root / "src" / "pkg" / "core.py").write_text("x = 1\n")
    (root / "examples").mkdir()
    (root / "examples" / "demo.py").write_text("y = 2\n")
    (root / "setup.py").write_text(
        "from setuptools import setup, find_packages\n"
        "raise SystemExit('this file must not be executed')\n"
        'setup(name="x", packages=find_packages("src"))\n')
    got = _only(root, ".py")
    assert got["roots"] == ("src",)
    assert "find_packages(where=...)" in got["by"]


def test_setup_py_over_the_project_root_excludes_nothing(tmp_path):
    root = tmp_path / "i"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "core.py").write_text("x = 1\n")
    (root / "setup.py").write_text(
        "from setuptools import setup, find_packages\nsetup(packages=find_packages())\n")
    got = _only(root, ".py")
    assert got["declared"] is False
    assert "excludes none" in got["by"]


def test_a_pyproject_that_declares_no_packages_declares_nothing(tmp_path):
    repo = _python_tree(tmp_path / "j", '[project]\nname = "x"\nversion = "0"\n')
    got = _only(repo, ".py")
    assert got["declared"] is False
    assert "declares no packages" in got["by"]
    assert shipped.ships(_ask(repo, ".py"), "examples/demo.py") is True


def test_a_repository_with_no_build_file_keeps_everything(tmp_path):
    root = tmp_path / "k"
    root.mkdir()
    (root / "loose.py").write_text("x = 1\n")
    got = _ask(root, ".py")
    assert got["projects"] == ()
    assert "no build file anywhere" in got["by"]
    assert shipped.ships(got, "loose.py") is True


# --- the unit is the project ------------------------------------------------


def test_a_silent_project_keeps_its_own_files_whatever_its_neighbours_declared(tmp_path):
    """THE CORRECTION OF 2026-11-15. One declaring project and one silent one. The repository
    verdict put 24 declaring projects in charge of 12 silent ones on dotnet/yarp and removed
    the two packages the repository publishes."""
    root = tmp_path / "l"
    (root / "one" / "pkg").mkdir(parents=True)
    (root / "one" / "pkg" / "core.py").write_text("x = 1\n")
    (root / "one" / "extra").mkdir()
    (root / "one" / "extra" / "demo.py").write_text("y = 2\n")
    (root / "one" / "pyproject.toml").write_text('[tool.setuptools]\npackages = ["pkg"]\n')
    (root / "two" / "anything").mkdir(parents=True)
    (root / "two" / "anything" / "code.py").write_text("z = 3\n")
    (root / "two" / "pyproject.toml").write_text('[project]\nname = "two"\n')

    got = _ask(root, ".py")
    assert got["declared"] == 1
    assert got["silent"] == 1
    assert shipped.ships(got, "one/pkg/core.py") is True
    assert shipped.ships(got, "one/extra/demo.py") is False
    assert shipped.ships(got, "two/anything/code.py") is True


def test_a_file_above_every_project_stays(tmp_path):
    root = tmp_path / "m"
    (root / "one" / "pkg").mkdir(parents=True)
    (root / "one" / "pkg" / "core.py").write_text("x = 1\n")
    (root / "one" / "pyproject.toml").write_text('[tool.setuptools]\npackages = ["pkg"]\n')
    (root / "loose.py").write_text("x = 1\n")
    assert shipped.ships(_ask(root, ".py"), "loose.py") is True


def test_the_deepest_project_decides(tmp_path):
    root = tmp_path / "n"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "core.py").write_text("x = 1\n")
    (root / "pyproject.toml").write_text('[tool.setuptools]\npackages = ["pkg"]\n')
    (root / "inner" / "own").mkdir(parents=True)
    (root / "inner" / "own" / "code.py").write_text("y = 2\n")
    (root / "inner" / "pyproject.toml").write_text('[project]\nname = "inner"\n')
    got = _ask(root, ".py")
    assert shipped.ships(got, "inner/own/code.py") is True


# --- Node -------------------------------------------------------------------


def _node_tree(root: Path) -> Path:
    (root / "src").mkdir(parents=True)
    (root / "src" / "index.ts").write_text("export const x = 1\n")
    (root / "bench").mkdir()
    (root / "bench" / "run.ts").write_text("export const y = 2\n")
    return root


def test_a_tsconfig_is_not_read_because_it_names_the_wrong_set(tmp_path):
    """A tsconfig reader was written here and removed on 2026-11-15. `include` declares
    type-check scope, not shipped source: the TypeScript lane measured all 75 of its
    repositories and zod's own tsconfig includes the `bench` and `scripts` directories whose
    740 decision points opened this bead. A file that names the wrong set is worse than no
    file, because it answers with confidence."""
    root = _node_tree(tmp_path / "o")
    (root / "package.json").write_text('{"name": "x"}')
    (root / "tsconfig.json").write_text('{"include": ["src/**/*"]}')
    got = _only(root, ".ts")
    assert got["declared"] is False
    assert shipped.ships(_ask(root, ".ts"), "bench/run.ts") is True


def test_a_node_manifest_never_narrows_and_says_which_of_three_things_happened(tmp_path):
    """Nothing in a manifest names the source a project ships. `files`, `exports` and `main`
    all name the published tarball, which holds compiled JavaScript the audit already ignores.
    Reading them manufactured an answer twice: apache/echarts kept 1 source file of 605, and
    vite kept its `playground` while dropping 271 files under `packages/vite/src`.

    The three sentences stay apart because they are three facts. A manifest naming `dist` made
    a claim about the wrong thing; one with no `files` never made a claim at all."""
    named = _node_tree(tmp_path / "s")
    (named / "dist").mkdir()
    (named / "dist" / "index.js").write_text("module.exports = 1\n")
    (named / "package.json").write_text('{"name": "x", "files": ["dist"]}')
    got = _only(named, ".ts")
    assert got["declared"] is False
    assert "not the source it was compiled from" in got["by"]
    assert shipped.ships(_ask(named, ".ts"), "src/index.ts") is True

    quiet = _node_tree(tmp_path / "s2")
    (quiet / "package.json").write_text('{"name": "x"}')
    assert "declares no files" in _only(quiet, ".ts")["by"]


def test_exports_and_main_are_not_read_at_all(tmp_path):
    """They name the published artifact. Pointing back at source is coincidence, and acting on
    the coincidence is what emptied echarts."""
    root = _node_tree(tmp_path / "t")
    (root / "package.json").write_text(
        '{"name": "x", "exports": {".": "./src/index.ts"}, "main": "src/index.ts"}')
    got = _only(root, ".ts")
    assert got["declared"] is False
    assert "name the published artifact" in got["by"]


def test_every_workspace_package_gets_its_own_row(tmp_path):
    """The root manifest no longer answers for the packages below it. Node narrows nothing
    today, so every file stays, but each package is asked and counted on its own: the unit is
    the project whatever the arm concludes, and the row says how many were asked."""
    root = tmp_path / "u"
    (root / "packages" / "one" / "src").mkdir(parents=True)
    (root / "packages" / "one" / "src" / "a.ts").write_text("export const a = 1\n")
    (root / "packages" / "one" / "bench").mkdir()
    (root / "packages" / "one" / "bench" / "b.ts").write_text("export const b = 2\n")
    (root / "packages" / "one" / "package.json").write_text(
        '{"name": "one", "files": ["src"]}')
    (root / "package.json").write_text('{"name": "root", "private": true}')

    got = _ask(root, ".ts")
    assert got["declared"] == 0
    assert got["silent"] == 2
    assert shipped.ships(got, "packages/one/src/a.ts") is True
    assert shipped.ships(got, "packages/one/bench/b.ts") is True


def test_the_guard_asks_about_every_extension_the_language_writes(tmp_path):
    """It asked about `.ts` alone, so a directory of `.tsx` read as holding no source and the
    declaration above it was refused. Asked of the guard directly, because the Node arm no
    longer declares anything for it to guard."""
    root = tmp_path / "v"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.tsx").write_text("export const a = 1\n")
    assert shipped._holds_source(root, ("src",), shipped.NODE) is True
    assert shipped._holds_source(root, ("src",), (".ts",)) is False


# --- .NET -------------------------------------------------------------------


def _csproj(root: Path, where: str, body: str) -> None:
    (root / where).mkdir(parents=True, exist_ok=True)
    (root / where / f"{Path(where).name}.csproj").write_text(
        f"<Project><PropertyGroup>{body}</PropertyGroup></Project>")
    (root / where / "Thing.cs").write_text("class Thing {}\n")


def test_a_project_that_declares_shipping_ships_its_own_directory(tmp_path):
    root = tmp_path / "w"
    _csproj(root, "src/Product", "<IsShipping>true</IsShipping>")
    _csproj(root, "samples/Demo", "<IsShipping>false</IsShipping>")
    _csproj(root, "src/Quiet", "")

    got = _ask(root, ".cs")
    assert shipped.ships(got, "src/Product/Thing.cs") is True
    assert shipped.ships(got, "samples/Demo/Thing.cs") is False
    assert shipped.ships(got, "src/Quiet/Thing.cs") is True
    assert got["declared"] == 2 and got["silent"] == 1


def test_an_artifact_property_says_nothing_about_shipping(tmp_path):
    """`OutputType`, `PackageId` and `GeneratePackageOnBuild` name the artifact, not whether
    the product includes this project, which is the same defect as reading `main` in a Node
    manifest. `IsPackable` joined them on 2026-11-15, so `IsShipping` alone decides."""
    root = tmp_path / "wa"
    _csproj(root, "tools/Gen", "<OutputType>Exe</OutputType><PackageId>Gen</PackageId>")
    got = _ask(root, ".cs")
    assert got["declared"] == 0 and got["silent"] == 1
    assert shipped.ships(got, "tools/Gen/Thing.cs") is True


def test_is_shipping_decides_in_both_directions_and_is_packable_never_does(tmp_path):
    """Arcade's `IsShipping` says a project is part of the product. `IsPackable` says only
    that a NuGet package is produced, and a product project can be unpackable, so a project
    setting both is answered by `IsShipping` whichever way the two disagree.

    The old name of this test said `IsShipping` was asked BEFORE `IsPackable`. It is not asked
    before it; it is the only one asked."""
    root = tmp_path / "wb"
    _csproj(root, "src/Lib", "<IsShipping>true</IsShipping><IsPackable>false</IsPackable>")
    assert shipped.ships(_ask(root, ".cs"), "src/Lib/Thing.cs") is True

    other = tmp_path / "wb2"
    _csproj(other, "src/Lib", "<IsShipping>false</IsShipping><IsPackable>true</IsPackable>")
    _csproj(other, "src/Product", "<IsShipping>true</IsShipping>")
    assert shipped.ships(_ask(other, ".cs"), "src/Lib/Thing.cs") is False


def test_is_packable_says_nothing_about_shipping_and_the_row_says_why(tmp_path):
    """`IsPackable false` means this project produces no NuGet package, and every .NET
    application is unpackable, so reading it as "not shipped" removed every application for
    being an application. The C# lane's census settled it: 562 projects removed by
    `IsPackable` against 240 by `IsShipping`, which appears in five Arcade repositories.

    A reader who knows .NET expects `IsPackable false` to remove the project, so the row
    explains itself rather than leaving an absence to be inferred."""
    root = tmp_path / "x"
    _csproj(root, "src/Application", "<IsPackable>false</IsPackable>")
    _csproj(root, "src/Product", "<IsShipping>true</IsShipping>")
    got = _ask(root, ".cs")
    assert shipped.ships(got, "src/Application/Thing.cs") is True
    assert shipped.ships(got, "src/Product/Thing.cs") is True
    said = [one["by"] for one in got["projects"] if one["root"] == "src/Application"]
    assert "says nothing about IsShipping" in said[0]


def test_shipping_set_in_directory_build_props_is_the_projects_answer(tmp_path):
    """An Arcade repository sets this above the project, which is why yarp's libraries read as
    silent when only the `.csproj` was parsed."""
    root = tmp_path / "y"
    _csproj(root, "src/Lib", "")
    (root / "src" / "Directory.Build.props").write_text(
        "<Project><PropertyGroup><IsShipping>true</IsShipping></PropertyGroup></Project>")
    _csproj(root, "samples/Demo", "")
    (root / "samples" / "Directory.Build.props").write_text(
        "<Project><PropertyGroup><IsShipping>false</IsShipping></PropertyGroup></Project>")

    got = _ask(root, ".cs")
    assert shipped.ships(got, "src/Lib/Thing.cs") is True
    assert shipped.ships(got, "samples/Demo/Thing.cs") is False


def test_the_projects_own_file_beats_the_props_above_it(tmp_path):
    root = tmp_path / "z"
    _csproj(root, "src/Tool", "<IsShipping>false</IsShipping>")
    _csproj(root, "src/Product", "<IsShipping>true</IsShipping>")
    (root / "src" / "Directory.Build.props").write_text(
        "<Project><PropertyGroup><IsShipping>true</IsShipping></PropertyGroup></Project>")
    got = _ask(root, ".cs")
    assert shipped.ships(got, "src/Tool/Thing.cs") is False
    assert shipped.ships(got, "src/Product/Thing.cs") is True


# --- JVM --------------------------------------------------------------------


def test_maven_reads_its_source_directory_per_module(tmp_path):
    root = tmp_path / "aa"
    (root / "mod" / "src" / "main" / "java").mkdir(parents=True)
    (root / "mod" / "src" / "main" / "java" / "A.java").write_text("class A {}\n")
    (root / "mod" / "jmh").mkdir()
    (root / "mod" / "jmh" / "B.java").write_text("class B {}\n")
    (root / "mod" / "pom.xml").write_text("<project><build/></project>")

    got = _ask(root, ".java")
    assert got["projects"][0]["roots"] == ("mod/src/main/java",)
    assert shipped.ships(got, "mod/jmh/B.java") is False


def test_a_gradle_build_with_nothing_to_ask_keeps_every_file(tmp_path, monkeypatch):
    """The arm is on. A host with no wrapper and no gradle was not asked, which is not the
    same as a build that declared nothing, and either way every file stays."""
    root = tmp_path / "ab"
    root.mkdir()
    (root / "build.gradle.kts").write_text("plugins { java }\n")
    (root / "A.java").write_text("class A {}\n")
    monkeypatch.setattr(shipped.shutil, "which", lambda name: None)
    got = _ask(root, ".java")
    assert got["declared"] == 0
    assert "it was not asked" in got["by"]
    assert shipped.ships(got, "A.java") is True


def test_the_gradle_reader_refuses_when_there_is_nothing_to_ask(tmp_path, monkeypatch):
    root = tmp_path / "ac"
    root.mkdir()
    monkeypatch.setattr(shipped.shutil, "which", lambda name: None)
    got = shipped._gradle(root)
    assert got["declared"] is False
    assert "it was not asked" in got["by"]


def test_the_gradle_report_is_read_as_the_lists_it_prints(tmp_path):
    printed = ("main\n----\nJava sources: ['src/main/java', 'src/main/generated']\n"
               "\njmh\n---\nJava sources: ['src/jmh/java']\n")
    assert shipped._source_sets(printed) == ["src/main/java", "src/main/generated",
                                             "src/jmh/java"]


# --- the shared rules -------------------------------------------------------


def test_a_language_with_no_reader_keeps_everything(tmp_path):
    root = tmp_path / "ad"
    root.mkdir()
    (root / "main.go").write_text("package main\n")
    got = _ask(root, ".go")
    assert got["projects"] == ()
    assert "no reader for .go files" in got["by"]
    assert shipped.ships(got, "main.go") is True


def test_inside_matches_whole_components_only(tmp_path):
    assert shipped.inside("src/a.py", ("src",)) is True
    assert shipped.inside("srcgen/a.py", ("src",)) is False
    assert shipped.inside("a/src/b.py", ("src",)) is False
    assert shipped.inside("anything/at/all.py", ("",)) is True


def test_the_row_carries_the_counts_and_the_silent_projects(tmp_path):
    root = tmp_path / "ae"
    _csproj(root, "src/Product", "<IsShipping>true</IsShipping>")
    _csproj(root, "src/Quiet", "")
    row = shipped.disclosure(_ask(root, ".cs"))
    assert row["declared"] == 1
    assert row["silent"] == 1
    assert row["silent_projects"] == ["src/Quiet"]
