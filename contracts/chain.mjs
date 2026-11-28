// Browser-local test chain. Every write sends signed bytecode or calldata in a new EVM block.
import { createBlock } from "@ethereumjs/block";
import { Hardfork, Mainnet, createCustomCommon } from "@ethereumjs/common";
import { createLegacyTx } from "@ethereumjs/tx";
import { bytesToHex, createAccount, createAddressFromPrivateKey, hexToBytes } from "@ethereumjs/util";
import { buildBlock, createVM } from "@ethereumjs/vm";
import { Interface, concat, id, sha256, toUtf8Bytes } from "ethers";
import artifacts from "../src/citizienshares/village_map/solar-chain/contracts.json" with { type: "json" };

export const TERMS_HASH = "0x07e61820bf561441faa13294660fa3d8a556abbd95fb8f79a1fc099b50cf4d04";
const EVIDENCE = "Mill roof solar commissioning report v1: the fictional array passed inverter startup and meter checks.";
const EVIDENCE_HASH = sha256(toUtf8Bytes(EVIDENCE));
const CAP = 4000; // Archived target of €100,000 at €25 per ordinary share.
const HOLDERS = ["Alder", "Willow"];
const STORAGE_KEY = "citizenshares.mill-roof.v2.chain.1";
const abi = Object.fromEntries(Object.entries(artifacts).map(([name, item]) => [name, new Interface(item.abi)]));

function newJournal() {
  return { seed: bytesToHex(crypto.getRandomValues(new Uint8Array(32))), actions: [] };
}

function validateAction(action) {
  if (!Array.isArray(action)) throw new Error("Unknown rehearsal action.");
  if (action.length === 1 && ["submit", "approve"].includes(action[0])) return;
  if (action[0] !== "issue" || action.length !== 3 || ![0, 1].includes(action[1])) {
    throw new Error("Choose one of the two fictional holders.");
  }
  if (!Number.isSafeInteger(action[2]) || action[2] < 1 || action[2] > CAP) {
    throw new Error("Enter a whole number of shares from 1 to 4,000.");
  }
}

function checkExecution(execResult, contract) {
  if (!execResult.exceptionError) return;
  const detail = abi[contract].parseError(bytesToHex(execResult.returnValue));
  throw new Error(detail?.args[0] || "The local test chain rejected the transaction.");
}

// Also used by integration tests to send signed role-specific calls directly to the contracts.
export async function deployContracts(seed, agreement = { project: "mill-roof", version: 2, terms: TERMS_HASH }, cap = CAP) {
  const common = createCustomCommon({ chainId: 31337, name: "mill-roof-rehearsal" }, Mainnet, { hardfork: Hardfork.Shanghai });
  const vm = await createVM({ common });
  const accounts = {};
  for (const role of ["Registrar", "Issuer", "Reviewer", ...HOLDERS]) {
    const key = hexToBytes(id(seed + ":" + role));
    const address = createAddressFromPrivateKey(key);
    accounts[role] = { address, key };
    await vm.stateManager.putAccount(address, createAccount({ balance: 100n * 10n ** 18n }));
  }
  let head = createBlock({
    header: { gasLimit: 10_000_000n, timestamp: 1n, stateRoot: await vm.stateManager.getStateRoot() },
  }, { common });
  const transactions = [];
  const addresses = {};

  async function mine(role, contract, data, action, to) {
    const { key, address } = accounts[role];
    const sender = await vm.stateManager.getAccount(address);
    const tx = createLegacyTx({
      to, nonce: sender.nonce, gasPrice: 2_000_000_000n, gasLimit: 2_000_000n, data,
    }, { common }).sign(key);
    const builder = await buildBlock(vm, {
      parentBlock: head,
      headerData: { timestamp: head.header.timestamp + 1n },
      blockOpts: { putBlockIntoBlockchain: false },
    });
    let result;
    try {
      result = await builder.addTransaction(tx);
      checkExecution(result.execResult, contract);
      ({ block: head } = await builder.build());
    } catch (error) {
      await builder.revert();
      throw error;
    }
    transactions.push({ action, block: Number(head.header.number), hash: bytesToHex(tx.hash()) });
    return result.createdAddress;
  }

  async function deploy(contract, role, args, label) {
    const data = concat([artifacts[contract].bytecode, abi[contract].encodeDeploy(args)]);
    addresses[contract] = await mine(role, contract, data, label);
  }
  await deploy("ShareRegister", "Registrar", [accounts.Registrar.address.toString(), cap], "Registrar deployed share register");
  await deploy("ProjectAgreement", "Issuer", [
    accounts.Issuer.address.toString(), accounts.Reviewer.address.toString(), id(agreement.project), agreement.version, agreement.terms,
  ], "Issuer deployed project agreement");

  async function send(role, contract, method, args, label) {
    const data = abi[contract].encodeFunctionData(method, args);
    await mine(role, contract, data, label, addresses[contract]);
    return { ...transactions.at(-1) };
  }
  async function read(contract, method, args = []) {
    const { execResult } = await vm.evm.runCall({
      to: addresses[contract], block: head, isStatic: true, skipNonceIncrement: true,
      data: hexToBytes(abi[contract].encodeFunctionData(method, args)),
    });
    checkExecution(execResult, contract);
    return abi[contract].decodeFunctionResult(method, execResult.returnValue)[0];
  }
  const holders = HOLDERS.map((holder) => accounts[holder].address.toString());
  async function state() {
    const balances = [];
    for (const holder of holders) balances.push(Number(await read("ShareRegister", "balanceOf", [holder])));
    return {
      cap: Number(await read("ShareRegister", "cap")),
      totalIssued: Number(await read("ShareRegister", "totalIssued")),
      balances,
      status: Number(await read("ProjectAgreement", "status")),
      termsHash: await read("ProjectAgreement", "termsHash"),
      evidenceHash: await read("ProjectAgreement", "evidenceHash"),
      evidenceDescription: EVIDENCE,
      transactions: transactions.slice().reverse().map((tx) => ({ ...tx })),
    };
  }
  async function apply(action) {
    validateAction(action);
    if (action[0] === "issue") {
      const [, holder, units] = action;
      const instruction = id("mill-roof-allotment:" + (head.header.number + 1n));
      await send("Registrar", "ShareRegister", "issue", [instruction, holders[holder], units],
        `Registrar issued ${units} ${units === 1 ? "share" : "shares"} to ${HOLDERS[holder]}`);
    } else if (action[0] === "submit") {
      await send("Issuer", "ProjectAgreement", "submit", [EVIDENCE_HASH], "Issuer submitted commissioning evidence");
    } else {
      await send("Reviewer", "ProjectAgreement", "approve", [], "Reviewer approved commissioning");
    }
  }
  return { send, read, holders, state, apply };
}

async function restore(journal) {
  // Each successful allotment consumes at least one of the 4,000 shares.
  if (!/^0x[0-9a-f]{64}$/.test(journal?.seed) || !Array.isArray(journal.actions) || journal.actions.length > CAP + 2) {
    throw new Error("Invalid rehearsal journal.");
  }
  journal.actions.forEach(validateAction);
  const machine = await deployContracts(journal.seed);
  for (const action of journal.actions) await machine.apply(action);
  return machine;
}

export async function openChain(storage = globalThis.sessionStorage, { fresh = false } = {}) {
  const raw = fresh ? null : storage.getItem(STORAGE_KEY);
  let journal;
  let machine;
  try {
    journal = raw === null ? newJournal() : JSON.parse(raw);
    machine = await restore(journal);
  } catch (error) {
    if (raw === null) throw error;
    const restoreError = new Error("This tab’s saved rehearsal could not be restored. Start a new rehearsal to reset it.", { cause: error });
    restoreError.code = "REHEARSAL_RESTORE_FAILED";
    throw restoreError;
  }
  if (raw === null) storage.setItem(STORAGE_KEY, JSON.stringify(journal));

  // Serialize VM execution and journal updates, including reads and reset.
  let pending = Promise.resolve();
  function enqueue(operation) {
    const result = pending.then(operation);
    pending = result.catch(() => {});
    return result;
  }
  function perform(action) {
    return enqueue(async () => {
      await machine.apply(action);
      const next = { seed: journal.seed, actions: [...journal.actions, action] };
      try {
        storage.setItem(STORAGE_KEY, JSON.stringify(next));
      } catch (error) {
        machine = await restore(journal);
        throw new Error("This tab could not save the transaction. Its previous state was restored.", { cause: error });
      }
      journal = next;
      return machine.state();
    });
  }
  return {
    state: () => enqueue(() => machine.state()),
    issue: (holder, units) => perform(["issue", holder, units]),
    submit: () => perform(["submit"]),
    approve: () => perform(["approve"]),
    reset: () => enqueue(async () => {
      const next = newJournal();
      const clean = await restore(next);
      storage.setItem(STORAGE_KEY, JSON.stringify(next));
      journal = next;
      machine = clean;
      return machine.state();
    }),
  };
}
