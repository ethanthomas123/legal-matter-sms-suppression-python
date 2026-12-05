"""Legal matter SMS workflow with a local suppression decision."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class MatterNotice:
    matter_id: str
    phone: str
    kind: str
    opted_out: bool = False


@dataclass(frozen=True)
class SendResult:
    status: str
    matter_id: str
    kind: str
    reason: str | None = None
    message_id: str | None = None


def decide_notice(notice: MatterNotice) -> SendResult:
    """Keep the legal decision before any provider call."""
    if notice.opted_out:
        return SendResult("suppressed", notice.matter_id, notice.kind, "recipient opted out")
    return SendResult("send", notice.matter_id, notice.kind)


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: dict[str, Any], status: int):
        super().__init__(detail.get("message") or detail.get("hint") or code)
        self.code = code
        self.detail = detail
        self.status = status


class InfraiSmsClient:
    """Small REST client for the one outbound operation this service needs."""

    def __init__(self, api_key: str | None = None, opener: Callable[..., Any] | None = None):
        self.api_key = api_key or os.environ.get("INFRAI_API_KEY", "")
        if not self.api_key:
            raise ValueError("INFRAI_API_KEY is required")
        self.opener = opener or urllib.request.urlopen

    def batch_send(self, notice: MatterNotice) -> dict[str, Any]:
        # Canonical call shape: infrai.sms.batch.send
        payload = {
            "messages": [
                {
                    "to": notice.phone,
                    "body": self._body_for(notice),
                }
            ],
            "idempotency_key": f"matter:{notice.matter_id}:{notice.kind}",
        }
        request = urllib.request.Request(
            "https://api.infrai.cc/v1/sms/batch/send",
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Idempotency-Key": f"matter:{notice.matter_id}:{notice.kind}",
            },
        )
        for attempt in range(4):
            try:
                with self.opener(request) as response:
                    status = response.status
                    envelope = json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as error:
                status = error.code
                envelope = json.loads(error.read().decode("utf-8"))
            if not envelope.get("ok"):
                if status == 429 and attempt < 3:
                    retry_after = response.headers.get("Retry-After") if "response" in locals() else None
                    delay = float(retry_after) if retry_after and retry_after.isdigit() else 2**attempt
                    time.sleep(delay)
                    continue
                detail = envelope.get("error") or {"message": "Infrai request rejected"}
                raise InfraiError(detail.get("code", "REQUEST_REJECTED"), detail, status)
            return envelope.get("data") or {}
        raise RuntimeError("retry limit reached")

    @staticmethod
    def _body_for(notice: MatterNotice) -> str:
        copy = {
            "intake": f"Matter {notice.matter_id}: intake received. Reply to your legal team for questions.",
            "signed_document": f"Matter {notice.matter_id}: your signed document is ready in the client portal.",
            "deadline_follow_up": f"Matter {notice.matter_id}: your legal deadline follow-up is due soon.",
        }
        return copy[notice.kind]


def handle_notice(notice: MatterNotice, client: InfraiSmsClient) -> dict[str, Any]:
    decision = decide_notice(notice)
    if decision.status == "suppressed":
        return asdict(decision)
    data = client.batch_send(notice)
    return asdict(SendResult("sent", notice.matter_id, notice.kind, message_id=data.get("message_id")))


def main() -> None:
    raw = json.loads(input())
    notice = MatterNotice(**raw)
    result = handle_notice(notice, InfraiSmsClient())
    print(json.dumps(result))


if __name__ == "__main__":
    main()
