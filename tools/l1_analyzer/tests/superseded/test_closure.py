"""Closed, open, or escalated, with the counts worked out by hand before the classifier ran.

The vocabulary and the arithmetic are `l1_analyzer.closure`, shared by nine languages. What is
asserted here is what C#'s grammar and type system can decide.

THE FIXTURE IS /mnt/bigdisk/tmp/closure-fixture AND ITS ANSWER WAS WRITTEN FIRST. Eight decision
points:

    switch (s) over Status, two sections              CLOSED, an enum of 4 members
    if (n > 5)                                        OPEN, an ordering comparison
    flag ? "yes" : "no"                               CLOSED, a bool parameter
    if (t.Ready), Ready declared bool on an interface  CLOSED, a bool property
    if (name == null)                                 OPEN, ruled: two outcomes over an
                                                      unbounded reference
    if (s == Status.Done)                             CLOSED, an enum member
    if (o is IThing thing)                            UNSETTLED, with Adam

Five closed, two open, one escalated. `closed_share` is None, because a share over the settled
points alone is a share over whatever the walk could read.

THREE OF THESE ASSERTIONS ENCODE CORRECTIONS THIS MODULE NEEDED.

A BOOLEAN CALL IS LOOKED THROUGH rather than read for its return type. The discriminant is the
set of values whose variation changes the branch taken, so `string.IsNullOrEmpty(value)` is open
because of `value`, a string, and the evidence has to name that variable. Reading the return type
settled such a point as open by luck and escalated it whenever the method was declared elsewhere.
A call returning an ENUM is still the domain, because it is not boolean and its own values are
the enum's members.

A NULL CHECK IS SETTLED IN EVERY SPELLING. `x != null` was settled and `x is null` was escalated,
which is the same question answered two ways by one classifier. Escalating a case already ruled
buries the ones nobody has ruled.

AN UNSETTLED POINT IS NOT COUNTED OPEN; it suppresses the share.

`Point.construct` CARRIES THE DISCRIMINANT'S NODE TYPE, not the decision point's. Every point in
this fixture is an `if_statement` or a `switch_section` and nothing follows from that, while
`identifier` against `invocation_expression` is the difference between a cross-file rule settling
a point and needing a type checker.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from tree_sitter import Parser

from l1_analyzer import closure, dotnet_closure as dc
from l1_analyzer.lang_cfg import LANG_CFG
from l1_analyzer.lang_spec import DECISION_NODE_TYPES
from l1_analyzer.ts_nodes import descendants

SOURCE = b'''namespace Fixture;

public enum Status { New, Open, Closed, Done }

public interface IThing { bool Ready { get; } }

public static class Gate
{
    public static string ByStatus(Status s)
    {
        switch (s)
        {
            case Status.New: return "new";
            default: return "other";
        }
    }

    public static string BySize(int n)
    {
        if (n > 5) { return "big"; }
        return "small";
    }

    public static string ByFlag(bool flag) => flag ? "yes" : "no";

    public static string ByReady(IThing t)
    {
        if (t.Ready) { return "ready"; }
        return "waiting";
    }

    public static string ByNull(string name)
    {
        if (name == null) { return "none"; }
        return name;
    }

    public static string IsDone(Status s)
    {
        if (s == Status.Done) { return "done"; }
        return "not";
    }

    public static string ByKind(object o)
    {
        if (o is IThing thing) { return "thing"; }
        return "other";
    }
}
'''

ENUMS = {"Status": 4}


def _settled(source: bytes = SOURCE, enums: dict[str, int] | None = None):
    kinds = enums if enums is not None else ENUMS
    root = Parser(LANG_CFG["csharp"]["language"]).parse(source).root_node
    scope = dc.one_file_scope(root, source, kinds)
    return [dc.classify_point(node, source, scope)[:2]
            for node in descendants(root, "named")
            if node.type in DECISION_NODE_TYPES["csharp"]]


def _constructs(source: bytes, enums: dict[str, int] | None = None):
    """The discriminant node type of every point, which is what `shapes` groups on."""
    kinds = enums if enums is not None else ENUMS
    root = Parser(LANG_CFG["csharp"]["language"]).parse(source).root_node
    scope = dc.one_file_scope(root, source, kinds)
    return [dc.classify_point(node, source, scope)[2]
            for node in descendants(root, "named")
            if node.type in DECISION_NODE_TYPES["csharp"]]


def test_the_fixture_splits_five_closed_two_open_and_one_escalated():
    """The hand count, asserted as a whole before any evidence is looked at."""
    settled = _settled()
    assert len(settled) == 8
    assert sum(1 for domain, _e in settled if domain == closure.CLOSED) == 5
    assert sum(1 for domain, _e in settled if domain == closure.OPEN) == 2
    assert sum(1 for domain, _e in settled if domain is None) == 1


def test_a_switch_over_a_four_member_enum_is_closed_and_says_how_many():
    """Four tests exhaust it, and the evidence carries the four so a reader can check it."""
    evidence = [e for domain, e in _settled() if domain == closure.CLOSED]
    assert sum(1 for one in evidence
               if one == "declared enum Status, which has 4 members, "
               + dc.OWN) == 3


def test_an_ordering_comparison_over_an_int_is_open():
    assert any("ordering comparison" in e
               for domain, e in _settled() if domain == closure.OPEN)


def test_a_bool_variable_is_closed_whether_parameter_or_property():
    """`flag` is a bool parameter and `t.Ready` a bool property on an interface. Which
    implementation supplied the property does not widen a domain of two values."""
    evidence = [e for domain, e in _settled() if domain == closure.CLOSED]
    assert sum(1 for one in evidence
               if one == "declared bool, domain {true, false}, " + dc.OWN) == 2


def test_a_null_check_is_open_because_the_reference_is_unbounded():
    """Ruled on 2026-11-14: two outcomes over a reference whose domain is unbounded, which is
    the `x > 5` trap wearing a different operator."""
    assert any("a null check" in e for domain, e in _settled() if domain == closure.OPEN)


def test_a_type_pattern_is_escalated_and_not_guessed():
    """One of the two shapes with Adam. An interface's implementations are registered at
    startup, so the set is open at the decision site and closed in the container."""
    escalated = [e for domain, e in _settled() if domain is None]
    assert len(escalated) == 1
    assert "whole-program analysis" in escalated[0]


def test_an_unsettled_point_suppresses_the_share_rather_than_counting_open():
    """The defect this adoption fixed. Counting it open published 10.8 per cent for dotnet/yarp
    with four fifths of its points resting on that default."""
    tally = closure.tally_of([
        closure.Point("a.cs", 1, "if_statement", closure.CLOSED, "declared bool", "if (b)"),
        closure.Point("a.cs", 2, "if_statement", None, "unknown", "if (x.Y())"),
    ])
    assert tally.closed == 1
    assert tally.open == 0
    assert closure.total(tally) == 2
    assert closure.closed_share(tally) is None


def test_a_call_returning_a_bool_is_open_and_one_returning_an_enum_is_closed():
    """A predicate's truth is a function of whatever it was given, so exhausting the branch
    leaves the rest of that domain untested at the next predicate over it. An enum-returning
    call bounds the expression at the enum's members."""
    source = b'''public class C {
        bool IsReady(string s) => s.Length > 0;
        Status Kind(string s) => Status.New;
        string A(string s) { if (IsReady(s)) { return "y"; } return "n"; }
        string B(string s) { if (Kind(s) == Status.New) { return "y"; } return "n"; }
    }'''
    root = Parser(LANG_CFG["csharp"]["language"]).parse(source).root_node
    scope = dc.one_file_scope(root, source, ENUMS)
    scope.types.update({"IsReady": "bool", "Kind": "Status"})
    found = [dc.classify_point(node, source, scope)
             for node in descendants(root, "named")
             if node.type in DECISION_NODE_TYPES["csharp"]]
    predicate, enum_valued = found[0], found[1]
    assert predicate[0] == closure.OPEN, predicate
    assert "reads s" in predicate[1], predicate
    assert enum_valued[0] == closure.CLOSED, enum_valued
    assert "4 members" in enum_valued[1], enum_valued


@pytest.mark.skipif(not Path("/mnt/bigdisk/tmp/closure-fixture").is_dir(),
                    reason="the on-disk fixture is not present")
def test_the_classifier_reads_the_same_answer_off_the_tree():
    """End to end, including collecting the enum and the interface member from the tree."""
    tally = closure.tally_of(dc.points_of(Path("/mnt/bigdisk/tmp/closure-fixture")))
    assert (closure.total(tally), tally.closed, tally.open, len(tally.unsettled)) == (8, 5, 2, 1)
    assert closure.closed_share(tally) is None
    shapes = closure.shapes(tally, 5)
    assert [(name, count) for name, count, _one in shapes] == [("is_pattern_expression", 1)]
    assert shapes[0][2].file == "src/Gate.cs"
    assert "o is IThing" in shapes[0][2].source


# ---------------------------------------------------------------------------
# The corrections of 2026-11-14
# ---------------------------------------------------------------------------


def test_a_boolean_call_is_open_because_of_what_it_reads_and_names_it():
    """`string.IsNullOrEmpty(value)` has two outcomes and turns on an unbounded string, so
    exhausting them leaves the rest of that string untested at the next predicate over it.

    The evidence has to name `value`, because a reader checking this classification needs the
    variable whose domain decided it, not the method that happened to wrap it."""
    source = b"""public class C {
        string A(string value) { if (string.IsNullOrEmpty(value)) { return "e"; } return value; }
    }"""
    settled = _settled(source)
    assert [domain for domain, _e in settled] == [closure.OPEN], settled
    assert "value" in settled[0][1]


def test_a_boolean_call_is_open_through_its_receiver_as_well_as_its_arguments():
    """`dict.TryGetValue(key, out var v)` reads both, and `key` is a string."""
    source = b"""public class C {
        bool A(string key) { if (Map.TryGetValue(key, out var v)) { return true; } return false; }
    }"""
    settled = _settled(source)
    assert [domain for domain, _e in settled] == [closure.OPEN], settled


def test_a_bool_variable_is_still_closed_after_the_correction():
    """The correction is about a bool-VALUED predicate over an open input. A bool-TYPED
    variable's own domain is still the two values, and nothing here widens it."""
    source = b"""public class C {
        string A(bool flag) { if (flag) { return "y"; } return "n"; }
    }"""
    assert [domain for domain, _e in _settled(source)] == [closure.CLOSED]


def test_a_null_pattern_is_open_in_both_spellings():
    """`x is null` and `x is not null` ask what `x != null` asks. One classifier answering the
    same question two ways is the defect, and 277 to 1,516 escalations per repository in the
    Java lane was the cost of it."""
    source = b"""public class C {
        string A(object o) { if (o is null) { return "n"; } return "y"; }
        string B(object o) { if (o is not null) { return "y"; } return "n"; }
    }"""
    settled = _settled(source)
    assert [domain for domain, _e in settled] == [closure.OPEN, closure.OPEN], settled
    assert all("a null check" in e for _d, e in settled)


def test_a_type_pattern_is_still_the_case_for_adam():
    """The correction settles null patterns and must not settle this one with them: whether an
    interface's implementations are a closed set is the question he has."""
    source = b"""public class C {
        string A(object o) { if (o is IThing t) { return "t"; } return "o"; }
    }"""
    settled = _settled(source)
    assert [domain for domain, _e in settled] == [None], settled
    assert "whole-program analysis" in settled[0][1]


def test_the_construct_is_the_discriminant_rather_than_the_if():
    """What `shapes` groups on. Grouping on the decision point gives one row reading
    `if_statement`, which is true and tells a reader nothing about what would settle it."""
    source = b"""public class C {
        string A(bool flag, object o, string s) {
            if (flag) { return "a"; }
            if (o is IThing t) { return "b"; }
            if (string.IsNullOrEmpty(s)) { return "c"; }
            return "d";
        }
    }"""
    assert _constructs(source) == [
        "identifier", "is_pattern_expression", "invocation_expression"]


def test_an_open_operand_decides_even_when_another_is_unknown():
    """Open absorbs. `s.Length > 0` leaves the rest of the string whatever the second operand
    turns out to be, so escalating this point would ask Adam a question with one answer."""
    source = b"""public class C {
        string A(string s, object o) { if (s.Length > 0 && o.Mystery) { return "y"; } return "n"; }
    }"""
    settled = _settled(source)
    assert [domain for domain, _e in settled] == [closure.OPEN], settled


# ---------------------------------------------------------------------------
# The evidence rule
#
# Three lanes called a point closed on one night for the same reason, and every one of the
# three errors flattered the code being measured: mine read the return type of
# `string.IsNullOrEmpty`, Java read `s.isEmpty()`, and Python read `token is None`, whose
# closed count fell from 898 to 345 when the rule came out. The cause is structural. A rule
# that cannot see a variable's type falls back on the branch looking simple, and simple always
# reads closed.
#
# So a closed verdict has to name the finite domain and its size. The guard is on the sentence
# rather than inside each rule, because it then catches a rule nobody has written yet.
# ---------------------------------------------------------------------------


def test_evidence_naming_no_set_cannot_support_a_closed_verdict():
    assert dc.names_a_finite_domain("declared enum Status, which has 4 members")
    assert dc.names_a_finite_domain("declared bool, domain {true, false}")
    assert not dc.names_a_finite_domain("a bool, so the branch has two arms")
    assert not dc.names_a_finite_domain("the return type of this call is a bool")


def test_every_closed_point_in_the_fixture_names_its_domain():
    """Asserted over the whole fixture rather than per rule, so a rule added later is held to
    it without anyone remembering to come back here."""
    closed = [e for domain, e in _settled() if domain == closure.CLOSED]
    assert closed
    assert [one for one in closed if not dc.names_a_finite_domain(one)] == []


def test_a_closed_verdict_without_a_named_domain_is_turned_back_into_a_case():
    """The guard, proved by feeding it evidence a rule of mine could have produced. `Mystery`
    is declared with a type this walk has no rule for, so nothing may call it closed."""
    source = b"""public class C {
        string A(Whatever o) { if (o.Mystery) { return "y"; } return "n"; }
    }"""
    settled = _settled(source)
    assert [domain for domain, _e in settled] == [None], settled


_YARP = Path("/mnt/bigdisk/cslane/yarp")


@pytest.mark.skipif(not _YARP.is_dir(),
                    reason="the measured repository is not cloned on this machine")
def test_every_closed_point_in_a_real_sweep_names_its_domain():
    """Over 1,443 points of dotnet/yarp, which is where a flattering rule would hide.

    The census clones into a temporary directory and throws it away, so this needs its own
    checkout to run against. It is at /mnt/bigdisk/cslane/yarp and the test says so rather
    than skipping quietly on a path nobody kept."""
    points = dc.points_of(_YARP)
    wrong = [one for one in points
             if one.domain == closure.CLOSED and not dc.names_a_finite_domain(one.evidence)]
    assert wrong == [], wrong[:5]


# ---------------------------------------------------------------------------
# The declaration index
#
# The reader this adds to looked at one file at a time, and 575 of dotnet/yarp's 724 cases were
# a type the tree declares in another file. The fixture holds the two cases that matter: a
# declaration in a different file, and one name declared twice in two namespaces. Its counts are
# written here and were written before it ran.
#
#   src/Core.cs     Fix.Core     enum Mode of 3 members; ISettings.Enabled, a bool
#   src/Reader.cs   Fix.App      if (s.Enabled)       CLOSED  from the one declaration in the tree
#                                switch (m), 2 arms   CLOSED  from this file's own declaration
#   src/One.cs      Fix.One      Holder.Value, a bool
#   src/Two.cs      Fix.Two      Carrier.Value, a string
#   src/Picker.cs   Fix.Picker   if (h.Value)         CLOSED  from the declaration it imports
#   src/Blind.cs    Fix.Blind    if (u.Value)         a case: Value is declared twice
#
# Five points: four closed, none open, one case.
# ---------------------------------------------------------------------------

_INDEX_FIXTURE = Path("/mnt/bigdisk/tmp/cs-index-fixture")

needs_the_index_fixture = pytest.mark.skipif(
    not _INDEX_FIXTURE.is_dir(),
    reason="build it with /home/debian/cs_lane/cs_make_index_fixture.sh")


@needs_the_index_fixture
def test_the_index_fixture_splits_four_closed_and_one_case():
    tally = closure.tally_of(dc.points_of(_INDEX_FIXTURE))
    assert (closure.total(tally), tally.closed, tally.open, len(tally.unsettled)) == (5, 4, 0, 1)
    assert closure.closed_share(tally) is None


@needs_the_index_fixture
def test_a_type_declared_in_another_file_settles_a_point():
    """`ISettings.Enabled` is declared in Core.cs and read in Reader.cs. A same-file reader
    escalated this, which is the shape of 575 of yarp's cases."""
    points = dc.points_of(_INDEX_FIXTURE)
    enabled = [one for one in points if one.file.endswith("Reader.cs") and "Enabled" in one.source]
    assert len(enabled) == 1, enabled
    assert enabled[0].domain == closure.CLOSED
    assert dc.ONE_IN_THE_TREE in enabled[0].evidence, enabled[0].evidence


@needs_the_index_fixture
def test_a_using_directive_picks_between_two_declarations_of_one_name():
    """`Value` is a bool in Fix.One and a string in Fix.Two. Picker.cs imports Fix.One, so one
    type is left standing and the point is closed on it."""
    points = dc.points_of(_INDEX_FIXTURE)
    picked = [one for one in points if one.file.endswith("Picker.cs")]
    assert len(picked) == 1, picked
    assert picked[0].domain == closure.CLOSED
    assert dc.IMPORTED in picked[0].evidence, picked[0].evidence


@needs_the_index_fixture
def test_a_name_declared_twice_with_two_types_stays_a_case_and_says_so():
    """Blind.cs imports neither namespace, so nothing says which `Value` it means. Picking one
    would invent a type, and the old message claimed the tree declared it nowhere."""
    points = dc.points_of(_INDEX_FIXTURE)
    blind = [one for one in points if one.file.endswith("Blind.cs")]
    assert len(blind) == 1, blind
    assert blind[0].domain is None
    assert "declared 2 times in the tree with different types" in blind[0].evidence
    assert "not declared" not in blind[0].evidence


@needs_the_index_fixture
def test_the_index_reads_the_namespaces_a_file_can_see():
    index = dc.index_of(_INDEX_FIXTURE)
    assert index.enums == {"Mode": 3}
    assert "Fix.One" in index.visible["src/Picker.cs"]
    assert "Fix.One" not in index.visible["src/Blind.cs"]
    assert {one.type for one in index.declarations["Value"]} == {"bool", "string"}
