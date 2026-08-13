# ADR 0002: X11/XWayland als primäres Linux-Overlayziel

Status: akzeptiert

Datum: 2026-08-13

## Kontext

Hanluku positioniert mehrere rahmenlose Top-Level-Fenster global, gruppiert sie magnetisch und stellt Positionen über Neustarts wieder her. Native Wayland-Compositoren erlauben Anwendungen absichtlich keine allgemein kontrollierbare globale Fensterposition.

## Entscheidung

Der erste Linux-Release unterstützt X11 vollständig und XWayland als Kompatibilitätsmodus. Native Wayland darf starten, wird aber nicht als vollständig kompatibel beworben. Die Sitzungsdiagnose meldet den erkannten Modus und weist bei nativem Wayland auf die Positionierungseinschränkung hin.

## Konsequenzen

- Cinnamon/X11 und KDE X11/XWayland sind primäre manuelle Abnahmeziele.
- Der No-Tray-Fallback hält die Anwendung auch ohne StatusNotifier steuerbar.
- Native Wayland-Unterstützung mit einem gemeinsamen Fenster oder Layer Shell bleibt ein separates Folgevorhaben.
