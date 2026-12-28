/* Runs the answer engine off the page's own thread, so the page never freezes while Python starts. */
import { startEngine } from "./phone_engine_core.js";

let answer = null;

async function start({ runtime, engineZip, pack }) {
  const { loadPyodide } = await import(`${runtime.base_url}pyodide.mjs`);
  const wheels = await Promise.all(
    runtime.files
      .filter((name) => name.endsWith(".whl"))
      .map(async (name) => new Uint8Array(await (await fetch(runtime.base_url + name)).arrayBuffer()))
  );
  answer = await startEngine({
    loadPyodide,
    indexURL: runtime.base_url,
    wheels,
    engineZip: new Uint8Array(engineZip),
    pack: new Uint8Array(pack)
  });
}

self.onmessage = async ({ data }) => {
  try {
    if (data.type === "start") {
      await start(data);
      self.postMessage({ id: data.id });
    } else {
      self.postMessage({ id: data.id, result: answer(data.message, data.dialect, data.governorate) });
    }
  } catch (error) {
    self.postMessage({ id: data.id, error: String(error) });
  }
};
