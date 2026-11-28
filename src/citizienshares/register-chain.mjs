// Reproduce authoritative registrar instructions on the isolated local EVM.
import { createHmac } from "node:crypto";
import { readFileSync } from "node:fs";
import { deployContracts } from "./village_map/solar-chain/chain.js";

try {
  const input = JSON.parse(readFileSync(0, "utf8"));
  const digest = (domain, text) => createHmac("sha256", input.seed).update(domain + ":" + text).digest("hex");
  const holder = id => "0x" + digest("holder", id).slice(-40);
  const instruction = ref => "0x" + digest("instruction", ref);
  const chain = await deployContracts(input.seed, undefined, input.cap);
  const result = {receipts:[], balances:{}, issued:0};
  for (const entry of input.entries) {
    const key = instruction(entry.instruction);
    let method, args;
    if (entry.kind === "issue") {
      method = "issue"; args = [key, holder(entry.destination), entry.units];
    } else if (entry.kind === "transfer") {
      method = "move"; args = [key, holder(entry.source), holder(entry.destination), entry.units];
    } else if (entry.kind === "correction" && entry.destination === null) {
      method = "correctIssue"; args = [key, instruction(entry.corrects), 0];
    } else if (entry.kind === "correction") {
      method = "correctTransfer"; args = [key, instruction(entry.corrects)];
    } else throw Error("Unknown register entry.");
    const tx = await chain.send("Registrar", "ShareRegister", method, args, key);
    if (entry.tx_hash && entry.tx_hash !== tx.hash) throw Error("Recorded register transaction differs.");
    if (!entry.tx_hash) result.receipts.push({id:entry.id, hash:tx.hash, block:tx.block});
  }
  for (const user of input.holders) {
    result.balances[user] = Number(await chain.read("ShareRegister","balanceOf",[holder(user)]));
  }
  result.issued = Number(await chain.read("ShareRegister","totalIssued"));
  process.stdout.write(JSON.stringify(result));
} catch (error) {
  console.error(error.message);
  process.exitCode=1;
}
