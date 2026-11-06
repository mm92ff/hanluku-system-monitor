# Windows-VM-Test: <Datum / Version / Laufkennung>

Status: **OFFEN** — erst nach geprüfter `summary.json` als bestanden markieren.

## Auftrag und Umgebung

- Auftrag/Umfang: Quellen / vorhandene EXE / autorisierter neuer EXE-Build / Desktopkopie.
- VM, tatsächlicher Windows-Build, Architektur, Bildschirmauflösung:
- Python, Qt, pytest, PyInstaller:
- Laufkennung, Quellversion und SHA256 des Quellsnapshots:
- Isolierte Arbeits-/Profilordner, geprüfter UAC-Controller:

## Ergebnisse

| Prüfung | Bestanden / Fehler / Skips | Beleg und Einschränkung |
|---|---|---|
| Versionsprüfung und Abhängigkeiten | OFFEN | |
| Quellen-pytest | OFFEN | Tatsächliche Zahlen aus JUnit |
| Separates Wheel außerhalb der Quellen | OFFEN | |
| Native GUI mit künstlichen Sensoren | OFFEN | Als synthetisch kennzeichnen |
| EXE-Inhalt und Versionsangaben | OFFEN / nicht beauftragt | |
| EXE-Smokes und Extraktionsbereinigung | OFFEN / nicht beauftragt | |
| Sichtbarer Start | OFFEN / nicht beauftragt | |
| Hilfeversion | OFFEN / nicht beauftragt | |
| Reguläres Beenden über Menü | OFFEN / nicht beauftragt | |
| Geänderte Funktionen | OFFEN | |
| Finale Zusammenfassung geprüft | OFFEN | Passende Kennung/Nonce/Quellhash |

## Artefakt und Endzustand

- EXE-Name, Größe, SHA256: <nur falls vorhanden>
- Desktopkopie und Hashprüfung: <nur falls beauftragt>
- Eigene Prozesse beendet, temporäre Extraktion bereinigt:
- VM-Endzustand, Umgang mit eigenen Testdateien:
- Fehlgeschlagene/abgebrochene Versuche, Abweichungen und verbleibende Aufgaben:
- VM-/Hardware-/Multimonitorgrenzen; echte Messungen getrennt von Testwerten:
- Rohbelege/Screenshots/Protokolle und `summary.json`:

Kein lokaler VM-Erfolg ist automatisch eine Hardwarefreigabe oder ein bestandener
GitHub-Actions-Lauf. Keine Zugangsdaten oder vollständigen Umgebungsdumps ablegen.
