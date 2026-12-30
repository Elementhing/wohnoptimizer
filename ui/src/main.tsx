import React, { useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Editor, Sel, Tool } from "./Editor";
import { Generator, Leiste } from "./Varianten";
import { Syntax } from "./Syntax";
import { Programm } from "./Programm";
import { Doc, Pt, Defaults, ROLES, WALLS, KINDS, LAENDER, emptyDoc, normalize, nextId, fmt, api, Num } from "./model";

const Section = ({ title, open, children }: { title: string; open?: boolean; children: React.ReactNode }) =>
  <details open={open}><summary>{title}</summary><div className="body">{children}</div></details>;
const Field = ({ label, children }: { label: string; children: React.ReactNode }) => <label className="field"><span>{label}</span>{children}</label>;
function download(name: string, text: string, type: string) {
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([text], { type })); a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

const SIDES: Record<string, string> = { auto: "Automatisch", unten: "Unten", oben: "Oben", links: "Links", rechts: "Rechts" };
function App({ defaults }: { defaults: Defaults }) {
  const [hist, setHist] = useState<{ past: Doc[]; now: Doc; future: Doc[] }>({ past: [], now: emptyDoc(defaults), future: [] });
  const doc = hist.now;
  const [sel, setSel] = useState<Sel>(null);
  const [tool, setTool] = useState<Tool>("select");
  const [wallType, setWallType] = useState("wohnungstrennwand");
  const [layers, setLayers] = useState({ import: true, aussenwand: true, waende: true, wohnungen: true, kern: true, masse: true, texte: true });
  const [result, setResult] = useState<any>(null);
  const [note, setNote] = useState<string[]>([]);
  const [pid, setPid] = useState<number | null>(null);
  const [projects, setProjects] = useState<any[] | null>(null);
  const [saved, setSaved] = useState<Doc>(doc);
  const [fitKey, setFit] = useState(0);
  const [calib, setCalib] = useState<[Pt, Pt] | null>(null);
  const [real, setReal] = useState("");
  const [exp, setExp] = useState({ dimensions: true, labels: true });
  const file = useRef<HTMLInputElement>(null), json = useRef<HTMLInputElement>(null);
  const dirty = doc !== saved;
  const [typeId, setTypeId] = useState("T2");
  const [syntax, setSyntax] = useState(false);
  const [program, setProgram] = useState<"typen" | "raeume" | null>(null);

  const commit = useCallback((d: Doc) => setHist(h => ({ past: [...h.past.slice(-199), h.now], now: d, future: [] })), []);
  const edit = useCallback((fn: (d: Doc) => void) => setHist(h => { const d: Doc = structuredClone(h.now); fn(d); return { past: [...h.past.slice(-199), h.now], now: d, future: [] }; }), []);
  const undo = () => setHist(h => h.past.length ? { past: h.past.slice(0, -1), now: h.past[h.past.length - 1], future: [h.now, ...h.future] } : h);
  const redo = () => setHist(h => h.future.length ? { past: [...h.past, h.now], now: h.future[0], future: h.future.slice(1) } : h);
  const load = (d: Doc, id: number | null) => { setHist({ past: [], now: d, future: [] }); setSaved(d); setPid(id); setSel(null); setNote([]); setCalib(null); setFit(f => f + 1); };
  const run = async (fn: () => Promise<void>) => { try { await fn(); } catch (e: any) { setNote([e.message || String(e)]); } };
  const mayDiscard = () => !dirty || confirm("Nicht gespeicherte Änderungen verwerfen?");

  useEffect(() => { let live = true; setResult(null); api("analyse", { doc }).then(r => live && setResult(r)).catch(e => live && setNote([e.message])); return () => { live = false; }; }, [doc]);
  useEffect(() => { const warn = (e: BeforeUnloadEvent) => { if (dirty) e.preventDefault(); }; addEventListener("beforeunload", warn); return () => removeEventListener("beforeunload", warn); }, [dirty]);

  const core = sel?.type === "core" ? doc.core.find(c => c.id === sel.id) : undefined;
  const wall = sel?.type === "wall" ? doc.walls.find(w => w.id === sel.id) : undefined;
  const elem = sel?.type === "el" ? doc.elements.find(e => e.id === sel.id) : undefined;
  const apt = sel?.type === "apt" ? doc.apartments.find(a => a.id === sel.id) : undefined;
  const info = apt && result?.apartments.find((a: any) => a.id === apt.id);
  const room = info && sel?.room != null ? info.rooms[sel.room] : undefined;
  const newType = doc.program.types.some(t => t.id === typeId) ? typeId : doc.program.types[0].id;
  const remove = () => { if (!sel || core?.locked) return; edit(d => {
    if (sel.type === "core") d.core = d.core.filter(c => c.id !== sel.id);
    else if (sel.type === "apt") d.apartments = d.apartments.filter(a => a.id !== sel.id);
    else if (sel.type === "wall") d.walls = d.walls.filter(c => c.id !== sel.id);
    else d.elements = d.elements.filter(c => c.id !== sel.id); if (!d.apartments.length) d.circulation = []; }); setSel(null); };
  const rotate = () => core && !core.locked && edit(d => { const c = d.core.find(c => c.id === core.id)!; c.rot = (c.rot + 90) % 360; });

  useEffect(() => { const key = (e: KeyboardEvent) => {
    if (/INPUT|SELECT|TEXTAREA/.test((e.target as HTMLElement).tagName)) return;
    const k = e.key.toLowerCase();
    if ((e.ctrlKey || e.metaKey) && k === "z") { e.preventDefault(); e.shiftKey ? redo() : undo(); }
    else if ((e.ctrlKey || e.metaKey) && k === "y") { e.preventDefault(); redo(); }
    else if (k === "delete" || k === "backspace") remove();
    else if (k === "r" && !e.ctrlKey && !e.metaKey) rotate();
    else if (k === "escape") { setSel(null); setTool("select"); setCalib(null); }
  }; addEventListener("keydown", key); return () => removeEventListener("keydown", key); });

  async function importFile(f: File) {
    const buf = await f.arrayBuffer();
    let text = new TextDecoder("utf-8").decode(buf);
    if (text.includes("�")) text = new TextDecoder("windows-1252").decode(buf);
    const r = await api("import", { name: f.name, text });
    const d = { ...emptyDoc(defaults), name: f.name.replace(/\.(svg|dxf)$/i, ""), elements: r.elements, unitSource: r.unitSource };
    load(d, null); setSaved(emptyDoc(defaults)); setNote(r.warnings);
  }
  function applyCalibration() {
    const mm = Number(real.replace(",", ".")) * 1000;
    if (!calib || !(mm > 0)) { setNote(["Bitte eine Länge größer als 0 eingeben."]); return; }
    const f = mm / Math.hypot(calib[1][0] - calib[0][0], calib[1][1] - calib[0][1]);
    const sc = (q: Pt): Pt => [q[0] * f, q[1] * f];
    // Bauteilmaße sind reale Maße und bleiben; nur Positionen und Importgeometrie werden skaliert.
    edit(d => { d.elements.forEach(e => e.points = e.points.map(sc)); d.walls.forEach(w => { w.a = sc(w.a); w.b = sc(w.b); });
      d.core.forEach(c => { c.x *= f; c.y *= f; }); d.apartments.forEach(a => { a.points = a.points.map(sc); if (a.depth) a.depth *= f; delete (a as any).entrance; }); d.circulation = []; d.variants = []; d.calibrated = true; });
    setCalib(null); setReal(""); setTool("select"); setFit(x => x + 1);
  }
  const meta = (key: string, label: string, options?: string[]) => <Field label={label}>
    {options ? <select value={doc.meta[key] || ""} onChange={e => edit(d => { d.meta[key] = e.target.value; })}><option value="">– wählen –</option>{options.map(o => <option key={o}>{o}</option>)}</select>
      : <input key={doc.meta[key] || ""} defaultValue={doc.meta[key] || ""} onBlur={e => e.target.value !== (doc.meta[key] || "") && edit(d => { d.meta[key] = e.target.value; })} />}</Field>;
  const toolButton = (t: Tool, label: string) => <button className={tool === t ? "active" : ""} onClick={() => { setTool(t); setCalib(null); setSel(null); }}>{label}</button>;
  const a = result?.areas || {};
  const errors = result?.messages.filter((m: any) => m.level === "fehler").length;

  return <div className="app">
    <header>
      <strong>WohnOptimizer</strong>
      <button onClick={() => mayDiscard() && load(emptyDoc(defaults), null)}>Neu</button>
      <button onClick={() => mayDiscard() && file.current!.click()}>SVG/DXF importieren</button>
      <button onClick={() => run(async () => { const r = await api("speichern", { doc, id: pid }); setPid(r.id); setSaved(doc); setNote(["Projekt gespeichert."]); })}>Speichern{dirty ? " *" : ""}</button>
      <button onClick={() => run(async () => setProjects(await api("liste")))}>Öffnen</button>
      <button disabled={!pid} onClick={() => run(async () => { const copy = { ...doc, name: doc.name + " (Kopie)" }; const r = await api("speichern", { doc: copy }); load(copy, r.id); })}>Duplizieren</button>
      <i />
      <button onClick={undo} disabled={!hist.past.length}>Rückgängig</button>
      <button onClick={redo} disabled={!hist.future.length}>Wiederholen</button>
      <i />
      {toolButton("select", "Auswahl")}{toolButton("calibrate", "Maßstab")}{toolButton("wohnung", "Wohnung")}{toolButton("wall", "Wand")}{toolButton("stuetze", "Stütze")}{toolButton("sperrzone", "Sperrzone")}
      <button onClick={() => setFit(f => f + 1)}>Alles zeigen</button>
      <input ref={file} type="file" accept=".svg,.dxf" hidden onChange={e => { const f = e.target.files?.[0]; if (f) run(() => importFile(f)); e.target.value = ""; }} />
      <input ref={json} type="file" accept=".json" hidden onChange={e => { const f = e.target.files?.[0]; e.target.value = ""; if (f) run(async () => {
        const d = JSON.parse(await f.text()); if (d.version !== 1 || !Array.isArray(d.elements)) throw new Error("Keine WohnOptimizer-Projektdatei.");
        const full = normalize(d, defaults); await api("analyse", { doc: full }); load(full, null); }); }} />
    </header>
    <aside className="left">
      <Section title="Projektinformationen" open>
        <Field label="Projektname"><input key={doc.name} defaultValue={doc.name} onBlur={e => e.target.value !== doc.name && edit(d => { d.name = e.target.value; })} /></Field>
        {meta("bearbeiter", "Bearbeiter/in")}
      </Section>
      <Section title="Gebäudedaten">
        <p className="hint">Wird mit dem Projekt gespeichert, in Phase 1 noch nicht ausgewertet.</p>
        {meta("bundesland", "Bundesland", LAENDER)}{meta("gebaeudeklasse", "Gebäudeklasse", ["1", "2", "3", "4", "5"])}
        {meta("gebaeudehoehe", "Gebäudehöhe (m)")}{meta("geschosse", "Geschosse")}{meta("geschosshoehe", "Geschosshöhe (m)")}{meta("raumhoehe", "Lichte Raumhöhe (m)")}
        {meta("bauart", "Bauvorhaben", ["Neubau", "Bestand"])}{meta("nutzung", "Nutzung", ["Wohngebäude", "Gemischt genutzt"])}{meta("wohnungen", "Wohnungen je Geschoss")}
      </Section>
      <Section title="Gebäudegeometrie" open>
        <p className="hint">{doc.elements.length ? `Einheit: ${doc.unitSource || "mm"}. Maßstab ${doc.calibrated ? "kalibriert." : "noch nicht kalibriert."}` : "Zuerst eine SVG- oder DXF-Datei importieren."}</p>
        <button disabled={!doc.elements.length} onClick={() => run(async () => { const r = await api("bereinigen", { elements: doc.elements });
          if (r.duplicates || r.closed) edit(d => { d.elements = r.elements; }); setSel(null);
          setNote([`${r.duplicates} doppelte Linie(n) entfernt, ${r.closed} Linienzug/-züge geschlossen (Fangtoleranz 10 mm).`]); })}>Linien schließen und Duplikate entfernen</button>
        <ul className="elements">{doc.elements.slice(0, 300).map(e => <li key={e.id} className={sel?.id === e.id ? "on" : ""} onClick={() => { setSel({ type: "el", id: e.id }); setTool("select"); }}>
          <b style={{ background: ROLES[e.role][1] }} />{e.id} · {ROLES[e.role][0]}<small>{e.layer}</small></li>)}</ul>
        {doc.elements.length > 300 && <p className="hint">Liste zeigt 300 von {doc.elements.length}; alle sind im Plan anklickbar.</p>}
      </Section>
      <Section title="Varianten-Generator" open>
        <Generator doc={doc} edit={edit} say={setNote} fit={() => setFit(f => f + 1)} />
      </Section>
      <Section title="Raumsyntax" open>
        <button onClick={() => setSyntax(true)}>Raumsyntax bearbeiten</button>
        <p className="hint">Legt fest, welcher Raum von wo erschlossen wird.</p>
      </Section>
      <Section title="Wanddicken (mm)">
        <p className="hint">Frei wählbare Entwurfswerte, keine bauordnungsrechtlichen Vorgaben. Der Umriss gilt als Außenkante der Außenwand, Innenwände werden über ihre Achse gezeichnet.</p>
        {Object.entries(WALLS).map(([k, l]) => <Field key={k} label={l}><Num min={10} value={doc.wallThickness[k]} onChange={v => edit(d => { d.wallThickness[k] = v; })} /></Field>)}
        <Field label="Typ für neue Wände"><select value={wallType} onChange={e => setWallType(e.target.value)}>{Object.entries(WALLS).filter(([k]) => k !== "aussenwand").map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
      </Section>
      <Section title="Wohnungsmix" open>
        <Field label="Typ für neue Wohnung"><select value={newType} onChange={e => setTypeId(e.target.value)}>{doc.program.types.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}</select></Field>
        <button onClick={() => setProgram("typen")}>Wohnungstypen bearbeiten</button>
        <table><tbody><tr><td>Typ</td><td>geplant / gezeichnet</td></tr>{(result?.mix || []).filter((m: any) => m.planned || m.drawn).map((m: any) => <tr key={m.typeId}><td>{m.name}</td><td>{m.planned} / {m.drawn}</td></tr>)}</tbody></table>
      </Section>
      <Section title="Raumprogramm" open>
        <button onClick={() => setProgram("raeume")}>Raumbibliothek bearbeiten</button>
        <Field label="Flurbreite (mm)"><Num min={500} value={doc.program.corridor} onChange={v => edit(d => { d.program.corridor = v; })} /></Field>
        <p className="hint">Wohnung als Rechteck an die Innenkante der Außenwand zeichnen. Der Umriss ist die fertige Innenkante der Wohnung.</p>
      </Section>
      <Section title="Ebenen">
        {Object.entries({ import: "Importgeometrie", aussenwand: "Außenwand", wohnungen: "Wohnungen und Räume", waende: "Innenwände", kern: "Kern", masse: "Maße", texte: "Beschriftung" }).map(([k, l]) =>
          <label key={k} className="check"><input type="checkbox" checked={(layers as any)[k]} onChange={e => setLayers({ ...layers, [k]: e.target.checked })} />{l}</label>)}
      </Section>
      <Section title="Export">
        <label className="check"><input type="checkbox" checked={exp.dimensions} onChange={e => setExp({ ...exp, dimensions: e.target.checked })} />mit Maßen</label>
        <label className="check"><input type="checkbox" checked={exp.labels} onChange={e => setExp({ ...exp, labels: e.target.checked })} />mit Beschriftung</label>
        <button disabled={!result || errors > 0 || !doc.elements.length} onClick={() => run(async () => {
          if (!doc.calibrated && !confirm("Der Maßstab wurde nicht kalibriert. Trotzdem exportieren?")) return;
          const r = await api("export", { doc, ...exp }); download(doc.name + ".svg", r.svg, "image/svg+xml"); })}>SVG exportieren</button>
        {errors > 0 && <p className="hint">Export erst möglich, wenn alle Fehler behoben sind.</p>}
        <button onClick={() => download(doc.name + ".json", JSON.stringify(doc, null, 2), "application/json")}>Projektdaten als JSON</button>
        <button onClick={() => mayDiscard() && json.current!.click()}>JSON laden</button>
      </Section>
    </aside>
    <main>
      {tool !== "select" && <div className="banner">{{ calibrate: "Zwei Punkte mit bekanntem Abstand anklicken.", wall: "Anfang und Ende der Wandachse anklicken.", stuetze: "Zwei gegenüberliegende Ecken der Stütze anklicken.", sperrzone: "Zwei gegenüberliegende Ecken der Sperrzone anklicken.", wohnung: "Zwei gegenüberliegende Ecken der Wohnung anklicken." }[tool]} Esc beendet.
        {calib && <span> Tatsächliche Länge (m): <input autoFocus value={real} onChange={e => setReal(e.target.value)} onKeyDown={e => e.key === "Enter" && applyCalibration()} /><button onClick={applyCalibration}>Übernehmen</button></span>}</div>}
      <Editor doc={doc} result={result} sel={sel} setSel={setSel} tool={tool} layers={layers} commit={commit} fitKey={fitKey}
        onCalibrate={(p, q) => setCalib([p, q])}
        onWall={(p, q) => edit(d => { d.walls.push({ id: nextId("W", d.walls), a: p, b: q, type: wallType, thickness: null }); })}
        onRect={(p, q) => { if (p[0] === q[0] || p[1] === q[1]) return;
          const pts: Pt[] = [[Math.min(p[0], q[0]), Math.min(p[1], q[1])], [Math.max(p[0], q[0]), Math.min(p[1], q[1])], [Math.max(p[0], q[0]), Math.max(p[1], q[1])], [Math.min(p[0], q[0]), Math.max(p[1], q[1])]];
          if (tool === "wohnung") { const id = nextId("WE", doc.apartments); edit(d => { d.apartments.push({ id, typeId: newType, points: pts, side: "auto", depth: null }); }); setSel({ type: "apt", id }); setTool("select"); return; }
          edit(d => { d.elements.push({ id: nextId("E", d.elements), role: tool, layer: "manuell", closed: true, points: [p, [q[0], p[1]], q, [p[0], q[1]]] }); }); }} />
    </main>
    <aside className="right">
      <h3>Eigenschaften</h3>
      {!core && !wall && !elem && !apt && <p className="hint">Objekt im Plan auswählen.</p>}
      {core && <div>
        <p><b>{KINDS[core.kind][0]} {core.id}</b></p>
        {([["w", "Breite (mm)", 1], ["h", "Tiefe (mm)", 1], ["x", "Mitte x (mm)"], ["y", "Mitte y (mm)"], ["rot", "Drehung (°)"]] as [("w" | "h" | "x" | "y" | "rot"), string, number?][]).map(([k, l, min]) =>
          <Field key={core.id + k} label={l}>{core.locked ? <input disabled value={Math.round(core[k])} /> : <Num min={min} value={core[k]} onChange={v => edit(d => { d.core.find(c => c.id === core.id)![k] = v; })} />}</Field>)}
        <p>Grundfläche: {fmt(core.w * core.h / 1e6)} m²</p>
        <label className="check"><input type="checkbox" checked={!!core.locked} onChange={e => edit(d => { d.core.find(c => c.id === core.id)!.locked = e.target.checked; })} />Gesperrt</label>
        <button onClick={rotate} disabled={core.locked}>90° drehen</button><button onClick={remove} disabled={core.locked}>Löschen</button>
      </div>}
      {wall && <div>
        <p><b>Wand {wall.id}</b></p>
        <Field label="Wandtyp"><select value={wall.type} onChange={e => edit(d => { d.walls.find(w => w.id === wall.id)!.type = e.target.value; })}>{Object.entries(WALLS).filter(([k]) => k !== "aussenwand").map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
        <Field label="Dicke (mm)"><Num key={wall.id} min={10} value={wall.thickness || doc.wallThickness[wall.type]} onChange={v => edit(d => { d.walls.find(w => w.id === wall.id)!.thickness = v; })} /></Field>
        {wall.thickness != null && <button onClick={() => edit(d => { d.walls.find(w => w.id === wall.id)!.thickness = null; })}>Standarddicke verwenden</button>}
        <p>Achslänge: {fmt(Math.hypot(wall.b[0] - wall.a[0], wall.b[1] - wall.a[1]) / 1000)} m</p>
        <button onClick={remove}>Löschen</button>
      </div>}
      {elem && <div>
        <p><b>Element {elem.id}</b> · Ebene „{elem.layer}“</p>
        <Field label="Bedeutung"><select value={elem.role} onChange={e => edit(d => { const role = e.target.value;
          if (role === "umriss") d.elements.forEach(x => { if (x.role === "umriss") x.role = "unbestimmt"; });
          d.elements.find(x => x.id === elem.id)!.role = role; })}>{Object.entries(ROLES).map(([k, v]) => <option key={k} value={k}>{v[0]}</option>)}</select></Field>
        <button onClick={() => edit(d => { d.elements.filter(x => x.layer === elem.layer && x.role !== "umriss").forEach(x => { if (elem.role !== "umriss") x.role = elem.role; }); })} disabled={elem.role === "umriss"}>Auf ganze Ebene anwenden</button>
        <p>{elem.points.length} Punkte, {elem.closed ? "geschlossen" : "offen"}</p>
        {!elem.closed && elem.points.length > 2 && <button onClick={() => edit(d => { d.elements.find(x => x.id === elem.id)!.closed = true; })}>Linienzug schließen</button>}
        <p className="hint">Eckpunkte lassen sich zur Korrektur ziehen.</p>
        <button onClick={remove}>Löschen</button>
      </div>}
      {apt && <div>
        <p><b>Wohnung {apt.id}</b></p>
        <Field label="Wohnungstyp"><select value={apt.typeId} onChange={e => edit(d => { d.apartments.find(a => a.id === apt.id)!.typeId = e.target.value; })}>{doc.program.types.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}</select></Field>
        <Field label="Fensterseite"><select value={apt.side} onChange={e => edit(d => { d.apartments.find(a => a.id === apt.id)!.side = e.target.value; })}>{Object.entries(SIDES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
        <Field label="Tiefe hintere Zone (mm)"><input key={apt.id + apt.depth} placeholder="auto" defaultValue={apt.depth ?? ""} onBlur={e => { const v = e.target.value.trim() ? Number(e.target.value.replace(",", ".")) : null; if (v !== apt.depth && (v == null || v > 0)) edit(d => { d.apartments.find(a => a.id === apt.id)!.depth = v; }); }} /></Field>
        {info && (() => { const t = doc.program.types.find(t => t.id === apt.typeId)!; const ok = info.area != null && info.area >= t.min && info.area <= t.max; return <table><tbody>
          <tr><td>Netto-Raumfläche</td><td>{fmt(info.rooms.length ? info.area : null)} m²</td></tr>
          <tr><td>Vorgabe {fmt(t.min, 0)}–{fmt(t.max, 0)} m², Ziel {fmt(t.target, 0)}</td><td>{info.rooms.length ? ok ? "eingehalten" : "abweichend" : "–"}</td></tr>
          <tr><td>Zimmerzahl laut Typ</td><td>{t.zimmer}</td></tr><tr><td>Räume (mit Flur)</td><td>{info.rooms.length}</td></tr>
          <tr><td>Balkon / Loggia (nur Programm)</td><td>{fmt(info.balcony)} m²</td></tr></tbody></table>; })()}
        <ul className="elements">{info?.rooms.map((r: any, i: number) => <li key={i} className={sel!.room === i ? "on" : ""} onClick={() => setSel({ type: "apt", id: apt.id, room: i })}>
          <b style={{ background: r.issues.length ? "#f97316" : "#16a34a" }} />{r.name}<small>{fmt(r.area)} m²</small></li>)}</ul>
        {room && <table className="room"><tbody>
          {[["Raum", room.name], ["Netto-Fläche", fmt(room.area) + " m²"], ["Min / Ziel / Max", `${fmt(room.min, 1)} / ${fmt(room.target, 1)} / ${fmt(room.max, 1)} m²`], ["Breite × Tiefe (Hüllmaß)", `${fmt(room.width)} × ${fmt(room.depth)} m`],
            ["Mindestbreite × -tiefe", `${fmt(room.minWidth)} × ${fmt(room.minDepth)} m`], ["Hierarchie ab Foyer", room.depthLevel != null ? "Ebene " + room.depthLevel : "–"], ["Tür von", room.doors?.map((d: any) => d.from).join(", ") || "–"], ["Fenster", ({ pflicht: "Pflicht", gewuenscht: "Gewünscht", nein: "Nicht erforderlich" } as any)[room.window]], ["Fassadenlänge", fmt(room.facade) + " m"],
            ["Planungsvorgaben", room.issues.length ? room.issues.join(", ") : "eingehalten"], ["Bauordnung", "nicht geprüft"]].map(([k, v]) => <tr key={k}><td>{k}</td><td>{v}</td></tr>)}
        </tbody></table>}
        <button onClick={remove}>Wohnung löschen</button>
      </div>}
      <h3>Analyse</h3>
      <table><tbody>
        {[["Außenmaße (B × T)", a.breite_m ? `${fmt(a.breite_m)} × ${fmt(a.tiefe_m)} m` : "–"], ["Fläche im Umriss", fmt(a.umriss_m2) + " m²"],
          ["Innerhalb der Außenwände", fmt(a.innerhalb_aussenwand_m2) + " m²"], ["Platzierte Kernelemente", fmt(a.kern_m2) + " m²"], ["Fassadenlänge", fmt(a.fassadenlaenge_m) + " m"], ["Netto-Raumfläche Wohnungen", fmt(a.wohnungen_netto_m2) + " m²"], ["Balkon / Loggia (Programm)", fmt(a.balkon_m2) + " m²"]].map(([k, v]) =>
          <tr key={k}><td>{k}</td><td>{v}</td></tr>)}
      </tbody></table>
      <p className="hint">Geometrische Flächen, keine Wohnfläche nach WoFlV. „Innerhalb der Außenwände“ ohne Innenhöfe; Innenwände, Stützen und Kern sind nicht abgezogen.</p>
      <h3>Prüfmeldungen</h3>
      {(["fehler", "warnung", "hinweis", "ok"] as const).map(level => {
        const list = (result?.messages ?? []).filter((m: any) => (["fehler", "warnung", "ok"].includes(m.level) ? m.level : "hinweis") === level);
        if (!list.length) return null;
        const title = { fehler: "Fehler", warnung: "Warnungen", hinweis: "Hinweise", ok: "In Ordnung" }[level];
        return <div key={level} className={"msggroup " + level}><h4>{title} ({list.length})</h4>
          <ul>{list.map((m: any, i: number) => <li key={i} className={"msg " + m.level} title={m.ref ? "Klicken wählt das Element aus" : undefined}
            onClick={() => m.ref && setSel({ type: m.ref.startsWith("WE") ? "apt" : m.ref[0] === "K" ? "core" : m.ref[0] === "W" ? "wall" : "el", id: m.ref })}>
            {m.ref && <b>{m.ref}: </b>}{m.text}</li>)}</ul></div>; })}
    </aside>
    <Leiste key={pid ?? "neu"} doc={doc} edit={edit} say={setNote} fit={() => setFit(f => f + 1)} />
    <footer>{note.length ? note.map((n, i) => <span key={i}>{n}</span>) : <span>Mausrad: Zoom · Hintergrund ziehen: Verschieben · Entf: Löschen · Strg+Z / Strg+Y</span>}
      {note.length > 0 && <button onClick={() => setNote([])}>Ausblenden</button>}</footer>
    {syntax && <Syntax doc={doc} defaults={defaults.program.syntax} edit={edit} close={() => setSyntax(false)} />}
    {program && <Programm view={program} doc={doc} defaults={defaults.program} edit={edit} close={() => setProgram(null)} />}
    {projects && <div className="modal" onClick={() => setProjects(null)}><div onClick={e => e.stopPropagation()}>
      <h3>Gespeicherte Projekte</h3>
      {!projects.length && <p>Noch keine Projekte gespeichert.</p>}
      {projects.map(p => <p key={p.id}><span>{p.name} <small>{p.geaendert} UTC</small></span>
        <button onClick={() => mayDiscard() && run(async () => { load(normalize(await api("laden", { id: p.id }), defaults), p.id); setProjects(null); })}>Laden</button>
        <button onClick={() => confirm(`„${p.name}“ endgültig löschen?`) && run(async () => { await api("loeschen", { id: p.id }); if (pid === p.id) setPid(null); setProjects(await api("liste")); })}>Löschen</button></p>)}
      <button onClick={() => setProjects(null)}>Schließen</button>
    </div></div>}
  </div>;
}
api("defaults").then(d => createRoot(document.getElementById("root")!).render(<App defaults={d} />));
