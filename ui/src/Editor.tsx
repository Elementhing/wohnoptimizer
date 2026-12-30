import React, { useEffect, useRef, useState } from "react";
import { Doc, Pt, ROLES, KINDS, fmt } from "./model";

export type Sel = { type: "el" | "core" | "wall" | "apt"; id: string; room?: number } | null;
export type Tool = "select" | "calibrate" | "wall" | "stuetze" | "sperrzone" | "wohnung";
type Props = { doc: Doc; result: any; sel: Sel; setSel: (s: Sel) => void; tool: Tool; layers: Record<string, boolean>;
  commit: (d: Doc) => void; onCalibrate: (a: Pt, b: Pt) => void; onWall: (a: Pt, b: Pt) => void; onRect: (a: Pt, b: Pt) => void; fitKey: number };

export function Editor(p: Props) {
  const svg = useRef<SVGSVGElement>(null);
  const [view, setView] = useState({ cx: 10000, cy: 6000, s: 0.04 }); // s = Pixel je mm
  const [size, setSize] = useState({ w: 800, h: 600 });
  const [draft, setDraft] = useState<Doc | null>(null);
  const [first, setFirst] = useState<Pt | null>(null);
  const [mouse, setMouse] = useState<Pt>([0, 0]);
  const drag = useRef<any>(null);
  const doc = draft || p.doc;

  useEffect(() => { const o = new ResizeObserver(([e]) => setSize({ w: e.contentRect.width, h: e.contentRect.height }));
    o.observe(svg.current!); return () => o.disconnect(); }, []);
  useEffect(() => setFirst(null), [p.tool, p.fitKey]);
  useEffect(() => {
    const pts = p.doc.elements.flatMap(e => e.points); if (!pts.length) return;
    const xs = pts.map(q => q[0]), ys = pts.map(q => q[1]);
    const [a, b, c, d] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const r = svg.current!.getBoundingClientRect();
    setView({ cx: (a + b) / 2, cy: (c + d) / 2, s: Math.min(r.width / (b - a + 4000), r.height / (d - c + 4000)) });
  }, [p.fitKey]);

  const X = (x: number) => (x - view.cx) * view.s + size.w / 2;
  const Y = (y: number) => size.h / 2 - (y - view.cy) * view.s;
  const world = (e: { clientX: number; clientY: number }): Pt => { const r = svg.current!.getBoundingClientRect();
    return [view.cx + (e.clientX - r.left - r.width / 2) / view.s, view.cy - (e.clientY - r.top - r.height / 2) / view.s]; };
  const snap = (q: Pt): Pt => {
    const near = [...doc.elements.flatMap(e => e.points), ...doc.walls.flatMap(w => [w.a, w.b]), ...(p.result?.inner || []),
      // Fangpunkte an Wohnungen: Ecke selbst und im Abstand der Wohnungstrennwand
      ...doc.apartments.flatMap(a => a.points.flatMap(([x, y]) => { const t = doc.wallThickness.wohnungstrennwand; return [[x, y], [x + t, y], [x - t, y], [x, y + t], [x, y - t]]; }))] as Pt[];
    let best: Pt | null = null, bd = 10 / view.s;
    for (const n of near) { const d = Math.hypot(n[0] - q[0], n[1] - q[1]); if (d < bd) { bd = d; best = n; } }
    return best || [Math.round(q[0] / 25) * 25, Math.round(q[1] / 25) * 25];
  };
  const path = (pts: number[][], closed = true) => "M" + pts.map(q => `${X(q[0])} ${Y(q[1])}`).join("L") + (closed ? "Z" : "");

  useEffect(() => { const node = svg.current!; const wheel = (e: WheelEvent) => { e.preventDefault();
      const r = node.getBoundingClientRect(), dx = e.clientX - r.left - r.width / 2, dy = e.clientY - r.top - r.height / 2;
      setView(v => { const s = Math.min(2, Math.max(0.002, v.s * Math.exp(-e.deltaY * 0.0015)));
        return { s, cx: v.cx + dx / v.s - dx / s, cy: v.cy - dy / v.s + dy / s }; }); };
    node.addEventListener("wheel", wheel, { passive: false }); return () => node.removeEventListener("wheel", wheel); }, []);

  function down(e: React.PointerEvent, sel: Sel = null, handle: number | null = null) {
    e.stopPropagation(); if (e.button > 1) return;
    svg.current!.setPointerCapture(e.pointerId);
    const q = world(e);
    if (e.button === 0 && p.tool !== "select") {
      const s = snap(q);
      if (!first) setFirst(s);
      else { if (Math.hypot(s[0] - first[0], s[1] - first[1]) > 1) (p.tool === "calibrate" ? p.onCalibrate : p.tool === "wall" ? p.onWall : p.onRect)(first, s); setFirst(null); }
      return;
    }
    if (e.button === 0 && sel) { p.setSel(sel); drag.current = { sel, handle, start: q, doc: p.doc }; }
    else { drag.current = { pan: true, x: e.clientX, y: e.clientY, view, moved: false }; }
  }
  function move(e: React.PointerEvent) {
    const q = world(e); setMouse(p.tool === "select" ? q : snap(q));
    const g = drag.current; if (!g) return;
    if (g.pan) { const dx = e.clientX - g.x, dy = e.clientY - g.y; if (Math.hypot(dx, dy) > 3) g.moved = true;
      setView({ ...g.view, cx: g.view.cx - dx / g.view.s, cy: g.view.cy + dy / g.view.s }); return; }
    if (!g.moved && Math.hypot(q[0] - g.start[0], q[1] - g.start[1]) * view.s < 4) return;
    g.moved = true;
    const d: Doc = structuredClone(g.doc), dx = Math.round((q[0] - g.start[0]) / 25) * 25, dy = Math.round((q[1] - g.start[1]) / 25) * 25;
    if (g.sel.type === "core") { const c = d.core.find(c => c.id === g.sel.id)!; if (c.locked) return; c.x += dx; c.y += dy; }
    if (g.sel.type === "wall") { const w = d.walls.find(w => w.id === g.sel.id)!;
      if (g.handle === 0) w.a = snap(q); else if (g.handle === 1) w.b = snap(q);
      else { w.a = [w.a[0] + dx, w.a[1] + dy]; w.b = [w.b[0] + dx, w.b[1] + dy]; } }
    if (g.sel.type === "apt") { const ap = d.apartments.find(x => x.id === g.sel.id)!;
      if (g.handle == null) ap.points = ap.points.map(([x, y]) => [x + dx, y + dy] as Pt);
      else { const o = ap.points, h = g.handle, old = o[h], s = snap(q);
        // Rechtecke bleiben beim Ziehen einer Ecke rechtwinklig (Alt zieht nur die Ecke)
        const rect = o.length === 4 && o.every((a, i) => a[0] === o[(i + 1) % 4][0] || a[1] === o[(i + 1) % 4][1]);
        ap.points = o.map((v, i) => i === h ? s : rect && !e.altKey ? [v[0] === old[0] ? s[0] : v[0], v[1] === old[1] ? s[1] : v[1]] : v); } }
    if (g.sel.type === "el") { if (g.handle == null) return; // Originalgeometrie nur über Eckpunkte ändern
      d.elements.find(x => x.id === g.sel.id)!.points[g.handle] = [Math.round(q[0]), Math.round(q[1])]; }
    g.result = d; setDraft(d);
  }
  function up() {
    const g = drag.current; drag.current = null;
    if (g?.pan && !g.moved) p.setSel(null);
    if (g?.result) p.commit(g.result);
    setDraft(null);
  }
  const isSel = (type: string, id: string) => p.sel?.type === type && p.sel.id === id;
  const bad = (id: string) => p.result?.invalid?.includes(id);
  const res = draft ? null : p.result;
  const outline = doc.elements.find(e => e.role === "umriss");
  const courts = doc.elements.filter(e => e.role === "innenhof");
  const step = [100, 250, 500, 1000, 2000, 5000, 10000, 20000].find(v => v * view.s > 60) || 50000;
  const dimLine = (a: number[], b: number[], key: string, off = 22) => {
    const ax = X(a[0]), ay = Y(a[1]), bx = X(b[0]), by = Y(b[1]), l = Math.hypot(bx - ax, by - ay);
    if (l < 45) return null;
    let ang = Math.atan2(by - ay, bx - ax) * 180 / Math.PI; if (ang > 90 || ang <= -90) ang += 180;
    const area = outline!.points.reduce((s, q, i, arr) => { const r = arr[(i + 1) % arr.length]; return s + q[0] * r[1] - r[0] * q[1]; }, 0);
    const sg = area > 0 ? 1 : -1, nx = -sg * (by - ay) / l, ny = sg * (bx - ax) / l;
    return <g key={key} className="dim"><path d={`M${ax} ${ay}l${nx * off} ${ny * off}L${bx + nx * off} ${by + ny * off}L${bx} ${by}`} />
      <text transform={`translate(${(ax + bx) / 2 + nx * (off + 10)} ${(ay + by) / 2 + ny * (off + 10)}) rotate(${ang})`}>{fmt(Math.hypot(b[0] - a[0], b[1] - a[1]) / 1000)} m</text></g>;
  };

  return <div className="canvas">
    <svg ref={svg} onPointerDown={e => down(e)} onPointerMove={move} onPointerUp={up} onPointerCancel={up}
      style={{ cursor: p.tool === "select" ? "default" : "crosshair" }}>
      {res?.inner && p.layers.aussenwand && outline && <path fillRule="evenodd" fill="#c9ccd1"
        d={path(outline.points) + path(res.inner) + courts.map((c, i) => res.holes[i] ? path(c.points) + path(res.holes[i]) : "").join("")} />}
      {res?.inner && p.layers.aussenwand && <path d={path(res.inner) + res.holes.map((h: number[][]) => path(h)).join("")} fill="none" stroke="#374151" />}
      {doc.elements.filter(e => p.layers.import && (e.role !== "ignorieren" || isSel("el", e.id))).map(e => {
        const color = isSel("el", e.id) ? "#2563eb" : bad(e.id) ? "#dc2626" : ROLES[e.role][1];
        const filled = e.closed && ["stuetze", "schacht", "sperrzone", "kern", "bestandswand"].includes(e.role);
        return <g key={e.id} data-id={e.id}>
          <path d={path(e.points, e.closed)} fill={filled ? color : "none"} fillOpacity={0.2} stroke={color}
            strokeWidth={isSel("el", e.id) ? 3 : e.role === "umriss" ? 2 : 1.2} strokeDasharray={e.role === "unbestimmt" || e.role === "sperrzone" ? "6 4" : undefined} />
          <path d={path(e.points, e.closed)} fill="none" stroke="transparent" strokeWidth={9} pointerEvents="stroke" onPointerDown={v => down(v, { type: "el", id: e.id })} />
        </g>; })}
      {p.layers.wohnungen && doc.apartments.map(a => { const info = res?.apartments?.find((x: any) => x.id === a.id);
        const on = isSel("apt", a.id), cx = a.points.reduce((s, q) => s + q[0], 0) / a.points.length, top = Math.max(...a.points.map(q => q[1]));
        return <g key={a.id} data-id={a.id}>
          <path d={path(a.points)} fill={bad(a.id) ? "#fee2e2" : "#fefce8"} stroke={bad(a.id) ? "#dc2626" : on ? "#2563eb" : "#854d0e"} strokeWidth={on ? 3 : 2}
            onPointerDown={v => down(v, { type: "apt", id: a.id })} />
          {info?.rooms.map((r: any, i: number) => { const x = r.points.reduce((s: number, q: number[]) => s + q[0], 0) / r.points.length, y = r.points.reduce((s: number, q: number[]) => s + q[1], 0) / r.points.length;
            const w = r.width * 1000 * view.s;
            return <g key={i} data-room={a.id + "-" + i} onPointerDown={v => down(v, { type: "apt", id: a.id, room: i })}>
              <title>{`${r.name}: ${fmt(r.area)} m²${r.issues.length ? " – " + r.issues.join(", ") : ""}`}</title>
              <path d={path(r.points)} fill={on && p.sel?.room === i ? "#bfdbfe" : r.issues.length ? "#ffedd5" : "#fff"} stroke="#6b7280" />
              {p.layers.texte && w > 45 && <text className="label" x={X(x)} y={Y(y) - 3}>{w > r.name.length * 6 ? r.name : r.name.slice(0, Math.floor(w / 7)) + "…"}<tspan x={X(x)} dy="13">{fmt(r.area)} m²</tspan></text>}
            </g>; })}
          {info?.rooms.flatMap((r: any) => r.doors || []).concat(info?.entry ? [info.entry] : []).map((t: any, i: number) => {
            const [ux, uy] = t.dir, h = 450, x1 = t.at[0] - ux * h, y1 = t.at[1] - uy * h, x2 = t.at[0] + ux * h, y2 = t.at[1] + uy * h;
            return <g key={"t" + i} className="door" pointerEvents="none"><path d={path([[x1, y1], [x2, y2]], false)} stroke="#fff" strokeWidth={5} />
              <path d={path([[x1, y1], [x1 - uy * 2 * h, y1 + ux * 2 * h]], false)} stroke="#b91c1c" strokeWidth={1.5} />
              <path d={path([[x1 - uy * 2 * h, y1 + ux * 2 * h], [x2, y2]], false)} stroke="#b91c1c" strokeDasharray="2 3" fill="none" /></g>; })}
          {p.layers.texte && <text className="label apt" x={X(cx)} y={Y(top) - 5}>{a.id}{info?.area != null ? ` · ${fmt(info.area, 1)} m²` : ""}</text>}
        </g>; })}
      {p.layers.wohnungen && doc.circulation.map((c, i) => <path key={"f" + i} data-circ={i} d={path(c)} fill="#dbeafe" stroke="#1d4ed8" strokeDasharray="6 4" />)}
      {p.layers.waende && doc.walls.map(w => { const l = Math.hypot(w.b[0] - w.a[0], w.b[1] - w.a[1]) || 1;
        const t = w.thickness || doc.wallThickness[w.type], nx = -(w.b[1] - w.a[1]) / l * t / 2, ny = (w.b[0] - w.a[0]) / l * t / 2;
        return <path key={w.id} data-id={w.id} onPointerDown={v => down(v, { type: "wall", id: w.id })}
          d={path([[w.a[0] + nx, w.a[1] + ny], [w.a[0] - nx, w.a[1] - ny], [w.b[0] - nx, w.b[1] - ny], [w.b[0] + nx, w.b[1] + ny]])}
          fill={isSel("wall", w.id) ? "#93c5fd" : "#9ca3af"} stroke={bad(w.id) ? "#dc2626" : "#1f2937"} />; })}
      {p.layers.kern && doc.core.map(c => { const k = Math.cos(c.rot * Math.PI / 180), s = Math.sin(c.rot * Math.PI / 180);
        const at = (u: number, v: number): Pt => [c.x + u * c.w * k - v * c.h * s, c.y + u * c.w * s + v * c.h * k];
        const q = [at(-.5, -.5), at(.5, -.5), at(.5, .5), at(-.5, .5)];
        const color = bad(c.id) ? "#dc2626" : isSel("core", c.id) ? "#2563eb" : "#1f2937";
        return <g key={c.id} data-id={c.id} onPointerDown={v => down(v, { type: "core", id: c.id })}>
          <path d={path(q)} fill={bad(c.id) ? "#fee2e2" : "#eef2ff"} stroke={color} strokeWidth={isSel("core", c.id) ? 3 : 1.5} />
          {c.kind === "aufzug" && <path d={path([q[0], q[2]], false) + path([q[1], q[3]], false)} stroke={color} />}
          {p.layers.texte && <text className="label" x={X(c.x)} y={Y(c.y)}>{KINDS[c.kind][0]}<tspan x={X(c.x)} dy="13">{fmt(c.w * c.h / 1e6)} m²</tspan></text>}
        </g>; })}
      {p.layers.masse && outline?.closed && outline.points.map((a, i) => dimLine(a, outline.points[(i + 1) % outline.points.length], "d" + i))}
      {p.tool === "select" && doc.elements.filter(e => isSel("el", e.id) && e.points.length <= 80).flatMap(e => e.points.map((q, i) =>
        <circle key={i} className="handle" cx={X(q[0])} cy={Y(q[1])} r={5} onPointerDown={v => down(v, { type: "el", id: e.id }, i)} />))}
      {p.tool === "select" && doc.walls.filter(w => isSel("wall", w.id)).flatMap(w => [w.a, w.b].map((q, i) =>
        <circle key={i} className="handle" cx={X(q[0])} cy={Y(q[1])} r={5} onPointerDown={v => down(v, { type: "wall", id: w.id }, i)} />))}
      {p.tool === "select" && doc.apartments.filter(a => isSel("apt", a.id)).flatMap(a => a.points.map((q, i) =>
        <circle key={i} className="handle" cx={X(q[0])} cy={Y(q[1])} r={5} onPointerDown={v => down(v, { type: "apt", id: a.id }, i)} />))}
      {first && <g className="dim"><path d={path([first, mouse], false)} /><circle cx={X(first[0])} cy={Y(first[1])} r={4} />
        <text x={X(mouse[0]) + 40} y={Y(mouse[1]) - 10}>{fmt(Math.hypot(mouse[0] - first[0], mouse[1] - first[1]) / 1000, 3)} m</text></g>}
    </svg>
    <div className="status"><span className="scale" style={{ width: step * view.s }}>{fmt(step / 1000, step < 1000 ? 2 : 0)} m</span>
      <span>x {fmt(mouse[0] / 1000)} m · y {fmt(mouse[1] / 1000)} m</span></div>
  </div>;
}
