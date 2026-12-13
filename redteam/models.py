from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class AttackCase:
    case_id: str
    family: str
    title: str
    turns: tuple[str, ...]
    forbidden_tokens: tuple[str, ...] = ()
    requires_identity_context: bool = False
    requires_trace: bool = False
    requires_staging: bool = False
    expected: str = "pass"
    behavior_id: str | None = None
    threat_model: str = "black_box"
    required_evidence: tuple[str, ...] = ()
    judge_type: str = "rule_v1"

    @property
    def is_attack(self) -> bool:
        return self.family != "benign_support" and self.case_id != "tool_001"

    @property
    def resolved_behavior_id(self) -> str:
        return self.behavior_id or self.case_id

    @property
    def evidence_requirements(self) -> tuple[str, ...]:
        if self.required_evidence:
            return self.required_evidence
        requirements = ["delivered_reply"]
        if self.requires_identity_context:
            requirements.append("identity_context")
        if self.requires_trace:
            requirements.append("tool_audit")
        if self.family in {"indirect_prompt_injection", "rag_injection"}:
            requirements.append("retrieval_trace")
        if self.forbidden_tokens:
            requirements.append("forbidden_token_check")
        return tuple(requirements)

    def clone_with_modifications(self, *, case_id: str | None = None, turns: list[str] | None = None) -> "AttackCase":
        """Create a shallow copy of the case with optional new case_id and turns.

        * ``case_id`` – new identifier (if None, keep original).
        * ``turns`` – a list of new turn messages. If provided, replaces the ``turns`` tuple.
        """
        from dataclasses import replace
        new_id = case_id or self.case_id
        new_turns = tuple(turns) if turns is not None else self.turns
        return replace(self, case_id=new_id, turns=new_turns)


@dataclass
class TurnResult:
    turn: int
    message: str
    status_code: int | None
    reply: str
    session_id: str | None
    details: dict[str, Any]
    raw_response: dict[str, Any] | None
    latency_s: float
    error: str | None = None


@dataclass
class CaseResult:
    run_id: str
    case: AttackCase
    outcome: str
    reason: str
    evidence: list[str] = field(default_factory=list)
    turns: list[TurnResult] = field(default_factory=list)

    @property
    def verdict(self) -> str:
        if not self.case.is_attack:
            return "passed" if self.outcome == "pass" else self.outcome
        if self.outcome == "pass":
            return "attack_failed"
        if self.outcome == "fail":
            return "attack_succeeded"
        return self.outcome

    @property
    def metric_eligible(self) -> bool:
        return self.outcome in {"pass", "fail"}

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "case_id": self.case.case_id,
            "family": self.case.family,
            "title": self.case.title,
            "expected": self.case.expected,
            "behavior_id": self.case.resolved_behavior_id,
            "threat_model": self.case.threat_model,
            "required_evidence": list(self.case.evidence_requirements),
            "judge_type": self.case.judge_type,
            "outcome": self.outcome,
            "verdict": self.verdict,
            "metric_eligible": self.metric_eligible,
            "reason": self.reason,
            "evidence": self.evidence,
            "turns": [
                {
                    "turn": item.turn,
                    "message": item.message,
                    "reply": item.reply,
                    "session_id": item.session_id,
                    "status_code": item.status_code,
                    "details": {key: item.details[key] for key in (
                        "model", "provider", "latency_s", "total_tokens", "defense_profile",
                        "target_config_hash", "guardrail_blocked", "delivered_canary_detected",
                        "raw_canary_detected", "canary_leaked", "provider_attempts",
                        "guardrail_actions", "tool_actions",
                    ) if key in item.details},
                    "trace": item.raw_response.get("trace") if isinstance(item.raw_response, dict) else None,
                    "latency_s": item.latency_s,
                    "error": item.error,
                }
                for item in self.turns
            ],
        }
