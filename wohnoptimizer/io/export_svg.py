"""Maßstäblicher SVG-Export (Einheit mm) mit CAD-Ebenen."""
from xml.sax.saxutils import escape, quoteattr
from ..geometrie import polygon as G
from ..geometrie.analyse import analyze, KINDS

LAYERS = ["00_OUTLINE","01_CORE","02_EXTERNAL_WALL","03_APARTMENT_WALL","04_INTERNAL_WALL","05_DOORS","06_WINDOWS",
          "07_FURNITURE","08_SANITARY","09_DIMENSIONS","10_ROOM_LABELS","11_APARTMENT_LABELS","12_CIRCULATION","13_REGULATIONS"]
APARTMENT = {"wohnungstrennwand","trennwand_treppenraum"}

def export_svg(doc, dimensions=True, labels=True):
    r = analyze(doc)
    if any(m["level"] == "fehler" for m in r["messages"]):
        raise ValueError("Export gesperrt: Bitte zuerst alle Geometriefehler beheben.")
    outline = next(e for e in doc["elements"] if e["role"] == "umriss")["points"]
    xs, ys = zip(*outline); pad = 1500
    x0, y0, w, h = min(xs)-pad, min(ys)-pad, max(xs)-min(xs)+2*pad, max(ys)-min(ys)+2*pad
    Y = lambda y: y0+h-(y-y0)  # y-Achse für SVG spiegeln
    def d(p, closed=True): return "M"+" L".join(f"{x:.1f} {Y(y):.1f}" for x, y in p)+(" Z" if closed else "")
    def shape(p, style, closed=True): return f'<path d="{d(p, closed)}" {style}/>'
    def text(x, y, s, size=200, rot=0):
        t = f' transform="rotate({rot:.2f} {x:.1f} {Y(y):.1f})"' if rot else ""
        return f'<text x="{x:.1f}" y="{Y(y):.1f}" font-family="sans-serif" font-size="{size}" text-anchor="middle"{t}>{escape(s)}</text>'
    L = {n: [] for n in LAYERS}
    line = 'fill="none" stroke="#000" stroke-width="20"'
    for e in doc["elements"]:
        role, p, c = e["role"], e["points"], e["closed"]
        if role in ("umriss","innenhof"): L["00_OUTLINE"].append(shape(p, line, c))
        elif role in ("kern","schacht"): L["01_CORE"].append(shape(p, line, c))
        elif role in ("bestandswand","stuetze"): L["04_INTERNAL_WALL"].append(shape(p, 'fill="#666" stroke="#000" stroke-width="10"' if c else line, c))
        elif role == "oeffnung": L["06_WINDOWS"].append(shape(p, line, c))
        elif role == "sperrzone": L["13_REGULATIONS"].append(shape(p, 'fill="none" stroke="#c00" stroke-width="20" stroke-dasharray="120 80"', c))
    if r["inner"]:
        rings = d(outline)+" "+d(r["inner"])
        courts = [e["points"] for e in doc["elements"] if e["role"] == "innenhof"]
        rings += "".join(" "+d(c)+" "+d(h_) for c, h_ in zip(courts, r["holes"]))
        L["02_EXTERNAL_WALL"].append(f'<path d="{rings}" fill="#bbb" fill-rule="evenodd" stroke="#000" stroke-width="15"/>')
    types = {w["id"]: w["type"] for w in doc.get("walls", [])}
    for wall in r["walls"]:
        L["03_APARTMENT_WALL" if types[wall["id"]] in APARTMENT else "04_INTERNAL_WALL"].append(
            shape(wall["points"], 'fill="#999" stroke="#000" stroke-width="10"'))
    cores = {c["id"]: c for c in doc.get("core", [])}
    for item in r["core"]:
        c, p = cores[item["id"]], item["points"]
        L["01_CORE"].append(shape(p, line))
        if c["kind"] == "aufzug":
            L["01_CORE"] += [shape([p[0],p[2]], line, False), shape([p[1],p[3]], line, False)]
        if labels:
            L["10_ROOM_LABELS"].append(text(c["x"], c["y"]+60, KINDS[c["kind"]]))
            L["10_ROOM_LABELS"].append(text(c["x"], c["y"]-220, f'{G.area(p)/1e6:.2f} m²'.replace(".", ","), 170))
    for ap in r["apartments"]:
        L["03_APARTMENT_WALL"].append(shape(ap["points"], 'fill="none" stroke="#000" stroke-width="30"'))
        for room in ap["rooms"]:
            q = room["points"]
            L["04_INTERNAL_WALL"].append(shape(q, 'fill="none" stroke="#000" stroke-width="10"'))
            if labels:
                cx, cy = sum(x for x, _ in q)/len(q), sum(y for _, y in q)/len(q)
                L["10_ROOM_LABELS"].append(text(cx, cy+40, room["name"], 160))
                L["10_ROOM_LABELS"].append(text(cx, cy-180, f'{room["area"]:.2f} m²'.replace(".", ","), 140))
        for t in [d for room in ap["rooms"] for d in room.get("doors", [])]+([ap["entry"]] if ap.get("entry") else []):
            (x, y), (ux, uy) = t["at"], t["dir"]
            a_, b_ = (x-ux*450, y-uy*450), (x+ux*450, y+uy*450)
            L["05_DOORS"].append(shape([a_, (a_[0]-uy*900, a_[1]+ux*900), b_], 'fill="none" stroke="#000" stroke-width="12"', False))
        if labels:
            xs_, ys_ = zip(*ap["points"])
            L["11_APARTMENT_LABELS"].append(text((min(xs_)+max(xs_))/2, max(ys_)-250, f'{ap["id"]} · {ap["typeName"]} · {ap["area"]:.2f} m²'.replace(".", ","), 180))
    for c in doc.get("circulation", []):
        L["12_CIRCULATION"].append(shape(c, 'fill="none" stroke="#555" stroke-width="15" stroke-dasharray="150 80"'))
    if dimensions:
        s = 1 if G.signed_area(outline) > 0 else -1
        for a, b in G.edges(G.clean(outline)):
            l = G.math.dist(a, b)
            if l < 500: continue
            nx, ny = s*(b[1]-a[1])/l, -s*(b[0]-a[0])/l
            p, q = (a[0]+nx*600, a[1]+ny*600), (b[0]+nx*600, b[1]+ny*600)
            ang = -G.math.degrees(G.math.atan2(b[1]-a[1], b[0]-a[0]))
            if ang > 90 or ang <= -90: ang += 180
            thin = 'fill="none" stroke="#000" stroke-width="8"'
            L["09_DIMENSIONS"] += [shape([p, q], thin, False), shape([a, p], thin, False), shape([b, q], thin, False),
                text((p[0]+q[0])/2+nx*150, (p[1]+q[1])/2+ny*150, f"{l/1000:.2f} m".replace(".", ","), 180, ang)]
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" width="{w:.1f}mm" height="{h:.1f}mm" viewBox="{x0:.1f} {y0:.1f} {w:.1f} {h:.1f}">',
        f'<title>{escape(doc.get("name","Projekt"))}</title>',
        '<desc>WohnOptimizer, Maße in mm (Modell 1:1). Entwurfsstand, keine bauordnungsrechtliche Prüfung.</desc>']
    for n in LAYERS:
        out.append(f'<g id={quoteattr(n)} inkscape:groupmode="layer" inkscape:label={quoteattr(n)}>'+"".join(L[n])+"</g>")
    return "\n".join(out+["</svg>"])
