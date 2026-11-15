"""Run a Gradle project's JUnit 4 suite in an order this harness seeds.

WHY THERE IS A SECOND ORDERING AT ALL. L1.20 asks whether a suite passes under different
orderings. Maven answers it on the command line: Surefire takes `-Dsurefire.runOrder=random`
and shuffles the classes before any provider sees them, so nothing about the project has to be
true. Gradle has no order of its own, so `java_trace` takes the order from JUnit Jupiter's
class and method orderers, set as system properties on every Test task. A Gradle project whose
tests run on JUnit 4 has neither: a Jupiter ClassOrderer orders Jupiter's classes and JUnit 4's
are invisible to it. Eleven repositories in the panel refused L1.20 for that one reason with
their L1.19 already measured, which is the largest single gap in the Java column.

WHAT THIS MAY NOT DO, AND DOES NOT. The study measures what these teams ship. So nothing here
edits a file of theirs, and nothing adds a dependency they do not declare. The tests run on the
test runtime classpath their own build resolved, which is where their own JUnit already is, and
the only thing added to it is one class of ours. That is the same move the harness already
makes with the JaCoCo agent, which the brief names as allowed.

AND IT RUNS THEIR CLASSES, NOT A SET OF OURS. The class list comes from the test-result XML
their own Test task wrote on the run before, so their includes, excludes, excluded categories
and filters have already decided it. The first design scanned the test classes directories, and
it was wrong: a scan sees none of those, so we would have run tests the project excludes and
then reported their failures against it.

IT REFUSES RATHER THAN GUESSES. Five runs that are secretly one order, published as a
determinism score, is worse than refusing, because nobody can tell it from a suite that really
does not vary. So the runner records the order it actually ran, one class at a time as each one
starts, and `orders_differ` below is what the caller checks before any number goes out. Proved
against a real Gradle build on 2026-11-14: thirteen JUnit 4 test classes, five seeds, five
distinct orders, the same thirteen classes every time, and the one deliberately failing test
failing in every seed.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path

from l1_analyzer.boundary import boundary

# Where our runner's compiled class goes, under the run's own scratch folder, and where the
# per-task class lists and recorded orders go beside it. Outside the repository, because the
# claim this harness makes is that it measures the project as published.
_RUNNER = "junit4-runner"
_LISTS = "junit4-lists"
_ORDERS = "junit4-orders"

# What the init script and this module must agree on. A class list belongs to one Test task,
# and the only name both sides can compute for that task is the directory the task writes its
# results to: Gradle names that directory after the task, and this side finds it by globbing
# the reports the first run left. The task's own path would be simpler and the report
# directory does not carry it, so a digest of the directory is what both sides key on.
def key_for(reports_dir: Path) -> str:
    """The name both sides give one Test task's class list and order file."""
    return hashlib.sha1(str(reports_dir.resolve()).encode()).hexdigest()[:16]


def _home(holder: Path) -> Path:
    return holder


def lists_dir(holder: Path) -> Path:
    return holder / _LISTS


def orders_dir(holder: Path) -> Path:
    return holder / _ORDERS


def runner_dir(holder: Path) -> Path:
    return holder / _RUNNER


@boundary
def write_class_lists(reports: list[Path], holder: Path) -> list[Path]:
    """One class list per Test task, from the reports that task's own run wrote.

    The `name` attribute of each `<testsuite>` is the class their build ran, which is the
    whole of what we may run. Returns the lists written, so a caller with none knows the
    fallback has nothing to order.
    """
    import xml.etree.ElementTree as ET

    by_dir: dict[Path, list[str]] = {}
    for report in reports:
        try:
            name = ET.fromstring(report.read_text()).get("name")
        except (OSError, ET.ParseError):
            continue
        if not name:
            continue
        found = by_dir.setdefault(report.parent, [])
        if name not in found:
            found.append(name)
    lists_dir(holder).mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for where, names in by_dir.items():
        # Fewer than two classes is one order however it is shuffled, and the runner refuses
        # it too. Refused here as well so a build with nothing to order never starts a JVM.
        if len(names) < 2:
            continue
        path = lists_dir(holder) / f"{key_for(where)}.txt"
        path.write_text("\n".join(names) + "\n")
        written.append(path)
    return written


def javac_for(env: dict[str, str]) -> Path | None:
    """The compiler that belongs to the runtime this build ran under, or None.

    JAVA_HOME first, because that is what `run_panel.jdk_env` sets and what the build itself
    read. Then the PATH that environment carries, because a toolchain can put a JDK in front
    without naming JAVA_HOME. This process's own PATH is not consulted: compiling the runner
    with whatever javac happens to be on the research host, then running it on the JDK the
    build chose, is two JDKs in one measurement and the class file would be rejected by the
    older of them.
    """
    named = env.get("JAVA_HOME")
    if named:
        found = Path(named) / "bin" / "javac"
        if found.is_file():
            return found
    for folder in (env.get("PATH") or "").split(os.pathsep):
        if not folder:
            continue
        found = Path(folder) / "javac"
        if found.is_file():
            return found
    return None


@boundary
def compile_runner(holder: Path, classpath: str, javac: Path) -> str | None:
    """Compile our runner against the JUnit the project itself resolved. None when it worked,
    or the reason it did not.

    THEIR JUNIT AND NOT ONE OF OURS. The classpath comes from the Test task, written out by
    the init script on the run before, so the runner is compiled against the exact JUnit the
    suite will run on. Fetching a JUnit of our own to compile against would have worked for
    the core API, which has not changed since 4.0, and it would have been one more thing to
    keep pinned for no gain.
    """
    source = Path(__file__).with_name("OrderedJUnit4.java")
    into = runner_dir(holder)
    into.mkdir(parents=True, exist_ok=True)
    try:
        done = subprocess.run([str(javac), "-nowarn", "-cp", classpath, "-d", str(into),
                               str(source)], capture_output=True, text=True, timeout=300,
                              check=False)
    except (OSError, subprocess.TimeoutExpired) as failure:
        return f"the ordered JUnit 4 runner could not be compiled: {type(failure).__name__}"
    if done.returncode != 0:
        return ("the ordered JUnit 4 runner could not be compiled against this project's own "
                f"test classpath: {(done.stderr or done.stdout).strip()[-300:]}")
    return None


def init_text(home: Path, seed: int) -> str:
    """The init-script lines that run the suite in our order, to be added to the script
    `java_trace._gradle_init` already writes.

    Added to it rather than replacing it, so the JaCoCo attach and the task record that every
    other reading depends on are the same text in both cases.

    NO NEW TASK, and that is not a style choice. Registering a JavaExec beside each Test task
    is what Gradle refuses with `DefaultTaskContainer#register on task set cannot be executed
    in the current context`, because the registration runs inside `configureEach` over that
    same container. `project.javaexec` from inside the action is the other obvious route, and
    Gradle 8.11 deprecated it and Gradle 9 removed it, while this lane holds wrappers from
    Gradle 6 upward. Starting the JVM through ProcessBuilder asks Gradle for nothing.

    StopExecutionException stops the REST of this task's actions and leaves the build running,
    which is how their own test action is kept from running the suite a second time.
    """
    return f"""
def honestLists = new File('{lists_dir(home)}')
def honestOrders = new File('{orders_dir(home)}')
def honestRunner = new File('{runner_dir(home)}')
def honestSeed = '{seed}'
allprojects {{ project ->
  def ordered = {{ task ->
    task.doFirst {{ started ->
      def out
      try {{ out = started.reports.junitXml.outputLocation.get().asFile }}
      catch (Throwable ignored) {{ out = started.reports.junitXml.destination }}
      // The key both sides compute: a digest of the results directory. See key_for.
      def digest = java.security.MessageDigest.getInstance('SHA-1')
      digest.update(out.getCanonicalFile().getAbsolutePath().getBytes('UTF-8'))
      def key = digest.digest().encodeHex().toString().substring(0, 16)
      def list = new File(honestLists, key + '.txt')
      if (!list.exists() || list.length() == 0) {{ return }}
      out.mkdirs()
      honestOrders.mkdirs()
      def java = started.executable ?: (System.getProperty('java.home') + '/bin/java')
      def command = [java]
      started.allJvmArgs.each {{ if (!it.startsWith('-D')) {{ command.add(it) }} }}
      started.systemProperties.each {{ k, v -> command.add('-D' + k + '=' + v) }}
      command.add('-Dhonest.seed=' + honestSeed)
      command.add('-Dhonest.classList=' + list.absolutePath)
      command.add('-Dhonest.out=' + out.absolutePath)
      command.add('-Dhonest.order=' + new File(honestOrders, key + '.txt').absolutePath)
      command.add('-cp')
      command.add(honestRunner.absolutePath + File.pathSeparator + started.classpath.asPath)
      command.add('honest.OrderedJUnit4')
      def builder = new ProcessBuilder(command)
      builder.directory(started.workingDir)
      builder.redirectErrorStream(true)
      builder.redirectOutput(new File(honestOrders, key + '.log'))
      started.environment.each {{ k, v -> builder.environment().put(k.toString(), v.toString()) }}
      def code = builder.start().waitFor()
      if (code != 0) {{
        throw new org.gradle.api.GradleException(
            'honest: the ordered JUnit 4 run of ' + started.path + ' exited ' + code)
      }}
      throw new org.gradle.api.tasks.StopExecutionException()
    }}
  }}
  def tests = project.tasks.withType(org.gradle.api.tasks.testing.Test)
  try {{ tests.configureEach(ordered) }} catch (MissingMethodException ignored) {{ tests.all(ordered) }}
}}
"""


@boundary
def recorded_orders(holder: Path) -> dict[str, list[str]]:
    """What each Test task actually ran, in the order it ran it, keyed by task."""
    found: dict[str, list[str]] = {}
    where = orders_dir(holder)
    if not where.is_dir():
        return found
    for path in sorted(where.glob("*.txt")):
        try:
            found[path.stem] = [line.strip() for line in
                                path.read_text().splitlines() if line.strip()]
        except OSError:
            continue
    return found


def orders_differ(seen: list[dict[str, list[str]]]) -> str:
    """Empty when at least two of these runs ordered some task's classes differently, or the
    reason to refuse.

    THIS IS THE CHECK THE WHOLE FALLBACK TURNS ON. A seeded shuffle that silently did nothing
    would hand back five identical runs, every one of them clean, and that reads as a suite
    that does not vary with order. It is not a number we would be able to take back. So the
    orders are compared and a number only goes out when they are genuinely different.

    Some task and not every task: a repository can hold one module with forty test classes and
    another with two, and the second may shuffle to the same order twice without saying
    anything about the first.
    """
    if len(seen) < 2:
        return ("only one ordered run was made, and one order cannot be compared with another, "
                "so this harness cannot say the order was randomized")
    for task in sorted({name for run in seen for name in run}):
        orders = [tuple(run[task]) for run in seen if task in run and len(run[task]) > 1]
        if len(orders) >= 2 and len(set(orders)) > 1:
            return ""
    return ("every ordered run of this project ran its test classes in the same order, so "
            "these runs are one order repeated and not a randomized-order reading")
