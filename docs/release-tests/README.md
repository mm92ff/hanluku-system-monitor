# Linux-Release-Nachweise

Automatisierte CI-Smokes ersetzen keine reale Desktop- und Hardwarefreigabe. Für
jeden stabilen Release wird unter `release-evidence/<version>/` ein geprüfter Satz
Nachweise abgelegt:

```text
release-evidence/<version>/
├── hardware-summary.json
├── soak-summary.json
├── desktop-validation.md
└── release-candidate-runs.md
```

Alpha-/Dev-Tags dürfen ohne externe Nachweise gebaut werden. Für Beta-Tags
genügt ein bestandener Linux-Hardwarelauf mit einer dedizierten NVIDIA- oder
AMD-GPU. RC-Tags benötigen zusätzlich einen bestandenen Lauf auf einem
Linux-Rechner ohne dedizierte GPU. Beide Stufen legen den Nachweis in
`release-evidence/<version>/hardware-summary.json` ab. Ein finaler
`vMAJOR.MINOR.PATCH`-Tag wird durch
`scripts/verify-release-gates.py` blockiert, bis alle Dateien vorhanden und ihre
Pflichtmarker erfüllt sind.

Das manuelle Desktopprotokoll steht in
`docs/release-tests/linux-desktop-template.md`. Hardwareläufe können direkt
auf dem Testrechner mit `scripts/hardware-validation.py` oder mit dem Workflow
`Linux Hardware Validation` ausgeführt werden. Der Workflow benötigt einen
Runner mit den Labels `self-hosted`, `linux` und `hanluku-hardware`.
Der Workflow startet jede Nacht einen fünfminütigen Smoke und sonntags einen
achtstündigen Soak; beide Modi können zusätzlich manuell ausgelöst werden.

Die JSON-Berichte enthalten gehashte Geräteidentitäten statt nativer UUIDs oder
Seriennummern. Vor dem Commit müssen trotzdem alle Nachweise auf persönliche
Pfade, Benutzernamen oder andere private Inhalte kontrolliert werden.

Die Zuordnung sämtlicher stabiler Test-IDs zu automatisierten Prüfungen,
Runner-spezifischen CI-Schritten oder offenen externen Protokollen steht in
`test-coverage-matrix.md` und wird selbst durch einen Pytest geprüft.

Vorlagen für die zusammengefassten Nachweise liegen daneben als
`hardware-summary-template.json`, `soak-summary-template.json` und
`release-candidate-runs-template.md`. `passed` beziehungsweise `BESTANDEN` darf
erst nach einem tatsächlich erfolgreichen Lauf gesetzt werden.

Das Desktopprotokoll enthält außerdem Pflichtmarker für Suspend/Resume,
Monitor-Hotplug, Hardware-Redetektion, Upgrade/Layouts, Datenerhalt bei der
Deinstallation und die Zahl offener P0/P1-Fehler. Das Release-Gate akzeptiert
einen Stable-Tag erst, wenn alle Marker bestanden beziehungsweise null sind.
