import pathlib, threading, os
import pytest
sync = pytest.importorskip("playwright.sync_api")
from wohnoptimizer import server

B = pathlib.Path(__file__).parent.parent/"beispiele"

def test_generate_choose_compare(tmp_path, monkeypatch):
    monkeypatch.setenv("WOHNOPTIMIZER_DB", str(tmp_path/"p.db"))
    s = server.create(); threading.Thread(target=s.serve_forever, daemon=True).start()
    with sync.sync_playwright() as p:
        br = p.chromium.launch(); pg = br.new_page(viewport={"width":1500,"height":950}); errs = []
        pg.set_default_timeout(100000); prompts = ["Favorit Nord"]
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("dialog", lambda d: d.accept(prompts[0]) if d.type == "prompt" else d.accept())
        pg.goto(f"http://127.0.0.1:{s.server_address[1]}/")
        pg.locator("input[accept='.svg,.dxf']").set_input_files(B/"02_l_form.svg")
        pg.get_by_text("Keine Geometriefehler").wait_for()
        go = pg.get_by_role("button", name="Varianten generieren")
        assert go.is_disabled()
        for name in ("2-Zimmer-Wohnung", "3-Zimmer-Wohnung"):
            f = pg.locator("details", has_text="Varianten-Generator").locator(".field", has_text=name).locator("input")
            f.fill("2"); f.press("Enter")
        f = pg.locator(".left .field", has_text="Suchversuche").locator("input"); f.fill("100"); f.press("Enter")
        f = pg.locator(".left .field", has_text="über Max.").locator("input"); f.fill("40"); f.press("Enter")
        go.click(); pg.locator(".card").nth(1).wait_for(timeout=100000)
        n = pg.locator(".card").count()
        pg.locator(".card").nth(0).click(); pg.get_by_role("button", name="Variante übernehmen").click()
        pg.locator("g[data-id='WE4']").wait_for(); pg.locator("g[data-id='K1']").wait_for()
        pg.wait_for_timeout(800)
        assert pg.locator(".msg.fehler").count() == 0
        shot = os.environ.get("SHOT3")
        if shot: pg.screenshot(path=shot+"_plan.png")
        pg.get_by_role("button", name="Umbenennen").click(); pg.get_by_text("Favorit Nord").wait_for()
        pg.get_by_role("button", name="Merken ★").click(); pg.get_by_text("★ Favorit Nord").wait_for()
        pg.get_by_role("button", name="Variante duplizieren").click(); assert pg.locator(".card").count() == n+1
        pg.locator(".card").last.click(); pg.get_by_role("button", name="Variante löschen").click(); assert pg.locator(".card").count() == n
        boxes = pg.locator(".card input"); boxes.nth(0).check(); boxes.nth(1).check()
        pg.get_by_role("button", name="Vergleichen (2)").click(); pg.get_by_text("Variantenvergleich").wait_for()
        if shot: pg.screenshot(path=shot+"_vergleich.png")
        pg.get_by_role("button", name="Vergleich schließen").click()
        go.click(); pg.get_by_text("Variante(n) aus").wait_for(); pg.get_by_text("★ Favorit Nord").wait_for()
        pg.get_by_role("button", name="Plan als Variante sichern").click(); pg.get_by_text("Arbeitsstand").first.wait_for()
        count = pg.locator(".card").count()
        pg.get_by_role("button", name="Speichern").click(); pg.get_by_text("Projekt gespeichert.").wait_for()
        pg.get_by_role("button", name="Neu").click(); assert pg.locator(".card").count() == 0
        pg.get_by_role("button", name="Öffnen").click(); pg.get_by_role("button", name="Laden", exact=True).click()
        pg.get_by_text("★ Favorit Nord").wait_for(); assert pg.locator(".card").count() == count
        # Raumsyntax: Küche über Wohnraum, Faden setzen, löschen, umhängen
        pg.get_by_role("button", name="Raumsyntax bearbeiten").click()
        pg.locator("[data-thread='flur-schlafen']").wait_for()
        if shot: pg.screenshot(path=shot+"_syntax.png")
        pg.get_by_role("button", name="Vorlage: Küche über Wohnraum").click()
        assert pg.locator("[data-thread='flur-kueche']").count() == 0 and pg.locator("[data-thread='wohnen_essen-kueche']").count() == 1
        def drag(a, b):
            p1 = pg.locator(f"[data-knot='{a}']").bounding_box(); p2 = pg.locator(f"[data-knot='{b}']").bounding_box()
            pg.mouse.move(p1["x"]+p1["width"]/2, p1["y"]+p1["height"]/2); pg.mouse.down()
            pg.mouse.move(p2["x"]+p2["width"]/2, p2["y"]+p2["height"]/2, steps=8); pg.mouse.up()
        drag("bad", "schlafen")
        pg.locator("[data-thread='schlafen-bad']").wait_for(state="attached")
        assert pg.locator("[data-thread='flur-bad']").count() == 0
        pg.get_by_role("button", name="Verboten (keine Tür)").click()
        pg.locator("[data-knot='kind']").click(); pg.locator("[data-knot='bad']").click()
        pg.locator("[data-thread='kind-bad']").wait_for(state="attached")
        pg.locator("[data-thread='kind-bad'] path").first.dispatch_event("click")
        assert pg.locator("[data-thread='kind-bad']").count() == 0
        pg.get_by_role("button", name="Vorlage: Flurerschließung").click()
        assert pg.locator("[data-thread='flur-bad']").count() == 1
        pg.get_by_role("button", name="Raumsyntax schließen").click()
        # Potenzial ermitteln
        pg.get_by_label("Potenzial ermitteln").check(); assert go.is_disabled()
        gen = pg.locator("details", has_text="Varianten-Generator")
        gen.get_by_label("1-Zimmer-Wohnung").check(); gen.get_by_label("3-Zimmer-Wohnung").check()
        go.click(); pg.get_by_text("Mögliche Mixe", exact=True).wait_for()
        assert pg.locator(".potential tr").count() > 2
        if shot: pg.screenshot(path=shot+"_potenzial.png")
        assert not errs, errs
        br.close()
    s.shutdown(); s.server_close()
