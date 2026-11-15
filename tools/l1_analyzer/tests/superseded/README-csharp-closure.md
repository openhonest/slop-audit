# The C# closure classifier, superseded, and who owns each part of it

`dotnet_closure.py` and `test_closure.py` are here and not deleted. The module answered "is this
decision point's discriminant domain closed or open" for C#, built on 2026-11-14 against the
finite-testability specification, and retired the same night for two reasons.

It walks a parse tree by calling itself in three places, `_reads`, `_a_type_pattern` and
`_classify`, so its depth ceiling was set by whatever file it audited.
`test_a_deep_parse_tree_does_not_take_the_run_with_it` names that shape, and the note beside it
records twenty-two deleted copies of one walk and five repositories out of two hundred that
crashed on them. The one correct copy is `ts_nodes.descendants`, which keeps an explicit stack.
Moving this module took three of that test's five remaining names away, and the TypeScript
lane moved `js_closure.py:520 _head_name` and `js_closure.py:571 domain_of_expression` in the
same few minutes, so `test_no_reader_walks_a_parse_tree_by_calling_itself` is green: 12 passed,
nothing named.

And the question it answered was reframed. Adam's ruling is that the unit is the path rather than
the value domain: whether a unit test of one function can exercise every path through it using
that function's own parameters. A classifier sorting discriminants into closed and open answers a
question nobody is asking any more.

## Who owns each part

| what this module did | who owns it |
|---|---|
| node access, and the one correct tree walk | `ts_nodes.py` |
| where a name is declared | `state_refs.py` |
| reading a declared type as a node rather than as printed text | `mutable_state._declared_type_node` |
| a keyed collection's domain | `state_cells.py` |
| a collection's key type, and the classes it imposes | `resolve.key_partition` |
| the shared verdict vocabulary and its arithmetic | `closure.py`, which now has no users at all: both `dotnet_closure` and `js_closure` have gone, nothing in the package or the tests imports it, and `test_js_closure.py` went with that module. Its owner has a decision to make about it. |
| the L1.19 decision-point enumeration for C# | `dotnet_decisions.py`, still in the measurement path |

One question this module asked has no owner anywhere in the package: **whether a type belongs to
the repository being measured.** `dotnet_closure` answered it with a repository-wide index of
every declaration, keyed by name, with each file's namespace and `using` directives deciding
between two declarations of one name. The coordinator's count of 272 mislabelled boundary sites
sits in that gap.

## Three findings to keep, because they outlive the module

**Resolution costs nothing where the answer is already there.** `_base_name` found a
discriminant's name by printing the expression and splitting the text on `.` and `(`, where the
tree holds that name in a `name` field. Over every member access inside a discriminant in
dotnet/yarp, 1,543 of them, the text split and the field agreed 1,543 times and disagreed none.
So that read was wrong in principle and free in practice on that tree. It is the measurement to
quote when someone asks what replacing a text read buys: sometimes nothing, and the reason to do
it anyway is the case below.

**And the tree is better than a field where a grammar names no field.**
`_namespace_and_usings` read a file's namespace and imports by stripping `using`, `;` and
`static ` off the printed directive and testing for `=` to spot an alias. A `global using` does
not start with the word it strips, so that form is silently lost. The tree answers all four
forms with no stripping: the LAST NAMED CHILD of a `using_directive` is the namespace in a plain
using, a `global using`, a `using static` and an alias alike, and two named children is what
makes it an alias. Measured over yarp and Polly: 2,098 directives, 2,094 plain, 4 aliases, 0
global, so the defect is latent on those two trees and live on anything written since C# 10.

**A locked conformance case fails in five of nine languages, and it has nothing to do with this
module.** Three of dotnet/yarp's twenty-three unpredictable fields are written-out vocabularies:

    _validMethods       src/ReverseProxy/Configuration/RouteValidators/MethodsValidator.cs:12
                        8 string literals, HEAD through TRACE
    _headersToExclude   src/ReverseProxy/Forwarder/RequestUtilities.cs:75     17 entries, frozen
    _contentHeaders     src/ReverseProxy/Forwarder/RequestUtilities.cs:98     11 entries, frozen

Each is read as `Contains(headerName)` inside an `if`, so each genuinely drives a decision. Each
is called unpredictable, which §3 of the spec reserves for a partition that is provably unbounded,
while §8's `closed-set-dispatch` locks a written-out set at neutral with "partition = the closed
Set's members, enumerable". The cause is `closed_set_rule`, true for Python alone, so in C#, Java,
TypeScript, Go and Rust a set of literals cannot be recognised as closed. `resolve.key_partition`
does not reach them either: it bounds a collection by its declared KEY type, and these are keyed
by `string` and bounded by their own initialiser's contents. The two halves of §1's
partition-count are therefore split by language, the key type answered for nine and the contents
for one.

## One rule from the module worth lifting out before it is forgotten

A verdict of "closed" was only accepted when its evidence named the finite domain and its size,
"declared enum Status, which has 4 members" or "domain {true, false}". `classify_point` turned a
closed verdict whose evidence named neither back into a case. It moved zero points, because every
closed verdict here was already evidenced once a worse rule was corrected, so it is a ratchet
against the next bad rule rather than a repair. Three lanes each shipped a flattering closed rule
that night, so the ratchet is cheap insurance wherever a verdict is published.

## What is in this directory

    dotnet_closure.py   the module, 35,892 bytes, unchanged from its last green state
    test_closure.py     its tests, 25 of them passing when it was moved, including the
                        declaration-index fixture at /mnt/bigdisk/tmp/cs-index-fixture and a
                        sweep assertion over the checkout at /mnt/bigdisk/cslane/yarp
    conftest.py         one line, `collect_ignore_glob = ["*"]`, because this directory sits
                        under `testpaths` and a superseded test imports a module the package no
                        longer has. Without it, collection raises an ImportError and the whole
                        run stops rather than one test failing. It applies to this directory
                        only, and it is why these files can be kept rather than renamed or
                        deleted.
