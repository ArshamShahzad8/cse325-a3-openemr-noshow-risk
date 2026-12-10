import json

import httpx

from scheduler.privacy_filter import sanitize_payload
from scheduler.risk_client import HttpRiskClient

SENSITIVE = {
    "fname": "Jane",
    "lname": "Doe",
    "phone_cell": "0300-1234567",
    "DOB": "1990-04-01",
    "pc_hometext": "patient said she may not come, call husband",
    "some_new_field": "unexpected free text",
}


def test_only_eid_is_sent_and_masking_is_logged_without_values(tmp_path):
    sent_bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent_bodies.append(json.loads(request.content))
        body = {"score": 0.3, "band_hint": "MEDIUM", "model_version": "mock-0.1", "latency_ms": 1}
        return httpx.Response(200, json=body)

    http = httpx.Client(base_url="http://risk.test", transport=httpx.MockTransport(handler))
    client = HttpRiskClient("http://risk.test", client=http, log_dir=str(tmp_path))

    result = client.score(7, request_id="req-1", context=SENSITIVE)

    assert result is not None and result.score == 0.3
    assert sent_bodies == [{"eid": 7}]  # nothing but the eid went over the wire

    log_text = (tmp_path / "scheduler.jsonl").read_text(encoding="utf-8")
    record = json.loads(log_text)
    assert record["event"] == "privacy_mask"
    assert record["masked_fields"] == sorted(SENSITIVE)  # field names only
    for value in SENSITIVE.values():
        assert value not in log_text  # never values

    # a non-integer eid (possible free text) is masked too and nothing is sent
    assert sanitize_payload({"eid": "Jane Doe"}).payload == {}
    assert client.score("Jane Doe", context={}) is None  # type: ignore[arg-type]
    assert len(sent_bodies) == 1
    assert "Jane Doe" not in (tmp_path / "scheduler.jsonl").read_text(encoding="utf-8")
