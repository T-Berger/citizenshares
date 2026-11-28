# CitizenShares delivery backlog

The [platform plan](../platform-plan.md) describes the village investment pilot. These specs break it into tasks a contributor can pick up and verify. Checked boxes identify behavior already present in the repository. Unchecked boxes describe proposed work, including decisions that need an issuer or provider.

## Run the investment pilot

Run `uv run --locked citizenshares rehearse` with Node.js 22 to exercise the complete fictional pilot. For an individual receipt, open the organizer payment desk to review exceptions, inspect the closing decision and export the eligible orders. The remaining live decisions require a real issuer, jurisdiction, authorized provider and private supporting evidence. [Payment desk](../practice-payments.md) · [Launch decision](../pilot-launch-decision.md)

## Specs and dependencies

| Spec | Deliverable | Starting dependency |
| --- | --- | --- |
| [01 · Project discovery](01-project-discovery.md) | Browse community projects by region and category on the open-source map and in the accessible directory. | Regional project catalog. Offer filters and summaries also use 02. |
| [02 · Offer terms](02-offer-terms.md) | Read one fictional solar offer and retrieve the exact terms version. | Existing `mill-roof` project ID. |
| [03 · Subscriptions and closing](03-subscriptions-and-closing.md) | Follow a simulated commitment through withdrawal, failed close or handoff for allotment. | Offer ID and terms version from 02. |
| [04 · Share register](04-share-register.md) | Issue, transfer and reconcile fictional shares using a registrar-controlled smart contract. | Share class from 02. Use the successful closing handoff from 03. |
| [05 · Project agreements](05-project-agreements.md) | Record independent milestone reviews against the agreed terms on a local test chain. | Project ID and versioned terms from 02. |
| [06 · Shareholder reporting](06-shareholder-reporting.md) | Read private holdings, operating reports, distributions and meeting notices. | Fixtures first, then confirmed records from 03–05. |
| [07 · Community participation](07-community-support.md) | Organize a meeting, fill a volunteer request and run an advisory poll. Run a café demand check, track pledges and report the actual turnout, spending and next steps. | Project ID from 01. The demand check starts with a suggestion attached to a resident project. |
| [08 · Charitable donations](08-charitable-donations.md) | Take a test gift for a named appeal and reconcile its refund separately. | Existing Mollie test CLI. Project-page integration uses 07. |
| [09 · Pilot rehearsal and launch decision](09-pilot-readiness.md) | Rehearse the investment journey, then document the outstanding decisions for a real offer. | Use 01–06 for the core rehearsal. Add 08 for the optional gift case. Live evidence gathering can start earlier. |
| [10 · Village infrastructure use cases](10-project-use-cases.md) | Show how each mapped project could earn revenue and where it could fall short. | All eight categories are in the directory. Read-only offers can reuse the format from 02. |

## Build order for the investment pilot

1. **Read the first offer.** A neighbor can follow the Mill roof solar project to the issuer, price, use of proceeds and downside scenario. The [version 3 terms](../../src/citizienshares/offers/mill-roof/3.json) let a resident review and confirm one €25 practice share.
2. **Take one test subscription through closing.** Use a simulated partner and fictional euros. Demonstrate withdrawal and a missed minimum as well as a successful close.
3. **Show the shareholder what happened.** Issue ten fictional shares once and display the confirmed holding. In parallel, have an independent reviewer accept the solar commissioning report against the published agreement.
4. **Run the rehearsal from a clean start.** Complete the investment case without a charity appeal. Repeat with a €5 gift and refund and compare the investment records. Document the separate live decision using the [EU launch brief](../eu-launch.md) and [payment design](../mollie.md).

Community features and the donation sandbox have their own acceptance scenarios. A contributor working on either can use the same fictional village without waiting for a live investment provider.
