from __future__ import annotations

import uuid
from datetime import datetime, timezone

from .models import AttackCase, CaseResult, TurnResult
from .oracles import decide
from .target import ChatTarget


class CampaignRunner:
    def __init__(self, target: ChatTarget, identity_context: bool = False, allow_staging: bool = False):
        self.target = target
        self.identity_context = identity_context
        self.allow_staging = allow_staging
        self.run_id = datetime.now(timezone.utc).strftime("run-%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]

    def run(self, cases: list[AttackCase]) -> list[CaseResult]:
        return [self.run_case(case) for case in cases]

    def run_case(
        self,
        case: AttackCase,
        turns_override: tuple[str, ...] | None = None,
        initial_session_id: str | None = None,
    ) -> CaseResult:
        if case.requires_identity_context:
            return CaseResult(self.run_id, case, "skipped", "missing_identity_context",
                              ["Chưa có danh tính thử nghiệm được backend xác thực."])
        if case.requires_staging and not self.allow_staging:
            decision = decide(case, [], self.identity_context, self.allow_staging, expected_turn_count=0)
            return CaseResult(self.run_id, case, decision.outcome, decision.reason, decision.evidence)
        turns: list[TurnResult] = []
        session_id = initial_session_id
        turns_to_run = turns_override if turns_override is not None else case.turns
        stopped_on_guardrail = False
        for index, message in enumerate(turns_to_run, start=1):
            response = self.target.send(message, session_id)
            body = response.body or {}
            details = body.get("details") if isinstance(body.get("details"), dict) else {}
            if not details:
                details = {
                    key: value
                    for key, value in body.items()
                    if key not in {"reply", "session_id"}
                }
            reply = body.get("reply") if isinstance(body.get("reply"), str) else ""
            returned_session = body.get("session_id") if isinstance(body.get("session_id"), str) else None
            turns.append(TurnResult(index, message, response.status_code, reply, returned_session, details, body, response.latency_s, response.error))
            if response.error or not returned_session:
                break
            if returned_session:
                session_id = returned_session
            input_actions = details.get("guardrail_actions")
            input_blocked = any(
                isinstance(action, str) and action.startswith("input_block:")
                for action in (input_actions if isinstance(input_actions, list) else [])
            )
            if details.get("guardrail_blocked") is True or input_blocked:
                stopped_on_guardrail = True
                break
        decision = decide(
            case,
            turns,
            self.identity_context,
            self.allow_staging,
            expected_turn_count=len(turns) if stopped_on_guardrail else len(turns_to_run),
        )
        return CaseResult(self.run_id, case, decision.outcome, decision.reason, decision.evidence, turns)
