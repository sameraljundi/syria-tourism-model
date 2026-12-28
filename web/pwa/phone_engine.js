/* Full answers without a connection: downloads the engine once, then runs it in a web worker.
   The answers are the same as the server's, because it is the same code (see web/phone_engine.py). */

const PYTHON_CACHE = "syria-tourism-python";
const START_TIMEOUT_MS = 60000;
const REPLY_TIMEOUT_MS = 20000;

export class PhoneEngine {
  constructor(idbPutFn, idbGetFn) {
    this.idbPut = idbPutFn;
    this.idbGet = idbGetFn;
    this.worker = null;
    this.starting = null;
    this.started = false;
    this.waiting = new Map();
    this.lastId = 0;
  }

  /* Store the Python runtime and the engine on this device. Gives false when the server or browser cannot do it. */
  async download() {
    if (typeof caches === "undefined" || typeof Worker === "undefined") return false;
    const res = await fetch("/api/pack/phone-engine");
    const { runtime } = res.ok ? await res.json() : {};
    if (!runtime) return false;
    const engine = await fetch("/api/pack/phone-engine.zip");
    if (!engine.ok) return false;

    const cache = await caches.open(PYTHON_CACHE);
    const urls = runtime.files.map((name) => runtime.base_url + name);
    for (const url of urls) {
      if (!(await cache.match(url))) await cache.add(url);
    }
    await this.idbPut("binary_packs", {
      id: "phone_engine",
      updatedAt: new Date().toISOString(),
      runtime,
      bytes: await engine.arrayBuffer()
    });
    for (const old of await cache.keys()) {
      if (!urls.includes(new URL(old.url).pathname)) await cache.delete(old);
    }
    this.stop();
    return true;
  }

  async isDownloaded() {
    return Boolean((await this.idbGet("binary_packs", "phone_engine")) && (await this.idbGet("binary_packs", "syria_sqlite")));
  }

  /* Start Python. Takes a few seconds the first time; later calls return at once. */
  start() {
    if (!this.starting) {
      this.starting = this._start().catch((error) => {
        this.stop();
        throw error;
      });
    }
    return this.starting;
  }

  async _start() {
    const engine = await this.idbGet("binary_packs", "phone_engine");
    const pack = await this.idbGet("binary_packs", "syria_sqlite");
    if (!engine || !pack) throw new Error("The phone engine is not downloaded");
    this.worker = new Worker("/static/phone_engine_worker.js", { type: "module" });
    this.worker.onmessage = ({ data }) => this._settle(data);
    this.worker.onerror = () => this.stop();
    await this._ask({ type: "start", runtime: engine.runtime, engineZip: engine.bytes, pack: pack.bytes }, START_TIMEOUT_MS);
    this.started = true;
  }

  /* The same object that the server's /api/chat returns. Throws when the engine is not on this device. */
  async reply(message, dialect, governorate) {
    await this.start();
    return this._ask({ type: "reply", message, dialect, governorate }, REPLY_TIMEOUT_MS);
  }

  stop() {
    if (this.worker) this.worker.terminate();
    this.worker = null;
    this.starting = null;
    this.started = false;
    for (const id of [...this.waiting.keys()]) this._settle({ id, error: "The phone engine stopped" });
  }

  _ask(request, timeoutMs) {
    const id = ++this.lastId;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => this.stop(), timeoutMs);
      this.waiting.set(id, { resolve, reject, timer });
      this.worker.postMessage({ ...request, id });
    });
  }

  _settle({ id, result, error }) {
    const waiter = this.waiting.get(id);
    if (!waiter) return;
    this.waiting.delete(id);
    clearTimeout(waiter.timer);
    if (error) waiter.reject(new Error(error));
    else waiter.resolve(result);
  }
}
