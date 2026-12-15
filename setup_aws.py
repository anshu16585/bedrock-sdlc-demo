"""Create (or delete) the AWS side of the demo. Run it twice: once to make the GitHub connection, again after you approve it.

  python3 setup_aws.py --repo OWNER/NAME
  python3 setup_aws.py --repo OWNER/NAME --delete
"""
import argparse
import json
import pathlib
import subprocess
import sys
import urllib.error
import urllib.request

import boto3
from botocore.exceptions import ClientError, WaiterError

STACK, APP_STACK, CONNECTION = "bedrock-sdlc-demo-pipeline", "bedrock-sdlc-demo-app", "bedrock-sdlc-demo"
MODEL = "us.anthropic.claude-haiku-4-5-20251001-v1:0"
BROKEN = ("ROLLBACK_COMPLETE", "ROLLBACK_FAILED", "CREATE_FAILED", "DELETE_FAILED")


def find_stack(cfn, name):
    try:
        return cfn.describe_stacks(StackName=name)["Stacks"][0]
    except ClientError as err:
        if "does not exist" in str(err):
            return None
        raise


def find_connection(client):
    token = {}
    while True:
        page = client.list_connections(ProviderTypeFilter="GitHub", **token)
        for item in page.get("Connections", []):
            if item["ConnectionName"] == CONNECTION:
                return item
        if not page.get("NextToken"):
            return None
        token = {"NextToken": page["NextToken"]}


def main_branch_exists(repo):
    result = subprocess.run(["git", "ls-remote", "--heads", f"https://github.com/{repo}.git", "main"],
                            capture_output=True, text=True, env={"GIT_TERMINAL_PROMPT": "0", "PATH": "/usr/local/bin:/usr/bin:/bin"})
    return result.returncode == 0 and "refs/heads/main" in result.stdout


def github_id(owner):
    try:
        with urllib.request.urlopen(f"https://api.github.com/users/{owner}", timeout=20) as reply:
            return str(json.load(reply)["id"])
    except (urllib.error.URLError, KeyError):
        sys.exit(f"GitHub did not answer. Open https://api.github.com/users/{owner} in your browser, "
                 "copy the number after \"id\", and run this again with --owner-id THAT_NUMBER")


def explain_failure(cfn):
    print("\nThe stack failed. First errors:")
    events = cfn.describe_stack_events(StackName=STACK)["StackEvents"]
    failed = [e for e in events if e["ResourceStatus"].endswith("FAILED") and "cancelled" not in e.get("ResourceStatusReason", "")]
    for event in failed[::-1][:5]:
        print(f"- {event['LogicalResourceId']}: {event.get('ResourceStatusReason')}")
    sys.exit("\nRun this command with --delete added, fix the cause, then run it again.")


def create(session, args):
    if not main_branch_exists(args.repo):
        sys.exit(f"No main branch found at https://github.com/{args.repo}. Push the project first, and check the name and that it is public.")
    client = session.client("codeconnections")
    connection = find_connection(client)
    if not connection:
        client.create_connection(ProviderType="GitHub", ConnectionName=CONNECTION)
        connection = find_connection(client)
    if connection["ConnectionStatus"] != "AVAILABLE":
        sys.exit("\nOne thing to approve in your browser:\n"
                 f"  1. Open https://{session.region_name}.console.aws.amazon.com/codesuite/settings/connections?region={session.region_name}\n"
                 f"  2. Click {CONNECTION}, then Update pending connection\n"
                 f"  3. Install the AWS app for the repository {args.repo}, then Connect\n"
                 "Then run this command again.")
    values = {"Repo": args.repo, "OwnerId": args.owner_id or github_id(args.repo.split("/")[0]),
              "ConnectionId": connection["ConnectionArn"].split("/")[-1],
              "ProfileId": args.model, "BaseModelId": args.model.split(".", 1)[1]}
    cfn = session.client("cloudformation")
    existing = find_stack(cfn, STACK)
    if existing and existing["StackStatus"] in BROKEN:
        sys.exit("An earlier attempt failed. Run this command with --delete added, then run it again.")
    call = {"StackName": STACK, "Capabilities": ["CAPABILITY_IAM"],
            "TemplateBody": (pathlib.Path(__file__).parent / "infra/pipeline.yaml").read_text(),
            "Parameters": [{"ParameterKey": k, "ParameterValue": v} for k, v in values.items()]}
    print("Creating the pipeline, usually a few minutes..." if not existing else "Updating the pipeline...")
    try:
        if existing:
            cfn.update_stack(**call)
            cfn.get_waiter("stack_update_complete").wait(StackName=STACK)
        else:
            cfn.create_stack(**call)
            cfn.get_waiter("stack_create_complete").wait(StackName=STACK)
    except WaiterError:
        explain_failure(cfn)
    except ClientError as err:
        if "No updates" not in str(err):
            raise
    print("\nReady. Open your pipeline:\n"
          f"https://{session.region_name}.console.aws.amazon.com/codesuite/codepipeline/pipelines/bedrock-sdlc-demo/view?region={session.region_name}")


def delete(session):
    cfn = session.client("cloudformation")
    if input("Delete the demo pipeline, app, stored artifacts and GitHub connection? Type yes: ") != "yes":
        sys.exit("Cancelled.")
    if find_stack(cfn, APP_STACK):  # first, while the role that manages it still exists
        cfn.delete_stack(StackName=APP_STACK)
        cfn.get_waiter("stack_delete_complete").wait(StackName=APP_STACK)
    stack = find_stack(cfn, STACK)
    if stack:
        bucket = next((o["OutputValue"] for o in stack.get("Outputs", []) if o["OutputKey"] == "Bucket"), None)
        if bucket:
            session.resource("s3").Bucket(bucket).objects.all().delete()
        cfn.delete_stack(StackName=STACK)
        cfn.get_waiter("stack_delete_complete").wait(StackName=STACK)
    if stack and stack["StackStatus"] in BROKEN:
        print("Deleted the failed attempt. The GitHub connection is kept so you can try again.")
        return
    client = session.client("codeconnections")
    connection = find_connection(client)
    if connection:
        client.delete_connection(ConnectionArn=connection["ConnectionArn"])
    print("Deleted. CloudWatch log groups stay.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True, help="OWNER/NAME of a public GitHub repository")
    parser.add_argument("--region", default="us-east-2")
    parser.add_argument("--model", default=MODEL, help="Bedrock inference profile ID")
    parser.add_argument("--owner-id", help="numeric GitHub ID of the person whose pull requests may start builds")
    parser.add_argument("--delete", action="store_true")
    options = parser.parse_args()
    aws = boto3.Session(region_name=options.region)
    print("Region:", options.region)
    delete(aws) if options.delete else create(aws, options)
