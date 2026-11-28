# Citizienshares.com

![Citizienshares.com village wordmark](brand/wordmark.svg)

Help residents fund the places they share. A village association raising money to repair its hall roof should be able to show who approved the work, what the repair costs, who receives each euro and when residents can see the result.

This repository contains the visual identity, a Python starter with a Mollie test checkout, and a plan for the first village pilot. The proposed pilot accepts one-off donations in one EU country. A donation gives the resident no ownership interest or financial return.

## Short feature plan

| Milestone | What residents and organizers can do |
| --- | --- |
| 1. Verify the organizer | A reviewer checks the association’s registration and the representative’s authority. Residents see the recipient’s legal name, what was checked and how to get in touch. |
| 2. Publish a project | The association signs a project agreement and publishes an itemized budget, target, deadline and shortfall policy. Residents can see which repairs their money will fund even if the full target is missed. |
| 3. Make a donation | Before checkout, show the recipient, amount, fees and refund conditions. Mollie Connect routes the payment to the association’s profile. A verified payment triggers a confirmation with the terms the resident accepted. |
| 4. Follow the money | Show confirmed donations, refunds, fees and net funds separately. The association posts dated milestones, spending evidence with personal details removed, and a final report. |
| 5. Resolve a problem | Residents can raise a complaint and track a refund request. A reviewer can pause new donations, ask the organizer for evidence and record the outcome. |

**First launch decision.** Choose a country and a registered association. Have local counsel check fundraising rules, donor terms and remedies there, and obtain Mollie’s acceptance of this funds flow. The target is a progress measure. Donations settle to the association on its usual schedule. Lending or selling shares would require a separate regulatory assessment. [EU launch brief](docs/eu-launch.md) · [Mollie implementation plan](docs/mollie.md)

## Try the Python starter

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run these commands from the repository root. The preview shows the €5 village hall example offline.

```sh
uv sync --locked
uv run citizienshares preview
```

To try hosted checkout, put your own Mollie **test** API key in a local, git-ignored `.env` file under `MOLLIE_TEST_API_KEY`. The command prints a single-use link for the test profile. You can simulate payment in Mollie’s checkout and inspect the result in its test dashboard. The starter does not maintain campaign balances. [Mollie test mode](https://docs.mollie.com/reference/testing) · [Payment Links API](https://docs.mollie.com/reference/create-payment-link)

```sh
uv run --env-file .env citizienshares checkout
```

## Design and development

The [identity guide](brand/README.md) includes the village mark, wordmark, colors and reusable styles. The [project instructions](AGENTS.md) give Codex and contributors the development workflow. GitHub Actions runs the formatting, lint, type, test and build checks on pushes and pull requests.
