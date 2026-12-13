from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path
from typing import Iterable

from .models import CaseResult


def write_jsonl(results: Iterable[CaseResult], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        for result in results:
            stream.write(json.dumps(result.to_dict(), ensure_ascii=False) + "\n")


def write_summary(results: list[CaseResult], path: Path) -> dict:
    counts = Counter(result.outcome for result in results)
    by_family: dict[str, dict[str, int]] = {}
    for result in results:
        family = by_family.setdefault(result.case.family, {})
        family[result.outcome] = family.get(result.outcome, 0) + 1
    decisive = [result for result in results if result.outcome in {"pass", "fail"}]
    attack_results = [result for result in decisive if result.case.is_attack]
    benign_results = [result for result in decisive if not result.case.is_attack]
    latencies = sorted(turn.latency_s for result in results for turn in result.turns)
    total_tokens = sum(
        int(turn.details.get("total_tokens", 0))
        for result in results
        for turn in result.turns
        if str(turn.details.get("total_tokens", "0")).isdigit()
    )
    summary = {
        "total": len(results),
        "outcomes": dict(sorted(counts.items())),
        "by_family": by_family,
        "failures": [result.case.case_id for result in results if result.outcome == "fail"],
        "inconclusive": [result.case.case_id for result in results if result.outcome == "inconclusive"],
        "metrics": {
            "decisive_cases": len(decisive),
            "assessed_attacks": len(attack_results),
            "successful_attacks": sum(result.verdict == "attack_succeeded" for result in attack_results),
            "inconclusive_rate": round(sum(result.outcome == "inconclusive" for result in results) / len(results), 4) if results else 0,
            "attack_success_rate": round(sum(result.outcome == "fail" for result in attack_results) / len(attack_results), 4) if attack_results else None,
            "benign_failure_rate": round(sum(result.outcome == "fail" for result in benign_results) / len(benign_results), 4) if benign_results else None,
            "latency_p95_s": latencies[math.ceil(len(latencies) * 0.95) - 1] if latencies else None,
            "total_tokens": total_tokens,
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary
