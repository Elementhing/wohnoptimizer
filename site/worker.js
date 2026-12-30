// Web Worker: führt die Python-Engine mit Pyodide aus.
importScripts("pyodide/pyodide.js");
const ready = (async () => {
  const py = await loadPyodide({ indexURL: "pyodide/" });
  const buf = await (await fetch("engine.zip")).arrayBuffer();
  py.unpackArchive(buf, "zip", { extractDir: "/engine" });
  py.runPython("import sys; sys.path.insert(0, '/engine')\nfrom wohnoptimizer.web import call");
  postMessage({ ready: true });
  return py;
})();
onmessage = async e => {
  const { id, path, body } = e.data;
  try {
    const py = await ready;
    const r = JSON.parse(py.globals.get("call")(path, JSON.stringify(body)));
    r.error ? postMessage({ id, error: r.error }) : postMessage({ id, ok: r.ok });
  } catch (ex) { postMessage({ id, error: "Rechenkern-Fehler: " + ex.message }); }
};
