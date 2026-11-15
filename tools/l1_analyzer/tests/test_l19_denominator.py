"""L1.19's denominator is our enumeration of the production tree, not the collector's set.

PREREGISTRATION.md line 117: "(a) enumerate all dispatch tables, match statements, and
enum-driven branches in the production tree; (b) count the total number of distinct
keys/arms/variants; (c) run the test suite with branch-level tracing; (d) count how many of
those keys/arms/variants were exercised. The ratio (d)/(b) is the decision-space coverage."

The reading took (d) and (b) from coverlet's own `branches-covered` and `branches-valid`, so the
denominator was whatever coverlet had been told to instrument and a narrow coverage config
raised a project's grade.

THE NUMBERS BELOW COME FROM A TREE WHOSE ANSWER WAS WORKED OUT BY HAND, at
/mnt/bigdisk/tmp/l19-fixture on 2026-11-14, and then from the analyzer over that tree. Three
production projects and one test project. `Touched` holds five decision points: an `if` on line
6, three `switch_expression_arm`s all on line 7, and an `if` on line 12. `Untouched` and
`Orphan` hold one `if` each. Seven in all. Two tests call `Touched.Gate.Pick` with -1 and 0.

coverlet reported, for Touched/Code.cs: line 6 hits 4 condition-coverage "100% (2/2)", line 7
hits 2 "25% (1/4)", line 12 hits 0 "0% (0/2)". Untouched was reported with every line at zero
hits, because the test project references it and no test calls it. Orphan appeared in no report
at all, because nothing references it and it never reached the test output directory.

So, by hand: 1 point exercised on line 6; on line 7, one of four branch outcomes covered bounds
three arms at one; nothing on line 12; nothing in Untouched. Two of seven. With Orphan
unreferenced, six of the seven points were observed and the reading must refuse.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from l1_analyzer import dotnet_decisions as dd

REPO = Path("/repo")

# What coverlet wrote for the fixture, cut to the three classes and the lines that matter. Kept
# as text rather than as a file, because `_reports_of` reads the reports inside the lifetime of
# the temporary directory they land in and hands their text on.
TOUCHED_AND_UNTOUCHED = """<?xml version="1.0" encoding="utf-8"?>
<coverage line-rate="0.3333" branch-rate="0.3" lines-covered="4" lines-valid="12"
          branches-covered="3" branches-valid="10">
  <sources><source>/repo/</source></sources>
  <packages>
    <package name="Touched">
      <classes>
        <class name="Touched.Gate" filename="Touched/Code.cs">
          <lines>
            <line number="6" hits="4" branch="True" condition-coverage="100% (2/2)" />
            <line number="7" hits="2" branch="True" condition-coverage="25% (1/4)" />
            <line number="12" hits="0" branch="True" condition-coverage="0% (0/2)" />
          </lines>
        </class>
        <class name="Touched.Gate" filename="Touched/Code.cs">
          <lines>
            <line number="6" hits="4" branch="True" condition-coverage="100% (2/2)" />
            <line number="7" hits="2" branch="True" condition-coverage="25% (1/4)" />
            <line number="12" hits="0" branch="True" condition-coverage="0% (0/2)" />
          </lines>
        </class>
      </classes>
    </package>
    <package name="Untouched">
      <classes>
        <class name="Untouched.Gate" filename="Untouched/Code.cs">
          <lines>
            <line number="6" hits="0" branch="True" condition-coverage="0% (0/2)" />
          </lines>
        </class>
      </classes>
    </package>
  </packages>
</coverage>
"""

ORPHAN_TOO = TOUCHED_AND_UNTOUCHED.replace(
    "    </package>\n  </packages>",
    """    </package>
    <package name="Orphan">
      <classes>
        <class name="Orphan.Gate" filename="Orphan/Code.cs">
          <lines>
            <line number="6" hits="0" branch="True" condition-coverage="0% (0/2)" />
          </lines>
        </class>
      </classes>
    </package>
  </packages>""")

FIXTURE = dd.Points(
    by_file={"Touched/Code.cs": Counter({6: 1, 7: 3, 12: 1}),
             "Untouched/Code.cs": Counter({6: 1}),
             "Orphan/Code.cs": Counter({6: 1}),
             "Suite/Tests.cs": Counter()},
    total=7, files_unreadable=0)


# The production files the enumeration found. A report's filename is matched against this set
# rather than joined onto the repository, because coverlet's `<sources>` and filename pair varies
# and one of the pairs it writes joins onto a repository path that names nothing. See `_relative`.
KNOWN = frozenset(FIXTURE.by_file)

ALL_THREE = frozenset({"Touched/Code.cs", "Untouched/Code.cs", "Orphan/Code.cs",
                       "Suite/Tests.cs"})
NOT_ORPHAN = frozenset({"Touched/Code.cs", "Untouched/Code.cs", "Suite/Tests.cs"})


def test_a_line_holding_three_arms_counts_the_branches_the_trace_covered():
    """One of four branch outcomes covered on line 7 bounds its three arms at one exercised.

    The line having run is not three arms having run, and counting the line would have made a
    `switch` of any width read as fully exercised the moment one arm fired."""
    share = dd.intersect(FIXTURE, dd.trace_of_texts([ORPHAN_TOO], REPO, KNOWN), ALL_THREE)
    assert share.exercised == 2
    assert share.total == 7


def test_everything_observed_publishes_a_share_over_the_tree():
    share = dd.intersect(FIXTURE, dd.trace_of_texts([ORPHAN_TOO], REPO, KNOWN), ALL_THREE)
    assert dd.publishable(share)
    assert share.ours_unobserved == ()
    assert share.unexercised_out_of_reach == 0
    assert dd.share_of_the_tree(share) == 28.6


def test_a_point_no_test_reaches_counts_against_the_project_and_publishes():
    """THE RULE, adopted across all four languages on 2026-11-14. Orphan is referenced by
    nothing, so no test could ever have exercised it. That is the project's own structure and
    what the pre-registration asks us to count, so its point stays in the denominator, counts as
    unexercised, and the row publishes.

    The rule this replaced refused on any unobserved point, and a census of the 75 C#
    repositories found it refused 52 of the 58 whose project graph could be followed."""
    share = dd.intersect(FIXTURE, dd.trace_of_texts([TOUCHED_AND_UNTOUCHED], REPO, KNOWN), NOT_ORPHAN)
    assert dd.publishable(share)
    assert share.exercised == 2
    assert share.total == 7
    assert share.unexercised_out_of_reach == 1
    assert share.ours_unobserved == ()
    assert dd.share_of_the_tree(share) == 28.6


def test_a_point_a_test_does_reach_and_no_report_mentions_refuses():
    """The other half of the same rule. Orphan IS referenced here and still appeared in no
    report, so something of ours did not happen: a build that did not complete, an assembly the
    collector skipped, a report that never arrived. That is not the project's doing and the row
    refuses."""
    share = dd.intersect(FIXTURE, dd.trace_of_texts([TOUCHED_AND_UNTOUCHED], REPO, KNOWN), ALL_THREE)
    assert not dd.publishable(share)
    assert share.ours_unobserved == ("Orphan/Code.cs",)
    assert share.unexercised_out_of_reach == 0


def test_a_graph_we_cannot_follow_refuses_rather_than_guessing():
    """A project reference built from an MSBuild property this reader does not evaluate. The two
    facts above cannot be told apart, so neither is claimed. 17 of the 75 C# repositories are in
    this state, among them dotnet/runtime, dotnet/roslyn, dotnet/wpf, mono/mono and
    reactiveui/ReactiveUI."""
    share = dd.intersect(FIXTURE, dd.trace_of_texts([TOUCHED_AND_UNTOUCHED], REPO, KNOWN), None)
    assert share.reach_unknown
    assert not dd.publishable(share)
    assert share.ours_unobserved == ("Orphan/Code.cs",)


def test_a_referenced_file_no_test_touches_counts_against_the_project():
    """Untouched is instrumented and reported with zero hits, which is the finding. Its point
    stays in the denominator and out of the numerator."""
    share = dd.intersect(FIXTURE, dd.trace_of_texts([ORPHAN_TOO], REPO, KNOWN), ALL_THREE)
    assert share.exercised == 2
    assert dd.publishable(share)


def test_a_class_listed_twice_is_not_counted_twice():
    """coverlet lists a class once per module it instrumented and the fixture's own report
    carries Touched.Gate twice. Summing would double every hit."""
    trace = dd.trace_of_texts([ORPHAN_TOO], REPO, KNOWN)
    assert trace["Touched/Code.cs"][6] == (4, 2)
    assert trace["Touched/Code.cs"][7] == (2, 1)


def test_the_branch_fraction_is_read_from_the_condition_coverage_attribute():
    assert dd.covered_branches("25% (1/4)") == 1
    assert dd.covered_branches("100% (2/2)") == 2
    assert dd.covered_branches("0% (0/2)") == 0
    assert dd.covered_branches(None) is None
    assert dd.covered_branches("") is None


def test_a_hit_line_with_no_branch_data_counts_one_point_and_not_all_of_them():
    """A statement line coverlet gave no condition-coverage for. The evidence is that something
    on the line ran, which is one point, and counting every point on it would be a guess."""
    points = dd.Points(by_file={"a.cs": Counter({3: 4})}, total=4, files_unreadable=0)
    text = ('<coverage><sources><source>/repo/</source></sources><packages><package name="A">'
            '<classes><class name="A" filename="a.cs"><lines>'
            '<line number="3" hits="7" branch="False" />'
            '</lines></class></classes></package></packages></coverage>')
    share = dd.intersect(points, dd.trace_of_texts([text], REPO, frozenset({"a.cs"})),
                         frozenset({"a.cs"}))
    assert share.exercised == 1


def test_a_tree_with_no_decision_point_in_a_file_does_not_make_it_unobserved():
    """Suite/Tests.cs holds no decision point, so whether a report mentions it says nothing."""
    share = dd.intersect(FIXTURE, dd.trace_of_texts([ORPHAN_TOO], REPO, KNOWN), ALL_THREE)
    assert "Suite/Tests.cs" not in share.ours_unobserved


def test_a_test_project_is_found_by_its_property_and_its_packages_as_well_as_its_name():
    """This fixture's test project is called Suite. Read by name alone nothing in that tree was
    a test project, nothing was reachable, and every point would have counted as out of reach."""
    assert dd.holds_tests("Suite.csproj", '<PackageReference Include="xunit" Version="2" />')
    assert dd.holds_tests("Thing.csproj", "<IsTestProject>true</IsTestProject>")
    assert dd.holds_tests("Acme.Tests.csproj", "<Project/>")
    assert not dd.holds_tests("Acme.csproj", "<Project/>")


def test_a_filename_relative_to_the_filesystem_root_is_still_matched():
    """coverlet wrote `<source>/</source>` and `filename="mnt/bigdisk/tmp/.../lib/Classify.cs"`
    for the analyzer's own two-project fixture: the absolute path with its leading slash taken
    off. Joined onto the repository that names nothing, and `relative_to` accepts it, so the
    file was never matched and the row said 0 of 2 points ran and blamed this harness."""
    text = ('<coverage><sources><source>/</source></sources><packages><package name="L">'
            '<classes><class name="L" filename="repo/lib/Classify.cs"><lines>'
            '<line number="7" hits="3" branch="True" condition-coverage="50% (1/2)" />'
            '</lines></class></classes></package></packages></coverage>')
    trace = dd.trace_of_texts([text], Path("/repo"), frozenset({"lib/Classify.cs"}))
    assert trace == {"lib/Classify.cs": {7: (3, 1)}}
