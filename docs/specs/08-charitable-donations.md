# Optional charitable donations

A neighbor may give to a named charity alongside an investment project. Each appeal has its own terms, goal and accounts. Gifts confer no shares or voting rights.

## Starting point

The website and CLI can create a fixed €5 Mollie test link for a fictional appeal. The hosted test checkout does not store gifts, confirm payment status or count as publishing a real charity appeal. The [sandbox tests](../../tests/test_sandbox.py) simulate Mollie’s responses. The proposed live flow uses Connect for Platforms and the charity’s own approved account. An investment project can proceed without a charity appeal. [Community support](07-community-support.md) · [Payment design](../mollie.md)

## Work items

- [x] **GIFT-01** Preview a gift offline — `uv run citizenshares preview` prints one single-use €5.00 village hall donation request.
- [x] **GIFT-02** Exercise payment-link creation — the mocked API test verifies the single-use request. The CLI rejects live keys and responses outside test mode.
- [ ] **GIFT-03** Publish an appeal — its page identifies the charity, purpose, target, fees, refund terms, shortfall policy and contact before checkout.
- [ ] **GIFT-04** Qualify the live recipient — record the national fundraising review, any required registration and Mollie’s acceptance of the activity. A reviewer can identify the approved recipient and the activities covered. [EU launch brief](../eu-launch.md) · [Pilot readiness](09-pilot-readiness.md)
- [ ] **GIFT-05** Check Connect readiness — read the organizer’s payment and settlement capabilities. If either is disabled, the live checkout is unavailable for that organizer.
- [ ] **GIFT-06** Create the organizer’s checkout — a saved gift reference and idempotency key recover the same payment after an ambiguous timeout. Check the provider record before creating another attempt.
- [ ] **GIFT-07** Confirm the gift — retrieve the payment with the organizer’s credentials and match its profile, amount, currency and mode. A verified `paid` result credits the appeal and issues one confirmation even after duplicate notifications.
- [ ] **GIFT-08** Reconcile adjustments — the charity statement shows fees, confirmed refunds and chargebacks. An abandoned checkout contributes zero and a pending refund stays pending.

## Acceptance scenario

Simulate one €5 gift, replay its paid notification, then confirm a full refund. The appeal shows one gift, one refund and €0 retained from the donor before fees. Investment proceeds, issued shares and voting rights match their starting values throughout.
