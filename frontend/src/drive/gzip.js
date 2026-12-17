import { api } from "../api";

// JSON -> gzip bytes (2-min batch ~1 MB JSON -> ~0.2 MB). Null if the browser cannot gzip.
export async function gzipJson(obj) {
  if (typeof CompressionStream === "undefined") return null;
  const stream = new Response(JSON.stringify(obj)).body.pipeThrough(new CompressionStream("gzip"));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

export async function sendBatch(tripId, batch) {
  const path = `/trips/${tripId}/batches`;
  const bytes = await gzipJson(batch);
  if (!bytes) return api(path, { method: "POST", body: batch });
  return api(path, {
    method: "POST",
    raw: true,
    body: bytes,
    headers: { "Content-Type": "application/json", "Content-Encoding": "gzip" },
  });
}
