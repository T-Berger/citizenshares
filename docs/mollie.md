# How euros reach a project

## Buying shares in a company or project

The proposed investment pilot routes each subscription through the authorised crowdfunding partner and its agreed payment service provider. The partner specifies who receives the euros, which account holds funds pending closing, when the issuer may receive them and how investors recover them after a withdrawal or unsuccessful offer. Confirm this arrangement for the instrument and country before opening an offer. For offers under the EU Crowdfunding Regulation, Article 10 sets out the permitted payment arrangements. [ESMA guidance on Article 10](https://www.esma.europa.eu/publications-data/questions-answers/802)

Record the partner’s subscription reference, the payment provider’s confirmed amount and the issuer’s allocation as separate events. Reconcile withdrawals and refunds before closing. Update an investor’s ownership view from the authoritative share register after allotment. A payment confirmation alone only establishes the payment status.

**Mollie eligibility for investment subscriptions is unconfirmed.** Its EU agreement limits use to approved activities and registered sales channels. Its published exclusions cover trust services and illegal activities, among others, and Mollie can decline unlisted activities. Its enhanced review of crowdfunding is a separate onboarding process. Before proposing Mollie for investment funds, obtain explicit written acceptance of the precise subscription, holding, release and refund flow from both Mollie and the crowdfunding partner. Otherwise use the partner’s approved payment provider. [EU agreement, articles 2.3 and 4.1–4.2](https://www.mollie.com/legal/user-agreement/v11) · [Mollie exclusions](https://help.mollie.com/hc/en-us/articles/115000939369-Which-products-and-services-does-Mollie-not-accept) · [Crowdfunding onboarding](https://help.mollie.com/hc/en-us/articles/27908681813266-What-is-an-onboarding-fee)

## Giving to a charity

For a separate donation campaign, the proposed **Mollie Connect for Platforms** flow lets a resident give directly to one named, approved organization. The organizer owns the payment, and Mollie settles it to that organizer’s account on its normal schedule. State what the organizer will do if the target is missed. A gift carries no share allocation or financial return. [Donations with Mollie](https://help.mollie.com/hc/en-us/articles/115000632489-Can-I-accept-donations-with-Mollie) · [Platform payments](https://docs.mollie.com/docs/connect-process-payments)

- Select one launch country and one registered organizer. Give Mollie the proposed fundraising activity, recipient types, fee model and funds flow. Record which activities it approves and the fees it will charge. Mollie reviews applications individually and flags fundraising and crowdfunding for enhanced due diligence and a possible onboarding fee. [EU user agreement, articles 4.1–4.2](https://www.mollie.com/legal/user-agreement/v11) · [Onboarding fees](https://help.mollie.com/hc/en-us/articles/27908681813266-What-is-an-onboarding-fee)
- Register a Connect partner app and send the organizer through Mollie’s onboarding and OAuth authorization. Keep tokens on the server, encrypt refresh tokens and request only the permissions needed. For this pilot, open checkout only while the organizer can both receive payments and receive settlements. Recheck these capabilities because they can change after onboarding. [Getting started](https://docs.mollie.com/docs/connect-getting-started) · [Organizer onboarding](https://docs.mollie.com/docs/connect-onboard-merchants) · [Monitoring capabilities](https://docs.mollie.com/docs/connect-manage-merchants)

### Donation checkout to build and test

1. Show the recipient, amount, fees and refund terms. Save a donation reference and EUR amount on the server. Create a payment with that organizer’s access token and profile, store the Mollie payment ID, then send the resident to hosted checkout. Use a persistent idempotency key for each creation attempt and reconcile ambiguous timeouts before starting a new attempt. [Payment creation](https://docs.mollie.com/docs/connect-process-payments) · [Retry behavior](https://docs.mollie.com/reference/api-idempotency)
2. Read the payment ID from Mollie’s per-payment webhook, look up the saved donation and fetch the payment from Mollie with the organizer’s credentials. Match the profile, amount, currency and test/live mode. Credit the campaign and issue its payment confirmation once when Mollie reports `paid`. The return page reads the stored status. [Payment status](https://docs.mollie.com/docs/connect-process-payments)
3. Reconcile payments, fees, refunds and chargebacks against Mollie. Identify who handles disputes and funds refunds. Show the refund as complete only after checking its status. Before launch, exercise duplicate notifications, abandoned checkouts, refunds and a disabled organizer in test mode. [Refund handling](https://docs.mollie.com/docs/refunds) · [Go-live checklist](https://docs.mollie.com/docs/connect-go-live)

## Test checkouts

### Testing share payments on the platform

Select **Buy test shares** on a project with an open share offer. Choose a whole number of shares, sign in if prompted, then confirm the total to open Mollie test checkout. The server checks the subscription period and calculates the EUR total from the published offer version. The checkout uses the website profile's `MOLLIE_TEST_API_KEY`. [Village heat loop project](https://citizenshares-production.up.railway.app/projects/heat-loop)

Choose a status on Mollie’s hosted test screen. When you return to the project, CitizenShares requests the payment from Mollie and verifies its details before displaying its status. Financing, allocation and legal ownership remain separate from this test. [Mollie testing](https://docs.mollie.com/reference/testing)

### Testing donations

`preview` prints the example donation request offline. With a Mollie test key, `checkout` creates one single-use €5.00 test payment link on that key’s profile. The website’s `/donate` page opens the same hosted checkout. If Mollie rejects the link because the profile has no enabled methods, the website requests the €5.00 donation through the Payments API, which can offer default methods in test mode. Mollie’s test dashboard shows the resulting payment status. [Payment Links API](https://docs.mollie.com/reference/create-payment-link) · [Payments API](https://docs.mollie.com/reference/create-payment) · [Available test methods](https://docs.mollie.com/reference/list-methods)

The local payment desk reconciles simulated investment payments. The charity simulator keeps its own payment and refund statement. Live organizer onboarding and investment subscriptions still require a provider agreement.
