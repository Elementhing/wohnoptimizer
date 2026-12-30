# WohnOptimizer – Phase 1 bis 3

Lokales Werkzeug: Gebäudeumriss importieren, kalibrieren, Wanddicken und Kern festlegen, als SVG exportieren.

## Start
Benötigt nur Python ab Version 3.9, keine Zusatzpakete, keine Internetverbindung.

- Windows: `start.bat` doppelklicken
- macOS/Linux: `sh start.sh`

Die Oberfläche öffnet sich im Browser (nur auf diesem Rechner erreichbar). Projekte liegen in `~/.wohnoptimizer/projekte.db`.

## Ablauf
1. **SVG/DXF importieren** (Beispiele im Ordner `beispiele`).
2. Elemente anklicken und ihre **Bedeutung** prüfen bzw. zuweisen. Die automatische Zuordnung ist nur ein Vorschlag.
3. **Maßstab**: zwei Punkte anklicken, tatsächliche Länge in Metern eingeben.
4. Wanddicken einstellen, Kernelemente platzieren (ziehen, R = drehen), Wände zeichnen.
5. Prüfmeldungen rechts beheben, dann unter **Export** als SVG speichern (Maße in mm, 1:1).

## Wohnungen (Phase 2)
1. Unter **Wohnungsmix** einen Typ wählen, Werkzeug **Wohnung**, zwei Ecken anklicken (rastet an Innenkanten ein).
2. Die Räume werden sofort aufgeteilt. Orange = eine Planungsvorgabe ist nicht eingehalten (Details rechts bzw. beim Überfahren).
3. Wohnung anklicken: Typ, Fensterseite und Tiefe der hinteren Zone ändern; Ecken ziehen (Rechtecke bleiben rechtwinklig, Alt zieht nur eine Ecke).
4. **Wohnungstypen** und **Raumbibliothek** sind bearbeitbar; eigene Räume und Typvarianten sind möglich (je Projekt gespeichert).

Der Wohnungsumriss ist die fertige Innenkante. Trennwände zwischen Räumen werden von den Raumflächen abgezogen.
„Netto-Raumfläche“ ist **keine** Wohnfläche nach WoFlV. Der Vergleich mit den Wohnflächenvorgaben ist daher nur eine Näherung.

## Varianten automatisch erzeugen (Phase 3)
1. Umriss importieren und kalibrieren.
2. Links unter **Varianten-Generator** die Anzahl je Wohnungstyp angeben, dann **Varianten generieren**.
3. Unten eine Variante anklicken und **Variante übernehmen** (oder doppelklicken). Mehrere ankreuzen und **Vergleichen**.
4. Gleicher Startwert und gleiche Eingaben ergeben dieselben Varianten, sofern das Zeitlimit nicht greift.

Muss-Kriterien: vollständiger Wohnungsmix, alles im Umriss ohne Überschneidung, Platz für Trennwände, Sperrzonen frei,
Wohnungsflur an die Erschließung angeschlossen, Pflichtfenster-Räume an der Fassade, Wohnungsfläche im Bereich des Typs,
optional Raumvorgaben und maximale Flurlänge. Die Bewertung ordnet nur zulässige Lösungen.

Grenzen des Generators:
- nur rechtwinklige, achsparallele Umrisse (Rechteck, L, U, Innenhof); schräge Umrisse werden abgelehnt
- Zufallssuche über feste Muster (Spänner mit bis zu 2 Wohnungen je Treppe, Mittelflur, einseitiger Flur), keine mathematische Optimierung; „keine Variante“ beweist nicht, dass es keine gibt
- setzt eigene Treppenräume; von Hand gesetzte Kernelemente, Wände und Wohnungen werden beim Übernehmen nicht berücksichtigt bzw. ersetzt
- jeder Gebäudeabschnitt wird für sich erschlossen; Hauseingang, Rettungswege, Brandschutz und Abstellflächen werden nicht geprüft
- ungenutzte Restflächen bleiben leer; Treppen- und Aufzugsmaße sind Entwurfswerte

## Kern, Potenzialstudie und Raumsyntax (Überarbeitung Phase 3)
- **Erschließungskern:** Es gibt keine „Hinzufügen“-Knöpfe mehr. Unter **Varianten-Generator** gibt man die Anzahl Treppenräume, Aufzugsschächte, Vorräume und Installationsschächte vor (leer = automatisch); der Generator setzt sie in jeder Variante.
- **Potenzial ermitteln:** Modus „Potenzial ermitteln“, nur die zugelassenen Wohnungstypen ankreuzen. Der Generator prüft mögliche Mixe und listet sie nach Fläche; ein Klick erzeugt Varianten dafür. Die Liste ist eine Suche, kein Beweis des Maximums.
- **Raumsyntax:** Seite „Raumsyntax bearbeiten“ mit Knoten und Fäden (muss / soll / verboten) und Hierarchieebenen ab dem Foyer; gleiche Ebene = gleichrangig. Generator und Aufteilung halten die Muss-Fäden ein (Vorraum → öffentlicher Flur → Wohnungseingang → Foyer), Türen werden gezeichnet.
- Grenze: Eine Regel wie „Bad nur vom Schlafzimmer aus“ ist in schmalen Wohnungsformen oft nicht erfüllbar; der Generator meldet dann „keine Variante“ statt zu schummeln.

## Enthalten
Automatischer Generator · Variantenleiste und Vergleich ·
Wohnungstypen 1–6 Zimmer · Raumbibliothek · Raumaufteilung mit Flur oder Diele · Live-Flächen · Soll/Ist-Wohnungsmix ·
Deutsche Oberfläche · SVG- und ASCII-DXF-Import · Umrissvorschlag und manuelle Zuordnung · Linien schließen/Duplikate entfernen ·
Selbstüberschneidungen erkennen · Maßstabskalibrierung · Zoom, Verschieben, Eckpunkte bearbeiten, Rückgängig/Wiederholen ·
Wanddicken · Treppenraum, Aufzugsschacht, Vorraum, Schacht mit Kollisionsprüfung · Projekte speichern/laden/duplizieren, JSON · SVG-Export mit Ebenen 00–13.

## Noch nicht enthalten
- Optimierung mit OR-Tools, Möblierung, Regelwerk, WoFlV (Phase 4)
- DXF-Export und DWG (Phase 5)
- Tauri-Desktophülle: die Anwendung läuft derzeit im Browser
- Detailparameter des Kerns (Läufe, Podeste, Türen, Kabine, Feuerwehraufzug), Flure, 15-m-Prüfung
- Fenster/Türen platzieren, Möbel

## Einschränkungen
- Die Raumaufteilung ist ein Startentwurf nach festem Schema (zwei Raumzonen mit Flur/Diele), keine Optimierung. Mit den Voreinstellungen bleiben häufig einzelne Räume oder der Flur außerhalb der Vorgaben.
- Nur konvexe Wohnungsumrisse. Innenwände der Räume sind nicht einzeln verschiebbar.
- Keine Türen; Wohnungseingang und Anschluss an die Erschließung werden nicht geprüft. Wohnungstrennwände werden nicht gezeichnet, nur der Abstand geprüft.
- Raumbibliothek ohne Bevorzugtmaße, Möblierung, Barrierefreiheit und Nachbarschaftsregeln. Vorlagen gelten je Projekt.
- Nutzbares Fenster wird ab 0,60 m Fassadenkontakt angenommen, Türanschluss an die Diele ab 1,00 m (Planungsannahmen).
- Keine bauordnungsrechtliche Prüfung. Alle Maßvorgaben sind Entwurfswerte.
- Kurven werden durch Geradensegmente angenähert. Nicht unterstützte Elemente (z. B. DXF-SPLINE, -ELLIPSE, SVG-use) werden gemeldet und **nicht** importiert.
- Die Außenwand hat überall dieselbe Dicke; der Umriss gilt als Außenkante. Engstellen, in denen der Versatz nicht eindeutig ist, werden als Fehler gemeldet.
- Wände untereinander und gegen den Kern werden noch nicht auf Überschneidung geprüft.
- Getestet mit selbst erzeugten Beispielumrissen unter Linux/Chromium, nicht mit realen Planungsdateien, Windows oder macOS.

## Entwicklung
Tests: `python -m pytest` (Oberflächentest benötigt Playwright). Oberfläche neu bauen: `ui/build.sh`.

## Überarbeitung Phase 3c: öffentlicher Flur, Raumprogramm, Raumsyntax

- **Öffentlicher Flur:** Jede Variante enthält einen Flur (Breite einstellbar, Standard 1,50 m) entlang der Wohnzeilen. Hierarchie: Treppenraum → Vorraum → öffentlicher Flur → Wohnungseingang → Foyer. Wohnungstüren liegen nur am Flur; ein Vorraum grenzt nie direkt an ein Foyer.
- **Kernverbindung** (Generator): *Kerne verbinden* (ein durchgehender Flur), *Kerne trennen* (je Treppenraum ein eigener Flur) oder *Beides*.
- **Flächenausnutzung:** Wohnungsbreiten werden je Zeile exakt auf die Zeilenlänge gestreckt (innerhalb der Flächengrenzen); der Rest wird in der Kennzahl „Rest %“ ausgewiesen (typisch 4–7 %, der Rest sind Kerne und Wände).
- **Raumbibliothek:** Spalte „Berücksichtigen“ (Haken). Abgewählte Räume fehlen in Wohnungstypen, Raumsyntax und Generierung.
- **Raumsyntax:** Knoten = angekreuzte Räume. Ebenen frei anlegen, umbenennen, löschen; Raum per Auswahl oder durch Ziehen einer Ebene zuordnen; Beziehungen im Plan oder in der Tabelle (Von / Art / Nach) ändern, anlegen, löschen. Hinweise zeigen Fäden, die Ebenen überspringen.
- Grenzen: Bei Innenhofumrissen kann „Kerne verbinden“ ohne Lösung bleiben (Ring muss durchgehend sein) – dann „Kerne trennen“ oder „Beides“ wählen. Keine Aussage zur gesetzlichen Konformität.


## Überarbeitung Phase 3d: Flurenden, Kernecken, Raumbibliothek

- **Keine Sackgassen:** Öffentliche Flure enden an einer Tür. Die Eingangstür der Endwohnung liegt am Flurende; ein ungenutztes Flurstück hinter der letzten Tür wird der angrenzenden Wohnung zugeschlagen (die Wohnung wird dann L-förmig). Das gilt auch für den Wohnungsflur: Er wird hinter der letzten Tür gekürzt, der angrenzende Raum nimmt die Fläche auf.
- **Kernecken:** Die Ecke neben dem Aufzug wird von der Nachbarwohnung übernommen (Anbau an einen Raum an der Fassade). Ist sie zu klein oder gibt es keine Nachbarwohnung, reicht der Aufzugsschacht bis zur Fassade.
- **L-förmige Wohnungen:** Die Raumaufteilung zerlegt L-förmige Umrisse in Hauptrechteck und Anbau. Andere nicht-konvexe Umrisse (z. B. U-Form) werden weiterhin abgelehnt.
- **Raumbibliothek:** Spaltenbreiten per Ziehen am Spaltenkopf; „Duplizieren“ legt einen weiteren Raum derselben Art mit eigener Größe an (z. B. großes und kleines Schlafzimmer). Die Anzahl je Wohnungstyp stellen Sie unter „Wohnungstypen“ ein; das Duplikat verhält sich wie das Original (Reihenfolge, Nassraum-Wand) und erscheint als eigener Knoten in der Raumsyntax.
- Bekannte Grenze: Mit den neuen Randbedingungen findet der Generator bei sehr dichten festen Mixen (z. B. U-Form mit 4× 2-Zi + 2× 3-Zi) keine Lösung mehr; 4× 2-Zi + 1× 3-Zi funktioniert.

## Phase 3e

- **Obergrenzen:** Die Toleranz („Räume höchstens … % unter Min. / über Max.") gilt jetzt auch für die Maximalgrößen der Raumbibliothek. Wohnungsflur-Standardmaximum: 10 m².
- **Öffentlicher Flur:** Abschnitte ohne eigenen Treppenraum können den Flur des Nachbarabschnitts mitbenutzen („Flur eines Nachbarabschnitts mitbenutzen"); neue Option „Flurtyp" (automatisch / einseitig / Mittelflur).
- **Gewichtung:** Regler 0–5 (0 = ignorieren, 1 = gering, 3 = mittel, 5 = maximal) mit Erklärung je Kriterium.
- **Aufräumen:** „Nicht gemerkte löschen", „Alle Varianten löschen" (Raumprogramm und Einstellungen bleiben) und „Plan leeren".
- **Prüfmeldungen:** gruppiert als Aufzählung (Fehler / Warnungen / Hinweise / In Ordnung).
- **Bekannte Grenzen:** sehr tiefe Wohnungen (einseitig) haben lange Wohnungsflure; Mittelflur-Layouts sind noch schwach; strenge Toleranz (z. B. 15 %) liefert oft keine Varianten; dichte feste Mixe im U-Umriss können unlösbar sein.

## Browser-Version / GitHub Pages
Siehe `VEROEFFENTLICHEN.md`. Die statische Seite liegt in `site/` (Engine per Pyodide im Browser).
