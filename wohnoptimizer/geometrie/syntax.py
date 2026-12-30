"""Raumsyntax: Knoten sind Raumtypen, Fäden sind Beziehungen. Der Wohnungsflur ("flur") ist die Wurzel.

muss     = a wird über eine Tür direkt von b erschlossen / mit b verbunden (Pflicht)
soll     = Tür, wenn die Räume aneinanderliegen (wird bewertet)
verboten = zwischen diesen Räumen wird nie eine Tür gesetzt

Fäden sind gerichtet: a = übergeordnet, b = untergeordnet."""
import math

DOOR = 900  # mm gemeinsame Wandlänge für eine Tür (Planungsannahme)

def _e(a, b, t="muss"): return {"a": a, "b": b, "type": t}
DEFAULT_SYNTAX = {"edges":
    [_e("flur", k) for k in ("wohnen","wohnen_essen","wohnkueche","schlafen","kind","arbeiten","gast","bad","duschbad","wc","abstell","hwr","kueche")]
    + [_e("wohnen_essen","kueche","soll"), _e("wohnen","kueche","soll"), _e("schlafen","ankleide"),
       _e("schlafen","kind","verboten"), _e("wohnen_essen","wc","verboten")]}

def shared(p, q, gap):
    """Längste gemeinsame Wand zweier Polygone: (Länge, Mittelpunkt, Richtung)."""
    best = (0, None, None)
    px, py = [v[0] for v in p], [v[1] for v in p]
    qx, qy = [v[0] for v in q], [v[1] for v in q]
    if min(px)-max(qx) > gap or min(qx)-max(px) > gap or min(py)-max(qy) > gap or min(qy)-max(py) > gap: return best
    for a, b in zip(p, p[1:]+p[:1]):
        l = math.dist(a, b)
        if l < 1: continue
        ux, uy = (b[0]-a[0])/l, (b[1]-a[1])/l
        for c, d in zip(q, q[1:]+q[:1]):
            off = [(v[0]-a[0])*uy-(v[1]-a[1])*ux for v in (c, d)]
            if abs(off[0]-off[1]) > 2 or abs(off[0]) > gap: continue
            s = sorted((v[0]-a[0])*ux+(v[1]-a[1])*uy for v in (c, d))
            lo, hi = max(0, s[0]), min(l, s[1])
            if hi-lo > best[0]:
                m = (lo+hi)/2
                best = (hi-lo, (a[0]+ux*m, a[1]+uy*m), (ux, uy))
    return best

def derive_levels(edges, kinds):
    """Ebene = Anzahl Türen vom Foyer: kürzester Weg über Muss-, danach Soll-Fäden."""
    d = {"flur": 0}
    for types in (("muss",), ("muss", "soll")):
        queue = sorted(d, key=d.get)
        for i in queue:
            for e in edges:
                if e["type"] in types and e["a"] == i and e["b"] in kinds and e["b"] not in d:
                    d[e["b"]] = d[i]+1; queue.append(e["b"])
    return d

def complete(syntax, kinds):
    """Ergänzt Ebenenliste und Ebenenzuordnung (ältere Projekte, neue Räume). Verändert die Eingabe nicht."""
    edges = syntax.get("edges", [])
    level = {k: v for k, v in (syntax.get("level") or {}).items()}
    auto = derive_levels(edges, kinds)
    for k in kinds:
        if k not in level: level[k] = auto.get(k, 1)
    level["flur"] = 0
    n = max([len(syntax.get("levels") or [])]+[v+1 for k, v in level.items() if k in kinds]+[2])
    names = list(syntax.get("levels") or [])
    names += [("Ebene 0 · Foyer" if i == 0 else f"Ebene {i}") for i in range(len(names), n)]
    return {"edges": edges, "levels": names, "level": level}

def check(syntax, kinds=None):
    """Fehlertexte für widersprüchliche Regeln, auch für die Ebenen."""
    edges = syntax["edges"]
    out, kinds = [], kinds if kinds is not None else {x for e in edges for x in (e["a"], e["b"])}|{"flur"}
    for e in edges:
        if e["type"] not in ("muss","soll","verboten") or e["a"] == e["b"]: out.append("Ungültiger Faden in der Raumsyntax.")
        if e["b"] == "flur" and e["type"] != "verboten": out.append("Der Wohnungsflur ist die Wurzel und kann keinem Raum untergeordnet werden.")
    pairs = {frozenset((e["a"], e["b"])) for e in edges if e["type"] == "verboten"}
    if any(frozenset((e["a"], e["b"])) in pairs for e in edges if e["type"] != "verboten"):
        out.append("Raumsyntax: dasselbe Raumpaar ist zugleich verbunden und verboten.")
    c = complete(syntax, kinds)
    lv, names = c["level"], c["levels"]
    if "levels" in syntax and syntax["levels"] is not None and len(syntax["levels"]) < len(names):
        out.append("Raumsyntax: ein Raum liegt auf einer nicht vorhandenen Ebene.")
    name = lambda k: k
    incoming = {}
    for e in edges:
        if e["type"] == "verboten" or e["a"] not in kinds or e["b"] not in kinds or e["a"] == e["b"]: continue
        a, b = lv[e["a"]], lv[e["b"]]
        if b == 0 and e["b"] != "flur": out.append(f"Raumsyntax: „{e['b']}“ liegt auf Ebene 0 (nur das Foyer).")
        if b not in (a, a+1):
            out.append(f"Raumsyntax: Faden {e['a']} → {e['b']} überspringt oder kehrt Ebenen um (Ebene {a} → {b}). Fäden verbinden nur aufeinanderfolgende oder gleiche Ebenen.")
        if b == a+1: incoming.setdefault(e["b"], []).append(e["a"])
    for k in kinds:
        if k != "flur" and lv[k] >= 1 and k in {e["b"] for e in edges if e["type"] != "verboten" and e["a"] in kinds}:
            if k not in incoming: out.append(f"Raumsyntax: „{k}“ liegt auf Ebene {lv[k]}, hat aber keinen Faden von Ebene {lv[k]-1}.")
        elif k != "flur" and lv[k] > 1 and k not in incoming: out.append(f"Raumsyntax: „{k}“ liegt auf Ebene {lv[k]}, hat aber keinen übergeordneten Faden.")
    return sorted(set(out))

def connect(parts, edges, gap):
    """parts: [(Raumdict, Polygon)]. Liefert (Türen, Tiefen, nicht erfüllte Soll-Fäden) oder None, wenn Muss verletzt."""
    idx = {}
    for i, (r, _) in enumerate(parts): idx.setdefault(r["kind"], []).append(i)
    forbidden = {frozenset((e["a"], e["b"])) for e in edges if e["type"] == "verboten"}
    cache = {}
    def wall(i, j):
        k = (min(i, j), max(i, j))
        if k not in cache: cache[k] = shared(parts[k[0]][1], parts[k[1]][1], gap)
        return cache[k]
    doors, missed = {}, 0
    def door(i, j):
        doors[(min(i, j), max(i, j))] = (i, j)
    for e in edges:
        if e["type"] == "verboten" or e["a"] not in idx or e["b"] not in idx: continue
        for j in idx[e["b"]]:  # jede Instanz des untergeordneten Raums
            near = [i for i in idx[e["a"]] if wall(i, j)[0] >= DOOR]
            if near: door(max(near, key=lambda i: wall(i, j)[0]), j)
            elif e["type"] == "muss": return None
            else: missed += 1
    root = idx["flur"][0]
    def depths():
        d, queue = {root: 0}, [root]
        for i in queue:
            for a, b in doors.values():
                if a == i and b not in d: d[b] = d[i]+1; queue.append(b)
        return d
    # Räume ohne anwendbare Regel (z. B. Ankleide ohne Schlafzimmer) hängen am Flur
    ruled = {e["b"] for e in edges if e["type"] != "verboten" and e["a"] in idx}
    for kind, items in idx.items():
        if kind != "flur" and kind not in ruled:
            for j in items:
                if wall(root, j)[0] < DOOR or frozenset(("flur", kind)) in forbidden: return None
                door(root, j)
    d = depths()
    if len(d) < len(parts): return None  # nicht jeder Raum ist erreichbar
    out = []
    for i, j in doors.values():
        length, mid, direction = wall(i, j)
        out.append({"a": i, "b": j, "at": mid, "dir": direction})
    return out, [d[i] for i in range(len(parts))], missed
