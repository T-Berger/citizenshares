# Citizienshares.com

![Citizienshares.com village wordmark](brand/wordmark.svg)

Find a project on the village map and choose how to help. A resident could donate to the hall roof repair, join a Saturday crew restoring a footpath, or help shape a proposed solar cooperative. Each project names the people responsible and tells residents how to check the outcome.

**The repository includes** the visual identity and a Python starter with an offline preview and a €5 Mollie test checkout. The map, supporter features and two smart contracts below are planned. The first field pilot would use one registered association in one EU country.

## Short feature plan

| Stage | What residents and organizers can do |
| --- | --- |
| 1. Find a project | Browse the same verified projects on a map or in a searchable list. Filter by village and by what is needed, such as volunteers, materials or donations. |
| 2. Join as a supporter | Follow updates, take a volunteer shift, offer materials or vote in an advisory project poll. Participation is open without a donation or crypto wallet. |
| 3. Fund the work | Donate euros to the named association through Mollie Connect. See the budget, fees, deadline and shortfall policy before checkout, then track net funds, spending reports, complaints and refunds. |
| 4. Verify commitments | Prototype an agreement smart contract that records the published terms version and enforces who can approve each milestone. Residents can trace an approval to the evidence and reviewer behind it. |
| 5. Explore community ownership | Prototype a second smart contract for a cooperative share register using fictional units. Any real offering needs a defined issuer, member rights, a legally recognized register and an approved distribution route. |

**Pilot decision.** Choose the village and association, have local counsel check the fundraising terms and remedies, and obtain Mollie’s acceptance before taking donations. Build and test the share prototype separately. [Use cases and delivery plan](docs/platform-plan.md) · [EU launch brief](docs/eu-launch.md) · [Mollie payment design](docs/mollie.md)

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
