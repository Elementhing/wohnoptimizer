import React, { useState } from "react";
import { Doc, Variant, Num, nextId, fmt, api } from "./model";

export const stampOf = (d: Doc) => JSON.stringify([d.program, d.wallThickness, d.elements]);
const HELP: Record<string, string> = {
  flaeche: "Wie genau die Wohnungsgrößen die Zielflächen der Typen treffen.",
  raeume: "Wie viele Räume innerhalb ihrer Mindest-/Höchstmaße der Raumbibliothek liegen.",
  erschliessung: "Je kleiner der Flächenanteil der öffentlichen Flure (und Vorräume), desto besser.",
  ausnutzung: "Wie vollständig der Umriss genutzt wird (wenig ungenutzte Restfläche).",
  syntax: "Wie viele Soll-Fäden der Raumsyntax erfüllt sind (Muss-Fäden gelten immer)." };
const LEVELS = ["ignorieren", "gering", "mittel", "hoch", "sehr hoch", "maximal"];
const PARTS: Record<string, string> = { flaeche: "Treffsicherheit Wohnungsgrößen", raeume: "Räume innerhalb der Vorgaben", erschliessung: "Wenig Erschließungsfläche", ausnutzung: "Flächenausnutzung", syntax: "Erfüllte Soll-Raumbezüge" };

export function Thumb({ doc, v, width }: { doc: Doc; v: Variant; width: number }) {
  const pts = doc.elements.flatMap(e => e.points); if (!pts.length) return null;
  const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]), x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const d = (p: number[][]) => "M" + p.map(q => `${q[0] - x0} ${y1 - q[1]}`).join("L") + "Z";
  const line = { vectorEffect: "non-scaling-stroke" as const };
  return <svg viewBox={`0 0 ${x1 - x0} ${y1 - y0}`} style={{ width, height: width * 0.6 }}>
    {doc.elements.filter(e => e.role === "umriss" || e.role === "innenhof").map(e => <path key={e.id} d={d(e.points)} fill={e.role === "umriss" ? "#e5e7eb" : "#fff"} stroke="#111" {...line} />)}
    {v.preview.map((r, i) => <path key={i} d={d(r.points)} fill={r.kind === "flur" ? "#fde68a" : "#fff"} stroke="#6b7280" {...line} />)}
    {v.circulation.map((c, i) => <path key={i} d={d(c)} fill="#bfdbfe" />)}
    {v.apartments.map(a => <path key={a.id} d={d(a.points)} fill="none" stroke="#854d0e" strokeWidth={1.5} {...line} />)}
    {v.core.map(c => <rect key={c.id} x={c.x - c.w / 2 - x0} y={y1 - c.y - c.h / 2} width={c.w} height={c.h} fill="#6366f1" />)}
  </svg>;
}

type Props = { doc: Doc; edit: (fn: (d: Doc) => void) => void; say: (m: string[]) => void; fit: () => void };
export function Generator({ doc, edit, say }: Props) {
  const [s, set] = useState({ count: 6, seed: 1, iterations: 300, timeLimit: 120, roomsStrict: false, maxCorridor: 0, tolerance: 25, corridors: "verbunden", corridorWidth: 1500, plan: "auto", sharedCorridor: true,
    mode: "mix", types: [] as string[], stairs: null as number | null, lifts: 0 as number | null, vestibules: null as number | null, shafts: 0 as number | null,
    weights: { flaeche: 3, raeume: 4, erschliessung: 2, ausnutzung: 5, syntax: 2 } as Record<string, number> });
  const [mixes, setMixes] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const total = doc.program.types.reduce((n, t) => n + t.count, 0);
  async function run() {
    setBusy(true); say(["Varianten werden berechnet …"]);
    try {
      const r = await api("generieren", { doc, settings: s });
      setMixes(s.mode === "frei" ? r : null);
      if (r.message) say([r.message]);
      else {
        const stamp = stampOf(doc);
        edit(d => { const keep = d.variants.filter(v => v.favorite);
          for (const v of r.variants) keep.push({ ...v, id: nextId("V", keep), stamp, name: nextId("Variante ", keep.map(k => ({ id: k.name }))) });
          d.variants = keep; });
        say([`${r.variants.length} Variante(n) aus ${r.tried} Versuchen (${r.valid} ${s.mode === "frei" ? "mögliche Mixe" : "zulässige"}). unten anklicken und „Variante übernehmen“.`,
          ...(r.timedOut ? ["Zeitlimit erreicht: Ergebnis ist auf anderen Rechnern ggf. nicht identisch."] : [])]);
      }
    } catch (e: any) { say([e.message]); }
    setBusy(false);
  }
  const num = (k: "count" | "seed" | "iterations" | "timeLimit" | "maxCorridor" | "tolerance" | "corridorWidth", label: string) =>
    <label className="field"><span>{label}</span><Num min={0} value={s[k]} onChange={v => set({ ...s, [k]: k === "maxCorridor" ? v : Math.round(v) })} /></label>;
  const core = (k: "stairs" | "lifts" | "vestibules" | "shafts", label: string) => <label className="field"><span>{label}</span>
    <input inputMode="numeric" placeholder="auto" value={s[k] ?? ""} onChange={e => { const t = e.target.value.replace(/\D/g, ""); set({ ...s, [k]: t === "" ? null : Number(t) }); }} /></label>;
  return <>
    <p><b>Erschließungskern je Geschoss</b></p>
    {core("stairs", "Treppenräume")}{core("lifts", "Aufzugsschächte")}{core("vestibules", "Vorräume")}{core("shafts", "Installationsschächte")}
    <p className="hint">Leer = automatisch (Aufzüge und Schächte: keine). Je Treppenraum höchstens ein Aufzug.</p>
    <p><b>Öffentlicher Flur</b></p>
    <p className="hint">Der Flur verbindet Treppenräume und Wohnungseingänge; jede Wohnungstür liegt am Flur.</p>
    {num("corridorWidth", "Breite öffentl. Flur mm")}
    <label className="field"><span>Kernverbindung</span><select value={s.corridors} onChange={e => set({ ...s, corridors: e.target.value })}>
      <option value="verbunden">Kerne verbinden (ein Flur)</option><option value="getrennt">Kerne trennen (je Treppenraum ein Flur)</option><option value="beide">Beides erzeugen und vergleichen</option></select></label>
    <label className="field"><span>Flurtyp</span><select value={s.plan} onChange={e => set({ ...s, plan: e.target.value })}>
      <option value="auto">automatisch wählen</option><option value="einseitig">Einseitiger Flur (Einbund)</option><option value="mittel">Mittelflur (Zweibund)</option></select></label>
    <label className="check"><input type="checkbox" checked={s.sharedCorridor} onChange={e => set({ ...s, sharedCorridor: e.target.checked })} />Flur eines Nachbarabschnitts mitbenutzen (spart Flurfläche)</label>
    <p><b>Wohnungsmix</b></p>
    <label className="check"><input type="radio" checked={s.mode === "mix"} onChange={() => set({ ...s, mode: "mix" })} />Anzahl je Typ vorgeben</label>
    <label className="check"><input type="radio" checked={s.mode === "frei"} onChange={() => set({ ...s, mode: "frei" })} />Potenzial ermitteln (Typen ankreuzen)</label>
    {s.mode === "frei" ? doc.program.types.map(t => <label className="check" key={t.id}><input type="checkbox" checked={s.types.includes(t.id)} onChange={e => set({ ...s, types: e.target.checked ? [...s.types, t.id] : s.types.filter(i => i !== t.id) })} />{t.name}</label>)
    : doc.program.types.map(t => <label className="field" key={t.id}><span>{t.name}</span>
      <Num key={t.id + t.count} min={0} value={t.count} onChange={v => edit(d => { d.program.types.find(x => x.id === t.id)!.count = Math.round(v); })} /></label>)}
    <p><b>Suche</b></p>
    {num("count", "Anzahl Varianten")}{num("seed", "Startwert (Zufall)")}{num("iterations", "Suchversuche")}{num("timeLimit", "Zeitlimit (s)")}
    {num("maxCorridor", "Max. Flurlänge (m, 0 = ohne)")}{num("tolerance", "Räume höchstens … % unter Min. / über Max.")}
    <label className="check"><input type="checkbox" checked={s.roomsStrict} onChange={e => set({ ...s, roomsStrict: e.target.checked })} />Raumvorgaben als Muss-Kriterium</label>
    <p><b>Gewichtung der Bewertung</b></p>
    <p className="hint">Die Gewichtung legt fest, wie stark ein Kriterium die Rangfolge der Varianten bestimmt (Gesamtpunkte = gewichteter Mittelwert). Skala: 0 = ignorieren, 1 = gering, 3 = mittel, 5 = maximal. Zwingende Vorgaben (Fläche der Wohnungstypen, Muss-Fäden, Flurführung) gelten unabhängig davon immer.</p>
    {Object.entries(PARTS).map(([k, l]) => <div className="weight" key={k} title={HELP[k]}>
      <span>{l}</span>
      <input type="range" min={0} max={5} step={1} aria-label={"Gewichtung " + l} value={s.weights[k]} onChange={e => set({ ...s, weights: { ...s.weights, [k]: Number(e.target.value) } })} />
      <b>{s.weights[k]} · {LEVELS[Math.max(0, Math.min(5, Math.round(s.weights[k])))]}</b>
      <small>{HELP[k]}</small></div>)}
    <button className="primary" disabled={busy || !(s.mode === "frei" ? s.types.length : total) || !doc.elements.length} onClick={run}>{busy ? "Berechnet …" : "Varianten generieren"}</button>
    <p className="hint">{!doc.elements.length ? "Zuerst einen Umriss importieren." : !(s.mode === "frei" ? s.types.length : total) ? (s.mode === "frei" ? "Zuerst Wohnungstypen ankreuzen." : "Zuerst die Anzahl je Wohnungstyp angeben.") : "Der Generator setzt Treppenraum, Flure und Wohnungen selbst. Beim Übernehmen einer Variante werden vorhandene Wohnungen und Kernelemente ersetzt (rückgängig mit Strg+Z)."}</p>
    {mixes?.mixes.length > 0 && <div className="potential"><p><b>Mögliche Mixe</b> ({mixes.tested} von {mixes.total} geprüft{mixes.timedOut ? ", Zeitlimit erreicht" : ""})</p>
      <table><tbody>{mixes.mixes.slice(0, 25).map((m: any) => <tr key={m.label}><td>{m.maximal ? "▲ " : ""}{m.label}</td><td>{fmt(m.netto, 0)} m²</td></tr>)}</tbody></table>
      <p className="hint">▲ = keine gefundene Kombination ergänzt diese um weitere Wohnungen. Zufallssuche: nicht gefundene Mixe sind nicht ausgeschlossen. Nach Netto-Raumfläche sortiert.</p></div>}
  </>;
}

export function Leiste({ doc, edit, say, fit }: Props) {
  const [sel, setSel] = useState<string | null>(null);
  const [marked, setMarked] = useState<string[]>([]);
  const [compare, setCompare] = useState(false);
  const stamp = stampOf(doc);
  const v = doc.variants.find(x => x.id === sel);
  const shown = doc.variants.filter(x => marked.includes(x.id));
  const apply = (v: Variant) => {
    if (v.stamp !== stamp && !confirm("Umriss, Wanddicken oder Raumprogramm wurden seit dieser Variante geändert. Räume werden mit den aktuellen Werten neu berechnet. Trotzdem übernehmen?")) return;
    edit(d => { d.apartments = structuredClone(v.apartments); d.core = structuredClone(v.core); d.circulation = structuredClone(v.circulation); });
    setCompare(false); say([`${v.name} übernommen. Die gespeicherte Variante bleibt beim Bearbeiten unverändert.`]); fit();
  };
  const copy = (base: Partial<Variant>, name: string) => edit(d => { d.variants.push({ ...structuredClone(base), id: nextId("V", d.variants), name } as Variant); });
  const saveCurrent = () => copy({ stamp, score: null, strategy: "Manuell", parts: {}, metrics: { wohnungen: doc.apartments.length }, apartments: doc.apartments, core: doc.core, circulation: doc.circulation, preview: [] },
    "Arbeitsstand " + (doc.variants.length + 1));
  const rows: [string, (v: Variant) => React.ReactNode][] = [
    ["Bewertung (0–100)", v => v.score == null ? "–" : fmt(v.score, 1)], ["Erschließung", v => v.strategy],
    ...Object.entries(PARTS).map(([k, l]) => [`${l} (%)`, (v: Variant) => v.parts[k] ?? "–"] as [string, (v: Variant) => React.ReactNode]),
    ["Wohnungen", v => v.metrics.wohnungen], ["Treppenräume / Aufzüge", v => v.metrics.treppen != null ? `${v.metrics.treppen} / ${v.metrics.aufzuege}` : "–"], ["Offene Soll-Raumbezüge", v => v.metrics.sollOffen ?? "–"], ["Verteilung", v => Object.entries(v.metrics.mix || {}).map(([k, n]) => `${n}× ${k}`).join(", ")],
    ["Einzelflächen m²", v => v.metrics.flaechen?.map((a: number) => fmt(a, 1)).join(" · ")], ["Netto-Raumfläche m²", v => fmt(v.metrics.netto, 1)],
    ["Flurfläche m²", v => fmt(v.metrics.flur, 1)], ["Kernfläche m²", v => fmt(v.metrics.kern, 1)], ["Restfläche inkl. Wände m²", v => fmt(v.metrics.rest, 1)],
    ["Fassadenlänge der Wohnungen m", v => fmt(v.metrics.fassade, 1)], ["Räume außerhalb der Vorgaben", v => v.metrics.raeume ? `${v.metrics.raumAbweichungen} von ${v.metrics.raeume}` : "–"],
    ["Möbelkonflikte / Bauordnung", () => "nicht geprüft"]];
  return <section className="variants">
    <div className="bar"><b>Varianten</b>
      <button disabled={!v} onClick={() => apply(v!)}>Variante übernehmen</button>
      <button disabled={!v} onClick={() => { const n = prompt("Neuer Name", v!.name); if (n?.trim()) edit(d => { d.variants.find(x => x.id === v!.id)!.name = n.trim(); }); }}>Umbenennen</button>
      <button disabled={!v} onClick={() => copy(v!, v!.name + " (Kopie)")}>Variante duplizieren</button>
      <button disabled={!v} onClick={() => edit(d => { const x = d.variants.find(x => x.id === v!.id)!; x.favorite = !x.favorite; })}>{v?.favorite ? "Merken aufheben" : "Merken ★"}</button>
      <button disabled={!v} onClick={() => { edit(d => { d.variants = d.variants.filter(x => x.id !== v!.id); }); setMarked(marked.filter(i => i !== v!.id)); setSel(null); }}>Variante löschen</button>
      <button disabled={!doc.variants.some(x => !x.favorite)} onClick={() => { if (confirm("Alle nicht gemerkten Varianten löschen? Gemerkte (★) bleiben erhalten. Raumprogramm und Einstellungen bleiben unverändert.")) { edit(d => { d.variants = d.variants.filter(x => x.favorite); }); setMarked([]); setSel(null); } }}>Nicht gemerkte löschen</button>
      <button disabled={!doc.variants.length} onClick={() => { if (confirm(`Alle ${doc.variants.length} Varianten löschen (auch gemerkte)? Raumprogramm, Raumsyntax und Generator-Einstellungen bleiben erhalten.`)) { edit(d => { d.variants = []; }); setMarked([]); setSel(null); } }}>Alle Varianten löschen</button>
      <button disabled={!doc.apartments.length && !doc.core.length} onClick={() => { if (confirm("Den übernommenen Plan (Wohnungen, Kern, Flure) vom Umriss entfernen? Varianten und Einstellungen bleiben erhalten.")) edit(d => { d.apartments = []; d.core = []; d.circulation = []; }); }}>Plan leeren</button>
      <button disabled={shown.length < 2} onClick={() => setCompare(true)}>Vergleichen ({shown.length})</button>
      <button disabled={!doc.apartments.length} onClick={saveCurrent}>Plan als Variante sichern</button>
      
    </div>
    <div className="cards" title="Gemerkte Varianten (★) bleiben beim erneuten Generieren erhalten.">{!doc.variants.length && <p className="hint">Noch keine Varianten. Links unter „Varianten-Generator“ den Wohnungsmix angeben und „Varianten generieren“ klicken.</p>}
      {doc.variants.map(x => <div key={x.id} className={"card" + (sel === x.id ? " on" : "")} onClick={() => setSel(x.id)} onDoubleClick={() => apply(x)}>
        <Thumb doc={doc} v={x} width={130} />
        <span className="name"><input type="checkbox" title="Zum Vergleich markieren" onClick={e => e.stopPropagation()} checked={marked.includes(x.id)} onChange={e => setMarked(e.target.checked ? [...marked, x.id] : marked.filter(i => i !== x.id))} />{x.favorite ? "★ " : ""}{x.name}</span>
        <small title={(x as any).mixLabel}>{(x as any).mixLabel ? (x as any).mixLabel.replace(/-Zimmer-Wohnung/g, "-Zi") : x.score == null ? x.strategy : `${fmt(x.score, 1)} Pkt. · ${x.strategy}`}{x.stamp !== stamp ? " · veraltet" : ""}</small>
      </div>)}</div>
    {compare && <div className="modal" onClick={() => setCompare(false)}><div className="wide" onClick={e => e.stopPropagation()}>
      <div className="title"><h3>Variantenvergleich</h3><button onClick={() => setCompare(false)}>Vergleich schließen</button></div>
      <p className="hint">Bewertung = gewichtetes Mittel der vier Prozentwerte zum Zeitpunkt der Generierung. Sie ist kein Nachweis der Zulässigkeit.</p>
      <table className="grid compare"><thead><tr><th />{shown.map(x => <th key={x.id}><Thumb doc={doc} v={x} width={220} /><br />{x.name}<br /><button onClick={() => apply(x)}>Diese übernehmen</button></th>)}</tr></thead>
        <tbody>{rows.map(([label, f]) => <tr key={label}><td>{label}</td>{shown.map(x => <td key={x.id}>{f(x) ?? "–"}</td>)}</tr>)}</tbody></table>
    </div></div>}
  </section>;
}
