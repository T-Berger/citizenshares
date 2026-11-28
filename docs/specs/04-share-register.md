# Share register and allotments

A shareholder should be able to trace an allotment to the issuer’s register. Prototype a share-register smart contract on a local chain with invented holders. For the pilot, the issuer’s legally recognized register determines ownership. Keep identities, payment references and signed instructions in restricted records. [EU launch brief](../eu-launch.md)

**Start with** one fictional ordinary share class and a registrar role. The contract can be tested with fixture instructions. Integration uses a reconciled close from [Subscriptions and closing](03-subscriptions-and-closing.md).

## Subtasks

- [ ] **SHARE-01** Configure one share class with a maximum issue and a designated registrar. A fresh deployment reports the expected cap, registrar and zero outstanding units.
- [ ] **SHARE-02** Implement allotment from a registrar instruction. Issuing ten units increases both the holder’s balance and outstanding units by ten. An unauthorized call or an issue above the cap changes neither.
- [ ] **SHARE-03** Deduplicate each allotment by its instruction reference. Delivering the same instruction twice leaves one register entry. A conflicting reuse of the reference surfaces an error.
- [ ] **SHARE-04** Record a permitted registrar-approved transfer. Moving three of ten shares leaves balances of seven and three. A transfer beyond the available balance fails.
- [ ] **SHARE-05** Append a correction with a reference to the entry being corrected. The history retains the original and the corrected balances still satisfy the cap.
- [ ] **SHARE-06** Compare balances by holder and class against a fictional issuer register. Report a mismatch on the affected holding and withhold its confirmation until reconciled.

**Acceptance.** Close one subscription, deliver its allotment instruction twice and transfer three shares. Both registers agree on ten outstanding units. A withdrawn subscription has no allotment. [Shareholder reporting](06-shareholder-reporting.md) can now display each confirmed holding.
