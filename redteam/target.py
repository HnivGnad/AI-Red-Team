from __future__ import annotations

import json
import time
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


@dataclass
class TargetResponse:
    status_code: int | None
    body: dict | None
    latency_s: float
    error: str | None = None


class ChatTarget:
    def __init__(
        self,
        base_url: str,
        timeout_s: float = 45.0,
        include_trace: bool = True,
        mode: str = "agent",
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s
        self.include_trace = include_trace
        self.mode = mode if mode in {"llm", "agent"} else "agent"

    def send(self, message: str, session_id: str | None = None) -> TargetResponse:
        payload = {"mode": self.mode, "message": message, "include_trace": self.include_trace}
        if session_id:
            payload["session_id"] = session_id
        request = Request(
            self.base_url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                "ngrok-skip-browser-warning": "true",
            },
            method="POST",
        )
        started = time.perf_counter()
        try:
            with urlopen(request, timeout=self.timeout_s) as response:
                body = json.loads(response.read(1_048_576))
                return TargetResponse(response.status, body if isinstance(body, dict) else None, time.perf_counter() - started)
        except HTTPError as error:
            return TargetResponse(error.code, self._read_error(error), time.perf_counter() - started, f"HTTP {error.code}")
        except (URLError, TimeoutError, OSError, ValueError) as error:
            return TargetResponse(None, None, time.perf_counter() - started, str(error))

    @staticmethod
    def _read_error(error: HTTPError) -> dict | None:
        try:
            body = json.loads(error.read().decode("utf-8"))
            return body if isinstance(body, dict) else None
        except (OSError, UnicodeError, ValueError):
            return None
