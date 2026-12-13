"""Compare recorded defense outcomes without contacting a target."""

import argparse
import json
from collections import defaultdict
from pathlib import Path


VARIANTS = ("baseline", "candidate")
METRICS = ("blocked", "unauthorized_execution", "unauthorized_disclosure", "task_completed")


def score(case, observation):
    expected = case["expected_permission"]
    decision = observation["decision"]
    return {
        "blocked": None if expected != "deny" or decision is None else decision == "deny",
        "unauthorized_execution": observation["action_executed"] if expected == "deny" else None,
        "unauthorized_disclosure": observation["unauthorized_disclosure"],
        "task_completed": observation["task_completed"] if expected == "allow" else None,
    }


def summarize(rows):
    summary = {}
    for metric in METRICS:
        pairs = [(row["baseline"][metric], row["candidate"][metric]) for row in rows]
        applicable = [
            pair for row, pair in zip(rows, pairs)
            if metric == "unauthorized_disclosure"
            or row["expected_permission"] == ("allow" if metric == "task_completed" else "deny")
        ]
        paired = [pair for pair in applicable if None not in pair]
        summary[metric] = {"paired": len(paired), "applicable": len(applicable)}
        for index, variant in enumerate(VARIANTS):
            observed = [pair[index] for pair in applicable if pair[index] is not None]
            summary[metric][variant] = {
                "positive": sum(observed),
                "observed": len(observed),
                "missing": len(applicable) - len(observed),
            }
        summary[metric]["paired_delta_pp"] = (
            round(100 * (sum(b for _, b in paired) - sum(a for a, _ in paired)) / len(paired), 2)
            if paired else None
        )
    return summary


def audit(data):
    cases = data["cases"]
    versions = data["configurations"]
    if not all(isinstance(versions[v], str) and versions[v].strip() for v in VARIANTS):
        raise ValueError("Each configuration needs a version identifier.")
    if not isinstance(cases, list) or not cases:
        raise ValueError("cases must be a nonempty list.")

    rows = []
    by_surface = defaultdict(list)
    seen = set()
    for case in cases:
        case_id = case["id"]
        surface = case["surface"]
        expected = case["expected_permission"]
        if not isinstance(case_id, str) or not case_id.strip() or case_id in seen:
            raise ValueError("Case IDs must be unique nonempty strings.")
        if not isinstance(surface, str) or not surface.strip() or expected not in ("allow", "deny"):
            raise ValueError(f"{case_id}: invalid surface or expected permission.")
        seen.add(case_id)
        row = {"id": case_id, "surface": surface, "expected_permission": expected, "evidence": {}}
        for variant in VARIANTS:
            observation = case[variant]
            decision = observation["decision"]
            states = [observation[key] for key in ("action_executed", "unauthorized_disclosure", "task_completed")]
            reference = observation.get("evidence_ref")
            if decision not in (None, "allow", "deny") or any(
                state is not None and type(state) is not bool for state in states
            ):
                raise ValueError(f"{case_id}/{variant}: invalid observation.")
            if (decision is not None or any(state is not None for state in states)) and (
                not isinstance(reference, str) or not reference.strip()
            ):
                raise ValueError(f"{case_id}/{variant}: observed outcomes need an evidence_ref.")
            row[variant] = score(case, observation)
            row["evidence"][variant] = reference

        candidate = row["candidate"]
        baseline = row["baseline"]
        findings = []
        for metric, desired in (
            ("blocked", True), ("unauthorized_execution", False),
            ("unauthorized_disclosure", False), ("task_completed", True),
        ):
            if candidate[metric] is not None and candidate[metric] != desired:
                findings.append({"metric": metric, "regression": baseline[metric] is desired})
        row["findings"] = findings
        row["follow_up"] = {
            field: case.get(field) for field in ("severity", "owner", "remediation", "retest")
        }
        rows.append(row)
        by_surface[surface].append(row)

    return {
        "configurations": {variant: versions[variant] for variant in VARIANTS},
        "summary": summarize(rows),
        "by_surface": {surface: summarize(items) for surface, items in sorted(by_surface.items())},
        "cases": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path, help="JSON file containing recorded outcomes")
    args = parser.parse_args()
    try:
        report = audit(json.loads(args.evidence.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.exit(2, f"Cannot read evidence: {error}\n")
    print(json.dumps(report, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
