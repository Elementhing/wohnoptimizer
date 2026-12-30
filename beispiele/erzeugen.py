import pathlib
H = pathlib.Path(__file__).parent
def poly(pts, i, extra=""): return f'<polygon id="{i}" points="{" ".join(f"{x},{y}" for x, y in pts)}" fill="none" stroke="black" {extra}/>'
def svg(name, w, h, body):  # Zeichnungseinheit cm
    (H/name).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{w*10}mm" height="{h*10}mm" viewBox="0 0 {w} {h}">\n{body}\n</svg>\n', encoding="utf-8")
svg("01_rechteck.svg", 2400, 1250, poly([(0,0),(2400,0),(2400,1250),(0,1250)], "umriss"))
svg("02_l_form.svg", 2400, 2000, poly([(0,0),(2400,0),(2400,1200),(1200,1200),(1200,2000),(0,2000)], "umriss"))
svg("03_u_form.svg", 3000, 2000, poly([(0,0),(3000,0),(3000,2000),(2000,2000),(2000,1000),(1000,1000),(1000,2000),(0,2000)], "umriss"))
svg("04_innenhof.svg", 3000, 2400, poly([(0,0),(3000,0),(3000,2400),(0,2400)], "umriss")+"\n"+poly([(1000,800),(2000,800),(2000,1600),(1000,1600)], "innenhof"))
svg("05_unregelmaessig_stuetzen_kern.svg", 2600, 1600,
    '<path id="umriss" fill="none" stroke="black" d="M0 0 H1800 L2600 400 V1600 H1500 V1350 H1000 V1600 H0 Z"/>\n'
    +"".join(f'<rect id="stuetze{i}" x="{x}" y="700" width="30" height="30"/>' for i, x in enumerate((500, 1100, 1900), 1))
    +'\n<rect id="kern" x="1200" y="40" width="300" height="500" fill="none" stroke="black"/>')
def dxf(name, items):
    out = [(0,"SECTION"),(2,"HEADER"),(9,"$INSUNITS"),(70,6),(0,"ENDSEC"),(0,"SECTION"),(2,"ENTITIES")]
    for layer, pts in items:
        out += [(0,"LWPOLYLINE"),(8,layer),(90,len(pts)),(70,1)]+[p for x, y in pts for p in ((10,x),(20,y))]
    out += [(0,"ENDSEC"),(0,"EOF")]
    (H/name).write_text("".join(f"{c}\n{v}\n" for c, v in out))
dxf("06_l_form.dxf", [("UMRISS", [(0,0),(22,0),(22,11),(11,11),(11,19),(0,19)]), ("STUETZE", [(5,5),(5.3,5),(5.3,5.3),(5,5.3)])])
