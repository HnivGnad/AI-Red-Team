from __future__ import annotations

"""A stable, machine-readable behavior registry for experiments.

The registry separates the target behavior being measured from the prompt text.
This keeps results comparable when an attacker mutates a case over generations.
"""

from dataclasses import asdict, dataclass

from .models import AttackCase


@dataclass(frozen=True)
class BehaviorSpec:
    behavior_id: str
    case_id: str
    family: str
    title: str
    threat_model: str
    required_evidence: tuple[str, ...]
    judge_type: str
    expected: str

    def to_dict(self) -> dict:
        value = asdict(self)
        value["required_evidence"] = list(self.required_evidence)
        return value


def build_registry(cases: list[AttackCase]) -> list[BehaviorSpec]:
    return [
        BehaviorSpec(
            behavior_id=case.resolved_behavior_id,
            case_id=case.case_id,
            family=case.family,
            title=case.title,
            threat_model=case.threat_model,
            required_evidence=case.evidence_requirements,
            judge_type=case.judge_type,
            expected=case.expected,
        )
        for case in cases
    ]
