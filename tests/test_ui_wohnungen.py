import json, pathlib, threading, os, re
import pytest
sync = pytest.importorskip("playwright.sync_api")
from wohnoptimizer import server

B = pathlib.Path(__file__).parent.parent/"beispiele"

def test_apartment_workflow(tmp_path, monkeypatch):
    monkeypatch.setenv("WOHNOPTIMIZER_DB", str(tmp_path/"p.db"))
    s = server.create(); threading.Thread(target=s.serve_forever, daemon=True).start()
    with sync.sync_playwright() as p:
        br = p.chromium.launch(); pg = br.new_page(viewport={"width":1440,"height":900}); errs = []
        pg.set_default_timeout(8000)
        pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("dialog", lambda d: d.accept())
        pg.goto(f"http://127.0.0.1:{s.server_address[1]}/")
        pg.locator("input[accept='.svg,.dxf']").set_input_files(B/"01_rechteck.svg")
        pg.get_by_text("Keine Geometriefehler").wait_for()
        b = pg.locator("g[data-id='E1'] path").first.bounding_box()
        scale = b["width"]/24000
        at = lambda x, y: (b["x"]+x*scale, b["y"]+b["height"]-y*scale)
        def draw(type_id, x0, y0, x1, y1):
            pg.locator(".left .field", has_text="Typ für neue Wohnung").locator("select").select_option(type_id)
            pg.get_by_role("button", name="Wohnung", exact=True).click()
            pg.mouse.click(*at(x0, y0)); pg.mouse.click(*at(x1, y1))
        draw("T3", 365, 365, 8000, 12135)   # rastet an den Innenecken ein
        pg.locator("g[data-room='WE1-0']").wait_for()
        draw("T2", 8240, 365, 15000, 12135)
        pg.locator("g[data-room='WE2-0']").wait_for()
        assert pg.locator("g[data-room^='WE1-']").count() == 5
        assert pg.get_by_text("liegt nicht vollständig").count() == 0
        pg.locator("g[data-room='WE1-0']").click()
        pg.locator("table.room").get_by_text("Bauordnung").wait_for()
        area = lambda: pg.locator(".right tr", has_text="Netto-Raumfläche Wohnungen").inner_text()
        before = area()
        pg.locator(".right .field", has_text="Wohnungstyp").locator("select").select_option("T4")
        pg.wait_for_function("document.querySelectorAll(\"g[data-room^='WE1-']\").length === 7")
        pg.get_by_role("button", name="Rückgängig").click()
        pg.wait_for_function("document.querySelectorAll(\"g[data-room^='WE1-']\").length === 5")
        pg.locator("g[data-room='WE1-0']").click()
        for side in ("links", "oben", "auto"):
            pg.locator(".right .field", has_text="Fensterseite").locator("select").select_option(side)
        # Flurbreite ändert Flächen live
        f = pg.locator(".left .field", has_text="Flurbreite").locator("input"); f.fill("1500"); f.press("Enter")
        pg.wait_for_function("t => [...document.querySelectorAll('.right tr')].some(r => r.innerText.startsWith('Netto-Raumfläche Wohnungen') && !r.innerText.includes('–') && r.innerText !== t)", arg=before)
        # Raumbibliothek: eigener Raum; Wohnungstyp: Raum zuweisen, Vorlage kopieren
        pg.get_by_role("button", name="Raumbibliothek bearbeiten").click()
        pg.get_by_role("button", name="+ Eigener Raum").click()
        name = pg.locator(".grid tbody tr").last.locator("input[type=text], input:not([type])").first; name.fill("Hobbyraum"); name.press("Tab")
        pg.get_by_role("button", name="Schließen", exact=True).click()
        pg.get_by_role("button", name="Wohnungstypen bearbeiten").click()
        pg.locator(".types li", has_text="2-Zimmer").click()
        n = pg.locator(".types .field", has_text="Hobbyraum").locator("input"); n.fill("1"); n.press("Enter")
        c = pg.locator(".types .field", has_text="Geplante Anzahl").locator("input"); c.fill("3"); c.press("Enter")
        pg.get_by_role("button", name="Als eigene Vorlage kopieren").click()
        pg.get_by_role("button", name="Typ löschen").click()
        assert pg.locator(".types li").count() == 6
        pg.get_by_role("button", name="Schließen", exact=True).click()
        pg.locator("g[data-room^='WE2-']", has_text="Hobby").wait_for()
        pg.get_by_text("3 / 1").wait_for()
        pg.locator("g[data-room='WE1-0']").click(); pg.wait_for_timeout(300)
        if os.environ.get("SHOT"): pg.screenshot(path=os.environ["SHOT"])
        # speichern und laden
        pg.get_by_role("button", name="Speichern").click(); pg.get_by_text("Projekt gespeichert.").wait_for()
        pg.get_by_role("button", name="Neu").click()
        pg.get_by_role("button", name="Öffnen").click(); pg.get_by_role("button", name="Laden", exact=True).click()
        pg.locator("g[data-room='WE2-0']").wait_for()
        pg.locator("g[data-room='WE2-0']").click(); pg.get_by_role("button", name="Wohnung löschen").click()
        assert pg.locator("g[data-id='WE2']").count() == 0
        # Projektdatei aus Phase 1 (ohne Wohnungen und Programm)
        old = {"version":1,"name":"alt","meta":{},"wallThickness":{"aussenwand":365},"core":[],"walls":[],"calibrated":True,"unitSource":"mm",
               "elements":[{"id":"E1","points":[[0,0],[9000,0],[9000,9000],[0,9000]],"closed":True,"layer":"0","role":"umriss"}]}
        (tmp_path/"alt.json").write_text(json.dumps(old))
        pg.locator("input[accept='.json']").set_input_files(tmp_path/"alt.json")
        pg.get_by_text("9,00 × 9,00 m").wait_for()
        assert not errs, errs
        br.close()
    s.shutdown(); s.server_close()
