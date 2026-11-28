# From a village map to shared projects

Every project answers three questions. Where will the work happen? How can a resident help? Who can be held to the commitments on the page?

| Example project | What the map shows | Ways to take part | What residents can check |
| --- | --- | --- | --- |
| Repair the village hall roof | A pin at the public hall | Donate euros or offer materials | The signed budget, shortfall plan, refund contact and inspection after the repair |
| Restore a riverside footpath | The route, with public meeting points | Join a work shift or lend tools, even if the project needs no money | Which sections have reopened and which shifts still need people |
| Explore a village solar cooperative | The proposed service area | Follow a feasibility meeting or answer a site-design poll | The feasibility report and the proposed member rights. A separate prototype demonstrates fictional share allocations. |

## Build the resident pilot

1. **Map and list.** Store one public location per project as a point, route or area. Share village, status and “Ways to help” filters between the map and a keyboard-accessible list. Searching by village should work without location permission. For a sensitive site, publish only a village-level location. Keep private addresses and volunteer rosters off the map.
2. **Supporter participation.** The organizer posts a specific need, quantity, date and coordinator. A resident can claim a shift, offer materials or follow updates. The coordinator confirms the offer and closes it when filled. For an advisory poll, give each participating supporter one response regardless of donation amount. Publish the result and the organizer’s decision. Public recognition is opt-in.
3. **Donations and accountability.** Verify the association and its signatory, then publish its agreement, budget, target, deadline and shortfall policy. Show fees and refund terms before Mollie checkout. Confirm the donation against Mollie, issue a receipt and show gross donations, refunds, fees and net funds. Settle to the association on its normal schedule. Give residents a complaint channel and reviewers authority to pause new donations. [Payment design](mollie.md)

## Prototype two smart contracts

Start on a local test chain with fictional records. The public project page shows milestone decisions, the current share class and aggregate units issued. Residents can read these records without a wallet. Member-level entries belong in a restricted register view.

| Contract | What it enforces in the prototype | Who decides in practice |
| --- | --- | --- |
| Project agreement | Record a fingerprint of each published terms version. The organizer submits a milestone against a specific version. Only a separate, designated reviewer can accept or return it. Amendments and dispute resolutions add dated entries and preserve the original. | The association signs the agreement off-chain. A reviewer checks real-world evidence, such as a roof inspection. Residents can see which version they accepted. Mollie handles euro settlement and refunds independently. |
| Share register | For a fictional share class, enforce the issuance cap and registrar-only entries for allotments, permitted transfers and corrections. Preserve previous entries and reconcile unit totals to the issuer’s register. | The issuer defines eligibility, voting, transfer and redemption rights in its rules. Its designated registrar approves changes. For a live design, local law determines the authoritative register and the legal effect of an entry. |

Keep signed documents, contact details, individual holdings and payment references in access-controlled records. Use invented accounts for the share demo. Before choosing a live ledger, assess whether shared verification justifies it and whether identifiers or fingerprints could identify residents. [European Data Protection Board blockchain guidance](https://www.edpb.europa.eu/documents/guideline/guidelines-022025-on-processing-of-personal-data-through-blockchain_en)

## Pilot milestones

- **First village trial.** A resident finds a project by village in either view, fills an open volunteer shift, and sees the organizer confirm it. Another resident follows the same project without paying.
- **Money and commitments rehearsal.** Simulate a €5 donation and a full refund in Mollie test mode. The report shows €5 received and €5 refunded, with any fees on their own line. Separately, the reviewer approves the inspection against the agreed terms. The approval and advisory poll still show their original outcomes after the refund.
- **Ownership rehearsal.** On the test chain, issue ten fictional units, record an authorized transfer and reconcile ten outstanding units. Check that an over-cap issue, an unauthorized transfer and an organizer approving their own milestone all fail. A donation or supporter vote leaves holdings unchanged.
- **Live decisions.** Launch donations only after the local terms and recipient are reviewed and Mollie accepts the model. A share offer is a later decision for the issuer, its legal advisers and any required authorized provider. Confirm the instrument, register, offering rules and payment arrangements before inviting subscriptions. [EU launch brief](eu-launch.md)
