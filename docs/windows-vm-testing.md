# Hanluku unter Windows in der VM testen

Diese Datei ist der verpflichtende Einstieg für künftige KI-Agenten bei
beauftragten Windows-VM-Tests. Zuerst `AGENTS.md` lesen. Die Hilfsskripte liegen
unter `scripts/windows-vm/` und verwenden keine alten Testskripte aus
`test-results/`. Historische Ergebnisse stehen in
[windows-vm-test-2026-11-06.md](windows-vm-test-2026-11-06.md) und
[build-1.1.1b1-2026-11-06.md](build-1.1.1b1-2026-11-06.md).

## Auftrag und aktueller Zustand

Ein Auftrag zum Testen autorisiert nicht automatisch AppImages, Desktopkopien,
Commits, Tags oder Veröffentlichungen. Quellen prüfen ist der Standard. Ein
EXE-Build ist eine eigene Option; für eine bestehende EXE gibt es ebenfalls eine
Option. Die Hostwerkzeuge starten/stoppen keine VM und richten keine Freigaben,
Firewall-Ausnahmen oder Administratorregeln ein. Bereits erteilte passende
Aufträge berücksichtigen; bei wirklich fehlender Autorisierung konkret klären.

Zuerst den aktuellen Zustand prüfen, nicht aus alten Namen auf ihn schließen:

```bash
virsh -c qemu:///system list --all
virsh -c qemu:///system domstate Windows-11-24H2-clone
virsh -c qemu:///system domdisplay Windows-11-24H2-clone
/usr/bin/python3 -c "import gi; gi.require_version('SpiceClientGLib','2.0')"
```

Die Referenzmaschine hieß `Windows-11-24H2-clone`, meldete aber Build 26200 x64.
Der angemeldete Benutzer war Administrator mit nicht erhöhtem Alltagstoken.
SPICE lag zuletzt auf `spice://127.0.0.1:5900`. Alle Angaben neu überprüfen.
Die Anleitung funktioniert ohne SSH, WinRM oder QEMU-Gastagenten.

## Konfiguration und Voraussetzungen

`config.example.json` enthält **Beispielwerte dieser Arbeitsstation**, keine
universellen Vorgaben. In einen eigenen ignorierten Arbeitsordner kopieren und
VM, vorhandene Freigabe und vorhandenen Gast-Python-Pfad prüfen/anpassen:

```bash
mkdir -p test-results/windows-vm-local
cp scripts/windows-vm/config.example.json test-results/windows-vm-local/config.json
.venv/bin/python scripts/windows-vm/host.py inspect --config test-results/windows-vm-local/config.json
```

| Feld | Bedeutung |
|---|---|
| `vm`, `connection` | Tatsächliche libvirt-VM und Verbindung |
| `host_share` | Eigener Unterordner einer bereits beschreibbaren SMB-Freigabe auf Linux |
| `guest_share` | Derselbe Ordner als Windows-UNC-Pfad |
| `guest_workspace` | Kurzer eigener Gast-Arbeitsordner; pro Lauf entsteht ein Unterordner |
| `guest_python` | Vollständiger Pfad eines vorhandenen kompatiblen Windows-`python.exe` |
| `wheelhouse` | Vorhandener Ordner mit passenden Windows-Wheels, als Gastpfad |

Keine Kennwörter, Tokens oder privaten Schlüssel in Konfigurationen, Skripte,
Zwischenablage oder Berichte schreiben. Bestehende zulässige SMB-Anmeldung
verwenden. Ohne passende Freigabe nicht ungefragt Netzwerk/Firewall ändern.
Die optionale externe Windows-VM-Testanleitung nennt einen SPICE-Dateitransfer
als Alternative; der hier implementierte Ablauf benötigt die geprüfte Freigabe.

Python muss zum `requires-python` des Projekts passen; 3.11.9 funktionierte beim
Referenzlauf. **Für den PyInstaller-Startbildschirm wird Tcl/Tk benötigt.** Das
NuGet-SDK allein enthielt es nicht. Ein offizieller vollständiger Python-Installer
kann bei entsprechendem Auftrag in einem eigenen Benutzerordner eingerichtet
werden: Authenticode-Signatur vorher prüfen; keine PATH-/Dateizuordnungsänderung,
keine systemweite Installation nötig. Kein Schutz-/ExecutionPolicy-Bypass.
Der Helfer installiert Python nicht automatisch. `--build-exe` prüft zunächst
`import tkinter` und bricht bei fehlender Voraussetzung ab.

Das Wheelverzeichnis muss die Abhängigkeiten aus `pyproject.toml` einschließlich
`[dev]` und deren Buildabhängigkeiten für die gewählte Windows-Python-Version
enthalten. Beispiel für die Vorbereitung auf dem Linux-Host bei Python 3.11 x64:

```bash
.venv/bin/python -m pip download --only-binary=:all: --platform win_amd64 \
  --python-version 311 --implementation cp --abi cp311 --dest <WHEELORDNER> \
  "PySide6>=6.8,<7" "psutil>=6,<8" "pythonnet>=3.0.5,<4" \
  "setuptools>=77" wheel build pytest pytest-qt pytest-cov pyinstaller
```

Platzhalter und Versionsgrenzen anhand der aktuellen Projektdatei ersetzen.
Der Gast verwendet `--no-index`, einen frischen kurzen `.venv`-Pfad und
`pip check`. Ein vorhandenes altes setuptools reicht bei einem Build ohne
Isolation nicht unbedingt für die Lizenz-Metadaten aus; der Helfer aktualisiert
es aus dem lokalen Wheelverzeichnis. Die tatsächlich verwendeten Versionen
stehen in den Installationsprotokollen; Referenznummern sind keine Pins.

## Einen neuen Lauf vorbereiten

Standard: Quellen, vollständige Tests, separat installiertes Wheel und native
GUI mit ausdrücklich künstlichen Sensorwerten. Noch keine EXE:

```bash
.venv/bin/python scripts/windows-vm/host.py prepare --config test-results/windows-vm-local/config.json
```

Nur bei autorisiertem EXE-Bau zusätzlich `--build-exe` verwenden. Für den Test
einer vorhandenen EXE stattdessen `--existing-exe 'C:\...\Hanluku.exe'` angeben.
Beides gleichzeitig ist unzulässig. Vor einem Build mit Änderungen am
**enthaltenen Programmcode** die Versionsregeln in `AGENTS.md` befolgen.
Version und Dateiname werden automatisch aus `pyproject.toml` abgeleitet.
Werkzeug-/Dokumentationsänderungen allein verändern die enthaltene Anwendung nicht.

`prepare` gibt den absoluten **LAUFORDNER** aus. Diesen für die folgenden Befehle
verwenden. Pro Lauf werden zufällige Kennung und Nonce erstellt, ein begrenzter
Quellsnapshot ohne `.git`, Linux-`.venv`, Ergebnisordner und erkannte Geheimdateien
übertragen und dessen SHA256 gespeichert. Vor dem Auspacken prüft der Gast den
Hash sowie unsichere, doppelte oder symbolische Archivpfade. Der Laufordner muss
neu sein; alte Läufe werden nicht als Fortsetzung wiederverwendet.

Die kurzen Startzeilen liegen im Laufordner. Falls sie länger als 240 Zeichen
sind, Pfade verkürzen. Es wird direkt die bekannte Python-Datei gestartet, keine
mehrfach kodierte Shell-/PowerShell-Nutzlast. Der Quellsnapshot ist nachträglich
unveränderlich: Für neue Änderungen einen neuen Lauf vorbereiten.

## Quellen-, Wheel- und GUI-Prüfung

```bash
.venv/bin/python scripts/windows-vm/host.py submit <LAUFORDNER> --phase source
```

Während längerer Toolaufrufe den Hostprozess mit kurzer initialer Wartezeit
starten, Fortschritt beobachten und dem Benutzer regelmäßig berichten. Keine
lang blockierende Wartephase in der KI. **Nur eine eigene SPICE-Steuersitzung
zur Zeit.** Der Helfer sperrt parallele eigene `submit`-Aufrufe. Andere Viewer
nicht pauschal schließen. Der Transport ersetzt die Zwischenablage ausschließlich
mit dem bekannten Startbefehl; passende JSON-Marker werden ausgewertet.

Der Gast führt aus:

1. Eigenen kurzen Arbeitsordner und eigene virtuelle Umgebung anlegen.
2. Eigenes `APPDATA`, native Qt-Plattform `windows`, UTF-8 und eigenes pytest-
   Tempverzeichnis setzen. Profile vor jedem Anwendungsimport festlegen.
3. Backend/Projekt samt Testwerkzeugen offline installieren; `pip check` und
   Versionsprüfer ausführen; vor EXE-Bau den Changelog prüfen.
4. Gesamte pytest-Suite ausführen und echte JUnit-Ergebnisse auswerten.
5. Genau ein frisches Wheel bauen, in einer weiteren Umgebung installieren und
   außerhalb der Quellen Version, Hilfemodul und Hardware-DLLs prüfen.
6. Native UI mit Fake-Sensoren prüfen: CPU Ø/Max/Last Max, RAM Temp, GPU Last,
   Lüfterdialog, Verlauf und Hilfetexte/Version; Screenshots sichern. Die Qt-
   Fenster und Worker sauber beenden, auch beim Watchdog/Fehler.
7. Falls angefordert die EXE mit `packaging/windows.spec` bauen; sonst gegebenenfalls
   die explizit angegebene bestehende EXE übernehmen. Datei und Transfer hashen.

Nicht pauschal Windows-Tests deaktivieren. Begründete Linux-only-Fixtures dürfen
übersprungen werden. Fehler, leere Testläufe und Abbrüche bleiben Fehler.
Native Qt-Tests unter Windows nicht durch Offscreen-Schriftprobleme verfälschen.
Bei zerstörten Qt-Objekten im Testabschluss vor Zugriff `isValid` beachten;
Worker dürfen beim Prozessende nicht weiterlaufen.

Der Transportexit allein ist kein Testnachweis. `submit` prüft zusätzlich
`passed`, Stufenergebnisse, Kennung, Nonce, Version und Quellhash. Alte JSON-
Dateien werden nicht als neue Ergebnisse akzeptiert. Bei Timeout kann der
Gast weiterarbeiten: Zuerst Zustand/Protokolle des eigenen Laufs prüfen, keinen
zweiten Helfer blind starten. Gast-Stufentimeouts beenden nur ihren eigenen
Prozessbaum. Runtime-Timeouts und eine unterbrochene Hostverbindung besonders prüfen.

Bei einem reinen Quelllauf kann anschließend `finish <LAUFORDNER>` ausgeführt
werden. Eine EXE-Freigabe wird dabei ausdrücklich nicht behauptet.

## Tatsächliche EXE und sichtbare Oberfläche prüfen

Wenn der Quellenlauf eine EXE vorbereitet hat:

```bash
.venv/bin/python scripts/windows-vm/host.py submit <LAUFORDNER> --phase runtime
```

Der bekannte lokale Python-Controller fordert UAC an, weil die EXE zur
Hardwareauslesung Administratorrechte anfordert. **Aktuellen UAC-Screenshot lesen,
„Weitere Details“ prüfen und nur den gerade gestarteten bekannten Controller
bestätigen.** Bei einer Passwortabfrage muss der Benutzer selbst eingeben.
Keine Credentials über Dateien/Zwischenablage übermitteln, Defender nicht umgehen.
Die Zustimmung aus einem früheren, anderen Auftrag gilt nicht automatisch.

Parallel zum wartenden SPICE-Helfer Screenshots/Eingaben nur über virsh/QEMU
verwenden, keine zweite SPICE-Sitzung. Screenshot speichern:

```bash
.venv/bin/python scripts/windows-vm/host.py screenshot <LAUFORDNER> --name uac.png
```

Das Bild mit dem Bildwerkzeug ansehen. Die echte Auflösung verwenden. Klick erst
nach beobachteter Position, danach neuen Zustand abwarten/prüfen:

```bash
/usr/bin/python3 scripts/windows-vm/click.py --vm <VM> --width <BREITE> --height <HOEHE> <X> <Y>
```

Für einen beobachteten Rechtsklick zusätzlich `--button right` angeben.
Keine alten Koordinaten als dauerhaften Selektor speichern. Windows-Animationen
und die Überlaufleiste verändern Positionen. Das Hanluku-Symbol kann hinter dem
Taskleisten-Pfeil liegen. Nur die eigenen Testfenster bedienen.

Der erhöhte Controller setzt vor Anwendungsimporten erneut ein eigenes Profil.
Für seine pytest-Prüfung wird ein anderer Tempordner verwendet als im nicht
administrativen Quellenlauf. So entstehen keine Zugriffsfehler am gemeinsamen
`pytest-current`-Verzeichnis. Er prüft:

- Einzelne EXE allein im frischen Ordner, ohne Quell-/Begleitbibliotheken.
- Interne Paketversion, Windows FileVersion/ProductVersion und enthaltene Bilder,
  Schriften und Hardware-DLLs.
- Begrenzten Start mit Fake- und echtem Windows-Provider, frisches Versions-/Start-
  und Beendenprotokoll, Exitcode 0, beobachtete `_MEI…`-Extraktion und Bereinigung.
- Den vorhandenen pytest-EXE-Smoke mit eigener erhöhter Testumgebung.

Anschließend startet er die EXE **normal ohne automatischen Schließtimer** und
meldet `awaiting-manual-ui`. Jetzt sichtbar prüfen und Screenshots aufnehmen:

1. Widgets/Programm sind sichtbar und reagieren.
2. Tray → Hilfe öffnen: sichtbare Version entspricht dem Job.
3. Hilfe schließen; Tray → **Beenden** wählen. Nicht nur ein Widget ausblenden
   oder ein Fenster schließen, das lediglich in den Tray minimiert wird.

Bei geänderten UI-Funktionen außerdem Layout speichern/verwalten, Widgets
verstecken/wiederherstellen, Lüfterdialog und Verlauf/CSV gezielt prüfen.
Der normale EXE-Lauf hat zehn Minuten Zeit und muss Exitcode 0 zurückgeben.

Manuelle Beobachtungen explizit mit Belegdatei erfassen, beispielsweise:

```bash
.venv/bin/python scripts/windows-vm/host.py record <LAUFORDNER> \
  --check help_version --result passed --evidence <LAUFORDNER>/help.png \
  --note 'Die Hilfe der gestarteten EXE zeigt die Jobversion.'
```

Entsprechend `normal_start` und `quit_menu` mit eigenen Beobachtungen und Belegen
erfassen. Für `quit_menu` den Menübefehl beobachten und den erfolgreichen
Prozessabschluss/Runtimebericht gegenprüfen. Ein Screenshot allein beweist keine
Interaktion; die Notiz muss das tatsächlich beobachtete Ergebnis beschreiben.
`failed` bleibt fehlgeschlagen. Keine automatische positive Selbstauskunft ohne
beobachtete UI als manuellen Test ausgeben.

## Abschluss, Desktop und Bericht

```bash
.venv/bin/python scripts/windows-vm/host.py finish <LAUFORDNER>
```

`finish` prüft alle passenden Berichte, Stufenergebnisse, EXE-Prüfsumme und die drei
manuellen Nachweise samt Kennung/Version/Artefakthash und Beleg-Hashes. Erst dann
entsteht `summary.json` mit `passed: true`. Fehlende Nachweise blockieren den Abschluss.
Nur bei beauftragter Desktopkopie zusätzlich `--copy-desktop` angeben. Die Linux-
Desktopkopie wird nochmals gehasht; eine andere bestehende Datei wird nicht
überschrieben. Der Ablauf kopiert nicht automatisch auf den Windows-Desktop.
AppImages sind ein gesonderter Auftrag.

Bericht anhand von [windows-vm-report-template.md](release-tests/windows-vm-report-template.md)
unter `docs/` anlegen. Genaue Ergebnisse/Skips, Modus, Versionen, Hash, Screenshots,
Abweichungen und Endzustand nennen. Rohdaten verbleiben im ignorierten Laufordner
auf der Freigabe; für Weitergabe bei Bedarf nach `test-results/` kopieren. Skripte,
Anleitung, Vorlage und AGENTS.md gehören ins Repository; keine Rohprofile,
Binärdateien, Wheelverzeichnisse oder Geheimnisse committen. Commit nur auf Auftrag.

Nach dem Lauf eigene Prozesse/temporäre Extraktion prüfen. Nur eindeutig eigene
Testdateien entfernen, keine anderen Viewer/Anwendungen beenden. Die VM ohne
entsprechenden Auftrag eingeschaltet lassen. Host-Tools greifen nicht in
Benutzereinstellungen oder Netzwerkregeln ein.

## Grenzen und erprobter Stand

Ein VM-Erfolg ist kein physischer Hardware- oder GitHub-Actions-Nachweis. Fehlende
GPU-/Lüfter-/RAM-Temperatursensoren und ungültige virtuelle MSR-Werte gesondert
melden. Fake-Werte bestätigen UI/Datenfluss, keine echte Temperatur/Drehzahl.
CPU-Drosselung besitzt derzeit nur eine Linux-Messquelle. Kein echtes
Multimonitor-Setup vortäuschen, wenn nur Rechteckpositionen simuliert wurden.

Der [Probelauf der Projektwerkzeuge vom 6. November 2026](windows-vm-tools-validation-2026-11-06.md)
hat die Strecke Vorbereitung → Quellen/Wheel/native GUI → neuer EXE-Build →
erhöhte Runtime-Prüfung → sichtbare Hilfe/Beenden → manuelle Belege → Abschluss
in der realen VM erfolgreich durchlaufen. Fehlende manuelle Nachweise wurden
zuvor tatsächlich abgewiesen. Der Bericht trennt die erprobte Build-Strecke von
optionalen, nicht nochmals separat ausgeführten Modi und nennt behobene Fehler.

Nach einem Abschluss den Laufordner als unveränderlichen Nachweis behandeln.
Für spätere Quellen, andere Artefakte oder geänderte Belege einen neuen Lauf
vorbereiten. Erfolg nie allein aus einem alten `summary.json` ableiten, ohne
Kennung, Quellhash und die zugehörigen Nachweise zuzuordnen.

Die ergänzende zentrale Anleitung befindet sich auf dieser Arbeitsstation unter
`/home/jemi/Desktop/pyhton_scriping (2)/_wissen/Windows-VM-Testanleitung/windows-vm-testing.md`.
Sie ist für diesen Projektablauf keine externe Laufzeitabhängigkeit.
