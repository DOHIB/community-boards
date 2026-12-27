#!/usr/bin/env python3
"""Required status publisher. Runs from default-branch code and reads PR data as Git blobs."""
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTEXT = "community-board/trusted-validation"
SHA = re.compile(r"[0-9a-f]{40}\Z")


def api(path, value=None):
    request = urllib.request.Request(
        os.environ["GITHUB_API_URL"] + path,
        data=json.dumps(value).encode("utf-8") if value is not None else None,
        headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"],
                 "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28",
                 "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def publish(repo, sha, state, description):
    api(f"/repos/{repo}/statuses/{sha}", {
        "state": state, "context": CONTEXT, "description": description,
        "target_url": f'{os.environ["GITHUB_SERVER_URL"]}/{repo}/actions/runs/{os.environ["GITHUB_RUN_ID"]}',
    })


def run():
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as stream:
        event = json.load(stream)
    repo = os.environ["GITHUB_REPOSITORY"]
    workflow = event["workflow_run"]
    if workflow["event"] != "pull_request" or not workflow.get("head_repository"):
        return 0
    branch = urllib.parse.urlencode({
        "state": "open", "base": "main", "per_page": 100,
        "head": workflow["head_repository"]["owner"]["login"] + ":" + workflow["head_branch"],
    })
    candidates = api(f"/repos/{repo}/pulls?{branch}")
    matched = False
    failed = False
    for pr in candidates:
        sha = pr["head"]["sha"]
        if (not SHA.fullmatch(sha) or workflow["head_sha"] not in (sha, pr["merge_commit_sha"])
                or pr["base"]["repo"]["full_name"].lower() != repo.lower()):
            continue
        matched = True
        number = int(pr["number"])
        publish(repo, sha, "pending", "Validating data with the trusted default-branch policy")
        ok = False
        try:
            subprocess.run(["git", "fetch", "--no-tags", "origin", f"refs/pull/{number}/head"],
                           cwd=ROOT, check=True, timeout=50)
            tip = subprocess.check_output(["git", "rev-parse", "FETCH_HEAD"], cwd=ROOT, timeout=10)
            if tip.decode("ascii").strip() != sha:
                raise RuntimeError("PR head changed during validation")
            child_env = {key: value for key, value in os.environ.items()
                         if key not in {"GH_TOKEN", "GITHUB_TOKEN"}}
            check = subprocess.run([sys.executable, "scripts/validate.py", "--git-base", "HEAD",
                                    "--git-head", sha], cwd=ROOT, env=child_env, timeout=120)
            ok = check.returncode == 0
        except (subprocess.SubprocessError, RuntimeError, ValueError) as exc:
            print(exc, file=sys.stderr)
        finally:
            publish(repo, sha, "success" if ok else "failure",
                    "Community board data valid" if ok else "Invalid submission; see field diagnostics")
        failed |= not ok
    if not matched:
        print("No live PR at the triggering SHA; no status published.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(run())
