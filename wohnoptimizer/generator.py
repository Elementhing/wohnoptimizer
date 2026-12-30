"""Automatischer Grundriss-Generator (deterministisch bei gleichem Startwert).

Ablauf: Umriss in rechteckige Gebäudeabschnitte zerlegen, je Abschnitt Erschließung wählen
(Spänner, Mittelflur, einseitiger Flur), Wohnungsmix verteilen, Räume aufteilen,
Muss-Kriterien prüfen, bewerten, beste unterschiedliche Lösungen zurückgeben."""
import random, time
from collections import Counter
from .geometrie import polygon as G
from .geometrie import aufteilung as A
from .geometrie import syntax as S
from .geometrie.analyse import analyze, WALL_DEFAULTS
from .geometrie.wohnungen import program_of, room_list

# Kernanzahlen: None = automatisch
DEFAULTS = {"count": 6, "seed": 1, "iterations": 300, "timeLimit": 120, "mode": "mix", "types": [],
            "stairs": None, "lifts": 0, "vestibules": None, "shafts": 0, "roomsStrict": False, "tolerance": 25,
            "maxCorridor": 0, "corridors": "verbunden", "corridorWidth": 1500, "plan": "auto", "sharedCorridor": True,
            "weights": {"flaeche": 3, "raeume": 4, "erschliessung": 2, "ausnutzung": 5, "syntax": 2}}
STAIR_W, STAIR_D, LANDING, LIFT_W, LIFT_D = 2750, 5000, 1500, 1800, 2100
SHAFT_W, SHAFT_D = 600, 400  # Entwurfsmaße (mm)
NAMES = {"mittel": "Mittelflur (Zweibund)", "einseitig": "Einseitiger Flur (Einbund)"}
DEPTH = (4500, 10500)
DOOR_END = 1500  # Mindestlänge der Eingangskante am Flurende
DOOR_FRAC = 0.4  # Anteil der Wohnungsbreite am Flurende, in dem die Tür liegen muss
MIN_WIDTH = 3300  # kleinste Wohnungsbreite (Entwurfsannahme), damit keine Schlitze entstehen  # zulässige Wohnungstiefe (Entwurfsannahme)

def rect(x0, y0, x1, y1): return [(x0,y0),(x1,y0),(x1,y1),(x0,y1)]

def decompose(rings, axis):
    """Rechtwinkliges Polygon (mit Löchern) in Streifen entlang axis zerlegen."""
    o = 1-axis
    cuts = sorted({round(p[axis]) for r in rings for p in r})
    parts, open_ = [], {}
    for a, b in zip(cuts, cuts[1:]):
        m = (a+b)/2
        hits = sorted(p[o] for r in rings for p, q in G.edges(r) if (p[axis]-m)*(q[axis]-m) < 0)
        now = {(round(hits[i]), round(hits[i+1])) for i in range(0, len(hits)-1, 2)}
        for k in list(open_):
            if k not in now: parts.append((open_.pop(k), a, k))
        for k in now: open_.setdefault(k, a)
    parts += [(s, cuts[-1], k) for k, s in open_.items()]
    return sorted(rect(s, k[0], e, k[1]) if axis == 0 else rect(k[0], s, k[1], e) for s, e, k in parts)

def separate(rects, gap):
    """Lässt zwischen aneinanderstoßenden Gebäudeabschnitten Platz für die Trennwand."""
    out = []
    for r in rects:
        box = [r[0][0], r[0][1], r[2][0], r[2][1]]
        for q in out:
            for a in (0, 1):
                o = 1-a
                if min(box[o+2], q[2][o])-max(box[o], q[0][o]) <= 0: continue
                if 0 <= box[a]-q[2][a] < gap: box[a] = q[2][a]+gap
                elif 0 <= q[0][a]-box[a+2] < gap: box[a+2] = q[0][a]-gap
        if box[2] > box[0] and box[3] > box[1]: out.append(rect(*box))
    return out

class Wing:
    """Lokales System: u entlang der langen Seite, v quer."""
    def __init__(self, r, facades):
        x0, y0 = r[0]; x1, y1 = r[2]
        self.swap = (y1-y0) > (x1-x0)
        self.u0, self.v0 = (y0, x0) if self.swap else (x0, y0)
        self.L, self.D = ((y1-y0), (x1-x0)) if self.swap else ((x1-x0), (y1-y0))
        self.lit = [A.facade_length(self.box(0, v, self.L, v+(1 if v == 0 else -1)), facades) > self.L*0.3 for v in (0, self.D)]
    def pt(self, u, v):
        u, v = self.u0+u, self.v0+v
        return (v, u) if self.swap else (u, v)
    def box(self, u0, v0, u1, v1):
        p = [self.pt(u0,v0), self.pt(u1,v0), self.pt(u1,v1), self.pt(u0,v1)]
        xs, ys = zip(*p); return rect(min(xs), min(ys), max(xs), max(ys))

class Context:
    def __init__(self, doc, settings):
        self.walls = {**WALL_DEFAULTS, **doc.get("wallThickness", {})}
        self.program = program_of(doc)
        self.types = {t["id"]: t for t in self.program["types"]}
        from .geometrie.wohnungen import active_kinds
        self.kinds = active_kinds(self.program)
        self.full = {}
        base = analyze({**doc, "apartments": [], "core": [], "circulation": [], "walls": []})
        errs = [m["text"] for m in base["messages"] if m["level"] == "fehler"]
        if errs: raise ValueError("Generierung nicht möglich: "+" ".join(errs[:3]))
        self.rings = [base["inner"]]+base["holes"]
        for r in self.rings:
            if any(abs(a[0]-b[0]) > 2 and abs(a[1]-b[1]) > 2 for a, b in G.edges(r)):
                raise ValueError("Der Generator verarbeitet derzeit nur rechtwinklige, achsparallele Umrisse. Schräge oder gekrümmte Kanten sind noch nicht unterstützt.")
        self.rings = [G.clean([(round(x), round(y)) for x, y in r]) for r in self.rings]
        self.facades = [e for r in self.rings for e in G.edges(r)]
        self.blocked = [[tuple(p) for p in e["points"]] for e in doc["elements"] if e["role"] in ("sperrzone","kern","schacht") and e["closed"]]
        self.cache = {}

    def subdivide(self, tid, poly, side, entrance):
        """Mit Zwischenspeicher: gleiche Wohnung in gleicher Lage relativ zu Fassade und Eingang."""
        x0, y0 = poly[0]
        shift = lambda p: (round(p[0]-x0), round(p[1]-y0))
        local_f = []
        for a, b in G.edges(poly):
            if A.facade_length([a, b, a], self.facades) > 0:
                local_f.append(((shift(a), shift(b)), round(A.facade_length([a, b, a], self.facades))))
        key = (tid, shift(poly[2]), side, tuple(map(shift, entrance)), tuple(local_f))
        if key not in self.cache:
            lib = self.program["rooms"]
            rooms = room_list(self.program, self.types[tid], lambda *a: None)
            res = A.subdivide(poly, rooms, {**lib["flur"], "kind": "flur"}, self.program["corridor"], self.walls,
                              self.facades, side, None, entrance, self.program["syntax"]["edges"])
            self.cache[key] = (res, (x0, y0))
        (rooms, s, problem), (ox, oy) = self.cache[key]
        return [{**r, "points": [(x-ox+x0, y-oy+y0) for x, y in r["points"]]} for r in rooms], s, problem

def side_name(wing, high):
    """Seite im Plan für die Wandseite v=0 bzw. v=D eines Abschnitts."""
    if wing.swap: return "rechts" if high else "links"
    return "oben" if high else "unten"

def width_limits(ctx, tid, depth):
    """Zulässige Breite einer Wohnung bei gegebener Tiefe (Bruttofläche = Netto + ca. 5 % Innenwände)."""
    t = ctx.types[tid]
    lo, hi = max(MIN_WIDTH, t["min"]*1e6*1.06/depth), t["max"]*1e6*1.04/depth
    return lo, max(lo, hi), min(max(lo, t["target"]*1e6*1.05/depth), max(lo, hi))

def fit_widths(ctx, tids, avail, depth):
    """Breiten im zulässigen Bereich, Summe = min(avail, Summe der Höchstbreiten). None, wenn nicht passend."""
    lim = [width_limits(ctx, t, depth) for t in tids]
    lo, hi, tg = [x[0] for x in lim], [x[1] for x in lim], [x[2] for x in lim]
    if sum(lo) > avail+0.5: return None
    cap = min(avail, sum(hi))
    w = [min(h, max(l, t)) for l, h, t in zip(lo, hi, tg)]
    for _ in range(40):
        d = cap-sum(w)
        if abs(d) < 0.5: break
        idx = [i for i in range(len(w)) if (d > 0 and w[i] < hi[i]-1e-6) or (d < 0 and w[i] > lo[i]+1e-6)]
        if not idx: break
        slack = [(hi[i]-w[i]) if d > 0 else (w[i]-lo[i]) for i in idx]
        for i, sl in zip(idx, slack): w[i] += d*sl/sum(slack)
    out = [int(round(x/10)*10) for x in w]
    out[-1] += int(round(cap))-sum(out)  # Rundungsrest in die letzte Wohnung: keine Lücke
    return out

def sample_row(ctx, rng, types, depth, length, slots, gap):
    """Zufällige Folge von Wohnungstypen, die die Zeile (fast) lückenlos füllt."""
    if length <= 0: return []
    lim = {t: width_limits(ctx, t, depth) for t in types}
    best = None
    for _ in range(40):
        seq, lo, hi = [], 0, 0
        for _ in range(14):
            opts = [t for t in types]; rng.shuffle(opts)
            for t in opts:
                nlo = lo+lim[t][0]
                if nlo+(len(seq)+len(slots))*gap+sum(slots) <= length+0.5: break
            else: break
            seq.append(t); lo = nlo; hi += lim[t][1]
            avail = length-sum(slots)-(len(seq)+len(slots)-1)*gap
            if lo <= avail <= hi:
                if rng.random() < 0.55: return list(seq)
                best = list(seq) if best is None else best
            elif avail > hi: continue
        avail = length-sum(slots)-(len(seq)+len(slots)-1)*gap
        if seq and lo <= avail and (best is None or avail-hi < 1e9) and lo <= avail <= hi: best = list(seq)
    if best: return best
    # Rückfall: so viele wie möglich, ggf. mit Rest am Zeilenende
    seq, lo = [], 0
    while True:
        t = rng.choice(types)
        if lo+lim[t][0]+(len(seq)+len(slots))*gap+sum(slots) > length+0.5: break
        seq.append(t); lo += lim[t][0]
    return seq

def pool_row(ctx, pool, share, depth, length, slots, gap):
    """Nimmt bis zu share Wohnungen vom Anfang des Vorrats, solange sie mindestens ihre Mindestfläche haben."""
    take = min(len(pool), share)
    while take > 0:
        avail = length-sum(slots)-(take+len(slots)-1)*gap
        if fit_widths(ctx, pool[:take], avail, depth): break
        take -= 1
    got = pool[:take]; del pool[:take]
    return got

def make_slot(row_depth, gap, rotated, vorraum, lift):
    """Kernbaustein in einer Zeile: (Länge entlang u, Tiefe Treppenraum, Tiefe Vorraum, Breite Treppenraum) oder None.
    Der Vorraum ist höchstens 3 m tief; der Treppenraum nimmt die restliche Zeilentiefe (Podeste, Nebenflächen)."""
    total = row_depth+gap
    if not vorraum: return STAIR_W+(LIFT_W if lift else 0), total, 0, STAIR_W
    if rotated:
        sv, su = STAIR_W, STAIR_D
        vd = total-sv
        if vd > 3500: return None
    else:
        sv, su = STAIR_D, STAIR_W
        vd = min(total-sv, 3000); sv = total-vd
    if vd < LANDING-1 or (lift and sv < LIFT_D): return None
    return su+(LIFT_W if lift else 0), sv, vd, su

def core_parts(wing, x, u, ln, side, v0, v1, g):
    """Bauteile eines Kernbausteins. Die Ecke neben dem Aufzug wird als Anbau der Nachbarwohnung zurückgegeben."""
    _, sv, vd, sw = x["geo"]
    lift, left, low = x["lift"], x.get("left", False), side == "low"
    su = u+(LIFT_W if lift and left else 0)
    lu = u if left else u+sw
    out = []
    if low:
        stair = wing.box(su, v0, su+sw, v0+sv); vor = wing.box(u, v0+sv, u+ln, v1+g) if x["vorraum"] else None
        lv = (v0+sv-LIFT_D, v0+sv) if x["vorraum"] else (v1+g-LIFT_D, v1+g)
    else:
        stair = wing.box(su, v1-sv, su+sw, v1); vor = wing.box(u, v0-g, u+ln, v1-sv) if x["vorraum"] else None
        lv = (v1-sv, v1-sv+LIFT_D) if x["vorraum"] else (v0-g, v0-g+LIFT_D)
    out.append(("treppenraum", stair))
    if vor: out.append(("vorraum", vor))
    annex = None
    if lift:
        rest = (lv[0]-v0) if low else (v1-lv[1])      # freie Länge zwischen Aufzug und Fassade
        if rest >= 900+g and x.get("nb") is not None:
            a = (lu+g, lu+LIFT_W+g) if not left else (lu-g, lu+LIFT_W-g)
            annex = wing.box(a[0], v0, a[1], lv[0]-g) if low else wing.box(a[0], lv[1]+g, a[1], v1)
        else:  # zu schmal oder keine Nachbarwohnung: Aufzugsschacht reicht bis zur Fassade
            lv = (v0, lv[1]) if low else (lv[0], v1)
        out.append(("aufzug", wing.box(lu, lv[0], lu+LIFT_W, lv[1])))
    return {"core": out, "annex": annex}

def build_segment(ctx, wing, ua, ub, plan, corridor_high, stairs, rng, s, pool, types, shared=None):
    """Ein Flursegment [ua, ub] des Abschnitts. stairs = [{"lift": bool, "vorraum": bool}]. Liefert Ergebnis oder Grund."""
    tw, cw = int(ctx.walls["wohnungstrennwand"]), int(ctx.walls["trennwand_treppenraum"])
    g, C, D = max(tw, cw), int(s["corridorWidth"]), wing.D
    L = ub-ua
    if shared:   # Flur eines Nachbarabschnitts wird mitbenutzt: keine eigene Erschließungsfläche
        if stairs: return "Treppenraum braucht einen eigenen Flur."
        row_side = "high" if shared == "low" else "low"
        if not wing.lit[0 if row_side == "low" else 1]: return "Wohnzeile ohne Fassade."
        rows = [(row_side, D)]; c0 = c1 = None
    elif plan == "mittel":
        if not all(wing.lit): return "Mittelflur braucht Fassade auf beiden Seiten."
        free = D-C-2*g
        opts = [o for o in (0, 0, 500, -500, 1000, -1000) if DEPTH[0] <= free/2+o <= DEPTH[1] and DEPTH[0] <= free/2-o <= DEPTH[1]]
        d_low = int(free/2+rng.choice(opts or [0])); d_high = int(free-d_low)
        rows = [("low", d_low), ("high", d_high)]; c0 = d_low+g
    else:
        high = corridor_high  # Flur liegt oben, Wohnzeile unten
        row_side = "low" if high else "high"
        if not wing.lit[0 if row_side == "low" else 1]: return "Wohnzeile ohne Fassade."
        d = D-C-g; rows = [(row_side, d)]; c0 = d+g if row_side == "low" else 0
    if not shared: c1 = c0+C
    if any(not DEPTH[0] <= d <= DEPTH[1] for _, d in rows): return "Gebäudetiefe passt nicht zu Wohnzeile + Flur."
    apts, core, halls = [], [], []
    slots = [{"row": rng.randrange(len(rows)), **st, "rot": rng.random() < 0.5} for st in stairs]
    per_row = [[] for _ in rows]
    for sl in slots:
        d = rows[sl["row"]][1]
        opts = [r for r in (False, True) if make_slot(d, g, r, sl["vorraum"], sl["lift"])]
        if not opts: return "Treppenraum passt nicht in die Wohnzeile."
        sl["rot"] = sl["rot"] if sl["rot"] in opts else opts[0]
        sl["geo"] = make_slot(d, g, sl["rot"], sl["vorraum"], sl["lift"]); per_row[sl["row"]].append(sl)
    left = len(pool) if pool is not None else 0
    spans, meta, cspans = [], [], []
    for ri, (side, d) in enumerate(rows):
        lens = [sl["geo"][0] for sl in per_row[ri]]
        if pool is not None:
            rows_left = len(rows)-ri
            share = max(0, round(len(pool)/rows_left + rng.choice((0, 0, 1, -1)))) if rows_left > 1 else len(pool)
            seq = pool_row(ctx, pool, share, d, L, lens, g)
        else:
            seq = sample_row(ctx, rng, types, d, L, lens, g)
        items = [("apt", t) for t in seq]
        for sl in per_row[ri]: items.insert(rng.randrange(len(items)+1), ("core", sl))
        n_items = len(items)
        a_lens = [sl["geo"][0] for k_, sl in items if k_ == "core"]
        avail = L-sum(a_lens)-(n_items-1)*g if n_items else 0
        w = fit_widths(ctx, [t for k, t in items if k == "apt"], avail, d) if seq else []
        if seq and w is None: return "Wohnungen passen nicht in die Zeile."
        row, u, wi = [], ua, 0
        for k, x in items:
            if k == "core": ln = x["geo"][0]
            else: ln = w[wi]; wi += 1
            row.append([k, x, u, ln]); spans.append((u, u+ln)); u += ln+g
        v0, v1 = (0, d) if side == "low" else (D-d, D)
        annex = {}
        for n, (k, x, u, ln) in enumerate(row):
            if k != "core": continue
            right_ok = n+1 < len(row) and row[n+1][0] == "apt"; left_ok = n > 0 and row[n-1][0] == "apt"
            x["left"] = (left_ok and not right_ok) or (left_ok and right_ok and rng.random() < 0.5)
            x["nb"] = (n-1 if x["left"] else n+1) if (left_ok or right_ok) else None
            parts_ = core_parts(wing, x, u, ln, side, v0, v1, g)
            core.extend(parts_["core"]); cspans.append((u, u+ln))
            if parts_["annex"] and x["nb"] is not None: annex[x["nb"]] = annex.get(x["nb"], [])+[parts_["annex"]]
        for n, (k, x, u, ln) in enumerate(row):
            if k != "apt": continue
            vl = v1 if side == "low" else v0
            ua_, ub_ = u, u+ln; dw = min(ln, max(DOOR_END, int(ln*DOOR_FRAC)))
            if shared: pass
            elif n == 0 and len(row) == 1: ub_, ua_ = (ua_+dw, ua_) if rng.random() < 0.5 else (ub_, ub_-dw)
            elif n == 0: ub_ = ua_+dw          # Flur endet an der Tür: Eingang der Endwohnung am Flurende
            elif n == len(row)-1: ua_ = ub_-dw
            door = (wing.pt(ua_, vl), wing.pt(ub_, vl))
            ctx.full[door] = (wing.pt(u, vl), wing.pt(u+ln, vl))
            box = wing.box(u, v0, u+ln, v1)
            for an in annex.get(n, []):
                merged = A.union(box, an)
                if merged is None: return "Kernecke lässt sich nicht der Nachbarwohnung zuschlagen."
                box = merged
            apts.append((x, box, side_name(wing, side == "high"), door))
            meta.append((len(apts)-1, u, ln, side, v0, v1, ua_, ub_, box))
    if not spans: return "Segment bleibt leer."
    a0, a1 = min(a for a, _ in spans), max(b for _, b in spans)
    # Flur endet an der letzten Tür: ungenutzte Flurenden werden der angrenzenden Endwohnung zugeschlagen
    if shared: need_lo, need_hi = a0, a1
    else: need_lo = min([m[6] for m in meta]+[a for a, _ in cspans]); need_hi = max([m[7] for m in meta]+[b for _, b in cspans])
    t0, t1 = a0, a1
    for end in (() if shared else ("hi", "lo")):
        if end == "hi" and a1-need_hi > 600+g:
            zone = (need_hi+g, a1)
            pick = [m for m in meta if m[1] <= need_hi+1 and m[1]+m[2] >= a1-1]
        elif end == "lo" and need_lo-a0 > 600+g:
            zone = (a0, need_lo-g)
            pick = [m for m in meta if m[1] <= a0+1 and m[1]+m[2] >= need_lo-1]
        else: continue
        if any(not (b <= zone[0]-g+1 or a >= zone[1]+g-1) for a, b in cspans) or not pick: continue
        i_, u_, ln_, side_, v0_, v1_, _, _, box_ = pick[0]
        band = (v1_, c1) if side_ == "low" else (c0, v0_)
        merged = A.union(apts[i_][1], wing.box(zone[0], band[0], zone[1], band[1]))
        if merged is None: continue
        apts[i_] = (apts[i_][0], merged, apts[i_][2], apts[i_][3])
        if end == "hi": t1 = need_hi
        else: t0 = need_lo
    a0, a1 = t0, t1
    if s["maxCorridor"] and a1-a0 > s["maxCorridor"]*1000: return "Flurlänge über dem eingestellten Höchstwert."
    if not shared: halls.append(wing.box(a0, c0, a1, c1))
    return apts, core, halls

def segments(wing, k, g, rng, mode):
    """Flursegmente eines Abschnitts: verbunden = ein durchgehender Flur, getrennt = je Treppenraum ein Segment."""
    if mode == "verbunden" or k <= 1: return [(0, wing.L)]
    cuts, ln = [0], (wing.L-(k-1)*g)/k
    out, u = [], 0
    for i in range(k):
        e = wing.L if i == k-1 else int(u+ln*rng.uniform(0.85, 1.15)); out.append((int(u), e)); u = e+g
    return out

def touch(p, q, gap):
    return S.shared(p, q, gap)[0] >= S.DOOR

def network(ctx, core, halls, mode, g):
    """Erschließungsgraph: Treppenraum – Vorraum – Flur (– Flur anderer Abschnitte bei verbundenen Kernen).
    Liefert (Komponenten der Flure, Fehlertext)."""
    nodes = [("hall", p) for p in halls]+[(k, p) for k, p in core if k in ("treppenraum", "vorraum", "aufzug")]
    par = list(range(len(nodes)))
    def find(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    for i, (ki, pi) in enumerate(nodes):
        for j in range(i+1, len(nodes)):
            kj, pj = nodes[j]
            if ki == kj == "hall":
                if mode == "verbunden" and touch(pi, pj, g+10): par[find(i)] = find(j)
            elif "hall" in (ki, kj) or "vorraum" in (ki, kj):
                if touch(pi, pj, 15): par[find(i)] = find(j)
    comps = {}
    for i, (k, _) in enumerate(nodes): comps.setdefault(find(i), []).append(k)
    return list(comps.values())

def evaluate(ctx, apts, core, halls, s, info):
    """Muss-Kriterien und Kennzahlen. Liefert (Ergebnis, None) oder (None, Ablehnungsgrund)."""
    g = max(ctx.walls["wohnungstrennwand"], ctx.walls["trennwand_treppenraum"])
    solids = [p for _, p, _, _ in apts]+[p for _, p in core]+halls
    if s["shafts"]:
        found = shafts(ctx, core, solids, s["shafts"])
        if found is None: return None, "Gewünschte Anzahl Installationsschächte findet keinen Platz am Kern."
        core = core+found; solids += [p for _, p in found]
    for p in solids:
        if not G.contains(ctx.rings[0], p) or any(G.overlaps(p, h) for h in ctx.rings[1:]): return None, "Bauteile passen nicht in den Umriss."
        if any(G.overlaps(p, b) for b in ctx.blocked): return None, "Kollision mit Sperrzone, Bestandskern oder Bestandsschacht."
    for i, p in enumerate(solids):
        if any(G.overlaps(p, q) for q in solids[i+1:]): return None, "Überschneidung von Bauteilen."
    comps = network(ctx, core, halls, s["corridors"] if s["corridors"] != "beide" else info["mode"], g)
    hall_comps = [c for c in comps if "hall" in c]
    if any("treppenraum" not in c for c in hall_comps): return None, "Ein Flur ist an keinen Treppenraum angeschlossen."
    if info["mode"] == "verbunden" and len(hall_comps) > 1: return None, "Die Flure der Abschnitte sind nicht miteinander verbunden (Kerne sollen verbunden sein)."
    if info["mode"] == "getrennt" and any(c.count("treppenraum") != 1 for c in hall_comps): return None, "Getrennte Flure: je Flur genau ein Treppenraum nötig."
    if any(k in ("treppenraum", "aufzug") and not any("hall" in c for c in [c]) for c in comps for k in c if k == "treppenraum"):
        return None, "Treppenraum ohne Anschluss an einen Flur."
    for kk in ("aufzug",):
        if any(kk in c and "hall" not in c for c in comps): return None, "Aufzug ohne Anschluss an Flur oder Vorraum."
    gap = ctx.walls["wohnungstrennwand"]-1
    for i, (_, p, _, _) in enumerate(apts):
        grown = G.offset(p, -gap)
        if any(G.overlaps(grown, q) for j, q in enumerate(solids) if j != i): return None, "Kein Platz für die Trennwand zwischen Bauteilen."
    detail, issues, rooms_total, rooms_ok, dev, missed = [], 0, 0, 0, 0, 0
    f_tol = 1-max(0, min(100, s["tolerance"]))/100
    def vet(tid, p, side, door):
        """Wohnung aufteilen und gegen alle Muss-Kriterien prüfen: (Räume, Grund)."""
        t = ctx.types[tid]
        rooms, used_side, problem = ctx.subdivide(tid, p, side, door)
        if problem: return None, f"{t['name']}: {problem}"
        area = sum(r["area"] for r in rooms)
        if not t["min"] <= area <= t["max"]: return None, f"{t['name']}: Fläche außerhalb {t['min']:g}–{t['max']:g} m²."
        foyer = next(r["points"] for r in rooms if r["kind"] == "flur")
        if not any(touch(foyer, q, g+10) for q in halls): return None, "Wohnungseingang liegt nicht am öffentlichen Flur."
        for r in rooms:
            if r["window"] == "pflicht" and r["facade"] < A.WINDOW_EDGE/1000: return None, f"{t['name']}: {r['name']} ohne Fassadenanschluss."
            if r["kind"] != "flur" and (r["area"] < r["min"]*f_tol or r["width"] < r["minWidth"]*f_tol or r["depth"] < r["minDepth"]*f_tol):
                return None, f"{t['name']}: {r['name']} deutlich zu klein oder zu schmal (mehr als {s['tolerance']:g} % unter Minimum)."
            if r["area"] > r["max"]*(2-f_tol)+0.005:
                return None, f"{t['name']}: {r['name']} deutlich zu groß ({r['area']:.1f} m² bei Maximum {r['max']:g} m², mehr als {s['tolerance']:g} % darüber)."
            bad = (r["area"] < r["min"]-0.005) + (r["area"] > r["max"]+0.005) + (r["width"] < r["minWidth"]-0.001 or r["depth"] < r["minDepth"]-0.001)
            if s["roomsStrict"] and bad and r["kind"] != "flur": return None, f"{t['name']}: {r['name']} verletzt Raumvorgaben (als Muss eingestellt)."
        return rooms, None
    for n_apt, (tid, p, side, door) in enumerate(list(apts)):
        t = ctx.types[tid]
        rooms, why = vet(tid, p, side, door)
        if why and door in ctx.full:   # Tür am Flurende nicht möglich: ganze Kante als Eingang zulassen
            rooms2, why2 = vet(tid, p, side, ctx.full[door])
            if not why2: rooms, why, door = rooms2, None, ctx.full[door]; apts[n_apt] = (tid, p, side, door)
        if why: return None, why
        area = sum(r["area"] for r in rooms)
        missed += rooms[-1].get("missed", 0)
        for r in rooms:
            bad = (r["area"] < r["min"]-0.005) + (r["area"] > r["max"]+0.005) + (r["width"] < r["minWidth"]-0.001 or r["depth"] < r["minDepth"]-0.001)
            issues += bool(bad); rooms_total += 1; rooms_ok += not bad
        dev += abs(area-t["target"])/t["target"]
        detail.append((tid, area))
    if not detail: return None, "Keine Wohnung platziert."
    net = sum(a for _, a in detail)
    gross = (G.area(ctx.rings[0])-sum(G.area(h) for h in ctx.rings[1:]))/1e6
    hall = sum(G.area(h) for h in halls)/1e6
    corea = sum(G.area(p) for _, p in core)/1e6
    apt_gross = sum(G.area(p) for _, p, _, _ in apts)/1e6
    used = apt_gross+hall+corea
    parts = {
        "flaeche": max(0, 1-3*dev/len(detail)),
        "syntax": max(0, 1-missed/len(detail)),
        "raeume": rooms_ok/rooms_total,
        "erschliessung": max(0, 1-(hall+corea)/(hall+corea+net)*2.5),
        "ausnutzung": min(1, used/gross/0.97)}
    total = sum(s["weights"].values()) or 1
    score = 100*sum(parts[k]*s["weights"].get(k, 0) for k in parts)/total
    return {"core": core, "score": round(score, 1), "parts": {k: round(v*100) for k, v in parts.items()},
            "metrics": {"wohnungen": len(detail), "netto": round(net, 1), "flur": round(hall, 1), "kern": round(corea, 1),
                        "rest": round(max(0, gross-used), 1), "restProzent": round(100*max(0, gross-used)/gross, 1),
                        "raumAbweichungen": issues, "sollOffen": missed, "kernverbindung": info["mode"],
                        "flurLaenge": round(max(max(max(x for x, _ in h)-min(x for x, _ in h), max(y for _, y in h)-min(y for _, y in h)) for h in halls)/1000, 1),
                        "treppen": sum(k == "treppenraum" for k, _ in core), "aufzuege": sum(k == "aufzug" for k, _ in core),
                        "vorraeume": sum(k == "vorraum" for k, _ in core),
                        "raeume": rooms_total, "fassade": round(sum(A.facade_length(p, ctx.facades) for _, p, _, _ in apts)/1000, 1),
                        "mix": dict(Counter(ctx.types[t]["name"] for t, _ in detail)),
                        "flaechen": [round(a, 1) for _, a in detail]}}, None

def shafts(ctx, core, solids, n):
    """Installationsschächte direkt an Kernbauteilen. Nicht mit Bädern/Küchen koordiniert."""
    out, taken = [], list(solids)
    for _, p in list(core):
        (x0, y0), (x1, y1) = p[0], p[2]
        for w, d in ((SHAFT_W, SHAFT_D), (SHAFT_D, SHAFT_W)):
            for x, y in ((x0,y1),(x1-w,y1),(x0,y0-d),(x1-w,y0-d),(x1,y0),(x1,y1-d),(x0-w,y0),(x0-w,y1-d)):
                if len(out) == n: return out
                q = rect(x, y, x+w, y+d)
                if G.contains(ctx.rings[0], q) and not any(G.overlaps(q, o) for o in taken+ctx.blocked+ctx.rings[1:]):
                    out.append(("schacht", q)); taken.append(q)
    return out if len(out) == n else None

def shared_side(wing, halls, g):
    """Seite ("low"/"high"), an der ein bereits geplanter öffentlicher Flur eines Nachbarabschnitts die Wohnzeile erschließen kann."""
    for name, v in (("low", 0), ("high", wing.D)):
        probe = wing.box(0, -(g+5) if v == 0 else v, wing.L, 0 if v == 0 else v+g+5)
        (px0, py0), (px1, py1) = probe[0], probe[2]
        for h in halls:
            (hx0, hy0), (hx1, hy1) = h[0], h[2]
            if min(px1, hx1)-max(px0, hx0) <= 0 or min(py1, hy1)-max(py0, hy0) <= 0: continue
            ov = (min(py1, hy1)-max(py0, hy0)) if wing.swap else (min(px1, hx1)-max(px0, hx0))
            if ov >= 0.7*wing.L: return name
    return None

def attempt(ctx, s, rng, wings, pool0, types, reasons):
    """Ein Suchversuch. pool0 = vorgegebene Wohnungen (Modus „Anzahl“) oder None (Modus „Potenzial“)."""
    ws = list(rng.choice(wings)); rng.shuffle(ws)
    mode = s["corridors"] if s["corridors"] != "beide" else rng.choice(("verbunden", "getrennt"))
    pool = None if pool0 is None else list(pool0)
    if pool is not None:
        rng.shuffle(pool)
        if rng.random() < 0.3: pool.sort()
    g = int(max(ctx.walls["wohnungstrennwand"], ctx.walls["trennwand_treppenraum"]))
    total = s["stairs"]
    if total is None:
        total = max(1, len(ws)) if mode == "getrennt" else rng.randint(1, max(1, len(ws)))
    if total < 1: reasons["Mindestens ein Treppenraum nötig."] += 1; return None
    # Treppen auf Abschnitte verteilen (jeder Abschnitt mit Treppe ist ein eigenes Flursystem, bei „verbunden“ müssen sie sich berühren)
    per = [0]*len(ws)
    order = sorted(range(len(ws)), key=lambda i: -ws[i].L)
    for i in range(total): per[order[i % len(order)] if i < len(order) else rng.randrange(len(ws))] += 1
    lifts, vest = s["lifts"] or 0, s["vestibules"]
    nst = total
    if lifts > nst: reasons["Mehr Aufzüge als Treppenräume: je Treppenraum ist höchstens ein Aufzug möglich."] += 1; return None
    lift_flags = [True]*lifts+[False]*(nst-lifts); rng.shuffle(lift_flags)
    vest_n = nst if vest is None else vest
    if vest_n > nst: reasons[f"Mehr Vorräume ({vest_n}) als Treppenräume ({nst})."] += 1; return None
    vest_flags = [True]*vest_n+[False]*(nst-vest_n); rng.shuffle(vest_flags)
    apts, core, halls, plans = [], [], [], []
    for wi in sorted(range(len(ws)), key=lambda i: (per[i] == 0, -ws[i].L)):
        wing, k = ws[wi], per[wi]
        if k == 0 and (mode == "getrennt" or (pool0 is not None and not pool)): continue
        plan = rng.choice(("einseitig", "mittel")) if s.get("plan", "auto") == "auto" else s["plan"]; corridor_high = rng.random() < 0.5
        if plan == "einseitig" and all(wing.lit) is False: corridor_high = not wing.lit[1]
        stairs = [{"lift": lift_flags.pop(), "vorraum": vest_flags.pop()} for _ in range(k)]
        segs = segments(wing, max(k, 1), g, rng, mode)
        per_seg = [[] for _ in segs]
        for i, st in enumerate(stairs): per_seg[i % len(segs)].append(st)
        shared = shared_side(wing, halls, g) if (k == 0 and s.get("sharedCorridor", True) and rng.random() < 0.85) else None
        for (ua, ub), sts in zip(segs, per_seg):
            r = build_segment(ctx, wing, ua, ub, plan, corridor_high, sts, rng, s, pool, types, shared if len(segs) == 1 else None)
            if isinstance(r, str): reasons[r] += 1; return None
            apts += r[0]; core += r[1]; halls += r[2]
        plans.append(plan)
    if pool:  # Wohnungen, die nirgends Platz fanden: in nicht erschlossenen Abschnitten geht das nicht
        reasons["Wohnungsmix passt nicht vollständig in die Gebäudeabschnitte (Mindestflächen, Tiefen, Treppenzahl)."] += 1; return None
    if pool0 is not None and not apts: return None
    n_st = sum(k == "treppenraum" for k, _ in core)
    if s["stairs"] is not None and n_st != s["stairs"]: reasons[f"Anzahl Treppenräume ({s['stairs']}) nicht erreichbar."] += 1; return None
    if not n_st: reasons["Kein Treppenraum platziert."] += 1; return None
    result, why = evaluate(ctx, apts, core, halls, s, {"mode": mode})
    if why: reasons[why] += 1; return None
    sig = (tuple(sorted((t, tuple(p), side) for t, p, side, _ in apts)), tuple(sorted((k, tuple(p)) for k, p in result["core"])))
    result["strategy"] = " + ".join(sorted({NAMES[p] for p in plans}))+(f", {mode}e Kerne" if k_multi(result) else "")
    result["apartments"] = [{"id": f"WE{i}", "typeId": t, "points": p, "side": side, "depth": None, "entrance": door}
                            for i, (t, p, side, door) in enumerate(sorted(apts, key=lambda a: (a[1][0][1], a[1][0][0])), 1)]
    result["core"] = [{"id": f"K{i}", "kind": k, "x": (p[0][0]+p[2][0])/2, "y": (p[0][1]+p[2][1])/2,
                       "w": p[2][0]-p[0][0], "h": p[2][1]-p[0][1], "rot": 0} for i, (k, p) in enumerate(result["core"], 1)]
    result["circulation"] = halls
    result["preview"] = [{"points": r["points"], "kind": r["kind"]} for a in result["apartments"]
                         for r in ctx.subdivide(a["typeId"], a["points"], a["side"], a["entrance"])[0]]
    return sig, result

def k_multi(r): return r["metrics"]["treppen"] > 1

def layout_key(r):
    return (tuple(sorted((a["typeId"], tuple(a["points"])) for a in r["apartments"])),
            tuple(sorted((c["kind"], c["x"], c["y"]) for c in r["core"])))

def distinct(results, n):
    seen, out = set(), []
    for r in results:
        k = layout_key(r)
        if k not in seen: seen.add(k); out.append(r)
    # zuerst die beste Lösung je Erschließungsart, dann nach Bewertung auffüllen
    first = {}
    for r in out: first.setdefault(r["strategy"], r)
    picked = list(first.values())[:n]
    picked += [r for r in out if r not in picked][:n-len(picked)]
    return sorted(picked, key=lambda r: -r["score"])

def mix_label(ctx, mix):
    return " + ".join(f"{n}× {ctx.types[t]['name']}" for t, n in sorted(Counter(mix).items()))

def candidates(ctx, types, gross):
    """Alle Mixe der gewählten Typen, deren Mindestflächen rechnerisch in das Geschoss passen."""
    out = []
    def walk(start, mix, area):
        if mix: out.append(list(mix))
        for i in range(start, len(types)):
            a = ctx.types[types[i]]["min"]*1.04
            if area+a <= gross-15 and len(mix) < 20 and len(out) < 2000:
                mix.append(types[i]); walk(i, mix, area+a); mix.pop()
    walk(0, [], 0)
    return sorted(out, key=lambda m: (-sum(ctx.types[t]["target"] for t in m), -len(m), m))

def generate(doc, settings=None):
    s = {**DEFAULTS, **(settings or {})}
    s["weights"] = {**DEFAULTS["weights"], **s.get("weights", {})}
    s["count"] = max(1, min(20, int(s["count"]))); s["iterations"] = max(1, min(5000, int(s["iterations"])))
    s["corridorWidth"] = max(1000, min(3000, int(s["corridorWidth"])))
    if s["corridors"] not in ("verbunden", "getrennt", "beide"): s["corridors"] = "verbunden"
    for k in ("stairs", "lifts", "vestibules", "shafts"):
        if s[k] is not None: s[k] = max(0, min(20, int(s[k])))
    s["lifts"] = s["lifts"] or 0; s["shafts"] = s["shafts"] or 0
    ctx = Context(doc, s)
    errors = S.check(ctx.program["syntax"], ctx.kinds)
    if errors: raise ValueError(" ".join(errors))
    rng = random.Random(int(s["seed"]))
    splits = []
    for axis in (0, 1):
        d = decompose(ctx.rings, axis)
        if d not in splits: splits.append(d)
    wings = [[Wing(r, ctx.facades) for r in separate(d, int(max(ctx.walls["wohnungstrennwand"], ctx.walls["trennwand_treppenraum"])))] for d in splits]
    gross = (G.area(ctx.rings[0])-sum(G.area(h) for h in ctx.rings[1:]))/1e6
    reasons, start, tried, timed_out = Counter(), time.monotonic(), 0, False
    late = lambda: time.monotonic()-start > s["timeLimit"]
    summary, found = [], {}
    if s["mode"] == "frei":
        types = [t for t in ctx.types if t in s["types"]]
        if not types: raise ValueError("Bitte mindestens einen Wohnungstyp ankreuzen.")
        pool, need = None, min(ctx.types[t]["min"] for t in types)
    else:
        pool = [t["id"] for t in ctx.program["types"] for _ in range(int(t["count"]))]
        if not pool: raise ValueError("Kein Wohnungsmix: Bitte je Typ die gewünschte Anzahl angeben oder „Potenzial ermitteln“ wählen.")
        if len(pool) > 40: raise ValueError("Höchstens 40 Wohnungen je Geschoss.")
        types, need = None, sum(ctx.types[t]["min"] for t in pool)
    for _ in range(s["iterations"]):
        if late(): timed_out = True; break
        tried += 1
        r = attempt(ctx, s, rng, wings, pool, types, reasons)
        if r: found.setdefault(*r)
    results = sorted(found.values(), key=lambda r: (-r["score"], -r["metrics"]["netto"]))
    if s["mode"] == "frei":
        best = {}
        for r in results:
            r["mixLabel"] = " + ".join(f"{c}× {n}" for n, c in sorted(r["metrics"]["mix"].items()))
            best.setdefault(r["mixLabel"], r)
        rows = sorted(best.values(), key=lambda r: (-r["metrics"]["netto"], -r["score"]))
        cnt = {r["mixLabel"]: Counter(r["metrics"]["mix"]) for r in rows}
        summary = [{"label": r["mixLabel"], "wohnungen": r["metrics"]["wohnungen"], "netto": r["metrics"]["netto"], "score": r["score"],
                    "rest": r["metrics"]["restProzent"],
                    "maximal": not any(o != cnt[r["mixLabel"]] and not (cnt[r["mixLabel"]]-o) for o in cnt.values())} for r in rows]
        variants, valid = distinct(results, s["count"]), len(best)
    else:
        variants, valid = distinct(results, s["count"]), len(found)
    for i, v in enumerate(variants, 1): v["name"] = f"Variante {i}"
    message = None
    if not variants:
        message = (f"Keine zulässige Variante gefunden. Benötigte Mindestfläche: {need:.0f} m²; Fläche innerhalb der Außenwände: {gross:.0f} m² "
                   "(davon gehen Erschließung und Wände ab). Häufigste Ablehnungsgründe: "
                   + " | ".join(f"{k} ({n}×)" for k, n in reasons.most_common(4)))
        if any("deutlich zu klein" in k for k in reasons):
            message += (f" Hinweis: Räume dürfen derzeit höchstens {s['tolerance']:g} % unter Minimum liegen. Mögliche Auswege: weniger oder kleinere Wohnungen, "
                        "Raummaße in der Raumbibliothek prüfen oder die Toleranz erhöhen (dann entstehen knappe Räume).")
    return {"variants": variants, "tried": tried, "valid": valid, "timedOut": timed_out, "message": message,
            "reasons": reasons.most_common(6), "mixes": summary, "tested": tried, "total": s["iterations"]}
