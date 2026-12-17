// Upload queue for ONE trip. Every batch gets the next seq once; a failed upload stays in the
// queue and is retried with the SAME seq (the server ignores a repeat). Saved in localStorage,
// so a page reload never reuses or skips a seq.
const key = (tripId) => `upload:${tripId}`;

// The server will never accept these, so retrying is useless.
const permanent = (status) => status >= 400 && status < 500 && ![401, 408, 429].includes(status);

export class Uploader {
  constructor(tripId, send) {
    this.tripId = tripId;
    this.send = send;
    const saved = JSON.parse(localStorage.getItem(key(tripId)) || "null");
    this.s = saved ?? { next: 1, queue: [], sent: 0, dropped: 0 };
    this.lastError = null;
    this.lastOkAt = null;
    this.running = null;
  }

  save() {
    try {
      localStorage.setItem(key(this.tripId), JSON.stringify(this.s));
    } catch {
      // storage full: keep the queue in memory only
    }
  }

  enqueue(batch) {
    this.s.queue.push({ seq: this.s.next++, ...batch });
    this.save();
  }

  flush() {
    this.running ??= this.#flush().finally(() => (this.running = null));
    return this.running;
  }

  async #flush() {
    while (this.s.queue.length) {
      const b = this.s.queue[0];
      try {
        await this.send(b);
        this.s.sent += 1;
        this.lastError = null;
        this.lastOkAt = Date.now();
      } catch (e) {
        this.lastError = e.message;
        if (!permanent(e.status)) return; // keep it, try again next time
        this.s.dropped += 1;
      }
      this.s.queue.shift();
      this.save();
    }
  }

  stats() {
    return { sent: this.s.sent, waiting: this.s.queue.length, dropped: this.s.dropped, lastError: this.lastError, lastOkAt: this.lastOkAt };
  }

  clear() {
    localStorage.removeItem(key(this.tripId));
  }
}
