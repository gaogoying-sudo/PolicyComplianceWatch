import { readFileSync, readdirSync, statSync } from "node:fs";
import { resolve } from "node:path";

const root = resolve(import.meta.dirname, "..");
const dist = resolve(root, "dist");
const html = readFileSync(resolve(dist, "index.html"), "utf8");
const entryMatch = html.match(/<script[^>]+src="\/assets\/([^"?]+\.js)"/);

if (!entryMatch) throw new Error("bundle_entry_script_not_found");

const entryFile = entryMatch[1];
const assets = readdirSync(resolve(dist, "assets"))
  .filter((name) => name.endsWith(".js"))
  .map((name) => ({ name, bytes: statSync(resolve(dist, "assets", name)).size }));
const entry = assets.find(({ name }) => name === entryFile);

if (!entry) throw new Error("bundle_entry_asset_not_found");

const entryBudgetBytes = 320 * 1024;
const featureChunks = assets.filter(
  ({ name, bytes }) => name !== entry.name && bytes >= 4 * 1024,
);
const summary = {
  schema: "compliance-watch-bundle-budget/v1",
  entry_file: entry.name,
  entry_bytes: entry.bytes,
  entry_budget_bytes: entryBudgetBytes,
  feature_chunk_count: featureChunks.length,
  total_js_bytes: assets.reduce((total, item) => total + item.bytes, 0),
};

if (entry.bytes > entryBudgetBytes) {
  throw new Error(`bundle_entry_budget_exceeded:${JSON.stringify(summary)}`);
}
if (featureChunks.length < 6) {
  throw new Error(`bundle_feature_chunks_missing:${JSON.stringify(summary)}`);
}

process.stdout.write(`${JSON.stringify(summary)}\n`);
