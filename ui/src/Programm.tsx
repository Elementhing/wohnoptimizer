import React, { useState } from "react";
import { Doc, RoomDef, TypeDef, Num, fmt, isActive } from "./model";

const WINDOW: Record<string, string> = { pflicht: "Pflicht", gewuenscht: "Gewünscht", nein: "Nicht erforderlich" };

export function Programm({ view, doc, defaults, edit, close }: { view: "typen" | "raeume"; doc: Doc; defaults: any; edit: (fn: (d: Doc) => void) => void; close: () => void }) {
  const [tid, setTid] = useState(doc.program.types[0]?.id);
  const t = doc.program.types.find(x => x.id === tid) || doc.program.types[0];
  const rooms = doc.program.rooms;
  const type = (fn: (t: TypeDef) => void) => edit(d => fn(d.program.types.find(x => x.id === t.id)!));
  const used = doc.apartments.some(a => a.typeId === t.id);
  const [cols, setCols] = useState([110, 230, 70, 70, 70, 100, 100, 130, 190]);
  const newId = (prefix: string, taken: string[]) => { let n = 1; while (taken.includes(prefix + n)) n++; return prefix + n; };
  const text = (value: string, onChange: (v: string) => void, key: string) =>
    <input key={key + value} defaultValue={value} onBlur={e => e.target.value.trim() && e.target.value !== value && onChange(e.target.value.trim())} />;

  return <div className="modal" onClick={close}><div className="wide" onClick={e => e.stopPropagation()}>
    <div className="title"><h3>{view === "typen" ? "Wohnungstypen" : "Raumbibliothek"}</h3><button onClick={close}>Schließen</button></div>
    <p className="hint">Planerische Voreinstellungen, keine gesetzlichen Mindest- oder Höchstmaße. Mindestbreiten und -tiefen sind frei gewählte Startwerte.</p>
    {view === "raeume" ? <>
      <p className="hint">Spaltenbreiten lassen sich am Rand der Spaltenköpfe ziehen. „Duplizieren“ legt einen weiteren Raum derselben Art mit eigener Größe an (z. B. großes und kleines Schlafzimmer); die Anzahl je Wohnungstyp stellen Sie unter „Wohnungstypen“ ein.</p>
      <div className="tablewrap"><table className="grid sized" style={{ width: cols.reduce((a, b) => a + b, 0) }}>
        <colgroup>{cols.map((w, i) => <col key={i} style={{ width: w }} />)}</colgroup>
        <thead><tr>{["Berücksichtigen", "Raum", "min m²", "Ziel m²", "max m²", "min Breite mm", "min Tiefe mm", "Fenster", ""].map((h, i) => <th key={i} title={i === 0 ? "Raum im Raumprogramm, in den Wohnungstypen und in der Raumsyntax berücksichtigen" : undefined}>{h}
          <span className="resizer" role="separator" aria-label={"Spaltenbreite " + (h || "Aktionen")} onPointerDown={e => { e.preventDefault(); const x0 = e.clientX, w0 = cols[i];
            const move = (ev: PointerEvent) => setCols(c => c.map((w, j) => j === i ? Math.max(50, w0 + ev.clientX - x0) : w));
            const up = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); };
            window.addEventListener("pointermove", move); window.addEventListener("pointerup", up); }} /></th>)}</tr></thead>
        <tbody>{Object.entries(rooms).map(([k, r]) => <tr key={k} className={isActive(r) ? "" : "off"}>
          <td>{k === "flur" ? "immer" : <input type="checkbox" aria-label={"Berücksichtigen: " + r.name} checked={isActive(r)} onChange={e => edit(d => { d.program.rooms[k].active = e.target.checked; })} />}</td>
          <td>{text(r.name, v => edit(d => { d.program.rooms[k].name = v; }), k)}</td>
          {(["min", "target", "max", "minWidth", "minDepth"] as (keyof RoomDef)[]).map(f => <td key={f}><Num min={0.1} value={r[f] as number} onChange={v => edit(d => { (d.program.rooms[k] as any)[f] = v; })} /></td>)}
          <td>{k === "flur" || k === "balkon" ? "–" : <select value={r.window} onChange={e => edit(d => { d.program.rooms[k].window = e.target.value; })}>{Object.entries(WINDOW).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>}</td>
          <td className="actions">{k !== "flur" && k !== "balkon" && <button onClick={() => edit(d => { const id = newId("x", Object.keys(d.program.rooms)), src = d.program.rooms[k];
            d.program.rooms[id] = { ...structuredClone(src), name: src.name + " (2)", active: true, base: src.base ?? k };
            const sx = d.program.syntax; sx.level[id] = sx.level[k] ?? 1;
            sx.edges = [...sx.edges, ...sx.edges.filter(e => e.a === k || e.b === k).map(e => ({ ...e, a: e.a === k ? id : e.a, b: e.b === k ? id : e.b }))]; })}>Duplizieren</button>}
          {!defaults.rooms[k] && <button onClick={() => edit(d => { delete d.program.rooms[k]; d.program.types.forEach(x => delete x.rooms[k]);
            const sx = d.program.syntax; sx.edges = sx.edges.filter(e => e.a !== k && e.b !== k); delete sx.level[k]; })}>Löschen</button>}</td>
        </tr>)}</tbody></table></div>
      <button onClick={() => edit(d => { const id = newId("x", Object.keys(d.program.rooms));
        d.program.rooms[id] = { name: "Eigener Raum", min: 4, target: 6, max: 10, minWidth: 1500, minDepth: 1500, window: "nein", active: true };
        d.program.syntax.edges.push({ a: "flur", b: id, type: "muss" }); d.program.syntax.level[id] = 1; })}>+ Eigener Raum</button>
    </> : <div className="types">
      <ul className="elements">{doc.program.types.map(x => <li key={x.id} className={x.id === t.id ? "on" : ""} onClick={() => setTid(x.id)}>{x.name}</li>)}</ul>
      <div key={t.id}>
        <label className="field"><span>Bezeichnung</span>{text(t.name, v => type(x => { x.name = v; }), t.id)}</label>
        {([["zimmer", "Zimmerzahl"], ["min", "Mindestfläche m²"], ["target", "Zielfläche m²"], ["max", "Höchstfläche m²"], ["count", "Geplante Anzahl"]] as [keyof TypeDef, string][]).map(([f, l]) =>
          <label className="field" key={f}><span>{l}</span><Num min={0} value={t[f] as number} onChange={v => type(x => { (x as any)[f] = f === "zimmer" || f === "count" ? Math.round(v) : v; })} /></label>)}
        <h3>Räume je Wohnung</h3>
        {Object.entries(rooms).filter(([k, r]) => k !== "flur" && isActive(r)).map(([k, r]) => <label className="field" key={k}><span>{r.name}</span>
          <Num min={0} value={t.rooms[k] || 0} onChange={v => type(x => { const n = Math.min(10, Math.round(v)); if (n) x.rooms[k] = n; else delete x.rooms[k]; })} /></label>)}
        <p className="hint">Nur Räume mit Haken in der Raumbibliothek erscheinen hier. Ein Wohnungsflur wird immer erzeugt. Balkon / Loggia wird nur als Fläche geführt, nicht gezeichnet.</p>
        <p>Summe Zielflächen (ohne Flur und Balkon): {fmt(Object.entries(t.rooms).reduce((s, [k, n]) => s + (k !== "balkon" && isActive(rooms[k]) ? rooms[k].target * n : 0), 0), 1)} m²</p>
        <button onClick={() => { const id = newId("C", doc.program.types.map(x => x.id)); edit(d => { d.program.types.push({ ...structuredClone(t), id, name: t.name + " (Variante)", count: 0 }); }); setTid(id); }}>Als eigene Vorlage kopieren</button>
        <button disabled={used || doc.program.types.length < 2} title={used ? "Typ wird im Plan verwendet" : ""} onClick={() => { edit(d => { d.program.types = d.program.types.filter(x => x.id !== t.id); }); setTid(undefined as any); }}>Typ löschen</button>
      </div>
    </div>}
  </div></div>;
}
