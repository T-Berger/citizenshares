# Working on Citizienshares.com

Use Codex for small, reviewable changes. For example, ask it to add the verified organizer’s legal name to a campaign preview and check that the name is visible before checkout. Use fictional campaign and donor data in prompts, fixtures and screenshots.

## Project subagents

- Delegate questions and reviews about checkout, payment mode, recipient identity or settlement to `payment_reviewer`.
- Delegate reviews of public navigation, campaign previews, accessibility or resident-facing copy to `public_journey_reviewer`.
- When a task covers both areas, give each reviewer a distinct question. Use their findings to complete the task in the main chat.

## Development

- Use Python 3.13 and uv. Run `uv sync --locked` from the repository root. When changing dependencies, update `pyproject.toml` and `uv.lock` together.
- Run `uv run ruff format --check`, `uv run ruff check`, `uv run mypy`, `uv run pytest` and `uv build`. Use `uv run citizienshares preview` to check the starter through its public entry point.
- Keep the sandbox test-only. Review changes to payment mode, recipient identity or settlement against [the payment design](docs/mollie.md). Keep credentials and personal data out of code, tests, issue reports and logs.
- Keep implemented features and proposed milestones distinct in the README. Use [the identity guide](brand/README.md) for public materials.

## GitHub

- Commit completed changes after running the relevant checks. Keep each commit focused on the requested work.
- Use descriptive branch, repository, pull request and issue names. Keep the word “Codex” out of those names.
- Preserve open pull requests, their numbers and discussion. Choose a branch name before opening a pull request. Obtain explicit approval for any action that closes or replaces an existing pull request.
- Use “Fix before merge” for required changes and “Suggestion” for nonblocking improvements. Explain the concrete impact and a practical change.
