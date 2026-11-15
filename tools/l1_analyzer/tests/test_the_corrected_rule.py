"""Unobserved splits two ways, and only one of them refuses.

The first version of L1.19's rule refused whenever the collector had not instrumented the whole
production tree. It held two different facts under one word, and the C# lane measured the cost:
52 of the 58 repositories it could decide would have refused and the column would have emptied.

The corrected rule, which all four lanes now carry:

  a point in a module nothing in the test tree reaches counts as UNEXERCISED and the row
  publishes, because the project never put it within reach of a test and that is the finding
  L1.19 is best placed to make;

  a point in a module a test DOES reach, which still produced no report, is this harness
  failing, and only that refuses.

LMAX-Exchange/disruptor is the case that proved the old rule wrong in this lane. It is one
Gradle project whose `examples` source set no test reaches, and its row read "39/80 decision
points exercised over the 45.2 per cent of the production tree the collector observed" when it
should have published a share. So the fixtures below are built per source set and per module,
not per project.

Nothing here reads a directory name and draws a conclusion. `samples` in the Gradle fixture
below is reached BY ITS BUILD and is therefore in reach; `examples` is not reached and is
therefore out of it. The name carries no weight either way, which is the point.
"""

from __future__ import annotations

import os
from collections import Counter
from pathlib import Path

from l1_analyzer import java_decisions, java_reach

ONE_IF = """package fx;

public class {name} {{
    public int pick(int n) {{
        if (n > 0) {{ return 1; }}
        return 0;
    }}
}}
"""


def _write(root: Path, files: dict[str, str]) -> Path:
    for where, body in files.items():
        target = root / where
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body)
    return root


# --- Maven: a module no test module depends on ----------------------------------------

def a_maven_tree(root: Path) -> Path:
    """Three modules. `core` is depended on by `app`, which holds the tests. `orphan` is in the
    reactor and nothing depends on it, so no test reaches it."""
    def pom(artifact: str, extra: str = "") -> str:
        return (f'<project><modelVersion>4.0.0</modelVersion><groupId>fx</groupId>'
                f'<artifactId>{artifact}</artifactId><version>0</version>{extra}</project>')
    return _write(root, {
        "pom.xml": ('<project><modelVersion>4.0.0</modelVersion><groupId>fx</groupId>'
                    '<artifactId>root</artifactId><version>0</version><modules>'
                    '<module>core</module><module>app</module><module>orphan</module>'
                    '</modules></project>'),
        "core/pom.xml": pom("core"),
        "core/src/main/java/fx/Core.java": ONE_IF.format(name="Core"),
        "app/pom.xml": pom("app", "<dependencies><dependency><groupId>fx</groupId>"
                                  "<artifactId>core</artifactId></dependency></dependencies>"),
        "app/src/main/java/fx/App.java": ONE_IF.format(name="App"),
        "app/src/test/java/fx/AppTest.java": "package fx;\nclass AppTest {}\n",
        "orphan/pom.xml": pom("orphan"),
        "orphan/src/main/java/fx/Orphan.java": ONE_IF.format(name="Orphan"),
    })


def test_a_maven_module_no_test_module_depends_on_is_out_of_reach(tmp_path):
    """core and app are reachable from app's tests; orphan is not. Counted by hand."""
    root = a_maven_tree(tmp_path)
    points = java_decisions.enumerate_points(root)
    assert points.total == 3
    reach = java_reach.reachable_files(
        root, [{"system": "maven", "root": root}], [tmp_path / "holder"], points.by_file)
    assert reach is not None
    assert sorted(reach) == ["app/src/main/java/fx/App.java",
                             "core/src/main/java/fx/Core.java"]


def test_the_orphan_module_counts_against_the_project_rather_than_refusing(tmp_path):
    """One point exercised, one unobserved but out of reach, and the row publishes.

    The trace mentions only core, and app is reachable, so app would refuse. Here the trace
    mentions both reachable files and only the orphan is missing, which is the project's own
    structure and not our gap."""
    root = a_maven_tree(tmp_path)
    points = java_decisions.enumerate_points(root)
    trace = {
        "fx/Core.java": {5: (4, 0)},
        "fx/App.java": {5: (4, 1)},
    }
    share = java_decisions.intersect(points, trace, java_reach.reachable_files(
        root, [{"system": "maven", "root": root}], [tmp_path / "holder"], points.by_file))
    assert java_decisions.publishable(share)
    assert (share.exercised, share.total, share.unexercised_out_of_reach) == (1, 3, 1)
    assert java_decisions.share_of_the_tree(share) == 33.3


def test_a_reachable_file_with_no_report_still_refuses(tmp_path):
    """The other half of the rule. app is reached by its own tests and nothing watched it."""
    root = a_maven_tree(tmp_path)
    points = java_decisions.enumerate_points(root)
    share = java_decisions.intersect(points, {"fx/Core.java": {5: (4, 0)}},
                                     java_reach.reachable_files(
                                         root, [{"system": "maven", "root": root}],
                                         [tmp_path / "holder"], points.by_file))
    assert not java_decisions.publishable(share)
    assert share.ours_unobserved == ("app/src/main/java/fx/App.java",)
    assert share.unexercised_out_of_reach == 1


# --- Gradle: a source set no test task's classpath carries ----------------------------

def a_gradle_tree(root: Path) -> Path:
    """One project, three source sets: main, examples and samples. This is disruptor's shape."""
    return _write(root, {
        "settings.gradle": "rootProject.name = 'fx'\n",
        "build.gradle": "plugins { id 'java' }\n",
        "src/main/java/fx/Main.java": ONE_IF.format(name="Main"),
        "src/examples/java/fx/Example.java": ONE_IF.format(name="Example"),
        "src/samples/java/fx/Sample.java": ONE_IF.format(name="Sample"),
        "src/test/java/fx/MainTest.java": "package fx;\nclass MainTest {}\n",
    })


def _recorded(holder: Path, root: Path, entries: list[str]) -> Path:
    """The classpath file the Gradle init script writes, with these entries."""
    where = holder / "test-classpaths"
    where.mkdir(parents=True, exist_ok=True)
    (where / "_test.txt").write_text(
        os.pathsep.join(str(root / one) for one in entries))
    return holder


def test_a_gradle_source_set_no_test_classpath_carries_is_out_of_reach(tmp_path):
    """main and samples are on the test task's classpath; examples is not.

    The names carry no weight: `samples` is in reach because the build put its output on the
    test classpath, and `examples` is out of reach because the build did not."""
    root = a_gradle_tree(tmp_path / "repo")
    holder = _recorded(tmp_path / "holder", root,
                       ["build/classes/java/main", "build/classes/java/samples",
                        "build/classes/java/test"])
    points = java_decisions.enumerate_points(root)
    assert points.total == 3
    reach = java_reach.reachable_files(
        root, [{"system": "gradle", "root": root}], [holder], points.by_file)
    assert sorted(reach) == ["src/main/java/fx/Main.java", "src/samples/java/fx/Sample.java"]


def test_the_unreached_source_set_counts_against_the_project(tmp_path):
    """Two of three points exercised, the third out of reach, and the row publishes."""
    root = a_gradle_tree(tmp_path / "repo")
    holder = _recorded(tmp_path / "holder", root,
                       ["build/classes/java/main", "build/classes/java/samples"])
    points = java_decisions.enumerate_points(root)
    trace = {"fx/Main.java": {5: (4, 0)}, "fx/Sample.java": {5: (4, 0)}}
    share = java_decisions.intersect(points, trace, java_reach.reachable_files(
        root, [{"system": "gradle", "root": root}], [holder], points.by_file))
    assert java_decisions.publishable(share)
    assert (share.exercised, share.total, share.unexercised_out_of_reach) == (2, 3, 1)
    assert java_decisions.share_of_the_tree(share) == 66.7


def test_a_gradle_run_that_recorded_no_classpath_leaves_reach_unknown(tmp_path):
    """No record, no answer, and the row says so rather than guessing either way."""
    root = a_gradle_tree(tmp_path / "repo")
    points = java_decisions.enumerate_points(root)
    reach = java_reach.reachable_files(
        root, [{"system": "gradle", "root": root}], [tmp_path / "empty"], points.by_file)
    assert reach is None
    share = java_decisions.intersect(points, {"fx/Main.java": {5: (4, 0)}}, reach)
    assert share.reach_unknown
    assert not java_decisions.publishable(share)


def test_every_unobserved_file_is_ours_when_reach_is_unknown(tmp_path):
    """Unknown reach puts every unobserved file on our side, which is the safe direction: it
    refuses rather than scoring code against a project we could not place."""
    points = java_decisions.Points(
        {"a/A.java": Counter({1: 1}), "b/B.java": Counter({1: 1})}, 2, 0)
    share = java_decisions.intersect(points, {}, None)
    assert share.ours_unobserved == ("a/A.java", "b/B.java")
    assert share.unexercised_out_of_reach == 0
