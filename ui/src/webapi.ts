// Browser-Version (GitHub Pages): Die Engine läuft per Pyodide in einem Web Worker, Projekte liegen im localStorage.
const KEY = "wohnoptimizer.projekte";
const read = (): any[] => { try { return JSON.parse(localStorage.getItem(KEY) || "[]"); } catch { return []; } };
const write = (l: any[]) => { try { localStorage.setItem(KEY, JSON.stringify(l)); } catch { throw new Error("Speicher des Browsers voll oder gesperrt."); } };

let worker: Worker | null = null, nextId = 1;
const pending = new Map<number, { ok: (v: any) => void; err: (e: Error) => void }>();
function engine(path: string, body: unknown): Promise<any> {
  if (!worker) {
    worker = new Worker("worker.js");
    worker.onmessage = e => {
      if (e.data.ready) { document.getElementById("boot")?.remove(); return; }
      const p = pending.get(e.data.id); if (!p) return; pending.delete(e.data.id);
      e.data.error ? p.err(new Error(e.data.error)) : p.ok(e.data.ok);
    };
    worker.onerror = () => { for (const p of pending.values()) p.err(new Error("Rechenkern konnte nicht geladen werden.")); pending.clear(); };
  }
  return new Promise((ok, err) => { const id = nextId++; pending.set(id, { ok, err }); worker!.postMessage({ id, path, body }); });
}

export async function staticApi(path: string, b: any): Promise<any> {
  const l = read();
  if (path === "liste") return l.map(p => ({ id: p.id, name: p.name, geaendert: p.geaendert })).sort((a, c) => c.geaendert.localeCompare(a.geaendert));
  if (path === "laden") { const p = l.find(x => x.id === b.id); if (!p) throw new Error("Projekt nicht gefunden."); return p.doc; }
  if (path === "speichern") {
    const now = new Date().toISOString(), name = b.doc?.name || "Unbenannt";
    let p = b.id ? l.find(x => x.id === b.id) : null;
    if (p) Object.assign(p, { name, doc: b.doc, geaendert: now });
    else { p = { id: Math.max(0, ...l.map(x => x.id)) + 1, name, doc: b.doc, geaendert: now }; l.push(p); }
    write(l); return { id: p.id };
  }
  if (path === "loeschen") { write(l.filter(x => x.id !== b.id)); return {}; }
  return engine(path, b);
}
