# Share register and allotments

The fictional share register accepts the eligible orders from a successful [practice close](03-subscriptions-and-closing.md). The registrar records private instructions against resident accounts. Each issue, transfer and correction replays the private instructions on an in-process EVM. The registrar compares the contract balances to its own book before committing. A real issuer would need an ownership register recognized in its launch jurisdiction. [Local registrar walkthrough](../practice-register.md) · [ShareRegister.sol](../../contracts/solidity/ShareRegister.sol)

## Completed sandbox tasks

- [x] **SHARE-01** Configure one share class with a fixed maximum issue and a designated registrar. Its cap applies across all terms editions of the offer. A fresh class has zero outstanding units.
- [x] **SHARE-02** Issue the closed export to its fictional holders. Ten eligible units produce ten issued shares. An incorrect registrar credential or an export above the remaining cap leaves the balances intact.
- [x] **SHARE-03** Assign the original receipt a stable issuance instruction. Exact retries issue zero additional shares. Conflicting instruction data is rejected.
- [x] **SHARE-04** Record a registrar-approved transfer between two existing accounts. A three-share move preserves the total issued. The source must hold the requested units from that offer edition.
- [x] **SHARE-05** Correct an erroneous instruction using a new reference to the original. The private register reverses the original movement in full. Both entries remain in its history. A repeated correction leaves the same balances.
- [x] **SHARE-06** Compare each holder's class balance with the fictional issuer's independent statement. A mismatch withholds confirmation for that holder. The public project page shows aggregate figures.

**Acceptance scenario.** The private register and reporting tests close a ten-share subscription, deliver it twice and move three units to a second holder. They verify the seven- and three-share statements, a cap across editions, role checks, correction replay and the public total of ten. The closing tests verify that a withdrawn receipt has no allotment. [Register tests](../../tests/test_practice_register.py) · [Closing tests](../../tests/test_practice_closing.py) · [Contract tests](../../contracts/chain.test.mjs)
