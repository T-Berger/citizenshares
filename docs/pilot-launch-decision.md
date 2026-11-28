# Pilot launch decision

**Recorded example decision — HOLD.** Mill roof solar demonstrates a fictional investment. The team has yet to select an actual issuer, jurisdiction, provider or legally recognized register. No authorized person has signed a live launch decision. The optional charity uses a fictional recipient and simulated capabilities.

The founding group can use France as the working jurisdiction and explore one member, one vote for the solar cooperative. Bring the resulting registration and governance evidence into this decision file when an actual issuer is ready for review. [French SCIC formation workflow](eu-launch.md#form-a-one-member-one-vote-solar-scic)

Use this document as a blank decision file for one proposed offer. Keep the filled copy, agreements, identities and evidence in access-controlled storage. The public repository contains only the template and example decision. For a local review on a trusted computer, open a terminal in the repository root and make a new private copy. The final command preserves an existing copy.

```sh
review_dir="$HOME/.local/share/citizenshares/launch-review"
install -d -m 700 "$review_dir"
(umask 077; set -C; cat docs/pilot-launch-decision.md > "$review_dir/live-decision.md")
```

Give named reviewers access through the team's approved restricted storage when review starts. Put record references in the dossier and keep credentials in the approved secret store.

## Offer to review

| Field | Actual proposal |
| --- | --- |
| Issuer legal name, jurisdiction and registration reference | |
| Instrument, share class, governing law and class rights | |
| Issuer resolution, authorized signatory and role | |
| Offer identifier, terms version, funding threshold, cap and issue dates | |
| Authorized crowdfunding provider, covered services and countries | |
| Payment provider, settlement account controller and authorized registrar | |
| Recognized ownership register, registrar contact and reconciliation owner | |
| Accountable decision maker, authority, review date and next review | |

## Evidence for each gate

For each row, the accountable reviewer records their name, the dated evidence reference, its scope, the approval or expiry date and the result. **Open** is the initial result. A reviewer can mark **Verified** after inspecting actual, current evidence for this exact issuer, jurisdiction, instrument and offer. Keep sample profiles, mock payments, test-chain records and completed rehearsals in the sandbox record.

| Gate | Responsible reviewer | Evidence to obtain | Actual reviewer, date, reference and result |
| --- | --- | --- | --- |
| Issuer and instrument | Issuer representative and local counsel | Verified issuer and signatory, corporate approvals and counsel's conclusion on issuer eligibility, offering route, share class and ownership register | Open |
| Provider and disclosures | Partner compliance lead | Current authority record, permitted activities and countries, signed scope, approved terms, disclosures, complaints contact and version | Open |
| Investor journey | Partner investor-operations lead | Approved onboarding process, applicable eligibility and knowledge checks, warnings, reflection and withdrawal handling, complaints procedure, named support contact | Open |
| Movement of funds | Payment provider and issuer finance lead | Scoped provider approval, account controller, instructions, timing, authority for release or return, failures and reconciliation evidence for each step below | Open |
| Allotment and reporting | Authorized registrar and issuer secretary | Allotment mandate, issue cap, reconciliation to recognized register, exception and correction procedure, shareholder communications | Open |
| Handling private records | Privacy lead and each participating organization | Signed data responsibilities, access matrix, retention and deletion schedule, rights contact and completed data flow below | Open |
| Optional charitable appeal | Charity representative and payments lead | National review and registration where applicable, recipient-specific approval for activity and fees, approved Connect profile, current receiving and settlement capabilities, refund and chargeback ownership | Open if included |

If the offer excludes an appeal, mark the last gate **Excluded** and record the offer scope. An excluded appeal stays unavailable in the live proposal.

## Trace the money

Enter the names of the parties and accounts in the restricted copy. Cover each outcome against the agreed payment design.

| Step or exception | Accountable role | Source account → destination or hold account, release authority, timing and dated evidence reference |
| --- | --- | --- |
| Commitment and cleared EUR payment | Partner and payment provider | |
| Funds held during the reflection period | Payment provider | |
| Withdrawal, short payment, reversal or failed minimum | Payment provider and partner operations | |
| Successful close, final proceeds and fees | Payment provider and issuer finance | |
| Accepted order → registrar allotment → holding reconciliation | Registrar and issuer secretary | |
| Optional gift, settlement, fee, refund or chargeback | Charity and its payment provider | |

## Trace the data

Identify each actual controller or processor, approved readers, storage location, retention trigger and period, deletion procedure and rights-request contact. Link the supporting agreement or review. The privacy reviewer signs once the complete flow has been traced.

| Record | Responsible parties to verify | Actual custody, access, retention, contact and evidence |
| --- | --- | --- |
| Investor onboarding and identity evidence | Partner and onboarding provider | |
| Accepted offer version, commitment, withdrawal and complaints | Partner and investment platform operator | |
| Payment references, settlement and returns | Payment provider and issuer finance | |
| Allotments, transfers, corrections and shareholder statements | Issuer and registrar | |
| Public milestones, aggregate reports and any ledger identifiers | Issuer, independent reviewer and platform operator | |
| Optional charity contact details and payment confirmations | Charity and its payment provider | |

## Sign the live decision

Record **HOLD** while any included gate is open, unsupported, expired, outside scope or based on fictional evidence. Record a **GO** only after all included gates have actual evidence and the named decision maker signs for this specific offer version and jurisdiction. Record a fresh review if the issuer, terms, instrument, service providers, funds flow or territory changes.

| Decision field | Actual decision |
| --- | --- |
| Outcome, decision maker, authority and date | HOLD — awaiting a named decision maker and actual evidence |
| Scope of offer, territory and optional charity | |
| Included gates verified, evidence references and reviewer names | |
| Open items, responsible people and dates for review | Issuer, jurisdiction, permissions, funds, register, privacy and sign-off remain open |
| Signed record reference and any conditions of launch | |

Use the project’s existing briefs when gathering the records. [EU launch brief](eu-launch.md) · [Payment design](mollie.md)
