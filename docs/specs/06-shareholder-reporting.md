# Shareholder records and project reporting

A signed-in resident can open **My practice shares** under **My account**. Each project with a practice offer has a public funding summary. The registrar can publish dated issuer reports, declared distributions and shareholder meetings. [Local registrar walkthrough](../practice-register.md)

## Completed sandbox tasks

- [x] **REPORT-01** Identify the resident from their signed-in session before returning private holdings. The holder route returns only that account's balances and instructions. A guest must sign in.
- [x] **REPORT-02** Show a reconciled holding's issuer, class, current units, original issue date, allotments and archived terms. Transfers and corrections appear on the affected holder's statement.
- [x] **REPORT-03** Show original commitments, the amount subsequently withdrawn, proceeds at closing and registered units separately. Withdrawals contribute zero to proceeds. Only a registrar entry changes issued units. Public responses omit account details and receipt references.
- [x] **REPORT-04** Publish dated forecast and actual solar generation in kWh for the same completed period. A report links to the accepted commissioning decision for its terms edition.
- [x] **REPORT-05** Display the issuer's declaration date and amount per share. A holder's statement states when no distribution has been declared.
- [x] **REPORT-06** Publish a formal shareholder meeting notice with the record date and issuer's instructions. The holder's archived terms supply the class voting rights.
- [x] **REPORT-07** Show the fictional Village Funding Desk complaints contact on the offer and the private holding. The statement supplies a reference to quote. A real offer requires a named, approved provider and an operational complaints channel.

**Acceptance scenario.** After ten issued shares and a three-share transfer, independent issuer balances confirm seven shares for the first resident and three for the second. A signed-out neighbor can read the aggregate ten and any published report on the project page. Gifts and projected electricity sales do not enter the share register. [Register and reporting tests](../../tests/test_practice_register.py) · [Closing totals](03-subscriptions-and-closing.md) · [Commissioning evidence](05-project-agreements.md)
