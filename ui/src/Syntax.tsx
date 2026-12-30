import React, { useRef, useState } from "react";
import { Doc, Thread, SyntaxDef, isActive, completeSyntax } from "./model";

const PUBLIC = [["aufzug", "Aufzug"], ["treppe", "Treppenraum"], ["vorraum", "Vorraum"], ["flurpublic", "Öffentlicher Flur"], ["eingang", "Wohnungseingang"]];
const STYLE: Record<string, { stroke: string; dash?: string; label: string }> = {
  muss: { stroke: "#111827", label: "Muss (Tür)" }, soll: { stroke: "#2563eb", dash: "7 5", label: "Soll (bevorzugt)" }, verboten: { stroke: "#dc2626", dash: "2 5", label: "Verboten (keine Tür)" } };
const W = 150, H = 34, width = 1180;

/** Aktive Raumknoten (ohne Balkon) – dieselben wie im Raumprogramm angekreuzt. */
export const activeKinds = (doc: Doc) => Object.keys(doc.program.rooms).filter(k => k !== "balkon" && isActive(doc.program.rooms[k]));

/** Prüft Fäden gegen die Ebenen: Muss/Soll nur innerhalb derselben oder zur nächsten Ebene. */
export function problems(sx: SyntaxDef, kinds: string[], name: (k: string) => string): string[] {
  const out: string[] = [];
  for (const e of sx.edges) {
    if (!kinds.includes(e.a) || !kinds.includes(e.b)) continue;
    if (e.type === "verboten") continue;
    const d = sx.level[e.b] - sx.level[e.a];
    if (d < 0 || d > 1) out.push(`„${name(e.a)} → ${name(e.b)}“ überspringt oder kehrt Ebenen um (Ebene ${sx.level[e.a]} → ${sx.level[e.b]}).`);
    if (e.b === "flur") out.push("Der Foyer ist Wurzel und kann keinem Raum untergeordnet werden.");
  }
  kinds.filter(k => k !== "flur" && sx.level[k] >= 1 && !sx.edges.some(e => e.b === k && e.type !== "verboten" && sx.level[e.a] === sx.level[k] - 1 && kinds.includes(e.a)))
    .forEach(k => out.push(`„${name(k)}“ (Ebene ${sx.level[k]}) hat keinen Faden von der Ebene darüber.`));
  return out;
}

export function Syntax({ doc, defaults, edit, close }: { doc: Doc; defaults: SyntaxDef; edit: (fn: (d: Doc) => void) => void; close: () => void }) {
  const sx = completeSyntax(doc.program.syntax, doc.program.rooms);
  const kinds = activeKinds(doc);
  const name = (k: string) => k === "flur" ? "Foyer / Wohnungsflur" : doc.program.rooms[k]?.name || k;
  const [mode, setMode] = useState<"muss" | "soll" | "verboten">("muss");
  const [from, setFrom] = useState<string | null>(null);
  const [drag, setDrag] = useState<{ k: string; x: number; y: number; sx: number; sy: number; moved: boolean } | null>(null);
  const [note, setNote] = useState("");
  const svg = useRef<SVGSVGElement>(null);
  const put = (fn: (s: SyntaxDef) => void) => edit(d => { const s = completeSyntax(d.program.syntax, d.program.rooms); fn(s); d.program.syntax = s; });
  const lv = (k: string) => sx.level[k] ?? 1;

  // Layout: ein Band je Ebene
  const perLine = 7, pos: Record<string, [number, number]> = {};
  PUBLIC.forEach(([k], i) => pos[k] = [150 + i * 220, 36]);
  let y = 120; const bands: { y: number; h: number; i: number }[] = [];
  sx.levels.forEach((_, i) => {
    const list = kinds.filter(k => lv(k) === i), lines = Math.max(1, Math.ceil(list.length / perLine));
    bands.push({ y: y - 30, h: lines * 52 + 26, i });
    list.forEach((k, j) => { const line = Math.floor(j / perLine), n = Math.min(perLine, list.length - line * perLine);
      pos[k] = [110 + (width - 110) * ((j % perLine) + 0.5) / n, y + line * 52 + (j % 2) * 8]; });
    y += lines * 52 + 40;
  });

  const reaches = (start: string, target: string) => { const seen = [start];
    for (let i = 0; i < seen.length; i++) sx.edges.forEach(e => e.type !== "verboten" && e.a === seen[i] && !seen.includes(e.b) && seen.push(e.b)); return seen.includes(target); };
  const connect = (a: string, b: string) => {
    if (a === b) return;
    if (b === "flur" && mode !== "verboten") [a, b] = [b, a];
    if (mode !== "verboten" && reaches(b, a)) { setNote("Nicht möglich: Dadurch entstünde ein Kreis."); return; }
    setNote("");
    put(s => { s.edges = [...s.edges.filter(e => !((e.a === a && e.b === b) || (e.a === b && e.b === a))), { a, b, type: mode }];
      // Hierarchie anpassen: Ziel liegt mindestens eine Ebene unter der Quelle
      if (mode !== "verboten" && s.level[b] <= s.level[a] && b !== "flur") { s.level[b] = Math.min(s.level[a] + 1, s.levels.length); if (s.level[b] >= s.levels.length) s.levels.push(`Ebene ${s.levels.length}`); } });
  };
  const setLevel = (k: string, i: number) => put(s => { if (k !== "flur") s.level[k] = i; });
  const addLevel = () => put(s => { s.levels.push(`Ebene ${s.levels.length}`); });
  const removeLevel = (i: number) => put(s => {
    s.levels.splice(i, 1);
    Object.keys(s.level).forEach(k => { if (s.level[k] > i) s.level[k]--; else if (s.level[k] === i) s.level[k] = Math.max(1, i - 1); }); });
  const rename = (i: number, v: string) => put(s => { s.levels[i] = v; });
  const addThread = () => put(s => { const a = kinds.find(k => k !== "flur")!; s.edges.push({ a: "flur", b: a, type: "soll" }); });
  const edgeSet = (i: number, f: Partial<Thread>) => put(s => { s.edges[i] = { ...s.edges[i], ...f }; });

  const local = (e: React.PointerEvent): [number, number] => { const r = svg.current!.getBoundingClientRect(); return [(e.clientX - r.left) * width / r.width, (e.clientY - r.top) * width / r.width]; };
  const hit = (x: number, yy: number, not: string) => kinds.find(k => k !== not && Math.abs(pos[k][0] - x) < W / 2 && Math.abs(pos[k][1] - yy) < H / 2);
  const bandAt = (yy: number) => bands.find(b => yy >= b.y && yy <= b.y + b.h)?.i;
  const up = (e: React.PointerEvent) => {
    if (!drag) return; const [x, yy] = local(e);
    if (drag.moved) { const t = hit(x, yy, drag.k), b = bandAt(yy);
      if (t && drag.k !== "flur") { if (reaches(drag.k, t)) setNote("Nicht möglich: Der Zielknoten liegt unterhalb dieses Knotens.");
        else { setNote(""); put(s => { s.edges = [...s.edges.filter(e => !(e.b === drag.k && e.type !== "verboten") && !((e.a === t && e.b === drag.k) || (e.a === drag.k && e.b === t))), { a: t, b: drag.k, type: "muss" }];
          if (s.level[drag.k] <= s.level[t]) { s.level[drag.k] = s.level[t] + 1; while (s.levels.length <= s.level[drag.k]) s.levels.push(`Ebene ${s.levels.length}`); } }); } }
      else if (b != null && b >= 1) setLevel(drag.k, b); }
    else if (from && from !== drag.k) { connect(from, drag.k); setFrom(null); }
    else setFrom(from === drag.k ? null : drag.k);
    setDrag(null);
  };
  const line = (a: string, b: string) => { const [x1, y1] = pos[a], [x2, y2] = pos[b];
    return Math.abs(y1 - y2) < 20 ? `M${x1} ${y1 - H / 2}Q${(x1 + x2) / 2} ${y1 - 55} ${x2} ${y2 - H / 2}` : `M${x1} ${y1 + (y2 > y1 ? H / 2 : -H / 2)}L${x2} ${y2 + (y2 > y1 ? -H / 2 : H / 2)}`; };
  const issues = problems(sx, kinds, name);
  const opt = (list: string[]) => list.map(k => <option key={k} value={k}>{name(k)}</option>);

  return <div className="modal"><div className="wide syntax">
    <div className="title"><h3>Raumsyntax</h3><button onClick={close}>Raumsyntax schließen</button></div>
    <p className="hint">Die Knoten sind genau die Räume, die in der Raumbibliothek angekreuzt sind. Ebenen anlegen, umbenennen und löschen; Räume per Auswahl oder durch Ziehen in ein Band einer Ebene zuordnen; Fäden im Plan (erst übergeordneten, dann untergeordneten Knoten anklicken) oder in der Tabelle bearbeiten.</p>
    <div className="bar">Neuer Faden:{(["muss", "soll", "verboten"] as const).map(m => <button key={m} className={mode === m ? "active" : ""} onClick={() => setMode(m)}>{STYLE[m].label}</button>)}
      <button onClick={() => { put(s => { Object.assign(s, completeSyntax(structuredClone(defaults), doc.program.rooms)); const keep = (k: string) => k === "flur" || kinds.includes(k);
        s.edges = s.edges.filter(e => keep(e.a) && keep(e.b)); kinds.forEach(k => { if (k !== "flur" && !s.edges.some(e => e.b === k && e.type !== "verboten")) s.edges.push({ a: "flur", b: k, type: "muss" }); }); }); setFrom(null); setNote(""); }}>Vorlage: Flurerschließung</button>
      <button onClick={() => { put(s => { const open = ["wohnen_essen", "wohnen", "wohnkueche"];
        s.edges = [...s.edges.filter(e => e.b !== "kueche"), ...open.filter(a => kinds.includes(a)).map(a => ({ a, b: "kueche", type: "muss" as const }))]; if (kinds.includes("kueche")) s.level.kueche = 2; }); setFrom(null); setNote(""); }}>Vorlage: Küche über Wohnraum</button>
      <span className="hint">{note || (from ? `„${name(from)}“ gewählt – jetzt zweiten Knoten anklicken.` : "")}</span></div>

    <div className="bar"><b>Ebenen:</b>
      {sx.levels.map((l, i) => <span key={i} className="levelchip">
        <input aria-label={`Name Ebene ${i}`} key={l} defaultValue={l} onBlur={e => e.target.value.trim() && e.target.value !== l && rename(i, e.target.value.trim())} />
        {i > 1 && <button title="Ebene löschen (Räume rücken eine Ebene nach oben)" aria-label={`Ebene ${i} löschen`} onClick={() => removeLevel(i)}>×</button>}</span>)}
      <button onClick={addLevel}>+ Ebene</button></div>

    <svg ref={svg} viewBox={`0 0 ${width} ${y}`} onPointerMove={e => { if (drag) { const [x, yy] = local(e); setDrag({ ...drag, x, y: yy, moved: drag.moved || Math.hypot(x - drag.sx, yy - drag.sy) > 6 }); } }} onPointerUp={up} onPointerLeave={() => setDrag(null)}>
      <rect x={0} y={4} width={width} height={68} fill="#f3f4f6" /><text x={8} y={20} className="band">Öffentlich (fest)</text>
      {bands.map(b => <g key={b.i} data-band={b.i}><rect x={0} y={b.y} width={width} height={b.h} fill="#fafaf9" stroke="#e7e5e4" /><text x={8} y={b.y + 16} className="band">{b.i}: {sx.levels[b.i]}</text></g>)}
      <path d={PUBLIC.slice(0, -1).map((_, i) => `M${pos[PUBLIC[i][0]][0] + 75} 36H${pos[PUBLIC[i + 1][0]][0] - 75}`).join("")} stroke="#6b7280" strokeWidth={2} />
      <path d={`M${pos.eingang[0]} 53L${pos.flur[0]} ${pos.flur[1] - H / 2}`} stroke="#6b7280" strokeWidth={2} />
      {sx.edges.map((e, i) => pos[e.a] && pos[e.b] && <g key={i} className="thread" data-thread={e.a + "-" + e.b} onClick={() => put(s => { s.edges = s.edges.filter((_, j) => j !== i); })}>
        <title>{`${name(e.a)} → ${name(e.b)}: ${STYLE[e.type].label}. Klicken löscht.`}</title>
        <path d={line(e.a, e.b)} fill="none" stroke="transparent" strokeWidth={11} />
        <path d={line(e.a, e.b)} fill="none" stroke={STYLE[e.type].stroke} strokeWidth={e.type === "muss" ? 1.8 : 1.5} strokeDasharray={STYLE[e.type].dash} /></g>)}
      {PUBLIC.map(([k, l]) => <g key={k}><rect x={pos[k][0] - 75} y={19} width={150} height={H} rx={17} fill="#e0e7ff" stroke="#4338ca" /><text x={pos[k][0]} y={40} className="knot">{l}</text></g>)}
      {kinds.map(k => { const [x, yy] = drag?.k === k && drag.moved ? [drag.x, drag.y] : pos[k];
        return <g key={k} data-knot={k} className="node" pointerEvents={drag?.k === k && drag.moved ? "none" : undefined} onPointerDown={e => { e.preventDefault(); const [sx0, sy0] = local(e); setDrag({ k, x: sx0, y: sy0, sx: sx0, sy: sy0, moved: false }); }}>
          <rect x={x - W / 2} y={yy - H / 2} width={W} height={H} rx={17} fill={k === "flur" ? "#fde68a" : from === k ? "#bfdbfe" : "#fff"} stroke={from === k ? "#2563eb" : "#44403c"} />
          <text x={x} y={yy + 4} className="knot">{name(k)}</text></g>; })}
    </svg>

    {issues.length > 0 && <div className="warn" role="alert"><b>Hinweise zur Raumsyntax</b><ul>{issues.map((t, i) => <li key={i}>{t}</li>)}</ul></div>}

    <h4>Beziehungen</h4>
    <table className="grid" data-table="threads"><thead><tr><th>Von (übergeordnet)</th><th>Art</th><th>Nach (untergeordnet)</th><th /></tr></thead>
      <tbody>{sx.edges.map((e, i) => (kinds.includes(e.a) && kinds.includes(e.b)) && <tr key={i}>
        <td><select aria-label={`Faden ${i + 1} von`} value={e.a} onChange={ev => edgeSet(i, { a: ev.target.value })}>{opt(kinds)}</select></td>
        <td><select aria-label={`Faden ${i + 1} Art`} value={e.type} onChange={ev => edgeSet(i, { type: ev.target.value as Thread["type"] })}>{Object.entries(STYLE).map(([v, s]) => <option key={v} value={v}>{s.label}</option>)}</select></td>
        <td><select aria-label={`Faden ${i + 1} nach`} value={e.b} onChange={ev => edgeSet(i, { b: ev.target.value })}>{opt(kinds)}</select></td>
        <td><button aria-label={`Faden ${i + 1} löschen`} onClick={() => put(s => { s.edges = s.edges.filter((_, j) => j !== i); })}>Löschen</button></td></tr>)}</tbody></table>
    <button onClick={addThread}>+ Beziehung</button>

    <h4>Ebene je Raum</h4>
    <table className="grid" data-table="levels"><tbody>{kinds.filter(k => k !== "flur").map(k => <tr key={k}><td>{name(k)}</td>
      <td><select aria-label={`Ebene ${name(k)}`} value={lv(k)} onChange={e => setLevel(k, Number(e.target.value))}>{sx.levels.map((l, i) => i > 0 && <option key={i} value={i}>{i}: {l}</option>)}</select></td></tr>)}</tbody></table>
    <p className="hint">Muss-Fäden verwirft der Generator nie. Soll-Fäden fließen in die Bewertung ein, Verboten-Fäden verhindern eine Tür. Räume ohne Faden werden vom Flur erschlossen. Essen ist im Raum „Wohnen / Essen“ enthalten.</p>
  </div></div>;
}
