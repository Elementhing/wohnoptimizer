"""Deterministische Raumaufteilung einer konvexen Wohnung in drei Zonen:
Räume an der Fassade, Wohnungsflur, innenliegende Räume.

Das Wohnungspolygon ist die innere Fertigkante (Netto). Trennwände zwischen Räumen liegen mittig
auf den Teilungslinien und werden von den Raumflächen abgezogen."""
import math
from . import polygon as G
from . import syntax as S

WINDOW_EDGE = 600  # mm Fassadenkontakt, ab dem ein Fenster als möglich gilt (Planungsannahme)
DOOR_CONTACT = 1000  # mm gemeinsame Wandlänge für eine Tür (Planungsannahme)
WET = {"bad","duschbad","wc"}
SIDES = ["unten","rechts","oben","links"]  # Drehung um 0/270/180/90 Grad bringt die Seite nach unten
ORDER = ["wc","abstell","hwr","duschbad","bad","ankleide","kueche","wohnkueche","wohnen_essen","wohnen","arbeiten","gast","kind","schlafen"]

def is_convex(p):
    s = 1 if G.signed_area(p) > 0 else -1
    return all(s*((b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])) >= -1e-6*math.dist(a,b)*math.dist(b,c)
               for a, b, c in zip(p, p[1:]+p[:1], p[2:]+p[:2]))

def clip(p, axis, value, keep_greater):
    """Schnitt eines konvexen Polygons mit einer Halbebene."""
    inside = lambda q: q[axis] >= value if keep_greater else q[axis] <= value
    out = []
    for a, b in G.edges(p):
        if inside(a): out.append(a)
        if inside(a) != inside(b):
            t = (value-a[axis])/(b[axis]-a[axis])
            out.append((a[0]+(b[0]-a[0])*t, a[1]+(b[1]-a[1])*t))
    return out

def box_of(p):
    """(x0,y0,x1,y1), wenn p ein achsparalleles Rechteck ist, sonst None."""
    if len(p) != 4: return None
    (ax,ay),(bx,by),(cx,cy),(dx,dy) = p
    if (ay == by and bx == cx and cy == dy and dx == ax) or (ax == bx and by == cy and cx == dx and dy == ay):
        return min(ax,cx), min(ay,cy), max(ax,cx), max(ay,cy)
    return None

def cell(p, x0, x1, y0, y1):
    b = box_of(p)
    if b:  # schneller Weg für Rechtecke
        l = b[0] if x0 is None else max(b[0], x0); r = b[2] if x1 is None else min(b[2], x1)
        u = b[1] if y0 is None else max(b[1], y0); o = b[3] if y1 is None else min(b[3], y1)
        return [(l,u),(r,u),(r,o),(l,o)] if r-l > G.EPS and o-u > G.EPS else []
    for axis, v, g in ((0,x0,True),(0,x1,False),(1,y0,True),(1,y1,False)):
        if v is not None and p: p = clip(p, axis, v, g)
    return G.clean(p) if len(p) >= 3 else []

def rot(p, k):
    for _ in range(k % 4): p = [(-y, x) for x, y in p]
    return p
TURNS = {"unten":0, "links":1, "oben":2, "rechts":3}

def facade_length(poly, facades):
    """Länge der Polygonkanten, die auf einer Fassadenkante liegen."""
    total = 0
    for a, b in G.edges(poly):
        l = math.dist(a, b)
        if l < 1: continue
        ux, uy = (b[0]-a[0])/l, (b[1]-a[1])/l
        for c, d in facades:
            if max(abs((q[0]-a[0])*uy-(q[1]-a[1])*ux) for q in (c, d)) > 5: continue
            s = sorted((q[0]-a[0])*ux+(q[1]-a[1])*uy for q in (c, d))
            total += max(0, min(l, s[1])-max(0, s[0]))
    return total

def best_side(poly, facades):
    ys_by = {}
    for side in SIDES:
        k = TURNS[side]; p = rot(poly, k); f = [tuple(rot(list(e), k)) for e in facades]
        ymin = min(y for _, y in p); h = max(y for _, y in p)-ymin
        band = cell(p, None, None, None, ymin+h*0.25)
        ys_by[side] = facade_length(band, f) if band else 0
    side = max(SIDES, key=lambda s: ys_by[s])
    return side, ys_by[side] > 0

def split(p, rooms, y0, y1, walls):
    """Teilt das Band y0..y1 so, dass die Flächen im Verhältnis der Zielflächen stehen."""
    band = cell(p, None, None, y0, y1)
    if not rooms or not band: return []
    x0, x1 = min(x for x, _ in band), max(x for x, _ in band)
    total, cuts, acc = G.area(band), [x0], 0
    for r in rooms[:-1]:
        acc += r["target"]
        want = total*acc/sum(q["target"] for q in rooms)
        lo, hi = x0, x1
        if box_of(band): lo = hi = x0+(x1-x0)*want/total
        for _ in range(0 if box_of(band) else 22):
            m = (lo+hi)/2; c = cell(band, None, m, None, None)
            lo, hi = (m, hi) if (G.area(c) if c else 0) < want else (lo, m)
        cuts.append(round(lo))
    cuts.append(x1)
    t = lambda a, b: walls["badtrennwand" if (a.get("base", a["kind"]) in WET or b.get("base", b["kind"]) in WET) else "leichte_innenwand"]
    if box_of(band):  # Mindestbreiten (inkl. halber Trennwände) zuerst sichern, Rest nach Zielfläche
        need = [r.get("minWidth", 0) + walls["leichte_innenwand"] for r in rooms]
        if sum(need) <= x1-x0:
            fixed = set()
            while True:
                free = [i for i in range(len(rooms)) if i not in fixed]
                left = x1-x0-sum(need[i] for i in fixed)
                share = {i: left*rooms[i]["target"]/sum(rooms[j]["target"] for j in free) for i in free}
                low = [i for i in free if share[i] < need[i]]
                if not low: break
                fixed.update(low)
            cuts = [x0]
            for i in range(len(rooms)): cuts.append(cuts[-1]+round(need[i] if i in fixed else share[i]))
            cuts[-1] = x1
    out = []
    for i, r in enumerate(rooms):
        left = cuts[i]+(t(rooms[i-1], r)/2 if i else 0)
        right = cuts[i+1]-(t(r, rooms[i+1])/2 if i+1 < len(rooms) else 0)
        out.append((r, cell(band, left, right, None, None) if right > left else []))
    return out

def _ccw(p):
    return p if G.signed_area(p) > 0 else p[::-1]

def union(p, q):
    """Vereinigung zweier rechtwinkliger Polygone, die sich eine Kante teilen. None, wenn kein einfaches Polygon entsteht."""
    rd = lambda pt: (round(pt[0], 1), round(pt[1], 1))
    P, Q = _ccw([rd(x) for x in G.clean(p)]), _ccw([rd(x) for x in G.clean(q)])
    def pieces(A, B):
        out = []
        for a, b in G.edges(A):
            l2 = (b[0]-a[0])**2+(b[1]-a[1])**2
            cut = [(0.0, a), (1.0, b)]
            for v in B:
                t = ((v[0]-a[0])*(b[0]-a[0])+(v[1]-a[1])*(b[1]-a[1]))/l2
                if 1e-9 < t < 1-1e-9 and abs((v[0]-a[0])*(b[1]-a[1])-(v[1]-a[1])*(b[0]-a[0]))/l2**0.5 < 0.6: cut.append((t, v))
            cut.sort()
            out += [(c[1], d[1]) for c, d in zip(cut, cut[1:]) if c[1] != d[1]]
        return out
    ep, eq = pieces(P, Q), pieces(Q, P)
    sp, sq = set(ep), set(eq)
    keep = [e for e in ep if (e[1], e[0]) not in sq]+[e for e in eq if (e[1], e[0]) not in sp]
    nxt = {}
    for a, b in keep:
        if a in nxt: return None
        nxt[a] = b
    if not nxt: return None
    start = next(iter(nxt)); loop = [start]; cur = nxt.get(start)
    while cur is not None and cur != start and len(loop) <= len(nxt):
        loop.append(cur); cur = nxt.get(cur)
    if cur != start or len(loop) != len(nxt): return None
    return G.clean(loop)

def decompose(poly):
    """L-förmiges Polygon in (Hauptrechteck, Anbau) zerlegen; None, wenn es kein einfaches L ist."""
    p = G.clean(poly)
    if len(p) != 6: return None
    xs, ys = sorted({round(x, 1) for x, _ in p}), sorted({round(y, 1) for _, y in p})
    if len(xs) != 3 or len(ys) != 3: return None
    inside = lambda x, y: G.locate((x, y), p) >= 0
    cells = [(i, j) for i in range(2) for j in range(2) if inside((xs[i]+xs[i+1])/2, (ys[j]+ys[j+1])/2)]
    if len(cells) != 3: return None
    (ni, nj), = {(i, j) for i in range(2) for j in range(2)}-set(cells)
    rect = lambda x0, y0, x1, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    X0, X1, Y0, Y1 = xs[0], xs[2], ys[0], ys[2]
    # Der Notch liegt in Zelle (ni, nj); Schnitt senkrecht (v) oder waagerecht (h)
    ox = (xs[1], X1) if ni == 0 else (X0, xs[1])      # x-Bereich neben dem Notch
    oy = (ys[1], Y1) if nj == 0 else (Y0, ys[1])
    nx = (X0, xs[1]) if ni == 0 else (xs[1], X1)
    ny = (Y0, ys[1]) if nj == 0 else (ys[1], Y1)
    v = [rect(ox[0], Y0, ox[1], Y1), rect(nx[0], oy[0], nx[1], oy[1])]
    h = [rect(X0, oy[0], X1, oy[1]), rect(ox[0], ny[0], ox[1], ny[1])]
    best = max(v+h, key=G.area)
    pair = v if best in v else h
    main = best; annex = pair[1] if pair[0] is best else pair[0]
    return main, annex

def absorb(parts, annex):
    """Anbau dem angrenzenden Raum (nicht dem Flur) mit der längsten gemeinsamen Kante zuschlagen."""
    if not annex: return parts
    best, bl = None, 0
    for i, (r, q) in enumerate(parts):
        if r["kind"] == "flur" or not q: continue
        l = S.shared(q, annex, 20)[0]
        key = l-200*(G.area(q)/1e6/r["target"])
        if l >= 600 and (best is None or key > bl): best, bl = i, key
    if best is None: return None
    u = union(parts[best][1], annex)
    if u is None: return None
    out = list(parts); out[best] = (parts[best][0], u)
    return out

def bar_of(poly):
    """Längster Streifen eines rechtwinkligen Flurpolygons (Rechteck oder T): ((x0,y0,x1,y1), waagerecht?)."""
    p = G.clean(poly)
    xs, ys = sorted({round(x, 1) for x, _ in p}), sorted({round(y, 1) for _, y in p})
    if len(xs) < 2 or len(ys) < 2 or len(xs) > 4 or len(ys) > 4: return None
    ins = lambda i, j: G.locate(((xs[i]+xs[i+1])/2, (ys[j]+ys[j+1])/2), p) >= 0
    best = None
    for j in range(len(ys)-1):
        if all(ins(i, j) for i in range(len(xs)-1)):
            c = (xs[-1]-xs[0], (xs[0], ys[j], xs[-1], ys[j+1]), True)
            if best is None or c[0] > best[0]: best = c
    for i in range(len(xs)-1):
        if all(ins(i, j) for j in range(len(ys)-1)):
            c = (ys[-1]-ys[0], (xs[i], ys[0], xs[i+1], ys[-1]), False)
            if best is None or c[0] > best[0]: best = c
    return (best[1], best[2]) if best else None

def trim_flur(parts, f, door, link, base, tw):
    """Wohnungsflur an beiden Enden hinter der letzten Tür kürzen; der angrenzende Raum nimmt die Fläche auf.
    Gilt für gerade Flure und T-Flure (Eingangsstich)."""
    fi = next((i for i, (r, _) in enumerate(parts) if r["kind"] == "flur"), None)
    if fi is None or not parts[fi][1]: return parts
    found = bar_of(parts[fi][1])
    if not found: return parts
    flip = lambda q: [(y, x) for x, y in q]
    horiz = found[1]
    if not horiz:
        parts = [(r, flip(q) if q else q) for r, q in parts]
        door = tuple(flip(list(door))) if door else door
        f = [tuple(flip(list(e))) for e in f]
        inner = link; link = (lambda ps: inner([(r, flip(q) if q else q) for r, q in ps])) if inner else None
        found = bar_of(parts[fi][1])
    back = (lambda ps: ps) if horiz else (lambda ps: [(r, flip(q) if q else q) for r, q in ps])
    base_s = (lambda ps: base(back(ps)))
    def doors_of(ps):
        c = link(ps) if link else None
        if link and c is None: return None
        pts = [d["at"][0] for d in (c[0] if c else []) if fi in (d["a"], d["b"])]
        if door:   # Mitte der Berührung von Flur und Eingangskante
            (ax, ay), (bx, by) = door
            if abs(ay-by) < 1:
                lo_, hi_ = None, None
                for a, b in G.edges(ps[fi][1]):
                    if abs(a[1]-ay) < 2 and abs(b[1]-ay) < 2:
                        l, h = sorted((a[0], b[0])); l, h = max(l, min(ax, bx)), min(h, max(ax, bx))
                        if h > l: lo_, hi_ = (l, h) if lo_ is None or h-l > hi_-lo_ else (lo_, hi_)
                if lo_ is not None: pts.append((lo_+hi_)/2)
        return pts
    cur = parts
    for end in (0, 1):
        pts = doors_of(cur)
        fb = bar_of(cur[fi][1])
        if not pts or not fb: continue
        (x0, y0, x1, y1), _ = fb
        lo, hi = min(pts)-550, max(pts)+550
        if (lo-x0 if end == 0 else x1-hi) < 600+tw: continue
        z0, z1 = (x0, lo-tw) if end == 0 else (hi+tw, x1)
        new_flur = [((lo if end == 0 else x) if abs(x-x0) < 1 and end == 0 else ((hi if end == 1 else x) if abs(x-x1) < 1 and end == 1 else x), y) for x, y in cur[fi][1]]
        best = None
        for i, (r, q) in enumerate(cur):
            qb = box_of(q) if q else None
            if i == fi or not qb: continue
            if min(z1, qb[2])-max(z0, qb[0]) < 300: continue
            if 0 <= qb[1]-y1 <= tw+30: zy = (y0, qb[1])
            elif 0 <= y0-qb[3] <= tw+30: zy = (qb[3], y1)
            else: continue
            u = union(q, [(z0, zy[0]), (z1, zy[0]), (z1, zy[1]), (z0, zy[1])])
            if u is None: continue
            cand = list(cur); cand[i] = (r, u); cand[fi] = (cur[fi][0], new_flur)
            if link and link(cand) is None: continue
            if door and facade_length(new_flur, [door]) < DOOR_CONTACT-1: continue
            sc = base_s(cand)
            if best is None or sc < best[0]: best = (sc, cand)
        if best and best[0] <= base_s(cur)+0.8: cur = best[1]
    return back(cur)

def crushed(r, q):
    """Raum liegt mehr als 25 % unter einem Mindestmaß (für den Generator unbrauchbar)."""
    if r.get("kind") == "flur": return False
    if not q: return True
    w, d = dims(q)
    return G.area(q)/1e6 < r["min"]*0.75 or w < r["minWidth"]*0.75 or d < r["minDepth"]*0.75

def dims(poly):
    if not poly: return 0, 0
    xs, ys = zip(*poly); return max(xs)-min(xs), max(ys)-min(ys)

def penalty(parts):
    s = 0
    for r, p in parts:
        b = box_of(p)
        if b: w, d = b[2]-b[0], b[3]-b[1]; a = w*d/1e6
        else: a = G.area(p)/1e6 if p else 0; w, d = dims(p)
        s += ((a-r["target"])/r["target"])**2
        s += 4*max(0, r["min"]-a)/r["min"] + 4*max(0, a-r["max"])/r["max"]
        s += 6*max(0, r["minWidth"]-w)/r["minWidth"] + 6*max(0, r["minDepth"]-d)/r["minDepth"]
    return s

def is_rect(p):
    xs, ys = [x for x, _ in p], [y for _, y in p]
    return len(p) == 4 and abs(G.area(p)-(max(xs)-min(xs))*(max(ys)-min(ys))) < 1000

def stubs(p, front, back, flur, corridor, tw, walls, d_back, width=1200):
    x0, x1 = min(x for x, _ in p), max(x for x, _ in p)
    y0, y1 = min(y for _, y in p), max(y for _, y in p)
    a = y1-d_back-2*tw-corridor; s0 = a+tw; s1 = s0+corridor
    out = []
    rest = x1-x0-width-2*tw
    if rest < 900: return out
    total = sum(r["target"] for r in back)
    for k in range(len(back)+1):
        left, right = back[:k], back[k:]
        need = lambda g: sum(r.get("minWidth", 0)+tw for r in g)
        if need(left)+need(right) > rest: continue
        wl = max(need(left), min(rest-need(right), rest*sum(r["target"] for r in left)/total))
        u0 = x0+wl+(tw if left else 0); u1 = u0+width
        parts = split(p, front, y0, a, walls)
        if left: parts += split(cell(p, None, u0-tw, None, None), left, s1+tw, y1, walls)
        if right: parts += split(cell(p, u1+tw, None, None, None), right, s1+tw, y1, walls)
        hall = [(x0,s0),(x1,s0),(x1,s1),(u1,s1),(u1,y1),(u0,y1),(u0,s1),(x0,s1)]
        out.append(parts+[(flur, G.clean(hall))])
    return out

def arrange(p, front, back, flur, corridor, tw, walls, depth, score, door=None, valid=None, base=None, annex=None):
    """Beste Anordnung für eine feste Zonenzuordnung (Flurstreifen oder Diele)."""
    y0, y1 = min(y for _, y in p), max(y for _, y in p); H = y1-y0
    # Aufbau: front (y0..a) | Wand | Flur | Wand | back (b..y1)
    avail = H-corridor-tw*(2 if back else 1)
    if avail < 1000: return None
    def strip(d_back):
        a = y0+avail-d_back
        parts = split(p, front, y0, a, walls)
        if back: parts += split(p, back, a+2*tw+corridor, y1, walls)
        return parts + [(flur, cell(p, None, None, a+tw, a+tw+corridor))]
    def compact(d_back, order):
        """Ohne Flurstreifen: Diele zwischen höchstens zwei innenliegenden Räumen."""
        a = y1-d_back-tw
        parts = split(p, front, y0, a, walls)
        low = split(p, order, a+tw, y1, walls)
        hall = next(q for r, q in low if r["kind"] == "flur")
        if not hall or any(not q for _, q in parts): return None
        return parts+low
    if not back: depths = [0]
    elif depth: depths = [min(max(depth, 500), avail-500)]
    else: depths = range(900, int(avail-900)+1, 100) or [avail/2]
    candidates = [strip(d) for d in depths]
    if len(back) <= 2:
        orders = [back[:1]+[flur]+back[1:]] + ([[flur]+back] if len(back) == 1 else [])
        depths = [min(max(depth, 1000), H-1500)] if depth else range(1200, int(H-1500)+1, 100)
        candidates += [c for order in orders for d in depths if (c := compact(d, order))]
    if door:
        # Eingangsstich: T-förmiger Flur bis zur Rückseite (nur rechtwinklige Wohnungen)
        if back and is_rect(p):
            for d in ([min(max(depth, 500), avail-500)] if depth else range(900, int(avail-900)+1, 200)):
                candidates += stubs(p, front, back, flur, corridor, tw, walls, d)
        candidates = [c for c in candidates if facade_length(next(q for r, q in c if r["kind"] == "flur") or [(0,0)]*3, [door]) >= DOOR_CONTACT-1]
    candidates = [c for c in candidates if all(q for _, q in c)] or ([] if door else candidates)
    if annex: candidates = [m for c in candidates if (m := absorb(c, annex))]
    if not valid: return min(candidates, key=score) if candidates else None
    good = []  # nach Raumgüte sortiert prüfen; unter den ersten gültigen entscheiden die Soll-Fäden
    for c in sorted(candidates, key=base):
        r = valid(c)
        if r is not None:
            good.append((base(c)+0.3*r[2], len(good), c))
            if len(good) >= 4 or not r[2]: break
    return min(good)[2] if good else None

def grouped(items, parent):
    """Untergeordnete Räume direkt neben ihren übergeordneten Raum stellen."""
    out = [r for r in items if parent.get(r["kind"]) not in {q["kind"] for q in items}]
    rest = [r for r in items if r not in out]
    for r in rest:
        i = max((i for i, q in enumerate(out) if q["kind"] == parent[r["kind"]]), default=len(out)-1)
        out.insert(i+1, r)
    return out

def subdivide(poly, rooms, flur, corridor, walls, facades, side="auto", depth=None, entrance=None, edges=None):
    """rooms: [{kind,name,target,min,max,minWidth,minDepth,window}]. Liefert (Räume, Seite, Fehlertext)."""
    poly = G.clean(poly); annex = None
    if not is_convex(poly):
        dec = decompose(poly)
        if dec is None: return [], None, "Raumaufteilung ist nur für Rechtecke und L-förmige Wohnungsumrisse möglich."
        poly, annex = dec
    if not rooms: return [], None, "Das Raumprogramm dieses Wohnungstyps ist leer."
    if side == "auto":
        side, found = best_side(poly, facades)
        if not found: side = "unten"
    k = TURNS[side]
    p = rot(poly, k); f = [tuple(rot(list(e), k)) for e in facades]
    annex = rot(annex, k) if annex else None
    y0, y1 = min(y for _, y in p), max(y for _, y in p); H = y1-y0
    rank = lambda r: ORDER.index(r.get("base", r["kind"])) if r.get("base", r["kind"]) in ORDER else len(ORDER)
    front = sorted([r for r in rooms if r["window"] == "pflicht"], key=rank)
    back = sorted([r for r in rooms if r["window"] != "pflicht"], key=rank)
    if not front: front, back = back, []
    tw = walls["leichte_innenwand"]
    door = tuple(rot([tuple(q) for q in entrance], k)) if entrance else None
    gap = max(walls.values())+10
    link = (lambda parts: S.connect(parts, edges, gap)) if edges is not None else None
    kinds = {r["kind"] for r in rooms}
    parent = {e["b"]: e["a"] for kind_ in ("soll","muss") for e in edges or [] if e["type"] == kind_ and e["a"] in kinds and e["a"] != "flur"}
    def base(parts):
        dark = sum(r["window"] == "pflicht" and facade_length(q, f) < WINDOW_EDGE for r, q in parts if q)
        return penalty(parts) + 1000*dark + 20*sum(crushed(r, q) for r, q in parts)
    def score(parts):
        soll = 0
        if link:
            c = link(parts)
            soll = 0.3*c[2] if c else 100
        return base(parts) + soll
    # Varianten: die k kleinsten Fensterräume wandern in die hintere Zone (Belichtung von zwei Seiten)
    smallest = sorted(range(len(front)), key=lambda i: front[i]["target"])
    parts = None
    for k_moved in range(len(front)):
        moved = set(smallest[:k_moved])
        f_list = [r for i, r in enumerate(front) if i not in moved]
        b_list = back + [r for i, r in enumerate(front) if i in moved]
        variants = [(f_list, b_list)]
        if parent:  # abhängige Räume in die Zone ihres übergeordneten Raums ziehen
            f2, b2 = list(f_list), list(b_list)
            for child, up in parent.items():
                src, dst = (b2, f2) if any(r["kind"] == up for r in f2) else (f2, b2)
                move = [r for r in src if r["kind"] == child]
                for r in move: src.remove(r); dst.append(r)
            if f2:
                variants += [(grouped(f2, parent), grouped(b2, parent)), (grouped(f2, parent)[::-1], grouped(b2, parent)[::-1])]
        for fr, ba in variants:
            c = arrange(p, fr, ba, flur, corridor, tw, walls, depth, score, door, link, base, annex)
            if c and (parts is None or score(c) < score(parts)): parts = c
    if parts is None and edges is not None: return [], side, "Raumsyntax (und Eingang) mit dieser Wohnungsform nicht erfüllbar."
    if parts is None and door: return [], side, "Wohnungsflur lässt sich nicht an den Eingang anschließen."
    if parts is None: return [], side, "Wohnung ist für Flur und Räume nicht tief genug."
    parts = trim_flur(parts, f, door, link, base, tw)
    linked = link(parts) if link else None
    out = []
    for r, q in parts:
        if not q or G.area(q) < 1e4: return [], side, f"Für „{r['name']}“ bleibt keine nutzbare Fläche."
        w, d = dims(q)
        out.append({"kind": r["kind"], "name": r["name"], "points": rot(q, -k), "area": G.area(q)/1e6,
            "width": w/1000, "depth": d/1000, "min": r["min"], "target": r["target"], "max": r["max"],
            "minWidth": r["minWidth"]/1000, "minDepth": r["minDepth"]/1000, "window": r["window"],
            "facade": facade_length(q, f)/1000})
    if linked:
        doors, depths, missed = linked
        for i, r in enumerate(out):
            r["depthLevel"] = depths[i]; r["doors"] = []
        for d in doors:
            at = rot([d["at"]], -k)[0]; along = rot([d["dir"]], -k)[0]
            out[d["b"]]["doors"].append({"from": out[d["a"]]["name"], "at": at, "dir": along})
        out[-1]["missed"] = missed
    return out, side, None
