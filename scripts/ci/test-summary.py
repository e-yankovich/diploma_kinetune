#!/usr/bin/env python3
"""Markdown test report for the CI job summary: number of tests, result, coverage.

Usage:
  test-summary.py --title "Backend tests" --junit reports/junit.xml \
                  [--cobertura reports/coverage.xml | --istanbul coverage/coverage-summary.json]

Reads a JUnit XML report (pytest, Vitest) and optionally a coverage report
(Cobertura XML from pytest-cov, Istanbul json-summary from Vitest) and prints
Markdown; CI appends it to $GITHUB_STEP_SUMMARY. Standard library only.
"""

import argparse
import json
import sys
import xml.etree.ElementTree as ET


def junit_totals(path: str) -> tuple[dict[str, float], list[str]]:
    """Sums the test suites of a JUnit report; returns the totals and the failed test names."""
    root = ET.parse(path).getroot()
    suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
    totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0, "time": 0.0}
    failed: list[str] = []
    for suite in suites:
        for key in ("tests", "failures", "errors", "skipped"):
            totals[key] += int(suite.get(key, 0))
        totals["time"] += float(suite.get("time", 0))
        for case in suite.iter("testcase"):
            if case.find("failure") is not None or case.find("error") is not None:
                failed.append(f"{case.get('classname', '')}::{case.get('name', '')}".strip(":"))
    return totals, failed


def coverage_rows(cobertura: str | None, istanbul: str | None) -> list[tuple[str, str]]:
    if cobertura:
        root = ET.parse(cobertura).getroot()
        rows = [("Lines", f"{float(root.get('line-rate', 0)) * 100:.1f} %")]
        if int(root.get("branches-valid", 0)):  # only when branch coverage was measured
            rows.append(("Branches", f"{float(root.get('branch-rate', 0)) * 100:.1f} %"))
        return rows
    if istanbul:
        with open(istanbul, encoding="utf-8") as fh:
            total = json.load(fh)["total"]
        return [
            (name.capitalize(), f"{total[name]['pct']:.1f} %")
            for name in ("statements", "branches", "functions", "lines")
        ]
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--title", required=True)
    parser.add_argument("--junit", required=True)
    parser.add_argument("--cobertura")
    parser.add_argument("--istanbul")
    args = parser.parse_args()

    totals, failed = junit_totals(args.junit)
    passed = int(totals["tests"] - totals["failures"] - totals["errors"] - totals["skipped"])
    status = "passed" if not (totals["failures"] or totals["errors"]) else "FAILED"

    lines = [
        f"### {args.title}: {status}",
        "",
        "| Tests | Passed | Failed | Errors | Skipped | Time |",
        "|---|---|---|---|---|---|",
        f"| {int(totals['tests'])} | {passed} | {int(totals['failures'])} | {int(totals['errors'])} "
        f"| {int(totals['skipped'])} | {totals['time']:.1f} s |",
        "",
    ]
    rows = coverage_rows(args.cobertura, args.istanbul)
    if rows:
        lines += ["| Coverage | |", "|---|---|"] + [f"| {name} | {value} |" for name, value in rows] + [""]
    if failed:
        lines += ["Failed tests:", ""] + [f"- `{name}`" for name in failed] + [""]
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
