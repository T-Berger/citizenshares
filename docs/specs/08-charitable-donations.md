# Optional charitable donations

Mill roof solar starts with its **Donate** button active. It opens the fictional Feldheim energy assistance fund. Other project concepts and resident proposals start with donations off. Documented third-party projects link to their original sources.

Residents can open **My account → My published proposals** and select **Activate donations** beside their project. In organizer mode, open **Manage project donations**, select a project and choose **Activate donations**. Its directory card, map popup and project page will show a **Donate** button. Before confirming a €5 practice gift, visitors can read the fictional recipient’s name, purpose, target and refund terms. [Organizer donation settings](http://127.0.0.1:8000/admin/offers/new#project-donations)

Choose **Deactivate donations** to close an appeal. Existing gift records and the project statement are retained when you switch it back on.

For a rehearsal without the sample appeal, set `CITIZENSHARES_DISABLE_SAMPLE_APPEALS=1` when running the app. This hides the project link and page, and blocks new gifts. The organizer can still reconcile or return earlier gifts.

## Try the appeal

The separate [village hall checkout](http://127.0.0.1:8000/donate) opens Mollie’s hosted test page when the operator supplies a test key. The local appeal maintains its own charity statement.

With the local app running, open [the Mill roof appeal](http://127.0.0.1:8000/projects/mill-roof/appeal). Read the recipient, purpose, €1,000 target, €0.10 processing fee, shortfall policy, sample contact and refund terms. Select **Start practice checkout**, then either leave the checkout or confirm the €5 gift. Refreshing in the same browser tab recovers the gift record.

The organizer can rehearse a return using the reference on that record. Replace `GIFT-REFERENCE` with the displayed value. Use the same local data directory as the server.

```sh
uv run citizenshares charity reconcile --reference GIFT-REFERENCE
uv run citizenshares charity adjust --reference GIFT-REFERENCE --adjustment-id sample-refund-1 --kind refund --amount-minor 500 --state pending
uv run citizenshares charity adjust --reference GIFT-REFERENCE --adjustment-id sample-refund-1 --kind refund --amount-minor 500 --state confirmed
uv run citizenshares charity statement
```

The pending €5 refund leaves the appeal balance intact. After confirmation, the statement shows one gift, one full refund, €0 retained from the donor and a €0.10 fee payable by the association. Refresh the gift page to see its adjustment. A chargeback uses `--kind chargeback`. An abandoned checkout contributes zero. The organizer can replay any confirmation with its original identifier.

## Delivery status

- [x] **GIFT-01** Run `uv run citizenshares preview` to print the example standalone €5 village hall donation request offline.
- [x] **GIFT-02** Run `uv run citizenshares checkout` with a Mollie test key to exercise the standalone test-profile payment link. The mocked tests enforce single-use requests and test mode. [Sandbox tests](../../tests/test_sandbox.py)
- [x] **GIFT-03** Read the published terms of the named, project-linked appeal before starting its local checkout.
- [x] **GIFT-04 · Rehearsal** Inspect the sample national fundraising review, registration, recipient profile and covered activity with `uv run citizenshares charity readiness`. Clear a sample reference to exercise an unqualified recipient.
- [x] **GIFT-05 · Rehearsal** Toggle the simulated receiving and settlement capabilities. For example, `uv run citizenshares charity readiness --no-settlements-enabled` disables new checkouts and blocks a payment at an existing open checkout. Use `--settlements-enabled` to restore the fixture.
- [x] **GIFT-06 · Rehearsal** Persist the gift and simulated provider payment under one checkout key. A retry after a lost response recovers both references. No donor identity or payment details are collected.
- [x] **GIFT-07 · Rehearsal** Match the recipient profile, amount, currency and test mode against the local provider record. A verified paid gift earns one dated receipt.
- [x] **GIFT-08 · Rehearsal** The separate charity statement tracks fees, pending adjustments, confirmed refunds and chargebacks. Checked adjustment references prevent double credit or double return. [Charity tests](../../tests/test_charity.py)

## Live dependencies

The local checkout uses a simulated provider. A real appeal requires a named recipient’s national review, applicable registration, written acceptance of the activity and fees, and its own authorized Connect account. The provider integration would need to retrieve that account’s capabilities and verify payments and adjustments with recipient-scoped credentials. The standalone test link uses the configured test profile. [Payment design](../mollie.md) · [Pilot decision record](../pilot-launch-decision.md)
