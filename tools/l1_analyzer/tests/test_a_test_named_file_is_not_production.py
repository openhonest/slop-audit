"""A test-named file is not production code, whatever directory it sits in.

`_bucket_reason` asked only whether a path COMPONENT was named test or tests, so a file named
like a test sitting anywhere else was audited as production code. That moves the production
denominator of L1.15, L1.17, L1.18 and L1.19 in all nine languages, and measured across the
Python lane's 55 repositories on 2026-11-14 it was 3,590 test-named .py files inside 73,925
production files: 4.9 per cent, with Significant-Gravitas/AutoGPT at 46.1 per cent of its own
production denominator and keras-team/keras at 32.1.

One shape per scenario below, each taken from a real repository, and the assertion is the bucket
rather than a count, because the bucket is the decision and the count is its consequence.
"""

from __future__ import annotations

from pathlib import Path

from l1_analyzer.scope import PRODUCTION, _bucket_reason, _repo_has_packages, is_test_file


def bucket(repo: Path, relative: str) -> str | None:
    """The reason this file is scoped out of the production audit, or None to keep it."""
    return _bucket_reason(repo / relative, repo, _repo_has_packages(repo), PRODUCTION)


def a_tree(root: Path) -> Path:
    """One repository holding each shape the lane's sweep found."""
    (root / "pkg").mkdir()
    (root / "pkg" / "__init__.py").write_text("")
    # 1. Beside the module it tests. 3,346 of the lane's 3,590 look like this, which is
    #    ordinary Python layout, because pytest collects test_*.py wherever it sits.
    (root / "pkg" / "account.py").write_text("def post():\n    return 1\n")
    (root / "pkg" / "test_account.py").write_text(
        "import pytest\n\nfrom pkg.account import post\n\n\ndef test_post():\n"
        "    assert post() == 1\n")
    # 2. Under a directory with test in its name but not exactly test or tests.
    #    keras-team/keras writes integration_tests/dataset_tests/boston_housing_test.py.
    (root / "integration_tests").mkdir()
    (root / "integration_tests" / "boston_housing_test.py").write_text(
        "def test_loads():\n    assert True\n")
    # 3. A CI script under a dot directory. pytorch and AutoGPT between them hold 33.
    (root / ".github").mkdir()
    (root / ".github" / "scripts").mkdir()
    (root / ".github" / "scripts" / "test_cherry_pick.py").write_text("x = 1\n")
    (root / ".github" / "scripts" / "release_notes.py").write_text("x = 1\n")
    # 4. Production code whose name merely begins with something test-like. These must stay,
    #    and they are why the name rule is the tight one it is rather than a prefix match.
    (root / "pkg" / "testing_utils.py").write_text("def helper():\n    return 2\n")
    (root / "pkg" / "tester.py").write_text("def run():\n    return 3\n")
    (root / "pkg" / "latest.py").write_text("def newest():\n    return 4\n")
    # 4b. Production code named like a test which holds no test. Our own package has two:
    #     `l1_analyzer/lang_spec.py` ends in `_spec` and `l1_analyzer/test_regions.py` begins
    #     with `test_`, and jax ships `jax/_src/test_util.py` as a public API for its users to
    #     test their own code. A rule reading the name alone took all three out of the
    #     production tree, which is the same error as counting a test file as production
    #     pointing the other way.
    (root / "pkg" / "test_util.py").write_text(
        "def assert_trees_close(a, b):\n    return a == b\n")
    (root / "pkg" / "lang_spec.py").write_text("TABLE = {\"python\": 1}\n")
    # 4d. A production script that declares a function named like a test and RETURNS something.
    #     `scripts/test_inventory.py` writes this repository's own test register and declares
    #     `def test_names() -> list[str]`. pytest ignores whatever a test returns, so a
    #     declaration carrying a return annotation is not one.
    (root / "pkg" / "test_inventory.py").write_text(
        "def test_names() -> list[str]:\n    return [\"a\"]\n")
    # 4c. And a production module whose subject IS tests, so its prose names a framework.
    #     `test_regions.py` explains `#[cfg(test)] mod tests { ... }` in its docstring.
    (root / "pkg" / "test_regions.py").write_text(
        '"""Rust writes its tests inline, as `#[cfg(test)] mod tests { ... }`.\n\n'
        '    227 test modules were written that way, and a bare `#[test]` elsewhere.\n'
        '"""\n\n\nMARKERS = ("#[cfg(test)]", "#[test]")\n')
    # 5. A corroborated test directory, which is the arm that already worked.
    (root / "tests").mkdir()
    (root / "tests" / "test_post.py").write_text("def test_post():\n    assert True\n")
    (root / "tests" / "helpers.py").write_text("x = 1\n")
    return root


def test_a_test_named_file_beside_the_module_it_tests_is_not_production(tmp_path):
    root = a_tree(tmp_path)
    assert bucket(root, "pkg/test_account.py") == "test-file"
    assert bucket(root, "pkg/account.py") is None


def test_a_test_named_file_under_a_differently_named_directory_is_not_production(tmp_path):
    """integration_tests is not `tests`, so the directory arm never fired on it."""
    root = a_tree(tmp_path)
    assert bucket(root, "integration_tests/boston_housing_test.py") == "test-file"


def test_a_script_under_a_dot_directory_is_not_production(tmp_path):
    """Both of them: the one named like a test, and the one not named like a test."""
    root = a_tree(tmp_path)
    assert bucket(root, ".github/scripts/test_cherry_pick.py") == "dot-directory"
    assert bucket(root, ".github/scripts/release_notes.py") == "dot-directory"


def test_a_name_that_merely_begins_like_a_test_stays_production(tmp_path):
    """The rule is tight on purpose. `testing_utils.py` does not start with `test_`, `tester.py`
    does not either, and `latest.py` ends with "test" only once lowercased, which is why the
    stem arm reads the original casing."""
    root = a_tree(tmp_path)
    for name in ("pkg/testing_utils.py", "pkg/tester.py", "pkg/latest.py"):
        assert bucket(root, name) is None, name
        assert is_test_file(Path(name)) is False, name


def test_a_corroborated_test_directory_still_reports_the_directory(tmp_path):
    """The arm that already worked keeps its own reason, so the data moves only for the files
    the new arm adds and a reader can tell the two apart."""
    root = a_tree(tmp_path)
    assert bucket(root, "tests/test_post.py") == "tests"
    assert bucket(root, "tests/helpers.py") == "tests"


def test_the_one_answer_is_asked_of_every_caller():
    """Three copies of this question until 2026-11-14, and L1.8 read one of them while the
    production scope read another. The copy that set the L1.19 denominator never looked at the
    file name."""
    from l1_analyzer import git_indicators, thread_surface

    assert not hasattr(git_indicators, "_is_test_file")
    assert not hasattr(thread_surface, "_is_test_file")
    assert git_indicators.is_test_file is is_test_file
    assert thread_surface.is_test_file is is_test_file


def test_a_test_named_file_that_holds_no_test_stays_production(tmp_path):
    """A name alone does not decide, and this package proved it on itself.

    `l1_analyzer/lang_spec.py` ends in `_spec`, `l1_analyzer/test_regions.py` begins with
    `test_`, and both are production modules of the analyzer. jax ships `jax/_src/test_util.py`
    as a public API for its users' own tests. The name arm is therefore corroborated the same
    way a suspiciously named directory is: by what the file holds.
    """
    root = a_tree(tmp_path)
    for name in ("pkg/test_util.py", "pkg/lang_spec.py", "pkg/test_inventory.py"):
        assert bucket(root, name) is None, name


def test_a_production_module_whose_subject_is_tests_stays_production(tmp_path):
    """`test_regions.py` explains `#[cfg(test)] mod tests` in its docstring, and a head scan
    that believed a marker anywhere found it there and dropped the module. A marker counts only
    on a line that reads as code, because prose opens with a word or a number."""
    root = a_tree(tmp_path)
    assert bucket(root, "pkg/test_regions.py") is None


def test_this_package_keeps_its_own_production_modules(tmp_path):
    """The rule asked of the analyzer's own tree, which is where both false positives were
    found. `_build.py` is generated and is the only module scoped out."""
    from l1_analyzer import scope as scope_module

    package = Path(scope_module.__file__).parent
    repo = package.parent.parent.parent
    dropped = {path.name: bucket(repo, str(path.relative_to(repo)))
               for path in sorted(package.glob("*.py"))}
    assert {name: why for name, why in dropped.items() if why} == {"_build.py": "generated"}
