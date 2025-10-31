#!/usr/bin/env python3
import click
from fetch import fetch_commits
from format import format_commits

@click.group()
def cli():
    """A unified CLI for GitHub PM tools."""
    pass

@cli.command()
@click.option("--topic", required=True, help="Repository topic to search for (e.g. u24ca289073)")
@click.option("--days", default=7, help="How many days back to include (default: 7)")
@click.option("--output", help="Output .jsonl file path (default: stdout)")
@click.option("--token", help="GitHub token (or set GITHUB_TOKEN env var)")
@click.option("--repos-page-size", default=50, help="Repositories page size for search")
@click.option("--commits-page-size", default=100, help="Commits page size for history")
def fetch(topic, days, output, token, repos_page_size, commits_page_size):
    """Fetch commits from repositories that have a given topic."""
    fetch_commits(topic, days, output, token, repos_page_size, commits_page_size)

@cli.command()
@click.option("--input", "-i", help="Input JSONL file (default: stdin)", default=None)
@click.option("--output", "-o", help="Output Markdown file (default: commit_history.md)", default="commit_history.md")
@click.option("--full-message", is_flag=True, help="Include full commit message under each bullet (indented code block)")
@click.option("--max-per-repo", type=int, default=0, help="Limit commits per repo (0 = unlimited)")
def format(input, output, full_message, max_per_repo):
    """Convert commit JSONL to a grouped Markdown commit history."""
    format_commits(input, output, full_message, max_per_repo)

if __name__ == '__main__':
    cli()