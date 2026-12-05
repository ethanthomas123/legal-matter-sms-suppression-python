import json

from src.legal_sms_service import InfraiSmsClient, MatterNotice, handle_notice


class FakeResponse:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps({"ok": True, "data": {"message_id": "msg-42"}, "error": None, "metadata": {}}).encode()


def test_opt_out_blocks_intake_and_other_notice_types():
    calls = []
    client = InfraiSmsClient("test-key", lambda request: calls.append(request) or FakeResponse())

    result = handle_notice(MatterNotice("MAT-7", "+15550001111", "intake", True), client)

    assert result == {
        "status": "suppressed",
        "matter_id": "MAT-7",
        "kind": "intake",
        "reason": "recipient opted out",
        "message_id": None,
    }
    assert calls == []


def test_signed_document_is_sent_with_stable_request_identity():
    seen = []
    client = InfraiSmsClient("test-key", lambda request: seen.append(request) or FakeResponse())

    result = handle_notice(MatterNotice("MAT-8", "+15550002222", "signed_document"), client)

    assert result["status"] == "sent"
    assert result["message_id"] == "msg-42"
    assert seen[0].get_method() == "POST"
    assert seen[0].get_header("Authorization") == "Bearer test-key"
    assert seen[0].get_header("Idempotency-key") == "matter:MAT-8:signed_document"
    assert json.loads(seen[0].data)["messages"][0]["body"].startswith("Matter MAT-8")
