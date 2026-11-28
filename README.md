# CitizenShares

<img src="brand/mark.svg" alt="Two village roofs sharing a doorway" width="72" height="72">

Imagine neighbors putting solar panels on the village hall. Who would own the panels, what would electricity sales pay for, and who would have a vote? CitizenShares is a proposed investment platform where neighbors could find a local business on a map, read its plans and risks, and decide whether to buy shares. After the shares are issued, shareholders could follow the accounts and see what their investment helped build.

There’s also a place for **community supporters**. A neighbor might help at a village meeting or donate to a local association that helps households with energy bills. Each charitable appeal has its own recipient and goal. Gifts and volunteer work confer no shares.

## Help shape the project

We welcome neighbors, organizers, designers and developers. If you know your village shop well, tell us what you would want to learn about it before buying a share. You can also suggest a map improvement, clarify a confusing sentence or contribute code. Ideas and questions are welcome on GitHub today. Investment subscriptions are still at the planning stage. [Open an issue](https://github.com/T-Berger/citizenshares/issues/new) · [How to contribute](CONTRIBUTING.md)

## Short feature plan

The [delivery backlog](docs/specs/README.md) breaks this plan into small tasks and acceptance scenarios. The [first contribution](docs/specs/README.md#first-contribution) adds fictional offer terms to a project in the shared map catalog.

| Stage | What neighbors can do |
| --- | --- |
| 1. Discover investments | Browse a map or accessible list of village projects. Compare the issuer, type of investment, capital target, minimum subscription and offer status. |
| 2. Assess an offer | Read how the project earns revenue, how capital will be used, which rights the shares carry, what could go wrong, and whether or when an investor can exit. |
| 3. Subscribe and track ownership | Enter the approved investment provider’s flow to review disclosures and subscribe. Track the commitment, cancellation window where applicable, closing, and the shares actually allotted. |
| 4. Follow the business | See the agreed milestones, reviewer decisions, operating reports and any distributions declared. Prototype one smart contract for the project agreement and another for authorized changes to the share register. |
| 5. Support a local cause | Follow meetings, volunteer or choose a separately labeled charity appeal. Its recipient, target, payment, receipt and progress are independent of the investment offer. |

**Proposed first pilot.** Model one rooftop solar company issuing one class of ordinary shares in one EU country. Start with a fictional offer and a provider sandbox. Choose the jurisdiction, confirm instrument eligibility and agree on the authorized provider and payment arrangements before marketing a real offer. [Use cases and delivery plan](docs/platform-plan.md) · [EU launch brief](docs/eu-launch.md) · [Payment design](docs/mollie.md)

**Available today.** Try the interactive village map, the visual identity and the optional donation sandbox. Investment subscriptions, supporter accounts and smart contracts are planned.

## Explore the village map

From the repository root, start the local map with [uv](https://docs.astral.sh/uv/getting-started/installation/).

```sh
uv run --locked citizenshares map
```

Open [the local village map](http://127.0.0.1:8000/) to explore ten fictional projects around Feldheim, Germany. The examples cover a community grocery store, a village café and bakery, a shared workshop, a heating network, shared bikes and cars, a community greenhouse, home energy renovations, a local farm, rooftop solar and rural broadband. Filter by sector or select a project to read how the business could earn income and what could put it at risk. [Use-case spec and tasks](docs/specs/10-project-use-cases.md)

Use `--port 8001` if port 8000 is busy. Press Ctrl+C in the terminal to stop the server.

The map uses **Leaflet** and **OpenStreetMap**. The repository bundles the mapping library and example projects. The street basemap loads online with attribution to OpenStreetMap contributors. The local demo needs no API key. [Leaflet](https://leafletjs.com/) · [OpenStreetMap data license](https://www.openstreetmap.org/copyright) · [Tile usage policy](https://operations.osmfoundation.org/policies/tiles/)

## Try the donation sandbox

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run these commands from the repository root. The preview shows the €5 village hall example offline.

```sh
uv sync --locked
uv run citizenshares preview
```

To try hosted checkout, put your own Mollie **test** API key in a local, git-ignored `.env` file under `MOLLIE_TEST_API_KEY`. The command prints a single-use link for the test profile. You can simulate payment in Mollie’s checkout and inspect the result in its test dashboard. The starter does not maintain campaign balances. [Mollie test mode](https://docs.mollie.com/reference/testing) · [Payment Links API](https://docs.mollie.com/reference/create-payment-link)

```sh
uv run --env-file .env citizenshares checkout
```

## Design and development

The [identity guide](brand/README.md) includes the village mark, wordmark, colors and reusable styles. The [project instructions](AGENTS.md) give Codex and contributors the development workflow. GitHub Actions runs the formatting, lint, type, test and build checks on pushes and pull requests.
