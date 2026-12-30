"""Einstiegspunkt für die Browser-Version (Pyodide): ein Aufruf = ein JSON-Text rein, ein JSON-Text raus."""
import json
from .api import api

def call(path, text):
    try:
        return json.dumps({"ok": api(path, json.loads(text or "{}"))})
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ZeroDivisionError) as ex:
        msg = str(ex) if isinstance(ex, ValueError) else f"Ungültige Daten ({type(ex).__name__}: {ex})"
        return json.dumps({"error": msg})
