"""Whether `mutable_state._declared_type_node` reads a TypeScript declaration's type.

Its docstring named two grammars. Java hangs the type on the field declaration, C# hangs it one
level down on the `variable_declaration` inside the field, and asking the node and then asking
its children reads both. I claimed TypeScript "should need no new branch either" and was asked
to turn that into a fact, because the alternative is a third copy of a reader that slices the
printed annotation, and one of those copies carried the leading colon that scored TypeScript
zero unbounded classes against Java's hundred.

THE ANSWERS WERE WRITTEN BEFORE THE TEST RAN, AND THE CLAIM WAS WRONG. My prediction was that
all three declarations return a node and that all three return a `type_annotation`, the colon
and the type together, because TypeScript wraps the type one level IN rather than hanging it one
level DOWN like C#. The first run confirmed exactly that, which means the function did not pass
as it stood: it found something for every shape, and what it found was not a type. So TypeScript
did need a branch, one unwrap, and the function now has it.

Each test below asks the grammar what it hands back and then asks the reader what it makes of
it, so this file holds both facts and a later reader can see which one changed.
"""

from l1_analyzer import mutable_state, promiscuous
from l1_analyzer.indicators import _get_parser
from l1_analyzer.ts_nodes import descendants
from l1_analyzer.ts_nodes import text as text_of

_SOURCE = """\
export type Kind = "a" | "b";

export class Box {
  kind: string = "a";

  constructor(value: Kind) {}
}

let mode: string = "on";
"""


def _only(kind: str):
    root = _get_parser("typescript").parse(_SOURCE.encode()).root_node
    found = [one for one in descendants(root, "named") if one.type == kind]
    assert len(found) == 1, [text_of(one) for one in found]
    return found[0]


def test_a_typescript_field_gives_the_type_and_not_the_annotation():
    field = _only("public_field_definition")
    # What the grammar hands back, which is where the printed colon came from.
    assert field.child_by_field_name("type").type == "type_annotation"
    assert text_of(field.child_by_field_name("type")) == ": string"
    # What the reader makes of it.
    found = mutable_state._declared_type_node(field)
    # Asserted before it is used, so a reader that stops answering reports a disagreement
    # rather than an AttributeError. The pinning harness found this: a test that crashes
    # cannot say whether it caught a value or a traceback, and it came back "could not tell".
    assert found is not None
    assert found.type == "predefined_type"
    assert text_of(found) == "string"
    assert mutable_state._bare_type_name(found) == "string"


def test_a_typescript_parameter_gives_the_type_and_not_the_annotation():
    parameter = _only("required_parameter")
    assert parameter.child_by_field_name("type").type == "type_annotation"
    assert text_of(parameter.child_by_field_name("type")) == ": Kind"
    found = mutable_state._declared_type_node(parameter)
    assert found is not None
    assert found.type == "type_identifier"
    assert text_of(found) == "Kind"
    assert mutable_state._bare_type_name(found) == "Kind"


def test_a_typescript_variable_gives_the_type_and_not_the_annotation():
    declarator = _only("variable_declarator")
    assert declarator.child_by_field_name("type").type == "type_annotation"
    found = mutable_state._declared_type_node(declarator)
    assert found is not None
    assert found.type == "predefined_type"
    assert text_of(found) == "string"


def test_no_declared_type_is_still_nothing():
    """A parameter the author left unannotated, which the caller reads as unbounded. The unwrap
    must not turn an absence into a node, because `_takes_unbounded` tells the two apart and a
    node here would read an untyped parameter as a declared bounded one."""
    root = _get_parser("typescript").parse(
        b"export class Box { constructor(value) {} }\n").root_node
    held = [one for one in descendants(root, "named") if one.type == "formal_parameters"]
    assert len(held) == 1
    # Whatever node the grammar puts in the parameter position, annotated or not, rather than a
    # node type written in here: an assertion about the absence of a type has to be made about
    # the node the reader is handed.
    parameter = [one for one in held[0].named_children if one.type != "comment"]
    assert len(parameter) == 1
    assert text_of(parameter[0]) == "value"
    assert mutable_state._declared_type_node(parameter[0]) is None


def test_an_array_and_an_inline_object_reach_the_node_check():
    """The second bug the wrapper caused, and the one nobody patched.

    `promiscuous`'s TypeScript row lists `array_type` and `object_type` as unbounded node
    types, and the check that reads them compares a node's own type. Every TypeScript parameter
    handed it a `type_annotation`, so that check has never fired for this language, and the
    printed form mangles an inline object type into `{`, so the name check missed it too."""
    root = _get_parser("typescript").parse(
        b"export class Box {\n"
        b"  take(names: string[]) {}\n"
        b"  keep(rows: { [k: string]: number }) {}\n"
        b"}\n").root_node
    found = [mutable_state._declared_type_node(one)
             for one in descendants(root, "named") if one.type == "required_parameter"]
    assert all(one is not None for one in found)
    assert [one.type for one in found] == ["array_type", "object_type"]


# --- the number itself, pinned to the reader ------------------------------------------------

_ROWS = """\
export class Rows {
  private total: number = 0;
  private seen: number = 0;

  public keep(rows: { [k: string]: number }) { this.total += 1; }
  public bump(by: number) { this.seen += by; }
}
"""


def test_an_inline_object_parameter_puts_its_class_beyond_exhaustive_testing(tmp_path):
    """The published number, pinned to the reader by behaviour rather than by the call.

    Measured in an isolated copy on 2026-11-14: reverting `promiscuous._takes_unbounded` alone,
    and leaving the fixed reader in place, moves apache/echarts' `unbounded_class_pct` from 52.6
    back to 45.6 with all thirty-four tests still passing. Nothing in the suite asked whether
    the caller still consults the reader, so the number could go back on its own.

    This asks it in the language of the indicator. One public mutator takes an inline object
    type, which accepts a countably infinite set of values, so its class is beyond exhaustive
    testing however bounded the other mutator's parameter is. Read through the printed
    annotation, that parameter's type slices down to `{`, which matches nothing, and the class
    reads as bounded."""
    (tmp_path / "Rows.ts").write_text(_ROWS)
    got = promiscuous.promiscuous_state(tmp_path, "typescript")
    assert not isinstance(got, str), got
    assert got["classes"] == 1
    assert got["promiscuous_classes"] == 1
    assert got["unbounded_class_pct"] == 100.0, "keep takes an inline object type"
