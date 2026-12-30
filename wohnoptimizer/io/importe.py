"""SVG- und DXF-Import. Ergebnis in Zeichnungseinheiten, y nach oben, plus Umrechnungsfaktor."""
import math, re
from .xml_sicher import parse_xml
from ..geometrie import polygon as G

CHORD = 0.002  # Kurven: Segmente je Vollkreis ergeben <= ca. 0,2 % Radiusabweichung
SEG = 64
KEYWORDS = [("innenhof",("innenhof","courtyard","atrium")),("stuetze",("stuetze","stütze","column","pfeiler")),
    ("schacht",("schacht","shaft")),("oeffnung",("oeffnung","öffnung","fenster","window","tuer","tür","door","opening")),
    ("sperrzone",("sperr","nogo","no_build")),("kern",("kern","core","treppe","stair","aufzug")),
    ("umriss",("umriss","outline","aussenkontur","außenkontur","footprint")),("bestandswand",("wand","wall"))]

def guess(*names):
    s = " ".join(n for n in names if n).lower()
    return next((r for r, ks in KEYWORDS if any(k in s for k in ks)), "unbestimmt")

def el(points, closed, layer, role=None):
    return {"points": [[x, y] for x, y in points], "closed": closed, "layer": layer or "0", "role": role or guess(layer)}

def mat(a, b):
    return (a[0]*b[0]+a[2]*b[1], a[1]*b[0]+a[3]*b[1], a[0]*b[2]+a[2]*b[3], a[1]*b[2]+a[3]*b[3],
            a[0]*b[4]+a[2]*b[5]+a[4], a[1]*b[4]+a[3]*b[5]+a[5])
ID = (1,0,0,1,0,0)
def app(m, p): return (m[0]*p[0]+m[2]*p[1]+m[4], m[1]*p[0]+m[3]*p[1]+m[5])

def transform(s):
    m = ID
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", s or ""):
        v = [float(x) for x in re.findall(NUM, args)]
        if name == "matrix": t = tuple(v)
        elif name == "translate": t = (1,0,0,1,v[0],v[1] if len(v) > 1 else 0)
        elif name == "scale": t = (v[0],0,0,v[1] if len(v) > 1 else v[0],0,0)
        elif name == "rotate":
            c, sn = math.cos(math.radians(v[0])), math.sin(math.radians(v[0])); t = (c,sn,-sn,c,0,0)
            if len(v) == 3: t = mat(mat((1,0,0,1,v[1],v[2]), t), (1,0,0,1,-v[1],-v[2]))
        elif name == "skewX": t = (1,0,math.tan(math.radians(v[0])),1,0,0)
        elif name == "skewY": t = (1,math.tan(math.radians(v[0])),0,1,0,0)
        else: raise ValueError("Unbekannte SVG-Transformation: "+name)
        m = mat(m, t)
    return m

NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"

def arc_points(p0, rx, ry, phi, large, sweep, p1):
    if rx == 0 or ry == 0 or p0 == p1: return [p1]
    rx, ry = abs(rx), abs(ry); c, s = math.cos(math.radians(phi)), math.sin(math.radians(phi))
    dx, dy = (p0[0]-p1[0])/2, (p0[1]-p1[1])/2
    x, y = c*dx+s*dy, -s*dx+c*dy
    k = x*x/rx**2+y*y/ry**2
    if k > 1: rx *= math.sqrt(k); ry *= math.sqrt(k)
    num = rx*rx*ry*ry-rx*rx*y*y-ry*ry*x*x; den = rx*rx*y*y+ry*ry*x*x
    f = math.sqrt(max(0, num/den))*(-1 if large == sweep else 1)
    cx, cy = f*rx*y/ry, -f*ry*x/rx
    mx, my = c*cx-s*cy+(p0[0]+p1[0])/2, s*cx+c*cy+(p0[1]+p1[1])/2
    a0 = math.atan2((y-cy)/ry, (x-cx)/rx); da = math.atan2((-y-cy)/ry, (-x-cx)/rx)-a0
    if sweep and da < 0: da += 2*math.pi
    if not sweep and da > 0: da -= 2*math.pi
    n = max(2, math.ceil(abs(da)/(2*math.pi)*SEG))
    out = [(mx+rx*math.cos(a0+da*i/n)*c-ry*math.sin(a0+da*i/n)*s, my+rx*math.cos(a0+da*i/n)*s+ry*math.sin(a0+da*i/n)*c) for i in range(1, n)]
    return out+[p1]

def bezier(ps, n=24):
    out = []
    for i in range(1, n+1):
        t, q = i/n, ps
        while len(q) > 1: q = [(a[0]+(b[0]-a[0])*t, a[1]+(b[1]-a[1])*t) for a, b in zip(q, q[1:])]
        out.append(q[0])
    return out

def path(d):
    """Liefert [(Punkte, geschlossen, enthält_Kurven)]."""
    tok = re.compile(r"[\s,]*(?:([A-Za-z])|(%s))" % NUM)
    pos, out, cur, p, start, cmd, last, curved = 0, [], [], (0,0), (0,0), None, None, False
    d = d.strip()
    def num():
        nonlocal pos
        m = tok.match(d, pos)
        if not m or m.group(2) is None: raise ValueError("Fehlerhafter SVG-Pfad.")
        pos = m.end(); return float(m.group(2))
    def flag():
        nonlocal pos
        m = re.compile(r"[\s,]*([01])").match(d, pos)
        if not m: raise ValueError("Fehlerhafter SVG-Bogen.")
        pos = m.end(); return int(m.group(1))
    def flush(closed):
        nonlocal cur, curved
        if len(cur) > 1: out.append((cur, closed, curved))
        cur, curved = [], False
    while pos < len(d):
        m = tok.match(d, pos)
        if not m: raise ValueError("Fehlerhafter SVG-Pfad.")
        if m.group(1): cmd = m.group(1); pos = m.end()
        elif cmd in (None, "z", "Z"): raise ValueError("Fehlerhafter SVG-Pfad.")
        C, rel = cmd.upper(), cmd.islower()
        pt = lambda: (num()+(p[0] if rel else 0), num()+(p[1] if rel else 0))
        if C == "Z": flush(True); p = start; last = None; continue
        if C == "M":
            flush(False); p = start = pt(); cur = [p]; cmd = "l" if rel else "L"; last = None; continue
        if not cur: cur = [p]
        if C == "L": p = pt(); cur.append(p); last = None
        elif C == "H": p = (num()+(p[0] if rel else 0), p[1]); cur.append(p); last = None
        elif C == "V": p = (p[0], num()+(p[1] if rel else 0)); cur.append(p); last = None
        elif C in "CSQT":
            refl = (2*p[0]-last[1][0], 2*p[1]-last[1][1]) if last and last[0] == ("C" if C == "S" else "Q") else p
            if C == "C": a, b, e = pt(), pt(), pt(); ps = [p,a,b,e]; last = ("C", b)
            elif C == "S": b, e = pt(), pt(); ps = [p,refl,b,e]; last = ("C", b)
            elif C == "Q": a, e = pt(), pt(); ps = [p,a,e]; last = ("Q", a)
            else: e = pt(); ps = [p,refl,e]; last = ("Q", refl)
            cur += bezier(ps); p = e; curved = True
        elif C == "A":
            rx, ry, phi = num(), num(), num(); lg, sw = flag(), flag(); e = pt()
            cur += arc_points(p, rx, ry, phi, lg, sw, e); p = e; last = None; curved = True
        else: raise ValueError("Unbekannter Pfadbefehl: "+cmd)
    flush(False)
    return out

UNITS = {"mm":1,"cm":10,"m":1000,"in":25.4,"pt":25.4/72,"pc":25.4/6,"px":25.4/96}

def import_svg(text):
    root = parse_xml(text)
    if root.tag.split("}")[-1] != "svg": raise ValueError("Keine SVG-Datei.")
    els, warn, curves = [], set(), [False]
    def walk(node, m, layer, names):
        tag = node.tag.split("}")[-1]
        if tag in ("defs","clipPath","mask","pattern","symbol","marker","style","metadata","title","desc"): return
        if tag in ("text","image","use"): warn.add(f"SVG-Element <{tag}> wurde nicht importiert."); return
        a = node.attrib
        if a.get("display") == "none" or "display:none" in a.get("style","").replace(" ",""): return
        m = mat(m, transform(a.get("transform")))
        label = a.get("{http://www.inkscape.org/namespaces/inkscape}label") or a.get("id")
        if tag == "g": layer = label or layer
        f = lambda k: float(re.match(NUM, a.get(k,"0").strip()).group())
        shapes = []
        if tag == "line": shapes = [([(f("x1"),f("y1")),(f("x2"),f("y2"))], False, False)]
        elif tag in ("polyline","polygon"):
            v = [float(x) for x in re.findall(NUM, a.get("points",""))]
            shapes = [(list(zip(v[::2], v[1::2])), tag == "polygon", False)]
        elif tag == "rect":
            x, y, w, h = f("x"), f("y"), f("width"), f("height")
            if a.get("rx") or a.get("ry"): warn.add("Abgerundete Rechteckecken wurden als scharfe Ecken importiert.")
            if w > 0 and h > 0: shapes = [([(x,y),(x+w,y),(x+w,y+h),(x,y+h)], True, False)]
        elif tag in ("circle","ellipse"):
            rx, ry = (f("r"), f("r")) if tag == "circle" else (f("rx"), f("ry"))
            shapes = [([(f("cx")+rx*math.cos(2*math.pi*i/SEG), f("cy")+ry*math.sin(2*math.pi*i/SEG)) for i in range(SEG)], True, True)]
        elif tag == "path": shapes = path(a.get("d",""))
        for pts, closed, curved in shapes:
            if len(pts) < 2: continue
            pts = [app(m, p) for p in pts]
            if len(pts) > 3 and math.dist(pts[0], pts[-1]) < 1e-6: pts = pts[:-1]; closed = True
            curves[0] |= curved
            els.append(el([(x,-y) for x, y in pts], closed, layer, guess(a.get("class"), a.get("id"), layer)))
        for c in node: walk(c, m, layer, names)
    walk(root, ID, "0", [])
    factor, source = 1.0, "unbekannt – bitte kalibrieren"
    w, vb = re.match(rf"\s*({NUM})\s*([a-z%]*)", root.get("width","")), root.get("viewBox")
    if w and w.group(2) in UNITS and w.group(2) != "px":
        vw = float(re.findall(NUM, vb)[2]) if vb else float(w.group(1))*UNITS[w.group(2)]/UNITS["px"]
        factor = float(w.group(1))*UNITS[w.group(2)]/vw
        source = "aus SVG-Breite abgeleitet (Zeichnungsmaßstab bitte kontrollieren)"
    if curves[0]: warn.add("Kurven wurden durch Geradensegmente angenähert.")
    return finish(els, factor, source, warn)

DXF_UNITS = {1:25.4, 2:304.8, 4:1, 5:10, 6:1000}

def import_dxf(text):
    lines = text.replace("\r","").split("\n")
    if lines and lines[0].startswith("AutoCAD Binary"): raise ValueError("Binäres DXF wird nicht unterstützt. Bitte als ASCII-DXF speichern.")
    try: pairs = [(int(lines[i]), lines[i+1].strip()) for i in range(0, len(lines)-1, 2) if lines[i].strip()]
    except ValueError: raise ValueError("Keine gültige ASCII-DXF-Datei.")
    insunits, ents, blocks, section, block, i = 0, [], {}, None, None, 0
    raw = []
    for c, v in pairs:
        if c == 0: raw.append((v, []))
        elif raw: raw[-1][1].append((c, v))
    for kind, data in raw:
        if kind == "SECTION":
            section = next((v for c, v in data if c == 2), None)
            if section == "HEADER":
                for k, (c, v) in enumerate(data):
                    if c == 9 and v == "$INSUNITS" and k+1 < len(data): insunits = int(data[k+1][1])
        elif kind == "ENDSEC": section = None
        elif section == "ENTITIES": ents.append((kind, data))
        elif section == "BLOCKS":
            if kind == "BLOCK":
                d = dict(data); block = d.get(2); blocks[block] = ((float(d.get(10,0)), float(d.get(20,0))), [])
            elif kind == "ENDBLK": block = None
            elif block: blocks[block][1].append((kind, data))
    if not ents: raise ValueError("Die DXF-Datei enthält keine Zeichnungselemente.")
    els, warn = [], set()
    def arc(cx, cy, r, a0, a1):
        da = (a1-a0) % 360 or 360; n = max(2, math.ceil(da/360*SEG))
        return [(cx+r*math.cos(math.radians(a0+da*k/n)), cy+r*math.sin(math.radians(a0+da*k/n))) for k in range(n+1)]
    def bulged(vs, closed):
        out = [vs[0][0]]
        for k in range(len(vs) if closed else len(vs)-1):
            (p, b), q = vs[k], vs[(k+1) % len(vs)][0]
            chord = math.dist(p, q)
            if abs(b) > 1e-9 and chord > 0:
                th = 4*math.atan(abs(b)); r = chord/(2*math.sin(th/2))
                out += arc_points(p, r, r, 0, int(abs(b) > 1), int(b > 0), q); warn.add("Bögen wurden durch Geradensegmente angenähert.")
            else: out.append(q)
        if closed: out.pop()
        return out
    def run(items, m, parent, depth):
        k = 0
        while k < len(items):
            kind, data = items[k]; k += 1
            d = dict(data); layer = d.get(8, "0")
            if layer == "0" and parent: layer = parent
            f = lambda c, dflt=0.0: float(d.get(c, dflt))
            mirrored = f(230, 1) < 0
            pts, closed = None, False
            if kind == "LINE": pts = [(f(10),f(20)), (f(11),f(21))]; mirrored = False
            elif kind in ("LWPOLYLINE","POLYLINE"):
                vs = []
                if kind == "LWPOLYLINE":
                    for c, v in data:
                        if c == 10: vs.append([[float(v),0.0],0.0])
                        elif c == 20 and vs: vs[-1][0][1] = float(v)
                        elif c == 42 and vs: vs[-1][1] = float(v)
                else:
                    while k < len(items) and items[k][0] == "VERTEX":
                        v = dict(items[k][1]); vs.append([[float(v.get(10,0)), float(v.get(20,0))], float(v.get(42,0))]); k += 1
                    if int(f(70)) & (8|16|64): warn.add("3D-Netze/3D-Polylinien wurden nicht importiert."); continue
                closed = bool(int(f(70)) & 1)
                if len(vs) > 1: pts = bulged([(tuple(p), b) for p, b in vs], closed)
            elif kind == "CIRCLE": pts, closed = arc(f(10), f(20), f(40), 0, 360)[:-1], True
            elif kind == "ARC": pts = arc(f(10), f(20), f(40), f(50), f(51)); warn.add("Bögen wurden durch Geradensegmente angenähert.")
            elif kind == "INSERT":
                name = d.get(2)
                if name in blocks and depth < 8:
                    (bx, by), sub = blocks[name]
                    a = math.radians(f(50)); sx, sy = f(41,1), f(42,1)
                    t = mat((1,0,0,1,f(10),f(20)), (math.cos(a),math.sin(a),-math.sin(a),math.cos(a),0,0))
                    t = mat(mat(t, (sx,0,0,sy,0,0)), (1,0,0,1,-bx,-by))
                    if mirrored: t = mat((-1,0,0,1,0,0), t)
                    if int(f(70,1)) > 1 or int(f(71,1)) > 1: warn.add("Rechteckige Blockanordnungen: nur erste Instanz importiert.")
                    run(sub, mat(m, t), layer, depth+1)
                else: warn.add(f"Block {name} konnte nicht aufgelöst werden.")
            elif kind not in ("SEQEND","VERTEX"): warn.add(f"DXF-Element {kind} wurde nicht importiert.")
            if pts:
                if mirrored: pts = [(-x, y) for x, y in pts]
                pts = [app(m, p) for p in pts]
                if len(pts) > 3 and math.dist(pts[0], pts[-1]) < 1e-9: pts, closed = pts[:-1], True
                els.append(el(pts, closed, layer))
    run(ents, ID, None, 0)
    factor = DXF_UNITS.get(insunits, 1.0)
    source = "aus DXF $INSUNITS" if insunits in DXF_UNITS else "DXF ohne Einheit – Millimeter angenommen, bitte kontrollieren"
    return finish(els, factor, source, warn)

def finish(els, factor, source, warn):
    if not els: raise ValueError("Keine importierbaren Linien oder Flächen gefunden.")
    if len(els) > 4000: raise ValueError("Mehr als 4000 Elemente: bitte die Zeichnung vorab reduzieren.")
    minx = min(p[0] for e in els for p in e["points"]); miny = min(p[1] for e in els for p in e["points"])
    for i, e in enumerate(els, 1):
        e["id"] = f"E{i}"
        e["points"] = [[round((x-minx)*factor, 3), round((y-miny)*factor, 3)] for x, y in e["points"]]
    if not any(e["role"] == "umriss" for e in els):
        closed = [e for e in els if e["closed"] and len(e["points"]) > 2]
        if closed:
            best = max(closed, key=lambda e: G.area(e["points"]))
            best["role"] = "umriss"; warn.add(f"Umriss automatisch vorgeschlagen: {best['id']} (größte geschlossene Fläche). Bitte prüfen.")
        else: warn.add("Keine geschlossene Fläche gefunden. Bitte „Linien schließen“ verwenden und den Umriss zuweisen.")
    return {"elements": els, "unitSource": source, "warnings": sorted(warn)}
