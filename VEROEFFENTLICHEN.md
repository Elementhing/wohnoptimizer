# WohnOptimizer auf GitHub Pages veröffentlichen

Der Ordner `site/` ist die fertige Webseite (statisch, ohne Server). Der Python-Rechenkern läuft darin per
Pyodide direkt im Browser; Pyodide liegt mit im Ordner, es werden keine externen Dienste geladen.

## Schritte
1. Auf github.com ein neues Repository anlegen (z. B. `wohnoptimizer`, öffentlich oder privat).
2. Den **gesamten Inhalt** dieses Ordners hochladen (Web: „Add file → Upload files“, Ordner per Drag & Drop;
   oder per Git: `git init && git add . && git commit -m "WohnOptimizer" && git branch -M main && git remote add origin <URL> && git push -u origin main`).
   Wichtig: der versteckte Ordner `.github` und die Datei `site/.nojekyll` müssen mit hochgeladen werden.
3. Im Repository: **Settings → Pages → Build and deployment → Source: „GitHub Actions“**.
4. Unter dem Reiter **Actions** läuft „GitHub Pages“ (ca. 1 Minute). Danach erreichbar unter
   `https://<benutzername>.github.io/<repository>/`.

Alternativ ohne Actions: Den Inhalt von `site/` in einen Branch `gh-pages` bzw. in einen Ordner `docs/` legen und
unter Settings → Pages „Deploy from a branch“ wählen.

## Hinweise
- Beim ersten Öffnen lädt der Rechenkern ca. 14 MB (danach im Browser-Cache). Die Generierung läuft im Browser
  des jeweiligen Nutzers, etwas langsamer als lokal.
- Projekte („Speichern/Öffnen“) liegen im Browser-Speicher (localStorage) des jeweiligen Rechners – sie werden
  nicht geteilt. Zum Weitergeben an Kollegen: Plan als SVG exportieren.
- Private Repositories: GitHub Pages aus privaten Repos benötigt je nach Tarif GitHub Pro/Team; die Seite ist
  danach trotzdem öffentlich erreichbar, sofern nicht Enterprise mit Zugriffsbeschränkung genutzt wird.
  Hochgeladene Dateien verlassen den Browser nie (alles rechnet lokal im Browser).
- Nach Änderungen am Code: `sh tools/build_site.sh` baut `site/` neu (Entwickler; benötigt esbuild und `npm i pyodide@0.26.4`).
- Die lokale Version (`start.sh` / `start.bat`) bleibt unverändert nutzbar.
