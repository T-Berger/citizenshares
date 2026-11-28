# CitizenShares delivery backlog

The [platform plan](../platform-plan.md) describes the village investment pilot. These specs break it into tasks a contributor can pick up and verify. Checked boxes identify behavior already present in the repository. Unchecked boxes describe proposed work, including decisions that need an issuer or provider.

## Next contribution

Start with **SUB-02**. The provider simulator already receives the offer ID and version, links to the dated documents and lets a resident leave without a commitment. Next, persist an accepted fictional order with its resident, terms, amount and withdrawal deadline. Replaying the same confirmation should produce one commitment. The withdrawal flow in SUB-03 builds on that record. [Subscription tasks](03-subscriptions-and-closing.md) · [Offer terms tasks](02-offer-terms.md)

## Specs and dependencies

| Spec | Deliverable | Starting dependency |
| --- | --- | --- |
| [01 · Project discovery](01-project-discovery.md) | Browse Village Infrastructure Projects by category on the open-source map and in the accessible directory. | Existing Feldheim map. Offer filters and summaries also use 02. |
| [02 · Offer terms](02-offer-terms.md) | Read one fictional solar offer and retrieve the exact terms version. | Existing `mill-roof` project ID. |
| [03 · Subscriptions and closing](03-subscriptions-and-closing.md) | Follow a simulated commitment through withdrawal, failed close or handoff for allotment. | Offer ID and terms version from 02. |
| [04 · Share register](04-share-register.md) | Issue, transfer and reconcile fictional shares using a registrar-controlled smart contract. | Share class from 02. Use fixture instructions until the closing handoff in 03 exists. |
| [05 · Project agreements](05-project-agreements.md) | Record independent milestone reviews against the agreed terms on a local test chain. | Project ID and versioned terms from 02. |
| [06 · Shareholder reporting](06-shareholder-reporting.md) | Read private holdings, operating reports, distributions and meeting notices. | Fixtures first, then confirmed records from 03–05. |
| [07 · Community participation](07-community-support.md) | Organize a meeting, fill a volunteer request and run an advisory poll. | Project ID from 01. |
| [08 · Charitable donations](08-charitable-donations.md) | Take a test gift for a named appeal and reconcile its refund separately. | Existing Mollie test CLI. Project-page integration uses 07. |
| [09 · Pilot rehearsal and launch decision](09-pilot-readiness.md) | Rehearse the investment journey, then document the outstanding decisions for a real offer. | Use 01–06 for the core rehearsal. Add 08 for the optional gift case. Live evidence gathering can start earlier. |
| [10 · Village infrastructure use cases](10-project-use-cases.md) | Show how each mapped project could earn revenue and where it could fall short. | All seven categories are in the directory. Read-only offers can reuse the format from 02. |

## Build order for the investment pilot

1. **Read the first offer.** A neighbor can follow the Mill roof solar project to the issuer, price, use of proceeds and downside scenario. The [fictional version 1 terms](../../src/citizienshares/offers/mill-roof/1.json) supply the local page and its API.
2. **Take one test subscription through closing.** Use a simulated partner and fictional euros. Demonstrate withdrawal and a missed minimum as well as a successful close.
3. **Show the shareholder what happened.** Issue ten fictional shares once and display the confirmed holding. In parallel, have an independent reviewer accept the solar commissioning report against the published agreement.
4. **Run the rehearsal from a clean start.** Complete the investment case without a charity appeal. Repeat with a €5 gift and refund and compare the investment records. Document the separate live decision using the [EU launch brief](../eu-launch.md) and [payment design](../mollie.md).

Community features and the donation sandbox have their own acceptance scenarios. A contributor working on either can use the same fictional village without waiting for a live investment provider.
