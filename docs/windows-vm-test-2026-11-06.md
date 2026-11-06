# Windows-VM-Prüfung vom 6. November 2026

Die Prüfung verwendet die bestehende VM `Windows-11-24H2-clone` und die zentrale
[Windows-Testanleitung](</home/jemi/Desktop/pyhton_scriping (2)/_wissen/Windows-VM-Testanleitung/windows-vm-testing.md>).
Der tatsächlich gemeldete Gaststand ist Windows x64 Build 26200, nicht der im
VM-Namen genannte ursprüngliche Stand. Die VM wurde für diesen Auftrag gestartet.

## Umfang und Trennung der Belege

Geprüft werden die neuen CPU-Anzeigen, RAM-Temperatur, Lüfterzuordnung und
Sichtbarkeitsmenüs, GPU-Auslastung, Verlauf/CSV, Layoutdialoge und Hilfe. Die
Quelltests laufen mit dem nativen Windows-Qt-Modul. Definierte künstliche
Sensorwerte prüfen auch Anzeigen, deren physische Sensoren eine VM nicht besitzt.
Diese Werte sind ausdrücklich keine Messungen der virtuellen Hardware.

Das gebaute Wheel wird in einer weiteren Umgebung außerhalb des Quellordners
importiert. Die Windows-Onefile-EXE wird anschließend allein in einen frischen
Ordner kopiert und dort mit getrennten Profilen gestartet. Der sichtbare normale
Start und das Beenden über das Programmmenü ergänzen die automatischen Prüfungen.

## Bei der Windows-Prüfung korrigiert

- Der Widget-Manager gehört jetzt seinem Hauptfenster. Sein verzögerter
  Speichertimer überlebt dadurch keine bereits zerstörten Fenster mehr.
- Nur Linux-spezifische sysfs-/Symlink-Fixtures werden unter Windows übersprungen.
  Plattformunabhängige Vertragstests bleiben aktiv.
- Die RAM-Hardwaregruppe wird vor dem Öffnen von LibreHardwareMonitor ebenfalls
  aktiviert. Ein Initialisierungstest sichert die Reihenfolge ab.
- Die Windows-Hardwarebibliotheken werden auch ins Wheel aufgenommen; die EXE
  erhält das vollständige Verzeichnis der verwendeten Bilder und Schriften.
- Windows-psutil liefert hier einen einzigen systemweiten Takt. Er wird nicht als
  gemessener maximaler Kerntakt ausgegeben. CPU Ø und CPU Max verwenden unter
  Windows echte Kerntaktsensoren von LibreHardwareMonitor; ohne solche Sensoren
  erscheinen sie als nicht verfügbar. Hilfe und Tests berücksichtigen das.
- Der bisherige statische Eingabedialog für neue Layouts lag unter den immer
  sichtbaren Widgets. Er verwendet jetzt denselben modalen, auf dem Hauptmonitor
  zentrierten Vordergrund-Dialog wie die Layoutverwaltung. Auch die Fehlermeldung
  beim Speichern nutzt diesen Weg. Zwei zusätzliche Positionsfälle sichern das ab.
- Der EXE-Test prüft jetzt zusätzlich das frische Startprotokoll und verwendet das
  vorgegebene native Windows-Qt-Modul.
- Der Windows-Build sammelt die tatsächlich verwendeten Qt-Module über deren
  normale Hooks statt sämtliche unbenutzten Qt-Web-/QML-/3D-Pakete einzupacken.

## Testumgebung

Separater Gastordner: `C:\Users\Administrator\hvm1106`. Die vorhandene Python-
Umgebung eines anderen Projekts bleibt unverändert. CPython 3.11.9 mit Tcl/Tk
wird nur für diesen Test unterhalb dieses Ordners eingerichtet; keine Änderung
am PATH oder an Dateizuordnungen. Der offizielle Python-Installer wurde vor dem
Start mit gültiger Authenticode-Signatur geprüft. Das NuGet-SDK allein enthält
kein Tcl/Tk und konnte deshalb den vorhandenen EXE-Startbildschirm nicht bauen.

Abhängigkeiten stammen aus einem separaten Windows-Wheelverzeichnis. Verwendet
werden PySide6 6.12.0, PyInstaller 6.22.3, pytest 9.2.0 und pytest-qt 4.5.0.
GUI-, Quelltest- und EXE-Läufe verwenden eigene Profile. Eine frühere separate
Bibliotheksdiagnose verwendete noch den normalen Sensorcachepfad; der endgültige
Controller setzt auch für diese Diagnose APPDATA vor jedem Anwendungsimport auf
ein eigenes Profil. Defender und Windows-Schutzregeln bleiben unverändert. Für den EXE-Sensortest werden die bestehenden benötigten
Administratorrechte nach überprüftem UAC-Dialog verwendet.

## Ergebnisse

| Prüfung | Endergebnis |
|---|---|
| Betroffene Windows-Tests | 150 bestanden, 4 Linux-Fälle übersprungen |
| Gesamte Windows-Suite | 331 bestanden, 31 übersprungen, 0 Fehler |
| Native GUI mit definierten Sensorwerten | Menüs, Hilfe, Lüfterdialog, GHz/%/°C-Anzeigen und Verlauf bestanden; sauber beendet |
| Wheel | Gebaut, separat installiert und außerhalb der Quellen importiert; DLLs und neue Hilfe enthalten |
| Abhängigkeiten | `pip check` erfolgreich |
| EXE-Inhalt | Bilder, Schriften, beide Hardware-DLLs und neue Python-Module vorhanden |
| Einzelne EXE mit Fake-Provider | Startbereit, Exitcode 0, `_MEI…` beobachtet und bereinigt |
| Einzelne EXE mit Windows-Provider | LibreHardwareMonitor geladen, Startbereit, Exitcode 0, `_MEI…` bereinigt |
| Zusätzlicher pytest-EXE-Test | 1 bestanden, frisches Startprotokoll geprüft |
| Sichtbarer normaler EXE-Lauf | Layout speichern, gespeichertes Layout verwalten, Hilfe, Widget ausblenden und Rückgängig, reguläres Beenden bestanden |
| Linux-Regressionssuite | 359 bestanden, 3 übersprungen |
| Projektvalidierung | 10 Shellskripte und 3 Desktop-Dateien bestanden; Diff ohne Whitespacefehler |

Der endgültige EXE-Lauf verwendet das native Windows-Qt-Modul und einen frischen
Ordner ohne Begleitbibliotheken. Weder Auto-Provider- noch normaler EXE-Lauf
enthalten ERROR, CRITICAL oder Tracebacks. Der gespeicherte Testlayoutname
`vmtest` und die wiederhergestellte CPU-Sichtbarkeit wurden nach dem regulären
Beenden nochmals aus dem isolierten Profil geprüft.

Die 31 Windows-Skips betreffen ausschließlich Linux-APIs/-Fixtures, auf Windows
fehlende Linux-Validierungswerkzeuge und die nicht aktivierten Artefakt-Smokes.
Der EXE-Smoke wird anschließend ausdrücklich separat ausgeführt. Die drei
Linux-Skips betreffen Windows-COM, Windows-EXE und den nicht angeforderten
Linux-Artefakttest. Frühere fehlgeschlagene Versuche gelten nicht als bestanden:
Sie sind über die Transportberichte und vorherigen Build-/Testberichte getrennt
vom endgültigen Lauf (`tests-build-5.json`, `runtime-final.json`) nachvollziehbar.
Die nach einer erhöhten Prüfung getrennten pytest-Tempordner vermeiden einen
Rechtekonflikt zwischen erhöhten und normalen Testläufen.

## Artefakt und Endzustand

- Format: Windows x64, Onefile-EXE, Hanluku 1.1.1b0.
- Dateiname: `Hanluku-1.1.1b0-Windows-20261106.exe`.
- Größe: 54.830.791 Bytes.
- SHA256: `d2c4967a05eb38d3414135116d03bc0faa0357814c24c05b73b12413e99764d1`.
- Linux-Desktop: `/home/jemi/Desktop/Hanluku-1.1.1b0-Windows-20261106.exe`.
- Windows-Desktop: `C:\Users\Administrator\Desktop\Hanluku-1.1.1b0-Windows-20261106.exe`.

Beide Desktopkopien wurden gegen den Hash der tatsächlich geprüften EXE
abgeglichen. Die drei eigenen übertragenen Desktop-Testlauncher wurden nur bei
übereinstimmenden bekannten Hashes entfernt. Kein eigener Hanluku-EXE-Prozess
läuft mehr. Die VM bleibt eingeschaltet; fremde Dateien und Anwendungen werden
nicht beendet oder entfernt.

## Grenzen des Nachweises

Die VM meldet keine GPU und keine Lüfter- oder RAM-Temperatursensoren. Für diese
Anzeigen sind UI, Zuordnung, gespeicherte Einstellungen, Datenverarbeitung und
Verlauf mit definierten Sensorwerten geprüft. Echte Lüfterdrehzahlen oder echte
RAM-Temperaturen sind damit nicht auf physischer Windows-Hardware nachgewiesen.
Die VM liefert zudem NaN-Kerntakte und teilweise unplausible CPU-Leistungswerte;
sie eignet sich nicht zur Validierung der physikalischen Messgenauigkeit. NaN-
Kerntakte werden korrekt als nicht verfügbar angezeigt.

**CPU Drosselung hat gegenwärtig keine Windows-Messquelle.** Die vorhandene
Ereignisquelle verwendet Linux-`thermal_throttle`-Zähler. Unter Windows bleibt
sie unbekannt und meldet nicht irrtümlich „keine Drosselung“. Das ist eine echte
Funktionsgrenze und kein bestandener Hardware-Messnachweis.

Der Gast besitzt einen Bildschirm. Negative Bildschirmkoordinaten und ein nach
unten versetzter Hauptmonitor werden durch native Qt-Tests simuliert. Ein echtes
Windows-Multimonitor-Setup wurde nicht angeschlossen. Neue Einzelwidgets können
anfangs andere Widgets überlappen und lassen sich anschließend verschieben.

## Belege

Rohbelege liegen im ignorierten Projektordner
`test-results/windows-vm-20261106/`; der eigene Transferordner ist
`/home/jemi/Desktop/Testing/Hanluku-VM-20261106`. Insbesondere:

- `final-summary.json`, `tests-build-5.json`, `runtime-final.json`, `endstate.json`.
- `full-5.xml`, `targeted-5.xml`, `exe-smoke.xml` und zugehörige Protokolle.
- `final-create-layout.png`, `final-manage-layout.png`, `final-exe-help.png`,
  `final-hide-undo.png` und `final-restored-widget.png` aus der wirklichen EXE.
- `windows-cpu-menu.png`, `windows-fans.png`, `windows-history.png` und
  `windows-help.png` aus der nativen GUI mit künstlichen Sensoren.
- `harness/` enthält die verwendeten Gast-Testskripte.

Die Installationsoptionen folgen der [offiziellen Python-Dokumentation](https://docs.python.org/3.11/using/windows.html),
der vorhandene Tcl/Tk-Startbildschirm dem [PyInstaller-Splash-Verfahren](https://pyinstaller.org/en/stable/spec-files.html#splash-screen).
Die RAM-Hardwaregruppe entspricht der [LibreHardwareMonitor-API](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/blob/master/LibreHardwareMonitorLib/Hardware/Computer.cs).

Ein lokaler VM-Test ist kein Nachweis eines GitHub-Actions-Laufs. Es wurden weder
Commit, Push, Tag noch Veröffentlichung beauftragt. Ein AppImage wird nicht gebaut.
