import React, { useState } from "react";
export type Pt = [number, number];
export type El = { id: string; points: Pt[]; closed: boolean; layer: string; role: string };
export type Core = { id: string; kind: string; x: number; y: number; w: number; h: number; rot: number; locked?: boolean };
export type Wall = { id: string; a: Pt; b: Pt; type: string; thickness: number | null };
export type RoomDef = { name: string; min: number; target: number; max: number; minWidth: number; minDepth: number; window: string; active?: boolean; base?: string };
export type TypeDef = { id: string; name: string; zimmer: number; min: number; target: number; max: number; count: number; rooms: Record<string, number> };
export type Thread = { a: string; b: string; type: "muss" | "soll" | "verboten" };
export type SyntaxDef = { edges: Thread[]; levels: string[]; level: Record<string, number> };
export type ProgramDef = { syntax: SyntaxDef; rooms: Record<string, RoomDef>; types: TypeDef[]; corridor: number };
export type Apartment = { id: string; typeId: string; points: Pt[]; side: string; depth: number | null };
export type Defaults = { walls: Record<string, number>; program: ProgramDef };
export type Variant = { id: string; name: string; favorite?: boolean; stamp: string; score: number | null; strategy: string; parts: Record<string, number>; metrics: any;
  apartments: Apartment[]; core: Core[]; circulation: Pt[][]; preview: { points: Pt[]; kind: string }[] };
export type Doc = { circulation: Pt[][]; variants: Variant[]; program: ProgramDef; apartments: Apartment[]; version: 1; name: string; meta: Record<string, string>; wallThickness: Record<string, number>;
  elements: El[]; core: Core[]; walls: Wall[]; calibrated: boolean; unitSource: string };
export const ROLES: Record<string, [string, string]> = {
  unbestimmt: ["Nicht zugewiesen", "#8a8f98"], umriss: ["Gebäudeumriss", "#111827"], innenhof: ["Innenhof", "#0f766e"],
  bestandswand: ["Bestandswand (unverändert)", "#7c2d12"], stuetze: ["Tragende Stütze", "#b45309"], schacht: ["Bestandsschacht", "#6d28d9"],
  oeffnung: ["Öffnung", "#0284c7"], sperrzone: ["Sperrzone / nicht bebaubar", "#dc2626"], kern: ["Bestandskern", "#be185d"], ignorieren: ["Ignorieren", "#d1d5db"] };
export const WALLS: Record<string, string> = { aussenwand: "Außenwand", wohnungstrennwand: "Wohnungstrennwand",
  trennwand_treppenraum: "Wohnungstrennwand zum Treppenraum", interne_trennwand: "Interne Wohnungstrennwand",
  badtrennwand: "Badezimmertrennwand", leichte_innenwand: "Leichte Innenwand", schachtwand: "Schachtwand" };
export const KINDS: Record<string, [string, number, number]> = { treppenraum: ["Treppenraum", 2750, 5000],
  aufzug: ["Aufzugsschacht", 1800, 2100], vorraum: ["Vorraum", 2000, 2000], schacht: ["Installationsschacht", 600, 400] };
export const LAENDER = ["Baden-Württemberg","Bayern","Berlin","Brandenburg","Bremen","Hamburg","Hessen","Mecklenburg-Vorpommern","Niedersachsen","Nordrhein-Westfalen","Rheinland-Pfalz","Saarland","Sachsen","Sachsen-Anhalt","Schleswig-Holstein","Thüringen"];
export const emptyDoc = (def: Defaults): Doc => ({ version: 1, name: "Neues Projekt", meta: {}, wallThickness: { ...def.walls },
  elements: [], core: [], walls: [], apartments: [], circulation: [], variants: [], program: structuredClone(def.program), calibrated: false, unitSource: "" });
// ergänzt fehlende Felder, damit Projekte aus Phase 1 weiter geladen werden können
export const isActive = (r?: RoomDef) => !!r && r.active !== false;
/** Ebenen aus den Fäden ableiten (nur für ältere Projekte ohne gespeicherte Ebenen). */
export function completeSyntax(s: Partial<SyntaxDef> | undefined, rooms: Record<string, RoomDef>): SyntaxDef {
  const edges = s?.edges ?? [], kinds = Object.keys(rooms).filter(k => k !== "balkon" && isActive(rooms[k]));
  const auto: Record<string, number> = { flur: 0 };
  for (const types of [["muss"], ["muss", "soll"]]) { const q = Object.keys(auto);
    for (let i = 0; i < q.length; i++) for (const e of edges) if (types.includes(e.type) && e.a === q[i] && kinds.includes(e.b) && !(e.b in auto)) { auto[e.b] = auto[e.a] + 1; q.push(e.b); } }
  const level: Record<string, number> = { ...(s?.level ?? {}) };
  kinds.forEach(k => { if (!(k in level)) level[k] = auto[k] ?? 1; }); level.flur = 0;
  const n = Math.max(2, (s?.levels ?? []).length, ...kinds.map(k => level[k] + 1));
  const levels = [...(s?.levels ?? [])]; for (let i = levels.length; i < n; i++) levels.push(i === 0 ? "Ebene 0 · Foyer" : `Ebene ${i}`);
  return { edges, levels, level };
}
export const normalize = (d: any, def: Defaults): Doc => { const e = emptyDoc(def);
  const rooms = { ...e.program.rooms, ...d.program?.rooms };
  return { ...e, ...d, wallThickness: { ...e.wallThickness, ...d.wallThickness },
    program: { ...e.program, ...d.program, rooms, syntax: completeSyntax(d.program?.syntax ?? def.program.syntax, rooms) } }; };
export const nextId = (prefix: string, items: { id: string }[]) => {
  let n = 1; while (items.some(i => i.id === prefix + n)) n++; return prefix + n; };
export const fmt = (v: number | null | undefined, d = 2) => v == null ? "–" : v.toLocaleString("de-DE", { minimumFractionDigits: d, maximumFractionDigits: d });
import { staticApi } from "./webapi";
export async function api(path: string, body: unknown = {}) {
  if ((window as any).STATIC) return staticApi(path, body);
  const r = await fetch("/api/" + path, { method: "POST", headers: { "X-Token": (window as any).TOKEN }, body: JSON.stringify(body) });
  const j = await r.json(); if (!r.ok) throw new Error(j.error || "Fehler " + r.status); return j;
}
export function Num({ value, onChange, min }: { value: number; onChange: (v: number) => void; min?: number }) {
  const [text, setText] = useState<string | null>(null);
  const done = () => { if (text != null) { const v = Number(text.replace(",", ".")); if (text.trim() && isFinite(v) && (min == null || v >= min) && v !== value) onChange(v); setText(null); } };
  return <input inputMode="decimal" value={text ?? String(Math.round(value * 100) / 100).replace(".", ",")} onChange={e => setText(e.target.value)}
    onBlur={done} onKeyDown={e => { if (e.key === "Enter") done(); if (e.key === "Escape") setText(null); }} />;
}
