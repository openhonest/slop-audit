"""Each build file is asked what it ships, and a silent build says so rather than defaulting.

These tests cover `l1_analyzer.shipped` on its own. The scope rule that reads it, and the list
of indicators it moves, are measured in tests/test_scope_policy.py.

WHAT IS PINNED HERE, by hand. Each reader gets the smallest build file that declares a shipped
set in the way its tool documents, and the roots are written out in the assertion rather than
derived, so a change to a reader has to restate what the file means. Each reader also gets a
build file that declares nothing, and the answer carries `declared: False` with a sentence,
never an empty tuple that a caller could mistake for "ships nothing".
"""

from __future__ import annotations

from pathlib import Path

from l1_analyzer import shipped


def _find(repo: Path):
    """The file walk the scope reader hands in. Plain `rglob` here: these fixtures have no
    vendored directories, and a second copy of the ignore rule is what the real one avoids."""
    def find(pattern: str) -> list[Path]:
        return [one for one in repo.rglob(pattern) if one.is_file()]
    return find


def _ask(repo: Path, extension: str) -> shipped.Shipped:
    return shipped.declared_shipping(repo, extension, _find(repo))


def _python_tree(root: Path, pyproject: str, where: str = "pkg") -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text(pyproject)
    (root / where).mkdir(parents=True, exist_ok=True)
    (root / where / "core.py").write_text("x = 1\n")
    (root / "examples").mkdir(exist_ok=True)
    (root / "examples" / "demo.py").write_text("y = 2\n")
    return root


def test_setuptools_names_its_packages(tmp_path):
    repo = _python_tree(tmp_path / "a", '[tool.setuptools]\npackages = ["pkg"]\n')
    got = _ask(repo, ".py")
    assert got["declared"] is True
    assert got["roots"] == ("pkg",)
    assert "[tool.setuptools] packages" in got["by"]


def test_setuptools_find_names_the_directory_it_searches(tmp_path):
    repo = _python_tree(tmp_path / "b",
                        '[tool.setuptools.packages.find]\nwhere = ["src"]\n', where="src/pkg")
    got = _ask(repo, ".py")
    assert got["roots"] == ("src",)


def test_setuptools_package_dir_moves_the_package_onto_disk(tmp_path):
    """`packages = ["pkg"]` with `package-dir = {"" = "src"}` ships `src/pkg`, not `pkg`."""
    repo = _python_tree(tmp_path / "c",
                        '[tool.setuptools]\npackages = ["pkg"]\n\n'
                        '[tool.setuptools.package-dir]\n"" = "src"\n', where="src/pkg")
    got = _ask(repo, ".py")
    assert got["roots"] == ("src/pkg",)


def test_hatch_names_the_directories_in_its_wheel(tmp_path):
    repo = _python_tree(tmp_path / "d",
                        '[tool.hatch.build.targets.wheel]\npackages = ["src/pkg"]\n',
                        where="src/pkg")
    got = _ask(repo, ".py")
    assert got["roots"] == ("src/pkg",)


def test_poetry_joins_include_to_from(tmp_path):
    repo = _python_tree(tmp_path / "e",
                        '[tool.poetry]\nname = "x"\npackages = [{include = "pkg", from = "src"}]\n',
                        where="src/pkg")
    got = _ask(repo, ".py")
    assert got["roots"] == ("src/pkg",)


def test_flit_ships_the_one_module_it_names(tmp_path):
    repo = _python_tree(tmp_path / "f", '[tool.flit.module]\nname = "pkg"\n')
    got = _ask(repo, ".py")
    assert got["roots"] == ("pkg",)


def test_setup_cfg_answers_when_there_is_no_pyproject(tmp_path):
    root = tmp_path / "g"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "core.py").write_text("x = 1\n")
    (root / "setup.cfg").write_text("[options]\npackages = pkg\n")
    got = _ask(root, ".py")
    assert got["declared"] is True
    assert got["roots"] == ("pkg",)
    assert "setup.cfg" in got["by"]


def test_a_pyproject_that_declares_no_packages_declares_nothing(tmp_path):
    """PEP 621 metadata is not a layout. A project naming itself and nothing else has told us
    its name, which is not an answer to what it ships."""
    repo = _python_tree(tmp_path / "h", '[project]\nname = "x"\nversion = "0"\n')
    got = _ask(repo, ".py")
    assert got["declared"] is False
    assert got["roots"] == ()
    assert "declares no packages" in got["by"]


def test_a_repository_with_no_build_file_declares_nothing(tmp_path):
    root = tmp_path / "i"
    root.mkdir()
    (root / "loose.py").write_text("x = 1\n")
    got = _ask(root, ".py")
    assert got["declared"] is False
    assert "no pyproject.toml, setup.cfg or setup.py" in got["by"]


def test_a_declaration_holding_no_source_is_refused_and_says_so(tmp_path):
    """THE GUARD THAT KEEPS A MANIFEST FROM DELETING A COLUMN. A build that names a directory
    holding none of this language's source has declared something we cannot map back to source.
    Honouring it would bucket out every file in the repository."""
    root = tmp_path / "j"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "core.py").write_text("x = 1\n")
    (root / "pyproject.toml").write_text('[tool.setuptools]\npackages = ["gone"]\n')
    got = _ask(root, ".py")
    assert got["declared"] is False
    assert "no .py source lives there" in got["by"]


def test_a_node_manifest_names_the_files_it_publishes(tmp_path):
    root = tmp_path / "k"
    (root / "src").mkdir(parents=True)
    (root / "src" / "index.ts").write_text("export const x = 1\n")
    (root / "bench").mkdir()
    (root / "bench" / "run.ts").write_text("export const y = 2\n")
    (root / "package.json").write_text('{"name": "x", "files": ["src"]}')
    got = _ask(root, ".ts")
    assert got["roots"] == ("src",)
    assert shipped.inside("bench/run.ts", got["roots"]) is False


def test_a_node_manifest_falls_to_exports_then_main(tmp_path):
    root = tmp_path / "l"
    (root / "lib").mkdir(parents=True)
    (root / "lib" / "index.js").write_text("module.exports = 1\n")
    (root / "package.json").write_text(
        '{"name": "x", "exports": {".": {"import": "./lib/index.js"}}}')
    assert _ask(root, ".js")["roots"] == ("lib",)
    (root / "package.json").write_text('{"name": "x", "main": "lib/index.js"}')
    assert _ask(root, ".js")["roots"] == ("lib",)


def test_a_node_manifest_publishing_only_built_output_declares_nothing(tmp_path):
    """A package that publishes `dist/` has named its artifact, not its source."""
    root = tmp_path / "m"
    (root / "src").mkdir(parents=True)
    (root / "src" / "index.ts").write_text("export const x = 1\n")
    (root / "package.json").write_text('{"name": "x", "files": ["dist"]}')
    got = _ask(root, ".ts")
    assert got["declared"] is False
    assert "no .ts source lives there" in got["by"]


def test_a_project_that_declares_packaging_is_the_shipped_set(tmp_path):
    root = tmp_path / "n"
    (root / "src" / "Product").mkdir(parents=True)
    (root / "src" / "Product" / "Product.csproj").write_text(
        "<Project><PropertyGroup><PackageId>Product</PackageId></PropertyGroup></Project>")
    (root / "src" / "Product" / "Thing.cs").write_text("class Thing {}\n")
    (root / "samples" / "Demo").mkdir(parents=True)
    (root / "samples" / "Demo" / "Demo.csproj").write_text(
        "<Project><PropertyGroup><IsPackable>false</IsPackable></PropertyGroup></Project>")
    (root / "samples" / "Demo" / "Demo.cs").write_text("class Demo {}\n")
    got = _ask(root, ".cs")
    assert got["declared"] is True
    assert got["roots"] == ("src/Product",)
    assert shipped.inside("samples/Demo/Demo.cs", got["roots"]) is False


def test_csproj_files_that_say_nothing_either_way_are_counted_in_the_sentence(tmp_path):
    root = tmp_path / "o"
    (root / "a").mkdir(parents=True)
    (root / "a" / "a.csproj").write_text(
        "<Project><PropertyGroup><PackageId>A</PackageId></PropertyGroup></Project>")
    (root / "a" / "a.cs").write_text("class A {}\n")
    (root / "b").mkdir()
    (root / "b" / "b.csproj").write_text("<Project><PropertyGroup/></Project>")
    (root / "b" / "b.cs").write_text("class B {}\n")
    got = _ask(root, ".cs")
    assert "1 of 2 .csproj files declare packaging, 1 say nothing either way" in got["by"]


def test_maven_reads_its_source_directory_and_falls_to_mavens_own_default(tmp_path):
    root = tmp_path / "p"
    (root / "src" / "main" / "java").mkdir(parents=True)
    (root / "src" / "main" / "java" / "A.java").write_text("class A {}\n")
    (root / "pom.xml").write_text("<project><build/></project>")
    assert _ask(root, ".java")["roots"] == ("src/main/java",)
    (root / "custom").mkdir()
    (root / "custom" / "B.java").write_text("class B {}\n")
    (root / "pom.xml").write_text(
        "<project><build><sourceDirectory>custom</sourceDirectory></build></project>")
    assert _ask(root, ".java")["roots"] == ("custom",)


def test_a_language_with_no_reader_says_there_is_no_reader(tmp_path):
    root = tmp_path / "q"
    root.mkdir()
    (root / "main.go").write_text("package main\n")
    got = _ask(root, ".go")
    assert got["declared"] is False
    assert got["by"] == "no reader for .go files"


def test_inside_matches_whole_components_only(tmp_path):
    """`src` must not claim `srcgen`, which a string prefix would."""
    assert shipped.inside("src/a.py", ("src",)) is True
    assert shipped.inside("src", ("src",)) is True
    assert shipped.inside("srcgen/a.py", ("src",)) is False
    assert shipped.inside("a/src/b.py", ("src",)) is False


def test_the_gradle_reader_refuses_when_there_is_nothing_to_ask(tmp_path, monkeypatch):
    """A Gradle build with no wrapper and no gradle on PATH is unasked, not empty."""
    root = tmp_path / "r"
    root.mkdir()
    (root / "build.gradle.kts").write_text("plugins { java }\n")
    (root / "A.java").write_text("class A {}\n")
    monkeypatch.setattr(shipped.shutil, "which", lambda name: None)
    got = _ask(root, ".java")
    assert got["declared"] is False
    assert "it was not asked" in got["by"]


def test_the_gradle_report_is_read_as_the_lists_it_prints(tmp_path):
    printed = ("main\n----\nJava sources: ['src/main/java', 'src/main/generated']\n"
               "\njmh\n---\nJava sources: ['src/jmh/java']\n")
    assert shipped._source_sets(printed) == ["src/main/java", "src/main/generated",
                                             "src/jmh/java"]
