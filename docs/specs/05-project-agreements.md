# Project agreements and milestone decisions

A neighbor following the fictional solar project should be able to see what the issuer promised, which evidence a reviewer checked and who accepted the installation. The project-agreement smart contract records decisions on a local test chain. The signed agreement and inspection evidence stay off-chain. [Platform plan](../platform-plan.md)

**Start with** the project ID and one published version from [Offer terms](02-offer-terms.md). This contract can be prototyped alongside subscriptions using fictional parties and evidence.

The local operator appoints distinct issuer and reviewer credentials. Each published action runs against the Solidity agreement on the local EVM. The public timeline links the archived edition, dated decision, publishable reason, evidence fingerprint and transaction. Signed documents stay with the reviewer. [Agreement workflow](../practice-agreements.md)

## Subtasks

- [x] **AGREE-01** Record a project ID, agreement version and fingerprint of its public terms. The fixture matches the original public document and detects a changed copy.
- [x] **AGREE-02** Give the issuer a way to submit a milestone against that version with an evidence reference. A submission against an unknown version fails.
- [x] **AGREE-03** Let the designated independent reviewer accept or return a pending submission with a reason. The issuer cannot approve its own submission, and replaying a decision creates no second approval.
- [x] **AGREE-04** Allow resubmission after a return. Both the first reviewer decision and the revised evidence reference remain visible in order.
- [x] **AGREE-05** Record an amendment as a new version linked to its predecessor. An earlier inspection still resolves to the exact terms in force when it was submitted.
- [x] **AGREE-06** Attach a dispute and its resolution to the decision in question. The public timeline shows dates, roles and a publishable reason while private inspection files stay restricted.

**Acceptance.** Return a commissioning report for missing evidence, resubmit and accept it. A neighbor can read the decision history without a wallet. Approval changes the milestone only. Outstanding shares and payment totals keep their recorded values.
