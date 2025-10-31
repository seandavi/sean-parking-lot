# GitHub PM Tools

This repository contains a collection of tools for GitHub project management.

## Installation

This project uses `uv` for dependency management. You can install the dependencies with:

```bash
uv sync
```

## Usage

The main entry point for the tools is the `cli.py` script. You can run it with `uv run python cli.py`.

### Fetching Commits

You can fetch commits from repositories with a specific topic using the `fetch` command:

```bash
uv run python cli.py fetch --topic <topic> --days <days> --output <output_file>
```

- `--topic`: The topic to search for.
- `--days`: The number of days to look back for commits.
- `--output`: The output file for the commits in JSONL format.
- `--token`: Your GitHub token. You can also set the `GITHUB_TOKEN` environment variable.

The output format is `jsonlines` for easy databasing or reading in other tools.

### Formatting Commits

Once you have a JSONL file with commits, you can format them into a Markdown file using the `format` command:

```bash
uv run python cli.py format --input <input_file> --output <output_file>
```

- `--input`: The input JSONL file.
- `--output`: The output Markdown file.
- `--full-message`: Include the full commit message in the output.
- `--max-per-repo`: Limit the number of commits per repository.

The output file will be in markdown format.

## Creating a github issue from markdown

```bash
gh issue create --title 'Github commits for last week for topic XXXX' --body-file <markdown_filename>
```
