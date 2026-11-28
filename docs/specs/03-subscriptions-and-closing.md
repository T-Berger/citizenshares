# Subscriptions and closing

A resident should be able to see what they committed, how to withdraw and what happened to their money at closing. The crowdfunding partner takes the order and its agreed payment provider handles the euros.

## Starting point

The account area supports private practice investments using fictional euros. These can be saved or removed. Every offer also links to the local Village Funding Desk simulator. Choose a quantity in the offer estimator, open the simulator, review the exact archived terms and cancel or complete the rehearsal. A signed-in resident can confirm a practice investment, withdraw it from My account before the four-day deadline and reopen the same receipt to see when they withdrew. The anonymous preview is read-only. The organizer payment desk matches simulated EUR clearances to receipts, flags exceptions and accepts the closing decision after the published closing day and applicable withdrawal periods. Live onboarding and subscriptions depend on the selected partner’s permissions, investor protections and agreed funds flow. [Offer terms](02-offer-terms.md) · [EU launch brief](../eu-launch.md) · [Pilot readiness](09-pilot-readiness.md)

To revisit the first handoff, open `/projects/mill-roof/offer/provider?offer_id=mill-roof-ordinary&version=1`. The server checks the offer reference, reads the specified archive and calculates the illustrative total using that edition’s price. This public route works without an account. Confirmation is a separate authenticated POST. The server calculates the total from the archived edition, records a four-day simulated withdrawal deadline and returns the same reference if the browser retries.

## Work items

- [x] **SUB-01** Build a local partner simulator that receives the `offer_id` and integer `version` of the terms the resident viewed. For the first handoff, resolve `mill-roof-ordinary` version `1` to its archived record even if the current version has changed. Leaving before confirmation creates no commitment.
- [x] **SUB-02** Record the confirmed practice subscription. A unique simulator reference links the resident to the accepted offer version, units, amount, confirmation time and simulated withdrawal deadline. Repeated confirmations with the same key retrieve the same receipt.
- [x] **SUB-03 · Practice withdrawal** Let residents withdraw their own confirmed practice subscriptions before the four-day deadline. Keep a dated confirmation on the original receipt and return it on retry.
- [x] **SUB-03 · Closing and returns** Exclude withdrawn subscriptions from closing. When the provider has collected funds, track their return through provider confirmation.
- [x] **SUB-04** Reconcile payments — match the provider’s cleared EUR amount to the subscription reference. An unmatched, short or reversed payment enters review. Retrying an update counts the same euros once.
- [x] **SUB-05** Close against the published terms — apply the partner’s closing decision after applicable reflection periods expire. A missed minimum starts the agreed return process and yields no allotment file.
- [x] **SUB-06** Hand off a successful close — a repeatable export contains eligible, reconciled orders once. Report committed euros and final proceeds separately. Populate issued units only from the authorised registrar’s confirmation. [Share register](04-share-register.md)

## Closing rules in the simulator

Each edition closes independently against its archived terms. Only in-period, fully matched subscriptions can enter the export. When demand exceeds the target, the simulator considers whole orders in confirmation order and skips an order that would exceed the remaining capacity. Withdrawn, short, reversed and excess payments stay visible for review. A failed close produces return obligations for collected funds. The desk separately records the provider’s confirmation of each return. A successful export is available to the registrar. [Organizer desk and CLI](../practice-payments.md)

Each successful export reserves whole shares for its class, including orders still awaiting registrar action. A later edition deducts those reservations from the current archived target expressed in whole shares. Once a registrar sets a lower class cap, the lower limit applies. Orders that cannot fit are excluded and their cleared fictional euros become due for return. The original export stays available for replay.

## Acceptance scenario

Use a separate closing-test fixture with three €100 orders for shares priced at €10. One resident withdraws, one payment fails, and one clears. With a €100 minimum and expired reflection periods, the registrar receives one eligible order for ten shares. Replay the closing event and verify one handoff. Repeat with a €200 minimum and verify the provider confirms the return of the €100 and the registrar receives no orders. The published solar example keeps its €25 unit price and €60,000 minimum raise.
