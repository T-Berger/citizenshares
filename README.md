# Citizienshares.com

![Citizienshares.com village wordmark](brand/wordmark.svg)

Citizienshares.com is a proposed investment platform for village projects. A resident could find a rooftop solar business on a map, see how it plans to earn money, review the risk of losing their investment and decide whether to buy shares. After the offer closes, they could track the shares issued to them and what the business does with the capital.

A project can also have a **Community support** section. A resident could volunteer or make a separate gift to a named charity, such as a local energy assistance fund. Gifts and volunteer work confer no shares.

## Short feature plan

| Stage | Resident experience |
| --- | --- |
| 1. Discover investments | Browse a map or accessible list of village projects. Compare the issuer, type of investment, capital target, minimum subscription and offer status. |
| 2. Assess an offer | Read how the project earns revenue, how capital will be used, which rights the shares carry, what could go wrong, and whether or when an investor can exit. |
| 3. Subscribe and track ownership | Enter the approved investment provider’s flow to review disclosures and subscribe. Track the commitment, cancellation window where applicable, closing, and the shares actually allotted. |
| 4. Follow the business | See the agreed milestones, reviewer decisions, operating reports and any distributions declared. Prototype one smart contract for the project agreement and another for authorized changes to the share register. |
| 5. Support a local cause | Follow meetings, volunteer or choose a separately labeled charity appeal. Its recipient, target, payment, receipt and progress are independent of the investment offer. |

**Proposed first pilot.** Model one rooftop solar company issuing one class of ordinary shares in one EU country. Start with a fictional offer and a provider sandbox. Choose the jurisdiction, confirm instrument eligibility and agree on the authorized provider and payment arrangements before marketing a real offer. [Use cases and delivery plan](docs/platform-plan.md) · [EU launch brief](docs/eu-launch.md) · [Payment design](docs/mollie.md)

**Available today.** The repository contains the visual identity and a Python starter for the optional donation flow. The investment journey, map, supporter features and smart contracts are planned.

## Try the donation sandbox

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
