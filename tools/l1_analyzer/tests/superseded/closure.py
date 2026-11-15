"""What a decision point's discriminant domain is, named once for all nine languages.

L1.19 asks whether an application's decision space can be exhaustively exercised. A decision
point is CLOSED when the domain of the value it discriminates on is finite and enumerable from
source, so a finite test set exhausts it: an enum's members, a sealed hierarchy, a boolean, a
literal union, a dispatch table's key set, a configuration flag's declared values. It is OPEN
when that domain is not: an unbounded numeric, an open string, external input, an interface
whose implementations are unrestricted.

THE ARITY OF THE BRANCH IS NOT THE QUESTION, and the coordinator's first specification got
this wrong on 2026-11-14 by justifying the rule with outcome counts. `if (x > 5)` over an int
distinguishes two outcomes and two tests take both arms, so by outcome count every binary
branch is closed and the measure collapses. The distinction lives at the variable: an
enum-typed variable has a complete finite domain, so exhausting its decision points exhausts
the variable, while covering `x > 5` leaves the rest of the int range untested at a later
`x > 10`. So a null check, a numeric equality and a type-guard call are all OPEN, however few
arms they have.

UNSETTLED IS NOT A THIRD VERDICT, IT IS AN ESCALATION. Adam refused a third bucket in those
terms: "if walking the AST is unable to determine closure, I want you to escalate the specific
case to me. right now, you are making a theoretical statement, and I suspect it of faulty
logic." He was right to: the coordinator had invented the category from reflection and DI
registration, and when the lanes measured it the real shapes were mundane and far larger. So
an unsettled point carries its file, its line and its source text, and `closed_share` refuses
to answer at all while any remain, because a share over the settled points alone is a share
over whatever the walk could read, which is the same defect as taking a denominator from the
coverage collector.

WHY THIS MODULE EXISTS. Four lanes built four closure modules in one night, `decision_domain`
for Python, `js_closure`, `java_closure` and `dotnet_closure`, with four spellings of one
record: path or file or where, source or text, kind or shape or question. `java_closure.Point`
went further and typed its verdict `closed: bool`, which cannot represent the escalation the
instruction asks for. That is the shape that cost this study 46 rows the same night, when
`tally.py` and `gaps.py` each respelled the four-readings rule instead of calling
`run_panel.what_this_row_still_owes`, beside a test file named
`test_what_a_row_still_owes_is_spelled_once.py`. The verdict vocabulary and the share
arithmetic are the part that is identical in all nine languages, so they live here, and each
language module keeps only the classification its own grammar and type system can do.
"""
from __future__ import annotations

from typing import Literal, NamedTuple

CLOSED = "closed"
OPEN = "open"

Domain = Literal["closed", "open"]


class Point(NamedTuple):
    """One decision point, where it is, what its discriminant's domain is, and on what evidence.

    `domain` is None when this walk could not settle it. None rather than a third string,
    because a reader who writes `if point.domain == "unsettled"` has made a verdict out of an
    absence, and the whole argument above is that it is not one.

    `evidence` carries the reason for the verdict in words a person can check, and it is one slot
    because a settled point and an unsettled one are answering the same question from opposite
    ends. Settled, it is the evidence: "enum Status has 4 members", "parameter annotated bool",
    "an ordering comparison, so the domain is unbounded whatever the arity". Unsettled, it is
    the question that was not answered: "the truth of a bare name", "membership in something
    not written out here". A classification nobody can check is one nobody should publish, and
    an escalation that does not name its question cannot be ruled on.

    `construct` IS THE DISCRIMINANT'S NODE TYPE, NOT THE DECISION POINT'S, and leaving that
    unsaid cost a round of broken tests on 2026-11-14. The field said only "the grammar's node
    type" and two lanes read it two ways. The TypeScript lane put the discriminant's type there
    and said why in its own test: every point in its fixture is an `if_statement` and nothing
    follows from that, while `identifier` against `call_expression` is the difference between a
    cross-file rule settling a point and needing a type checker. The Python lane put the
    decision point's type there and got three groups with `if_statement` at 1,381 of them, true
    and useless, which is what made it ask for a sixth field. The TypeScript reading is the
    right one: the discriminant's shape predicts what would settle the point, and that is what
    a ruling acts on. So `shapes` groups on `construct`, and a lane whose grammar needs a finer
    split than the node type gives, such as Python needing `in` told apart from `==` inside one
    `comparison_operator`, carries that in `evidence` as a short controlled phrase.

    THE COORDINATOR ALSO RENAMED THIS FIELD TO `why` FOR TEN MINUTES. That broke four language
    modules and four test files, 23 failures, for a word carrying no information the old one
    did not, after all four lanes had already adopted `evidence`. Renaming a field on a shared
    record after its callers exist is a breaking change whoever makes it, and the fix was to
    revert the name and keep the one correction that was real.

    Keep `evidence` to a short phrase and spell the same question the same way every time,
    because `shapes` groups on the string. Four lanes wording one question four ways is the
    drift this module exists to stop.
    """

    file: str                   # repository-relative, as the enumeration spells it
    line: int                   # 1-indexed
    construct: str              # the DISCRIMINANT's node type, e.g. "identifier", "call"
    domain: Domain | None       # None means escalate this point, do not bucket it
    evidence: str                # the evidence when settled, the question when not
    source: str                 # the line as the author wrote it


class Tally(NamedTuple):
    """A tree's decision points by domain, with the unsettled ones kept rather than counted.

    `unsettled` holds the Points themselves and not a number, because the instruction is to
    escalate each case. A count is what you keep when you have decided not to look.
    """

    closed: int
    open: int
    unsettled: tuple[Point, ...]


def tally_of(points: list[Point]) -> Tally:
    return Tally(
        closed=sum(1 for one in points if one.domain == CLOSED),
        open=sum(1 for one in points if one.domain == OPEN),
        unsettled=tuple(one for one in points if one.domain is None),
    )


def total(tally: Tally) -> int:
    """Every point the walk saw, which must equal the count the row publishes.

    The two are the same enumeration, so a reader can check the arithmetic on the row itself.
    If they differ, one of the two walked a different file set and the share is over a
    denominator nothing published.
    """
    return tally.closed + tally.open + len(tally.unsettled)


def closed_share(tally: Tally) -> float | None:
    """The share of this tree's decision space that is exhaustively testable, or None.

    None while anything is unsettled, and None over an empty tree. Refusing is the point: on
    dotnet/yarp a same-file walk settled 151 of 1,443 points, which is a floor of 10.8 per cent
    and a ceiling of 91.2, and on four TypeScript repositories 66 to 75 per cent went unsettled.
    A share published over the settled points alone would have read 34.0 per cent for this very
    repository and 41.5 for httpie/cli, and neither is a fact about the code.
    """
    if tally.unsettled:
        return None
    counted = tally.closed + tally.open
    if counted == 0:
        return None
    return round(100.0 * tally.closed / counted, 1)


def shapes(tally: Tally, most: int) -> list[tuple[str, int, Point]]:
    """The unsettled points grouped by the question they ask, largest group first, with an example.

    Grouped on `construct`, the discriminant's node type: see the Point docstring. Largest
    first because that is the order a ruling pays off in: 343 of apache/echarts' points turn on `if (__DEV__)`,
    which one cross-file rule settles, and 245 of dotnet/yarp's are one type-pattern question.
    The example carries the file, the line and the source, so a group goes up as code rather
    than as a category.
    """
    first: dict[str, Point] = {}
    counts: dict[str, int] = {}
    for one in tally.unsettled:
        counts[one.construct] = counts.get(one.construct, 0) + 1
        first.setdefault(one.construct, one)
    ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    return [(name, count, first[name]) for name, count in ranked[:most]]
