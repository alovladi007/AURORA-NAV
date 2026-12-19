import { readFileSync, statSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { AuroraNav } from "./aurora.mjs";
export const example = { fixEvery: 15, noise: 4, drop: 80, current: 0.25, seed: 22, process: 0.01 };
export const run = (input) => AuroraNav.drift(input);
if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const path = process.argv[2];
  if (path && statSync(path).size > 8000000) throw Error("Use a project under 8 MB.");
  const file = path
    ? JSON.parse(readFileSync(path, "utf8"))
    : { format: "polytechnic-experiment/1", engine: "aurora", input: example };
  if (file.format !== "polytechnic-experiment/1" || file.engine !== "aurora")
    throw Error("Select a Surface drifter tracking experiment.");
  console.log(JSON.stringify({ format: "polytechnic-result/1", engine: file.engine, output: run(file.input) }));
}
