# Probelauf der wiederverwendbaren Windows-VM-Werkzeuge

**Bestanden am 6. November 2026.** Der Abschlussbericht `summary.json` wurde mit
`scripts/windows-vm/host.py finish` erfolgreich erstellt, nachdem Quellenlauf,
Runtime-Prüfung und die drei tatsächlich beobachteten manuellen Nachweise
geprüft waren. Einstieg für künftige Läufe ist
[windows-vm-testing.md](windows-vm-testing.md), verbindlich verlinkt in AGENTS.md.

## Umfang und Umgebung

- Laufkennung: `w1106205351-bbed36`.
- Programmversion: `1.1.1b1`; enthaltene Anwendung gegenüber dem letzten Build
  unverändert. Dieser Auftrag ergänzt Entwicklungswerkzeuge und Dokumentation.
- Quellsnapshot-SHA256: `e331d656a4b5f2665d5cf72432ac988f516aaa0b1fd15b97351b9db6b3af56b7`.
- Modus: autorisierter Probelauf mit neuem Windows-EXE-Build, ohne Desktopkopie.
- VM: `Windows-11-24H2-clone`, tatsächlich Windows Build 26200, x64,
  Bildschirm 1920 × 1080, SPICE-Adresse vor dem Lauf neu ermittelt.
- Python 3.11.9 mit Tcl/Tk; PySide6 6.12.0, PyInstaller 6.22.3, pytest 9.2.0.
- Eigener Gastordner unter `C:\Users\Administrator\hvt\w1106205351-bbed36`.
  Neue virtuelle Umgebungen, getrennte APPDATA-Profile und getrennte pytest-
  Tempordner für normale und erhöhte Prüfungen. Keine Schutzregeln geändert.

## Ausgeführter Ablauf und Resultate

| Prüfung | Tatsächliches Ergebnis |
|---|---|
| Aktuelle VM/SPICE-Erkennung | Bestanden, kein Start/Stop durch die Werkzeuge |
| Vorbereitung, Quellsnapshot und sichere Extraktion | Bestanden |
| Offline-Installation, Tcl/Tk und `pip check` | Bestanden |
| Paket-/Projektversion und Changelog | 1.1.1b1, vor dem Build geprüft |
| Windows-Quelltests des vorbereiteten Snapshots | 355 bestanden, 31 begründet übersprungen, 0 Fehler |
| Wheel in zweiter Umgebung außerhalb der Quellen | Bestanden |
| Native GUI mit definierten Sensorwerten | Menüs, Hilfe/Version, Lüfterdialog, Verlauf und Werte bestanden; Worker sauber beendet |
| Nativer Windows-EXE-Build | Bestanden |
| EXE allein im frischen Ordner | Versionen und notwendige Dateien geprüft |
| EXE-Smokes fake/auto | Exitcode 0, frische Logs, Extraktion beobachtet und bereinigt, Windows-Bibliothek geladen |
| Zusätzlicher pytest-EXE-Test | Bestanden |
| Normaler sichtbarer EXE-Start | Widgets sichtbar und aktualisiert |
| Hilfeversion über Tray-Menü | Sichtbar Hanluku 1.1.1b1 |
| Beenden über Tray-Menü | Beobachtet; Widgets verschwunden, Runtime-Stufe `normal_start_exit = 0` |
| Abschluss ohne Beenden-Nachweis | Wie beabsichtigt abgewiesen; noch keine `summary.json` erzeugt |
| Abschluss mit allen passenden Belegen | `summary.json`: `passed = true` |
| Finale Linux-Quelltests | 388 bestanden, 3 übersprungen |
| Darin gezielte Werkzeugtests | 29 bestanden |
| Shell-/Desktopvalidierung | 10 Skripte und 3 Desktop-Dateien bestanden |

Der Windows-Snapshot enthielt 24 der Werkzeugtests. Anschließend wurden fünf
zusätzliche Linux-Host-Regressionen für unzulässige Artefaktpfade ergänzt und
hostseitige Pfadprüfungen/Fehlermeldungen geschärft. Die Snapshot-Auswahl enthält
zusätzlich die vorhandenen Root-Wrapper und Requirements-Dateien; der Auswahltest
sichert auch diese ab. Diese Hoständerungen wurden
mit der finalen Linux-Suite sowie dem erfolgreichen echten `finish` geprüft.
Die Gastskripte und die Anwendung blieben dabei unverändert. Die ergänzte
Rechtsklickoption des Host-Klickhelfers wurde im tatsächlichen Tray-Menü verwendet.

## Nachweise und Artefakt

- EXE: `Hanluku-1.1.1b1-Windows-w1106205351-bbed36.exe`.
- Größe: 54.830.390 Bytes.
- SHA256: `b4e46f12ae23197378e27f2671d5da2bfa5f811d7c4e3e0bf17e95f0cc92aa3d`.
- Interne Version, Windows FileVersion und ProductVersion: jeweils `1.1.1b1`.
- Roh-Laufordner: `/home/jemi/Desktop/Testing/HVM/w1106205351-bbed36`.
- Kopie der Berichte, Screenshots und Logs:
  `test-results/windows-vm-tools-20261106/` (bewusst von Git ignoriert).
- Relevante Dateien: `source.json`, `runtime.json`, `manual.json`, `summary.json`,
  `pytest.xml`, `exe-pytest.xml`, `normal-start-ready.png`,
  `help-version-ready.png`, `quit-menu.png`, `after-exit.png`.

Die manuellen Einträge enthalten Laufkennung, Nonce, Version, EXE-Prüfsumme,
Belegdatei und deren Hash. Der Host prüfte diese Angaben vor dem Abschluss.
Der Quellen- und Runtime-Transport allein wurde nicht als manueller Erfolg gewertet.

## Aufgedeckte Fehler und Abgrenzungen

Ein erster vorbereiteter Lauf (`w1106205104-1f0479`) wurde noch vor dem Gaststart
abgewiesen: gespeicherte Host-Metadaten waren mit Konfiguration vermischt. Die
Trennung wurde korrigiert und mit einem Roundtrip-Test abgesichert.

Der nächste Quellenlauf (`w1106205138-dfd989`) endete korrekt fehlgeschlagen:
Der Windows-Starter fehlte im Snapshot; deshalb scheiterte der reale Autostart-
Shortcut-Test. Die Auswahl wurde korrigiert und ein Test für enthaltene Starter
sowie ausgeschlossene Profile/Geheimdateien hinzugefügt. Dieser fehlgeschlagene
Lauf wurde nicht als bestanden gewertet und baute keine EXE.

Der abschließende Lauf verwendete eine neue Kennung und einen neuen Snapshot.
`--existing-exe`, der reine Quellenmodus und `--copy-desktop` sind alternative
Schalter; dafür wurde kein zusätzlicher kompletter VM-Integrationslauf ausgeführt.
Desktopkopien wurden in diesem Auftrag nicht angefordert und nicht erstellt.
Die Werkzeuge haben die früher bereitgestellten Desktopdateien nicht ersetzt.
Es wurde kein AppImage gebaut und kein Commit/Push/Tag erstellt.

Die gestartete normale Test-EXE wurde regulär beendet. Die VM bleibt eingeschaltet;
Arbeitsordner/Logs bleiben für die Nachvollziehbarkeit erhalten. Es wurden keine
fremden Programme beendet und keine Netzwerk-/Schutzkonfiguration geändert.

Künstliche Sensorwerte bestätigen UI und Datenfluss, keine physische Messgenauigkeit.
Die [bereits beschriebenen VM-Hardwaregrenzen](windows-vm-test-2026-11-06.md)
gelten weiter; dieser Lauf ist keine vollständige Hardware-/Multimonitorfreigabe
und kein Nachweis eines GitHub-Actions-Laufs.
