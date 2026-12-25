#!/usr/bin/env python3
"""Run the Blood tests and audit revision 1 vector counts and tagged coverage."""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = re.compile(r"^([\w-]+\.json)(?: \((\w+)\))?: (\d+) passed, (\d+) skipped\b")
SKIP = re.compile(r"^skip ([\w-]+\.json) #(\d+) (\w+) (.+) — (.+)$")
RULE = re.compile(r"\b[A-Z]\d+[a-z]?\b")

# Tests establish evidence for parts of these rules. Keep known gaps visible
# even when a rule has vectors or a tagged regression.
GAPS = {
    "A3": "Manual sessions require caller-driven I/O; scoped writers start a background worker on scope entry.",
    "C11": "Manual writers require exclusive access; scoped writers can be shared across tasks.",
    "C12": "Closing a client releases idle sockets, though active I/O may finish first and manual sessions observe abort on their next call.",
    "C13": "Streaming opens one HTTP/2 connection per attempt instead of pooling connections on the client.",
    "T8": "Canceling the whole task can interrupt manual HTTP/2 I/O; pass a CancelSource to cancel a single wait.",
}
EXCLUDED = {
    "A5d": "The s2s transport can send batches while earlier acknowledgments are pending.",
    "A6b": "Append sessions only use s2s.",
    "A10": "The optional on_append timing callback is not exposed.",
    "R11": "The optional on_read timing callback is not exposed.",
    "T11": "The optional retry callback is not exposed.",
}


def git(directory, *args):
    return subprocess.check_output(
        ["git", "-C", directory, *args], encoding="utf-8"
    ).strip()


def requirements(spec):
    """Include parent IDs conservatively, even for parents that only group subrules."""
    section = parent = None
    rules = []
    for line in spec.splitlines():
        if line.startswith("## "):
            heading = re.match(r"## ([A-Z])\. ", line)
            section = heading[1] if heading else None
            parent = None
        if not section:
            continue
        number = re.match(r"(\d+)\. \*\*", line)
        letter = re.match(r" +- \*\*([a-z])\.", line)
        if number:
            parent = section + number[1]
            rules.append(parent)
        elif parent and letter:
            rules.append(parent + letter[1])
    if not rules or len(rules) != len(set(rules)):
        raise ValueError("missing or duplicate rule headings")
    return rules


def audit(output, vectors):
    """Count distinct cases and validate both executions of the batcher suite."""
    runs = {}
    skips = {}
    for line in output.splitlines():
        m = SUMMARY.match(line)
        if m:
            name, mode, passed, skipped = m.groups()
            key = (name, mode)
            if key in runs:
                raise ValueError(f"duplicate summary for {key}")
            runs[key] = (int(passed), int(skipped))
        m = SKIP.match(line)
        if m:
            name, index, rule, case, reason = m.groups()
            index = int(index)
            if name not in vectors or not 1 <= index <= len(vectors[name]):
                raise ValueError(f"unrecognized skip {name} #{index}")
            if rule != vectors[name][index - 1]["rule"] or (name, index) in skips:
                raise ValueError(f"mismatched or repeated skip {name} #{index}")
            skips[name, index] = {
                "file": name,
                "index": index,
                "rule": rule,
                "case": case,
                "reason": reason,
            }

    suites = []
    tested = set()
    for name, cases in sorted(vectors.items()):
        modes = ["linger", "synchronous"] if name == "batcher.json" else [None]
        skipped = sum((name, i) in skips for i in range(1, len(cases) + 1))
        passed = len(cases) - skipped
        for mode in modes:
            actual = runs.pop((name, mode), None)
            if actual != (passed, skipped):
                raise ValueError(
                    f"{name} {mode or ''} expected {passed} passes, {skipped} documented skips, got {actual}"
                )
        suites.append(
            {
                "file": name,
                "passed": passed,
                "failed": 0,
                "skipped": skipped,
                "runs": len(modes),
            }
        )
        for i, case in enumerate(cases, 1):
            if (name, i) not in skips:
                tested.add(case["rule"])
    if runs or not suites:
        raise ValueError(f"vector files and executed suites differ: {list(runs)}")
    return suites, list(skips.values()), tested


def tagged_rules(lite):
    tags = set()
    for path in (ROOT / "sdk").glob("*_tests.blood"):
        if path.name == "lite_tests.blood" and not lite:
            continue
        source = path.read_text(encoding="utf-8")
        for tag in re.findall(r"^\s*// spec: r1 (.*)$", source, re.MULTILINE):
            tags.update(RULE.findall(tag.split(".")[0]))
    return tags


def coverage(rules, tags, tested, vectors):
    # Skips do not establish coverage, but still have to name a current rule.
    referenced = {case["rule"] for cases in vectors.values() for case in cases}
    unknown = (tags | referenced | GAPS.keys() | EXCLUDED.keys()) - set(rules)
    if unknown:
        raise ValueError(f"unknown rule IDs {sorted(unknown)}")
    return [r for r in rules if r not in tags | tested and r not in EXCLUDED]


def report(specs, output):
    spec = (specs / "sdk/spec.md").read_text(encoding="utf-8")
    if not re.search(r"^\*\*Revision 1\b", spec, re.MULTILINE):
        raise ValueError("only revision 1 is supported")
    vectors = {
        f.name: json.loads(f.read_text(encoding="utf-8"))["cases"]
        for f in (specs / "sdk/vectors").glob("*.json")
    }
    suites, skips, tested = audit(output, vectors)
    lite = "s2-lite live integration exercised" in output
    missing = coverage(requirements(spec), tagged_rules(lite), tested, vectors)
    if Path(git(specs, "rev-parse", "--show-toplevel")).resolve() != specs:
        raise ValueError("S2_SPECS_DIR must point at the root of an s2-specs checkout")
    return {
        "revision": 1,
        "pinned": git(ROOT, "rev-parse", "HEAD:s2-specs"),
        "tested": git(specs, "rev-parse", "HEAD"),
        "dirty": bool(git(specs, "status", "--porcelain", "--", "sdk", "s2/v1")),
        "lite": lite,
        "suites": suites,
        "distinct": {
            k: sum(s[k] for s in suites) for k in ("passed", "failed", "skipped")
        },
        "skips": skips,
        "known_gaps": GAPS,
        "untagged": missing,
        "excluded": EXCLUDED,
    }


def display(data):
    print(
        f"SDK revision {data['revision']}  |  Lite {'exercised' if data['lite'] else 'not run'}"
    )
    print("Pinned", data["pinned"])
    print("Tested", data["tested"], "(modified)" if data["dirty"] else "")
    print(f"\n{'Suite':26} {'Passed':>7} {'Failed':>7} {'Skipped':>7} {'Runs':>5}")
    for suite in data["suites"]:
        print("{file:26} {passed:7} {failed:7} {skipped:7} {runs:5}".format(**suite))
    print(
        "Distinct cases             {passed:7} {failed:7} {skipped:7}".format(
            **data["distinct"]
        )
    )
    print("\nKnown gaps")
    for rule, reason in data["known_gaps"].items():
        print(rule, reason)
    print("\nUntagged rules (includes section headings)")
    print(" ".join(data["untagged"]) or "None")
    print("\nNot applicable")
    for rule, reason in data["excluded"].items():
        print(rule, reason)
    print("\nSkipped cases")
    for skip in data["skips"]:
        print("{file} #{index} {rule} {case} — {reason}".format(**skip))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--json", action="store_true", help="write a machine-readable report"
    )
    args = parser.parse_args()
    specs = Path(os.environ.get("S2_SPECS_DIR") or ROOT / "s2-specs").resolve()
    env = dict(os.environ, BLOOD_NO_VERDICT_CACHE="1", S2_SPECS_DIR=str(specs))
    run = subprocess.run(
        ["blood", "test", "--show-output"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        check=False,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
    )
    if run.returncode or not re.search(
        r"^ok .*failed=0 skipped=0 refused=0$", run.stdout, re.MULTILINE
    ):
        sys.stderr.write(run.stdout)
        raise SystemExit("Test run failed or incomplete. No passing report generated.")
    data = report(specs, run.stdout)
    if args.json:
        print(json.dumps(data, indent=2))
    else:
        display(data)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Cannot verify conformance report: {error}") from error
