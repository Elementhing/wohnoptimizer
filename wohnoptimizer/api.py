"""Funktionsverteiler zwischen Oberfläche und Engine (ohne Webserver, auch im Browser per Pyodide nutzbar)."""
from .geometrie.analyse import analyze, WALL_DEFAULTS
from .geometrie.bereinigen import join_open, remove_duplicates
from .geometrie.programm import DEFAULT_PROGRAM
from .generator import generate
from .io.importe import import_svg, import_dxf
from .io.export_svg import export_svg

def api(path, b):
    if path == "import":
        return (import_dxf if b["name"].lower().endswith(".dxf") else import_svg)(b["text"])
    if path == "generieren": return generate(b["doc"], b.get("settings"))
    if path == "analyse": return analyze(b["doc"])
    if path == "bereinigen":
        els, dup = remove_duplicates(b["elements"])
        els, closed = join_open(els, float(b.get("tolerance", 10)))
        return {"elements": els, "duplicates": dup, "closed": closed}
    if path == "export": return {"svg": export_svg(b["doc"], b.get("dimensions", True), b.get("labels", True))}
    if path in ("liste", "laden", "speichern", "loeschen"):
        from .projekt import speicher  # nur lokal (SQLite); im Browser übernimmt die Oberfläche das
    if path == "liste": return speicher.liste()
    if path == "laden": return speicher.laden(b["id"])
    if path == "speichern": return {"id": speicher.speichern(b["doc"], b.get("id"))}
    if path == "loeschen": speicher.loeschen(b["id"]); return {}
    if path == "defaults": return {"walls": WALL_DEFAULTS, "program": DEFAULT_PROGRAM}
    raise ValueError("Unbekannte Funktion.")
