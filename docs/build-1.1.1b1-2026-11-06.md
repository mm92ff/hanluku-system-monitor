# Lokaler Build 1.1.1b1 vom 6. November 2026

Die Beta-Version wurde von `1.1.1b0` auf `1.1.1b1` erhöht. `pyproject.toml`,
Paketversion und Changelog sind synchron. Der Versionsprüfer für `v1.1.1b1`
ist erfolgreich; es wurde kein Tag und keine Veröffentlichung erstellt.

Die Hilfe zeigt die Version nun sichtbar an. Der Start schreibt sie ins eigene
Protokoll. Die Windows-EXE enthält außerdem FileVersion und ProductVersion
`1.1.1b1`; der Windows-Dateiname wird standardmäßig aus der Paketversion gebildet.
Die internen Versionsangaben wurden aus beiden tatsächlich gebauten Programmen
geprüft und die Versionsanzeige beider Hilfefenster visuell kontrolliert.

## Prüfungen

| Prüfung | Ergebnis |
|---|---|
| Linux-Quelltests | 359 bestanden, 3 übersprungen |
| Windows-Quelltests, natives Qt | 331 bestanden, 31 übersprungen |
| Windows-Wheel | Separat installiert und außerhalb der Quellen geprüft, Version 1.1.1b1 |
| AppImage | Entpackter Inhalt geprüft; tatsächliches AppImage mit auto/fake/null gestartet und sauber beendet |
| AppImage-Desktopstart | Direkter Start der Desktopdatei ohne Extraktionsoption erfolgreich, Exitcode 0 und Version 1.1.1b1 im frischen Log |
| AppImage-Oberfläche | Auf eigenem Xvfb-Bildschirm mit eigener D-Bus-Sitzung: Start, Hilfe mit 1.1.1b1 und reguläres Beenden geprüft |
| Windows-EXE | Allein im frischen Ordner mit fake/auto gestartet, frische Versionsprotokolle und `_MEI…`-Bereinigung geprüft |
| EXE-Oberfläche | In der Windows-VM normal gestartet, Hilfe mit 1.1.1b1 geöffnet und über „Beenden“ geschlossen, Exitcode 0 |
| Windows-Dateieigenschaften | FileVersion = ProductVersion = 1.1.1b1 |
| Projektvalidierung | 10 Shellskripte und 3 Desktop-Dateien geprüft |
| Desktopkopien | SHA256 stimmt jeweils mit dem tatsächlich geprüften Artefakt überein |

Windows: bestehende VM `Windows-11-24H2-clone`, Gastbuild 26200 x64,
CPython 3.11.9, PySide6 6.12.0, PyInstaller 6.22.3. Linux-Build: CPython 3.12.13,
PySide6 6.12.0, PyInstaller 6.22.3. Prüfungen nutzen eigene Profile.
Schutzfunktionen wurden nicht geändert; die VM bleibt eingeschaltet.

## Dateien auf dem Linux-Desktop

- `Hanluku-System-Monitor-1.1.1b1-20261106-213304-x86_64.AppImage` — 77,698,240 Bytes.
  SHA256: `9dbb9b4ccb370c135b6b0febc5bf7c3a65af6d714ac8db89353ee11b93aa94fd`.
- `Hanluku-1.1.1b1-Windows.exe` — 54,830,192 Bytes.
  SHA256: `75393a00016dcf81babfb0e120edc698c0d7e6633ba26f695a7a61597de578e3`.

Die EXE liegt zusätzlich auf dem Windows-Desktop. Ältere Artefakte bleiben erhalten.
Die AppImage-Datei besitzt Ausführungsrechte.

Rohbelege, Screenshots, Prüfsummen und Gastskripte liegen in
`test-results/build-1.1.1b1/`, insbesondere `summary.json`, `appimage-check.json`,
`linux-native-check.json`, `windows/runtime-final.json`, `windows/build.json`,
`appimage-help-version.png` und `windows-help-version.png`.

Die bereits dokumentierten [Hardwaregrenzen des VM-Tests](windows-vm-test-2026-11-06.md)
bleiben bestehen: Eine virtuelle Maschine belegt nicht alle physischen Messwerte;
CPU-Drosselung besitzt derzeit keine Windows-Messquelle. Dieser lokale Build ist
kein Nachweis eines GitHub-Actions-Laufs oder einer vollständigen Release-Freigabe.
