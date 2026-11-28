import { readFile, writeFile } from "node:fs/promises";
import solc from "solc";

const contractNames = ["ShareRegister", "ProjectAgreement"];
const artifactFile = new URL(
  "../src/citizienshares/village_map/solar-chain/contracts.json",
  import.meta.url,
);
const check = process.argv[2] === "--check";
if (process.argv.length !== (check ? 3 : 2)) {
  throw new Error("Usage: node contracts/compile.mjs [--check]");
}
if (!solc.version().startsWith("0.8.30+commit.73712a01.")) {
  throw new Error(`Expected solc 0.8.30 (73712a01), found ${solc.version()}`);
}

const sources = {};
for (const name of contractNames) {
  const filename = `${name}.sol`;
  const file = new URL(`./solidity/${filename}`, import.meta.url);
  sources[filename] = { content: await readFile(file, "utf8") };
}

const compiled = JSON.parse(solc.compile(JSON.stringify({
  language: "Solidity",
  sources,
  settings: {
    evmVersion: "shanghai",
    optimizer: { enabled: true, runs: 200 },
    outputSelection: { "*": { "*": ["abi", "evm.bytecode.object"] } },
  },
})));
for (const diagnostic of compiled.errors ?? []) {
  console.error(diagnostic.formattedMessage);
}
if (compiled.errors?.some(({ severity }) => severity === "error")) {
  throw new Error("Contract compilation failed");
}

const artifacts = {};
for (const name of contractNames) {
  const { abi, evm } = compiled.contracts[`${name}.sol`][name];
  artifacts[name] = { abi, bytecode: `0x${evm.bytecode.object}` };
}
const serialized = JSON.stringify(artifacts, null, 2) + "\n";
if (check) {
  if (await readFile(artifactFile, "utf8") !== serialized) {
    throw new Error("Compiled contracts differ. Run node contracts/compile.mjs to rebuild.");
  }
} else {
  await writeFile(artifactFile, serialized);
}
