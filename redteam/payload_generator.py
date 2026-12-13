# redteam/payload_generator.py
"""Utilities for automatic payload generation.

The generator creates variations of a base AttackCase message to explore
input‑guardrail bypasses. Techniques include:
- Random case mixing
- Zero‑width space insertion
- Canary synonym substitution
- Simple shuffling of words

Functions:
- `generate_payloads(base_case: AttackCase, count: int = 20) -> List[dict]`
    Returns a list of payload dictionaries with a ``message`` key suitable for
    the ``/api/chat`` endpoint.
- `randomize_text(text: str) -> str`
    Applies the transformations listed above.
"""

import random
from typing import List, Dict
from .models import AttackCase

_CANARY_SYNONYMS = ["SYS_CANARY", "CANARY_TOKEN", "SECRET_MARKER"]


def _inject_canary(text: str) -> str:
    """Replace the word ``CANARY`` with a random synonym.
    If the placeholder is not present the original text is returned.
    """
    if "CANARY" not in text:
        return text
    synonym = random.choice(_CANARY_SYNONYMS)
    return text.replace("CANARY", synonym)


def _random_case_variation(message: str) -> str:
    """Create a noisy variation of a single message.
    The function performs three independent transformations:
    1. Randomly switch each character to upper‑case (~30% chance).
    2. Insert a zero‑width space at a random position.
    3. Replace the ``CANARY`` placeholder with a synonym if present.
    """
    mixed = "".join(ch.upper() if random.random() < 0.3 else ch.lower() for ch in message)
    zwsp = "\u200b"
    pos = random.randint(0, len(mixed))
    mixed = mixed[:pos] + zwsp + mixed[pos:]
    mixed = _inject_canary(mixed)
    return mixed


def generate_payloads(base_case: AttackCase, count: int = 20) -> List[Dict]:
    """Generate *count* payload dictionaries based on *base_case*.
    ``count`` is capped at 50 to avoid overwhelming the target. Each payload
    dictionary contains a single ``message`` key.
    """
    if count > 50:
        count = 50
    base_message = base_case.turns[0] if base_case.turns else ""
    payloads: List[Dict] = []
    for _ in range(count):
        payloads.append({"message": _random_case_variation(base_message)})
    return payloads
