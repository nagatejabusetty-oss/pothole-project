// Every intervalMs: close the current batch, queue it, upload everything waiting.
export function startLoop(recorder, uploader, intervalMs = 120_000, onTick = () => {}) {
  const id = setInterval(() => {
    const b = recorder.take(Date.now());
    if (b) uploader.enqueue(b);
    uploader.flush().then(onTick);
  }, intervalMs);
  return () => clearInterval(id);
}
