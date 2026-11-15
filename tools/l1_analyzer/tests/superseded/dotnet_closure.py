"""Whether a C# decision point's discriminant domain is closed, open, or a case for Adam.

The vocabulary, the record and the arithmetic are `l1_analyzer.closure`, shared by nine
languages. What is here is only what C#'s grammar and C#'s type system can decide.

THE DECLARATION INDEX. A name is resolved against every declaration in the production tree
and not against the one file that uses it, because 575 of dotnet/yarp's 724 cases were a type
declared elsewhere in the same repository. A name with one declaration resolves to it. A name
with two or more conflicting declarations is settled only when the file's namespace and its
`using` directives leave one standing, and otherwise stays a case that says how many types
declare it. Picking one would invent a type. Every settled point records which of the two
settled it, because a unique declaration in the tree is an approximation and an unlabelled
approximation already cost a withdrawn figure.

THE EVIDENCE RULE. A point may be called CLOSED only when its evidence names the finite domain
and how big it is: "declared enum Status, which has 4 members", "declared bool, domain
{true, false}". Evidence naming only the shape of the test cannot support a closed verdict,
because it says nothing about the domain of the thing discriminated. `classify_point` enforces
this rather than trusting the rules above it: a closed verdict whose evidence names no set is
turned back into a case for Adam. Three lanes made the same error on one night, each of them
flattering the measured code, because a rule that cannot see a variable's type falls back on the
branch looking simple and simple always reads closed.

THE RULE. A decision point's discriminant is the set of values whose variation changes which
branch is taken. So this walk resolves a condition to the VARIABLES it reads and takes the
domain from those variables' declared types, looking through a boolean-valued call to its
receiver and its arguments. `if (flag)` over a `bool` is closed. `if (string.IsNullOrEmpty(name))`
is open, because the branch turns on an unbounded string and exhausting these two outcomes leaves
the rest of that string untested at the next predicate over it. `if (dict.TryGetValue(key, out v))`
is open for the same reason, through its argument. A call that returns an enum is closed, because
the expression's own domain is then that enum's members.

ANY OPEN READ MAKES THE POINT OPEN. A condition reading a bool and a string is open: the string
is still unexhausted when both bool values have been tried. A point is closed only when every
variable it reads resolves and every one of them is closed.

WHAT C# OFFERS. `enum` carries its members, so a switch over one is closed and says how many
tests exhaust it. A `bool` parameter, field or property is closed. A nullable annotation adds a
value and takes nothing away, so `bool?` is closed too. Against that, a type is resolved from
declarations in source, so a discriminant typed in the base class library resolves to nothing and
is escalated rather than guessed. The figures are in the lane's report; the recommendation is
Roslyn.

WHAT IS STILL WITH ADAM. One shape, and two spellings of it: closed at the decision site, or
closed under whole-program analysis.
  a type pattern         `if (consumer is IWebSocketsTelemetryConsumer c)`, whose implementations
                         are registered at startup: open where the decision is made, closed in
                         the container.
  a switch over literals `case "requests-started":` over an event-counter name, where the case
                         set is closed and the string switched on is not.
Both are left unsettled rather than guessed, which is what suppresses the share.

ONE SHAPE HE HAS RULED, AND IT IS SETTLED IN EVERY SPELLING. A null check is OPEN. `x != null`,
`x == null`, `x is null` and `x is not null` all have two outcomes while the reference's domain
is unbounded, which is the `x > 5` trap wearing a different operator. Escalating a case already
decided buries the real ones, so the pattern spellings are settled here rather than sent on.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import NamedTuple

from tree_sitter import Parser

from l1_analyzer import closure
from l1_analyzer.lang_cfg import LANG_CFG
from l1_analyzer.lang_spec import DECISION_NODE_TYPES
from l1_analyzer.scope import PRODUCTION, _read_source_bytes  # noqa: PLC2701
from l1_analyzer.ts_nodes import descendants

_LANG = "csharp"

# A variable of one of these types has a finite enumerable domain of its own. `bool?` has three
# values and is still finite.
_CLOSED_TYPES = frozenset({"bool", "Boolean", "System.Boolean", "bool?", "Boolean?"})

# A variable of one of these cannot be enumerated from source. `string` is here on Adam's words.
_OPEN_TYPES = frozenset({
    "int", "long", "short", "byte", "sbyte", "uint", "ulong", "ushort", "nint", "nuint",
    "float", "double", "decimal", "char", "string", "object", "dynamic",
    "Int32", "Int64", "Single", "Double", "Decimal", "String", "Object", "DateTime",
    "TimeSpan", "Guid",
})

_ORDERING = frozenset({">", "<", ">=", "<="})
_EQUALITY = frozenset({"==", "!="})
_LOGICAL = frozenset({"&&", "||"})

# Said the same way wherever it is reached, so a report can count the shape.
_UNENUMERABLE = "a domain source cannot enumerate"
_NULL_CHECK = "a null check: two outcomes over a reference whose own domain is unbounded"


def _text(node, source: bytes) -> str:
    return source[node.start_byte:node.end_byte].decode("utf-8", "replace")


class Declaration(NamedTuple):
    """One declaration of one name, and where in the tree it sits."""

    file: str        # repository-relative, as the enumeration spells it
    namespace: str   # the namespace holding it, "" when the file declares none
    type: str        # the declared type, as written
    kind: str        # "property", "method", "variable" or "parameter"


class Index(NamedTuple):
    """Every declaration this repository's production tree makes, by name.

    A NAME MAPS TO EVERY DECLARATION OF IT, not to the first one found. The reader this replaced
    looked at one file at a time, and 575 of dotnet/yarp's 724 cases were a type the tree does
    declare, in another file: a `bool Enabled` on an interface is read by every implementation
    of it, and an enum declared once is switched on everywhere.

    `visible` carries each file's own namespace and its `using` directives, which is how two
    declarations of one name are told apart. Where that cannot tell them apart, a name declared
    once in the whole tree is an approximation and not a resolution, so `Scope.how` records
    which of the two settled each point. A same-file reader produced a figure the coordinator
    had to withdraw to Adam, and an unlabelled approximation is the same mistake with more
    steps.

    ENUM AND SEALED NAMES ARE KEPT OUT OF `declarations` on purpose. They are type names and
    nothing resolves a variable through them, so filing them beside value-bearing names would
    manufacture a conflict every time a property and an enum share a word.
    """

    declarations: dict[str, tuple[Declaration, ...]]
    enums: dict[str, int]
    sealed: frozenset[str]
    visible: dict[str, frozenset[str]]


class Scope(NamedTuple):
    """How one file resolves the names a decision point reads.

    `conflicts` holds how many different types declare a name nothing could settle, so a case
    reads "Value is declared 3 times in the tree with different types" rather than the false
    "not declared in source". The old message said a thing the tree disproves.
    """

    types: dict[str, str]
    enums: dict[str, int]
    how: dict[str, str]
    conflicts: dict[str, int]
    sealed: frozenset[str]


# What settled a name. Constants because a census counts them and because an approximation has
# to be distinguishable from a resolution on the row itself.
OWN = "from this file's own declaration"
ONE_IN_THE_TREE = "from the one declaration in the tree"
AGREEING = "from declarations that agree on the type"
IMPORTED = "from the declaration this file imports"

_DECLARES = ("property_declaration", "method_declaration", "variable_declaration", "parameter")


def _namespace_and_usings(root, source: bytes) -> tuple[str, frozenset[str]]:
    """(the namespace this file declares, the namespaces it imports). A value: no I/O."""
    namespace, usings = "", set()
    for node in descendants(root, "named"):
        if node.type in ("namespace_declaration", "file_scoped_namespace_declaration"):
            name = node.child_by_field_name("name")
            if name is not None and not namespace:
                namespace = _text(name, source)
        elif node.type == "using_directive":
            said = _text(node, source).removeprefix("using").strip().rstrip(";").strip()
            said = said.removeprefix("static ").strip()
            if said and "=" not in said:
                usings.add(said)
    return namespace, frozenset(usings)


def _declared_in(node, source: bytes) -> list[tuple[str, str]]:
    """[(name, declared type)] for one declaration node. A value: no I/O."""
    kind = node.child_by_field_name("type")
    if kind is None:
        return []
    said = _text(kind, source)
    if node.type == "variable_declaration":
        names = [child.child_by_field_name("name") for child in node.named_children
                 if child.type == "variable_declarator"]
    else:
        names = [node.child_by_field_name("name")]
    return [(_text(name, source), said) for name in names if name is not None]


def index_of(repo: Path) -> Index:
    """Every declaration in this repository's production tree, by name.

    Not a declared boundary. It reads the tree through `scope._read_source_bytes`, which is the
    edge, and then decides things: which nodes declare a name, and what a file can see.

    The member count is kept for each enum because it is the evidence: four members means four
    tests exhaust it, and a reader can check that against the declaration.
    """
    files, _skipped, _test = _read_source_bytes(
        repo, LANG_CFG[_LANG]["extensions"], scope=PRODUCTION)
    parser = Parser(LANG_CFG[_LANG]["language"])
    declarations: dict[str, list[Declaration]] = {}
    enums: dict[str, int] = {}
    sealed: set[str] = set()
    visible: dict[str, frozenset[str]] = {}
    for path, source in files:
        root = parser.parse(source).root_node
        where = path.relative_to(repo).as_posix()
        namespace, usings = _namespace_and_usings(root, source)
        visible[where] = frozenset({namespace, ""}) | usings
        for node in descendants(root, "named"):
            if node.type == "enum_declaration":
                name = node.child_by_field_name("name")
                body = node.child_by_field_name("body")
                if name is not None:
                    enums[_text(name, source)] = sum(
                        1 for child in (body.named_children if body is not None else [])
                        if child.type == "enum_member_declaration")
            elif node.type in ("class_declaration", "record_declaration", "struct_declaration"):
                name = node.child_by_field_name("name")
                if name is not None and any(
                        child.type == "modifier" and _text(child, source).strip() == "sealed"
                        for child in node.children):
                    sealed.add(_text(name, source))
            elif node.type in _DECLARES:
                for name, said in _declared_in(node, source):
                    declarations.setdefault(name, []).append(
                        Declaration(where, namespace, said,
                                    node.type.removesuffix("_declaration")))
    return Index(declarations={name: tuple(found) for name, found in declarations.items()},
                 enums=enums, sealed=frozenset(sealed), visible=visible)


def resolve_tree_wide(index: Index) -> tuple[dict[str, str], dict[str, str],
                                             dict[str, tuple[Declaration, ...]]]:
    """(types, how, the contested names) for the part of a resolution no file can change.

    Computed once per repository. A name declared twice with the same type is not contested:
    two files can both say `bool`, and which one a third file means does not matter.
    """
    types: dict[str, str] = {}
    how: dict[str, str] = {}
    contested: dict[str, tuple[Declaration, ...]] = {}
    for name, found in index.declarations.items():
        said = {one.type for one in found}
        if len(said) == 1:
            types[name] = next(iter(said))
            how[name] = ONE_IN_THE_TREE if len(found) == 1 else AGREEING
        else:
            contested[name] = found
    return types, how, contested


def resolve_in(where: str, index: Index, local: dict[str, str],
               settled: tuple[dict[str, str], dict[str, str],
                              dict[str, tuple[Declaration, ...]]]) -> Scope:
    """How the file at `where` resolves every name: its own declarations first, the tree second.

    A contested name is settled only when the file's own namespace and its `using` directives
    leave one type standing. Otherwise it stays in `conflicts`, because picking one would invent
    a type, and that rule is now the rule for all four lanes.
    """
    tree_types, tree_how, contested = settled
    types = dict(tree_types)
    how = dict(tree_how)
    conflicts: dict[str, int] = {}
    seen = index.visible.get(where, frozenset({""}))
    for name, found in contested.items():
        near = {one.type for one in found if one.file == where or one.namespace in seen}
        if len(near) == 1:
            types[name], how[name] = next(iter(near)), IMPORTED
        else:
            conflicts[name] = len({one.type for one in found})
    for name, said in local.items():
        types[name], how[name] = said, OWN
        conflicts.pop(name, None)
    return Scope(types=types, enums=index.enums, how=how, conflicts=conflicts,
                 sealed=index.sealed)


def one_file_scope(root, source: bytes, enums: dict[str, int]) -> Scope:
    """A scope holding only what one file declares.

    What the classifier had before the index. Kept because a fixture asserting one rule should
    not need a repository to exercise it, and because measuring what the index buys means
    classifying the same tree both ways.
    """
    local = declared_types(root, source)
    return Scope(types=local, enums=enums, how={name: OWN for name in local},
                 conflicts={}, sealed=frozenset())


def _why_unresolved(said: str, scope: Scope) -> str:
    """The question an unresolved discriminant asks. Two questions, not one.

    A name the tree declares three times with three types is not undeclared, and saying it is
    sends a reader looking for a declaration that is already there.
    """
    name = _base_name(said)
    if name in scope.conflicts:
        return (f"{name} is declared {scope.conflicts[name]} times in the tree with different "
                "types, and this file's usings do not say which")
    declared = scope.types.get(name)
    if declared is not None:
        # The type is right there and bounds nothing: a collection, an interface, a class.
        # No index of any width buys this group, which is why it has to be countable.
        return (f"{name} is declared {declared}, a type this walk can neither enumerate nor "
                "rule unbounded")
    return f"the type of {name} is not declared anywhere in the tree"


def declared_types(root, source: bytes) -> dict[str, str]:
    """{identifier: the type text it was declared with} for one file. A value: no I/O.

    Parameters, locals, fields and properties by name and not by scope, so a name declared twice
    in one file resolves to the last one seen. A first classifier, and a limit worth stating.
    """
    found: dict[str, str] = {}
    for node in descendants(root, "named"):
        if node.type in ("parameter", "property_declaration"):
            name, kind = node.child_by_field_name("name"), node.child_by_field_name("type")
            if name is not None and kind is not None:
                found[_text(name, source)] = _text(kind, source)
        elif node.type == "variable_declaration":
            kind = node.child_by_field_name("type")
            if kind is None:
                continue
            said = _text(kind, source)
            for child in node.named_children:
                if child.type != "variable_declarator":
                    continue
                name = child.child_by_field_name("name")
                if name is not None:
                    found[_text(name, source)] = said
    return found


def _base_name(said: str) -> str:
    """The identifier a discriminant is rooted at. `t.Ready` is rooted at `Ready`, because the
    property's own declared type is what bounds the domain, not the object holding it."""
    return said.strip().split(".")[-1].split("(")[0].strip()


def _domain_of_type(said: str, scope: Scope):
    """(tag, declared, members) for a VARIABLE named `said`.

    `tag` is "bool", "enum", "open", or None when the type is not declared in source or this
    walk has no rule for it. The tag is kept apart from the evidence because the caller
    classifying a call needs to know whether the thing it resolved was a bool: a bool-valued
    call is looked through, an enum-valued one is the domain.
    """
    declared = scope.types.get(_base_name(said))
    if declared is None:
        return None, "", 0
    bare = declared.rstrip("?")
    if declared in _CLOSED_TYPES or bare in _CLOSED_TYPES:
        return "bool", declared, 3 if declared.endswith("?") else 2
    if bare in scope.enums:
        return "enum", bare, scope.enums[bare]
    if declared in _OPEN_TYPES or bare in _OPEN_TYPES:
        return "open", declared, 0
    return None, declared, 0


def _of_type(said: str, scope: Scope):
    """(domain, evidence) for a VARIABLE named `said`, or None when its type is unknown."""
    tag, declared, members = _domain_of_type(said, scope)
    how = scope.how.get(_base_name(said), "")
    told = f", {how}" if how else ""
    if tag == "bool":
        values = "{true, false, null}" if members == 3 else "{true, false}"
        return closure.CLOSED, f"declared {declared}, domain {values}{told}"
    if tag == "enum":
        return closure.CLOSED, (f"declared enum {declared}, which has {members} "
                                f"members{told}")
    if tag == "open":
        return closure.OPEN, f"declared {declared}, {_UNENUMERABLE}{told}"
    return None


# Nothing in here names a variable. A literal has one value, a predefined type is a type and not
# a thing, and `out var v` is a write.
_READS_NOTHING = frozenset({
    "integer_literal", "real_literal", "string_literal", "verbatim_string_literal",
    "raw_string_literal", "interpolated_string_expression", "character_literal",
    "boolean_literal", "null_literal", "predefined_type", "declaration_expression",
    "lambda_expression", "anonymous_method_expression", "this_expression", "base_expression",
    "implicit_object_creation_expression", "default_expression", "typeof_expression",
})

# These hold a discriminant rather than being one, so the walk goes through them.
_READS_THROUGH = frozenset({
    "parenthesized_expression", "prefix_unary_expression", "postfix_unary_expression",
    "binary_expression", "cast_expression", "await_expression", "checked_expression",
    "tuple_expression", "argument", "argument_list", "as_expression", "range_expression",
    "assignment_expression", "conditional_expression",
})

# Reading one of these is reading the value it ends at, so the whole text is the name and
# `_base_name` takes the last segment. `a?.Ready` is bounded by `Ready`, not by `a`.
_READS_AS_ONE = frozenset({
    "member_access_expression", "conditional_access_expression", "member_binding_expression",
    "element_access_expression",
})


def _reads(node, source: bytes, scope: Scope) -> tuple[list[str], list[str]]:
    """(the variables this expression reads, the node types this walk has no rule for).

    A call contributes its receiver and its arguments and not its own name, because the
    discriminant is what the call was given. A reference to an enum member is a constant and
    contributes nothing: `Status.Done` is one value, and the domain is the variable it is
    compared against.
    """
    kind = node.type
    if kind in _READS_NOTHING:
        return [], []
    if kind == "identifier":
        return [_text(node, source)], []
    if kind in _READS_AS_ONE:
        said = _text(node, source)
        if said.split(".")[0].strip().rstrip("?") in scope.enums:
            return [], []
        return [said], []
    if kind == "invocation_expression":
        names: list[str] = []
        unknown: list[str] = []
        function = node.child_by_field_name("function")
        if function is not None and function.type in _READS_AS_ONE:
            # `a.Foo` names its receiver `expression` and `a?.Foo` names it `condition`, so a
            # reader asking for one of the two silently loses the other: six of dotnet/yarp's
            # points read no variable at all because of it.
            receiver = (function.child_by_field_name("expression")
                        or function.child_by_field_name("condition"))
            if receiver is None and function.named_children:
                receiver = function.named_children[0]
            if receiver is not None:
                got, missed = _reads(receiver, source, scope)
                names += got
                unknown += missed
        arguments = node.child_by_field_name("arguments")
        for child in (arguments.named_children if arguments is not None else []):
            got, missed = _reads(child, source, scope)
            names += got
            unknown += missed
        return names, unknown
    if kind == "object_creation_expression":
        arguments = node.child_by_field_name("arguments")
        names, unknown = [], []
        for child in (arguments.named_children if arguments is not None else []):
            got, missed = _reads(child, source, scope)
            names += got
            unknown += missed
        return names, unknown
    if kind in _READS_THROUGH:
        names, unknown = [], []
        for child in node.named_children:
            got, missed = _reads(child, source, scope)
            names += got
            unknown += missed
        return names, unknown
    return [], [kind]


def _from_reads(node, source: bytes, scope: Scope):
    """(domain, evidence) for a compound expression, from the variables it reads.

    Any open read makes the point open, because that variable's remaining values are untested
    whatever the others do. Closed needs every read resolved and every one of them closed.
    """
    names, unknown_kinds = _reads(node, source, scope)
    resolved = [(name, _of_type(name, scope)) for name in names]
    for name, settled in resolved:
        if settled is not None and settled[0] == closure.OPEN:
            return closure.OPEN, f"reads {name}, {settled[1]}"
    unresolved = [name for name, settled in resolved if settled is None]
    closed = [(name, settled[1]) for name, settled in resolved if settled is not None]
    if closed and not unresolved and not unknown_kinds:
        return closure.CLOSED, "reads " + "; ".join(f"{n}, {e}" for n, e in closed)
    if unresolved:
        return None, _why_unresolved(unresolved[0], scope)
    if unknown_kinds:
        return None, f"a {unknown_kinds[0]} this walk has no rule for"
    return None, "this discriminant reads no variable this walk could name"


def _a_constant(node, source: bytes, scope: Scope) -> bool:
    """Whether this operand is one value rather than a domain. A literal is, and so is a
    reference to an enum member: `Status.Done` is one value, and what varies is the thing it
    is compared against."""
    if node.type in _READS_NOTHING:
        return True
    if node.type == "member_access_expression":
        return _text(node, source).split(".")[0].strip().rstrip("?") in scope.enums
    return False


def _combine(verdicts):
    """(domain, evidence) for an expression whose branch turns on several operands.

    OPEN ABSORBS. One open operand leaves its own values untested whatever the others do, so
    the point is open even when another operand could not be resolved at all. Escalate only
    when nothing is open and something is unknown; closed needs every operand closed.
    """
    if len(verdicts) == 1:
        return verdicts[0]
    for domain, evidence in verdicts:
        if domain == closure.OPEN:
            return closure.OPEN, f"an operand is open: {evidence}"
    for domain, evidence in verdicts:
        if domain is None:
            return None, evidence
    return closure.CLOSED, "every operand closed: " + "; ".join(e for _d, e in verdicts)


# The parts of a switch that are not the thing it switches on.
_SWITCH_BODY = frozenset({"switch_body", "switch_expression_arm", "switch_section"})


def _switch_value(node):
    """The expression a switch arm decides on, found by walking up to the switch itself.

    A SWITCH EXPRESSION HAS NO NAMED FIELDS in this grammar. `s switch { ... }` gives back
    `switch_expression` with three unnamed children, so asking it for `value` returned nothing
    and every arm of every switch expression was escalated for want of a discriminant: 107 of
    dotnet/yarp's 1,443 points, all of them answerable. The statement form does name the field,
    which is why the fixture passed while a real repository did not.
    """
    parent = node.parent
    while parent is not None:
        if parent.type in ("switch_statement", "switch_expression"):
            said = (parent.child_by_field_name("value")
                    or parent.child_by_field_name("condition"))
            if said is not None:
                return said
            for child in parent.named_children:
                if child.type not in _SWITCH_BODY:
                    return child
            return None
        parent = parent.parent
    return None


# The one shape still with Adam, in its two spellings, and the question each carries to him.
_WITH_ADAM = {
    "is_pattern_expression":
        "closed at the decision site or closed under whole-program analysis: the "
        "implementations of an interface are registered at startup, so the set is open here "
        "and closed in the container",
    "switch over literals":
        "closed at the decision site or closed under whole-program analysis: the case set is "
        "closed and the value switched on is not",
}

# A pattern that tests a TYPE rather than a value. The question is whether the hierarchy is
# sealed, which is the case with Adam; anything else is a value and resolves like one.
_TYPE_PATTERNS = frozenset({"declaration_pattern", "type_pattern", "recursive_pattern"})


def _a_type_pattern(pattern) -> bool:
    if pattern.type in _TYPE_PATTERNS:
        return True
    if pattern.type == "negated_pattern" and pattern.named_children:
        return _a_type_pattern(pattern.named_children[0])
    return False


def _classify(node, source: bytes, scope: Scope):
    """(domain, evidence) for one discriminant expression. `domain` is None to escalate."""
    said = _text(node, source)
    if node.type == "binary_expression":
        operator = node.child_by_field_name("operator")
        symbol = _text(operator, source).strip() if operator is not None else ""
        left, right = node.child_by_field_name("left"), node.child_by_field_name("right")
        if symbol in _ORDERING:
            return closure.OPEN, "an ordering comparison, which leaves the rest of the domain"
        if symbol in _LOGICAL and left is not None and right is not None:
            return _combine([_classify(left, source, scope),
                             _classify(right, source, scope)])
        if symbol in _EQUALITY and left is not None and right is not None:
            sides = (_text(left, source).strip(), _text(right, source).strip())
            if "null" in sides:
                return closure.OPEN, _NULL_CHECK
            # Each operand classified in its own right rather than flattened to the variables
            # the whole comparison reads. `Kind(s) == Status.New` turns on an enum-returning
            # call, and flattening it would read the string handed to that call instead.
            varying = [side for side in (left, right)
                       if not _a_constant(side, source, scope)]
            if varying:
                settled = _combine([_classify(side, source, scope)
                                    for side in varying])
                if settled[0] is not None:
                    return settled
            named = [name for name in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", said)
                     if name in scope.enums]
            if named:
                return closure.CLOSED, (f"compared against a member of enum {named[0]}, "
                                        f"which has {scope.enums[named[0]]} members")
            return (settled if varying
                    else (None, "two constants compared, so nothing varies here"))
    if node.type == "prefix_unary_expression" and node.named_children:
        return _classify(node.named_children[-1], source, scope)
    if node.type == "parenthesized_expression" and node.named_children:
        return _classify(node.named_children[0], source, scope)
    if node.type == "is_pattern_expression":
        pattern = node.child_by_field_name("pattern")
        shape = " ".join(_text(pattern, source).split()) if pattern is not None else ""
        if shape in ("null", "not null"):
            return closure.OPEN, _NULL_CHECK
        if pattern is not None and not _a_type_pattern(pattern):
            # A constant or value pattern, so the domain is the thing being matched.
            matched = node.child_by_field_name("expression")
            if matched is not None:
                return _classify(matched, source, scope)
        return None, _WITH_ADAM["is_pattern_expression"]
    if node.type == "invocation_expression":
        # A CALL IS NOT CLOSED FOR RETURNING A BOOL. Its truth is a function of whatever it was
        # given, so the domain lives in the receiver and the arguments and this looks through to
        # them. A call returning an ENUM is closed, because the expression's own domain is then
        # the enum's members.
        function = node.child_by_field_name("function")
        tag, declared, members = _domain_of_type(
            _text(function, source) if function is not None else said, scope)
        if tag == "enum":
            return closure.CLOSED, (f"a call returning enum {declared}, which has "
                                    f"{members} members")
        if tag == "open":
            return closure.OPEN, f"a call returning {declared}, {_UNENUMERABLE}"
        return _from_reads(node, source, scope)
    if node.type in ("identifier", "member_access_expression"):
        settled = _of_type(said, scope)
        if settled is None:
            return None, _why_unresolved(said, scope)
        return settled
    return _from_reads(node, source, scope)


# A count of members, or a set written out. Either names the domain; neither can be produced by
# a rule that only noticed the branch had two arms.
_A_FINITE_DOMAIN = re.compile(r"\{[^}]+\}|\b\d+ members\b")


def names_a_finite_domain(evidence: str) -> bool:
    """Whether this evidence names the finite set and its size that CLOSED claims.

    The guard is evidential because every closed-verdict error found on 2026-11-14 came of a
    rule that could not see a type and fell back on the branch looking simple. Checking the
    sentence catches that whatever invented it, which is why this is a function rather than a
    rule inside each classifier.
    """
    return bool(_A_FINITE_DOMAIN.search(evidence))


def _discriminant(node):
    """The expression a decision point turns on: an `if`'s condition, a switch's value."""
    if node.type in ("if_statement", "conditional_expression"):
        return node.child_by_field_name("condition") or (
            node.named_children[0] if node.named_children else None)
    return _switch_value(node)


def _unwrapped(node):
    """The same expression with its parentheses off, so `if ((o is IThing t))` is named after
    the pattern rather than after a bracket."""
    while (node is not None and node.type == "parenthesized_expression"
           and node.named_children):
        node = node.named_children[0]
    return node


def classify_point(node, source: bytes, scope: Scope):
    """(domain, evidence, construct) for one decision point, from its discriminant.

    `construct` is the DISCRIMINANT's node type and not the decision point's, because every
    point in a C# tree is an `if_statement` or a `switch_section` and nothing follows from
    that, while `identifier` against `invocation_expression` is the difference between a
    cross-file rule settling a point and needing a type checker.
    """
    discriminant = _unwrapped(_discriminant(node))
    if discriminant is None:
        return None, f"this {node.type} has no discriminant this walk could read", node.type
    domain, evidence = _classify(discriminant, source, scope)
    if domain == closure.CLOSED and not names_a_finite_domain(evidence):
        return None, ("a closed verdict needs the finite domain and its size named, and this "
                      f"evidence names neither: {evidence}"), discriminant.type
    if node.type not in ("if_statement", "conditional_expression"):
        # A switch over an open value is the second spelling of the shape with Adam, not a
        # plain open: its case set is closed even though the value is not, and he has not
        # ruled which decides.
        if domain == closure.OPEN and _UNENUMERABLE in evidence:
            return None, _WITH_ADAM["switch over literals"], discriminant.type
    return domain, evidence, discriminant.type


def points_of(repo: Path) -> list[closure.Point]:
    """Every decision point in this repository's production tree, as shared Points.

    The count equals the enumeration L1.19 publishes, because it is the same scope, the same
    node types and the same grammar.
    """
    index = index_of(repo)
    settled = resolve_tree_wide(index)
    files, _skipped, _test = _read_source_bytes(
        repo, LANG_CFG[_LANG]["extensions"], scope=PRODUCTION)
    parser = Parser(LANG_CFG[_LANG]["language"])
    kinds = DECISION_NODE_TYPES[_LANG]
    found: list[closure.Point] = []
    for path, source in files:
        root = parser.parse(source).root_node
        where = path.relative_to(repo).as_posix()
        # The file's own declarations in front of the repository-wide index, so a local wins.
        scope = resolve_in(where, index, declared_types(root, source), settled)
        for node in descendants(root, "named"):
            if node.type not in kinds:
                continue
            domain, evidence, construct = classify_point(node, source, scope)
            found.append(closure.Point(
                file=where, line=node.start_point[0] + 1, construct=construct,
                domain=domain, evidence=evidence,
                source=_text(node, source).replace("\n", " ")[:160]))
    return found


def by_evidence(points: list[closure.Point]) -> Counter[str]:
    """How many points each piece of evidence settled, for a reader checking the classifier."""
    return Counter(one.evidence for one in points)
