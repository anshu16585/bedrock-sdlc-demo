# Bedrock SDLC demo (AWS version)

Code lives on GitHub. Checks and releases run in AWS. Amazon Bedrock helps at four stages; ordinary code and a person make the decisions.

| Stage | Runs in | What Bedrock does | Who decides |
|---|---|---|---|
| Plan | CloudShell command | Drafts a user story, acceptance criteria and open questions | You |
| Review | CodeBuild, on each pull request | Reports findings with rule, line and confidence | `judge()` in `pipeline/sdlc.py`, using `pipeline/policy.json` |
| Test | CodeBuild, on each pull request | Suggests missing test cases (the real tests run separately) | You |
| Release | CodePipeline, on each merge to `main` | Drafts release notes | A person approves the deployment |

The release pipeline is Source > Build > Approve > Deploy > Smoke test. It deploys one small Lambda function with no public URL.

## Set it up

You need Claude Haiku 4.5 working in your AWS account, Git, and a public GitHub repository. The default region is us-east-2.

1. In CloudShell, in this folder: `pip3 install --user boto3`, then `python3 pipeline/sdlc.py ping` and `python3 pipeline/run_evals.py`.
2. Push this folder to the `main` branch of your repository.
3. In CloudShell: `python3 setup_aws.py --repo OWNER/NAME`. It creates a GitHub connection and tells you how to approve it.
4. Run the same command again. It creates the pipeline, which starts by itself.
5. In CodePipeline, approve the Approve stage and check that the smoke test passes.

## Run the demo

Create a branch, run `git apply demo/risky.diff`, push it and open a pull request. `unit-tests` should pass and `ai-review` should fail on SQL injection. Findings are in the build log, behind the check's Details link. Replace the file with `demo/safe.diff` and push again.

Planning: `python3 pipeline/sdlc.py plan --input demo/feature.txt`

## Security design

- No AWS keys are stored in GitHub. AWS connects to GitHub through an app you install on one repository.
- Each job has its own role. The job that runs pull request code cannot use Bedrock or deploy. The review job can call one model through one guardrail. Only CloudFormation can change the app, after a person approves.
- Build steps live in the AWS template, and the review takes its script and policy from `main`, so a pull request cannot rewrite its own review.
- Only pull request activity from your own GitHub account, matched by its exact numeric ID, starts a build. The repository is public, so this matters.
- Any failure, malformed answer or oversized diff fails the check.
- Guardrails do not check tool-call arguments, and the findings arrive that way, so `judge()` validates them in code.

**Known limits.** The build roles can read a GitHub token for the connected repository, which is why builds are limited to you. A team would isolate that further. A model can miss bugs; this adds to tests and human review. Until you add a branch ruleset, a failed check warns but does not stop a merge.

## If something fails

| Symptom | Fix |
|---|---|
| `Cannot have more than 0 builds in queue` | A limit on some new AWS accounts. Ask AWS Support to raise the CodeBuild concurrent build limit |
| The setup script lists failed resources | Run it with `--delete`, fix the cause, run it again |
| No checks appear on the pull request | Check that the AWS app is installed on this repository and that you opened the pull request yourself |
| The guardrail blocked the review | The text looked like a prompt attack. Read it; if harmless, lower `InputStrength` in `infra/pipeline.yaml` and rerun setup |

## Remove everything

`python3 setup_aws.py --repo OWNER/NAME --delete`, then delete the GitHub repository and uninstall the AWS app in GitHub settings.
