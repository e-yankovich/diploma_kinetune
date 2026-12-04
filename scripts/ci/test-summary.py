#!/usr/bin/env python3
"""Markdown test report for the CI job summary: number of tests, result, coverage.

Usage:
  test-summary.py --suite backend|frontend|e2e

Reads the JUnit XML report of the suite (pytest, Vitest, Playwright) and its
coverage report, if any (Cobertura XML from pytest-cov, Istanbul json-summary
from Vitest), from the fixed report locations below, and prints Markdown; CI
appends it to $GITHUB_STEP_SUMMARY. The report paths are not taken from the
command line, so the script can only read these files. Standard library only.
"""

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# suite -> (title, JUnit report, coverage report, coverage format); paths
# relative to the repository root, written by the test jobs in ci.yml
SUITES: dict[str, tuple[str, str, str | None, str | None]] = {
    "backend": ("Backend tests", "backend/reports/junit.xml", "backend/reports/coverage.xml", "cobertura"),
    "frontend": (
        "Frontend tests",
        "frontend/reports/junit.xml",
        "frontend/reports/coverage/coverage-summary.json",
        "istanbul",
    ),
    "e2e": ("End-to-end tests", "e2e/reports/junit.xml", None, None),
}


def junit_totals(path: Path) -> tuple[dict[str, float], list[str]]:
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


def coverage_rows(path: Path, kind: str) -> list[tuple[str, str]]:
    if kind == "cobertura":
        root = ET.parse(path).getroot()
        rows = [("Lines", f"{float(root.get('line-rate', 0)) * 100:.1f} %")]
        if int(root.get("branches-valid", 0)):  # only when branch coverage was measured
            rows.append(("Branches", f"{float(root.get('branch-rate', 0)) * 100:.1f} %"))
        return rows
    if kind == "istanbul":
        total = json.loads(path.read_text(encoding="utf-8"))["total"]
        return [
            (name.capitalize(), f"{total[name]['pct']:.1f} %")
            for name in ("statements", "branches", "functions", "lines")
        ]
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--suite", required=True, choices=sorted(SUITES))
    args = parser.parse_args()
    title, junit, coverage, kind = SUITES[args.suite]

    junit_file = REPO_ROOT / junit
    if not junit_file.is_file():
        print(f"### {title}: no report ({junit} was not written)")
        return 1
    totals, failed = junit_totals(junit_file)
    passed = int(totals["tests"] - totals["failures"] - totals["errors"] - totals["skipped"])
    status = "passed" if not (totals["failures"] or totals["errors"]) else "FAILED"

    lines = [
        f"### {title}: {status}",
        "",
        "| Tests | Passed | Failed | Errors | Skipped | Time |",
        "|---|---|---|---|---|---|",
        f"| {int(totals['tests'])} | {passed} | {int(totals['failures'])} | {int(totals['errors'])} "
        f"| {int(totals['skipped'])} | {totals['time']:.1f} s |",
        "",
    ]
    rows = coverage_rows(REPO_ROOT / coverage, kind) if coverage and kind else []
    if rows:
        lines += ["| Coverage | |", "|---|---|"] + [f"| {name} | {value} |" for name, value in rows] + [""]
    if failed:
        lines += ["Failed tests:", ""] + [f"- `{name}`" for name in failed] + [""]
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
