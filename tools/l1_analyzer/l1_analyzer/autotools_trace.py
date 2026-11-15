"""Measure a repository whose own build is autotools and whose suite is `make check`.

WHY THIS EXISTS. mono/mono is in the Paper A panel and nothing in the C# lane can start its
build. It ships no solution a .NET SDK can drive: the only one within reach is `msvc/mono.sln`,
a Visual Studio C++ solution for building the runtime on Windows, and the .csproj files under
its test directories are fixtures for its own MSBuild tests. Its real build is
`./autogen.sh && make`, and its real suite is `make check`. Measured through `dotnet test` it
read 398,271 enumerated decision points and a suite that never ran, which says nothing about
mono and everything about which build tool we pointed at it.

This is the fourth build system the harness drives, beside Apache Ant, make with jtreg, and
Bazel, and it is registered in `build_systems` with them so that the install step and both
indicators ask one question and get one answer.

WHAT IT DOES NOT PROMISE. A branch coverage share. The suite runs and the share is owed, which
is the state openjdk/jdk is in for the same reason: the build produces its own runtime and
nothing this harness supplies can instrument it. mono ships a coverage profiler of its own, and
using a project's own profiler would be legitimate where supplying ours is not, but that is a
reading nobody here has taken yet and a refusal that names what is missing is worth more than a
number nobody checked. The suite is run anyway, because the run establishes that the tests
execute and how many pass, and because a refusal should carry the evidence of the thing it could
not measure.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from l1_analyzer import disclosure
from l1_analyzer.pytest_trace import (
    L1Result,
    RunWords,
    _na as na,
    _run_untrusted as run_untrusted,
    determinism_tally,
)

# The three files that say a repository builds itself with autotools, and the target that says
# it tests itself with make. All four, so that a repository shipping a vendored configure, or a
# Makefile with no check target, is not taken from the lane that already measures it.
_AUTOGEN = "autogen.sh"
_CONFIGURE_AC = "configure.ac"
_MAKEFILE_AM = "Makefile.am"

# What the build needs on the machine. `shutil.which` is asked for each by name, because the
# shared runner raises FileNotFoundError for a program that is not there, and a host missing one
# would have raised out of the install rather than saying which one.
_NEEDS = ("make", "autoconf", "automake", "libtool", "g++", "gcc")

# Seconds each phase may take. Configure that has not finished in half an hour is not going to.
# The build and the suite are each given the caller's bound, because for a repository of this
# size they are the whole of the time.
CONFIGURE_TIMEOUT = 1800.0
BUILD_TIMEOUT = 21600.0

_NO_SHARE = (
    "the suite was run by this repository's own `make check` and no branch coverage was "
    "collected: the tests run under the runtime this build produced, and no collector this "
    "harness supplies can instrument it. mono ships a coverage profiler of its own, which "
    "would be the project's own tool rather than one of ours, and no reading has been taken "
    "with it yet")


def recognises(repo: Path) -> bool:
    """Whether this repository builds itself with autotools and tests itself with make.

    All three files at the root. A repository that ships only a `configure` is a repository
    somebody else's driver may already claim, and `jtreg_trace.recognises` asks for exactly that
    file beside two of its own.
    """
    return all((repo / name).is_file() for name in (_AUTOGEN, _CONFIGURE_AC, _MAKEFILE_AM))


def missing_tools() -> list[str]:
    """Which of the programs this build needs are not on this machine. A read of PATH."""
    return [name for name in _NEEDS if shutil.which(name) is None]


def _env() -> dict[str, str]:
    """The environment the build is handed. The runner's own allowlist, plus nothing of ours."""
    return {}


def jobs() -> int:
    """How many compiler jobs to ask for. A third of the machine, because three other language
    lanes share it and a build that takes every core starves whichever suite is timing itself."""
    return max(1, (os.cpu_count() or 2) // 3)


def install(repo: Path, scratch: Path, timeout_seconds: float) -> dict[str, object]:
    """Configure and build this repository with its own autotools build.

    NOT DECLARED A BOUNDARY, because it reaches nothing itself. It asks `missing_tools` which
    programs are on PATH and it asks `run_untrusted` to run two commands, and `run_untrusted`
    is the declared edge. Declaring it here as well put one I/O act behind two declarations,
    which is what `test_the_boundary_declaration` catches; the Java lane made the same mistake
    in the same sweep.

    `timeout_seconds` is the caller's bound on the whole install and is spent on the build,
    which is the part that takes the time. Configure gets its own smaller bound.

    The install is verified by the build exiting zero, and by nothing else. A tree this large
    produces many programs and naming one of them here would be naming mono's, in a module that
    is not about mono.
    """
    absent = missing_tools()
    if absent:
        said = (f"{', '.join(absent)} {'is' if len(absent) == 1 else 'are'} not installed on "
                f"this machine, so this repository's own build cannot be run here at all")
        return {"installed": False, "verified": said, "by": None, "attempts": [said],
                "jdk": None}
    attempts: list[str] = []
    configured = run_untrusted(["bash", _AUTOGEN, f"--prefix={scratch / 'prefix'}"],
                               cwd=repo, env=_env(),
                               timeout_seconds=min(timeout_seconds, CONFIGURE_TIMEOUT))
    attempts.append(f"bash {_AUTOGEN}")
    if configured.returncode == 124:
        said = (f"`bash {_AUTOGEN}` was stopped by this harness"
                + disclosure.timeout_note(min(timeout_seconds, CONFIGURE_TIMEOUT)))
        return {"installed": False, "verified": said, "by": f"bash {_AUTOGEN}",
                "attempts": attempts, "jdk": None, "ours_ran_out": True}
    if configured.returncode != 0:
        return {"installed": False,
                "verified": f"`bash {_AUTOGEN}` exited {configured.returncode}: "
                            f"{disclosure.tail(configured.stdout, configured.stderr)}",
                "by": f"bash {_AUTOGEN}", "attempts": attempts, "jdk": None}
    built = run_untrusted(["make", f"-j{jobs()}"], cwd=repo, env=_env(),
                          timeout_seconds=min(timeout_seconds, BUILD_TIMEOUT))
    attempts.append(f"make -j{jobs()}")
    if built.returncode == 124:
        said = ("`make` was stopped by this harness"
                + disclosure.timeout_note(min(timeout_seconds, BUILD_TIMEOUT)))
        return {"installed": False, "verified": said, "by": "make", "attempts": attempts,
                "jdk": None, "ours_ran_out": True}
    if built.returncode != 0:
        return {"installed": False,
                "verified": f"`make` exited {built.returncode}: "
                            f"{disclosure.tail(built.stdout, built.stderr)}",
                "by": "make", "attempts": attempts, "jdk": None}
    return {"installed": True,
            "verified": "this repository's own autotools build configured and compiled; that "
                        "its tests compile is proved by the suite running, not by this step",
            "by": f"bash {_AUTOGEN} && make -j{jobs()}", "attempts": attempts, "jdk": None}


def run_the_suite(repo: Path, timeout_seconds: float):  # noqa: ANN201 - the runner's own type
    """One run of this repository's own `make check`. Not a boundary: `run_untrusted` is."""
    return run_untrusted(["make", "check"], cwd=repo, env=_env(),
                         timeout_seconds=timeout_seconds)


def _ran_tests(output: str) -> bool:
    """Whether a `make check` run executed anything, read from automake's own summary.

    automake's test harness prints a block of counters, and `# TOTAL:` is the line it always
    prints when it ran a suite at all. A run that built nothing prints none of them.
    """
    return "# TOTAL:" in output or "# PASS:" in output


def decision_space_coverage(repo: Path, timeout_seconds: float,
                            runtime_override: str | None) -> L1Result:
    """L1.19 for an autotools repository: the suite is run and the share is owed.

    `runtime_override` is accepted and not used. The suite runs under the runtime this build
    produced and no other runtime can run it, which is the same reason `jtreg_trace` gives.
    """
    done = run_the_suite(repo, timeout_seconds)
    said = done.stdout + done.stderr
    if done.returncode == 124:
        return na("the test suite timed out before anything could be measured"
                  + disclosure.timeout_note(timeout_seconds))
    if not _ran_tests(said):
        return na(f"`make check` printed no test summary, so no test executed: "
                  f"{disclosure.tail(done.stdout, done.stderr)}")
    return na(f"{_NO_SHARE}; the suite did run: {disclosure.tail(done.stdout, done.stderr)}")


def test_determinism(repo: Path, runs: int, timeout_seconds: float,
                     runtime_override: str | None) -> L1Result:
    """L1.20 for an autotools repository: `make check` run `runs` times, counting clean runs.

    The order within a run is whatever the project's own harness chose, which is what the C#
    wording means by scheduler-varied rather than seed-controlled. A run that executed nothing
    is not a determinism result and the tally says so rather than reporting a misleading 0.
    """
    def outcomes():
        for _ in range(runs):
            done = run_the_suite(repo, timeout_seconds)
            yield done.returncode, done.stdout + done.stderr

    words: RunWords = {
        "unit": "run",
        "timed_out": "a randomized run timed out",
        "no_runs": "no run of `make check` was made",
        "describe": "`make check` runs passed cleanly (order is whatever this project's own "
                    "harness chose, not seed-controlled)",
        "build_failed": "every test that ran passed and the run still exited non-zero, which "
                        "is a build that failed rather than a flaky suite",
    }
    return determinism_tally(
        outcomes(), words,
        _ran_tests,
        lambda output: disclosure.tail(output, ""),
        lambda code, output: f"`make check` exited {code} without running a test: "
                             f"{disclosure.tail(output, '')}",
        _tests_failed,
        timeout_seconds=timeout_seconds,
    )


def _tests_failed(output: str) -> bool:
    """Whether a `make check` run had a test fail, read from automake's own counters.

    automake prints `# FAIL:` and `# ERROR:` with a count beside each. A zero in both means the
    suite was green and a non-zero exit came from somewhere else, which is the difference
    between a flaky suite and a broken build and the reason this is a callback at all.
    """
    for line in output.splitlines():
        marked = line.strip()
        for counter in ("# FAIL:", "# ERROR:", "# XPASS:"):
            if marked.startswith(counter):
                rest = marked[len(counter):].strip()
                if rest.isdigit() and int(rest) > 0:
                    return True
    return False
