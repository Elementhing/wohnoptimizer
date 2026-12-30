"""Korrekturwerkzeuge: Linien verketten/schließen, Duplikate entfernen."""
import math

def remove_duplicates(elements, tol=1.0):
    seen, out = set(), []
    for e in elements:
        pts = [(round(x/tol), round(y/tol)) for x, y in e["points"]]
        if e["closed"]:
            k = ("c", frozenset(frozenset((pts[i-1], pts[i])) for i in range(len(pts))))
        else:
            k = ("o", min(tuple(pts), tuple(pts[::-1])))
        if k not in seen: seen.add(k); out.append(e)
    return out, len(elements)-len(out)

def join_open(elements, tol=10.0):
    """Verkettet offene Linienzüge gleicher Rolle und Ebene, deren Enden <= tol auseinanderliegen.
    Verzweigungen (mehr als ein Kandidat) bleiben unverändert."""
    done = [e for e in elements if e["closed"]]
    rest = [dict(e, points=[list(p) for p in e["points"]]) for e in elements if not e["closed"]]
    def match(i):
        a = rest[i]
        for flip in (False, True):
            end = a["points"][0 if flip else -1]
            cand = [(j, k) for j, b in enumerate(rest) if j != i
                    and (b["role"], b["layer"]) == (a["role"], a["layer"])
                    for k in (0, -1) if math.dist(end, b["points"][k]) <= tol]
            if len(cand) == 1: return flip, *cand[0]
    changed = True
    while changed:  # jeder Durchlauf verringert die Anzahl der Linienzüge
        changed = False
        for i, a in enumerate(rest):
            m = match(i)
            if m:
                flip, j, k = m
                if flip: a["points"].reverse()
                a["points"] += (rest[j]["points"] if k == 0 else rest[j]["points"][::-1])[1:]
                rest.pop(j); changed = True; break
    closed = 0
    for a in rest:
        p = a["points"]
        if len(p) >= 3 and math.dist(p[0], p[-1]) <= tol:
            if math.dist(p[0], p[-1]) < 1e-6 or len(p) > 3: p.pop()
            a["closed"] = True; closed += 1
        done.append(a)
    return done, closed
