#!/usr/bin/env python3
"""
fetch_commits_by_topic.py

Fetch commits from repositories that have a given topic (e.g. u24ca289073)
for the past week (or custom --days) using the GitHub GraphQL API.

Outputs newline-delimited JSON (.jsonl). Each line is one JSON object with fields:
- repo, commit_oid, branch, message_headline, message_full, committed_date, authored_date,
  author_name, author_email, author_login, committer_name, committer_email, committer_login,
  parent_oids (array), is_merge (bool), additions, deletions, changed_files_count,
  associated_pr_numbers (array), signature_verified (bool|null), signed_by_github (bool|null),
  stats_json (object), commit_url, fetched_at

Usage:
  export GITHUB_TOKEN="ghp_xxx..."
  python fetch_commits_by_topic.py --topic u24ca289073 --days 7 --output commits.jsonl

If --output is omitted, writes to stdout. Token may be provided with --token or GITHUB_TOKEN env var.

"""
from __future__ import annotations
import os
import sys
import requests
import datetime
import time
import json
from typing import Optional, List, Dict, Any, IO

GITHUB_API = "https://api.github.com/graphql"
REPOS_PAGE_SIZE = 50
COMMITS_PAGE_SIZE = 100

GRAPHQL_SEARCH_REPOS = """
query SearchReposByTopic($query: String!, $first: Int!, $after: String) {
  search(query: $query, type: REPOSITORY, first: $first, after: $after) {
    repositoryCount
    pageInfo { endCursor hasNextPage }
    nodes {
      ... on Repository {
        nameWithOwner
        url
        defaultBranchRef {
          name
        }
      }
    }
  }
}
"""

GRAPHQL_COMMITS_FROM_DEFAULT_BRANCH = """
query GetCommitsFromDefaultBranch(
  $owner: String!, $name: String!, $since: GitTimestamp!, $first: Int!, $after: String
) {
  repository(owner: $owner, name: $name) {
    nameWithOwner
    url
    defaultBranchRef {
      name
      target {
        ... on Commit {
          history(first: $first, since: $since, after: $after) {
            totalCount
            pageInfo { endCursor hasNextPage }
            nodes {
              oid
              message
              messageHeadline
              committedDate
              authoredDate
              url
              additions
              deletions
              changedFiles
              parents(first: 10) {
                nodes { oid }
                totalCount
              }
              author {
                name
                email
                user { login url }
              }
              committer {
                name
                email
                user { login url }
              }
              associatedPullRequests(first: 5) {
                nodes { number }
              }
              signature {
                isValid
                wasSignedByGitHub
              }
            }
          }
        }
      }
    }
  }
}
"""

def graphql_request(query: str, variables: dict, token: str, max_retries: int = 3, backoff: float = 1.0) -> dict:
    headers = {"Authorization": f"bearer {token}"}
    for attempt in range(max_retries):
        resp = requests.post(GITHUB_API, json={"query": query, "variables": variables}, headers=headers, timeout=30)
        if resp.status_code == 200:
            payload = resp.json()
            if "errors" in payload:
                raise RuntimeError(f"GraphQL errors: {payload['errors']}")
            return payload["data"]
        elif resp.status_code in (502, 503, 504):
            time.sleep(backoff * (2 ** attempt))
            continue
        else:
            try:
                msg = resp.json()
            except Exception:
                msg = resp.text
            raise RuntimeError(f"Query failed (HTTP {resp.status_code}): {msg}")
    raise RuntimeError("Max retries exceeded for GraphQL request")

def iso8601_utc_minus_days(days: int) -> str:
    dt = datetime.datetime.utcnow() - datetime.timedelta(days=days)
    start_of_day = datetime.datetime(dt.year, dt.month, dt.day, 0, 0, 0)
    return start_of_day.replace(tzinfo=datetime.timezone.utc).isoformat()

def parse_name_owner(name_with_owner: str) -> (Optional[str], Optional[str]):
    if "/" not in name_with_owner:
        return None, None
    owner, name = name_with_owner.split("/", 1)
    return owner, name

def fetch_repositories_with_topic(topic_query: str, token: str, repos_page_size: int = REPOS_PAGE_SIZE):
    after = None
    while True:
        variables = {"query": topic_query, "first": repos_page_size, "after": after}
        data = graphql_request(GRAPHQL_SEARCH_REPOS, variables, token)
        search = data.get("search")
        if not search:
            return
        nodes = search.get("nodes", [])
        for repo in nodes:
            yield repo
        page_info = search.get("pageInfo", {})
        if page_info.get("hasNextPage"):
            after = page_info.get("endCursor")
        else:
            break

def fetch_commits_for_repo(owner: str, name: str, since_iso: str, token: str, commits_page_size: int = COMMITS_PAGE_SIZE):
    after = None
    while True:
        variables = {
            "owner": owner,
            "name": name,
            "since": since_iso,
            "first": commits_page_size,
            "after": after,
        }
        data = graphql_request(GRAPHQL_COMMITS_FROM_DEFAULT_BRANCH, variables, token)
        repo = data.get("repository")
        if not repo:
            return
        defaultBranchRef = repo.get("defaultBranchRef")
        if not defaultBranchRef:
            return
        target = defaultBranchRef.get("target")
        if not target:
            return
        history = target.get("history")
        if not history:
            return
        nodes = history.get("nodes", [])
        for c in nodes:
            yield repo.get("nameWithOwner"), defaultBranchRef.get("name"), c
        page_info = history.get("pageInfo", {})
        if page_info.get("hasNextPage"):
            after = page_info.get("endCursor")
        else:
            break

def safe_get(d: dict, *keys, default=None):
    cur = d
    for k in keys:
        if cur is None:
            return default
        cur = cur.get(k)
    return cur if cur is not None else default

def stream_jsonl_write(fp: IO[str], obj: dict):
    fp.write(json.dumps(obj, ensure_ascii=False))
    fp.write("\n")
    fp.flush()

def fetch_commits(topic: str, days: int, output: str, token: str, repos_page_size: int, commits_page_size: int):
    token = token or os.getenv("GITHUB_TOKEN")
    if not token:
        print("ERROR: GitHub token not provided. Set GITHUB_TOKEN or pass --token.", file=sys.stderr)
        sys.exit(1)

    since_iso = iso8601_utc_minus_days(days)
    topic_query = f"topic:{topic} sort:updated-desc"

    out_fp = open(output, "w", encoding="utf-8") if output else sys.stdout
    fetched_at = datetime.datetime.utcnow().replace(tzinfo=datetime.timezone.utc).isoformat()

    print(f"Searching repositories for topic '{topic}' and commits since {since_iso}...", file=sys.stderr)
    repo_count = 0
    commit_count = 0
    try:
        for repo in fetch_repositories_with_topic(topic_query, token, repos_page_size=repos_page_size):
            repo_count += 1
            name_with_owner = repo.get("nameWithOwner")
            if not name_with_owner:
                continue
            owner, name = parse_name_owner(name_with_owner)
            if not owner:
                continue
            default_ref = repo.get("defaultBranchRef")
            if not default_ref:
                continue
            branch_name = default_ref.get("name")
            if not branch_name:
                continue
            for repo_name_with_owner, branch, commit in fetch_commits_for_repo(owner, name, since_iso, token, commits_page_size=commits_page_size):
                commit_count += 1
                author = commit.get("author") or {}
                committer = commit.get("committer") or {}
                parents = safe_get(commit, "parents", "nodes", default=[])
                parent_oids = [p.get("oid") for p in parents] if parents else []
                is_merge = (safe_get(commit, "parents", "totalCount", default=0) > 1)
                associated_pr_nodes = safe_get(commit, "associatedPullRequests", "nodes", default=[])
                associated_pr_numbers = [p.get("number") for p in associated_pr_nodes] if associated_pr_nodes else []
                signature = commit.get("signature")
                signature_verified = None
                signed_by_github = None
                if signature:
                    signature_verified = signature.get("isValid")
                    signed_by_github = signature.get("wasSignedByGitHub")
                out_obj = {
                    "repo": repo_name_with_owner,
                    "commit_oid": commit.get("oid"),
                    "branch": branch,
                    "message_headline": commit.get("messageHeadline") or "",
                    "message_full": commit.get("message") or "",
                    "committed_date": commit.get("committedDate") or "",
                    "authored_date": commit.get("authoredDate") or "",
                    "author_name": safe_get(author, "name", default="") or "",
                    "author_email": safe_get(author, "email", default="") or "",
                    "author_login": safe_get(author, "user", "login", default="") or "",
                    "committer_name": safe_get(committer, "name", default="") or "",
                    "committer_email": safe_get(committer, "email", default="") or "",
                    "committer_login": safe_get(committer, "user", "login", default="") or "",
                    "parent_oids": parent_oids,
                    "is_merge": is_merge,
                    "additions": commit.get("additions"),
                    "deletions": commit.get("deletions"),
                    "changed_files_count": commit.get("changedFiles"),
                    "associated_pr_numbers": associated_pr_numbers,
                    "signature_verified": signature_verified,
                    "signed_by_github": signed_by_github,
                    "stats_json": {
                        "additions": commit.get("additions"),
                        "deletions": commit.get("deletions"),
                        "changedFiles": commit.get("changedFiles"),
                    },
                    "commit_url": commit.get("url") or "",
                    "fetched_at": fetched_at,
                }
                stream_jsonl_write(out_fp, out_obj)
            # gentle delay
            time.sleep(0.1)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
    finally:
        if output:
            out_fp.close()

    print(f"Found {commit_count} commits across {repo_count} repositories.", file=sys.stderr)
