# Release- und Installationsablauf

## Voraussetzungen und Versionsführung

Die Version wird synchron in `pyproject.toml`,
`src/hanluku_system_monitor/__init__.py` und `CHANGELOG.md` gepflegt. Ein Release
wird aus einem signierten oder annotierten Tag im Format `v<PEP-440-Version>`
gebaut, zum Beispiel `v1.2.0b1`. Vor dem Tag müssen beide nativen CI-Jobs grün
sein und die manuellen Freigabegates im Portierungsplan dokumentiert werden.

```bash
python3 scripts/verify-release-version.py v1.2.0b1
python3 scripts/verify-release-gates.py v1.2.0b1
git tag -a v1.2.0b1 -m "Hanluku System Monitor 1.2.0 beta 1"
git push origin v1.2.0b1
```

Ein `v*`-Tag startet Linux- und Windows-Builds auf nativen Runnern. Erst wenn
Tests, Artefakt-Smokes und der Debian-Lebenszyklustest bestanden sind, erstellt
die CI einen regulären GitHub-Release mit versionierter Windows-EXE, `.deb`,
AppImage, portablem Linux-Archiv und SHA-256-Dateien und setzt ihn als **Latest**.
Die CI testet den AppImage-Start per Extraktion, damit der Test ohne einen
FUSE-Mount läuft. Die Build-Abhängigkeiten werden auf Ubuntu 22.04 und dem
aktuellen Windows-Runner installiert. Byte-identische Builds würden zusätzlich
einen vollständig eingefrorenen Stand der Abhängigkeiten und Runner erfordern.

Alpha-/Dev-Versionen dürfen ohne externe Nachweise veröffentlicht werden.
Für Beta-Tags genügt ein bestandener Linux-Hardwarelauf mit einer dedizierten
NVIDIA- oder AMD-GPU. Für RC-Tags kommt ein bestandener Lauf auf einem Linux-Rechner
ohne dedizierte GPU hinzu. Ein finaler `vMAJOR.MINOR.PATCH`-Tag wird durch
`scripts/verify-release-gates.py` abgewiesen, solange die unter
`docs/release-tests/README.md` beschriebenen Hardware-, Desktop-, Soak- und drei
Release-Candidate-Nachweise fehlen.

## Lokaler Linux-Build

```bash
python3 scripts/verify-release-version.py v1.2.0b1
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
bash scripts/build-linux.sh
bash scripts/build-deb.sh
bash scripts/archive-linux.sh
# Für einen ausdrücklich gewünschten AppImage-Build mit appimagetool im PATH
.venv/bin/python scripts/build-appimage.py --reuse-bundle
.venv/bin/python scripts/generate-checksums.py \
  "dist/*.deb" "dist/*.tar.gz" "dist/*.AppImage" --output dist/SHA256SUMS-linux.txt
.venv/bin/python scripts/verify-checksums.py dist/SHA256SUMS-linux.txt
```

Ohne AppImage-Build entfällt das AppImage-Muster beim Erstellen der Prüfsummen.

Auf einem disposable Testsystem können anschließend dieselben Artefaktprüfungen
wie in CI ausgeführt werden:

```bash
bash scripts/test-linux-artifacts.sh dist 1.2.0b1
HANLUKU_ALLOW_SYSTEM_PACKAGE_TEST=1 bash scripts/test-debian-lifecycle.sh
```

Ohne AppImage-Build entfällt das Versionsargument beim ersten Befehl. Der
zweite Befehl installiert und entfernt Systempakete und darf deshalb nicht auf
einem produktiven Arbeitsplatz ausgeführt werden.

## Installation, Upgrade und Entfernung (`.deb`)

Dateiname und Anwendung verwenden die Version `1.2.0b1`. Die Paketmetadaten
verwenden `1.2.0~b1`, damit `apt` die spätere stabile `1.2.0` als Upgrade erkennt.

```bash
sudo apt install ./dist/hanluku-system-monitor_<version>_<arch>.deb
hanluku-system-monitor
sudo apt install ./dist/hanluku-system-monitor_<new-version>_<arch>.deb
sudo apt remove hanluku-system-monitor
```

Die Entfernung löscht die Anwendung, aber nicht die Benutzereinstellungen unter
`${XDG_CONFIG_HOME:-~/.config}/Hanluku-system-monitor`. Diese können anschließend
bewusst manuell gelöscht werden. Die Anwendung soll nicht als root gestartet
werden.

## Manuelle Release-Gates

Vor einem stabilen Linux-Release bleiben die im Plan markierten Realhardware- und
Desktopprüfungen verpflichtend: Windows/LHM, AMD-GPU, Cinnamon und KDE unter
X11/XWayland, Multi-Monitor/Skalierung, Suspend/Resume sowie der 8-Stunden-Soak.
