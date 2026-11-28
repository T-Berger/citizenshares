import { readFile, readdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";

const root = path.dirname(fileURLToPath(import.meta.url));
const output = path.resolve(root, "../src/citizienshares/village_map/solar-chain");
const result = await build({
  absWorkingDir: root,
  entryPoints: ["chain.mjs"],
  outfile: path.join(output, "chain.js"),
  platform: "browser",
  format: "esm",
  target: "es2022",
  bundle: true,
  minify: true,
  metafile: true,
  legalComments: "inline",
  banner: { js: "/* Mill roof solar rehearsal. Third-party licenses: /solar-chain/licenses.txt */" },
});

// Ship the license text for every dependency contributing code to the browser bundle.
const packages = new Set();
for (const bundle of Object.values(result.metafile.outputs)) {
  for (const [filename, usage] of Object.entries(bundle.inputs)) {
    const match = filename.match(/^(.*\bnode_modules\/(?:@[^/]+\/)?[^/]+)\//);
    if (match && usage.bytesInOutput) packages.add(match[1]);
  }
}
const notices = [];
for (const directory of [...packages].sort()) {
  const absolute = path.resolve(root, directory);
  const pkg = JSON.parse(await readFile(path.join(absolute, "package.json"), "utf8"));
  const source = "Unmodified package and source: https://unpkg.com/" + pkg.name + "@" + pkg.version + "/";
  const files = (await readdir(absolute)).filter((name) => /^(licen[sc]e|notice)(\.|$)/i.test(name)).sort();
  // The MPT npm release declares MPL-2.0 but omits the license text.
  if (!files.length && pkg.name === "@ethereumjs/mpt" && pkg.license === "MPL-2.0") {
    const license = await readFile(path.join(root, "licenses/MPL-2.0.txt"), "utf8");
    notices.push([pkg.name + " " + pkg.version, source, license].join("\n"));
    continue;
  }
  if (!files.length) throw new Error("Missing license for " + pkg.name);
  const contents = await Promise.all(files.map((file) => readFile(path.join(absolute, file), "utf8")));
  notices.push([pkg.name + " " + pkg.version, source, ...contents].join("\n"));
}
await writeFile(path.join(output, "licenses.txt"), notices.join("\n\n"));
