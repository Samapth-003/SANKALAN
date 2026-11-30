import { collectData } from "./collect.mjs";
import { assets } from "./assets.mjs";

let recent;

async function data(force) {
  if (!force && recent && Date.now() - recent.timestamp < 45_000) return recent.value;
  const value = await collectData();
  recent = { value, timestamp: Date.now() };
  return value;
}

export default {
  async fetch(request) {
    const url = new URL(request.url);
    const path = url.pathname;
    if (request.method !== "GET" && request.method !== "HEAD") return new Response("Method not allowed", { status: 405 });
    if (path === "/api/market") {
      const force = url.searchParams.has("refresh");
      return Response.json(await data(force), { headers: { "Cache-Control": force ? "no-store" : "private, max-age=30" } });
    }
    const asset = assets[path === "/" ? "/index.html" : path];
    if (!Array.isArray(asset)) return new Response("Not found", { status: 404 });
    const [type, body] = asset;
    return new Response(request.method === "HEAD" ? null : body, { headers: {
      "Content-Type": type,
      "Cache-Control": "private, no-cache",
      "X-Content-Type-Options": "nosniff",
      "Referrer-Policy": "strict-origin-when-cross-origin"
    } });
  }
};
