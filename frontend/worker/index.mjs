import { collectData, collectHistory } from "./collect.mjs";
import { collectNiftyHeatmap, indexHeatmap } from "./heatmap.mjs";
import { assets } from "./assets.mjs";

let recent;
let historyCache;
let heatmapCache;

async function history(force) {
  if (!force && historyCache && Date.now() - historyCache.at < 15 * 60_000) return historyCache.value;
  const value = await collectHistory();
  const previous = historyCache?.value;
  const merge = (stored, earlier, fetched) => {
    const observations = new Map(stored.points.map(([date, point]) => [date, { date, value: point, url: stored.url }]));
    for (const point of [...(earlier ?? []), ...fetched]) observations.set(point.date, point);
    const latest = [...observations.values()].sort((a, b) => a.date.localeCompare(b.date));
    const cutoff = Date.parse(latest.at(-1).date) - 370 * 86_400_000;
    return latest.filter(point => Date.parse(point.date) >= cutoff);
  };
  value.brent = merge(archivedTrends.brent, previous?.brent, value.brent);
  for (const [term, points] of Object.entries(value.treasury)) {
    value.treasury[term] = merge(archivedTrends.treasury[term], previous?.treasury[term], points);
  }
  if (value.brent.length || Object.values(value.treasury).some(series => series.length)) {
    historyCache = { value, at: Date.now() };
  }
  return value;
}

async function heatmap(force) {
  if (!force && heatmapCache && Date.now() - heatmapCache.at < 5 * 60_000) return heatmapCache.value;
  const companies = archivedNifty.companies.map(([symbol, name, sector, close, change]) => ({ symbol, name, sector, close, change }));
  const archive = { ...archivedNifty, companies, saved: true };
  const previous = heatmapCache?.value ?? archive;
  const upstream = await collectNiftyHeatmap().catch(() => null);
  const value = upstream && upstream.date >= previous.date ? upstream : { ...previous, saved: true };
  heatmapCache = { value, at: Date.now() };
  return value;
}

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
    if (path === "/api/history") {
      const force = url.searchParams.has("refresh");
      return Response.json(await history(force), { headers: { "Cache-Control": force ? "no-store" : "private, max-age=300" } });
    }
    const index = path.match(/^\/api\/heatmap\/(nifty500|nifty50|sensex30)$/)?.[1];
    if (index) {
      const snapshot = await heatmap(url.searchParams.has("refresh"));
      return Response.json(indexHeatmap(snapshot, index), { headers: { "Cache-Control": "private, no-store" } });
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
