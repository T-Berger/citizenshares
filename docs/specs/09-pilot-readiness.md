# Pilot rehearsal and live launch decision

**Purpose.** Demonstrate one fictional investment end to end in the repository. Decide separately whether a named issuer and partner can open a real offer.

**Dependencies.** The rehearsal combines [discovery](01-project-discovery.md), [offer terms](02-offer-terms.md), [closing](03-subscriptions-and-closing.md), [the share register](04-share-register.md), [agreements](05-project-agreements.md) and [shareholder reporting](06-shareholder-reporting.md). The charity variant also uses [donations](08-charitable-donations.md).

## Run the local rehearsal

From the repository root, run `uv run --locked citizenshares rehearse` with Node.js 22 or newer available for the local agreement chain. The command creates fresh temporary databases and fictional accounts. It prints a JSON record of both closings, provider-confirmed returns, reconciled holdings, electricity generation and the charity statement.

First, the resident discovers the packaged Mill roof solar offer, reads its downside, confirms one €25 practice share and withdraws it while the sample appeal is disabled. The closing scenarios use separate €10 fixture editions. Three residents each commit €100 per edition. One withdraws and receives a confirmed return, one payment reverses, and one clears. After the simulated deadlines, a €100 minimum produces €100 of final proceeds and ten shares. A €200 minimum produces a confirmed return for the remaining paid order and zero proceeds.

An independent reviewer accepts the commissioning evidence on the local chain. The first operating report records 1,140 kWh against a forecast of 1,200 kWh. The registrar’s reconciled statement shows ten shares with one vote each. A separate run adds a €5 gift and full refund; the resulting investment and voting records must match.

- [x] **PILOT-01** Add a repeatable local Mill roof solar walkthrough with fictional accounts. Verify that a fresh run can find the offer, read its downside and record a subscription against the displayed terms version with the charity appeal absent.
- [x] **PILOT-02** Rehearse withdrawal and an unsuccessful close as separate cases. Verify that the record shows the withdrawal or missed target, the disposition of any test funds and zero allotted shares in both cases.
- [x] **PILOT-03** Rehearse a successful close and first report. Verify that the registrar issues ten shares once, the holder sees ten, and a duplicate closing message or milestone approval leaves that balance intact. Attempt an over-cap issue and an unauthorised transfer and confirm both fail.
- [x] **PILOT-04** Repeat with an optional €5 test gift and refund. Verify that both appear on the charity statement while investment capital, shares and voting rights match the first run.

## Live decision and evidence

The [private review template and example HOLD decision](../pilot-launch-decision.md) name the roles responsible for each gate, trace the proposed money and data flows, and provide fields for dated evidence and sign-off. The live tasks below remain open until the actual parties supply and verify those records.

- [ ] **PILOT-05** Document the proposed issuer, jurisdiction and share class. Record the local review of eligibility and the register that would establish legal ownership. [EU launch brief](../eu-launch.md)
- [ ] **PILOT-06** Confirm the selected provider’s permissions and responsibilities for this offer. Identify who approves the disclosures, onboards investors and handles complaints, with a contact for each.
- [ ] **PILOT-07** Trace the live movement of euros on paper with the provider. Identify who holds the funds pending close, who releases or returns them, and the evidence each party supplies. [Payment design](../mollie.md)
- [ ] **PILOT-08** Map the private records for the proposed pilot. Identify who can access them, how long each party keeps them and where a resident makes a privacy request.
- [ ] **PILOT-09** Record the named decision maker’s go/no-go conclusion against the evidence above and the applicable investor protections. List any unresolved items. Keep confidential evidence in restricted storage.

## Acceptance scenario

A reviewer reproduces all three investment outcomes and the charity variant, then reads the separate live decision and identifies any unresolved item.
