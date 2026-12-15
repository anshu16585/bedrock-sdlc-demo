import pathlib
import sys
import types
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parents[2]))
import setup_aws

ARGS = types.SimpleNamespace(repo="me/demo", model=setup_aws.MODEL, owner_id="42")


def session(status, stack=None):
    connections, cfn = MagicMock(), MagicMock()
    found = {"ConnectionName": setup_aws.CONNECTION, "ConnectionStatus": status, "ConnectionArn": "arn:aws:codeconnections:us-east-2:1:connection/abc"}
    connections.list_connections.side_effect = [{"Connections": []}, {"Connections": [found]}] if status == "PENDING" else [{"Connections": [found]}]
    result = MagicMock(region_name="us-east-2")
    result.client.side_effect = lambda name: {"codeconnections": connections, "cloudformation": cfn}[name]
    return result, connections, cfn


@pytest.fixture(autouse=True)
def pushed(monkeypatch):
    monkeypatch.setattr(setup_aws, "main_branch_exists", lambda repo: True)


def test_first_run_makes_connection_and_stops(monkeypatch):
    aws, connections, cfn = session("PENDING")
    with pytest.raises(SystemExit, match="Update pending connection"):
        setup_aws.create(aws, ARGS)
    connections.create_connection.assert_called_once()
    cfn.create_stack.assert_not_called()


def test_second_run_creates_stack(monkeypatch):
    monkeypatch.setattr(setup_aws, "find_stack", lambda cfn, name: None)
    aws, _, cfn = session("AVAILABLE")
    setup_aws.create(aws, ARGS)
    sent = {p["ParameterKey"]: p["ParameterValue"] for p in cfn.create_stack.call_args.kwargs["Parameters"]}
    assert sent == {"Repo": "me/demo", "OwnerId": "42", "ConnectionId": "abc", "ProfileId": setup_aws.MODEL,
                    "BaseModelId": "anthropic.claude-haiku-4-5-20251001-v1:0"}


def test_unpushed_repository_is_refused(monkeypatch):
    monkeypatch.setattr(setup_aws, "main_branch_exists", lambda repo: False)
    with pytest.raises(SystemExit, match="Push the project first"):
        setup_aws.create(MagicMock(), ARGS)
