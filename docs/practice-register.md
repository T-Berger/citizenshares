# Fictional share register and shareholder reports

After an offer closes successfully, the designated practice registrar can read its private allotment export and issue the approved shares. A resident sees their statement under **My account → My practice shares** once the issuer's balance agrees with the register. The public project page shows the euros originally committed, the amount withdrawn, proceeds at close and issued shares separately.

## Issue and reconcile shares

Use Node.js 22 or later for the local Ethereum rehearsal. Run the commands against the same local storage as the app. Each issue, transfer and correction runs the share movement through the packaged share contract and compares its holder balances to the private book before committing. Set `CITIZENSHARES_PRACTICE_REGISTRAR_KEY` to your private local practice credential before configuring the class. Use at least 16 characters. The first configuration binds that credential and cap to the project's offer across all editions.

The example uses an edition that has already closed. Replace the project, version, cap and resident names with those from your rehearsal. Read the approved orders before setting the cap or confirming issuance.

```sh
uv run citizenshares practice allotments mill-roof 1
uv run citizenshares practice-register configure mill-roof 1 4000
uv run citizenshares practice-register issue mill-roof 1
```

Each accepted receipt has one issue instruction. A successful close reserves shares immediately, including before the registrar is appointed. A subsequent edition deducts those reservations when it checks its published target and class cap. A new registrar cap must cover the existing exports. Replaying the same export reports zero newly issued units. The registrar checks the whole export against the remaining cap before issuing any shares.

For a holder who received ten shares, enter the balance from the fictional issuer's independent statement. After an approved three-share transfer, post the revised balances for both parties. The transfer needs two existing resident accounts.

```sh
uv run citizenshares practice-register reconcile mill-roof 1 SolarAlice 10
uv run citizenshares practice-register transfer mill-roof 1 move-01 SolarAlice SolarBen 3
uv run citizenshares practice-register reconcile mill-roof 1 SolarAlice 7
uv run citizenshares practice-register reconcile mill-roof 1 SolarBen 3
```

The receiving account can sign in to read its holding and the archived terms. Each holder can see the issuer, share class, issue date, eligible edition, the issuer's voting rights, a private complaints reference and any declared distribution. A difference from the issuer's figures places that holder's statement under review. Each new movement requires an updated issuer comparison for the accounts involved.

To reverse an erroneous transfer, supply a new instruction reference and the original instruction returned by the registrar. A full correction of an issue uses its original `issue:CS-…` reference. The register retains both entries. Existing shares must be available in the affected account.

```sh
uv run citizenshares practice-register correct mill-roof 1 correction-01 transfer:move-01
```

## Publish an issuer record

The registrar can record three kinds of fictional issuer notices. Use a fresh reference for each notice. Identical retries preserve the published record. Each command reads a JSON file.

| Kind | Required fields |
| --- | --- |
| `operating` | `published_on`, `period_start`, `period_end`, `forecast_kwh`, `actual_kwh`, `decision_ref` |
| `distribution` | `declared_on`, `per_share_minor` in euro cents |
| `meeting` | `notice_date`, `meeting_date`, `record_date`, `instructions` |

For a solar report use whole kWh for the same completed period. Reference the published, independently accepted commissioning decision for the offer edition. The public report links back to that decision.

```json
{
  "published_on": "2027-04-02",
  "period_start": "2027-03-01",
  "period_end": "2027-03-31",
  "forecast_kwh": 820,
  "actual_kwh": 794,
  "decision_ref": "commissioning-01"
}
```

Once the sample period has ended and the decision has been recorded, save the JSON as `solar-report.json` and publish it.

```sh
uv run citizenshares practice-register publish mill-roof 1 operating solar-month-01 solar-report.json
```

The dated report and meeting or distribution notices appear on the public project page. Statements identify the Village Funding Desk simulator's fictional complaints contact and the private reference to quote. The `.example` email address serves the rehearsal.

[Subscription and closing specification](specs/03-subscriptions-and-closing.md) · [Share register specification](specs/04-share-register.md) · [Reporting specification](specs/06-shareholder-reporting.md)
