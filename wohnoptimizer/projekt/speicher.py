"""Projektverwaltung in SQLite."""
import json, os, sqlite3, pathlib
from contextlib import closing

def db_path():
    return pathlib.Path(os.environ.get("WOHNOPTIMIZER_DB") or pathlib.Path.home()/".wohnoptimizer"/"projekte.db")

def _db():
    p = db_path(); p.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE IF NOT EXISTS projekte(id INTEGER PRIMARY KEY, name TEXT NOT NULL, daten TEXT NOT NULL, geaendert TEXT DEFAULT CURRENT_TIMESTAMP)")
    return c

def liste():
    with closing(_db()) as c:
        return [{"id": i, "name": n, "geaendert": g} for i, n, g in c.execute("SELECT id,name,geaendert FROM projekte ORDER BY geaendert DESC, id DESC")]

def laden(pid):
    with closing(_db()) as c:
        r = c.execute("SELECT daten FROM projekte WHERE id=?", (pid,)).fetchone()
    if not r: raise ValueError("Projekt nicht gefunden.")
    return json.loads(r[0])

def speichern(doc, pid=None):
    data, name = json.dumps(doc, ensure_ascii=False), doc.get("name") or "Unbenannt"
    with closing(_db()) as c, c:
        if pid and c.execute("UPDATE projekte SET name=?,daten=?,geaendert=CURRENT_TIMESTAMP WHERE id=?", (name, data, pid)).rowcount:
            return pid
        return c.execute("INSERT INTO projekte(name,daten) VALUES(?,?)", (name, data)).lastrowid

def loeschen(pid):
    with closing(_db()) as c, c: c.execute("DELETE FROM projekte WHERE id=?", (pid,))
