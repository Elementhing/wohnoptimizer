import itertools
import pytest
from wohnoptimizer.geometrie import polygon as G
from wohnoptimizer.geometrie.analyse import analyze
from wohnoptimizer.geometrie.programm import DEFAULT_PROGRAM, TYPES
from wohnoptimizer.io.export_svg import export_svg

def rect(x0, y0, x1, y1): return [[x0,y0],[x1,y0],[x1,y1],[x0,y1]]
def doc(*apts, outline=rect(0,0,30000,14000), **k):
    return {"name":"T","elements":[{"id":"E1","points":outline,"closed":True,"layer":"0","role":"umriss"}],
            "core":[], "walls":[], "apartments":list(apts), **k}
def apt(i, t, pts, **k): return {"id":i,"typeId":t,"points":pts,"side":"auto","depth":None,**k}
SIZES = {"T1":(5000,7000),"T2":(7500,7500),"T3":(9500,8000),"T4":(12000,8500),"T5":(14000,9000),"T6":(16000,9500)}
def errors(r): return [m["text"] for m in r["messages"] if m["level"] == "fehler"]

@pytest.mark.parametrize("t", list(SIZES))
@pytest.mark.parametrize("side", ["unten","oben","links","rechts"])
def test_subdivision_is_geometrically_valid(t, side):
    w, h = SIZES[t]
    if side in ("links","rechts"): w, h = h, w
    p = rect(365, 365, 365+w, 365+h)
    r = analyze(doc(apt("WE1", t, p, side=side), outline=rect(0,0,30000,20000)))
    assert not errors(r), errors(r)
    rooms = r["apartments"][0]["rooms"]
    expected = sum(TYPES[int(t[1])-1]["rooms"].values()) + 1  # plus Flur
    assert len(rooms) == expected
    for room in rooms: assert G.contains([tuple(q) for q in p], room["points"])
    for a, b in itertools.combinations(rooms, 2): assert not G.overlaps(a["points"], b["points"])
    assert sum(x["area"] for x in rooms) < w*h/1e6

def test_facade_side_and_windows():
    r = analyze(doc(apt("WE1","T3", rect(365,13635-8000,9865,13635))))  # an der Nordfassade
    a = r["apartments"][0]
    assert a["side"] == "oben"
    assert all(x["facade"] > 0.6 for x in a["rooms"] if x["window"] == "pflicht")
    r = analyze(doc(apt("WE1","T2", rect(5000,3000,12500,10500))))  # ohne Fassade
    assert any("Pflichtfenster" in m["text"] for m in r["messages"])

def test_deterministic_and_net_area():
    d = doc(apt("WE1","T1", rect(365,365,5365,7365)))
    a = analyze(d); assert a == analyze(d)
    walls_area = 35 - a["apartments"][0]["area"]
    assert 0.5 < walls_area < 3 and a["areas"]["wohnungen_netto_m2"] == pytest.approx(a["apartments"][0]["area"])

def test_angled_convex_and_concave():
    slanted = [[365,365],[9000,365],[7000,8000],[365,8000]]
    r = analyze(doc(apt("WE1","T2", slanted)))
    rooms = r["apartments"][0]["rooms"]
    assert rooms and all(G.contains([tuple(q) for q in slanted], x["points"]) for x in rooms)
    l_shape = [[365,365],[9000,365],[9000,4000],[5000,4000],[5000,8000],[365,8000]]   # L: wird in Hauptteil + Anbau zerlegt
    r = analyze(doc(apt("WE1","T2", l_shape)))
    assert not errors(r) and r["apartments"][0]["rooms"]
    u_shape = [[365,365],[9000,365],[9000,8000],[6500,8000],[6500,4000],[2800,4000],[2800,8000],[365,8000]]
    r = analyze(doc(apt("WE1","T2", u_shape)))
    assert any("L-förmige" in t for t in errors(r)) and r["areas"]["wohnungen_netto_m2"] is None

def test_conflicts():
    a, b = apt("WE1","T1", rect(365,365,5365,7365)), apt("WE2","T1", rect(4000,365,9000,7365))
    assert any("überschneidet Wohnung" in t for t in errors(analyze(doc(a, b))))
    touching = apt("WE2","T1", rect(5365,365,10365,7365))
    assert any("Wohnungstrennwand" in m["text"] for m in analyze(doc(a, touching))["messages"])
    spaced = apt("WE2","T1", rect(5605,365,10605,7365))
    assert not any("Wohnungstrennwand" in m["text"] for m in analyze(doc(a, spaced))["messages"])
    k = {"id":"K1","kind":"treppenraum","x":3000,"y":3000,"w":2000,"h":2000,"rot":0}
    assert errors(analyze(doc(a, core=[k])))
    assert errors(analyze(doc(apt("WE1","T1", rect(0,0,5000,7000)))))
    with pytest.raises(ValueError): export_svg(doc(a, b))

def test_too_small_is_reported_not_invented():
    r = analyze(doc(apt("WE1","T6", rect(365,365,4000,3500))))
    assert errors(r) or any(m["level"] == "warnung" for m in r["messages"])
    r = analyze(doc(apt("WE1","T3", rect(365,365,9000,1900))))
    assert errors(r) and not r["apartments"][0]["rooms"]

def test_program_validation_mix_and_export():
    import copy
    prog = copy.deepcopy(DEFAULT_PROGRAM); prog["rooms"]["bad"]["min"] = 20
    a = apt("WE1","T3", rect(365,365,9865,8365))
    assert errors(analyze(doc(a, program=prog)))
    prog = copy.deepcopy(DEFAULT_PROGRAM); prog["types"][2]["count"] = 4
    prog["rooms"]["x1"] = {**prog["rooms"]["abstell"], "name":"Hobbyraum"}; prog["types"][2]["rooms"]["x1"] = 1
    r = analyze(doc(a, program=prog))
    assert r["mix"][2] == {"typeId":"T3","name":"3-Zimmer-Wohnung","planned":4,"drawn":1}
    s = export_svg(doc(a, program=prog))
    assert "Hobbyraum" in s and "WE1 · 3-Zimmer-Wohnung" in s
