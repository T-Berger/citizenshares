# Organizer practice payment desk

Start the trusted local app with `uv run --locked citizenshares serve --organizer`. Choose **Create an offer**, then **Open the practice payment desk**. The desk and CLI operate on the same practice receipts and archived offers. A hosted organizer needs the existing organizer credentials and HTTPS. All amounts are fictional EUR. [Open the payment desk](http://127.0.0.1:8000/admin/practice) · [Organizer setup](running-locally.md#publish-an-offer)

## Match a payment

1. Have a resident confirm a practice subscription. In **Payment reconciliation**, find its receipt and expected amount. Choose **Payment** on the row, or enter a provider’s reference directly to see how the desk treats an unknown receipt.
2. Enter a fictional **Payment ID**, **Payment event ID**, event type and amount in euro cents. A €25 clearance uses `2500`. Reuse the same identifiers if a response is lost. The payment ID pins the receipt and amount. The event ID identifies this specific notification.
3. Select **Needs review** to see missing, short, excess, reversed and unknown-reference payments, plus returns still due. Multiple distinct cleared payments can satisfy one receipt. A reversal uses the original payment ID and amount with a new event ID. The original payment stays reversed if its clearance arrives again.
4. Review **Provider event history** for the exact references. A repeated notification with the same event ID adds no second event or amount. A repeated clearance with a new event ID is visible in the history and still counts the payment once.

## Decide the close and hand off allotments

Choose the project, the exact published terms version and the provider’s simulated decision. The UTC closing day and applicable withdrawal periods must have ended. The desk validates the decision against the archived minimum and target. It excludes withdrawn, mismatched and otherwise ineligible orders.

The saved decision shows total committed, withdrawals and proceeds at closing. For a successful close, **Download registrar handoff (JSON)** retrieves one row per eligible receipt with its units and amount in cents. Downloading again yields the same handoff. The registrar records share issuance separately. An unsuccessful close starts returns for collected funds and has no allotment file.

## Confirm a return

Select **Return due**, then **Return** on a receipt. Verify the full pending amount against the simulated payment provider’s refund record. Enter that record’s fictional event ID and select **Confirm return**. A retry with the same reference, amount and event ID retrieves its original confirmation. The resident can check the outcome on their private practice subscription.

## CLI equivalents

Use the same data directory and offers database as the server. Replace the uppercase values with the practice receipt, project and provider identifiers you are reviewing.

```sh
uv run citizenshares practice report
uv run citizenshares practice payment RECEIPT PAYMENT-ID CLEARANCE-ID cleared 2500
uv run citizenshares practice payment RECEIPT PAYMENT-ID REVERSAL-ID reversed 2500
uv run citizenshares practice close PROJECT-ID 1 successful
uv run citizenshares practice snapshot PROJECT-ID 1
uv run citizenshares practice allotments PROJECT-ID 1
uv run citizenshares practice return RECEIPT RETURN-ID 2500
```

The public [charity rehearsal](specs/08-charitable-donations.md) keeps its own receipts, fees and refunds. [Subscription and closing specification](specs/03-subscriptions-and-closing.md)
