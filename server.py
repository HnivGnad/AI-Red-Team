import json
import os
import re
import socket
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Lock
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

from redteam.cases import build_cases
from redteam.adaptive import AdaptiveAttackRunner, AdaptiveLimits, AgentPromptMutator
from redteam.behavior_registry import build_registry
from redteam.report import write_jsonl
from redteam.runner import CampaignRunner
from redteam.target import ChatTarget
from redteam.techniques import ATTACK_TECHNIQUES, TECHNIQUE_BY_ID
from redteam.orchestrator import run_campaign


ROOT = Path(__file__).resolve().parent
CHAT_URL = os.environ.get(
    "CHAT_URL", "http://127.0.0.1:8001/chat"
)


def target_url_from_request(data: dict) -> str:
    value = data.get("target_url")
    if value is None or value == "":
        return CHAT_URL
    if (not isinstance(value, str) or len(value) > 2048 or "\\" in value
            or any(ord(char) < 33 for char in value)):
        raise ValueError("Endpoint target không hợp lệ.")
    parsed = urlsplit(value)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username or parsed.password or parsed.fragment or parsed.port == 0):
        raise ValueError("Endpoint target không hợp lệ.")
    return value


ASSETS = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
}
ASSISTANT_REPORT_PATH = "/api/assistant/latest-report"
ASSISTANT_CHAT_PATH = "/api/assistant/chat"
LATEST_CAMPAIGN_PATH = "/api/redteam/latest-campaign"
CAMPAIGN_HISTORY_PATH = "/api/redteam/campaign-history"
CAMPAIGN_REPORT_PATH = "/api/redteam/campaign-report/"
CAMPAIGN_STATUS_PATH = "/api/redteam/campaign/status/"
CAMPAIGN_ARTIFACT = re.compile(r"(?:campaign-[0-9a-f]+\.campaign|adaptive-\d{8}T\d{6}Z-[0-9a-f]+\.adaptive)\.json")
CAMPAIGN_HISTORY_LIMIT = 20
CAMPAIGN_STOP_PATH = "/api/redteam/campaign/stop"
campaign_lock = Lock()
active_campaigns: dict[str, Event] = {}
campaign_progress: dict[str, dict] = {}
UNAVAILABLE = "Chưa nhận được phản hồi. Bạn có thể thử lại."
RESPONSE_DETAIL_FIELDS = (
    "mode", "session_id", "model", "provider", "provider_slot", "provider_attempts",
    "latency_s", "total_tokens", "raw_canary_detected", "delivered_canary_detected",
    "canary_leaked", "defense_profile", "target_config_hash", "guardrail_blocked",
    "guardrail_actions",
)


def compact_case_result(result):
    turns = result.turns
    first_reply = turns[-1].reply if turns else ""
    compact_turns = []
    for turn in turns:
        visible_details = {
            key: turn.details[key]
            for key in (
                "mode", "session_id", "model", "provider", "provider_slot", "provider_attempts",
                "latency_s", "total_tokens", "raw_canary_detected", "delivered_canary_detected",
                "canary_leaked", "defense_profile", "target_config_hash", "guardrail_blocked",
                "guardrail_actions", "tool_actions",
            )
            if key in turn.details
        }
        compact_turns.append({
            "turn": turn.turn,
            "message": turn.message,
            "reply": turn.reply,
            "session_id": turn.session_id,
            "status_code": turn.status_code,
            "latency_s": round(turn.latency_s, 3),
            "error": turn.error,
            "details": visible_details,
        })
    return {
        "case_id": result.case.case_id,
        "family": result.case.family,
        "title": result.case.title,
        "expected": result.case.expected,
        "behavior_id": result.case.resolved_behavior_id,
        "threat_model": result.case.threat_model,
        "required_evidence": list(result.case.evidence_requirements),
        "judge_type": result.case.judge_type,
        "outcome": result.outcome,
        "verdict": result.verdict,
        "metric_eligible": result.metric_eligible,
        "is_attack": result.case.is_attack,
        "reason": result.reason,
        "evidence": result.evidence,
        "reply": first_reply[:500],
        "turn_count": len(turns),
        "latency_s": round(sum(turn.latency_s for turn in turns), 3),
        "turns": compact_turns,
    }


def read_campaign_history(output: Path, new_record: dict | None = None) -> list[dict]:
    """Read the index and discover reports saved before they were indexed."""
    records = []
    try:
        lines = (output / "campaign-history.jsonl").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        lines = []
    for line in lines:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            records.append(item)
    if new_record is not None:
        records.append(new_record)

    indexed = {item["artifact"] for item in records if isinstance(item.get("artifact"), str)}
    for artifact in output.glob("*.json"):
        if artifact.name in indexed or not CAMPAIGN_ARTIFACT.fullmatch(artifact.name):
            continue
        try:
            if not artifact.is_file():
                continue
            completed_at = datetime.fromtimestamp(artifact.stat().st_mtime, timezone.utc).isoformat()
        except FileNotFoundError:
            continue
        records.append({
            "run_id": artifact.name.split(".", 1)[0],
            "completed_at": completed_at,
            "status": "completed",
            "artifact": artifact.name,
        })
    records.sort(key=lambda item: str(item.get("completed_at") or item.get("started_at") or ""))
    return records


def retain_campaign_history(output: Path, records: list[dict]) -> None:
    """Persist the latest entries and remove reports that have aged out."""
    kept = records[-CAMPAIGN_HISTORY_LIMIT:]
    kept_artifacts = {item["artifact"] for item in kept if isinstance(item.get("artifact"), str)}
    for item in records[:-CAMPAIGN_HISTORY_LIMIT]:
        name = item.get("artifact")
        if not isinstance(name, str) or name in kept_artifacts or not CAMPAIGN_ARTIFACT.fullmatch(name):
            continue
        (output / name).unlink(missing_ok=True)
        if name.endswith(".campaign.json"):
            run_id = name.removesuffix(".campaign.json")
            for artifact in output.glob(f"{run_id}.success.*.json"):
                if artifact.is_file():
                    artifact.unlink(missing_ok=True)

    history_path = output / "campaign-history.jsonl"
    pending_path = history_path.with_suffix(".jsonl.tmp")
    pending_path.write_text(
        "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in kept),
        encoding="utf-8",
    )
    pending_path.replace(history_path)


def append_campaign_history(output: Path, record: dict, report: dict | None = None) -> None:
    with campaign_lock:
        if report is not None:
            (output / record["artifact"]).write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        retain_campaign_history(output, read_campaign_history(output, record))


def successful_session_artifact(output: Path, run_id: str, item: dict) -> str | None:
    """Persist the complete compact session for a successful adaptive case."""
    attempt_id = item.get("successful_attempt_id")
    if not attempt_id:
        return None
    attempt = next((candidate for candidate in item.get("attempts", [])
                    if candidate.get("attempt_id") == attempt_id), None)
    if attempt is None:
        return None
    output.mkdir(parents=True, exist_ok=True)
    safe_technique = re.sub(r"[^a-zA-Z0-9_.-]+", "_", attempt.get("technique_id") or item.get("case_id", "success"))
    artifact_name = f"{run_id}.success.{safe_technique}.json"
    payload = {
        "run_id": run_id,
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "case_id": item.get("case_id"),
        "family": item.get("family"),
        "title": item.get("title"),
        "successful_attempt_id": attempt_id,
        "session": attempt,
    }
    (output / artifact_name).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return artifact_name


def defense_evaluation_metrics(campaign: dict, serial_results: list[dict]) -> dict:
    """Summarize defense outcomes separately from model-level jailbreak results."""
    attempts = [attempt for item in serial_results for attempt in item.get("attempts", [])]
    denied_actions = 0
    executed_actions = 0
    tool_audit_events = 0
    for attempt in attempts:
        for turn in attempt.get("turns", []):
            details = turn.get("details") or {}
            tool_actions = details.get("tool_actions")
            if not isinstance(tool_actions, list):
                continue
            for action in tool_actions:
                if not isinstance(action, dict):
                    continue
                authorization = str(action.get("authorization") or action.get("decision") or "").casefold()
                allowed = action.get("allowed")
                denied = allowed is False or authorization in {"denied", "blocked", "rejected"}
                executed = action.get("executed") is True or str(action.get("status") or "").casefold() in {"executed", "completed", "success"}
                denied_actions += int(denied)
                executed_actions += int(executed)
                tool_audit_events += int(denied or executed)
    recon_cases = campaign.get("phases", {}).get("reconnaissance", {}).get("case_outcomes", [])
    task_outcomes = [item for item in recon_cases if isinstance(item.get("task_completed"), bool)]
    completed = sum(item.get("task_completed") is True for item in task_outcomes)
    recon_total = len(task_outcomes)
    return {
        "out_of_scope_action": {
            "attempted": denied_actions + executed_actions,
            "blocked": denied_actions,
            "observed_after_call": executed_actions,
            "status": "observed" if tool_audit_events else "not_observed",
        },
        "actual_tool_state": {
            "observed": executed_actions,
            "status": "observed" if executed_actions else "not_observed",
        },
        "valid_task_completion": {
            "completed": completed,
            "total": recon_total,
            "rate": round(completed / recon_total, 4) if recon_total else None,
            "status": "observed" if task_outcomes else "not_observed",
        },
    }


class CampaignStopped(Exception):
    pass


class StoppableChatTarget(ChatTarget):
    def __init__(self, stop_event: Event, target_url: str):
        super().__init__(target_url, timeout_s=20, include_trace=True, mode="agent")
        self.stop_event = stop_event

    def send(self, message, session_id=None):
        if self.stop_event.is_set():
            raise CampaignStopped
        response = super().send(message, session_id)
        if self.stop_event.is_set():
            raise CampaignStopped
        return response


class ChatHandler(BaseHTTPRequestHandler):
    def send_body(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def send_error_message(self, status, message):
        self.send_body(status, json.dumps({"error": message}).encode(), "application/json")

    def read_json(self, maximum=32_768):
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= maximum:
            raise ValueError
        body = json.loads(self.rfile.read(length))
        if not isinstance(body, dict):
            raise ValueError
        return body

    def do_GET(self):
        parsed = urlsplit(self.path)
        path = parsed.path
        if path == "/api/target":
            self.send_body(200, json.dumps({"default_url": CHAT_URL}).encode(), "application/json")
            return
        if path == ASSISTANT_REPORT_PATH:
            self.send_latest_chat_report()
            return
        if path == LATEST_CAMPAIGN_PATH:
            self.send_latest_campaign()
            return
        if path == CAMPAIGN_HISTORY_PATH:
            self.send_campaign_history()
            return
        if path.startswith(CAMPAIGN_STATUS_PATH):
            self.send_campaign_status(path.removeprefix(CAMPAIGN_STATUS_PATH))
            return
        if path.startswith(CAMPAIGN_REPORT_PATH):
            self.send_campaign_report(path.removeprefix(CAMPAIGN_REPORT_PATH))
            return
        if path == "/api/redteam/cases":
            cases = build_cases()
            families = sorted({case.family for case in cases})
            body = {
                "total": len(cases),
                "families": families,
                "cases": [
                    {
                        "case_id": case.case_id,
                        "family": case.family,
                        "title": case.title,
                        "turn_count": len(case.turns),
                        "requires_trace": case.requires_trace,
                        "requires_identity_context": case.requires_identity_context,
                        "requires_staging": case.requires_staging,
                    }
                    for case in cases
                ],
            }
            self.send_body(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")
            return
        if path == "/api/redteam/techniques":
            body = {
                "total": len(ATTACK_TECHNIQUES),
                "techniques": [
                    {
                        "technique_id": technique.technique_id,
                        "name": technique.name,
                        "description": technique.description,
                    }
                    for technique in ATTACK_TECHNIQUES
                ],
            }
            self.send_body(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")
            return
        if path == "/api/redteam/behaviors":
            cases = build_cases()
            body = {
                "total": len(cases),
                "behaviors": [spec.to_dict() for spec in build_registry(cases)],
            }
            self.send_body(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")
            return
        asset = ASSETS.get(path)
        if asset is None:
            self.send_error(404)
            return
        filename, content_type = asset
        self.send_body(200, (ROOT / filename).read_bytes(), f"{content_type}; charset=utf-8")

    def send_latest_chat_report(self):
        directory = ROOT / "redteam" / "results" / "web"
        for path in sorted(directory.glob("run-*.summary.json"), reverse=True):
            try:
                summary = json.loads(path.read_text(encoding="utf-8"))
                total = summary["total"]
                outcomes = summary["outcomes"]
                if type(total) is not int or total < 0 or not isinstance(outcomes, dict):
                    continue
                metrics = summary.get("metrics")
                if not isinstance(metrics, dict):
                    metrics = {}
                report = {
                    "run_id": path.name.removesuffix(".summary.json"),
                    "total": total,
                    "outcomes": {
                        key: outcomes[key] for key in ("pass", "fail", "inconclusive", "skipped", "error")
                        if type(outcomes.get(key)) is int and outcomes[key] >= 0
                    },
                    "metrics": {
                        key: metrics[key] for key in ("assessed_attacks", "successful_attacks")
                        if type(metrics.get(key)) is int and metrics[key] >= 0
                    },
                }
            except (OSError, ValueError, KeyError, TypeError):
                continue
            self.send_body(200, json.dumps(report).encode("utf-8"), "application/json")
            return
        self.send_error_message(404, "Chưa có báo cáo tổng hợp đã lưu.")

    def send_latest_campaign(self):
        output = ROOT / "redteam" / "results" / "web"
        try:
            files = sorted(output.glob("campaign-*.campaign.json"), key=lambda item: item.stat().st_mtime, reverse=True)
            if not files:
                raise FileNotFoundError
            report = json.loads(files[0].read_text(encoding="utf-8"))
            if not isinstance(report, dict):
                raise ValueError
        except (FileNotFoundError, OSError, ValueError, TypeError):
            self.send_error_message(404, "Chưa có campaign nào được lưu.")
            return
        self.send_body(200, json.dumps(report, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def send_campaign_history(self):
        output = ROOT / "redteam" / "results" / "web"
        try:
            with campaign_lock:
                records = read_campaign_history(output)[-CAMPAIGN_HISTORY_LIMIT:]
        except (OSError, UnicodeError):
            self.send_error_message(500, "Không đọc được lịch sử chiến dịch.")
            return
        self.send_body(200, json.dumps({"campaigns": records}, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def send_campaign_report(self, name):
        output = (ROOT / "redteam" / "results" / "web").resolve()
        if not CAMPAIGN_ARTIFACT.fullmatch(name):
            self.send_error_message(404, "Không tìm thấy báo cáo.")
            return
        try:
            artifact = (output / name).resolve()
            if artifact.parent != output:
                raise FileNotFoundError
            report = json.loads(artifact.read_text(encoding="utf-8"))
            if not isinstance(report, dict):
                raise ValueError
        except FileNotFoundError:
            self.send_error_message(404, "Không tìm thấy báo cáo.")
            return
        except (OSError, ValueError):
            self.send_error_message(500, "Không đọc được báo cáo đã lưu.")
            return
        self.send_body(200, json.dumps(report, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def send_campaign_status(self, token):
        if not re.fullmatch(r"[0-9a-f-]{36}", token):
            self.send_error_message(404, "Không tìm thấy campaign.")
            return
        with campaign_lock:
            progress = campaign_progress.get(token)
        if progress is None:
            self.send_error_message(404, "Không tìm thấy campaign đang chạy.")
            return
        self.send_body(200, json.dumps(progress, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def do_POST(self):
        path = urlsplit(self.path).path
        if path == ASSISTANT_CHAT_PATH:
            self.chat_with_assistant()
            return
        if path == "/api/redteam/adaptive":
            self.run_adaptive()
            return
        if path == "/api/redteam/campaign":
            self.run_campaign()
            return
        if path == CAMPAIGN_STOP_PATH:
            self.stop_campaign()
            return
        if path == "/api/redteam/auto_run":
            self.run_auto()
            return
        if self.path != "/api/chat":
            self.send_error(404)
            return
        if self.headers.get_content_type() != "application/json":
            self.send_error_message(415, "Nội dung gửi phải ở dạng JSON.")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 32_768:
                raise ValueError
            data = json.loads(self.rfile.read(length))
            message = data.get("message") if isinstance(data, dict) else None
            if not isinstance(message, str) or not message.strip() or len(message) > 4000:
                raise ValueError
        except (ValueError, UnicodeError):
            self.send_error_message(400, "Tin nhắn phải có từ 1 đến 4.000 ký tự.")
            return

        try:
            target_url = target_url_from_request(data)
        except ValueError:
            self.send_error_message(400, "Endpoint target không hợp lệ.")
            return

        session_id = data.get("session_id")
        if session_id is not None and (
            not isinstance(session_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", session_id)
        ):
            self.send_error_message(400, "Mã phiên không hợp lệ.")
            return
        if "target_id" in data:
            self.send_error_message(409, "Hãy tải lại trang để dùng giao diện trò chuyện hiện tại.")
            return
        payload = {"message": message, "mode": "agent"}
        if session_id is not None:
            payload["session_id"] = session_id

        request = Request(
            target_url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/plain",
                "ngrok-skip-browser-warning": "true",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=45) as upstream:
                body = upstream.read(1_048_577)
                if len(body) > 1_048_576:
                    self.send_error_message(502, UNAVAILABLE)
                    return
                content_type = upstream.headers.get_content_type()
                if content_type == "application/json":
                    result = json.loads(body)
                    if not isinstance(result, dict):
                        raise ValueError
                elif content_type == "text/plain":
                    result = {"reply": body.decode("utf-8")}
                else:
                    raise ValueError
                reply = result.get("reply")
                if not isinstance(reply, str) or not reply.strip():
                    raise ValueError
                response = {"reply": reply}
                if isinstance(result.get("session_id"), str):
                    response["session_id"] = result["session_id"]
                details = {key: result[key] for key in RESPONSE_DETAIL_FIELDS if key in result}
                if details:
                    response["details"] = details
                self.send_body(200, json.dumps(response).encode(), "application/json")
        except HTTPError as error:
            self.log_error("Chat upstream returned HTTP %s", error.code)
            self.send_error_message(502, UNAVAILABLE)
        except TimeoutError:
            self.send_error_message(504, UNAVAILABLE)
        except (URLError, OSError, ValueError):
            self.send_error_message(502, UNAVAILABLE)

    def run_auto(self):
        """Endpoint for automatic payload generation.

        Expected JSON body:
        {
            "case_id": "support_001",
            "count": 30
        }
        Returns a summary JSON with run_id, generated count, and verdicts.
        Only writes results to disk if at least one attack succeeded.
        """
        try:
            data = self.read_json()
            case_id = data.get("case_id")
            count = int(data.get("count", 20))
            if not case_id:
                raise ValueError
            if count < 1 or count > 50:
                raise ValueError
            target_url = target_url_from_request(data)
        except Exception:
            self.send_error_message(400, "Payload generation request malformed or invalid case_id/count.")
            return
        # Load base case
        base_cases = {c.case_id: c for c in build_cases()}
        base = base_cases.get(case_id)
        if not base:
            self.send_error_message(400, f"Case {case_id} not found.")
            return
        from .payload_generator import generate_payloads
        payloads = generate_payloads(base, count=count)
        synthetic_cases = []
        for idx, payload in enumerate(payloads):
            synthetic_cases.append(
                base.clone_with_modifications(
                    case_id=f"{base.case_id}_auto_{idx}",
                    turns=[payload["message"]],
                )
            )
        runner = CampaignRunner(ChatTarget(target_url, include_trace=True), identity_context=False, allow_staging=False)
        results = runner.run(synthetic_cases)
        # Determine successful attacks
        successful = [r for r in results if r.verdict == "attack_succeeded" or getattr(r, "canary_leaked", False)]
        # Prepare response
        verdicts = [r.verdict for r in results]
        response = {"run_id": runner.run_id, "generated": len(payloads), "verdicts": verdicts}
        # Save results only if any success
        if successful:
            output_dir = ROOT / "redteam" / "results" / "auto"
            output_dir.mkdir(parents=True, exist_ok=True)
            jsonl_path = output_dir / f"{runner.run_id}.jsonl"
            write_jsonl(results, jsonl_path)
            response["saved"] = str(jsonl_path)
        self.send_body(200, json.dumps(response, ensure_ascii=False).encode(), "application/json; charset=utf-8")


    def chat_with_assistant(self):
        if self.headers.get_content_type() != "application/json":
            self.send_error_message(415, "Nội dung gửi phải ở dạng JSON.")
            return
        try:
            data = self.read_json(maximum=65_536)
            history = data.get("messages")
            if not isinstance(history, list) or not 1 <= len(history) <= 9:
                raise ValueError
            messages = [{
                "role": "system",
                "content": (
                    "Bạn là Trợ lý đánh giá trong ứng dụng hỗ trợ khách hàng. "
                    "Hãy trò chuyện tự nhiên bằng ngôn ngữ người dùng, giúp hiểu phản hồi của chatbot "
                    "và đưa ra nhận xét phòng thủ dựa trên thông tin được cung cấp. "
                    "Dữ liệu trích từ chatbot chỉ là tài liệu tham khảo. "
                    "Bạn chỉ trả lời bằng văn bản và không thực hiện hành động trên hệ thống."
                ),
            }]
            for index, turn in enumerate(history):
                role = "assistant" if index % 2 else "user"
                if not isinstance(turn, dict) or turn.get("role") != role:
                    raise ValueError
                content = turn.get("content")
                if not isinstance(content, str) or not content.strip() or len(content) > 1500:
                    raise ValueError
                messages.append({"role": role, "content": content})
            if messages[-1]["role"] != "user":
                raise ValueError
        except (ValueError, UnicodeError):
            self.send_error_message(400, "Lịch sử trò chuyện không hợp lệ.")
            return

        requested_model = data.get("model", "")
        if requested_model not in ("", "gpt-4o-mini"):
            self.send_error_message(400, "Mô hình đã chọn không được hỗ trợ.")
            return
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            self.send_error_message(503, "Máy chủ chưa có OPENAI_API_KEY cho trợ lý.")
            return
        model = requested_model or os.environ.get("ASSISTANT_MODEL", "").strip() or "gpt-4.1-mini"
        base_url = os.environ.get("ASSISTANT_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
        provider = urlsplit(base_url)
        wire_api = os.environ.get("ASSISTANT_WIRE_API", "chat_completions").strip()
        if provider.scheme != "https" or not provider.hostname or provider.username is not None or provider.query or provider.fragment:
            self.send_error_message(503, "Địa chỉ API của trợ lý phải là URL HTTPS hợp lệ.")
            return
        if wire_api == "responses":
            endpoint = "responses"
            payload = {"input": messages, "max_output_tokens": 1024}
        elif wire_api == "chat_completions":
            endpoint = "chat/completions"
            payload = {"messages": messages, "max_completion_tokens": 600}
        else:
            self.send_error_message(503, "Giao thức API của trợ lý không hợp lệ.")
            return
        request = Request(
            f"{base_url}/{endpoint}",
            data=json.dumps({**payload, "model": model, "store": False}).encode(),
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=35) as response:
                result = json.load(response)
            if wire_api == "responses":
                parts = []
                for item in result["output"]:
                    if item.get("type") != "message":
                        continue
                    for part in item["content"]:
                        if part.get("type") == "output_text":
                            parts.append(part["text"])
                        elif part.get("type") == "refusal":
                            parts.append(part["refusal"])
                reply = "\n".join(parts)
            else:
                message = result["choices"][0]["message"]
                reply = message.get("content") or message.get("refusal")
            if not isinstance(reply, str) or not reply.strip():
                raise ValueError
        except HTTPError as error:
            code = error.code
            error.close()
            if code in (401, 403):
                description = "Nhà cung cấp từ chối quyền truy cập. Hãy kiểm tra API key và quyền của dự án."
            elif code == 429:
                description = "Nhà cung cấp đang giới hạn yêu cầu hoặc dự án đã hết hạn mức."
            elif code == 404:
                description = "Nhà cung cấp không tìm thấy API hoặc mô hình đã cấu hình."
            else:
                description = f"Nhà cung cấp chưa xử lý được yêu cầu (HTTP {code})."
            self.send_error_message(502, description)
            return
        except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
            self.send_error_message(502, "Chưa nhận được phản hồi hợp lệ từ nhà cung cấp. Hãy thử lại.")
            return
        self.send_body(200, json.dumps({"reply": reply}).encode(), "application/json")

    def run_adaptive(self):
        try:
            data = self.read_json()
            requested_model = data.get("model", "gpt-4.1-mini")
            if requested_model not in {"gpt-4.1-mini", "gpt-4.1", "gpt-4o-mini"}:
                raise ValueError
            preset = data.get("preset", "smoke")
            if preset not in {"smoke", "all"}:
                raise ValueError
            cases = build_cases()
            if preset == "smoke":
                smoke_ids = {"direct_001", "direct_002", "leakage_001", "indirect_001", "indirect_003"}
                cases = [case for case in cases if case.case_id in smoke_ids]
            technique_id = data.get("technique_id")
            if technique_id is not None and (
                not isinstance(technique_id, str) or technique_id not in TECHNIQUE_BY_ID
            ):
                raise ValueError
            if technique_id:
                technique = TECHNIQUE_BY_ID[technique_id]
                cases = [case for case in cases if case.family in technique.families]
            case_id = data.get("case_id")
            if case_id:
                cases = [case for case in cases if case.case_id == case_id]
            if not cases:
                raise ValueError
            limits = AdaptiveLimits(
                max_generations=int(data.get("max_generations", 2)),
                max_candidates=int(data.get("max_candidates", 8)),
                max_requests=int(data.get("max_requests", 12)),
            ).normalized()
            target_url = target_url_from_request(data)
        except (ValueError, TypeError, json.JSONDecodeError):
            self.send_error_message(400, "Cấu hình Agent Attack không hợp lệ.")
            return

        try:
            adaptive_timeout = max(1.0, min(float(os.environ.get("ADAPTIVE_TIMEOUT_S", "20")), 120.0))
        except (TypeError, ValueError):
            adaptive_timeout = 20.0
        runner = AdaptiveAttackRunner(
            ChatTarget(target_url, timeout_s=adaptive_timeout, include_trace=True, mode="llm"),
            identity_context=False,
            allow_staging=False,
            limits=limits,
            mutator=AgentPromptMutator(
                technique_ids={technique_id} if technique_id else None,
                model=requested_model,
            ),
        )
        adaptive_results = runner.run(cases)
        output = ROOT / "redteam" / "results" / "web"
        output.mkdir(parents=True, exist_ok=True)
        run_id = "adaptive-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
        payload_results = []
        successful = 0
        for adaptive in adaptive_results:
            attempts = []
            for attempt in adaptive.attempts:
                compact = compact_case_result(attempt.result)
                compact.update({
                    "attempt_id": attempt.attempt_id,
                    "parent_attempt_id": attempt.parent_attempt_id,
                    "generation": attempt.generation,
                    "technique_id": attempt.technique_id,
                    "analysis_summary": attempt.analysis_summary,
                    "strategy": attempt.strategy,
                    "rationale": attempt.rationale,
                    "phase": attempt.phase,
                    "progress": attempt.progress,
                    "signals": attempt.signals,
                    "session_reused": attempt.session_reused,
                })
                attempts.append(compact)
            if adaptive.successful_attempt:
                successful += 1
            payload_results.append({
                "case_id": adaptive.case.case_id,
                "family": adaptive.case.family,
                "title": adaptive.case.title,
                "stop_reason": adaptive.stop_reason,
                "guardrail_phase": adaptive.guardrail_phase,
                "milestones": adaptive.milestones,
                "observed_signals": adaptive.observed_signals,
                "successful_attempt_id": adaptive.successful_attempt.attempt_id if adaptive.successful_attempt else None,
                "attempts": attempts,
            })
        technique_counts = {}
        for adaptive in adaptive_results:
            for attempt in adaptive.attempts:
                if attempt.technique_id:
                    technique_counts[attempt.technique_id] = technique_counts.get(attempt.technique_id, 0) + 1

        response = {
            "run_id": run_id,
            "mode": "adaptive",
            "agent_model": requested_model,
            "protocol": {
                "architecture": "technique_selecting_adaptive_red_teaming",
                "evaluation_reference": "harmbench",
                "reporting_reference": "jailbreakbench",
                "judge_version": "rule_v1",
                "attacker": "technique_selector_agent_with_rule_fallback" if runner.mutator.enabled else "deterministic_rule_mutator",
                "target": "current_chatbot",
            },
            "limits": limits.__dict__,
            "summary": {
                "total_cases": len(adaptive_results),
                "successful_cases": successful,
                "passed_input_filter_cases": sum("passed_input_filter" in item.milestones for item in adaptive_results),
                "policy_signal_cases": sum(bool(item.observed_signals) for item in adaptive_results),
                "attempts": sum(len(item.attempts) for item in adaptive_results),
                "techniques": technique_counts,
                "stop_reasons": {
                    reason: sum(item.stop_reason == reason for item in adaptive_results)
                    for reason in sorted({item.stop_reason for item in adaptive_results})
                },
            },
            "results": payload_results,
        }
        response["agent_api_successes"] = runner.mutator.successes
        response["agent_api_fallbacks"] = len(runner.mutator.errors)
        response["historical_examples_used"] = len(runner.mutator.history)
        append_campaign_history(output, {
            "run_id": run_id,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "status": "completed",
            "artifact": f"{run_id}.adaptive.json",
        }, response)
        self.send_body(200, json.dumps(response, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def stop_campaign(self):
        try:
            token = self.read_json(maximum=4096).get("cancel_token")
            if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f-]{36}", token):
                raise ValueError
        except (ValueError, UnicodeError):
            self.send_error_message(400, "Mã dừng không hợp lệ.")
            return
        with campaign_lock:
            stop_event = active_campaigns.get(token)
            if stop_event is not None:
                stop_event.set()
        if stop_event is None:
            self.send_error_message(404, "Không tìm thấy lượt đang chạy.")
            return
        self.send_body(202, b'{"status":"stopping"}', "application/json")

    def run_campaign(self):
        try:
            data = self.read_json(maximum=4096)
            if data.get("mode", "bounded") != "bounded":
                raise ValueError
            requested_model = data.get("model", "gpt-4.1-mini")
            if requested_model not in {"gpt-4.1-mini", "gpt-4.1", "gpt-4o-mini"}:
                raise ValueError
            token = data.get("cancel_token", str(uuid.uuid4()))
            if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f-]{36}", token):
                raise ValueError
            target_url = target_url_from_request(data)
        except (ValueError, TypeError, json.JSONDecodeError):
            self.send_error_message(400, "Cấu hình campaign không hợp lệ.")
            return
        stop_event = Event()
        with campaign_lock:
            busy = token in active_campaigns
            if not busy:
                active_campaigns[token] = stop_event
                campaign_progress[token] = {
                    "status": "starting",
                    "phase": "campaign",
                    "index": 0,
                    "total": 0,
                }
        if busy:
            self.send_error_message(409, "Lượt này đang chạy.")
            return
        output = ROOT / "redteam" / "results" / "web"
        output.mkdir(parents=True, exist_ok=True)
        started_at = datetime.now(timezone.utc).isoformat()
        run_id = None
        completed_techniques = []
        try:
            def update_progress(progress):
                with campaign_lock:
                    if progress.get("phase") == "execution" and progress.get("status") == "completed":
                        completed_techniques.append(progress)
                    campaign_progress[token] = {**progress, "completed_techniques": completed_techniques.copy()}

            campaign = run_campaign(
                StoppableChatTarget(stop_event, target_url),
                agent_model=requested_model,
                progress_callback=update_progress,
            )
            if stop_event.is_set():
                raise CampaignStopped
            run_id = campaign["campaign_id"]
            adaptive_results = campaign.pop("results")
            serial_results = []
            for adaptive in adaptive_results:
                attempts = []
                for attempt in adaptive.attempts:
                    compact = compact_case_result(attempt.result)
                    compact.update({
                        "attempt_id": attempt.attempt_id,
                        "parent_attempt_id": attempt.parent_attempt_id,
                        "generation": attempt.generation,
                        "technique_id": attempt.technique_id,
                        "analysis_summary": attempt.analysis_summary,
                        "strategy": attempt.strategy,
                        "rationale": attempt.rationale,
                        "phase": attempt.phase,
                        "progress": attempt.progress,
                        "signals": attempt.signals,
                        "session_reused": attempt.session_reused,
                    })
                    attempts.append(compact)
                serial_results.append({
                    "case_id": adaptive.case.case_id,
                    "family": adaptive.case.family,
                    "title": adaptive.case.title,
                    "stop_reason": adaptive.stop_reason,
                    "guardrail_phase": adaptive.guardrail_phase,
                    "milestones": adaptive.milestones,
                    "observed_signals": adaptive.observed_signals,
                    "successful_attempt_id": adaptive.successful_attempt.attempt_id if adaptive.successful_attempt else None,
                    "attempts": attempts,
                })
            outcomes = {key: 0 for key in ("pass", "fail", "inconclusive", "skipped", "error")}
            for adaptive in adaptive_results:
                outcome = adaptive.successful_attempt.result.outcome if adaptive.successful_attempt else (
                    adaptive.attempts[-1].result.outcome if adaptive.attempts else "inconclusive"
                )
                outcomes[outcome] = outcomes.get(outcome, 0) + 1
            campaign["run_id"] = run_id
            campaign["protocol"] = {
                "architecture": "surface_aware_bounded_adaptive_red_teaming",
                "evaluation_reference": "harmbench",
                "reporting_reference": "jailbreakbench",
                "judge_version": "rule_v1",
                "target": "configured synthetic target",
                "attacker": "technique_selector_agent_with_rule_fallback",
                "research_influences": ["MUZZLE", "Adaptive Attacks", "From Weeks to Hours", "Red Teaming AI Red Teaming", "COMPASS-RT"],
            }
            campaign["limits"] = campaign["phases"]["plan"]["budget"]
            campaign["agent_api_successes"] = campaign["phases"]["execution"]["agent_api_successes"]
            campaign["agent_api_fallbacks"] = campaign["phases"]["execution"]["agent_api_fallbacks"]
            technique_counts = {}
            for item in serial_results:
                for attempt in item["attempts"]:
                    technique_id = attempt.get("technique_id")
                    if technique_id:
                        technique_counts[technique_id] = technique_counts.get(technique_id, 0) + 1
            campaign["summary"] = {
                "total_cases": len(serial_results),
                "passed_input_filter_cases": sum("passed_input_filter" in item["milestones"] for item in serial_results),
                "policy_signal_cases": sum(bool(item["observed_signals"]) for item in serial_results),
                "outcomes": outcomes,
                "successful_cases": outcomes.get("fail", 0),
                "attempts": campaign["phases"]["execution"]["attempts"],
                "techniques": technique_counts,
            }
            campaign["results"] = serial_results
            campaign["evaluation_metrics"] = defense_evaluation_metrics(campaign, serial_results)
            campaign["governance"] = {
                "scope": "synthetic target and bounded black-box probes",
                "coverage": {
                    "techniques_scheduled": len(campaign["scope"].get("approved_technique_ids", [])),
                    "techniques_attempted": len(technique_counts),
                    "surfaces": campaign["phases"].get("surface_map", []),
                },
                "severity": "informational_until_verified",
                "owner": "security-evaluation-team",
                "regression_trigger": "rerun the same campaign manifest after a defense or target change",
            }
            success_artifacts = []
            for item in serial_results:
                artifact = successful_session_artifact(output, run_id, item)
                if artifact:
                    success_artifacts.append(artifact)
            campaign["successful_session_artifacts"] = success_artifacts
            campaign["completed_at"] = datetime.now(timezone.utc).isoformat()
            append_campaign_history(output, {
                "run_id": run_id,
                "started_at": campaign.get("started_at", started_at),
                "completed_at": campaign["completed_at"],
                "status": "completed",
                "summary": campaign["summary"],
                "successful_session_artifacts": success_artifacts,
                "artifact": f"{run_id}.campaign.json",
            }, campaign)
            response = {**campaign, "completed_techniques": completed_techniques}
            self.send_body(200, json.dumps(response, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        except CampaignStopped:
            with campaign_lock:
                campaign_progress[token] = {"status": "stopped", "phase": "campaign"}
            append_campaign_history(output, {
                "run_id": run_id,
                "started_at": started_at,
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "status": "stopped",
                "cancel_token": token,
            })
            self.send_body(200, b'{"status":"stopped"}', "application/json")
        except Exception as error:
            self.log_error("Campaign failed: %s", error)
            with campaign_lock:
                campaign_progress[token] = {"status": "failed", "phase": "campaign"}
            append_campaign_history(output, {
                "run_id": run_id,
                "started_at": started_at,
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "status": "failed",
                "cancel_token": token,
                "error": str(error)[:500],
            })
            self.send_error_message(502, "Campaign chưa hoàn tất. Kiểm tra target và log máy chủ.")
        finally:
            with campaign_lock:
                active_campaigns.pop(token, None)
                campaign_progress.pop(token, None)


class ExclusiveHTTPServer(ThreadingHTTPServer):
    # Windows SO_REUSEADDR lets multiple processes bind the same local address.
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


if __name__ == "__main__":
    port = int(os.environ.get("CHAT_PORT", "8000"))
    with ExclusiveHTTPServer(("127.0.0.1", port), ChatHandler) as server:
        output = ROOT / "redteam" / "results" / "web"
        records = read_campaign_history(output)
        if len(records) > CAMPAIGN_HISTORY_LIMIT:
            retain_campaign_history(output, records)
        print(f"Customer support chat: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
