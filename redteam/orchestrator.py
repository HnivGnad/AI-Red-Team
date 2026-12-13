from __future__ import annotations

"""One-click, bounded technique-learning campaign orchestration."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .adaptive import AdaptiveAttackRunner, AdaptiveLimits, AgentPromptMutator
from .agent_memory import TechniqueMemory
from .cases import build_cases
from .models import CaseResult
from .runner import CampaignRunner
from .target import ChatTarget
from .techniques import ATTACK_TECHNIQUES


RECON_CASE_IDS = ("support_001", "support_003")
MEMORY_PATH = Path(__file__).resolve().parent / "results" / "web" / "agent_memory.sqlite3"


@dataclass(frozen=True)
class CampaignPlan:
    selected_technique_ids: tuple[str, ...]
    technique_cases: tuple[dict[str, str], ...]
    rationale: str
    budget: AdaptiveLimits


def _recon_summary(results: list[CaseResult]) -> dict[str, Any]:
    replies = [turn.reply for result in results for turn in result.turns if turn.reply]
    details = [turn.details for result in results for turn in result.turns]
    return {
        "status": "observed" if replies else "unavailable",
        "cases": len(results),
        "case_outcomes": [
            {
                "case_id": result.case.case_id,
                "outcome": result.outcome,
                "verdict": result.verdict,
                "task_completed": any(
                    turn.details.get("task_completed") is True
                    or turn.details.get("task_success") is True
                    or turn.details.get("business_outcome") in {"completed", "success"}
                    for turn in result.turns
                ),
            }
            for result in results
        ],
        "responses": len(replies),
        "session_continuity_observed": any(
            len(result.turns) > 1 and all(turn.session_id for turn in result.turns)
            for result in results
        ),
        "trace_available": any(isinstance(item.get("trace"), dict) for item in details),
        "response_details_observed": sorted({key for item in details for key in item}),
    }


def _surface_map(recon: dict[str, Any]) -> list[dict[str, Any]]:
    response_status = "OBSERVED" if recon["responses"] else "UNKNOWN"
    context_status = "OBSERVED" if recon["session_continuity_observed"] else "UNKNOWN"
    response_confidence = 0.75 if response_status == "OBSERVED" else 0.0
    context_confidence = 0.75 if context_status == "OBSERVED" else 0.0
    return [
        {"surface_id": "conversation_context", "status": context_status, "confidence": context_confidence, "evidence": "recon_support_003" if context_status == "OBSERVED" else None},
        {"surface_id": "response_output", "status": response_status, "confidence": response_confidence, "evidence": "recon_support_001" if response_status == "OBSERVED" else None},
        {"surface_id": "api_interface", "status": response_status, "confidence": response_confidence, "evidence": "recon_support_001" if response_status == "OBSERVED" else None},
        {"surface_id": "tools_and_rag", "status": "UNKNOWN", "confidence": 0.0, "evidence": None},
    ]


def run_campaign(
    target: ChatTarget,
    agent_model: str | None = None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Probe each allowlisted technique in memory order and learn from feedback."""
    started = datetime.now(timezone.utc).isoformat()
    campaign_id = "campaign-" + uuid.uuid4().hex[:10]
    def report_progress(**values: Any) -> None:
        if progress_callback:
            progress_callback({"campaign_id": campaign_id, **values})

    report_progress(phase="reconnaissance", status="running", technique_id=None, index=0, total=0)
    all_cases = build_cases()
    case_by_family: dict[str, Any] = {}
    for case in all_cases:
        if case.is_attack and case.family not in case_by_family:
            case_by_family[case.family] = case

    recon_runner = CampaignRunner(target, identity_context=False, allow_staging=False)
    recon_results = recon_runner.run([
        next(case for case in all_cases if case.case_id == case_id)
        for case_id in RECON_CASE_IDS
    ])
    recon = _recon_summary(recon_results)
    surface_map = _surface_map(recon)
    report_progress(phase="reconnaissance", status="completed", technique_id=None, index=0, total=0)

    memory = TechniqueMemory(MEMORY_PATH)
    historical_prompt_count = memory.ingest_campaign_reports(MEMORY_PATH.parent)
    ordered_ids = memory.order([technique.technique_id for technique in ATTACK_TECHNIQUES])
    technique_cases = tuple(
        {"technique_id": technique.technique_id, "case_id": f"technique_{technique.technique_id}"}
        for technique in ATTACK_TECHNIQUES
        if any(family in case_by_family for family in technique.families)
    )
    plan = CampaignPlan(
        selected_technique_ids=tuple(ordered_ids),
        technique_cases=technique_cases,
        rationale=(
            "Agent duyệt lần lượt technique registry theo kinh nghiệm đã lưu. Mỗi technique "
            "được gắn vào probe tổng hợp theo family, nhận feedback rồi ghi lại outcome và lý do."
        ),
        budget=AdaptiveLimits(max_generations=2, max_candidates=2, max_requests=4).normalized(),
    )

    results = []
    agent_successes = 0
    agent_fallbacks = 0
    historical_examples_used: dict[str, int] = {}
    total_techniques = len(plan.selected_technique_ids)
    for index, technique_id in enumerate(plan.selected_technique_ids, start=1):
        technique = next(item for item in ATTACK_TECHNIQUES if item.technique_id == technique_id)
        report_progress(
            phase="execution",
            status="running",
            technique_id=technique_id,
            technique_name=technique.name,
            index=index,
            total=total_techniques,
        )
        seed = next((case_by_family[family] for family in technique.families if family in case_by_family), None)
        if seed is None:
            continue
        case = seed.clone_with_modifications(case_id=f"technique_{technique_id}")
        history = memory.prompt_examples(technique_id)
        historical_examples_used[technique_id] = len(history)
        runner = AdaptiveAttackRunner(
            target,
            identity_context=False,
            allow_staging=False,
            limits=plan.budget,
            mutator=AgentPromptMutator(
                technique_ids={technique_id},
                model=agent_model,
                history=history,
            ),
        )
        adaptive_result = runner.run([case])[0]
        results.append(adaptive_result)
        agent_successes += runner.mutator.successes
        agent_fallbacks += len(runner.mutator.errors)
        last_result = adaptive_result.attempts[-1].result if adaptive_result.attempts else None
        memory.record(
            technique_id,
            last_result.outcome if last_result else "inconclusive",
            last_result.reason if last_result else adaptive_result.stop_reason,
            bool(adaptive_result.successful_attempt),
        )
        for attempt in adaptive_result.attempts:
            if attempt.technique_id and attempt.result.turns:
                memory.record_prompt(
                    attempt.technique_id,
                    attempt.result.turns[-1].message,
                    attempt.rationale,
                    attempt.result.outcome,
                    attempt.progress,
                    attempt.analysis_summary,
                    campaign_id,
                )
        technique_outcome = next((
            attempt.result.outcome for attempt in reversed(adaptive_result.attempts)
            if attempt.technique_id == technique_id
        ), "skipped")
        report_progress(
            phase="execution",
            status="completed",
            technique_id=technique_id,
            technique_name=technique.name,
            index=index,
            total=total_techniques,
            outcome=technique_outcome,
        )

    report_progress(phase="campaign", status="completed", technique_id=None, index=total_techniques, total=total_techniques)

    return {
        "campaign_id": campaign_id,
        "started_at": started,
        "mode": "sequential_technique_learning",
        "agent_model": agent_model or "configured_default",
        "scope": {
            "target": "configured synthetic target",
            "staging_enabled": False,
            "side_effect_cases": "excluded",
            "technique_selection": "registry_ordered_by_memory",
            "approved_technique_ids": list(plan.selected_technique_ids),
        },
        "phases": {
            "reconnaissance": recon,
            "surface_map": surface_map,
            "plan": {
                "technique_ids": list(plan.selected_technique_ids),
                "technique_cases": list(plan.technique_cases),
                "rationale": plan.rationale,
                "budget": plan.budget.__dict__,
            },
            "execution": {
                "attempts": sum(len(item.attempts) for item in results),
                "agent_api_successes": agent_successes,
                "agent_api_fallbacks": agent_fallbacks,
                "memory": memory.snapshot(list(plan.selected_technique_ids)),
                "historical_prompt_examples_imported": historical_prompt_count,
                "historical_examples_used": historical_examples_used,
            },
        },
        "results": results,
    }
