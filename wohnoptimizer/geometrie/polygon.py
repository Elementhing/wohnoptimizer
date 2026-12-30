"""Polygongeometrie in Millimetern, x nach rechts, y nach oben. Ohne Abhängigkeiten."""
import math

EPS = 0.5  # mm: Berührungstoleranz

def signed_area(p):
    return sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(p, p[1:]+p[:1])) / 2

def area(p): return abs(signed_area(p))

def perimeter(p): return sum(math.dist(a, b) for a, b in edges(p))

def edges(p): return list(zip(p, p[1:]+p[:1]))

def clean(p, tol=EPS):
    """Entfernt doppelte und kollineare Punkte (Form bleibt innerhalb tol erhalten)."""
    q = []
    for v in p:
        if not q or math.dist(q[-1], v) > tol: q.append((float(v[0]), float(v[1])))
    if len(q) > 1 and math.dist(q[0], q[-1]) <= tol: q.pop()
    i = 0
    while len(q) > 3 and i < len(q):
        a, b, c = q[i-1], q[i], q[(i+1) % len(q)]
        if seg_dist(b, a, c) <= tol * 0.1: q.pop(i)
        else: i += 1
    return q

def seg_dist(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    l2 = dx*dx+dy*dy
    t = 0 if l2 == 0 else max(0, min(1, ((p[0]-a[0])*dx+(p[1]-a[1])*dy)/l2))
    return math.hypot(p[0]-a[0]-t*dx, p[1]-a[1]-t*dy)

def _side(a, b, c):
    l = math.dist(a, b)
    return 0 if l == 0 else ((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))/l

def crosses(a, b, c, d):
    """Echte Kreuzung (Berührung zählt nicht)."""
    s1, s2, s3, s4 = _side(a, b, c), _side(a, b, d), _side(c, d, a), _side(c, d, b)
    return ((s1 > EPS and s2 < -EPS) or (s1 < -EPS and s2 > EPS)) and \
           ((s3 > EPS and s4 < -EPS) or (s3 < -EPS and s4 > EPS))

def self_intersections(p):
    e, n, out = edges(p), len(p), []
    for i in range(n):
        for j in range(i+2, n):
            if i == 0 and j == n-1: continue
            a, b = e[i]; c, d = e[j]
            if crosses(a, b, c, d) or min(seg_dist(c, a, b), seg_dist(d, a, b),
                                          seg_dist(a, c, d), seg_dist(b, c, d)) <= EPS:
                out.append((i, j))
    return out

def locate(pt, p):
    """1 innen, 0 auf dem Rand, -1 außen."""
    inside = False
    for a, b in edges(p):
        if seg_dist(pt, a, b) <= EPS: return 0
        if (a[1] > pt[1]) != (b[1] > pt[1]):
            if pt[0] < a[0] + (pt[1]-a[1])*(b[0]-a[0])/(b[1]-a[1]): inside = not inside
    return 1 if inside else -1

def _samples(p):
    """Eckpunkte und Kantenunterteilungen, inklusive aller Kantenmitten."""
    out = []
    for a, b in edges(p):
        out += [(a[0]+(b[0]-a[0])*k/8, a[1]+(b[1]-a[1])*k/8) for k in range(8)]
    return out

def _interior_point(p):
    s = 1 if signed_area(p) > 0 else -1
    for a, b in edges(p):
        l = math.dist(a, b)
        if l > EPS:
            q = ((a[0]+b[0])/2 - s*(b[1]-a[1])/l*2*EPS, (a[1]+b[1])/2 + s*(b[0]-a[0])/l*2*EPS)
            if locate(q, p) == 1: return q
    return p[0]

def overlaps(p, q):
    """True, wenn sich die Flächen überdecken (reines Anliegen ist erlaubt)."""
    if any(crosses(a, b, c, d) for a, b in edges(p) for c, d in edges(q)): return True
    return any(locate(v, q) == 1 for v in _samples(p)+[_interior_point(p)]) or \
           any(locate(v, p) == 1 for v in _samples(q)+[_interior_point(q)])

def contains(outer, inner):
    if any(crosses(a, b, c, d) for a, b in edges(outer) for c, d in edges(inner)): return False
    if any(locate(v, outer) < 0 for v in _samples(inner)): return False
    return not any(locate(v, inner) == 1 for v in outer)

def offset(p, d):
    """Gehrungs-Versatz: d>0 nach innen, d<0 nach außen. ValueError, wenn nicht eindeutig."""
    p = clean(p)
    if signed_area(p) < 0: p = p[::-1]
    lines = []
    for a, b in edges(p):
        l = math.dist(a, b); ux, uy = (b[0]-a[0])/l, (b[1]-a[1])/l
        lines.append(((a[0]-uy*d, a[1]+ux*d), (ux, uy)))
    out = []
    for i, (q, v) in enumerate(lines):
        o, u = lines[i-1]
        den = u[0]*v[1]-u[1]*v[0]
        if abs(den) < 1e-9: out.append(q); continue
        t = ((q[0]-o[0])*v[1]-(q[1]-o[1])*v[0])/den
        out.append((o[0]+u[0]*t, o[1]+u[1]*t))
    for i, (_, u) in enumerate(lines):
        a, b = out[i], out[(i+1) % len(out)]
        if (b[0]-a[0])*u[0]+(b[1]-a[1])*u[1] <= 0:
            raise ValueError("Wandversatz erzeugt ungültige Geometrie (Kante kürzer als die Wanddicke erlaubt).")
    if self_intersections(out):
        raise ValueError("Wandversatz erzeugt eine Selbstüberschneidung (Engstelle im Umriss).")
    return out

def rotated_rect(x, y, w, h, deg):
    """Rechteck mit Mittelpunkt (x,y)."""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return [(x+dx*c-dy*s, y+dx*s+dy*c) for dx, dy in ((-w/2,-h/2),(w/2,-h/2),(w/2,h/2),(-w/2,h/2))]

def wall_rect(a, b, t):
    """Wandkörper um die Achse a-b."""
    l = math.dist(a, b); nx, ny = -(b[1]-a[1])/l*t/2, (b[0]-a[0])/l*t/2
    return [(a[0]+nx,a[1]+ny),(a[0]-nx,a[1]-ny),(b[0]-nx,b[1]-ny),(b[0]+nx,b[1]+ny)]
