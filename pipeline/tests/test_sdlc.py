import json
import pathlib
import sys

import boto3
import pytest
from botocore.stub import ANY, Stubber

ROOT = pathlib.Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))
import sdlc

RISKY = (ROOT / "demo/risky.diff").read_text()
FILE = "app/src/lookup.py"


def finding(**change):
    return {"rule": "SEC-INJECTION", "file": FILE, "line": 8, "confidence": 95,
            "explanation": "x", "fix": "y", **change}


def test_high_confidence_blocking_rule_fails():
    assert sdlc.judge({"findings": [finding()]}, RISKY)[0] == "FAIL"


@pytest.mark.parametrize("change", [{"confidence": 79}, {"rule": "QUAL-TESTS"}])
def test_low_confidence_or_advisory_passes(change):
    assert sdlc.judge({"findings": [finding(**change)]}, RISKY)[0] == "PASS"


@pytest.mark.parametrize("result", [
    {}, {"findings": "none"}, {"findings": [finding(rule="MADE-UP")]}, {"findings": [finding(file="other.py")]},
    {"findings": [finding(confidence="high")]}, {"findings": [finding(line=None)]}])
def test_malformed_output_never_passes(result):
    with pytest.raises(sdlc.ReviewError):
        sdlc.judge(result, RISKY)


def test_secret_stops_before_the_model():
    assert sdlc.review(None, "+key = 'AKIA" + "A" * 16 + "'")[0] == "FAIL"


@pytest.mark.parametrize("diff", ["", "x" * 60001])
def test_unreviewable_diff_is_an_error(diff):
    with pytest.raises(sdlc.ReviewError):
        sdlc.review(None, diff)


def test_hunk_content_cannot_forge_a_file_header():
    diff = "--- a/a.py\n+++ b/a.py\n@@ -1,1 +1,2 @@\n x\n+++ b/evil.py\n"
    assert sdlc.changed_lines(diff) == {"a.py": {1, 2}}


def stubbed(monkeypatch, stop, content):
    monkeypatch.setenv("GUARDRAIL_ID", "abc123")
    monkeypatch.setenv("GUARDRAIL_VERSION", "1")
    client = boto3.client("bedrock-runtime", region_name="us-east-1", aws_access_key_id="x", aws_secret_access_key="x")
    stub = Stubber(client)  # checks the request against the real Converse API model
    stub.add_response("converse", {"stopReason": stop, "output": {"message": {"role": "assistant", "content": content}},
                                   "usage": {"inputTokens": 1, "outputTokens": 1, "totalTokens": 2}, "metrics": {"latencyMs": 1}},
                      {"modelId": ANY, "system": ANY, "messages": ANY, "inferenceConfig": ANY, "guardrailConfig": ANY, "toolConfig": ANY})
    stub.activate()
    return client


def test_review_end_to_end_with_stubbed_bedrock(monkeypatch):
    call = {"toolUse": {"toolUseId": "t", "name": "report_findings", "input": {"findings": [finding()]}}}
    assert sdlc.review(stubbed(monkeypatch, "tool_use", [call]), RISKY)[0] == "FAIL"


def test_guardrail_intervention_is_an_error(monkeypatch):
    with pytest.raises(sdlc.ReviewError):
        sdlc.review(stubbed(monkeypatch, "guardrail_intervened", [{"text": "Blocked"}]), RISKY)


def test_eval_files_exist():
    cases = json.loads((ROOT / "evals/cases.json").read_text())
    assert all((ROOT / c["diff"]).is_file() and c["expect"] in (None, *sdlc.POLICY["rules"]) for c in cases)


def test_thinking_block_before_text_is_skipped(monkeypatch):
    client = boto3.client("bedrock-runtime", region_name="us-east-1", aws_access_key_id="x", aws_secret_access_key="x")
    monkeypatch.delenv("GUARDRAIL_ID", raising=False)
    content = [{"reasoningContent": {"reasoningText": {"text": "", "signature": "s"}}}, {"text": "Hello"}]
    with Stubber(client) as stub:
        stub.add_response("converse", {"stopReason": "end_turn", "output": {"message": {"role": "assistant", "content": content}},
                                       "usage": {"inputTokens": 1, "outputTokens": 1, "totalTokens": 2}, "metrics": {"latencyMs": 1}})
        assert sdlc.converse(client, "s", "t") == "Hello"
