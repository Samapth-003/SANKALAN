import { createServer } from "node:http";
import { Readable } from "node:stream";
import "./build.mjs";
const { default: worker } = await import("../dist/server/index.js");

const portArg = process.argv.indexOf("--port");
const port = Number(portArg > 0 ? process.argv[portArg + 1] : process.env.PORT || 4173);
createServer(async (req, res) => {
  try {
    const response = await worker.fetch(new Request(new URL(req.url, "http://localhost:" + port), { method: req.method, headers: req.headers }));
    res.writeHead(response.status, Object.fromEntries(response.headers));
    if (!response.body) res.end();
    else Readable.fromWeb(response.body).pipe(res);
  } catch {
    res.writeHead(500).end("Server error");
  }
}).listen(port, "0.0.0.0");
