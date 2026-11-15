"""A catch-all arm is recognised by asking the arm, not by looking for the word "default".

`_switch_partition` counted the classes a switch cuts in its subject as one per arm, plus one for
the values matching no arm when there is no default. It found the default by testing whether the
text before the first colon contained "default", which is wrong in both directions on real code.

A Python `case _:` prints as `case _`, holds no "default", and so was counted as an arm needing
one more class than the match has. A Java label written `case defaultTimeout:` contains the word
and so silently dropped a class. The count decides whether a state reaches the D tier, so being
out by one moves a grade rather than a decimal.

Every grammar answers it the same way once the question is put to the tree: a catch-all arm
carries no value to compare against. Java's `default:` label has no named child, C#'s `default:`
section holds only statements, and Python's `case _:` holds a pattern with no named child, while a
capture pattern such as `case other:` binds every value and is the same thing.

The counts below were worked out by hand from the four sources before anything was run.
"""

from __future__ import annotations

from l1_analyzer import state_reach
from l1_analyzer.indicators import parser_for
from l1_analyzer.lang_spec import LANG_SPEC
from l1_analyzer.ts_nodes import descendants

PY_WITH_WILDCARD = '''def f(x):
    match x:
        case 1:
            return "a"
        case 2:
            return "b"
        case _:
            return "c"
'''

PY_WITHOUT_WILDCARD = '''def f(x):
    match x:
        case 1:
            return "a"
        case 2:
            return "b"
'''

# The shape `tests/test_unmeasured_constructs.py` uses: ONE literal arm and a wildcard. One
# value-carrying arm plus one is two classes, `fast` and everything else, and two tests exhaust
# it. That shared test expects three, which is what the old count gave by counting the wildcard
# as an arm AND adding one for the values no arm matches, so the same class twice.
PY_ONE_LITERAL_AND_WILDCARD = '''def f(mode):
    match mode:
        case "fast":
            return 1
        case _:
            return 0
'''

PY_WITH_CAPTURE = '''def f(x):
    match x:
        case 1:
            return "a"
        case other:
            return other
'''

JAVA_WITH_DEFAULT = '''class G {
  String f(int x) {
    switch (x) {
      case 1: return "a";
      case 2: return "b";
      default: return "c";
    }
  }
}
'''

# LOWER CASE ON PURPOSE. I first wrote this fixture with `DEFAULT_TIMEOUT` and claimed it
# dropped a class; it does not, because `"default" in "case DEFAULT_TIMEOUT"` is False. The
# label that does trigger the old rule carries the word in lower case, which is ordinary Java
# and C# naming for a constant reached through an object.
JAVA_LABEL_SAYS_DEFAULT = '''class G {
  static final int defaultTimeout = 1;
  String f(int x) {
    switch (x) {
      case defaultTimeout: return "a";
      case 2: return "b";
    }
  }
}
'''


def classes_of(source: str, lang: str, suffix: str) -> int:
    """The class count `_switch_partition` gives for the one switch in this source."""
    root = parser_for(suffix, lang).parse(source.encode()).root_node
    for switch_type, (subject_field, arm_type) in LANG_SPEC[lang]["switch_types"].items():
        for node in descendants(root, "named"):
            if node.type != switch_type:
                continue
            subject = node.child_by_field_name(subject_field)
            got = state_reach._switch_partition(subject, node, arm_type)
            return int(got["classes"]) if isinstance(got, dict) else int(got.classes)
    raise AssertionError("no switch found in the fixture")


def test_a_python_match_with_a_wildcard_counts_three_classes():
    """Three arms, and the wildcard IS the class holding everything else, so three and not
    four. Before the fix this read four."""
    assert classes_of(PY_WITH_WILDCARD, "python", ".py") == 3


def test_a_python_match_without_a_wildcard_counts_one_more_than_its_arms():
    """Two arms and nothing catching the rest, so three classes."""
    assert classes_of(PY_WITHOUT_WILDCARD, "python", ".py") == 3


def test_a_python_capture_arm_is_a_catch_all_too():
    """`case other:` binds every value, so two arms are two classes and not three."""
    assert classes_of(PY_WITH_CAPTURE, "python", ".py") == 2


def test_the_sum_is_the_value_carrying_arms_plus_one():
    """The arithmetic, stated once and pinned four ways.

    The class count is the number of arms carrying a value, plus one. That `+1` is the
    catch-all arm's own class when one is written and the implicit no-match class when it is
    not, so recognising the catch-all tells those two apart without changing the total. My first
    version of this fix corrected the reasoning and removed the `+1` with it, and the fixture at
    the time pinned only which arms were catch-alls, so nothing failed.
    """
    assert classes_of(PY_WITH_WILDCARD, "python", ".py") == 3       # two literals + wildcard
    assert classes_of(PY_WITHOUT_WILDCARD, "python", ".py") == 3    # two literals, no wildcard
    assert classes_of(JAVA_WITH_DEFAULT, "java", ".java") == 3      # two cases + default
    assert classes_of(JAVA_LABEL_SAYS_DEFAULT, "java", ".java") == 3  # two cases, no default


def test_one_literal_arm_and_a_wildcard_is_two_classes():
    """`case "fast":` then `case _:` distinguishes `fast` from everything else, which is two.

    This is the shape `tests/test_unmeasured_constructs.py` uses and that test expects three.
    Three would need a third distinguishable value and there is not one: the old count reached
    it by counting the wildcard as an arm and then adding one for the values no arm matches,
    which is the same class twice.
    """
    assert classes_of(PY_ONE_LITERAL_AND_WILDCARD, "python", ".py") == 2


def test_a_java_switch_with_a_real_default_counts_its_arms():
    """Three arms, one of them the default, so three classes."""
    assert classes_of(JAVA_WITH_DEFAULT, "java", ".java") == 3


def test_a_java_label_that_merely_contains_the_word_is_not_a_default():
    """`case defaultTimeout:` matches one value. Two arms and no default, so three classes.
    Before the fix this read two, dropping the class that matches no arm. My first version of
    this fixture used `DEFAULT_TIMEOUT` and passed, because the word test is case-sensitive, so
    the claim I made about it was wrong and this test is what caught that."""
    assert classes_of(JAVA_LABEL_SAYS_DEFAULT, "java", ".java") == 3
