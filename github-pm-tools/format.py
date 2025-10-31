#!/usr/bin/env python3
"""
convert_jsonl_to_md.py

Read newline-delimited JSON (JSON Lines) produced by fetch_commits_by_topic.py
and produce a Markdown file (commit_history.md) formatted like:

## owner/repo
- Commit headline (Author: Name, Date: 2025-10-31T12:34:56Z) [commit link]
- Another commit headline (Author: Name, Date: 2025-10-30T09:00:00Z) [commit link]

Behavior / options:
- Input: path to .jsonl file (or stdin if omitted)
- Output: path to markdown file (defaults to commit_history.md)
- Optionally include the full commit message under each bullet (indented code block) with --full-message
- Commits are grouped by repo (repo field) and sorted by committed_date descending within each repo.
- Tolerant to missing fields; uses fallbacks when needed.

Usage:
  export INPUT="commits.jsonl"
  python convert_jsonl_to_md.py --input "$INPUT" --output commit_history.md
  # or read from stdin:
  cat commits.jsonl | python convert_jsonl_to_md.py --output commit_history.md

"""
from __future__ import annotations
import sys
import json
from collections import defaultdict
from datetime import datetime
from typing import Dict, List, Any, Optional, IO


def read_jsonl(fp: IO[str]):
    for line in fp:
        line = line.strip()
        if not line:
            continue
        try:
            yield json.loads(line)
        except json.JSONDecodeError:
            # Skip malformed lines but warn
            print("Warning: skipping malformed JSON line", file=sys.stderr)
            continue


def iso_sort_key(item: Dict[str, Any]) -> float:
    # Return timestamp for sorting (newest first). If missing, return 0.
    t = item.get("committed_date") or item.get("authored_date") or item.get("fetched_at")
    if not t:
        return 0.0
    try:
        # parse many ISO variants; strip fractional seconds if present
        dt = datetime.fromisoformat(t.replace("Z", "+00:00"))
        return dt.timestamp()
    except Exception:
        # fallback: attempt to parse common format
        try:
            return datetime.strptime(t, "%Y-%m-%dT%H:%M:%S").timestamp()
        except Exception:
            return 0.0


def md_escape(text: Optional[str]) -> str:
    if text is None:
        return ""
    # Minimal escaping for markdown-sensitive characters in inline text
    return text.replace("[", "\\[").replace("]", "\\]").replace("\n", " ").strip()


def make_commit_line(commit: Dict[str, Any], include_full: bool = False) -> str:
    headline = md_escape(commit.get("message_headline") or commit.get("message_full") or commit.get("commit_oid") or "")
    author = commit.get("author_name") or commit.get("author_login") or ""
    date = commit.get("committed_date") or commit.get("authored_date") or commit.get("fetched_at") or ""
    # Shorten date to ISO date if it includes time, keep full otherwise
    try:
        date_iso = datetime.fromisoformat(date.replace("Z", "+00:00")).isoformat()
    except Exception:
        date_iso = date
    commit_url = commit.get("commit_url") or ""
    # Build bullet line; link commit SHA if url present
    sha = commit.get("commit_oid") or ""
    sha_display = (sha[:7] if sha else "")
    if commit_url:
        sha_md = f"[{sha_display}]({commit_url})"
    else:
        sha_md = sha_display or ""
    line = f"- {headline}"
    # author/date meta
    meta_parts = []
    if author:
        meta_parts.append(f"Author: {md_escape(author)}")
    if date_iso:
        meta_parts.append(f"Date: {md_escape(date_iso)}")
    if meta_parts:
        line += " (" + ", ".join(meta_parts) + ")"
    if sha_md:
        line += f" {sha_md}"
    # optionally include full message as indented code block
    if include_full:
        full = commit.get("message_full") or ""
        if full:
            # ensure there's a blank line before code block for readability
            line += "\n\n    ```\n" + full.replace("\n", "\n") + "\n    ```"
    return line


def group_and_sort_commits(records):
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for rec in records:
        repo = rec.get("repo") or rec.get("repository") or "unknown/repo"
        grouped[repo].append(rec)
    # sort each group's commits newest first
    for repo, commits in grouped.items():
        commits.sort(key=iso_sort_key, reverse=True)
    return grouped


def write_markdown(grouped: Dict[str, List[Dict[str, Any]]], out_fp: IO[str], include_full: bool = False, max_per_repo: int = 0):
    # Write a top-line title with file reference
    out_fp.write("@commit_history.md\n\n")
    for repo in sorted(grouped.keys(), key=lambda s: s.lower()):
        out_fp.write(f"## {repo}\n\n")
        commits = grouped[repo]
        if max_per_repo and max_per_repo > 0:
            commits = commits[:max_per_repo]
        if not commits:
            out_fp.write("- (no recent commits)\n\n")
            continue
        for c in commits:
            line = make_commit_line(c, include_full=include_full)
            out_fp.write(line + "\n\n")
    out_fp.flush()

def format_commits(input_file: str, output_file: str, full_message: bool, max_per_repo: int):
    if input_file:
        try:
            fp = open(input_file, "r", encoding="utf-8")
        except Exception as e:
            print(f"Error opening input file {input_file}: {e}", file=sys.stderr)
            sys.exit(1)
    else:
        fp = sys.stdin

    records = list(read_jsonl(fp))
    if input_file:
        fp.close()

    grouped = group_and_sort_commits(records)

    try:
        out_fp = open(output_file, "w", encoding="utf-8")
    except Exception as e:
        print(f"Error opening output file {output_file}: {e}", file=sys.stderr)
        sys.exit(1)

    write_markdown(grouped, out_fp, include_full=full_message, max_per_repo=max_per_repo)
    out_fp.close()
    print(f"Wrote {output_file} with {sum(len(v) for v in grouped.values())} commits grouped into {len(grouped)} repositories.", file=sys.stderr)
