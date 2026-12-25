import { copyFile, mkdir, readFile, readdir, writeFile } from "node:fs/promises";

const types = { html: "text/html; charset=utf-8", css: "text/css; charset=utf-8", mjs: "text/javascript; charset=utf-8", svg: "image/svg+xml" };
const contents = {};
for (const name of await readdir("web")) {
  const type = types[name.split(".").at(-1)];
  if (type) contents["/" + name] = [type, await readFile("web/" + name, "utf8")];
}
// Bundle application modules and assets into the standard single Worker entrypoint.
const chunks = (await Promise.all(["web/model.mjs", "web/directory.mjs", "web/market-data.mjs", "worker/collect.mjs", "worker/heatmap.mjs", "worker/index.mjs"].map(path => readFile(path, "utf8"))))
  // Git on Windows can check these files out with CRLF line endings.
  .map(source => source.replace(/^import[^;]+;\r?\n/gm, ""));
await mkdir("dist/server", { recursive: true });
await mkdir("dist/.openai", { recursive: true });
await copyFile(".openai/hosting.json", "dist/.openai/hosting.json");
const archivedNifty = JSON.parse(await readFile("worker/nifty-snapshot.json", "utf8"));
const archivedTrends = JSON.parse(await readFile("worker/trend-snapshot.json", "utf8"));
await writeFile("dist/server/index.js", "const assets = " + JSON.stringify(contents) +
  ";\nconst archivedNifty = " + JSON.stringify(archivedNifty) +
  ";\nconst archivedTrends = " + JSON.stringify(archivedTrends) + ";\n" + chunks.join("\n"));
