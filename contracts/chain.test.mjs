import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { id, sha256, toUtf8Bytes } from "ethers";
import { deployContracts, openChain } from "./chain.mjs";

function tabStorage() {
  const values = new Map();
  return {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
  };
}

test("issue shares, submit commissioning evidence and approve it in sequential blocks", async () => {
  const tab = tabStorage();
  const chain = await openChain(tab);
  const genesis = await chain.state();
  const terms = await readFile(new URL("../src/citizienshares/offers/mill-roof/2.json", import.meta.url));
  assert.equal(genesis.termsHash, sha256(terms));
  assert.equal(genesis.cap, 4000);
  assert.deepEqual(genesis.balances, [0, 0]);
  assert.equal(genesis.status, 0);

  await Promise.all([chain.issue(0, 10), chain.issue(1, 3)]);
  const submitted = await chain.submit();
  assert.equal(submitted.status, 1);
  assert.equal(submitted.evidenceHash, sha256(toUtf8Bytes(submitted.evidenceDescription)));
  const approved = await chain.approve();
  assert.equal(approved.status, 2);
  assert.equal(approved.totalIssued, 13);
  assert.deepEqual(approved.balances, [10, 3]);
  assert.deepEqual(approved.transactions.map((tx) => tx.block), [6, 5, 4, 3, 2, 1]);
  assert.equal(new Set(approved.transactions.map((tx) => tx.hash)).size, 6);
  for (const tx of approved.transactions) assert.match(tx.hash, /^0x[0-9a-f]{64}$/);

  const reopened = await openChain(tab);
  assert.deepEqual(await reopened.state(), approved);
  const otherTab = await openChain(tabStorage());
  const isolated = await otherTab.state();
  assert.equal(isolated.totalIssued, 0);
  assert.notEqual(isolated.transactions[0].hash, genesis.transactions[0].hash);
  const reset = await reopened.reset();
  assert.deepEqual(reset.balances, [0, 0]);
  assert.equal(reset.status, 0);
  assert.equal(reset.transactions.length, 2);
  assert.notEqual(reset.transactions[0].hash, genesis.transactions[0].hash);
  assert.deepEqual(await (await openChain(tab)).state(), reset);
});

test("share register enforces the registrar, the issue cap and idempotent instructions", async () => {
  const { holders, send, read } = await deployContracts(crypto.randomUUID());
  const ref = id("fictional instruction");
  const issue = (role, instruction, units) => send(role, "ShareRegister", "issue",
    [instruction, holders[0], units], "Test allotment");
  await assert.rejects(issue("Reviewer", ref, 4000), /Only the registrar/);
  await assert.rejects(issue("Registrar", ref, 0), /Invalid allotment/);
  await issue("Registrar", ref, 4000);
  await issue("Registrar", ref, 4000);
  await assert.rejects(issue("Registrar", ref, 1), /Instruction conflicts/);
  await assert.rejects(issue("Registrar", id("second instruction"), 1), /Issue cap exceeded/);
  assert.equal(await read("ShareRegister", "totalIssued"), 4000n);
  assert.equal(await read("ShareRegister", "balanceOf", [holders[0]]), 4000n);
  assert.equal(await read("ProjectAgreement", "status"), 0n);
});

test("only the issuer can submit and a separate reviewer can approve the pending milestone once", async () => {
  const { send, read } = await deployContracts(crypto.randomUUID());
  const submit = (role, evidence) => send(role, "ProjectAgreement", "submit", [evidence], "Submit");
  const approve = (role) => send(role, "ProjectAgreement", "approve", [], "Approve");
  const evidence = id("fictional inspection report");
  await assert.rejects(approve("Reviewer"), /No pending evidence/);
  await assert.rejects(submit("Reviewer", evidence), /Only the issuer/);
  await assert.rejects(submit("Issuer", "0x" + "00".repeat(32)), /Missing evidence/);
  await submit("Issuer", evidence);
  await assert.rejects(submit("Issuer", evidence), /already submitted/);
  await assert.rejects(approve("Issuer"), /Only the reviewer/);
  assert.equal(await read("ProjectAgreement", "status"), 1n);
  await approve("Reviewer");
  await assert.rejects(approve("Reviewer"), /No pending evidence/);
  assert.equal(await read("ProjectAgreement", "status"), 2n);
  assert.equal(await read("ShareRegister", "totalIssued"), 0n);
});

test("invalid actions and storage failures preserve the last confirmed state", async () => {
  const tab = tabStorage();
  const chain = await openChain(tab);
  const initial = await chain.state();
  await assert.rejects(chain.issue(2, 1), /fictional holders/);
  await assert.rejects(chain.issue(0, 1.5), /whole number/);
  await assert.rejects(chain.approve(), /No pending evidence/);
  const save = tab.setItem;
  tab.setItem = () => { throw new Error("Storage is full"); };
  await assert.rejects(chain.issue(0, 5), /previous state was restored/);
  assert.deepEqual(await chain.state(), initial);
  tab.setItem = save;
  const success = await chain.issue(0, 6);
  assert.equal(success.totalIssued, 6);
  assert.deepEqual(await (await openChain(tab)).state(), success);
});

test("an unreadable tab journal remains available until explicitly reset", async () => {
  const tab = tabStorage();
  const key = "citizenshares.mill-roof.v2.chain.1";
  tab.setItem(key, "{bad");
  await assert.rejects(openChain(tab), { code: "REHEARSAL_RESTORE_FAILED" });
  assert.equal(tab.getItem(key), "{bad");
  const recovered = await openChain(tab, { fresh: true });
  assert.equal((await recovered.state()).totalIssued, 0);
});

test("registrar transfers and linked corrections preserve balances and replay once", async () => {
  const { holders, send, read } = await deployContracts(crypto.randomUUID());
  const [a,b] = holders;
  const first = id("original practice allotment");
  await send("Registrar","ShareRegister","issue",[first,a,10],"issue");
  const move = [id("approved movement"),a,b,3];
  await assert.rejects(send("Issuer","ShareRegister","move",move,"move"),/registrar/);
  await send("Registrar","ShareRegister","move",move,"move");
  await send("Registrar","ShareRegister","move",move,"replay");
  assert.equal(await read("ShareRegister","balanceOf",[a]),7n);
  assert.equal(await read("ShareRegister","balanceOf",[b]),3n);
  await assert.rejects(send("Registrar","ShareRegister","move",[id("oversell"),a,b,8],"move"),/Insufficient/);
  const correction = [id("signed correction"),first,9];
  await send("Registrar","ShareRegister","correctIssue",correction,"correct");
  await send("Registrar","ShareRegister","correctIssue",correction,"replay");
  assert.equal(await read("ShareRegister","totalIssued"),9n);
  assert.equal(await read("ShareRegister","balanceOf",[a]),6n);
  assert.equal(await read("ShareRegister","corrected",[first]),true);
});

test("agreement preserves returned evidence, earlier terms and disputed decisions", async () => {
  const {send, read} = await deployContracts(crypto.randomUUID());
  const call = (role,method,...args) => send(role,"ProjectAgreement",method,args,method);
  const v2 = await read("ProjectAgreement","terms",[2]);
  await assert.rejects(call("Issuer","submitFor",1,id("missing version")),/superseded terms/);
  await call("Issuer","submitFor",2,id("draft report"));
  await call("Reviewer","decide",id("first review"),false,id("meter reading missing"));
  await call("Issuer","submitFor",2,id("revised inspection"));
  await call("Reviewer","decide",id("second review"),true,id("accepted"));
  await call("Issuer","dispute",id("second review"),id("calibration query"));
  await call("Reviewer","resolve",id("second review"),id("calibration confirmed"));
  await call("Issuer","amend",2,3,id("amended terms"));
  assert.equal(await read("ProjectAgreement","terms",[2]),v2);
  assert.equal(await read("ProjectAgreement","disputes",[id("second review")]),2n);
  assert.equal(await read("ProjectAgreement","terms",[3]),id("amended terms"));
  assert.equal(await read("ShareRegister","totalIssued"),0n);
});
