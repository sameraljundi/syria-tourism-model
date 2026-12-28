/* Start the server's own Python engine inside this device, and answer with it.
   Used by the web worker below the page, and by tests/test_phone_engine.py through Node.js. */

const APP_DIR = "/app";
const PACK_PATH = `${APP_DIR}/data/offline_pack/syria_tourism_offline.sqlite`;

/* `wheels`, `engineZip` and `pack` are Uint8Arrays. Gives a function (message, dialect, governorate) -> reply. */
export async function startEngine({ loadPyodide, indexURL, wheels, engineZip, pack }) {
  const python = await loadPyodide({ indexURL });
  const sitePackages = python.runPython("import site; site.getsitepackages()[0]");
  for (const wheel of wheels) python.unpackArchive(wheel, "whl", { extractDir: sitePackages });
  python.FS.mkdirTree(PACK_PATH.slice(0, PACK_PATH.lastIndexOf("/")));
  python.unpackArchive(engineZip, "zip", { extractDir: APP_DIR });
  python.FS.writeFile(PACK_PATH, pack);
  const reply = python.runPython(`
import json, sys
sys.path.insert(0, "${APP_DIR}")
from web.chat_service import SyriaChatService

_service = SyriaChatService(enable_llm=False, llama_server_url="", model_writes_answers=False)

def _reply(message, dialect, governorate):
    return json.dumps(_service.reply(message, dialect=dialect, context_governorate=governorate or None), ensure_ascii=False)

_reply
`);
  return (message, dialect, governorate) => JSON.parse(reply(message, dialect, governorate || ""));
}
