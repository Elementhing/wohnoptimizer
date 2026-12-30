# Architektur

## Schichten
| Modul (Spezifikation) | Ort | Stand |
|---|---|---|
| A Benutzeroberfläche | `ui/src` (React/TypeScript, SVG-Editor) | Phase 1 |
| B Geometrie-Engine | `wohnoptimizer/geometrie` | Phase 1 |
| H Import/Export | `wohnoptimizer/io` | SVG/DXF-Import, SVG-Export |
| I Projektverwaltung | `wohnoptimizer/projekt` (SQLite) | Phase 1 |
| C Generator, D Optimierung, E Regelwerk, F Möblierung, G Vergleich | als eigene Pakete neben `geometrie` | geplant |

Die Engine kennt die Oberfläche nicht. `server.py` ist die einzige Verbindung (JSON über 127.0.0.1, Zugriffsschutz per Token);
für Tauri kann die Engine als Sidecar-Prozess weiterverwendet werden.

Abweichungen von der Vorgabe, weil in der Entwicklungsumgebung nicht installierbar: eigene Polygonfunktionen statt Shapely/GEOS,
eigener DXF-Leser statt ezdxf, Browser statt Tauri. Vor Phase 2/3 empfohlen: Shapely (Raumteilung, Boolesche Operationen) und OR-Tools.

## Koordinaten
Millimeter als Gleitkommazahl, x nach rechts, y nach oben, rechtshändig. Drehungen in Grad gegen den Uhrzeigersinn.
Pixel existieren nur in der Darstellung. SVG wird beim Import und Export gespiegelt. Berührungstoleranz 0,5 mm.
Polygone sind Punktlisten ohne wiederholten Endpunkt. Wände: Achse + Dicke. Außenwand: Umriss = fertige Außenkante.
Rohbaumaße und Fertigoberflächen werden noch nicht unterschieden.

## Datenmodell
Vorhanden (`ui/src/model.ts`, gespeichert als JSON, Version 1):

    Doc     { version, name, meta, wallThickness{typ: mm}, elements[], core[], walls[], calibrated, unitSource }
    Element { id: "E1", points[[x,y]], closed, layer, role }   // Umriss, Innenhof, Stütze, Schacht, Sperrzone ...
    Core    { id: "K1", kind, x, y (Mitte), w, h, rot, locked }
    Wall    { id: "W1", a, b, type, thickness|null }           // null = Standard des Typs

Seit Phase 2: `Doc.program { rooms, types, corridor }` und `Doc.apartments [{ id, typeId, points, side, depth }]`.
Räume werden nicht gespeichert, sondern deterministisch berechnet (`geometrie/aufteilung.py`).
Für Phase 3/4 (manuelle Wandänderungen, Varianten) müssen sie als eigene Objekte gespeichert werden.

Seit Phase 3: `generator.py` (UI-unabhängig); `Doc.variants[]` sind Momentaufnahmen (Wohnungen, Kern, Flure),
beim Übernehmen wird kopiert. `Doc.circulation[]` enthält die Flurpolygone.

Entwurf für spätere Phasen (noch nicht implementiert):

    Apartment { id, type 1..6, boundary[], roomIds[], accessibility, areaRange{min,target,max} }
    Room      { id, apartmentId, kind, boundary[], areaRange, minWidth, window, zone, adjacency[] }
    Opening   { id, wallRef, offset, width, kind: Tür|Fenster, swing }
    Furniture { id, roomId, kind, x, y, w, h, rot, clearance[] }
    Variant   { id, parentId, seed, settings, apartments[], rooms[], openings[], furniture[], scores }

Varianten sollen als eigene Datensätze mit `parentId` gespeichert werden, damit manuelle Änderungen das Original nicht überschreiben.
