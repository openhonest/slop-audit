"""The resolver answers four questions from the tree, on the cases that are wrong today.

Every expected answer below was written before the module was run. The cases are the ones the
existing readers get wrong by matching a node's type against a per-language list:

  - a Java map keyed by a four-member enum, which must come out bounded at four and today reads
    PROMISCUOUS, identical to the string-keyed map beside it
  - the same map keyed by a string, which must stay unbounded
  - a TypeScript parameter annotated `: string`, where reading the printed type with its
    leading colon scored the whole language zero against Java's hundred
  - a bare `mFoo = value` field write, which the old rule could not see at all
  - a C# `global using`, where a reader slicing the printed text has to know to drop a word it
    did not know about
  - a C# `private set`, where an accessor's visibility is its own and not its property's
"""
from __future__ import annotations

import pytest

from l1_analyzer import resolve
from l1_analyzer.indicators import _get_parser
from l1_analyzer.ts_nodes import descendants, text

JAVA_ENUM = """package fx;

enum Mode { READ, WRITE, APPEND, NONE }
"""

JAVA_MAPS = """package fx;

import java.util.EnumMap;
import java.util.HashMap;
import java.util.Map;

public class Counters {
    private Map<Mode, Integer> byMode = new EnumMap<>(Mode.class);
    private Map<String, Integer> byName = new HashMap<>();
    private String mName;

    public void countMode(Mode mode) {
        byMode.put(mode, 1);
    }

    public void setName(String value) {
        mName = value;
    }

    public void shadowed(String mName) {
        String byName = mName;
        byName = byName + "x";
    }
}
"""

TYPESCRIPT = """export class Gate {
    private seen: number = 0;

    public check(name: string, count: number): boolean {
        return name.length > count;
    }
}
"""

CSHARP = """global using System.Text;
using Fx.Shapes;

namespace Fx.Core;

public enum Mode { Read, Write, Append, None }

public class Counters
{
    public Mode Current { get; private set; }
    public string Label { get; set; }
}
"""


def named_under(node):
    """The package's own walk, which is what the module under test uses.

    Not a walk of this test's own. `resolve` held a recursive `every` until
    `test_a_deep_parse_tree_does_not_crash_the_walk` named it, and a test that kept its own
    copy would be the next place the same shape came back.
    """
    return descendants(node, "named")


def tree_of(lang: str, source: str):
    return _get_parser(lang).parse(source.encode("utf8")).root_node


def first(root, kind: str, named: str):
    """The first node of `kind` whose own name is `named`, so a case names its subject."""
    for node in named_under(root):
        if node.type != kind:
            continue
        if text(node.child_by_field_name("name")) == named:
            return node
    raise AssertionError(f"no {kind} called {named}")


def use_of(root, name: str):
    """The first identifier spelling `name` that is not itself a declaration's own name."""
    for node in named_under(root):
        if node.type == "identifier" and text(node) == name:
            if node.parent is not None and node.parent.child_by_field_name("name") is node:
                continue
            return node
    raise AssertionError(f"no use of {name}")


# QUESTION ONE: where is this name declared?

def test_a_bare_field_write_resolves_to_the_field():
    """`mName = value` inside setName binds to the field, with no list of field node types."""
    root = tree_of("java", JAVA_MAPS)
    setter = first(root, "method_declaration", "setName")
    use = next(one for one in named_under(setter)
               if one.type == "identifier" and text(one) == "mName")
    declaration = resolve.declaration_of(use)
    assert declaration is not None
    assert declaration.type == "variable_declarator", declaration.type
    assert text(declaration.child_by_field_name("name")) == "mName"
    outer = declaration.parent
    assert outer is not None and outer.type == "field_declaration", \
        "the declarator's own parent says this is a field and not a local"


def test_an_inner_scope_wins_so_a_shadowed_field_is_not_a_field_write():
    """`byName` inside shadowed is a local, and the field of that name is never reached.

    This is the 148 writes I had set aside as ambiguous under string matching. Under resolution
    they are not ambiguous: the local's scope is reached first, which is what scope means.
    """
    root = tree_of("java", JAVA_MAPS)
    method = first(root, "method_declaration", "shadowed")
    uses = [one for one in named_under(method)
            if one.type == "identifier" and text(one) == "byName"]
    assert len(uses) >= 2, "the fixture writes and reads the local"
    declaration = resolve.declaration_of(uses[-1])
    assert declaration is not None
    assert declaration.type == "variable_declarator"
    assert declaration.parent is not None
    assert declaration.parent.type == "local_variable_declaration", \
        f"resolved to {declaration.parent.type}, so the field won and the local did not"


# QUESTION TWO: what is this expression's type, as a node?

def test_a_typescript_parameter_type_is_a_node_with_no_colon_to_strip():
    """`name: string` resolves to the type node, so there is nothing to strip.

    Reading this as text gives ": string", and the reader that forgot the colon scored every
    TypeScript parameter bounded and the language zero against Java's hundred.
    """
    root = tree_of("typescript", TYPESCRIPT)
    method = first(root, "method_definition", "check")
    parameter = next(one for one in named_under(method)
                     if one.type == "required_parameter"
                     and text(one.child_by_field_name("pattern")) == "name")
    kind = resolve.type_node_of(parameter)
    assert kind is not None
    assert text(kind) == "string", f"got {text(kind)!r}"
    assert not text(kind).startswith(":")
    assert resolve.type_name_of(kind) == "string"


def test_a_java_field_type_is_the_generic_node_and_its_name_is_the_container():
    root = tree_of("java", JAVA_MAPS)
    use = use_of(root, "byMode")
    kind = resolve.type_node_of(use)
    assert kind is not None
    assert kind.type == "generic_type", kind.type
    assert resolve.type_name_of(kind) == "Map"


# QUESTION THREE: does this repository declare that type?

def test_the_index_holds_a_declared_type_by_its_qualified_name():
    roots = [(tree_of("java", JAVA_ENUM), "Mode.java"),
             (tree_of("java", JAVA_MAPS), "Counters.java")]
    types = resolve.types_declared(roots)
    assert "fx.Mode" in types.by_qualified, sorted(types.by_qualified)
    assert types.by_simple["Mode"] == ["fx.Mode"]
    assert "java.util.Map" not in types.by_qualified
    assert "Map" not in types.by_simple, "an imported container is not a declared type"


def test_an_imported_type_is_not_this_repositorys_however_the_name_reads():
    """The qualified question, which is the one pkl's own `Map` class broke.

    Asking whether the repository declares "Map" called every `java.util.Map` call internal.
    """
    maps = tree_of("java", JAVA_MAPS)
    roots = [(tree_of("java", JAVA_ENUM), "Mode.java"), (maps, "Counters.java")]
    types = resolve.types_declared(roots)
    kind = resolve.type_node_of(use_of(maps, "byMode"))
    assert resolve.declares_this_type(kind, maps, types) is None, \
        "Map is imported from java.util, so it is not this repository's"


# QUESTION FOUR: what bounds a keyed collection?

def test_a_map_keyed_by_a_four_member_enum_is_bounded_at_four():
    """The specification's `closed-set-dispatch` vector, which Java fails today.

    `Map<Mode, Integer>` can reach four cells because `Mode` lists four values. Section 1 says
    partition-count, not value-count, and four is the partition.
    """
    maps = tree_of("java", JAVA_MAPS)
    roots = [(tree_of("java", JAVA_ENUM), "Mode.java"), (maps, "Counters.java")]
    types = resolve.types_declared(roots)
    partition = resolve.key_partition(use_of(maps, "byMode"), maps, types)
    assert partition is not None, "the key type is an enum this repository declares"
    assert partition.members == 4
    assert "4 values" in partition.how, partition.how


def test_a_map_keyed_by_a_string_stays_unbounded():
    """The specification's `value-indexed-cache` vector, beside the other in one class."""
    maps = tree_of("java", JAVA_MAPS)
    roots = [(tree_of("java", JAVA_ENUM), "Mode.java"), (maps, "Counters.java")]
    types = resolve.types_declared(roots)
    assert resolve.key_partition(use_of(maps, "byName"), maps, types) is None, \
        "String is not a type this repository declares and lists no values"


def test_an_enum_declaration_lists_its_values_and_a_class_does_not():
    roots = [(tree_of("java", JAVA_ENUM), "Mode.java"),
             (tree_of("java", JAVA_MAPS), "Counters.java")]
    types = resolve.types_declared(roots)
    listed = resolve.enumerates(types.by_qualified["fx.Mode"])
    assert listed is not None and listed.members == 4
    assert resolve.enumerates(types.by_qualified["fx.Counters"]) is None, \
        "a class body carries types and bodies, so it lists no values"


# The two C# cases, which are about reading a declaration rather than its printed text.

def test_a_global_using_is_read_as_an_import():
    """`global using System.Text;` is an import, and nothing had to know to drop a word."""
    root = tree_of("csharp", CSHARP)
    found = resolve.imports_of(root)
    assert found.get("Text") == "System.Text", found
    assert found.get("Shapes") == "Fx.Shapes", found


def test_a_private_setter_carries_its_own_visibility():
    """`Mode Current { get; private set; }` has a setter the outside cannot reach.

    The accessor's modifier is its own node, so a reader that asks the accessor rather than
    testing whether its printed text starts with "set" gets the right answer for `private set`,
    `internal set` and a bare `set` alike.
    """
    root = tree_of("csharp", CSHARP)
    setters = {}
    for node in named_under(root):
        if node.type != "property_declaration":
            continue
        owner = text(node.child_by_field_name("name"))
        for accessor in named_under(node):
            if accessor.type != "accessor_declaration":
                continue
            words = [text(one) for one in accessor.children if not one.is_named]
            modifiers = [text(one) for one in accessor.named_children
                         if one.type == "modifier"]
            if "set" in words:
                setters[owner] = modifiers
    assert setters.get("Current") == ["private"], setters
    assert setters.get("Label") == [], setters


def test_a_tree_two_thousand_levels_deep_is_resolved_rather_than_crashing():
    """The depth ceiling belongs to nobody, which is why it has to be nobody's to set.

    `resolve` held its own recursive walk until the package's own self-audit named it.
    `test_a_deep_parse_tree_does_not_take_the_run_with_it` catches a reader that calls itself;
    this catches a reader that survives the audit and still cannot read a deep file, because
    those are two different claims. Two thousand levels is past Python's default frame limit
    and well inside what a generated file or a long chained expression reaches: on 2026-09-05
    the five largest repositories of two hundred crashed on exactly this.
    """
    deep = "(" * 2000 + "1" + ")" * 2000
    source = ("package fx;\n\nclass Deep {\n"
              "    private int seen;\n"
              "    int look() {\n"
              f"        seen = {deep};\n"
              "        return seen;\n"
              "    }\n}\n")
    root = tree_of("java", source)
    found = named_under(root)
    assert len(found) > 2000, f"the walk stopped early at {len(found)} nodes"
    use = next(one for one in found
               if one.type == "identifier" and text(one) == "seen"
               and one.parent is not None
               and one.parent.child_by_field_name("name") is not one)
    declaration = resolve.declaration_of(use)
    assert declaration is not None
    assert declaration.parent is not None
    assert declaration.parent.type == "field_declaration"
