// Runs the project's Python scoring code with Pyodide, which is Python built for browsers.
// Only what scoring needs. Asking for "xgboost" by name would also fetch SciPy and more,
// which doubles the download (see demo/browser.py).
const PACKAGES = ["numpy", "six", "python-dateutil", "pandas", "xgboost"];
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";

type Answer = (name: string, options: string, body: Uint8Array) => { toJs(): [number, Uint8Array]; destroy(): void };
const send = (message: object) => (self as unknown as Worker).postMessage(message);

const CORE = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip"];
const TOTAL = 24e6; // bytes after unpacking, only for the percentage
const STALLED = 8_000; // milliseconds without any data
const ATTEMPTS = 4;
let received = 0;

/** Download a file. A download that stops moving is started again, not waited for. */
async function fetchBytes(url: string): Promise<ArrayBuffer> {
  for (let attempt = 1; ; attempt++) {
    const stop = new AbortController();
    let timer = setTimeout(() => stop.abort(), STALLED);
    let size = 0;
    try {
      const reply = await fetch(url, { signal: stop.signal });
      if (!reply.ok) throw new Error(`${url}: ${reply.status}`);
      const parts: BlobPart[] = [];
      const reader = reply.body!.getReader();
      for (let part = await reader.read(); !part.done; part = await reader.read()) {
        clearTimeout(timer);
        timer = setTimeout(() => stop.abort(), STALLED);
        parts.push(part.value);
        size += part.value.length;
        received += part.value.length;
        send({ loading: `Getting ready… ${Math.min(99, Math.floor((received / TOTAL) * 100))}%` });
      }
      return await new Blob(parts).arrayBuffer();
    } catch (error) {
      received -= size;
      if (attempt === ATTEMPTS) throw error;
    } finally {
      clearTimeout(timer);
    }
  }
}

async function start(files: string): Promise<Answer> {
  send({ loading: "Getting ready…" });
  const list = new TextDecoder().decode(await fetchBytes(`${PYODIDE}pyodide-lock.json`));
  const packages = PACKAGES.map((name) => PYODIDE + JSON.parse(list).packages[name].file_name);
  const names = ["python.zip", "model.json", "about.json"];
  // Pyodide has no protection against stalled downloads. So fetch its files here first,
  // and it then finds them in the browser's cache.
  const [zip, ...model] = await Promise.all([
    ...names.map((name) => files + name), ...CORE.map((name) => PYODIDE + name), ...packages,
  ].map(fetchBytes)).then((all) => all.slice(0, names.length));

  send({ loading: "Starting the model…" });
  const { loadPyodide } = await import(/* @vite-ignore */ `${PYODIDE}pyodide.mjs`);
  const py = await loadPyodide({ indexURL: PYODIDE });
  await py.loadPackage(packages, { messageCallback: () => {} });
  py.unpackArchive(zip, "zip", { extractDir: "/app" });
  model.forEach((data, i) => py.FS.writeFile(`/app/${names[i + 1]}`, new Uint8Array(data)));
  const answer = await py.runPythonAsync(`
import json, sys
sys.path.insert(0, "/app")
from demo.browser import answer, load
scorer = load("/app")
lambda name, options, body: answer(scorer, name, json.loads(options), body.to_bytes())
`);
  send({ loading: "" });
  return answer;
}

let ready: Promise<Answer>;
self.onmessage = async ({ data }) => {
  try {
    if (data.files) { ready = start(data.files); await ready; return; }
    const reply = (await ready)(data.name, JSON.stringify(data.options), data.body);
    const [status, content] = reply.toJs();
    reply.destroy();
    send({ id: data.id, status, content });
  } catch (error) {
    send({ failed: String(error) });
  }
};
