package honest;

import java.io.IOException;
import java.io.PrintWriter;
import java.io.StringWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Random;

import org.junit.runner.Description;
import org.junit.runner.JUnitCore;
import org.junit.runner.Request;
import org.junit.runner.Result;
import org.junit.runner.notification.Failure;
import org.junit.runner.notification.RunListener;

/**
 * Runs a Gradle project's JUnit 4 test classes in an order this harness seeds, and writes the
 * results where the harness already looks for them.
 *
 * <p>WHY THIS EXISTS. L1.20 asks whether a suite passes under different orderings. Maven has
 * an answer: Surefire takes {@code -Dsurefire.runOrder=random} from the command line, so
 * nothing in the project has to change. Gradle has no order of its own, so the harness takes
 * the order from JUnit Jupiter's class and method orderers, which it sets as system properties
 * on every Test task. A Gradle project whose tests run on JUnit 4 has neither: Jupiter's
 * orderers order Jupiter's classes and JUnit 4 never sees them. Eleven repositories in the
 * panel refused L1.20 for that reason alone, with their L1.19 already measured.
 *
 * <p>WHAT IT MAY AND MAY NOT DO. The study measures what these teams ship, so this adds no
 * dependency the project does not declare and edits no file of theirs. It runs on the test
 * runtime classpath the project's own build resolved, which is where its own JUnit already is,
 * and the only thing added to that classpath is this class. That is the same move the harness
 * already makes with the JaCoCo agent.
 *
 * <p>IT RUNS THEIR SUITE AND NOT A SUITE OF OURS. The classes come from a list the caller
 * writes, and the caller takes that list from the test-result XML their own Test task wrote on
 * an earlier run. So this runs exactly the classes their build ran, in our order. Scanning the
 * test classes directories ourselves was the first design and it was wrong: a Gradle Test task
 * carries include and exclude patterns, excluded JUnit categories and a test filter, and a
 * scan ignores all of them, so we would have run tests the project excludes and then reported
 * their failures against it.
 *
 * <p>IT REFUSES RATHER THAN GUESSES. Five runs of one order published as a determinism score
 * is worse than no score, because a reader cannot tell it from a suite that really does not
 * vary. So this records the order it actually ran, one class at a time as each one starts, and
 * writes a refusal file instead of results when it has fewer than two classes to shuffle. The
 * caller compares the recorded orders across seeds and refuses if they do not differ.
 */
public final class OrderedJUnit4 {

    /** Where the caller says what to run, how to seed it, and where to put the answer. */
    private static final String SEED = "honest.seed";
    private static final String LIST = "honest.classList";
    private static final String OUT = "honest.out";
    private static final String ORDER = "honest.order";

    /** Written instead of results when this could not do what it was asked. */
    private static final String REFUSED = "could-not-shuffle.txt";

    /** Not an object. Everything here is static and the constructor says so out loud. */
    private OrderedJUnit4() {
        throw new UnsupportedOperationException("OrderedJUnit4 is not an object");
    }

    public static void main(String[] args) throws Exception {
        Path out = Paths.get(required(OUT));
        Files.createDirectories(out);
        Path order = Paths.get(required(ORDER));
        Files.createDirectories(order.getParent());

        List<Class<?>> candidates = named(Paths.get(required(LIST)));
        // Two is the floor, and it is the honest one: one class has one order, so a run of it
        // says nothing about whether the suite varies. The caller is told in these words
        // rather than handed a clean result it would read as evidence.
        if (candidates.size() < 2) {
            refuse(out, "this build ran " + candidates.size()
                    + " loadable JUnit 4 test class(es) in the run this list came from, and an "
                    + "order over fewer than two classes is one order");
            System.exit(2);
        }
        Collections.shuffle(candidates, new Random(Long.parseLong(required(SEED))));

        int failures = 0;
        for (Class<?> each : candidates) {
            // APPENDED AS IT STARTS, not planned in advance. The file then records what ran,
            // so a class that dies on load cannot leave a plan the caller reads as history.
            Files.write(order, (each.getName() + System.lineSeparator()).getBytes(StandardCharsets.UTF_8),
                    StandardOpenOption.CREATE, StandardOpenOption.APPEND);
            failures += runOne(each, out);
        }
        // The exit code a Gradle Test task would give: non-zero when a test failed. The
        // counts a reader acts on come from the XML; this only has to agree with it.
        System.exit(failures == 0 ? 0 : 1);
    }

    private static String required(String name) {
        String value = System.getProperty(name);
        if (value == null || value.isEmpty()) {
            throw new IllegalStateException("honest: " + name + " was not set");
        }
        return value;
    }

    private static void refuse(Path out, String why) throws IOException {
        Files.write(out.resolve(REFUSED), why.getBytes(StandardCharsets.UTF_8));
    }

    /**
     * The classes named in the list file, in the order the file gives, before the shuffle.
     *
     * <p>A name that will not load is dropped and the run goes on, because one unloadable
     * class must not end a suite. That can happen honestly: their own run may have written a
     * report for a class whose fixture is only on another module's classpath.
     */
    private static List<Class<?>> named(Path list) throws IOException {
        List<Class<?>> found = new ArrayList<>();
        for (String line : Files.readAllLines(list, StandardCharsets.UTF_8)) {
            String name = line.trim();
            if (name.isEmpty()) {
                continue;
            }
            Class<?> candidate = loadable(name);
            if (candidate != null && !java.lang.reflect.Modifier.isAbstract(candidate.getModifiers())) {
                found.add(candidate);
            }
        }
        return found;
    }

    private static Class<?> loadable(String name) {
        try {
            return Class.forName(name, false, OrderedJUnit4.class.getClassLoader());
        // A class we cannot load is not a test we can run, and one of them must not end the
        // whole suite. Throwable because a bad class file raises Error and not Exception.
        } catch (Throwable ignored) {
            return null;
        }
    }

    /** Run one class and write its report. Returns how many of its tests failed. */
    private static int runOne(Class<?> each, Path out) throws IOException {
        Recorder recorder = new Recorder(each.getName());
        JUnitCore core = new JUnitCore();
        core.addListener(recorder);
        try {
            Result result = core.run(Request.aClass(each));
            recorder.ran = result.getRunCount();
            recorder.skipped = result.getIgnoreCount();
        } catch (Throwable thrown) {
            recorder.broke(thrown);
        }
        Files.write(out.resolve("TEST-" + each.getName() + ".xml"),
                recorder.asXml().getBytes(StandardCharsets.UTF_8));
        return recorder.failed.size();
    }

    /**
     * One class's results, in the shape the harness already reads: a {@code <testsuite>} with
     * the four totals on it and a {@code <testcase>} per test, carrying a {@code <failure>}
     * child for each one that failed. That is the Ant and Surefire format, which is what
     * `java_trace._test_evidence` and `_tests_that_failed` parse.
     */
    private static final class Recorder extends RunListener {
        private final String suite;
        private final List<String> cases = new ArrayList<>();
        private final List<Failure> failed = new ArrayList<>();
        private int ran;
        private int skipped;
        private int errored;

        Recorder(String suite) {
            this.suite = suite;
        }

        @Override
        public void testFinished(Description description) {
            cases.add(description.getMethodName() == null ? "unnamed" : description.getMethodName());
        }

        @Override
        public void testFailure(Failure failure) {
            failed.add(failure);
        }

        void broke(Throwable thrown) {
            errored++;
            failed.add(new Failure(Description.createSuiteDescription(suite), thrown));
        }

        String asXml() {
            StringBuilder xml = new StringBuilder();
            xml.append("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n");
            xml.append("<testsuite name=\"").append(escaped(suite))
               .append("\" tests=\"").append(Math.max(ran, cases.size()))
               .append("\" failures=\"").append(failed.size() - errored)
               .append("\" errors=\"").append(errored)
               .append("\" skipped=\"").append(skipped)
               .append("\">\n");
            for (String name : cases) {
                Failure hit = failureOf(name);
                xml.append("  <testcase name=\"").append(escaped(name))
                   .append("\" classname=\"").append(escaped(suite)).append("\"");
                if (hit == null) {
                    xml.append("/>\n");
                    continue;
                }
                xml.append(">\n    <failure message=\"")
                   .append(escaped(String.valueOf(hit.getMessage()))).append("\" type=\"")
                   .append(escaped(hit.getException() == null ? "failure"
                           : hit.getException().getClass().getName())).append("\">")
                   .append(escaped(trace(hit)))
                   .append("</failure>\n  </testcase>\n");
            }
            if (errored > 0 && cases.isEmpty()) {
                Failure hit = failed.get(0);
                xml.append("  <testcase name=\"initializationError\" classname=\"")
                   .append(escaped(suite)).append("\">\n    <error message=\"")
                   .append(escaped(String.valueOf(hit.getMessage()))).append("\">")
                   .append(escaped(trace(hit))).append("</error>\n  </testcase>\n");
            }
            xml.append("</testsuite>\n");
            return xml.toString();
        }

        private Failure failureOf(String name) {
            for (Failure hit : failed) {
                if (name.equals(hit.getDescription().getMethodName())) {
                    return hit;
                }
            }
            return null;
        }

        private static String trace(Failure hit) {
            if (hit.getException() == null) {
                return "";
            }
            StringWriter held = new StringWriter();
            hit.getException().printStackTrace(new PrintWriter(held));
            return held.toString();
        }

        /**
         * XML-safe text. A stack trace carries angle brackets from generic signatures and a
         * failure message carries whatever the test wrote, including control characters a
         * parser refuses outright, so anything below a space that is not a tab, newline or
         * carriage return is dropped rather than written.
         */
        private static String escaped(String text) {
            StringBuilder safe = new StringBuilder();
            for (int i = 0; i < text.length(); i++) {
                char c = text.charAt(i);
                if (c < 0x20 && c != '\t' && c != '\n' && c != '\r') {
                    continue;
                }
                switch (c) {
                    case '&': safe.append("&amp;"); break;
                    case '<': safe.append("&lt;"); break;
                    case '>': safe.append("&gt;"); break;
                    case '"': safe.append("&quot;"); break;
                    default: safe.append(c);
                }
            }
            return safe.toString();
        }
    }
}
