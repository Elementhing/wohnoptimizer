"""Ende-zu-Ende-Test der Oberfläche (nur wenn Playwright installiert ist)."""
import pathlib, threading, os, json
import pytest
sync = pytest.importorskip("playwright.sync_api")
from wohnoptimizer import server

B = pathlib.Path(__file__).parent.parent/"beispiele"

def test_workflow(tmp_path, monkeypatch):
    monkeypatch.setenv("WOHNOPTIMIZER_DB", str(tmp_path/"p.db"))
    s = server.create(); threading.Thread(target=s.serve_forever, daemon=True).start()
    with sync.sync_playwright() as p:
        br = p.chromium.launch(); pg = br.new_page(viewport={"width":1440,"height":900}); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("dialog", lambda d: d.accept())
        pg.goto(f"http://127.0.0.1:{s.server_address[1]}/")
        pg.locator("input[accept='.svg,.dxf']").set_input_files(B/"05_unregelmaessig_stuetzen_kern.svg")
        pg.get_by_text("Keine Geometriefehler").wait_for()
        # Maßstab: Unterkante (18+... m) zweimal anklicken, Länge vorgeben
        pg.get_by_role("button", name="Maßstab").click()
        box = pg.locator("g[data-id='E1'] path").first.bounding_box()
        pg.mouse.click(box["x"], box["y"]+box["height"]); pg.mouse.click(box["x"]+box["width"]*10/26, box["y"]+box["height"])
        pg.locator(".banner input").fill("10"); pg.get_by_role("button", name="Übernehmen", exact=True).click()
        pg.get_by_text("26,00 × 16,00 m").wait_for()
        # Kern kommt aus dem Generator bzw. Projektdaten; Bearbeiten bleibt möglich
        assert pg.get_by_role("button", name="+ Treppenraum").count() == 0
        with pg.expect_download() as d:
            pg.locator("summary", has_text="Export").click(); pg.get_by_role("button", name="Projektdaten als JSON").click()
        data = json.loads(pathlib.Path(d.value.path()).read_text(encoding="utf-8"))
        data["core"] = [{"id":"K1","kind":"treppenraum","x":9200,"y":8000,"w":2750,"h":5000,"rot":0},
                        {"id":"K2","kind":"aufzug","x":16000,"y":8000,"w":1800,"h":2100,"rot":0}]
        (tmp_path/"k.json").write_text(json.dumps(data))
        pg.locator("input[accept='.json']").set_input_files(tmp_path/"k.json")
        k = pg.locator("g[data-id='K1']"); k.wait_for(); pg.wait_for_timeout(500); a = k.bounding_box()
        mid = lambda sel: (lambda b: b["x"]+b["width"]/2)(pg.locator(sel).first.bounding_box())
        rel = lambda: mid("g[data-id='K1']")-mid("g[data-id='E1'] path")
        r0 = rel()
        cx, cy = a["x"]+a["width"]/2, a["y"]+a["height"]/2
        pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx-60, cy, steps=5); pg.mouse.up()
        assert rel() < r0-40
        pg.get_by_role("button", name="Rückgängig").click(); assert abs(rel()-r0) < 2
        pg.get_by_role("button", name="Wiederholen").click(); assert rel() < r0-40
        pg.get_by_text("Wanddicken (mm)").click(); pg.get_by_role("button", name="Wand", exact=True).click()
        box = pg.locator("g[data-id='E1'] path").first.bounding_box()
        y = box["y"]+box["height"]*0.8
        pg.mouse.click(box["x"]+60, y); pg.mouse.click(box["x"]+200, y); pg.keyboard.press("Escape")
        pg.locator("path[data-id='W1']").wait_for()
        pg.wait_for_timeout(500)
        pg.get_by_role("button", name="Speichern").click(); pg.get_by_text("Projekt gespeichert.").wait_for()
        pg.get_by_role("button", name="Neu").click(); assert k.count() == 0
        pg.get_by_role("button", name="Öffnen").click(); pg.get_by_role("button", name="Laden", exact=True).click(); k.wait_for()
        pg.get_by_text("Keine Geometriefehler").wait_for()
        with pg.expect_download() as d: pg.get_by_role("button", name="SVG exportieren").click()
        assert "01_CORE" in pathlib.Path(d.value.path()).read_text(encoding="utf-8")
        pg.locator("input[accept='.svg,.dxf']").set_input_files(B/"06_l_form.dxf"); pg.get_by_text("22,00 × 19,00 m").wait_for()
        # Kalibrierung ändert den Maßstab tatsächlich
        pg.get_by_role("button", name="Maßstab").click(); pg.wait_for_timeout(200)
        b = pg.locator("g[data-id='E1'] path").first.bounding_box()
        pg.mouse.click(b["x"], b["y"]+b["height"]); pg.mouse.click(b["x"]+b["width"], b["y"]+b["height"])
        pg.locator(".banner input").fill("44"); pg.get_by_role("button", name="Übernehmen", exact=True).click()
        pg.get_by_text("44,00 × 38,00 m").wait_for()
        # Sperrzone und Stütze zeichnen
        items = pg.locator(".elements li"); n = items.count()
        for i, name in enumerate(("Sperrzone", "Stütze")):
            pg.get_by_role("button", name=name, exact=True).click()
            b = pg.locator("g[data-id='E1'] path").first.bounding_box()
            x = b["x"]+40+i*60; y = b["y"]+b["height"]-80
            pg.mouse.click(x, y); pg.mouse.click(x+30, y+30); assert items.count() == n+i+1
        pg.get_by_role("button", name="Auswahl").click()
        pg.get_by_role("button", name="Linien schließen und Duplikate entfernen").click(); pg.get_by_text("doppelte Linie").wait_for()
        # Kern drehen, sperren, löschen
        pg.locator("input[accept='.json']").set_input_files(tmp_path/"k.json")
        pg.locator("g[data-id='K2']").click()
        w = pg.locator(".right .field", has_text="Drehung").locator("input")
        pg.get_by_role("button", name="90° drehen").click(); assert w.input_value() == "90"
        pg.get_by_label("Gesperrt").check(); assert pg.get_by_role("button", name="Löschen", exact=True).is_disabled()
        pg.get_by_label("Gesperrt").uncheck(); pg.get_by_role("button", name="Löschen", exact=True).click()
        assert pg.locator("g[data-id='K2']").count() == 0
        # JSON-Rundlauf und Duplizieren
        with pg.expect_download() as d: pg.get_by_role("button", name="Projektdaten als JSON").click()
        js = tmp_path/"p.json"; js.write_bytes(pathlib.Path(d.value.path()).read_bytes())
        pg.get_by_role("button", name="Neu").click()
        pg.locator("input[accept='.json']").set_input_files(js); pg.locator("g[data-id='K1']").wait_for()
        pg.get_by_role("button", name="Speichern").click(); pg.get_by_text("Projekt gespeichert.").wait_for()
        pg.get_by_role("button", name="Duplizieren", exact=True).click(); pg.get_by_role("button", name="Öffnen").click()
        pg.get_by_text("(Kopie)").wait_for()
        assert not errs, errs
        br.close()
    s.shutdown(); s.server_close()
