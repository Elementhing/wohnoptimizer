import pathlib, json, threading, urllib.request, urllib.error
import pytest
from wohnoptimizer.geometrie import polygon as G
from wohnoptimizer.geometrie.analyse import analyze
from wohnoptimizer.geometrie.bereinigen import join_open, remove_duplicates
from wohnoptimizer.io.importe import import_svg, import_dxf
from wohnoptimizer.io.export_svg import export_svg, LAYERS
from wohnoptimizer.projekt import speicher
from wohnoptimizer import server

B = pathlib.Path(__file__).parent.parent/"beispiele"
FILES = sorted(p for p in B.iterdir() if p.suffix in (".svg", ".dxf"))
RECT = [[0,0],[10000,0],[10000,8000],[0,8000]]
def load(p): return (import_dxf if p.suffix == ".dxf" else import_svg)(p.read_text(encoding="utf-8"))
def doc(**k):
    d = {"name":"T","elements":[{"id":"E1","points":RECT,"closed":True,"layer":"0","role":"umriss"}],"core":[],"walls":[]}
    d.update(k); return d
def core(i, x, y, w=2000, h=2000): return {"id":i,"kind":"treppenraum","x":x,"y":y,"w":w,"h":h,"rot":0}
def errors(d): return [m for m in analyze(d)["messages"] if m["level"] == "fehler"]

@pytest.mark.parametrize("f", FILES, ids=lambda p: p.name)
def test_samples_import_analyse_export_roundtrip(f):
    d = doc(elements=load(f)["elements"])
    assert not errors(d)
    again = import_svg(export_svg(d))["elements"]
    outline = next(e for e in d["elements"] if e["role"] == "umriss")
    biggest = max((e for e in again if e["layer"] == "00_OUTLINE"), key=lambda e: G.area(e["points"]))
    assert G.area(biggest["points"]) == pytest.approx(G.area(outline["points"]), rel=1e-5)  # Maßstab bleibt

def test_known_dimensions():
    r = analyze(doc(elements=load(B/"01_rechteck.svg")["elements"]))
    assert r["areas"]["breite_m"] == pytest.approx(24) and r["areas"]["tiefe_m"] == pytest.approx(12.5)
    assert r["areas"]["innerhalb_aussenwand_m2"] == pytest.approx((24-.73)*(12.5-.73))
    r = analyze(doc(elements=load(B/"04_innenhof.svg")["elements"]))
    assert r["areas"]["innerhalb_aussenwand_m2"] == pytest.approx((30-.73)*(24-.73)-(10.73*8.73))

def test_core_validation():
    assert not errors(doc(core=[core("K1",3000,3000), core("K2",5000,3000)]))   # anliegend ist erlaubt
    assert errors(doc(core=[core("K1",3000,3000), core("K2",4000,3000)]))
    assert errors(doc(core=[core("K1",3000,3000), core("K2",3000,3000)]))       # deckungsgleich
    assert errors(doc(core=[core("K1",3000,3000,6000,500), core("K2",3000,3000,500,5000)]))  # Kreuzform
    assert errors(doc(core=[core("K1",500,500)]))
    assert analyze(doc(core=[core("K1",500,500)]))["areas"]["kern_m2"] is None
    with pytest.raises(ValueError): export_svg(doc(core=[core("K1",500,500)]))

def test_invalid_outlines():
    bow = [[0,0],[5000,5000],[5000,0],[0,5000]]
    thin = [[0,0],[10000,0],[10000,500],[0,500]]
    for pts in (bow, thin):
        assert errors(doc(elements=[{"id":"E1","points":pts,"closed":True,"layer":"0","role":"umriss"}]))
    assert errors(doc(elements=[]))

def seg(a, b): return {"id":"x","points":[list(a),list(b)],"closed":False,"layer":"0","role":"unbestimmt"}
def test_cleanup():
    lines = [seg(RECT[i], RECT[(i+1)%4]) for i in range(4)]
    els, dup = remove_duplicates(lines+[seg(RECT[1], RECT[0])])
    assert dup == 1
    out, closed = join_open(els)
    assert closed == 1 and len(out) == 1 and G.area(out[0]["points"]) == 80e6
    out, closed = join_open([seg((0,0),(100,0)), seg((100,0),(200,0)), seg((100,0),(100,100))])  # Verzweigung
    assert len(out) == 3 and closed == 0

def test_svg_features_and_safety():
    e = import_svg('<svg xmlns="http://www.w3.org/2000/svg"><g transform="translate(10,20) scale(2)"><path d="m0,0 h50 v30 h-50 z"/></g></svg>')["elements"][0]
    assert G.area(e["points"]) == 6000
    with pytest.raises(ValueError): import_svg('<!DOCTYPE s [<!ENTITY a "b">]><svg>&a;</svg>')
    with pytest.raises(ValueError): import_svg('<svg><path d="M0 0 Z 5 5"/></svg>')
    with pytest.raises(ValueError): import_dxf("kein dxf")

def test_dxf_units_and_bulge():
    assert G.area(load(B/"06_l_form.dxf")["elements"][0]["points"]) == pytest.approx(330e6)
    t = "0\nSECTION\n2\nENTITIES\n0\nLWPOLYLINE\n8\n0\n70\n1\n10\n0\n20\n0\n42\n1\n10\n2000\n20\n0\n42\n1\n0\nENDSEC\n0\nEOF\n"
    assert G.area(import_dxf(t)["elements"][0]["points"]) == pytest.approx(3.14159e6, rel=0.01)

def test_export_layers_and_escaping():
    s = export_svg(doc(name="<A&B>", core=[core("K1",3000,3000)]))
    assert all(f'id="{n}"' in s for n in LAYERS) and "&lt;A&amp;B&gt;" in s

def test_storage(tmp_path, monkeypatch):
    monkeypatch.setenv("WOHNOPTIMIZER_DB", str(tmp_path/"p.db"))
    i = speicher.speichern(doc()); assert speicher.laden(i) == doc()
    assert speicher.speichern(doc(name="Neu"), i) == i and speicher.liste()[0]["name"] == "Neu"
    speicher.loeschen(i); assert speicher.liste() == []

def test_server_requires_token():
    s = server.create(); threading.Thread(target=s.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{s.server_address[1]}/api/defaults"
    with pytest.raises(urllib.error.HTTPError): urllib.request.urlopen(urllib.request.Request(url, b"{}"))
    r = urllib.request.urlopen(urllib.request.Request(url, b"{}", {"X-Token": s.token}))
    assert json.load(r)["walls"]["aussenwand"] == 365
    s.shutdown(); s.server_close()
