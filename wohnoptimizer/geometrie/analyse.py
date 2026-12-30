"""Leitet aus dem Projektdokument Wände, Flächen und Prüfmeldungen ab."""
from . import polygon as G
from .wohnungen import analyze_apartments

ROLES = ["unbestimmt","umriss","innenhof","bestandswand","stuetze","schacht","oeffnung","sperrzone","kern","ignorieren"]
WALL_DEFAULTS = {"aussenwand":365,"wohnungstrennwand":240,"trennwand_treppenraum":240,
                 "interne_trennwand":175,"badtrennwand":115,"leichte_innenwand":115,"schachtwand":100}
KINDS = {"treppenraum":"Treppenraum","aufzug":"Aufzugsschacht","vorraum":"Vorraum","schacht":"Installationsschacht"}

def analyze(doc):
    t = {**WALL_DEFAULTS, **doc.get("wallThickness", {})}
    msg, res = [], {"messages": [], "inner": None, "holes": [], "areas": {}, "invalid": [], "walls": [], "core": []}
    def note(level, text, ref=None): msg.append({"level": level, "text": text, "ref": ref})
    for k, v in t.items():
        if not 10 <= v <= 2000: note("fehler", f"Wanddicke {k} außerhalb 10–2000 mm.")
    els = doc.get("elements", [])
    by = lambda role: [e for e in els if e["role"] == role]
    def poly(e):
        if not e["closed"] or len(e["points"]) < 3:
            note("warnung", f"Element {e['id']} ({e['role']}) ist nicht geschlossen und wird nicht ausgewertet.", e["id"]); return None
        p = G.clean(e["points"])
        if len(p) < 3 or G.area(p) < 1 or G.self_intersections(p):
            note("fehler", f"Element {e['id']} ({e['role']}) ist entartet oder überschneidet sich selbst.", e["id"]); return None
        return p
    outlines = by("umriss")
    outline = None
    if len(outlines) != 1:
        note("fehler", "Genau ein Element muss als Gebäudeumriss zugewiesen sein (aktuell: %d)." % len(outlines))
    else:
        outline = poly(outlines[0])
    courts = [(e["id"], p) for e in by("innenhof") if (p := poly(e))]
    inner = None
    if outline and 10 <= t["aussenwand"] <= 2000:
        try:
            inner = G.offset(outline, t["aussenwand"])
            holes = []
            for i, c in courts:
                h = G.offset(c, -t["aussenwand"])
                if not G.contains(inner, h) or any(G.overlaps(h, o) for o in holes):
                    note("fehler", f"Innenhof {i} liegt nicht vollständig im Gebäude oder überschneidet einen anderen.", i)
                else: holes.append(h)
            res["inner"], res["holes"] = inner, holes
        except ValueError as ex:
            inner = None; note("fehler", str(ex))
    obstacles = []  # (id, Bezeichnung, Polygon)
    for role, label in (("stuetze","Stütze"),("schacht","Bestandsschacht"),("sperrzone","Sperrzone"),("kern","Bestandskern")):
        obstacles += [(e["id"], label, p) for e in by(role) if (p := poly(e))]
    for e in by("bestandswand"):
        if e["closed"] and (p := poly(e)): obstacles.append((e["id"], "Bestandswand", p))

    def inside(p):
        return inner is not None and G.contains(inner, p) and not any(G.overlaps(p, h) for h in res["holes"])
    placed = []
    for c in doc.get("core", []):
        if c["w"] <= 0 or c["h"] <= 0:
            note("fehler", f"Kernelement {c['id']}: Abmessungen müssen größer als 0 sein.", c["id"]); res["invalid"].append(c["id"]); continue
        p = G.rotated_rect(c["x"], c["y"], c["w"], c["h"], c.get("rot", 0))
        name = f"{KINDS.get(c['kind'], c['kind'])} {c['id']}"
        problems = []
        if inner is not None and not inside(p): problems.append("liegt nicht vollständig innerhalb der Außenwände")
        problems += [f"überschneidet {n} {i}" for i, n, q in placed+obstacles if G.overlaps(p, q)]
        for text in problems: note("fehler", f"{name} {text}.", c["id"])
        if problems: res["invalid"].append(c["id"])
        placed.append((c["id"], KINDS.get(c["kind"], c["kind"]), p))
        res["core"].append({"id": c["id"], "points": p})
    for w in doc.get("walls", []):
        th = w.get("thickness") or t[w["type"]]
        if G.math.dist(w["a"], w["b"]) < 1 or th <= 0:
            note("fehler", f"Wand {w['id']} hat keine Länge oder Dicke.", w["id"]); res["invalid"].append(w["id"]); continue
        p = G.wall_rect(w["a"], w["b"], th)
        res["walls"].append({"id": w["id"], "points": p, "thickness": th})
        if inner is not None and not G.contains(outline, p):
            note("fehler", f"Wand {w['id']} ragt aus dem Gebäudeumriss.", w["id"]); res["invalid"].append(w["id"])
        for i, n, q in obstacles:
            if n == "Sperrzone" and G.overlaps(p, q):
                note("fehler", f"Wand {w['id']} liegt in Sperrzone {i}.", w["id"]); res["invalid"].append(w["id"])

    a = res["areas"]
    if outline:
        a["umriss_m2"] = G.area(outline)/1e6
        a["fassadenlaenge_m"] = (G.perimeter(outline)+sum(G.perimeter(c) for _, c in courts))/1000
        xs, ys = zip(*outline); a["breite_m"], a["tiefe_m"] = (max(xs)-min(xs))/1000, (max(ys)-min(ys))/1000
    if inner is not None:
        a["innerhalb_aussenwand_m2"] = (G.area(inner)-sum(G.area(h) for h in res["holes"]))/1e6
        core_bad = any(c["id"] in res["invalid"] for c in doc.get("core", []))
        a["kern_m2"] = None if core_bad else sum(G.area(p) for _,_,p in placed)/1e6
    analyze_apartments(doc, t, inner, res["holes"], obstacles, placed, res, note)
    if not msg: note("ok", "Keine Geometriefehler gefunden. Dies ist keine bauordnungsrechtliche Prüfung.")
    res["messages"] = msg
    return res
