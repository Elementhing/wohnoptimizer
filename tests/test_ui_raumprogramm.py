import pathlib, threading, os
import pytest
sync = pytest.importorskip("playwright.sync_api")
from wohnoptimizer import server

B = pathlib.Path(__file__).parent.parent/"beispiele"

def test_tick_rooms_levels_threads(tmp_path, monkeypatch):
    monkeypatch.setenv("WOHNOPTIMIZER_DB", str(tmp_path/"p.db"))
    s = server.create(); threading.Thread(target=s.serve_forever, daemon=True).start()
    with sync.sync_playwright() as p:
        br = p.chromium.launch(); pg = br.new_page(viewport={"width":1500,"height":1000}); errs = []
        pg.set_default_timeout(60000); pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(f"http://127.0.0.1:{s.server_address[1]}/")
        pg.locator("input[accept='.svg,.dxf']").set_input_files(B/"01_rechteck.svg")
        pg.get_by_text("Keine Geometriefehler").wait_for()
        # Kinderzimmer abwählen
        pg.get_by_role("button", name="Raumbibliothek bearbeiten").click()
        box = pg.get_by_label("Berücksichtigen: Kinderzimmer"); assert box.is_checked(); box.uncheck()
        pg.get_by_role("button", name="Schließen", exact=True).click()
        pg.get_by_role("button", name="Wohnungstypen bearbeiten").click()
        assert pg.locator(".types .field", has_text="Kinderzimmer").count() == 0
        pg.get_by_role("button", name="Schließen", exact=True).click()
        # Syntax: Knoten folgen dem Raumprogramm
        pg.get_by_role("button", name="Raumsyntax bearbeiten").click()
        assert pg.locator("[data-knot='kind']").count() == 0 and pg.locator("[data-knot='bad']").count() == 1
        # Ebene anlegen, Raum dorthin verschieben
        pg.get_by_role("button", name="+ Ebene").click(); assert pg.locator("[data-band]").count() == 4
        pg.get_by_label("Ebene Badezimmer").select_option("3")
        assert pg.locator("[data-band='3']").count() == 1
        pg.get_by_text("Hinweise zur Raumsyntax").wait_for()    # Bad auf Ebene 3 ohne Faden von Ebene 2
        # Beziehung in der Tabelle ändern: Faden "flur → bad" nach Soll
        row = pg.locator("[data-table=threads] tr", has=pg.locator("select[aria-label$='Art']")).filter(has=pg.locator("option:checked", has_text="Badezimmer")).first
        row.locator("select").nth(1).select_option("verboten")
        assert pg.locator("[data-thread='flur-bad']").count() == 1
        # Ebene löschen
        pg.get_by_label("Ebene 3 löschen").click(); assert pg.locator("[data-band]").count() == 3
        if os.environ.get("SHOT"): pg.screenshot(path=os.environ["SHOT"]+"_syntax.png")
        assert not errs, errs


def test_resize_columns_and_duplicate_room(tmp_path, monkeypatch):
    monkeypatch.setenv("WOHNOPTIMIZER_DB", str(tmp_path/"p.db"))
    s = server.create(); threading.Thread(target=s.serve_forever, daemon=True).start()
    with sync.sync_playwright() as p:
        br = p.chromium.launch(); pg = br.new_page(viewport={"width":1500,"height":1000}); errs = []
        pg.set_default_timeout(60000); pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(f"http://127.0.0.1:{s.server_address[1]}/")
        pg.locator("input[accept='.svg,.dxf']").set_input_files(B/"01_rechteck.svg")
        pg.get_by_text("Keine Geometriefehler").wait_for()
        pg.get_by_role("button", name="Raumbibliothek bearbeiten").click()
        th = pg.locator(".grid.sized th").nth(1)
        w0 = th.bounding_box()["width"]
        h = pg.get_by_role("separator", name="Spaltenbreite Raum").bounding_box()
        pg.mouse.move(h["x"]+3, h["y"]+h["height"]/2); pg.mouse.down(); pg.mouse.move(h["x"]+143, h["y"]+h["height"]/2, steps=5); pg.mouse.up()
        assert th.bounding_box()["width"] > w0+100
        n0 = pg.locator(".grid.sized tbody tr").count()
        row = pg.locator(".grid.sized tbody tr", has=pg.locator("input[value='Schlafzimmer']")).first
        row.get_by_role("button", name="Duplizieren").click()
        assert pg.locator(".grid.sized tbody tr").count() == n0+1
        pg.locator(".grid.sized tbody tr", has=pg.locator("input[value='Schlafzimmer (2)']")).locator("input[type=number], input[inputmode=decimal]").nth(1).fill("9")
        pg.get_by_role("button", name="Schließen", exact=True).click()
        pg.get_by_role("button", name="Wohnungstypen bearbeiten").click()
        pg.locator(".types li", has_text="3-Zimmer").click()
        assert pg.locator(".types .field", has_text="Schlafzimmer (2)").count() == 1
        pg.get_by_role("button", name="Schließen", exact=True).click()
        pg.get_by_role("button", name="Raumsyntax bearbeiten").click()
        assert pg.locator("[data-knot]").count() >= 2 and pg.get_by_label("Ebene Schlafzimmer (2)").count() == 1
        assert not errs, errs


def test_weights_scale_and_clear_variants(tmp_path, monkeypatch):
    monkeypatch.setenv("WOHNOPTIMIZER_DB", str(tmp_path/"p.db"))
    s = server.create(); threading.Thread(target=s.serve_forever, daemon=True).start()
    with sync.sync_playwright() as p:
        br = p.chromium.launch(); pg = br.new_page(viewport={"width":1500,"height":1000}); errs = []
        pg.set_default_timeout(120000); pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("dialog", lambda dlg: dlg.accept())
        pg.goto(f"http://127.0.0.1:{s.server_address[1]}/")
        pg.locator("input[accept='.svg,.dxf']").set_input_files(B/"01_rechteck.svg")
        pg.get_by_text("Keine Geometriefehler").wait_for()
        assert pg.get_by_text("0 = ignorieren, 1 = gering, 3 = mittel, 5 = maximal").count() == 1
        slider = pg.get_by_label("Gewichtung Flächenausnutzung"); assert slider.get_attribute("max") == "5"
        pg.get_by_label("Anzahl Varianten").fill("2"); pg.get_by_label("Suchversuche").fill("60"); pg.get_by_label("Räume höchstens … % unter Min. / über Max.").fill("40")
        pg.get_by_text("Potenzial ermitteln").click(); pg.get_by_role("checkbox", name="1-Zimmer-Wohnung").check()
        pg.get_by_role("button", name="Varianten generieren").click()
        pg.locator(".cards .card").first.wait_for()
        n = pg.locator(".cards .card").count(); assert n >= 1
        pg.get_by_role("button", name="Alle Varianten löschen").click()
        assert pg.locator(".cards .card").count() == 0
        assert pg.get_by_label("Gewichtung Flächenausnutzung").is_visible()     # Einstellungen bleiben
        pg.get_by_role("button", name="Raumbibliothek bearbeiten").click()
        assert pg.get_by_label("Berücksichtigen: Kinderzimmer").is_checked()
        assert not errs, errs
