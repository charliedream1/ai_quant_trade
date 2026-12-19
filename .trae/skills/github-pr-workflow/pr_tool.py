#!/usr/bin/env python3
"""GitHub PR triage / safe-merge helper (stdlib only).

Implements the runbook in SKILL.md: list / wait / show / diff / merge /
delete-branch. Authentication is discovered from, in order:
  1. `gh auth token`
  2. GITHUB_TOKEN / GH_TOKEN environment variables
  3. github.com entry in /run/shared/git/credentials (sandbox fallback)

The token is never printed or logged. Read-only commands work without a
token (subject to GitHub's unauthenticated rate limit).

Examples:
  pr_tool.py list
  pr_tool.py wait 74
  pr_tool.py show 74
  pr_tool.py diff 74
  pr_tool.py merge 74            # dry-run preview
  pr_tool.py merge 74 --yes      # perform squash merge
  pr_tool.py delete-branch NAME  # refuses branches with unique commits
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import quote

API = "https://api.github.com"
CREDENTIALS_FILE = "/run/shared/git/credentials"


# --------------------------------------------------------------------------- #
# Repository / auth discovery
# --------------------------------------------------------------------------- #
def run_git(*args: str) -> str:
    return subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()


def detect_owner_repo() -> tuple[str, str]:
    """Parse owner/repo from `git remote get-url origin`."""
    url = run_git("remote", "get-url", "origin")
    if not url:
        sys.exit("error: cannot read origin remote; run inside the repository")
    # https://x-access-token:TOKEN@github.com/owner/repo.git
    # git@github.com:owner/repo.git
    m = re.search(r"github\.com[:/]([^/:]+)/([^/:]+?)(?:\.git)?/?$", url)
    if not m:
        sys.exit(f"error: cannot parse GitHub owner/repo from remote: {url}")
    return m.group(1), m.group(2)


def detect_token() -> str | None:
    # 1) gh CLI
    try:
        out = subprocess.run(
            ["gh", "auth", "token"],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    # 2) environment
    for var in ("GITHUB_TOKEN", "GH_TOKEN"):
        if os.environ.get(var):
            return os.environ[var].strip()

    # 3) sandbox git credentials file (read silently, never echoed)
    try:
        with open(CREDENTIALS_FILE, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if "github.com" not in line or "@" not in line:
                    continue
                creds = line.split("://", 1)[-1].split("@", 1)[0]
                if ":" in creds:
                    secret = creds.split(":", 1)[1]
                    if secret:
                        return secret
    except OSError:
        pass

    return None


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #
def make_opener(token: str | None) -> urllib.request.OpenerDirector:
    # ProxyHandler() without args honours HTTP(S)_PROXY env vars.
    handlers = [urllib.request.ProxyHandler()]
    opener = urllib.request.build_opener(*handlers)
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "pr-workflow-skill/1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    opener.addheaders = list(headers.items())
    return opener


def api_request(
    opener: urllib.request.OpenerDirector,
    method: str,
    path: str,
    body: dict | None = None,
    raw_accept: str | None = None,
):
    url = path if path.startswith("http") else f"{API}{path}"
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if raw_accept:
        headers["Accept"] = raw_accept
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with opener.open(req, timeout=30) as resp:
            payload = resp.read()
            ctype = resp.headers.get("Content-Type", "")
            if "application/json" in ctype:
                return resp.status, json.loads(payload.decode("utf-8"))
            return resp.status, payload.decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        try:
            msg = json.loads(detail).get("message", detail)
        except json.JSONDecodeError:
            msg = detail
        return exc.code, {"_error": msg}


def repo_path(owner: str, repo: str, suffix: str = "") -> str:
    return f"/repos/{owner}/{repo}{suffix}"


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #
def cmd_list(opener, owner, repo, args) -> int:
    status, prs = api_request(
        opener, "GET", repo_path(owner, repo, "/pulls?state=open&per_page=100")
    )
    if status != 200:
        print(f"error: {prs.get('_error', status)}", file=sys.stderr)
        return 1
    if not prs:
        print("No open PRs.")
        return 0
    print(f"{'PR':>4}  {'author':<16} {'mergeable':<9} {'state':<12} title")
    for p in prs:
        print(
            f"#{p['number']:<3} {p['user']['login']:<16} "
            f"{str(p.get('mergeable')):<9} {str(p.get('mergeable_state')):<12} "
            f"{p['title']}  [{p['head']['ref']}]"
        )
    print(f"\n{len(prs)} open PR(s). `mergeable=null` -> run `wait <n>` then `show <n>`.")
    return 0


def fetch_pr(opener, owner, repo, number: int):
    return api_request(opener, "GET", repo_path(owner, repo, f"/pulls/{number}"))


def cmd_wait(opener, owner, repo, args) -> int:
    deadline = time.time() + args.timeout
    while True:
        status, pr = fetch_pr(opener, owner, repo, args.number)
        if status != 200:
            print(f"error: {pr.get('_error', status)}", file=sys.stderr)
            return 1
        if pr.get("mergeable") is not None:
            print(
                f"PR #{args.number}: mergeable={pr['mergeable']} "
                f"mergeable_state={pr.get('mergeable_state')}"
            )
            return 0
        if time.time() >= deadline:
            print(f"timeout: GitHub still computing mergeability for PR #{args.number}")
            return 2
        time.sleep(2)


def cmd_show(opener, owner, repo, args) -> int:
    status, pr = fetch_pr(opener, owner, repo, args.number)
    if status != 200:
        print(f"error: {pr.get('_error', status)}", file=sys.stderr)
        return 1
    keys = (
        "number", "title", "state", "draft", "mergeable", "mergeable_state",
        "commits", "changed_files", "additions", "deletions", "created_at",
        "updated_at", "merge_commit_sha",
    )
    for k in keys:
        print(f"{k:>16}: {pr.get(k)}")
    print(f"{'author':>16}: {pr['user']['login']} (fork={pr['head']['repo'].get('fork')})")
    print(f"{'branch':>16}: {pr['base']['ref']} <- {pr['head']['ref']}")
    print("\nFiles:")
    fstatus, files = api_request(
        opener, "GET",
        repo_path(owner, repo, f"/pulls/{args.number}/files?per_page=100"),
    )
    if fstatus == 200:
        for f in files:
            print(
                f"  {f['status']:<9} +{f['additions']}/-{f['deletions']}  {f['filename']}"
            )
    body = (pr.get("body") or "").strip()
    if body:
        print("\nDescription:\n" + body[:2000])
    return 0


def cmd_diff(opener, owner, repo, args) -> int:
    status, diff = api_request(
        opener,
        "GET",
        repo_path(owner, repo, f"/pulls/{args.number}"),
        raw_accept="application/vnd.github.v3.diff",
    )
    if status != 200:
        print(f"error: {diff.get('_error', status) if isinstance(diff, dict) else status}",
              file=sys.stderr)
        return 1
    print(diff)
    return 0


def cmd_merge(opener, owner, repo, args) -> int:
    status, pr = fetch_pr(opener, owner, repo, args.number)
    if status != 200:
        print(f"error: {pr.get('_error', status)}", file=sys.stderr)
        return 1
    if pr.get("state") != "open":
        print(f"PR #{args.number} is {pr.get('state')}, nothing to merge.")
        return 0
    if pr.get("mergeable") is False:
        print(
            f"Refusing: PR #{args.number} is not mergeable "
            f"(state={pr.get('mergeable_state')}). Resolve conflicts first.",
            file=sys.stderr,
        )
        return 2

    print(f"PR #{args.number}: {pr['title']}")
    print(f"  {pr['head']['ref']} -> {pr['base']['ref']} "
          f"({pr.get('mergeable_state')})")
    if not args.yes:
        print("\nDRY RUN. Re-run with --yes to perform the squash merge.")
        return 0

    status, resp = api_request(
        opener,
        "PUT",
        repo_path(owner, repo, f"/pulls/{args.number}/merge"),
        body={"merge_method": args.method},
    )
    if status == 200 and resp.get("merged"):
        print(f"OK merged PR #{args.number}: {resp.get('sha', '')[:7]}")
        print(resp.get("message", ""))
        return 0
    print(f"error: merge failed ({status}): {resp.get('_error', resp)}", file=sys.stderr)
    return 1


def branch_pr_state(opener, owner, repo, branch: str) -> list[dict]:
    """PRs (any state) whose head is owner:<branch>; empty list on failure."""
    head = quote(f"{owner}:{branch}", safe="")
    status, prs = api_request(
        opener,
        "GET",
        repo_path(owner, repo, f"/pulls?state=all&per_page=20&head={head}"),
    )
    return prs if status == 200 and isinstance(prs, list) else []


def cmd_delete_branch(opener, owner, repo, args) -> int:
    branch_enc = quote(args.branch, safe="")
    status, cmp_ = api_request(
        opener,
        "GET",
        repo_path(owner, repo, f"/compare/master...{branch_enc}"),
    )
    if status != 200:
        print(f"error: {cmp_.get('_error', status)}", file=sys.stderr)
        return 1
    ahead = cmp_.get("ahead_by", 0)
    behind = cmp_.get("behind_by", 0)
    print(f"branch {args.branch}: ahead_by={ahead} behind_by={behind}")

    # Squash/rebase merges create new SHAs on master, so ahead_by can be >0
    # even though the PR was merged. The associated PR state is authoritative.
    prs = branch_pr_state(opener, owner, repo, args.branch)
    merged_prs = [p for p in prs if p.get("merged_at")]
    open_prs = [p for p in prs if p.get("state") == "open"]
    if merged_prs:
        nums = ", ".join(f"#{p['number']}" for p in merged_prs)
        print(f"associated PR(s) already merged: {nums} (squash/rebase SHAs differ)")
    if open_prs:
        nums = ", ".join(f"#{p['number']}" for p in open_prs)
        print(f"Refusing: branch still has open PR(s): {nums}. Merge or close first.",
              file=sys.stderr)
        return 2
    if not merged_prs and ahead > 0 and not args.force_unmerged:
        print(
            "Refusing: branch has no merged PR and contains unique commits. "
            "Verify they are abandoned, then re-run with --force-unmerged.",
            file=sys.stderr,
        )
        return 2
    if not args.yes:
        print("DRY RUN. Re-run with --yes to delete the ref.")
        return 0
    status, _ = api_request(
        opener, "DELETE", repo_path(owner, repo, f"/git/refs/heads/{branch_enc}")
    )
    if status == 204:
        print(f"OK deleted branch {args.branch}")
        return 0
    print(f"error: delete failed ({status})", file=sys.stderr)
    return 1


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="list open PRs")

    w = sub.add_parser("wait", help="poll until GitHub computes mergeability")
    w.add_argument("number", type=int)
    w.add_argument("--timeout", type=int, default=30)

    s = sub.add_parser("show", help="show PR metadata and changed files")
    s.add_argument("number", type=int)

    d = sub.add_parser("diff", help="print the unified diff of a PR")
    d.add_argument("number", type=int)

    m = sub.add_parser("merge", help="merge a PR (dry-run unless --yes)")
    m.add_argument("number", type=int)
    m.add_argument("--method", default="squash",
                   choices=["squash", "merge", "rebase"])
    m.add_argument("--yes", action="store_true", help="actually call the merge API")

    b = sub.add_parser("delete-branch", help="delete a same-repo branch after safety check")
    b.add_argument("branch")
    b.add_argument("--yes", action="store_true")
    b.add_argument("--force-unmerged", action="store_true",
                   help="allow deletion even when ahead_by > 0 (dangerous)")
    return p


def main() -> int:
    args = build_parser().parse_args()
    owner, repo = detect_owner_repo()
    token = detect_token()
    opener = make_opener(token)
    if not token and args.cmd in ("merge", "delete-branch") and getattr(args, "yes", False):
        print("error: no GitHub token found; write operations require auth",
              file=sys.stderr)
        return 3
    handlers = {
        "list": cmd_list,
        "wait": cmd_wait,
        "show": cmd_show,
        "diff": cmd_diff,
        "merge": cmd_merge,
        "delete-branch": cmd_delete_branch,
    }
    return handlers[args.cmd](opener, owner, repo, args)


if __name__ == "__main__":
    raise SystemExit(main())
