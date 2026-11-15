# When a pattern is allowed, and when it is not

Three steps, in order. Take the structure the producer offers. Pass a flag to make the producer offer one where it does not. Match a pattern only where neither exists.

This note is for what the parse tree cannot reach. A program's source has a grammar. So a measure over source asks the tree and never matches text, and `l1_analyzer/resolve.py` is being built to answer those questions once for every language. Everything else the harness reads is somebody's output: a test runner's console lines, a config file, a comment, a file name. Those have no grammar to ask, and the question is not whether to match a pattern but whether a pattern is the best reading available.

## The three steps, in order

**Take the structure the producer already offers.** The istanbul coverage report is JSON and the lane parses it. `jest --showConfig` is JSON and the lane parses it, which is how a project's own `rootDir` reaches our scope. Every `package.json` is JSON. None of these needs a pattern and none has one, which is the state to get the rest into.

**Pass a flag to make the producer offer one.** Most of the patterns in `js_trace` exist because a runner was asked for a report meant for a person. Each of these runners will print machine-readable output instead, and each flag is built in. So asking for it adds no dependency the project does not declare and edits none of its configuration. The flags are `--reporter=json` for vitest, `--json` for jest, `--reporter json` for mocha, `--test-reporter=json` for node's own runner, and `--reporter=json` for playwright. Two cautions before any of this is done. A JSON reporter replaces the console output the determinism check reads today, so the two readings have to move together. And a project whose own test script already names a reporter may refuse a second one, in which case the run is the project's and the pattern stays.

**Match a pattern only where neither exists, and say so on the row.** Four readings are left after the flags, and each one is a case where nothing better is on offer.

## The sites this applies to

| site | what it reads | why a pattern | what would replace it |
|---|---|---|---|
| `js_trace.py:1295` to `1321`, six patterns | a runner's console output for a failure count, a leading `FAIL` or cross, four error class names, and an ANSI colour escape | three runners report no failure count unless asked | the flags above, for every runner but karma |
| karma, through the same table | the same console output | karma's JUnit output needs `karma-junit-reporter`, which is a package most projects do not declare, and declaring it for them is forbidden | nothing. This is the one runner that keeps the pattern |
| `js_decisions.py:410` `_aliases_in` | a `tsconfig.json` `paths` block | tsconfig allows comments and trailing commas, so `json.loads` refuses the file | a JSON parse that tolerates both, which is what the file needs anyway |
| `scope.py:260` to `382` | a file name and a directory name, to tell a test from production | a path has no grammar | ask whether the project's own build runs the file. This is the misclassification already escalated at 4.5 per cent of this lane's points and 39.3 per cent on one repository |
| `honest_code.py:330` `_ALLOW` | an allowance written in a source comment | a comment has no grammar under it | nothing |
| `indicators.py:908` | `any` and `unknown` inside the string a cast call was handed | a type written inside a string literal has no tree until something parses that string | parsing the string as a type, which only matters if anyone finds a repository where it changes the count |

A pattern over a runner's console output is a reading of a message that runner chose to print, and it changes between minor versions without telling anyone. That is a different risk from a pattern over source, which is wrong the moment a construct appears that the pattern's author did not think of. Both fail quietly and both flatter whoever wrote the pattern, so the defence is the same in each case: the row says what was read and how. A row whose number came from a console line should say that, and a row whose number came from a JSON report should say that too, because a reader comparing two rows cannot otherwise tell which instrument produced which.
