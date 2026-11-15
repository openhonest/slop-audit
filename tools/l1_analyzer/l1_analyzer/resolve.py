"""Answer four questions about a name, an expression, a type and a keyed collection, from the tree.

WHY THIS MODULE EXISTS. The analyzer's readers ask a node what it is by testing its type string
against a per-language list: `subscript_types = ('array_access',)`, the type names a parameter
is checked against, the words a printed modifier splits into, the word "default" looked for
inside a switch arm. Nine languages need nine lists, every list is short by some spelling, and
adding the missing entry never fixes the class, because the next spelling is not on the list
either. Adam's name for it is grep with node names instead of characters.

The shape that works is a walk. `promiscuous._binds_to` resolved a bare `mFoo = value` by
walking outward through the scopes the tree already holds and taking the first declaration it
met, with no list and no exception for a shadowing local, and it moved iBotPeaches/Apktool from
no classes with changeable state to 23 of 99. This module lifts that out so any caller can use
it, and asks three more questions the same way.

HOW IT AVOIDS A TABLE. It keys on the FIELDS a grammar names, never on the node types it
names. A declaration is a node that carries a `name` field; a declaration's type is whatever
sits in its `type` field; a generic type's arguments are its `type_arguments`. Those field
names are part of how tree-sitter grammars are written rather than part of any one language, so
one rule reaches nine languages and a tenth arrives already answered.

WHERE A LIST IS STILL NEEDED, stated rather than hidden: see `keyed_collection` below. The
declared key type of a collection is readable from the tree. What a method called on a
collection DOES is not, when the collection's type is `java.util.Map` and no part of
`java.util` is in the repository. There is no walk to that answer because there is no tree.
"""
from __future__ import annotations

from typing import NamedTuple

from tree_sitter import Node

from l1_analyzer.ts_nodes import descendants, text

# THE WALK AND THE TEXT READER ARE THE PACKAGE'S, NOT THIS MODULE'S. This module held its own
# `every`, which recursed once per tree level, so its depth ceiling was set by whatever file was
# being audited. `test_a_deep_parse_tree_does_not_crash_the_walk` names that shape and the five
# largest repositories of two hundred that crashed on it. `ts_nodes.descendants` is the one
# correct copy: an explicit stack, children pushed reversed so they come off in source order.
# A module that is going to be read by every language is the worst place to keep a second one.
#
# `descendants_named(node)` below is spelled at each call as `descendants(node, "named")`, with "named"
# said out loud rather than defaulted, because the two child lists answer differently and a
# quiet choice would be whichever the last author needed.


def descendants_named(node: Node) -> list[Node]:
    """This node and every named descendant, in source order, through the package's own walk."""
    return descendants(node, "named")


def _declares_a_name(node: Node) -> tuple[str, Node] | None:
    """The name this node declares, when it declares one and is not itself a scope.

    A node carrying a `name` field declares that name. A node carrying a `body` is a scope of
    its own, a nested class or method, and the name it declares belongs to the scope that holds
    it rather than to the walk passing through, so it is not reported here.
    """
    named = node.child_by_field_name("name")
    if named is None or not named.type.endswith("identifier"):
        return None
    return text(named), node


def _declared_in(scope: Node, skip: Node | None) -> list[tuple[str, Node]]:
    """Each name this one scope binds, without entering a nested scope.

    TWO LEVELS AND NO LIST. One level reaches a parameter under its parameter list and a field
    or local whose grammar puts the name directly on the declaration. The second reaches a
    declarator, because `int a, b;` and `private Map<K, V> byMode;` both put the type on the
    declaration and the name on a declarator beneath it, in every C-family grammar. Nothing
    goes deeper, so a declaration inside a nested block cannot shadow from a scope it does not
    reach.

    PYTHON AND JAVASCRIPT ARE NOT SERVED HERE, and that is stated rather than guessed. Neither
    has a declaration to carry a `name` field: they bind a name by assigning to it, and an
    assignment carries `left` exactly as a binary expression does, so no field tells the two
    apart. Telling them apart needs the operator token or the node's type, which is the list
    this module exists to remove. `declaration_of` answers None for those two languages.
    """
    found: list[tuple[str, Node]] = []
    for child in scope.named_children:
        if child is skip:
            continue
        got = _declares_a_name(child)
        if got is not None:
            found.append(got)
            continue
        for inner in child.named_children:
            if inner.child_by_field_name("body") is not None:
                continue
            got = _declares_a_name(inner)
            if got is not None:
                found.append(got)
    return found


def declaration_of(use: Node) -> Node | None:
    """QUESTION ONE. The declaration the name at `use` binds to, or None.

    Walks outward from the use and asks each ancestor what IT declares, never reaching into a
    nested scope, so the first declaration met is the innermost one. That is what scope means,
    and it is why a local shadowing a field needs no exception: the local's scope is reached
    first. A field is found when the walk reaches the class, because the class is an ancestor
    of the method that uses the field.

    None means the walk reached the root without meeting a declaration, which is a name this
    tree does not declare: a library type, an inherited field, a static import.
    """
    name = text(use)
    if not name:
        return None
    at, came_from = use.parent, use
    while at is not None:
        for declared, by in _declared_in(at, skip=came_from):
            if declared == name:
                return by
        at, came_from = at.parent, at
    return None


def type_node_of(use: Node) -> Node | None:
    """QUESTION TWO. The node that declares this expression's type, never its printed text.

    THE NODE, BECAUSE THE TEXT IS WHERE THE BUGS LIVE. `_takes_unbounded` reads a type node's
    text, strips a leading colon, splits on the angle bracket and the square bracket, takes the
    last dotted segment and tests the remainder against a list. The comment above it records
    that leaving the colon on made every TypeScript parameter read as bounded and scored the
    language zero against Java's hundred. A caller handed the node has nothing to strip: a
    TypeScript `: string` is a `type_annotation` whose child is the type, and the colon is a
    token the named children never include.
    """
    declaration = declaration_of(use) if use.type == "identifier" else use
    if declaration is None:
        return None
    kind = declaration.child_by_field_name("type")
    if kind is None and declaration.parent is not None:
        # `private Map<Mode, Integer> byMode;` puts the type on the declaration and the name on
        # a declarator beneath it, so a declarator carries no type of its own.
        kind = declaration.parent.child_by_field_name("type")
    if kind is None:
        return None
    return _unwrap(kind)


def _unwrap(kind: Node) -> Node:
    """A type through whatever single wrapper the grammar put around it.

    TypeScript wraps a parameter's type in `type_annotation`; several grammars wrap a type in a
    node holding exactly one named child. Following a sole child is not a list of wrappers: it
    is the observation that a wrapper has one thing inside it.
    """
    while kind.named_child_count == 1 and kind.type.endswith(("annotation", "clause")):
        only = kind.named_children[0]
        kind = only
    return kind


def type_name_of(kind: Node | None) -> str:
    """The simple name of a type node, read from its own identifier child.

    A plain type IS its identifier. A generic type, an array type and a qualified type each
    hold one, and reading the first identifier inside is the structural answer where slicing
    the printed text was the pattern one.
    """
    if kind is None:
        return ""
    if kind.type.endswith("identifier"):
        return text(kind)
    for inner in descendants_named(kind):
        if inner.type.endswith("identifier") and inner is not kind:
            return text(inner)
    return text(kind)


class Enumerated(NamedTuple):
    """How many values a type declaration lists, and what the caller can see them by.

    `members` is the count. `how` names the evidence in words a person can check, which is the
    rule the closed-verdict guard holds every classifier to: a verdict whose evidence names no
    count is not a verdict.
    """

    members: int
    how: str


def enumerates(declaration: Node) -> Enumerated | None:
    """How many values this type declaration lists, or None when it lists none.

    TWO STRUCTURES, NEITHER OF THEM A NODE-TYPE LIST.

    A body whose every named child declares a name and declares no type lists its values. That
    is what an enum body is in every grammar that has one: `READ, WRITE, APPEND` are names with
    nothing else to them, where a class body's children carry types, parameters and bodies.

    A declaration carrying a `permits` field lists the types permitted to implement it, which
    is Java's sealed hierarchy. Where the clause is absent the permitted set is every
    implementation in the same file, which is legal Java and closes the domain just as well:
    16 of apple/pkl's 21 sealed declarations are written that way, so reading only the clause
    counted five and reported 21.
    """
    permits = declaration.child_by_field_name("permits")
    if permits is not None:
        listed = [one for one in descendants_named(permits) if one.type.endswith("identifier")]
        return Enumerated(len(listed), f"a permits clause listing {len(listed)} types")
    body = declaration.child_by_field_name("body")
    if body is None or not body.named_children:
        return None
    members = [one for one in body.named_children
               if one.child_by_field_name("name") is not None
               and one.child_by_field_name("type") is None
               and one.child_by_field_name("body") is None
               and one.child_by_field_name("parameters") is None]
    if members and len(members) == len(body.named_children):
        return Enumerated(len(members), f"a body listing {len(members)} named values")
    return None


class Types(NamedTuple):
    """Every type this repository declares, by simple name and by qualified name.

    Both, because a simple name is not a type. pkl declares a class called `Map`, so asking
    whether the repository declares "Map" called every `java.util.Map` method an internal call;
    38 of its 458 boundary sites survive the qualified question where 100 passed the simple one.
    """

    by_qualified: dict[str, Node]
    by_simple: dict[str, list[str]]


def types_declared(roots: list[tuple[Node, str]]) -> Types:
    """QUESTION THREE, first half: index the types this repository declares.

    A type declaration is a node that declares a name and whose name is used somewhere in this
    repository in a type position. Both halves come off fields: `name` for the declaration and
    `type` for the use. That is why there is no list of declaration node types here, and it is
    also the index's one stated limit, which is that a type nothing references is not indexed.
    """
    by_qualified: dict[str, Node] = {}
    by_simple: dict[str, list[str]] = {}
    for root, _where in roots:
        package = _package_of(root)
        for node in descendants_named(root):
            named = node.child_by_field_name("name")
            if named is None:
                continue
            body = node.child_by_field_name("body")
            # A TYPE DECLARATION IS A NAME WITH A BODY OF DECLARATIONS. The body's own node
            # type says which: a grammar calls a type's body `class_body`, `enum_body` or
            # `declaration_list`, and a method's or a constructor's body a `block`. That
            # suffix is a naming convention the grammars share rather than a list of
            # per-language spellings, and it is the one thing that separates a class from a
            # constructor, which also carries a name and a body and no type.
            if body is None or not body.type.endswith(("_body", "declaration_list")):
                continue
            simple = text(named)
            qualified = f"{package}.{simple}" if package else simple
            by_qualified.setdefault(qualified, node)
            by_simple.setdefault(simple, []).append(qualified)
    return Types(by_qualified, by_simple)


def _dotted(node: Node) -> str:
    """A scoped name joined from its identifier children, never sliced from its text."""
    return ".".join(text(one) for one in descendants_named(node) if one.type.endswith("identifier"))


def _package_of(root: Node) -> str:
    for node in root.named_children:
        if node.child_by_field_name("body") is not None:
            continue
        if "package" in node.type or "namespace" in node.type:
            return _dotted(node)
    return ""


def imports_of(root: Node) -> dict[str, str]:
    """Each simple name this file may write, to the qualified name its import gives it.

    Read from the identifier children of each import, so a C# `global using System.Text;` and a
    Java `import static java.util.Map.entry;` are both joined rather than matched: a reader
    that slices the printed text has to know which words to drop, and `global` is the word it
    did not know about.
    """
    found: dict[str, str] = {}
    for node in descendants_named(root):
        if "import" not in node.type and "using" not in node.type:
            continue
        if node.child_by_field_name("body") is not None:
            continue
        name = _dotted(node)
        if not name or "." not in name:
            continue
        found[name.rsplit(".", 1)[-1]] = name
    return found


def declares_this_type(kind: Node | None, root: Node, types: Types) -> str | None:
    """QUESTION THREE. The qualified name this repository declares for `kind`, or None.

    The file's own imports answer first, because an import is the file saying which package a
    simple name means. Then the file's own package, because a file does not import its
    neighbours. A simple name that matches a declaration in neither is not this repository's,
    however many types of that name it declares elsewhere.
    """
    if kind is None:
        return None
    simple = type_name_of(kind)
    if not simple:
        return None
    imported = imports_of(root).get(simple)
    if imported is not None:
        return imported if imported in types.by_qualified else None
    package = _package_of(root)
    here = f"{package}.{simple}" if package else simple
    return here if here in types.by_qualified else None


class Keyed(NamedTuple):
    """A collection's declared key type, and the declaration that type resolves to."""

    key_type: Node
    declared_by: Node | None


def keyed_collection(use: Node, root: Node, types: Types) -> Keyed | None:
    """QUESTION FOUR, ANSWERED SIDEWAYS, AND THE PART THAT STILL NEEDS A LIST IS NAMED.

    The question I was asked was what a call does: for `map.put(key, value)`, resolve the
    receiver's type, ask whether it is a keyed collection, and say which argument is the key.
    The first step works. The second does not, and no walk can make it work: the receiver's
    type is `java.util.Map`, no part of `java.util` is in the repository, so there is no tree
    holding what `put` means. Answering it needs a list of method names or a type stub, and
    both are the thing this module exists to remove. That is the one of the four questions I
    cannot answer from the tree, and `map.put` is the case.

    So this asks a question the tree does answer, which turns out to be the stronger one. A
    collection declares its key type in its own type arguments: `Map<Mode, Integer>` says every
    key it can hold is a `Mode`, whatever method puts one there. The bound follows from the
    declaration rather than from the call, so `put`, `[k] =`, `set` and `insert` need not be
    told apart: they cannot exceed the declared key type between them.

    None means the declaration carries no type arguments, which is a raw collection or not a
    collection, and either way nothing here bounds it.
    """
    kind = type_node_of(use)
    if kind is None:
        return None
    arguments = kind.child_by_field_name("type_arguments")
    if arguments is None:
        arguments = next((one for one in kind.named_children
                          if one.type.endswith("arguments")), None)
    if arguments is None or not arguments.named_children:
        return None
    first = arguments.named_children[0]
    qualified = declares_this_type(first, root, types)
    declared_by = types.by_qualified.get(qualified) if qualified else None
    return Keyed(first, declared_by)


def key_partition(use: Node, root: Node, types: Types) -> Enumerated | None:
    """How many classes a keyed collection's declared key type imposes, or None.

    This is section 1 of the finite-testability specification applied to the case that fails
    today: partition-count, not value-count. A `Map<Mode, Integer>` whose `Mode` lists four
    values can reach four cells, so it is the specification's `closed-set-dispatch` vector at
    NEUTRAL with "partition = the closed Set's members, enumerable". A `Map<String, Integer>`
    has no enumerated key type and stays its `value-indexed-cache` vector at PROMISCUOUS.
    Today both read PROMISCUOUS.
    """
    keyed = keyed_collection(use, root, types)
    if keyed is None or keyed.declared_by is None:
        return None
    listed = enumerates(keyed.declared_by)
    if listed is None:
        return None
    return Enumerated(listed.members,
                      f"key type {type_name_of(keyed.key_type)} has {listed.members} values, "
                      f"by {listed.how}")
