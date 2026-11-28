// Replay the private local chain and return the receipt of the last accepted transition.
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { deployContracts } from "./village_map/solar-chain/chain.js";

const hash = text => "0x" + createHash("sha256").update(text).digest("hex");
try {
  const {seed, project, version, terms, entries} = JSON.parse(readFileSync(0, "utf8"));
  const chain = await deployContracts(seed, {project, version, terms});
  let active = version;
  let last;
  for (const entry of entries) {
    const {reference, kind, role, reason} = entry;
    let method, args;
    switch (kind) {
      case "amend":
        method = "amend"; args = [active, entry.version, entry.terms_hash]; active = entry.version;
        break;
      case "submit":
        method = "submitFor"; args = [entry.version, "0x" + entry.evidence];
        break;
      case "accept":
      case "return":
        if (entry.version !== active) throw Error("Review the current submission’s terms.");
        method = "decide"; args = [hash(reference), kind === "accept", hash(reason)];
        break;
      case "dispute":
      case "resolve":
        method = kind; args = [hash(entry.subject), hash(reason)];
        break;
      default: throw Error("Unknown agreement action.");
    }
    last = await chain.send(role, "ProjectAgreement", method, args, reference);
    if (entry.transaction && last.hash !== entry.transaction) throw Error("Archived chain receipt mismatch.");
  }
  process.stdout.write(JSON.stringify(last));
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
