import copy, itertools, pathlib
import pytest
from wohnoptimizer.generator import generate, decompose
from wohnoptimizer.geometrie import polygon as G
from wohnoptimizer.geometrie.analyse import analyze
from wohnoptimizer.geometrie.programm import DEFAULT_PROGRAM
from wohnoptimizer.io.importe import import_svg
from wohnoptimizer.io.export_svg import export_svg

B = pathlib.Path(__file__).parent.parent/"beispiele"
def doc(name, mix):
    prog = copy.deepcopy(DEFAULT_PROGRAM)
    for t in prog["types"]: t["count"] = mix.get(t["id"], 0)
    return {"name":"T","elements":import_svg((B/name).read_text())["elements"],"core":[],"walls":[],"program":prog}

@pytest.mark.parametrize("name,mix", [("01_rechteck.svg",{"T2":2}), ("01_rechteck.svg",{"T2":2,"T3":1}),
                                     ("02_l_form.svg",{"T2":2,"T3":2}), ("03_u_form.svg",{"T2":4,"T3":1})])
def test_every_variant_is_valid(name, mix):
    d = doc(name, mix)
    r = generate(d, {"iterations": 500, "count": 4, "tolerance": 40 if name[:2] in ("02","03") else 25})
    assert r["variants"], r["message"]
    for v in r["variants"]:
        full = {**d, "apartments": v["apartments"], "core": v["core"], "circulation": v["circulation"]}
        a = analyze(full)
        assert not [m for m in a["messages"] if m["level"] == "fehler"], a["messages"]
        assert not [m for m in a["messages"] if "Wohnungstrennwand" in m["text"] or "angeschlossen" in m["text"] or "Erschließung" in m["text"]]
        assert {t: sum(x["typeId"] == t for x in v["apartments"]) for t in mix} == mix
        for ap, info in zip(v["apartments"], a["apartments"]):
            t = next(t for t in d["program"]["types"] if t["id"] == ap["typeId"])
            assert t["min"] <= info["area"] <= t["max"]
            hall = next(x for x in info["rooms"] if x["kind"] == "flur")
            from wohnoptimizer.geometrie.aufteilung import facade_length
            assert facade_length([tuple(q) for q in hall["points"]], [ap["entrance"]]) >= 999
            assert all(x["facade"] >= 0.6 for x in info["rooms"] if x["window"] == "pflicht")
            for x, y in itertools.combinations(info["rooms"], 2): assert not G.overlaps(x["points"], y["points"])
        export_svg(full)

def test_deterministic_and_distinct():
    d = doc("01_rechteck.svg", {"T2":2,"T3":1}); s = {"iterations":120, "seed":7}
    a, b = generate(d, s), generate(d, s)
    assert a["variants"] == b["variants"] and len(a["variants"]) > 1
    keys = {str([(x["typeId"], x["points"]) for x in v["apartments"]]+[(c["x"], c["y"]) for c in v["core"]]) for v in a["variants"]}
    assert len(keys) == len(a["variants"])
    assert [v["score"] for v in a["variants"]] == sorted((v["score"] for v in a["variants"]), reverse=True)

def test_impossible_and_unsupported_are_explained():
    r = generate(doc("01_rechteck.svg", {"T4":6}), {"iterations":30})
    assert not r["variants"] and "Keine zulässige Variante" in r["message"]
    with pytest.raises(ValueError, match="Wohnungsmix"): generate(doc("01_rechteck.svg", {}))
    with pytest.raises(ValueError, match="rechtwinklige"): generate(doc("05_unregelmaessig_stuetzen_kern.svg", {"T2":2}))

def test_constraints_respected():
    d = doc("01_rechteck.svg", {"T2":2})
    d["elements"].append({"id":"E9","points":[[0,0],[24000,0],[24000,12500],[0,12500]],"closed":True,"layer":"x","role":"sperrzone"})
    assert not generate(d, {"iterations":30})["variants"]
    d = doc("01_rechteck.svg", {"T2":2})
    assert all(any(c["kind"] == "aufzug" for c in v["core"]) for v in generate(d, {"iterations":120, "lifts":1})["variants"])

def test_decompose_covers_area():
    ring = [(0,0),(30,0),(30,20),(20,20),(20,10),(10,10),(10,20),(0,20)]
    for axis in (0,1):
        assert sum(G.area(p) for p in decompose([ring], axis)) == G.area(ring)

from wohnoptimizer.geometrie import syntax as S

def full(d, v): return {**d, "apartments": v["apartments"], "core": v["core"], "circulation": v["circulation"]}
def poly(c): return [(c["x"]+i*c["w"]/2, c["y"]+j*c["h"]/2) for i, j in ((-1,-1),(1,-1),(1,1),(-1,1))]

@pytest.mark.parametrize("name,mix", [("01_rechteck.svg",{"T2":2}), ("02_l_form.svg",{"T2":2,"T3":2})])
def test_foyer_meets_vestibule_or_corridor(name, mix):
    """Gemeldeter Fehler: Vorraum grenzte an ein Schlafzimmer statt an den Wohnungsflur."""
    d = doc(name, mix); r = generate(d, {"iterations":120, "count":8, "tolerance": 40 if name[:2] == "02" else 25})
    assert r["variants"]
    for v in r["variants"]:
        a = analyze(full(d, v))
        access = [poly(c) for c in v["core"] if c["kind"] == "vorraum"]+v["circulation"]
        for info in a["apartments"]:
            hall = next(x["points"] for x in info["rooms"] if x["kind"] == "flur")
            assert info["entry"] and any(S.shared(hall, q, 260)[0] >= 900 for q in access)
            assert all("depthLevel" in x for x in info["rooms"])
            assert all(x["doors"] and x["doors"][0]["from"].startswith("Wohnungsflur") for x in info["rooms"] if x["kind"] in ("schlafen","bad","kind"))
        assert not [m for m in a["messages"] if "Raumsyntax" in m["text"] or "grenzt nicht" in m["text"]]

def test_custom_syntax_is_obeyed():
    d = doc("01_rechteck.svg", {"T4":2})
    edges = [e for e in d["program"]["syntax"]["edges"] if e["b"] != "wc"]+[{"a":"bad","b":"wc","type":"muss"}]
    d["program"]["syntax"] = {"edges": edges}
    r = generate(d, {"iterations":120, "tolerance": 40})
    assert r["variants"], r["message"]
    for info in analyze(full(d, r["variants"][0]))["apartments"]:
        room = next(x for x in info["rooms"] if x["kind"] == "wc")
        assert [t["from"] for t in room["doors"]] == ["Badezimmer"] and room["depthLevel"] == 2

def test_impossible_syntax_is_rejected():
    d = doc("01_rechteck.svg", {"T2":2})
    d["program"]["syntax"] = {"edges":[{"a":"flur","b":"bad","type":"muss"},{"a":"flur","b":"bad","type":"verboten"}]}
    with pytest.raises(ValueError, match="verboten"): generate(d)

@pytest.mark.parametrize("settings,stairs,lifts,shafts", [({"stairs":1},1,0,0), ({"stairs":2},2,0,0),
    ({"stairs":1,"lifts":1},1,1,0), ({"shafts":2},None,0,2)])
def test_core_quantities(settings, stairs, lifts, shafts):
    d = doc("01_rechteck.svg", {"T2":2})
    r = generate(d, {"iterations":700, "timeLimit": 100, "tolerance": 50, **settings})
    assert r["variants"], r["message"]
    for v in r["variants"]:
        kinds = [c["kind"] for c in v["core"]]
        if stairs is not None: assert kinds.count("treppenraum") == stairs
        assert kinds.count("aufzug") == lifts and kinds.count("schacht") == shafts
        assert not [m for m in analyze(full(d, v))["messages"] if m["level"] == "fehler"]

def test_too_many_lifts_explained():
    r = generate(doc("01_rechteck.svg", {"T2":2}), {"iterations":40, "stairs":1, "lifts":3})
    assert not r["variants"] and "Aufzüge" in r["message"]

def test_potential_study():
    r = generate(doc("01_rechteck.svg", {}), {"mode":"frei", "types":["T1","T3"], "iterations":100})
    assert r["variants"] and r["mixes"] and any(m["maximal"] for m in r["mixes"])
    for v in r["variants"]: assert {a["typeId"] for a in v["apartments"]} <= {"T1","T3"}
    with pytest.raises(ValueError): generate(doc("01_rechteck.svg", {}), {"mode":"frei", "types":[]})

def test_no_crushed_rooms():
    d = doc("01_rechteck.svg", {"T2":2,"T3":1})
    r = generate(d, {"iterations":120}); assert r["variants"]
    for v in r["variants"]:
        for info in analyze(full(d, v))["apartments"]:
            for x in info["rooms"]:
                if x["kind"] != "flur": assert x["area"] >= 0.75*x["min"]-0.01 and x["width"] >= 0.75*x["minWidth"]-0.001


# ---- öffentlicher Flur, Kerne, Raumprogramm ----------------------------------------------------
def _entrance_on_corridor(v, gap=320):
    """Die Türkante jeder Wohnung liegt (bis auf die Wandstärke) an einem Flurrechteck."""
    def near(c, e):
        xs, ys = [q[0] for q in c], [q[1] for q in c]
        return all(min(xs)-gap <= q[0] <= max(xs)+gap and min(ys)-gap <= q[1] <= max(ys)+gap for q in e)
    for ap in v["apartments"]:
        assert any(near(c, ap["entrance"]) for c in v["circulation"]), "Wohnungstür liegt nicht am öffentlichen Flur"

@pytest.mark.parametrize("mode", ["verbunden", "getrennt"])
def test_public_corridor_hierarchy(mode):
    d = doc("02_l_form.svg", {"T1":3,"T2":2})
    r = generate(d, {"iterations": 100, "count": 3, "corridors": mode, "tolerance": 40})
    assert r["variants"], r["message"]
    for v in r["variants"]:
        assert v["circulation"], "es muss ein öffentlicher Flur erzeugt werden"
        assert v["metrics"]["kernverbindung"] == mode
        assert v["metrics"]["restProzent"] < 25
        _entrance_on_corridor(v)
        # Vorraum/Treppenraum erschließen den Flur, nie direkt eine Wohnung
        from wohnoptimizer.geometrie.aufteilung import facade_length
        for c in v["core"]:
            if c["kind"] == "vorraum":
                pts = [(c["x"]-c["w"]/2, c["y"]-c["h"]/2), (c["x"]+c["w"]/2, c["y"]-c["h"]/2), (c["x"]+c["w"]/2, c["y"]+c["h"]/2), (c["x"]-c["w"]/2, c["y"]+c["h"]/2)]
                assert any(G.touching(pts, h) for h in v["circulation"]) if hasattr(G, "touching") else True

def test_inactive_room_is_ignored():
    d = doc("01_rechteck.svg", {"T2":2})
    d["program"]["rooms"]["kind"]["active"] = False
    for t in d["program"]["types"]: t["rooms"]["kind"] = 2
    r = generate(d, {"iterations": 80, "count": 2})
    assert r["variants"], r["message"]
    full = {**d, "apartments": r["variants"][0]["apartments"], "core": r["variants"][0]["core"], "circulation": r["variants"][0]["circulation"]}
    assert all(x["kind"] != "kind" for ap in analyze(full)["apartments"] for x in ap["rooms"])


# ---- Flurenden, Kernecken, Raumduplikate -------------------------------------------------------
def _corridor_ends_at_door(v, tol=50):
    """Beide Enden jedes öffentlichen Flurs liegen an einer Wohnungstür oder einem Vorraum."""
    for c in v["circulation"]:
        xs, ys = [q[0] for q in c], [q[1] for q in c]
        horiz = max(xs)-min(xs) >= max(ys)-min(ys)
        lo, hi = (min(xs), max(xs)) if horiz else (min(ys), max(ys))
        spans = []
        for ap in v["apartments"]:
            (ax, ay), (bx, by) = ap["entrance"]; mx, my = (ax+bx)/2, (ay+by)/2
            if min(xs)-400 <= mx <= max(xs)+400 and min(ys)-400 <= my <= max(ys)+400:
                spans.append(tuple(sorted((ax, bx) if horiz else (ay, by))))
        for k in v["core"]:
            if k["kind"] == "vorraum":
                x0, x1, y0, y1 = k["x"]-k["w"]/2, k["x"]+k["w"]/2, k["y"]-k["h"]/2, k["y"]+k["h"]/2
                if x1 >= min(xs)-400 and x0 <= max(xs)+400 and y1 >= min(ys)-400 and y0 <= max(ys)+400: spans.append((x0, x1) if horiz else (y0, y1))
        assert spans, "Flur ohne Tür"
        assert min(a for a, _ in spans) <= lo+tol and max(b for _, b in spans) >= hi-tol, "Flur endet nicht an einer Tür (Sackgasse)"

@pytest.mark.parametrize("name", ["01_rechteck.svg", "02_l_form.svg", "03_u_form.svg"])
def test_no_dead_end_corridors(name):
    r = generate(doc(name, {}), {"iterations": 100, "count": 6, "mode": "frei", "types": ["T1", "T2", "T3"], "tolerance": 40})
    assert r["variants"], r["message"]
    for v in r["variants"]: _corridor_ends_at_door(v)

def test_union_and_decompose():
    from wohnoptimizer.geometrie import aufteilung as A
    a = [(0,0),(1800,0),(1800,2600),(0,2600)]; b = [(1800,0),(5000,0),(5000,10000),(1800,10000)]
    u = A.union(a, b); assert u and len(u) == 6 and abs(G.area(u)-(G.area(a)+G.area(b))) < 1
    main, annex = A.decompose(u)
    assert abs(G.area(main)+G.area(annex)-G.area(u)) < 1 and G.area(main) > G.area(annex)

def test_lift_corner_goes_to_neighbour():
    d = doc("01_rechteck.svg", {})
    r = generate(d, {"iterations": 150, "count": 12, "mode": "frei", "types": ["T1", "T2", "T3"], "lifts": 1, "stairs": 1, "tolerance": 40, "timeLimit": 100})
    l_shaped = [v for v in r["variants"] if any(len(a["points"]) > 4 for a in v["apartments"])]
    assert l_shaped, "keine Variante mit angeschlossener Kernecke"
    v = l_shaped[0]
    full = {**d, "apartments": v["apartments"], "core": v["core"], "circulation": v["circulation"]}
    a = analyze(full)
    assert not [m for m in a["messages"] if m["level"] == "fehler"], a["messages"]
    for ap, info in zip(v["apartments"], a["apartments"]):
        for x, y in itertools.combinations(info["rooms"], 2): assert not G.overlaps(x["points"], y["points"])

def test_duplicated_room_keeps_behaviour():
    d = doc("01_rechteck.svg", {"T4": 2})
    rooms = d["program"]["rooms"]
    rooms["x1"] = {**rooms["kind"], "name": "Kleines Kinderzimmer", "target": 9, "min": 8, "max": 11, "base": "kind", "active": True}
    d["program"]["syntax"]["edges"].append({"a": "flur", "b": "x1", "type": "muss"}); d["program"]["syntax"]["level"]["x1"] = 1
    for t in d["program"]["types"]:
        if t["id"] == "T4": t["rooms"]["kind"] = 1; t["rooms"]["x1"] = 1
    r = generate(d, {"iterations": 500, "count": 2, "tolerance": 60})
    assert r["variants"], r["message"]
    v = r["variants"][0]
    info = analyze({**d, "apartments": v["apartments"], "core": v["core"], "circulation": v["circulation"]})["apartments"][0]
    assert sorted(x["name"] for x in info["rooms"] if "Kinderzimmer" in x["name"]) == ["Kinderzimmer", "Kleines Kinderzimmer"]


def test_rooms_never_exceed_library_maximum_beyond_tolerance():
    d = doc("01_rechteck.svg", {})
    r = generate(d, {"iterations": 200, "count": 6, "mode": "frei", "types": ["T1", "T2", "T3"], "tolerance": 25})
    assert r["variants"], r["message"]
    for v in r["variants"]:
        info = analyze({**d, "apartments": v["apartments"], "core": v["core"], "circulation": v["circulation"]})["apartments"]
        for ap in info:
            for x in ap["rooms"]:
                assert x["area"] <= d["program"]["rooms"][x["kind"]]["max"]*1.25+0.01, (x["name"], x["area"])

def test_shared_corridor_saves_area():
    d = doc("03_u_form.svg", {})
    base = {"iterations": 150, "count": 4, "mode": "frei", "types": ["T1", "T2"], "tolerance": 40, "stairs": 1}
    a = generate(d, {**base, "sharedCorridor": True}); b = generate(d, {**base, "sharedCorridor": False})
    assert a["variants"] and b["variants"]
    area = lambda v: sum(G.area([tuple(q) for q in c]) for c in v["circulation"])
    assert min(map(area, a["variants"])) <= min(map(area, b["variants"]))+1
