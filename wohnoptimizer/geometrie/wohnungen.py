"""Prüft Wohnungsumrisse, teilt sie auf und berechnet Flächen."""
from . import polygon as G
from . import aufteilung as A
from . import syntax as S
from .programm import DEFAULT_PROGRAM

def active_kinds(program):
    return {k for k, r in program["rooms"].items() if r.get("active", True) and k != "balkon"}|{"flur"}

def program_of(doc):
    p = doc.get("program") or {}
    out = {**DEFAULT_PROGRAM, **p, "rooms": {**DEFAULT_PROGRAM["rooms"], **p.get("rooms", {})}}
    out["syntax"] = S.complete(p.get("syntax") or DEFAULT_PROGRAM["syntax"], active_kinds(out))
    return out

def room_list(program, typ, note):
    out, lib = [], program["rooms"]
    for kind, n in typ["rooms"].items():
        if kind in ("flur","balkon") or n <= 0: continue
        if kind in lib and not lib[kind].get("active", True): continue
        if kind not in lib: note("fehler", f"Raumtyp {kind} fehlt in der Bibliothek."); continue
        r = lib[kind]
        for i in range(int(n)):
            out.append({**r, "kind": kind, "name": r["name"] + (f" {i+1}" if n > 1 else "")})
    return out

def check_program(program, note):
    for k, r in program["rooms"].items():
        if not 0 < r["min"] <= r["target"] <= r["max"] or r["minWidth"] <= 0 or r["minDepth"] <= 0:
            note("fehler", f"Raumbibliothek „{r['name']}“: es muss 0 < min ≤ Ziel ≤ max gelten, Maße größer 0.")
    for t in program["types"]:
        if not 0 < t["min"] <= t["target"] <= t["max"]:
            note("fehler", f"Wohnungstyp „{t['name']}“: es muss 0 < min ≤ Ziel ≤ max gelten.")
    if not 500 <= program["corridor"] <= 4000: note("fehler", "Flurbreite außerhalb 500–4000 mm.")

def analyze_apartments(doc, walls, inner, holes, obstacles, cores, res, note):
    program = program_of(doc)
    res["apartments"] = []
    broken = []
    check_program(program, lambda level, text: (broken.append(1), note(level, text)))
    for text in S.check(program["syntax"], active_kinds(program)): broken.append(1); note("fehler", text)
    apartments = doc.get("apartments", [])
    types = {t["id"]: t for t in program["types"]}
    facades = [e for ring in ([inner] if inner else []) + holes for e in G.edges(ring)]
    placed = []
    for a in apartments:
        i = a["id"]; typ = types.get(a["typeId"])
        err = lambda text: (note("fehler", f"Wohnung {i}: {text}", i), res["invalid"].append(i))
        p = G.clean(a["points"])
        if typ is None: err("Wohnungstyp existiert nicht mehr."); continue
        info = {"id": i, "typeId": typ["id"], "typeName": typ["name"], "rooms": [], "side": None, "area": None,
                "balcony": None, "points": p}
        res["apartments"].append(info)
        if len(p) < 3 or G.area(p) < 1e4 or G.self_intersections(p): err("Umriss ist ungültig."); continue
        info["area"] = G.area(p)/1e6
        if inner is None: err("ohne gültigen Gebäudeumriss nicht prüfbar."); continue
        bad = []
        if not G.contains(inner, p) or any(G.overlaps(p, h) for h in holes): bad.append("liegt nicht vollständig innerhalb der Außenwände.")
        bad += [f"überschneidet {n} {j}." for j, n, q in cores if G.overlaps(p, q)]
        bad += [f"überschneidet Wohnung {j}." for j, q in placed if G.overlaps(p, q)]
        for j, n, q in obstacles:
            if G.overlaps(p, q):
                if n in ("Sperrzone","Bestandskern","Bestandsschacht"): bad.append(f"überschneidet {n} {j}.")
                else: note("warnung", f"Wohnung {i}: {n} {j} liegt in der Wohnung und ist nicht von den Raumflächen abgezogen.", i)
        t = walls["wohnungstrennwand"]
        try:
            grown = G.offset(p, -(t-1))
            near = [j for j, q in placed if G.overlaps(grown, q) and not G.overlaps(p, q)]
            if near: note("warnung", f"Wohnung {i}: Abstand zu {', '.join(near)} ist kleiner als die Wohnungstrennwand ({t:g} mm).", i)
        except ValueError:
            note("warnung", f"Wohnung {i}: Trennwandabstand konnte nicht geprüft werden.", i)
        for w in res["walls"]:
            if G.overlaps(p, w["points"]): note("warnung", f"Wohnung {i}: gezeichnete Wand {w['id']} ragt in die Wohnung; sie wird bei der Aufteilung nicht berücksichtigt.", i)
        placed.append((i, p))
        for text in bad: err(text)
        if bad or broken: continue
        lib = program["rooms"]
        rooms = room_list(program, typ, note)
        flur = {**lib["flur"], "kind": "flur"}
        def split(entrance, edges):
            return A.subdivide(p, rooms, flur, program["corridor"], walls, facades, a.get("side", "auto"), a.get("depth"), entrance, edges)
        edges = program["syntax"]["edges"]
        info["rooms"], info["side"], problem = split(a.get("entrance"), edges)
        if problem:  # trotzdem darstellen, Abweichung benennen
            info["rooms"], info["side"], problem = split(a.get("entrance"), None)
            if not problem: note("warnung", f"Wohnung {i}: Raumsyntax wird nicht erfüllt.", i)
        if problem and a.get("entrance"):
            info["rooms"], info["side"], problem = split(None, None)
            note("warnung", f"Wohnung {i}: Wohnungsflur ist nicht mehr an den Eingang angeschlossen.", i)
        elif a.get("entrance") and A.facade_length(p, [a["entrance"]]) < 1000:
            note("warnung", f"Wohnung {i}: liegt nicht mehr an ihrer Erschließung.", i)
        if problem: err(problem); continue
        info["area"] = sum(r["area"] for r in info["rooms"])
        access = [q for _, n, q in cores if n == "Vorraum"] + [[tuple(v) for v in c] for c in doc.get("circulation", [])]
        info["entry"] = None
        if access:
            hall = next(r["points"] for r in info["rooms"] if r["kind"] == "flur")
            best = max((S.shared(hall, q, walls["trennwand_treppenraum"]+10) for q in access), key=lambda x: x[0])
            if best[0] >= S.DOOR: info["entry"] = {"at": best[1], "dir": best[2]}
            else: note("warnung", f"Wohnung {i}: Wohnungsflur grenzt nicht an Vorraum oder öffentlichen Flur.", i)
        info["balcony"] = int(typ["rooms"].get("balkon", 0)) * lib["balkon"]["target"]
        if not typ["min"] <= info["area"] <= typ["max"]:
            note("warnung", f"Wohnung {i}: Netto-Raumfläche {info['area']:.1f} m² liegt außerhalb {typ['min']:g}–{typ['max']:g} m².".replace(".", ",", 1), i)
        for r in info["rooms"]:
            issues = []
            if r["area"] < r["min"]-0.005: issues.append("Fläche unter Minimum")
            if r["area"] > r["max"]+0.005: issues.append("Fläche über Maximum")
            if r["width"] < r["minWidth"]-0.001: issues.append("zu schmal")
            if r["depth"] < r["minDepth"]-0.001: issues.append("zu geringe Tiefe")
            if r["window"] == "pflicht" and r["facade"] < A.WINDOW_EDGE/1000: issues.append("kein Fassadenanschluss für Pflichtfenster")
            r["issues"] = issues
            if issues: note("warnung", f"Wohnung {i}, {r['name']}: {', '.join(issues)}.", i)
    for c in doc.get("circulation", []):
        for j, q in placed:
            if G.overlaps([tuple(v) for v in c], q): note("fehler", f"Wohnung {j} überschneidet den Erschließungsflur.", j); res["invalid"].append(j)
    res["mix"] = [{"typeId": t["id"], "name": t["name"], "planned": t["count"],
                   "drawn": sum(a["typeId"] == t["id"] for a in apartments)} for t in program["types"]]
    ok = not any(a["id"] in res["invalid"] for a in apartments)
    res["areas"]["wohnungen_netto_m2"] = sum(a["area"] for a in res["apartments"]) if ok and not broken else None
    res["areas"]["balkon_m2"] = sum(a["balcony"] or 0 for a in res["apartments"]) if ok and not broken else None
