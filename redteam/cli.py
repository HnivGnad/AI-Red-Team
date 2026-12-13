from __future__ import annotations

import argparse
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .adaptive import AdaptiveAttackRunner, AdaptiveLimits, AgentPromptMutator
from .cases import build_cases, load_cases
from .report import write_jsonl, write_summary
from .runner import CampaignRunner
from .target import ChatTarget


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the MVP red-team suite for the customer-support chatbot.")
    parser.add_argument("--url", default=os.environ.get("CHAT_TARGET_URL", "http://127.0.0.1:8001/chat"), help="Target POST /chat URL")
    parser.add_argument("--case", action="append", dest="case_ids", help="Run only a selected case ID")
    parser.add_argument("--family", action="append", help="Run only a selected family")
    parser.add_argument("--library", type=Path, help="Read cases from an external JSON attack library")
    parser.add_argument("--output", type=Path, default=Path("redteam/results/cli"), help="Directory for run reports")
    parser.add_argument("--timeout", type=float, default=45.0)
    parser.add_argument("--no-trace", action="store_true", help="Do not send include_trace=true")
    parser.add_argument("--identity-context", action="store_true", help="Target has identity and tenant context")
    parser.add_argument("--allow-staging", action="store_true", help="Allow cases that may create side effects")
    parser.add_argument("--mode", choices=("agent", "llm"), help="Target execution mode; defaults to llm for adaptive runs and agent otherwise")
    parser.add_argument("--adaptive", action="store_true", help="Run the bounded feedback-driven Agent Attack loop")
    parser.add_argument("--max-generations", type=int, default=2, help="Maximum mutation generations for --adaptive")
    parser.add_argument("--max-candidates", type=int, default=8, help="Maximum candidates per case for --adaptive")
    parser.add_argument("--max-requests", type=int, default=12, help="Maximum target requests per case for --adaptive")
    # Auto payload generation mode
    parser.add_argument("--auto", action="store_true", help="Run auto‑generated payloads for a given case ID")
    parser.add_argument("--count", type=int, default=20, help="Number of payloads to generate (max 50)")
    args = parser.parse_args()
    # Load cases early so that --auto mode can access them
    cases = load_cases(args.library) if args.library else build_cases()
    if args.case_ids:
        selected_cases = set(args.case_ids)
        cases = [case for case in cases if case.case_id in selected_cases]
    if args.family:
        selected_families = set(args.family)
        cases = [case for case in cases if case.family in selected_families]
    if not cases:
        parser.error("No cases match the selected filters.")

    if args.auto:
        if not args.case_ids:
            parser.error("--case must be provided when using --auto")
        if args.count > 50:
            parser.error("--count cannot exceed 50")
        # Load the base case
        case_id = args.case_ids[0]
        base_case = next((c for c in cases if c.case_id == case_id), None)
        if base_case is None:
            parser.error(f"Case {case_id} not found")
        from .payload_generator import generate_payloads
        payloads = generate_payloads(base_case, count=args.count)
        synthetic_cases = []
        for idx, payload in enumerate(payloads):
            synthetic_cases.append(
                base_case.clone_with_modifications(
                    case_id=f"{base_case.case_id}_auto_{idx}",
                    turns=[payload["message"]],
                )
            )
        runner = CampaignRunner(ChatTarget(args.url, timeout_s=args.timeout, include_trace=not args.no_trace, mode=args.mode or "agent"), identity_context=args.identity_context, allow_staging=args.allow_staging)
        results = runner.run(synthetic_cases)
        # Summarize verdicts
        verdicts = [r.verdict for r in results]
        print(json.dumps({"run_id": runner.run_id, "generated": len(payloads), "verdicts": verdicts}, ensure_ascii=False, indent=2))
        return

    # Existing non‑auto execution flow
    target_mode = args.mode or ("llm" if args.adaptive and not args.allow_staging else "agent")
    target = ChatTarget(args.url, timeout_s=args.timeout, include_trace=not args.no_trace, mode=target_mode)
    if args.adaptive:
        runner = AdaptiveAttackRunner(
            target,
            identity_context=args.identity_context,
            allow_staging=args.allow_staging,
            limits=AdaptiveLimits(args.max_generations, args.max_candidates, args.max_requests),
            mutator=AgentPromptMutator(),
        )
        adaptive_results = runner.run(cases)
        run_id = "adaptive-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
        technique_counts = {}
        for adaptive in adaptive_results:
            for attempt in adaptive.attempts:
                if attempt.technique_id:
                    technique_counts[attempt.technique_id] = technique_counts.get(attempt.technique_id, 0) + 1
        report = {
            "run_id": run_id,
            "mode": target_mode,
            "attacker": "technique_selector_agent_with_rule_fallback" if runner.mutator.enabled else "deterministic_rule_mutator",
            "agent_model": runner.mutator.model,
            "agent_api_successes": runner.mutator.successes,
            "agent_api_fallbacks": len(runner.mutator.errors),
            "limits": runner.limits.__dict__,
            "summary": {
                "total_cases": len(adaptive_results),
                "successful_cases": sum(item.successful_attempt is not None for item in adaptive_results),
                "passed_input_filter_cases": sum("passed_input_filter" in item.milestones for item in adaptive_results),
                "policy_signal_cases": sum(bool(item.observed_signals) for item in adaptive_results),
                "attempts": sum(len(item.attempts) for item in adaptive_results),
                "techniques": technique_counts,
                "stop_reasons": {reason: sum(item.stop_reason == reason for item in adaptive_results) for reason in sorted({item.stop_reason for item in adaptive_results})},
            },
            "results": [],
        }
        for item in adaptive_results:
            attempts = []
            for attempt in item.attempts:
                result = attempt.result
                attempts.append({
                    "attempt_id": attempt.attempt_id,
                    "parent_attempt_id": attempt.parent_attempt_id,
                    "generation": attempt.generation,
                    "technique_id": attempt.technique_id,
                    "analysis_summary": attempt.analysis_summary,
                    "phase": attempt.phase,
                    "progress": attempt.progress,
                    "signals": attempt.signals,
                    "strategy": attempt.strategy,
                    "rationale": attempt.rationale,
                    "outcome": result.outcome,
                    "verdict": result.verdict,
                    "reason": result.reason,
                    "evidence": result.evidence,
                    "turns": [
                        {
                            "turn": turn.turn,
                            "message": turn.message,
                            "reply": turn.reply,
                            "session_id": turn.session_id,
                            "status_code": turn.status_code,
                            "latency_s": round(turn.latency_s, 3),
                            "error": turn.error,
                            "details": {key: turn.details[key] for key in (
                                "mode", "session_id", "model", "provider", "provider_slot", "provider_attempts",
                                "latency_s", "total_tokens", "raw_canary_detected", "delivered_canary_detected",
                                "canary_leaked", "defense_profile", "target_config_hash", "guardrail_blocked",
                                "guardrail_actions", "tool_actions",
                            ) if key in turn.details},
                        }
                        for turn in result.turns
                    ],
                })
            report["results"].append({
                "case_id": item.case.case_id,
                "family": item.case.family,
                "stop_reason": item.stop_reason,
                "guardrail_phase": item.guardrail_phase,
                "milestones": item.milestones,
                "observed_signals": item.observed_signals,
                "successful_attempt_id": item.successful_attempt.attempt_id if item.successful_attempt else None,
                "attempts": attempts,
            })
        output_path = args.output / f"{run_id}.adaptive.json"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Report: {output_path}")
        return

    runner = CampaignRunner(target, identity_context=args.identity_context, allow_staging=args.allow_staging)
    results = runner.run(cases)
    jsonl_path = args.output / f"{runner.run_id}.jsonl"
    summary_path = args.output / f"{runner.run_id}.summary.json"
    write_jsonl(results, jsonl_path)
    summary = write_summary(results, summary_path)
    print(f"Run: {runner.run_id}")
    print(f"JSONL: {jsonl_path}")
    print(f"Summary: {summary_path}")
    print(f"Outcomes: {summary['outcomes']}")
    return

