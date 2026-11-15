# Why the four-language comparison test was retired, and what replaces it

`test_one_program_in_four_languages_reads_the_same.py` compared four closure classifiers that
no longer exist in the measurement path. It was written on 2026-11-14 because Paper A publishes
one column per language and four agents had built four classifiers overnight against one
specification, so whether those four columns were comparable was a question about our own
instrument that no lane could answer about itself.

It did its job twice before it became pointless.

It showed that C#, Java and TypeScript already agreed exactly on one program written four times,
four closed points, one open, nothing unsettled, with the same node type for the comparison and
evidence naming the four-member enum. That agreement was not designed. It was what the shared
specification bought, and it was worth knowing.

And it caught two defects in the classifiers it compared. Python read a switch arm's discriminant
as the arm's own pattern where the other three read the switch selector, which is two defensible
readings of one field that do not line up; the selector is correct, because what decides whether
a test can reach an arm is where the selector's value comes from. And extending the fixture to
the expression forms of the same decision exposed that tree-sitter names the discriminant field
on a `switch` statement and not on a `switch` expression, which had escalated every arm of every
switch expression in dotnet/yarp, 107 of its 1,443 points, all answerable.

## It also lied to its author twice, which is the part worth keeping

Its first version asserted exact totals over every point under the fixture, so it was really
asserting that the fixture held nothing else. Adding a second file per language broke all four
languages at once. Each case now counts the file it is about, because a fixture grows and a hand
count does not follow it.

And the fixture was built for the wrong question. It holds enums and comparisons, so when the
closure classifiers were retired and the same four languages were asked about state instead,
every language answered zero: the program has no class with a field in it. A fixture that cannot
exercise the reader that stays cannot check the four columns that get published.

## What replaces it

The spec at `~/dev/honest/open-honest/honest-framework/specs/finite-testability.md` locks fifteen
conformance cases in section 8, with a reason for each, and section 7 states the coverage matrix
as an obligation on the meter. That is the cross-language test this project actually needs, and
section 8 says both the gate and the meter should load the cases from
`finite-testability-vectors.json`.

That file does not exist. The fifteen cases live as prose in the spec and as Python literals in
`tests/test_finite_testability_*.py`, which is two copies and no source, and they already
disagree in scope: the repository's literals carry cases the spec never named.

Two things are known about that suite and both must be fixed in whatever replaces this test.
Zero of the fifteen cases pass by measurement, because the one field they turn on is hard-coded,
and the C# lane has written the three-line case that would separate a measurement from the
constant. And a Java map keyed by a four-member enum reads as unbounded where the spec locks it
as bounded, which is a conformance failure a shared vectors file would have caught.

## The fixture is kept

`/mnt/bigdisk/tmp/xlang` holds one program in four languages, in both statement and expression
form. Keep it. Whatever loads the shared vectors file will want a parallel fixture, and the
lesson about covering a construct's second spelling is in it.

## closure.py, retired 2026-11-14 by the coordinator

159 lines, written to stop four agents spelling one question four ways. Its two consumers were
`dotnet_closure` and `js_closure`, and when both went aside it became a module nothing reaches.

It was the right fix to the wrong problem. Four agents had written four closure classifiers with
four spellings of one record, and this module gave them one vocabulary. Then the classifiers
turned out to measure the declared domain of a value where the spec measures the partition the
comparisons impose, so the thing it coordinated should not have existed.

Two of its rules were right and belong wherever this question is answered next. `closed_share`
returns nothing while any point is unsettled, which stopped three agents publishing a floor as a
measurement: C# had settled 151 of dotnet/yarp's 1,443 points, a floor of 10.8 per cent and a
ceiling of 91.2. And closed plus open plus unsettled equals the decision-point count the row
already prints, so a reader can check the arithmetic on the row itself.

Its own docstring records the coordinator renaming a field on it after four agents had adopted
the field, breaking four modules and four test files for a word that carried no new information.
