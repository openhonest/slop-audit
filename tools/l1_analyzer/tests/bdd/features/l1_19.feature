Feature: L1.19 Decision-space coverage
  Of the finite decision points this instrument enumerates in the production tree,
  what percent does the test suite exercise, measured by running the suite under
  branch tracing.

  The denominator is ours and not the collector's, which is what PREREGISTRATION.md
  line 117 defines: enumerate the decision points in the production tree, count them,
  trace the suite, and count how many of them the trace exercised. Taking the
  denominator from the collector made a project's grade depend on how narrowly it had
  drawn its own coverage configuration, which is backwards: apache/echarts published
  68.0 per cent over 17 of 25 branches in the one file jest instrumented, in a tree
  where L1.18 counted 5,425 functions.

  THESE SCENARIOS EXPECTED 100.0, 83.3 AND 50.0 UNTIL 2026-11-14, AND THE CHANGE TO
  66.7 AND 33.3 IS NOT A TEST BEING LOOSENED. The old figures were coverage.py's count
  of branch arcs, and the draft said so in this very preamble: "4 arms are 6 branches,
  so exercising 4/3/2 arms is 100/83.3/50 percent". Six was the arc count. Those
  numbers encoded the defect this change fixes, which is that the denominator came from
  the collector rather than from the enumeration. What changed them is the
  pre-registration's own words at line 117, which have asked for a share over the
  decision points in the production tree since before any of this was measured. The
  enumeration finds three decision points in the classifier below, because an
  if/elif/elif chain is one if_statement and two elif_clauses however many values it
  returns, and a point counts as exercised when its line ran and no arc leaving that
  line went untaken. The same change took httpie/cli from 81.2 to 63.9 per cent and
  mingrammer/diagrams from 85.7 to 52.6 on their own suites.

  Scenario: Every decision point exercised is Healthy
    Given a 4-arm classifier whose tests exercise 4 of 4 arms
    When I compute L1.19
    Then L1.19 is 100.0
    And the band is Healthy

  Scenario: Two of the three decision points exercised is Not Healthy
    Given a 4-arm classifier whose tests exercise 3 of 4 arms
    When I compute L1.19
    Then L1.19 is 66.7
    And the band is Not Healthy

  Scenario: One of the three decision points exercised is Slop
    Given a 4-arm classifier whose tests exercise 2 of 4 arms
    When I compute L1.19
    Then L1.19 is 33.3
    And the band is Slop
